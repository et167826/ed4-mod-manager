"""골다산길(J#71·J#94)을 신4 골다산길(RD13000, 배치 293, 타일셋 487·합성표 156) 그림으로 만든다.

J#71 산길: 구4 맵이 울트마을 밖(ult_road.py)·대계곡(great_valley.py)과 같다. 땅 모양과 층진 고원을 뽑는 규칙을 따로 읽어 들여 이 배치의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 짙은 풀밭. 절벽 밑을 따라 밝은 풀, 가운데로 군데군데 끊기는 흙길
  - 막힌 칸: 갈색 흙의 고원. 절벽이 한 층 더 겹치고 층 밑에 풀이 붙는다. 배치 293 에는 바위가 없어 나무(초록 열여덟에 마른 나무 다섯꼴)로 막는다
  - 구4 의 낭떠러지 자리도 고원으로 막는다(이 배치에는 골짜기가 없다)
J#94 굴로 가는 고갯길: 배치 293 에는 물과 다리가 없어, 신4 치브리가도(배치 421, 타일셋 308)의 나무다리와 개울을 빈 번호로 옮겨 온다.
  다리는 난간까지 다섯 칸으로 구4 와 너비가 같다. 물은 배치 315 의 흐름으로 움직이고, 개울에 들어선 인물은 발이 잠긴다.
  기슭의 턱은 jijiki_road.py 의 비탈과 같은 규칙이다.
걷는 판정·높이는 구4 그대로다. 골다 동굴 앞 J#95(golda_scenes.py)와 타일셋 파일을 함께 쓰므로 PARTS 에서 golda_scenes 뒤에 둔다.
"""
import importlib.util
import os
from copy import deepcopy
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as nd

import baldk_west as B
import cathedral_scenes as K
import cave_ponds
import cave_scenes as CS
import road_scenes as R
import ship_scenes

