"""지지키산길(J#50·J#58)을 신4 지지키산길(RD05000·RD05100, 배치 286·407) 그림으로 만든다.

J#50 은 카테드랄 앞길(cathedral_scenes.py)과 구4 맵이 같아 걷는 칸·높이·벽 굴곡을 뽑는 함수를 그대로 쓰고, 그림은 이곳 신4 규칙을 따른다.
  - 갈 수 있는 칸: 풀밭. 절벽 밑에는 밝은 풀, 가운데로 흙길
  - 막힌 칸: 모래빛 고원과 돌 테두리 절벽, 넓은 곳은 한 층 더. 고원 위에는 밝은 풀과 나무
  - 고원이 안 들어가는 막힌 칸: 나무와 바위. 덤불은 지나다니는 칸에만 둔다
  - 바닥 높이가 바뀌는 자리: 절벽과 같은 돌 테두리와 앞면으로 구4 의 단 수만큼 턱을 그린다
J#58 은 여섯 높이의 비탈을 오르내리는 한 화면이다. 턱이 높아 뒤로 들어간 인물은 구4 처럼 앞쪽 땅에 가린다.
걷는 판정·높이는 구4 그대로다.
"""
import os
from collections import defaultdict

import numpy as np
from scipy import ndimage as nd

import baldk_west as B
import cathedral_scenes as K
import cave_scenes as CS
import road_scenes as R
import ship_scenes
from cathedral_scenes import FACE, TOP, moved
from road_scenes import FLAT, H, KEEP_OLD, NONE, W, pad, ring, same_outside, shift

SCENES, TILES, COMP = ('J#50', 'J#58'), 488, 156
# 바닥 4×4 무늬의 첫 타일: 풀, 밝은 풀, 흙길, 고원
GRASS, LIGHT, TRACK, SAND = 0xc0, 0xc4, 0x84, 0x100
LIGHT_RING, TRACK_RING = 0xd8, 0x08
C = 0x8000
# 길 위 턱의 테두리: 절벽 테두리에서 고원 흙을 비운 것(신4 번호 → 빈 번호)
RIM = {0x30: 0x378, 0x31: 0x379, 0x32: 0x388, 0x20: 0x398, 0x22: 0x3a0, 0x23: 0x3b8, 0x24: 0x3ba,
       0x10: 0x381, 0x11: 0x382, 0x12: 0x383, 0x13: 0x3b0, 0x14: 0x3b1}
# cathedral_scenes.ledges 가 주는 번호 → 이 타일셋의 번호. 앞면은 절벽의 첫 줄·둘째 줄·밑동을 단 수대로 쓴다
# 옆 테두리·뒤쪽 테두리의 한쪽 반: 다른 테두리에 부딪혀 끝나는 자리에서 그 밑으로 이어 붙인다
STUB = {(0x20, 'U'): 0x3bb, (0x22, 'U'): 0x3bc, (0x11, 'L'): 0x3c3, (0x11, 'R'): 0x3d3}
# 뒤에 선 인물을 가리는 테두리: 안쪽을 풀로 채운 것
FILLED = dict(zip(RIM, (0x174, 0x179, 0x17a, 0x17c, 0x183, 0x184, 0x193, 0x194, 0x1a3, 0x1a4, 0x1b3, 0x1b4)))
K_RIM = {K.RIM[a]: RIM[b] for a, b in ((0x5a, 0x30), (0x5b, 0x31), (0x3a, 0x32), (0x77, 0x20), (0x67, 0x22), (0x6e, 0x23), (0x6f, 0x24))}
K_RIM |= {a: RIM[b] for a, b in zip((K.BACK_W, K.BACK_N, K.BACK_E, K.BACK_IN_W, K.BACK_IN_E), (0x10, 0x11, 0x12, 0x13, 0x14))}
SIDE = {0x6a: 0, 0x6b: 1, 0x4a: 2, 0x2b: 3}
SIDE |= {K.UPPER[k]: v for k, v in SIDE.items()}

ROCK = CS.block(0x177, 2, 2, 0, 1)                      # 기준은 왼쪽 위 칸
STONE = 0x197
PEBBLES = (2, 3, 4)
DEAD = {(x - 1, y): k for (x, y), k in CS.DEAD_TREE.items()}    # 기준은 밑동 왼쪽 아래 칸
GREEN = {(x - 1, y - 6): 0x201 + 16 * y + x for y, xs in enumerate(((2, 3), range(5), range(5), range(5), range(4), range(4), range(4))) for x in xs}      # 배치 286·407
FOOT = B.TREE_FOOT

