"""대계곡(J#72·J#93)을 신4 대계곡 그림으로 만든다. 두 장면은 신4 에서 타일셋이 다르다.

J#72 가든힐로 오르는 길 = 배치 299(타일셋 59). 구4 맵과 신4 타일셋이 울트마을 밖(ult_road.py)과 같아 땅 모양과 타일 규칙은 그대로 쓰고, 배치 299 답게
  - 구4 의 낭떠러지는 아래가 어둠으로 사라지는 골짜기로(배치 299 의 오른쪽 끝)
  - 고원에는 절벽을 한 층 더 겹치고, 바위 없이 마른 나무와 덤불만 드문드문
J#93 동굴 앞 = 배치 298(타일셋 495). 지지키 동굴 앞(cave_scenes.py)과 같은 맵이라 그 규칙에 이 배치의 나무 문틀 입구, 누런 풀, 돌길을 쓴다.
걷는 판정·높이는 구4 그대로다.
"""
import os
from collections import defaultdict
from copy import deepcopy
from heapq import heappop, heappush

import numpy as np
from scipy import ndimage as nd

import baldk_west as B
import cathedral_scenes as K
import cave_scenes as CS
import jijiki_road as J
import road_scenes as R
import ship_scenes
import ult_road as U
from road_scenes import FLAT, H, NONE, W, opened, pad, same_outside, shift
from cathedral_scenes import moved
from ult_road import C, SAND, SH, SW

CLIMB, GATE = 'J#72', 'J#93'
SCENES = (CLIMB, GATE)
TILES, COMP = U.TILES, U.COMP
BOX3 = np.ones((3, 3), bool)

# ---- J#72 ----
# 길 한가운데로 나온 막힌 자리에 세울 것, 길 쪽으로 뻗는 고원, 꺾는 턱(ult_road.py 의 THINGS·TONGUE·TURNS·VIA 와 같은 꼴)
THINGS = {(6, 13): ((16, 7, 'spur'), (12, 10, 'mirror')), (7, 9): ((20, 13, 'tree'),)}
TONGUE = {}
TURNS = {(6, 13): ((13, 11),)}
# 모랫길이 거쳐 가는 칸(x, y), 위에서 아래로·왼쪽에서 오른쪽으로. 방마다 하나는 있어야 길이 끊기지 않는다
VIA = {(5, 15): ((10, 5), (6, 9), (9, 13)), (7, 9): ((14, 9),), (7, 10): ((14, 10),), (8, 10): ((16, 8),), (8, 11): ((13, 9),), (6, 12): ((15, 9),),
       (7, 12): ((12, 10),), (8, 12): ((14, 8),), (6, 13): ((15, 9),), (5, 14): ((16, 10),), (6, 14): ((15, 8),)}
SEEDS = {(5, 14): 0, (5, 15): 3, (6, 12): 4, (6, 13): 4, (6, 14): 2, (7, 9): 7, (7, 10): 0, (7, 12): 1, (8, 10): 2, (8, 11): 3, (8, 12): 1}      # 절벽 굴곡과 물건 자리를 뽑는 씨앗
# 바위와 잔돌은 거의 없고 나무와 덤불이 드문드문한 배치 299 의 분위기
MOODS = (dict(grass=0.9, turf=0.9, trees=2, up=2, rocks=0, gravel=0, bushes=2, pebbles=0.02),
         dict(grass=0.4, turf=1.2, trees=3, up=1, rocks=0, gravel=0, bushes=3, pebbles=0.03),
         dict(grass=0.6, turf=0.7, trees=1, up=2, rocks=0, gravel=0, bushes=2, pebbles=0.02))
