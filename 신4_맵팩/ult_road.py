"""울트마을 밖(J#43)을 신4 울트 마을 밖(배치 225, 타일셋 59·합성표 156) 그림으로 만든다.

구4 맵이 카테드랄 앞길(cathedral_scenes.py)과 같아 걷는 칸·높이·턱·벽 굴곡을 뽑는 함수를 그대로 쓴다. 턱 타일은 본디 이 배치의 것이다.
  - 갈 수 있는 칸: 갈색 흙. 절벽 밑 군데군데 누런 풀, 가운데로 턱마다 끊기는 주황 모랫길. 높이가 바뀌는 자리는 구4 의 단 수대로 턱
  - 막힌 칸: 붉은 흙의 고원과 주황 절벽. 고원 위에는 배치 225 처럼 절벽과 한 줄짜리 낮은 턱이 층층이 있고 턱 밑에 풀이 붙는다
  - 고원이 안 들어가는 막힌 칸: 길 가운데는 마른 나무나 절벽에서 뻗은 벽, 절벽 밑은 낮은 단, 남는 틈은 바위
한 화면을 여러 방이 쓰면 나무·벽·풀의 자리를 방마다 다르게 한다(THINGS, TONGUE, MOODS).
고원 위의 층은 방을 지도에 놓인 자리대로 편 한 장에서 정하고 방마다 잘라 쓰므로 이어진 방에서는 한 덩어리로 이어진다.
걷는 판정·높이는 구4 그대로다.
"""
import os
from collections import defaultdict

import numpy as np
from scipy import ndimage as nd

import baldk_west as B
import cathedral_scenes as K
import jijiki_road as J
import road_scenes as R
import ship_scenes
from cathedral_scenes import BACK_E, BACK_IN_E, BACK_IN_W, BACK_N, BACK_W, FACE, RIM, SHADED, TOP, moved
from road_scenes import FLAT, H, KEEP_OLD, NONE, W, pad, ring, same_outside, shift

SCENE, TILES, COMP = 'J#43', 59, 156
# 바닥 4×4 무늬의 첫 타일: 흙, 누런 풀, 모랫길, 고원
DIRT, TURF, TRACK, SAND = 0xc0, 0xc4, 0x84, 0x100
TURF_RING, TRACK_RING = 0xd8, 0x08
C = 0x8000
SH, SW = 16, 32
ROCK = {(0, 0): 0xdb, (1, 0): 0xdc, (0, 1): 0xeb, (1, 1): 0xec}
STONES = (0xfb, 0xfc)
# 덤불: 큰 것, 작은 것, 키 큰 것
BUSHES = [B.BUSH, {(0, 0): 5, (1, 0): 7, (0, 1): 0x15, (1, 1): 0x17},
          {(0, 0): 5, (1, 0): 6, (2, 0): 7, (0, 1): 5, (1, 1): 6, (2, 1): 7, (0, 2): 0x15, (1, 2): 0x16, (2, 2): 0x17}]
BEHIND = {(0, 1): 0x25, (1, 1): 0x16, (2, 1): 0x17}         # 키 큰 덤불의 가운데 줄에서 위 타일 밑에 겹치는 것
# 두 줄이 넘는 턱의 앞면은 색이 같은 절벽 앞면의 첫 줄·가운데 줄·밑동을 쓴다(턱 타일은 한 줄짜리뿐이다)
SIDE = {0x6a: 0, 0x6b: 1, 0x4a: 2, 0x2b: 3}
SIDE |= {K.UPPER[k]: v for k, v in SIDE.items()}
# 길 한가운데로 나온 막힌 자리에 세울 것(밑동 왼쪽 아래 칸, 종류). 같은 화면을 쓰는 방마다 다르게 한다
THINGS = {(10, 8): ((16, 7, 'tree'),), (11, 10): ((16, 7, 'lean'), (12, 10, 'brown')), (11, 12): ((16, 7, 'spur'),), (7, 13): ((16, 7, 'spur'), (12, 10, 'mirror')),
          (10, 6): ((20, 13, 'brown'),)}
TONGUE = {(10, 8): np.s_[9:12, 12:14], (11, 12): np.s_[9:13, 12:14]}     # 나무 대신 고원이 길 쪽으로 뻗어 나올 칸(줄, 칸)
# 막힌 칸에서 네모나게 끝나는 턱을 한 단 꺾어 고원 테두리까지 이을 앞면 칸(x, y)
TURNS = {(11, 10): ((13, 11),), (7, 13): ((13, 11),)}
SEEDS = {(11, 13): 9, (9, 13): 2, (11, 9): 2, (11, 12): 10}      # 절벽 굴곡과 물건 자리를 뽑는 씨앗이 따로인 방
# 방의 분위기: 풀이 많은 곳, 자갈이 많은 곳, 나무가 많은 곳. (풀, 고원의 풀, 길가 나무, 고원 나무, 고원 바위, 고원 잔돌, 덤불, 자갈)
MOODS = (dict(grass=1.5, turf=0.1, trees=4, up=1, rocks=0, gravel=1, bushes=6, pebbles=0.02),
         dict(grass=0.3, turf=0.9, trees=3, up=1, rocks=1, gravel=2, bushes=4, pebbles=0.07),
         dict(grass=0.8, turf=0.5, trees=7, up=4, rocks=0, gravel=1, bushes=4, pebbles=0.03))
