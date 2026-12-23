"""가든힐산길(J#76)을 신4 수행자의 길(배치 300·411, 타일셋 493·합성표 494) 그림으로 만든다.

구4 맵이 대계곡·골다산길과 같아 땅 모양과 층진 고원, 어둠으로 떨어지는 골짜기를 뽑는 규칙(golda_road.py, great_valley.py)을
따로 읽어 들여 이 배치의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 밝은 흙. 절벽 밑으로 누런 풀이 얇게 붙고, 가운데로 군데군데 끊기는 모랫길
  - 막힌 칸: 짙은 흙의 고원과 층진 잿빛 절벽. 마른 나무와 누런 바위는 고원 위에, 덤불은 길에 드문드문
  - 구4 의 낭떠러지와 낭떠러지 사이의 좁은 길: 배치 411 처럼 절벽이 몇 줄 내려가다 어둠에 잠기는 골짜기
걷는 판정·높이는 구4 그대로다.
"""
import importlib.util
import os
from copy import deepcopy

import numpy as np
from scipy import ndimage as nd

import baldk_west as B
import cathedral_scenes as K
import cave_scenes as CS
import road_scenes as R

SCENES = SCENE, = ('J#76',)
TILES, COMP = 493, 494


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('gardenhill_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


G = own('golda_road')
U, V, J = G.U, G.V, G.J

# ---- 타일 번호 ----
SAND = 0x104                                        # 고원의 짙은 흙
ROCK, STONES = CS.block(0xa8, 2, 2, 0, 1), (0xc8, 0xc9)
TREE = B.TREE                                       # 배치 300·411 에 선 마른 나무
# 좌우로 뒤집은 나무를 넣을 번호(그림 없이 번호표만 있던 자리)
MIRROR = dict(zip(TREE.values(), (0x30b, 0x31b, 0x32b, 0x333, 0x33a, 0x33b, 0x34a, 0x34b, 0x35a, 0x35b, 0x367, 0x36a, 0x36b, 0x36c, 0x36d, 0x36e, 0x36f, 0x377, 0x3c6, 0x3d6, 0x3e6)))
FLIP = {(1 - x, y): MIRROR[k] for (x, y), k in TREE.items()}
FILLED = dict(zip(J.RIM, (0x144, 0x145, 0x146, 0x147, 0x154, 0x155, 0x156, 0x157, 0x164, 0x165, 0x166, 0x167)))
VOID = 0x90
FACES = {0: 5, 1: 6, 2: 7, 3: 8, 4: 9}              # 앞면 첫 줄의 열 → 그 아래로 이어지는 벽의 열
SHEER = 2                                           # 어둠에 잠기기 전에 온전히 보이는 벽의 줄 수
LEDGE = {K.RIM[0x67]: (0x194, 0x45), K.RIM[0x77]: (0x1a3, 0x47)}       # 옆이 어둠이 아니라 벽인 길 테두리: 새 번호, 비치는 벽
JOIN = 0x1a4                                        # 골짜기 앞 테두리가 고원 귀로 이어지는 자리: 흙 위에 테두리를 얹은 것
FADE = 5                                            # 어둠에 잠기는 줄 수(0xbb 에서 열여섯씩)

G.TILES, G.CLIMB, G.MOVED, G.GREEN, G.DEAD = TILES, SCENE, {}, TREE, FLIP
U.SCENE, U.TILES, U.COMP, U.SAND, U.ROCK, U.ROCK2, U.STONES = SCENE, TILES, COMP, SAND, ROCK, ROCK, STONES
U.PILE, U.PILE_UNDER = {(dx, dy - 1): k for (dx, dy), k in ROCK.items()}, {}       # 바위는 겹쳐 쌓지 않는다
U.TREES = dict(tree=TREE, mirror=FLIP, brown=TREE, dead=FLIP)
U.TREES['boulder'] = U.PILE
J.TILES, J.SAND, J.ROCK, J.STONE, J.FILLED, J.PEBBLES, J.GREEN, J.DEAD = TILES, SAND, CS.block(0xa8, 2, 2), STONES[0], FILLED, B.PEBBLES, TREE, FLIP


def bare_rim(tile, k, under=None):
    """턱 테두리 k: 테두리 돌만 남기고 안쪽의 고원 흙을 비워 밝은 흙이 비치게 한다. under 를 주면 비운 데를 그 타일로 채운다."""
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
        self.sheet[list(MIRROR.values())] = 0
        for i, k in MIRROR.items():
            self.sheet[k] = self.sheet[i][:, ::-1]

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


class Ledges(G.Tiles):
    """Bare 에 골다산길과 같은 턱을 더하고, 절벽 밑동은 풀 없는 것도 둔다."""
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



class Tiles(Ledges):
    """이 길의 타일셋: Ledges 의 턱과 뒤집은 나무에, 바깥이 어둠인 길 테두리를 더한다."""
    def __init__(self, N):
        super().__init__(N)
        for i, k in V.BRINK.items():
            t = self.sheet
            assert not t[k][..., 3].any()
            solid = t[i][..., 3] > 0
            if i in (K.BACK_W, K.BACK_N, K.BACK_E):
                out = np.logical_and.accumulate(~solid, 0)
            else:
                a = solid if i == K.RIM[0x77] else solid[:, ::-1]
                out = np.logical_and.accumulate(~a, 1)
                out = out if i == K.RIM[0x77] else out[:, ::-1]
            t[k] = t[i]
            t[k][out] = (0, 0, 0, 255)
            if i in LEDGE:
                k, face = LEDGE[i]
                assert not t[k][..., 3].any()
                t[k] = t[i]
                t[k][out] = t[face][out]
        assert not t[JOIN][..., 3].any()
        a = t[K.RIM[0x5a]][..., 3:].astype(float) / 255
        t[JOIN] = np.round(t[U.DIRT + 0x11] * (1 - a) + np.concatenate([t[K.RIM[0x5a]][..., :3], np.full((16, 16, 1), 255)], -1) * a)


# ---- 땅 모양 ----
BOX3 = np.ones((3, 3), bool)
PLUS = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)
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


