"""언어 팩 만들기: 언어팩\\<lang>\\*.tsv (글 번호 → 글) 를 설치된 게임 묶음에 맞춰 Lantern 이 읽는 꼴로.

  python build.py <lang> <설치 글 목록.tsv> <원본 글 목록.tsv> <출력 폴더> [--lua <lua 폴더>]

--lua: Lantern 문구(Lua 소스의 한국어 리터럴, ui_extract.py)도 넣는다: 표 <lang>\\ui.tsv, 열쇠 "ui:<리터럴>".

글 목록은 lantern --strings-dump 로 만든다(설치된 원본+모드 DAT, 그리고 원본 DAT 만). 설치된 글마다
번호를 정하고(lang_common.resolve) 그 번호의 번역을 실행 위치를 열쇠로 적는다:
  대사 등(op 0f·15·58·3b)  "<레코드>@<오프셋>"     이름표(op 12)  "<장면>.n<번호>"
  프로그램 문자열(DATA11 #0 데이터 영역)  "ds.<주소>" + 원래 바이트 "dso.<주소>"
  지명(DATA12 #8)  "place.<번호>"     몬스터 이름  "mon.<번호>"     의뢰 글(DATA12 #9)  "job.<오프셋>"(번호는 job.<의뢰>.t/a/b)
표의 text 가 '=' 인 줄은 번역하지 않는 글(화면에 안 나오는 바이트)이다.
번역이 없는 글은 <lang>\\빠짐.tsv 에 적는다(게임에선 한국어로 나옴). 한국어가 표의 ko 와 다른 줄은
「원문 바뀜」으로 같이 적는다.

출력: text.bin  'LNG2', 그 뒤 항목마다 u16 열쇠 길이 + 열쇠(ASCII, ui: 는 UTF-8) + u16 글 길이 + 글 바이트
      glyphs.bin 글자 그림(16x16): u16 코드 + 16줄 u16 — 글의 비ASCII 글자는 전용 2바이트 코드(앞 0x81~0x9F)
"""
import sys, os, re, struct, unicodedata
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lang_common as C

FONTS = {'ja': os.path.join(HERE, '글꼴', 'shnmk16.bdf')}


class Codes:
    """이 언어 글의 비ASCII 글자 → 전용 2바이트 코드 (앞 0x81~0x9F, 뒤 0x80~0xFE: 게임의 KS X 1001 과 안 겹침)."""
    def __init__(self): self.map = {}; self.next = (0x81, 0x80)

    def code(self, ch):
        c = self.map.get(ch)
        if c is None:
            lead, trail = self.next
            c = self.map[ch] = lead << 8 | trail
            trail += 1
            if trail > 0xfe: lead, trail = lead + 1, 0x80
            assert lead <= 0x9f, '글자 칸이 모자람'
            self.next = (lead, trail)
        return c


def norm(s):
    s = ''.join(unicodedata.normalize('NFKC', ch) if '｡' <= ch <= 'ﾟ' else ch for ch in s)   # 반각 가타카나
    return s.replace('〜', '～').replace('{x81}{x40}', '　')     # 81 40: 프로그램의 전각 공백


def encode(t, codes):
    t = norm(t)
    out = bytearray(); i = 0
    while i < len(t):
        for k, v in C.CTRL:
            if t.startswith(k, i): out.append(v); i += len(k); break
        else:
            m = re.match(r'\{x([0-9A-Fa-f]{2})\}', t[i:])
            if m: out.append(int(m.group(1), 16)); i += m.end(); continue
            if t.startswith('\\\\', i): out.append(0x5c); i += 2; continue
            ch = t[i]; i += 1
            if 0x20 <= ord(ch) < 0x7f: out.append(ord(ch)); continue
            c = codes.code(ch); out += bytes((c >> 8, c & 0xff))
    return bytes(out)


