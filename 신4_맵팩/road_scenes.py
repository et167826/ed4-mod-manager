"""석별의 길의 풀밭 구역(J#196)을 신4 석별의 길(RD30000·RD30100) 그림으로 만든다.

구4 는 길마다 여러 길이 함께 쓰는 맵 한 장에서 화면을 골라 이어 붙인다(왕도도로 등과 함께 쓰는 DATA12#260).
그림은 장면마다 따로 정하므로(maps.tsv 의 scene 줄과 장식 파일) 이 장면만 바뀌고 같은 맵을 쓰는 다른 길은 그대로다.
신4 는 길을 새로 그려 배치가 구4 와 다르므로 칸을 옮겨 오지 않고, 구4 의 걷는 판정에서 갈 수 있는 자리를 뽑아
  - 갈 수 있는 칸: 풀밭·흙길
  - 갈 수 없는 칸: 신4 처럼 절벽으로 둘러싸인 높은 땅(넓은 곳은 그 위에 갈색 절벽 한 층 더), 절벽이 안 들어가는 좁은 곳은 나무·바위
    (덤불은 구4 에서 지나다니는 풀이라 막는 자리에 쓰지 않는다)
  - 화면 6 의 왼쪽: 배치 313 왼쪽처럼 바다(이 화면을 쓰는 두 방 가운데 위쪽 방만)
로 신4 타일을 깐다. 타일 고르는 규칙은 신4 배치 312·313 이 이웃 칸에 따라 쓰는 번호 그대로다.
신4 처럼 흙길에 발자국이 남고, 신검을 찾아 돌아오기 전까지 비가 온다(steps·rain 줄).
걷는 판정·높이는 구4 그대로이고, 인물이 지나는 칸의 구4 가림(나뭇잎·바위 뒤)은 uncover 줄로 뺀다: 가리는 것은
새로 놓은 나무·바위의 위 타일 깊이로 정한다.
"""
import os
import struct
from collections import deque

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import ship_scenes

W, H = 128, 80
TILES, COMP = 330, 331
SCENES = ('J#196',)
NONE, FLAT, KEEP_OLD = 0xffff, 0xfffe, 0xfffd
# 바닥 4×4 무늬의 첫 타일: 풀, 그늘진 풀, 흙, 높은 땅의 모래
GRASS, DARK, DIRT, SAND = 0xc0, 0xc4, 0xc8, 0xcc

# ---- 걷는 판정(엔진 lua/field.lua 의 try_step·try_climb·land) ----
DIRS = [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]
# 화면마다 다른 화면과 이어질 수 있는 변(왼 위 오른 아래). 맵 +0x5000 의 자리 블록이 이 차례로 놓인다
SIDES = ['LR'] * 4 + ['UD'] * 4 + ['LU', 'UR', 'LD', 'RD', 'LUR', 'LRD', 'LUD', 'URD'] + ['LURD'] * 4