# J#58: 드나드는 자리, 흙길이 지나는 두 끝(칸 x, y), 구4 나무·그루터기 자리의 물건(나무는 밑동 왼쪽 아래, 바위는 왼쪽 위)
SLOPE_DOORS, SLOPE_ENDS = ((30, 23), (0, 7)), ((0, 6), (31, 22))
SLOPE_THINGS = (('dead', 6, 13), ('green', 18, 20), ('green', 9, 28), ('dead', 21, 27), ('rock', 21, 15), ('bush', 20, 27))
# 단단한 높이가 땅이 아니라 나무·그루터기·덤불·앞쪽 절벽의 것인 구역(x0, y0, x1, y1)
TRUNKS = ((11, 26, 14, 30), (0, 26, 3, 30), (26, 11, 29, 14), (6, 9, 8, 14), (18, 16, 20, 21), (9, 24, 11, 29), (21, 23, 23, 28), (21, 15, 23, 17), (13, 0, 15, 2), (27, 3, 30, 5), (12, 18, 13, 19))


# 테두리마다 돌이 덮는 안쪽 경계: 지나는 점들과 남기는 쪽(그 선보다 아래 'D', 위 'U', 왼쪽 'L', 오른쪽 'R')
INSIDE = {0x31: ('D', ((0, 5), (4, 4), (8, 6), (12, 4), (15, 5))), 0x30: ('D', ((0, -9), (9, -9), (11, 0), (13, 4), (15, 5))), 0x32: ('D', ((0, 5), (2, 4), (4, 0), (6, -9), (15, -9))),
          0x23: ('D', ((0, 5), (4, 6), (8, 9), (11, 15), (12, 30), (15, 30))), 0x24: ('D', ((0, 30), (3, 30), (4, 15), (7, 9), (11, 6), (15, 5))),
          0x11: ('U', ((0, 10), (4, 11), (8, 10), (12, 11), (15, 10))), 0x10: ('U', ((0, 30), (10, 30), (11, 15), (13, 11), (15, 10))), 0x12: ('U', ((0, 10), (2, 11), (4, 15), (5, 30), (15, 30))),
          0x13: ('U', ((0, 10), (5, 12), (9, 10), (11, 5), (12, -9), (15, -9))), 0x14: ('U', ((0, -9), (3, -9), (4, 5), (6, 10), (10, 12), (15, 10))),
          0x20: ('L', ((0, 11), (4, 11), (8, 12), (12, 11), (15, 11))), 0x22: ('R', ((0, 4), (4, 4), (8, 3), (12, 4), (15, 4)))}


def bare_rim(tile, k, under=None):
    """턱 테두리 k: 테두리 돌 안쪽의 고원 흙을 비워 바닥이 비치게 한다. under 를 주면 비운 데를 그 타일로 채운다."""
    t = tile.copy()
    yy, xx = np.mgrid[:16, :16]
    way, line = INSIDE[k]
    at = np.interp(np.arange(16), *zip(*line))
    over = {'D': at[None] - yy, 'U': yy - at[None], 'L': xx - at[:, None], 'R': at[:, None] - xx}[way]
    stone = np.clip(1 - over / 2, 0, 1)
    if under is None:
        t[..., 3] = t[..., 3] * stone
    else:
        a = (stone * t[..., 3] / 255)[..., None]
        inner = over > 0
        t[inner] = np.concatenate([t[..., :3] * a + under[..., :3] * (1 - a), np.full((16, 16, 1), 255)], -1)[inner]
    return t


class Tiles:
    """N 과 같되 타일셋 TILES 의 빈 번호에 턱 테두리를 넣어 준다."""
    def __init__(self, N):
        self.N, self.sheet = N, N.tiles(TILES).copy()
        assert not any(self.sheet[k][..., 3].any() for k in (*RIM.values(), *STUB.values(), *FILLED.values()))
        for i, k in RIM.items():
            self.sheet[k] = bare_rim(self.sheet[i], i)
            self.sheet[FILLED[i]] = bare_rim(self.sheet[i], i, self.sheet[GRASS + 0x11])
        for (i, way), k in STUB.items():
            self.sheet[k] = self.sheet[RIM[i]]
            self.sheet[k][{'U': np.s_[9:, :, 3], 'L': np.s_[:, 10:, 3], 'R': np.s_[:, :6, 3]}[way]] = 0

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def rough(a, rng):
    """바닥 무늬 a 의 곧은 변을 군데군데 내밀고 모난 귀를 깎는다. 두 칸보다 가는 데는 남기지 않는다."""
    plus = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)
    a = R.opened(a | nd.binary_dilation(a, plus) & (R.noise(rng, *a.shape, 1.1) > 0.7), 2, 2)
    n, s, e, w = (shift(a, *d) for d in ((0, -1), (0, 1), (1, 0), (-1, 0)))
    return R.opened(a & ~((e ^ w) & (n ^ s) & (rng.random(a.shape) < 0.5)), 2, 2)


