"""카테드랄 앞길(성자의 길, J#175)을 신4 디오스 참배길(RD29105, 배치 392) 그림으로 만든다.

걷는 칸을 뽑는 법과 절벽 규칙은 road_scenes.py(석별의 길)·baldk_west.py(발크드 서쪽 길)와 같고, 바닥·길·물건은 이곳 신4 그림을 따른다.
  - 갈 수 있는 칸: 갈색 흙. 절벽 밑 군데군데 누런 풀, 가운데로 끊어졌다 이어지는 모랫길. 높이가 바뀌는 자리는 구4 의 단 수대로 턱을 그린다
  - 막힌 칸: 모래색 바위 고원과 갈색 절벽, 넓은 곳은 한 층 더. 구4 의 낭떠러지 자리도 고원으로 막는다
  - 고원이 안 들어가는 좁은 막힌 칸: 마른 나무와 갈색 바위
길이 끊긴 곳은 다리가 부서진 J#188 뿐이라, 배치 424·425 의 갈라진 땅과 골짜기는 쓰지 않는다.
한 화면을 여러 방이 쓰면 방마다 따로 깐다(maps.tsv 의 room 줄). 걷는 판정·높이는 구4 그대로다.
"""
import heapq
import os
from collections import defaultdict

import numpy as np
from scipy import ndimage as nd

import baldk_west as B
import road_scenes as R
import ship_scenes
from road_scenes import FLAT, H, KEEP_OLD, NONE, W, pad, ring, same_outside, shift

SCENE, TILES, COMP = 'J#175', 505, 156
# 바닥 4×4 무늬의 첫 타일: 흙, 누런 풀, 모랫길, 고원
DIRT, TURF, TRACK, SAND = 0xc0, 0xc4, 0x84, 0x100
TURF_RING, TRACK_RING = 0xd8, 0x08
CRAG = {(0, 0): 0xdb, (1, 0): 0xdc, (0, 1): 0xeb, (1, 1): 0xec}      # 고원 위의 바위와 돌
GRAVEL = {(0, 0): 0xfb, (1, 0): 0xfc}
TOP, FACE = 0, 1                         # 땅의 칸: 윗면, 턱의 앞면
EARTH, EARTH_RING = 0x189, 0x19d         # 고원 위의 흙(무늬가 한 칸 밀려 있다)과 그 테두리
# 길 위의 흙 턱. 신4 턱 타일로 만들어 빈 번호에 넣는다
# 테두리 5a·5b·3a·77·67·6e·6f: 딸린 흙이 길바닥보다 붉어서 네모로 보이므로 테두리에서 멀어질수록 비워 바닥이 비치게 한다
RIM = {0x5a: 0x378, 0x5b: 0x379, 0x3a: 0x388, 0x77: 0x398, 0x67: 0x3a0, 0x6e: 0x3b8, 0x6f: 0x3ba}
# 북쪽이 낮은 턱의 테두리: 신4 에 없어 남쪽 테두리를 위아래로 뒤집고 바깥은 비운다
BACK = {0x5a: 0x381, 0x5b: 0x382, 0x3a: 0x383, 0x6e: 0x3b0, 0x6f: 0x3b1}
BACK_W, BACK_N, BACK_E, BACK_IN_W, BACK_IN_E = BACK.values()
# 두 줄이 넘는 앞면의 윗줄: 신4 에는 한 줄짜리 턱만 있어, 밑줄 타일의 풀 없는 위쪽 여섯 줄을 거울처럼 이어 색을 맞춘다
UPPER = {0x6a: 0x3bb, 0x6b: 0x3bc, 0x2b: 0x3c3, 0x4a: 0x3d3}
EXIT = dict(L=(0, 9), U=(16, 0), R=(31, 9), D=(16, 15))     # 모랫길이 변과 만나는 칸

# 비스듬한 절벽 밑동(60, 62)과 고원 아래쪽 테두리(10, 11, 12)는 칸을 다 채우지 않는다. 턱이 닿는 자리에는 그 밑으로 턱을 이어 겹친 타일을 쓴다
UNDER = [(b, k) for b in (0x60, 0x62) for k in (0x6b, UPPER[0x6b], RIM[0x5b], RIM[0x77], RIM[0x67], BACK_N)]
UNDER += [(b, k) for b in (0x10, 0x11, 0x12) for k in (0x6b, RIM[0x77], RIM[0x67])]
UNDER = dict(zip(UNDER, (0x3d8, 0x3db, 0x3dc, 0x3e3, 0x3e8, 0x3f3, 0x3f8, 0x3ff, 0x1c9, 0x1ca, 0x1cb, 0x1e0, 0x1e1, 0x1e2, 0x1e3, 0x1f0, 0x1f1, 0x1f2, 0x1f3, 0x1c3, 0x1d3)))

# 북쪽이 낮은 테두리의 바깥 땅까지 동쪽 턱의 그늘을 이은 것: (테두리, 그늘 모양). 위에서 내려오는 그늘(down), 왼쪽 칸에서 끝나는 그늘(side)
SHADED = {(BACK_W, 'down'): 0x1b3, (BACK_W, 'side'): 0x1b4, (BACK_N, 'down'): 0x1c4}


def soft_rim(tile, k):
    """턱 테두리 타일 k 의 흙을 테두리에서 멀어질수록 비운 것."""
    t = tile.copy()
    bright = nd.uniform_filter(t[..., 0].astype(float), 3, mode='nearest') > 160
    yy, xx = np.mgrid[:16, :16]
    if k in (0x6e, 0x6f):           # 모서리에만 테두리가 걸친다
        away = np.hypot(yy - 15.5, xx - (-0.5 if k == 0x6e else 15.5)) - 7
    elif k in (0x77, 0x67):
        a = bright if k == 0x67 else bright[:, ::-1]
        a[:, :8] = False            # 흙 속의 밝은 점은 테두리가 아니다
        edge = nd.median_filter(np.where(a.any(1), a.argmax(1), 11), 5, mode='nearest')[:, None]
        away = edge - (xx if k == 0x67 else 15 - xx)
    else:                           # 테두리 윗선이 지나는 점들
        line = {0x5a: ((0, 0), (1, 0), (4, 3), (8, 5), (15, 7)), 0x5b: ((0, 8), (15, 8)), 0x3a: ((0, 8), (4, 5), (8, 4), (12, 0), (15, 0))}[k]
        away = np.interp(np.arange(16), *zip(*line))[None] - yy
    t[..., 3] = t[..., 3] * np.clip(1 - (away - 0.5) / 3, 0, 1)
    return t


