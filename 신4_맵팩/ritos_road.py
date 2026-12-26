"""리토스도로(J#51·J#57)를 신4 쥬얼로드(RD06000·RD06100, 배치 288·417, 타일셋 395·합성표 156) 그림으로 만든다.

구4 맵이 골다산길(golda_road.py)과 같아 땅 모양과 층진 고원을 뽑는 규칙을 따로 읽어 들여 이 배치의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 잿빛 흙. 절벽과 턱의 밑동을 따라 누런 풀, 가운데로 군데군데 끊기는 주황 모랫길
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


# 앞면이 안 보이는 단차(남쪽이나 옆이 높은 턱)의 그늘과 테두리를 넣을 번호. 두 배치의 마을 물건 자리라 이 길에서는 안 쓴다
DEEP = 118                                          # 가장 짙은 그늘
FREE = iter([*range(0x204, 0x20f), *range(0x210, 0x21f), *range(0x226, 0x22f), *range(0x230, 0x23f), *range(0x240, 0x24f), *range(0x254, 0x26c),
             *range(0x270, 0x27c), *range(0x280, 0x2b5), *range(0x2b7, 0x2c5), *range(0x2d0, 0x2dc), *range(0x2e0, 0x2ec), *range(0x2f0, 0x30a), *range(0x30c, 0x31b), *range(0x31c, 0x329)])
# 그늘은 신4 절벽처럼 높은 땅의 왼쪽에만 진다. 두 칸에 걸쳐 오른쪽으로 갈수록 짙다
SHADE = {c: next(FREE) for a, b in ((0, 2), (2, 0), (2, 2)) for c in ((a // 2, a, b // 2, b), (0, a // 2, 0, b // 2))}      # 네 귀(북서, 북동, 남서, 남동)의 짙기
HIDDEN = (G.K.BACK_W, G.K.BACK_N, G.K.BACK_E, G.K.BACK_IN_W, G.K.BACK_IN_E, G.K.RIM[0x77], G.K.RIM[0x67])
CORNER = next(FREE)                                 # 비스듬한 밑동의 왼쪽 그늘: 위에서 이어 오는 그늘이 없어 윗변을 옅게 맺은 것
WEST = G.K.RIM[0x77]                                # 왼쪽이 낮은 옆 테두리
BRINK = {(i, 16 * j + k): next(FREE) for i in HIDDEN for j in range(4) for k in range(4)}
BRINK |= {(WEST, 16 * j + k, e): next(FREE) for e in ((0, 2), (2, 0), (2, 2)) for j in range(4) for k in range(4)}      # e = 위 끝과 아래 끝의 그늘
TAIL = {G.K.RIM[0x77]: 0x329, G.K.RIM[0x67]: 0x32a}     # 옆 테두리의 맨 아래 돌이 칸 끝에서 잘리지 않게 아래 칸에 얹는 나머지
RAISED = {}                                         # (칸, 앞 땅의 번호, 층) → 합성 번호. 위 층에 나무나 덤불이 얹힌 칸은 앞 땅을 합성의 층으로 올린다
FRONT = {}                                          # (바닥, 칸, 위 층, 무엇) → 번호. 뒤의 낮은 땅에 선 인물을 가리는 앞 땅의 그림. climb 이 채운다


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

    def comp(self, c):
        rows = self.N.comp(c)
        if c == COMP and RAISED:
            rows = rows.copy()
            for (main, k, layer), i in RAISED.items():
                rows[i] = 0
                rows[i, 0], rows[i, layer] = 0 if main == 1 else main, k
        return rows


class Tiles(G.Tiles):
    """이 길의 타일셋: Bare 에 골다산길과 같은 턱·물·다리를 더하고, 절벽 밑동은 풀 없는 것(물에 서거나 턱이 겹치는 자리)도 둔다."""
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


        yy, xx = np.mgrid[:16, :16]
        for corners, k in SHADE.items():        # 네 귀의 짙기를 고르게 이은 그늘
            nw, ne, sw, se = corners
            u, v = (xx + 0.5) / 16, (yy + 0.5) / 16
            t[k] = 0
            t[k, ..., 3] = np.round(DEEP / 2 * ((nw * (1 - u) + ne * u) * (1 - v) + (sw * (1 - u) + se * u) * v))
        t[CORNER] = t[0x58]
        t[CORNER, ..., 3] = np.round(t[0x58][..., 3] * np.clip(yy / 8, 0, 1))
        land = {}
        for (i, phase, *ends), k in BRINK.items():      # 앞면이 안 보이는 테두리: 돌 바깥은 낮은 쪽 풀밭, 안쪽은 비워 높은 쪽 바닥이 비친다
            stone = t[i][..., 3] > 0
            if i in (G.K.BACK_W, G.K.BACK_N, G.K.BACK_E):
                out = ~np.logical_or.accumulate(stone, 0)
            elif i in (G.K.RIM[0x77], G.K.RIM[0x67]):
                a = stone if i == G.K.RIM[0x77] else stone[:, ::-1]
                edge = nd.median_filter(np.where(a.any(1), a.argmax(1), 3), 3, mode='nearest')
                out = xx < edge[:, None]
                out = (out if i == G.K.RIM[0x77] else out[:, ::-1]) & ~stone
            else:
                out = np.zeros((16, 16), bool)
            land[k] = ~out
            under = t[U.TURF + phase].astype(float)
            if ends:
                up, down = ends[0]
                under[..., :3] *= 1 - DEEP / 2 / 255 * (up * (1 - (yy[..., None] + 0.5) / 16) + down * (yy[..., None] + 0.5) / 16)
            a = t[i][..., 3:] / 255
            t[k] = np.where(out[..., None], np.dstack([under[..., :3] * (1 - a) + t[i][..., :3] * a, np.full((16, 16), 255)]), t[i])
        for i, k in TAIL.items():
            t[k] = t[i]
            t[k][4:] = 0
        for (*pics, what), k in FRONT.items():      # 칸의 그림을 한 장으로 겹친 것. 'land' 는 테두리 바깥의 낮은 땅을 비운다
            c = np.zeros((16, 16, 3))
            for i in pics:
                for i in N.comp(COMP)[i & 0x7fff][:14] if C <= i < R.NONE else (i,):
                    if 0 < i < R.NONE:
                        a = t[i][..., 3:] / 255
                        c = c * (1 - a) + t[i][..., :3] * a
            on = land.get(pics[2], land.get(pics[1])) if what == 'land' else None
            t[k] = np.dstack([np.round(c), np.full((16, 16), 255) if on is None else on * 255])


# ---- 바닥 ----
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
SMALL = tuple(v for k, v in J.RIM.items() if k in LEDGE_RIMS)


def meadow(pics, info, border, rng):
    """배치 417 처럼 절벽과 턱의 밑동을 따라 누런 풀을 두르고 가운데는 잿빛 흙, 그 위로 굽이치는 모랫길. border = 옆방과 맞닿아 흙으로 맺는 칸.

    밑동 타일에는 풀이 붙어 있으므로 밑동 칸은 늘 풀밭이고, 풀밭은 거기서 흙으로 테두리 타일을 거쳐 바뀐다."""
    floor, main, top, depth = pics
    h, w = floor.shape
    wall = info['wall']
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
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
        faces = ground & (main >= 0x40) & (main < 0x70) & ((main & 15) < 4) & (info['n'] > 0)
        side = main & 15
        joined = R.shift(front | wall, -1, 0) | R.shift(front, -1, 1)
        single = front & (info['n'] == 1) & (main == 0x60)
        black = front & ((side == 3) | (side == 0) & joined) & ~single
        main[black] = (main[black] & 0x70) | 1
        main[single] = LONE_FOOT
        # 오른쪽 앞면과 밑동 줄이 같으면 비스듬히 끝내지 않고 곧게 잇는다
        for y, x in zip(*np.nonzero(faces & (main == 0x62) & R.shift(faces & (main >= 0x60), 1, 0))):
            for v in range(y, y - info['n'][y, x], -1):
                if v >= 0 and 0x40 <= main[v, x] < 0x70 and main[v, x] & 15 == 2:
                    main[v, x] -= 1
        # 앞면은 밑동과 같은 옆면으로 잇는다: 비스듬한 어두운 밑동 위에 밝은 앞면을 두면 칸마다 네모로 끊긴다
        low = R.shift(main, 0, 1)
        same = front & R.shift(front, 0, 1) & (info['n'] == 2) & np.isin(low, (0x60, 0x61, 0x62))
        main[same] = 0x40 | (low[same] & 15)
        info['corner'] = ground & (main == 0x60) | single
    ledge = ground & np.isin(main, SMALL)
    rim = np.isin(main, (*RIM_OUT, *(k for (b, _), k in G.K.UNDER.items() if b < 0x60)))
    open_ = (main == 1) & ground | inner & ~(np.isin(top, (*range(0x30, 0x60), 0x13, 0x14, 0x23, 0x24)) & ~np.isin(top, DUSK))
    swap = (ledge & ('n' in info) | rim) & (top == R.NONE)  # 테두리를 위 층으로 올리면 그 밑에 풀 테두리를 그릴 수 있는 칸. J#57 의 턱은 brook 이 물가로 바꾸므로 그대로 둔다
    land = open_ | ledge | rim | foot | ground & ~stand
    # 왼쪽 옆 그늘의 위아래 끝은 비스듬한 조각으로 맺는다
    dusk = np.isin(top, DUSK)
    bare = open_ | ledge | np.isin(main, [C | (k - 0x0c) for k in (0x13, 0x14, 0x23, 0x24)])
    cap = dusk & (top == 0x48) & R.shift(bare & ~dusk, 0, -1) & (yy > 0)
    end = dusk & (top == 0x48) & R.shift(bare & ~dusk, 0, 1) & (yy < h - 1) & ~cap
    top[cap], top[end] = 0x38, 0x58
    top[(top == 0x58) & ~np.isin(R.shift(top, 0, -1), DUSK) & ~np.isin(R.shift(main, 1, 0), (FEET[0], 0x60)) & (yy > 0)] = R.NONE       # 옆에 절벽이 없는 그늘 토막
    foot |= ground & (np.isin(top, DUSK) | np.isin(main, DUSK)) & (yy > 0) & (yy < h - 1) & ~plain        # 그늘은 풀밭에 진다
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
    # 모랫길은 풀밭이 되는 칸에서 두 칸 떨어진 데로. 풀 테두리와 모랫길 테두리가 한 칸에 겹치면 모랫길이 네모로 잘린다
    old = ground & ((floor & ~0x33) == U.TRACK)
    free = ground & info['go'] & (main == 1)
    free &= ~brow & ~nd.binary_dilation(foot, BOX3) & ~nd.binary_dilation(wall | plateau, BOX3)
    rows = np.minimum(np.minimum(yy, h - 1 - yy), np.minimum(xx, w - 1 - xx))
    if 'n' in info:                         # 두 방의 모랫길이 같은 칸에서 만나게 한다
        free &= (rows > 0) | ((yy < 1) | (yy > h - 2)) & np.isin(xx, (15, 16)) | ((xx < 1) | (xx > w - 2)) & np.isin(yy, (9, 10))
    gate = old & free & (rows < 1)
    # 모랫길의 테두리는 모랫길 칸 안에 그리므로 길이 아닌 데를 풀밭과 같은 규칙으로 자라게 한다
    track = ~grow(np.where(old, -2.4, 1.1) + R.noise(rng, h, w, 1.2) * 0.8, ~free, gate, np.zeros((h, w), bool), np.ones((h, w), bool), rng) & free
    lab, n = nd.label(track)
    for i in range(1, n + 1):
        part = lab == i
        if part.sum() < 12 and not (part[0] | part[-1]).any() and not (part[:, 0] | part[:, -1]).any():
            track &= ~part
    near = nd.distance_transform_edt(~foot)
    want = 2.6 - near + R.noise(rng, h, w, 1.3) * 1.3 + 2.2 * (R.noise(rng, h, w, 2.0) > 1.25)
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
    if back.any():
        sink(floor, main, top, back, light, phase, info, ground)
    for x, y in JOINS.get(HERE['room'], ()) if 'n' in info else ():
        layer = main if top[y, x] in (BRINK[k, int(phase[y, x])] for k in HIDDEN[-2:]) else top        # 옆 테두리가 있으면 그 밑에
        layer[y, x] = BRINK[G.K.BACK_N, int(phase[y, x])]
    # 비스듬한 밑동의 왼쪽에는 원본처럼 옅어지는 그늘을 잇는다
    if 'corner' in info:
        at = ground & R.shift(info['corner'], 1, 0) & (top == R.NONE) & (info['kind'] == 0) & (xx < w - 1) & ~back
        top[at] = np.where(np.isin(R.shift(top, 0, -1), DUSK), 0x58, CORNER)[at]
    # 밑동의 바로 밑이 높은 쪽 흙이면 밑동에 붙은 풀이 칸 끝에서 곧게 끊긴다. 풀을 지운 밑동을 풀 테두리 위에 얹는다
    if 'n' in info:
        for y, x in zip(*np.nonzero(ground & np.isin(main, (0x60, 0x61)) & light & (top == R.NONE) & R.shift(back, 0, 1) & (yy < h - 1))):
            light[y, x], floor[y, x], top[y, x], depth[y, x] = False, U.DIRT + phase[y, x], G.SUNK[main[y, x]], R.FLAT
            edge = fringe(light)
            main[y, x] = edge[y, x]
            for v, u in ((y, x - 1), (y, min(x + 1, w - 1)), (y - 1, x)):
                if u >= 0 and v >= 0 and not light[v, u] and main[v, u] in TURF_EDGE:
                    main[v, u] = edge[v, u]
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
            top[y, x] = BRINK[key]
            if main[y, x] == k:
                main[y, x] = 1
        elif main[y, x] == k:                   # 위에 나무나 바위가 걸친 칸
            main[y, x] = BRINK[key]


G.meadow = meadow


# ---- 턱 ----
HERE = {'room': None}                               # 지금 그리는 방
TUFTS = {r: ((16, 11), (17, 11), (18, 11)) for r in ((8, 7), (7, 12))} | {(7, 4): ((17, 3),)}      # 두 단차 사이의 좁은 땅: 풀밭으로 잇는다
# 구4 의 턱 선을 그대로 따라 놓는 칸: (칸, 줄, 앞면인가, 높이, 앞면의 몇째 줄, 앞면의 줄 수). 앞 땅과 뒤 땅이 겹치는 칸은 어느 쪽으로도 그릴 수 있어, 선이 구4 처럼 비스듬해지는 쪽을 고른다
TRACED = {r: ((10, 9, 0, 5, 0, 0), (18, 9, 0, 6, 0, 0), (19, 8, 0, 6, 0, 0), (20, 8, 0, 6, 0, 0), (21, 9, 0, 6, 0, 0), (22, 8, 0, 6, 0, 0), (18, 10, 0, 6, 0, 0), (18, 11, 1, 6, 1, 2), (18, 12, 1, 6, 2, 2),
              (18, 13, 0, 5, 0, 0), (19, 11, 0, 6, 0, 0), (19, 12, 0, 6, 0, 0)) for r in ((8, 7), (7, 12))} | \
         {r: ((14, 9, 0, 6, 0, 0), (21, 11, 0, 6, 0, 0), (22, 11, 0, 6, 0, 0)) for r in ((8, 6), (9, 8), (7, 10), (8, 14))}
JOINS = {r: ((14, 9), (22, 11)) for r in ((8, 6), (9, 8), (7, 10), (8, 14))}         # 앞면의 밑동 바로 밑에서 높은 땅이 시작하는 칸: 돌 테두리를 이어 준다
# 벽과 턱 사이에 한 칸 남은 높은 땅(왼쪽 끝 칸): 여기까지 턱을 이어 단차가 다 보이게 한다
ROOTS = {r: ((13, 4),) for r in ((8, 4), (8, 12), (9, 7))}


def ledges(kind, lvl, d, n, wall):
    """cathedral_scenes.ledges 와 같되 벽 밑에서 윗면 없이 시작하는 앞면을 한 줄 내리고, 네 칸 넘게 곧은 옆 테두리를 꺾고, 낮은 턱 옆에는 그늘을 두지 않는다. 네 판을 그 자리에서 고친다."""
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
    flat = (kind == 0) & ~wall
    for way in (-1, 1):                     # way = 낮은 쪽
        for x in range(9, w - 9):
            y = 8
            while y < h - 8:
                e = y
                while e < h - 8 and flat[e, x] and flat[e, x + way] and lvl[e, x + way] < lvl[e, x]:
                    e += 1
                if e - y > 3:
                    s = max(y + 2, e - 3)
                    high, low = lvl[s, x], lvl[s, x + way]
                    if (lvl[s:e, x - way] == high).all() and flat[s:e, x - way].all() and (lvl[s:e, x + way] == low).all() and high - low == 1:
                        lvl[s + 1:e, x] = low
                        kind[s, x], d[s, x], n[s, x] = 1, 1, 1
                        flat[s, x] = False
                y = max(e, y) + 1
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


def notched(shape):
    """화면 맨 위의 절벽은 옆방과 맞닿아 다듬지 못한다. NOTCHES 의 (왼쪽 칸, 너비)만 한 줄 물려 곧은 앞면을 끊는다."""
    def f(q, go, body, high, room, where, seed):
        g = shape(q, go, body, high, room, where, seed)
        for x, wide in NOTCHES.get(room, ()):
            at = np.s_[:, x + 8:x + 8 + wide]
            low = np.logical_and.accumulate(g['t'][at], 0).sum(0) - 1       # 화면 위에서 이어진 고원의 맨 아랫줄
            assert (low == low[0]).all() and low[0] > 4, (room, x, low - 8)
            g['t'][low[0], x + 8:x + 8 + wide] = False
        return g
    return f


V.shape = notched(V.shape)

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
NOTCHES = {(8, 7): ((8, 3),), (7, 12): ((9, 3),), (8, 13): ((10, 2),)}
# 곧은 옆 테두리에 걸쳐 둘 덤불(왼쪽 위 칸)
SHRUBS = {(8, 9): ((15, 12),)}
G.WITHERED, G.CUTS, G.SPARED, G.BOULDERS = (), {}, {}, {}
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
        HERE['room'] = g['room']
        g['mood'] = MOODS.get(g['room'], g['mood'])
        pics, info = picture(g, q, t2)
        for x, y in SPARED.get(g['room'], ()):
            assert pics[2][y, x] in STONES, (g['room'], x, y)
            pics[2][y, x] = R.NONE
        side = {k: key[0] for key, k in BRINK.items() if key[0] in TAIL}
        for x, y in JOINS.get(g['room'], ()):       # 이어 준 테두리의 옆에서 끝나는 옆 테두리
            for u in (x - 1, x + 1):
                i = side.get(int(pics[2][y - 1, u]), side.get(int(pics[1][y - 1, u])))
                if i and pics[2][y, u] == R.NONE:
                    pics[2][y, u], pics[3][y, u] = TAIL[i], R.FLAT
        for x, y in SHRUBS.get(g['room'], ()):
            for (dx, dy), k in B.BUSH.items():
                at = y + dy, x + dx
                if pics[2][at] in BRINK.values():       # 테두리는 덤불 밑에 남긴다
                    pics[1][at] = int(pics[2][at])
                elif pics[2][at] in (0x20, 0x22):
                    pics[1][at] = C | (int(pics[2][at]) - 0x0c)
                pics[2][at], pics[3][at] = k, info['lvl'][y + 1, x + dx] + 2 - dy      # 선 풀
        return pics, info
    return f


V.picture = spared(V.picture)


SPARE_COMP = 1023                                   # 합성표의 빈 줄을 뒤에서부터 쓴다


def stand_behind(O, N, out, wd, lines, infos):
    """높은 땅으로 그린 칸이 그 뒤의 낮은 땅에 선 인물을 가리게 한다. 칸 층에만 그린 땅은 인물 밑에 깔리므로, 가려야 하는 칸은 땅 그림을 그 땅의 높이로 위 층에 한 번 더 얹는다. 보이는 그림은 그대로다."""
    rec, table = O.rec(wd[0]), O.rec(wd[1])
    walk = R.Walk(rec, O.rec(wd[3]))
    comp = N.comp(COMP)
    names = {tuple(map(int, l.split('\t')[2:4])): l.split('\t')[4] for l in lines if l.startswith('room\t')}
    reach = R.room_reach(walk, rec, table)
    decos = {}
    for (scene, room), info in sorted((k, i) for k, i in infos.items() if k[0] == CLIMB):
        x0, y0 = info['at']
        name = names.get(room, 'road_' + CLIMB.replace('#', '_'))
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
                key = main, tile_of((floor, main, R.NONE, 'land')), high - (int(walk.v[y0 + w, x0 + u]) & 63)
                cell[2] = C | RAISED.setdefault(key, SPARE_COMP - len(RAISED))
                continue
            front = floor, main, top, 'land'
            if top != R.NONE:                       # 위 층을 비우려고 있던 그림은 칸 층으로 내린다
                if main == 1:
                    cell[2] = top
                else:
                    cell[2] = tile_of((floor, main, top, 'all'))
            cell[3], cell[4] = tile_of(front), high
    for path, cells in decos.values():
        cells.tofile(path)


def tile_of(key):
    if key not in FRONT:
        FRONT[key] = next(FREE)
    return FRONT[key]


def climb(M, O, N, out, wd, infos=None):
    infos = {} if infos is None else infos
    lines, _ = V.climb(M, O, N, out, wd, infos)
    stand_behind(O, N, out, wd, lines, infos)
    ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines, [(CLIMB, M.tag(wd[0]), '288', '-', '-', '-', '리토스도로(ritos_road.py): t%d c%d road_J_51' % (TILES, COMP))]


# ---- J#57 ----
THINGS = (('green', 13, 24), ('dead', 7, 27))
BOULDERS = (24, 16), (0, 16)                         # 고원의 곧은 테두리에 걸치는 바위(왼쪽 아래 칸)
LONE = 7, 27
LOOSE = 1, 14                                        # 물에 선 절벽에 걸쳐 치울 바위
SEED = 27
SHORE = 20                                           # 물가의 흙이 끝나는 줄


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
    info['plain'] = np.zeros((h, w), bool)      # 물가에는 풀을 두지 않는다: 테두리 돌 바로 옆에서 네모나게 끊긴다
    info['plain'][G.BROOK_ROWS.start:SHORE] = True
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
