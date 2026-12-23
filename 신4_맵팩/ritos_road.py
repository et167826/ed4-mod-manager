"""리토스도로(J#51·J#57)를 신4 쥬얼로드(RD06000·RD06100, 배치 288·417, 타일셋 395·합성표 156) 그림으로 만든다.

구4 맵이 골다산길(golda_road.py)과 같아 땅 모양과 층진 고원을 뽑는 규칙을 따로 읽어 들여 이 배치의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 잿빛 흙. 절벽 밑을 따라 누런 풀, 가운데로 군데군데 끊기는 주황 모랫길
  - 막힌 칸: 갈색 흙의 고원과 층진 절벽. 두 배치에는 바위가 없어 마른 나무로 막고, 덤불은 걷는 칸에 드문드문 둔다
J#57 은 구4 의 다리와 개울을 골다산길 J#94 처럼 신4 치브리가도(타일셋 308)에서 옮겨 온다.
걷는 판정·높이는 구4 그대로다.
"""
import importlib.util
import os
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as nd

import baldk_west as B
import cave_ponds
import cave_scenes as CS
import road_scenes as R
import ship_scenes

CLIMB, PASS = SCENES = ('J#51', 'J#57')
TILES, COMP = 395, 156


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('ritos_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


G = own('golda_road')
U, V, J = G.U, G.V, G.J

# ---- 타일 번호 ----
TREE = B.TREE                                       # 배치 288·417 에 선 마른 나무
# 좌우로 뒤집은 나무를 넣을 번호(그림 없이 번호표만 있던 자리)
MIRROR = dict(zip(TREE.values(), (0x30b, 0x31b, 0x32b, 0x333, 0x33a, 0x33b, 0x34a, 0x34b, 0x35a, 0x35b, 0x367, 0x36a, 0x36b, 0x36c, 0x36d, 0x36e, 0x36f, 0x377, 0x3c6, 0x3d6, 0x3e6)))
FLIP = {(1 - x, y): MIRROR[k] for (x, y), k in TREE.items()}
ROCK, STONES = CS.block(0xdb, 2, 2, 0, 1), (0xfb, 0xfc)      # 바위의 기준은 왼쪽 위 칸
# 치브리가도에서 옮겨 오는 물과 다리의 빈 번호
MOVED = dict(zip(G.MOVED, (0x19, 0x7f, 0x80, 0x8b, 0xce, 0xcf, 0xde, 0xdf, 0xe9, 0x179, 0x17a, 0x17c, 0x184, 0x18d, 0x18e, 0x18f,
                           0x193, 0x194, 0x1a3, 0x1a4, 0x1ae, 0x2c5, 0x2c6, 0x8c, 0x8d, 0x3f4, 0x3f5, 0x3f6)))
MARKS = (*MIRROR.values(), 0x8c, 0x8d, 0x3f4, 0x3f5, 0x3f6)        # 번호표를 지우고 쓰는 자리

G.TILES, G.CLIMB, G.PASS, G.GREEN, G.DEAD = TILES, CLIMB, PASS, TREE, FLIP
G.WATER, G.MOVED = np.vectorize({v: MOVED[k] for k, v in G.MOVED.items()}.get)(G.WATER), MOVED
U.SCENE, U.TILES, U.ROCK, U.ROCK2, U.STONES = CLIMB, TILES, ROCK, ROCK, STONES
U.TREES = dict(tree=TREE, mirror=FLIP, brown=TREE, dead=FLIP)
U.PILE, U.PILE_UNDER = {(dx, dy - 1): k for (dx, dy), k in ROCK.items()}, {}       # 바위는 겹쳐 쌓지 않는다
U.TREES['boulder'] = {(dx, dy - 1): k for (dx, dy), k in ROCK.items()}        # 길가 막힌 자리에 나무 대신 세우는 바위(왼쪽 아래 칸이 기준)
J.TILES, J.ROCK, J.STONE, J.PEBBLES, J.GREEN, J.DEAD = TILES, CS.block(0xdb, 2, 2), STONES[0], B.PEBBLES, TREE, FLIP


def bare_rim(tile, k, under=None):
    """턱 테두리 k: 테두리 돌만 남기고 안쪽의 고원 흙을 비워 잿빛 바닥이 비치게 한다. under 를 주면 비운 데를 그 타일로 채운다."""
    t = tile.copy()
    light = tile[..., :3].astype(int).sum(-1) > 440
    side = ((1, 1), (0, 0)) if k in (0x20, 0x22) else ((0, 0), (1, 1)) if k in (0x11, 0x31) else ((0, 0), (0, 0))
    wide = np.pad(light, tuple((8 * a, 8 * b) for a, b in side), mode='wrap')          # 같은 타일이 이어지는 쪽은 이어서 잰다
    wide &= nd.convolve(wide.astype(int), np.ones((3, 3), int), mode='nearest') > 3
    away = nd.distance_transform_edt(~wide)[8 * side[0][0]:8 * side[0][0] + 16, 8 * side[1][0]:8 * side[1][0] + 16]
    keep = away < 1.5
    if k in (0x30, 0x31, 0x32):         # 돌 밑은 벽면
        keep = np.logical_or.accumulate(keep, 0)
    out = ~keep
    if under is None:
        t[out] = 0
        soft = keep & (away >= 1) & nd.binary_dilation(out)
        t[soft, 3] = t[soft, 3] * 0.6
    else:
        inner = out & (tile[..., 3] > 0)
        t[inner] = under[inner]
    return t


def bare_foot(tile, grass):
    """절벽 밑동에 붙은 풀을 지우고 그 자리의 그늘만 남긴 것. grass = 풀밭의 평균 밝기."""
    t = tile.copy()
    c = tile[..., :3].astype(float)
    olive = (c[..., 1] >= c[..., 0] * 0.87) & (c[..., 0] >= 38) & (np.arange(16)[:, None] > 2)
    olive = nd.binary_closing(np.pad(olive, 2, mode='edge'), np.ones((2, 2), bool))[2:-2, 2:-2]
    lab, _ = nd.label(np.pad(olive, ((0, 1), (0, 0)), constant_values=True), np.ones((3, 3)))
    olive = lab[:-1] == lab[-1, 0]      # 땅에 이어진 것만
    shade = 1 - nd.uniform_filter(c.mean(-1), 3, mode='nearest') / grass
    t[olive] = 0
    t[olive, 3] = (np.clip(shade, 0, 0.75) * 255)[olive]
    return t


J.bare_rim = bare_rim


class Bare:
    """N 과 같되 타일셋 TILES 에서 번호표를 지우고 뒤집은 나무를 넣어 준다."""
    def __init__(self, N):
        self.N, self.sheet = N, N.tiles(TILES).copy()
        self.sheet[list(MARKS)] = 0
        for i, k in MIRROR.items():
            self.sheet[k] = self.sheet[i][:, ::-1]

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


class Tiles(G.Tiles):
    """이 길의 타일셋: Bare 에 골다산길과 같은 턱·물·다리를 더하고, 절벽 밑동은 풀 없는 것도 둔다."""
    def __init__(self, N):
        super().__init__(Bare(N))
        t = self.sheet
        grass = t[[U.TURF + 16 * j + i for j in range(4) for i in range(4)]][..., :3].mean()
        for i, k in G.SUNK.items():
            t[k] = bare_foot(t[i], grass)
        for (b, i), k in G.K.UNDER.items():     # 비스듬한 절벽 밑동 아래로 이어진 턱
            if b not in G.SUNK:
                continue
            over, low = t[G.SUNK[b]].astype(float), t[{0x6b: 0x61, G.K.UPPER[0x6b]: 0x51}.get(i, i)].astype(float)
            a, c = over[..., 3:] / 255, low[..., 3:] / 255 * (1 - over[..., 3:] / 255)
            t[k] = np.round(np.concatenate([(over[..., :3] * a + low[..., :3] * c) / np.maximum(a + c, 1e-6), (a + c) * 255], -1))


# ---- 바닥 ----
BOX3 = np.ones((3, 3), bool)
PLUS = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)
FEET = {**{i: k for i, k in G.SUNK.items()}, **{0x8000 + i - 0x0c: k for i, k in G.SUNK.items()}}
# 턱 테두리의 돌이 바깥 끝에 놓여 풀이 그대로 닿아도 되는 쪽
OUTER = {J.RIM[0x20]: ((-1, 0),), J.RIM[0x22]: ((1, 0),), J.RIM[0x11]: ((0, -1),), J.RIM[0x10]: ((0, -1), (-1, 0)), J.RIM[0x12]: ((0, -1), (1, 0))}
TURF_EDGE = [U.TURF_RING + 16 * j + i for j in range(3) for i in range(3)]
TRACK_EDGE = [U.TRACK_RING + 16 * j + i for j in range(3) for i in range(3)]