class Walk:
    def __init__(self, rec, cp):
        self.v = np.frombuffer(rec[:W * H * 2], '<u2').reshape(H, W).astype(int)
        c = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16).astype(int)
        self.mask = c[:, 14] | c[:, 15] << 8

    def solid(self, x, r, h):
        if not (0 <= x < W and 0 <= r < H) or h < 0:
            return False
        v = int(self.v[r, x])
        d = h - (v & 63)
        return d <= 0 or (v >= 0x8000 and d < 14 and bool(self.mask[(v >> 6) & 511] >> d & 1))

    def view(self, x, y0, y1):
        self.x0, self.x1, self.y0, self.y1 = x, x + 30, y0, y1 + 15
        self.top, self.end = y0, min(y1 + 16, H)

    def probe(self, x, y, z):
        fr = y + 1 if y + 1 < self.end else y
        wall = any(self.solid(x + c, y - k, z + k) for c in (0, 1) for k in range(3) if y - k >= self.top)
        return wall, any(self.solid(x + c, fr, z - 1) for c in (0, 1))

    def land(self, x, y, z):
        best = None
        for c in (0, 1):
            h, r, at = z, y, (y, 1)
            while True:
                h, r = h - 1, r + 1
                if h < 0:
                    break
                if r >= self.end:
                    if self.solid(x + c, r - 1, h):
                        at = (r - 1, h + 1)
                    break
                v = int(self.v[r, x + c])
                if v & 63 == 0 and v < 0x8000:
                    break
                if self.solid(x + c, r, h):
                    at = (r - 1, h + 1)
                    break
            if best is None or at[1] > best[1]:
                best = at
        return best

    def step(self, x, y, z, climb=True):
        """(x, y, z) 로 한 걸음 옮겨 서는 자리, 못 가면 None."""
        if not (self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1 and x <= 126 and y < H):
            return None
        wall, floor = self.probe(x, y, z)
        if wall:
            return None
        ly, lz = self.land(x, y, z)
        if lz == 1 or z - lz >= 5:
            return None
        return (x, y, z) if floor else (x, ly, lz)

    def reach(self, starts):
        seen, todo = set(starts), deque(starts)
        while todo:
            x, y, z = todo.pop()
            for dx, dy in DIRS:
                p = self.step(x + dx, y + dy, z)
                if p is None and y >= 1 and not self.probe(x, y - 1, z + 1)[0]:
                    p = self.step(x + dx, y - 1 + dy, z + 1)
                if p and p not in seen:
                    seen.add(p)
                    todo.append(p)
        return seen