# 낭떠러지가 있는 화면: 어둠이 들어갈 막힌 칸(화면 안 칸, '#')
CHASM = {
    11: ('################',
         '################',
         '################',
         '################',
         '################',
         '################',
         '####',
         '###'),
    8: ('',) * 8 + ('                  ##########',
                    '                  ##########',
                    '                  ##########',
                    '                 ############',
                    '                 ############',
                    '                 ###########',
                    '                ############',
                    '                ############'),
}
# 누런 나무는 이 배치에 없어 잿빛 나무로 바꾼다
GREY = np.arange(0x10000)
GREY[list(U.TREES['brown'].values())] = list(B.TREE.values())
LOOSE = (0x38, 0x48, 0x58, *U.STONES)             # 그늘과 잔돌
SHRUB = (5, 6, 7, 0x15, 0x16, 0x17, 0x25, 0x26)
VOID = 0x90                                      # 새까만 타일
FADE = ((0x92, 0x92, 0x93), (0xa2, 0xa2, 0xa3), (0xb2, 0xb2, 0xb3), (0xb0, 0xb0, 0xb1))      # 앞면 첫 줄 밑에서 어둠으로 사라지는 줄(왼끝, 가운데, 오른끝)
# 바깥이 어둠인 길 테두리: ult_road 의 테두리 → 빈 번호
BRINK = {K.BACK_W: 0x184, K.BACK_N: 0x18d, K.BACK_E: 0x18e, K.RIM[0x77]: 0x18f, K.RIM[0x67]: 0x193}


class Tiles(U.Tiles):
    """ult_road 의 타일셋(같은 파일이라 모두 담는다)에 BRINK 를 더한 것."""
    def __init__(self, N):
        super().__init__(N)
        for i, k in BRINK.items():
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


def straight(t):
    """화면 안 높은 땅 t 에서 네 칸 넘게 곧은 변의 벌점."""
    return sum(2.5 * (k - 4) ** 2 if k > 4 else 0.3 if k == 4 else 0 for k, *_ in K.edges(t))


def carve(t, first, fixed, cost, rng, tries):
    """높은 땅 t 를 first 안에서 조금씩 깎고 되돌려 cost 가 가장 낮은 모양을 고른다. fixed = 바꾸지 않는 칸."""
    now = same_outside(t)
    now[:8] = first[:8]
    best = now = K.settle(now, first)
    low = at = cost(now)
    h, w = t.shape
    held = fixed[8:-8, 8:-8]            # 화면 밖은 화면 끝에서 이어지므로 화면 안만 본다
    for turn in range(tries):
        a, b = int(rng.integers(1, 4)), int(rng.integers(1, 6))
        y, x = int(rng.integers(6, h - 6 - a)), int(rng.integers(6, w - 6 - b))
        box = np.s_[y:y + a, x:x + b]
        new = now.copy()
        new[box] = first[box] if rng.random() < 0.5 else False
        if (new == now).all():
            continue
        new = same_outside(new)
        new[:8] = first[:8]         # 화면 위로 이어지는 높은 땅은 남아 앞면이 화면 끝까지 올라갈 수 있다
        new = K.settle(new, first)
        if (new != now)[8:-8, 8:-8][held].any():
            continue
        c = cost(new)
        if c <= at or rng.random() < np.exp((at - c) / (3.0 * (1 - turn / tries) + 0.05)):
            now, at = new, c
            if c < low:
                best, low = new, c
    return best


def triples(a):
    """a 의 칸이 가로·세로로 셋 잇따른 자리의 수."""
    a = a[8:-8, 8:-8]
    return int((a[2:] & a[1:-1] & a[:-2]).sum() + (a[:, 2:] & a[:, 1:-1] & a[:, :-2]).sum())


