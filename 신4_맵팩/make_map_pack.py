"""Lantern 신4 맵 팩 만들기.

사용: python -X utf8 make_map_pack.py <구4 게임 폴더(DATA_A.DAT …)> <신4 LIB 폴더> <팩 출력 폴더> [--all | --exclude 장면,…]
(--all = EXCLUDED 장면도 넣음, 비교·시험용. --exclude C#0,C#1 = EXCLUDED 대신 이 장면들만 뺌)
신4 가 다시 만든 맵은 구4 타일·배치 그대로 색만 신4 쪽으로 바꾼다(palette_swap.py, maps.tsv 의 palette 줄과
palette/<구4 타일셋>.txt, 장면마다 방법·뺀 까닭은 palette.tsv).

구4 장면마다 신4 타일셋·합성표 짝을 정하고, 칸 배치가 같은 맵은 신4 가 그 자리에 그린 칸(바닥·칸·위 레이어)을
칸마다 뽑는다. 충돌·높이·칸 값은 구4 그대로(엔진이 구4 맵을 쓰고 그림만 바꾼다).
그림은 모두 신4 로 하고, 소드 길드·마법 길드·알선소 간판(SIGNS)만 구4 그림을 그 칸의 신4 그림 위에 얹는다
(sign_overlays). 신4 exe 가 따로 그리는 자리(거의 투명한 물·폭포, 바닥 없는 그림자)만 구4 타일로 둔다(Coverage).
신4 는 합성 칸 밑에 원본 타일(번호 < 256)을 깔지 않고 바닥 레이어를 깐다. 그래서 바닥이 있는 칸은 원본 타일을
그리지 않는다(엔진 Scene::pack_cell 도 같음).
신4 가 그 자리에 그린 물건의 높이 마스크(합성표 15번째 u16)가 구4 칸과 다른 칸은 장식 대신 구4 칸 값과 같은 번호의
신4 합성으로 그려, 그림이 구4 의 걷는 판정과 맞게 한다(collision.tsv).
신4 배치가 구4 와 많이 다른 맵(SAME_MIN, SAME_HEIGHT_MIN)과 신4 가 새로 지은 왕궁(REBUILT)은 팩에서 뺀다.

신4 MAP.DAT (아카이브 3, 시나리오 머리말 w1 = 배치, w2 = 타일셋, w3 = 합성표):
  타일셋  타일 n개 × 772바이트 = u16 0, u16 플래그(0x8000 불투명, 0x4000 투명 있음, 0 반투명),
          RGB555 16×16(512바이트), 알파 16×16 바이트(0..255). 1024·512·256 타일, 끝에 16바이트가 붙은 것도 있음.
          자홍색 픽셀은 신4 exe 가 따로 그리는 빛·불 자리 표시(New.tiles 에서 지움).
  합성표  1024(또는 512) × 15 u16 = 레이어 타일 14개 + 막힘 마스크. 구4 합성표(512 × 14바이트 + u16)를 u16 으로 넓힌 것.
  배치    'MAP3' + 128×100 칸 × 10바이트:
          [0] 높이  [1] 속성  [2] 비트1 = 합성(아니면 원본 타일)  [3]
          [4] u16 칸 번호(구4 칸 (v>>6) 과 같은 번호 체계)  [6] u16 위 레이어 타일(ffff 없음)  [8] u16 바닥 타일
          그리는 순서: 바닥 → 칸(합성이면 번호 < 256 일 때 그 원본 타일, 다음 레이어 0..13) → 위 레이어.
구4 맵 칸 u16: 낮은 6비트 높이, 0x8000 이상 = 합성 (v>>6)&0x1ff, 0x4000 미만 = 원본 타일 (v>>6)&0xff.

출력(엔진 src/map_pack.h 가 읽는 형식):
  maps.tsv          scene <구4 장면> <신4 타일셋 번호> <신4 합성표 번호> <장식 파일 이름 또는 -> <남김 파일 이름>
  tiles/tNNN.png    타일셋, 16타일씩 한 줄, RGBA
  comp/cNNN.txt     합성표 1024줄, 줄마다 레이어 14개(16진 u16)
  floor/tNNN_cNNN.txt  칸 값 → 기본 바닥 타일(신4 배치 통계): 줄마다 '키 바닥'(16진, 키 = 합성이면 0x8000|번호,
                    원본이면 번호), 바닥 fffd = 그 값은 구4 타일로 그림
  deco/<맵>_<배치>.bin  128×80 칸 × u16 4개(구4 원래 칸 값, 바닥, 칸, 위): 칸 = 0x8000|합성 번호 / 원본 타일 번호,
                    ffff = 없음, 칸 fffe = 이 칸은 장식 안 씀(높이가 다름), fffd = 구4 타일로 그림(신4 가 거의 투명:
                    물·폭포는 신4 exe 가 따로 그린다). 신4 바닥 0 은 없음으로 바꿈.
  keep/<장면>.txt   간판 칸: 줄마다 'x y sign 타일:깊이 …' = 그 칸의 신4 그림 위에 얹을 구4 타일과 합성 레이어
                    깊이(원본 타일은 0). 타일이 없는 줄은 칸 전체를 구4 로 그림
  report.tsv        구4 맵마다 짝 지은 배치와 일치율, 뺀 맵
  collision.tsv     장면마다 신4 장식과 구4 높이 마스크가 다른 칸 수(장식 대신 같은 번호 합성으로 그린 칸)와
                    같은 번호 합성도 마스크가 달라 남은 칸 수
  keep.tsv          장면마다 구4 간판 칸 수, 자리표시라 구4 로 그리는 칸 수와 그중 신4 가 아무것도 그리지 않는 칸(맵 바깥) 수,
                    신4 문장을 옆 벽 칸으로 덮은 칸 수, 신4 가 비운 구4 물건 칸 수, 구4 배치에 맞춘 신4 바닥 무늬 칸 수
  changes.tsv       장면마다 문장 덮기·바닥 무늬 맞추기로 바꾼 자리(이어진 칸 덩어리의 가운데 칸과 칸 수)
"""
import hashlib
import os
import struct
import sys
from collections import Counter, defaultdict

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), '신4_스프라이트팩'))
import ed4lib  # noqa: E402
import ed4dec  # noqa: E402
import palette_swap  # noqa: E402

FILES = ['DATA_%s' % c for c in 'ABCDEFGHIJ'] + ['DATA10', 'DATA11', 'DATA12', 'DATA13']
# 엔진 기본 팔레트 16색 (B,R,G 4비트), 12~15 는 장면마다
BASEPAL = bytes.fromhex('0000000c0106010d04070b0c0503090e060b030f090d0e0e060e0a030a06000602050204') + bytes(12)
W, H = 128, 80

# 장식을 쓰는 맵: 배치 전체 칸 값 일치율·높이 일치율 하한
DECO_CELL, DECO_HEIGHT = 0.7, 0.97
# 신4 합성표가 구4 합성표와 이 비율 이상 같아야 번호대로 그린다(장식 맵은 바뀐 칸에만 번호를 쓰므로 낮게)
COMP_MIN, COMP_MIN_DECO = 0.75, 0.5
# 신4 가 다시 만든 맵은 팩에서 빼고 구4 그림 그대로 둔다: 가장 같은 신4 배치의 높이+칸 일치율이나
# 높이 일치율이 하한보다 낮은 맵, 그리고 필딘 왕궁(A#23, 신4 가 전부 새로 지음)
SAME_MIN, SAME_HEIGHT_MIN = 0.8, 0.9
REBUILT = {'A#23'}
# 신4 가 다시 만든 맵은 구4 타일·배치 그대로 두고 색만 신4 쪽으로 바꾼다(palette_swap.py, palette.tsv). 그러지 않는 장면:
PALETTE_SKIP = {
    # B#19·G#108 과 같은 맵(배치 246)의 온통 푸른 판인데 신4 에는 그 판이 없어 낮 색이 된다
    'D#63': '신4 에 같은 판이 없음(B#19 맵의 푸른 판)',
}
# 신4 에 같은 그림이 없는 장면: C#8 은 C#2 마을의 눈 덮인 판인데 신4 배치(211)에는 여름 타일셋만 있다
NO_NEW4_LOOK = {'C#8'}
# 신4 칸 그림이 이 비율보다 덜 덮으면 구4 타일로 그린다(물·폭포 자리표시)
KEEP_BELOW = 0.5