# 좌우로 뒤집은 나무와 바위를 넣을 빈 번호
SPARE = (0x5f, 0x7f, 0x80, 0x8b, 0xa0, 0xa1, 0xce, 0xcf, 0xde, 0xdf, 0x115, 0x116, 0x125, 0x126, 0x127, 0x134, 0x144, 0x154, 0x15c, 0x164, 0x16c, 0x174, 0x179, 0x17a, 0x17c, 0x183, 0x184, 0x18d)
TAPER = 0x183        # 왼쪽 끝이 비스듬히 내려가 아래 고원 테두리에 닿는 턱 테두리(빈 번호)
MERGED = 0x194       # 위와 오른쪽이 밝은 앞면인 왼쪽 밑동: 그 두 변에서 밝기가 끊기지 않게 섞은 것(빈 번호)
MERGED_IN = 59       # MERGED 를 넣는 타일셋. 이 파일을 다른 타일셋으로 바꿔 쓰는 길에는 넣지 않는다
MIRROR = {k: v for k, v in zip([*B.TREE.values(), *ROCK.values()], SPARE)}
ROCK2 = {(1 - x, y): MIRROR[k] for (x, y), k in ROCK.items()}
TREES = dict(tree=B.TREE, brown={p: k + 0x300 for p, k in B.TREE.items()}, mirror={(1 - x, y): MIRROR[k] for (x, y), k in B.TREE.items()})
# 바위 위에 바위를 하나 더 얹은 것: 위 바위의 아랫줄은 칸 층에
PILE = {(0, -2): 0xdb, (1, -2): 0xdc, (0, -1): 0xdb, (1, -1): 0xdc, (0, 0): 0xeb, (1, 0): 0xec}
PILE_UNDER = {(0, -1): 0xeb, (1, -1): 0xec}
# 위 바위가 한 칸 오른쪽으로 비껴 얹힌 것: 막힌 칸이 비스듬한 자리에
LEAN = {(1, -2): 0xdb, (2, -2): 0xdc, (0, -1): 0xdb, (1, -1): 0xdc, (0, 0): 0xeb, (1, 0): 0xec}
LEAN_UNDER = {(1, -1): 0xeb, (2, -1): 0xec}
# 오른쪽 절벽이 길 쪽으로 뻗은 부분의 윗면(밑동 왼쪽 아래 칸에서의 칸·줄). 절벽과 같은 높이라 앞면은 세 줄이고, 뒤로 지나는 인물을 가린다
SPUR = [(0, -5), (1, -5), (0, -4), (1, -4), (0, -3), (1, -3), (2, -6), (2, -5), (2, -4)]


HEAPS = dict(pile=(PILE, PILE_UNDER), lean=(LEAN, LEAN_UNDER))
VIA = {(7, 15): ((10, 5), (6, 9), (9, 13))}     # 모랫길이 거쳐 가는 칸(x, y), 위에서 아래로
LOW_FACE = (0x9b, 0x9c, 0x9d)


class Swap:
    """cathedral_scenes.Tiles 가 자기 타일셋을 찾을 때 이 길의 타일셋을 준다(번호가 같고 빈 번호도 같다)."""
    def __init__(self, N):
        self.N = N

    def tiles(self, s):
        return self.N.tiles(TILES if s == K.TILES else s)


def back_rim(tile, k):
    """북쪽이 낮은 턱의 테두리: 고원 뒤쪽 테두리 k 의 돌만 남기고 안쪽 흙은 비워 바닥이 비치게 한다."""
    t = tile.copy()
    yy, xx = np.mgrid[:16, :16]
    if k in (0x13, 0x14):           # 모서리에만 테두리가 걸친다
        away = np.hypot(yy + 0.5, xx + 0.5 if k == 0x13 else 15.5 - xx) - 5
    else:
        solid = np.pad(t[..., 3] > 0, 1, mode='edge')
        solid[0] = False
        away = nd.distance_transform_edt(solid)[1:-1, 1:-1] - 5
    t[..., 3] = t[..., 3] * np.clip(1 - (away - 0.5) / 3, 0, 1)
    return t


class Tiles:
    """N 과 같되 타일셋 TILES 의 빈 번호에 턱 타일을 넣어 준다."""
    def __init__(self, N):
        self.N, self.sheet = N, K.Tiles(Swap(N)).sheet
        t = self.sheet
        assert len(MIRROR) == len(B.TREE) + len(ROCK) and not any(t[k][..., 3].any() for k in MIRROR.values())
        for i, k in MIRROR.items():
            t[k] = t[i][:, ::-1]
        for i, k in zip((0x10, 0x11, 0x12, 0x13, 0x14), (BACK_W, BACK_N, BACK_E, BACK_IN_W, BACK_IN_E)):
            t[k] = back_rim(t[i], i)
        for (b, i), k in K.UNDER.items():
            if i == BACK_N:
                over, low = t[b].astype(float), t[i].astype(float)
                a, c = over[..., 3:] / 255, low[..., 3:] / 255 * (1 - over[..., 3:] / 255)
                t[k] = np.round(np.concatenate([(over[..., :3] * a + low[..., :3] * c) / np.maximum(a + c, 1e-6), (a + c) * 255], -1))
        assert TAPER not in MIRROR.values() and not t[TAPER][..., 3].any()
        for x in range(16):
            drop = max(10 - x, 0)
            t[TAPER][drop:, x] = t[K.RIM[0x5b]][:16 - drop, x]
        yy, xx = np.mgrid[:16, :16]
        if TILES == MERGED_IN:
            assert not t[MERGED][..., 3].any()
            dim, lit = t[0x60].astype(float), t[0x61].astype(float)
            part = np.clip(yy / 11, 0, 1) * np.clip((15 - xx) / 11, 0, 1)
            part = (part * part * (3 - 2 * part))[..., None]        # 위와 오른쪽 변 0, 왼쪽 아래 1
            t[MERGED] = np.round(np.where(dim[..., 1:2] > dim[..., :1], dim, lit * (1 - part) + dim * part))       # 밑동의 풀은 그대로
        for (i, way), k in SHADED.items():      # 바깥 땅까지 동쪽 턱의 그늘을 이은 것
            t[k] = t[i]
            line = (t[i][..., 3] > 0).argmax(0)
            deep = yy - (line - (line[0] - 3) * (1 - xx / 16)) if way == 'side' else xx + (yy if i == BACK_W else 0)
            dark = np.select([deep >= 6, deep >= 3, deep >= 0], [t[0x48][0, c, 3] for c in (10, 4, 1)], 0)
            out = (yy < line[None]) & (dark > 0)
            t[k][out] = 0
            t[k][out, 3] = dark[out]

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def narrow(go):
    """막힌 칸 사이로 좁게 지나는 자리."""
    no = ~go
    l, r, u, d = (np.zeros(no.shape, bool) for _ in range(4))
    for k in range(1, 5):
        l, r, u, d = l | shift(no, -k, 0), r | shift(no, k, 0), u | shift(no, 0, -k), d | shift(no, 0, k)
    return nd.binary_dilation(l & r | u & d, np.ones((5, 5), bool))


