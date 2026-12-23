"""뉴보른–기아 왕도도로(J#66)를 신4 알테가도(배치 276~279, 타일셋 268·합성표 155) 그림으로 짠다.

필딘–보른 왕도도로(king_road.py)처럼 방을 지도에 놓인 자리대로 한 장에 펴서 그리고 방마다 잘라 maps.tsv room 줄로 준다.
  - 갈 수 있는 칸: 흙바닥. 가운데로 출구를 잇는 돌길, 절벽 밑에 키 큰 풀(지나다닌다)
  - 막힌 칸: 풀이 덮인 고원과 돌벽. 신4 처럼 테두리가 한 칸씩 비스듬히 꺾이고 곳곳에 V 자 틈이 있다. 안쪽에는 한 층 더
  - 고원의 뒤쪽 테두리는 구4 의 바위 윗부분처럼 갈 수 있는 칸을 두 칸까지 덮고, 그 뒤로 들어간 인물은 가려진다
  - 고원이 안 들어가는 막힌 칸: 구4 에서 바위기둥이 서 있던 자리에는 신4 의 바위기둥, 나무가 서 있던 자리에는 나무
걷는 판정은 구4 그대로다.
"""
import os
from heapq import heappop, heappush

import numpy as np
from scipy import ndimage as nd

import jijiki_road as J
import king_road as K
import road_scenes as R
import ship_scenes
from king_road import H, PAD, SH, SW, W
from road_scenes import FLAT, KEEP_OLD, NONE, ring, shift

SCENE, TILES, COMP = 'J#66', 268, 155
SEED = 66
C = 0x8000
STONE, DIRT, TURF = 0xc0, 0xc4, 0xc8            # 바닥 4×4 무늬의 첫 타일: 돌길, 흙, 고원의 풀
COVER = 2                                        # 고원 윗부분이 덮을 수 있는 갈 수 있는 칸의 줄 수
BOX3 = np.ones((3, 3), bool)
PEBBLES = (2, 3, 4)
TUFT = ((0x70, 0x71, 0x72), (0x60, 0x61, 0x62), (0x80, 0x81, 0x82))     # 키 큰 풀의 합성: 윗줄, 가운뎃줄, 아랫줄

# 물건: 칸 (dx, dy) → 타일. dy 0 = 막힌 맨 아랫줄. 배치 276~279 에 선 것과 칸마다 같다
TREE = {(1, -5): 0x6c, (2, -5): 0x6a, (3, -5): 0x6b,
        **{(i, -4): 0xc + i for i in range(4)}, (4, -4): 0x7f, **{(i, -3): 0x1c + i for i in range(4)}, (4, -3): 0x1b,
        **{(i, -2): 0x2c + i for i in range(4)}, (4, -2): 0x2b, **{(i, -1): 0x3c + i for i in range(4)},
        **{(i, 0): 0x4c + i for i in range(4)}, **{(i, 1): 0x5c + i for i in range(4)}}
SPIRE = {(0, -4): 0x7d, (1, -4): 0x7e, **{(i, j - 3): 0x8d + 16 * j + i for j in range(4) for i in range(3)}}
CRAG = {(i, j - 2): 0x3a + 16 * j + i for j in range(3) for i in range(2)}
# 이름 → (그림, 막힌 칸이어야 하는 밑동, 바닥에 깔려 인물이 밟는 칸)
THINGS = {'tree': (TREE, ((1, 0), (2, 0)), ((0, 0), (3, 0), (0, 1), (1, 1), (2, 1), (3, 1))),
          'spire': (SPIRE, ((0, -1), (1, -1), (2, -1), (1, 0)), ((0, 0), (2, 0))),
          'crag': (CRAG, ((0, 0), (1, 0)), ())}
FULL = {'tree': ((0, 0), (1, 0), (2, 0), (3, 0), (1, -1), (2, -1)), 'spire': ((0, -1), (1, -1), (2, -1), (1, 0), (0, -2), (1, -2), (2, -2)),
        'crag': ((0, 0), (1, 0), (0, -1), (1, -1))}      # 막힌 까닭이 보이는 칸
# 한 칸 폭으로 막힌 자리에 서는 것: 그림을 통째로 왼쪽으로 반 칸 옮긴다. (왼쪽 타일, 오른쪽 타일) → 빈 번호
def half(cells):
    return {(x, y): (cells.get((x, y), 0), cells.get((x + 1, y), 0)) for a, y in cells for x in (a - 1, a)}


HALVES = {'tree': half(TREE), 'crag': half(CRAG)}
SPARE = [*range(0x100, 0x200)]
HALF = dict(zip(sorted({p for t in HALVES.values() for p in t.values()}), SPARE))
THINGS['tree_h'] = ({at: HALF[p] for at, p in HALVES['tree'].items()}, ((1, 0),), tuple((x, 0) for x in (-1, 0, 2, 3)) + tuple((x, 1) for x in range(-1, 4)))
THINGS['crag_h'] = ({at: HALF[p] for at, p in HALVES['crag'].items()}, ((0, 0),), ((-1, 0), (1, 0)))
FULL['tree_h'], FULL['crag_h'] = ((0, 0), (1, 0), (2, 0), (1, -1)), ((0, 0), (0, -1))

# 길 가운데의 막힌 자리에 서는 물건: 화면 번호 → 자리마다 고를 수 있는 묶음들. 같은 화면을 쓰는 방끼리 돌아가며 고른다
def pillar(x, y, tall=True):
    """두 칸 폭의 자리 (x, y): 바위기둥이나 나무."""
    return [[('crag', x, y)], [('tree', x - 1, y)]] if tall else [[('crag', x, y)]]