class Tiles:
    """N 과 같되 타일셋 TILES 의 빈 번호에 턱 타일(RIM, BACK, UPPER, UNDER, SHADED)을 넣어 준다."""
    def __init__(self, N):
        self.N, self.sheet = N, N.tiles(TILES).copy()
        t = self.sheet
        assert not any(t[k][..., 3].any() for d in (RIM, BACK, UPPER, UNDER, SHADED) for k in d.values())
        for i, k in RIM.items():
            t[k] = soft_rim(t[i], i)
        for i, k in BACK.items():
            t[k] = t[RIM[i]][::-1]
            if k in (BACK_W, BACK_N, BACK_E):
                bright = t[k][..., 0].astype(int) + t[k][..., 1] > 270
                t[k][~np.logical_or.accumulate(bright, 0), 3] = 0
        for i, k in UPPER.items():
            t[k] = t[i][[0, 1, 2, 3, 4, 5, 5, 4, 3, 2, 1, 0, 0, 1, 1, 0]]
        for (b, i), k in UNDER.items():
            over, low = t[b].astype(float), t[i].astype(float)
            a, c = over[..., 3:] / 255, low[..., 3:] / 255 * (1 - over[..., 3:] / 255)
            t[k][..., :3] = np.round((over[..., :3] * a + low[..., :3] * c) / np.maximum(a + c, 1e-6))
            t[k][..., 3] = np.round((a + c)[..., 0] * 255)
        yy, xx = np.mgrid[:16, :16]
        for (i, way), k in SHADED.items():
            t[k] = t[i]
            solid = t[i][..., 3] > 0
            has = np.flatnonzero(solid.any(0))
            line = np.interp(np.arange(16), has, solid.argmax(0)[has])      # 줄마다 테두리가 시작하는 높이, 테두리가 빈 줄은 옆 줄에 맞춘다
            if way == 'side':       # 왼쪽 칸의 비스듬한 그늘(38)에서 이어져 테두리를 따라 좁아진다
                deep = yy - (line - (line[0] - 3) * (1 - xx / 16))
            else:                   # 위 칸의 그늘(48)과 같은 폭, 왼쪽 위 모서리만 비스듬히
                deep = xx + (yy if i == BACK_W else 0)
            dark = np.select([deep >= 6, deep >= 3, deep >= 0], [t[0x48][0, c, 3] for c in (10, 4, 1)], 0)
            out = (yy < line[None]) & (dark > 0)
            t[k][out] = 0
            t[k][out, 3] = dark[out]

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def route(ok, bare, ends, gate, rng):
    """나드는 곳들을 잇는 모랫길: ok 안에서 굽이치며 끊어졌다 이어진다. gate = 끊지 않는 자리.
    ok 가 끊긴 데서는 벽이나 턱에 붙은 맨땅 bare 로도 지나간다.

    위아래로 나드는 길은 벽 사이로 좁아져 눈에 안 띄므로 그런 방의 길은 끊지 않는다."""
    h, w = ok.shape
    out = np.zeros((h, w), bool)
    room = nd.distance_transform_cdt(ok, 'chessboard')
    price = np.where(room > 0, 1 + 6.0 / np.maximum(room, 1) ** 2 + np.maximum(R.noise(rng, h, w, 1.5), 0) * 2.5, np.where(bare, 12, 60))
    cells = list(zip(*np.nonzero(ok)))
    ends = [min(cells, key=lambda p: abs(p[0] - y) + abs(p[1] - x)) for y, x in ends]
    if len(ends) == 1:
        ends.append(max(cells, key=lambda p: np.hypot(p[0] - ends[0][0], p[1] - ends[0][1]) if 9 < p[0] < h - 9 and 9 < p[1] < w - 9 else 0))
    ys, xs = np.nonzero(room >= max(room.max() - 1, 1))
    k = rng.integers(len(ys))
    hub = ends[1] if len(ends) == 2 else (ys[k], xs[k])
    updown = [p for p in ends if p[0] in (8, h - 9)]
    for a in ends:
        far, back, heap = {a: 0.0}, {}, [(0.0, a)]
        while heap:
            f, p = heapq.heappop(heap)
            if p == hub:
                break
            if f > far[p]:
                continue
            for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                r = p[0] + dy, p[1] + dx
                if 0 <= r[0] < h and 0 <= r[1] < w and f + price[r] < far.get(r, 1e9):
                    far[r], back[r] = f + price[r], p
                    heapq.heappush(heap, (far[r], r))
        p = hub
        while p in back:
            out[p] = True
            p = back[p]
    wide = nd.binary_dilation(out, np.ones((2, 2), bool)) | nd.binary_dilation(out, np.ones((3, 3), bool)) & (R.noise(rng, h, w, 1.2) > 0.4)
    firm = nd.binary_dilation(out, np.ones((2, 2), bool)) & bool(updown)
    for y, x in ends:           # 옆방과 만나는 변에서는 늘 세 칸 너비
        if (y, x) in updown:
            firm[y - 4:y + 5, x - 1:x + 2] = True
        elif x in (8, w - 9):
            firm[y - 1:y + 2, x - 3:x + 4] = True
    return wide & (gate | (R.noise(rng, h, w, 2.0) < 1.2)) & ok | firm & bare


def upright(t):
    """높은 땅 t 의 곧은 세로 테두리: [(x, 위, 아래, 낮은 쪽 dx)]."""
    out = []
    for dx in (-1, 1):
        side = t & ~shift(t, dx, 0)
        for x in range(8, t.shape[1] - 8):
            lab, k = nd.label(side[:, x])
            for i in range(1, k + 1):
                ys = np.nonzero(lab == i)[0]
                out.append((x, ys[0], ys[-1], dx))
    return out


def edges(t):
    """화면 안 높은 땅 t 의 곧은 변: [(길이, 낮은 쪽 dx, dy, 줄, 시작)]. 화면 끝에 가려진 변은 없는 것으로 본다."""
    out, a = [], t[8:-8, 8:-8]
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        side = a & ~t[8 + dy:t.shape[0] - 8 + dy, 8 + dx:t.shape[1] - 8 + dx]
        for n, line in enumerate(side if dy else side.T):
            at = np.flatnonzero(np.diff(np.concatenate(([0], line.view(np.int8), [0]))))
            out += [(b - c, dx, dy, n, c) for c, b in zip(at[::2], at[1::2])]
    return out


