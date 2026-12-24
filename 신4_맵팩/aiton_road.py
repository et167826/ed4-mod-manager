"""아이톤산길(J#170·J#186)을 신4 아이톤산길(RD35000, 배치 314, 타일셋 465·합성표 156) 그림으로 만든다.

J#170 산길: 구4 맵이 프레오프산길과 같아 땅 모양, 턱, 풀밭, 가림의 규칙(preop_road.py 와 그것이 부르는 gardenhill_road.py)을 따로 읽어 들여 이 배치의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 어두운 흙. 절벽과 턱의 밑동을 따라 누런 풀, 가운데로 군데군데 끊기는 모랫길
  - 막힌 칸: 황토 고원과 층진 붉은 절벽. 배치 314 에는 바위와 푸른 나무가 없어 마른 나무로 막는다
  - 구4 의 낭떠러지 자리도 고원으로 막는다(이 배치에는 골짜기가 없다)
J#186 여러 높이의 턱을 오르내리는 고갯길: 지지키산길 J#58 과 같은 비탈 규칙(jijiki_road.py)으로 그린다.
걷는 판정·높이는 구4 그대로다. 동굴 앞 J#185(aiton_scenes.py)도 타일셋 465 를 쓰므로, 턱과 그늘을 넣은 것은 번호를 따로 매긴 시트(SHEET)에 담는다.
"""
import importlib.util
import os

import numpy as np
from scipy import ndimage as nd

import cave_scenes as CS
import jijiki_road
import road_scenes as R
import ship_scenes