CLIMB, PASS = SCENES = ('J#71', 'J#94')
TILES, COMP = 487, 156


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('golda_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


U, V, J = own('ult_road'), own('great_valley'), own('jijiki_road')
GREEN, DEAD = J.GREEN, J.DEAD           # 배치 293 에 선 나무 열여덟·다섯 그루와 칸마다 같다

# ---- 타일 번호 ----
U.SCENE, U.TILES = CLIMB, TILES
U.ROCK = U.ROCK2 = CS.block(0x1da, 2, 2)            # 풀밭 색에 맞는 이끼 낀 바위(J#95 와 같은 것)
U.STONES = (0x1fa, 0x1fb)
U.TREES = dict(tree=GREEN, mirror=GREEN, brown=GREEN, dead=DEAD)
U.LOW_FACE = (0x60, 0x61, 0x62)                     # 낮은 층의 한 줄 앞면 = 절벽 밑동
J.TILES, J.ROCK, J.STONE = TILES, CS.block(0x1da, 2, 2), 0x1fa
J.PEBBLES = (1, 1, 1)                               # 배치 293 의 길에는 잔돌이 없다
J.FILLED = dict(zip(J.RIM, (0x115, 0x116, 0x125, 0x126, 0x127, 0x134, 0x144, 0x154, 0x15c, 0x164, 0x16c, 0x174)))


# 치브리가도의 타일을 옮겨 오는 빈 번호: 물 무늬 4×4, 다리 바닥, 난간
WET = 308, 309, 315                     # 타일셋, 합성표, 물 흐름을 가진 배치
WATER = ((0x1aa, 0x1ab, 0x18e, 0x18f), (0x1ba, 0x1bb, 0x19e, 0x19f), (0x1ac, 0x1ad, 0x1ae, 0x1af), (0x1bc, 0x1bd, 0x1be, 0x1bf))
DECK = (0x180, 0x181, 0x182, 0x183, 0x184, 0x185, 0x186, 0x190, 0x191, 0x1a0, 0x1b0, 0x1c0)
MOVED = dict(zip((*sum(WATER, ()), *DECK), (0x2d6, 0x7f, 0x80, 0x8b, 0xce, 0xcf, 0xde, 0xdf, 0xe9, 0x179, 0x17a, 0x17c, 0x184, 0x18d, 0x18e, 0x18f,
                                          0x193, 0x194, 0x1a3, 0x1a4, 0x1ae, 0x274, 0x275, 0x276, 0x277, 0x284, 0x285, 0x2d5)))
SUNK = {0x60: 0x26c, 0x61: 0x26d, 0x62: 0x26e, 0x63: 0x26f}       # 물에 선 절벽 밑동: 붙은 풀을 지운 것. 그림 없이 번호표만 있던 자리에 넣는다
EDGE = 6                                # 절벽 위 테두리가 비스듬히 끊긴 합성 칸
WATER = np.array([[MOVED[k] for k in row] for row in WATER])


class Tiles:
    """N 과 같되 타일셋 TILES 의 빈 번호에 턱 타일을 넣어 준다."""
    def __init__(self, N):
        self.N, self.sheet = N, N.tiles(TILES).copy()
        t = self.sheet
        made = [*J.RIM.values(), *J.STUB.values(), *J.FILLED.values(), *K.UNDER.values(), *K.SHADED.values(), U.TAPER, *MOVED.values()]
        assert len(set(made)) == len(made) and not any(t[k][..., 3].any() for k in made)
        for i, k in MOVED.items():
            t[k] = N.tiles(WET[0])[i]
        for i, k in SUNK.items():
            t[k] = t[i]
            red, green = (t[i][..., c].astype(int) for c in (0, 1))
            grass = (green > red) | nd.binary_closing(green > red, np.ones((2, 2), bool))
            grass &= np.arange(16)[:, None] > 2
            t[k][grass] = 0
        for i, k in J.RIM.items():
            t[k] = J.bare_rim(t[i], i)
            t[J.FILLED[i]] = J.bare_rim(t[i], i, t[J.GRASS + 0x11])
        for (i, way), k in J.STUB.items():
            t[k] = t[J.RIM[i]]
            t[k][{'U': np.s_[9:, :, 3], 'L': np.s_[:, 10:, 3], 'R': np.s_[:, :6, 3]}[way]] = 0
        for (b, i), k in K.UNDER.items():           # 비스듬한 절벽 밑동 아래로 이어진 턱
            over, low = t[b].astype(float), t[{0x6b: 0x61, K.UPPER[0x6b]: 0x51}.get(i, i)].astype(float)
            a, c = over[..., 3:] / 255, low[..., 3:] / 255 * (1 - over[..., 3:] / 255)
            t[k] = np.round(np.concatenate([(over[..., :3] * a + low[..., :3] * c) / np.maximum(a + c, 1e-6), (a + c) * 255], -1))
        for x in range(16):
            drop = max(10 - x, 0)
            t[U.TAPER][drop:, x] = t[K.RIM[0x5b]][:16 - drop, x]
        yy, xx = np.mgrid[:16, :16]
        for (i, way), k in K.SHADED.items():        # 바깥 땅까지 동쪽 턱의 그늘을 이은 것
            t[k] = t[i]
            line = (t[i][..., 3] > 0).argmax(0)
            deep = yy - (line - (line[0] - 3) * (1 - xx / 16)) if way == 'side' else xx + (yy if i == K.BACK_W else 0)
            dark = np.select([deep >= 6, deep >= 3, deep >= 0], [t[0x48][0, c, 3] for c in (10, 4, 1)], 0)
            out = (yy < line[None]) & (dark > 0)
            t[k][out] = 0
            t[k][out, 3] = dark[out]

    def map(self, s):
        """타일 자료: 옮겨 온 타일은 물 표시까지 원본 그대로."""
        b = self.N.map(s)
        if s == TILES:
            b, src = bytearray(b), self.N.map(WET[0])
            for i, k in MOVED.items():
                b[k * 772:k * 772 + 772] = src[i * 772:i * 772 + 772]
        return bytes(b)

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


# ---- J#71 ----
V.U, V.CLIMB, V.TILES, V.COMP, V.Tiles = U, CLIMB, TILES, COMP, Tiles
V.GREY, V.CHASM = np.arange(0x10000), {}
# 길 한가운데로 나온 막힌 자리에 세울 것과 꺾는 턱, 흙길이 거쳐 가는 칸(great_valley.py 와 같은 꼴)
V.THINGS = {(7, 12): ((16, 7, 'spur'), (12, 10, 'tree'), (8, 13, 'dead'), (27, 14, 'tree')), (9, 8): ((20, 13, 'tree'),), (10, 9): ((25, 14, 'tree'),), (8, 13): ((25, 14, 'dead'),)}
V.TONGUE, V.TURNS = {}, {(7, 12): ((13, 11),)}
V.VIA = {(9, 8): ((14, 9),), (9, 9): ((14, 10),), (7, 13): ((14, 10),), (10, 9): ((16, 8),), (8, 13): ((16, 8),), (10, 10): ((13, 9),), (7, 11): ((15, 9),),
         (8, 11): ((12, 10),), (10, 11): ((14, 8),), (7, 12): ((15, 9),), (8, 14): ((10, 5), (6, 9), (9, 13))}
V.SEEDS = {(7, 11): 21, (7, 12): 23, (7, 13): 3, (8, 11): 5, (8, 13): 19, (8, 14): 4, (9, 8): 2, (9, 9): 13, (9, 11): 1, (10, 9): 16, (10, 11): 4}      # 절벽 굴곡과 물건 자리를 뽑는 씨앗
# 마른 나무가 섞이는 방
WITHERED = ((9, 8), (9, 11), (10, 10))
# 물려서 낮은 단을 놓을 맨 위 절벽(왼쪽 칸, 앞면의 맨 아랫줄, 너비)
CUTS = {(9, 9): ((8, 3, 4),), (7, 13): ((7, 3, 3),)}
# 옆방과 이으면 돌이 셋 잇따르는 자리: 나무 밑이라 돌을 뺄 칸, 돌 둘 대신 바위를 놓을 칸(밑줄 왼쪽)
SPARED, BOULDERS = {(8, 11): ((1, 12), (30, 12))}, {(8, 11): ((30, 7),)}
# 배치 293 의 분위기: 절벽 밑마다 밝은 풀, 바위와 잔돌은 없고 나무가 고루 선다
V.MOODS = (dict(grass=1.6, turf=0.9, trees=3, up=2, rocks=0, gravel=0, bushes=1, pebbles=0),
           dict(grass=1.2, turf=1.2, trees=2, up=3, rocks=0, gravel=0, bushes=2, pebbles=0),
           dict(grass=2.0, turf=0.7, trees=3, up=1, rocks=0, gravel=0, bushes=1, pebbles=0))


def faced(paint):
    def f(*a):
        pics, info = paint(*a)
        for k, v in U.SIDE.items():             # 한 줄짜리 턱의 앞면도 절벽 밑동으로
            pics[1][pics[1] == k] = 0x60 + v
        return pics, info
    return f


U.paint = faced(U.paint)


def wavy(light, cliff, rng):
    """풀 무늬 light 의 다섯 칸 넘게 곧은 변마다 두세 칸을 먹인다. 고친 변의 수."""
    count = 0
    for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        side = light & ~R.shift(light, dx, dy) & ~R.shift(cliff, dx, dy)
        for n in range(8, side.shape[1 if dx else 0] - 8):
            row = side[:, n] if dx else side[n]
            at = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(int), [0]))))
            for p, q in zip(at[::2], at[1::2]):
                if q - p > 4:
                    k = p + int(rng.integers(1, q - p - 2))
                    size = slice(k, k + int(rng.integers(2, 4)))
                    light[(size, n) if dx else (n, size)] = False
                    count += 1
    return count


