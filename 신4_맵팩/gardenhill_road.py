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
import ship_scenes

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
    vivid = c.max(-1) - c.min(-1) > 0.55 * c.max(-1)       # 풀에 섞인 붉은 점까지
    olive = ((c[..., 1] >= c[..., 0] * 0.87) & (c[..., 0] >= 38) | vivid & (c[..., 0] >= 38)) & (np.arange(16)[:, None] > 2)
    olive = nd.binary_closing(np.pad(olive, 2, mode='edge'), np.ones((2, 2), bool))[2:-2, 2:-2]
    lab, _ = nd.label(np.pad(olive, ((0, 1), (0, 0)), constant_values=True), np.ones((3, 3)))
    olive = lab[:-1] == lab[-1, 0]      # 땅에 이어진 것만
    shade = 1 - nd.uniform_filter(c.mean(-1), 3, mode='nearest') / grass
    t[olive] = 0
    t[olive, 3] = (np.clip(shade, 0, 0.75) * 255)[olive]
    return t


J.bare_rim = bare_rim


# 앞면이 안 보이는 단차(남쪽이나 옆이 높은 턱)의 그늘과 테두리를 넣을 빈 번호. 쓰는 것만 차례로 붙인다
DEEP = 118                                          # 가장 짙은 그늘
FREE = iter([*range(0x20c, 0x26c), *range(0x270, 0x280), *(k + i for k in range(0x284, 0x304, 16) for i in range(12)), *range(0x304, 0x30b), *range(0x30c, 0x31b), *range(0x31c, 0x32b)])
# 그늘은 신4 절벽처럼 높은 땅의 왼쪽에만 진다. 두 칸에 걸쳐 오른쪽으로 갈수록 짙다
SHADE = {c: next(FREE) for a, b in ((0, 2), (2, 0), (2, 2)) for c in ((a // 2, a, b // 2, b), (0, a // 2, 0, b // 2))}      # 네 귀(북서, 북동, 남서, 남동)의 짙기
HIDDEN = (K.BACK_W, K.BACK_N, K.BACK_E, K.BACK_IN_W, K.BACK_IN_E, K.RIM[0x77], K.RIM[0x67])
WEST = K.RIM[0x77]                                  # 왼쪽이 낮은 옆 테두리
LIP = {}                                            # (테두리, 바닥 무늬의 자리[, 위 끝과 아래 끝의 그늘]) → 번호
RAISED = {}                                         # (칸, 앞 땅의 번호, 층) → 합성 번호. 위 층에 나무나 덤불이 얹힌 칸은 앞 땅을 합성의 층으로 올린다
FRONT = {}                                          # (바닥, 칸, 위 층, 무엇) → 번호. 뒤의 낮은 땅에 선 인물을 가리는 앞 땅의 그림


def numbered(table, key):
    if key not in table:
        table[key] = next(FREE)
    return table[key]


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

    def comp(self, c):
        rows = self.N.comp(c)
        if c == COMP and RAISED:
            rows = rows.copy()
            for (main, k, layer), i in RAISED.items():
                rows[i] = 0
                rows[i, 0], rows[i, layer] = 0 if main == 1 else main, k
        return rows


def sewn(a, b):
    """위는 a, 아래는 b 인 타일. 두 그림이 가장 비슷한 데를 따라 잇는다."""
    cost = np.abs(a[..., :3].astype(int) - b[..., :3]).sum(-1).astype(float)
    cost[:3] = cost[-4:] = 1e6
    path = cost.copy()
    for x in range(1, 16):
        path[:, x] += np.min([np.pad(path[:, x - 1], 2, constant_values=1e9)[2 + d:18 + d] for d in (-2, -1, 0, 1, 2)], 0)
    cut = [int(path[:, 15].argmin())]
    for x in range(14, -1, -1):
        y = cut[-1]
        cut.append(min(range(max(y - 2, 0), min(y + 3, 16)), key=lambda j: path[j, x]))
    return np.where((np.arange(16)[:, None] < np.array(cut[::-1]))[..., None], a, b)


class Ledges(G.Tiles):
    """Bare 에 골다산길과 같은 턱을 더하고, 절벽 밑동은 풀 없는 것도 둔다."""
    def __init__(self, N):
        super().__init__(Bare(N))
        t = self.sheet
        grass = t[[U.TURF + 16 * j + i for j in range(4) for i in range(4)]][..., :3].mean()
        for i, k in G.SUNK.items():
            t[k] = bare_foot(t[i], grass)
        # 테두리(30) 바로 밑이 밑동(60)이면 벽면이 갑자기 어두워지므로 벽면은 첫 줄(40)의 것을 쓴다
        bare = t[G.SUNK[0x60]][..., 3] < 255
        t[LONE_FOOT] = np.where(bare[..., None], t[0x60], t[0x40])
        for (b, i), k in G.K.UNDER.items():     # 비스듬한 절벽 밑동 아래로 이어진 턱: 밑동의 풀을 비워 턱과 바닥이 비치게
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
        for i, k in CROWN.items():
            assert not t[k][..., 3].any()
            neck = 8 + int((t[i][8:14, :, 3] > 0).sum(1).argmin())        # 돌과 돌 사이의 잘록한 줄
            t[k][neck:] = t[i][neck:]
        for low, k in ((0x50, FACE_ROW), (0x60, FACE_FOOT)):
            for i in range(4):
                assert not t[k + i][..., 3].any()
                t[k + i] = sewn(t[0x40 + i], t[low + i])
        for k, (i, rows, x) in STUBS.items():
            assert not t[k][..., 3].any()
            t[k][rows, x:] = t[i][rows, x:]
        t[HEAD][np.logical_and.accumulate(t[HEAD][..., :3].astype(int).sum(-1) < 330, 1)] = 0         # 돌 왼쪽의 벽 그늘
        assert not t[JOIN][..., 3].any()
        a = t[K.RIM[0x5a]][..., 3:].astype(float) / 255
        t[JOIN] = np.round(t[U.DIRT + 0x11] * (1 - a) + np.concatenate([t[K.RIM[0x5a]][..., :3], np.full((16, 16, 1), 255)], -1) * a)
        yy, xx = np.mgrid[:16, :16]
        for corners, k in SHADE.items():        # 네 귀의 짙기를 고르게 이은 그늘
            nw, ne, sw, se = corners
            u, v = (xx + 0.5) / 16, (yy + 0.5) / 16
            t[k] = 0
            t[k, ..., 3] = np.round(DEEP / 2 * ((nw * (1 - u) + ne * u) * (1 - v) + (sw * (1 - u) + se * u) * v))
        land = {}
        for (i, phase, *ends), k in LIP.items():      # 앞면이 안 보이는 테두리: 돌 바깥은 낮은 쪽 풀밭, 안쪽은 비워 높은 쪽 바닥이 비친다
            stone = t[i][..., 3] > 0
            if i in (K.BACK_W, K.BACK_N, K.BACK_E):
                out = ~np.logical_or.accumulate(stone, 0)
            elif i in (K.RIM[0x77], K.RIM[0x67]):
                a = stone if i == K.RIM[0x77] else stone[:, ::-1]
                edge = nd.median_filter(np.where(a.any(1), a.argmax(1), 3), 3, mode='nearest')
                out = xx < edge[:, None]
                out = (out if i == K.RIM[0x77] else out[:, ::-1]) & ~stone
            else:
                out = np.zeros((16, 16), bool)
            land[k] = ~out
            under = t[U.TURF + phase].astype(float)
            if ends:
                up, down = ends[0]
                under[..., :3] *= 1 - DEEP / 2 / 255 * (up * (1 - (yy[..., None] + 0.5) / 16) + down * (yy[..., None] + 0.5) / 16)
            a = t[i][..., 3:] / 255
            t[k] = np.where(out[..., None], np.dstack([under[..., :3] * (1 - a) + t[i][..., :3] * a, np.full((16, 16), 255)]), t[i])
        for (*pics, what), k in FRONT.items():      # 칸의 그림을 한 장으로 겹친 것. 'land' 는 테두리 바깥의 낮은 땅을 비운다
            c = np.zeros((16, 16, 3))
            for i in pics:
                for i in N.comp(COMP)[i & 0x7fff][:14] if C <= i < R.NONE else (i,):
                    if 0 < i < R.NONE:
                        a = t[i][..., 3:] / 255
                        c = c * (1 - a) + t[i][..., :3] * a
            on = land.get(pics[2], land.get(pics[1])) if what == 'land' else None
            t[k] = np.dstack([np.round(c), np.full((16, 16), 255) if on is None else on * 255])


# ---- 땅 모양 ----
LONE_FOOT = G.K.SHADED[G.K.BACK_N, 'down']            # 한 줄짜리 턱의 왼쪽 앞면(이 길은 턱 옆에 그늘을 두지 않아 SHADED 번호가 빈다)
BOX3 = np.ones((3, 3), bool)
PLUS = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)
C = 0x8000
LEDGE_RIMS = tuple(J.RIM)
TURF_EDGE = [U.TURF_RING + 16 * j + i for j in range(3) for i in range(3)]
TRACK_EDGE = [U.TRACK_RING + 16 * j + i for j in range(3) for i in range(3)]


def fringe(light):
    """풀밭 light 에 닿은 흙 칸의 테두리 타일(1 = 없음). 모서리 타일은 두 변이 다 풀로 차므로 두 쪽이 풀인 칸에만 쓴다."""
    p = np.pad(light, 1, mode='edge')
    n, s, w, e = p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]
    row, col = np.where(n, 0, np.where(s, 2, 1)), np.where(w, 0, np.where(e, 2, 1))
    return np.where(~light & (n | s | w | e), U.TURF_RING + 16 * row + col, 1)


def grow(want, held, never, blocked, land, rng, tries=5000):
    """풀밭의 모양. held = 늘 풀인 칸(절벽과 턱의 밑동), never = 늘 흙인 칸, blocked = 테두리를 그릴 수 없어 풀과 맞닿은 흙이 되면 안 되는 칸, want = 칸마다 풀이 되고 싶은 정도, land = 풀이나 흙이 보이는 칸.

    곧은 가장자리, 한 칸 폭의 띠, 네모난 조각이 줄어들 때만 칸을 바꾼다."""
    h, w = want.shape
    light = (held | (want > 0) & ~never) & land
    L = np.pad(light, 2, mode='edge').tolist()
    land_, held_, never_, blocked_, want_ = (np.pad(a, 2, mode='edge').tolist() for a in (land, held, never, blocked, want))

    def cell(y, x):
        """칸 하나의 벌점."""
        if not land_[y][x]:
            return 0.0
        a = L[y][x]
        near = [(L[y + j][x + i], land_[y + j][x + i]) for j, i in ((-1, 0), (1, 0), (0, -1), (0, 1))]
        unlike = [b != a and g for b, g in near]
        c = -want_[y][x] if a else 0.0
        if a:
            if not held_[y][x]:
                c += 4.0 * (sum(unlike) >= 3) + 3.0 * (unlike[0] and unlike[1] or unlike[2] and unlike[3])
        elif any(unlike):
            c += 60.0 * blocked_[y][x] + 30.0 * (unlike[0] and unlike[1] or unlike[2] and unlike[3])
        # 이 칸에서 끝나는 곧은 가장자리의 길이
        for k, (j, i) in enumerate(((-1, 0), (1, 0), (0, -1), (0, 1))):
            if not unlike[k] or a:
                continue
            dy, dx = (0, 1) if j else (1, 0)
            run = 1
            for m in (1, 2):
                v, u = y - dy * m, x - dx * m
                if not (0 <= v + j < h + 4 and 0 <= u + i < w + 4 and land_[v][u] and land_[v + j][u + i] and not L[v][u] and L[v + j][u + i]):
                    break
                run += 1
            c += (0, 0.4, 1.4, 6.0)[run]
        return c

    def around(y, x):
        return sum(cell(v, u) for v in range(max(y - 3, 2), min(y + 4, h + 2)) for u in range(max(x - 3, 2), min(x + 4, w + 2)))
    spots = [(y + 2, x + 2) for y, x in zip(*np.nonzero(land & ~held & ~never))]
    for turn in range(tries if spots else 0):
        y, x = spots[int(rng.integers(len(spots)))]
        a = L[y][x]
        if all(L[y + j][x + i] == a for j in (-1, 0, 1) for i in (-1, 0, 1)):
            continue
        old = around(y, x)
        L[y][x] = not a
        worse = around(y, x) - old
        if worse > 0 and rng.random() >= np.exp(-worse / (1.6 * (1 - turn / tries) + 0.03)):
            L[y][x] = a
    out = np.array(L)[2:-2, 2:-2] & land
    lab, n = nd.label(out, BOX3)
    for i in range(1, n + 1):
        on = lab == i
        if on.sum() < 5 and not (on & held).any():
            out[on] = False
    return out


RIM_OUT = tuple(C | (k - 0x0c) for k in (0x10, 0x11, 0x12, 0x20, 0x22))       # 돌 바깥으로 바닥이 비치는 고원 테두리
FEET = tuple(C | (k - 0x0c) for k in range(0x60, 0x64))
PLAIN = C | (0x21 - 0x0c)                            # 고원의 빈 칸
DUSK = (0x38, 0x48, 0x58)                            # 절벽 왼쪽 옆의 그늘
# 낮은 턱의 앞면: 절벽은 테두리(3x) 밑이 4x, 5x, 6x 줄인데 턱은 한두 줄이라, 4x 로 시작해 5x·6x 로 끝나는 타일로 줄인다.
# 열은 신4 처럼 테두리에서 밑동까지 같은 것: 왼끝 0, 가운데 1, 오른끝 2, 오른쪽이 한 단 낮아지는 열 3
FACE_ROW, FACE_FOOT = 0x200, 0x204
CROWN = {J.RIM[0x20]: 0x195, J.RIM[0x22]: 0x196}      # 옆 테두리의 맨 위 돌을 벽 밑동 위로 마저 그린 것
SMALL = tuple(v for k, v in J.RIM.items() if k in LEDGE_RIMS)


def ledges(kind, lvl, d, n, wall):
    """cathedral_scenes.ledges 와 같되 벽 밑에서 윗면 없이 시작하는 앞면을 한 줄 내리고, 낮은 턱 옆에는 그늘을 두지 않는다. 네 판을 그 자리에서 고친다."""
    h, w = kind.shape
    # 벽 밑동 바로 밑에서 시작하는 앞면은 윗변이 가려지므로 한 줄 내려 테두리가 보이게 한다. 내릴 데가 없거나 옆 앞면을 내려 같은 줄이 되면 없앤다
    hidden = {(x, y) for x in range(8, w - 8) for y in range(9, h - 9) if kind[y, x] == 1 and d[y, x] == 1 and wall[y - 1, x] and not wall[y, x]}
    for x, y in sorted(hidden):
        e = y
        while e < h - 1 and kind[e, x] == 1 and lvl[e, x] == lvl[y, x]:
            e += 1
        top, rows = lvl[y, x], n[y, x]
        if (kind[e:e + 2, x] == 0).all() and not wall[e:e + 2, x].any() and (lvl[e:e + 2, x] == top - rows).all() and not {(x - 1, y - 1), (x + 1, y - 1)} & hidden:
            kind[y, x], d[y, x], n[y, x] = 0, 0, 0
            s = np.s_[y + 1:e + 1, x]
            kind[s], lvl[s], d[s], n[s] = 1, top, np.arange(1, e - y + 1), e - y
            for u in (x - 1, x + 1):            # 옆의 비스듬한 밑동 밑으로도 잇는다
                if rows == 1 and wall[y, u] and not wall[y + 1:y + 3, u].any() and (kind[y + 1:y + 3, u] == 0).all() and (lvl[y + 1:y + 3, u] < top).all():
                    kind[y + 1, u], lvl[y + 1, u], d[y + 1, u], n[y + 1, u] = 1, top, 1, 1
        else:
            s = np.s_[y:e, x]
            kind[s], lvl[s], d[s], n[s] = 0, lvl[e, x] if kind[e, x] == 0 else top - rows, 0, 0
    for x, y in ROOTS.get(HERE['room'], ()):        # 벽에 닿는 턱의 첫 칸
        y, x = y + 8, x + 8
        kind[y, x], lvl[y, x], d[y, x], n[y, x] = 0, lvl[y, x + 1], 0, 0
        kind[y + 1, x], lvl[y + 1, x], d[y + 1, x], n[y + 1, x] = 1, lvl[y, x + 1], 1, 1
    for x, y, face, high, row, rows in TRACED.get(HERE['room'], ()):
        at = y + 8, x + 8
        kind[at], lvl[at], d[at], n[at] = face, high, row, rows
    return G.K.ledges(kind, lvl, d, n, wall)


def drawn(kind, lvl, d, n, wall):
    main, _ = ledges(kind, lvl, d, n, wall)
    # 더 낮은 땅까지 내려가는 옆 앞면에 닿은 땅은 거기서 끊기므로 옆 테두리로 맺는다
    for dx, k, ins in ((1, 0x67, 0x6f), (-1, 0x77, 0x6e)):
        low = np.zeros_like(lvl)            # 앞면 칸마다 그 밑동이 닿는 땅의 높이
        for y, x in zip(*np.nonzero(kind == 1)):
            low[y, x] = lvl[min(y + n[y, x] - d[y, x] + 1, len(lvl) - 1), x]
        foot = np.where(low < R.shift(lvl, -dx, 0), lvl - d + 1, 99)
        on = (kind == 0) & ~wall & (R.shift(kind, dx, 0) == 1) & ~R.shift(wall, dx, 0) & (R.shift(foot, dx, 0) <= lvl) & (R.shift(lvl, dx, 0) > lvl)
        main[on & np.isin(main, (0, G.K.RIM[ins]))] = G.K.RIM[k]
    return main, np.zeros_like(main)


class Own:
    """cathedral_scenes 와 같되 ledges 와 테두리 이음(JOINS)은 이 길의 것."""
    ledges = staticmethod(drawn)

    @staticmethod
    def join(q, step):
        pass

    def __getattr__(self, name):
        return getattr(G.K, name)


U.K = Own()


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
SHRUBS = {}                      # 곧은 턱 옆 테두리에 걸쳐 둘 덤불(왼쪽 위 칸)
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
    """배치 300·411 처럼 절벽과 턱의 밑동을 따라 누런 풀을 두르고 가운데는 밝은 흙, 그 위로 굽이치는 모랫길. border = 옆방과 맞닿아 흙으로 맺는 칸.

    밑동 타일에는 풀이 붙어 있으므로 밑동 칸은 늘 풀밭이고, 풀밭은 거기서 흙으로 테두리 타일을 거쳐 바뀐다."""
    floor, main, top, depth = pics
    h, w = floor.shape
    pit = info.get('pit', np.zeros((h, w), bool))
    wall = info['wall'] = info['wall'] | pit
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    bed = floor.copy()
    edged = ~np.isin(floor & ~0x33, (U.DIRT, U.SAND, U.TURF, U.TRACK)) | pit     # 어둠이나 벽이 비치는 골짜기 테두리
    plateau = (floor & ~0x33) == U.SAND
    sand = plateau | np.isin(main, (PLAIN,)) | wall & ((floor & ~0x33) == U.TURF)
    lift = np.isin(main, DUSK) & (top == R.NONE)            # 그늘은 위로 올려 칸을 비운다
    top[lift], main[lift] = main[lift], np.where(wall, PLAIN, 1)[lift]
    edges = np.isin(main, TURF_EDGE + TRACK_EDGE + list(B.PEBBLES))
    main[edges] = np.where(wall, PLAIN, 1)[edges]
    inner = wall & (main == PLAIN)                          # 고원 위의 흙
    under = {*G.K.UNDER.values()}
    foot = np.isin(main, FEET) | np.isin(main, (0x60, 0x61, 0x62, 0x63, LONE_FOOT)) | np.isin(main, [k for (b, _), k in G.K.UNDER.items() if b >= 0x60]) | inner & np.isin(top, (0x60, 0x61, 0x62, 0x63, *U.LOW_FACE))
    ground = ~wall & ~plateau
    plain = ground & info.get('plain', np.zeros((h, w), bool))
    foot &= ~plain
    stand = ground & (main >= 0x40) & (main < 0x60) & ((main & 15) < 4)      # 턱의 앞면
    # 두 줄까지의 낮은 턱에는 높은 절벽의 그늘진 모서리(열 3, 옆으로 이어지는 열 0)를 쓰지 않는다: 한 칸만 검게 박혀 보인다
    if 'n' in info:
        front = ground & (main >= 0x40) & (main < 0x70) & ((main & 15) < 4) & (info['n'] > 0) & (info['n'] < 3)
        side = main & 15
        joined = R.shift(front | wall, -1, 0) | R.shift(front, -1, 1)
        single = front & (info['n'] == 1) & (main == 0x60)
        black = front & ((side == 3) | (side == 0) & joined) & ~single
        main[black] = (main[black] & 0x70) | 1
        main[single] = LONE_FOOT
    ledge = ground & np.isin(main, SMALL)
    top[ledge & np.isin(top, (*DUSK, *STONES))] = R.NONE  # 턱의 돌에는 절벽 그늘이나 잔돌을 얹지 않는다
    rim = np.isin(main, (*RIM_OUT, *(k for (b, _), k in G.K.UNDER.items() if b < 0x60)))
    open_ = (main == 1) & ground | inner & ~(np.isin(top, (*range(0x30, 0x60), 0x13, 0x14, 0x23, 0x24)) & ~np.isin(top, DUSK))
    swap = (ledge & ('n' in info) | rim) & (top == R.NONE)  # 테두리를 위 층으로 올리면 그 밑에 풀 테두리를 그릴 수 있는 칸. J#57 의 턱은 brook 이 물가로 바꾸므로 그대로 둔다
    land = (open_ | ledge | rim | foot | ground & ~stand) & ~edged
    # 왼쪽 옆 그늘의 위아래 끝은 비스듬한 조각으로 맺는다
    dusk = np.isin(top, DUSK)
    bare = open_ | ledge | np.isin(main, [C | (k - 0x0c) for k in (0x13, 0x14, 0x23, 0x24)])
    cap = dusk & (top == 0x48) & R.shift(bare & ~dusk, 0, -1) & (yy > 0)
    end = dusk & (top == 0x48) & R.shift(bare & ~dusk, 0, 1) & (yy < h - 1) & ~cap
    top[cap], top[end] = 0x38, 0x58
    # 앞면이 안 보이는 단차: 낮은 쪽은 풀밭, 높은 쪽은 흙으로 두어 높이가 다른 땅으로 보이게 한다
    back = ground & np.isin(main, HIDDEN) & ('n' in info)
    hollow, brow = np.zeros((h, w), bool), np.zeros((h, w), bool)
    for y, x in zip(*np.nonzero(back)):
        around = np.s_[max(y - 1, 0):y + 2, max(x - 1, 0):x + 2]
        flat = ground[around] & (info['kind'][around] == 0)
        hollow[around] |= flat & (info['lvl'][around] < info['lvl'][y, x])
        brow[around] |= flat & (info['lvl'][around] >= info['lvl'][y, x])
    foot |= ground & np.isin(top, (0x60, 0x61, 0x62, 0x63))
    for x, y in TUFTS.get(HERE['room'], ()) if 'n' in info else ():
        foot[y, x] = True
    brow &= ~foot & ~hollow
    foot |= hollow
    # 모랫길은 밑동에서 두 칸 떨어진 데로. 모랫길 테두리와 풀 테두리가 한 칸에 겹치지 않게 풀밭은 모랫길에서 한 칸 뗀다
    old = ground & ((floor & ~0x33) == U.TRACK)
    free = ground & info['go'] & (main == 1)
    low = nd.binary_dilation(foot, PLUS)
    free &= ~low & ~nd.binary_dilation((wall | plateau) & ~pit, BOX3)
    neck = old & info['go'] & (main == 1) & ~low & nd.binary_dilation(pit, BOX3, iterations=2)       # 골짜기 옆의 좁은 목에는 끊지 않고 깐다
    rows = np.minimum(np.minimum(yy, h - 1 - yy), np.minimum(xx, w - 1 - xx))
    # 방이 이어지는 줄에서는 두 방의 모랫길이 같은 세 칸에서 만난다
    seam = (rows < 1) & (((xx < 1) | (xx == w - 1)) & (yy >= 8) & (yy <= 10) | ((yy < 1) | (yy == h - 1)) & (xx >= 15) & (xx <= 17))
    neck = np.where(rows < 1, old & info['go'] & (main == 1) & seam, neck & ~brow)
    free = np.where(rows < 1, neck, free & ~brow & ~nd.binary_dilation(hollow, BOX3) | neck)
    gate = neck
    # 모랫길의 테두리는 모랫길 칸 안에 그리므로 길이 아닌 데를 풀밭과 같은 규칙으로 자라게 한다
    track = ~grow(np.where(old, -2.4, 1.1) + R.noise(rng, h, w, 1.2) * 0.8, ~free, gate, np.zeros((h, w), bool), np.ones((h, w), bool), rng) & free
    lab, n = nd.label(track)
    for i in range(1, n + 1):
        part = lab == i
        if part.sum() < 8 and not (part[0] | part[-1]).any() and not (part[:, 0] | part[:, -1]).any():
            track &= ~part
    near = nd.distance_transform_edt(~foot)
    want = 1.5 - near + R.noise(rng, h, w, 1.3) * 1.3 + 1.6 * (R.noise(rng, h, w, 2.0) > 1.35)
    crest = nd.binary_dilation(wall & ~inner & np.isin(main, [C | (k - 0x0c) for k in (*range(0x10, 0x15), 0x20, 0x22, 0x23, 0x24, 0x30, 0x31, 0x32)]), PLUS)      # 테두리 돌 안쪽은 고원 흙 그림이다
    light, on = np.zeros((h, w), bool), np.zeros((h, w), bool)
    t2 = info['t2'] if 't2' in info else np.zeros((h, w), bool)
    upper = t2 & inner & ~np.isin(top, (*range(0x10, 0x15), 0x20, 0x22, *range(0x23, 0x25), *range(0x30, 0x33)))      # 위층의 안쪽
    brink = nd.binary_dilation(t2 & ~upper, PLUS)
    for part, base, never in ((land & ~inner, U.DIRT, nd.binary_dilation(track, BOX3) | border & (rows < 1) | plain | brow), (land & inner & ~upper, U.SAND, border & (rows < 1) | crest), (land & upper, U.SAND, border & (rows < 1) | brink)):
        held = part & foot
        grass = grow(np.clip(want - (base == U.SAND), -3, 3), held, never & ~held, part & ~open_ & ~swap & ~foot, part, rng)
        soil = np.where(plateau & ~rim & ~ledge, U.SAND, base)
        floor[part] = (np.where(grass, U.TURF, soil) + phase)[part]
        edge = fringe(grass)
        for y, x in zip(*np.nonzero(back & part & ~grass)):      # 단차의 테두리 칸은 높은 쪽의 풀만 본다
            at = np.ix_(np.clip([y - 1, y, y + 1], 0, h - 1), np.clip([x - 1, x, x + 1], 0, w - 1))
            edge[y, x] = fringe(grass[at] & (info['kind'][at] == 0) & (info['lvl'][at] >= info['lvl'][y, x]))[1, 1]
        turn = part & ~grass & (edge != 1)
        main[turn & open_] = edge[turn & open_]
        up = turn & swap
        top[up] = np.where(main >= C, (main & 0x7fff) + 0x0c, main)[up]
        main[up] = edge[up]
        light |= grass
        on |= turn
    for k in np.nonzero(track.any(1))[0]:
        floor[k, track[k]] = (U.TRACK + phase)[k, track[k]]
    trail = R.ring(np.pad(track, 8, mode='edge'), U.TRACK_RING, 1)[8:-8, 8:-8]
    main[track & (main == 1)] = trail[track & (main == 1)]
    floor[edged] = bed[edged]
    # 벽이나 앞면 바로 밑에서 시작하는 옆 테두리는 맨 위 돌이 반으로 잘리므로 위 칸에 나머지를 그린다
    for i, k in CROWN.items():
        side = (main == i) | (top == i)
        over = R.shift(side, 0, 1) & ~side & (top == R.NONE) & (foot | stand | wall & (main >= C)) & ~edged
        top[over], depth[over] = k, R.FLAT
    if back.any():
        sink(floor, main, top, back, light, phase, info, ground)
    for x, y in JOINS.get(HERE['room'], ()) if 'n' in info else ():
        layer = main if top[y, x] in (numbered(LIP, (k, int(phase[y, x]))) for k in HIDDEN[-2:]) else top        # 옆 테두리가 있으면 그 밑에
        layer[y, x] = numbered(LIP, (K.BACK_N, int(phase[y, x])))
    info['track'], info['light'], info['seam'] = track, light, on & ~open_ & ~swap


def sink(floor, main, top, back, light, phase, info, ground):
    """앞면이 안 보이는 테두리 back 을 바깥쪽이 풀밭인 타일로 바꾸고, 왼쪽이 낮은 옆 테두리의 왼쪽에 그늘을 깐다."""
    h, w = back.shape
    lvl, flat = info['lvl'], ground & (info['kind'] == 0)
    side = back & ((top == WEST) | (main == WEST))
    high = info['wall'] | ground & (info['kind'] == 1)
    for y, x in zip(*np.nonzero(back)):
        k = int(top[y, x]) if top[y, x] in HIDDEN else int(main[y, x])
        if k not in HIDDEN:
            continue
        key = k, int(phase[y, x])
        if k == WEST:           # 테두리가 이어지거나 벽에 닿는 끝은 짙게, 모퉁이로 끝나는 데는 옅어지게
            ends = tuple(2 * bool(not 0 <= v < h or side[v, x] or high[v, x]) for v in (y - 1, y + 1))
            if y and x and not flat[y - 1, x - 1]:       # 벽 밑동 바로 밑에서는 옅게 시작한다
                ends = 0, ends[1]
            if any(ends):
                key += ends,
                a, b = ends
                for u, c in ((x - 1, (a // 2, a, b // 2, b)), (x - 2, (0, a // 2, 0, b // 2))):
                    if u < 0 or not flat[y, u] or back[y, u] or lvl[y, u] >= lvl[y, x]:
                        break
                    if top[y, u] == R.NONE:
                        top[y, u] = SHADE[c]
                    elif main[y, u] == 1:
                        main[y, u] = SHADE[c]
        if top[y, x] in HIDDEN or top[y, x] == R.NONE:
            top[y, x] = numbered(LIP, key)
            if main[y, x] == k:
                main[y, x] = 1
        elif main[y, x] == k:                   # 위에 나무나 바위가 걸친 칸
            main[y, x] = numbered(LIP, key)

HERE = {'room': None}                               # 지금 그리는 방
TUFTS = {(6, 10): ((16, 11), (17, 11), (18, 11))}   # 두 단차 사이의 좁은 땅: 풀밭으로 잇는다
# 구4 의 턱 선을 그대로 따라 놓는 칸: (칸, 줄, 앞면인가, 높이, 앞면의 몇째 줄, 앞면의 줄 수). 앞 땅과 뒤 땅이 겹치는 칸은 어느 쪽으로도 그릴 수 있어, 선이 구4 처럼 비스듬해지는 쪽을 고른다
TRACED = {(6, 10): ((10, 9, 0, 5, 0, 0), (18, 9, 0, 6, 0, 0), (19, 8, 0, 6, 0, 0), (20, 8, 0, 6, 0, 0), (21, 9, 0, 6, 0, 0), (22, 8, 0, 6, 0, 0), (18, 10, 0, 6, 0, 0),
                    (18, 11, 1, 6, 1, 2), (18, 12, 1, 6, 2, 2), (18, 13, 0, 5, 0, 0), (19, 11, 0, 6, 0, 0), (19, 12, 0, 6, 0, 0)),
          (6, 9): ((14, 9, 0, 6, 0, 0), (21, 11, 0, 6, 0, 0), (22, 11, 0, 6, 0, 0))}
JOINS = {(6, 9): ((14, 9), (22, 11))}               # 앞면의 밑동 바로 밑에서 높은 땅이 시작하는 칸: 돌 테두리를 이어 준다
ROOTS = {(7, 10): ((13, 4),)}                       # 벽과 턱 사이에 한 칸 남은 높은 땅(왼쪽 끝 칸): 여기까지 턱을 이어 단차가 다 보이게 한다


G.meadow = meadow


def spared(picture):
    def f(g, q, t2):
        HERE['room'] = g['room']
        g['mood'] = MOODS.get(g['room'], g['mood'])
        pics, info = picture(g, q, t2)
        for x, y in SPARED.get(g['room'], ()):
            assert pics[2][y, x] in STONES, (g['room'], x, y)
            pics[2][y, x] = R.NONE
        for x, y in SHRUBS.get(g['room'], ()):
            foot = info['lvl'][y + 1, x:x + 3].max() + 1
            for (dx, dy), k in B.BUSH.items():
                at = y + dy, x + dx
                assert pics[2][at] == R.NONE or pics[2][at] in SMALL, (g['room'], at)
                if pics[2][at] in SMALL:                # 테두리는 덤불 밑에 남긴다
                    pics[1][at] = pics[2][at]
                pics[2][at], pics[3][at] = k, foot + 1 - dy
        return pics, info
    return f


V.picture = spared(V.picture)


def standing(pics):
    """덤불을 바닥에 깔린 그림이 아니라 선 풀로 둔다: 어느 줄에 서도 몸의 아래쪽이 풀에 묻히고, 앞에 선 인물은 가리지 않는다."""
    top, depth = pics[2:]
    on = np.isin(top, V.SHRUB)
    for x in range(top.shape[1]):
        for y in np.nonzero(on[:, x])[0][::-1]:
            if y + 1 < len(on) and on[y + 1, x]:
                if depth[y + 1, x] != R.FLAT:
                    depth[y, x] = depth[y + 1, x] + 1


# 테두리의 돌이 칸 끝에서 잘리는 자리에 얹는 나머지: 새 번호 → (타일, 줄, 왼쪽 칸)
TAIL = {0x20: 0x208, 0x22: 0x209}           # 옆 테두리가 뒤쪽 테두리의 귀에 닿는 자리
STEP, HEAD = 0x20a, 0x20b                   # 절벽 밑동에서 시작하는 내리막 테두리의 윗돌, 내리막 테두리가 오르막 테두리와 만나는 자리
STUBS = {TAIL[0x20]: (J.RIM[0x20], np.s_[:4], 0), TAIL[0x22]: (J.RIM[0x22], np.s_[:4], 0), STEP: (J.RIM[0x23], np.s_[10:], 3), HEAD: (J.RIM[0x30], np.s_[:9], 0)}
SIDES = {}
for _i, _k in ((0x20, K.RIM[0x77]), (0x22, K.RIM[0x67])):
    SIDES |= {J.RIM[_i]: _i, V.BRINK[_k]: _i, LEDGE[_k][0]: _i}


def joined_stones(pics):
    """칸 끝에서 반듯하게 잘리는 테두리 돌의 나머지를 옆 칸에 얹는다."""
    main, top, depth = pics[1:]
    for y, x in np.ndindex(main.shape[0] - 1, main.shape[1]):
        up, at = int(main[y, x]), int(main[y + 1, x])
        if up in SIDES and at in (C | 0x04, C | 0x06):
            k, j = TAIL[SIDES[up]], y + 1
        elif up == J.RIM[0x23] and at == J.RIM[0x24]:
            k, j = HEAD, y + 1
        elif at == J.RIM[0x30] and up in FEET:
            k, j = STEP, y
        else:
            continue
        if top[j, x] == R.NONE:
            top[j, x], depth[j, x] = k, R.FLAT
    back = {n: SIDES[key[0]] for key, n in LIP.items() if key[0] in SIDES}
    for x, y in JOINS.get(HERE['room'], ()):        # 이어 준 테두리의 옆에서 끝나는 옆 테두리
        for u in (x - 1, x + 1):
            side = back.get(int(top[y - 1, u]), back.get(int(main[y - 1, u])))
            if side and top[y, u] == R.NONE:
                top[y, u], depth[y, u] = TAIL[side], R.FLAT


def ledge_faces(pics):
    """턱 앞면의 줄과 열을 신4 차례로 맞춘다."""
    main, top = pics[1:3]
    h, w = main.shape
    kinds = {J.RIM[0x30 + i]: i for i in range(3)}
    rim = np.where(np.isin(top, list(kinds)), top, main)
    for y, x in zip(*np.nonzero(np.isin(rim, list(kinds)))):
        i = kinds[int(rim[y, x])]
        if i == 1 and x + 1 < w and J.RIM[0x23] in (main[y, x + 1], top[y, x + 1]):
            i = 3
        n = y + 1
        while n < h and (0x50 <= main[n, x] < 0x54 or 0x60 <= main[n, x] < 0x64 or main[n, x] == LONE_FOOT) and top[n, x] not in kinds:
            foot = main[n, x] >= 0x60
            main[n, x] = i + (FACE_FOOT if foot else FACE_ROW) if n == y + 1 else i + (0x60 if foot else 0x50)
            n += 1
            if foot:
                break


def braced(picture):
    def f(g, q, t2):
        pics, info = picture(g, q, t2)
        for x, y in BRINK_ROCKS.get(g['room'], ()):
            assert not g['go'][8:-8, 8:-8][y - 1:y + 1, x:x + 2].any()
            for (dx, dy), k in U.PILE.items():
                pics[2][y + dy, x + dx], pics[3][y + dy, x + dx] = k, R.FLAT
        standing(pics)
        ledge_faces(pics)
        joined_stones(pics)
        return pics, info
    return f


V.picture = braced(V.picture)


SPARE_COMP = 1023                                   # 합성표의 빈 줄을 뒤에서부터 쓴다


def stand_behind(O, N, out, wd, lines, infos):
    """높은 땅으로 그린 칸이 그 뒤의 낮은 땅에 선 인물을 가리게 한다. 칸 층에만 그린 땅은 인물 밑에 깔리므로, 가려야 하는 칸은 땅 그림을 그 땅의 높이로 위 층에 한 번 더 얹는다. 보이는 그림은 그대로다."""
    rec, table = O.rec(wd[0]), O.rec(wd[1])
    walk = R.Walk(rec, O.rec(wd[3]))
    comp = N.comp(COMP)
    names = {tuple(map(int, l.split('\t')[2:4])): l.split('\t')[4] for l in lines if l.startswith('room\t')}
    reach = R.room_reach(walk, rec, table)
    decos = {}
    for (scene, room), info in sorted((k, i) for k, i in infos.items() if k[0] == SCENE):
        x0, y0 = info['at']
        name = names.get(room, 'road_' + SCENE.replace('#', '_'))
        path = os.path.join(out, 'deco', name + '.bin')
        if name not in decos:
            decos[name] = path, np.fromfile(path, '<u2').reshape(80, 128, 5)
        cells = decos[name][1]
        need = {}
        for x, y, z in reach[y0 // 16 * 4 + x0 // 32]:
            for k in range(4):                      # 인물은 두 칸 너비, 네 줄 높이
                for u in (x - x0, x - x0 + 1):
                    w = y - k - y0
                    if not (0 <= u < 32 and 0 <= w < 16) or info['wall'][w, u] or info['kind'][w, u]:
                        continue
                    high = int(info['lvl'][w, u])
                    _, _, main, _, deep = cells[y0 + w, x0 + u].tolist()
                    ground = int(walk.v[y0 + w, x0 + u]) & 63
                    now = ground            # 얹힌 나무나 덤불은 성겨서 땅을 대신해 가리지 못한다
                    if deep != R.FLAT and C <= main < R.NONE:
                        now = max(now, ground + max((j for j, i in enumerate(comp[main & 0x7fff][:14]) if i), default=0))
                    if now < z + k <= high:
                        need[w, u] = high
        for (w, u), high in sorted(need.items()):
            cell = cells[y0 + w, x0 + u]
            _, floor, main, top, deep = cell.tolist()
            if deep != R.FLAT:
                assert main < C, (room, u, w)
                key = main, numbered(FRONT, (floor, main, R.NONE, 'land')), high - (int(walk.v[y0 + w, x0 + u]) & 63)
                cell[2] = C | RAISED.setdefault(key, SPARE_COMP - len(RAISED))
                continue
            front = floor, main, top, 'land'
            if top != R.NONE:                       # 위 층을 비우려고 있던 그림은 칸 층으로 내린다
                if main == 1:
                    cell[2] = top
                else:
                    cell[2] = numbered(FRONT, (floor, main, top, 'all'))
            cell[3], cell[4] = numbered(FRONT, front), high
    for path, cells in decos.values():
        cells.tofile(path)


def build(M, O, N, out, recs, infos=None):
    infos = {} if infos is None else infos
    lines, report = [], []
    for name, wd in recs:
        got, _ = V.climb(M, O, N, out, wd, infos)
        stand_behind(O, N, out, wd, got, infos)
        ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
        lines += got
        report.append((name, M.tag(wd[0]), '300', '-', '-', '-', '가든힐산길(gardenhill_road.py): t%d c%d road_J_76' % (TILES, COMP)))
    return lines, report