def post(x, y, tall=True):
    """한 칸 폭의 자리."""
    return [[('crag_h', x, y)], [('tree_h', x - 1, y)]] if tall else [[('crag_h', x, y)]]


def clump(x, y, right=True):
    """폭 여섯 칸, 두 줄의 자리. (x, y) = 왼쪽 아래 칸, right = 윗줄의 오른쪽 끝도 막혔는가."""
    return [[('spire', x, y), ('spire', x + 3, y) if right else ('crag', x + 4, y)], [('tree', x, y - 1), ('crag', x + 4, y)], [('tree', x + 2, y - 1), ('crag', x, y)]]


MIDDLE = {
    0: [pillar(17, 9)],
    1: [post(8, 6), pillar(11, 6), post(22, 7)],
    2: [pillar(23, 6), pillar(10, 7), clump(14, 10)],
    3: [[[('spire', 4, 5), ('tree', 7, 5)], [('crag', 4, 4), ('tree', 6, 5)], [('spire', 5, 5), ('crag', 9, 5)]],
        pillar(21, 4, False), post(18, 5), pillar(6, 8), pillar(15, 10)],
    4: [post(9, 7), [[('spire', 7, 11), ('crag', 10, 12)]], pillar(20, 12)],
    5: [[[('spire', 13, 6), ('spire', 17, 6)], [('crag', 16, 5), ('spire', 13, 6), ('crag', 18, 6)]], pillar(3, 8), post(14, 8, False), pillar(11, 9),
        [[('spire', 18, 11)], [('tree', 18, 10)]], pillar(7, 10, False)],
    6: [post(21, 4, False), [[('tree', 11, 11)], [('crag', 12, 11)]], post(24, 12)],
    7: [pillar(4, 4, False), clump(8, 6), [[('crag', 17, 7), ('spire', 19, 6), ('crag', 22, 6)], [('crag', 17, 7), ('tree', 20, 6)]], clump(10, 10, False), post(12, 12)],
    8: [post(6, 4, False), pillar(18, 4, False), [[('spire', 7, 7), ('crag', 10, 7)], [('tree', 8, 6)]], pillar(5, 9), post(9, 9, False)],
    9: [pillar(7, 4, False), [[('spire', 23, 6)], [('tree', 23, 5)]]],
    10: [pillar(5, 4, False)],
    11: [pillar(22, 10), post(19, 12)],
    12: [[[('tree', 5, 5), ('crag', 10, 4)], [('spire', 5, 6), ('crag', 8, 4), ('crag', 10, 4)]], clump(21, 8, False), pillar(24, 11), pillar(16, 13)],
    13: [[[('spire', 17, 9), ('crag', 20, 8), ('crag', 25, 9), ('spire', 23, 12)], [('crag', 17, 9), ('tree', 19, 8), ('crag', 25, 9), ('spire', 23, 12)]], [[('spire', 5, 12)], [('tree', 5, 11)]]],
    14: [clump(11, 7), [[('spire', 5, 9), ('spire', 8, 9), ('crag', 11, 9), ('spire', 6, 12)], [('tree', 5, 8), ('crag', 9, 9), ('crag', 11, 9), ('spire', 6, 12)]],
         [[('crag', 20, 8), ('tree', 22, 10)], [('crag', 20, 8), ('crag', 25, 9), ('spire', 22, 11)]], [[('tree', 12, 11), ('crag', 16, 12)], [('crag', 11, 12), ('tree', 13, 11)]]]}
# 낮은 고원도 앉힐 수 있는 자리: 화면 번호 → 위 MIDDLE 의 몇째 자리인가, 그 덩이의 한 칸
KNOLL = {2: {2: (16, 9)}, 3: {0: (7, 4)}, 5: {0: (14, 5)}, 7: {1: (10, 5), 2: (21, 5), 3: (12, 9)}, 8: {2: (9, 6)}, 12: {0: (6, 5), 1: (23, 7)}, 13: {0: (18, 8)}, 14: {0: (13, 6), 1: (7, 8), 2: (23, 9), 3: (14, 11)}}
ISLAND = 200        # 이보다 작은 막힌 덩이는 길 가운데의 것
BIG = 28            # 이 칸 수부터는 늘 낮은 고원
ENEMIES = ((84, 58), (20, 58), (52, 57), (9, 60), (18, 54))      # 돌아다니는 적이 처음 서는 칸

SIGNS = {(4, 3): (20, 9), (4, 7): (18, 6), (10, 9): (20, 10), (11, 7): (20, 10), (13, 7): (20, 9), (14, 7): (9, 12)}     # 방마다 석비·팻말이 서는 칸(두 칸 너비, 세 줄)


def ups(t, n):
    """칸마다 위쪽으로 높은 땅까지의 거리(0 = 높은 땅, 9 = n 칸 안에 없음)."""
    out = np.full(t.shape, 9, np.int8)
    for d in range(n, 0, -1):
        out[d:][t[:-d]] = d
    out[t] = 0
    return out