# 신4 그림으로 바꾸지 않고 구4 그대로 두는 장면(장소별). 신4 배치가 같아도 신4 그림이 구4 와 어울리지 않는 곳.
EXCLUDED = {
    # 필딘
    'A#10', 'A#14', 'A#15', 'A#16', 'A#26', 'A#27',
    # 울트 마을
    'A#0', 'G#120',
    # 보른
    'B#0', 'B#1',
    # 뉴보른
    'B#2', 'B#3',
    # 베네키아 수도원
    'B#9', 'B#10', 'B#14', 'G#96',
    # 가든힐
    'B#18',
    # 기아(마을·술집·하숙)
    'C#20', 'C#21', 'C#22',
    # 기아 공장
    'C#28', 'C#29', 'C#30', 'C#31', 'C#32', 'C#37', 'G#92',
    # 바로아
    'D#0', 'D#1',
    # 바로아 쪽 건물(에밀리·노만), 세타 항구(바로아행 정기편)
    'D#14', 'D#18',
    # 발크드
    'E#11', 'E#12', 'E#13', 'E#14',
    # 발크드 신전
    'E#21', 'E#25', 'E#26', 'E#27', 'E#28', 'E#29', 'E#30', 'E#35', 'G#79',
    # 브리작
    'F#5', 'F#6', 'F#10', 'F#14', 'G#83',
    # 카나피아
    'F#34',
    # 추운 코르나(강 얼음 C#0, 눈 C#2)
    'C#0', 'C#2',
    # 키트 바닷가(스코티아 쪽)
    'E#2', 'E#3', 'E#9', 'G#116',
    # 현자의 관(건물은 괜찮고 동굴 쪽이 어긋남)
    'A#34', 'A#35', 'G#112',
}

# 신4 가 길드·상점 간판 둘레 벽에 그린 문장(모험가 길드의 금빛 교차검, 교회·마법의 저울·십자). 구4 간판(SIGNS)을
# 얹는 곳에서 신4 문장이 따로 보이므로, 이 그림이 든 장식 칸은 같은 줄 옆의 벽 칸으로 덮는다(emblem_cover).
# (신4 타일셋, 타일 번호): 그림을 확인한 곳. 다른 타일셋의 같은 그림은 모양으로 찾는다(Emblems).
EMBLEM_REFS = [
    (357, 0x200), (357, 0x201), (357, 0x210), (357, 0x211),    # 금빛 교차검 2×2 (B#2 뉴보른 SWORD 밑)
    (13, 0x16a), (13, 0x16b), (13, 0x17a), (13, 0x17b),        # 같은 교차검 주황 판 (D#0 바로아 SWORD 밑)
    (25, 0x1a9), (25, 0x1aa), (25, 0x1b9), (25, 0x1ba),        # 같은 교차검, 빛 자리표시가 섞인 판 (E#12 발크드 SWORD 밑)
    (467, 0x203), (467, 0x204), (467, 0x213), (467, 0x214),    # 저울 2×2 (F#5 브리작 MAGIC 밑)
    (427, 0x2a5), (427, 0x2a6), (427, 0x2b5), (427, 0x2b6),    # 저울 2×2 다른 틀 (A#14 필딘 MAGIC 옆)
    (467, 0x234), (427, 0x2d6),                                # 십자 (MAGIC 양옆)
]
EMBLEM_MASK, EMBLEM_CORR = 0.75, 0.9
# 신4 가 치우거나 옮긴 구4 물건 덩어리로 보는 최대 칸 수(장식 맵, removed)
OBJECT_MOST = 100
# 구4 간판에서 이만큼(가로 칸) 안의 문장 칸은 간판이 붙은 벽으로 덮는다(emblem_cover)
EMBLEM_NEAR = 6
# 땅 무늬 조각 바꾸기(floor_fragments, floor_textures):
#   FLOOR_PERIOD 무늬 자리 주기(신4 땅 무늬 2·3칸의 공배수), FLOOR_JOIN 두 타일을 한 무늬로 보는 맞닿은 횟수 비율,
#   FLOOR_CUT 테두리 없이 잘린 무늬로 볼 가장자리 칸 비율, FLOOR_OPEN 열린 땅의 조각으로 볼 둘레 비율,
#   FLOOR_MINOR 조각 무늬 칸 수 상한(둘레 무늬 칸 수에 대한 비율), FLOOR_EMPTY 빈 칸 레이어로 볼 불투명 픽셀 비율,
#   FLOOR_PIECE_MOST 조각 최대 칸 수, FLOOR_PLAIN 되풀이 무늬로 볼 비율
FLOOR_PERIOD, FLOOR_JOIN, FLOOR_CUT, FLOOR_OPEN, FLOOR_MINOR, FLOOR_EMPTY = 6, 0.7, 0.8, 0.5, 0.3, 0.05
FLOOR_PIECE_MOST, FLOOR_PLAIN = 300, 0.7
# 신4 가 안 쓰는 번호라 구4 로 그릴 덩어리 최소 칸 수
STALE_MIN = 8
# 자리표시·바닥 없는 칸 채우기(fill_placeholders, fill_floor): 그림을 찾는 거리
FILL_NEAR = 4

# 구4 그림으로 남기는 간판 타일(128바이트 sha1): 소드 길드·마법 길드·알선소. 그 밖의 칸은 모두 신4 그림.
# 같은 그림이 여러 마을 타일셋에 들어 있어 sha1 로 찾는다. 기준 타일셋 번호는 그림을 확인한 곳.
# 값 = (이름, 왼쪽 L / 오른쪽 R 반쪽). 간판은 두 칸 너비라, 같은 간판의 왼쪽·오른쪽 반쪽이 나란히 있는 칸만 간판으로 본다
# (A#26 하수도처럼 같은 그림을 다른 물건에 쓴 칸은 빼기 위해).
SIGNS = {
    # 소드 길드 'SORD' 간판(파랑 글자, 2타일) A#19 238·239 — lua/fixes.lua sword-guild-sign 이 고치는 그림
    'f917c3e0702bbc1df817a0b10bba56f0b6047e00': ('소드 길드', 'L'),
    'c82a31f83365fcb6339e4938fe2e8edf8a0d8d59': ('소드 길드', 'R'),
    # 마법 길드 'MAGIC' 간판(주황 글자) A#19 254·255
    '1542847ed3ef68e2e41aaf9f10ab1bb5894176ea': ('마법 길드', 'L'),
    '3469a4609de2a99c3167b25260b22d8cb546914f': ('마법 길드', 'R'),
    # 깃펜·종이 그림(알선소로 봄) A#12 206·207 / 222·223
    '55b45d1f567141edd8e77377570c5c1042dd0932': ('알선소', 'L'),
    '8cd93bd143ac198039916d4f54acfa5e2f55509e': ('알선소', 'R'),
    '255a1f88128b2167d4df4a7dc26e818f5219fb9f': ('알선소', 'L'),
    '2f92cfc852de5f83e74b4441094d072daf84cef0': ('알선소', 'R'),
}


def c4to8(v):
    if v == 0:
        return 0
    x = v * 4 + 3
    return (x << 2) | (x >> 4)


class Old:
    """구4 데이터."""
    def __init__(self, root):
        self.root, self.arch, self.cache = root, {}, {}

    def rec(self, rid):
        if rid in self.cache:
            return self.cache[rid]
        f = FILES[rid >> 12]
        if f not in self.arch:
            self.arch[f] = ed4lib.parse_archive(os.path.join(self.root, f + '.DAT'))
        a = self.arch[f]
        i = rid & 0xfff
        d = None
        if i < len(a):
            try:
                d = ed4lib.decomp_record(a[i])
            except Exception:
                d = a[i]
        self.cache[rid] = d
        return d

    def scenes(self):
        for f in range(10):
            self.rec(f << 12)
            for i in range(len(self.arch[FILES[f]])):
                d = self.rec(f << 12 | i)
                if d and is_scene(d):
                    yield f << 12 | i, d


def tag(rid):
    f = rid >> 12
    return ('%s#%d' % ('ABCDEFGHIJ'[f], rid & 0xfff)) if f < 10 else 'DATA%d#%d' % (f, rid & 0xfff)