V.CLIMB, V.TILES, V.COMP, V.SAND, V.Tiles = SCENE, TILES, COMP, SAND, Tiles
V.LOOSE = (0x38, 0x48, 0x58, *STONES)
# 길 한가운데로 나온 막힌 자리에 세울 것과 꺾는 턱, 모랫길이 거쳐 가는 칸(great_valley.py 와 같은 꼴)
V.THINGS = {(6, 9): ((9, 12, 'mirror'), (20, 4, 'boulder'), (8, 5, 'tree')),
            (6, 10): ((27, 6, 'tree'),),
            (7, 8): ((22, 5, 'tree'),),
            (7, 10): ((25, 14, 'boulder'),),
            (9, 7): ((20, 13, 'mirror'), (26, 8, 'mirror'), (9, 12, 'boulder')),
            (9, 8): ((4, 6, 'boulder'), (5, 14, 'mirror'), (22, 5, 'tree'))}
V.TONGUE, V.TURNS = {}, {}
V.VIA = {(6, 8): ((18, 8),),
         (6, 9): ((11, 8),),
         (6, 10): ((15, 11),),
         (7, 8): ((12, 10),),
         (7, 10): ((18, 9),),
         (7, 11): ((8, 5), (10, 10), (12, 12)),
         (8, 8): ((7, 7), (15, 6), (23, 7)),
         (9, 7): ((13, 10),),
         (9, 8): ((15, 7),)}
V.SEEDS = {(6, 8): 15, (6, 9): 20, (6, 10): 18, (7, 8): 19, (7, 10): 3, (7, 11): 19, (8, 8): 10, (9, 7): 0, (9, 8): 14}        # 절벽 굴곡과 물건 자리를 뽑는 씨앗
G.WITHERED, G.CUTS, G.SPARED, G.BOULDERS = (), {(6, 10): ((8, 3, 3),)}, {}, {}
SPARED = {(6, 10): ((10, 2),), (7, 8): ((0, 12),), (8, 8): ((31, 12),)}
V.MOODS = (dict(grass=0.6, turf=1.4, trees=1, up=2, rocks=2, gravel=2, bushes=3, pebbles=0.04),
           dict(grass=0.9, turf=1.2, trees=2, up=2, rocks=1, gravel=2, bushes=4, pebbles=0.03),
           dict(grass=0.4, turf=1.6, trees=1, up=3, rocks=2, gravel=1, bushes=3, pebbles=0.05))