class Shape:
    """막힌 칸에 고원을 앉힌다. 신4 절벽 타일로 그릴 수 있는 모양만 두고, 곧은 테두리와 덮이지 않은 막힌 칸이 적은 쪽으로 조금씩 고친다."""
    def __init__(self, no, free, shut, mood, want, straight=1.0, heat=0.8):
        self.heat = heat
        self.foot = shift(free, 0, 2)       # 아래쪽 테두리는 그 앞면이 보이는 자리까지
        self.no, self.free, self.shut, self.mood, self.want, self.straight = no, free, shut, mood, want, straight

    def cost(self, t, s):
        """잘라 낸 자리 s 의 고원 t. 그릴 수 없으면 None."""
        no = self.no[s]
        core = np.s_[4:-4, 3:-3]
        u = ups(t, 4)
        wall = u <= 3
        go = ~no
        over = t & go
        if over.any():
            if (over & self.shut[s])[core].any() or (over[:-2] & go[1:-1] & go[2:])[2:-2, 3:-3].any():
                return None
        face = wall & ~t
        if (face & go)[core].any():
            return None
        # 앞면 밑으로 바닥이 두 줄 이상 보인다
        v = u.copy()
        low = ~t[:-1] & t[1:]
        for d in (1, 2, 3, 4):
            if (low & (v[:-1] == d))[4:-3, 3:-3].any():
                return None
        # 두 줄 세 칸짜리 네모로 이루어지고, 벽 사이 틈은 두 칸 이상
        a = t[:-1] & t[1:]
        a = a[:, :-2] & a[:, 1:-1] & a[:, 2:]
        cov = np.zeros(t.shape, bool)
        for j in (0, 1):
            for i in (0, 1, 2):
                cov[j:j + a.shape[0], i:i + a.shape[1]] |= a
        if (t & ~cov)[core].any() or (~wall[:, 1:-1] & wall[:, :-2] & wall[:, 2:])[core].any():
            return None
        c = (~wall * self.want[s])[core].sum() * 1.0 + over[core].sum() * 0.25 - (t * self.mood[s])[core].sum()
        seen = self.free[s]
        foot = self.foot[s]
        for e, view in ((t[1:-1, 1:-1] & ~t[:-2, 1:-1], seen), (t[1:-1, 1:-1] & ~t[2:, 1:-1], foot)):
            e = e & view[1:-1, 1:-1]
            r3 = e[:, 2:] & e[:, 1:-1] & e[:, :-2]
            c += self.straight * (0.5 * r3[3:-3, 1:-1].sum() + 6 * (r3[:, 2:] & r3[:, :-2])[3:-3].sum())
        for e in (t[1:-1, 1:-1] & ~t[1:-1, :-2], t[1:-1, 1:-1] & ~t[1:-1, 2:]):
            e = e & seen[1:-1, 1:-1]
            r3 = e[2:] & e[1:-1] & e[:-2]
            c += self.straight * (0.6 * r3[2:-2].sum() + 6 * (r3[2:] & r3[:-2])[1:-1].sum())
        return c

    def run(self, t, rng, tries, spots):
        """spots = 고쳐 볼 칸들."""
        h, w = t.shape
        sizes = ((1, 4), (1, 6), (2, 5), (4, 1), (6, 1), (3, 7), (6, 4), (1, 1), (1, 2), (2, 1), (2, 2), (1, 3), (3, 1), (2, 3), (3, 2), (3, 3), (2, 4), (4, 3), (3, 5), (5, 4))
        pick = rng.integers(0, len(spots), tries)
        kind = rng.integers(0, len(sizes), tries)
        luck = rng.random(tries)
        put = rng.random(tries) < .5
        for n in range(tries):
            y, x = spots[pick[n]]
            b, a = sizes[kind[n]]
            if y < 9 or x < 9 or y + b + 9 > h or x + a + 9 > w:
                continue
            box = t[y:y + b, x:x + a]
            if box.all() if put[n] else not box.any():
                continue
            s = np.s_[y - 8:y + b + 8, x - 7:x + a + 7]
            new = t[s].copy()
            new[8:8 + b, 7:7 + a] = put[n]
            got = self.cost(new, s)
            if got is None:
                continue
            was = self.cost(t[s], s)
            heat = self.heat * (1 - n / tries) ** 2 + 0.02
            if was is None or got <= was or luck[n] < np.exp((was - got) / heat):
                t[s] = new
        return t


def filled(no, shut, rows=3):
    """막힌 칸 no 에 앞면 rows 줄을 남기고 가장 넓게 앉힌 고원. 윗부분은 shut 이 아닌 갈 수 있는 칸을 COVER 줄까지 덮는다."""
    room, near = no.copy(), no
    for _ in range(COVER):
        near = shift(near, 0, 1)
        room |= near & ~no & ~shut & (shift(room, 0, 1))
    face = np.logical_and.reduce([shift(no, 0, d) for d in range(1, rows + 1)])
    t = room.copy()
    while True:
        new = t & (shift(t, 0, 1) | face)
        new = R.opened(new, 2, 3)
        u = ups(new, rows + 1)
        new &= ~((u == 0) & np.logical_or.reduce([shift(u, 0, -1) == d for d in range(1, rows + 2)]))      # 앞면 바로 밑에 붙은 고원은 물린다
        if (new == t).all():
            return t
        t = new


def filled_again(k):
    """두 줄 세 칸짜리 네모로 이루어진 데만 남긴다."""
    while True:
        new = R.opened(k, 2, 3)
        if (new == k).all():
            return k
        k = new


def boxy(no, shut):
    """이 덩이에 앉힌 낮은 고원이 네모반듯한가."""
    t = filled(no, shut, 2)
    ys, xs = np.nonzero(t)
    return not len(ys) or t[ys.min():ys.max() + 1, xs.min():xs.max() + 1].all()


def low_faces(t):
    """낮은 고원 t 의 앞면 두 줄: 벽의 가운뎃줄과 밑동."""
    u = ups(t, 3)
    left, right = shift(u, -1, 0), shift(u, 1, 0)
    side = np.where(right > u, 2, np.where(left > u, 0, np.where(right < u, 3, 1)))
    out = 0x40 + 16 * u + side
    out = np.where((u == 2) & (side == 0) & (right != 2), 0x66, out)
    return np.where((u == 1) | (u == 2), out, 0)