def patches(a, rng, least):
    """풀 무늬 a 를 둥글게 다듬고 네모난 조각은 뺀다."""
    a = J.bitten(a, rng)
    for _ in range(2):              # 바깥으로 모난 귀를 깎는다
        n, s, e, w = (shift(a, *d) for d in ((0, -1), (0, 1), (1, 0), (-1, 0)))
        a = R.opened(a & ~((e ^ w) & (n ^ s) & (rng.random(a.shape) < 0.8)), 2, 2)
    return no_blocks(a, least)


def no_blocks(a, least):
    """작거나 네모난 조각을 뺀다."""
    a = R.drop_small(a, least)
    lab, _ = nd.label(a)
    for i, box in enumerate(nd.find_objects(lab), 1):
        part = lab[box] == i
        if part.mean() > 0.85:
            a[box] &= ~part
    return a


def bridged(kind, lvl, d, n):
    """두 앞면 사이에 한 칸 폭으로 끼어 바닥이 된 틈을 앞면으로 잇는다. 줄 수는 왼쪽 앞면, 높이는 바로 위 땅에 맞춘다."""
    face = kind == FACE
    gap = (kind == TOP) & shift(face, 1, 0) & shift(face, -1, 0) & (lvl < shift(lvl, 1, 0)) & (lvl < shift(lvl, -1, 0))
    for y, x in zip(*np.nonzero(gap & (shift(kind, 0, -1) == TOP) & (shift(lvl, 0, -1) > lvl))):
        rows = n[y, x - 1] - d[y, x - 1] + 1
        s = np.s_[y:y + rows, x]
        kind[s], lvl[s], d[s], n[s] = FACE, lvl[y - 1, x], np.arange(1, rows + 1), rows


def land(go, body, high, sides, rng, joins, things=(), tongue=None, turns=()):
    """한 화면의 땅 모양: 턱의 높이와 고원."""
    go, body = pad(go), pad(body)
    h, w = go.shape
    # K.levels 는 네 단보다 낮은 칸을 반 칸만 걸쳐 서는 자리로 본다. 바닥이 세 단인 방은 한 단 올려서 넘긴다
    lift = int((go & (pad(high) == 3)).sum() > 20)
    high = high + lift
    kind, lvl, d, n = K.levels(go, pad(high))
    K.fill_levels(kind, lvl, d, n)
    bridged(kind, lvl, d, n)
    tall = ~go & ((pad(high) > lvl) | (pad(high) < 4))
    by_step = tall & nd.binary_dilation(kind == FACE, np.ones((7, 7), bool))
    kind[tall], d[tall], n[tall] = TOP, 0, 0
    # 북쪽이 낮은 높은 땅은 한 줄 위부터 밟고 서므로 테두리도 그 줄에 온다
    climb = (kind == TOP) & (shift(kind, 0, 1) == TOP) & (shift(lvl, 0, 1) > lvl) & (shift(kind, 0, -1) == TOP) & ~tall & ~shift(tall, 0, 1)
    high_now = np.where(climb, shift(lvl, 0, 1), lvl)
    climb &= (shift(high_now, 1, 0) >= high_now) | (shift(high_now, -1, 0) >= high_now)
    lvl[climb] = shift(lvl, 0, 1)[climb]
    lvl -= lift
    for x, y in turns:
        at, up = (y + 8, x + 8), (y + 7, x + 8)
        kind[at], lvl[at], d[at], n[at], tall[at], tall[up] = FACE, lvl[up], 1, 1, False, False
    no = ~go
    # 나무가 설 자리: 길가의 막힌 칸을 조금 파낸다
    nook, near_go = np.zeros((h, w), bool), nd.binary_dilation(go, np.ones((3, 3), bool))
    picks = [(x, y) for y in range(13, h - 9) for x in range(10, w - 11)]
    rng.shuffle(picks)
    got = []
    for x, y in picks:
        foot = (slice(y - 1, y + 1), slice(x, x + 2))
        if len(got) < 3 and no[foot].all() and not by_step[foot].any() and near_go[foot].sum() >= 2 and go[y - 4:y - 1, x - 1:x + 3].sum() >= 9 and all(abs(x - a) + abs(y - b) > 8 for a, b in got):
            nook[foot] = True
            got.append((x, y))
    # 북쪽 절벽도 군데군데 물려 방마다 선이 다르게 하고, 물린 자리에는 낮은 단을 둔다
    dents = [(x, y) for y in range(12, h - 9) for x in range(12, w - 17)]
    rng.shuffle(dents)
    cut = []
    walls = [x + 8 for x, _, sort in things if sort == 'spur']
    for x, y in dents:
        wide = int(rng.integers(4, 7))
        foot = (slice(y - 1, y + 1), slice(x, x + wide))
        if any(a - 2 < x < a + 9 for a in walls):
            continue            # 벽이 튀어나올 절벽은 물리지 않는다
        if len(cut) < 3 and no[y - 4:y + 1, x:x + wide].all() and not by_step[foot].any() and go[y + 1, x:x + wide].sum() >= wide - 1 and all(abs(x - a) + abs(y - b) > 6 for a, b in cut):
            nook[foot] = True
            cut.append((x, y))
    for x, y, sort in things:          # 정해 둔 나무의 자리에는 절벽을 두지 않는다
        if sort != 'spur':
            nook[y + 7:y + 9, x + 8:x + 10] = True
    fixed = np.zeros((h, w), bool)
    for side in sides:
        fixed[{'L': (slice(None), slice(8, 9)), 'R': (slice(None), slice(w - 9, w - 8)), 'U': (slice(8, 9),), 'D': (slice(h - 9, h - 8),)}[side]] = True
    out = np.zeros((h, w), bool)
    if tongue:
        out[8:-8, 8:-8][tongue] = True
    t = K.ragged(B.high_ground(no & ~nook & ~K.joint(no, go, joins), 4), no, fixed, rng, tall=by_step | out)
    return dict(go=go, body=body, kind=kind, lvl=lvl, d=d, n=n, tall=tall, by_step=by_step, got=got, cut=cut, t=t, sides=sides, rng=rng)