def is_scene(d):
    if len(d) < 0x30:
        return False
    n = struct.unpack_from('<H', d, 22)[0] - 1
    o = struct.unpack_from('<H', d, 34)[0]
    if n < 0 or n > 120 or o + 8 > len(d):
        return False
    s = d[o:o + 7]
    return all(65 <= c <= 90 for c in s[:2]) and all(48 <= c <= 57 for c in s[2:7])


def old_tiles_rgba(ts):
    """구4 타일셋(256 × 128바이트 + 색 12·13) → (256,16,16,4). 색 15 = 투명."""
    pal = bytearray(BASEPAL)
    extra = ts[0x8000:0x8006] if len(ts) >= 0x8006 else b''
    if extra and all(v <= 15 for v in extra):
        pal[36:42] = extra
    P = np.array([[c4to8(pal[i * 3 + 1]), c4to8(pal[i * 3 + 2]), c4to8(pal[i * 3])] for i in range(16)], np.uint8)
    b = np.frombuffer(ts[:0x8000], np.uint8).reshape(256, 4, 16, 2)
    bits = np.unpackbits(b, axis=3).reshape(256, 4, 16, 16)
    idx = (bits * (1 << np.arange(4))[None, :, None, None]).sum(1)
    out = np.zeros((256, 16, 16, 4), np.uint8)
    out[..., :3] = P[idx]
    out[..., 3] = np.where(idx == 15, 0, 255)
    return out