class Tiles:
    """N 과 같되 타일셋 TILES 의 빈 번호에 반 칸 옮긴 물건을 넣어 준다."""
    def __init__(self, N, stacks=()):
        self.N, self.sheet = N, N.tiles(TILES).copy()
        t = self.sheet
        assert len(HALF) == len({p for h in HALVES.values() for p in h.values()}) and not any(t[k][..., 3].any() for k in HALF.values())
        for (a, b), k in HALF.items():
            t[k] = np.concatenate([t[i][:, c] if i else np.zeros((16, 8, 4), t.dtype) for i, c in ((a, np.s_[8:]), (b, np.s_[:8]))], 1)
        for (a, b), k in dict(stacks).items():      # 뒤 물건 b 위에 앞 물건 a
            on = t[a][..., 3:] / 255.
            t[k] = np.concatenate([t[a][..., :3] * on + t[b][..., :3] * (1 - on), np.maximum(t[a][..., 3:], t[b][..., 3:])], -1).astype(t.dtype)

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def cheapest(cost, a, b):
    """a 에서 b 까지 가장 싼 길의 칸들."""
    best, todo, prev = {a: 0}, [(0, a)], {}
    while todo:
        d, p = heappop(todo)
        if p == b:
            break
        if d > best[p]:
            continue
        for dx, dy in R.DIRS:
            q = p[0] + dy, p[1] + dx
            if 0 <= q[0] < cost.shape[0] and 0 <= q[1] < cost.shape[1]:
                e = d + cost[q] * (1.4 if dx and dy else 1)
                if e < best.get(q, 1e18):
                    best[q], prev[q] = e, p
                    heappush(todo, (e, q))
    out = [b]
    while out[-1] != a:
        out.append(prev[out[-1]])
    return out


def shadows(t, rows=3):
    """앞면과 옆면의 왼쪽 땅에 지는 그림자."""
    u = ups(t, 5)
    if rows == 2:       # 앞면 두 줄은 가운뎃줄과 밑동
        u = np.where((u > 0) & (u < 9), u + 1, u)
    r, above = shift(u, 1, 0), shift(u, 1, -1)
    out = np.select([r == 3, r == 2, r == 1, (r == 0) & (above == 2), (r == 0) & (above == 1)], [0x58, 0x48, np.where(u == 4, 0x48, 0x38), 0x58, 0x48], 0)
    return np.where(u > 3, out, 0)