def tiers(world, rooms, rng):
    """편 지도의 고원 world 위에 놓을 (높은 층, 낮은 층). rooms = 방마다의 (줄, 칸) 자리."""
    h, w = world.shape
    screen = np.zeros((h, w), bool)
    for y, x in rooms.values():
        screen[y:y + SH, x:x + SW] = True
    whole = world.copy()                # 방이 없는 데는 가까운 방 끝의 땅이 이어진다
    near = nd.distance_transform_edt(~screen, return_indices=True)[1]
    whole[~screen] = world[near[0], near[1]][~screen]
    deep = nd.binary_erosion(whole, np.ones((3, 3), bool), border_value=1)
    deep &= moved(deep, 3) & moved(deep, 4)
    high = B.high_ground(deep & (R.noise(rng, h, w, 2.4) > -0.5), 14)

    def crop(a, at):
        y, x = at
        return a[y - 8:y + SH + 8, x - 8:x + SW + 8]

    def soften(a, whole, least):
        for room, at in rooms.items():
            old = crop(a, at)
            if not old[8:-8, 8:-8].any():
                continue
            fixed = np.zeros(old.shape, bool)
            for (dx, dy), box in {(-1, 0): np.s_[:, 8:10], (1, 0): np.s_[:, -10:-8], (0, -1): np.s_[8:12], (0, 1): np.s_[-12:-8]}.items():
                if (room[0] + dx, room[1] + dy) in rooms:
                    fixed[box] = True
            new = K.ragged(same_outside(old), crop(whole, at), fixed, rng, 500, 0.8)
            old[8:-8, 8:-8] = new[8:-8, 8:-8]
        return R.drop_small(R.opened(a, 2, 2), least)

    def shown(a, least, within):
        """화면에 좁게 걸치거나 네모난 토막으로 보이는 층은 빼고, 이어진 방에서 끊기는 층은 그 변에서 물린다."""
        a = a & screen
        for _ in range(12):
            old = a.copy()
            for y, x in rooms.values():
                part = a[y:y + SH, x:x + SW]
                part |= ~part & within[y:y + SH, x:x + SW] & ~R.opened(np.pad(~part, 4), 2, 3)[4:-4, 4:-4]      # 화면 끝의 좁은 틈은 메운다
                part &= R.opened(np.pad(part, 8, mode='edge'), 2, 2)[8:-8, 8:-8] & R.opened(np.pad(part, 4), 2, 3)[4:-4, 4:-4]
                lab, _ = nd.label(part)
                for i, box in enumerate(nd.find_objects(lab), 1):
                    q = lab[box] == i
                    if q.sum() < least or q.mean() > 0.8 and q.size < 100:
                        part[box] &= ~q
            for (rx, ry), (y, x) in rooms.items():      # 이웃 방의 맞닿은 칸과 다르면 끝 칸을 뺀다
                for dx, dy, mine, other in ((1, 0, np.s_[y:y + SH, x + SW - 1], np.s_[y:y + SH, x + SW]), (0, 1, np.s_[y + SH - 1, x:x + SW], np.s_[y + SH, x:x + SW])):
                    if (rx + dx, ry + dy) in rooms:
                        both = a[mine] & a[other]
                        a[mine] &= both
                        a[other] &= both
            if (a == old).all():
                break
        a[~screen] = a[near[0], near[1]][~screen]
        return a
    high = shown(soften(high, deep, 10), 10, deep)
    # 남은 자리에는 돌 테두리 밑에 앞면 한 줄인 낮은 층
    r2, f2 = R.rims(high), B.faces(high)
    clear = deep & ~nd.binary_dilation((r2 > 0) | (f2 > 0), np.ones((3, 3), bool))
    low = R.drop_small(R.opened(clear & moved(clear, 1) & (R.noise(rng, h, w, 1.7) > -0.35), 2, 3), 10)
    low = shown(soften(low, clear, 8), 8, clear)
    for _ in range(3):
        low &= ~(moved(low, -2) & ~moved(low, -1))
        low = shown(R.opened(low, 2, 3), 8, clear)
    return high, low