def winding(track, free, rng, soil=None):
    """모랫길의 네 칸 넘게 곧은 변을 두세 칸씩 먹이거나 내밀어 굽이치게 한다. 길이 끊기거나 두 칸보다 가늘어지는 자리는 두지 않는다. soil 을 주면 그 칸과 맞닿은 변만 고친다."""
    def solid(a):
        rock = np.zeros_like(a) if soil is None else ~soil
        return R.opened(np.pad(a | rock, 8, mode='edge'), 2, 2)[8:-8, 8:-8] & ~rock
    h, w = track.shape
    track = solid(track)
    for _ in range(10):
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            side = track & ~R.shift(track, dx, dy)
            if soil is not None:
                side &= R.shift(soil, dx, dy)
            for n in range(2, (w if dx else h) - 2):
                row = side[:, n] if dx else side[n]
                at = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(int), [0]))))
                for p, q in zip(at[::2], at[1::2]):
                    if q - p < 5:
                        continue
                    k = p + int(rng.integers(1, q - p - 2))
                    part = slice(k, k + int(rng.integers(2, 4)))
                    new = track.copy()
                    if rng.random() < 0.5:
                        new[(part, n) if dx else (n, part)] = False
                    else:
                        new[(part, n + dx) if dx else (n + dy, part)] = True
                    new = solid(new & (free | track))
                    if (new != track).any() and nd.label(new)[1] <= nd.label(track)[1] and (new[[0, -1]] == track[[0, -1]]).all() and (new[:, [0, -1]] == track[:, [0, -1]]).all():
                        track = new
    return track