class New:
    """신4 데이터."""
    def __init__(self, lib):
        self.lib, self.arch, self.cache = lib, {}, {}

    def entry(self, name, i):
        key = (name, i)
        if key in self.cache:
            return self.cache[key]
        if name not in self.arch:
            d = open(os.path.join(self.lib, name), 'rb').read()
            n = struct.unpack_from('<I', d, 8)[0]
            self.arch[name] = (d, struct.unpack_from('<%dI' % (n + 1), d, 16))
        d, offs = self.arch[name]
        r = None
        if i + 1 < len(offs) and offs[i + 1] > offs[i]:
            try:
                r = ed4dec.entry(d, offs[i])
            except Exception:
                r = None
        self.cache[key] = r
        return r

    def count(self, name):
        self.entry(name, 0)
        return len(self.arch[name][1]) - 1

    def map(self, i):
        return self.entry('MAP.DAT', i)

    def scenarios(self):
        """[(번호, 코드, 배치, 타일셋, 합성표)] (SCENARIO.KAT, 없으면 .DAT)."""
        out = []
        for name in ('SCENARIO.KAT', 'SCENARIO.DAT'):
            for i in range(self.count(name)):
                if any(s[0] == i for s in out):
                    continue
                b = self.entry(name, i)
                if not b or len(b) < 0x30:
                    continue
                w = struct.unpack_from('<24H', b, 0)
                if (w[1] >> 12, w[2] >> 12, w[3] >> 12) != (3, 3, 3):
                    continue
                code = b[w[11]:w[11] + 8].split(b'\0')[0].decode('ascii', 'replace')
                out.append((i, code, w[1] & 0xfff, w[2] & 0xfff, w[3] & 0xfff))
        return out

    def tiles(self, i):
        """(n,16,16,4) RGBA."""
        b = self.map(i)
        n = len(b) // 772
        a = np.frombuffer(b[:n * 772], np.uint8).reshape(n, 772)
        px = a[:, 4:516].copy().view('<u2').reshape(n, 16, 16).astype(np.int32)
        out = np.zeros((n, 16, 16, 4), np.uint8)
        out[..., 0] = ((px >> 10) & 31) * 255 // 31
        out[..., 1] = ((px >> 5) & 31) * 255 // 31
        out[..., 2] = (px & 31) * 255 // 31
        out[..., 3] = a[:, 516:772].reshape(n, 16, 16)
        # 자홍색 자리표시(빛·불 구멍 등을 신4 exe 가 따로 그리는 자리): 타일 대부분이 자홍이면 그 픽셀을
        # 검정(석상 받침 구멍 등 어두운 구멍), 일부면 투명으로.
        r, g, b = (out[..., i].astype(np.int32) for i in range(3))
        vis = out[..., 3] > 0
        m = vis & (r > 150) & (b > 120) & (g < 110) & (np.abs(r - b) < 70) & (r - g > 90)
        most = m.sum((1, 2)) > 0.8 * np.maximum(vis.sum((1, 2)), 1)
        black = m & most[:, None, None]
        out[black] = (0, 0, 0, 255)
        out[m & ~black, 3] = 0
        return out

    def comp(self, i):
        b = self.map(i)
        return np.frombuffer(b[:len(b) // 30 * 30], '<u2').reshape(-1, 15)

    def layout(self, i):
        """(80,128,10) 칸 바이트."""
        b = self.map(i)
        return np.frombuffer(b[4:4 + 128000], np.uint8).reshape(100, 128, 10)[:H].astype(np.int32)


def old_cells(m):
    o = np.frombuffer(m[:W * H * 2], '<u2').reshape(H, W).astype(np.int32)
    comp = o >= 0x8000
    empty = (o >= 0x4000) & ~comp
    idx = np.where(comp, (o >> 6) & 0x1ff, (o >> 6) & 0xff)
    return o, o & 63, idx, comp, empty


def new_cells(a):
    return a[..., 0], a[..., 4] | a[..., 5] << 8, (a[..., 2] & 2) > 0


def old_mask(o, cp_old):
    """구4 칸마다 합성 높이 마스크(합성 항목 +14 u16, 원본 타일은 0)."""
    c = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16).astype(np.int32)
    m = c[:, 14] | c[:, 15] << 8
    return np.where(o >= 0x8000, m[(o >> 6) & 0x1ff], 0)


def new_mask(nv, nc, comp):
    """신4 칸마다 합성 높이 마스크(합성표 줄의 15번째 u16, 원본 타일은 0)."""
    m = comp[:, 14].astype(np.int32)
    return np.where(nc & (nv < len(m)), m[np.minimum(nv, len(m) - 1)], 0)


def comp_agree(old_cp, new_cp):
    """구4 합성표 항목 중 쓰는 것(레이어가 하나라도 있는 것)이 신4 와 레이어까지 같은 비율."""
    o = np.frombuffer(old_cp[:512 * 16], np.uint8).reshape(512, 16)[:, :14].astype(np.int32)
    n = new_cp[:512, :14]
    if len(n) < 512:
        return 0.0
    used = (o != 0).any(1)
    return float((o == n).all(1)[used].mean()) if used.any() else 0.0


def colour_dist(old_t, new_t):
    """타일 0..255 평균색 차이(둘 다 반 이상 덮인 타일)."""
    def mean(t):
        a = t[..., 3:4].astype(np.float32) / 255
        cov = a.mean((1, 2, 3))
        m = (t[..., :3] * a).sum((1, 2)) / np.maximum(a.sum((1, 2)), 1e-3)
        return m, cov
    mo, co = mean(old_t)
    mn, cn = mean(new_t[:256])
    ok = (co > 0.5) & (cn > 0.5)
    if not ok.any():
        return 1e9
    return float(np.median(np.abs(mo - mn)[ok].sum(1)))


def sign_overlays(o, cp_old, ts_old, opaque):
    """간판 칸: {(x, y): [(타일, 깊이), ...]} — 칸에 보이는 SIGNS 타일과 그 합성 레이어 깊이(원본 타일은 0).
    엔진은 그 칸을 신4 로 그린 위에 이 구4 타일만 얹는다(바닥·벽은 신4 이웃과 같게)."""
    name = {k: SIGNS.get(hashlib.sha1(ts_old[k * 128:k * 128 + 128]).hexdigest()) for k in range(256)}
    if not any(name.values()):
        return {}, Counter()
    per_value = {}
    for v in np.unique(o).tolist():
        if v >= 0x8000:
            k = (v >> 6) & 0x1ff
            stack = ([(k, 0)] if k < 256 else []) + [(int(t), l) for l, t in enumerate(cp_old[k, :14]) if t]
        elif v < 0x4000:
            stack = [((v >> 6) & 0xff, 0)]
        else:
            stack = []
        vis, cover = [], np.zeros((16, 16), bool)
        for t, l in reversed(stack):
            if (opaque[t] & ~cover).any():
                vis.append((t, l))
            cover |= opaque[t]
        per_value[v] = [(t, l) for t, l in reversed(vis) if name[t]]
    def halves(x, y):
        if not (0 <= x < W and 0 <= y < H):
            return set()
        return {name[t] for t, _ in per_value[int(o[y, x])]}

    out, names = {}, Counter()
    for y in range(H):
        for x in range(W):
            sl = per_value[int(o[y, x])]
            if not sl:
                continue
            n, half = name[sl[0][0]]
            pair = (n, 'R') in halves(x + 1, y) if half == 'L' else (n, 'L') in halves(x - 1, y)
            if pair:
                out[(x, y)] = sl
                names[n] += 1
    return out, names


class Emblems:
    """타일셋마다 EMBLEM_REFS 와 같은 그림인 타일 번호. 타일셋마다 색조가 달라(금빛 교차검이 주황·노랑) 불투명 자리가
    EMBLEM_MASK 이상 같고, 둘 다 불투명한 픽셀의 밝기 상관이 EMBLEM_CORR 보다 큰 타일을 같은 그림으로 본다."""
    def __init__(self, new):
        self.new, self.cache = new, {}
        self.refs = [new.tiles(ts)[k] for ts, k in EMBLEM_REFS]

    def __call__(self, ts):
        if ts not in self.cache:
            t = self.new.tiles(ts)
            ta = t[..., 3] > 128
            tl = t[..., :3].astype(np.float32).mean(-1)
            found = set()
            for r in self.refs:
                ra = r[..., 3] > 128
                rl = r[..., :3].astype(np.float32).mean(-1)
                for k in np.nonzero((ta == ra[None]).mean((1, 2)) >= EMBLEM_MASK)[0].tolist():
                    both = ta[k] & ra
                    if both.sum() < 64:
                        continue
                    x, y = tl[k][both], rl[both]
                    x, y = x - x.mean(), y - y.mean()
                    if (x * y).sum() > EMBLEM_CORR * np.sqrt((x * x).sum() * (y * y).sum()) + 1e-6:
                        found.add(k)
            self.cache[ts] = found
        return self.cache[ts]


def grow(region, seed, most):
    """region 의 4방향 연결 덩어리 중 seed 칸이 있고 칸 수가 most 이하인 덩어리의 칸들."""
    out = np.zeros_like(region)
    seen = np.zeros_like(region)
    for sy, sx in zip(*np.nonzero(region & seed)):
        if seen[sy, sx]:
            continue
        comp, stack = [], [(sy, sx)]
        seen[sy, sx] = True
        while stack:
            y, x = stack.pop()
            comp.append((y, x))
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < H and 0 <= xx < W and region[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        if len(comp) <= most:
            for y, x in comp:
                out[y, x] = True
    return out


def cell_tiles(floor, main, top, comp):
    """장식 칸 하나의 신4 타일들(바닥, 칸, 위 레이어)."""
    ts = []
    if floor != 0xffff:
        ts.append(int(floor))
    if main < 0xfffd:
        if main & 0x8000:
            k = main & 0x7fff
            if k < len(comp):
                ts += [int(t) for t in comp[k][:14] if t]
        else:
            ts.append(int(main))
    if top != 0xffff:
        ts.append(int(top))
    return ts


def spots(cells):
    """칸 목록을 8방향으로 이은 덩어리마다 (가운데 x, 가운데 y, 칸 수)."""
    left, out = set(cells), []
    while left:
        stack = [left.pop()]
        comp = []
        while stack:
            y, x = stack.pop()
            comp.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if (y + dy, x + dx) in left:
                        left.discard((y + dy, x + dx))
                        stack.append((y + dy, x + dx))
        ys, xs = zip(*comp)
        out.append(((min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2, len(comp)))
    return sorted(out, key=lambda e: (e[1], e[0]))


def emblem_cover(floor, main, top, comp, emblem, oh, o, ft, signs):
    """신4 문장 타일이 보이는 칸을 옆 벽 그림으로 덮는다. 바꾼 칸 목록.
    구4 간판(signs) 가까이(가로 EMBLEM_NEAR 칸, 세로 2칸 안)의 문장 칸은 간판이 붙은 벽을 그대로 잇는다: 간판 줄에서 간판
    바로 왼쪽(없으면 오른쪽)의 문장 없는 칸을 찾아 그 세로줄의 같은 줄 칸 그림을 쓴다(윗줄은 윗줄, 아랫줄은 아랫줄).
    그 밖의 문장 칸은 같은 줄의 가장 가까운 칸(구4 높이가 같고 문장이 없는 칸) 그림을 쓴다.
    장식을 쓰지 않는 칸(fffe: 구4 칸 번호의 신4 합성과 기본 바닥 ft 로 그림)도 그 그림에 문장이 있으면 바꾸고, 그런 칸도
    옆 칸 그림으로 쓴다."""
    def picture(y, x):
        """(바닥, 칸, 위) 또는 None(구4 타일로 그리는 칸)."""
        if main[y, x] == 0xfffd:
            return None
        if main[y, x] != 0xfffe:
            return int(floor[y, x]), int(main[y, x]), int(top[y, x])
        v = int(o[y, x])
        if 0x4000 <= v < 0x8000:
            return None
        key = 0x8000 | ((v >> 6) & 0x1ff) if v >= 0x8000 else (v >> 6) & 0xff
        fl = ft.get(key, 0xffff)
        return None if fl == 0xfffd else (fl, key, 0xffff)

    pic = {(y, x): picture(y, x) for y in range(H) for x in range(W)}
    has = {k for k, p in pic.items() if p and emblem.intersection(cell_tiles(*p, comp))}
    sign = {(y, x) for x, y in signs}

    def plain(y, x):
        return 0 <= x < W and (y, x) not in has and (y, x) not in sign and pic[y, x] is not None

    def wall_column(sy, sx):
        """간판 칸 (sy, sx) 이 붙은 벽: 간판 줄에서 간판 바로 왼쪽(없으면 오른쪽)의 문장 없는 칸 세로줄."""
        xl = sx
        while (sy, xl - 1) in sign:
            xl -= 1
        xr = sx
        while (sy, xr + 1) in sign:
            xr += 1
        for start, step in ((xl - 1, -1), (xr + 1, 1)):
            for d in range(EMBLEM_NEAR):
                c = start + step * d
                if plain(sy, c):
                    return c
        return None

    src = {}
    for y, x in has:
        near = [(abs(sx - x) + abs(sy - y), sy, sx) for sy, sx in sign
                if abs(sx - x) <= EMBLEM_NEAR and abs(sy - y) <= 2]
        if near:
            _, sy, sx = min(near)
            c = wall_column(sy, sx)
            if c is not None and plain(y, c):
                src[y, x] = pic[y, c]
                continue
        for d in range(1, 6):
            for xx in (x - d, x + d):
                if plain(y, xx) and oh[y, xx] == oh[y, x]:
                    src[y, x] = pic[y, xx]
                    break
            if (y, x) in src:
                break
    for (y, x), (f, m, t) in src.items():
        floor[y, x], main[y, x], top[y, x] = f, m, t
    return list(src)


def fill_placeholders(floor, main, top, key, ft):
    """장식을 쓰지 않는 칸(fffe) 중 기본 바닥표가 구4 타일로 그리라는(fffd: 신4 그 번호 타일이 자리표시) 원본 타일 칸을,
    FILL_NEAR 칸 안의 가장 가까운 같은 구4 칸 값의 장식 칸(신4 가 그 자리에 그린 그림) 그림으로 채운다. 높이가 달라 장식을
    못 쓴 칸이 구4 땅 무늬로 튀어 보이는 것(현자의 관 북쪽 문 둘레)을 막는다. 바꾼 칸 목록. 물처럼 신4 도 자리표시로
    두는 번호는 같은 번호 장식 칸도 자리표시라 그대로 남는다."""
    src = {}
    for y, x in zip(*np.nonzero(main == 0xfffe)):
        k = int(key[y, x])
        if k >= 0x8000 or ft.get(k, 0xffff) != 0xfffd:
            continue
        best = None
        for yy in range(max(0, y - FILL_NEAR), min(H, y + FILL_NEAR + 1)):
            for xx in range(max(0, x - FILL_NEAR), min(W, x + FILL_NEAR + 1)):
                if int(key[yy, xx]) == k and main[yy, xx] < 0xfffd:
                    d = abs(yy - y) + abs(xx - x)
                    if best is None or d < best[0]:
                        best = (d, yy, xx)
        if best:
            src[y, x] = best[1:]
    for (y, x), (yy, xx) in src.items():
        floor[y, x], main[y, x], top[y, x] = floor[yy, xx], main[yy, xx], top[yy, xx]
    return [(int(y), int(x)) for y, x in src]


def fill_floor(floor, main, top, key, ft):
    """장식을 쓰지 않는 칸(fffe) 중 기본 바닥표에 바닥이 없는(신4 배치가 그 번호를 쓰지 않아 통계가 없는) 칸은 신4 합성만
    바닥 없이 그려져, 반투명 그림자 픽셀이 검게 나온다(세타 창고 술통 옆 검은 초승달·잘린 모서리). 그런 칸을 장식
    칸으로 바꿔 구4 칸 값의 신4 합성·타일을 그대로 쓰고, 바닥은 FILL_NEAR 칸 안의 가장 가까운(같은 줄 우선) 바닥 있는
    칸의 바닥을 깐다. 바꾼 칸 목록."""
    def floor_at(y, x):
        if main[y, x] == 0xfffd:
            return None
        if main[y, x] == 0xfffe:
            f = ft.get(int(key[y, x]), 0xffff)
            return None if f in (0xffff, 0xfffd) else f
        return None if floor[y, x] == 0xffff else int(floor[y, x])
    src = {}
    for y, x in zip(*np.nonzero(main == 0xfffe)):
        k = int(key[y, x])
        if ft.get(k, 0xffff) != 0xffff:
            continue
        best = None
        for yy in range(max(0, y - FILL_NEAR), min(H, y + FILL_NEAR + 1)):
            for xx in range(max(0, x - FILL_NEAR), min(W, x + FILL_NEAR + 1)):
                f = floor_at(yy, xx)
                if f is not None:
                    d = (abs(yy - y) * 2 + abs(xx - x), yy, xx)
                    if best is None or d < best[0]:
                        best = (d, f)
        if best:
            src[y, x] = (best[1], k)
    for (y, x), (f, k) in src.items():
        floor[y, x], main[y, x], top[y, x] = f, k, 0xffff
    return [(int(y), int(x)) for y, x in src]


def floor_textures(surf, cand):
    """땅 타일 → 무늬 번호. 위아래·옆으로 붙은 횟수가 두 타일 중 적은 쪽 개수의 FLOOR_JOIN 이상인 타일끼리 한 무늬
    (되풀이 무늬의 타일들, 깔개와 그 테두리·둘레 바닥). 무늬가 다른 땅이 맞닿은 경계는 그보다 훨씬 드물다."""
    freq = Counter(surf[cand].tolist())
    adj = Counter()
    for a, b, m in ((surf[:, :-1], surf[:, 1:], cand[:, :-1] & cand[:, 1:]),
                    (surf[:-1], surf[1:], cand[:-1] & cand[1:])):
        for p, q in zip(a[m].tolist(), b[m].tolist()):
            if p != q:
                adj[min(p, q), max(p, q)] += 1
    parent = {t: t for t in freq}

    def find(t):
        while parent[t] != t:
            parent[t] = parent[parent[t]]
            t = parent[t]
        return t
    for (p, q), n in adj.items():
        if n >= FLOOR_JOIN * min(freq[p], freq[q]):
            parent[find(p)] = find(q)
    return {t: find(t) for t in freq}


def floor_fragments(floor, main, top, o, tiles):
    """열린 땅 한가운데 신4 가 다른 무늬로 깐 조각(필딘 광장 회색 둥근 포장 속의 밝은 네모 포장 등)을 둘레 땅으로
    바꾼다. 바꾼 칸 목록. 신4 는 구4 의 바닥 타일이 다른 자리(구4 의 불규칙한 자갈 자리 등)를 다른 무늬로 깔아, 벽·기둥과
    맞지 않는 모서리가 바닥 한가운데 생긴다.

    칸의 땅 타일은 칸 레이어가 원본 타일이고 비어 있지 않으면(불투명 픽셀 FLOOR_EMPTY 이상) 그것(바닥 위에 까는 둥근
    무늬 등), 아니면 바닥 타일(구4 빈 칸 = 맵 바깥은 뺀다). 땅 타일을 무늬(floor_textures)로 묶고, 같은 무늬로 이어진
    덩어리가 다음을 모두 만족하면 조각으로 본다.
    - FLOOR_PIECE_MOST 칸 이하다.
    - 둘레 칸의 FLOOR_OPEN 이상이 덩어리와 구4 높이가 같고 한 무늬(둘레 무늬)의 안쪽 타일(네 이웃이 같은 무늬로만 쓰인
      타일)이다: 평평한 열린 땅에 잘려 들어간 덩어리. 벽·물건으로 둘러싸인 방 바닥, 경계 타일로 이어지는 풀밭·흙은 둔다.
    - 덩어리 가장자리 칸의 땅 타일이 FLOOR_CUT 이상 덩어리 안쪽에도 쓰이고, (칸, 위) 레이어가 FLOOR_CUT 이상 덩어리
      안쪽이나 둘레에도 쓰이는 것이다: 테두리 없이 잘린 무늬. 테두리 타일을 두른 깔개는 둔다.
    - 그 무늬가 맵에서 둘레 무늬의 FLOOR_MINOR 이하다.
    - 덩어리와 둘레의 둘레 무늬 칸 모두 2·3칸 이하 주기로 되풀이되는 포장 무늬다(무늬 자리마다 가장 많은 타일이
      FLOOR_PLAIN 이상): 절벽·방 바닥처럼 손으로 그린 땅은 두기 위해.
    칸마다 둘레 무늬 칸 중 구4 칸 값이 같은 칸(없으면 아무 칸)의 같은 무늬 자리(x·y 를 FLOOR_PERIOD, 2, 3 으로 나눈
    나머지) (바닥, 칸) 짝으로 바꾼다(칸 레이어가 합성 물건이면 바닥만)."""
    cand = (main < 0xfffd) & (floor != 0xffff) & ~((o >= 0x4000) & (o < 0x8000))
    empty = {m for m in np.unique(main[cand]).tolist()
             if m < len(tiles) and (tiles[m][..., 3] > 128).mean() < FLOOR_EMPTY}
    on_main = cand & (main < 0x8000) & ~np.isin(main, list(empty) or [-1])
    surf = np.where(on_main, main, floor)
    tex = floor_textures(surf, cand)
    T = lambda c: tex[int(surf[c])]
    ys, xs = np.nonzero(cand)
    cells_all = list(zip(ys.tolist(), xs.tolist()))
    total = Counter(T(c) for c in cells_all)

    def near(y, x):
        return ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))
    inner_t = defaultdict(set)
    for y, x in cells_all:
        t = T((y, x))
        if all(0 <= yy < H and 0 <= xx < W and cand[yy, xx] and T((yy, xx)) == t for yy, xx in near(y, x)):
            inner_t[t].add(int(surf[y, x]))

    def periodic(cells):
        """칸들의 땅 타일이 2·3칸 이하 주기로 되풀이되는가: 무늬 자리마다 가장 많은 타일이 칸의 FLOOR_PLAIN 이상."""
        for p in (1, 2, 3):
            by = defaultdict(Counter)
            for y, x in cells:
                by[y % p, x % p][int(surf[y, x])] += 1
            if sum(c.most_common(1)[0][1] for c in by.values()) >= FLOOR_PLAIN * len(cells):
                return True
        return False

    pieces, left = [], set(cells_all)
    while left:
        stack = [left.pop()]
        comp = set(stack)
        t = T(stack[0])
        while stack:
            for c in near(*stack.pop()):
                if c in left and T(c) == t:
                    left.discard(c)
                    comp.add(c)
                    stack.append(c)
        if len(comp) > FLOOR_PIECE_MOST:
            continue
        ring = {c for y, x in comp for c in near(y, x) if c not in comp and 0 <= c[0] < H and 0 <= c[1] < W}
        rt = Counter(T(c) for c in ring if cand[c])
        if not rt:
            continue
        r = rt.most_common(1)[0][0]
        heights = {int(o[c]) & 63 for c in comp}
        open_ = sum(1 for c in ring if cand[c] and T(c) == r and int(surf[c]) in inner_t[r]
                    and int(o[c]) & 63 in heights)
        if open_ < FLOOR_OPEN * len(ring) or total[t] > FLOOR_MINOR * total[r]:
            continue
        if not periodic(comp) or not periodic([c for c in ring if cand[c] and T(c) == r]):
            continue
        edge = [c for c in comp if any(n not in comp for n in near(*c))]
        inside = comp - set(edge)
        tiles_in = {int(surf[c]) for c in inside}
        seen = {(int(main[c]), int(top[c])) for c in inside | ring}
        if sum(int(surf[c]) in tiles_in for c in edge) < FLOOR_CUT * len(edge) or \
           sum((int(main[c]), int(top[c])) in seen for c in edge) < FLOOR_CUT * len(edge):
            continue
        pieces.append((comp, r))

    own, any_ = defaultdict(Counter), defaultdict(Counter)   # (무늬, 칸 값, 주기, 자리) / (무늬, 주기, 자리) → (바닥, 칸)
    for y, x in cells_all:
        e = (int(floor[y, x]), int(main[y, x]))
        for p in (FLOOR_PERIOD, 2, 3):
            own[T((y, x)), int(o[y, x]), p, y % p, x % p][e] += 1
            any_[T((y, x)), p, y % p, x % p][e] += 1
    out = []
    for comp, r in pieces:
        for y, x in sorted(comp):
            v = int(o[y, x])
            # 같은 무늬 자리 칸이 적으면(한두 칸은 무늬가 아닌 타일일 수 있다) 2·3칸 주기 자리로 고른다
            cs = [own.get((r, v, p, y % p, x % p)) for p in (FLOOR_PERIOD, 2, 3)]
            cs += [any_.get((r, p, y % p, x % p)) for p in (FLOOR_PERIOD, 2, 3)]
            c = next((c for c in cs if c and c.most_common(1)[0][1] >= 2), None)
            if not c:
                continue
            f, m = c.most_common(1)[0][0]
            if int(main[y, x]) >= 0x8000:
                floor[y, x] = f
            else:
                floor[y, x], main[y, x] = f, m
            out.append((y, x))
    return out


class Coverage:
    """신4 칸 그림이 덮는 비율(바닥·칸·위 레이어를 겹친 불투명도 95% 이상인 픽셀). 신4 의 물·폭포 칸은
    거의 투명한 자리표시 타일이고 그림은 exe 가 따로 그리므로, 덮는 비율이 낮은 칸은 구4 타일로 둔다.
    반투명한 그림자 타일만 있고 밑에 바닥이 없는 칸(물 위 다리 그림자 등)도 덮지 못한 것으로 센다."""
    def __init__(self, tiles, comp):
        self.a = tiles[..., 3].astype(np.float32) / 255
        self.comp, self.cache = comp, {}

    def __call__(self, floor, main, top, seen=False):
        """seen: 덮는 비율 대신 조금이라도 보이는 픽셀(불투명도 5% 이상)의 비율."""
        key = (int(floor), int(main), int(top), seen)
        if key in self.cache:
            return self.cache[key]
        ts = []
        if floor != 0xffff:
            ts.append(floor)
        if main != 0xffff and main & 0x8000:
            k = main & 0x7fff
            if k < 256 and floor == 0xffff:
                ts.append(k)
            if k < len(self.comp):
                ts += [int(t) for t in self.comp[k][:14] if t]
        elif main != 0xffff:
            ts.append(main)
        if top != 0xffff:
            ts.append(top)
        clear = np.ones((16, 16), np.float32)
        for t in ts:
            if t < len(self.a):
                clear *= 1 - self.a[t]
        r = float(((1 - clear) >= (0.05 if seen else 0.95)).mean())
        self.cache[key] = r
        return r


def main(argv):
    old_root, lib, out = argv[:3]
    excluded = set() if '--all' in argv[3:] else EXCLUDED
    if '--exclude' in argv[3:]:
        excluded = set(argv[argv.index('--exclude') + 1].split(','))
    for d in ('tiles', 'comp', 'floor', 'deco', 'keep'):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    O, N = Old(old_root), New(lib)
    scen = N.scenarios()
    by_layout = defaultdict(set)
    by_comp = defaultdict(set)
    ts_codes = defaultdict(set)
    for _, code, lay, ts, cp in scen:
        by_layout[lay].add((ts, cp))
        by_comp[cp].add(ts)
        ts_codes[ts].add(code)

    def night_ts(ts):
        return all(c[-1:].isalpha() for c in ts_codes[ts])
    layouts = {}
    for lay in sorted(by_layout):
        b = N.map(lay)
        if b and b[:4] == b'MAP3' and len(b) >= 4 + 128000:
            layouts[lay] = N.layout(lay)
    comps = {cp: N.comp(cp) for cp in sorted(by_comp) if N.map(cp)}
    print('신4: 시나리오 %d, 배치 %d, 합성표 %d' % (len(scen), len(layouts), len(comps)), flush=True)

    # 구4 맵마다 가장 같은 신4 배치
    best_layout = {}
    report = []
    scenes = list(O.scenes())
    for rid, d in scenes:
        w = struct.unpack_from('<4H', d, 0)
        mt = tag(w[0])
        if mt in best_layout:
            continue
        m = O.rec(w[0])
        if not m or len(m) < W * H * 2:
            best_layout[mt] = None
            continue
        _, oh, ov, oc, oe = old_cells(m)
        best = None
        for lay, a in layouts.items():
            nh, nv, nc = new_cells(a)
            hm = oh == nh
            cm = (ov == nv) & (oc == nc)
            sc = float((hm & cm).mean())
            # 같은 점수면 시나리오가 많이 쓰는 배치(이벤트 전용 사본보다 본 맵)
            if best is None or (round(sc, 3), len(by_layout[lay])) > (round(best[0], 3), len(by_layout[best[1]])):
                best = (sc, lay, float(hm.mean()), float(cm.mean()))
        best_layout[mt] = best
    print('구4 맵 %d 대조' % len(best_layout), flush=True)

    # 기본 바닥: 같은 합성표를 쓰는 신4 배치들에서 칸 값별로 가장 흔한 바닥(0 = 없음은 빼고).
    # 구4 칸 값(원본 256 + 합성 512)마다. 바닥 fffd = 이 값은 구4 타일로 그림.
    stats, floors = {}, {}

    used = {}

    def used_keys(cp):
        """이 합성표를 쓰는 신4 배치들에 나오는 칸 값(합성이면 0x8000|번호)."""
        if cp not in used:
            k = set()
            for lay, a in layouts.items():
                if any(c == cp for _, c in by_layout[lay]):
                    nh, nv, nc = new_cells(a)
                    k |= set(np.unique(np.where(nc, 0x8000 | nv, nv)).tolist())
            used[cp] = k
        return used[cp]

    def floor_table(ts, cp):
        if (ts, cp) in floors:
            return floors[ts, cp]
        if cp not in stats:
            cnt = defaultdict(Counter)
            for lay, a in layouts.items():
                if not any(c == cp for _, c in by_layout[lay]):
                    continue
                nh, nv, nc = new_cells(a)
                key = np.where(nc, 0x8000 | nv, nv).ravel()
                fl = (a[..., 8] | a[..., 9] << 8).ravel()
                for k, f in zip(key.tolist(), fl.tolist()):
                    if f not in (0, 0xffff):
                        cnt[k][f] += 1
            stats[cp] = cnt
        cnt = stats[cp]
        cov = Coverage(N.tiles(ts), comps[cp])
        t = {}
        for k in list(range(256)) + [0x8000 | i for i in range(512)]:
            fl = cnt[k].most_common(1)[0][0] if cnt.get(k) else 0xffff
            if cov(fl, k, 0xffff) < KEEP_BELOW:
                fl = 0xfffd
            t[k] = fl
        floors[ts, cp] = t
        return t

    tiles_done, comp_done = set(), set()
    deco_recs, deco_blank, deco_clash = {}, {}, {}
    deco_removed, deco_emblem, deco_floor, deco_stale, deco_fill, deco_nofloor = {}, {}, {}, {}, {}, {}
    emblems = Emblems(N)
    deco_done = {}
    lines = []
    swaps = defaultdict(list)
    floor_need = set()
    agree_cache = {}
    keep_report, clash_report, change_report = [], [], []
    for rid, d in scenes:
        w = struct.unpack_from('<4H', d, 0)
        mt, tt, ct = tag(w[0]), tag(w[2]), tag(w[3])
        ts_old, cp_old = O.rec(w[2]), O.rec(w[3])
        if not ts_old or len(ts_old) < 0x8000 or not cp_old or len(cp_old) < 512 * 16:
            continue
        bl = best_layout.get(mt)
        if tag(rid) in excluded:
            report.append((tag(rid), mt, '-', '-', '-', '-', '제외(EXCLUDED)'))
            continue
        if mt in REBUILT or tag(rid) in NO_NEW4_LOOK or not bl or bl[0] < SAME_MIN or bl[2] < SAME_HEIGHT_MIN:
            report.append((tag(rid), mt, bl[1] if bl else '-', '%.4f' % bl[0] if bl else '-',
                           '%.4f' % bl[2] if bl else '-', '%.4f' % bl[3] if bl else '-',
                           '제외(신4 가 다시 만든 맵)'))
            swaps[w[2]].append((tag(rid), w, bl[1] if bl else None))
            continue
        cands = set()
        use_deco = False
        if bl and bl[3] >= 0.6:
            cands |= by_layout[bl[1]]
            use_deco = bl[3] >= DECO_CELL and bl[2] >= DECO_HEIGHT
        if ct not in agree_cache:
            agree_cache[ct] = {cp: comp_agree(cp_old, comps[cp]) for cp in comps}
        agree = agree_cache[ct]
        lim = COMP_MIN_DECO if use_deco else COMP_MIN
        cands = {(ts, cp) for ts, cp in cands if agree.get(cp, 0) >= lim}
        if not cands:
            use_deco = False
            for cp, a in agree.items():
                if a >= 0.9:
                    cands |= {(ts, cp) for ts in by_comp[cp]}
        if not cands:
            report.append((tag(rid), mt, '-', '-', '-', '-', '짝 없음'))
            continue
        # 신4 의 밤·저녁 판 타일셋(코드 끝이 글자인 시나리오, TN4801Z 등)이 후보이면 같은 합성표를 쓰는 낮 타일셋도 후보에
        # 넣고(타일 번호가 같은 짝), 구4 타일과 색이 가까운 쪽을 고른다. 키트 E#1·E#147 은 구4 가 낮 색이라 24, 구4 도
        # 푸른 밤 색인 D#59 는 밤 판 그대로.
        cands |= {(t2, c) for t, c in cands if night_ts(t) for t2 in by_comp[c] if not night_ts(t2)}
        old_t = old_tiles_rgba(ts_old)
        ts, cp = min(cands, key=lambda c: (colour_dist(old_t, N.tiles(c[0])), c))
        if ts not in tiles_done:
            t = N.tiles(ts)
            n = len(t)
            img = np.zeros((((n + 15) // 16) * 16, 256, 4), np.uint8)
            for k in range(n):
                img[(k // 16) * 16:(k // 16) * 16 + 16, (k % 16) * 16:(k % 16) * 16 + 16] = t[k]
            Image.fromarray(img, 'RGBA').save(os.path.join(out, 'tiles', 't%03d.png' % ts))
            tiles_done.add(ts)
        if cp not in comp_done:
            with open(os.path.join(out, 'comp', 'c%03d.txt' % cp), 'w', encoding='ascii') as f:
                for row in comps[cp]:
                    f.write(' '.join('%x' % v for v in row[:14]) + '\n')
            comp_done.add(cp)
        floor_need.add((ts, cp))
        deco = '-'
        if use_deco:
            lay = bl[1]
            deco = '%s_%d' % (mt.replace('#', '_'), lay)
            if deco not in deco_done:
                o, oh, ov, oc, oe = old_cells(O.rec(w[0]))
                a = layouts[lay]
                nh, nv, nc = new_cells(a)
                top = a[..., 6] | a[..., 7] << 8
                floor = a[..., 8] | a[..., 9] << 8
                main = np.where(nc, 0x8000 | nv, nv)
                main = np.where(nv == 0xffff, 0xffff, main)
                # 높이가 같은 칸은 신4 가 그 자리에 그린 그대로(칸·위 레이어·바닥). 높이가 다르면 장식을 쓰지 않는다.
                # 걷는 판정은 구4 그대로(칸 값·높이·합성 마스크)이므로, 신4 가 그 자리에 그린 물건의 높이
                # 마스크(합성표 15번째 u16)가 구4 칸의 마스크와 다르면 그 칸은 장식을 쓰지 않고, 구4 칸 값과
                # 같은 번호의 신4 합성(레이어가 같은 짝)으로 그린다.
                om, nm = old_mask(o, cp_old), new_mask(nv, nc, comps[cp])
                ok = (oh == nh) & ~oe
                clash = ok & (om != nm)
                deco_clash[deco] = (clash & (nm & ~om != 0), clash & (om & ~nm != 0))
                ok &= ~clash
                # 신4 가 구4 물건을 치우거나 옮긴 자리(세타 창고의 술통·상자 등): 높이 마스크가 다른 칸만 구4 번호로 그리면
                # 여러 칸짜리 물건이 반쪽만 남거나 신4 물건과 겹친다. 그래서 칸 값이 신4 와 다른 칸끼리 이어진 덩어리에
                # 마스크가 다른 칸이 하나라도 있으면 덩어리 전체를 구4 칸 번호로 그린다. 물건 무더기 크기(OBJECT_MOST 칸)까지만:
                # 그보다 큰 덩어리는 신4 가 그 구역을 다시 꾸민 것이라 신4 그림을 그대로 둔다.
                # 덩어리는 구4 합성 칸 중 그 번호를 신4 도 이 합성표의 배치에서 쓰는 칸만 잇는다(원본 타일 칸은 땅이 많고,
                # 신4 가 쓰지 않는 번호는 신4 합성표에 옛 조각이 남아 있다).
                differ = (oh == nh) & ~oe & ~((ov == nv) & (oc == nc)) & (o >= 0x8000)
                differ &= np.isin(0x8000 | ((o >> 6) & 0x1ff), list(used_keys(cp)))
                removed = grow(differ, clash, OBJECT_MOST) & ok
                deco_removed[deco] = int(removed.sum())
                ok &= ~removed
                main = np.where(ok, main, 0xfffe)
                floor = np.where(floor == 0, 0xffff, floor)
                # 장식을 쓰지 않는 칸(fffe)은 구4 칸 값과 같은 번호의 신4 합성·타일로 그리는데, 신4 가 그 자리를 구4 보다
                # 높게(절벽 등) 다시 그렸고 이 합성표의 신4 배치가 그 번호를 쓰지 않으면, 합성표에 남은 번호의 그림이 구4 와
                # 맞지 않아 구4 에서 지나가는 자리가 막혀 보인다(현자의 관 북쪽 동굴 입구). 그런 칸은 구4 타일로 그린다.
                key = np.where(o >= 0x8000, 0x8000 | ((o >> 6) & 0x1ff), (o >> 6) & 0xff)
                stale = (main == 0xfffe) & ~((o >= 0x4000) & (o < 0x8000)) & ~np.isin(key, list(used_keys(cp))) & (nh > oh)
                # 한두 칸짜리는 두고 지나가는 자리 크기(STALE_MIN 칸 이상)이면서 신4 가 두 층 이상 높게 그린 칸이 있는
                # 덩어리만(한 층 차이는 밭·덤불처럼 신4 가 땅을 조금 돋운 것)
                stale &= ~grow(stale, stale, STALE_MIN - 1)
                stale = grow(stale, stale & (nh - oh >= 2), H * W)
                main = np.where(stale, 0xfffd, main)
                deco_stale[deco] = list(zip(*np.nonzero(stale)))
                deco_fill[deco] = fill_placeholders(floor, main, top, key, floor_table(ts, cp))
                deco_nofloor[deco] = fill_floor(floor, main, top, key, floor_table(ts, cp))
                deco_floor[deco] = floor_fragments(floor, main, top, o, N.tiles(ts))
                cpa = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16).astype(np.int32)
                signs = sign_overlays(o, cpa, ts_old, old_t[..., 3] > 128)[0]
                deco_emblem[deco] = emblem_cover(floor, main, top, comps[cp], emblems(ts), oh, o, floor_table(ts, cp),
                                                 signs)
                cov = Coverage(N.tiles(ts), comps[cp])
                blank = np.zeros((H, W), bool)   # 신4 가 거의 아무것도 그리지 않는 칸(맵 바깥)
                for y in range(H):
                    for x in range(W):
                        if main[y, x] != 0xfffe and cov(floor[y, x], main[y, x], top[y, x]) < KEEP_BELOW:
                            blank[y, x] = cov(floor[y, x], main[y, x], top[y, x], True) < 0.05
                            main[y, x] = 0xfffd
                deco_blank[deco] = blank
                rec = np.stack([o, floor, main, top], -1).astype('<u2')
                rec.tofile(os.path.join(out, 'deco', deco + '.bin'))
                deco_recs[deco] = rec
                deco_done[deco] = int(ok.sum())
        o = old_cells(O.rec(w[0]))[0]
        cp_arr = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16).astype(np.int32)
        so, names = sign_overlays(o, cp_arr, ts_old, old_t[..., 3] > 128)
        keep = tag(rid).replace('#', '_')
        with open(os.path.join(out, 'keep', keep + '.txt'), 'w', encoding='ascii') as f:
            for (x, y), tl in sorted(so.items(), key=lambda e: (e[0][1], e[0][0])):
                f.write('%d %d sign %s\n' % (x, y, ' '.join('%d:%d' % e for e in tl)))
        # 구4 타일로 그리는 칸(신4 자리표시: 덮는 비율이 낮은 칸) 수
        rec = deco_recs.get(deco)
        ft = floor_table(ts, cp)
        key = np.where(o >= 0x8000, 0x8000 | ((o >> 6) & 0x1ff), (o >> 6) & 0xff)
        empty = (o >= 0x4000) & (o < 0x8000)
        held = np.vectorize(lambda k: ft.get(int(k), 0xffff) == 0xfffd)(key)
        # 구4 칸 값과 같은 번호의 신4 합성으로 그리는 칸 중 높이 마스크가 다른 칸(신4 합성표가 다른 짝)
        om = old_mask(o, cp_old)
        k9 = (o >> 6) & 0x1ff
        nmk = comps[cp][:, 14].astype(np.int32)
        vm = np.where(o >= 0x8000, np.where(k9 < len(nmk), nmk[np.minimum(k9, len(nmk) - 1)], 0), 0)
        vclash = (om != vm) & ~empty
        blank = np.zeros_like(held)
        if rec is not None:
            at = (rec[..., 0] == o) & (rec[..., 2] != 0xfffe)
            held = np.where(at, rec[..., 2] == 0xfffd, held)
            blank = at & deco_blank[deco]
            vclash &= ~at
            fixed = [int((c & (rec[..., 0] == o)).sum()) for c in deco_clash[deco]]
        else:
            fixed = [0, 0]
        clash_report.append((tag(rid), fixed[0], fixed[1], int((vclash & (vm & ~om != 0)).sum()),
                             int((vclash & (om & ~vm != 0)).sum())))
        keep_report.append((tag(rid), mt, tt, ts, ' '.join('%s %d' % e for e in sorted(names.items())),
                            int((held & ~empty).sum()), int((held & ~empty & blank).sum()),
                            len(deco_emblem.get(deco, ())), deco_removed.get(deco, 0),
                            len(deco_floor.get(deco, ()))))
        for kind, cells in (('문장 덮음', deco_emblem.get(deco, ())), ('바닥 무늬 맞춤', deco_floor.get(deco, ())),
                            ('신4 가 안 쓰는 번호라 구4 로', deco_stale.get(deco, ())),
                            ('자리표시 칸을 옆 장식으로', deco_fill.get(deco, ())),
                            ('바닥 없는 칸에 옆 바닥', deco_nofloor.get(deco, ()))):
            for x, y, n in spots(cells):
                change_report.append((tag(rid), kind, x, y, n))
        lines.append('scene\t%s\t%d\t%d\t%s\t%s' % (tag(rid), ts, cp, deco, keep))
        report.append((tag(rid), mt, bl[1] if bl else '-', '%.4f' % bl[0] if bl else '-',
                       '%.4f' % bl[2] if bl else '-', '%.4f' % bl[3] if bl else '-',
                       't%d c%d %s 합성표 일치 %.3f' % (ts, cp, deco, agree[cp])))

    # 신4 가 다시 만든 맵: 구4 타일셋마다 색 파일 하나(palette_swap.choose), 장면마다 palette 줄
    palette_report = []
    for tsr, sc in swaps.items():
        name = tag(tsr).replace('#', '_')
        old_t = old_tiles_rgba(O.rec(tsr))
        why = {t: '신4 에 같은 판이 없음(NO_NEW4_LOOK)' for t, _, _ in sc if t in NO_NEW4_LOOK}
        why.update({t: PALETTE_SKIP[t] for t, _, _ in sc if t in PALETTE_SKIP})
        use = [e for e in sc if e[0] not in why]
        base, note = None, ''
        if use:
            numbered = {}
            for _, w, _ in use:
                for cp, tab in comps.items():
                    if comp_agree(O.rec(w[3]), tab) >= 0.9:
                        numbered.update({ts: N.tiles(ts) for ts in by_comp[cp]})
            base, per, note = palette_swap.choose(
                [(O.rec(w[0]), O.rec(w[3]), lay) for _, w, lay in use], O.rec(tsr), N, by_layout,
                lambda c: min(c, key=lambda e: (colour_dist(old_t, N.tiles(e[0])), e)), numbered)
        if base is not None:
            os.makedirs(os.path.join(out, 'palette'), exist_ok=True)
            palette_swap.write(os.path.join(out, 'palette', name + '.txt'), base, per)
            lines += ['palette\t%s\t%s' % (t, name) for t, _, _ in use]
        for t, w, _ in sc:
            palette_report.append((t, tag(w[0]), tag(tsr), name if base is not None and t not in why else '-',
                                   why.get(t, note)))

    for ts, cp in sorted(floor_need):
        with open(os.path.join(out, 'floor', 't%03d_c%03d.txt' % (ts, cp)), 'w', encoding='ascii') as f:
            for k, fl in sorted(floor_table(ts, cp).items()):
                if fl != 0xffff:
                    f.write('%x %x\n' % (k, fl))

    with open(os.path.join(out, 'maps.tsv'), 'w', encoding='utf-8') as f:
        f.write('# Lantern 신4 맵 팩 (make_map_pack.py): scene <구4 장면> <신4 타일셋> <신4 합성표> <장식> <남김>\n')
        f.write('#   palette <구4 장면> <palette/ 의 색 파일>  (구4 타일 그대로, 색만 신4 쪽으로)\n')
        f.write('\n'.join(lines) + '\n')
    with open(os.path.join(out, 'report.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t맵\t신4 배치\t높이+칸 일치\t높이 일치\t칸 일치\t짝\n')
        for r in report:
            f.write('\t'.join(map(str, r)) + '\n')
    with open(os.path.join(out, 'palette.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t맵\t구4 타일셋\t색 파일(- = 구4 색 그대로)\t방법 또는 뺀 까닭\n')
        for r in palette_report:
            f.write('\t'.join(map(str, r)) + '\n')
    with open(os.path.join(out, 'keep.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t맵\t구4 타일셋\t신4 타일셋\t구4 간판 칸\t자리표시라 구4 로 그리는 칸\t그중 신4 가 아무것도 그리지 않는 칸(맵 바깥)'
                '\t신4 문장을 옆 벽으로 덮은 칸\t신4 가 비운 구4 물건 칸(구4 번호로 그림)\t구4 배치에 맞춘 신4 바닥 무늬 칸\n')
        for r in keep_report:
            f.write('\t'.join(map(str, r)) + '\n')
    with open(os.path.join(out, 'changes.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t바꾼 것\t가운데 x\t가운데 y\t칸 수\n')
        for r in change_report:
            f.write('\t'.join(map(str, r)) + '\n')
    with open(os.path.join(out, 'collision.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t신4 물건이 구4 빈 자리(장식 대신 같은 번호 합성)\t신4 빈 자리가 구4 물건(장식 대신 같은 번호 합성)'
                '\t남은 것: 신4 물건이 구4 빈 자리\t남은 것: 신4 빈 자리가 구4 물건\n')
        for r in clash_report:
            f.write('\t'.join(map(str, r)) + '\n')
    print('장면 %d 짝, 타일셋 %d, 장식 맵 %d' % (len(lines), len(tiles_done), len(deco_done)))


if __name__ == '__main__':
    main(sys.argv[1:])