def paint(g, t2, t3):
    """한 화면의 (바닥, 칸, 위, 위 깊이)와 검사용 값. g = land 의 결과, t2·t3 = 고원 위의 높은 층·낮은 층."""
    mood = g['mood']
    go, body, kind, lvl, d, n, tall, by_step, t, sides, rng = (g[k] for k in ('go', 'body', 'kind', 'lvl', 'd', 'n', 'tall', 'by_step', 't', 'sides', 'rng'))
    h, w = go.shape
    screen = np.pad(np.ones((h - 16, w - 16), bool), 8)
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    no = ~go
    rim, face = R.rims(t), B.faces(t)
    spurs = []
    for x, y, sort in g['things']:
        if sort == 'spur':          # 절벽과 이은 모양에서 타일을 고르고, 갈 수 있는 칸을 덮는 쪽은 위에 얹는다
            both = t.copy()
            for i, j in SPUR:
                both[y + j, x + i] = True
            r1, f1 = R.rims(both), B.faces(both)
            r1[:, :x + 3] = np.where(r1 == 0x21, SAND + phase, r1)[:, :x + 3]      # 윗면 안쪽은 흙을 채워 뒤가 비치지 않게
            spurs.append((x, y, {(i, j): int(r1[y + j, x + i] or f1[y + j, x + i]) for i in range(3) for j in range(-6, 1) if r1[y + j, x + i] or f1[y + j, x + i]}))
            near = np.s_[y - 7:y + 1, x + 3:x + 5]
            rim[near], face[near] = r1[near], f1[near]
    wall = t | (face > 0)
    rest = no & ~wall & screen
    step, dark = K.ledges(kind, lvl, d, n, wall | tall)
    K.join(g['q'], step)
    crest = nd.binary_dilation(step > 0, np.ones((3, 3), bool))
    far = nd.distance_transform_cdt(~wall, 'chessboard')
    ends = [(8 + K.EXIT[s][1], 8 + K.EXIT[s][0]) for s in sides if go[8 + K.EXIT[s][1], 8 + K.EXIT[s][0]]]
    seam, gate = np.zeros((h, w), bool), np.zeros((h, w), bool)
    for y, x in ends:
        seam |= abs(yy - y) < 3 if y in (8, h - 9) else abs(xx - x) < 4
        gate |= abs(yy - y) + abs(xx - x) < 5
    bare = ~wall & go & (step == 0)
    plain = nd.binary_erosion(bare, np.ones((3, 3), bool), border_value=1)
    # 앞면이 높아 곧장 못 내려가는 방에서는 돌아 내려가는 자리를 거쳐 잇는다
    stops = [ends[0], *((y + 8, x + 8) for x, y in g['via']), *ends[1:]] if g['via'] else ends
    track = np.logical_or.reduce([K.route(plain, bare, list(p), gate | narrow(go) | bool(g['via']), rng) for p in (zip(stops, stops[1:]) if g['via'] else [ends])])
    broad = R.opened(track, 3, 3)
    track &= ~broad | J.bitten(track, rng) | gate
    track = same_outside(R.drop_small(R.opened(J.rough(track, rng) | gate & track, 2, 2), 4)) & bare
    # 절벽 밑 군데군데와 턱 밑은 누런 풀, 모랫길 둘레는 흙
    grass = (far + R.noise(rng, h, w, 2.2) * 2.5 < 5 + mood['grass']) & ~wall | (R.noise(rng, h, w, 2.2) > 1.6 - mood['grass'] * 0.6)
    grass &= R.noise(rng, h, w, 1.3) > -1.3      # 가장자리를 헝클고 군데군데 흙이 비치게
    grass &= ~g['border']
    grass = patches(R.opened(grass & ~wall, 2, 2), rng, 9)
    dirt = wall | seam | crest | nd.binary_dilation(track, np.ones((3, 3), bool))
    dirt = same_outside(R.opened(dirt | ~grass, 2, 2)) | dirt
    grass = no_blocks(~dirt, 8)
    dirt = same_outside(R.opened(~grass, 2, 2))
    floor = np.where(track, TRACK, np.where(dirt, DIRT, TURF)) + phase
    main = np.where(track, ring(track, TRACK_RING, 1), np.where(dirt, ring(dirt, TURF_RING, 1), 1))
    main = np.where((step > 0) & ~wall, step, main)
    top, depth = np.full((h, w), NONE), np.full((h, w), FLAT)

    def shade(shadow, where):
        """왼쪽 옆의 그늘: 칸이 비었으면 칸에, 아니면 위에."""
        on = (shadow > 0) & where
        main[on & (main == 1)] = shadow[on & (main == 1)]
        over = on & (main != shadow) & (top == NONE)
        top[over] = shadow[over]
    shade(R.shadows(t)[0], ~wall)
    shade(np.where(top == NONE, dark, 0), ~wall & (kind == TOP))
    foot = (kind == TOP) & (shift(kind, 0, -1) == FACE) & ~shift(wall, 0, -1) & ~wall & dirt & (main == 1)
    main[foot & (R.noise(rng, h, w, 1.0) > -0.6)] = 0xd9
    main = np.where(rim > 0, C | (rim - 0x0c), main)
    main = np.where(face > 0, C | (face - 0x0c), main)
    inner = rim == 0x21
    floor = np.where((rim >= 0x13) & ~np.isin(rim, (0x10, 0x11, 0x12)), SAND + phase, floor)
    # 고원 위의 층
    r2, f2, r3 = R.rims(t2), B.faces(t2), R.rims(t3)
    f3 = np.where(moved(t3, -1) & ~t3, np.where(~shift(t3, -1, -1), LOW_FACE[0], np.where(~shift(t3, 1, -1), LOW_FACE[2], LOW_FACE[1])), 0)
    second = np.select([r2 > 0, f2 > 0, r3 > 0, f3 > 0], [r2, f2, r3, f3], 0)
    has2 = (second > 0) & (second != 0x21)
    flat = inner & (second == 0)
    # 층 밑에 붙는 풀
    under = (f2 >= 0x60) | (f3 > 0)
    near = nd.binary_dilation(under, np.ones((3, 3), bool)) | moved(under, -2) & (R.noise(rng, h, w, 1.2) > -0.5)
    core = nd.binary_erosion(inner, np.ones((3, 3), bool), border_value=1)
    turf = R.opened(core & (near & (R.noise(rng, h, w, 1.8) > -0.3) | under | (R.noise(rng, h, w, 2.4) > mood['turf'])), 2, 2)
    turf = patches(turf | core & under, rng, 6) & core & ~g['border'] | core & under
    floor = np.where(turf & (flat | under), TURF + phase, floor)
    main = np.where(flat & ~turf, ring(~turf, TURF_RING, 0x8015), main)
    shade(R.shadows(t2)[0], flat)
    top = np.where(has2, second, top)
    free = ~has2 & ((top == NONE) | ~wall)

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
    def slant(cells, x, y):
        """오른쪽 열의 밑동이 한 줄 위인 것. 가림 깊이도 열마다 제 밑동에 맞춘다."""
        put({p: k for p, k in cells.items() if p[0] < 2}, x, y, 0)
        put({p: k for p, k in cells.items() if p[0] == 2}, x, y, -1)
    # 절벽이 물러난 자리: 고원 흙의 낮은 단. 윗줄은 테두리, 아랫줄은 한 줄짜리 앞면
    shelf = np.zeros((h, w), bool)
    for x, y in g['cut']:
        both = rest[y - 1] & rest[y] & (wall[y - 2] | rest[y - 2])
        if not both[x + 1]:
            continue
        a = b = x + 1
        while both[a - 1]:
            a -= 1
        while both[b + 1]:
            b += 1
        if b - a < 2:
            continue
        for i in range(a, b + 1):
            k = 0 if i == a and not wall[y - 1, i - 1] else 2 if i == b and not wall[y - 1, i + 1] else 1
            floor[y - 1, i], main[y - 1, i], main[y, i] = SAND + phase[y - 1, i], C | (0x30 + k - 0x0c), LOW_FACE[k]
        shelf[y - 1:y + 1, a:b + 1] = True
    top[shelf] = NONE
    rest &= ~shelf
    free &= ~shelf
    trees = []
    steps = (step > 0) & ~wall
    rest &= ~steps | (kind == TOP)
    free &= ~steps | (kind == TOP)

    def plant(x, y, sort):
        put(TREES[sort], x, y, 0)
        trees.append((x, y))

    def tree(x, y, apart=4):
        """밑동 왼쪽 칸이 (x, y) 인 나무를 둘 수 있으면 둔다."""
        if any(abs(x - a) < apart and abs(y - b) < apart for a, b in trees):
            return False
        sort = ('tree', 'mirror', 'brown')[rng.integers(3)]
        on = [(x + dx, y + dy) for dx, dy in TREES[sort]]
        if not all(8 <= i < w - 8 and 8 <= j < h - 8 and free[j, i] and not (body[j, i] and wall[j, i]) for i, j in on):
            return False
        for i, j in on:             # 가지 사이로 비치는 막힌 칸에는 돌을 깐다
            if rest[j, i] and (i - x, j - y) not in B.TRUNK:
                main[j, i] = STONES[(i + j) % 2]
        plant(x, y, sort)
        return True
    for x, y, sort in g['things']:
        if sort == 'spur':
            slant(next(c for a, b, c in spurs if (a, b) == (x, y)), x, y)
            continue
        if sort not in HEAPS:
            plant(x, y, sort)
            continue
        (slant if sort == 'lean' else lambda *a: put(*a, 0))(HEAPS[sort][0], x, y)
        for (dx, dy), k in HEAPS[sort][1].items():
            main[y + dy, x + dx] = k
    spots = [(x, y) for y in range(8, h - 8) for x in range(8, w - 8)]
    rng.shuffle(spots)
    # 길 한가운데의 막힌 자리마다 먼저 나무, 그다음 길가
    lab, k = nd.label(rest & ~by_step)
    beside = nd.binary_dilation(wall, np.ones((3, 3), bool))
    middle = [(x, y) for x, y in spots if lab[y, x] and not (beside & (lab == lab[y, x])).any()]
    for x, y in middle + g['got'] + spots:
        if len(trees) < mood['trees'] and all(rest[y + dy, x + dx] and not by_step[y + dy, x + dx] for dx, dy in B.TREE_FOOT):
            tree(x, y)
    up = 0
    for x, y in spots:
        if up < mood['up'] and all(flat[y + dy, x + dx] for dx, dy in B.TREE_FOOT):
            up += tree(x, y, 6)
    # 고원 위의 바위와 잔돌
    stones = []
    for cells, most in ((ROCK, mood['rocks']), (dict(zip(((0, 0), (1, 0)), STONES)), mood['gravel'])):
        got = 0
        for x, y in spots:
            if got < most and all(9 <= x + dx < w - 9 and 9 <= y + dy < h - 9 and flat[y + dy, x + dx] and free[y + dy, x + dx] for dx, dy in cells):
                if any(abs(x - a) + 2 * abs(y - b) < 7 for a, b in stones):
                    continue
                put(cells, x, y)
                stones.append((x, y))
                got += 1
    for need in (4, 3, 2):
        for y in range(8, h - 8):
            for x in range(8, w - 9):
                on = [(x + dx, y + dy) for dx, dy in ROCK]
                if (all(free[j, i] and (not wall[j, i] or face[j, i] > 0 and j == y and need == 2) for i, j in on) and rest[y + 1, x] and rest[y + 1, x + 1]
                        and sum(rest[j, i] for i, j in on) >= need and not (go & gate)[y, x:x + 2].any()):
                    high = [(x, y - 1), (x + 1, y - 1)]
                    if need == 4 and all(rest[j, i] for i, j in on) and all(face[j, i] > 0 and top[j, i] == NONE for i, j in high) and rng.random() < 0.5:
                        put(PILE, x, y + 1, 0)      # 절벽 밑에는 쌓인 바위도
                        for (dx, dy), k in PILE_UNDER.items():
                            main[y + 1 + dy, x + dx] = k
                    else:
                        put(ROCK if rng.random() < 0.5 else ROCK2, x, y, 1)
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
    # 위층의 곧은 테두리에도
    for up in (r2, r3):
        for ks, side in (((0x10, 0x11, 0x12), 0), ((0x30, 0x31, 0x32), 0), ((0x20,), 1), ((0x22,), 1)):
            a = np.isin(up, ks) & (top == up) & screen
            for i, row in enumerate(a.T if side else a):
                edge = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(int), [0]))))
                for p, q in zip(edge[::2], edge[1::2]):
                    while q - p > 4:
                        m = min(p + int(rng.integers(2, 5)), q - 3)
                        for x, y in ((i, m), (i - 1, m)) if side else ((m, i), (m, i - 1)):
                            on = [(x + dx, y + dy) for dx, dy in ROCK]
                            if 0x30 not in ks and all(screen[v, u] and inner[v, u] and (top[v, u] == NONE or top[v, u] in (0x20, 0x21, 0x22, 0x10, 0x11, 0x12, 0x30, 0x31, 0x32)) for u, v in on):
                                for u, v in on:     # 테두리는 칸 층으로 내려 바위 밑에 남긴다
                                    if top[v, u] != NONE:
                                        main[v, u] = C | (int(top[v, u]) - 0x0c)
                                put(ROCK, x, y)
                                break
                        p = m + 2
    for y, x in zip(*np.nonzero(rest & free)):
        put({(0, 0): STONES[rng.integers(2)]}, x, y)
    # 지나다니는 칸의 덤불과 잔돌
    bushes = []
    for x, y in spots:
        b = BUSHES[rng.choice(3, p=(.4, .4, .2))]
        on = [(x + dx, y + dy) for dx, dy in b]
        if len(bushes) < mood['bushes'] and all(8 <= i < w - 8 and 8 <= j < h - 8 and go[j, i] and free[j, i] and not track[j, i] and not gate[j, i] and not wall[j, i] and not steps[j, i]
                                   and top[j, i] == NONE for i, j in on) and all(abs(x - a) + abs(y - b_) > 6 for a, b_ in bushes):
            if b is BUSHES[2]:
                if any(main[y + dy, x + dx] != 1 for dx, dy in BEHIND):
                    continue
                for (dx, dy), k in BEHIND.items():
                    main[y + dy, x + dx] = k
            put(b, x, y)
            foot = max(dy for _, dy in b)
            for (dx, dy) in b:      # 모든 줄이 선 풀: 안에 선 인물은 허리까지 묻힌다
                depth[y + dy, x + dx] = lvl[y + foot, x] + 1 + foot - dy
            bushes.append((x, y))
    for x, y in spots:
        if free[y, x] and go[y, x] and main[y, x] == 1 and rng.random() < mood['pebbles']:
            main[y, x] = B.PEBBLES[rng.integers(3)]
    ledge = np.where(steps, step, 0)
    # 옆 테두리가 못 가는 칸 앞에서 멈추면 벽이나 바위에 닿을 때까지 두 칸 안에서 잇는다
    for y, x in zip(*np.nonzero(np.isin(ledge, (RIM[0x77], RIM[0x67])))):
        for dy in (-1, 1):
            for i in (1, 2):
                j = y + dy * i
                if not 0 <= j < h or go[j, x] or wall[j, x] or ledge[j, x] or main[j, x] != 1:
                    break
                main[j, x] = ledge[j, x] = ledge[y, x]
    # 앞뒤 테두리가 막힌 칸 앞에서 끊기면 그 칸의 돌 밑까지 잇는다
    for ks, to in (((RIM[0x5a], RIM[0x5b], RIM[0x3a]), RIM[0x5b]), ((BACK_W, BACK_N, BACK_E), BACK_N)):
        for dx, ends_at in ((1, ks[2]), (-1, ks[0])):
            for y, x in zip(*np.nonzero(np.isin(ledge, [k for k in ks if k != ends_at]))):
                i = x + dx
                if 0 <= i < w and not go[y, i] and not wall[y, i] and not ledge[y, i] and main[y, i] == 1:
                    main[y, i] = to
    # 곧은 턱에는 덤불을 걸쳐 끊는다
    for ks, side in (((RIM[0x5a], RIM[0x5b], RIM[0x3a]), 0), ((BACK_W, BACK_N, BACK_E), 0), ((RIM[0x77],), 1), ((RIM[0x67],), 1)):
        a = np.isin(ledge, ks) & screen
        for i, row in enumerate(a.T if side else a):
            edge = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(int), [0]))))
            for p, q in zip(edge[::2], edge[1::2]):
                m = (p + q) // 2 - 1
                for x, y in () if q - p < 5 else ((i, m), (i - 1, m), (i - 2, m)) if side else ((m, i - 1), (m, i)):
                    on = [(x + dx, y + dy) for dx, dy in B.BUSH]
                    if all(screen[v, u] and go[v, u] and not wall[v, u] and top[v, u] == NONE for u, v in on):
                        put(B.BUSH, x, y)
                        depth[y, x:x + 3], depth[y + 1, x:x + 3] = lvl[y + 1, x:x + 3] + 2, lvl[y + 1, x:x + 3] + 1
                        break
    # 이어질 테두리가 없는 안쪽 모서리 조각은 뺀다
    for k, dx, dy in ((BACK_IN_W, -1, -1), (BACK_IN_E, 1, -1), (RIM[0x6e], -1, 1), (RIM[0x6f], 1, 1)):
        lone = (ledge == k) & (shift(ledge, dx, 0) == 0) & (shift(ledge, 0, dy) == 0)
        main[lone], ledge[lone] = 1, 0
    down = np.isin(shift(dark, 0, -1), (0x38, 0x48)) & ~shift(wall, 0, -1)
    aside = (shift(dark, -1, 0) > 0) & ~shift(wall, -1, 0)
    for (k, way), v in SHADED.items():
        main[(ledge == k) & (main == k) & (down if way == 'down' else aside & ~down)] = v
    joined = K.under(ledge, rim, face)
    main = np.where(joined > 0, joined, main)
    main[(main == K.RIM[0x5b]) & (shift(ledge, -1, 0) == 0) & ~shift(wall, -1, 0) & np.isin(shift(rim, 0, 1), (0x10, 0x11, 0x12))] = TAPER
    for y, x in zip(*np.nonzero(np.isin(main, list(SIDE)) & (ledge > 0) & (n > 1))):
        main[y, x] = (0x60 if d[y, x] == n[y, x] else 0x40 if d[y, x] == 1 and n[y, x] > 2 else 0x50) + SIDE[main[y, x]]
    if TILES == MERGED_IN:
        main[(main == 0x60) & (shift(main, 0, -1) == 0x51) & (shift(main, 1, 0) == 0x61)] = MERGED
    s = slice(8, -8)
    info = dict(go=go, wall=wall | shelf, step=ledge, t=t, t2=t2, t3=t3, lvl=lvl, kind=kind, track=track, d=d, n=n)
    return [a[s, s] for a in (floor, main, top, depth)], {k: a[s, s] for k, a in info.items()}