MOODS = {(6, 8): dict(grass=0.6, turf=1.4, trees=1, up=1, rocks=2, gravel=2, bushes=3, pebbles=0.04),
           (6, 9): dict(grass=0.4, turf=1.6, trees=3, up=1, rocks=2, gravel=1, bushes=3, pebbles=0.05),
           (6, 10): dict(grass=0.6, turf=1.4, trees=1, up=2, rocks=2, gravel=2, bushes=3, pebbles=0.04),
           (7, 8): dict(grass=0.9, turf=1.2, trees=4, up=1, rocks=1, gravel=2, bushes=4, pebbles=0.03),
           (7, 10): dict(grass=0.9, turf=1.2, trees=1, up=2, rocks=1, gravel=2, bushes=4, pebbles=0.03),
           (7, 11): dict(grass=0.6, turf=1.4, trees=0, up=1, rocks=2, gravel=2, bushes=3, pebbles=0.04),
           (8, 8): dict(grass=0.4, turf=1.6, trees=0, up=2, rocks=2, gravel=1, bushes=3, pebbles=0.05),
           (9, 7): dict(grass=0.4, turf=1.6, trees=2, up=1, rocks=2, gravel=1, bushes=3, pebbles=0.05),
           (9, 8): dict(grass=0.6, turf=1.4, trees=2, up=1, rocks=2, gravel=2, bushes=3, pebbles=0.04)}
SCREEN = {(9, 7): 4, (6, 8): 11, (7, 8): 2, (8, 8): 18, (9, 8): 8, (6, 9): 6, (6, 10): 9, (7, 10): 10, (7, 11): 5}        # 방이 쓰는 화면
BRINK_ROCKS = {(6, 8): ((13, 2),), (8, 8): ((14, 3),)}        # 골짜기 뒤쪽의 곧은 테두리에 걸치는 바위(왼쪽 아래 칸)
# 골짜기가 들어갈 막힌 칸('#'). 갈 수 있는 칸에 걸친 데는 저절로 빠진다
V.CHASM = {
    11: ('#################',
         '#################',
         '#################',
         '#######',
         '####',
         '####',
         '###',
         '###',
         '##',
         '##',
         '#'),
    18: ('      ##################',
         '      ##################',
         '      ##################',
         '      ##################',
         '      ##################',
         '        ##', '',
         '               ##',
         '             #####',
         '        ##############',
         '        ###############',
         '       ###################',
         '############################',
         '#############################',
         '############################',
         '###########################'),
    2: ('',
        '',
        '',
        '',
        '',
        '',
        '',
        '',
        '',
        '',
        '',
        '                  #######',
        '                 ###############',
        '                  ##############',
        '                   #############',
        '                    ############'),
    6: ('',
        '',
        '                           #####',
        '###                        #####',
        '####                       #####',
        '#####                       ####',
        '#####                        ###',
        '####                         ###',
        '####                          ##',
        '####                          ##',
        '#####                         ##',
        '#####                         ##',
        '###                           ##',
        '',
        '',
        ''),
    4: ('',
        '',
        '###',
        '####',
        '####',
        '####',
        '#####',
        '######',
        '######',
        '#######',
        '#######',
        '######',
        '####',
        '',
        '',
        ''),
    5: ('',
        '',
        '',
        '                              ##',
        '                             ###',
        '                             ###',
        '                             ###',
        '                             ###',
        '                             ###',
        '                             ###',
        '                             ###',
        '                              ##',
        '                              ##',
        '                              ##',
        '                              ##',
        '                              ##'),
    8: ('',) * 9 + ('                      ##',
                    '              ############',
                    '           ################',
                    '          #################',
                    '          ##################',
                    '           #################',
                    '            ################'),
}


