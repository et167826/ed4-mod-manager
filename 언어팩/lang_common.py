"""언어팩 공통: 글 표기 ↔ 바이트, 표(tsv) 읽고 쓰기, 엔진 글 목록(--strings-dump) 읽기, 번호(ID) 정하기.

표기 (표의 ko·text 칸): 줄바꿈 01 = \\n, 쪽 넘김 02 = {p}\\n, {clear} 03, {erase} 04, {location} 05,
{item} 06, {rose} 07, {name} 08, {c4} 14, {c7} 17, {c8} 18, 그 밖의 제어 바이트 {xNN}. 표 안에서 줄바꿈은
글자 그대로 \\n 두 글자로 적는다.
"""
import os, re, hashlib, collections

HERE = os.path.dirname(os.path.abspath(__file__))

CTRL = [('{p}\\n', 2), ('{p}', 2), ('\\n', 1), ('{clear}', 3), ('{erase}', 4), ('{location}', 5), ('{item}', 6),
        ('{rose}', 7), ('{name}', 8), ('{c4}', 0x14), ('{c7}', 0x17), ('{c8}', 0x18)]
NAMES = {2: '{p}\\n', 1: '\\n', 3: '{clear}', 4: '{erase}', 5: '{location}', 6: '{item}', 7: '{rose}',
         8: '{name}', 0x14: '{c4}', 0x17: '{c7}', 0x18: '{c8}'}


def ko_text(raw):
    """CP949 바이트 → 표기."""
    out = []; i = 0
    while i < len(raw):
        b = raw[i]
        if b < 0x20:
            out.append(NAMES.get(b, '{x%02x}' % b)); i += 1
        elif b >= 0x81 and i + 1 < len(raw):
            try: out.append(raw[i:i + 2].decode('cp949'))
            except UnicodeDecodeError: out.append('{x%02x}{x%02x}' % (b, raw[i + 1]))
            i += 2
        elif b >= 0x80:
            out.append('{x%02x}' % b); i += 1
        elif b == 0x5c:
            out.append('\\\\'); i += 1
        else:
            out.append(chr(b)); i += 1
    return ''.join(out)


def ko_bytes(t):
    """표기 → CP949 바이트 (한국어 칸)."""
    out = bytearray(); i = 0
    while i < len(t):
        for k, v in CTRL:
            if t.startswith(k, i): out.append(v); i += len(k); break
        else:
            m = re.match(r'\{x([0-9A-Fa-f]{2})\}', t[i:])
            if m: out.append(int(m.group(1), 16)); i += m.end(); continue
            if t.startswith('\\\\', i): out.append(0x5c); i += 2; continue
            out += t[i].encode('cp949'); i += 1
    return bytes(out)


def esc(s):
    """여러 줄 글(실제 줄바꿈) → 표 칸 (\\n 두 글자)."""
    return (s or '').replace('\r', '').replace('\t', ' ').replace('\n', '\\n')


# ---------------------------------------------------------------- 표
def read_tsv(path):
    if not os.path.exists(path): return []
    rows = [l.rstrip('\n').split('\t') for l in open(path, encoding='utf-8-sig')]
    if not rows: return []
    h = rows[0]
    return [dict(zip(h, r + [''] * (len(h) - len(r)))) for r in rows[1:] if any(r)]


def write_tsv(path, header, rows):
    with open(path, 'w', encoding='utf-8-sig', newline='\n') as f:
        f.write('\t'.join(header) + '\n')
        for r in rows: f.write('\t'.join(esc(str(r.get(h, ''))) for h in header) + '\n')


# ---------------------------------------------------------------- 엔진 글 목록
Str = collections.namedtuple('Str', 'kind scene rec off op raw')


def read_dump(path):
    """글 목록. 프로그램 문자열 덩이(D)는 번역 단위(ds_segments)로 나눠 하나씩."""
    out = []
    for line in open(path, encoding='ascii'):
        if line.startswith('#'): continue
        k, sc, rec, off, op, h = line.rstrip('\n').split('\t')
        if k == 'D':
            for a, seg in ds_segments(bytes.fromhex(h), int(off, 16)): out.append(Str(k, sc, rec, a, op, seg))
        else:
            out.append(Str(k, sc, rec, int(off, 16), op, bytes.fromhex(h)))
    return out


def dump_digest(path):
    """글 목록 첫 줄 "#digest <res.digest()>": 그 목록을 뽑은 데이터(쓰는 DAT 묶음)의 지문. 없으면 None."""
    with open(path, encoding='ascii') as f:
        line = f.readline().rstrip('\n').split('\t')
    return line[1] if line[0] == '#digest' and len(line) > 1 else None


KOREAN = re.compile(rb'[\xb0-\xc8][\xa1-\xfe]')


def has_korean(raw): return KOREAN.search(raw) is not None


def text_id(s):
    """원본 데이터의 글 번호: 대사 등 = 레코드@오프셋, 이름표 = 장면.n번호, 프로그램 문자열 = ds.주소, 지명 = place.번호, 몬스터 = mon.번호, 의뢰 글 = job.의뢰번호.t(제목)/a·b(설명)."""
    if s.kind == 'D': return 'ds.%04x' % s.off
    if s.kind == 'P': return 'place.%d' % s.off
    if s.kind == 'M': return 'mon.%d' % s.off
    if s.kind == 'J': return 'job.' + s.rec
    return '%s.n%d' % (s.scene, s.off) if s.kind == 'N' else '%s@%04x' % (s.rec, s.off)


