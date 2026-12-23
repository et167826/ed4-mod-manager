"""필딘–보른 왕도도로(J#47) 중앙 남쪽 세 방 (5,11)·(6,11)·(7,11)의 바닷가.

king_road.py 가 길 전체를 그린 뒤 이 세 방만 다시 그린다. 걷는 칸과 높이는 구4 그대로다: 풀밭이 턱 없이 모래밭으로
이어지고, 구4 에서 걸을 수 있는 아래쪽 줄이 얕은 물이 된다. 막힌 칸은 다른 방처럼 나무·바위기둥·바위, 화면 아래로 이어진
막힌 자리는 깊은 물이다. 모래밭에는 신4 처럼 게가 돌아다니고(maps.tsv critters 줄), 물에 들어간 주인공의 발치가 비친다(wade 줄).
"""
import os

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import road_scenes as R

ROOMS = ((5, 11), (6, 11), (7, 11))
NW = 96                             # 세 방의 너비
SEED = 53
HEIGHT = 3                          # 인물이 서는 높이


def line(*spans):
    """(칸 수, 값) 을 이어 붙인 칸별 값."""
    out = [v for n, v in spans for _ in range(n)]
    assert len(out) == NW, len(out)
    return np.array(out)


# 모래밭이 시작되는 줄
SAND = line((4, 9), (4, 8), (5, 9), (4, 8), (5, 7), (3, 8), (5, 9), (4, 10), (5, 9), (6, 8), (4, 9), (3, 10), (6, 9), (5, 8), (4, 9),
            (4, 10), (6, 9), (4, 8), (5, 7), (3, 8), (4, 9), (3, 8))
# 물가가 시작되는 줄
SHORE = line((6, 13), (6, 12), (8, 11), (6, 12), (10, 13), (6, 12), (8, 11), (6, 12), (8, 13), (8, 12), (10, 11), (6, 12), (8, 12))
FRINGE = 0x3f4                      # 0x09 에서 떨어진 풀 한 포기를 뺀 것(king_road.Tiles)
# 모래에 묻힌 나뭇조각·조개껍질(걷는 데 걸리지 않는다)
ON_SAND = ((0x239, 13), (0x23c, 24), (0x23a, 38), (0x23b, 45), (0x23c, 56), (0x239, 68), (0x23b, 77), (0x23a, 86))
# 게(신4 CHR.DAT 814, 배치 236 의 네 마리): 방, 처음 자리, 돌아다니는 네모. 칸은 세 방을 이은 칸
CRABS = (((5, 11), (27, 10), (25, 10, 29, 11)), ((6, 11), (55, 10), (53, 10, 61, 11)), ((6, 11), (59, 11), (53, 10, 61, 11)),
         ((7, 11), (70, 10), (65, 10, 73, 10)))
CRAB_CHIPS = (0, 1, 2, 3, 0, 1, 4, 5)   # 왼쪽·위·오른쪽·아래 두 장씩
SHALLOW = (0x260, 0x322)            # 물가와 얕은 물의 합성(물결 프레임 포함)


def deep_tiles(deep):
    """깊은 물의 타일: 윗변과 왼쪽 위·오른쪽 위 모서리."""
    top = deep & ~R.shift(deep, 0, -1)
    k = np.where(top, np.where(~R.shift(deep, -1, 0), 0x2d2, np.where(~R.shift(deep, 1, 0), 0x2d4, 0x2d3)), 0x2e4)
    k[1:] = np.where((k[:-1] == 0x2d2) & ~top[1:], 0x2e2, k[1:])
    return np.where(deep, k, 0)


def bay_painter(K, whole, seed):
    """세 방을 다시 그린 Painter. whole = 길 전체를 그린 Painter."""
    P = K.PAD
    x0, y0 = P + ROOMS[0][0] * K.SW, P + ROOMS[0][1] * K.SH
    here = np.s_[y0:y0 + K.SH, x0:x0 + NW]
    rows = np.arange(-P, K.SH + P)[:, None]
    wide = np.s_[y0 - P:y0 + K.SH + P, x0:x0 + NW]
    p = K.Painter(whole.go, whole.body, {r: whole.rooms[r] for r in ROOMS}, np.random.default_rng(seed), whole.ground)
    p.inside = np.zeros(p.go.shape, bool)
    p.inside[here] = True
    go = p.go[wide]

    # 절벽: 모래밭 위쪽은 길 전체 그림 그대로, 아래로는 바깥쪽 두 변만 바다까지
    t = whole.t.copy()
    a = t[wide]
    a[P + 6:, 3:94] = False
    for cols, side in ((np.s_[:4], 1), (np.s_[92:], -1)):
        shut = ~go[:, cols]
        run = np.logical_and.accumulate(shut if side > 0 else shut[:, ::-1], 1)
        a[P + 6:, cols] = (run if side > 0 else run[:, ::-1])[P + 6:]
    a[P + K.SH:, :3], a[P + K.SH:, 93:] = True, True
    t[y0:y0 + K.SH + P, :x0], t[y0:y0 + K.SH + P, x0 + NW:] = True, True
    t = R.high_ground(t, 1) | t & (np.arange(p.h)[:, None] < y0)
    p.t = t
    p.rim, seam = K.rims(t, p.rng)
    p.face = K.faces(t, seam)
    same = np.array([(whole.t[y0 - 8:y0 + 6, x] == t[y0 - 8:y0 + 6, x]).all() for x in range(t.shape[1])])
    keep = same & R.shift(same[None], 1, 0)[0] & R.shift(same[None], -1, 0)[0]
    p.rim[:y0 + 6, keep], p.face[:y0 + 6, keep] = whole.rim[:y0 + 6, keep], whole.face[:y0 + 6, keep]
    p.wall = t | (p.face > 0)
    p.plan = []

    sand = np.zeros(t.shape, bool)
    sand[wide] = rows >= SAND
    p.sand = R.opened(sand & ~p.wall, 2, 2)
    p.low = np.zeros(t.shape, bool)
    p.lip = p.low
    p.stone = whole.stone & ~nd.binary_dilation(p.sand, np.ones((3, 3), bool)) & ~p.wall
    p.stone = R.drop_small(R.opened(p.stone, 2, 2), 4)
    p.ground_tiles()
    p.cliffs()
    p.top[p.has2 & p.inside] = R.NONE
    shore(K, p, x0, y0)
    p.low = p.edge & (p.go | p.deep | p.far)       # 물가 두 줄의 막힌 칸에는 바위가 선다
    p.objects()
    for k, gx in ON_SAND:
        for gy in range(14, 7, -1):
            j, i = y0 + gy, x0 + gx
            if p.sand[j, i] and p.main[j, i] == 1 and p.top[j, i] == R.NONE and p.go[j, i]:
                p.top[j, i] = k
                break
    return p, here


