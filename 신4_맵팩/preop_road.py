"""프레오프산길(J#172·J#184)을 신4 프레곤산길(RD25000, 배치 311, 타일셋 473·합성표 156) 그림으로 만든다.

J#172 산길: 구4 맵이 가든힐산길·리토스도로와 같아 땅 모양, 턱, 풀밭, 가림의 규칙(gardenhill_road.py)을 따로 읽어 들여 이 배치의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 짙은 풀밭. 절벽과 턱의 밑동을 따라 밝은 풀, 가운데로 군데군데 끊기는 흙길
  - 막힌 칸: 갈색 흙의 고원과 층진 절벽. 배치 311 에는 바위가 없어 나무(초록 나무에 마른 나무가 드문드문)로 막는다
  - 구4 의 낭떠러지 자리도 고원으로 막는다(이 배치에는 골짜기가 없다)
J#184 다리가 놓인 고갯길: 배치 311 에는 물과 다리가 없어 골다산길 J#94 처럼 신4 치브리가도(배치 421, 타일셋 308)에서 옮겨 온다.
걷는 판정·높이는 구4 그대로다. 동굴 앞 J#183(pregon_scenes.py)과 타일셋 파일을 함께 쓰므로 PARTS 에서 pregon_scenes 뒤에 둔다.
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

CLIMB, PASS = SCENES = ('J#172', 'J#184')
TILES, COMP = 473, 156


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('preop_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


Q = own('gardenhill_road')
G, U, V, J, K, B = Q.G, Q.U, Q.V, Q.J, Q.K, Q.B

# ---- 타일 번호 ----
SAND = 0x100
GREEN, DEAD = jijiki_road.GREEN, jijiki_road.DEAD   # 배치 311 에 선 나무 열여섯·여섯 그루와 칸마다 같다
ROCK, STONES = CS.block(0x1da, 2, 2, 0, 1), (0x1fa, 0x1fb)      # 동굴 앞 J#183 과 같은 이끼 낀 바위
# 구4 그림이 남은 자리: 두 장면과 동굴 앞이 쓰지 않으므로 비우고 새 타일을 넣는다
OLD = [k + i for k in range(0x200, 0x290, 16) for i in (0, *range(6, 12))] + [k + i for k in (0x270, 0x280) for i in range(1, 6)] + \
      [k + i for k in range(0x280, 0x2c0, 16) for i in range(12, 16)] + [k + i for k in range(0x290, 0x2f0, 16) for i in (0, 9, 10, 11)] + \
      [*range(0x2f0, 0x2fc), *range(0x300, 0x30c), *range(0x310, 0x31c), *range(0x320, 0x32c), *range(0x330, 0x33c), *range(0x340, 0x34c), *range(0x350, 0x35c), *range(0x360, 0x378)]
FACE_ROW, FACE_FOOT, JOIN = 0x360, 0x364, 0x368
CROWN = {J.RIM[0x20]: 0x369, J.RIM[0x22]: 0x36a}
TAIL, STEP, HEAD = {0x20: 0x36b, 0x22: 0x36c}, 0x36d, 0x36e
FREE = iter([k for k in OLD if k < 0x360])
# 치브리가도에서 옮겨 오는 물과 다리의 빈 번호
MOVED = dict(zip((*sum(((0x1aa, 0x1ab, 0x18e, 0x18f), (0x1ba, 0x1bb, 0x19e, 0x19f), (0x1ac, 0x1ad, 0x1ae, 0x1af), (0x1bc, 0x1bd, 0x1be, 0x1bf)), ()), *G.DECK),
                 (0x36f, 0x7f, 0x80, 0x8b, 0xce, 0xcf, 0xde, 0xdf, 0xe9, 0x179, 0x17a, 0x17c, 0x184, 0x18d, 0x18e, 0x18f,
                  0x193, 0x194, 0x1a3, 0x1a4, 0x1ae, *range(0x370, 0x377))))
WATER = np.array([[0x1aa, 0x1ab, 0x18e, 0x18f], [0x1ba, 0x1bb, 0x19e, 0x19f], [0x1ac, 0x1ad, 0x1ae, 0x1af], [0x1bc, 0x1bd, 0x1be, 0x1bf]])

G.TILES, G.CLIMB, G.PASS, G.GREEN, G.DEAD, G.MOVED = TILES, CLIMB, PASS, GREEN, DEAD, MOVED
G.WATER = np.vectorize(MOVED.get)(WATER)
U.SCENE, U.TILES, U.COMP, U.SAND, U.ROCK, U.ROCK2, U.STONES = CLIMB, TILES, COMP, SAND, ROCK, ROCK, STONES
U.PILE = {(dx, dy - 1): k for (dx, dy), k in ROCK.items()}
U.TREES = dict(tree=GREEN, mirror=GREEN, brown=GREEN, dead=DEAD, boulder=U.PILE)
J.TILES, J.SAND, J.ROCK, J.STONE, J.PEBBLES, J.GREEN, J.DEAD = TILES, SAND, CS.block(0x1da, 2, 2), STONES[0], B.PEBBLES, GREEN, DEAD
J.FILLED = dict(zip(J.RIM, (0x115, 0x116, 0x125, 0x126, 0x127, 0x134, 0x144, 0x154, 0x15c, 0x164, 0x16c, 0x174)))
J.bare_rim = jijiki_road.bare_rim
V.CLIMB, V.TILES, V.COMP, V.SAND, V.BRINK, V.CHASM = CLIMB, TILES, COMP, SAND, {K.BACK_N: 0x377}, {}        # 골짜기가 없어 BRINK 의 타일은 쓰지 않는다
V.LOOSE = (0x38, 0x48, 0x58, *STONES)
Q.SCENE, Q.TILES, Q.COMP, Q.SAND, Q.ROCK, Q.STONES, Q.TREE, Q.FLIP = CLIMB, TILES, COMP, SAND, ROCK, STONES, GREEN, DEAD
Q.FACE_ROW, Q.FACE_FOOT, Q.JOIN, Q.CROWN, Q.TAIL, Q.STEP, Q.HEAD, Q.FREE = FACE_ROW, FACE_FOOT, JOIN, CROWN, TAIL, STEP, HEAD, FREE
Q.STUBS = {TAIL[0x20]: (J.RIM[0x20], np.s_[:4], 0), TAIL[0x22]: (J.RIM[0x22], np.s_[:4], 0), STEP: (J.RIM[0x23], np.s_[10:], 3), HEAD: (J.RIM[0x30], np.s_[:9], 0)}
Q.SIDES = {J.RIM[0x20]: 0x20, J.RIM[0x22]: 0x22} | {K.RIM[0x77]: 0x20, K.RIM[0x67]: 0x22}
Q.SHADE = {c: next(FREE) for c in Q.SHADE}


class Bare:
    """N 과 같되 타일셋 TILES 에서 구4 그림이 남은 자리를 비워 준다."""
    def __init__(self, N):
        self.N, self.sheet = N, N.tiles(TILES).copy()
        self.sheet[OLD] = 0

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def map(self, s):
        b = self.N.map(s)
        if s == TILES:
            b = bytearray(b)
            for k in OLD:
                b[k * 772:k * 772 + 772] = bytes(772)
        return bytes(b)

    def comp(self, c):
        rows = self.N.comp(c)
        if c == COMP and Q.RAISED:
            rows = rows.copy()
            for (main, k, layer), i in Q.RAISED.items():
                rows[i] = 0
                rows[i, 0], rows[i, layer] = 0 if main == 1 else main, k
        return rows

    def __getattr__(self, name):
        return getattr(self.N, name)


def bare_foot(tile, grass):
    """절벽 밑동에 붙은 풀을 지우고 그 자리의 그늘만 남긴 것. grass = 풀밭의 평균 밝기."""
    t = tile.copy()
    c = tile[..., :3].astype(float)
    leaf = (c[..., 1] > c[..., 0]) & (np.arange(16)[:, None] > 2)
    leaf = nd.binary_closing(np.pad(leaf, 2, mode='edge'), np.ones((2, 2), bool))[2:-2, 2:-2]
    lab, _ = nd.label(np.pad(leaf, ((0, 1), (0, 0)), constant_values=True), np.ones((3, 3)))
    leaf = lab[:-1] == lab[-1, 0]       # 땅에 이어진 것만
    shade = 1 - nd.uniform_filter(c.mean(-1), 3, mode='nearest') / grass
    t[leaf] = 0
    t[leaf, 3] = (np.clip(shade, 0, 0.75) * 255)[leaf]
    return t


Q.Bare, Q.bare_foot = Bare, bare_foot
Tiles = Q.Tiles
V.Tiles = Tiles

# ---- J#172 ----
# 방이 쓰는 화면
SCREEN = {(3, 13): 0, (10, 10): 1, (6, 11): 2, (8, 12): 2, (5, 14): 3, (5, 10): 4, (6, 15): 5, (9, 11): 6, (7, 13): 6, (9, 12): 8, (7, 14): 8,
          (5, 11): 9, (4, 14): 9, (7, 11): 10, (4, 13): 10, (9, 10): 11, (6, 14): 13, (7, 12): 15}
Q.SCREEN = SCREEN


def rooms(q):
    return [r for r, s in SCREEN.items() if s == q]


# 길 한가운데로 나온 막힌 자리에 세울 것, 흙길이 거쳐 가는 칸(great_valley.py 와 같은 꼴)
V.THINGS = {(3, 13): ((14, 6, 'dead'), (28, 14, 'tree'), (26, 4, 'tree')),
            (4, 13): ((25, 14, 'tree'), (5, 14, 'tree'), (3, 4, 'dead')),
            (4, 14): ((2, 11, 'tree'), (27, 6, 'tree'), (28, 13, 'dead'), (8, 3, 'tree')),
            (5, 10): ((21, 14, 'dead'), (23, 5, 'dead'), (10, 13, 'tree')),
            (5, 11): ((26, 14, 'tree'), (7, 3, 'dead')),
            (6, 11): ((20, 12, 'tree'), (28, 14, 'dead')),
            (6, 14): ((12, 4, 'dead'), (28, 7, 'tree')),
            (6, 15): ((3, 14, 'tree'),),
            (7, 11): ((25, 14, 'tree'), (11, 14, 'dead')),
            (7, 12): ((22, 14, 'dead'),),
            (7, 13): ((9, 4, 'tree'),),
            (7, 14): ((10, 6, 'tree'), (17, 12, 'dead')),
            (8, 12): ((25, 14, 'tree'), (25, 4, 'dead')),
            (9, 10): ((26, 5, 'dead'), (2, 11, 'dead')),
            (9, 11): ((26, 13, 'tree'), (9, 13, 'tree')),
            (9, 12): ((4, 14, 'dead'), (21, 11, 'tree')),
            (10, 10): ((12, 4, 'dead'), (16, 14, 'tree'))}
V.TONGUE, V.TURNS = {}, {}
V.VIA = {(4, 13): ((20, 8),),
         (4, 14): ((19, 10),),
         (5, 10): ((17, 10),),
         (5, 11): ((8, 11),),
         (6, 11): ((12, 10),),
         (6, 15): ((10, 5), (6, 9), (9, 13)),
         (7, 11): ((16, 8),),
         (7, 13): ((15, 9),),
         (7, 14): ((15, 8),),
         (8, 12): ((8, 11),),
         (9, 10): ((13, 9),),
         (9, 11): ((11, 7),),
         (9, 12): ((14, 8),)}
V.SEEDS = {(3, 13): 57, (4, 13): 10, (4, 14): 62, (5, 10): 1, (5, 11): 15, (5, 14): 28, (6, 11): 16, (6, 14): 53, (6, 15): 8, (7, 11): 13, (7, 12): 24, (7, 13): 11, (7, 14): 20, (8, 12): 63, (9, 10): 7, (9, 11): 21, (9, 12): 12, (10, 10): 61}        # 절벽 굴곡과 물건 자리를 뽑는 씨앗
G.WITHERED, G.CUTS, G.SPARED, G.BOULDERS = (), {}, {}, {}
Q.SPARED, Q.SHRUBS, Q.BRINK_ROCKS = {}, {}, {}
V.MOODS = (dict(grass=1.4, turf=0.8, trees=2, up=2, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           dict(grass=1.0, turf=1.2, trees=2, up=1, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           dict(grass=1.8, turf=0.6, trees=3, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02))
Q.MOODS = {(3, 13): dict(grass=1.4, turf=0.8, trees=3, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (4, 13): dict(grass=1.0, turf=1.2, trees=3, up=1, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (4, 14): dict(grass=1.4, turf=0.8, trees=4, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (5, 10): dict(grass=1.8, turf=0.6, trees=3, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (5, 11): dict(grass=1.8, turf=0.6, trees=1, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (5, 14): dict(grass=1.0, turf=1.2, trees=1, up=2, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (6, 11): dict(grass=1.8, turf=0.6, trees=3, up=0, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (6, 14): dict(grass=1.8, turf=0.6, trees=3, up=2, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (6, 15): dict(grass=1.8, turf=0.6, trees=2, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (7, 11): dict(grass=1.0, turf=1.2, trees=3, up=1, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (7, 12): dict(grass=1.4, turf=0.8, trees=2, up=2, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (7, 13): dict(grass=1.4, turf=0.8, trees=2, up=1, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (7, 14): dict(grass=1.0, turf=1.2, trees=3, up=2, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (8, 12): dict(grass=1.8, turf=0.6, trees=3, up=2, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (9, 10): dict(grass=1.0, turf=1.2, trees=3, up=0, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (9, 11): dict(grass=1.0, turf=1.2, trees=3, up=0, rocks=0, gravel=0, bushes=1, pebbles=0.03),
           (9, 12): dict(grass=1.8, turf=0.6, trees=3, up=2, rocks=0, gravel=0, bushes=2, pebbles=0.02),
           (10, 10): dict(grass=1.0, turf=1.2, trees=2, up=1, rocks=0, gravel=0, bushes=1, pebbles=0.03)}
# 구4 의 턱 선을 따라 놓는 칸과 테두리를 잇는 칸(gardenhill_road.py 와 같은 꼴)
Q.TUFTS = {r: ((16, 11), (17, 11), (18, 11)) for r in rooms(9)}
Q.TRACED = {r: Q.TRACED[6, 10] for r in rooms(9)} | {r: Q.TRACED[6, 9] for r in rooms(6)}
Q.JOINS = {r: ((14, 9), (22, 11)) for r in rooms(6)}
Q.ROOTS = {r: ((13, 4),) for r in rooms(10)}


TERRACES = 260                                       # 방마다 위층 모양을 뽑아 보는 횟수
FULL = {}                                            # 방 → 위층을 덮을 칸 수의 상한


def layers(world, rooms, rng):
    """고원 위층. 배치 311 처럼 고원 안에 크고 작은 단이 솟는다. 네모 몇 개를 겹친 모양을 방마다 여러 번 뽑아 곧은 변이 적고 넓은 것을 쓴다."""
    out = np.zeros(world.shape, bool)
    for room, (y, x) in rooms.items():
        rng = np.random.default_rng([311, *room])
        inner = np.pad(world[y:y + 16, x:x + 32], 8, mode='edge')
        deep = nd.binary_erosion(inner, np.ones((3, 3), bool), border_value=1)
        deep &= V.moved(deep, 3) & V.moved(deep, 4)
        for dx, dy, at in ((-1, 0, np.s_[:, :10]), (1, 0, np.s_[:, -10:]), (0, -1, np.s_[:10]), (0, 1, np.s_[-10:])):
            if (room[0] + dx, room[1] + dy) in rooms:       # 옆방으로 이어지는 변에는 걸치지 않는다
                deep[at] = False
        best, low = np.zeros(deep.shape, bool), 0
        spots = np.argwhere(deep[8:-8, 8:-8]) + 8
        for _ in range(TERRACES if len(spots) else 0):
            t = np.zeros(deep.shape, bool)
            for _ in range(int(rng.integers(1, 4))):
                b, a = spots[rng.integers(len(spots))]
                for _ in range(int(rng.integers(2, 6))):
                    h, w = int(rng.integers(2, 6)), int(rng.integers(3, 8))
                    p, q = b + int(rng.integers(-3, 3)), a + int(rng.integers(-4, 4))
                    t[max(p, 0):p + h, max(q, 0):q + w] = True
            t = K.settle(V.same_outside(t & deep), deep)
            lab, n = nd.label(t[8:-8, 8:-8], np.ones((3, 3)))
            size = np.bincount(lab.ravel())[1:]
            if not n or size.min() < 12:
                continue
            cost = 1.5 * V.straight(t) - min(size.sum(), FULL.get(room, 60)) / 6 - 2 * n
            if cost < low:
                best, low = t, cost
        out[y:y + 16, x:x + 32] = best[8:-8, 8:-8]
        far = np.s_[y - 8:y + 24, x - 8:x + 40]
        off = np.pad(np.zeros((16, 32), bool), 8, constant_values=True)
        for dx, dy, at in ((-1, 0, np.s_[:, :8]), (1, 0, np.s_[:, -8:]), (0, -1, np.s_[:8]), (0, 1, np.s_[-8:])):
            if (room[0] + dx, room[1] + dy) in rooms:
                off[at] = False
        out[far] |= best & off
    return out


V.layers = layers


# 옆방의 돌과 이어 세 개가 줄짓는 잔돌: 뺀다
SPARED = {(5, 11): ((31, 12),), (6, 11): ((31, 12),), (7, 12): ((31, 12),), (8, 12): ((30, 12),)}


def spared(picture):
    def f(g, q, t2):
        pics, info = picture(g, q, t2)
        for x, y in SPARED.get(g['room'], ()):
            layer = pics[2] if pics[2][y, x] in STONES else pics[1]
            assert layer[y, x] in STONES, (g['room'], x, y)
            layer[y, x] = R.NONE if layer is pics[2] else 1
        return pics, info
    return f


V.picture = spared(V.picture)


def climb(M, O, N, out, wd, infos):
    lines, _ = V.climb(M, O, N, out, wd, infos)
    Q.stand_behind(O, N, out, wd, lines, infos)
    # 합성표 156 의 빈 줄은 리토스도로가 쓴다. 나뭇가지가 덮은 칸의 앞 땅은 합성으로 올리지 않고 가지만으로 가린다
    names = {'road_J_172'} | {l.split('\t')[4] for l in lines if l.startswith('room\t')}
    for name in names if Q.RAISED else ():
        path = os.path.join(out, 'deco', name + '.bin')
        cells = np.fromfile(path, '<u2')
        for (main, _, _), i in Q.RAISED.items():
            cells[2::5][cells[2::5] == 0x8000 | i] = main
        cells.tofile(path)
    Q.RAISED.clear()
    return lines, [(CLIMB, M.tag(wd[0]), '311', '-', '-', '-', '프레오프산길(preop_road.py): t%d c%d road_J_172' % (TILES, COMP))]


# ---- J#184 ----
THINGS = (('green', 13, 24), ('dead', 7, 27))
SEED = 48
SHORE = 20                                           # 물가의 흙이 끝나는 줄


def pass_(M, O, N, out, wd, infos):
    """J#184 의 (maps.tsv 줄, report 줄)."""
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
    row, col = G.LOG_ROW, G.LOG_COL
    high[row - 1:row + 1, col:col + G.LOG] = G.BANK
    cells = J.blank(walk)
    pics, info = J.paint(go, body, low, high, v[box], '', G.ENDS, np.random.default_rng([184, SEED]), things=THINGS, low_road=9)
    info['plain'] = np.zeros((h, w), bool)      # 물가에는 밝은 풀을 두지 않는다: 테두리 돌 바로 옆에서 네모나게 끊긴다
    info['plain'][G.BROOK_ROWS.start:SHORE] = True
    Q.meadow(pics, info, np.zeros((h, w), bool), np.random.default_rng([311, SEED]))
    whole, U.ROCK = U.ROCK, J.ROCK              # G.brook 은 바위의 기준을 왼쪽 아래 칸으로 본다
    G.brook(pics, info, walk.v[box] & 63, N.comp(COMP))
    U.ROCK = whole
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
    infos[PASS, None] = dict(info, cells=[a[box].copy() for a in cells], at=(x0, y0))
    deco = 'road_J_184'
    np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (PASS, TILES, COMP, deco), 'made\t' + PASS]
    for y, x in zip(*np.nonzero(body)):
        k = int(walk.v[y0 + y, x0 + x])
        if k >= J.C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (PASS, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0]]
    flow = cave_ponds.water(M, N, SimpleNamespace(tiles=G.WET[0], comp=G.WET[1]), out, PASS, G.WET[2])
    lines += flow + [line.replace('\t0\t', '\t%d\t' % G.SINK_SLOT, 1) for line in flow] + ['sink\t%s\t%d\t%d' % (PASS, G.SINK_SLOT, G.SINK)]
    return lines, [(PASS, M.tag(wd[0]), '311', '-', '-', '-', '프레오프산길(preop_road.py): t%d c%d %s' % (TILES, COMP, deco))]


def build(M, O, N, out, recs, infos=None):
    infos = {} if infos is None else infos
    lines, report = [], []
    for name, wd in recs:
        got = (climb if name == CLIMB else pass_)(M, O, N, out, wd, infos)
        lines += got[0]
        report += got[1]
    ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines, report