def meadow(pics, info, border, rng):
    """배치 417 처럼 절벽 밑을 따라 누런 풀을 두르고 가운데는 잿빛 흙, 그 위로 굽이치는 모랫길. border = 옆방과 맞닿아 흙으로 맺는 칸."""
    floor, main, top, depth = pics
    h, w = floor.shape
    wall = info['wall']
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    plateau = (floor & ~0x33) == U.SAND
    ground = ~wall & ~plateau
    lift = ground & np.isin(main, (0x38, 0x48, 0x58)) & (top == R.NONE)       # 그늘은 위로 올려 칸을 비운다
    top[lift], main[lift] = main[lift], 1
    main[ground & np.isin(main, TURF_EDGE + TRACK_EDGE)] = 1
    # 두 줄까지의 낮은 턱에는 높은 절벽의 그늘진 모서리(열 3, 옆으로 이어지는 열 0)를 쓰지 않는다: 한 칸만 검게 박혀 보인다
    if 'n' in info:
        front = ground & (main >= 0x40) & (main < 0x70) & (info['n'] > 0) & (info['n'] < 3)
        side = main & 15
        joined = R.shift(front | wall, -1, 0) | R.shift(front, -1, 1)
        black = front & ((side == 3) | (side == 0) & joined)
        main[black] = (main[black] & 0x70) | 1
    old = ground & ((floor & ~0x33) == U.TRACK)
    free = ground & info['go'] & (main == 1)
    track = winding(old, free & ~nd.binary_dilation(wall | plateau, BOX3), rng) & free
    feet = np.isin(main, list(FEET))
    rows = np.minimum(np.minimum(yy, h - 1 - yy), np.minimum(xx, w - 1 - xx))
    border = border & (rows < 1)
    # 풀밭: 밑동에서 가까운 데와 군데군데
    under = R.shift(feet, 0, -1) | R.shift(feet, 1, 0) | R.shift(feet, -1, 0)
    near = nd.distance_transform_edt(~feet)
    main[ground & np.isin(main, B.PEBBLES) & (R.noise(rng, h, w, 1.0) > 0.4)] = 1
    pins = ground & (main != 1) & ~feet & ~np.isin(main, B.PEBBLES)
    must = nd.binary_dilation(track, PLUS) | border | pins       # 테두리 안쪽과 모랫길 둘레는 흙
    for way in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        must |= R.shift(pins & ~np.isin(main, [k for k, to in OUTER.items() if way in to]), *way)
    want = ground & (under | (near + R.noise(rng, h, w, 1.6) * 1.9 < 3.4) | (R.noise(rng, h, w, 2.0) > 1.3)) & ~must
    def pad(a):
        return np.pad(a, 8, mode='edge')
    keep, rock = pad(must & ~wall), pad(wall)
    light = R.drop_small(pad(want), 5)
    for turn in range(6):       # 절벽이 아닌 쪽의 모난 귀와 한 칸 폭의 뿔은 깎고, 흙이 한 칸 폭으로 남은 데는 메운다
        light = R.opened(light | rock, 2, 2) & ~rock
        light = ~R.opened(~light, 2, 2) & ~keep & ~rock
        n, s, e, west = (R.shift(light | rock, *d) for d in ((0, -1), (0, 1), (1, 0), (-1, 0)))
        light &= ~((e ^ west) & (n ^ s) & (rng.random(light.shape) < 0.6 * (turn < 2)))
    light = U.no_blocks(R.opened(light | rock, 2, 2) & ~rock, 5)
    inner = np.s_[8:-8, 8:-8]
    light[inner] = U.no_blocks(winding(light[inner], ground & ~must, rng, ground), 5) & ground & ~must
    edge = R.ring(~light, U.TURF_RING, 1)[8:-8, 8:-8]
    light = light[8:-8, 8:-8] & ground
    floor[ground] = np.where(light, U.TURF, U.DIRT)[ground] + phase[ground]
    main[light & np.isin(main, B.PEBBLES)] = 1
    main[ground & ~light & np.isin(main, B.PEBBLES) & (edge != 1)] = 1
    on = ground & ~light & (main == 1)
    main[on] = edge[on]
    floor[track] = (U.TRACK + phase)[track]
    trail = R.ring(pad(track), U.TRACK_RING, 1)[8:-8, 8:-8]
    main[track] = trail[track]
    # 풀이 닿지 않는 밑동은 풀을 지운 것으로 바꾼다
    for y, x in zip(*np.nonzero(feet)):
        k = int(main[y, x])
        i = (k & 0x7fff) + 0x0c if k & 0x8000 else k
        sides = [(y + 1, x), *{0x60: [(y, x - 1)], 0x62: [(y, x + 1)]}.get(i, [])]
        sides = [(b, a) for b, a in sides if 0 <= b < h and 0 <= a < w and ground[b, a] and not feet[b, a]]
        if sides and all(light[p] for p in sides) or plateau[min(y + 1, h - 1), x]:
            floor[y, x] = (U.TURF + phase)[y, x]
        else:
            main[y, x] = FEET[k]
            floor[y, x] = (U.DIRT + phase)[y, x]
    info['track'], info['light'] = track, light


