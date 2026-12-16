"""언어 팩 만들기: 언어팩\\<lang>\\*.tsv (원본 글의 키 → 글) 와 설치 묶음의 모드 언어 표를 Lantern 이 읽는 꼴로.

  python build.py <lang> <출력 폴더> [--mods <설치 묶음 폴더>] [--lua <lua 폴더>] [--check <설치 묶음 글 목록.tsv>]

키: 원본 글은 원본 DAT 의 자리(lang_common.text_id: A#16@0488, A#10.n4, place.3, mon.5, job.12.t, ds.1f5a),
모드 글은 모드가 정한 키(모드 폴더 lang\\ko.tsv, mod_lang.py). 엔진은 글을 낼 때
  1) 실행 위치의 원본 글이 지금 글과 같으면 그 키 (p:<실행 위치> = 키 \\0 원본 한국어 바이트)
  2) 아니면 나오는 곳(장면 등)과 한국어로 키 (a:<나오는 곳> \\0 한국어 바이트 = 키)
  3) 키의 번역 (t:<키>), 없으면 한국어 그대로 (--lang-missing 에 적힘)
으로 찾는다. 모드를 어떻게 설치하든 다른 글의 번역이 나오는 일은 없다.

--mods: 설치 묶음(ed4mm build 출력)의 lang\\mods.txt 순서대로 lang\\<모드 id>\\ko.tsv·<lang>.tsv 를 넣는다.
--lua: Lantern 문구(Lua 소스의 한국어 리터럴, ui_extract.py): 표 <lang>\\ui.tsv, 열쇠 "ui:<리터럴>".
--check: 설치 묶음을 lantern --strings-dump 한 글 목록으로 엔진처럼 찾아 보고, 못 찾는 글을 빠짐.tsv 에 같이 적는다.
표의 text 가 '=' 인 줄은 번역하지 않는 글(화면에 안 나오는 바이트)이다.

출력: text.bin  'LNG3', 그 뒤 항목마다 u16 열쇠 길이 + 열쇠 + u16 값 길이 + 값
      glyphs.bin 글자 그림(16x16): u16 코드 + 16줄 u16 — 글의 비ASCII 글자는 전용 2바이트 코드(앞 0x81~0x9F)
"""
import sys, os, re, struct, unicodedata
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lang_common as C

VANILLA = os.path.join(HERE, '원본_글목록.tsv')   # 원본 DAT 의 글 목록 (lantern --strings-dump, 모드 없이)
FONTS = {'ja': os.path.join(HERE, '글꼴', 'shnmk16.bdf')}
NAMES = {'ja': '日本語'}                       # 언어 이름(그 언어로): 설정의 Language 줄, 어느 언어로 보든 이대로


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