class Painter(K.Painter):
    def paint(self):
        self.shape()
        self.things()
        self.paths()
        self.grounds()
        self.cliffs()
        self.fill()
        self.grass()
        self.sink_walls()
        return self

    def sink_walls(self):
        """위 층에 깊이를 적은 칸(나무 뒤의 절벽 등)에서는 합성표의 층도 제 높이로 올라가 절벽이 앞에 선 인물을 덮는다.
        그런 칸의 절벽은 합성 대신 타일 하나로 적어 칸 높이에 눕힌다."""
        for y, x in np.argwhere((self.depth != FLAT) & (self.main >= C) & (self.main != NONE)):
            tiles = [int(t) for t in self.comp[int(self.main[y, x]) - C][:14] if t and t != 1]      # 1 은 빈 타일
            assert len(tiles) == 1, (hex(int(self.main[y, x])), tiles)
            self.main[y, x] = tiles[0]

    # ---- 땅 모양 ----
    def shape(self):
        go, rng, shape = self.go, self.rng, self.go.shape
        self.inside, self.bodies = np.zeros(shape, bool), []        # bodies = 적이 처음 서는 칸
        doors, self.wander = np.zeros(shape, bool), np.zeros(shape, bool)
        for r, q in self.screens.items():
            x, y = self.at(r)
            self.inside[y:y + SH, x:x + SW] = True
            for s in self.rooms[r]:
                doors[{'L': np.s_[y + 3:y + 12, x - 3:x + 3], 'R': np.s_[y + 3:y + 12, x + SW - 3:x + SW + 3], 'U': np.s_[y - 3:y + 3, x + 9:x + 23], 'D': np.s_[y + SH - 3:y + SH + 3, x + 9:x + 23]}[s]] = True
            for a, b in ENEMIES:
                if a // SW == q & 3 and b // SH == q >> 2:
                    self.wander[y + b % SH - 4:y + b % SH + 3, x + a % SW - 2:x + a % SW + 4] = True
                    self.bodies.append((x + a % SW, y + b % SH))
        self.sign = np.zeros(shape, bool)
        for r, (a, b) in SIGNS.items():
            x, y = self.at(r)
            self.sign[y + b - 2:y + b + 1, x + a:x + a + 2] = True
            self.wander[y + b - 3:y + b + 2, x + a - 1:x + a + 3] = True
        lab, _ = nd.label(~go, BOX3)
        size = np.bincount(lab.ravel())
        self.middle = ~go & (size[lab] < ISLAND)
        knoll = self.middle & (size[lab] >= BIG)
        self.choice, turn = {}, {}
        for r, q in sorted(self.screens.items()):
            n = turn[q] = turn.get(q, -1) + 1
            x, y = self.at(r)
            for i, spot in enumerate(MIDDLE[q]):
                kind = KNOLL.get(q, {}).get(i)
                if kind and boxy(lab == lab[y + kind[1], x + kind[0]], go & ~nd.binary_opening(go, np.ones((4, 1), bool))):
                    kind = None
                m = (n + i + q) % (len(spot) + (kind is not None))
                self.choice[r, i] = m
                if m == len(spot):
                    knoll |= lab == lab[y + kind[1], x + kind[0]]
        no = ~go & ~self.middle
        for r, i in self.choice:        # 물건이 서는 칸은 고원이 덮지 않는다
            x, y = self.at(r)
            spot = MIDDLE[self.screens[r]][i]
            if self.choice[r, i] < len(spot):
                for name, a, b in spot[self.choice[r, i]]:
                    for dx, dy in THINGS[name][0]:
                        self.wander[max(y + b + dy, 0), x + a + dx] = True
        tight = go & ~nd.binary_opening(go, np.ones((5, 1), bool))       # 세로로 좁은 길목
        shut = doors | self.wander | tight | nd.binary_dilation(self.middle, BOX3)
        mood = 0.55 * R.noise(rng, *shape, 1.5) + 0.35 * R.noise(rng, *shape, 3)
        want = np.full(shape, 2.2)
        mood[~self.inside] = 0
        t = filled(no, shut)
        near = nd.binary_dilation(go, np.ones((13, 13), bool)) & nd.binary_dilation(self.inside, np.ones((9, 5), bool))
        edge = near & (no | nd.binary_dilation(no, np.ones((7, 3), bool)))
        spots = np.argwhere(edge)
        work = Shape(no, self.inside, shut, mood, want)
        t = work.run(t, rng, 6000 * len(self.rooms), spots)
        lab, _ = nd.label(t)
        t &= np.bincount(lab.ravel())[lab] >= 9
        self.t, self.no = t, no
        self.rim = R.rims(t)
        # 길 가운데의 낮은 고원
        side = no & ~nd.binary_dilation(self.wall_of(t), BOX3)      # 길가에서 큰 고원이 안 들어간 자리
        k = filled(knoll | side, doors | self.wander | nd.binary_dilation(self.wall_of(t), BOX3) | nd.binary_dilation(self.middle & ~knoll, BOX3) | go & ~nd.binary_opening(go, np.ones((4, 1), bool)), 2)
        for _ in range(8):          # 낮은 고원의 앞뒤 변이 다섯 칸보다 곧게 이어지면 한쪽 끝을 줄인다
            cuts = 0
            for edge in (k & ~shift(k, 0, -1), k & ~shift(k, 0, 1)):
                for y, a, b in self.runs(edge, True):
                    if b - a > 5 and k[y, a:b].all():
                        n = max(b - a - 5, 1)
                        left = np.bool_(rng.random() < .5)
                        k[y - 4:y + 5, a:a + n] &= ~left
                        k[y - 4:y + 5, b - n:b] &= left
                        cuts += 1
            k = filled_again(k)
            if not cuts:
                break
        lab, _ = nd.label(k)
        for i, box in enumerate(nd.find_objects(lab), 1):
            if (lab[box] == i).all() and not (knoll & (size[nd.label(~go, BOX3)[0]] >= BIG))[box].any():
                k[box] = False
        self.k = k = R.drop_small(k, 6)
        self.rim = np.where(k, R.rims(k), self.rim)
        self.t = t = t | k
        self.wall = (ups(t & ~k, 3) <= 3) | (ups(k, 2) <= 2)
        self.over = t & go
        # 한 층 위
        deep = nd.binary_erosion(t & no & ~k, BOX3, border_value=1)
        far = nd.distance_transform_cdt(t, 'chessboard')
        mood2 = 0.8 * R.noise(rng, *shape, 2.2) + 0.12 * np.minimum(far, 6) - 0.45
        t2 = R.high_ground(deep & (mood2 > 0), 8)
        spots = np.argwhere(deep & nd.binary_dilation(self.inside, np.ones((9, 9), bool)))
        t2 = Shape(deep, self.inside, np.ones(shape, bool), mood2, np.zeros(shape), 0.8).run(t2, rng, 1200 * len(self.rooms), spots)
        self.t2 = R.drop_small(t2, 10)

    @staticmethod
    def wall_of(t):
        return ups(t, 3) <= 3

    # ---- 물건 ----
    def fits(self, name, x, y, room):
        cells, foot, soft = THINGS[name]
        rx, ry = self.at(room)
        return all(rx <= x + dx < rx + SW and ry <= y + dy < ry + SH for dx, dy in cells if (dx, dy) not in soft or name[:4] == 'tree' and dy)

    def put(self, name, x, y, on_turf=False):
        """밑동이 걸친 칸은 앞에 선 인물이 밟게 칸 층에, 나머지는 위 층에. 겹치는 칸은 뒤 물건 위에 앞 물건을 얹은 한 장으로."""
        cells, foot, soft = THINGS[name]
        for (dx, dy), k in cells.items():
            at = y + dy, x + dx
            if (dx, dy) in soft and not on_turf:
                if not self.wall[at] and self.main[at] == 1:
                    self.main[at] = k
                continue
            base = max((b for a, b in foot if a == dx), default=0)
            old = int(self.top[at])
            if old != NONE:
                pair = (old, k) if y < self.back[at] else (k, old)
                if pair not in self.stacks:
                    self.stacks[pair] = STACK[len(self.stacks)]
                k = self.stacks[pair]
            self.top[at] = k
            self.back[at], self.front[at] = min(self.back[at], y), max(self.front[at], y)
            if not on_turf:
                deep = self.ground + 1 + min(max(base - dy, 0), 4)
                self.depth[at] = deep if self.depth[at] == FLAT else max(deep, self.depth[at])
        for dx, dy in FULL[name]:
            self.shown[y + dy, x + dx] = True
        self.placed.append((name, x, y, on_turf))

    def on_sign(self, name, x, y):
        return any(self.sign[y + dy, x + dx] for dx, dy in THINGS[name][0])

    def things(self):
        """길 가운데의 막힌 자리."""
        shape = self.go.shape
        self.placed, self.stacks, self.shown = [], {}, self.sign.copy()
        self.back, self.front = np.full(shape, 9999), np.full(shape, -1)        # 칸마다 그려진 물건의 밑동 줄: 맨 뒤 것, 맨 앞 것
        for r, q in sorted(self.screens.items()):
            x, y = self.at(r)
            got = [spot[self.choice[r, i]] for i, spot in enumerate(MIDDLE[q]) if self.choice[r, i] < len(spot)]
            for name, a, b in sorted((p for g in got for p in g), key=lambda p: p[2]):
                assert self.fits(name, x + a, y + b, r) and all((~self.go)[y + b + dy, x + a + dx] for dx, dy in THINGS[name][1]), (q, name, a, b)
                if not self.on_sign(name, x + a, y + b):
                    self.put(name, x + a, y + b)

    # ---- 바닥 ----
    def paths(self):
        """방의 출구와 출구를 잇는 돌길. 방 경계를 넘는 자리는 두 방이 함께 정한다."""
        rng, go = self.rng, self.go
        self.roomy = go & ~self.wall & (self.main == 1)
        far = nd.distance_transform_cdt(self.roomy, 'chessboard')
        cost = np.where(go & ~self.wall, 1 + 1.4 * np.abs(R.noise(rng, self.h, self.w, 2.4)) + 4.0 * (far < 3) + 12.0 * (far < 2) + 25.0 * (far < 1), 1e6)
        path, cross = np.zeros(go.shape, bool), {}
        for (rx, ry), sides in self.rooms.items():
            x0, y0 = self.at((rx, ry))
            ends = []
            for s in sides:
                key = (rx + (s == 'R'), ry, 'V') if s in 'LR' else (rx, ry + (s == 'D'), 'H')
                if key not in cross:
                    cross[key] = int(rng.integers(6, 10)) if s in 'LR' else int(rng.integers(13, 19))
                c = cross[key]
                ends.append({'L': (y0 + c, x0), 'R': (y0 + c, x0 + SW - 1), 'U': (y0, x0 + c), 'D': (y0 + SH - 1, x0 + c)}[s])
            box = np.s_[y0:y0 + SH, x0:x0 + SW]
            for goal in ends[1:]:
                for y, x in cheapest(cost[box], (ends[0][0] - y0, ends[0][1] - x0), (goal[0] - y0, goal[1] - x0)):
                    path[y0 + y, x0 + x] = True
        near = nd.distance_transform_edt(~path)
        wide = near <= np.clip(2.1 + 0.8 * R.noise(rng, self.h, self.w, 1.7), 1.0, 3.8)
        wide |= (R.noise(rng, self.h, self.w, 1.5) > 2.0) & (far >= 2)
        wide = J.rough(wide & self.roomy | nd.binary_dilation(path, BOX3) & self.roomy, rng) & self.roomy
        wide |= path & self.roomy
        self.path = path
        self.stone = R.drop_small(R.opened(wide, 2, 2) & (self.main == 1), 14)

    def grounds(self):
        ph = self.phase
        self.floor = np.where(self.stone, STONE + ph, DIRT + ph)
        self.main = np.where(self.stone, ring(self.stone, 0x08, 0x19), self.main)
        dark = np.maximum(shadows(self.t & ~self.k), shadows(self.k, 2))
        self.main = np.where((dark > 0) & ~self.stone & ~self.wall & (self.main == 1), dark, self.main)

    def seams(self, rim, face, share, rows=3):
        """앞뒤 테두리의 곧은 두 칸에 V 자 틈을 낸다. face 는 앞면(없으면 0)."""
        rng = self.rng
        used, first = np.zeros(rim.shape, bool), 0x71 - 16 * rows
        for y, x in zip(*np.nonzero((rim[:-3, :-1] == 0x31) & (rim[:-3, 1:] == 0x31))):
            a, b = np.s_[y, x], np.s_[y, x + 1]
            if used[y - 1:y + 1, x - 1:x + 3].any() or rng.random() > share or (rim[y - 1, x:x + 2] != 0x21).any() or face[y + 1, x] != first or face[y + 1, x + 1] not in (first, first + 2):
                continue
            rim[a], rim[b], rim[y - 1, x], rim[y - 1, x + 1] = 0x34, 0x30, 0x24, 0x23
            for d in range(1, rows + 1):
                row = 0x60 - 16 * (rows - d)
                face[y + d, x + 1] = 0x66 if face[y + d, x + 1] == 0x63 else row
                face[y + d, x] = row + 4
            used[y - 1:y + 1, x:x + 2] = True
        if rows == 2:
            return
        for y, x in zip(*np.nonzero((rim[1:-1, :-1] == 0x11) & (rim[1:-1, 1:] == 0x11))):
            y += 1
            if used[y:y + 2, x - 1:x + 3].any() or rng.random() > share or (rim[y + 1, x:x + 2] != 0x21).any():
                continue
            rim[y, x], rim[y, x + 1], rim[y + 1, x], rim[y + 1, x + 1] = 0x12, 0x10, 0x14, 0x13
            used[y:y + 2, x:x + 2] = True

    def cliffs(self):
        rng = self.rng
        high = self.t & ~self.k
        rim, face = self.rim, K.faces(high, np.zeros(self.t.shape, bool))
        self.seams(rim, face, 0.75)
        face = np.where(self.k | (face > 0), face, low_faces(self.k))
        self.seams(rim, face, 0.75, 2)
        self.face = face
        r2 = R.rims(self.t2)
        f2 = K.faces(self.t2, np.zeros(self.t.shape, bool))
        self.seams(r2, f2, 0.6)
        f2 = np.where(f2 == 0x66, 0x70, np.where(f2 >= 0x60, f2 + 0x10, f2))
        second = np.where((r2 > 0) & (r2 != 0x21), r2, f2)
        top2 = second > 0
        dark = shadows(self.t2)
        second = np.where(~top2 & (dark > 0) & self.t & (rim == 0x21), dark, second)
        # 작은 구멍
        flat = (rim == 0x21) & (second == 0) & ~self.over
        room = nd.binary_erosion(flat | (rim == 0x21) & (r2 == 0x21), np.ones((3, 3), bool))
        ys, xs = np.nonzero(room & self.inside)
        holes = []
        self.hole = np.zeros(self.t.shape, int)
        for i in rng.permutation(len(ys)):
            y, x = int(ys[i]), int(xs[i])
            if len(holes) < 9 and room[y:y + 4, x:x + 2].all() and self.one_room(x, y, 2, 4) and all(abs(x - a) + abs(y - b) > 30 for a, b in holes):
                self.hole[y:y + 4, x:x + 2] = ((0x18, 0x17), (0x28, 0x24), (0x115, 0x105), (0x08, 0x07))
                holes.append((x, y))
        main = np.where(rim > 0, C | (rim - 0x0c), self.main)
        main = np.where(face > 0, C | (face - 0x0c), main)
        main = np.where(face == 0x66, C | 0x64, main)
        self.main = np.where(self.hole > 0, C | self.hole, main)
        self.floor = np.where((rim == 0x21) | (rim == 0x23) | (rim == 0x24), TURF + self.phase, self.floor)
        self.top = np.where(second > 0, second, self.top)
        # 갈 수 있는 칸을 덮은 고원은 그 뒤로 들어간 인물을 가린다
        first = np.zeros(self.t.shape, int)
        for n in range(1, COVER + 1):
            first = np.where((first == 0) & self.over & shift(~self.go, 0, n), n, first)
        assert (first[self.over & self.inside] > 0).all()
        self.top = np.where(self.over, np.where(rim == 0x21, TURF + self.phase, rim), self.top)
        self.depth = np.where(self.over, self.ground + 1 + first, self.depth)
        self.turf = flat & (self.hole == 0) & (self.top == NONE)

    def one_room(self, x, y, w, h):
        return self.inside[y:y + h, x:x + w].all() and (x - PAD) // SW == (x + w - 1 - PAD) // SW and (y - PAD) // SH == (y + h - 1 - PAD) // SH

    def fill(self):
        """고원이 안 들어간 길가의 막힌 칸, 그리고 고원 위의 바위기둥."""
        rng = self.rng
        self.rest = ~self.go & ~self.wall & self.inside
        spots = [(int(x), int(y)) for y, x in np.argwhere(self.rest)]
        rng.shuffle(spots)
        for least, names, lone in ((4, ('tree',), False), (3, ('tree', 'spire'), False), (2, ('crag',), False), (4, ('tree', 'spire'), 1), (3, ('spire', 'tree'), 1), (2, ('crag',), 1), (2, ('spire', 'crag'), 2)):
            if lone:        # 벽에서도 물건에서도 떨어진 빈자리에는 가까이 있어도 하나 더 세운다
                bare = self.rest & ~self.shown & ~nd.binary_dilation(self.shown | self.wall, BOX3)
                if lone == 2:       # 다른 물건과 겹쳐 세우는 것은 네 칸 넘게 빈 데만
                    bare = R.drop_small(bare, 4)
                near = nd.binary_dilation(bare, BOX3)
            for x, y in spots:
                if lone and not near[y, x]:
                    continue
                for name in names:
                    cells, foot, soft = THINGS[name]
                    for fx, fy in foot:
                        ox, oy = x - fx, y - fy
                        at = [(oy + dy, ox + dx) for dx, dy in cells if (dx, dy) not in soft]
                        r = ((x - PAD) // SW, (y - PAD) // SH)
                        if not self.fits(name, ox, oy, r) or any(self.over[p] or self.top[p] != NONE and not (lone == 2 and self.front[p] >= 0) for p in at):
                            continue
                        mixed = [p for p in at if self.top[p] != NONE]
                        if self.on_sign(name, ox, oy):
                            continue
                        if len(self.stacks) + len(mixed) > len(STACK) or mixed and not (all(oy < self.back[p] for p in mixed) or all(oy > self.front[p] for p in mixed)):
                            continue
                        if any(oy >= b and a <= p[1] <= a + 1 and b - 3 <= p[0] <= b for a, b in self.bodies for p in at):
                            continue
                        if any(not self.rest[oy + dy, ox + dx] for dx, dy in foot) or sum(bool(self.rest[oy + dy, ox + dx] and not self.shown[oy + dy, ox + dx]) for dx, dy in FULL[name]) < least:
                            continue
                        if any(self.wall[oy + dy, ox + dx] or self.main[oy + dy, ox + dx] not in (1, 0x38, 0x48, 0x58) for dx, dy in (*soft, *foot)):
                            continue
                        if name == 'tree' and any(n == 'tree' and abs(a - ox) < (5 if lone else 7) and abs(b - oy) < 4 for n, a, b, _ in self.placed):
                            continue
                        if not lone and name != 'tree' and any(n[0] != 't' and abs(a - ox) < 7 and abs(b - oy) < 5 for n, a, b, _ in self.placed):
                            continue
                        for dx, dy in cells:
                            if dy >= 0 and self.main[oy + dy, ox + dx] in (0x38, 0x48, 0x58):
                                self.main[oy + dy, ox + dx] = 1
                        self.put(name, ox, oy)
                        if lone:
                            near &= nd.binary_dilation(self.rest & ~self.shown & ~nd.binary_dilation(self.shown | self.wall, BOX3), BOX3)
                        break
                    else:
                        continue
                    break
        self.left = self.rest & ~self.shown
        ys, xs = np.nonzero(self.turf & self.inside)
        up = []
        for i in rng.permutation(len(ys)):
            name = 'spire' if rng.random() < .68 else 'crag'
            x, y = int(xs[i]), int(ys[i])
            at = [(y + dy, x + dx) for dx, dy in THINGS[name][0]]
            d = min((abs(x - a) + abs(y - b) for a, b in up), default=99)
            if len(up) < 1.0 * len(self.rooms) and (d > 13 or 3 < d < 6 and rng.random() < .3) and all(self.turf[p] and self.top[p] == NONE for p in at) and self.fits(name, x, y, ((x - PAD) // SW, (y - PAD) // SH)):
                self.put(name, x, y, True)
                up.append((x, y))

    def grass(self):
        """절벽 밑의 키 큰 풀과 잔돌."""
        rng = self.rng
        free = self.go & ~self.wall & np.isin(self.main, (1, 0x38, 0x48, 0x58)) & (self.top == NONE) & ~nd.binary_dilation(self.stone, BOX3) & self.inside & ~self.sign
        side = nd.binary_dilation(self.wall, np.ones((5, 5), bool))
        got = []
        ys, xs = np.nonzero(free & side)
        for i in rng.permutation(len(ys)):
            y, x = int(ys[i]), int(xs[i])
            if len(got) > 1.1 * len(self.rooms) or any(abs(x - a) + 2 * abs(y - b) < 17 for a, b in got):
                continue
            yy, xx = np.mgrid[:self.h, :self.w]
            q = np.zeros(free.shape, bool)
            for _ in range(int(rng.integers(1, 4))):
                q |= ((xx - x - rng.uniform(-2.5, 2.5)) / rng.uniform(1.4, 2.6)) ** 2 + ((yy - y - rng.uniform(-1.6, 1.6)) / rng.uniform(1, 1.9)) ** 2 <= 1
            q = nd.binary_opening(q & free, np.ones((2, 3), bool))
            lab, n = nd.label(q)
            if n != 1 or q.sum() < 6:
                continue
            up, down, left, right = (shift(q, *d) for d in ((0, -1), (0, 1), (-1, 0), (1, 0)))
            for j, i_ in zip(*np.nonzero(q)):
                self.main[j, i_] = C | TUFT[0 if not up[j, i_] else 2 if not down[j, i_] else 1][0 if not left[j, i_] else 2 if not right[j, i_] else 1]
            free &= ~q
            got.append((x, y))
        for y, x in zip(*np.nonzero(free & (self.main == 1))):
            if rng.random() < 0.02:
                self.main[y, x] = PEBBLES[rng.integers(3)]


STACK = SPARE[len(HALF):]


def make(M, O, N, out, wd, seed=SEED):
    """(maps.tsv 줄, 그린 결과)."""
    walk, places, screens, rooms, go, body, ground = K.layout(O, wd)
    step = dict(L=(-1, 0), R=(1, 0), U=(0, -1), D=(0, 1))
    for (rx, ry), ss in rooms.items():      # 다른 장면으로 나가는 변에서는 길이 화면 밖으로도 이어진다
        x, y = PAD + rx * SW, PAD + ry * SH
        for s in ss:
            if (rx + step[s][0], ry + step[s][1]) in rooms:
                continue
            a, b = {'L': (np.s_[y:y + SH, x - PAD:x], np.s_[y:y + SH, x:x + 1]), 'R': (np.s_[y:y + SH, x + SW:x + SW + PAD], np.s_[y:y + SH, x + SW - 1:x + SW]),
                    'U': (np.s_[y - PAD:y, x:x + SW], np.s_[y:y + 1, x:x + SW]), 'D': (np.s_[y + SH:y + SH + PAD, x:x + SW], np.s_[y + SH - 1:y + SH, x:x + SW])}[s]
            go[a] = go[b]
    p = Painter(go, body, rooms, np.random.default_rng(seed), ground)
    p.screens, p.comp = screens, N.comp(COMP)
    p.paint()
    world = np.stack([p.floor, p.main, p.top, p.depth], -1)
    base = np.stack([walk.v.copy(), np.full((H, W), NONE), np.full((H, W), KEEP_OLD), np.full((H, W), NONE), np.full((H, W), NONE)], -1)
    cut = {}
    for room, q in screens.items():
        x, y = p.at(room)
        cut[room] = world[y:y + SH, x:x + SW]
        sx, sy = (q & 3) * SW, (q >> 2) * SH
        if base[sy, sx, 2] == KEEP_OLD:
            base[sy:sy + SH, sx:sx + SW, 1:] = cut[room]
    deco = 'road_' + SCENE.replace('#', '_')
    os.makedirs(os.path.join(out, 'deco'), exist_ok=True)
    base.astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (SCENE, TILES, COMP, deco)]
    for (rx, ry), q in sorted(screens.items()):
        a = base.copy()
        sx, sy = (q & 3) * SW, (q >> 2) * SH
        a[sy:sy + SH, sx:sx + SW, 1:] = cut[rx, ry]
        name = '%s_%d_%d' % (deco, rx, ry)
        a.astype('<u2').tofile(os.path.join(out, 'deco', name + '.bin'))
        lines.append('room\t%s\t%d\t%d\t%s' % (SCENE, rx, ry, name))
    lines.append('made\t' + SCENE)
    layers = np.frombuffer(O.rec(wd[3])[:8192], np.uint8).reshape(512, 16)
    seen = np.zeros((H, W), bool)
    for q, ps in places.items():
        for x, y, z in ps:
            seen[max((q >> 2) * SH, y - 3):y + 1, x:x + 2] = True
    for y, x in zip(*np.nonzero(seen)):
        v = int(walk.v[y, x])
        if v >= C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (SCENE, x, y, k) for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]
    ship_scenes.write_new4_set(M, Tiles(N, p.stacks), out, TILES, COMP)
    return lines, p


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd)
    return lines, [(SCENE, M.tag(wd[0]), '276·277·278·279', '-', '-', '-', '뉴보른–기아 왕도도로(alte_road.py): t%d c%d 방마다 따로' % (TILES, COMP))]