G.meadow = meadow


def clear_tiers(pics, info):
    """고원 위층에 걸친 바위에 더해, 밑동이 벽면 위에 떠 있는 바위도 치운다."""
    tiers(pics, info)
    main, top, depth = pics[1:]
    lab, n = nd.label(np.isin(top, list(ROCK.values())))
    face = np.isin(main, [0x8000 + k - 0x0c for k in range(0x30, 0x70) if k & 15 < 7])
    for i in range(1, n + 1):
        on = lab == i
        if (on & face & ~R.shift(on, 0, 1)).any():
            top[on], depth[on] = R.NONE, R.FLAT


tiers, G.clear_tiers = G.clear_tiers, clear_tiers

# ---- J#51 ----
V.CLIMB, V.TILES, V.Tiles = CLIMB, TILES, Tiles
# 길 한가운데로 나온 막힌 자리에 세울 것과 꺾는 턱, 흙길이 거쳐 가는 칸(great_valley.py 와 같은 꼴)
V.THINGS = {(8, 4): ((25, 14, 'tree'), (8, 12, 'tree'), (18, 4, 'tree'),),
            (9, 7): ((25, 14, 'tree'), (3, 14, 'mirror'), (28, 10, 'mirror'), (25, 4, 'tree'), (2, 5, 'mirror'),),
            (8, 12): ((25, 14, 'mirror'), (10, 13, 'tree'), (28, 7, 'tree'), (19, 4, 'mirror'),),
            (8, 5): ((16, 7, 'spur'), (12, 10, 'tree'), (26, 5, 'tree'), (27, 14, 'tree'),),
            (7, 11): ((16, 7, 'tree'), (12, 10, 'boulder'), (22, 5, 'mirror'), (8, 4, 'mirror'), (26, 14, 'tree'),),
            (8, 13): ((16, 7, 'spur'), (12, 10, 'mirror'), (28, 5, 'mirror'), (7, 5, 'mirror'),),
            (8, 6): ((8, 10, 'tree'), (26, 12, 'mirror'),),
            (9, 8): ((24, 7, 'tree'), (7, 7, 'mirror'),),
            (7, 10): ((7, 7, 'tree'), (9, 13, 'tree'), (20, 4, 'mirror'),),
            (8, 14): ((9, 11, 'boulder'), (26, 14, 'tree'), (23, 6, 'mirror'), (8, 5, 'boulder'),),
            (8, 7): ((28, 13, 'mirror'), (3, 12, 'tree'), (28, 6, 'tree'), (20, 6, 'mirror'),),
            (7, 12): ((2, 9, 'tree'), (25, 5, 'mirror'), (25, 14, 'mirror'),)}
