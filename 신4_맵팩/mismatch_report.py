"""신4 맵 팩 그림과 구4 걷는 판정이 어긋나는 자리 찾기.

사용: python -X utf8 mismatch_report.py <구4 게임 폴더(DATA_A.DAT …)> <신4 LIB 폴더> <팩 폴더> <출력 폴더> [장면,…]

팩은 그림만 바꾸고 걷기·높이는 구4 맵 그대로다. 신4 가 구역을 다르게 지은 곳에서 팩이 신4 그림을 그리면, 그림은
신4 의 높이·물건 짜임을 보여 주는데 걷는 판정은 구4 를 따른다. 칸마다 두 쪽의 걷는 판정을 엔진과 같은 식으로 셈해 견준다.

구4 쪽: 구4 칸 값(낮은 6비트 높이, 합성이면 합성표 +14 u16 높이 마스크)으로 Scene::solid(src/scene.cpp) 를 셈하고,
  인물(두 줄, 프레임 마스크 0x77)이 입구마다 그 입구의 움직이는 범위 안에서 걸어 닿는 자리를 모두 찾는다(lua/field.lua
  try_step: 한 칸씩 8방향, 한 층 오르기, 떨어지기, 다섯 층 이상 낭떠러지는 못 감, 다른 인물은 뺌). 닿는 자리의 발 두 칸을
  '닿는 칸'으로, 그 칸에서 가장 낮은 높이를 그 칸 높이로 삼는다. 방 장면은 방(32×16)마다 따로 걷고(field.lua set_room),
  입구에서 닿지 않은 방은 그 방의 가장 큰 덩어리를 쓴다.
  칸 하나의 '설 수 있음'은 인물 한 줄(마스크 0x07)로 본다: 높이 z 에 서려면 발밑 칸(y+1)이 z-1 에서 막혀 있고 몸 칸
  (y, y-1, y-2)이 z, z+1, z+2 에서 비어 있어야 한다.
그림 쪽: 칸마다 팩이 그리는 그림(엔진 Scene::pack_cell 과 같은 순서: 칸 장식, 같은 값 첫 장식 칸, 바닥표·번호)이 어디서
  왔는지 정하고, 그 그림이 신4 에서 가지는 높이·마스크를 칸의 '그림 판정'으로 삼는다.
  - 신4 배치의 그 칸 그림 그대로(칸·위 레이어가 배치와 같음): 신4 배치의 그 칸 높이·마스크
  - 다른 칸의 장식을 빌림(같은 구4 값의 첫 장식 칸, 그림 옮기기): 그 그림이 신4 배치에 있는 칸(빌려 준 칸, 없으면 둘레
    8칸 안에서 칸·위 레이어가 같은 가장 가까운 칸)의 높이·마스크
  - 장식 없이 구4 칸 번호로 그린 신4 합성: 구4 높이에 신4 합성표 그 번호의 마스크(원본 타일은 마스크 없음)
  - 구4 타일 그대로(빈 칸, keep 의 통째 칸, fffd): 구4 그대로
  그 높이·마스크 판으로 같은 셈을 해 그림대로라면 설 수 있는 높이를 구한다.
견주기(구4 에서 빈 칸은 뺌):
  길이 막힘으로 보임 구4 에서 닿는 칸인데 그림대로면 그 높이(±3 안)에 설 수 없음
  막힘이 길로 보임   구4 에서 닿지 않는 칸인데, 닿는 옆 칸(4방향)의 높이 ±1 에 그림대로면 설 수 있고 구4 로는 못 섬
  높이 단차 다름     구4 에서 닿는 칸인데 그림대로면 다른 높이(±1..3)에만 설 수 있고, 그 어긋남이 옆 칸과 다름
                     (높이를 통째로 옮긴 평지는 경계에서만 잡힌다)
걸린 칸을 8방향 한 칸 벌려 이어 구역으로 묶고 칸 수로 줄 세운다. 구역마다 구4 / 팩 / 걷기 표시 세 판 그림을 저장한다.
걷기 표시: 붉은 칸 = 구4 에서 닿지 않는 칸, 하늘색 선 = 닿는 칸끼리 높이가 바뀌는 경계, 노란 테 = 걸린 칸.
같은 맵·같은 구역·같은 칸 수로 걸린 장면들은 한 줄에 모은다.

한계: 스크립트가 바꾸는 칸(op 25/49 복사, op 24 타일 애니메이션)·카메라 범위, 인물(NPC) 판정, 스크립트로만 가는 곳은
보지 않는다. 그림 쪽 판정은 신4 데이터의 높이·마스크이므로, 칸 값·마스크가 구4 와 같은데 신4 타일 그림만 다른 곳(같은
번호의 타일을 신4 가 다른 물건으로 그린 곳: 바로아 북동쪽 건물의 낮은 담과 뒤 통로를 신4 는 기둥 벽으로 그림)이나 바닥
무늬만 다른 곳은 못 잡는다. 그런 곳은 엔진의 걷기 표시(F8, lua/walkview.lua)로 본다. 결과 표 '그림 파일' 열은 출력 폴더 안 파일 이름.
"""
import os
import struct
import sys
from collections import defaultdict

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), '신4_스프라이트팩'))
import ed4lib  # noqa: E402
import ed4dec  # noqa: E402

