"""실버산길(J#116·J#123)을 신4 부호의 길(RD19000, 배치 304, 타일셋 461·합성표 156) 그림으로 만든다.

J#116 산길: 구4 맵이 키트산길·아이톤산길과 같아 땅 모양, 턱, 풀밭, 가림의 규칙(preop_road.py 와 그것이 부르는 gardenhill_road.py)을 따로 읽어 들여 이 배치의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 누르스름한 흙. 절벽과 턱의 밑동을 따라 짧은 풀, 가운데로 군데군데 끊기는 모랫길, 덤불과 잔돌
  - 막힌 칸: 밝은 모랫빛 고원과 층진 잿빛 절벽. 배치 304 에는 바위와 푸른 나무가 없어 마른 나무로 막는다
  - 구4 의 낭떠러지 자리도 고원으로 막는다(이 배치에는 골짜기가 없다)
J#123 물가의 앞길: 배치 304 에는 물과 다리가 없어 신4 치브리가도(배치 421, 타일셋 308)의 물과 나무다리를 옮겨 온다. 물에는 들어갈 수 없다.
  말뚝 울타리는 배치 304 의 광산 어귀에 선 것이다.
걷는 판정·높이는 구4 그대로다. 턱과 그늘과 물을 넣은 것은 번호를 따로 매긴 시트(SHEET)에 담는다.
"""
import importlib.util
import os
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as nd

import cave_ponds
import cave_scenes as CS
import jijiki_road
import road_scenes as R
import ship_scenes