def shore(K, p, x0, y0):
    """모래밭과 풀 테두리, 물가, 깊은 물."""
    sand, wall = p.sand, p.wall
    dark = K.shadows(p.t)
    p.floor = np.where(sand, K.BEACH + p.phase, p.floor)
    fringe = R.ring(sand | wall, 0x08, 1)
    plain = np.random.default_rng(0).random(sand.shape) < 0.8             # 풀 한 포기가 칸마다 되풀이되지 않게
    fringe = np.where((fringe == 0x09) & plain, FRINGE, fringe)
    p.main = np.where(sand, np.where(fringe != 1, fringe, np.where(dark > 0, dark, 1)), p.main)
    p.top = np.where(sand, R.NONE, p.top)

    # 물가 선은 두 칸마다 한 줄씩만 오르내리고, 모래 두 줄은 남긴다
    need = np.maximum(SHORE, SAND + 2).reshape(-1, 2).max(1)
    need = np.append(need, need[-1])
    edge = np.array([max(v - abs(i - j) for j, v in enumerate(need)) for i in range(len(need))])
    for i in range(1, len(edge)):
        edge[i] = max(edge[i], need[i - 1])
    for i in range(len(edge) - 2, -1, -1):
        edge[i] = max(edge[i], edge[i + 1] - 1)
    for i in range(1, len(edge)):
        edge[i] = max(edge[i], edge[i - 1] - 1)
    p.water, p.edge, p.far, p.deep = (np.zeros(sand.shape, bool) for _ in range(4))
    first = np.zeros(NW, int)
    for i in range(NW // 2):
        a, b = edge[i], edge[i + 1]
        f, code = (a, 0x260) if b > a else (a - 1, 0x2c0) if b < a else (a - 1, 0x290)
        for c in (0, 1):
            x = x0 + 2 * i + c
            first[2 * i + c] = f
            for j in range(K.SH - f):
                y = y0 + f + j
                if sand[y, x]:
                    p.main[y, x] = 0x8000 | (code + 16 * j + c if j < 3 else 0x2ff)
                    p.edge[y, x], p.water[y, x], p.far[y, x] = True, j > 0, j > 1
    # 깊은 물: 물속에서 화면 아래까지 막힌 칸
    tail = np.logical_and.accumulate(~p.go[y0:y0 + K.SH, x0:x0 + NW][::-1], 0)[::-1]
    deep = np.vstack([tail, np.ones((4, NW), bool)]) & (np.arange(K.SH + 4)[:, None] >= first + 3)
    p.deep[y0:y0 + K.SH + 4, x0:x0 + NW] = R.opened(deep, 2, 2)
    p.main = np.where(p.deep & sand, deep_tiles(p.deep), p.main)


def crab_chips(N):
    """신4 인물 시트의 칩 (n, 16, 16, 4) RGBA: 16행 × (u16 투명 마스크, u16, u16 RGB555 × 16), 나머지는 안 쓴다."""
    px = np.frombuffer(N.entry('CHR.DAT', 814), np.uint8).reshape(-1, 832)[:, :576].copy().view('<u2').reshape(-1, 16, 18).astype(int)
    rgb = [((px[..., 2:] >> sh) & 31) * 255 // 31 for sh in (10, 5, 0)]
    seen = (px[..., :1] >> (15 - np.arange(16)) & 1) == 0
    return np.stack([c * seen for c in rgb] + [seen * 255], -1).astype(np.uint8)


def lines(K, N, out, screens):
    """maps.tsv wade·critters 줄과 critters/crab.png."""
    os.makedirs(os.path.join(out, 'critters'), exist_ok=True)
    chips = crab_chips(N)
    Image.fromarray(np.concatenate([chips[k] for k in CRAB_CHIPS], 1), 'RGBA').save(os.path.join(out, 'critters', 'crab.png'))
    res = ['wade\t%s\t%x\t%x' % ((K.SCENE,) + SHALLOW)]
    for room in ROOMS:
        q = screens[room]
        dx, dy = (q & 3) * K.SW - (room[0] - ROOMS[0][0]) * K.SW, (q >> 2) * K.SH
        spots = ['%d,%d,%d,%d,%d,%d' % (x + dx, y + dy, a + dx, b + dy, c + dx, d + dy) for r, (x, y), (a, b, c, d) in CRABS if r == room]
        res.append('critters\t%s\t%d\t%d\t%d\tcrab\t%s' % ((K.SCENE,) + room + (HEIGHT, ';'.join(spots))))
    return res
