#!/usr/bin/env python3
"""구4 DOS 씬 레코드(압축 해제본) 편집: NPC 추가, 초기화 스크립트 앞에 코드 끼우기, 타일 시트 추가.

씬 헤더 u16 (확인된 것):
  w[7]  초기화 스크립트 (여기서 op 1f <obj> 7f 로 오브젝트 숨김)
  w[10] 오브젝트표 (6바이트: x, y, z, u16 프레임|뱅크<<8, 플래그), w[11] = 개수+1
  w[12] 오브젝트별 u16 표 (자동 행동 스크립트, 0x8000 = 없음)
  w[13] 오브젝트별 대화 스크립트 u16 표
  w[14] 조사표 (8바이트: x, y, z, 플래그, 너비, 높이, u16 스크립트), w[15] = 개수. 주인공이 칸에 서서 조사하면 스크립트
  w[17] 이름표: 'DTnnnnn\\0' 뒤에 오브젝트 1번부터 이름\\0 (대화창 화자 이름)
  +0x2e 입구 기록들(14바이트, 첫 두 워드 = 타일 시트 목록·프레임표 포인터). 목록 = (슬롯, 개수, u16 리소스ID)... FF
모든 표·점프는 레코드 안 절대 오프셋이므로, 표를 늘릴 때는 레코드 끝으로 옮기고 포인터만 고친다.
텍스트: 0f ... 00, 01 = 줄바꿈, 02 = 페이지, cp949. 대화 스크립트 끝 = 10 00.
"""
import re, struct

TILE_SLOT_SAFE = 48   # 새 시트는 타일 슬롯 0~47 에만 (48~63 = 세그먼트 [0xb32], 메뉴·전투 때 교환 버퍼로 덮어써짐)
LANTERN_SLOTS = (116, 256)     # Lantern 묶음은 0~47 이 차면 여기에도 (구4_엔진 src/scene.h kSpriteBanks: 64~115 는 따라오는 사람)
HIDE = 0x80   # op 1d <obj> 80 = 플래그 |= 0x80 (숨김·비활성). op 1f <obj> 7f 는 반대로 보이게 함


CODE_RE = re.compile(r'\{([0-9a-fA-F]{2}(?:[ ,]+[0-9a-fA-F]{2})*)\}')


def enc_line(line):
    """한 줄 -> (바이트, 화면 폭). {14}·{06 5e} 처럼 중괄호 안 16진수는 특수 코드(색·이름 넣기 등) 바이트 그대로, 폭에는 안 셈."""
    out, width, p = bytearray(), 0, 0
    for m in CODE_RE.finditer(line):
        s = line[p:m.start()].encode('cp949')
        out += s
        width += len(TRAILER.sub(b'', s))
        code = bytes(int(x, 16) for x in re.split(r'[ ,]+', m.group(1)))
        if 0 in code or 1 in code or 2 in code:
            raise ValueError('특수 코드에 00·01·02 는 못 씀 (끝·줄바꿈·쪽바꿈은 pages 로): %s' % m.group(0))
        out += code
        p = m.end()
    s = line[p:].encode('cp949')
    out += s
    width += len(TRAILER.sub(b'', s))
    if '{' in line[p:] or '}' in line[p:]:
        raise ValueError('중괄호는 특수 코드 {14} 처럼 16진수 두 자리만: %s' % line)
    return bytes(out), width


LINE_WIDTH = 56   # 엔진 텍스트 출력(cs:adaf)이 열 [0x881f] >= 0x38 이면 저절로 줄을 넘김 (원본에도 47~69바이트 줄이 있음)


def text_warnings(pages, max_lines=3):
    """pages 검사 -> 경고 문자열 목록 (빌드는 막지 않음). 56바이트 넘는 줄 = 엔진이 자동 줄넘김, 한 쪽 max_lines 줄 넘음
    (책 = 원고 「特殊４行表示」라 4줄)."""
    out = []
    for pg in pages:
        lines = page_lines(pg)
        for line in lines:
            w = enc_line(line)[1]
            if w > LINE_WIDTH:
                out.append('줄이 %d바이트 — 대화창 폭(%d)을 넘어 엔진이 저절로 줄을 넘김: %s' % (w, LINE_WIDTH, line))
        if len(lines) > max_lines:
            out.append('한 쪽에 %d줄 — 한 쪽 %d줄로 맞춤, 쪽을 나눌 것: %s' % (len(lines), max_lines, ' / '.join(lines)))
    return out


def enc_text(pages):
    """pages = [[줄, 줄...], ...] -> 0f ... 00.  줄 안의 {14} 등은 특수 코드 (enc_line).
    Lantern 빌드의 글 키(0c <키>, 쪽 끝마다 붙음)는 한 텍스트에 첫 것만, 맨 끝에 (텍스트의 키 = 첫 쪽의 키)."""
    out = bytearray(b'\x0f')
    for pi, lines in enumerate(pages):
        if pi:
            out.append(0x02)
        for li, line in enumerate(lines):
            if li:
                out.append(0x01)
            out += enc_line(line)[0]
    out.append(0)
    m = TRAILER.search(out)
    if m:
        out = TRAILER.sub(b'', out[:-1]) + m.group() + b'\0'
    return bytes(out)


# ---- Lantern 글 키 ----
# Lantern 빌드(ed4mm build --lantern)는 모드가 넣는 글마다 문자열 끝(00 앞)에 0c <키>(ASCII 21~7E)를 붙인다.
# Lantern 은 그 키로 언어 표의 글을 찾고 0c <키> 는 보이지 않는다. 원작 글에는 0c 바이트가 없다. DOS 빌드는 붙이지 않는다.
TRAILER = re.compile(rb'\x0c[\x21-\x7e]*')


def trailer(key):
    return b'\x0c' + key.encode('ascii')


def keyed(text_op, key):
    """텍스트 명령(0f ... 00) 끝에 키를 붙임 — 이미 키가 있으면 그대로."""
    if b'\x0c' in text_op:
        return bytes(text_op)
    return bytes(text_op[:-1]) + trailer(key) + b'\x00'


def keyed_as(text, key):
    """[[text]] 가 바꾼 글: 첫 키 자리표 "=" 를 바꾸는 원래 글의 키로."""
    m = TRAILER.search(text)
    if m and m.group() == b'\x0c=':
        return bytes(text[:m.start()]) + trailer(key) + bytes(text[m.end():])
    return bytes(text)


# 스크립트 명령의 인자 꼴 (Lantern lua/vm.lua FORMAT 과 같음): B 바이트, W 워드, O 오브젝트, V 값, E 식, J/C 주소,
# S/T 00 으로 끝나는 문자열, * 분기표, N 길이+데이터, X 6바이트, L 선택지(4바이트 + 문자열)
OP_FORMAT = {
    0x00: '', 0x01: 'EJ', 0x02: 'J', 0x03: 'E*', 0x04: 'E', 0x05: 'BE', 0x06: 'VE', 0x07: 'C', 0x08: 'V', 0x09: '',
    0x0a: 'V', 0x0b: 'V', 0x0c: '', 0x0d: '', 0x0e: 'C', 0x0f: 'T', 0x10: '', 0x11: '', 0x12: 'B', 0x13: 'B',
    0x14: 'BWBB', 0x15: 'S', 0x16: 'OB', 0x17: '', 0x18: '', 0x19: '', 0x1a: '', 0x1b: 'W', 0x1c: '', 0x1d: 'OB',
    0x1e: 'B', 0x1f: 'OB', 0x20: 'B', 0x21: 'C', 0x22: 'OB', 0x23: 'W', 0x24: 'WW', 0x25: 'WWW', 0x26: 'WWWW',
    0x27: 'B', 0x28: '', 0x29: '', 0x2a: '', 0x2b: '', 0x2c: 'B', 0x2d: '', 0x2e: 'OB', 0x2f: 'OWB', 0x30: 'O',
    0x31: '', 0x32: 'B', 0x33: 'OO', 0x34: '', 0x35: '', 0x36: 'VWWWW', 0x37: 'B', 0x38: '', 0x39: 'B', 0x3a: 'W',
    0x3b: 'L', 0x3c: 'B', 0x3d: 'B', 0x3e: 'B', 0x3f: 'B', 0x40: 'V', 0x41: 'V', 0x42: 'B', 0x43: 'BB', 0x44: 'BB',
    0x45: '', 0x46: 'W', 0x47: 'B', 0x48: 'N', 0x49: 'WWW', 0x4a: '', 0x4b: 'B', 0x4c: 'B', 0x4d: '', 0x4e: 'B',
    0x4f: '', 0x50: 'W', 0x51: 'B', 0x52: 'OO', 0x53: 'B', 0x54: 'B', 0x55: 'B', 0x56: '', 0x57: '', 0x58: 'BS',
    0x59: '', 0x5a: 'B', 0x5b: 'O', 0x5f: 'W', 0x60: '', 0x61: 'B', 0x62: '', 0x63: 'BW', 0x64: 'WW', 0x65: 'OW',
    0x66: 'B', 0x67: 'WW', 0x68: 'V', 0x69: 'B', 0x6a: 'W', 0x6b: '', 0x6c: '', 0x6d: '', 0x6e: '', 0x6f: '',
    0x70: 'B', 0x71: 'W', 0x72: 'W', 0x73: 'B', 0x74: 'B', 0x75: 'X', 0x76: 'O', 0x77: 'W', 0x78: 'W', 0x79: 'B',
    0x7a: 'B', 0x7b: 'B', 0x7c: 'B', 0x7d: 'O', 0x7e: 'O', 0x7f: 'O', 0x80: 'O', 0x81: 'O', 0x82: 'O', 0x83: 'B',
    0x84: 'B', 0x85: 'B', 0x86: 'B', 0x87: 'B', 0x88: 'W', 0x89: 'B', 0x8a: 'B', 0x8b: 'W', 0x8c: 'W', 0x8d: '',
    0x8e: '', 0x8f: '',
}
EXPR_END = {0x60, 0x72, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x7a, 0x7c}
TEXT_OPS = (0x0f, 0x15, 0x58, 0x3b)      # 화면에 글을 내는 명령 (그 문자열에 키를 붙임)


def _skip_value(b, p):
    v = b[p]
    if v < 0x60:
        return p + 1
    if v < 0x80:
        raise ValueError('값 %02x' % v)
    return p + (2 if v < 0xe0 else 3)


def _skip_expr(b, p, ends):
    while True:
        v = b[p]
        if v == 0x7b:
            p = _skip_op(b, p + 1, ends)
        elif 0x60 <= v <= 0x7f:
            if v in (0x7d, 0x7e, 0x7f):
                raise ValueError('식 %02x' % v)
            p += 1
            if v in EXPR_END:
                return p
        else:
            p = _skip_value(b, p)


def _skip_op(b, p, ends):
    op = b[p]
    fmt = OP_FORMAT.get(op)
    if fmt is None:
        raise ValueError('명령 %02x' % op)
    p += 1
    for f in fmt:
        if f in 'BO':
            p += 1
        elif f in 'WJC':
            p += 2
        elif f == 'V':
            p = _skip_value(b, p)
        elif f == 'E':
            p = _skip_expr(b, p, ends)
        elif f == '*':
            n = b[p] | b[p + 1] << 8
            p += 2 + 4 * n + 2
        elif f in 'STL':
            if f == 'L':
                p += 4
            z = b.index(0, p)
            if op in TEXT_OPS and any(c >= 0x80 for c in b[p:z]):
                ends.append(z)
            p = z + 1
        elif f == 'N':
            p += 1 + b[p]
        elif f == 'X':
            p += 6
    return p