def refine(g, zone, rng, tries=6000):
    """땅 모양 g 의 고원을 다시 다듬는다: 벽에 안 덮인 막힌 칸이 잔돌로 줄지어 남지 않으면서 테두리도 곧지 않게."""
    no, t = ~g['go'], g['t']
    keep = np.zeros(t.shape, bool)
    beside = nd.binary_dilation(zone, np.ones((9, 9), bool))        # 골짜기 옆에는 나무를 세우지 않는다
    g['got'] = [(x, y) for x, y in g['got'] if not beside[y, x]]
    for x, y in g['got']:
        keep[y - 1:y + 1, x:x + 2] = True
    for x, y, _ in g['things']:
        keep[y - 1:y + 1, x:x + 2] = True
    fixed = keep.copy()
    for side in g['sides']:
        fixed[{'L': np.s_[:, :9], 'R': np.s_[:, -9:], 'U': np.s_[:9], 'D': np.s_[-9:]}[side]] = True
    first = B.high_ground(no & ~keep, 4) | t
    if zone.any():              # 골짜기가 될 자리와 그 옆은 abyss 가 다시 그리므로 다 메워 둔다
        near = nd.binary_dilation(zone, np.ones((5, 5), bool)) & ~keep
        t = np.where(near, first, t)
        fixed |= near
    waste = np.where(g['by_step'], 3.0, 1.5) * (no & ~keep & ~zone & (g['kind'] != U.FACE))
    screen = np.zeros(t.shape, bool)
    screen[8:-8, 8:-8] = True

    def cost(a):
        bare = ~(a | moved(a, -1) | moved(a, -2) | moved(a, -3))
        lone = bare & (waste > 0)
        return straight(a | zone) + (waste * bare)[screen].sum() + 6 * triples(lone)
    g['t'] = carve(t, first, fixed, cost, rng, tries)
    g['cut'] = []


def layers(world, rooms, rng, tries=1500):
    """편 지도의 고원 world 위에 한 층 더 솟은 땅. 아래층 테두리와 나란히 굽이치는 절벽이 되게 넓게 얹고 곧은 데만 깎는다."""
    screen = np.zeros(world.shape, bool)
    for y, x in rooms.values():
        screen[y:y + SH, x:x + SW] = True
    whole = world.copy()                # 방이 없는 데는 가까운 방 끝의 땅이 이어진다
    near = nd.distance_transform_edt(~screen, return_indices=True)[1]
    whole[~screen] = world[near[0], near[1]][~screen]
    deep = nd.binary_erosion(whole, BOX3, border_value=1)
    deep &= moved(deep, 3) & moved(deep, 4)
    high = B.high_ground(deep & (R.noise(rng, *world.shape, 2.6) > -0.9), 12)
    out = np.zeros(world.shape, bool)
    for (rx, ry), (y, x) in rooms.items():
        box = np.s_[y - 8:y + SH + 8, x - 8:x + SW + 8]
        t = high[box].copy()
        fixed = np.zeros(t.shape, bool)
        for dx, dy, at in ((-1, 0, np.s_[:, :10]), (1, 0, np.s_[:, -10:]), (0, -1, np.s_[:12]), (0, 1, np.s_[-12:])):
            if (rx + dx, ry + dy) in rooms:
                fixed[at] = True
        if t[8:-8, 8:-8].any():
            t = carve(t, t.copy(), fixed, lambda a: straight(a) - 0.15 * a[8:-8, 8:-8].sum(), rng, tries)
        lab, _ = nd.label(np.pad(t[8:-8, 8:-8], 1, mode='edge'), BOX3)
        lab = lab[1:-1, 1:-1]
        size = np.bincount(lab.ravel())
        out[y:y + SH, x:x + SW] = t[8:-8, 8:-8] & (size[lab] >= 10)
    out[~screen] = out[near[0], near[1]][~screen]
    return out


def chasm(q):
    """화면 q 의 낭떠러지 자리(가장자리 여덟 칸을 더한 배열)."""
    a = np.zeros((SH, SW), bool)
    for y, row in enumerate(CHASM.get(q, ())):
        for x, c in enumerate(row):
            a[y, x] = c == '#'
    return np.pad(a, 8, mode='edge')