FILES = ['DATA_%s' % c for c in 'ABCDEFGHIJ'] + ['DATA10', 'DATA11', 'DATA12', 'DATA13']
BASEPAL = bytes.fromhex('0000000c0106010d04070b0c0503090e060b030f090d0e0e060e0a030a06000602050204') + bytes(12)
W, H = 128, 80
ZMAX = 62            # field.lua stand_height 가 보는 가장 높은 높이
ROOM_PART = 20       # 입구에서 닿지 않은 방에서 닿는 자리로 치는 가장 큰 덩어리의 최소 크기(인물 자리 수)
MIN_AREA = 3         # 표에 올리는 구역 최소 칸 수
NEAR = 8             # 옮겨 그린 그림의 신4 배치 자리를 찾는 거리
MARGIN = 4           # 그림 둘레 여백 칸
SCALE = 2
KINDS = ['막힘이 길로 보임', '길이 막힘으로 보임', '높이 단차 다름']


def tag(rid):
    f = rid >> 12
    return ('%s#%d' % ('ABCDEFGHIJ'[f], rid & 0xfff)) if f < 10 else 'DATA%d#%d' % (f, rid & 0xfff)


def rid_of(t):
    f, i = t.split('#')
    return ('ABCDEFGHIJ'.index(f) if len(f) == 1 else int(f[4:])) << 12 | int(i)


class Old:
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