def levels(go, v):
    """길의 (종류, 높이, 앞면 위에서 몇째 줄, 앞면 줄 수). 갈 수 있는 칸과 그 사이에 낀 턱의 앞면만 본다."""
    h, w = go.shape
    v = v.copy()
    for y, x in zip(*np.nonzero(go & (v < 4))):     # 반 칸만 걸쳐 서는 자리: 옆 땅의 높이
        near = [v[y + k, x] for k in (1, -1, 2, -2) if 0 <= y + k < h and go[y + k, x] and v[y + k, x] >= 4]
        near += [v[y, x + k] for k in (1, -1, 2, -2) if go[y, x + k] and v[y, x + k] >= 4]
        v[y, x] = near[0] if near else 6
    kind, lvl = np.full((h, w), -1), np.zeros((h, w), int)
    d, n = np.zeros((h, w), int), np.zeros((h, w), int)
    for x in range(w):
        ys = np.nonzero(go[:, x])[0]
        inside = go[:, x].copy()
        for a, b in zip(ys, ys[1:]):
            if 1 < b - a <= 5 and v[a, x] >= v[a + 1, x] and all(v[y, x] > v[y + 1, x] for y in range(a + 1, b)):
                inside[a:b] = True
        y = 0
        while y < h:
            if not inside[y]:
                y += 1
                continue
            e = y
            while e + 1 < h and inside[e + 1] and v[e, x] > v[e + 1, x]:
                e += 1
            if e > y:                       # y..e-1 이 앞면, 꼭대기 높이 = v[y]
                kind[y:e, x], lvl[y:e, x], d[y:e, x], n[y:e, x] = FACE, v[y, x], np.arange(1, e - y + 1), e - y
                y = e
            kind[y, x], lvl[y, x] = TOP, v[y, x]
            y += 1
    # 절벽 바로 밑에서 시작하는 한 칸 너비의 앞면은 윗변이 안 보이므로 아래 땅으로 돌린다
    face = kind == FACE
    side = np.zeros((h, w), bool)
    for dx in (-1, 1):
        for dy in (-1, 0, 1):
            side |= face & shift(face, dx, dy) & (shift(lvl, dx, dy) == lvl)
    for x in range(w):
        lab, k = nd.label(face[:, x])
        for i in range(1, k + 1):
            ys = np.nonzero(lab == i)[0]
            if not side[ys, x].any() and ys[-1] + 1 < h and kind[ys[-1] + 1, x] == TOP:
                if not go[ys[0] - 1, x]:
                    kind[ys, x], lvl[ys, x], d[ys, x], n[ys, x] = TOP, lvl[ys[-1] + 1, x], 0, 0
    # 같은 높이의 두 앞면 사이에 한 줄만 낀 낮은 땅은 그 앞면의 윗땅으로 이어 턱이 한 번만 꺾이게 한다
    for y, x in zip(*np.nonzero((kind == TOP) & (shift(kind, 0, -1) == FACE) & (shift(kind, 0, 1) == FACE) & (shift(lvl, 0, -1) == shift(lvl, 0, 1)) & (lvl < shift(lvl, 0, 1)))):
        a = y - n[y - 1, x]
        kind[a:y + 1, x], lvl[a:y + 1, x], d[a:y + 1, x], n[a:y + 1, x] = TOP, lvl[y + 1, x], 0, 0
    # 양옆보다 아래로 튀어나온 한 칸 너비의 앞면은 옆에 맞춘다(신4 턱은 두 칸부터 튀어나온다)
    spans = []
    for x in range(w):
        lab, k = nd.label(kind[:, x] == FACE)
        spans += [(x, ys[0], ys[-1]) for ys in (np.nonzero(lab == i)[0] for i in range(1, k + 1))]
    for x, a, b in spans:
        near = [[(c, e) for i, c, e in spans if i == x + dx and c <= b + 1 and a <= e + 1 and lvl[c, i] == lvl[a, x]] for dx in (-1, 1)]
        if not all(near) or b + 1 >= h or kind[b + 1, x] != TOP:
            continue
        top, end = (max(max(p[k] for p in s) for s in near) for k in (0, 1))
        if top < a and end < b:
            level, low = lvl[a, x], lvl[b + 1, x]
            kind[top:b + 1, x], lvl[top:b + 1, x], d[top:b + 1, x], n[top:b + 1, x] = TOP, low, 0, 0
            kind[top:end + 1, x], lvl[top:end + 1, x] = FACE, level
            d[top:end + 1, x], n[top:end + 1, x] = np.arange(1, end - top + 2), end - top + 1
    # 양옆 앞면 사이에 낀 못 가는 칸은 위 앞면을 한 줄 더 내려 메운다
    face = kind == FACE
    for y, x in zip(*np.nonzero(~go & ~face & shift(face, 0, -1) & shift(face, -1, 0) & shift(face, 1, 0))):
        k = d[y - 1, x] + 1
        kind[y, x], lvl[y, x], d[y, x] = FACE, lvl[y - 1, x], k
        n[y - k + 1:y + 1, x] = k
    return kind, lvl, d, n


def fill_levels(kind, lvl, d, n):
    """막힌 칸에 같은 줄(세 칸 안)의 높이와 앞면을 이어 주고, 없으면 가까운 땅의 높이를 준다."""
    h, w = kind.shape
    base = kind.copy()
    near = nd.distance_transform_edt(base != TOP, return_indices=True)[1]
    for y, x in zip(*np.nonzero(base < 0)):
        for k in (1, -1, 2, -2, 3, -3):
            if 0 <= x + k < w and base[y, x + k] >= 0:
                a = y, x + k
                break
        else:
            a = near[0][y, x], near[1][y, x]
        kind[y, x], lvl[y, x], d[y, x], n[y, x] = base[a], lvl[a], d[a], n[a]
    # 바로 위에 같은 땅이 없는 앞면은 아래 땅으로 돌린다
    for x in range(w):
        for y in range(1, h - 1):
            if kind[y, x] == FACE and not (lvl[y - 1, x] == lvl[y, x] and (kind[y - 1, x] == TOP or d[y - 1, x] == d[y, x] - 1)):
                e = y
                while e < h - 1 and kind[e, x] == FACE and lvl[e, x] == lvl[y, x]:
                    e += 1
                low = lvl[e, x] if kind[e, x] == TOP else lvl[y, x] - n[y, x]
                kind[y:e, x], lvl[y:e, x], d[y:e, x], n[y:e, x] = TOP, low, 0, 0