def runtime_key(s):
    """엔진이 글을 찾는 자리: 대사 등 "<레코드>@<오프셋>", 이름표 "<장면>.n<번호>", 지명 place.<번호>,
    몬스터 mon.<번호>, 의뢰 글 job.<오프셋>, 프로그램 문자열 ds.<주소>."""
    if s.kind == 'J': return 'job.%x' % s.off
    if s.kind in 'DPM': return text_id(s)
    return '%s.n%d' % (s.scene, s.off) if s.kind == 'N' else '%s@%04x' % (s.rec, s.off)


def where_of(s):
    """글이 나오는 곳(모드 표 ko.tsv 의 where 칸): 대사 = 장면, 이름표 = <장면>.n, 지명 place, 몬스터 mon,
    의뢰 글 job, 프로그램 문자열 ds.<주소>."""
    if s.kind == 'T': return s.scene
    if s.kind == 'N': return s.scene + '.n'
    if s.kind == 'D': return 'ds.%04x' % s.off
    return {'P': 'place', 'M': 'mon', 'J': 'job'}[s.kind]


def mod_langs(bundle):
    """설치 묶음의 모드 언어 표: <묶음>\\lang\\mods.txt 의 순서(뒤가 앞을 덮음)대로 [(모드 id, 폴더)]."""
    d = os.path.join(bundle, 'lang')
    p = os.path.join(d, 'mods.txt')
    if not os.path.exists(p): return []
    ids = [l.strip() for l in open(p, encoding='utf-8-sig') if l.strip()]
    return [(i, os.path.join(d, i)) for i in ids if os.path.isdir(os.path.join(d, i))]


def content_id(s):
    """원본에 없는 한국어(모드가 넣거나 바꾼 글)의 번호: 장면:글의 해시."""
    h = hashlib.sha1(s.raw).hexdigest()[:8]
    return '%s:%s%s' % (s.scene, 'n' if s.kind == 'N' else '', h)


def resolve(installed, vanilla):
    """설치된 글마다 번호: 원본 같은 자리의 같은 글 → 그 번호, 같은 장면의 같은 글 → 그 번호(가장 앞),
    아니면 글 자체의 번호. 반환 [(Str, id)]."""
    def where(s): return (s.kind, s.rec) if s.kind == 'J' else (s.kind, s.rec, s.off)
    at = {where(s): s for s in vanilla}
    by_scene = {}
    for s in sorted(vanilla, key=lambda s: (s.rec, s.off)):
        by_scene.setdefault((s.kind, s.scene, s.raw), text_id(s))
    out = []
    for s in installed:
        v = at.get(where(s))
        if v is not None and v.raw == s.raw and v.scene == s.scene: i = text_id(v)
        else: i = by_scene.get((s.kind, s.scene, s.raw)) or content_id(s)
        out.append((s, i))
    return out


# ---------------------------------------------------------------- 프로그램 문자열 (ds)
def _lead(b): return 0xa1 <= b <= 0xac and b not in (0xaa, 0xab) or 0xb0 <= b <= 0xc8


def _back(raw, j, lo):
    """j 앞 글자의 길이(뒤에서 읽음): KS X 1001 기호·한글 두 바이트(앞 A1~AC·B0~C8, 뒤 A1~FE)와 전각 공백
    81 40 은 2, 반각 20~7E 는 1, 글자가 아니면(한자·가나·표의 숫자 바이트) 0."""
    if j - 2 >= lo and (_lead(raw[j - 2]) and 0xa1 <= raw[j - 1] <= 0xfe or raw[j - 2:j] == b'\x81\x40'): return 2
    if j - 1 >= lo and 0x20 <= raw[j - 1] < 0x7f: return 1
    return 0


def ds_segments(raw, base):
    """프로그램 문자열 한 덩이(00 까지) → 번역 단위 [(주소, 바이트)]. 제어 바이트(00~1F)에서 끊은 조각마다
    끝에서부터 글자를 읽어(끝은 늘 글자 경계) 글자가 아닌 바이트에서 멈춘다. 앞뒤 공백과 한글 바로 앞에
    붙은 표의 숫자 바이트(반각, 예 'Y텐트', '.&3&8&어빈': % ^ 가 없고 영어 낱말이 아닌 것)는 뺀다. 한글이 있는 것만."""
    out = []
    pieces = []; st = 0
    for i, b in enumerate(raw + b'\0'):
        if b < 0x20:
            pieces.append((st, i)); st = i + 1
    for lo, hi in pieces:
        j = hi
        while j > lo:
            e = j
            while j > lo:
                n = _back(raw, j, lo)
                if not n: break
                j -= n
            seg = raw[j:e]; a = j
            m = re.match(rb'([ -~]+)[\xb0-\xc8]', seg)
            if m and not re.search(rb'[%^]', m.group(1)) and not re.fullmatch(rb' *[A-Za-z]{3,} *', m.group(1)):
                seg = seg[len(m.group(1)):]; a += len(m.group(1))
            k = len(seg) - len(seg.lstrip(b' ')); seg = seg[k:].rstrip(b' '); a += k
            if has_korean(seg): out.append((base + a, seg))
            if j == e: j -= 1          # 글자가 아닌 바이트 하나 건너뜀
    return sorted(out)
