"""키트산길(J#171·J#187)을 신4 키트 샛길(RD20000, 배치 310·416, 타일셋 472·합성표 156) 그림으로 만든다.

J#171 산길: 구4 맵이 프레오프산길·아이톤산길과 같아 땅 모양, 턱, 풀밭, 가림의 규칙(preop_road.py 와 그것이 부르는 gardenhill_road.py)을 따로 읽어 들여 이 배치의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 짙은 풀밭. 절벽과 턱의 밑동을 따라 밝은 풀, 가운데로 군데군데 끊기는 흙길, 덤불과 잔돌
  - 막힌 칸: 모랫빛 고원과 층진 갈색 절벽. 배치 310·416 에는 바위와 푸른 나무가 없어 마른 나무로 막는다
  - 구4 의 낭떠러지 자리도 고원으로 막는다(이 배치에는 골짜기가 없다)
J#187 못가의 고갯길: 배치 310·416 에는 물이 없어 신4 치브리가도(배치 421, 타일셋 308)의 물을 옮겨 온다. 못에 들어선 인물은 발이 잠긴다.
걷는 판정·높이는 구4 그대로다. 발크드 서쪽 길(baldk_west.py)도 타일셋 472 를 쓰므로, 턱과 그늘과 물을 넣은 것은 번호를 따로 매긴 시트(SHEET)에 담는다.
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

CLIMB, PASS = SCENES = ('J#171', 'J#187')
TILES, COMP, SHEET = 472, 156, 914


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('kite_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P = own('preop_road')
Q, G, U, V, J, K, B = P.Q, P.G, P.U, P.V, P.J, P.K, P.B

# ---- 타일 번호 ----
TREE = jijiki_road.DEAD                             # 배치 310·416 에 선 마른 나무와 칸마다 같다
ROCK, STONES = CS.block(0x1d8, 2, 2, 0, 1), (0x1f8, 0x1f9)         # 발크드 서쪽 길과 같은 바위
for m in (P, Q, G, U, V, J):
    m.TILES = SHEET
P.CLIMB = G.CLIMB = V.CLIMB = Q.SCENE = U.SCENE = CLIMB
P.GREEN = P.DEAD = G.GREEN = G.DEAD = J.GREEN = J.DEAD = Q.TREE = Q.FLIP = TREE
P.ROCK, P.STONES = U.ROCK, U.STONES = Q.ROCK, Q.STONES = ROCK, STONES
U.ROCK2, U.PILE = ROCK, {(dx, dy - 1): k for (dx, dy), k in ROCK.items()}
U.TREES = dict(tree=TREE, mirror=TREE, brown=TREE, dead=TREE, boulder=U.PILE)
J.ROCK, J.STONE = CS.block(0x1d8, 2, 2), STONES[0]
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


class Tiles(P.Tiles):
    """preop_road 와 같되 벽 밑에서 시작하는 옆 테두리의 맨 윗돌은 위 귀를 둥글린다."""
    def tiles(self, s):
        t = super().tiles(s)
        if s == SHEET:
            t = t.copy()
            for i, k in P.CROWN.items():
                first = int(np.nonzero(t[k][..., 3].any(1))[0][0])
                for row, (outer, inner) in enumerate(((3, 5), (1, 2), (0, 1))):     # 바깥쪽(돌), 안쪽(흙)에서 지울 폭
                    x = np.nonzero(t[k][first + row, :, 3])[0]
                    a, b = (outer, inner) if i == J.RIM[0x20] else (inner, outer)
                    t[k][first + row, x[:a]] = t[k][first + row, x[len(x) - b:]] = 0
        return t

# ---- J#171 ----
# 방이 쓰는 화면
SCREEN = {(10, 11): 4, (10, 12): 6, (8, 13): 11, (9, 13): 2, (10, 13): 8, (5, 14): 0, (6, 14): 10, (8, 14): 7, (6, 15): 9, (7, 15): 3, (8, 15): 8}
P.SCREEN = Q.SCREEN = SCREEN


def rooms(q):
    return [r for r, s in SCREEN.items() if s == q]


# 길 한가운데로 나온 막힌 자리에 세울 것, 모랫길이 거쳐 가는 칸(great_valley.py 와 같은 꼴)
V.THINGS = {(5, 14): ((14, 6, 'dead'), (28, 14, 'dead'), (26, 4, 'tree')),
            (6, 14): ((25, 14, 'tree'), (11, 14, 'dead')),
            (6, 15): ((26, 14, 'tree'), (7, 3, 'dead')),
            (8, 13): ((26, 5, 'tree'), (2, 11, 'tree'), (28, 13, 'dead')),
            (8, 14): ((16, 7, 'dead'), (12, 10, 'dead'), (8, 13, 'dead'), (27, 14, 'tree')),
            (8, 15): ((4, 14, 'dead'), (21, 11, 'tree')),
            (9, 13): ((20, 12, 'tree'), (28, 14, 'tree'), (24, 4, 'tree'), (2, 14, 'tree')),
            (10, 11): ((21, 14, 'dead'), (23, 5, 'tree'), (10, 13, 'tree'), (6, 9, 'tree')),
            (10, 12): ((26, 13, 'tree'), (9, 13, 'tree')),
            (10, 13): ((10, 6, 'tree'), (17, 12, 'tree'), (26, 12, 'tree'))}
V.TONGUE, V.TURNS = {}, {}
V.VIA = {(6, 14): ((17, 9),),
         (6, 15): ((8, 11),),
         (8, 13): ((15, 8),),
         (8, 14): ((18, 9),),
         (8, 15): ((16, 7),),
         (9, 13): ((12, 10),),
         (10, 11): ((17, 9),),
         (10, 12): ((11, 8),),
         (10, 13): ((18, 8),)}
V.SEEDS = {(5, 14): 12, (6, 14): 45, (6, 15): 3, (7, 15): 0, (8, 13): 7, (8, 14): 31, (8, 15): 28, (9, 13): 14, (10, 11): 8, (10, 12): 23, (10, 13): 21}        # 절벽 굴곡과 물건 자리를 뽑는 씨앗
G.WITHERED, G.CUTS, G.SPARED, G.BOULDERS = (), {}, {}, {}
Q.SPARED, Q.SHRUBS, Q.BRINK_ROCKS = {}, {}, {}
P.SPARED = {(8, 13): ((31, 12),)}                          # 옆방의 돌과 이어 세 개가 줄짓는 잔돌
P.FULL = {}
# 배치 310·416 의 분위기: 절벽 밑마다 밝은 풀, 덤불 서넛, 잔돌 조금. 바위는 없다
V.MOODS = (dict(grass=1.4, turf=0.8, trees=2, up=1, rocks=0, gravel=0, bushes=3, pebbles=0.02),
           dict(grass=1.0, turf=1.2, trees=2, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.03),
           dict(grass=1.8, turf=0.6, trees=1, up=1, rocks=0, gravel=0, bushes=3, pebbles=0.02))
Q.MOODS = {(5, 14): dict(grass=1.0, turf=1.2, trees=3, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.03),
           (6, 14): dict(grass=1.0, turf=1.2, trees=3, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.03),
           (6, 15): dict(grass=1.4, turf=0.8, trees=3, up=2, rocks=0, gravel=0, bushes=3, pebbles=0.02),
           (7, 15): dict(grass=1.4, turf=0.8, trees=1, up=1, rocks=0, gravel=0, bushes=3, pebbles=0.02),
           (8, 13): dict(grass=1.8, turf=0.6, trees=4, up=0, rocks=0, gravel=0, bushes=3, pebbles=0.02),
           (8, 14): dict(grass=1.0, turf=1.2, trees=5, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.03),
           (8, 15): dict(grass=1.4, turf=0.8, trees=3, up=1, rocks=0, gravel=0, bushes=3, pebbles=0.02),
           (9, 13): dict(grass=1.4, turf=0.8, trees=5, up=1, rocks=0, gravel=0, bushes=3, pebbles=0.02),
           (10, 11): dict(grass=1.4, turf=0.8, trees=4, up=0, rocks=0, gravel=0, bushes=3, pebbles=0.02),
           (10, 12): dict(grass=1.4, turf=0.8, trees=3, up=0, rocks=0, gravel=0, bushes=3, pebbles=0.02),
           (10, 13): dict(grass=1.8, turf=0.6, trees=4, up=2, rocks=0, gravel=0, bushes=3, pebbles=0.02)}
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


EXITS = {(5, 14): 'L', (10, 11): 'U'}
V.shape = sided(V.shape)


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


V.picture = halves(V.picture)


def climb(M, O, N, out, wd, infos):
    lines, _ = V.climb(M, O, N, out, wd, infos)
    Q.stand_behind(O, N, out, wd, lines, infos)
    # 합성표 156 의 빈 줄은 다른 길이 쓴다. 나뭇가지가 덮은 칸의 앞 땅은 합성으로 올리지 않고 가지만으로 가린다
    names = {'road_J_171'} | {l.split('\t')[4] for l in lines if l.startswith('room\t')}
    for name in names if Q.RAISED else ():
        path = os.path.join(out, 'deco', name + '.bin')
        cells = np.fromfile(path, '<u2')
        for (main, _, _), i in Q.RAISED.items():
            cells[2::5][cells[2::5] == 0x8000 | i] = main
        cells.tofile(path)
    Q.RAISED.clear()
    return lines, [(CLIMB, M.tag(wd[0]), '310·416', '-', '-', '-', '키트산길(kite_road.py): t%d(%d) c%d road_J_171' % (SHEET, TILES, COMP))]


# ---- J#187 ----
AREA, DOORS = (0, 32, 32, 32), ((15, 62), (29, 39))         # 아래 출구, 오른쪽 출구
ENDS = ((31, 15), (7, 31))                                  # 흙길이 나드는 칸(줄, 칸)
THINGS = (('dead', 16, 17),)
SEED = 100
# 못: 칸 → (물이 시작하는 줄, 끝나는 줄). 물가는 구4 의 선이고, 위쪽은 절벽이 두 칸씩 내려왔다 물러난다
POND = dict(zip(range(17), ((7, 14), (7, 14), (6, 14), (6, 15), (8, 14), (8, 14), (9, 15), (9, 15), (10, 13), (10, 12), (10, 11), (9, 11), (9, 10), (7, 10), (7, 10), (7, 9), (8, 8))))
# 가운데의 바위 언덕: 칸 → (윗면의 첫 줄, 벽 밑동의 줄). 오른쪽 고원까지 한 덩어리로 잇고, 윗면은 뒤로 지나는 칸을 구4 처럼 가린다
RIDGE = {13: (17, 23), 14: (17, 24), 15: (17, 24), 16: (20, 25), 17: (21, 26), 18: (22, 26), 19: (22, 26), 20: (22, 27), 21: (22, 28)}
CREST = 9                                                   # 그 윗면의 높이
DRY = (0, 48, 7, 51)                                        # 못과 높이가 같은 물가 풀밭(맵 칸 x0, y0, x1, y1): 발이 잠기지 않는다
DEPTH = 4                                                   # 그림에서 물 바닥으로 치는 높이: 물가 풀밭보다 한 단 낮다
G.SINK = 6 * 16
WET_ROCKS = ((4, 12), (2, 13))                                              # 물에 솟은 바위(밑줄 왼쪽 칸): 갈 수 없는 물을 막는다
WET_STONES = ((13, 8), (4, 9), (9, 10))                     # 물에 솟은 작은 돌(칸)


def pond():
    out = np.zeros((32, 32), bool)
    for x, (a, b) in POND.items():
        out[a:b + 1, x] = True
    return out


def ridge(shape):
    """RIDGE 의 윗면(가장자리 여덟 칸을 더한 판)."""
    out = np.zeros(shape, bool)
    for x, (y0, y1) in RIDGE.items():
        out[y0 + 8:y1 - 2 + 8, x + 8] = True
    return out


def screened(pics):
    """뒤로 지나는 인물을 바위 언덕이 가리게, 걷는 칸에 걸친 윗면과 앞면을 그 높이로 위 층에 올린다. 앞에 선 인물은 가리지 않는다."""
    floor, main, top, depth = pics
    for x, (y0, y1) in RIDGE.items():
        for y in range(y0, y1 + 1):
            k = int(main[y, x])
            if top[y, x] == R.NONE and k >= J.C:
                k = (k & 0x7fff) + 0x0c
                top[y, x], main[y, x] = int(floor[y, x]) if k == 0x21 else k, 1
                depth[y, x] = CREST - max(y - (y1 - 3), 0)


class Hill:
    """cathedral_scenes 와 같되 못은 한 단 낮은 땅으로 치고, 고원은 벽에 안 덮인 막힌 칸이 적게 남도록 다듬는다."""
    def __getattr__(self, name):
        return getattr(K, name)

    @staticmethod
    def levels(go, v):
        v = v.copy()
        v[8:-8, 8:-8][pond() & go[8:-8, 8:-8]] = DEPTH
        return K.levels(go, v)

    @staticmethod
    def ragged(whole, no, fixed, rng, tries=2500, near=0.3, tall=False):
        if tries != 2500:           # 고원 위의 층
            return K.ragged(whole, no, fixed, rng, tries, near, tall)
        screen = np.zeros(no.shape, bool)
        screen[8:-8, 8:-8] = True

        def cost(a):
            bare = no & ~(a | K.moved(a, -1) | K.moved(a, -2) | K.moved(a, -3))
            return V.straight(a) + 1.5 * (bare & screen).sum() + 6 * V.triples(bare)
        crest = ridge(no.shape)
        near = nd.binary_dilation(crest, np.ones((5, 5), bool))
        right = np.arange(no.shape[1])[None] >= 21 + 8
        return V.carve(whole & ~near | crest | whole & near & right, whole | crest, fixed | near, cost, rng, 6000)


J.K = Hill()


def flood(pics, info, height, comp):
    """못에 신4 물을 깐다. 절벽 밑동과 물가의 돌은 물 위에 얹는다."""
    floor, main, top, depth = pics
    h, w = floor.shape
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    water = G.WATER[yy % 4, xx % 4]
    wet = ~info['wall'] & (info['step'] == 0) & (info['lvl'] == DEPTH) & (info['kind'] == 0)
    bare = ~info['wall'] & ~info['go'] & (yy < 12) & (xx < 17)          # 절벽이 덮지 못한 물가의 막힌 칸도 물
    bare = nd.binary_propagation(wet, mask=wet | bare) & ~wet
    top[bare & np.isin(top, (*U.STONES, *U.ROCK.values()))], main[bare] = R.NONE, 1
    wet |= bare
    near = nd.binary_dilation(wet, np.ones((3, 3), bool))
    rim = ~info['wall'] & (info['step'] > 0) & near & np.isin(main, list(J.FILLED) and [J.RIM[k] for k in J.FILLED])
    foot = info['wall'] & (R.shift(wet, 0, -1) | R.shift(wet, 0, 1) | R.shift(wet, 1, 0) | R.shift(wet, -1, 0) | R.shift(wet, 1, -1) | R.shift(wet, -1, -1))
    keep = wet & np.isin(main, (0x38, 0x48, 0x58, *U.STONES)) & (top == R.NONE)
    top[keep] = main[keep]
    floor[wet | rim] = (U.SAND + phase)[wet | rim]
    main[wet] = water[wet]
    floor[rim | foot] = water[rim | foot]
    for i, k in G.SUNK.items():
        main[foot & (main == 0x8000 + i - 0x0c)] = k
    reeds = wet & np.isin(top, list(U.B.BUSH.values()))
    top[reeds], depth[reeds] = R.NONE, R.FLAT
    for k, whole in J.FILLED.items():
        on = rim & (main == J.RIM[k]) & ((top == R.NONE) | (top == whole))
        top[on], main[on] = whole, water[on]    # 엔진은 본 그림이 물인 칸에만 흐르는 물을 비춘다
    for y, x in zip(*np.nonzero(foot & (top == R.NONE))):
        k = int(main[y, x])
        if k in G.SUNK.values():
            main[y, x], top[y, x] = water[y, x], k
        elif k == 0x8000 | G.EDGE:
            (layer, tile), = [(i, int(t)) for i, t in enumerate(comp[G.EDGE][:14]) if t > 1]
            main[y, x], top[y, x], depth[y, x] = water[y, x], tile, height[y, x] + layer
    for x, y in WET_ROCKS:
        for (dx, dy), k in U.PILE.items():
            top[y + dy, x + dx], depth[y + dy, x + dx] = k, DEPTH + 2 - dy
    for n, (x, y) in enumerate(WET_STONES):
        top[y, x], depth[y, x] = STONES[n % 2], R.FLAT
    info['wet'], info['bank'] = wet, rim


def pass_(M, O, N, out, wd, infos):
    """J#187 의 (maps.tsv 줄, report 줄)."""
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
    lake = pond()
    high[lake] = DEPTH
    cells = J.blank(walk)
    pics, info = J.paint(go | lake, body, low, high, v[box], '', ENDS, np.random.default_rng([187, SEED]), things=THINGS, low_road=9)
    info['plain'] = nd.binary_dilation(lake, np.ones((5, 5), bool))         # 물가 돌 바로 옆에는 밝은 풀을 두지 않는다: 네모나게 끊긴다
    Q.meadow(pics, info, np.zeros((h, w), bool), np.random.default_rng([310, SEED]))
    screened(pics)
    flood(pics, info, walk.v[box] & 63, N.comp(COMP))
    info['go'] = go
    for a, b in zip(cells[1:], pics):
        a[box] = b
    infos[PASS, None] = dict(info, cells=[a[box].copy() for a in cells], at=(x0, y0))
    deco = 'road_J_187'
    np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (PASS, SHEET, COMP, deco), 'made\t' + PASS]
    for y, x in zip(*np.nonzero(body)):
        k = int(walk.v[y0 + y, x0 + x])
        if k >= J.C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (PASS, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0]]
    flow = cave_ponds.water(M, N, SimpleNamespace(tiles=G.WET[0], comp=G.WET[1]), out, PASS, G.WET[2])
    lines += flow + [line.replace('\t0\t', '\t%d\t' % G.SINK_SLOT, 1) for line in flow]
    lines.append('sink\t%s\t%d\t%d\t%d\t%d\t%d\t%d' % (PASS, G.SINK_SLOT, G.SINK, *DRY))
    return lines, [(PASS, M.tag(wd[0]), '310·416', '-', '-', '-', '키트산길(kite_road.py): t%d(%d) c%d %s' % (SHEET, TILES, COMP, deco))]


def build(M, O, N, out, recs, infos=None):
    infos = {} if infos is None else infos
    N = Sheet(N)
    lines, report = [], []
    for name, wd in recs:
        got = (climb if name == CLIMB else pass_)(M, O, N, out, wd, infos)
        lines += got[0]
        report += got[1]
    ship_scenes.write_new4_set(M, Tiles(N), out, SHEET, COMP)
    return lines, report