# 구4 의 턱 선을 그대로 따라 놓는 칸. 구4 맵이 같은 길(성자의 길, 울트마을 밖, 대계곡, 지지키산길, 골다산길)이 함께 쓴다.
# 화면 번호 → (칸, 줄, 앞면인가, 높이, 앞면의 몇째 줄, 앞면의 줄 수). 앞 땅과 뒤 땅이 겹치는 칸은 어느 쪽으로도 그릴 수 있는데, 뒤로 그리면 앞 땅이 인물을 가릴 때 맨바닥이 가리는 것처럼 보인다
TRACED = {9: ((10, 9, 0, 5, 0, 0), (18, 9, 0, 6, 0, 0), (19, 8, 0, 6, 0, 0), (20, 8, 0, 6, 0, 0), (21, 9, 0, 6, 0, 0), (22, 8, 0, 6, 0, 0), (18, 10, 0, 6, 0, 0),
              (18, 11, 1, 6, 1, 2), (18, 12, 1, 6, 2, 2), (18, 13, 0, 5, 0, 0), (19, 11, 0, 6, 0, 0), (19, 12, 0, 6, 0, 0)),
          6: ((21, 11, 0, 6, 0, 0), (22, 11, 0, 6, 0, 0))}
JOINS = {6: ((22, 11),)}                 # 앞면의 밑동 바로 밑에서 높은 땅이 시작하는 칸: 테두리를 밑동까지 이어 준다


def trace(q, kind, lvl, d, n):
    for x, y, face, high, row, rows in TRACED.get(q, ()):
        at = y + 8, x + 8
        kind[at], lvl[at], d[at], n[at] = face, high, row, rows


def join(q, step):
    for x, y in JOINS.get(q, ()):
        step[y + 8, x + 8] = BACK_N


def ledges(kind, lvl, d, n, wall):
    """길 위 턱의 (칸, 그늘) 타일, 0 = 턱이 아님. 신4 배치 225 의 흙 턱과 같은 번호이고 앞면은 구4 의 단 수만큼.

    북쪽이 낮은 자리는 높은 쪽 칸에 뒤집은 테두리(BACK)를 둔다."""
    h, w = kind.shape
    K, L, D, X = (np.pad(a, 1, mode='edge') for a in (kind, lvl, d, wall))
    main, dark = np.zeros((h, w), int), np.zeros((h, w), int)

    def side(y, x, l):
        """높이 l 인 땅에서 본 옆 칸: -1 낮음, 0 이어짐(절벽에 닿은 쪽 포함), 1 높음."""
        if X[y, x]:
            return 0
        if K[y, x] == FACE:
            return -1 if L[y, x] <= l else 1
        return int(np.sign(L[y, x] - l))

    def back(y, x, l, k):
        """앞면 k 줄에서 본 옆 칸이 같은 벽의 몇째 줄인가(0 = 앞으로 나온 땅, 9 = 벽이 아님)."""
        if X[y, x] or L[y, x] > l:
            return k
        return (D[y, x] if K[y, x] == FACE else 0) if L[y, x] == l else 9
    for y in range(1, h + 1):
        for x in range(1, w + 1):
            if X[y, x]:
                continue
            l, at = L[y, x], (y - 1, x - 1)
            if K[y, x] == FACE:
                k, rows = D[y, x], n[at]
                left, right = back(y, x - 1, l, k), back(y, x + 1, l, k)
                face = 0x4a if right > k else 0x6a if left > k else 0x2b if right < k else 0x6b
                main[at] = UPPER[face] if k < rows else face
                continue
            up, down, west, east = side(y - 1, x, l), side(y + 1, x, l), side(y, x - 1, l), side(y, x + 1, l)
            if down < 0:
                main[at] = RIM[0x5b if west < 0 and east < 0 else 0x5a if west < 0 else 0x3a if east < 0 else 0x5b]
            elif up < 0 and K[y - 1, x] == TOP:
                main[at] = BACK_W if west < 0 else BACK_E if east < 0 else BACK_N
            elif west < 0:
                main[at] = RIM[0x77]
            elif east < 0:
                main[at] = RIM[0x67]
            else:
                for (dx, dy), t in (((-1, 1), RIM[0x6e]), ((1, 1), RIM[0x6f]), ((-1, -1), BACK_IN_W), ((1, -1), BACK_IN_E)):
                    if side(y + dy, x + dx, l) < 0 and not (dy < 0 and K[y - 1, x + dx] == FACE):
                        main[at] = t
                        break
            if east > 0:            # 동쪽 턱이 드리우는 그늘
                foot = K[y, x + 1] == FACE and D[y, x + 1] == n[y - 1, min(x, w - 1)]
                dark[at] = 0x58 if foot else 0x38 if side(y - 1, x + 1, L[y, x + 1]) < 0 else 0x48
    # 바로 밑에서 턱 테두리에 막히는 그늘은 아래로 옅어지는 끝 조각으로 맺는다(뒤집은 테두리로는 SHADED 가 잇는다)
    below = shift(main, 0, 1)
    dark[(dark == 0x48) & (shift(dark, 0, 1) == 0) & (below > 0) & ~np.isin(below, (BACK_W, BACK_N))] = 0x58
    return main, dark


