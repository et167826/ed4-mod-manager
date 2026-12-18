"""언어 팩 만들기: 언어팩\\<lang>\\*.tsv (원본 글의 키 → 글) 와 설치 묶음의 모드 언어 표를 Lantern 이 읽는 꼴로.

  python build.py <lang> <출력 폴더> --dump <설치 묶음 글 목록.tsv> [--mods <설치 묶음 폴더>] [--lua <lua 폴더>]

키: 원본 글은 원본 DAT 의 자리(lang_common.text_id: A#16@0488, A#10.n4, place.3, mon.5, job.12.t, ds.1f5a),
모드 글은 모드가 정한 키(모드 폴더 lang\\ko.tsv, mod_lang.py).
--dump(설치 묶음을 lantern --strings-dump 한 글 목록)의 글마다 여기서 키를 정해 둔다:
  1) 그 자리의 원본 글과 바이트가 같으면 원본 키
  2) 아니면 나오는 곳(장면 등)과 한국어로 모드 표의 키
엔진은 실행 위치로 키(k:)를 꺼내 그 키의 글(t:)을 낼 뿐 한국어를 비교하지 않는다. 그래서 팩은 그 글 목록의
데이터에만 맞고, 목록 첫 줄의 지문(res.digest)을 팩에 넣어 엔진이 읽을 때 한 번 맞춰 본다(다르면 팩을 안 씀).
설치 묶음이 바뀌면 글 목록을 다시 뽑아 팩을 다시 만든다.

lang = ko: 한국어 고침 팩(build_ko). 고침 층(언어팩\\ko\\*.tsv 와 모드의 lang\\ko_fix.tsv)과 DAT 를 바꾼 모드를
lang\\order.txt 순서로 쌓아 뒤의 것이 이긴다. 글은 CP949 그대로, Lantern 문구·글자 그림·오프닝은 없음.

--mods: 설치 묶음(ed4mm build 출력)의 lang\\mods.txt 순서대로 lang\\<모드 id>\\ko.tsv·<lang>.tsv 를 넣는다.
--lua: Lantern 문구(Lua 소스의 한국어 리터럴, ui_extract.py): 표 <lang>\\ui.tsv, 열쇠 "ui:<리터럴>".
표의 text 가 '=' 인 줄은 번역하지 않는 글(화면에 안 나오는 바이트)이다.

출력: text.bin  'LNG4', 그 뒤 항목마다 u16 열쇠 길이 + 열쇠 + u16 값 길이 + 값
        "k:<실행 위치>"        키 (같은 자리가 장면마다 다른 키면 "k:<실행 위치>|<장면>")
        "t:<키>"               그 키의 글
        "p:ds.<주소>"          키 \\0 한국어 바이트 (프로그램 문자열: 메모리가 아직 그 바이트일 때만 바꿈)
        "s:<키>"               (ko) 맞춤법·띄어쓰기만인 고침 — lantern.ini spelling=0 이면 엔진이 뺌
        "blob:digest"          글 목록의 데이터 지문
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


# JIS X 0208 에 없는 글자 (마법 도감 계산식의 ²·³, 엔진 magicbook.lua 의 그림과 같음)
def _rows(*rows): return [int(r.replace('.', '0').replace('X', '1'), 2) for r in rows] + [0] * (16 - len(rows))
EXTRA_GLYPHS = {
    '²': _rows('................', '..XXXX..........', '.X....X.........', '......X.........',
               '.....X..........', '...XX...........', '..X.............', '.XXXXXX.........'),
    '³': _rows('................', '.XXXXX..........', '.....X..........', '....XX..........',
               '......X.........', '......X.........', '.X....X.........', '..XXXX..........'),
}


def glyphs(lang, codes):
    if not codes.map: return b''
    bdf = read_bdf(FONTS[lang])
    out = bytearray(); lost = []
    for ch, code in sorted(codes.map.items(), key=lambda x: x[1]):
        img = [0] * 16
        if ch != '　':
            j = jis_of(ch)
            if j in bdf: img = bdf[j]
            elif ch in EXTRA_GLYPHS: img = EXTRA_GLYPHS[ch]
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


def write_pack(out, entries, glyph_bytes=b''):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'text.bin'), 'wb') as f:
        f.write(b'LNG4')
        for k, v in sorted(entries.items()):
            f.write(struct.pack('<H', len(k)) + k + struct.pack('<H', len(v)) + v)
    open(os.path.join(out, 'glyphs.bin'), 'wb').write(glyph_bytes)


def build_ko(out, bundle, dump, digest):
    """한국어 고침 팩: 층을 모드 순서로 쌓는다.
    고침 층 = 언어팩\\ko\\*.tsv(맨 아래) + 모드마다 lang\\ko_fix.tsv (키 → 고친 한국어).
    자리마다: 원본 글 그대로(자리만 옮겨진 것 포함)면 고침 층 중 맨 뒤의 것. 모드가 바꾼 글(모드 ko.tsv 의 한국어)이면
    그 키를 ko.tsv 에 가진 맨 뒤 모드가 주인이고, 고침 층이 주인보다 뒤(같은 모드면 고침)일 때만 고친 글을 낸다.
    원본 자리의 글이 원본과 다른데 어느 모드 표에도 없으면(언어 표 없는 모드가 바꿈) 건드리지 않는다."""
    order = []
    if bundle:
        p = os.path.join(bundle, 'lang', 'order.txt')
        if os.path.exists(p): order = [l.strip() for l in open(p, encoding='utf-8-sig') if l.strip()]
    mods = C.mod_langs(bundle) if bundle else []
    if not order: order = [m for m, _ in mods]
    rank = {m: i for i, m in enumerate(order)}
    base = load_tables('ko')
    layers = [(-1, '언어팩', {k: r['text'] for k, r in base.items() if r.get('text')})]
    spell_only = {('언어팩', k) for k, r in base.items() if r.get('kind') == 'spell'}   # 맞춤법·띄어쓰기만: spelling=0 이면 끔
    spell_alt = {}                                     # (층, 키) → 맞춤법까지 고친 글(ko_fix 의 spell): spelling=0 이면 text
    owner, anc = {}, {}
    for mid, d in mods:
        for r in C.read_tsv(os.path.join(d, 'ko.tsv')):
            owner[r['id']] = max(owner.get(r['id'], -1), rank.get(mid, -1))
            anc[(r['where'], C.ko_bytes(r['text']))] = r['id']
        f = os.path.join(d, 'ko_fix.tsv')
        if os.path.exists(f):
            rows_f = [r for r in C.read_tsv(f) if r.get('text')]
            layers.append((rank.get(mid, -1), mid, {r['id']: r['text'] for r in rows_f}))
            for r in rows_f:
                if r.get('kind') == 'spell': spell_only.add((mid, r['id']))
                if r.get('spell'): spell_alt[(mid, r['id'])] = r['spell']
    pos, van = {}, {}                                  # 원본 자리 → (키, 바이트), (나오는 곳, 바이트) → 원본 키
    for s in C.read_dump(VANILLA):
        if not C.has_korean(s.raw): continue
        pos[C.runtime_key(s)] = (C.text_id(s), s.raw)
        if s.kind != 'D': van.setdefault((C.where_of(s), s.raw), C.text_id(s))
    at, val, spell, alt = {}, {}, set(), {}                                   # 실행 위치 → {장면: 고친 글의 키 또는 None}
    lost, under = [], 0
    for s in C.read_dump(dump):
        if s.kind == 'D' or not C.has_korean(s.raw): continue
        rk = C.runtime_key(s)
        here = at.setdefault(rk, {}); here.setdefault(s.scene, None)
        e = pos.get(rk)
        if e is not None and e[1] == s.raw: k, own = e[0], -2   # 원본 그대로: 이 자리를 바꾼 모드 없음
        elif (C.where_of(s), s.raw) in anc:              # 모드가 바꾼 글
            k = anc[(C.where_of(s), s.raw)]; own = owner[k]
        elif (C.where_of(s), s.raw) in van:              # 원본 글이 자리만 옮겨짐(앞에 모드가 글을 넣음)
            k = van[(C.where_of(s), s.raw)]; own = -2
        else:
            if e is not None and any(e[0] in t for _, _, t in layers): lost.append(rk)
            continue
        fix = None
        for r, mid, t in layers:
            if k in t and r >= own: fix, by = t[k], mid
        if fix is None:
            if any(k in t for _, _, t in layers): under += 1
            continue
        b = C.ko_bytes(fix)
        if b == s.raw: continue
        val[k] = b; here[s.scene] = k
        if (by, k) in spell_only: spell.add(k)
        if (by, k) in spell_alt and C.ko_bytes(spell_alt[(by, k)]) != b: alt[k] = C.ko_bytes(spell_alt[(by, k)])
    entries = {}
    for rk, sc in at.items():                         # 장면마다 같으면 자리 하나로, 다르면 고친 장면만
        ks = set(sc.values())
        if ks == {None}: continue
        if len(ks) == 1: entries[b'k:' + rk.encode()] = ks.pop().encode(); continue
        for scene, k in sc.items():
            if k: entries[('k:%s|%s' % (rk, scene)).encode()] = k.encode()
    for k, b in val.items(): entries[b't:' + k.encode()] = b
    for k in spell: entries[b's:' + k.encode()] = b''
    for k, a in alt.items(): entries[b's:' + k.encode()] = a      # 맞춤법을 켜면 이 글, 끄면 t:
    entries[b'blob:digest'] = digest.encode()
    write_pack(out, entries)
    print('ko: 고친 글 %d (맞춤법만 %d, 맞춤법 글 따로 %d) (층 %s), 뒤 모드가 덮어 안 씀 %d, 언어 표 없는 모드가 바꾼 자리 %d -> %s' % (
        len(val), len(spell), len(alt), ', '.join('%s %d' % (m, len(t)) for _, m, t in layers if t), under, len(lost), out))
    return entries


def main():
    lang, out = sys.argv[1:3]
    opt = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv[3:] else None
    lua_dir, bundle, dump = opt('--lua'), opt('--mods'), opt('--dump') or opt('--check')
    if not dump: sys.exit('--dump <설치 묶음 글 목록> 이 있어야 함 (팩은 그 데이터에 맞춰 키를 풀어 둠)')
    digest = C.dump_digest(dump)
    if not digest: sys.exit('%s: 첫 줄에 #digest 가 없음 — 지금 엔진의 --strings-dump 로 다시 뽑을 것' % dump)
    if lang == 'ko': return build_ko(out, bundle, dump, digest)
    enc = encode
    rows = load_tables(lang)
    codes = Codes()
    entries = {}; missing = []; changed = []
    val = {}                                            # 키 → (글, 어디서)
    need = {}                                           # 글이 있어야 하는 키 → (자리, 한국어)
    pos, anc = {}, {}                                   # 원본 자리 → (키, 한국어 바이트), (나오는 곳, 한국어) → 키
    # 원본: 키 = 원본 자리(text_id)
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
    # 모드: ko.tsv 의 한국어로 그 글의 키를 찾고, <lang>.tsv 가 번역 (뒤 모드가 앞을 덮음). 한국어 팩은 모드 글을 안 건드림.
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
    # 설치 묶음의 글마다 키를 여기서 정함 (엔진은 실행 위치로 꺼내기만)
    unfound = []; keys = {}; by_scene = {}
    for s in C.read_dump(dump):
        if not C.has_korean(s.raw): continue
        rk = C.runtime_key(s)
        e = pos.get(rk)
        same = e is not None and e[1] == s.raw
        k = e[0] if same else anc.get((C.where_of(s), s.raw))
        if k is None and s.kind == 'D': continue        # 프로그램 문자열 덩이 밖 조각(숫자 바이트 등)
        r = rows.get(k) if k else None
        if r and r.get('text') == '=': continue
        if k is None or k not in val:
            unfound.append(dict(id=k or '', where=rk + ' ' + C.where_of(s), ko=C.ko_text(s.raw)))
        if k is None: continue
        if s.kind == 'D':
            entries[b'p:' + rk.encode()] = k.encode() + b'\0' + s.raw
        elif rk in keys and keys[rk] != k:
            by_scene[rk + '|' + s.scene] = k
        else:
            keys.setdefault(rk, k)
            by_scene.setdefault(rk + '|' + s.scene, k)
    for rk, k in keys.items(): entries[b'k:' + rk.encode()] = k.encode()
    for rs, k in by_scene.items():
        if keys.get(rs.split('|')[0]) != k: entries[b'k:' + rs.encode()] = k.encode()
    for k, (t, _) in val.items(): entries[b't:' + k.encode()] = enc(t, codes)
    entries[b'blob:digest'] = digest.encode()
    for k, (where, ko) in need.items():
        if k not in val: missing.append(dict(id=k, where=where, ko=ko))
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
        f.write(b'LNG4')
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
    print('  설치 묶음 %s: 키 %d, 글을 못 찾는 글 %d' % (dump, sum(1 for k in entries if k.startswith(b'k:')), len(unfound)))


if __name__ == '__main__':
    main()