CLIMB, PASS = SCENES = ('J#170', 'J#186')
TILES, COMP, SHEET = 465, 156, 911


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('aiton_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P = own('preop_road')
Q, G, U, V, J, K, B = P.Q, P.G, P.U, P.V, P.J, P.K, P.B

# ---- 타일 번호 ----
TREE = jijiki_road.DEAD                             # 배치 314 에 선 마른 나무 열 그루와 칸마다 같다
ROCK, STONES = CS.block(0xdb, 2, 2, 0, 1), (0xfb, 0xfc)         # 동굴 앞 J#185 와 같은 바위
for m in (P, Q, G, U, V, J):
    m.TILES = SHEET
P.CLIMB = G.CLIMB = V.CLIMB = Q.SCENE = U.SCENE = CLIMB
P.GREEN = P.DEAD = G.GREEN = G.DEAD = J.GREEN = J.DEAD = Q.TREE = Q.FLIP = TREE
P.ROCK, P.STONES = U.ROCK, U.STONES = Q.ROCK, Q.STONES = ROCK, STONES
U.ROCK2, U.PILE = ROCK, {(dx, dy - 1): k for (dx, dy), k in ROCK.items()}
U.TREES = dict(tree=TREE, mirror=TREE, brown=TREE, dead=TREE, boulder=U.PILE)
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

# ---- J#170 ----
# 방이 쓰는 화면
SCREEN = {(8, 5): 4, (6, 6): 11, (7, 6): 3, (8, 6): 8, (4, 7): 19, (5, 7): 13, (6, 7): 8, (5, 8): 6, (4, 9): 11, (5, 9): 12, (6, 9): 16, (4, 10): 5}
P.SCREEN = Q.SCREEN = SCREEN


def rooms(q):
    return [r for r, s in SCREEN.items() if s == q]


# 길 한가운데로 나온 막힌 자리에 세울 것, 모랫길이 거쳐 가는 칸(great_valley.py 와 같은 꼴)
V.THINGS = {(4, 7): ((21, 14, 'tree'), (2, 7, 'tree')),
            (4, 9): ((2, 11, 'dead'), (25, 5, 'tree')),
            (4, 10): ((3, 14, 'tree'),),
            (5, 7): ((7, 14, 'tree'),),
            (5, 8): ((26, 13, 'tree'), (9, 11, 'tree')),
            (5, 9): ((13, 11, 'dead'), (28, 14, 'tree')),
            (6, 6): ((26, 5, 'tree'), (5, 14, 'dead')),
            (6, 7): ((4, 14, 'dead'), (19, 12, 'dead'), (5, 6, 'dead')),
            (6, 9): ((18, 14, 'tree'),),
            (7, 6): ((11, 4, 'tree'),),
            (8, 5): ((23, 5, 'dead'), (10, 13, 'tree')),
            (8, 6): ((21, 11, 'tree'), (4, 14, 'tree'), (2, 7, 'tree'))}
V.TONGUE, V.TURNS = {}, {}
V.VIA = {(4, 9): ((13, 10),),
         (4, 10): ((10, 5), (6, 9), (9, 13)),
         (5, 7): ((12, 12),),
         (5, 8): ((15, 9),),
         (5, 9): ((14, 9),),
         (6, 6): ((11, 8),),
         (6, 7): ((15, 8),),
         (8, 5): ((20, 10),),
         (8, 6): ((11, 9),)}
V.SEEDS = {(4, 7): 29, (4, 9): 2, (4, 10): 1, (5, 7): 8, (5, 8): 11, (5, 9): 9, (6, 6): 0, (6, 7): 6, (6, 9): 31, (7, 6): 31, (8, 5): 7, (8, 6): 0}        # 절벽 굴곡과 물건 자리를 뽑는 씨앗
G.WITHERED, G.CUTS, G.SPARED, G.BOULDERS = (), {}, {}, {}
Q.SPARED, Q.SHRUBS, Q.BRINK_ROCKS = {}, {}, {}
P.SPARED = {}
P.FULL = {}
# 배치 314 의 분위기: 절벽 밑마다 풀, 덤불 한둘, 잔돌 조금. 바위는 없다
V.MOODS = (dict(grass=1.4, turf=0.8, trees=2, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           dict(grass=1.0, turf=1.2, trees=2, up=0, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           dict(grass=1.8, turf=0.6, trees=1, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02))
Q.MOODS = {(4, 7): dict(grass=1.8, turf=0.6, trees=2, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (4, 9): dict(grass=1.0, turf=1.2, trees=3, up=2, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (4, 10): dict(grass=1.4, turf=0.8, trees=2, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (5, 7): dict(grass=1.8, turf=0.6, trees=2, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (5, 8): dict(grass=1.8, turf=0.6, trees=2, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (5, 9): dict(grass=1.4, turf=0.8, trees=2, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (6, 6): dict(grass=1.0, turf=1.2, trees=3, up=1, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (6, 7): dict(grass=1.0, turf=1.2, trees=3, up=0, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (6, 9): dict(grass=1.0, turf=1.2, trees=1, up=2, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (7, 6): dict(grass=1.4, turf=0.8, trees=2, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (8, 5): dict(grass=1.4, turf=0.8, trees=3, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (8, 6): dict(grass=1.4, turf=0.8, trees=3, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02)}
# 구4 의 턱 선을 따라 놓는 칸과 테두리를 잇는 칸(gardenhill_road.py 와 같은 꼴)
Q.TUFTS = {}
Q.TRACED = {r: Q.TRACED[9, 11] for r in rooms(6)}
Q.JOINS = {r: ((14, 9), (22, 11)) for r in rooms(6)}
Q.ROOTS = {}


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


EXITS = {(8, 5): 'U', (4, 10): 'D'}
V.shape = sided(V.shape)


def climb(M, O, N, out, wd, infos):
    lines, _ = V.climb(M, O, N, out, wd, infos)
    Q.stand_behind(O, N, out, wd, lines, infos)
    # 합성표 156 의 빈 줄은 다른 길이 쓴다. 나뭇가지가 덮은 칸의 앞 땅은 합성으로 올리지 않고 가지만으로 가린다
    names = {'road_J_170'} | {l.split('\t')[4] for l in lines if l.startswith('room\t')}
    for name in names if Q.RAISED else ():
        path = os.path.join(out, 'deco', name + '.bin')
        cells = np.fromfile(path, '<u2')
        for (main, _, _), i in Q.RAISED.items():
            cells[2::5][cells[2::5] == 0x8000 | i] = main
        cells.tofile(path)
    Q.RAISED.clear()
    return lines, [(CLIMB, M.tag(wd[0]), '314', '-', '-', '-', '아이톤산길(aiton_road.py): t%d(%d) c%d road_J_170' % (SHEET, TILES, COMP))]


# ---- J#186 ----
AREA, DOORS = (32, 0, 32, 32), ((32, 22), (47, 1))          # 왼쪽 출구, 위 출구
ENDS = ((22, 0), (0, 16))                                   # 모랫길이 나드는 칸(줄, 칸)
THINGS = (('dead', 16, 10), ('dead', 21, 27))
SEED = 1
# 가운데를 가로지르는 높은 바위 턱: 칸(왼쪽부터) → (윗면의 첫 줄, 벽 밑동의 줄). 밑동은 막힌 칸의 맨 아랫줄이고, 윗면은 뒤로 지나는 칸을 구4 처럼 가린다
RIDGE = {8: (11, 15), 9: (11, 16), 10: (11, 16), 11: (10, 17), 12: (10, 17), 13: (10, 18), 14: (10, 17), 15: (11, 17), 16: (11, 16), 17: (11, 15), 18: (11, 15), 19: (10, 15), 20: (10, 15),
         21: (11, 16), 22: (11, 16), 23: (11, 16), 24: (11, 17), 25: (11, 17), 26: (12, 17), 27: (12, 18), 28: (12, 18), 29: (12, 18)}
# 막힌 칸이지만 옆의 걷는 땅과 이어진 높이로 그리는 칸: (줄, 칸들) → 높이. 올라설 수 있는 구4 의 쓰러진 통나무와 왼쪽의 턱이 고원 테두리까지 닿게 한다
JOINED = {(24, (13, 14, 15)): 8, (25, (14, 15, 16)): 8, (26, (15, 16, 17, 18)): 8, (22, (5, 6)): 7}
NOOK = ((25, 15),)                                          # 통나무 자리와 고원이 만나는 구석: 고원을 비워 큰 바위가 앉게 한다
CREST = 9                                                   # 그 윗면의 높이


def ridge(shape):
    """RIDGE 의 윗면(가장자리 여덟 칸을 더한 판)."""
    out = np.zeros(shape, bool)
    for x, (y0, y1) in RIDGE.items():
        out[y0 + 8:y1 - 2 + 8, x + 8] = True
    return out


def right(shape):
    """바위 턱이 오른쪽 고원과 한 덩어리로 이어지는 열."""
    return np.arange(shape[1])[None] >= 28 + 8


def screened(pics, info):
    """뒤로 지나는 인물을 바위 턱이 가리게, 걷는 칸에 걸친 윗면과 앞면을 그 높이로 위 층에 올린다. 앞에 선 인물은 가리지 않는다."""
    floor, main, top, depth = pics
    for x, (y0, y1) in RIDGE.items():
        for y in range(y0, y1 + 1):
            k = int(main[y, x])
            if top[y, x] == R.NONE and k >= J.C:
                k = (k & 0x7fff) + 0x0c
                top[y, x], main[y, x] = int(floor[y, x]) if k == 0x21 else k, 1
                depth[y, x] = CREST - max(y - (y1 - 3), 0)


class Hill:
    """cathedral_scenes 와 같되 고원은 벽에 안 덮인 막힌 칸이 적게 남도록 다듬는다."""
    def __getattr__(self, name):
        return getattr(K, name)

    @staticmethod
    def levels(go, v):
        go, v = go.copy(), v.copy()
        for (y, xs), z in JOINED.items():
            for x in xs:
                go[y + 8, x + 8], v[y + 8, x + 8] = True, z
        return K.levels(go, v)

    @staticmethod
    def ragged(whole, no, fixed, rng, tries=2500, near=0.3, tall=False):
        whole = whole.copy()
        if tries != 2500:           # 고원 위의 층
            return K.ragged(whole, no, fixed, rng, tries, near, tall)
        screen = np.zeros(no.shape, bool)
        screen[8:-8, 8:-8] = True
        for y, x in NOOK:
            whole[y + 8, x + 8] = screen[y + 8, x + 8] = False

        def cost(a):
            bare = no & ~(a | K.moved(a, -1) | K.moved(a, -2) | K.moved(a, -3))
            return V.straight(a) + 1.5 * (bare & screen).sum() + 6 * V.triples(bare)
        crest = ridge(no.shape)
        near = nd.binary_dilation(crest, np.ones((5, 5), bool))
        return V.carve(whole & ~near | crest | whole & no & near & right(no.shape), whole | crest, fixed | near, cost, rng, 6000)


J.K = Hill()


def pass_(M, O, N, out, wd, infos):
    """J#186 의 (maps.tsv 줄, report 줄)."""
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
    cells = J.blank(walk)
    pics, info = J.paint(go, body, low, high, v[box], '', ENDS, np.random.default_rng([186, SEED]), things=THINGS, low_road=9)
    info['plain'] = np.zeros((h, w), bool)
    Q.meadow(pics, info, np.zeros((h, w), bool), np.random.default_rng([314, SEED]))
    screened(pics, info)
    for a, b in zip(cells[1:], pics):
        a[box] = b
    infos[PASS, None] = dict(info, cells=[a[box].copy() for a in cells], at=(x0, y0))
    deco = 'road_J_186'
    np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (PASS, SHEET, COMP, deco), 'made\t' + PASS]
    for y, x in zip(*np.nonzero(body)):
        k = int(walk.v[y0 + y, x0 + x])
        if k >= J.C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (PASS, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0]]
    return lines, [(PASS, M.tag(wd[0]), '314', '-', '-', '-', '아이톤산길(aiton_road.py): t%d(%d) c%d %s' % (SHEET, TILES, COMP, deco))]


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