def bitten(a, rng):
    """무늬 a 의 가장자리를 군데군데 먹어 들어가게 한다."""
    return a & ~(nd.binary_dilation(~a, np.ones((3, 3), bool)) & (R.noise(rng, *a.shape, 1.2) > 0.6))


def ledge_tiles(step, d, n):
    out = np.zeros(step.shape, int)
    for y, x in zip(*np.nonzero(step)):
        k = int(step[y, x])
        row = 0x60 if d[y, x] == n[y, x] else 0x40 if d[y, x] == 1 and n[y, x] > 2 else 0x50
        out[y, x] = row + SIDE[k] if k in SIDE else K_RIM[k]
    return out


def paint(go, body, low, high, cell, sides, ends, rng, joins={}, things=(), low_road=99, fade=(), terrace=None, q=None):
    """한 화면의 (바닥, 칸, 위, 위 깊이)와 검사용 값. high = 보이는 땅의 높이, cell = 구4 칸 높이, low = 칸에 겹치는 인물의 가장 낮은 높이.
    ends = 흙길이 나드는 칸 (y, x), low_road = 흙길이 다니는 가장 높은 땅, fade = 화면 끝에 닿기 전에 흙길이 풀밭으로 사라지는 변."""
    screen = np.pad(np.ones(go.shape, bool), 8)
    go, body, low, cell = pad(go), pad(body), pad(low), pad(cell)
    h, w = go.shape
    kind, lvl, d, n = K.levels(go, pad(high))
    K.fill_levels(kind, lvl, d, n)
    tall = ~go & ((pad(high) > lvl) | (pad(high) < 4))
    by_step = tall & nd.binary_dilation(kind == FACE, np.ones((7, 7), bool))
    kind[tall], d[tall], n[tall] = TOP, 0, 0
    # 북쪽이 낮은 높은 땅은 한 줄 위부터 밟고 서므로 테두리도 그 줄에 온다
    climb = (kind == TOP) & (shift(kind, 0, 1) == TOP) & (shift(lvl, 0, 1) > lvl) & (shift(kind, 0, -1) == TOP) & ~tall & ~shift(tall, 0, 1)
    high_now = np.where(climb, shift(lvl, 0, 1), lvl)
    climb &= (shift(high_now, 1, 0) >= high_now) | (shift(high_now, -1, 0) >= high_now)
    lvl[climb] = shift(lvl, 0, 1)[climb]
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    no = ~go
    own = np.zeros((h, w), bool)            # 정해 둔 물건의 자리에는 절벽을 두지 않는다
    for what, x, y in things:
        own[y + 7:y + 9 + (low_road < 99), x + 8:x + 10] = True
    # 나무가 설 자리: 길가의 막힌 칸을 조금 파낸다
    nook, near_go = np.zeros((h, w), bool), nd.binary_dilation(go, np.ones((3, 3), bool))
    picks = [(x, y) for y in range(14, h - 9) for x in range(10, w - 12)]
    rng.shuffle(picks)
    got = []
    for x, y in picks:
        foot = (slice(y - 1, y + 1), slice(x, x + 2))
        if len(got) < 3 and no[foot].all() and not by_step[foot].any() and near_go[foot].sum() >= 2 and go[y - 4:y - 1, x - 1:x + 3].sum() >= 9 and all(abs(x - a) + abs(y - b) > 8 for a, b in got):
            nook[foot] = True
            got.append((x, y))
    fixed = np.zeros((h, w), bool)
    for side in sides:
        fixed[{'L': (slice(None), slice(8, 9)), 'R': (slice(None), slice(w - 9, w - 8)), 'U': (slice(8, 9),), 'D': (slice(h - 9, h - 8),)}[side]] = True
    t = K.ragged(B.high_ground(no & ~nook & ~own & ~K.joint(no, go, joins), 4), no, fixed, rng, near=0.8, tall=by_step)
    rim, face = R.rims(t), B.faces(t)
    wall = t | (face > 0)
    rest = no & ~wall & screen
    K.trace(q, kind, lvl, d, n)
    step, dark = K.ledges(kind, lvl, d, n, wall | tall)
    K.join(q, step)
    step = np.where(wall, 0, ledge_tiles(step, d, n))
    # 뒤쪽 낮은 땅에 선 인물을 가려야 하는 칸: 보이는 땅이 구4 칸 높이보다 높다
    front = np.where(kind == FACE, lvl - d + 1, lvl)
    cover = ~wall & (front > cell) & (low <= front)
    crest = nd.binary_dilation(step > 0, np.ones((3, 3), bool))
    far = nd.distance_transform_cdt(~wall, 'chessboard')
    seam, gate = np.zeros((h, w), bool), np.zeros((h, w), bool)
    ends = [(y + 8, x + 8) for y, x in ends]
    for y, x in ends:
        seam |= abs(yy - y) < 3 if y in (8, h - 9) else abs(xx - x) < 4
        gate |= abs(yy - y) + abs(xx - x) < 5
    if h > 40:
        seam[:] = False
    bare = ~wall & go & (step == 0) & ~cover & (lvl <= low_road)
    plain = bare if low_road < 99 else nd.binary_erosion(bare, np.ones((3, 3), bool), border_value=1)
    track = K.route(plain, bare, ends, gate, rng)
    if low_road < 99:           # 턱 사이가 좁아 가늘게 끊긴 길을 두 칸 너비로
        track = nd.binary_dilation(track, np.ones((2, 3), bool)) & bare
    for s in fade:
        track[{'U': slice(0, 12), 'D': slice(h - 12, h)}[s]] = False
    broad = R.opened(track, 3, 3)       # 넓은 데만 가장자리를 먹인다
    track &= ~broad | bitten(track, rng)
    ends_in = gate & track
    track = same_outside(R.drop_small(R.opened(rough(track, rng) | ends_in, 2, 2), 6)) & bare
    # 절벽과 턱 밑은 밝은 풀, 나머지는 풀
    under_ledge = (kind == TOP) & ~wall & (shift(kind, 0, -1) == FACE)
    light = (far + R.noise(rng, h, w, 1.4) * 1.1 < 1.7) & ~wall | nd.binary_dilation(under_ledge, np.ones((2, 3), bool)) & (R.noise(rng, h, w, 1.2) > 0.2)
    light |= R.noise(rng, h, w, 1.8) > 1.7
    light = R.drop_small(rough(bitten(light, rng), rng), 8)
    keep = wall | seam | nd.binary_dilation(track, np.ones((3, 3), bool)) | cover | (step > 0)
    grass = same_outside(R.opened(keep | ~light, 2, 2)) | keep
    floor = np.where(track, TRACK, np.where(grass, GRASS, LIGHT)) + phase
    main = np.where(track, ring(track, TRACK_RING, 1), np.where(grass, ring(grass, LIGHT_RING, 1), 1))
    main = np.where(cover, 1, main)
    main = np.where(step > 0, step, main)
    top, depth = np.full((h, w), NONE), np.full((h, w), FLAT)

    def shade(shadow, where):
        """왼쪽 옆의 그늘: 칸이 비었으면 칸에, 아니면 위에."""
        on = (shadow > 0) & where
        main[on & (main == 1)] = shadow[on & (main == 1)]
        over = on & (main != shadow) & (top == NONE)
        top[over] = shadow[over]
    shade(R.shadows(t)[0], ~wall)
    shade(np.where(top == NONE, dark, 0), ~wall & (kind == TOP))
    main = np.where(rim > 0, C | (rim - 0x0c), main)
    main = np.where(face > 0, C | (face - 0x0c), main)
    inner = rim == 0x21
    floor = np.where((rim >= 0x13) & ~np.isin(rim, (0x10, 0x11, 0x12)), SAND + phase, floor)
    # 고원 위: 같은 절벽 한 층 더. 옆방과 맞닿는 변에는 두지 않는다
    deep = np.logical_and.reduce([shift(t, dx, dy) for dx in range(-1, 2) for dy in range(-1, 2)]) & ~seam
    deep &= moved(deep, 4) & moved(deep, 5)      # 위층 앞면 밑에 풀이 붙을 두 줄을 남긴다
    t2 = B.high_ground(deep & same_outside(R.noise(rng, h, w, 1.8) > -0.8), 6)
    if t2.any():
        t2 = K.ragged(t2, t2, np.zeros((h, w), bool), rng, 500, 0.8)
    t2 = B.high_ground((t2 | ~R.opened(~t2, 1, 3)) & deep | t2 | (B.faces(t2) > 0), 6) if t2.any() else t2      # 세 칸보다 좁은 틈은 메운다
    if terrace:
        y0, ends2 = terrace
        rows = [y for y in range(h) if y0 <= y - 8 < y0 + len(ends2) or y0 == 0 and y < 8 or y0 + len(ends2) == 16 and y >= 24]
        t2 = np.zeros((h, w), bool)
        for y in rows:
            t2[y, :9 + ends2[min(max(y - 8 - y0, 0), len(ends2) - 1)]] = True
    else:
        t2 = K.seen(t2, screen, 3)
        lab, k = nd.label(t2 & screen)      # 네모난 토막은 두지 않는다
        for i, box in enumerate(nd.find_objects(lab), 1):
            if (lab[box] == i).mean() > 0.8:
                t2 &= ~nd.binary_propagation(lab == i, mask=t2)
    r2, f2 = R.rims(t2), B.faces(t2)
    second = np.where(r2 > 0, r2, f2)
    has2 = (second > 0) & (second != 0x21)
    flat = inner & (second == 0)
    near2 = nd.binary_dilation(f2 > 0, np.ones((3, 3), bool)) | moved(f2 > 0, -2)
    core = nd.binary_erosion(inner, np.ones((3, 3), bool), border_value=1)      # 테두리 칸에 닿으면 풀이 칸 모양으로 잘린다
    turf = R.opened(core & ~seam & (near2 & (R.noise(rng, h, w, 1.2) > -0.5) | (f2 >= 0x60) | (R.noise(rng, h, w, 1.6) > 1.0)), 2, 2)
    turf = R.drop_small(rough(bitten(turf, rng), rng), 8)
    turf |= core & (moved(f2 >= 0x60, -1) | moved(f2 >= 0x60, -2) & (R.noise(rng, h, w, 1.0) > -0.3))
    floor = np.where(turf & (flat | (f2 >= 0x60)), LIGHT + phase, floor)
    main = np.where(flat & ~turf, ring(~turf, LIGHT_RING, 0x8015), main)
    shade(R.shadows(t2)[0], flat)
    top = np.where(has2, second, top)
    free = ~has2 & ((top == NONE) | ~wall) & ~cover

    def put(cells, x, y, foot=None):
        """foot = 땅에 닿는 줄(그 위는 인물이 뒤로 지나감), None = 깔린 것."""
        base = min(y + (foot or 0), h - 1), min(max(x, 0), w - 1)
        for (dx, dy), k in cells.items():
            i, j = x + dx, y + dy
            if 0 <= i < w and 0 <= j < h:
                top[j, i] = k
                depth[j, i] = FLAT
                if foot is not None and not main[j, i] & C:
                    depth[j, i] = lvl[base] + min(1 + foot - dy, 5)
                free[j, i] = False
    trees = []
    steps = (step > 0) & ~wall
    rest &= ~steps | (kind == TOP)

    def tree(cells, x, y):
        """밑동 왼쪽 아래 칸이 (x, y) 인 나무를 둘 수 있으면 둔다."""
        if 'L' in sides and x < 12 or 'R' in sides and x > w - 14:      # 옆방과 이어지는 변에는 바위 놓을 자리를 남긴다
            return False
        if any(abs(x - a) < 5 and abs(y - b) < 5 for a, b in trees):
            return False
        on = [(x + dx, y + dy) for dx, dy in cells]
        if not all(8 <= i < w - 8 and 8 <= j < h - 8 and free[j, i] and not (body[j, i] and wall[j, i]) for i, j in on):
            return False
        for i, j in on:             # 가지 사이로 비치는 막힌 칸에는 돌을 깐다
            if rest[j, i] and (i - x, j - y) not in B.TRUNK:
                main[j, i] = STONE
        put(cells, x, y, 0)
        trees.append((x, y))
        return True
    for what, x, y in things:
        put(*{'dead': (DEAD, x + 8, y + 8, 0), 'green': (GREEN, x + 8, y + 8, 0), 'rock': (ROCK, x + 8, y + 8, 1), 'bush': (B.BUSH, x + 8, y + 8, 1)}[what])
        trees.append((x + 8, y + 8))
    spots = [(x, y) for y in range(8, h - 8) for x in range(8, w - 8)]
    rng.shuffle(spots)
    turn = int(rng.integers(2))
    for x, y in got + spots:
        if len(trees) < 5 and all(rest[y + dy, x + dx] and not by_step[y + dy, x + dx] for dx, dy in FOOT):
            both = (GREEN, DEAD) if turn else (DEAD, GREEN)
            if tree(both[0], x, y) or tree(both[1], x, y):
                turn = 1 - turn
    up = 0
    for x, y in spots:
        if up < 2 and all(flat[y + dy, x + dx] for dx, dy in FOOT):
            on = tree((DEAD, GREEN)[turn], x, y)
            up, turn = up + on, turn ^ on
    for need in (4, 3, 2):
        for y in range(8, h - 8):
            for x in range(8, w - 9):
                on = [(x + dx, y + dy) for dx, dy in ROCK]
                if (all(free[j, i] and (not wall[j, i] or face[j, i] > 0 and j == y and need == 2) for i, j in on) and rest[y + 1, x] and rest[y + 1, x + 1]
                        and sum(rest[j, i] for i, j in on) >= need):
                    put(ROCK, x, y, 1)
    # 물릴 두께가 없는 곧은 테두리에는 바위를 걸쳐 끊는다. 밑이 벽면인 앞쪽 테두리(0x30~0x32)에는 바위가 공중에 뜨므로 두지 않는다. 옆방과 이어지는 변에서는 바위가 잘리지 않게 한다
    inside = np.zeros((h, w), bool)
    inside[0 if 'U' not in sides else 8:h if 'D' not in sides else h - 8, 0 if 'L' not in sides else 8:w if 'R' not in sides else w - 8] = True
    for ks, side in (((0x10, 0x11, 0x12), 0), ((0x30, 0x31, 0x32), 0), ((0x20,), 1), ((0x22,), 1)):
        a = np.isin(rim, ks) & screen
        for i, row in enumerate(a.T if side else a):
            edge = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(int), [0]))))
            for p, q in zip(edge[::2], edge[1::2]):
                while q - p > 4:
                    m = min(p + int(rng.integers(2, 5)), q - 3)
                    for x, y in ((i, m), (i - 1, m)) if side else ((m, i), (m, i - 1)):
                        on = [(x + dx, y + dy) for dx, dy in ROCK]
                        if 0x30 not in ks and all(inside[v, u] and (wall[v, u] and top[v, u] == NONE or not screen[v, u]) for u, v in on):
                            put(ROCK, x, y, 1)
                            break
                    p = m + 2
    for y, x in zip(*np.nonzero(rest & free)):
        put({(0, 0): STONE}, x, y)
    # 지나다니는 칸의 덤불과 잔돌
    bushes = []
    for x, y in spots:
        on = [(x + dx, y + dy) for dx, dy in B.BUSH]
        if len(bushes) < h // 16 and all(8 <= i < w - 8 and 8 <= j < h - 8 and go[j, i] and free[j, i] and not track[j, i] and not gate[j, i] and not wall[j, i] and not steps[j, i]
                                         and top[j, i] == NONE for i, j in on) and all(abs(x - a) + abs(y - b) > 9 for a, b in bushes):
            put(B.BUSH, x, y)
            depth[y, x:x + 3], depth[y + 1, x:x + 3] = lvl[y + 1, x] + 2, lvl[y + 1, x] + 1      # 두 줄 모두 선 풀: 안에 선 인물은 허리까지 묻힌다
            bushes.append((x, y))
    for x, y in spots:
        if free[y, x] and go[y, x] and main[y, x] == 1 and rng.random() < 0.02:
            main[y, x] = PEBBLES[rng.integers(3)]
    # 옆 테두리가 못 가는 칸 앞에서 멈추면 벽이나 바위에 닿을 때까지 두 칸 안에서 잇는다
    ledge = np.where(steps, step, 0)
    for y, x in zip(*np.nonzero(np.isin(ledge, (RIM[0x20], RIM[0x22])))):
        for dy in (-1, 1):
            for i in (1, 2):
                j = y + dy * i
                if not 0 <= j < h or go[j, x] or wall[j, x] or ledge[j, x] or main[j, x] != 1:
                    break
                main[j, x] = ledge[j, x] = ledge[y, x]
    # 이어질 테두리가 없는 안쪽 모서리 조각은 뺀다
    for k, dx, dy in ((0x13, -1, -1), (0x14, 1, -1), (0x23, -1, 1), (0x24, 1, 1)):
        lone = (ledge == RIM[k]) & (shift(ledge, dx, 0) == 0) & (shift(ledge, 0, dy) == 0)
        main[lone], ledge[lone] = 1, 0
    near = nd.convolve((ledge > 0).astype(int), np.ones((3, 3), int), mode='nearest')
    lone = (ledge > 0) & (near == 1)
    main[lone], ledge[lone] = 1, 0
    # 절벽 밑에서 시작하는 옆 테두리는 둥근 돌로 절벽 밑동에 걸친다
    for y, x in zip(*np.nonzero(np.isin(ledge, (RIM[0x20], RIM[0x22])))):
        if y and face[y - 1, x] >= 0x60 and top[y - 1, x] == NONE:
            top[y - 1, x] = RIM[0x10 if ledge[y, x] == RIM[0x20] else 0x12]
    # 턱이 고원 위쪽 테두리에 닿으면 테두리 밑으로 이어진다(테두리 타일은 칸을 다 채우지 않는다)
    for y, x in zip(*np.nonzero(np.isin(rim, (0x10, 0x11, 0x12)) & (top == NONE))):
        if 0 < y and ledge[y - 1, x] in (RIM[0x20], RIM[0x22], RIM[0x10], RIM[0x12]):
            main[y, x], top[y, x] = RIM[0x20] if ledge[y - 1, x] in (RIM[0x20], RIM[0x10]) else RIM[0x22], rim[y, x]
        elif ledge[y, x - 1] in range(0x40, 0x64) or ledge[y, min(x + 1, w - 1)] in range(0x40, 0x64):
            main[y, x], top[y, x] = 0x61, rim[y, x]
    # 곧은 턱에는 덤불을 걸쳐 끊는다
    for ks, side in (((0x30, 0x31, 0x32), 0), ((0x10, 0x11, 0x12), 0), ((0x20,), 1), ((0x22,), 1)):
        a = np.isin(ledge, [RIM[k] for k in ks]) & screen
        for i, row in enumerate(a.T if side else a):
            edge = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(int), [0]))))
            for p, q in zip(edge[::2], edge[1::2]):
                m = (p + q) // 2 - 1
                for x, y in () if q - p < 5 else ((i, m), (i - 1, m), (i - 2, m)) if side else ((m, i - 1), (m, i)):
                    on = [(x + dx, y + dy) for dx, dy in B.BUSH]
                    if all(screen[v, u] and go[v, u] and not wall[v, u] and not cover[v, u] and top[v, u] == NONE for u, v in on):
                        put(B.BUSH, x, y)
                        depth[y, x:x + 3], depth[y + 1, x:x + 3] = lvl[y + 1, x:x + 3] + 2, lvl[y + 1, x:x + 3] + 1
                        break
    # 절벽 옆면에서 시작하는 턱은 비스듬한 절벽 밑동 아래까지 이어 붙인다
    for dx, ks in ((-1, (0x11, 0x12, 0x14, 0x31, 0x32, 0x24)), (1, (0x10, 0x11, 0x13, 0x30, 0x31, 0x23))):
        for k in ks:
            for y, x in zip(*np.nonzero((face > 0) & (shift(ledge, -dx, 0) == RIM[k]) & (top == NONE))):
                main[y, x], top[y, x] = RIM[0x11 if k < 0x20 else 0x31], face[y, x]
    # 앞쪽 높은 땅이 뒤에 선 인물을 가린다
    whole = {RIM[k]: v for k, v in FILLED.items()}
    for y, x in zip(*np.nonzero(cover)):
        if top[y, x] != NONE and top[y, x] not in (0x38, 0x48, 0x58):
            continue
        top[y, x] = main[y, x] if main[y, x] >= 0x40 and main[y, x] not in (0x48, 0x58) or main[y, x] in RIM.values() else floor[y, x]
        top[y, x] = whole.get(top[y, x], top[y, x])
        depth[y, x] = front[y, x]
    # 테두리가 다른 테두리에 부딪히면 그 밑까지 이어 붙인다
    back = [RIM[k] for k in (0x10, 0x11, 0x12)]
    for (k, way), stub in STUB.items():
        dx, dy = {'U': (0, 1), 'L': (1, 0), 'R': (-1, 0)}[way]
        to = np.isin(ledge, back if way == 'U' else [RIM[0x10 if way == 'L' else 0x12]])
        for y, x in zip(*np.nonzero(shift(ledge, -dx, -dy) == RIM[k])):
            if to[y, x] and top[y, x] in (NONE, whole.get(main[y, x])):
                top[y, x], main[y, x] = main[y, x] if top[y, x] == NONE else top[y, x], stub
    s = slice(8, -8)
    info = dict(go=go, wall=wall, step=ledge, t=t, t2=t2, lvl=lvl, kind=kind, cover=cover)
    return [a[s, s] for a in (floor, main, top, depth)], {k: a[s, s] for k, a in info.items()}