V.TONGUE, V.TURNS = {}, {r: ((13, 11),) for r in ((8, 5), (7, 11), (8, 13))}
V.VIA = {(8, 4): ((16, 8),), (9, 7): ((16, 8),), (8, 12): ((16, 9),), (8, 7): ((11, 10),), (7, 12): ((11, 11),),
         (8, 6): ((13, 8),), (9, 8): ((13, 9),), (7, 10): ((13, 9),), (8, 14): ((16, 10),), (7, 9): ((15, 9),),
         (8, 9): ((12, 10),), (9, 9): ((14, 8),), (8, 5): ((15, 9),), (7, 11): ((15, 9),), (8, 13): ((15, 9),),
         (8, 15): ((10, 5), (6, 9), (9, 13))}
V.SEEDS = {(6, 4): 2, (7, 4): 12, (7, 9): 9, (7, 10): 0, (7, 11): 2, (7, 12): 1, (8, 4): 4, (8, 5): 8, (8, 6): 6, (8, 7): 2, (8, 9): 0, (8, 12): 9, (8, 13): 9, (8, 14): 11, (8, 15): 12, (9, 7): 10, (9, 8): 8, (9, 9): 9}      # 절벽 굴곡과 물건 자리를 뽑는 씨앗
G.WITHERED, G.CUTS, G.SPARED, G.BOULDERS = (), {(8, 7): ((10, 3, 4),), (7, 12): ((10, 3, 4),)}, {}, {}
# 옆방과 이으면 돌이 셋 잇따르는 자리에서 뺄 돌
SPARED = {(6, 4): ((31, 12),), (8, 9): ((0, 12), (31, 12))}
V.MOODS = (dict(grass=1.4, turf=0.8, trees=3, up=2, rocks=0, gravel=0, bushes=3, pebbles=0.03),
           dict(grass=1.0, turf=1.2, trees=2, up=3, rocks=0, gravel=0, bushes=2, pebbles=0.04),
           dict(grass=1.8, turf=0.6, trees=3, up=1, rocks=0, gravel=0, bushes=3, pebbles=0.02))