def abyss(g, zone, pics):
    """막힌 칸 zone 을 어둠으로 떨어지는 골짜기로 다시 그린다. pics = U.paint 의 (바닥, 칸, 위, 위 깊이)."""
    floor, main, top, depth = pics
    go, t = g['go'], g['t']
    h, w = go.shape
    high = opened(t & ~zone, 2, 2)
    pit = (zone | t & ~high & nd.binary_dilation(zone, BOX3, iterations=3)) & ~go
    # 길의 뒤쪽·옆쪽 끝은 막힌 칸 한 줄까지 땅이 이어지고 테두리는 거기에 온다
    land = go | pit & (shift(go, 0, 1) | shift(go, 1, 0) | shift(go, -1, 0)) & ~shift(go, 0, -1)
    for _ in range(3):          # 한 칸짜리 홈과 뿔을 메운다
        land |= pit & (shift(land, -1, 0) & shift(land, 1, 0) | shift(land, 0, -1) & shift(land, 0, 1))
    pit &= ~land
    n, s, e, west = (shift(pit, *d) for d in ((0, -1), (0, 1), (1, 0), (-1, 0)))
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    edge = land & nd.binary_dilation(pit, BOX3)
    ground = pit | edge | land & ~go
    near = high & nd.binary_dilation(pit, BOX3)
    # 골짜기에 걸치는 덤불은 통째로 뺀다
    lab, _ = nd.label(np.isin(top, SHRUB), BOX3)
    on = (lab > 0) & np.isin(lab, np.unique(lab[ground | near]))
    top[on], depth[on] = NONE, FLAT
    main[on & np.isin(main, SHRUB)] = 1
    cut = (top != NONE) & ~np.isin(top, LOOSE) & (ground | near)        # 골짜기에 걸려 잘린 나무와 바위(없어야 한다)
    floor[ground] = (U.DIRT + phase)[ground]
    for a, v in ((top, NONE), (depth, FLAT), (main, 1)):
        a[ground] = v
    r = np.zeros((h, w), int)
    r = np.where(edge & s, np.where(west, K.RIM[0x5a], np.where(e, K.RIM[0x3a], K.RIM[0x5b])), r)
    r = np.where(edge & (r == 0) & n, np.where(west, BRINK[K.BACK_W], np.where(e, BRINK[K.BACK_E], BRINK[K.BACK_N])), r)
    r = np.where(edge & (r == 0) & west, BRINK[K.RIM[0x77]], r)
    r = np.where(edge & (r == 0) & e, BRINK[K.RIM[0x67]], r)
    for k, dx, dy in ((K.RIM[0x6e], -1, 1), (K.RIM[0x6f], 1, 1), (K.BACK_IN_W, -1, -1), (K.BACK_IN_E, 1, -1)):
        r = np.where(edge & (r == 0) & shift(pit, dx, dy), k, r)
    main[r > 0] = r[r > 0]
    # 앞면 첫 줄 밑으로는 어둠에 잠긴다
    solid = land | high
    front = B.faces(solid)
    up = np.full((h, w), 99)
    for k in range(9, 0, -1):
        up[shift(solid, 0, -k)] = k
    floor[pit], main[pit] = VOID, 1
    for y, x in zip(*np.nonzero(pit & (up < 6))):
        k = up[y, x]
        if k < 2:
            main[y, x] = C | (int(front[y, x]) - 0x0c)
        else:
            side = 2 if not solid[y - k, x + 1] and not (up[y, x + 1] < k) else 1
            main[y, x] = FADE[k - 2][side]
    # 골짜기에 닿은 고원의 테두리
    rim = R.rims(high)
    floor[near] = (SAND + phase)[near]
    for y, x in zip(*np.nonzero(near & np.isin(rim, (0x10, 0x11, 0x12)))):       # 테두리 바깥에 비치는 것: 길의 흙이거나 골짜기의 벽
        side = {0x10: (y, x - 1), 0x11: (y - 1, x), 0x12: (y, x + 1)}[rim[y, x]]
        k = int(main[side])
        floor[y, x] = (U.DIRT + phase)[y, x] if not (pit[side] and pit[y - 1, x]) and not (pit[side] and high[y - 1, x]) else VOID if k == 1 else (k & 0x7fff) + 0x0c if k & C else k
    main[near] = C | (rim[near] - 0x0c)
    top[near], depth[near] = NONE, FLAT
    return pit, cut