def meadow(pics, info, border, rng):
    """배치 293 처럼 절벽 밑을 따라 밝은 풀을 두르고 가운데와 흙길 둘레는 짙은 풀로 둔다. border = 옆방과 맞닿아 짙은 풀로 맺는 칸."""
    floor, main, top, depth = pics
    h, w = floor.shape
    wall, edge = info['wall'], [U.TURF_RING + 16 * j + i for j in range(3) for i in range(3)]
    ground = ~wall & ~((floor & ~0x33) == U.SAND)
    lift = ground & np.isin(main, (0x38, 0x48, 0x58)) & (top == R.NONE)       # 그늘은 위로 올려 칸을 비운다
    top[lift], main[lift] = main[lift], 1
    main[ground & np.isin(main, edge)] = 1
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    far = nd.distance_transform_edt(np.pad(~wall, 8, mode='edge'))[8:-8, 8:-8]
    must = nd.binary_dilation(info['track'] | ground & (main != 1), np.ones((3, 3), bool)) | border
    dark = np.pad((far + R.noise(rng, h, w, 1.5) * 1.3 >= 3.4) | must | wall, 8, mode='edge')
    dark = R.opened(dark, 2, 2) | np.pad(must, 8, mode='edge')
    light = ~dark
    cliff = np.pad(wall, 8, mode='edge')
    for _ in range(12):         # 길 쪽의 네 칸 넘게 곧은 변을 먹이거나 내밀어 끊는다. 절벽에 붙은 쪽은 그대로
        if not wavy(light, cliff, rng):
            break
        light = R.opened(light, 2, 2)
    dark = ~U.no_blocks(R.opened(light, 2, 2), 5)
    ring = R.ring(dark, U.TURF_RING, 1)[8:-8, 8:-8]
    dark = dark[8:-8, 8:-8]
    grass = ground & ~info['track']
    floor[grass] = np.where(dark, U.DIRT, U.TURF)[grass] + phase[grass]
    on = grass & dark & (main == 1)
    main[on] = ring[on]
    under = wall & nd.binary_dilation(ground & ~dark, np.ones((3, 3), bool)) & ((floor & ~0x33) == U.DIRT)      # 테두리 돌 틈으로 비치는 바닥
    floor[under] = (U.TURF + phase)[under]