def shades(pit, first):
    """골짜기 칸마다 어둠에 잠긴 깊이(0 = 첫 줄, 음수 = 온전한 벽). 바로 옆 열과 한 줄 넘게 벌어지지 않는다."""
    h, w = pit.shape
    dark = np.full((h, w), 99)
    for y in range(h):
        for x in np.nonzero(pit[y])[0]:
            dark[y, x] = -SHEER if first[y, x] else dark[y - 1, x] + 1 if y and pit[y - 1, x] else 99
        free = pit[y] & ~first[y]
        row = dark[y].copy()
        for way in (range(1, w), range(w - 2, -1, -1)):
            for x in way:
                b = x - 1 if way.step > 0 else x + 1
                if free[x] and pit[y, b]:
                    row[x] = max(row[x], min(row[b], FADE) - 1)
        dark[y] = np.where(free & (row > dark[y]), np.minimum(row, dark[y] + 2), dark[y])
    return dark


def deep(abyss):
    """어둠으로 떨어지는 벽을 이 타일셋의 것으로 다시 그린다: 앞면 첫 줄, 온전한 벽 몇 줄, 어둠에 잠기는 줄, 새까만 바닥."""
    dim = {k for row in V.FADE for k in row}

    def f(g, zone, pics):
        # 골짜기가 덧댄 칸의 오른쪽 끝까지 이어지면 그 옆 칸도 보므로, 세 칸을 더 덧대고 맨 끝 칸은 비워서 부른다
        def more(a):
            return np.pad(a, ((0, 0), (0, 3)), mode='edge')

        def ends(a):
            a = more(a)
            a[:, -1] = False
            return a
        big = [more(a) for a in pics]
        pit, cut = (a[:, :-3].copy() for a in abyss(dict(g, go=ends(g['go']), t=ends(g['t'])), ends(zone), big))
        for a, b in zip(pics, big):
            a[:] = b[:, :-3]
        floor, main = pics[:2]
        h, w = pit.shape
        first = pit & (main >= 0x8000)
        dusk = shades(pit, first)
        for y, x in zip(*np.nonzero(first)):
            c = FACES.get((int(main[y, x]) + 0x0c) & 15, 6)
            for n in range(1, h - y):
                if not pit[y + n, x] or first[y + n, x]:
                    break
                dark = dusk[y + n, x]
                if dark < 0 or dark == 0 and c in (6, 8):       # 가운데 열과 그늘진 열은 어둠이 한 줄 늦게 시작한다
                    k = (0x35, 0x45)[(n + 1) % 2] + c - 5 if c < 8 else (0x88, 0x98)[(n + 1) % 2] + c - 8
                elif 0 <= dark < FADE:
                    k = 0xbb + c - 5 + 16 * dark
                else:
                    k = VOID
                floor[y + n, x], main[y + n, x] = k, 1
        assert not (pit & np.isin(main, list(dim))).any()
        for y, x in zip(*np.nonzero(~pit & np.isin(floor, list(dim)))):         # 고원 테두리 밖으로 비치는 벽
            dx, dy = {0x10: (-1, 0), 0x11: (0, -1), 0x12: (1, 0)}[(int(main[y, x]) & 0x7fff) + 0x0c]
            floor[y, x] = floor[y + dy, x + dx]
        for y, x in zip(*np.nonzero(~pit & (main >= 0x8000))):                  # 길 끝과 고원 귀가 만나는 자리
            dx = {0x10: -1, 0x12: 1}.get((int(main[y, x]) & 0x7fff) + 0x0c, 0)
            if dx and 0 <= x + dx < w and pit[y, x + dx] and (floor[y, x] & ~0x33) == U.DIRT:
                k = int(main[y, x + dx])
                floor[y, x] = JOIN if main[y - 1, x] == K.RIM[0x6e] else (k & 0x7fff) + 0x0c if k >= 0x8000 else floor[y, x + dx] if k == 1 else k
        for i, dx in ((K.RIM[0x67], 1), (K.RIM[0x77], -1)):
            on = (main == V.BRINK[i]) & R.shift(pit & (floor != VOID) | first, dx, 0)
            main[on] = LEDGE[i][0]
        top, depth = pics[2:]
        lab, n = nd.label(np.isin(top, list(ROCK.values())) | cut)              # 골짜기에 걸쳐 잘린 바위는 통째로 뺀다
        on = (lab > 0) & np.isin(lab, np.unique(lab[cut]))
        top[on], depth[on] = R.NONE, R.FLAT
        return pit, cut
    return f