def reachable(ok, start, goal, price):
    """ok 안에서 start 에서 goal 까지 가장 싼 길의 칸들. start·goal = 칸의 판."""
    h, w = ok.shape
    far, back, heap = {}, {}, []
    for p in zip(*np.nonzero(start)):
        far[p] = 0.0
        heappush(heap, (0.0, p))
    while heap:
        f, p = heappop(heap)
        if f > far[p]:
            continue
        if goal[p]:
            out = [p]
            while p in back:
                p = back[p]
                out.append(p)
            return out
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            q = p[0] + dy, p[1] + dx
            if 0 <= q[0] < h and 0 <= q[1] < w and ok[q] and f + price[q] < far.get(q, 1e9):
                far[q], back[q] = f + price[q], p
                heappush(heap, (far[q], q))
    return []


def mend(pics, info, rng):
    """끊긴 모랫길을 잇고, 이을 수 없는 작은 토막은 지운다. 길이 지나는 풀밭은 한 칸씩 물린다."""
    floor, main, top, _ = pics
    track = info['track'].copy()
    h, w = track.shape
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    ring = {U.TRACK_RING + 16 * j + i for j in range(3) for i in range(3)}
    turf = (floor & ~0x33) == U.TURF
    free = info['go'] & ~info['wall'] & (info['step'] == 0)
    grass = {U.TURF_RING + 16 * j + i for j in range(3) for i in range(3)}
    free &= np.isin(main, [1, *B.PEBBLES, *grass]) & np.isin(top, (NONE, *LOOSE[:3])) | track
    room = nd.distance_transform_cdt(np.pad(free, 1, mode='edge'), 'chessboard')[1:-1, 1:-1]
    price = 1 + 5.0 / np.maximum(room, 1) ** 2 + np.maximum(R.noise(rng, h, w, 1.5), 0) * 1.5
    for _ in range(6):
        lab, n = nd.label(track)
        if n < 2:
            break
        size = np.bincount(lab.ravel())
        size[0] = 0
        a = lab == size.argmax()
        path = reachable(free | track, a, track & ~a, price)
        if not path or len(path) > 24:
            break
        line = np.zeros((h, w), bool)
        line[tuple(zip(*path))] = True
        wide = nd.binary_dilation(line, np.ones((2, 2), bool)) | nd.binary_dilation(line, BOX3) & (R.noise(rng, h, w, 1.2) > 0)
        new = opened(track | wide & free, 2, 2) | track
        if nd.label(new)[1] >= n:           # 좁은 목에서는 두 칸 너비로만
            new = track | nd.binary_dilation(line, np.ones((2, 2), bool)) & free
        if nd.label(new)[1] >= n:
            break
        track = new
    lab, n = nd.label(track)
    for i in range(1, n + 1):
        part = lab == i
        if part.sum() < 14 and not (part[0] | part[-1]).any() and not (part[:, 0] | part[:, -1]).any():
            track &= ~part
    old = info['track']
    main[(old | track) & np.isin(main, list(ring))] = 1
    new = track & ~old
    left = turf & ~nd.binary_dilation(new, BOX3)          # 새 길에 닿은 풀밭을 물리고 둘레를 다시 잇는다
    left &= opened(np.pad(left, 8, mode='edge'), 2, 2)[8:-8, 8:-8] | ~nd.binary_dilation(new, BOX3, iterations=3)
    floor[turf & ~left] = (U.DIRT + phase)[turf & ~left]
    redo = nd.binary_dilation(new | turf & ~left, BOX3, iterations=2) & np.isin(main, [1, *grass]) & ~left & ~info['wall']
    main[new & np.isin(main, B.PEBBLES)] = 1
    bank = R.ring(np.pad(~left, 8, mode='edge'), U.TURF_RING, 1)[8:-8, 8:-8]
    main[redo] = bank[redo]
    floor[old & ~track] = (U.DIRT + phase)[old & ~track]
    floor[track] = (U.TRACK + phase)[track]
    edge = R.ring(np.pad(track, 8, mode='edge'), U.TRACK_RING, 1)[8:-8, 8:-8]
    on = track & (main == 1)
    main[on] = edge[on]
    info['track'] = track