def dented(shape):
    """화면 맨 위의 절벽은 옆방과 맞닿아 다듬지 못한다. CUTS 의 자리만 위로 물리고 낮은 단을 놓아 곧은 앞면을 끊는다."""
    def f(q, go, body, high, room, where, seed):
        g = shape(q, go, body, high, room, where, seed)
        g['room'] = room
        for x, y, wide in CUTS.get(room, ()):
            at = np.s_[:y + 9, x + 8:x + 8 + wide]
            g['t'][at] = False
            g['t'][:y + 4, x + 8:x + 8 + wide] = True
            g['cut'].append((x + 8, y + 8))
        return g
    return f


V.shape = dented(V.shape)


def clear_tiers(pics, info):
    """고원 위층의 테두리에 걸친 바위는 치운다(배치 293 의 고원에는 바위가 없다). 테두리는 그 밑 칸 층에 있다."""
    top, depth = pics[2:]
    upper = info['t2'] | (B.faces(info['t2']) > 0)
    lab, n = nd.label(np.isin(top, list(U.ROCK.values())))
    near = nd.binary_dilation(upper, np.ones((3, 3), bool))
    for i in range(1, n + 1):
        on = lab == i
        if info['t'][on].all() and near[on].any():
            top[on], depth[on] = R.NONE, R.FLAT


def pictured(picture):
    def f(g, q, t2):
        U.TREES['brown'] = DEAD if g['room'] in WITHERED else GREEN
        pics, info = picture(g, q, t2)
        clear_tiers(pics, info)
        meadow(pics, info, g['border'][8:-8, 8:-8], deepcopy(g['rng']))
        for x, y in SPARED.get(g['room'], ()):
            pics[1][y, x] = 1
        for x, y in BOULDERS.get(g['room'], ()):
            for (dx, dy), k in U.ROCK.items():
                pics[2][y + dy, x + dx], pics[3][y + dy, x + dx] = k, R.FLAT
        return pics, info
    return f


V.picture = pictured(V.picture)


def climb(M, O, N, out, wd, infos=None):
    lines, ((name, tag, *_),) = V.climb(M, O, N, out, wd, infos)
    return lines, [(name, tag, '293', '-', '-', '-', '골다산길(golda_road.py): t%d c%d road_J_71' % (TILES, COMP))]