def main():
    lang, out = sys.argv[1:3]
    opt = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv[3:] else None
    lua_dir, bundle, check = opt('--lua'), opt('--mods'), opt('--check')
    rows = load_tables(lang)
    codes = Codes()
    entries = {}; missing = []; changed = []
    val = {}                                            # 키 → (번역, 어디서)
    need = {}                                           # 번역이 있어야 하는 키 → (자리, 한국어)
    pos, anc = {}, {}                                   # 실행 위치 → (키, 한국어 바이트), (나오는 곳, 한국어) → 키
    # 원본: 키 = 원본 자리(text_id), 실행 위치·나오는 곳으로 찾게 함
    for s in C.read_dump(VANILLA):
        if not C.has_korean(s.raw): continue
        k = C.text_id(s)
        r = rows.get(k)
        if r and r.get('text') == '=': continue         # 화면에 안 나오는 바이트(표의 숫자 등): 그대로
        pos[C.runtime_key(s)] = (k, s.raw)
        if s.kind != 'D': anc.setdefault((C.where_of(s), s.raw), k)
        ko = C.ko_text(s.raw)
        need.setdefault(k, (C.runtime_key(s), ko))
        if r and r.get('text'):
            val[k] = (r['text'], '')
            if r.get('ko') and r['ko'] != ko: changed.append(dict(id=k, where=C.runtime_key(s), ko=ko, old=r['ko'], text=r['text']))
    # 모드: ko.tsv 의 한국어로 그 글의 키를 찾고, <lang>.tsv 가 번역 (뒤 모드가 앞을 덮음)
    for mid, d in (C.mod_langs(bundle) if bundle else []):
        kos = {}
        for r in C.read_tsv(os.path.join(d, 'ko.tsv')):
            anc[(r['where'], C.ko_bytes(r['text']))] = r['id']
            kos.setdefault(r['id'], r['text'])
            if r['id'] not in need: need[r['id']] = (mid + ' ' + r['where'], r['text'])
        for r in C.read_tsv(os.path.join(d, lang + '.tsv')):
            if not r.get('text'): continue
            val[r['id']] = (r['text'], mid)
            ko = kos.get(r['id'])
            if ko and r.get('ko') and r['ko'] != ko:
                changed.append(dict(id=r['id'], where=mid, ko=ko, old=r['ko'], text=r['text']))
    for k, (t, _) in val.items(): entries[b't:' + k.encode()] = encode(t, codes)
    for p, (k, raw) in pos.items(): entries[b'p:' + p.encode()] = k.encode() + b'\0' + raw
    for (w, raw), k in anc.items(): entries[b'a:' + w.encode() + b'\0' + raw] = k.encode()
    for k, (where, ko) in need.items():
        if k not in val: missing.append(dict(id=k, where=where, ko=ko))
    # 설치 묶음 글 목록이 있으면 엔진처럼 찾아 봄: 자리(한국어가 같을 때) → 나오는 곳+한국어 → 번역
    unfound = []
    if check:
        for s in C.read_dump(check):
            if not C.has_korean(s.raw): continue
            e = pos.get(C.runtime_key(s))
            k = e[0] if e and e[1] == s.raw else anc.get((C.where_of(s), s.raw))
            if k is None and s.kind == 'D': continue    # 프로그램 문자열 덩이 밖 조각(숫자 바이트 등)
            r = rows.get(k) if k else None
            if r and r.get('text') == '=': continue
            if k is None or k not in val:
                unfound.append(dict(id=k or '', where=C.runtime_key(s) + ' ' + C.where_of(s), ko=C.ko_text(s.raw)))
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
    entries[b'blob:name'] = encode_ui(NAMES.get(lang, lang), codes)
    hp = os.path.join(d, '_hang.txt')
    if os.path.exists(hp):
        entries[b'blob:hang'] = b''.join(struct.pack('>H', codes.code(ch)) for ch in open(hp, encoding='utf-8').read().strip())
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'text.bin'), 'wb') as f:
        f.write(b'LNG3')
        for k, v in sorted(entries.items()):
            kb = k if isinstance(k, bytes) else k.encode('ascii')
            f.write(struct.pack('<H', len(kb)) + kb + struct.pack('<H', len(v)) + v)
    open(os.path.join(out, 'glyphs.bin'), 'wb').write(glyphs(lang, codes))
    seen = set(); miss_u = []
    for m in missing:
        if m['id'] not in seen: seen.add(m['id']); miss_u.append(m)
    C.write_tsv(os.path.join(HERE, lang, '빠짐.tsv'), ['id', 'where', 'ko', 'text'], miss_u + unfound)
    C.write_tsv(os.path.join(HERE, lang, '빠짐_원문바뀜.tsv'), ['id', 'where', 'ko', 'old', 'text'], changed)
    print('%s: 항목 %d, 번역 없는 키 %d, 원문 바뀜 %d, 글자 %d -> %s' % (
        lang, len(entries), len(miss_u), len(changed), len(codes.map), out))
    if check: print('  설치 묶음 %s: 번역을 못 찾는 글 %d' % (check, len(unfound)))


if __name__ == '__main__':
    main()