def shape(q, go, body, high, room, where, seed):
    """방 하나의 땅 모양. where = 있는 방들."""
    rx, ry = room
    joins = {s: 1 + int(np.random.default_rng([x, ry, k]).integers(0, 2)) for s, x, k in (('L', rx - 1, 0), ('R', rx, 1))
             if s in R.SIDES[q] and (x + (s == 'R'), ry) in where}
    g = U.land(go, body, high, R.SIDES[q], np.random.default_rng([72, rx, ry, seed]), joins, THINGS.get(room, ()), TONGUE.get(room), TURNS.get(room, ()))
    g['things'] = [(x + 8, y + 8, sort) for x, y, sort in THINGS.get(room, ())]
    border = np.zeros((SH + 16, SW + 16), bool)     # 옆방과 맞닿는 변: 풀밭이 잘려 보이지 않게 그 앞에서 맺는다
    for dx, dy, at in ((-1, 0, np.s_[:, :9]), (1, 0, np.s_[:, -9:]), (0, -1, np.s_[:9]), (0, 1, np.s_[-9:])):
        if (rx + dx, ry + dy) in where:
            border[at] = True
    near = nd.distance_transform_cdt(~border, 'chessboard')
    g['border'] = border | (near <= 3) & (near < 2.5 + R.noise(np.random.default_rng([7, rx, ry]), SH + 16, SW + 16, 1.4) * 1.5)
    g['via'] = VIA.get(room, ())
    refine(g, chasm(q), deepcopy(g['rng']))
    g['q'] = q
    U.K.trace(q, *(g[k] for k in ('kind', 'lvl', 'd', 'n')))
    return g


def picture(g, q, t2):
    """방 하나의 (바닥, 칸, 위, 위 깊이)와 검사용 값. t2 = 고원 위의 층."""
    zone = chasm(q)
    if zone.any():
        g['mood'] = dict(g['mood'], up=0)
        t2 = t2 & ~nd.binary_dilation(zone, np.ones((5, 5), bool))
        t2 = opened(K.settle(t2, t2), 2, 4)
        lab, _ = nd.label(t2)
        t2 &= (np.bincount(lab[8:-8, 8:-8].ravel(), minlength=lab.max() + 1) >= 12)[lab]
    pics, info = U.paint(g, t2, np.zeros_like(t2))
    pics[2] = GREY[pics[2]]
    if zone.any():
        big = [np.pad(a, 8, mode='edge') for a in pics]
        info['pit'], info['cut'] = (a[8:-8, 8:-8] for a in abyss(g, zone, big))
        pics = [a[8:-8, 8:-8] for a in big]
    mend(pics, info, np.random.default_rng(5))
    return pics, info