def seen_height(walk):
    """칸마다 구4 칸 높이와, 그 칸에서 가장 높이 단단한 데(합성 칸은 바닥이 칸 높이보다 위에 있을 수 있다)."""
    v = walk.v & 63
    mask = np.where(walk.v >= 0x8000, walk.mask[(walk.v >> 6) & 511], 0)
    top = np.zeros(v.shape, int)
    for b in range(14):
        top[mask >> b & 1 > 0] = b
    return v, mask, v + top


def blank(walk):
    return [walk.v.copy(), np.full((H, W), NONE), np.full((H, W), KEEP_OLD), np.full((H, W), NONE), np.full((H, W), NONE)]


def ground(places, x0, y0, h, w):
    go, body, low = np.zeros((h, w), bool), np.zeros((h, w), bool), np.full((h, w), 99)
    for x, y, z in places:
        go[y - y0, x - x0:x - x0 + 2] = True
        body[max(0, y - y0 - 3):y - y0 + 1, x - x0:x - x0 + 2] = True
        for k in range(min(4, y - y0 + 1)):
            low[y - y0 - k, x - x0:x - x0 + 2] = np.minimum(low[y - y0 - k, x - x0:x - x0 + 2], z + k)
    return go, body, low


def build(M, O, N, out, scene_recs, infos=None):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)]."""
    lines, report = [], []
    for name, wd in sorted(scene_recs):
        rec, cp = O.rec(wd[0]), O.rec(wd[3])
        walk = R.Walk(rec, cp)
        v, mask, highest = seen_height(walk)
        layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
        deco = 'road_' + name.replace('#', '_')
        base, uncover = blank(walk), []
        lines.append('scene\t%s\t%d\t%d\t%s\t-' % (name, TILES, COMP, deco))

        def save(tail, cells):
            np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + tail + '.bin'))

        def fill(cells, x0, y0, room, got):
            pics, info = got
            for a, b in zip(cells[1:], pics):
                a[y0:y0 + b.shape[0], x0:x0 + 32] = b
            if infos is not None:
                infos[name, room] = dict(info, cells=[a[y0:y0 + pics[0].shape[0], x0:x0 + 32].copy() for a in cells], at=(x0, y0))

        def show(body, x0, y0):
            for y, x in zip(*np.nonzero(body)):
                k = int(walk.v[y0 + y, x0 + x])
                if k >= 0x8000:
                    uncover.extend('uncover\t%s\t%d\t%d\t%d' % (name, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0])
        if name == 'J#58':
            for x0, y0, x1, y1 in TRUNKS:
                highest[y0:y1, x0:x1] = v[y0:y1, x0:x1]
            (_, _, w, h, places), = CS.screens(((0, 0, 32, 32), SLOPE_DOORS), walk, rec, None)
            go, body, low = ground(places, 0, 0, h, w)
            fill(base, 0, 0, None, paint(go, body, low, highest[:h, :w], v[:h, :w], '', [(y, x) for x, y in SLOPE_ENDS], np.random.default_rng([58, 7]),
                                         things=SLOPE_THINGS, low_road=7))
            show(body, 0, 0)
        else:
            table = O.rec(wd[1])
            tops = v + np.where(mask >> 6 & 1, 6, mask >> 1 & 1)
            users = defaultdict(list)
            for i in range(256):
                if not table[i * 10] & 0x80:
                    users[table[i * 10] & 31].append((i % 16, i // 16))
            rooms = {p for ps in users.values() for p in ps}
            for q, places in sorted(R.room_reach(walk, rec, table).items()):
                x0, y0 = (q & 3) * 32, (q >> 2) * 16
                go, body, low = ground(places, x0, y0, 16, 32)
                box = np.s_[y0:y0 + 16, x0:x0 + 32]
                for n, (rx, ry) in enumerate(users[q]):
                    cells = blank(walk) if n else base
                    joins = {s: 1 + int(np.random.default_rng([x, ry, k]).integers(0, 3)) for s, x, k in (('L', rx - 1, 0), ('R', rx, 1))
                             if s in R.SIDES[q] and (x + (s == 'R'), ry) in rooms}
                    ends = [K.EXIT[s][::-1] for s in R.SIDES[q] if go[K.EXIT[s][1], K.EXIT[s][0]]]
                    fill(cells, x0, y0, (rx, ry), paint(go, body, low, tops[box], v[box], R.SIDES[q], ends, np.random.default_rng([50, rx, ry]), joins,
                                                       things=ROOM_THINGS.get((rx, ry), ()), fade='U' if (rx, ry) == CAVE_ROOM else '',
                                                       terrace=TERRACE.get((rx, ry)), q=q))
                    if n:
                        save('_%d_%d' % (rx, ry), cells)
                        lines.append('room\t%s\t%d\t%d\t%s_%d_%d' % (name, rx, ry, deco, rx, ry))
                show(body, x0, y0)
        save('', base)
        lines += ['made\t' + name] + uncover
        report.append((name, M.tag(wd[0]), '286·407', '-', '-', '-', '지지키산길(jijiki_road.py): t%d c%d %s' % (TILES, COMP, deco)))
    if scene_recs:
        ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines, report


# J#50 방마다 나무를 세울 막힌 칸(밑동 왼쪽 아래). 길 한가운데로 나온 자리라 낮은 바위로는 막힌 줄 알기 어렵다
ROOM_THINGS = {(10, 8): (('dead', 16, 7), ('green', 12, 10)), (14, 9): (('green', 16, 7), ('dead', 12, 10)), (11, 5): (('dead', 20, 13),), (15, 7): (('green', 11, 9),)}
# 고원 왼쪽에 한 층 더 솟은 땅: (첫 줄, 줄마다 오른쪽 끝 칸). (11, 5) 의 맨 아래와 (11, 6) 의 맨 위는 이어진다
TERRACE = {(11, 5): (9, (1, 3, 4, 4, 5, 5, 5)), (11, 6): (0, (5, 5, 4, 4, 3, 2, 1)), (14, 8): (4, (1, 3, 4, 5, 5, 4, 3, 1))}
CAVE_ROOM = (11, 5)             # 위로 동굴 입구 J#59 에 이어지는 방: 그쪽 아래 끝이 풀밭이라 흙길을 먼저 맺는다