V.abyss = deep(V.abyss)


def plain(shape):
    """물린 절벽 밑에 낮은 단 대신 바위와 잔돌이 오게 한다."""
    def f(*a):
        g = shape(*a)
        g['cut'] = [c for c in g['cut'] if c not in [(x + 8, y + 8) for x, y, _ in G.CUTS.get(g['room'], ())]]
        return g
    return f


V.shape = plain(V.shape)


def cleared(mend):
    """모랫길이 끊긴 채면 그 사이를 막은 덤불을 치우고 다시 잇는다."""
    def parts(info):
        return nd.label(info['track'])[1]

    def f(pics, info, rng):
        before = [a.copy() for a in pics], dict(info), deepcopy(rng)
        mend(pics, info, rng)
        best = parts(info)
        lab, n = nd.label(np.isin(before[0][2], V.SHRUB), BOX3)
        for i in range(1, n + 1):
            if best < 2:
                break
            new, note, on = [a.copy() for a in before[0]], dict(before[1]), lab == i
            new[2][on], new[3][on] = R.NONE, R.FLAT
            new[1][on & np.isin(new[1], V.SHRUB)] = 1
            mend(new, note, deepcopy(before[2]))
            if parts(note) < best:
                best = parts(note)
                for a, b in zip(pics, new):
                    a[:] = b
                info.update(note)
    return f


V.mend = cleared(V.mend)


def filled(refine):
    """길과 이어지지 않는 고원 안의 작은 구멍은 메운다."""
    def f(g, *a):
        refine(g, *a)
        lab, _ = nd.label(~g['t'])
        g['t'] = g['t'] | (lab > 0) & ~np.isin(lab, np.unique(lab[g['go']]))
    return f


V.refine = filled(V.refine)


def tiered(layers):
    """고원 위층. 여러 방에 고루 놓이고 아래층 테두리와 바짝 나란한 데가 적은 씨앗을 쓴다."""
    def f(world, rooms, rng):
        high = layers(world, rooms, np.random.default_rng([76, 2]), 400)
        screen = np.zeros(world.shape, bool)
        zone = np.zeros(world.shape, bool)
        for room, (y, x) in rooms.items():
            screen[y:y + 16, x:x + 32] = True
            zone[y:y + 16, x:x + 32] = V.chasm(SCREEN[room])[8:-8, 8:-8]
        high &= ~nd.binary_dilation(zone, np.ones((7, 7), bool))            # 골짜기 옆에는 위층이 없다. 옆방에서도 같은 자리에서 끝난다
        high = R.opened(high, 4, 4)
        far = nd.binary_erosion(world | ~screen, np.ones((1, 7), bool), border_value=1)          # 옆 테두리와 바짝 나란한 데는 물린다
        for y, x in rooms.values():
            box = np.s_[y:y + 16, x:x + 32]
            part = np.pad(high[box] & far[box], 8, mode='edge')
            lab, _ = nd.label(R.opened(part, 3, 3)[8:-8, 8:-8])
            high[box] = (np.bincount(lab.ravel()) >= 12)[lab] & (lab > 0)
        near = nd.distance_transform_edt(~screen, return_indices=True)[1]
        return high[near[0], near[1]]
    return f


V.layers = tiered(V.layers)