def ui_value(t):
    """Lantern 문구 표기 → Lua 리터럴 값(UTF-8 바이트): \\n 줄바꿈, {xNN} 바이트, \\\\ 역슬래시."""
    out = []; i = 0
    while i < len(t):
        if t.startswith('\\n', i): out.append('\n'); i += 2; continue
        if t.startswith('\\\\', i): out.append('\\'); i += 2; continue
        m = re.match(r'\{x([0-9A-Fa-f]{2})\}', t[i:])
        if m: out.append(chr(int(m.group(1), 16))); i += m.end(); continue
        out.append(t[i]); i += 1
    return ''.join(out).encode('utf-8')


def encode_ui(t, codes):
    """Lantern 문구의 번역 → 게임 바이트(줄바꿈은 0A 그대로, 게임 대사의 제어 표기는 없음)."""
    t = norm(t)
    out = bytearray(); i = 0
    while i < len(t):
        if t.startswith('\\n', i): out.append(0x0a); i += 2; continue
        if t.startswith('\\\\', i): out.append(0x5c); i += 2; continue
        m = re.match(r'\{x([0-9A-Fa-f]{2})\}', t[i:])
        if m: out.append(int(m.group(1), 16)); i += m.end(); continue
        ch = t[i]; i += 1
        if 0x20 <= ord(ch) < 0x7f: out.append(ord(ch)); continue
        c = codes.code(ch); out += bytes((c >> 8, c & 0xff))
    return bytes(out)


# ---------------------------------------------------------------- 글꼴 (BDF, JIS X 0208)
def read_bdf(path):
    out, enc, bbx, rows = {}, None, None, None
    for line in open(path, encoding='latin-1'):
        w = line.split()
        if not w: continue
        if w[0] == 'ENCODING': enc = int(w[1])
        elif w[0] == 'BBX': bbx = [int(v) for v in w[1:5]]
        elif w[0] == 'BITMAP': rows = []
        elif w[0] == 'ENDCHAR':
            bw, bh, bx, by = bbx
            img = [0] * 16
            top = 14 - (bh + by)
            for k, r in enumerate(rows):
                y = top + k
                if 0 <= y < 16: img[y] = ((int(r, 16) << (16 - 4 * len(r))) >> bx) & 0xffff
            out[enc] = img
            rows = None
        elif rows is not None: rows.append(w[0])
    return out


def jis_of(ch):
    ch = {'·': '・'}.get(ch, ch)
    for codec in ('euc_jp', 'cp932'):
        try: b = ch.encode(codec)
        except UnicodeEncodeError: continue
        if len(b) != 2: continue
        if codec == 'euc_jp': return (b[0] - 0x80) << 8 | (b[1] - 0x80)
        c1, c2 = b
        c1 = (c1 - (0x70 if c1 < 0xa0 else 0xb0)) * 2
        if c2 >= 0x9f: c2 -= 0x7e
        else:
            c1 -= 1
            c2 -= 0x1f if c2 < 0x80 else 0x20
        return c1 << 8 | c2
    return None


def glyphs(lang, codes):
    if not codes.map: return b''
    bdf = read_bdf(FONTS[lang])
    out = bytearray(); lost = []
    for ch, code in sorted(codes.map.items(), key=lambda x: x[1]):
        img = [0] * 16
        if ch != '　':
            j = jis_of(ch)
            if j in bdf: img = bdf[j]
            else: lost.append(ch)
        out += struct.pack('>H', code) + b''.join(struct.pack('>H', v) for v in img)
    if lost: print('  글꼴에 없는 글자 %d: %s' % (len(lost), ''.join(lost)))
    return bytes(out)


# ---------------------------------------------------------------- 표
def load_tables(lang):
    rows = {}
    d = os.path.join(HERE, lang)
    for f in sorted(os.listdir(d)):
        if f.endswith('.tsv') and not f.startswith('빠짐') and not f.startswith('_') and f != 'story.tsv':
            for r in C.read_tsv(os.path.join(d, f)):
                if r.get('id') and (r.get('text') or r['id'] not in rows): rows[r['id']] = r
    return rows


def runtime_key(s):
    if s.kind == 'J': return 'job.%x' % s.off
    if s.kind in 'DPM': return C.text_id(s)
    return '%s.n%d' % (s.scene, s.off) if s.kind == 'N' else '%s@%04x' % (s.rec, s.off)