def under(step, rim, face):
    """턱이 비스듬한 벽 칸에 닿는 자리의 겹친 타일, 0 = 없음."""
    h, w = step.shape
    out = np.zeros((h, w), int)
    base = np.where(face > 0, face, rim)
    straight = {k: 0x6b for k in (0x6a, 0x6b, 0x2b, 0x4a)} | {k: UPPER[0x6b] for k in UPPER.values()} | {RIM[k]: RIM[0x5b] for k in (0x5a, 0x5b, 0x3a)} | {k: BACK_N for k in (BACK_W, BACK_N, BACK_E)}
    rising = {RIM[0x77]: RIM[0x77], RIM[0x67]: RIM[0x67], BACK_IN_W: RIM[0x77], BACK_IN_E: RIM[0x67]}         # 위로 이어지는 테두리
    falling = {RIM[0x77]: RIM[0x77], RIM[0x67]: RIM[0x67], BACK_W: RIM[0x77], BACK_E: RIM[0x67]}
    for y, x in zip(*np.nonzero(np.isin(base, (0x60, 0x62, 0x10, 0x11, 0x12)))):
        if not (0 < y < h - 1 and 0 < x < w - 1):
            continue
        near = [straight.get(step[y, x + dx]) for dx in (-1, 1)]
        if base[y, x] >= 0x60:
            near.append(rising.get(step[y + 1, x]))
        else:                   # 고원 테두리로 내려온 옆 테두리가 있으면 앞면은 거기서 끝난다
            near.insert(0, falling.get(step[y - 1, x]))
        out[y, x] = next((UNDER[base[y, x], k] for k in near if (base[y, x], k) in UNDER), 0)
    return out


def moved(a, dy):
    """a 를 dy 줄 옆에서 본 값. 끝에서 도는 줄은 화면 밖 여덟 줄 안이라 보이지 않는다."""
    return np.roll(a, -dy, 0)


def settle(t, whole):
    """깎은 높은 땅을 타일로 그릴 수 있는 모양으로: 두 칸보다 좁은 데는 없애고, 위아래 사이가 앞면보다 좁으면 메운다."""
    def wide(a):
        a = a & np.roll(a, -1, 0)
        a &= np.roll(a, -1, 1)
        a |= np.roll(a, 1, 0)
        return a | np.roll(a, 1, 1)
    for _ in range(3):
        t = wide(t)
        fill = np.zeros_like(t)
        above = {k: moved(t, -k) for k in range(1, 4)}
        below = {m: moved(t, m) for m in range(1, 4)}
        for k in above:
            for m in range(1, 5 - k):
                fill |= above[k] & below[m]
        fill &= ~t & whole
        if not fill.any():
            break
        t = t | fill
    return R.drop_small(wide(t), 4)


def seen(t, screen, least):
    """화면 안에서 least 칸보다 좁게 걸친 높은 땅은 뺀다(화면 끝의 곧은 줄로만 보인다). 다섯 칸 넘게 곧은 것도."""
    lab, k = nd.label(t)
    for i in range(1, k + 1):
        ys, xs = np.nonzero((lab == i) & screen)
        if not len(ys) or np.ptp(xs) + 1 < least or max((e[0] for e in edges(lab == i)), default=0) > 5:
            t = t & (lab != i)
    return t


def ragged(whole, no, fixed, rng, tries=2500, near=0.3, tall=False):
    """높은 땅 whole 을 곧은 벽이 없도록 조금씩 깎은 모양. fixed = 옆방과 맞닿아 바꾸지 않는 칸.

    곧은 변이 길수록, 못 가는데 벽이 아닌 칸이 많을수록(특히 길에서 먼 칸과 길 위로 솟은 칸 tall) 나쁘게 매기고 나아지는 모양만 받는다."""
    far = nd.distance_transform_cdt(no, 'chessboard')
    cost = np.where(far > 2, 1.5, np.where(tall, 6, near))
    rim = np.zeros(no.shape, bool)
    rim[8:-8, 8:-8] = True
    rim[9:-9, 9:-9] = False

    def walls(t):
        return t | moved(t, -1) | moved(t, -2) | moved(t, -3)

    def rate(t):
        lines = edges(t)
        bad = sum(4.0 * (k - 3) ** 2 if dx and k > 3 else 3.0 * (k - 4) ** 2 if dy and k > 4 else 0 for k, dx, dy, _, _ in lines)
        return bad + (cost * (no & ~walls(t)))[8:-8, 8:-8].sum(), lines
    t = first = whole
    edge = walls(first) & rim       # 화면 끝의 벽은 틔우지 않는다
    best, lines = rate(t)
    top = t, best
    for turn in range(tries):
        now = t.copy()
        long = [e for e in lines if e[0] > (3 if e[1] else 4)]
        if long and rng.random() < 0.8:
            k, dx, dy, n, c = long[rng.integers(len(long))]
            size, deep = int(rng.integers(1, min(k, 6))), int(rng.integers(1, 4))
            a = 8 + c + int(rng.integers(0, k - size + 1))
            for d in range(deep):
                if dx:
                    now[a:a + size, 8 + n - dx * d] = False
                else:
                    now[8 + n - dy * d, a:a + size] = False
        else:                   # 깎은 자리를 되돌려 본다
            ys, xs = np.nonzero(first & ~t)
            if not len(ys):
                continue
            p = rng.integers(len(ys))
            box = slice(ys[p] - 1, ys[p] + 2), slice(xs[p] - 1, xs[p] + 2)
            now[box] = first[box]
        now = same_outside(now)
        now[:8] = first[:8]         # 화면 위로 이어지는 높은 땅은 남아 앞면이 화면 끝까지 올라갈 수 있다
        new = settle(now, first)
        if (new != first)[fixed].any() or (edge & ~walls(new)).any():
            continue
        score, got = rate(new)
        # 처음에는 조금 나빠지는 모양도 받아 막다른 데서 빠져나온다
        if score <= best or rng.random() < np.exp((best - score) / (4.0 * (1 - turn / tries) + 0.01)):
            t, best, lines = new, score, got
            if best < top[1]:
                top = t, best
    return top[0]


def joint(no, go, joins):
    """옆방과 맞닿은 자리의 벽을 물린다. joins = {변: 물리는 칸 수}, 두 방이 같은 줄을 물리므로 이음매가 맞는다."""
    h, w = no.shape
    out = np.zeros((h, w), bool)
    for s, n in joins.items():
        for x in range(8, 8 + n) if s == 'L' else range(w - 8 - n, w - 8):
            for y in range(9, h - 9):
                if no[y, x] and go[y + 1, x] and no[y - 5:y, x].all() or no[y, x] and go[y - 1, x] and no[y + 1:y + 3, x].all():
                    out[y, x] = True
    return same_outside(out)