def meadow(pics, info, border, rng):
    """배치 300·411 처럼 절벽 밑동을 따라 누런 풀을 한 칸 두르고, 움푹 들어간 데만 도톰하게 채운다. 가운데는 밝은 흙과 굽이치는 모랫길."""
    floor, main, top, _ = pics
    h, w = floor.shape
    pit = info.get('pit', np.zeros((h, w), bool))
    wall = info['wall'] = info['wall'] | pit
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    ground = ~wall & ~((floor & ~0x33) == SAND)
    lift = ground & np.isin(main, (0x38, 0x48, 0x58)) & (top == R.NONE)       # 그늘은 위로 올려 칸을 비운다
    top[lift], main[lift] = main[lift], 1
    main[ground & np.isin(main, TURF_EDGE + TRACK_EDGE)] = 1
    # 두 줄까지의 낮은 턱에는 높은 절벽의 그늘진 모서리를 쓰지 않는다
    front = ground & (main >= 0x40) & (main < 0x70) & (info['n'] > 0) & (info['n'] < 3)
    side = main & 15
    joined = R.shift(front | wall, -1, 0) | R.shift(front, -1, 1)
    black = front & ((side == 3) | (side == 0) & joined)
    main[black] = (main[black] & 0x70) | 1
    free = ground & info['go'] & (main == 1)
    track = winding(ground & ((floor & ~0x33) == U.TRACK), free & ~nd.binary_dilation(~ground, BOX3), rng) & free
    code = np.where(main >= 0x8000, (main & 0x7fff) + 0x0c, main)
    feet = (code >= 0x60) & (code < 0x70) & ~pit
    main[ground & np.isin(main, B.PEBBLES) & (R.noise(rng, h, w, 1.0) > 0.4)] = 1
    pins = ground & (main != 1) & ~feet & ~np.isin(main, B.PEBBLES)
    must = nd.binary_dilation(track, PLUS) | pins
    for way in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        must |= R.shift(pins & ~np.isin(main, [k for k, to in OUTER.items() if way in to]), *way)
    near = nd.distance_transform_edt(~feet)
    nook = nd.uniform_filter((wall & ~pit | feet).astype(float), 5, mode='nearest')     # 절벽으로 둘러싸인 정도
    want = ground & (near + R.noise(rng, h, w, 1.4) * 1.3 < 0.2 + 5.5 * nook) & (near < 4.5) & ~must & ~border
    light = np.pad(want, 8, mode='edge')
    rock, keep = np.pad(~ground | feet, 8, mode='edge'), np.pad(must, 8, mode='edge')
    for turn in range(5):
        light = R.opened(light | rock, 2, 2) & ~rock & ~keep
        n, s, e, west = (R.shift(light | rock, *d) for d in ((0, -1), (0, 1), (1, 0), (-1, 0)))
        light &= ~((e ^ west) & (n ^ s) & (rng.random(light.shape) < 0.6 * (turn < 2)))
    light = R.drop_small(light, 3)[8:-8, 8:-8]
    light = winding(light, ground & ~must & ~feet, rng, ground & ~feet) & ground & ~must & ~feet
    edge = R.ring(np.pad(~(light | feet), 8, mode='edge'), U.TURF_RING, 1)[8:-8, 8:-8]
    floor[ground] = np.where(light, U.TURF, U.DIRT)[ground] + phase[ground]
    main[light & np.isin(main, B.PEBBLES)] = 1
    on = ground & ~light & ~feet & ((main == 1) | np.isin(main, B.PEBBLES) & (edge != 1))
    main[on] = edge[on]
    floor[track] = (U.TRACK + phase)[track]
    trail = R.ring(np.pad(track, 8, mode='edge'), U.TRACK_RING, 1)[8:-8, 8:-8]
    main[track] = trail[track]
    info['track'], info['light'] = track, light


G.meadow = meadow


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


def braced(picture):
    def f(g, q, t2):
        pics, info = picture(g, q, t2)
        for x, y in BRINK_ROCKS.get(g['room'], ()):
            assert not g['go'][8:-8, 8:-8][y - 1:y + 1, x:x + 2].any()
            for (dx, dy), k in U.PILE.items():
                pics[2][y + dy, x + dx], pics[3][y + dy, x + dx] = k, R.FLAT
        return pics, info
    return f


V.picture = braced(V.picture)


def build(M, O, N, out, recs, infos=None):
    lines, report = [], []
    for name, wd in recs:
        got, _ = V.climb(M, O, N, out, wd, infos)
        lines += got
        report.append((name, M.tag(wd[0]), '300', '-', '-', '-', '가든힐산길(gardenhill_road.py): t%d c%d road_J_76' % (TILES, COMP)))
    return lines, report