# ---- J#94 ----
AREA, DOORS = (32, 32, 32, 32), ((47, 62), (47, 34))        # 아래 출구, 위 출구
ENDS = ((31, 15), (0, 15))                                  # 흙길이 나드는 칸(줄, 칸)
THINGS = (('dead', 13, 24), ('green', 7, 27))
SEED = 22
# 구4 의 다리(난간까지 다섯 칸): 신4 치브리가도(타일셋 308, 배치 421)의 나무다리가 너비까지 같다. 개울도 그 배치의 것이다
BRIDGE_COLS, DECK_TOP, DECK_END = slice(12, 17), 7, 16      # 바닥이 시작하는 줄, 남쪽 기둥 밑이 놓이는 줄
BROOK_ROWS = slice(9, 16)                                   # 다리 밑으로 개울이 지나는 줄
CREEK, BANK, PATH = 6, 7, 8                                 # 땅 높이: 개울 바닥, 남쪽 기슭, 다리로 이어지는 길
LOG_ROW, LOG_COL, LOG = 18, 17, 4                           # 구4 의 통나무 자리(줄, 왼쪽 칸, 너비). 신4 에는 풀밭에 쓰러진 통나무가 없다
SINK_SLOT, SINK = 18, 7 * 16                                               # 개울에 선 인물의 발이 잠기는 높이와 그 물의 진하기(32 가운데). 그 진하기의 슬롯에 같은 물을 한 번 더 건다


class Pass:
    """cathedral_scenes 와 같되 J#94 의 다리 밑에 개울을 잇고, 고원은 벽에 안 덮인 막힌 칸이 적게 남도록 다듬는다."""
    def __getattr__(self, name):
        return getattr(K, name)

    @staticmethod
    def levels(go, v):
        go, v = go.copy(), v.copy()
        cols = slice(BRIDGE_COLS.start + 8, BRIDGE_COLS.stop + 8)
        go[DECK_TOP + 8:BROOK_ROWS.stop + 8, cols] = True
        v[DECK_TOP + 8:BROOK_ROWS.start + 8, cols] = PATH
        v[BROOK_ROWS.start + 8:BROOK_ROWS.stop + 8, cols] = CREEK
        return K.levels(go, v)

    @staticmethod
    def ragged(whole, no, fixed, rng, tries=2500, near=0.3, tall=False):
        if tries != 2500:           # 고원 위의 층
            return K.ragged(whole, no, fixed, rng, tries, near, tall)
        waste = no * 1.5
        waste[28:36, 19:30] *= 5            # 가운데 바위 언덕은 동쪽 절벽까지 한 덩어리로
        screen = np.zeros(no.shape, bool)
        screen[8:-8, 8:-8] = True

        def cost(a):
            bare = ~(a | K.moved(a, -1) | K.moved(a, -2) | K.moved(a, -3))
            return V.straight(a) + (waste * bare)[screen].sum() + 6 * V.triples(bare & no)
        return V.carve(whole, whole, fixed, cost, rng, 6000)


J.K = Pass()