def paint(go, body, high, sides, rng, joins={}, q=None):
    """한 화면의 (바닥, 칸, 위, 위 깊이)."""
    screen = np.pad(np.ones(go.shape, bool), 8)
    go, body = pad(go), pad(body)
    h, w = go.shape
    kind, lvl, d, n = levels(go, pad(high))
    fill_levels(kind, lvl, d, n)
    # 턱이 아니라 솟은 땅이나 빈 곳이라서 못 가는 칸: 턱을 잇지 않고 절벽이나 바위로 막아 보인다(나무는 길 가운데 선 인물을 가린다)
    tall = ~go & ((pad(high) > lvl) | (pad(high) < 4))
    by_step = tall & nd.binary_dilation(kind == FACE, np.ones((7, 7), bool))
    kind[tall], d[tall], n[tall] = TOP, 0, 0
    # 북쪽이 낮은 높은 땅은 한 줄 위부터 밟고 서므로 테두리도 그 줄에 온다
    climb = (kind == TOP) & (shift(kind, 0, 1) == TOP) & (shift(lvl, 0, 1) > lvl) & (shift(kind, 0, -1) == TOP) & ~tall & ~shift(tall, 0, 1)
    # 양옆이 모두 낮아 한 칸만 솟는 자리는 올리지 않는다: 테두리가 옆 칸과 이어지지 않는다
    high_now = np.where(climb, shift(lvl, 0, 1), lvl)
    climb &= (shift(high_now, 1, 0) >= high_now) | (shift(high_now, -1, 0) >= high_now)
    lvl[climb] = shift(lvl, 0, 1)[climb]
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    no = ~go
    # 나무가 설 자리: 길가의 막힌 칸을 조금 파낸다
    nook, near_go = np.zeros((h, w), bool), nd.binary_dilation(go, np.ones((3, 3), bool))
    picks = [(x, y) for y in range(13, h - 9) for x in range(10, w - 11)]
    rng.shuffle(picks)
    got = []
    for x, y in picks:
        foot = (slice(y - 1, y + 1), slice(x, x + 2))
        if len(got) < 3 and no[foot].all() and not by_step[foot].any() and near_go[foot].sum() >= 2 and go[y - 4:y - 1, x - 1:x + 3].sum() >= 9 and all(abs(x - a) + abs(y - b) > 8 for a, b in got):
            nook[foot] = True
            got.append((x, y))
    room = no & ~nook & ~joint(no, go, joins)
    fixed = np.zeros((h, w), bool)
    for side in sides:
        fixed[{'L': (slice(None), slice(8, 9)), 'R': (slice(None), slice(w - 9, w - 8)), 'U': (slice(8, 9),), 'D': (slice(h - 9, h - 8),)}[side]] = True
    t = ragged(B.high_ground(room, 4), no, fixed, rng, tall=by_step)
    rim, face = R.rims(t), B.faces(t)
    wall = t | (face > 0)
    rest = no & ~wall & screen
    trace(q, kind, lvl, d, n)
    step, dark = ledges(kind, lvl, d, n, wall | tall)
    join(q, step)
    crest = nd.binary_dilation(step > 0, np.ones((3, 3), bool))
    # 바닥: 흙, 절벽 밑 군데군데 풀, 가운데로 모랫길
    far = nd.distance_transform_cdt(~wall, 'chessboard')
    # 옆방으로 이어지는 변 가까이는 늘 흙과 모랫길이고 위층 절벽을 두지 않는다: 방이 바뀌어도 그림이 이어진다
    ends = [(8 + EXIT[s][1], 8 + EXIT[s][0]) for s in sides if go[8 + EXIT[s][1], 8 + EXIT[s][0]]]
    seam, gate = np.zeros((h, w), bool), np.zeros((h, w), bool)
    for y, x in ends:
        seam |= abs(yy - y) < 3 if y in (8, h - 9) else abs(xx - x) < 4
        gate |= abs(yy - y) + abs(xx - x) < 5
    dirt = same_outside(R.opened(wall | seam | crest | (far + R.noise(rng, h, w, 1.6) * 1.3 >= 0.9), 2, 2))
    bare = ~wall & go & (step == 0)
    plain = nd.binary_erosion(bare, np.ones((3, 3), bool), border_value=1)
    track = same_outside(R.drop_small(R.opened(route(plain, bare, ends, gate, rng), 2, 2), 6)) & bare
    dirt = same_outside(dirt | nd.binary_dilation(track, np.ones((3, 3), bool)))     # 모랫길 둘레는 풀이 아니라 흙
    floor = np.where(track, TRACK, np.where(dirt, DIRT, TURF)) + phase
    main = np.where(track, ring(track, TRACK_RING, 1), np.where(dirt, ring(dirt, TURF_RING, 1), 1))
    main = np.where((step > 0) & ~wall, step, main)
    top, depth = np.full((h, w), NONE), np.full((h, w), FLAT)

    def shade(shadow, where):
        """절벽 왼쪽 옆의 그늘: 칸이 비었으면 칸에, 아니면 위에."""
        on = (shadow > 0) & where
        main[on & (main == 1)] = shadow[on & (main == 1)]
        over = on & (main != shadow) & (top == NONE)
        top[over] = shadow[over]
    shade(R.shadows(t)[0], ~wall)
    shade(np.where(top == NONE, dark, 0), ~wall & (kind == TOP))
    # 턱 밑에는 풀이 한 줄 붙는다
    foot = (kind == TOP) & (shift(kind, 0, -1) == FACE) & ~shift(wall, 0, -1) & ~wall & dirt & (main == 1)
    main[foot & (R.noise(rng, h, w, 1.0) > -0.6)] = 0xd9
    main = np.where(rim > 0, 0x8000 | (rim - 0x0c), main)
    main = np.where(face > 0, 0x8000 | (face - 0x0c), main)
    inner = rim == 0x21
    floor = np.where((rim >= 0x13) & ~np.isin(rim, (0x10, 0x11, 0x12)), SAND + phase, floor)
    # 고원 위: 같은 절벽 한 층 더. 옆방과 맞닿는 변에는 두지 않는다
    deep = np.logical_and.reduce([shift(t, dx, dy) for dx in range(-1, 2) for dy in range(-1, 2)]) & ~seam
    t2 = B.high_ground(deep & same_outside(R.noise(rng, h, w, 1.8) > -0.8), 6)
    if t2.any():
        t2 = ragged(t2, t2, np.zeros((h, w), bool), rng, 500, 0.8)
    t2 = seen(t2, screen, 3)
    r2, f2 = R.rims(t2), B.faces(t2)
    wall2 = (r2 > 0) | (f2 > 0)
    # 위층이 안 들어가는 데는 배치 225 의 낮은 턱: 돌 테두리 밑에 앞면 한 줄
    flat = inner & ~nd.binary_dilation(wall2, np.ones((3, 3), bool)) & ~seam
    t3 = flat & moved(flat, 1) & same_outside(R.noise(rng, h, w, 1.4) > -0.5)
    t3 = seen(R.drop_small(R.opened(t3, 2, 3), 7), screen, 2)
    t3 &= ~(moved(t3, -2) & ~moved(t3, -1))          # 앞면 바로 밑에 다른 테두리가 붙지 않게
    t3 = R.drop_small(R.opened(t3, 2, 3), 7)
    r3 = R.rims(t3)
    f3 = np.where(moved(t3, -1) & ~t3, np.where(~shift(t3, -1, -1), 0x9b, np.where(~shift(t3, 1, -1), 0x9d, 0x9c)), 0)
    second = np.select([r2 > 0, f2 > 0, r3 > 0, f3 > 0], [r2, f2, r3, f3], 0)
    has2 = (second > 0) & (second != 0x21)
    flat = inner & (second == 0)
    # 위층 절벽 밑에는 흙, 낮은 턱 밑에는 풀
    under2, under3 = f2 >= 0x60, f3 > 0
    near2 = nd.binary_dilation(f2 > 0, np.ones((3, 3), bool)) | moved(f2 > 0, -2)
    near3 = nd.binary_dilation(under3, np.ones((3, 3), bool)) | moved(under3, -2)
    core = nd.binary_erosion(inner, np.ones((3, 3), bool), border_value=1)       # 테두리 칸에 닿으면 흙·풀이 칸 모양으로 잘린다
    soil = R.opened(core & (near2 & (R.noise(rng, h, w, 1.2) > -0.4) & ~seam | (f2 > 0)), 2, 2)
    grass = R.opened(core & ~soil & ~seam & (near3 & (R.noise(rng, h, w, 1.2) > -0.6) | under3 | (R.noise(rng, h, w, 1.6) > 1.5) & ~nd.binary_dilation(has2, np.ones((3, 3), bool))), 2, 2)
    earth = EARTH + (xx - 1) % 4 + yy % 4 * 16
    floor = np.where(soil & flat | under2, earth, np.where(grass & (flat | under3), TURF + phase, floor))
    bare = flat & ~soil & ~grass
    main = np.where(bare, ring(~soil, EARTH_RING, 0x8015), main)
    main = np.where(bare & (main == 0x8015), ring(~grass, TURF_RING, 0x8015), main)
    shade(R.shadows(t2)[0], flat)
    top = np.where(has2, second, top)
    free = ~has2 & ((top == NONE) | ~wall)

    def put(cells, x, y, foot=None):
        """foot = 땅에 닿는 줄(그 위는 인물이 뒤로 지나감), None = 깔린 것."""
        base = min(y + (foot or 0), h - 1), min(max(x, 0), w - 1)
        for (dx, dy), k in cells.items():
            i, j = x + dx, y + dy
            if 0 <= i < w and 0 <= j < h:
                top[j, i] = k
                depth[j, i] = FLAT
                if foot is not None and not main[j, i] & 0x8000:
                    depth[j, i] = lvl[base] + min(1 + foot - dy, 5)
                free[j, i] = False
    trees = []
    steps = (step > 0) & ~wall
    rest &= ~steps | (kind == TOP)
    free &= ~steps | (kind == TOP)

    def tree(x, y):
        """밑동 왼쪽 칸이 (x, y) 인 나무를 둘 수 있으면 둔다."""
        if any(abs(x - a) < 4 and abs(y - b) < 4 for a, b in trees):
            return False
        on = [(x + dx, y + dy) for dx, dy in B.TREE]
        if not all(8 <= i < w - 8 and 8 <= j < h - 8 and free[j, i] and not (body[j, i] and wall[j, i]) for i, j in on):
            return False
        for i, j in on:             # 가지 사이로 비치는 막힌 칸에는 돌을 깐다
            if rest[j, i] and (i - x, j - y) not in B.TRUNK:
                main[j, i] = B.STONES[(i + j) % 3]
        put(B.TREE, x, y, 0)
        trees.append((x, y))
        return True
    spots = [(x, y) for y in range(8, h - 8) for x in range(8, w - 8)]
    rng.shuffle(spots)
    for x, y in got + spots:
        if len(trees) < 5 and all(rest[y + dy, x + dx] and not by_step[y + dy, x + dx] for dx, dy in B.TREE_FOOT):
            tree(x, y)
    up = 0
    for x, y in spots:
        if up < 2 and all(flat[y + dy, x + dx] for dx, dy in B.TREE_FOOT):
            up += tree(x, y)
    # 고원 위의 바위
    for cells, most in ((CRAG, 1), (GRAVEL, 2)):
        put_on = 0
        for x, y in spots:
            if put_on < most and all(9 <= x + dx < w - 9 and 9 <= y + dy < h - 9 and flat[y + dy, x + dx] and free[y + dy, x + dx] for dx, dy in cells):
                put(cells, x, y)
                put_on += 1
    for need in (4, 3, 2):
        for y in range(8, h - 8):
            for x in range(8, w - 9):
                rock = B.ROCKS[0]
                on = [(x + dx, y + dy) for dx, dy in rock]
                if (all(free[j, i] and not wall[j, i] for i, j in on) and rest[y + 1, x] and rest[y + 1, x + 1]
                        and sum(rest[j, i] for i, j in on) >= need):
                    put(rock, x, y, 1)
    # 물릴 두께가 없는 곧은 아래쪽 테두리에는 바위를 걸쳐 끊는다
    for y in range(9, h - 8):
        lab, k = nd.label((rim[y] == 0x11) & go[y - 1] & screen[y])
        for i in range(1, k + 1):
            at = np.nonzero(lab == i)[0]
            x = at[0] + int(rng.integers(1, 4))
            while len(at) > 4 and x + 1 <= at[-1]:
                if all(free[y - d, x + e] and not track[y - d, x + e] for d in (0, 1) for e in (0, 1)):
                    put(B.ROCKS[0], x, y - 1, 1)
                x += int(rng.integers(4, 8))
    # 물릴 두께가 없는 곧은 옆 테두리도 마찬가지
    for x, a, b, dx in upright(t):
        a, b = max(a, 9), min(b, h - 10)
        for y in range(a + 1, b, 4) if b - a >= 3 else ():
            i = min(x, x - dx)
            if all(free[y + d, i + e] and no[y + d, i + e] for d in (0, 1) for e in (0, 1)):
                put(B.ROCKS[0], i, y, 1)
    for y, x in zip(*np.nonzero(rest & free)):
        put({(0, 0): B.STONES[rng.integers(3)]}, x, y)
    # 지나다니는 칸의 덤불과 잔돌
    bushes = []
    for x, y in spots:
        on = [(x + dx, y + dy) for dx, dy in B.BUSH]
        if len(bushes) < 2 and all(8 <= i < w - 8 and 8 <= j < h - 8 and go[j, i] and free[j, i] and not track[j, i] and not gate[j, i] and not wall[j, i] and not steps[j, i]
                                   and top[j, i] == NONE for i, j in on) and all(abs(x - a) + abs(y - b) > 9 for a, b in bushes):
            put(B.BUSH, x, y)
            depth[y, x:x + 3], depth[y + 1, x:x + 3] = lvl[y + 1, x] + 2, lvl[y + 1, x] + 1      # 두 줄 모두 선 풀: 안에 선 인물은 허리까지 묻힌다
            bushes.append((x, y))
    for x, y in spots:
        if free[y, x] and go[y, x] and main[y, x] == 1 and rng.random() < 0.02:
            main[y, x] = B.PEBBLES[rng.integers(3)]
    ledge = np.where(steps, step, 0)
    # 옆 테두리가 못 가는 칸 앞에서 멈추면 벽이나 바위에 닿을 때까지 두 칸 안에서 잇는다
    for y, x in zip(*np.nonzero(np.isin(ledge, (RIM[0x77], RIM[0x67])))):
        for dy in (-1, 1):
            for i in (1, 2):
                j = y + dy * i
                if not 0 <= j < h or go[j, x] or wall[j, x] or ledge[j, x] or main[j, x] != 1:
                    break
                main[j, x] = ledge[j, x] = ledge[y, x]
    # 이어질 테두리가 없는 안쪽 모서리 조각은 뺀다
    for k, dx, dy in ((BACK_IN_W, -1, -1), (BACK_IN_E, 1, -1), (RIM[0x6e], -1, 1), (RIM[0x6f], 1, 1)):
        lone = (ledge == k) & (shift(ledge, dx, 0) == 0) & (shift(ledge, 0, dy) == 0)
        main[lone], ledge[lone] = 1, 0
    down = np.isin(shift(dark, 0, -1), (0x38, 0x48)) & ~shift(wall, 0, -1)
    aside = (shift(dark, -1, 0) > 0) & ~shift(wall, -1, 0)
    for (k, way), t_ in SHADED.items():
        main[(ledge == k) & (main == k) & (down if way == 'down' else aside & ~down)] = t_
    low = under(ledge, rim, face)
    main = np.where(low > 0, low, main)
    s = slice(8, -8)
    return [a[s, s] for a in (floor, main, top, depth)]


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    rec, table, cp = O.rec(wd[0]), O.rec(wd[1]), O.rec(wd[3])
    walk = R.Walk(rec, cp)
    # 합성 칸은 바닥이 칸 높이보다 위에 있을 수 있다(한 단 위, 골짜기 위에 떠 있는 땅은 여섯 단 위)
    mask = np.where(walk.v >= 0x8000, walk.mask[(walk.v >> 6) & 511], 0)
    tops = (walk.v & 63) + np.where(mask >> 6 & 1, 6, mask >> 1 & 1)
    users = defaultdict(list)
    for i in range(256):
        if not table[i * 10] & 0x80:
            users[table[i * 10] & 31].append((i % 16, i // 16))
    places_of = {p for ps in users.values() for p in ps}
    layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)

    def blank():
        return [walk.v.copy(), np.full((H, W), NONE), np.full((H, W), KEEP_OLD), np.full((H, W), NONE), np.full((H, W), NONE)]
    deco = 'road_' + SCENE.replace('#', '_')
    base, lines, uncover = blank(), ['scene\t%s\t%d\t%d\t%s\t-' % (SCENE, TILES, COMP, deco)], []

    def save(name, cells):
        np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', name + '.bin'))
    for q, places in sorted(R.room_reach(walk, rec, table).items()):
        x0, y0 = (q & 3) * 32, (q >> 2) * 16
        go, body = np.zeros((16, 32), bool), np.zeros((16, 32), bool)
        for x, y, z in places:
            go[y - y0, x - x0:x - x0 + 2] = True
            body[max(0, y - y0 - 3):y - y0 + 1, x - x0:x - x0 + 2] = True
        for n, (rx, ry) in enumerate(users[q]):
            cells = blank() if n else base
            joins = {s: 1 + int(np.random.default_rng([x, ry, k]).integers(0, 3)) for s, x, k in (('L', rx - 1, 0), ('R', rx, 1))
                     if s in R.SIDES[q] and (x + (s == 'R'), ry) in places_of}
            got = paint(go, body, tops[y0:y0 + 16, x0:x0 + 32], R.SIDES[q], np.random.default_rng([175, rx, ry]), joins, q)
            for a, b in zip(cells[1:], got):
                a[y0:y0 + 16, x0:x0 + 32] = b
            if n:
                name = '%s_%d_%d' % (deco, rx, ry)
                save(name, cells)
                lines.append('room\t%s\t%d\t%d\t%s' % (SCENE, rx, ry, name))
        for y, x in zip(*np.nonzero(body)):
            v = int(walk.v[y0 + y, x0 + x])
            if v >= 0x8000:
                uncover += ['uncover\t%s\t%d\t%d\t%d' % (SCENE, x0 + x, y0 + y, k) for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]
    save(deco, base)
    ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines + ['made\t' + SCENE] + uncover, [(SCENE, M.tag(wd[0]), '392', '-', '-', '-', '카테드랄 앞길(cathedral_scenes.py): t%d c%d %s' % (TILES, COMP, deco))]