def main():
    lang, ins_path, van_path, out = sys.argv[1:5]
    lua_dir = None
    if '--lua' in sys.argv[5:]: lua_dir = sys.argv[sys.argv.index('--lua') + 1]
    rows = load_tables(lang)
    codes = Codes()
    entries = {}; missing = []; changed = []
    for s, i in C.resolve(C.read_dump(ins_path), C.read_dump(van_path)):
        if not C.has_korean(s.raw): continue
        r = rows.get(i)
        ko = C.ko_text(s.raw)
        if r and r.get('text') == '=': continue          # 화면에 안 나오는 바이트(표의 숫자 등): 그대로
        if not r or not r.get('text'):
            missing.append(dict(id=i, where=runtime_key(s), ko=ko)); continue
        if r.get('ko') and r['ko'] != ko: changed.append(dict(id=i, where=runtime_key(s), ko=ko, old=r['ko'], text=r['text']))
        entries[runtime_key(s).encode()] = encode(r['text'], codes)
        if s.kind == 'D': entries[('dso.%04x' % s.off).encode()] = s.raw     # 원래 바이트: 메모리가 그대로일 때만 바꿈
    d = os.path.join(HERE, lang)
    # Lantern 문구: Lua 소스의 한국어 리터럴(ui_extract) 마다 "ui:<리터럴>"
    if lua_dir:
        import ui_extract
        have = {r['id']: r for r in C.read_tsv(os.path.join(d, 'ui.tsv'))}
        lits = []
        for f in sorted(os.listdir(lua_dir)):
            if f.endswith('.lua'): lits += ui_extract.scan(os.path.join(lua_dir, f))[0]
        done = set()
        for v, f, ln in lits:
            k = ui_extract.ui_show(v)
            if k in done: continue
            done.add(k)
            r = have.get('ui:' + k)
            if r and r.get('text') == '=': continue
            if not r or not r.get('text'):
                missing.append(dict(id='ui:' + k, where='%s:%d' % (f, ln), ko=k)); continue
            entries[b'ui:' + ui_value(k)] = encode_ui(r['text'], codes)
    # 오프닝·에필로그·크레디트: 프로그램이 그리는 꼴 (2바이트 글자·반각 공백, 00 00 줄 끝, FF FF 끝)
    story = {}
    for r in C.read_tsv(os.path.join(d, 'story.tsv')):
        name = r['id'].split('.')[0]
        b = bytearray()
        for ch in norm(r['text']):
            if ch == ' ': b.append(0x20)
            else:
                c = codes.code(ch); b += bytes((c >> 8, c & 0xff))
        story.setdefault(name, bytearray()).extend(b + b'\0\0')
    for name, b in story.items(): entries[('blob:' + name).encode()] = bytes(b) + b'\xff\xff'
    hp = os.path.join(d, '_hang.txt')
    if os.path.exists(hp):
        entries[b'blob:hang'] = b''.join(struct.pack('>H', codes.code(ch)) for ch in open(hp, encoding='utf-8').read().strip())
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'text.bin'), 'wb') as f:
        f.write(b'LNG2')
        for k, v in sorted(entries.items()):
            kb = k if isinstance(k, bytes) else k.encode('ascii')
            f.write(struct.pack('<H', len(kb)) + kb + struct.pack('<H', len(v)) + v)
    open(os.path.join(out, 'glyphs.bin'), 'wb').write(glyphs(lang, codes))
    seen = set(); miss_u = []
    for m in missing:
        if m['id'] not in seen: seen.add(m['id']); miss_u.append(m)
    C.write_tsv(os.path.join(HERE, lang, '빠짐.tsv'), ['id', 'where', 'ko', 'text'], miss_u)
    C.write_tsv(os.path.join(HERE, lang, '빠짐_원문바뀜.tsv'), ['id', 'where', 'ko', 'old', 'text'], changed)
    print('%s: 글 %d, 빠짐 %d (번호 %d), 원문 바뀜 %d, 글자 %d -> %s' % (
        lang, len(entries), len(missing), len(miss_u), len(changed), len(codes.map), out))


if __name__ == '__main__':
    main()