HEX_TOKEN = re.compile(r'\{@[A-Za-z_][A-Za-z0-9_]*\}|[0-9a-fA-F]{2}')


def key_code(code, next_key):
    """16진 스크립트 문자열({@라벨} = 2바이트)의 글 명령마다 문자열 끝에 키(next_key())를 붙인 16진 문자열.
    명령 단위로 끝까지 읽히지 않으면 (None, 이유)."""
    toks = HEX_TOKEN.findall(code)
    if HEX_TOKEN.sub('', code).strip(' ,\t\r\n'):
        return None, '16진·{@라벨} 이 아닌 것이 섞임'
    b, at = bytearray(), []
    for k, t in enumerate(toks):
        n = 2 if t.startswith('{') else 1
        b += bytes(n) if n == 2 else bytes([int(t, 16)])
        at += [k] * n
    ends, p = [], 0
    try:
        while p < len(b):
            p = _skip_op(b, p, ends)
    except (ValueError, IndexError) as e:
        return None, str(e) or '명령이 끝에서 잘림'
    if p != len(b):
        return None, '명령이 끝에서 잘림'
    if not ends:
        return code, None
    keys = [next_key() for _ in ends]
    for z, key in reversed(list(zip(ends, keys))):
        if key is None:
            continue
        k = at[z]
        toks[k:k] = trailer(key).hex(' ').split()
    return ' '.join(toks), None


def flat(b):
    """찾기 기준: 줄바꿈(01)·쪽바꿈(02)을 띄어쓰기로 (cp949 둘째 바이트는 0x41 이상이라 안전, 길이 같음)."""
    return bytes(b).replace(b'\x01', b' ').replace(b'\x02', b' ')


def find_texts(d, expect, a=0, b=None):
    """d[a:b] 에서 expect(cp949, 줄바꿈은 띄어쓰기로)가 든 텍스트 명령(0f ... 00)의 [시작, 끝+1) 목록."""
    b = len(d) if b is None else b
    hay = flat(d[:b])
    expect = expect.replace(b'\n', b' ')
    out, p = [], a
    while True:
        j = hay.find(expect, p, b)
        if j < 0:
            return out
        s = j
        while s > a and d[s] not in (0x0f, 0x00):
            s -= 1
        e = d.find(0, j)
        if d[s] == 0x0f and 0 <= e:
            if not out or out[-1][0] != s:
                out.append((s, e + 1))
        p = j + 1


def is_scene(d):
    """씬 레코드인가: 오브젝트 수(w11-1)가 그럴듯하고 이름표(w17)가 대문자 2자 + 숫자 5자로 시작
    (DT01010 마을, OP00001 오프닝, EN01100 엔딩, AR03000 필드, BS15000 던전 …)."""
    if len(d) < 0x30:
        return False
    w = lambda k: struct.unpack_from('<H', d, 2 * k)[0]
    o = w(17)
    return (0 <= w(11) - 1 <= 120 and o + 8 <= len(d) and 0x41 <= d[o] <= 0x5a and 0x41 <= d[o + 1] <= 0x5a
            and bytes(d[o + 2:o + 7]).isdigit())


class SpaceError(Exception):
    """장면 안 빈 칸 계산 오류 (매니저 버그) — 이대로 두면 표·블록이 지워진 장면이 나와 게임이 멈춤."""