CLIMB, PASS = SCENES = ('J#116', 'J#123')
TILES, COMP, SHEET = 461, 156, 920


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('silver_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P = own('preop_road')
Q, G, U, V, J, K, B = P.Q, P.G, P.U, P.V, P.J, P.K, P.B

# ---- 타일 번호 ----
TREE = jijiki_road.DEAD                             # 배치 304 에 선 마른 나무와 칸마다 같다
ROCK, STONES = CS.block(0xdb, 2, 2, 0, 1), (0xfb, 0xfc)
for m in (P, Q, G, U, V, J):
    m.TILES = SHEET
P.CLIMB = G.CLIMB = V.CLIMB = Q.SCENE = U.SCENE = CLIMB
P.GREEN = P.DEAD = G.GREEN = G.DEAD = J.GREEN = J.DEAD = Q.TREE = Q.FLIP = TREE
P.ROCK, P.STONES = U.ROCK, U.STONES = Q.ROCK, Q.STONES = ROCK, STONES
U.ROCK2, U.PILE = ROCK, {(dx, dy - 1): k for (dx, dy), k in ROCK.items()}
GROUND = {}                      # 겹친 타일 번호들 → 그것을 한 장으로 그린 번호 (shaded)
# 폐광으로 가는 길에 버려진 도구: 배치 304 의 광산 앞마당에 놓인 것
CRATE = CS.block(0x13e, 2, 2)
BARREL = CS.block(0x10e, 2, 3)
CART = CS.block(0x15d, 3, 3)
U.TREES = dict(tree=TREE, mirror=TREE, brown=TREE, dead=TREE, boulder=U.PILE, crate=CRATE, barrel=BARREL, cart=CART)
J.ROCK, J.STONE = CS.block(0xdb, 2, 2), STONES[0]
V.LOOSE = (0x38, 0x48, 0x58, *STONES)


class Sheet:
    """N 과 같되 SHEET 를 타일셋 TILES 로 내준다."""
    def __init__(self, N):
        self.N = N

    def tiles(self, s):
        return self.N.tiles(TILES if s == SHEET else s)

    def map(self, s):
        return self.N.map(TILES if s == SHEET else s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def bare_foot(tile, grass):
    """절벽 밑동에 붙은 풀을 지우고 그 자리의 그늘만 남긴 것. grass = 풀밭의 평균 밝기."""
    t = tile.copy()
    c = tile[..., :3].astype(float)
    leaf = (c[..., 1] >= c[..., 0] * 0.9) & (c[..., 1] > c[..., 2] * 1.3) & (np.arange(16)[:, None] > 2)
    leaf = nd.binary_closing(np.pad(leaf, 2, mode='edge'), np.ones((2, 2), bool))[2:-2, 2:-2]
    lab, _ = nd.label(np.pad(leaf, ((0, 1), (0, 0)), constant_values=True), np.ones((3, 3)))
    leaf = lab[:-1] == lab[-1, 0]       # 땅에 이어진 것만
    shade = 1 - nd.uniform_filter(c.mean(-1), 3, mode='nearest') / grass
    t[leaf] = 0
    t[leaf, 3] = (np.clip(shade, 0, 0.75) * 255)[leaf]
    return t


Q.bare_foot = bare_foot


def merged(tiles, ids):
    """타일들을 차례로 겹친 그림."""
    c, a = np.zeros((16, 16, 3)), np.zeros((16, 16, 1))
    for i in ids:
        b = tiles[i][..., 3:] / 255
        whole = b + a * (1 - b)
        c, a = (tiles[i][..., :3] * b + c * a * (1 - b)) / np.maximum(whole, 1e-6), whole
    return np.round(np.dstack([c, a * 255])).astype(np.uint8)


class Tiles(P.Tiles):
    """preop_road 와 같되 벽 밑에서 시작하는 옆 테두리의 맨 윗돌은 위 귀를 둥글리고, 한 장으로 겹친 땅을 더한다."""
    def tiles(self, s):
        t = super().tiles(s)
        if s == SHEET:
            t = t.copy()
            for ids, k in GROUND.items():
                t[k] = merged(t, ids)
            for i, k in P.CROWN.items():
                first = int(np.nonzero(t[k][..., 3].any(1))[0][0])
                for row, (outer, inner) in enumerate(((3, 5), (1, 2), (0, 1))):     # 바깥쪽(돌), 안쪽(흙)에서 지울 폭
                    x = np.nonzero(t[k][first + row, :, 3])[0]
                    a, b = (outer, inner) if i == J.RIM[0x20] else (inner, outer)
                    t[k][first + row, x[:a]] = t[k][first + row, x[len(x) - b:]] = 0
        return t

DUSK = (0x38, 0x48, 0x58)       # 절벽 왼쪽 옆의 그늘


def dusky(meadow):
    """절벽 옆의 그늘은 늘 풀 위에 진다: 맨흙에 지면 칸 모양의 네모로 보인다. 방이 이어지는 줄은 옆방의 흙과 맞닿으므로 둔다."""
    def f(pics, info, border, rng):
        on = (np.isin(pics[1], DUSK) | np.isin(pics[2], DUSK)) & ~info['wall']
        on[0] = on[-1] = False
        key = Q.HERE.get('room')
        own = Q.TUFTS.get(key, ())
        Q.TUFTS[key] = (*own, *((x, y) for y, x in np.argwhere(on).tolist()))
        try:
            return meadow(pics, info, border, rng)
        finally:
            Q.TUFTS[key] = own
    return f


Q.meadow = G.meadow = dusky(Q.meadow)


def roomy(land):
    """광차는 세 칸이므로 셋째 칸에도 고원을 두지 않는다."""
    def f(*a):
        a = list(a)
        a[6] = (*a[6], *((x + 1, y, sort) for x, y, sort in a[6] if sort == 'cart'))
        return land(*a)
    return f


U.land = roomy(U.land)

# ---- J#116 ----
# 방이 쓰는 화면
SCREEN = {(7, 8): 17, (6, 9): 19, (7, 9): 14, (7, 10): 6, (6, 11): 0, (7, 11): 14, (7, 12): 6, (9, 12): 11, (10, 12): 1, (7, 13): 9, (8, 13): 2, (9, 13): 8}
P.SCREEN = Q.SCREEN = SCREEN


def rooms(q):
    return [r for r, s in SCREEN.items() if s == q]


# 길 한가운데로 나온 막힌 자리에 세울 것, 모랫길이 거쳐 가는 칸(great_valley.py 와 같은 꼴)
V.THINGS = {(6, 9): ((15, 11, 'crate'),),
            (6, 11): ((28, 14, 'tree'),),
            (7, 8): ((7, 13, 'crate'), (28, 11, 'barrel')),
            (7, 9): ((14, 8, 'barrel'), (16, 10, 'cart')),
            (7, 11): ((14, 8, 'dead'), (16, 9, 'crate'), (5, 13, 'barrel'), (7, 13, 'crate')),
            (7, 12): ((7, 11, 'crate'), (9, 13, 'barrel')),
            (7, 13): ((25, 14, 'barrel'),),
            (9, 12): ((4, 13, 'barrel'),),
            (9, 13): ((12, 12, 'barrel'),),
            (10, 12): ((6, 14, 'dead'), (27, 14, 'crate'))}
V.TONGUE, V.TURNS = {}, {}
V.VIA = {(6, 9): ((17, 8),),
         (7, 8): ((12, 9),),
         (7, 9): ((13, 10),),
         (7, 10): ((14, 7),),
         (7, 11): ((9, 9),),
         (7, 12): ((15, 9),),
         (7, 13): ((9, 10),),
         (8, 13): ((12, 10),),
         (9, 12): ((11, 8),),
         (9, 13): ((15, 8),)}
V.SEEDS = {(6, 9): 25, (6, 11): 22, (7, 8): 2, (7, 9): 5, (7, 10): 1, (7, 11): 29, (7, 12): 4, (7, 13): 7, (8, 13): 29, (9, 12): 3, (9, 13): 27, (10, 12): 21}        # 절벽 굴곡과 물건 자리를 뽑는 씨앗
G.WITHERED, G.CUTS, G.SPARED, G.BOULDERS = (), {}, {}, {}
Q.SPARED, Q.SHRUBS, Q.BRINK_ROCKS = {}, {}, {}
P.SPARED = {(6, 9): ((31, 12),), (6, 11): ((31, 12),), (8, 13): ((31, 12),), (7, 11): ((1, 12), (17, 10), (18, 9)), (10, 12): ((8, 14),)}      # 옆방의 돌과 이어 세 개가 줄짓는 잔돌
P.FULL = {}
# 배치 304 의 분위기: 절벽 밑마다 짧은 풀, 덤불 한둘, 잔돌 조금. 바위는 없다
V.MOODS = (dict(grass=1.4, turf=0.8, trees=2, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           dict(grass=1.0, turf=1.2, trees=2, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.03),
           dict(grass=1.8, turf=0.6, trees=1, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02))
Q.MOODS = {(6, 9): dict(grass=1.8, turf=0.6, trees=2, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (6, 11): dict(grass=1.8, turf=0.6, trees=4, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (7, 8): dict(grass=1.0, turf=1.2, trees=3, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.03),
           (7, 9): dict(grass=1.8, turf=0.6, trees=3, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (7, 10): dict(grass=1.0, turf=1.2, trees=2, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.03),
           (7, 11): dict(grass=1.8, turf=0.6, trees=5, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (7, 12): dict(grass=1.0, turf=1.2, trees=3, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.03),
           (7, 13): dict(grass=1.8, turf=0.6, trees=2, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (8, 13): dict(grass=1.8, turf=0.6, trees=3, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (9, 12): dict(grass=1.4, turf=0.8, trees=3, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (9, 13): dict(grass=1.4, turf=0.8, trees=4, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (10, 12): dict(grass=1.0, turf=1.2, trees=3, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.03)}
# 구4 의 턱 선을 따라 놓는 칸과 테두리를 잇는 칸(gardenhill_road.py 와 같은 꼴)
Q.TUFTS = {r: ((16, 11), (17, 11), (18, 11)) for r in rooms(9)}
Q.TRACED = {r: Q.TRACED[5, 11] for r in rooms(9)} | {r: Q.TRACED[9, 11] for r in rooms(6)}
Q.JOINS = {r: ((14, 9), (22, 11)) for r in rooms(6)}
Q.ROOTS = {r: ((13, 4),) for r in rooms(10)}


def sided(shape):
    """옆방이 없는 변은 화면 끝에서 곧게 맺지 않고 고원이 굽이치게 한다. 길 밖으로 나가는 변(EXITS)은 둔다."""
    def f(q, go, body, high, room, where, seed):
        whole = R.SIDES[q]
        near = {'L': (-1, 0), 'R': (1, 0), 'U': (0, -1), 'D': (0, 1)}
        R.SIDES[q] = ''.join(s for s in whole if s in EXITS.get(room, '') or (room[0] + near[s][0], room[1] + near[s][1]) in where)
        try:
            return shape(q, go, body, high, room, where, seed)
        finally:
            R.SIDES[q] = whole
    return f


EXITS = {(6, 11): 'L', (10, 12): 'R'}
# 막힌 칸이 한 줄로 길게 이어져 절벽 밑선이 곧아지는 곳: 이 칸들은 절벽을 물리고 잔돌을 둔다
NOTCH = {(7, 13): ((8, 3), (9, 3)), (6, 9): ((12, 1), (13, 1), (18, 2), (19, 2)), (7, 8): ((16, 1), (17, 1)), (9, 12): ((14, 2), (15, 2))}


def notched(shape):
    def f(q, go, body, high, room, where, seed):
        go, high = go.copy(), high.copy()
        for x, y in NOTCH.get(room, ()):
            go[y, x], high[y, x] = True, high[y + 1, x]
        return shape(q, go, body, high, room, where, seed)
    return f


def rubble(picture):
    def f(g, q, t2):
        pics, info = picture(g, q, t2)
        if (g['room'][0], g['room'][1] - 1) in SCREEN:       # 길 오른쪽의 절벽은 방의 첫 줄부터 윗돌로 시작한다: 앞면부터 나오면 네모나게 잘려 보인다
            floor, main = pics[0][0], pics[1][0]
            for x in range(17, 32):
                if J.C | 0x34 <= main[x] < J.C | 0x50 and main[x] & 15 >= 4:
                    floor[x], main[x] = U.SAND + (floor[x] & 0x33), J.C | 0x20 | min(main[x] & 15, 6)
                elif x > 19:
                    break
        first = pics[2][0] == 0x48       # 윗방에서 내려오는 그늘이 없다: 비스듬한 조각으로 시작한다
        pics[2][0, first] = 0x38
        for k, (x, y) in enumerate(NOTCH.get(g['room'], ())):
            pics[2][y, x], pics[3][y, x] = STONES[k % 2], R.FLAT
        return pics, info
    return f


# 길가의 넓은 터: 방 → (줄, 첫 칸, 끝 칸). 물건보다 넓고 길 쪽으로 트여 있다
YARDS = {(7, 11): ((12, 2, 9), (13, 4, 8)),
         (7, 12): ((6, 8, 10), (7, 8, 10), (8, 8, 10), (9, 8, 11), (10, 7, 11), (11, 7, 11), (12, 8, 11), (13, 9, 11)),
         (9, 12): ((10, 2, 4), (11, 2, 4), (12, 3, 6), (13, 4, 7)),
         (10, 12): ((13, 26, 29), (14, 23, 28), (13, 6, 9), (14, 4, 8)),
         (6, 9): ((10, 10, 18), (11, 13, 17)),
         (7, 8): ((13, 5, 9), (9, 27, 29), (10, 27, 29), (11, 27, 29), (12, 27, 28)),
         (9, 13): ((11, 10, 16), (12, 10, 14)),
         (7, 13): ((12, 26, 28), (13, 25, 28), (14, 23, 27)),
         (6, 11): ((12, 28, 30), (13, 27, 30), (14, 25, 29))}


for room, rows in YARDS.items():
    V.THINGS[room] = (*V.THINGS.get(room, ()), *((x, y, 'yard') for y, a, b in rows for x in range(a, b)))


def whole(refine):
    """땅은 물건 없이 다듬는다: 물건 자리를 비워 두면 벽이 물건 크기로 네모나게 파인다."""
    def f(g, zone, rng):
        bare = dict(g, things=[o for o in g['things'] if o[2] == 'yard'], got=[])
        refine(bare, zone, rng)
        g['t'], g['cut'] = bare['t'], bare['cut']
    return f


TOOLS = ('crate', 'barrel', 'cart')
ROOTS = ((0, 0), (1, 0), (-1, 0), (-1, -1), (0, -1), (1, -1), (2, -1))     # 고목의 뿌리가 닿는 칸


def rooted(picture):
    """고목은 뿌리가 닿는 칸이 모두 한 땅일 때만 세운다: 밑동 두 칸만 보면 뿌리가 고원의 테두리에 걸친다."""
    def f(*a):
        foot, U.B.TREE_FOOT = U.B.TREE_FOOT, ROOTS
        try:
            pics, info = picture(*a)
        finally:
            U.B.TREE_FOOT = foot
        t, (top, depth) = a[0]['t'][8:-8, 8:-8], pics[2:]
        for y, x in np.argwhere(np.isin(top, [k for (dx, dy), k in ROCK.items() if dx == dy == 0])):     # 고원의 옆 테두리에 걸친 바위
            at = np.s_[y:y + 2, x:x + 2]
            if t[at].any() and not (x and t[y, x - 1] and t[y, min(x + 2, 31)]):
                on = np.isin(top[at], [*ROCK.values()])
                top[at][on], depth[at][on] = R.NONE, R.FLAT
        return pics, info
    return f


def placed(shape):
    """물건은 저절로 트인 막힌 칸에만 세운다."""
    def f(*a):
        g = shape(*a)
        t = g['t']
        hidden = t | R.shift(t, 0, -1) | R.shift(t, 0, -2) | R.shift(t, 0, -3)
        g['got'] = []
        g['things'] = [(x, y, sort) for x, y, sort in g['things'] if sort != 'yard' and not any(hidden[y + dy, x + dx] for dx, dy in (U.TREES[sort] if sort in TOOLS else ROOTS) if dy > -2)]
        return g
    return f


V.refine = whole(V.refine)
V.shape = placed(notched(sided(V.shape)))


def halves(picture):
    """옆방이 없는 변에서 화면 끝에 반만 걸리는 바위는 뺀다."""
    def f(g, q, t2):
        pics, info = picture(g, q, t2)
        top, depth = pics[2:]
        x, y = g['room']
        for near, col, half in ((x - 1, 0, 1), (x + 1, -1, 0)):
            if (near, y) not in SCREEN:
                on = np.isin(top[:, col], [k for (dx, _), k in ROCK.items() if dx == half])
                top[on, col], depth[on, col] = R.NONE, R.FLAT
        return pics, info
    return f


V.picture = rubble(halves(rooted(V.picture)))


def climb(M, O, N, out, wd, infos):
    lines, _ = V.climb(M, O, N, out, wd, infos)
    Q.stand_behind(O, N, out, wd, lines, infos)
    # 합성표 156 의 빈 줄은 다른 길이 쓴다. 나뭇가지가 덮은 칸의 앞 땅은 합성으로 올리지 않고 가지만으로 가린다
    names = {'road_J_116'} | {l.split('\t')[4] for l in lines if l.startswith('room\t')}
    for name in names if Q.RAISED else ():
        path = os.path.join(out, 'deco', name + '.bin')
        cells = np.fromfile(path, '<u2')
        for (main, _, _), i in Q.RAISED.items():
            cells[2::5][cells[2::5] == 0x8000 | i] = main
        cells.tofile(path)
    Q.RAISED.clear()
    return lines, [(CLIMB, M.tag(wd[0]), '304', '-', '-', '-', '실버산길(silver_road.py): t%d(%d) c%d road_J_116' % (SHEET, TILES, COMP))]


# ---- J#123 ----
AREA, DOORS = (96, 0, 32, 32), ((111, 1), (126, 7))         # 위 출구, 오른쪽 출구
ENDS = ((0, 16), (8, 31))                                   # 모랫길이 나드는 칸(줄, 칸)
SEED = 23
SHORE, DEPTH = 7, 4                                         # 물가 길의 높이, 그림에서 물 바닥으로 치는 높이
# 물: 칸 → 물이 시작하는 줄(구4 의 물에 선 절벽 밑)
LAKE = dict(enumerate((14, 15, 16, 16, 19, 19, 21, 22, 22, 21, 21, 21, 22, 24, 25, 25, 24, 24, 24, 27)))
HILLOCK = np.s_[3 + 8:15 + 8, 11 + 8:23 + 8]                # 두 길 사이의 바위 언덕: 오른쪽 고원과 한 덩어리로 둔다
BANK = (*((y, 20) for y in range(25, 32)), *((y, 19) for y in range(29, 32)))        # 동쪽 기슭: 반 칸만 걸쳐 서는 칸과, 곧은 물가를 끊는 막힌 칸
STEP_UP = np.s_[14:17, 28:30]                               # 동쪽 단으로 오르는 중간 높이에 서는 칸: 아랫단으로 그려 윗단의 돌이 인물 앞에 오게 한다
SLOPE, FILLED = 10, ((16, 29), (18, 28))                    # 동쪽 단의 비탈에 걸친 높이, 비탈에 낀 한 칸짜리 낮은 자리: 윗단에 잇는다
# 나무 바닥(난간까지 다섯 칸): 신4 치브리가도(타일셋 308, 배치 421)의 나무다리가 너비까지 같다. 물에 닿는 다리발은 배치 304 의 말뚝이다
DECK_COLS, DECK_TOP, DECK_END = slice(16, 21), 20, 24
LEGS = (0x146, 0x156, 0x166)
# 물건: (이름, 밑줄의 왼쪽 칸, 밑줄). 구4 의 울타리와 그루터기 자리
POSTS = (('fence2', 8, 15), ('post', 7, 17), ('fence3', 18, 18), ('post', 17, 19), ('post', 24, 19), ('fence2', 22, 20))
THINGS, BOULDER = (('dead', 13, 14),), (11, 12)               # 바위 언덕의 왼쪽 끝을 막는 것
PLANKS = np.s_[10:15, 24:26]                                # 구4 에서 밟고 넘는 쓰러진 통나무: 한 단 높이의 나무 상자를 잇대어 놓는다


def fence(w):
    """폭 w 칸의 말뚝 울타리(배치 304). 폭 1 은 홀로 선 말뚝."""
    first = {1: (0x136,), 2: (0x136, 0x135)}.get(w) or (0x136, *[0x13a] * (w - 2), 0x135)
    return {(i, j - 3): k + 16 * j for i, k in enumerate(first) for j in range(4) if k != 0x13a or j}


SET = {'post': fence(1), 'fence2': fence(2), 'fence3': fence(3)}


def lake():
    out = np.zeros((32, 32), bool)
    for x, y in LAKE.items():
        out[y:, x] = True
    out[tuple(zip(*BANK))] = False
    return out


class Hill:
    """cathedral_scenes 와 같되 고원은 벽에 안 덮인 막힌 칸이 적게 남도록 다듬는다."""
    def __getattr__(self, name):
        return getattr(K, name)

    @staticmethod
    def ragged(whole, no, fixed, rng, tries=2500, near=0.3, tall=False):
        if tries != 2500:           # 고원 위의 층
            return K.ragged(whole, no, fixed, rng, tries, near, tall)
        screen = np.zeros(no.shape, bool)
        screen[8:-8, 8:-8] = True

        def cost(a):
            bare = no & ~(a | K.moved(a, -1) | K.moved(a, -2) | K.moved(a, -3))
            return V.straight(a) + 1.5 * (bare & screen).sum() + 6 * V.triples(bare)
        keep = np.zeros(no.shape, bool)
        keep[HILLOCK] = True
        whole = whole | keep & K.B.high_ground(no, 4)
        return V.carve(whole, whole, fixed | keep, cost, rng, 6000)


J.K = Hill()


def flood(pics, info, height, comp):
    """신4 물을 깔고, 물에 닿는 절벽 밑동과 앞면과 테두리는 물 위에 얹는다."""
    floor, main, top, depth = pics
    h, w = floor.shape
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    water = G.WATER[yy % 4, xx % 4]
    wet = ~info['wall'] & lake() & (info['step'] == 0)
    near = nd.binary_dilation(wet, np.ones((3, 3), bool)) & ~wet
    main[wet], top[wet], depth[wet] = water[wet], R.NONE, R.FLAT
    floor[wet] = (U.SAND + phase)[wet]
    whole = {J.RIM[k]: v for k, v in J.FILLED.items()}
    for y, x in np.argwhere(near):
        k = int(main[y, x])
        if k == 0x8000 | G.EDGE:            # 비스듬히 끊긴 절벽 위 테두리
            (layer, tile), = [(i, int(t)) for i, t in enumerate(comp[G.EDGE][:14]) if t > 1]
            if top[y, x] == R.NONE:
                main[y, x], top[y, x], depth[y, x] = water[y, x], tile, height[y, x] + layer
            continue
        k = (k & 0x7fff) + 0x0c if k >= J.C else k
        k = G.SUNK.get(k, whole.get(k, k))
        if k in G.SUNK.values() or k in whole.values():
            if top[y, x] == R.NONE or top[y, x] == k:
                main[y, x], top[y, x], depth[y, x], floor[y, x] = water[y, x], k, R.FLAT, (U.SAND + phase)[y, x]
            else:
                main[y, x], floor[y, x] = k, water[y, x]
    info['wet'], info['bank'] = wet, near


def pier(pics, info):
    """나무 바닥과 물에 선 다리발."""
    floor, main, top, depth = pics
    box = np.s_[DECK_TOP:DECK_END, DECK_COLS]
    main[box], top[box], depth[box] = [G.MOVED[k] for k in range(0x182, 0x187)], R.NONE, R.FLAT
    for x in (DECK_COLS.start, DECK_COLS.stop - 1):
        for y, k in zip(range(DECK_TOP - 1, DECK_END), (0x180, 0x190, 0x1a0, 0x1b0, 0x1c0)):
            top[y, x], depth[y, x] = G.MOVED[k], R.FLAT
    for x in (DECK_COLS.start, DECK_COLS.stop - 2):
        for y, k in enumerate(LEGS, DECK_END):
            top[y, x], depth[y, x] = k, R.FLAT


def boulder(pics):
    """그 나무 옆의 바위. 두 줄 모두 막힌 칸이라 칸 층에 두고, 나뭇가지는 그 위에 겹친다."""
    main, top = pics[1:3]
    x, y = BOULDER
    for (dx, dy), k in U.PILE.items():
        at = y + dy, x + dx
        main[at] = k
        if top[at] in STONES:
            top[at] = R.NONE


def tapered(pics):
    """턱 옆 그늘이 가운데 타일에서 시작하는 칸은 위 끝이 비스듬한 타일로 바꾼다."""
    main, top = pics[1:3]
    shade = np.isin(main, (0x38, 0x48, 0x58)) | np.isin(top, (0x38, 0x48, 0x58))
    first = shade & ~R.shift(shade, 0, 1)
    for a in (main, top):
        a[first & (a == 0x48)] = 0x38


def standing(pics, info, cells, x, y):
    """밑줄이 y 인 물건. 뒤에 선 인물만 가린다."""
    main, top, depth = pics[1:]
    for (dx, dy), k in cells.items():
        i, j = x + dx, y + dy
        if 0 <= i < 32 and 0 <= j < 32:
            if dy > 0:                          # 앞에 선 인물이 밟는 뿌리 끝
                main[j, i] = k if main[j, i] == 1 else main[j, i]
                continue
            if J.C | 0x34 <= main[j, i] < J.C | 0x58:       # 합성 칸의 벽면은 위 층에 깊이가 붙으면 앞에 선 인물 위로 올라온다: 같은 그림의 타일로
                main[j, i] = (main[j, i] & 0x7fff) + 0x0c
            top[j, i], depth[j, i] = k, info['lvl'][y, x] + 1 - dy


def pass_(M, O, N, out, wd, infos):
    """J#123 의 (maps.tsv 줄, report 줄)."""
    rec, cp = O.rec(wd[0]), O.rec(wd[3])
    walk = R.Walk(rec, cp)
    v, _, highest = J.seen_height(walk)
    layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
    (x0, y0, w, h, places), = CS.screens((AREA, DOORS), walk, rec, None)
    go, body, low = J.ground(places, x0, y0, h, w)
    box = np.s_[y0:y0 + h, x0:x0 + w]
    stand = np.zeros((h, w), int)               # 칸마다 딛고 서는 가장 높은 땅: 그 위로 솟은 덤불은 땅으로 치지 않는다
    for x, y, z in places:
        at = np.s_[y - y0, x - x0:x - x0 + 2]
        stand[at] = np.maximum(stand[at], z - 1)
    high = np.where(go, np.minimum(highest[box], stand), highest[box])
    high[go & (high == SLOPE)] = SLOPE + 1
    for y, x in FILLED:
        high[y, x] = SLOPE + 1
    high[STEP_UP] = SLOPE - 1
    around = np.s_[PLANKS[0], PLANKS[1].start - 1:PLANKS[1].stop + 1]        # 상자 밑과 둘레는 한 높이의 땅
    high[around] = np.minimum(high[around], SHORE - 1)
    # 물에 선 앞면: 물이 시작하는 줄 바로 위부터 한 줄에 한 단씩 오른다
    water, own, cliff = lake(), np.zeros((h, w), bool), np.zeros((h, w), bool)
    for x, y1 in LAKE.items():
        for y in range(y1 - 1, y1 - 1 - SHORE + DEPTH, -1):
            if go[y, x]:
                break
            if x > 3:
                high[y, x], cliff[y, x] = DEPTH + y1 - y, True
    high[water], high[LAKE[4] - 4, 4] = DEPTH, SHORE
    for y, x in BANK:
        high[y, x], cliff[y, x] = high[y, 21], True
    high[DECK_TOP:DECK_END, DECK_COLS] = SHORE - np.arange(DECK_END - DECK_TOP)[:, None]
    for name, x, y in POSTS:                    # 울타리와 그루터기가 막는 칸은 땅으로 그려 두고 그 위에 세운다
        own[y, x:x + max(dx for dx, _ in SET[name]) + 1] = True
    for y, x in np.argwhere(own):
        near = [high[y + dy, x + dx] for dx, dy in ((0, 1), (0, -1), (-1, 0), (1, 0)) if go[y + dy, x + dx]]
        high[y, x] = near[0] if near else high[y, x]
    cells = J.blank(walk)
    pics, info = J.paint(go | water | own | cliff, body, low, high, v[box], '', ENDS, np.random.default_rng([123, SEED]), things=THINGS, low_road=9)
    info['plain'] = nd.binary_dilation(water, np.ones((5, 5), bool))        # 물가 돌 바로 옆에는 풀을 두지 않는다: 네모나게 끊긴다
    Q.meadow(pics, info, np.zeros((h, w), bool), np.random.default_rng([304, SEED]))
    bare = ~info['wall'] & ((pics[0] & ~0x33) != U.TURF)       # 턱 옆의 그늘은 풀 위에만 남긴다: 맨흙에 지면 네모로 보인다
    for layer, none in ((pics[1], 1), (pics[2], R.NONE)):
        layer[bare & np.isin(layer, DUSK)] = none
    flood(pics, info, walk.v[box] & 63, N.comp(COMP))
    pier(pics, info)
    tapered(pics)
    boulder(pics)
    top, depth = pics[2:]                       # 뒤에 선 인물만 가리고, 위에 올라선 인물은 가리지 않는다
    top[PLANKS] = [[CRATE[i, -1] for i in (0, 1)]] * 4 + [[CRATE[i, 0] for i in (0, 1)]]
    depth[PLANKS] = SHORE
    for name, x, y in POSTS:
        standing(pics, info, SET[name], x, y)
    info['go'] = go
    for a, b in zip(cells[1:], pics):
        a[box] = b
    infos[PASS, None] = dict(info, cells=[a[box].copy() for a in cells], at=(x0, y0))
    deco = 'road_J_123'
    np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (PASS, SHEET, COMP, deco), 'made\t' + PASS]
    for y, x in zip(*np.nonzero(body)):
        k = int(walk.v[y0 + y, x0 + x])
        if k >= J.C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (PASS, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0]]
    lines += cave_ponds.water(M, N, SimpleNamespace(tiles=G.WET[0], comp=G.WET[1]), out, PASS, G.WET[2])
    return lines, [(PASS, M.tag(wd[0]), '304', '-', '-', '-', '실버산길(silver_road.py): t%d(%d) c%d %s' % (SHEET, TILES, COMP, deco))]


def fallen(solid, v, x, y, z):
    """(x, y, z) 에 선 인물의 한 칸 아래로 그림자가 떨어지는 땅의 높이(field.lua 의 ground)."""
    for k in range(1, z + 1):
        if y + k >= R.H:
            break
        if solid(x, y + k, z - k):
            return z - k + 1
        if v[y + k, x] < 0x4000 and not v[y + k, x] & 63:
            return 1
    return z


def shaded(M, O, N, out, recs, lines):
    """인물이 턱 가에 서면 그림자 반쪽이 앞의 낮은 땅에 떨어진다. 구4 가 앞 땅으로 덮는 칸은 땅 그림을 그림자의 높이로 올려 덮는다."""
    tiles, comp = Tiles(N).tiles(SHEET), N.comp(COMP)
    decos = {(w[1], (int(w[2]), int(w[3])) if w[0] == 'room' else None): w[4] for w in (l.split('\t') for l in lines) if w[0] in ('scene', 'room')}
    for scene, wd in recs:
        rec, cp = O.rec(wd[0]), O.rec(wd[3])
        walk = R.Walk(rec, cp)
        v = walk.v.astype(int)
        rows = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
        mask, old = rows[:, 14].astype(int) | rows[:, 15].astype(int) << 8, M.old_tiles_rgba(O.rec(wd[2]))

        def solid(x, y, h):
            c, d = v[y, x], h - (v[y, x] & 63)
            return d <= 0 or c >= J.C and d < 14 and bool(mask[(c >> 6) & 511] >> d & 1)

        if scene == PASS:
            views = [(decos[scene, None], *CS.screens((AREA, DOORS), walk, rec, None)[0])]
        else:
            reach = R.room_reach(walk, rec, O.rec(wd[1]))
            views = [(decos.get((scene, r), decos[scene, None]), q % 4 * 32, q // 4 * 16, 32, 16, reach[q]) for r, q in SCREEN.items()]
        for name, x0, y0, w, h, places in views:
            path = os.path.join(out, 'deco', name + '.bin')
            cells = np.fromfile(path, '<u2').reshape(R.H, R.W, 5)
            lowest, falls = {}, {}
            for x, y, z in places:
                for c in (x, x + 1):
                    for k in range(4):
                        lowest[c, y - k] = min(lowest.get((c, y - k), 99), z + k)
                    if c < x0 + w:
                        g = fallen(solid, v, c, y, z)
                        if 2 <= g < z and y + z - g < y0 + h:
                            falls[c, y + z - g] = max(g, falls.get((c, y + z - g), 0))
            for (x, y), g in falls.items():
                c = v[y, x]
                front = np.zeros((16, 16), bool)
                for j, i in enumerate(rows[(c >> 6) & 511][:14] if c >= J.C else (c >> 6 & 511,)):
                    if (i or c < J.C) and (c & 63) + j >= g:
                        front |= old[i][..., 3] == 255
                _, floor, main, top, deep = cells[y, x].tolist()
                if front.sum() < 128 or deep != R.FLAT or lowest.get((x, y), 99) <= g:
                    continue
                ids = tuple(int(i) for i in (floor, *([i for i in comp[main & 0x7fff][:14] if i] if main & J.C else [main]), top) if i not in (0, 1, R.NONE))
                if len(ids) > 1 and ids not in GROUND:
                    GROUND[ids] = next(P.FREE)
                cells[y, x, 3:] = GROUND[ids] if len(ids) > 1 else ids[0], g
            cells.tofile(path)


def build(M, O, N, out, recs, infos=None):
    infos = {} if infos is None else infos
    N = Sheet(N)
    lines, report = [], []
    for name, wd in recs:
        got = (climb if name == CLIMB else pass_)(M, O, N, out, wd, infos)
        lines += got[0]
        report += got[1]
    shaded(M, O, N, out, recs, lines)
    ship_scenes.write_new4_set(M, Tiles(N), out, SHEET, COMP)
    return lines, report