def room_reach(walk, rec, table):
    """방 장면: {화면 번호: 갈 수 있는 자리}. 같은 화면을 여러 방이 쓰면 합친다."""
    rooms = {(i % 16, i // 16): table[i * 10] & 31 for i in range(256) if not table[i * 10] & 0x80}
    first, n = {}, 0
    for q, sides in enumerate(SIDES):
        for s in sides:
            first[q, s] = struct.unpack_from('<H', rec, 0x5000 + 18 * n)[0]
            n += 1
    out = {}
    for (rx, ry), q in rooms.items():
        ox, oy = (q & 3) * 32, (q >> 2) * 16
        walk.view(ox, oy, oy)
        starts = []
        for s, (dx, dy) in dict(L=(-1, 0), U=(0, -1), R=(1, 0), D=(0, 1)).items():
            w = first.get((q, s), 0x8000)
            if (rx + dx, ry + dy) in rooms and w != 0x8000:
                starts.append((ox + (w & 31), oy + (w >> 5 & 15), w >> 9))
        out.setdefault(q, set()).update(walk.reach(starts))
    return out


# ---- 신4 타일 규칙 ----
def pad(a, n=8):
    return np.pad(a, n, mode='edge')


def shift(a, dx, dy):
    """a 를 (dx, dy) 옆에서 본 값(가장자리는 바깥으로 이어짐)."""
    p = pad(a)
    return p[8 + dy:8 + dy + a.shape[0], 8 + dx:8 + dx + a.shape[1]]


def opened(a, h, w):
    """h×w 네모가 들어가는 자리만 남김(화면 밖으로 이어지는 것으로 봄)."""
    n = 8
    return nd.binary_opening(pad(a, n), np.ones((h, w), bool))[n:-n, n:-n]


def same_outside(a):
    """화면 밖 8칸을 화면 가장자리와 같게(가장자리에 바깥 무늬의 테두리만 걸리지 않게)."""
    return pad(a[8:-8, 8:-8])


def drop_small(a, n):
    lab, k = nd.label(a)
    size = nd.sum(a, lab, range(k + 1))
    return a & (np.asarray(size)[lab] >= n)


def ring(a, tl, mid):
    """모양 a 의 테두리 타일: tl = 왼쪽 위 모서리 번호(3×3), 안쪽과 안으로 꺾인 모서리는 mid."""
    n, e, s, w = (shift(a, *d) for d in ((0, -1), (1, 0), (0, 1), (-1, 0)))
    row = np.where(~n, 0, np.where(~s, 2, 1))
    col = np.where(~w, 0, np.where(~e, 2, 1))
    t = tl + 16 * row + col
    return np.where((row == 1) & (col == 1), mid, t)


def rims(t):
    """높은 땅 t 의 테두리 타일 번호(0x10.., 안쪽 0x21), 0 = 높은 땅 아님."""
    r = ring(t, 0x10, 0x21)
    for (dx, dy), k in (((1, 1), 0x24), ((-1, 1), 0x23), ((1, -1), 0x14), ((-1, -1), 0x13)):
        r = np.where((r == 0x21) & ~shift(t, dx, dy), k, r)
    return np.where(t, r, 0)


def faces(t):
    """높은 땅 t 남쪽의 절벽 앞면 세 줄의 타일 번호, 0 = 없음."""
    h, w = t.shape
    p = pad(t)
    out = np.zeros((h, w), int)

    def up(x, y):
        """(x, y) 위쪽으로 높은 땅까지의 거리(0 = 높은 땅, 9 = 5칸 안에 없음)."""
        return next((d for d in range(6) if p[8 + y - d, 8 + x]), 9)
    for y in range(h):
        for x in range(w):
            d = up(x, y)
            if not 1 <= d <= 3:
                continue
            left, right = up(x - 1, y), up(x + 1, y)
            if right > d:       # 오른쪽 끝(남동 모서리 밑)
                out[y, x] = 0x32 + 16 * d
            elif left > d:      # 왼쪽 끝. 오른쪽 벽이 더 내려가면 밑동이 바닥에 닿지 않는 그림
                out[y, x] = 0x30 + 16 * d if d < 3 or right == 3 else 0x66
            elif right < d:     # 오른쪽 벽이 앞으로 나온 안쪽 모서리
                out[y, x] = 0x33 + 16 * d
            else:
                out[y, x] = 0x31 + 16 * d
    return out


def high_ground(no, least):
    """갈 수 없는 칸 no 안에 앞면 세 줄까지 들어가는 높은 땅. 위아래 높은 땅 사이가 앞면보다 좁으면 메운다."""
    t = no & shift(no, 0, 1) & shift(no, 0, 2) & shift(no, 0, 3)
    for _ in range(4):
        t = opened(t, 2, 3)
        for x in range(t.shape[1]):
            ys = np.nonzero(t[:, x])[0]
            for y0, y1 in zip(ys, ys[1:]):
                if 1 < y1 - y0 <= 5 and no[y0:y1, x].all():
                    t[y0:y1, x] = True
    return drop_small(t, least)


def shadows(t):
    """절벽 밑 땅의 그림자 (칸, 위 타일), 0 = 없음: 왼쪽 옆에 짙게, 앞면 밑과 오른쪽 옆에 옅게."""
    h, w = t.shape
    p = pad(t)
    main, top = np.zeros((h, w), int), np.zeros((h, w), int)

    def up(x, y):
        return next((d for d in range(6) if p[8 + y - d, 8 + x]), 9)
    for y in range(h):
        for x in range(w):
            own, left, right = up(x, y), up(x - 1, y), up(x + 1, y)
            if own <= 3:
                continue
            near = right == 0 and not p[min(8 + y + 2, h + 15), 9 + x]
            if right in (1, 2) or near:
                main[y, x] = 0x48 if right or not p[8 + y + 1, 9 + x] else 0x38
            elif right == 3:
                main[y, x] = 0x58
            if right in (1, 2, 3) and own != 4:
                top[y, x] = (0x95, 0xa5, 0xb5)[right - 1]
            elif left in (2, 3) and own != 4:
                top[y, x] = (0xa1, 0xb1)[left - 2]
            elif own == left == right == 4:
                top[y, x] = 0x75
    return main, top


def noise(rng, h, w, s):
    n = nd.gaussian_filter(rng.standard_normal((h + 32, w + 32)), s)[16:-16, 16:-16]
    return n / n.std()


# 물건: 칸 (dx, dy) → 위 타일. 나무는 신4 배치 312 의 (19..25, 17..23) 그대로, 기준은 밑동 왼쪽 칸
TREE = {(x - 20, y - 23): t for y, x0, ts in (
    (17, 21, (0x13b, 0x13c, 0x13d)), (18, 19, range(0x149, 0x150)), (19, 19, range(0x159, 0x160)),
    (20, 19, range(0x169, 0x170)), (21, 20, range(0x17a, 0x17f)), (22, 20, range(0x18a, 0x18e)),
    (23, 20, range(0x19a, 0x19d))) for x, t in enumerate(ts, x0)}
TREE_FOOT = [(0, -1), (1, -1), (2, -1), (0, 0), (1, 0), (2, 0)]
ROCK = {(0, 0): 0x10b, (1, 0): 0x10c, (0, 1): 0x11b, (1, 1): 0x11c}
ROCKS = [{at: t + d for at, t in ROCK.items()} for d in (0, 0x9b, 0x9d)]     # 볕 든 바위, 이끼 낀 바위 둘
STONES = (0x12b, 0x1c6, 0x1c8, 0x12c)
TRIES = 400                 # 바위 배치를 고르는 횟수
THINGS = {7: ((20, 6), (25, 10))}   # 화면 → 자리를 정해 세우는 나무(밑동 왼쪽 칸)
FLOWERS = (0x113, 0x114, 0x123, 0x124)

# 화면 6 왼쪽의 바다(화면 안 칸): 위는 절벽이 물에 잠기고, 물가 땅이 아래로 갈수록 두 번 물러나며 그 밑에 절벽 앞면이 드러난다.
# 배치 313 의 (0..6, 12..31) 과 같은 타일. 물결 = 물 4×4 무늬, 11 = 그 위에 아래 물가 테두리
SEA_SCREEN, SEA_LAYOUT = 6, 313
# 비가 그치는 구4 플래그: 신4 는 0x110(지하에서 신검을 얻음, 이 뒤에 카나피아의 토마스가 배를 내준다)이 서면 메시지 116 으로
# 끈다. 구4 에서 토마스가 배를 내주는 조건은 잘에게 마지막 신보를 받은 7a.
RAIN_END = 0x7a
RING_RATE = 0.063           # 배치 312·313 은 땅 칸의 이만큼에 고르게 흩어 빗방울 고리 표시(칸 바이트 2 의 0x40)를 뒀다
NO_SEA_ROOM = (9, 9)        # 같은 화면을 쓰는 두 방 (5, 5)·(9, 9) 가운데 바다가 없는 방(maps.tsv room 줄)
SEA_TILE = ((0x1aa, 0x1ab, 0x18e, 0x18f), (0x1ba, 0x1bb, 0x19e, 0x19f), (0x1ac, 0x1ad, 0x1ae, 0x1af), (0x1bc, 0x1bd, 0x1be, 0x1bf))
SEA_LAND = (0x13, 0x23, 0x110, 0x120, 0x121)  # 물가 땅의 테두리. 나머지는 물과 절벽 앞면
SEA_ROWS = {
    3: '150', 4: '160 120 23', 5: '~ 130 110', 6: '~ 140 110', 7: '~ 150 110', 8: '~ 180 110', 9: '~ ~ 110', 10: '~ ~/10 13',
    11: '~ 120 121 121 23', 12: '~ 130 131 143 110', 13: '~ 140 141 53 110', 14: '~ 150 151 153 110', 15: '~/11 160/11 161/11 163/11 13'}


def sea_cells():
    """{(x, y): (칸, 위 타일, 땅인가)}."""
    out = {}
    for y, row in SEA_ROWS.items():
        for x, cell in enumerate(row.split()):
            m, _, k = cell.partition('/')
            m = SEA_TILE[y % 4][x % 4] if m == '~' else int(m, 16)
            out[x, y] = m, int(k, 16) if k else NONE, m in SEA_LAND
    return out


def runs(a):
    """a 에서 가로나 세로로 셋 넘게 이어진 줄의 가운데 칸들."""
    m = np.zeros(a.shape, bool)
    m[1:-1] |= a[:-2] & a[1:-1] & a[2:]
    m[:, 1:-1] |= a[:, :-2] & a[:, 1:-1] & a[:, 2:]
    return m


def piled(todo, room, rest):
    """막힌 칸 todo 를 왼쪽 위부터 차례로 채운 (큰 바위, 작은 바위) [(x, y, 종류)]."""
    left, room, rocks = todo.copy(), room.copy(), []
    h, w = todo.shape
    for need in (4, 3, 2):
        for y in range(8, h - 8):
            for x in range(8, w - 9):
                box = np.s_[y:y + 2, x:x + 2]
                if room[box].all() and rest[y + 1, x:x + 2].all() and rest[box].sum() >= need:
                    rocks.append((x, y, 0))
                    room[box] = left[box] = False
    return rocks, [(x, y, 0) for y, x in zip(*np.nonzero(left))]


def lined(rocks, stones, shape):
    """같은 바위가 셋 넘게 나란한 무리: (그 무리의 칸, 나머지 바위의 칸). 무리 = 서로 닿은 바위들."""
    big, small = {r[:2] for r in rocks}, np.zeros(shape, bool)
    for x, y, _ in stones:
        small[y, x] = True
    on, hit = small.copy(), runs(small)
    for x, y in big:
        on[y:y + 2, x:x + 2] = True
        hit[y, x] |= any((x - dx, y - dy) in big and (x + dx, y + dy) in big for dx, dy in ((2, 0), (0, 2)))
    lab, _ = nd.label(on, np.ones((3, 3), bool))
    again = np.isin(lab, np.unique(lab[hit])) & on
    return again, on & ~again


def boulders(todo, room, rest, rng):
    """막힌 칸 todo 를 채우는 (큰 바위 [(x, y, 종류)], 작은 바위 [(x, y, 종류)]). room = 큰 바위가 걸쳐도 되는 칸.
    같은 줄에 셋이 나란히 서지 않게 여러 번 흩어 놓아 보고 고른다. 작은 바위가 셋 이어지면 가운데를 비운다: 양옆이 막힌
    한 칸 틈이라 두 칸 너비의 인물이 들어갈 자리로 보이지 않는다."""
    spots = [(x, y) for y, x in zip(*np.nonzero(room[:-1, :-1] & room[:-1, 1:] & rest[1:, :-1] & rest[1:, 1:] & todo[1:, :-1] & todo[1:, 1:]))]
    best, low = ([], np.zeros(todo.shape, bool)), np.inf
    for _ in range(TRIES):
        left, used, rocks = todo.copy(), np.zeros(todo.shape, bool), {}
        cost = 0.0
        for i in rng.permutation(len(spots)):
            x, y = spots[i]
            box = np.s_[y:y + 2, x:x + 2]
            if used[box].any() or rng.random() < 0.15:
                continue
            near = [rocks[p] for p in ((x - 2, y), (x + 2, y), (x, y - 2), (x, y + 2), (x - 2, y - 1), (x + 2, y - 1), (x - 2, y + 1), (x + 2, y + 1)) if p in rocks]
            kinds = [k for k in range(len(ROCKS)) if k not in near] or list(range(len(ROCKS)))
            rocks[x, y] = kinds[rng.integers(len(kinds))]
            used[box], left[box] = True, False
        for x, y in rocks:
            for dx, dy in ((2, 0), (0, 2)):
                if (x + dx, y + dy) in rocks:
                    cost += 2 if (x + 2 * dx, y + 2 * dy) not in rocks else 30
        while runs(left).any():
            ys, xs = np.nonzero(runs(left))
            i = rng.integers(len(ys))
            left[ys[i], xs[i]] = False
            cost += 1.5
        cost += 0.4 * left.sum()
        if cost < low:
            best, low = ([(x, y, k) for (x, y), k in rocks.items()], left), cost
    rocks, left = best
    stones = {}
    for y, x in zip(*np.nonzero(left)):
        near = {stones.get(p) for p in ((x - 1, y), (x, y - 1), (x - 1, y - 1), (x + 1, y - 1))}
        kinds = [k for k in range(len(STONES)) if k not in near] or [0]
        stones[x, y] = kinds[rng.integers(len(kinds))]
    return sorted(rocks, key=lambda r: r[1]), [(x, y, k) for (x, y), k in stones.items()]


def paint(go, body, ground, rng, sea, things=(), seed=0):
    """한 화면(칸 배열 go = 갈 수 있는 칸, body = 인물이 겹치는 칸)의 (바닥, 칸, 위, 위 깊이). sea = sea_cells() 또는 빈 것."""
    # 화면 밖 8칸까지 이어진 것으로 보고 깐 뒤 화면만 남긴다: 위쪽 밖의 높은 땅에서 앞면이 화면 안으로 내려온다
    screen = np.pad(np.ones(go.shape, bool), 8)
    go, body = pad(go), pad(body)
    h, w = go.shape
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    no = ~go
    wet, shore = np.zeros((h, w), bool), np.zeros((h, w), bool)
    if sea:
        for (x, y), (_, _, land) in sea.items():
            wet[8 + y, 8 + x] = not land
            if y > min(SEA_ROWS):
                shore[8 + y, :8 + x + 2] = True
        wet[:, :8] = wet[:, 8:9]
        wet[-8:], shore[-8:] = wet[-9], shore[-9]
    t = high_ground(no & ~shore, 6)
    rim, face = rims(t), faces(t)
    wall = t | (face > 0) | wet
    shore &= ~wall | wet
    rest = no & ~wall & screen
    # 바닥: 절벽 둘레는 그늘진 풀, 가운데로 갈수록 풀과 흙길
    far = nd.distance_transform_cdt(~wall, 'chessboard') if wall.any() else np.full((h, w), 9)
    grass = same_outside(opened(~wall & (far >= 2) & (far + noise(rng, h, w, 2.0) * 0.7 >= 2.3), 2, 2)) & ~wall
    if sea:
        grass = (grass | nd.binary_dilation(shore, np.ones((3, 5), bool))) & ~wall & ~shore
    dirt = opened(nd.binary_erosion(grass, np.ones((3, 3), bool), border_value=1) & go
                  & (far + noise(rng, h, w, 2.5) * 0.9 >= 4.0), 2, 3)
    dirt = same_outside(drop_small(dirt, 12)) & grass
    floor = np.where(dirt, DIRT, np.where(grass, GRASS, DARK)) + phase
    main = np.where(dirt, ring(dirt, 0x92, 0xa3), np.where(grass, ring(grass, 0x08, 0x19), 1))
    dark, top = shadows(t)
    main = np.where((main == 1) & (dark > 0), dark, main)
    top = np.where((top > 0) & ~wall & ~dirt, top, NONE)
    floor = np.where(shore, SAND + phase, floor)
    main = np.where(shore, ring(shore | wall, 0x92, 1), main)
    top = np.where(shore, NONE, top)
    main = np.where(rim > 0, 0x8000 | (rim - 0x0c), main)
    main = np.where(face > 0, 0x8000 | (face - 0x0c), main)
    main = np.where(face == 0x66, 0x8064, main)
    # 높은 땅 위: 모래와 풀 무늬, 넓은 곳은 갈색 절벽 한 층 더
    inner = rim == 0x21
    deep = nd.binary_erosion(t, np.ones((5, 5), bool), border_value=1)
    turf = same_outside(opened(deep & (noise(rng, h, w, 1.8) > 0.1), 2, 2)) & inner
    sand = t & ~turf
    floor = np.where(inner, np.where(turf, GRASS, SAND) + phase, floor)
    main = np.where(inner, np.where(sand, ring(sand | ~t, 0x92, 0x8015), 0x8015), main)
    t2 = high_ground(deep & (noise(rng, h, w, 2.2) > -0.5), 8)
    r2, f2 = rims(t2), faces(t2)
    second = np.where(r2 > 0, r2, f2)
    has2 = (second > 0) & (second != 0x21)
    top = np.where(has2, 0x200 + second, top)
    depth = np.full((h, w), FLAT)
    for (x, y), (m, k, _) in sea.items():
        main[8 + y, 8 + x], top[8 + y, 8 + x] = m, k
        if m >= 0x130:
            floor[8 + y, 8 + x] = DARK + phase[8 + y, 8 + x]
    free = ~has2 & ~wet

    def put(cells, x, y, foot=None):
        """foot = 땅에 닿는 줄(그 위는 인물이 뒤로 지나감), None = 깔린 것."""
        for (dx, dy), k in cells.items():
            i, j = x + dx, y + dy
            if 0 <= i < w and 0 <= j < h:
                top[j, i] = k
                if foot is not None and not main[j, i] & 0x8000:
                    depth[j, i] = ground + min(1 + foot - dy, 5)
                free[j, i] = False

    trees = []

    def tree(x, y):
        """밑동 왼쪽 칸이 (x, y) 인 나무를 둘 수 있으면 둔다."""
        if any(abs(x - a) < 7 and abs(y - b) < 6 for a, b in trees):
            return False
        on = [(x + dx, y + dy) for dx, dy in TREE if 0 <= x + dx < w and 0 <= y + dy < h]
        # 인물이 겹치는 칸은 나무 앞뒤로 제대로 겹치도록 절벽이 아니어야 한다
        if not all(free[j, i] and not (body[j, i] and wall[j, i]) for i, j in on):
            return False
        # 잎에 가려 보이지 않는 막힌 칸이 밑동 둘레 밖에 있으면 안 된다
        if any(rest[j, i] and not (x - 1 <= i <= x + 3 and y - 2 <= j <= y) for i, j in on):
            return False
        put(TREE, x, y, 0)
        trees.append((x, y))
        return True
    # 윗방과 이어지는 변에서 잎이 잘리지 않게 나무는 위쪽이 화면 안에 다 들어가는 자리에만
    top_row = 8 - min(dy for _, dy in TREE)
    spots = [(x, y) for y in range(top_row, h - 8) for x in range(8, w - 10)]
    rng.shuffle(spots)
    for x, y in things:
        put(TREE, x + 8, y + 8, 0)
        trees.append((x + 8, y + 8))
    for x, y in spots:
        if all(rest[y + dy, x + dx] for dx, dy in TREE_FOOT):
            tree(x, y)
    up = 0
    for x, y in spots:
        if up < h // 16 and all((inner & ~has2)[y + dy, x + dx] for dx, dy in TREE_FOOT):
            up += tree(x, y)
    # 남은 막힌 칸은 바위로: 큰 바위는 아랫줄이 막힌 칸이면 되고(윗줄은 인물이 뒤로 지나감), 나머지는 작은 바위
    room = free & ~wall & screen
    rocks, stones = piled(rest & free, room, rest)
    bare = free.copy()                      # 꽃이 날 수 있는 칸
    for x, y, _ in rocks:
        bare[y:y + 2, x:x + 2] = False
    again, taken = lined(rocks, stones, free.shape)
    rocks, stones = ([r for r in some if not again[r[1], r[0]]] for some in (rocks, stones))
    more = boulders(rest & free & again, room & ~taken, rest, np.random.default_rng(seed))
    for x, y, k in sorted(rocks + more[0], key=lambda r: r[1]):
        put(ROCKS[k], x, y, 1)
    for x, y, k in stones + more[1]:
        put({(0, 0): STONES[k]}, x, y)
    for y in range(8, h - 8):
        for x in range(8, w - 8):
            if bare[y, x] and go[y, x] and main[y, x] == 0x19 and rng.random() < 0.02:
                flower = {(0, 0): FLOWERS[rng.integers(4)]}
                if free[y, x]:
                    put(flower, x, y)
    return [a[8:-8, 8:-8] for a in (floor, main, top, depth)]


def build(M, O, N, out, scene_recs):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)]."""
    lines, report = [], []
    for name, wd in scene_recs:
        rec, cp = O.rec(wd[0]), O.rec(wd[3])
        walk = Walk(rec, cp)
        parts = [((q & 3) * 32, (q >> 2) * 16, 32, 16, p, sea_cells() if q == SEA_SCREEN else {}) for q, p in sorted(room_reach(walk, rec, O.rec(wd[1])).items())]
        o = walk.v
        cells = [o.copy(), np.full((H, W), NONE), np.full((H, W), KEEP_OLD), np.full((H, W), NONE), np.full((H, W), NONE)]
        layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
        lines_un = []
        for x0, y0, w, h, places, sea in parts:
            go, body = np.zeros((h, w), bool), np.zeros((h, w), bool)
            for x, y, z in places:
                for c in (0, 1):
                    if 0 <= x + c - x0 < w and 0 <= y - y0 < h:
                        go[y - y0, x + c - x0] = True
                        body[max(0, y - y0 - 3):y - y0 + 1, x + c - x0] = True
            z0 = np.bincount([p[2] for p in places]).argmax()
            rng = np.random.default_rng([ord(c) for c in name] + [x0, y0])
            more = THINGS.get(x0 // 32 + y0 // 16 * 4, ()), [x0, y0]
            if sea:
                dry = [a.copy() for a in cells]
                state = rng.bit_generator.state
                for a, b in zip(dry[1:], paint(go, body, int(z0) - 1, rng, {}, *more)):
                    a[y0:y0 + h, x0:x0 + w] = b
                rng.bit_generator.state = state
            for a, b in zip(cells[1:], paint(go, body, int(z0) - 1, rng, sea, *more)):
                a[y0:y0 + h, x0:x0 + w] = b
            for y, x in zip(*np.nonzero(body)):
                v = int(o[y0 + y, x0 + x])
                if v >= 0x8000:
                    lines_un += ['uncover\t%s\t%d\t%d\t%d' % (name, x0 + x, y0 + y, k)
                                 for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]
        # 화면 6 은 바다 있는 방과 없는 방이 함께 쓰므로 두 그림에서 다 맞는 칸만
        looks = [np.stack(c, -1) for c in (cells, dry)]
        dirt, land = (np.all([f(a[..., 1], a[..., 2], a[..., 3]) for a in looks], 0) for f in (
            lambda fl, mn, tp: (fl >= DIRT) & (fl < DIRT + 0x40) & ((fl & 0xc) == DIRT & 0xc),
            lambda fl, mn, tp: (fl >= GRASS) & (fl < 0x100) & (mn < 0x100) & ((tp == NONE) | (tp < 0x100))))
        lines.append(M.steps_line(N, out, name, 8, [(int(x), int(y)) for y, x in zip(*np.nonzero(dirt))]))
        drops = land & (np.random.default_rng(RAIN_END).random((H, W)) < RING_RATE)
        lines.append(M.rain_line(N, out, name, RAIN_END, [(int(x), int(y)) for y, x in zip(*np.nonzero(drops))]))
        deco = 'road_' + name.replace('#', '_')
        np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
        lines.append('scene\t%s\t%d\t%d\t%s\t-' % (name, TILES, COMP, deco))
        np.stack(dry, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '_dry.bin'))
        lines.append('room\t%s\t%d\t%d\t%s_dry' % (name, *NO_SEA_ROOM, deco))
        lines.append('made\t' + name)        # 배치가 구4 에도 신4 에도 없는 맵: 엔진의 `새로 만든 맵` 으로 끌 수 있다
        lines += lines_un
        os.makedirs(os.path.join(out, 'water'), exist_ok=True)
        for k, e in M.water_effects(N, SEA_LAYOUT):
            wname = '%d_%d' % (SEA_LAYOUT, k)
            Image.fromarray(M.water_source(N, SEA_LAYOUT, N.tiles(TILES), N.comp(COMP), e[9]), 'RGB').save(
                os.path.join(out, 'water', wname + '.png'))
            lines.append('water\t%s\t%s\t%s' % (name, '\t'.join(str(v) for v in e[:9]), wname))
        report.append((name, M.tag(wd[0]), '312·313', '-', '-', '-', '석별의 길(road_scenes.py): t%d c%d %s' % (TILES, COMP, deco)))
    if scene_recs:
        ship_scenes.write_new4_set(M, N, out, TILES, COMP)
    return lines, report