def climb(M, O, N, out, wd, infos=None):
    """J#72 의 (maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    rec, table, cp = O.rec(wd[0]), O.rec(wd[1]), O.rec(wd[3])
    walk = R.Walk(rec, cp)
    v = walk.v & 63
    mask = np.where(walk.v >= C, walk.mask[(walk.v >> 6) & 511], 0)
    tops = v + np.where(mask >> 6 & 1, 6, mask >> 1 & 1)
    users = defaultdict(list)
    for i in range(256):
        if not table[i * 10] & 0x80:
            users[table[i * 10] & 31].append((i % 16, i // 16))
    parts = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
    reach = sorted(R.room_reach(walk, rec, table).items())
    where = {r: (16 + r[1] * SH, 16 + r[0] * SW) for q, _ in reach for r in users[q]}
    world = np.zeros((32 + 16 * SH, 32 + 16 * SW), bool)
    lands, uncover = {}, []
    for q, places in reach:
        x0, y0 = (q & 3) * SW, (q >> 2) * SH
        go, body, _ = J.ground(places, x0, y0, SH, SW)
        for i, room in enumerate(users[q]):
            g = lands[room] = shape(q, go, body, tops[y0:y0 + SH, x0:x0 + SW], room, where, SEEDS.get(room, 0))
            g['mood'] = MOODS[(i + q) % 3]
            y, x = where[room]
            world[y:y + SH, x:x + SW] = g['t'][8:-8, 8:-8]
        for y, x in zip(*np.nonzero(body)):
            k = int(walk.v[y0 + y, x0 + x])
            if k >= C:
                uncover += ['uncover\t%s\t%d\t%d\t%d' % (CLIMB, x0 + x, y0 + y, i) for i in np.nonzero(parts[(k >> 6) & 511][:14])[0]]
    high = layers(world, where, np.random.default_rng(72))
    deco = 'road_' + CLIMB.replace('#', '_')
    base, lines = J.blank(walk), ['scene\t%s\t%d\t%d\t%s\t-' % (CLIMB, TILES, COMP, deco)]

    def save(name, cells):
        np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', name + '.bin'))
    for q, _ in reach:
        x0, y0 = (q & 3) * SW, (q >> 2) * SH
        for i, room in enumerate(users[q]):
            cells = J.blank(walk) if i else base
            y, x = where[room]
            box = np.s_[y - 8:y + SH + 8, x - 8:x + SW + 8]
            pics, info = picture(lands[room], q, high[box])
            for a, b in zip(cells[1:], pics):
                a[y0:y0 + SH, x0:x0 + SW] = b
            if infos is not None:
                infos[CLIMB, room] = dict(info, cells=[a[y0:y0 + SH, x0:x0 + SW].copy() for a in cells], at=(x0, y0))
            if i:
                name = '%s_%d_%d' % ((deco,) + room)
                save(name, cells)
                lines.append('room\t%s\t%d\t%d\t%s' % (CLIMB, *room, name))
    save(deco, base)
    ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines + ['made\t' + CLIMB] + uncover, [(CLIMB, M.tag(wd[0]), '299', '-', '-', '-', '대계곡(great_valley.py): t%d c%d %s' % (TILES, COMP, deco))]


# ---- J#93 ----
HILL = CS.hill_look(495, (298,))
HILL.rock, HILL.stone = 0x1d6, 0x1f6               # 이 배치의 절벽과 흙에 맞는 갈색 바위
# 굴 입구의 나무 문틀(배치 298 의 70..73, 1..5)
CS.GATES[495] = ((0x31, 0x31, 0x31, 0x31), (0x104, 0x105, 0x105, 0x106), (0x107, 0x114, 0x114, 0x107), (0x107, 0x124, 0x124, 0x107), (0x117, None, None, 0x117))
AREA = (32, 0, 32, 32)
DOORS = ((32, 23), (47, 1))                      # 왼쪽 출구, 굴 입구
# 길 가운데의 막힌 두 칸에 선 마른 나무(줄기의 왼쪽 칸)
DEAD = ((43, 11), (52, 25), (37, 25), (44, 17))
BARE = ((44, 15), (44, 16), (44, 17))            # 그 나무 뒤에 가려 돌을 두지 않는 막힌 칸
TREE = {(x - 1, y - 4): 16 * y + 0xc + x for y in range(6) for x in range(4) if (x, y) not in ((0, 0), (0, 3), (3, 5))}
HILLTOP = ((CS.DEAD_TREE, 60, 6),)
MOUTH = {GATE: (HILL, (AREA, DOORS), {AREA[:2]: CS.Plan(trees=HILLTOP, mouth=DOORS[1])}, {})}


def gate(M, O, N, out, wd):
    """J#93 의 (maps.tsv 줄, report 줄): cave_scenes 의 산길에 나무, 돌길, 절벽 밑의 풀을 더한다."""
    lines, report = CS.build(M, O, N, out, [(GATE, wd)], MOUTH, '대계곡(great_valley.py)')
    path = os.path.join(out, 'deco', 'cave_' + GATE.replace('#', '_') + '.bin')
    a = np.fromfile(path, '<u2').reshape(H, W, 5).astype(int)
    x0, y0, w, h = AREA
    rec = O.rec(wd[0])
    walk = R.Walk(rec, O.rec(wd[3]))
    go = np.zeros((h, w), bool)
    for x, y, _ in CS.screens((AREA, DOORS), walk, rec, None)[0][4]:
        for c in (0, 1):
            if x + c < x0 + w:
                go[y - y0, x + c - x0] = True
    floor, main, top, depth = (a[y0:y0 + h, x0:x0 + w, k] for k in range(1, 5))
    wall = main >= C
    for x, y in BARE:
        assert top[y - y0, x - x0] == HILL.stone and not go[y - y0, x - x0], (x, y)
        top[y - y0, x - x0] = NONE
    for x, y in DEAD:
        x, y = x - x0, y - y0
        assert not go[y, x:x + 2].any(), (x, y)
        z = 7
        for (dx, dy), k in TREE.items():
            top[y + dy, x + dx], depth[y + dy, x + dx] = k, FLAT if dy > 0 else z + min(1 - dy, 5)
    rng = np.random.default_rng(298)
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    mx, my = DOORS[1][0] - x0, DOORS[1][1] - y0
    # 돌길: 왼쪽 출구에서 굴 입구까지
    bare = go & ~wall & (yy > my + 3)
    far = nd.distance_transform_edt(np.pad(~wall, 8, mode='edge'))[8:-8, 8:-8]
    big = np.pad(bare, 8, mode='edge')
    plain = nd.binary_erosion(big, BOX3)
    ends = [(DOORS[0][1] - y0 + 8, 8), (my + 5 + 8, mx + 8)]
    track = K.route(plain, big, ends, np.ones(big.shape, bool), rng)
    track[:, :9] = track[:, 8:9]
    track = same_outside(R.drop_small(opened(J.rough(track, rng) | track, 2, 2), 12))[8:-8, 8:-8] & bare
    door = (yy > my + 3) & (yy < my + 7) & (xx >= mx) & (xx < mx + 2)
    must = nd.binary_dilation(track | door, BOX3) & ~wall
    # 절벽 밑을 따라 누런 풀, 가운데는 흙
    rough = R.noise(rng, h, w, 1.5)
    dark = (far + rough * 1.1 >= 2.2) & ~wall | must
    dark = opened(R.drop_small(opened(dark, 2, 3) | opened(dark, 3, 2), 12), 2, 2) & ~wall | must
    dark = ~R.drop_small(~dark & ~wall, 6) & ~wall
    light = ~dark & ~wall
    main[np.isin(main, list(CS.TUFT.values()))] = 1
    for on, base, ring in ((track, U.TRACK, U.TRACK_RING), (dark & ~track, HILL.base, U.TURF_RING)):
        whole = dark if base == HILL.base else on
        edge = R.ring(np.pad(whole | wall if base == HILL.base else whole, 8, mode='edge'), ring, 1)[8:-8, 8:-8]
        floor[on] = (base + phase)[on]
        on = on & (main == 1)
        main[on] = edge[on]
    under = wall & nd.binary_dilation(light, BOX3) & ((floor & ~0x33) == HILL.base)       # 테두리 돌 틈으로 비치는 바닥
    floor[light | under] = (U.TURF + phase)[light | under]
    a.astype('<u2').tofile(path)
    return lines, report


def build(M, O, N, out, recs, infos=None):
    lines, report = [], []
    for name, wd in recs:
        l, p = climb(M, O, N, out, wd, infos) if name == CLIMB else gate(M, O, N, out, wd)
        lines += l
        report += p
    return lines, report