# 같은 구4 화면을 쓰는 방끼리 닮지 않게 따로 정한 분위기
MOODS = {(8, 4): dict(grass=0.6, turf=1.2, trees=4, up=2, rocks=0, gravel=0, bushes=2, pebbles=0.04),
         (9, 7): dict(grass=1.2, turf=0.8, trees=5, up=2, rocks=0, gravel=0, bushes=3, pebbles=0.03),
         (8, 12): dict(grass=1.2, turf=0.8, trees=4, up=3, rocks=0, gravel=0, bushes=3, pebbles=0.03),
         (8, 5): dict(grass=2.0, turf=1.2, trees=5, up=4, rocks=0, gravel=0, bushes=2, pebbles=0.04),
         (7, 11): dict(grass=2.0, turf=1.2, trees=4, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.04),
         (8, 13): dict(grass=0.6, turf=1.2, trees=4, up=2, rocks=0, gravel=0, bushes=2, pebbles=0.04),
         (8, 6): dict(grass=2.0, turf=0.6, trees=3, up=2, rocks=0, gravel=0, bushes=3, pebbles=0.02),
         (9, 8): dict(grass=2.0, turf=0.6, trees=2, up=2, rocks=0, gravel=0, bushes=3, pebbles=0.02),
         (7, 10): dict(grass=1.2, turf=0.6, trees=4, up=4, rocks=0, gravel=0, bushes=3, pebbles=0.02),
         (8, 14): dict(grass=1.2, turf=1.2, trees=3, up=3, rocks=0, gravel=0, bushes=2, pebbles=0.04),
         (8, 7): dict(grass=2.0, turf=1.2, trees=4, up=3, rocks=0, gravel=0, bushes=2, pebbles=0.04),
         (7, 12): dict(grass=1.2, turf=0.6, trees=3, up=3, rocks=0, gravel=0, bushes=3, pebbles=0.02)}


def spared(picture):
    def f(g, q, t2):
        g['mood'] = MOODS.get(g['room'], g['mood'])
        pics, info = picture(g, q, t2)
        for x, y in SPARED.get(g['room'], ()):
            assert pics[2][y, x] in STONES, (g['room'], x, y)
            pics[2][y, x] = R.NONE
        return pics, info
    return f


V.picture = spared(V.picture)


def climb(M, O, N, out, wd, infos=None):
    lines, _ = V.climb(M, O, N, out, wd, infos)
    return lines, [(CLIMB, M.tag(wd[0]), '288', '-', '-', '-', '리토스도로(ritos_road.py): t%d c%d road_J_51' % (TILES, COMP))]


# ---- J#57 ----
THINGS = (('green', 13, 24), ('dead', 7, 27))
BOULDERS = (24, 16), (0, 16)                         # 고원의 곧은 테두리에 걸치는 바위(왼쪽 아래 칸)
LONE = 7, 27
LOOSE = 1, 14                                        # 물에 선 절벽에 걸쳐 치울 바위
SEED = 27