def build(M, O, N, out, wd, infos=None):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    rec, table, cp = O.rec(wd[0]), O.rec(wd[1]), O.rec(wd[3])
    walk = R.Walk(rec, cp)
    v = walk.v & 63
    mask = np.where(walk.v >= C, walk.mask[(walk.v >> 6) & 511], 0)
    tops = v + np.where(mask >> 6 & 1, 6, mask >> 1 & 1)
    users = defaultdict(list)
    for i in range(256):
        if not table[i * 10] & 0x80:
            users[table[i * 10] & 31].append((i % 16, i // 16))
    layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
    reach = sorted(R.room_reach(walk, rec, table).items())
    where = {r: (16 + r[1] * SH, 16 + r[0] * SW) for q, _ in reach for r in users[q]}
    world = np.zeros((32 + 16 * SH, 32 + 16 * SW), bool)
    lands, uncover = {}, []
    for q, places in reach:
        x0, y0 = (q & 3) * SW, (q >> 2) * SH
        go, body, _ = J.ground(places, x0, y0, SH, SW)
        for i, room in enumerate(users[q]):
            rx, ry = room
            joins = {s: 1 + int(np.random.default_rng([x, ry, k]).integers(0, 2)) for s, x, k in (('L', rx - 1, 0), ('R', rx, 1))
                     if s in R.SIDES[q] and (x + (s == 'R'), ry) in where}
            lands[room] = land(go, body, tops[y0:y0 + SH, x0:x0 + SW], R.SIDES[q], np.random.default_rng([43, rx, ry, SEEDS[room]] if room in SEEDS else [43, rx, ry]), joins, THINGS.get(room, ()), TONGUE.get(room), TURNS.get(room, ()))
            K.trace(q, *(lands[room][k] for k in ('kind', 'lvl', 'd', 'n')))
            lands[room]['q'] = q
            lands[room]['things'] = [(x + 8, y + 8, sort) for x, y, sort in THINGS.get(room, ())]
            border = np.zeros((SH + 16, SW + 16), bool)     # 옆방과 맞닿는 변: 풀밭이 잘려 보이지 않게 그 앞에서 맺는다
            for dx, dy, at in ((-1, 0, np.s_[:, :9]), (1, 0, np.s_[:, -9:]), (0, -1, np.s_[:9]), (0, 1, np.s_[-9:])):
                if (rx + dx, ry + dy) in where:
                    border[at] = True
            near_edge = nd.distance_transform_cdt(~border, 'chessboard')
            lands[room]['border'] = border | (near_edge <= 3) & (near_edge < 2.5 + R.noise(np.random.default_rng([7, rx, ry]), SH + 16, SW + 16, 1.4) * 1.5)
            lands[room]['mood'] = MOODS[(i + q) % 3]
            lands[room]['via'] = VIA.get(room, ())
            y, x = where[room]
            world[y:y + SH, x:x + SW] = lands[room]['t'][8:-8, 8:-8]
        for y, x in zip(*np.nonzero(body)):
            k = int(walk.v[y0 + y, x0 + x])
            if k >= C:
                uncover += ['uncover\t%s\t%d\t%d\t%d' % (SCENE, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0]]
    high, low = tiers(world, where, np.random.default_rng(54))
    deco = 'road_' + SCENE.replace('#', '_')
    base, lines = J.blank(walk), ['scene\t%s\t%d\t%d\t%s\t-' % (SCENE, TILES, COMP, deco)]

    def save(name, cells):
        np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', name + '.bin'))
    for q, _ in reach:
        x0, y0 = (q & 3) * SW, (q >> 2) * SH
        for i, room in enumerate(users[q]):
            cells = J.blank(walk) if i else base
            y, x = where[room]
            box = np.s_[y - 8:y + SH + 8, x - 8:x + SW + 8]
            pics, info = paint(lands[room], high[box], low[box])
            for a, b in zip(cells[1:], pics):
                a[y0:y0 + SH, x0:x0 + SW] = b
            if infos is not None:
                infos[SCENE, room] = dict(info, cells=[a[y0:y0 + SH, x0:x0 + SW].copy() for a in cells], at=(x0, y0))
            if i:
                name = '%s_%d_%d' % ((deco,) + room)
                save(name, cells)
                lines.append('room\t%s\t%d\t%d\t%s' % (SCENE, *room, name))
    save(deco, base)
    ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines + ['made\t' + SCENE] + uncover, [(SCENE, M.tag(wd[0]), '225', '-', '-', '-', '울트마을 밖(ult_road.py): t%d c%d %s' % (TILES, COMP, deco))]