class SceneEdit:
    def __init__(self, data, scene=True, movable=None):
        self.d = bytearray(data)
        self.holes = []
        self.scene = scene          # False = 씬이 아닌 레코드(이벤트 스크립트·책 등)
        self.movable = scene if movable is None else movable   # 대사를 레코드 끝으로 옮길 수 있나 (점프가 레코드 기준일 때만)
        self.text_changes = {}      # 텍스트 시작 -> {'orig','cur','back'}  ([[text]] 로 바꾼 대사)
        self.pager = None           # 대사 페이지: 바이트 -> 리소스 ID (새 레코드로 뺌). 장면이 한도를 넘을 때 빌더가 넣음
        self.keyed = None           # Lantern 빌드: 이 레코드의 이름("A#10"). 원래 대사를 블록으로 옮길 때 원래 자리 키를 붙임
        self._n0, self._marks0 = 0, set()   # 처음(고치기 전) 오브젝트 수·스크립트 경계 — 원래 오브젝트 대화 구간은 이것으로
        if scene:
            try:
                self._n0, self._marks0 = self.nobj, self._marks()
            except (struct.error, IndexError):
                pass

    def page_call(self, body):
        """body(스크립트 바이트)를 대사 페이지(새 보조 스크립트 레코드)로 빼고 장면에 남길 '5f <ID>' 반환.
        op 5f(cs:cfae): 레코드를 ds:93f8 에 불러 처음부터 실행, op 00 에서 돌아와 다음 바이트부터 계속 ([8872]·si 복원)."""
        return bytes([0x5f]) + struct.pack('<H', self.pager(resolve_face(body, 0) + b'\0'))   # 페이지 안 점프 = 페이지 시작 기준

    def w(self, i):
        return struct.unpack_from('<H', self.d, i * 2)[0]

    def setw(self, i, v):
        struct.pack_into('<H', self.d, i * 2, v)

    @property
    def nobj(self):
        return self.w(11) - 1

    def append(self, b):
        off = len(self.d)
        self.d += b
        return off

    # ---- 이름표 ----
    def names(self):
        o = self.w(17)
        parts, p = [], o
        for _ in range(self.nobj + 1):
            e = self.d.index(0, p)
            parts.append(bytes(self.d[p:e]))
            p = e + 1
        return parts                      # [DT코드, 이름1, 이름2, ...]

    # ---- 타일 시트 ----
    def entrances(self):
        """입구 기록 오프셋 목록. 헤더 +0x2e 부터 14바이트(w[1]!=0 이면 12바이트)씩,
        목록의 오프셋 = 그 입구로 들어올 때 쓰는 타일 시트 목록·프레임표 목록 포인터 두 워드.
        같은 입구의 x·y·z·방향·카메라(방)·범위는 그 포인터 바로 앞 10바이트(방 단위는 8바이트)
        (엔진 cs:c3a3, 입구 번호 ds:0x19). 기록은 가장 앞선 목록 위치 전까지."""
        if getattr(self, '_ents', None):
            return self._ents
        dx = 12 if self.w(1) else 14
        out, o, lim = [], 0x2e, len(self.d)
        while o < lim:
            if not all(0x2e <= p < len(self.d) for p in struct.unpack_from('<2H', self.d, o)):
                break       # 목록이 입구 기록 바로 뒤에 있지 않은 장면(모드가 만든 새 장면): 포인터가 레코드 밖이면 입구 끝
            out.append(o)
            lim = min(lim, *struct.unpack_from('<2H', self.d, o))
            o += dx
        self._ents = out
        return out

    def _read_list(self, o):
        out = []
        while self.d[o] != 0xff:
            out.append((self.d[o], self.d[o + 1], struct.unpack_from('<H', self.d, o + 2)[0]))
            o += 4
        return out

    def tile_list(self, entrance=0):
        return self._read_list(struct.unpack_from('<H', self.d, self.entrances()[entrance])[0])

    lantern = False         # Lantern 묶음을 만드는 중

    def sheet_bank(self, rid, count=3, which=0):
        """rid 시트의 슬롯. which=0 타일 시트 목록(슬롯 = 뱅크, 16타일), which=1 프레임표 목록(슬롯 = 프레임 8개).
        모든 입구 목록에 같은 슬롯으로 있어야 한다. 없으면 모든 목록에서 비어 있는 다음 슬롯에 추가
        (옛 목록 자리는 입구 기록과 겹칠 수 있어 재사용 안 함. 새 목록은 다른 빈 칸이 있으면 거기)."""
        ents = self.entrances()
        ptrs = sorted({struct.unpack_from('<H', self.d, e + 2 * which)[0] for e in ents})
        lists = {p: self._read_list(p) for p in ptrs}
        slots = {next((sl for sl, c, r in L if r == rid), None) for L in lists.values()}
        if len(slots) == 1 and None not in slots:
            return slots.pop()
        slot = max(sl + c for L in lists.values() for sl, c, r in L)
        if which == 1:
            assert slot + count <= 32, '프레임표 슬롯 부족'
        elif slot + count > TILE_SLOT_SAFE:
            # 타일 슬롯 48~63 은 세그먼트 [0xb32] = 메뉴·전투 때 백업·교환 버퍼(cs:626a·cs:660c)라 그림이 덮어써질
            # 일 것으로 추정해 피함 (게임에서 깨지는 것은 확인 안 됨) → 모든 입구 목록에서 비어 있는 48 아래 칸
            used = [(sl, sl + c) for L in lists.values() for sl, c, r in L if r != rid]
            slot = next((a for lo, hi in ((0, TILE_SLOT_SAFE),) + ((LANTERN_SLOTS,) if self.lantern else ()) for a in range(lo, hi - count + 1)
                         if all(a + count <= u or v <= a for u, v in used)), None)
            if slot is None:
                raise LookupError('타일 슬롯 0~47 에 빈 칸 %d개가 없음 (48 이상은 메뉴·전투 때 그림이 덮어써짐)' % count)
        newp = {}
        for p, L in lists.items():
            L = [e for e in L if e[2] != rid] + [(slot, count, rid)]
            newp[p] = self.alloc(b''.join(   # 빈 칸(다른 고침이 비운 자리)에 먼저, 없으면 끝
struct.pack('<BBH', *e) for e in L) + b'\xff')
        for e in ents:
            struct.pack_into('<H', self.d, e + 2 * which, newp[struct.unpack_from('<H', self.d, e + 2 * which)[0]])
        return slot

    def set_names(self, names):
        """이름표 통째로 바꿈 (names = [DT코드, 이름1, ...] 바이트). 옛 자리에 들어가면 제자리, 아니면 새 자리로 옮기고 w17 고침.
        반환 = (위치, 옮겼나)."""
        old = self.w(17)
        old_end = old + sum(len(x) + 1 for x in self.names())
        nm = b'\0'.join(names) + b'\0'
        if len(nm) <= old_end - old:
            self.d[old:old + len(nm)] = nm
            self.d[old + len(nm):old_end] = bytes(old_end - old - len(nm))
            return old, False
        self.free(old, old_end)
        at = self.alloc(nm)
        self.setw(17, at)
        return at, True

    # ---- 빈 공간 ----
    def free(self, a, b):
        """[a, b) 를 빈 칸으로. 레코드 끝이면 잘라 냄 (끝에 붙은 빈 칸도 같이)."""
        if b <= a:
            return
        self._unclaim(a, b)
        if b >= len(self.d):
            del self.d[a:]
            while True:
                tail = next((h for h in self.holes if h[1] >= len(self.d) and h[0] < len(self.d)), None)
                if not tail:
                    break
                del self.d[tail[0]:]
                self.holes.remove(tail)
            self.holes = [h for h in self.holes if h[0] < len(self.d)]
            return
        self.d[a:b] = bytes(b - a)
        for h in [h for h in self.holes if h[0] <= b and a <= h[1]]:     # 겹치거나 붙은 빈 칸은 하나로
            a, b = min(a, h[0]), max(b, h[1])
            self.holes.remove(h)
        self.holes = [h for h in self.holes if h[0] < h[1]]
        self.holes.append([a, b])

    def _unclaim(self, a, b):
        """free 전에: [a, b) 가 alloc 으로 놓은 것과 겹치면 그 안쪽을 비우는 경우만 허용 (다른 것이 들어온 자리를 또 비우면
        그 표·블록이 0 으로 지워져 게임이 멈춤 — 예: 대사 페이지로 뺀 [[text]] 자리를 [[talk]] 가 다시 비울 때 들어와 있던 NPC 표)."""
        keep = []
        for r in getattr(self, 'claims', []):
            if r[1] <= a or b <= r[0]:
                keep.append(r)
            elif r[0] <= a and b <= r[1]:      # 놓은 것의 일부(또는 전체)를 비움 — 예: [[npc]] 대사 안을 [[talk]] 가 고침
                keep += [x for x in ((r[0], a), (b, r[1])) if x[0] < x[1]]
            else:
                raise SpaceError('장면 안 빈 칸 계산이 어긋남: [%#x, %#x) 를 비우려는데 [%#x, %#x) 에 이미 다른 것이 있음'
                                     % (a, b, r[0], r[1]))
        self.claims = keep

    def alloc(self, b):
        """옮기고 남은 옛 표 자리에 먼저 넣고, 안 맞으면 레코드 끝에 붙인다."""
        off = None
        for h in sorted(self.holes, key=lambda h: h[1] - h[0]):
            if h[1] - h[0] >= len(b):
                off = h[0]
                self.d[off:off + len(b)] = b
                h[0] += len(b)
                break
        if off is None:
            off = self.append(b)
        if len(b):
            if not hasattr(self, 'claims'):
                self.claims = []
            self.claims.append((off, off + len(b)))
        return off

    # ---- NPC ----
    def place(self, fn):
        """fn(시작 오프셋) -> 바이트 (길이는 시작과 무관) 를 빈 칸(alloc 과 같은 고르기)이나 끝에 놓음. 반환 = 시작."""
        size = len(fn(0, strict=False) if getattr(fn, 'labels', None) is not None else fn(0))
        hole = next((h for h in sorted(self.holes, key=lambda h: h[1] - h[0]) if h[1] - h[0] >= size), None)
        at = hole[0] if hole else len(self.d)
        b = fn(at)
        assert len(b) == size and self.alloc(b) == at
        return at

    def add_npcs(self, npcs, hide_fn=None):
        """npcs = [dict(x,y,z,frame,bank,name,talk,flag[,thread])], talk = 화자 뒤 텍스트 바이트 (None = 대화 없음, 대화표 0 —
        원본 D#34 파티원 오브젝트 8~10 꼴), thread = fn(시작) -> 자동 행동 스크립트 (장면 안에 놓고 w12 표에; hook_body 꼴).
        표 4개(오브젝트·자동행동·대화·이름)를 한 번에 늘리고, 옛 표 자리는 재사용한다.
        hide_fn(새 번호 목록) -> 초기화 앞에 넣을 코드 생성 함수. 새 번호 목록 반환."""
        n = self.nobj
        ks = list(range(n + 1, n + 1 + len(npcs)))
        names = self.names()
        old_names_end = self.w(17) + sum(len(x) + 1 for x in names)
        objs = bytes(self.d[self.w(10):self.w(10) + 6 * n])
        t12 = bytes(self.d[self.w(12):self.w(12) + 2 * n])
        t13 = list(struct.unpack_from('<%dH' % n, self.d, self.w(13)))
        self.free(self.w(10), self.w(10) + 6 * n)
        self.free(self.w(12), self.w(12) + 2 * n)
        self.free(self.w(13), self.w(13) + 2 * n)
        self.free(self.w(17), old_names_end)
        for k, p in zip(ks, npcs):
            objs += struct.pack('<BBBHB', p['x'], p['y'], p['z'], p['frame'] | p['bank'] << 8, p.get('flag', 1))
            t12 += struct.pack('<H', 0x8000)
            names.append(p['name'].encode('cp949'))
        if self.pager:
            # inline = [[talk]] 가 고칠 자리 대사: 장면에 둠 (고친 대사는 append_talk 가 페이지로 뺌)
            scripts = [None if p['talk'] is None else
                       bytes([0x12, k]) + (p['talk'] if p.get('inline') else self.page_call(p['talk'])) + b'\x10\x00'
                       for k, p in zip(ks, npcs)]
        else:
            scripts = [bytes([0x12, k]) + p['talk'] + b'\x10\x00' if p['talk'] is not None else None for k, p in zip(ks, npcs)]
        nm = b'\0'.join(names) + b'\0'
        addr = {}
        blocks = [('names', nm), ('objs', objs)] + [('s%d' % j, b) for j, b in enumerate(scripts) if b is not None]
        blocks.sort(key=lambda e: -len(e[1]))
        for key, b in blocks:
            addr[key] = self.alloc(b)
        t13 = t13[:n] + [addr['s%d' % j] if b is not None else 0 for j, b in enumerate(scripts)]
        t12 = bytearray(t12)
        for j, p in enumerate(npcs):
            if p.get('thread'):
                struct.pack_into('<H', t12, 2 * (n + j), self.place(p['thread']))
                if p.get('on_thread'):
                    p['on_thread'](p['thread'])
        t12 = bytes(t12)
        t13b = struct.pack('<%dH' % len(t13), *t13)
        self.setw(10, addr['objs'])
        self.setw(12, self.alloc(t12))
        self.setw(13, self.alloc(t13b))
        self.setw(17, addr['names'])
        self.setw(11, n + len(npcs) + 1)
        if hide_fn:
            self.prepend_init(hide_fn(ks))
        return ks

    # ---- 조사표 ----
    @property
    def tsz(self):
        """조사표 항목 크기: 방 단위 장면(헤더 w1≠0)은 앞에 방 x·방 y 2바이트(비트 80 = 아무 방)가 붙어 10바이트 (엔진 cs:c782, 방 = ds:6·ds:7)."""
        return 10 if self.w(1) else 8

    def touches(self):
        """조사표 항목 [(x, y, z, 플래그, 너비, 높이, 스크립트)] (방 단위 장면도 방 2바이트 뒤 8바이트만, 방은 touch_rooms)."""
        t, n, z = self.w(14), self.w(15), self.tsz
        if not n or t + z * n > len(self.d):
            return []
        return [struct.unpack_from('<6BH', self.d, t + z * k + z - 8) for k in range(n)]

    def touch_rooms(self):
        """조사표 항목별 (방 x, 방 y) — 방 단위 장면이 아니면 (0x80, 0x80)."""
        t, n, z = self.w(14), self.w(15), self.tsz
        if not n or t + z * n > len(self.d):
            return []
        return [tuple(self.d[t + z * k:t + z * k + 2]) if z == 10 else (0x80, 0x80) for k in range(n)]

    def touch_scripts(self):
        return [e[6] for e in self.touches()]

    def add_touches(self, items):
        """items = [dict(x,y,z,flags,w,h,sub,cond[,chain])] — sub = 조사하면 보일 스크립트 바이트(끝 10 00 은 여기서 붙임), cond = 식(없으면 b'').
        스크립트 = [01 <cond> 60 <끝>] 0e <sub 자리> 28 00 <sub> 10 00  (원본 A#16 책장 0x2f3 → 0x1bc8 꼴. op 0e = 대화창 열고 그 자리로 점프).
        chain = 원본 항목 스크립트 V: [01 <cond> 60 V] 0e <sub 자리> 02 V <sub> 10 00 (대사 뒤 원본 동작, 예: 문 열기).
        칸·방향이 그 원본 항목과 같으면 그 항목의 스크립트만 바꿈(원본 항목 번호가 그대로), 다르면 표 맨 앞에 넣음.
        대사 페이지면 sub 자리 = 5f <페이지> 10 00. 표는 늘려서 빈 칸·끝으로 옮기고 w14·w15 고침. → [(번호, 스크립트 위치)]."""
        n, tsz = self.w(15), self.tsz
        old = bytes(self.d[self.w(14):self.w(14) + tsz * n]) if n else b''
        front, out = [], []         # out: ('앞'·'제자리'·'뒤', 그 안의 번호, 스크립트 위치)
        def put(ent, chain, at):
            nonlocal old
            if chain is None:
                old += ent
                out.append(('뒤', len(old) // tsz - 1, at))
                return
            same = ent[:-2] + struct.pack('<H', chain)
            k = next((k for k in range(n) if old[k * tsz:(k + 1) * tsz] == same), None)
            if k is None:
                front.append(ent)
                out.append(('앞', len(front) - 1, at))
            else:
                old = old[:k * tsz] + ent + old[(k + 1) * tsz:]
                out.append(('제자리', k, at))
        pre = lambda it: bytes(it.get('room') or (0x80, 0x80)) if tsz == 10 else b''     # 방 단위 장면: 방 x·방 y (80 = 아무 방)
        for it in items:
            fn = it['sub'] if callable(it['sub']) else None     # fn(sub 위치) -> 바이트: 절대 주소가 든 블록 (hook body), 페이지로 안 뺌
            if fn is None and (not self.pager or it.get('nowin')) and FACE_HERO.search(bytes(it['sub'])):
                fn = lambda a, raw=bytes(it['sub']): resolve_face(raw, a)     # face = "주인공" 자리표를 놓일 자리 기준으로 펼침
            sub = fn(0) if fn else (self.page_call(it['sub']) if self.pager and not it.get('nowin') else it['sub'])
            cond = it.get('cond') or b''
            chain = it.get('chain')     # 원본 조사 항목 스크립트: 그 항목 앞에서 잡고, 조건이 안 맞으면 그리로, 맞으면 대사 뒤 그리로 (원본 동작 유지)
            if it.get('nowin'):
                # 대사 없이 code 만: 대화창(0e) 없이 바로 (원본 J#56 조사 스크립트 @0x1b6·0x1ce 꼴 = … 00)
                #   [01 <cond> 60 E] <sub> E: 00   /  chain: [01 <cond> 60 V] <sub> 02 V  /  instead: [01 <cond> 60 V] <sub> 00
                size = (len(cond) + 4 if cond else 0) + len(sub) + (3 if chain is not None and not it.get('instead') else 1)
                hole = next((h for h in sorted(self.holes, key=lambda h: h[1] - h[0]) if h[1] - h[0] >= size), None)
                at = hole[0] if hole else len(self.d)
                tgt = chain if chain is not None else at + size - 1
                head = (bytes([0x01]) + cond + bytes([0x60]) + struct.pack('<H', tgt)) if cond else b''
                sub = fn(at + len(head)) if fn else sub
                tail = (bytes([0x02]) + struct.pack('<H', chain)) if chain is not None and not it.get('instead') else bytes([0x00])
                b = head + sub + tail
                assert len(b) == size and self.alloc(b) == at
                ent = pre(it) + struct.pack('<6BH', it['x'], it['y'], it['z'], it['flags'], it['w'], it['h'], at)
                put(ent, chain, at)
                continue
            size = (len(cond) + 4 if cond else 0) + 5 + len(sub) + 2 + (1 if chain is not None and not it.get('instead') else 0)
            hole = next((h for h in sorted(self.holes, key=lambda h: h[1] - h[0]) if h[1] - h[0] >= size), None)
            at = hole[0] if hole else len(self.d)
            if chain is not None and it.get('instead'):     # 대신: 조건이 거짓일 때만 원본 V 로, 맞으면 우리 스크립트만 (끝에 원본으로 안 감)
                head = (bytes([0x01]) + cond + bytes([0x60]) + struct.pack('<H', chain)) if cond else b''
                subat = at + len(head) + 5
                sub = fn(subat) if fn else sub
                b = head + bytes([0x0e]) + struct.pack('<H', subat) + bytes([0x28, 0x00]) + sub + bytes([0x10, 0x00])
            elif chain is not None:
                head = (bytes([0x01]) + cond + bytes([0x60]) + struct.pack('<H', chain)) if cond else b''
                subat = at + len(head) + 6
                sub = fn(subat) if fn else sub
                b = head + bytes([0x0e]) + struct.pack('<H', subat) + b'\x02' + struct.pack('<H', chain) + sub + b'\x10\x00'
            else:
                head = (bytes([0x01]) + cond + bytes([0x60]) + struct.pack('<H', at + len(cond) + 4 + 4)) if cond else b''
                subat = at + len(head) + 5
                sub = fn(subat) if fn else sub
                b = head + bytes([0x0e]) + struct.pack('<H', subat) + b'\x28\x00' + sub + b'\x10\x00'
            assert len(b) == size and self.alloc(b) == at
            ent = pre(it) + struct.pack('<6BH', it['x'], it['y'], it['z'], it['flags'], it['w'], it['h'], at)
            put(ent, chain, at)
        out = [(i if how == '앞' else i + len(front), a) for how, i, a in out]   # 앞에 넣은 항목 = 0번부터, 나머지는 뒤로 밀림
        table = b''.join(front) + old
        if n:
            self.free(self.w(14), self.w(14) + tsz * n)
        self.setw(14, self.alloc(table))
        self.setw(15, len(table) // tsz)
        return out

    # ---- 기존 NPC 대사 덧붙이기 ----
    def talk_region(self, obj):
        """obj 의 대화 스크립트 구간 [시작, 다음 스크립트 시작). 다음 시작 = 헤더·표들이 가리키는 더 뒤의 위치 중 가장 가까운 것.
        씬이 아닌 레코드(보조 스크립트)는 레코드 전체."""
        if not self.scene:
            return 0, len(self.d)
        start = struct.unpack_from('<H', self.d, self.w(13) + 2 * (obj - 1))[0]
        # 원래 오브젝트는 고치기 전 경계로: 앞서 비운 칸(줄어든 대사 등)에 새로 놓인 스크립트·표가 구간을 끊지 않게
        marks = self._marks0 if obj <= self._n0 else self._marks()
        later = [m for m in marks if start < m < len(self.d)]
        return start, (min(later) if later else len(self.d))

    def _marks(self):
        """스크립트·표 시작 위치들 (헤더·자동행동표·대화표·조사표). 리소스 번호 워드(w8 등)는 뺌."""
        n = self.nobj
        t13 = struct.unpack_from('<%dH' % n, self.d, self.w(13))
        t12 = struct.unpack_from('<%dH' % n, self.d, self.w(12))
        marks = set(t13) | {v for v in t12 if v != 0x8000}
        marks |= {self.w(7), self.w(9), self.w(10), self.w(12), self.w(13), self.w(17)}
        return marks | set(self.touch_scripts()) | {a for a, _ in getattr(self, 'hook_blks', [])}

    def region(self, obj):
        """obj 대화 구간, obj = None 이면 레코드 전체 (장면 이벤트 스크립트 안 대사)."""
        return (0, len(self.d)) if obj is None else self.talk_region(obj)

    def _made(self):
        """매니저가 만든 자리(대사 덧붙이기 블록, [[text]] 로 옮긴 대사) — 레코드 전체에서 찾을 때 빼야 함 (원래 대사 사본이 들어 있음)."""
        out = [tp['blk'] for tp in getattr(self, 'talk_patches', {}).values() if tp.get('blk')]
        out += [tc['dead'] for tc in self.text_changes.values() if tc.get('dead')]
        out += [r for tc in self.text_changes.values() for r in tc.get('dead_more') or []]
        out += list(getattr(self, 'hook_blks', []))
        return out

    def find_text(self, obj, expect):
        """obj 대화 구간(None = 레코드 전체)에서 expect(cp949 바이트)가 든 텍스트 명령(0f ... 00)의 [시작, 끝+1) 목록."""
        a, b = self.region(obj)
        made = self._made() if obj is None or obj > self._n0 else []      # 새 오브젝트의 구간은 레코드 끝까지일 수 있어 다른 대사의 블록이 듦
        out = [h for h in find_texts(self.d, expect, a, b) if h[0] not in self.text_changes
               and not any(u <= h[0] < v for u, v in made)]
        # [[text]] 로 바꾼 대사: 원래 글귀나 바뀐 글귀 어느 쪽으로도 찾음 (옮겨진 대사는 구간 밖에 있음)
        x = expect.replace(b'\n', b' ')
        for s, tc in self.text_changes.items():
            if a <= s < b and (x in flat(tc['orig']) or x in flat(tc['cur'])):
                out.append((s, None))
        return sorted(out)

    def text_body(self, s, e):
        """대사 s 의 지금 텍스트 바이트와 그 뒤 이어질 위치. [[text]] 로 바뀐 것이면 바뀐 텍스트."""
        tc = self.text_changes.get(s)
        if tc:
            return tc['cur'], tc['back']
        return bytes(self.d[s:e]), e

    def replace_text(self, s, e, new):
        """텍스트 명령 d[s:e] 를 new(0f ... 00)로 바꾼다. 반환 = 방식 문자열.
        같은 길이 = 그대로 덮음 / 3바이트 이상 짧음 = 덮고 뒤에 02 <원래 끝> (남는 칸은 00) /
        1~2바이트 짧음 = 끝에 띄어쓰기 / 길면 = 씬 레코드만: 레코드 끝(또는 빈 칸)에 새 텍스트 + 02 <원래 끝>, 원래 자리 = 02 <새 자리>."""
        orig = bytes(self.d[s:e])
        diff = len(orig) - len(new)
        last = new[:-1].replace(b'\x02', b'\x01').split(b'\x01')[-1]
        if 0 < diff < 3 and len(last) + diff <= LINE_WIDTH:
            new = new[:-1] + b' ' * diff + b'\x00'
            diff = 0
        if diff == 0:
            self.d[s:e] = new
            how, cur, back = '제자리', new, e
        elif diff >= 3:
            j = s + len(new)
            self.d[s:j] = new
            self.d[j:j + 3] = bytes([0x02]) + struct.pack('<H', e)
            self.free(j + 3, e)
            how, cur, back = '제자리(줄어듦)', new, j
        else:
            if self.pager and e - s >= 6:
                call = self.page_call(new)
                self.d[s:s + 6] = call + bytes([0x02]) + struct.pack('<H', e)
                self.d[s + 6:e] = bytes(e - s - 6)
                self.free(s + 6, e)
                # dead = 나중에 [[talk]] 가 이 자리를 블록 점프로 덮을 때 비울 곳. s+6~e 는 이미 비웠고 다른 것이 들어왔을 수 있음
                self.text_changes[s] = {'orig': orig, 'cur': new, 'back': e, 'dead': (s + 3, s + 6), 'call': call}
                return '대사 페이지로 뺌'
            cut = max((b for b in text_op_starts(new) if 0 < b <= e - s - 3), default=0) if self.movable else 0
            if cut:     # 화자 바꿔 끊은 대사: 앞부분은 제자리, 남는 뒷부분만 옮김 (점프 2개 = 6바이트만 더 듦)
                rest = new[cut:]
                at = self.alloc(rest + bytes([0x02]) + struct.pack('<H', e))
                self.d[s:s + cut] = new[:cut]
                self.d[s + cut:s + cut + 3] = bytes([0x02]) + struct.pack('<H', at)
                self.d[s + cut + 3:e] = bytes(e - s - cut - 3)
                self.free(s + cut + 3, e)
                self.text_changes[s] = {'orig': orig, 'cur': new, 'back': e, 'dead': (s + 3, s + cut + 3),
                                        'dead_more': [(at, at + len(rest) + 3)]}
                return '앞 %d바이트 제자리 + 뒤 옮김(+%d바이트)' % (cut, len(rest) + 3)
            if not self.movable:
                raise LookupError('읽는 방식을 모르는 레코드라 대사를 늘릴 수 없음 (원래 %d바이트, 새 %d바이트 — %d바이트 줄여야 함)'
                                  % (len(orig), len(new), -diff))
            at = self.alloc(new + bytes([0x02]) + struct.pack('<H', e))
            self.d[s:s + 3] = bytes([0x02]) + struct.pack('<H', at)
            self.d[s + 3:e] = bytes(e - s - 3)
            self.free(s + 3, e)
            how, cur, back = '옮김(+%d바이트)' % (len(new) + 3), new, e
            self.text_changes[s] = {'orig': orig, 'cur': cur, 'back': back, 'dead': (at, at + len(new) + 3)}
            return how
        self.text_changes[s] = {'orig': orig, 'cur': cur, 'back': back, 'dead': (s + 3, back)}
        return how

    def splice_text(self, s, e, pages, orig_spk):
        """[[text]] 가 원래 쪽은 그대로 두고 사이에 다른 화자 쪽만 끼운 경우: 원래 텍스트는 제자리에 두고 끼운 쪽만 블록으로.
        pages = 정규화된 [{speaker, lines, face...}] (원래 화자 쪽 = speaker 가 orig_spk 이고 face 없음).
        끼우는 자리(원래 쪽 k 와 k+1 사이의 02)에서: 쪽 k 끝 4바이트 이상(글자 단위)을 블록으로 복사하고 그 자리에 00 02 <블록>,
        쪽 사이 02 를 0f 로 → 블록 = 0f <쪽 k 끝> 00 + 끼운 쪽들(11 화자 0f ... 00) + 11 <원래 화자> + 02 <0f 자리>.
        0f 는 창이 열려 있으면 커서 자리에서 이어 찍음(cs:ad22, [8820] 비트0) → 쪽 k 는 한 쪽으로 보이고, 11 뒤 0f 는 새 쪽.
        맨 앞에 끼우기 = 0f 자리에 02 <블록>, 쪽 0 앞 3바이트 이상 복사; 맨 끝 = 00 자리 앞에 00 02 <블록>, 블록 끝은 02 <e>.
        안 되는 모양(원래 쪽을 고침·순서 바꿈·쪽이 너무 짧음)이면 None."""
        orig = bytes(self.d[s:e])
        if orig[0] != 0x0f or orig[-1] != 0 or not self.movable or self.keyed:
            return None         # Lantern 빌드: 원래 쪽 조각을 블록으로 떼지 않음 (글 하나를 한 키로)
        body = orig[1:-1]
        if 0 in body:
            return None
        opages = body.split(b'\x02')
        # 새 쪽 -> (원래 쪽 번호 | None)
        groups, cur, k = {}, [], 0      # groups[j] = 원래 쪽 j 뒤(-1 = 맨 앞)에 끼울 쪽들
        for pg in pages:
            mine = pg.get('speaker') == orig_spk and set(pg) <= {'speaker', 'lines'} and pg.get('lines')
            if mine and k < len(opages) and enc_text([pg['lines']])[1:-1] == opages[k]:
                if cur:
                    groups[k - 1] = cur
                cur, k = [], k + 1
            else:
                cur.append(pg)
        if k != len(opages):
            return None
        if cur:
            groups[k - 1] = cur
        if not groups:
            return None

        def chars(b):          # 글자 경계 (cp949 두 바이트, 그 밖 한 바이트)
            out, i = [0], 0
            while i < len(b):
                i += 2 if b[i] >= 0x81 and i + 1 < len(b) else 1
                out.append(i)
            return out
        starts = [1]
        for pb in opages[:-1]:
            starts.append(starts[-1] + len(pb) + 1)
        plan = []
        for j, ins in sorted(groups.items()):
            code = enc_pages(orig_spk, ins, head=True)
            if j < 0:               # 맨 앞: 0f P0[:h] 를 블록 뒤로, 0f 를 P0[h-1] 자리(= s+h)에
                h = next((c for c in chars(opages[0]) if c >= 3), None)
                if h is None or h >= len(opages[0]):
                    return None
                code = enc_pages(orig_spk, ins, head=False)
                if code[:1] != b'\x0f' and code[:1] not in (b'\x12', b'\x13', b'\x15'):
                    return None
                plan.append((s, 3, code + bytes([0x11]) + speaker_op(orig_spk) + b'\x0f' + opages[0][:h] + b'\x00', s + h, [(s + h, 0x0f)]))
                continue
            pb, q = opages[j], starts[j] + len(opages[j])     # q = 쪽 j 끝 (02 또는 00 자리, 레코드 기준 s+q)
            last = j == len(opages) - 1
            need = 3 if last else 4
            cs = [len(pb) - c for c in chars(pb)]
            t = next((x for x in sorted(cs) if x >= need), None)
            if t is None or t >= len(pb):
                return None
            tail = pb[len(pb) - t:]
            back = e if last else s + q
            fix = [] if last else [(s + q, 0x0f)]
            plan.append((s + q - t, 4, b'\x0f' + tail + b'\x00' + code + (b'' if last else bytes([0x11]) + speaker_op(orig_spk)), back, fix))
        more = []
        for at0, n, blk, back, fix in plan:
            at = self.alloc(blk + bytes([0x02]) + struct.pack('<H', back))
            more.append((at, at + len(blk) + 3))
            jmp = bytes([0x02]) + struct.pack('<H', at)
            self.d[at0:at0 + n] = (jmp if n == 3 else b'\x00' + jmp)
            for pos, v in fix:
                self.d[pos] = v
        new = enc_pages(orig_spk, pages, head=False)
        self.text_changes[s] = {'orig': orig, 'cur': new, 'back': e, 'dead': (s + 3, e), 'dead_more': more}
        return '원래 쪽 제자리 + 끼운 곳 %d군데 블록(+%d바이트)' % (len(plan), sum(b - a for a, b in more))

    def local_flags_used(self):
        """이 장면이 쓰는 장면 임시 플래그(0~0x2F) 추정. 엔진은 장면에 들어올 때(cs:c3e3) ds:0x430~0x435 =
        플래그 0~47 을 0으로 지움 → 같은 장면 안에서만 기억하는 플래그. 0b n(세움)·0a n(지움)·'n 61'(검사) 바이트를 넉넉히 셈.
        같은 6바이트를 바이트 변수로도 씀(식의 메모리 값 84 3x / a4 3x, op 3b 가 [0x430+i]에 씀; 특히 0x435).
        그런 바이트가 이 장면에 보이면 그 바이트의 플래그 8개는 통째로 피한다 (예: 0x2F = 0x435 비트7 을 세우면 조작 불능)."""
        used = set(getattr(self, 'my_flags', set()))
        d = self.d
        for n in range(0x30):
            if bytes([0x0b, n]) in d or bytes([0x0a, n]) in d or bytes([n, 0x61]) in d:
                used.add(n)
        for byte in range(6):
            if bytes([0x84, 0x30 + byte]) in d or bytes([0xa4, 0x30 + byte]) in d or bytes([0x3b, byte]) in d:
                used |= set(range(byte * 8, byte * 8 + 8))
        return used

    def alloc_local_flag(self, more=()):
        """장면 임시 플래그 하나 배정. more = 함께 피할 레코드들. peer_keys/peer_edit 가 있으면(보조 스크립트 ↔ 부르는 장면) 그쪽에서 쓰는 것도 피하고 그쪽에도 표시."""
        keys = list(getattr(self, 'peer_keys', ()))
        for k in more:                      # 그 레코드와, 그것을 함께 쓰는 장면들
            keys += [k] + list(getattr(self.peer_edit(k), 'peer_keys', ()))
        peers = [p for p in map(self.peer_edit, dict.fromkeys(keys)) if p is not self]
        used = set(self.local_flags_used())
        for p in peers:
            used |= p.local_flags_used()
        free = [n for n in range(0x27, 0x0f, -1) if n not in used]   # 0x432~0x434 바이트 쪽만 (0x430·0x431·0x435 는 원본이 많이 씀)
        if getattr(self, 'lantern', False):
            free += [n for n in LOCAL_LANTERN if n not in used]
        if not free:
            raise LookupError('이 장면(과 함께 도는 장면·보조 스크립트)에 남은 장면 임시 플래그가 없음')
        for x in [self] + peers:
            if not hasattr(x, 'my_flags'):
                x.my_flags = set()
            x.my_flags.add(free[0])
        return free[0]

    def text_prefix(self, s):
        """텍스트 s 바로 앞에 붙은 화자·방향 명령(12 k / 13 c / 15 00 / 16 o d [09]) 바이트 — 뒤에서부터 어림으로 읽음."""
        p, d = s, self.d
        for _ in range(4):
            if p >= 4 and d[p - 4] == 0x16 and d[p - 1] == 0x09:
                p -= 4
            elif p >= 3 and d[p - 3] == 0x16:
                p -= 3
            elif p >= 2 and d[p - 2] in (0x12, 0x13):
                p -= 2
            elif p >= 2 and d[p - 2] == 0x15 and d[p - 1] == 0x00:
                p -= 2
            else:
                break
        return bytes(d[p:s])

    def append_talk(self, obj, expect, code=None, instead=None, repeat=False, again=None, before=None, at=None):
        """expect 가 든 대사(텍스트 명령 0f..00)를 고친다. at = 그 대사의 원본 자리(주면 찾지 않고 그 대사, expect 는 확인만).
        code    = 그 대사 바로 뒤에 덧붙일 코드 함수(시작 오프셋 -> 바이트, talk_code 참고)
        instead = (텍스트 바이트, 조건 식 바이트 또는 b'') : 조건이 맞으면 원래 대사 대신 이것 (mode = "replace")
        repeat  = True 이면 instead 는 "같은 장면에서 두 번째로 올 때" 조건이 더해짐 (장면 임시 플래그, mode = "repeat")
        again   = replace 와 함께: 같은 장면에서 그 대신 대사를 한 번 본 뒤에는 이 텍스트 (pages_repeat). 대신 대사 앞에 0b G,
                  검사 순서 = again(G 61 & 조건) → replace → repeat(원래 대사 두 번째)
        원래 텍스트 명령 첫 3바이트를 점프(02 u16)로 바꾸고, 옮긴 블록으로 보낸다:
          [대신 대사마다: 01 <조건> 60 다음 / 텍스트 / 02 복귀 / 다음:]  [repeat 있으면 0b F]  원래 텍스트 / 덧붙인 코드들 / 02 복귀
        같은 대사를 또 고치면 블록을 새로 만든다. 반환: (텍스트 시작, 이 대사에 붙은 고침 수)"""
        if not hasattr(self, 'talk_patches'):
            self.talk_patches = {}
        key = None
        for s, tp in self.talk_patches.items():
            tc = self.text_changes.get(s, {})
            names = flat(tp['orig']) + b'|' + flat(tc.get('orig', b'')) + b'|' + flat(tc.get('cur', b''))
            if s == at if at is not None else expect.replace(b'\n', b' ') in names and s in range(*self.region(obj)):
                key = s
        if key is None:
            hits = self.find_text(obj, expect) if at is None else [h for h in find_texts(self.d, expect) if h[0] == at and at not in self.text_changes] or \
                ([(at, None)] if at in self.text_changes else [])
            if not hits:
                raise LookupError('원래 대사에서 "%s"를 못 찾음' % expect.decode('cp949', 'replace'))
            if len(hits) > 1:
                raise LookupError('"%s"가 든 대사가 %d곳 — 더 긴 글귀로 지정해야 함' % (expect.decode('cp949', 'replace'), len(hits)))
            s, e = hits[0]
            if e is not None and e - s < 3:
                raise LookupError('대사가 너무 짧아 고칠 수 없음')
            body, back = self.text_body(s, e)
            tc = self.text_changes.get(s)
            if self.keyed and not tc:
                body = keyed(body, '%s@%04x' % (self.keyed, s))     # 옮겨도 원래 자리의 글
            if tc and tc.get('call'):
                body = tc['call']       # [[text]] 를 대사 페이지로 뺀 대사: 블록에도 페이지 호출만
            dead = tc['dead'] if tc else (s + 3, e)
            self.talk_patches[s] = {'orig': body, 'back': back, 'after': [], 'instead': [], 'flag': None, 'dead': dead,
                                    'dead_more': tc.get('dead_more') if tc else None}
            if self.pager and body[:1] == b'' and body.find(0) == len(body) - 1:
                # 대사 페이지 장면: 블록에 옮겨 오는 원래 대사도 페이지로 (블록엔 5f <ID> 3바이트만). 'orig' 는 글귀 찾기용으로 그대로
                self.talk_patches[s]['orig_call'] = self.page_call(body)
            key = s
        tp = self.talk_patches[key]
        tp['items'] = tp.get('items', 0) + 1
        if before is not None:      # 대사 앞에: 블록에서 끼운 코드(끝 11) → 앞 화자·방향 명령 다시 → 원래 텍스트
            if self.pager:
                call = self.page_call(before(0))
                before = lambda pos, call=call: call
            if 'prefix' not in tp:
                tp['prefix'] = self.text_prefix(key)
            tp.setdefault('before', []).append(before)
        if code is not None:
            if self.pager:          # 덧붙인 코드는 페이지 기준(시작 0)으로 만들어 페이지로
                call = self.page_call(code(0))
                code = lambda pos, call=call: call
            tp['after'].append(code)
        if instead is not None:
            text, cond = instead
            if again is not None:
                g = self.alloc_local_flag()
                tp['instead'].append((self.page_call(again) if self.pager else again,
                                      expr_val(g) + b'\x61' + ((cond + bytes([0x67])) if cond else b''), 0))
                text = b'\x0b' + expr_val(g) + text
            if repeat:
                if tp['flag'] is not None:
                    raise LookupError('이 대사의 "두 번째부터" 대사를 앞 모드가 이미 정함')
                tp['flag'] = self.alloc_local_flag()
                cond = expr_val(tp['flag']) + b'\x61' + ((cond + bytes([0x67])) if cond else b'')
            if self.pager and not callable(text):
                text = self.page_call(text)
            tp['instead'].append((text, cond, 2 if repeat else 1))
        tp_dead = tp.get('dead')
        if tp.get('blk'):          # 같은 대사를 다시 고침: 앞 블록은 버리고(빈 칸으로) 새로 만듦
            self.free(*tp['blk'])
        size = len(self._talk_block(tp, 0))
        hole = next((h for h in sorted(self.holes, key=lambda h: h[1] - h[0]) if h[1] - h[0] >= size), None)
        at = hole[0] if hole else len(self.d)
        block = self._talk_block(tp, at)
        assert len(block) == size and self.alloc(bytes(block)) == at
        tp['blk'] = (at, at + size)
        if tp.get('before') and tp.get('prefix') and 'jat' not in tp:
            # 대사 앞에 끼움: 점프를 앞 화자·방향 명령 자리로 (원래 자리에서 앞 명령이 먼저 돌면 화자 이름이 겹쳐 나옴, 게임 확인)
            tp['jat'] = key - len(tp['prefix'])
            self.d[tp['jat']:tp['jat'] + 3] = bytes([0x02]) + struct.pack('<H', at)
            self.free(tp['jat'] + 3, key + 3)
        else:
            self.d[tp.get('jat', key):tp.get('jat', key) + 3] = bytes([0x02]) + struct.pack('<H', at)
        if tp.pop('dead', None):        # 처음 고칠 때만: 원래 텍스트(또는 [[text]] 로 옮긴 텍스트)는 블록에 복사됨 → 빈 칸
            self.free(*tp_dead)
            for r in tp.pop('dead_more', None) or []:     # [[text]] 가 끊어 옮긴 부분·끼운 블록도 블록에 복사됨
                self.free(*r)
        return key, tp['items']

    def speaker_reset_after(self, s):
        """대사 s 뒤 원래 흐름이 다음 텍스트 전에 화자를 다시 정하나(12·13·15) 또는 대화를 끝내나(10).
        끼운 대사가 화자를 바꾼 채 돌아가도 되는지 보는 어림 (바이트를 훑음, 점프는 안 따라감)."""
        tp = getattr(self, 'talk_patches', {}).get(s)
        back = tp['back'] if tp else self.text_body(s, self.d.index(0, s) + 1)[1]
        j = back
        while j < len(self.d) and j < back + 64:
            c = self.d[j]
            if c in (0x10, 0x12, 0x13, 0x15):
                return True
            if c == 0x0f:
                return False
            j += 1
        return False

    @staticmethod
    def _talk_block(tp, at):
        orig, back = tp['orig'], tp['back']
        block = bytearray()
        # 검사 순서: replace 의 두 번째부터(0) → replace(1) → 원래 대사 두 번째부터(2). 같은 순위는 모드 순서
        pre = tp.get('prefix', b'') if tp.get('before') else b''   # 점프가 앞 명령 자리에 있으면 대신 대사에도 앞 명령
        for text, cond, rank in sorted(tp['instead'], key=lambda e: e[2]):
            head = (bytes([0x01]) + cond + bytes([0x60])) if cond else b''
            tat = at + len(block) + len(head) + (2 if cond else 0)
            if callable(text):          # hook body 규칙 pages: fn(놓일 위치) -> 바이트 (라벨 주소가 위치에 따라 바뀜, 길이는 같음)
                text = pre + text(tat + len(pre))
            else:
                text = resolve_face(pre + text, tat)
            if cond:
                nxt = at + len(block) + len(head) + 2 + len(text) + 3
                block += head + struct.pack('<H', nxt)
            block += text + bytes([0x02]) + struct.pack('<H', back)
        if tp['flag'] is not None:
            block += bytes([0x0b, tp['flag']])
        for fn in tp.get('before', []):
            block += fn(at + len(block))
        if tp.get('before'):
            block += tp['prefix']
        block += tp.get('orig_call') or orig
        pos = at + len(block)
        for fn in tp['after']:
            c = fn(pos)
            block += c
            pos += len(c)
        block += bytes([0x02]) + struct.pack('<H', back)
        return block

    def shared_talk(self, obj):
        """obj 와 같은 대화 스크립트를 쓰는 다른 오브젝트 번호들."""
        t13 = struct.unpack_from('<%dH' % self.nobj, self.d, self.w(13))
        return [k + 1 for k, v in enumerate(t13) if v == t13[obj - 1] and k + 1 != obj]


    # ---- 원본 아무 자리에 새 블록 ([[hook]]) ----
    def add_hook(self, at, expect, body_fn):
        """원본 at 의 바이트가 expect 이면 앞 3바이트를 02 <블록> 으로 덮고(나머지는 죽은 바이트, 그대로 둠) 블록을 장면 안 빈 칸·끝에 놓는다.
        body_fn(시작 오프셋) -> 바이트 (길이는 시작과 무관해야 함). 블록은 원본 주소로 점프할 수 있으므로 대사 페이지로 빼지 않음. 반환: 블록 시작."""
        if bytes(self.d[at:at + len(expect)]) != expect:
            raise ValueError('@%#x 바이트가 expect 와 다름: %s' % (at, bytes(self.d[at:at + len(expect)]).hex(' ')))
        size = len(body_fn(0))
        hole = next((h for h in sorted(self.holes, key=lambda h: h[1] - h[0]) if h[1] - h[0] >= size), None)
        start = hole[0] if hole else len(self.d)
        b = body_fn(start)
        assert len(b) == size and self.alloc(b) == start
        self.d[at:at + 3] = bytes([2]) + struct.pack('<H', start)
        if not hasattr(self, 'hook_blks'):
            self.hook_blks = []
        self.hook_blks.append((start, start + size))
        return start

    # ---- 초기화 스크립트 앞에 코드 ----
    def prepend_thread(self, code_fn):
        """장면 스레드(헤더 w9, 매 프레임 도는 신호 [0x435] 분기 스크립트) 앞에 코드를 끼움. code_fn(시작 오프셋) -> 바이트,
        끝에 원래 스레드로 점프. 원본 A#16 0x162: 03 84 35 60 … (신호 0x0a → 0e 0c 09 00 = 메인을 0x90c 에서 다시)."""
        self.prepend_init(code_fn, 9)

    def prepend_init(self, code_fn, word=7):
        """code_fn(시작 오프셋) -> 바이트. 끝에 원래 초기화로 점프를 붙인다 (원래 스크립트가 없으면(0) 00 으로 끝)."""
        old = self.w(word)
        tail = b'\x02' + struct.pack('<H', old) if old else b'\x00'
        size = len(code_fn(0)) + len(tail)
        hole = next((h for h in sorted(self.holes, key=lambda h: h[1] - h[0]) if h[1] - h[0] >= size), None)
        start = hole[0] if hole else len(self.d)
        b = code_fn(start) + tail
        assert self.alloc(b) == start
        self.setw(word, start)


def scene_signals(d):
    """장면 스크립트가 쓰는 신호 값([0x435], 장면 스레드 w9 가 매 프레임 분기) 어림: 04 c4 35 V 72 (넣기), 84 35 V 62/63 (같다·다르다),
    03 84 35 60 n (V u16 주소)*n (분기표). 0x60 미만 1바이트 값만."""
    d = bytes(d)
    out = set()
    for m in re.finditer(rb'\xc4\x35([\x00-\x5f])\x72', d, re.S):
        out.add(m.group(1)[0])
    for m in re.finditer(rb'\x84\x35([\x00-\x5f])[\x62\x63]', d, re.S):
        out.add(m.group(1)[0])
    for m in re.finditer(rb'\x03\x84\x35\x60', d):
        p = m.end()
        if p + 2 > len(d):
            continue
        n = struct.unpack_from('<H', d, p)[0]
        if not 0 < n <= 64 or p + 2 + 4 * n > len(d):
            continue
        for k in range(n):
            out.add(struct.unpack_from('<H', d, p + 2 + 4 * k)[0])
    out.discard(0)
    return out


def hide_unless(objs, expr):
    """초기화 앞 코드: 식 expr 이 거짓이면 objs 숨김 (01 <expr> 60 <건너뜀> = 거짓이면 점프 → 66 으로 뒤집어 참이면 건너뜀)."""
    def fn(start):
        hide = b''.join(bytes([0x1d, k, HIDE]) for k in objs)
        cond = bytes([0x01]) + expr + bytes([0x66, 0x60])
        skip = start + len(cond) + 2 + len(hide)
        return cond + struct.pack('<H', skip) + hide
    return fn


# Lantern 엔진이 장면에 들어올 때 함께 지우는 플래그 (lua/vm.lua local_flag): 0x10~0x27 이 다 찬 장면에서 이어 씀. DOS 판에서는 못 씀.
LOCAL_LANTERN = range(0x3b8, 0x3f8)


def expr_val(n):
    """식의 수 값: 0x60 미만은 그대로 1바이트, 그 이상은 C0|상위, 하위 (원본: 플래그 0x70 = c0 70)."""
    if n < 0x60:
        return bytes([n])
    if n >= 0x2000:
        raise ValueError('값이 너무 큼: %#x' % n)
    return bytes([0xC0 | n >> 8, n & 0xff])


def when_expr(when):
    """조건 -> 식 바이트. 항목: "flag N", "not flag N", "raw <식 바이트>". 쉼표(또는 &&)로 이으면 and(67).
    장 = 플래그: 전장 = not flag 0x54, not flag 0x53 / 중장 = flag 0x54, not flag 0x53 / 종장 = flag 0x53.
    플래그가 아닌 것(의뢰 상태 7b 69 NN V 62, 아이템 소지 7b 3f NN 등)은 raw."""
    out = b''
    for part in [p.strip() for p in when.replace('&&', ',').split(',') if p.strip()]:
        if part.startswith('raw '):
            e = bytes.fromhex(part[4:])
            if not e or e[-1] == 0x60:
                raise ValueError('raw 식이 비었거나 60(식 끝)으로 끝남: %s' % part)
        else:
            w = part.split()
            neg = w[0] == 'not'
            if neg:
                w = w[1:]
            if len(w) != 2 or w[0] != 'flag':
                raise ValueError('조건은 flag N / not flag N / raw <바이트> 만: "%s"' % part)
            n = int(w[1], 0)
            if not 0 <= n < 0x2000:
                raise ValueError('플래그 번호는 0~0x1fff: %s' % part)
            e = expr_val(n) + bytes([0x61]) + (bytes([0x66]) if neg else b'')
        out = (out + e + bytes([0x67])) if out else e
    return out


PARTY = ['어빈', '마일', '뮤즈', '마티', '루키어스', '엘레노아', '알쳄', '더글라스', '라엘', '콘로드', '루티스', '가웨인', '미첼']
# op 13 <번호> 화자 이름표 ds:0x2614 순서
FACE = {'왼쪽': 0, '위': 2, '오른쪽': 4, '아래': 6, 'left': 0, 'up': 2, 'right': 4, 'down': 6, '주인공': 'hero', 'hero': 'hero'}
FACE_HERO = re.compile(rb'\x16([\x01-\xff])\xfe\x09', re.S)   # face = "주인공" 자리표 (놓일 위치를 알 때 resolve_face 가 펼침)


def mem_byte(a):
    """식 토큰: ds:a 바이트 읽기 (80|상위5비트, 하위; de0e)."""
    return bytes([0x80 | a >> 8, a & 0xff])


def face_hero_code(obj, start):
    """obj 가 주인공 쪽을 보게 하는 코드 (start = 놓일 위치, 점프는 레코드·페이지 기준).
    오브젝트 구조체 ds:0x20+16k (k=0 주인공, cs:d0dd), +0 x, +1 y (op 2f cs:cb28). 식(cs:dc72, 뒤붙임): 6b 빼기, 6e 곱하기, 64 <, 65 >, 66 not.
    세로 차이² >= 가로 차이² 이면 위·아래(주인공 y 가 크면 6 아래, 아니면 2 위), 아니면 왼쪽·오른쪽(주인공 x 가 작으면 0, 아니면 4)."""
    a = 0x20 + 16 * obj
    hx, hy, nx, ny = mem_byte(0x20), mem_byte(0x21), mem_byte(a), mem_byte(a + 1)
    dy = hy + ny + b'\x6b'
    dx = hx + nx + b'\x6b'
    vert = dy + dy + b'\x6e' + dx + dx + b'\x6e' + b'\x64\x66'
    face = lambda d: bytes([0x16, obj, d, 0x09])
    c1 = b'\x01' + vert + b'\x60'
    c2 = b'\x01' + hy + ny + b'\x65\x60'
    c3 = b'\x01' + hx + nx + b'\x64\x60'
    # 배치: c1 L_h | c2 L_up | 아래 02 END | L_up: 위 02 END | L_h: c3 L_r | 왼쪽 02 END | L_r: 오른쪽 | END
    p_c2 = start + len(c1) + 2
    p_down = p_c2 + len(c2) + 2
    p_up = p_down + 4 + 3
    p_h = p_up + 4 + 3
    p_left = p_h + len(c3) + 2
    p_r = p_left + 4 + 3
    end = p_r + 4
    j = lambda v: struct.pack('<H', v)
    out = (c1 + j(p_h) + c2 + j(p_up) + face(6) + b'\x02' + j(end) + face(2) + b'\x02' + j(end)
           + c3 + j(p_r) + face(0) + b'\x02' + j(end) + face(4))
    assert len(out) == end - start
    return out


def resolve_face(code, start):
    """code 안의 face = "주인공" 자리표를 start 기준 실제 코드로 펼침 (자리표가 없으면 그대로)."""
    code = bytes(code)
    if b'\xfe\x09' not in code:
        return code
    out, p = bytearray(), 0
    for m in FACE_HERO.finditer(code):
        out += code[p:m.start()]
        out += face_hero_code(m.group(1)[0], start + len(out))
        p = m.end()
    return bytes(out + code[p:])   # NPC frame 방향과 같음 (게임 확인: 0 왼쪽, 4 오른쪽)
# op 16 <오브젝트> <방향> = 오브젝트 구조체 +3 (NPC 프레임 방향과 같은 값). 2 = 위는 확인(에밀리), 나머지는 추정


def speaker_op(spk):
    """화자 지정 -> 바이트. 정수 = 이 장면 오브젝트 번호(12 k), 파티원 이름 = 13 c, "지문" = 15 00."""
    if isinstance(spk, int):
        if not 1 <= spk <= 0xff:
            raise ValueError('화자 오브젝트 번호는 1~255: %r' % spk)
        return bytes([0x12, spk])
    if spk == '지문':
        return bytes([0x15, 0x00])
    if spk in PARTY:
        return bytes([0x13, PARTY.index(spk)])
    raise ValueError('모르는 화자 "%s" (오브젝트 번호, 파티원 이름 %s, "지문")' % (spk, '·'.join(PARTY)))


def page_lines(pg):
    return pg.get('lines', []) if isinstance(pg, dict) else pg


def enc_pages(obj, pages, head=False):
    """pages -> 실행 코드. 항목은 줄 목록이거나 {speaker = 21 | "어빈" | "지문", face = "위", face_obj = 0, lines = [...]}.
    화자가 바뀌면 11(창 넘김) + 화자 명령 뒤 새 텍스트. face 는 그 쪽을 보이기 전에 16 <obj> <방향> (face_obj 생략 = 말하는 NPC, 0 = 주인공).
    head = True(덧붙이기): 앞 대사 창을 넘기고(11) 첫 화자를 정하며 시작. False(대신 대사): obj 가 이미 화자인 자리에서 시작 —
    첫 화자가 다르면 창 넘김 없이 화자만 바꿈 (빈 창에서 키를 기다리지 않게)."""
    first = next((pg.get('speaker', obj) for pg in pages if isinstance(pg, dict)), obj) if pages and isinstance(pages[0], dict) else obj
    pre = (bytes([0x11]) + speaker_op(first)) if head else (speaker_op(first) if first != obj else b'')
    if all(not isinstance(pg, dict) for pg in pages):
        return pre + enc_text(pages)
    out, cur, run = bytearray(pre), first, []

    def flush():
        if run:
            out.extend(enc_text(run))
            run.clear()
    for pg in pages:
        if isinstance(pg, dict):
            for k in pg:
                if k not in ('speaker', 'face', 'face_obj', 'lines', 'code', 'key'):
                    raise ValueError('pages 항목에 모르는 키 "%s" (speaker, face, face_obj, code, lines)' % k)
            if 'code' in pg:          # 엔진 스크립트 바이트 그대로 (그 자리에 실행). 텍스트를 끊고 넣음
                flush()
                out += bytes.fromhex(pg['code'])
            spk = pg.get('speaker', cur)   # speaker 없는 쪽은 앞 화자 그대로
            if 'face' in pg:
                flush()
                f = pg['face']
                d = FACE.get(f, f)
                if d == 'hero':
                    if pg.get('face_obj', obj) == 0 or not isinstance(pg.get('face_obj', obj), int):
                        raise ValueError('face = "주인공" 은 장면 오브젝트(1~)에만')
                    out += bytes([0x16, pg.get('face_obj', obj), 0xfe, 0x09])     # 자리표: 놓일 때 resolve_face 가 펼침
                elif not isinstance(d, int) or not 0 <= d <= 7:
                    raise ValueError('face 는 위·아래·왼쪽·오른쪽·주인공 또는 0~7: %r' % f)
                else:
                    out += bytes([0x16, pg.get('face_obj', obj), d, 0x09])   # 09 = 화면 다시 그림 (없으면 대화 중 돌아보는 게 안 보임, 원본도 16 obj dir 09)
            if spk != cur:
                flush()
                out += bytes([0x11]) + speaker_op(spk)
                cur = spk
            if pg.get('lines'):
                run.append(pg['lines'])
        else:
            run.append(pg)
    flush()
    return bytes(out)


def text_op_starts(code):
    """enc_pages 가 만든 대사 코드(0f 텍스트·11·12/13/15 화자·16 방향·09)의 명령 시작 위치들. 모르는 바이트가 나오면 거기까지."""
    out, p = [], 0
    while p < len(code):
        out.append(p)
        c = code[p]
        if c == 0x0f:
            z = code.find(0, p)
            if z < 0:
                break
            p = z + 1
        elif c in (0x11, 0x09):
            p += 1
        elif c in (0x12, 0x13, 0x15):
            p += 2
        elif c == 0x16:
            p += 3
        else:
            break
    return out


def text_speaker(d, s):
    """텍스트 명령(0f) d[s] 바로 앞의 화자 명령 -> speaker_op 값 (12 k = k, 13 c = 파티원 이름, 15 00 = "지문"). 못 찾으면 None."""
    if s < 2:
        return None
    op, a = d[s - 2], d[s - 1]
    if op == 0x12 and a:
        return a
    if op == 0x13 and a < len(PARTY):
        return PARTY[a]
    if op == 0x15 and a == 0:
        return '지문'
    return None


def enc_text_pages(pages, orig):
    """[[text]] pages 에 {speaker, lines} 항목이 섞인 것 -> 0f ... 00 11 <화자> 0f ... 00 ...
    줄 목록 쪽과 speaker 없는 항목 = 원래 화자(orig). 끝은 원래 화자로 돌아오지 않아도 됨(뒤 스크립트가 화자를 다시 정함)."""
    return enc_pages(orig, norm_text_pages(pages, orig), head=False)


def norm_text_pages(pages, orig):
    """[[text]] pages -> 모두 {speaker, lines, ...} (줄 목록·speaker 없는 쪽 = 원래 화자 orig)."""
    norm = []
    for pg in pages:
        if isinstance(pg, dict):
            q = dict(pg)
            if q.get('lines') and 'speaker' not in q:
                q['speaker'] = orig
            norm.append(q)
        else:
            norm.append({'speaker': orig, 'lines': pg})
    return norm


def before_code(obj, pages, cond=b''):
    """대사 앞에 끼울 코드: 화자 지정 + 텍스트 + 11(창 넘김). 그 뒤 원래 화자·방향 명령과 텍스트가 다음 창에 이어짐."""
    last = pages[-1] if pages else None
    code_end = isinstance(last, dict) and 'code' in last and not last.get('lines')   # 마지막 쪽이 code 만: 끝 처리는 그 code 가 (예: 10 으로 창 닫기)
    # 첫 화자 = pages 에 적힌 첫 speaker (없으면 obj). 화자 명령(12/13)은 이름 줄을 덧붙이므로 한 번만 — obj 를 먼저 찍고 다른 화자를 또 찍으면
    # 창에 이름이 두 줄(「박사 / 마일」)로 나옴 (게임 확인). 대사 없이 code 만이면 화자 명령도 안 넣음.
    sp = next((pg['speaker'] for pg in pages if isinstance(pg, dict) and 'speaker' in pg), None)
    has_lines = any(not isinstance(pg, dict) or pg.get('lines') for pg in pages)
    if sp is None:
        sp = obj
    lead = speaker_op(sp) if (has_lines or any(isinstance(pg, dict) and 'speaker' in pg for pg in pages)) else b''
    raw = lead + enc_pages(sp, pages) + (b'' if code_end else bytes([0x11]))
    return _cond_wrap(raw, cond)


HOOK_LABEL = re.compile(r'\{@([A-Za-z_][A-Za-z0-9_]*)\}')


def body_labels(items):
    """body 항목 목록에서 정의한 라벨 이름들 (형식이 틀린 항목은 건너뜀 — 검사는 hook_body)."""
    return [it['label'] for it in items or [] if isinstance(it, dict) and set(it) == {'label'} and isinstance(it['label'], str)]


def hook_body(items, pager=None, extern=None, known=None, fresh=None):
    """[[hook]] body -> fn(시작 오프셋) -> 바이트. 항목: 16진 문자열({@라벨} = 그 라벨 주소 u16, 레코드 기준),
    {label = "이름"}, 대사 표 {speaker, face, face_obj, lines, code} — 이어진 대사 표는 한 덩어리로 enc_pages 규칙
    (첫 화자 명령은 11 없이, 화자가 바뀌면 11 + 화자 명령, 같은 화자는 한 텍스트 안 쪽바꿈).
    pager = 장면의 page_call (장면이 한도를 넘어 대사 페이지를 쓸 때): 대사 덩어리만 5f <페이지> 로 뺌 (16진·라벨은 장면에 그대로).
    extern = 같은 모드·장면에서 먼저 놓인 블록의 라벨 {이름: 주소} (dict, 놓일 때 채워져 있으면 됨). 없는 라벨은 extern 에서 찾음.
    known = (검사용) 다른 블록 라벨 이름 모음 — 주면 여기에도 없는 라벨은 바로 오류.
    fresh = 이미 화자로 정해진 오브젝트 번호([[talk]] 대신 대사: 원래 12 <obj> 뒤에 놓임). 아직 글이 안 나온 자리
            (맨 앞 16진 뒤 첫 대사 덩어리, 첫 대사 전 16진에서만 뛰어오는 라벨 바로 뒤 덩어리)는 첫 화자가 그 오브젝트면
            화자 명령을 다시 넣지 않음 — 12 를 또 쓰면 이름이 두 번 찍힘.
    fn.labels = 마지막으로 만든 위치 기준 이 body 의 라벨 주소."""
    parts = []      # ('hex', 문자열) | ('label', 이름) | ('talk', pages)
    for k, it in enumerate(items):
        if isinstance(it, str):
            parts.append(('hex', it))
        elif isinstance(it, dict) and set(it) == {'label'}:
            if not isinstance(it['label'], str) or not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', it['label']):
                raise ValueError('body %d번: label 은 영문·숫자·_ 이름' % (k + 1))
            parts.append(('label', it['label']))
        elif isinstance(it, dict):
            if 'label' in it:
                raise ValueError('body %d번: label 은 따로 한 항목으로 ({ label = "이름" })' % (k + 1))
            if 'speaker' not in it and not (parts and parts[-1][0] == 'talk'):
                raise ValueError('body %d번: 대사 덩어리 첫 항목에는 speaker 가 있어야 함' % (k + 1))
            if parts and parts[-1][0] == 'talk':
                parts[-1][1].append(it)
            else:
                parts.append(('talk', [it]))
        else:
            raise ValueError('body %d번: 16진 문자열, { label = ... }, 대사 표만' % (k + 1))
    labels = [x for t, x in parts if t == 'label']
    if len(set(labels)) != len(labels):
        raise ValueError('body 에 같은 label 이 두 번 있음')
    for t, x in parts:
        if t == 'hex':
            for nm in HOOK_LABEL.findall(x):
                if nm not in labels and (extern is None or (known is not None and nm not in known)):
                    raise ValueError('body 의 {@%s} 라벨이 없음' % nm)

    fresh_k = set()
    if fresh is not None:
        first_t = next((k for k, (t, _) in enumerate(parts) if t == 'talk'), len(parts))
        early, late = set(), set()
        for k, (t, x) in enumerate(parts):
            if t == 'hex':
                (early if k < first_t else late).update(HOOK_LABEL.findall(x))
        if first_t < len(parts) and not any(t == 'label' and x in late for t, x in parts[:first_t]):
            fresh_k.add(first_t)
        for k, (t, x) in enumerate(parts[:-1]):
            if t != 'label' or x not in early or x in late or parts[k + 1][0] != 'talk':
                continue
            prev = parts[k - 1] if k else None
            if prev is None or k <= first_t:
                fresh_k.add(k + 1)
            elif prev[0] == 'hex' and re.search(r'(^|\s)(10 00|00)\s*$|(^|\s)02 \{@[A-Za-z0-9_]+\}\s*$', prev[1].strip()):
                fresh_k.add(k + 1)

    def talk(pages, k=None):
        sp = pages[0]['speaker']
        if k in fresh_k:
            return enc_pages(fresh, pages)
        return speaker_op(sp) + enc_pages(sp, pages)
    calls = {}      # 대사 페이지: 덩어리마다 한 번만 뺌 (fn 은 크기 재기·놓기로 여러 번 불림)

    def talk_at(k, x, pos):
        if pager is None:
            return resolve_face(talk(x, k), pos)
        if k not in calls:
            calls[k] = pager(talk(x, k))
        return calls[k]

    def fn(start, strict=True):
        pos, addr, chunks = start, {}, []
        for k, (t, x) in enumerate(parts):      # 1차: 라벨 위치 (16진 안 {@..} 는 늘 2바이트)
            if t == 'label':
                addr[x] = pos
            elif t == 'hex':
                pos += len(bytes.fromhex(HOOK_LABEL.sub('00 00', x)))
            else:
                pos += len(talk_at(k, x, pos))

        def lab(m):
            nm = m.group(1)
            if nm in addr:
                v = addr[nm]
            elif extern is not None and nm in extern:
                v = extern[nm]
            elif not strict:
                v = 0
            else:
                raise ValueError('{@%s} 라벨이 없음 (다른 블록의 라벨은 그 블록이 먼저 놓일 때만: npc thread → touch → hook → thread 순)' % nm)
            return struct.pack('<H', v).hex(' ')
        pos = start
        for k, (t, x) in enumerate(parts):
            if t == 'hex':
                b = bytes.fromhex(HOOK_LABEL.sub(lab, x))
            elif t == 'talk':
                b = talk_at(k, x, pos)
            else:
                continue
            chunks.append(b)
            pos += len(b)
        fn.labels = addr
        return b''.join(chunks)
    fn.labels = {}
    if pager is None:
        fn(0, strict=False)      # 형식 검사 (대사 페이지는 놓일 때 한 번만 만듦)
    return fn


def _cond_wrap(raw, cond):
    """raw(자리표가 있을 수 있는 코드)를 놓일 위치에서 펼치고, cond 가 있으면 맞을 때만 돌게 감쌈."""
    def fn(start):
        if not cond:
            return resolve_face(raw, start)
        head = bytes([0x01]) + cond + bytes([0x60])
        body = resolve_face(raw, start + len(head) + 2)
        return head + struct.pack('<H', start + len(head) + 2 + len(body)) + body
    return fn


def talk_code(obj, pages, cond=b''):
    """덧붙일 대사 코드: 앞 창 넘김(11), 화자를 obj 로 되돌리고(12 obj) 텍스트. cond(식 바이트)가 있으면 맞을 때만."""
    body = enc_pages(obj, pages, head=True)   # 11 12 obj + 텍스트; 11 = 앞 대사 창을 넘김(키 대기), 원본 대화에서 화자 바꿀 때 쓰는 순서
    return _cond_wrap(body, cond)


# ---- 보조 스크립트 나누기 ----
def _expr_end(d, i):
    """식 d[i:] 의 끝(60 다음) 위치. 모르는 토큰이면 None."""
    while i < len(d):
        b = d[i]
        if b == 0x60:
            return i + 1
        if b < 0x60 or 0x61 <= b <= 0x7a:
            i += 1
        elif b == 0x7b:
            o = d[i + 1]
            if o in (0x53, 0x69):
                i += 3
            elif o == 0x17:
                i += 2
            else:
                return None
        elif b >= 0xe0:
            i += 3
        else:
            i += 2
    return None


def sub_switch(d):
    """보조 스크립트 첫 명령 03 <식> 60 <u16 개수> (<u16 값> <u16 자리>)* <u16 기본> -> (표 시작, [(값, 자리)], 기본, 머리 끝). 아니면 None.
    부르는 장면이 [0x435] 등에 값을 넣고 op 5f 로 부르면, 이 표로 그 값의 시작점에 감 (원본 116개 중 98개가 이 꼴)."""
    if len(d) < 8 or d[0] != 0x03:
        return None
    i = _expr_end(d, 1)
    if i is None or i + 2 > len(d):
        return None
    n = struct.unpack_from('<H', d, i)[0]
    end = i + 2 + 4 * n + 2
    if not 1 <= n <= 64 or end > len(d):
        return None
    ents = [struct.unpack_from('<HH', d, i + 2 + 4 * j) for j in range(n)]
    dflt = struct.unpack_from('<H', d, end - 2)[0]
    if not all(end <= o < len(d) for _, o in ents) or not end <= dflt <= len(d):
        return None
    return i + 2, ents, dflt, end


def sub_units(d, sw, extra=()):
    """보조 스크립트를 덩어리로 나눔: 경계 = 머리 끝·시작점들·기본 자리·extra(새로 붙인 블록 경계). -> [(시작, 끝)]"""
    _, ents, dflt, end = sw
    cuts = sorted({end, len(d), dflt, *[o for _, o in ents], *extra} & set(range(end, len(d) + 1)))
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if a < b]


def sub_reach(d, units, roots):
    """roots(덩어리 번호들)에서 닿는 덩어리. 덩어리 A 안의 아무 두 바이트(정렬 무관)가 덩어리 B 안의 주소면 A -> B
    (점프·조건 else·호출 주소는 모두 레코드 기준 u16 그대로 → 진짜 참조는 빠짐없이 잡히고, 글자가 우연히 맞으면 더 남길 뿐).
    A 가 02 <u16>(점프)·00(끝)으로 안 끝나면 다음 덩어리로 이어 간다고 봄."""
    starts = [a for a, _ in units]
    import bisect

    def unit_of(v):
        k = bisect.bisect_right(starts, v) - 1
        return k if k >= 0 and v < units[k][1] else None
    seen, todo = set(roots), list(roots)
    while todo:
        k = todo.pop()
        a, b = units[k]
        nxt = set()
        for j in range(max(a, 1), b - 1):
            if d[j - 1] in (0x02, 0x60):        # 02 <주소>(점프), <식> 60 <주소>(조건 else 등)
                u = unit_of(d[j] | d[j + 1] << 8)
                if u is not None:
                    nxt.add(u)
        ends_jump = b - a >= 3 and d[b - 3] == 0x02
        if not ends_jump and k + 1 < len(units):
            nxt.add(k + 1)
        for u in nxt - seen:
            seen.add(u)
            todo.append(u)
    return seen


def plan_split(d, move_vals, header_refs=True):
    """d(바닐라 보조 스크립트)에서 시작점 값 move_vals 를 새 레코드 X 로. 같은 자리(오프셋)를 그대로 쓰므로 점프는 안 고침.
    -> dict(sw, units, keep_d, keep_x, tramp, ret) 또는 LookupError.
    원래 레코드: 옮긴 값의 표 자리 = tramp, tramp 에 5f <X>. X 는 [0x435] 같은 값으로 자기 표를 다시 타고 옮긴 시작점으로 감.
    X 가 끝나면(00) op 5f 는 버퍼(이제 X)의 tramp+3 에서 이어 읽음 → X 의 tramp+3 = 00 (ret) 이라 바로 원래 장면으로 돌아감."""
    sw = sub_switch(d)
    if sw is None:
        raise LookupError('첫 명령이 시작점 표(03 <식> 60 …)가 아님')
    tbl, ents, dflt, end = sw
    vals = {v for v, _ in ents}
    bad = [v for v in move_vals if v not in vals]
    if bad:
        raise LookupError('표에 없는 시작점 값: %s' % ', '.join('%#x' % v for v in bad))
    units = sub_units(d, sw)
    uk = {a: k for k, (a, _) in enumerate(units)}
    mv = {uk[o] for v, o in ents if v in move_vals}
    stay = {uk[o] for v, o in ents if v not in move_vals} | ({uk[dflt]} if dflt in uk else set())
    keep_x = sub_reach(d, units, mv | ({uk[dflt]} if dflt in uk else set()))
    keep_d = sub_reach(d, units, stay)
    if mv <= keep_d:
        raise LookupError('옮길 시작점이 남는 쪽 코드에서도 쓰여 줄지 않음')
    # tramp: 원래 쪽에서 비는(옮긴) 덩어리 안 3바이트, 그 바로 뒤 바이트가 X 에서 비는 자리
    for k in sorted(mv - keep_d):
        a, b = units[k]
        if b - a >= 3 and (k + 1 >= len(units) or k + 1 not in keep_x):
            return dict(sw=sw, units=units, keep_d=keep_d, keep_x=keep_x, tramp=b - 3, ret=b, mv=mv)
    raise LookupError('되돌아올 자리(옮긴 덩어리 바로 뒤가 새 레코드에서 비는 곳)를 못 찾음')