def brook(pics, info, height, comp):
    """개울 바닥에 신4 물을 깔고, 그 위에 다리를, 통나무 자리에 바위와 풀숲을 놓는다."""
    floor, main, top, depth = pics
    h, w = floor.shape
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    here = ~info['wall'] & (yy >= BROOK_ROWS.start) & (yy < BROOK_ROWS.stop + 2)
    rim = here & (info['step'] > 0)
    shore = np.where(rim.any(0), rim.argmax(0), 0)              # 칸마다 기슭 테두리의 줄: 그 위는 절벽 밑까지 물
    wet = here & ~rim & ((yy < shore) | (info['lvl'] == CREEK) & (info['kind'] == K.TOP))
    rim &= yy <= shore + 1
    foot = info['wall'] & (R.shift(wet, 0, -1) | R.shift(wet, 1, 0) | R.shift(wet, -1, 0) | R.shift(wet, 1, -1) | R.shift(wet, -1, -1))      # 절벽 밑동도 물에 선다
    water = WATER[yy % 4, xx % 4]
    keep = wet & np.isin(main, (0x38, 0x48, 0x58, *U.STONES)) & (top == R.NONE)
    top[keep] = main[keep]
    floor[wet | rim] = (U.SAND + phase)[wet | rim]
    main[wet] = water[wet]
    floor[rim | foot] = water[rim | foot]
    for i, k in SUNK.items():
        main[foot & (main == 0x8000 + i - 0xc)] = k
    reeds = wet & np.isin(top, list(U.B.BUSH.values()))
    top[reeds], depth[reeds] = R.NONE, R.FLAT
    for k, whole in J.FILLED.items():           # 테두리 돌 안쪽으로는 물이 비치지 않게 풀을 채운다
        on = rim & (main == J.RIM[k]) & ((top == R.NONE) | (top == whole))
        top[on] = whole
        main[on] = water[on]                    # 엔진은 본 그림이 물인 칸에만 흐르는 물을 비추므로 기슭의 돌은 그 위에 얹는다
    for y, x in zip(*np.nonzero(foot & (top == R.NONE))):       # 비스듬한 절벽 밑동도 같다
        k = int(main[y, x])
        if k in SUNK.values():
            main[y, x], top[y, x] = water[y, x], k
        elif k == 0x8000 | EDGE:
            (layer, tile), = [(i, int(t)) for i, t in enumerate(comp[EDGE][:14]) if t > 1]
            main[y, x], top[y, x], depth[y, x] = water[y, x], tile, height[y, x] + layer
    info['wet'], info['bank'] = wet, rim
    box = np.s_[DECK_TOP:DECK_END, BRIDGE_COLS]
    main[box], top[box], depth[box] = [MOVED[k] for k in range(0x182, 0x187)], R.NONE, R.FLAT
    for x in (BRIDGE_COLS.start, BRIDGE_COLS.stop - 1):
        top[DECK_TOP:DECK_END + 1, x] = [MOVED[k] for k in (0x180, 0x190, *[0x191] * (DECK_END - DECK_TOP - 5), 0x1a0, 0x1b0, 0x1c0, 0x181)]
        depth[DECK_END, x] = R.FLAT
    # 통나무 자리: 바위와 풀숲. 옆 나무의 가지가 겹친 칸은 가지 밑에 그린다
    old = np.s_[LOG_ROW - 2:LOG_ROW + 1, LOG_COL:LOG_COL + LOG + 1]
    top[old][np.isin(top[old], [*U.B.BUSH.values(), U.STONES[0]])] = R.NONE
    main[old][main[old] == U.STONES[0]] = 1
    for cells, x in ((U.ROCK, LOG_COL), ({(dx, dy - 1): k for (dx, dy), k in U.B.BUSH.items()}, LOG_COL + 2)):
        for (dx, dy), k in cells.items():
            at = LOG_ROW + dy, x + dx
            if top[at] == R.NONE:
                top[at], depth[at] = k, BANK + 1 - dy
            else:
                main[at] = k


def pass_(M, O, N, out, wd, infos=None):
    """J#94 의 (maps.tsv 줄, report 줄)."""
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
    high[LOG_ROW - 1:LOG_ROW + 1, LOG_COL:LOG_COL + LOG] = BANK
    cells = J.blank(walk)
    pics, info = J.paint(go, body, low, high, v[box], '', ENDS, np.random.default_rng([94, SEED]), things=THINGS, low_road=9)
    top, depth = pics[2:]
    brook(pics, info, walk.v[box] & 63, N.comp(COMP))
    (_, ox, oy), _ = THINGS                     # 옆 나무의 잎과 겹쳐 빠진 뿌리는 그 밑 층에 그린다
    for (dx, dy), k in DEAD.items():
        at = oy + dy, ox + dx
        if top[at] != k and pics[1][at] == 1:
            pics[1][at] = k
    for a, b in zip(cells[1:], pics):
        a[box] = b
    if infos is not None:
        infos[PASS, None] = dict(info, cells=[a[box].copy() for a in cells], at=(x0, y0))
    deco = 'road_J_94'
    np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (PASS, TILES, COMP, deco), 'made\t' + PASS]
    for y, x in zip(*np.nonzero(body)):
        k = int(walk.v[y0 + y, x0 + x])
        if k >= J.C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (PASS, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0]]
    look = SimpleNamespace(tiles=WET[0], comp=WET[1])
    flow = cave_ponds.water(M, N, look, out, PASS, WET[2])
    lines += flow + [row.replace('\t0\t', '\t%d\t' % SINK_SLOT, 1) for row in flow] + ['sink\t%s\t%d\t%d' % (PASS, SINK_SLOT, SINK)]
    ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines, [(PASS, M.tag(wd[0]), '293', '-', '-', '-', '골다산길(golda_road.py): t%d c%d %s' % (TILES, COMP, deco))]


def build(M, O, N, out, recs, infos=None):
    lines, report = [], []
    for name, wd in recs:
        got = (climb if name == CLIMB else pass_)(M, O, N, out, wd, infos)
        lines += got[0]
        report += got[1]
    return lines, report