def pass_(M, O, N, out, wd, infos=None):
    """J#57 의 (maps.tsv 줄, report 줄)."""
    rec, cp = O.rec(wd[0]), O.rec(wd[3])
    walk = R.Walk(rec, cp)
    v, _, highest = J.seen_height(walk)
    layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
    (x0, y0, w, h, places), = CS.screens((G.AREA, G.DOORS), walk, rec, None)
    go, body, low = J.ground(places, x0, y0, h, w)
    box = np.s_[y0:y0 + h, x0:x0 + w]
    stand = np.zeros((h, w), int)               # 칸마다 딛고 서는 가장 높은 땅: 그 위로 솟은 덤불은 땅으로 치지 않는다
    for x, y, z in places:
        at = np.s_[y - y0, x - x0:x - x0 + 2]
        stand[at] = np.maximum(stand[at], z - 1)
    high = np.where(go, np.minimum(highest[box], stand), highest[box])
    high[G.LOG_ROW - 1:G.LOG_ROW + 1, G.LOG_COL:G.LOG_COL + G.LOG] = G.BANK
    cells = J.blank(walk)
    pics, info = J.paint(go, body, low, high, v[box], '', G.ENDS, np.random.default_rng([57, SEED]), things=THINGS, low_road=9)
    for (dx, dy), k in J.ROCK.items():
        pics[2][LOOSE[1] + dy, LOOSE[0] + dx] = R.NONE
        for x, y in BOULDERS:
            pics[2][y + dy, x + dx], pics[3][y + dy, x + dx] = k, R.FLAT
    meadow(pics, info, np.zeros((h, w), bool), np.random.default_rng([417, SEED]))
    main, top, depth = pics[1:]
    x, y = LONE                                 # 이 나무는 바위로 바꾼다
    for (dx, dy), k in FLIP.items():
        assert top[y + dy, x + dx] in (k, *TREE.values()), (x + dx, y + dy)
        if top[y + dy, x + dx] == k:
            top[y + dy, x + dx], depth[y + dy, x + dx] = R.NONE, R.FLAT
    for (dx, dy), k in J.ROCK.items():
        top[y + dy, x + dx], depth[y + dy, x + dx] = k, R.FLAT
    G.brook(pics, info, walk.v[box] & 63, N.comp(COMP))
    row, col = G.LOG_ROW, G.LOG_COL             # 통나무 자리: 왼쪽에 풀숲, 오른쪽에 바위
    spot = np.s_[row - 1:row + 2, col:col + G.LOG + 1]
    gone = np.isin(top[spot], [*B.BUSH.values(), *ROCK.values()])
    top[spot][gone], depth[spot][gone] = R.NONE, R.FLAT
    for things, x in (({(dx, dy - 1): k for (dx, dy), k in B.BUSH.items()}, col - 1), (J.ROCK, col + 2)):
        for (dx, dy), k in things.items():
            top[row + dy, x + dx], depth[row + dy, x + dx] = k, G.BANK + 1 - dy
    floor, main, top, _ = pics
    stands = info['wall'] & R.shift(info['wet'], 0, 1) & (top == R.NONE)       # 바로 앞이 물인 절벽 밑동도 물에 선다: 붙은 풀·흙이 비치지 않게
    yy, xx = np.mgrid[:h, :w]
    for i, k in G.SUNK.items():
        on = stands & ((main == k) | (main == 0x8000 + i - 0x0c))
        top[on], main[on] = k, G.WATER[yy % 4, xx % 4][on]
    ends = (top == J.FILLED[0x13]) & R.shift(info['wall'], 1, 0) & R.shift(np.isin(main, G.WATER), 0, -1)
    top[ends] = J.FILLED[0x11]                  # 절벽에 닿는 물가 끝 칸도 돌로 잇는다
    for a, b in zip(cells[1:], pics):
        a[box] = b
    if infos is not None:
        infos[PASS, None] = dict(info, cells=[a[box].copy() for a in cells], at=(x0, y0))
    deco = 'road_J_57'
    np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (PASS, TILES, COMP, deco), 'made\t' + PASS]
    for y, x in zip(*np.nonzero(body)):
        k = int(walk.v[y0 + y, x0 + x])
        if k >= J.C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (PASS, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0]]
    flow = cave_ponds.water(M, N, SimpleNamespace(tiles=G.WET[0], comp=G.WET[1]), out, PASS, G.WET[2])
    lines += flow + [row.replace('\t0\t', '\t%d\t' % G.SINK_SLOT, 1) for row in flow] + ['sink\t%s\t%d\t%d' % (PASS, G.SINK_SLOT, G.SINK)]
    ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines, [(PASS, M.tag(wd[0]), '417', '-', '-', '-', '리토스도로(ritos_road.py): t%d c%d %s' % (TILES, COMP, deco))]


def build(M, O, N, out, recs, infos=None):
    lines, report = [], []
    for name, wd in recs:
        got = (climb if name == CLIMB else pass_)(M, O, N, out, wd, infos)
        lines += got[0]
        report += got[1]
    return lines, report