class New:
    """신4 LIB 아카이브(make_map_pack.py 와 같은 읽기)."""
    def __init__(self, lib):
        self.lib, self.arch, self.cache = lib, {}, {}

    def entry(self, i, name='MAP.DAT'):
        key = (name, i)
        if key not in self.cache:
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
        return self.cache[key]

    def comp_mask(self, i):
        b = self.entry(i)
        return np.frombuffer(b[:len(b) // 30 * 30], '<u2').reshape(-1, 15)[:, 14].astype(np.int64)

    def layout(self, i):
        b = self.entry(i)
        if not b or b[:4] != b'MAP3' or len(b) < 4 + 128000:
            return None
        return np.frombuffer(b[4:4 + 128000], np.uint8).reshape(100, 128, 10)[:H].astype(np.int64)


def c4to8(v):
    if v == 0:
        return 0
    x = v * 4 + 3
    return (x << 2) | (x >> 4)


def old_tiles_rgba(ts):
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


# ---------------------------------------------------------------------------------------------
# 걷는 판정 (src/scene.cpp Scene::solid, lua/field.lua probe / land / try_step)

SH = ZMAX + 8        # 높이 판 수


def solid_stack(L, comp, mask):
    """S[h] = 칸이 높이 h 에서 막힘, h = 0..SH-1."""
    hs = np.arange(SH)[:, None, None]
    d = hs - L[None]
    bit = (mask[None] >> np.clip(d, 0, 15)) & 1
    return (L[None] >= hs) | (comp[None] & (d >= 0) & (d < 14) & (bit == 1))


class Walk:
    """인물(두 줄, 프레임 마스크 0x77)의 걷기. 물건(NPC) 판정은 뺀다."""
    M = 0x77

    def __init__(self, L, comp, mask, rooms):
        self.S = solid_stack(L, comp, mask)
        self.b = self.S.tobytes()
        self.ground = ((L == 0) & ~comp).tobytes()   # land: 높이 0 원본 칸 = 땅 없음
        self.rooms = rooms
        self.span = (0, 0x7e, 0, H - 1, 0, H)   # 움직이는 범위 x0, x1, y0, y1 와 높이 판정 줄 ymin, ymax

    def solid(self, x, r, h):
        if x < 0 or x >= W or r < 0 or r >= H or h < 0:
            return False
        if h >= SH:
            return False
        return self.b[(h * H + r) * W + x] != 0

    def rows(self, y):
        if self.rooms:
            y0 = (y // 16) * 16
            return y0, min(y0 + 16, H)
        return self.span[4], self.span[5]

    def probe(self, x, y, z, ymin, ymax):
        wall = floor = 0
        for col in (0, 1):
            fr = y + 1 if y + 1 < ymax else y
            if self.solid(x + col, fr, z - 1):
                floor |= 1 << (4 * col)
            for k in range(4):
                r = y - k
                if r < ymin:
                    break
                if self.solid(x + col, r, z + k):
                    wall |= 1 << (4 * col + k)
        return wall, floor

    def land(self, x, y, z, ymax):
        best = None
        for col in (0, 1):
            h, r, oy, oz = z, y, y, 1
            while True:
                h -= 1
                r += 1
                if h < 0 or r >= ymax:
                    break
                if self.ground[r * W + x + col]:
                    break
                if self.solid(x + col, r, h):
                    oy, oz = r - 1, h + 1
                    break
            if best is None or oz > best[1]:
                best = (oy, oz)
        return best

    def step(self, x, y, z, dx, dy, box, climbing=False):
        nx, ny = x + dx, y + dy
        x0, x1, y0, y1 = box
        if nx < x0 or nx > x1 or ny < y0 or ny > y1:
            return None
        ymin, ymax = self.rows(y)
        m = self.M
        wall, floor = self.probe(nx, ny, z, ymin, ymax)
        if wall & m:
            if not climbing:
                w2, _ = self.probe(x, y - 1, z + 1, ymin, ymax)
                if w2 & m == 0:
                    return self.step(x, y - 1, z + 1, dx, dy, box, True)
            return None
        if floor & m:
            return nx, ny, z
        ly, lz = self.land(nx, ny, z, ymax)
        if lz == 1 or z - lz >= 5:
            return None
        return nx, ly, lz

    def can_stand(self, x, y, z):
        ymin, ymax = self.rows(y)
        wall, floor = self.probe(x, y, z, ymin, ymax)
        return wall & self.M == 0 and floor & self.M != 0

    def reach(self, seeds):
        """닿는 자리 {(x, y, z)}."""
        seen = set()
        st = []
        for s in seeds:
            if s not in seen:
                seen.add(s)
                st.append(s)
        while st:
            x, y, z = st.pop()
            if self.rooms:
                rx, ry = (x // 32) * 32, (y // 16) * 16
                box = (rx, rx + 30, ry, ry + 15)
            else:
                box = self.span[:4]
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                r = self.step(x, y, z, dx, dy, box)
                if r and r not in seen:
                    seen.add(r)
                    st.append(r)
        return seen


def column_bits(S, rooms):
    """칸마다 인물 한 줄(마스크 0x07)이 설 수 있는 높이들의 비트(1 << z), z = 1..ZMAX."""
    y = np.arange(H)
    if rooms:
        ymin = (y // 16) * 16
        ymax = np.minimum(ymin + 16, H)
    else:
        ymin, ymax = np.zeros(H, int), np.full(H, H)
    fr = np.where(y + 1 < ymax, y + 1, y)
    out = np.zeros((H, W), np.int64)
    for z in range(1, ZMAX + 1):
        ok = S[z - 1][fr]
        for k in range(3):
            r = y - k
            body = S[z + k][np.clip(r, 0, H - 1)] & (r >= ymin)[:, None]
            ok = ok & ~body
        out |= ok.astype(np.int64) << z
    return out


# ---------------------------------------------------------------------------------------------
# 팩

def read_pack(pack):
    scenes = []
    for line in open(os.path.join(pack, 'maps.tsv'), encoding='utf-8'):
        p = line.split()
        if p and p[0] == 'scene':
            scenes.append((p[1], int(p[2]), int(p[3]), p[4], p[5]))
    return scenes


class PackScene:
    def __init__(self, pack, ts, cp, deco, keep):
        img = np.array(Image.open(os.path.join(pack, 'tiles', 't%03d.png' % ts)).convert('RGBA'))
        self.tiles = img.reshape(-1, 16, 16, 16, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 16, 4)
        self.comp = [[int(v, 16) for v in l.split()] for l in open(os.path.join(pack, 'comp', 'c%03d.txt' % cp))]
        self.floor = {}
        fp = os.path.join(pack, 'floor', 't%03d_c%03d.txt' % (ts, cp))
        if os.path.exists(fp):
            for l in open(fp):
                a, b = l.split()
                self.floor[int(a, 16)] = int(b, 16)
        self.deco = None
        if deco != '-':
            r = np.fromfile(os.path.join(pack, 'deco', deco + '.bin'), '<u2').astype(np.int64)
            self.deco = r.reshape(H, W, len(r) // (H * W))
        self.whole, self.over = set(), {}
        kp = os.path.join(pack, 'keep', keep + '.txt')
        if keep != '-' and os.path.exists(kp):
            for l in open(kp):
                q = l.split()
                if len(q) < 3:
                    continue
                if len(q) == 3:
                    self.whole.add((int(q[0]), int(q[1])))
                else:
                    self.over[int(q[0]), int(q[1])] = [int(e.split(':')[0]) for e in q[3:]]
        self.first = {}
        if self.deco is not None:
            for i in range(H * W):
                y, x = divmod(i, W)
                if self.deco[y, x, 2] != 0xfffe:
                    self.first.setdefault(int(self.deco[y, x, 0]), i)

    def drawn(self, o, x, y):
        """엔진이 그리는 그림 (바닥, 칸, 위, 출처). 출처: ('old',) 구4 타일, ('own', i) 그 칸 장식,
        ('borrow', i) i 칸 장식, ('number',) 장식 없이 번호."""
        v = int(o[y, x])
        if 0x4000 <= v < 0x8000 or (x, y) in self.whole:
            return None, None, None, ('old',)
        key = 0x8000 | ((v >> 6) & 0x1ff) if v >= 0x8000 else (v >> 6) & 0xff
        src = None
        if self.deco is not None and self.deco[y, x, 0] == v and self.deco[y, x, 2] != 0xfffe:
            src = ('own', y * W + x)
        elif v in self.first:
            src = ('borrow', self.first[v])
        if src:
            d = self.deco.reshape(H * W, -1)[src[1]]
            fl, main, top = int(d[1]), int(d[2]), int(d[3])
        else:
            fl, main, top, src = self.floor.get(key, 0xffff), key, 0xffff, ('number',)
        if main == 0xfffd or fl == 0xfffd:
            return None, None, None, ('old',)
        return fl, main, top, src


# ---------------------------------------------------------------------------------------------
# 그리기

def blit(img, t, X, Y, opaque=False):
    al = np.ones((16, 16, 1), np.float32) if opaque else t[..., 3:4].astype(np.float32) / 255
    r = img[Y:Y + 16, X:X + 16]
    r[...] = (r * (1 - al) + t[..., :3] * al).astype(np.uint8)


def draw_old(img, X, Y, x, y, S):
    if S.oe[y, x]:
        return
    if S.oc[y, x]:
        k = S.ov[y, x]
        if k < 256:
            blit(img, S.told[k], X, Y, True)
        for l in range(14):
            if S.cpo[k][l]:
                blit(img, S.told[S.cpo[k][l]], X, Y)
    else:
        blit(img, S.told[S.ov[y, x]], X, Y, True)


def draw_pack(img, X, Y, x, y, S):
    P = S.pack
    fl, main, top, src = P.drawn(S.o, x, y)
    if src[0] == 'old':
        return draw_old(img, X, Y, x, y, S)
    n = len(P.tiles)
    if fl != 0xffff and fl < n:
        blit(img, P.tiles[fl], X, Y)
    if main != 0xffff and main & 0x8000:
        k = main & 0x7fff
        if k < 256 and fl == 0xffff and k < n:
            blit(img, P.tiles[k], X, Y)
        if k < len(P.comp):
            for t in P.comp[k]:
                if t and t < n:
                    blit(img, P.tiles[t], X, Y)
    elif main != 0xffff and main < n:
        blit(img, P.tiles[main], X, Y)
    if top != 0xffff and top < n:
        blit(img, P.tiles[top], X, Y)
    for t in P.over.get((x, y), []):
        blit(img, S.told[t], X, Y)


def crop(S, x0, x1, y0, y1, flag, path):
    """구4 / 팩 / 걷기 표시 세 판. x1·y1 포함 안 함."""
    w_, h_ = (x1 - x0) * 16, (y1 - y0) * 16
    old = np.zeros((h_, w_, 3), np.uint8)
    new = np.zeros((h_, w_, 3), np.uint8)
    for y in range(y0, y1):
        for x in range(x0, x1):
            X, Y = (x - x0) * 16, (y - y0) * 16
            draw_old(old, X, Y, x, y, S)
            draw_pack(new, X, Y, x, y, S)
    walk = new.astype(np.float32)
    for y in range(y0, y1):
        for x in range(x0, x1):
            if S.oe[y, x]:
                continue
            if not S.reach[y, x]:
                r = walk[(y - y0) * 16:(y - y0) * 16 + 16, (x - x0) * 16:(x - x0) * 16 + 16]
                r[...] = r * 0.45 + np.array([255, 0, 0], np.float32) * 0.55
    walk = walk.astype(np.uint8)
    panels = [Image.fromarray(a).resize((w_ * SCALE, h_ * SCALE), Image.NEAREST) for a in (old, new, walk)]
    gap, head = 12, 18
    big = Image.new('RGB', (w_ * SCALE * 3 + gap * 2, h_ * SCALE + head), (40, 40, 40))
    d = ImageDraw.Draw(big)
    names = ['ED4 (old tiles)', 'map pack', 'walk: red = not reached, cyan = height step, yellow = mismatch']
    c = SCALE * 16
    for n, im in enumerate(panels):
        px = n * (w_ * SCALE + gap)
        big.paste(im, (px, head))
        d.text((px + 2, 2), names[n], fill=(255, 255, 255))
        if n == 2:
            g = S.og
            for y in range(y0, y1):
                for x in range(x0, x1):
                    if not S.reach[y, x]:
                        continue
                    X, Y = px + (x - x0) * c, head + (y - y0) * c
                    if x + 1 < x1 and S.reach[y, x + 1] and g[y, x + 1] != g[y, x]:
                        d.line([(X + c - 1, Y), (X + c - 1, Y + c - 1)], fill=(0, 230, 255), width=2)
                    if y + 1 < y1 and S.reach[y + 1, x] and g[y + 1, x] != g[y, x]:
                        d.line([(X, Y + c - 1), (X + c - 1, Y + c - 1)], fill=(0, 230, 255), width=2)
            for y in range(y0, y1):
                for x in range(x0, x1):
                    if flag[y, x]:
                        X, Y = px + (x - x0) * c, head + (y - y0) * c
                        d.rectangle([X + 2, Y + 2, X + c - 3, Y + c - 3], outline=(255, 230, 0), width=2)
        for x in range(x0 - x0 % 4 + (4 if x0 % 4 else 0), x1, 4):
            d.text((px + (x - x0) * c + 1, head + 1), str(x), fill=(255, 255, 0))
        for y in range(y0 - y0 % 2 + (2 if y0 % 2 else 0), y1, 2):
            d.text((px + 1, head + (y - y0) * c + 1), str(y), fill=(255, 255, 0))
    big.save(path)


# ---------------------------------------------------------------------------------------------

class Scene:
    pass


def components(mask):
    """8방향으로 이어진 칸 덩어리들 [(ys, xs)]."""
    seen = np.zeros(mask.shape, bool)
    out = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        st, cells = [(y0, x0)], []
        seen[y0, x0] = True
        while st:
            y, x = st.pop()
            cells.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < H and 0 <= xx < W and mask[yy, xx] and not seen[yy, xx]:
                        seen[yy, xx] = True
                        st.append((yy, xx))
        out.append(tuple(map(np.array, zip(*cells))))
    return out


def analyse(O, N, pack, entry):
    stag, ts, cp, deco, keep = entry
    rec = O.rec(rid_of(stag))
    w = struct.unpack_from('<4H', rec, 0)
    S = Scene()
    S.tag, S.map = stag, tag(w[0])
    S.rooms = w[1] != 0
    m = O.rec(w[0])
    o = np.frombuffer(m[:W * H * 2], '<u2').reshape(H, W).astype(np.int64)
    S.o, S.oh = o, o & 63
    S.oc = o >= 0x8000
    S.oe = (o >= 0x4000) & ~S.oc
    S.ov = np.where(S.oc, (o >> 6) & 0x1ff, (o >> 6) & 0xff)
    cpo_b = O.rec(w[3])
    S.cpo = np.frombuffer(cpo_b[:512 * 16], np.uint8).reshape(512, 16).astype(np.int64)
    omask_t = S.cpo[:, 14] | S.cpo[:, 15] << 8
    S.om = np.where(S.oc, omask_t[S.ov & 0x1ff], 0)
    S.told = old_tiles_rgba(O.rec(w[2]))
    S.pack = P = PackScene(pack, ts, cp, deco, keep)
    nmask_t = N.comp_mask(cp)

    def cmask(k):
        return int(nmask_t[k]) if k < len(nmask_t) else 0

    # 신4 배치 (장식 맵만)
    lay = None
    if P.deco is not None:
        lay = N.layout(int(deco.rsplit('_', 1)[1]))
        nh = lay[..., 0]
        nv = lay[..., 4] | lay[..., 5] << 8
        nc = (lay[..., 2] & 2) > 0
        lmain = np.where(nv == 0xffff, 0xffff, np.where(nc, 0x8000 | nv, nv))
        ltop = lay[..., 6] | lay[..., 7] << 8
        lfloor = lay[..., 8] | lay[..., 9] << 8
        lfloor = np.where(lfloor == 0, 0xffff, lfloor)
        nm = np.where(nc & (nv < len(nmask_t)), nmask_t[np.minimum(nv, len(nmask_t) - 1)], 0)
        where = defaultdict(list)
        for i in range(H * W):
            where[(int(lmain.flat[i]), int(ltop.flat[i]))].append(i)

    # 그림 판정: 칸마다 (높이, 합성, 마스크)
    PL, PC, PM = S.oh.copy(), S.oc.copy(), S.om.copy()
    S.source = np.zeros((H, W), np.int8)   # 0 구4, 1 신4 배치 그 칸, 2 신4 배치 다른 칸, 3 번호
    for y in range(H):
        for x in range(W):
            if S.oe[y, x]:
                continue
            fl, main, top, src = P.drawn(o, x, y)
            if src[0] == 'old':
                continue
            if (x, y) in P.over:
                continue        # 구4 물건·간판 타일을 얹은 칸: 그림이 구4 판정을 따른다
            j = None
            if lay is not None and src[0] in ('own', 'borrow'):
                i = src[1] if src[0] == 'borrow' else y * W + x
                if lmain.flat[i] == main and ltop.flat[i] == top:
                    j = i
                elif lmain.flat[y * W + x] == main and ltop.flat[y * W + x] == top:
                    j = y * W + x
                else:
                    best = None
                    for c in where.get((main, top), ()):
                        cy, cx = divmod(c, W)
                        dd = max(abs(cy - y), abs(cx - x))
                        if dd <= NEAR and (best is None or dd < best[0]):
                            best = (dd, c)
                    if best:
                        j = best[1]
            if j is not None:
                PL[y, x], PC[y, x], PM[y, x] = nh.flat[j], nc.flat[j], nm.flat[j]
                S.source[y, x] = 1 if j == y * W + x else 2
            else:
                k = main & 0x7fff if main != 0xffff else -1
                if main != 0xffff and main & 0x8000:
                    PC[y, x], PM[y, x] = True, cmask(k)
                else:
                    PC[y, x], PM[y, x] = False, 0
                S.source[y, x] = 3

    wo = Walk(S.oh, S.oc, S.om, S.rooms)
    wp = Walk(PL, PC, PM, S.rooms)
    live = ~S.oe
    ocb = column_bits(wo.S, S.rooms)
    pcb = column_bits(wp.S, S.rooms)
    # 구4 에서 인물이 닿는 자리: 입구마다 그 입구의 움직이는 범위 안에서
    reach = set()
    for ex, ey, ez, span in entrances(rec, S.rooms):
        if span:
            wo.span = span
        seed = None
        if wo.can_stand(ex, ey, ez):
            seed = (ex, ey, ez)
        else:
            for z in range(ZMAX, 0, -1):
                if wo.can_stand(ex, ey, z):
                    seed = (ex, ey, z)
                    break
        if seed and seed not in reach:
            reach |= wo.reach([seed])
    if S.rooms:
        # 방 장면은 방(32×16)마다 따로 걷는다. 입구에서 닿지 않은 방은 그 방에서 가장 큰 덩어리를 닿는 자리로 친다.
        got = {(x // 32, y // 16) for x, y, z in reach}
        for ry in range(H // 16):
            for rx in range(W // 32):
                if (rx, ry) in got:
                    continue
                done, best = set(), set()
                for y in range(ry * 16, ry * 16 + 16):
                    for x in range(rx * 32, min(rx * 32 + 31, W - 1)):
                        bits = int(ocb[y, x])
                        while bits:
                            z = (bits & -bits).bit_length() - 1
                            bits &= bits - 1
                            if (x, y, z) in done or not wo.can_stand(x, y, z):
                                continue
                            part = wo.reach([(x, y, z)])
                            done |= part
                            if len(part) > len(best):
                                best = part
                if len(best) >= ROOM_PART:
                    reach |= best
    zr = defaultdict(set)
    for x, y, z in reach:
        zr[y, x].add(z)
        zr[y, x + 1].add(z)
    S.reach = np.zeros((H, W), bool)
    S.og = np.zeros((H, W), np.int64)
    for (y, x), zs in zr.items():
        S.reach[y, x] = True
        S.og[y, x] = min(zs)
    S.reach &= live
    k1 = np.zeros((H, W), bool)
    k2 = np.zeros((H, W), bool)
    k3 = np.zeros((H, W), bool)
    delta = {}
    for (y, x), zs in zr.items():
        if not live[y, x]:
            continue
        zs = [z for z in zs if ocb[y, x] >> z & 1]
        if not zs:
            continue
        pb = int(pcb[y, x])
        if any(pb >> z & 1 for z in zs):
            delta[y, x] = 0
            continue
        best = None
        for z in zs:
            for dz in (1, -1, 2, -2, 3, -3):
                if 0 < z + dz <= ZMAX and pb >> (z + dz) & 1:
                    if best is None or abs(dz) < abs(best):
                        best = dz
                    break
        if best is None:
            k2[y, x] = True
        else:
            delta[y, x] = best
    for (y, x), dz in delta.items():
        if dz and any(delta.get((y + dy, x + dx), dz) != dz for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0))):
            k3[y, x] = True
    for y in range(H):
        for x in range(W):
            if not live[y, x] or S.reach[y, x]:
                continue
            pb, ob = int(pcb[y, x]), int(ocb[y, x])
            for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                for z in zr.get((y + dy, x + dx), ()):
                    if any(pb >> zz & 1 and not ob >> zz & 1 for zz in (z - 1, z, z + 1) if zz > 0):
                        k1[y, x] = True
    S.kinds = (k1, k2, k3)
    return S


def entrances(rec, rooms):
    """입구 (x, y, z, 범위) (src/scene.cpp parse_entrances). 범위 = 움직이는 범위와 높이 판정 줄: 스크롤 장면은
    입구의 카메라 범위 ds:2..5 로 field.lua set_range 가 정하는 것(x0 .. x1+30, y0 .. y1+15, 줄 y0 .. y1+16),
    방 장면은 None(방마다)."""
    sz, base = (12, 0x26) if rooms else (14, 0x24)
    lim, out, k = len(rec), [], 0
    while base + (k + 1) * sz <= lim:
        e = rec[base + k * sz:base + (k + 1) * sz]
        tl, fl = struct.unpack_from('<2H', e, sz - 4)
        if not (0x24 < tl < len(rec) and 0x24 < fl < len(rec)):
            break
        lim = min(lim, tl, fl)
        span = None
        if not rooms:
            x0, x1, y0, y1 = e[6] & 0x7f, e[7], e[8] & 0x7f, e[9]
            span = (x0, min(x1 + 30, 0x7e), y0, min(y1 + 15, H - 1), y0, min(y1 + 16, H))
        if e[0] < W - 1 and e[1] < H:
            out.append((e[0], e[1], max(1, e[2]), span))
        k += 1
    return out


def main(argv):
    old_root, lib, pack, out = argv[:4]
    only = set(argv[4].split(',')) if len(argv) > 4 else None
    os.makedirs(out, exist_ok=True)
    O, N = Old(old_root), New(lib)
    entries = read_pack(pack)
    groups = defaultdict(list)       # 같은 맵·같은 팩 짝은 한 번만
    for e in entries:
        rec = O.rec(rid_of(e[0]))
        w = struct.unpack_from('<4H', rec, 0)
        groups[(w[0], w[1] != 0, w[2], w[3]) + tuple(e[1:])].append(e)
    scenes = []
    for key, es in groups.items():
        if only and not any(e[0] in only for e in es):
            continue
        S = analyse(O, N, pack, es[0])
        S.names = ','.join(e[0] for e in es)
        scenes.append(S)
        print('%s (%s) 판정' % (S.names, S.map), flush=True)
    rows = {}            # (맵, 구역, 칸 수들) → [장면들, 줄] : 같은 맵을 쓰는 장면의 같은 구역은 한 줄로
    for S in scenes:
        kinds = S.kinds
        flag = np.zeros((H, W), bool)
        for k in kinds:
            flag |= k
        grown = flag.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                grown[max(dy, 0):H + min(dy, 0), max(dx, 0):W + min(dx, 0)] |= \
                    flag[max(-dy, 0):H + min(-dy, 0), max(-dx, 0):W + min(-dx, 0)]
        areas = []
        for ys, xs in components(grown):
            sel = flag[ys, xs]
            ys, xs = ys[sel], xs[sel]
            if len(ys) < MIN_AREA:
                continue
            cnt = tuple(int(k[ys, xs].sum()) for k in kinds)
            areas.append((len(ys), int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max()), cnt))
        areas.sort(key=lambda a: -a[0])
        print('%s (%s): 걸린 칸 %d, 구역 %d' % (S.names, S.map, int(flag.sum()), len(areas)), flush=True)
        stem = S.names.split(',')[0].replace('#', '_')
        for n, (size, x0, x1, y0, y1, cnt) in enumerate(areas):
            key = (S.map, x0, x1, y0, y1, cnt)
            if key in rows:
                rows[key][0].append(S.names)
                continue
            fn = '%s_%02d_%d_%d.png' % (stem, n + 1, x0, y0)
            crop(S, max(0, x0 - MARGIN), min(W, x1 + 1 + MARGIN), max(0, y0 - MARGIN), min(H, y1 + 1 + MARGIN),
                 flag, os.path.join(out, fn))
            kind = ', '.join('%s %d' % (KINDS[i], c) for i, c in enumerate(cnt) if c)
            rows[key] = [[S.names], ('%d..%d, %d..%d' % (x0, x1, y0, y1), size, kind, fn)]
    rows = [(','.join(names),) + r for names, r in rows.values()]
    rows.sort(key=lambda r: -r[2])
    with open(os.path.join(out, '불일치_목록.tsv'), 'w', encoding='utf-8-sig', newline='') as f:
        f.write('장면\t구역 좌표\t칸 수\t종류\t그림 파일\n')
        for r in rows:
            f.write('%s\t%s\t%d\t%s\t%s\n' % r)
    print('구역 %d → %s' % (len(rows), out))


if __name__ == '__main__':
    main(sys.argv[1:])
