"""필딘–보른 왕도도로(J#47)를 신4 왕도도로(배치 231·236·237, 타일셋 398·합성표 399) 그림으로 짠다.

구4 는 방 50개가 화면 12개를 나눠 쓴다. 방을 지도에 놓인 자리대로 한 장에 펴서 한꺼번에 그리고 방마다 따로 잘라
maps.tsv room 줄로 준다: 같은 화면을 쓰는 방도 그림이 다르고, 이웃 방과는 절벽·돌길·해안이 그대로 이어진다.
  - 갈 수 있는 칸: 풀밭과 돌길(돌길은 방의 출구에서 출구로 이어진다)
  - 갈 수 없는 칸: 흰 절벽의 높은 땅, 절벽이 안 들어가는 자리는 나무·바위기둥·바위
  - 남쪽이 트인 해안 구간: 갈색 턱 아래 모래밭과 바다(배치 236·237 의 남쪽 해안)
  - 가운데 남쪽 세 방: 턱 없이 모래밭과 얕은 물까지 걸어간다(king_bay.py)
타일은 신4 배치가 이웃 칸에 따라 쓰는 번호 그대로이고, 걷는 판정은 구4 그대로다.
"""
import os
import struct
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import king_bay
import road_scenes as R
import ship_scenes

SCENE = 'J#47'
TILES, COMP, SEA_LAYOUT = 398, 399, 236
W, H = R.W, R.H
SW, SH = 32, 16                 # 방 하나
PAD = 16                        # 펴 놓은 지도 둘레의 여백
NONE, FLAT, KEEP_OLD = R.NONE, R.FLAT, R.KEEP_OLD
STONE, GRASS, WHITE, BEACH = 0xc0, 0xc4, 0xc8, 0x205    # 4×4 바닥 무늬의 첫 타일

# 해안 구간의 방과 바닷가가 시작될 수 있는 줄(방 안)
COAST = {(5, 11): 10, (6, 11): 13, (7, 11): 8, (12, 14): 10, (13, 14): 13, (14, 14): 13, (15, 14): 11}

# 물건: 칸 (dx, dy) → 타일, 밑동 = 땅에 닿아 길을 막는 칸
def block(rows, x0=0):
    return {(x + x0, y): t for y, r in enumerate(rows) for x, t in enumerate(r) if t}


TREE = block([range(0x10a + 16 * j, 0x110 + 16 * j) for j in range(5)]
             + [[0, 0x4c, 0x4d, 0x4e, 0x4f], [0, 0x5c, 0x5d, 0x5e, 0x5f]])
SPIRE = block([[0, 0x7e], [0x8d, 0x8e, 0x8f], [0x9d, 0x9e, 0x9f], [0xad, 0xae, 0xaf], [0, 0xbe, 0xbf]])
SPIRE_FLAT = {k: v for k, v in SPIRE.items() if k[1] < 4}
CRAG = block([[0x3a, 0x3b], [0x4a, 0x4b], [0x5a, 0x5b]])
OBJECTS = {'tree': (TREE, [(2, 5), (3, 5), (2, 6), (3, 6)], 6), 'spire': (SPIRE, [(0, 3), (1, 3), (2, 3), (1, 4)], 4),
           'spire_flat': (SPIRE_FLAT, [(0, 3), (1, 3), (2, 3)], 3), 'crag': (CRAG, [(0, 2), (1, 2)], 2)}
def stand(name, dx, dy):
    """칸 (dx, dy)의 그림이 가리는 인물: 발이 이 줄이거나 이보다 뒤에 있는 인물.
    밑동이 있는 열은 그 열의 맨 아래 밑동, 잎처럼 밑동 없는 열은 물건의 밑동 줄. 땅에 깔린 뿌리는 아무도 가리지 않는다."""
    _, foot, base = OBJECTS[name]
    column = [y for x, y in foot if x == dx]
    return max(column) if column else base if dy < min(y for _, y in foot) else dy - 1


# 물건 그림이 가리는 막힌 칸(밑동 말고도 그림에 꽉 차 보이는 자리)
HIDES = {'tree': [(x, y) for y in (4, 5, 6) for x in (1, 2, 3, 4)], 'spire': [(x, y) for y in (2, 3) for x in (0, 1, 2)] + [(1, 4), (1, 1)],
         'spire_flat': [(x, y) for y in (2, 3) for x in (0, 1, 2)] + [(1, 1)], 'crag': [(x, y) for y in (1, 2) for x in (0, 1)]}
# 한 칸짜리 바위: 이 타일셋에는 없어 신4 의 다른 타일셋(번호, 타일)에서 빈 번호로 옮겨 온다
EXTRA = {0x3f0: (330, 0x12e), 0x3f1: (11, 0xf0), 0x3f2: (330, 0x12f), 0x3f3: (11, 0x2f0)}
BOULDER = tuple(EXTRA)
# 나무에서 잎이 칸을 거의 다 덮는 칸
DENSE = [(x, y) for y, xs in ((0, (3,)), (1, (2, 3, 4)), (2, (1, 2, 3, 4)), (3, (1, 2, 3, 4)), (4, (1, 3, 4))) for x in xs]
PEBBLES = (2, 3, 4)


def rims(t, rng=None):
    """높은 땅 t 의 테두리(안쪽 0x21). 곧은 남쪽 테두리에는 드문드문 0x34·0x30 짝으로 골을 낸다."""
    r = R.rims(t)
    seam = np.zeros(t.shape, bool)
    if rng is not None:
        below = R.shift(t, 0, 1)
        for y, x in zip(*np.nonzero((r[:, :-1] == 0x31) & (r[:, 1:] == 0x31))):
            if not seam[y, max(0, x - 2):x + 1].any() and not below[y, x:x + 2].any() and rng.random() < 0.22:
                r[y, x], r[y, x + 1] = 0x34, 0x30
                seam[y, x] = True
    return r, seam


def faces(t, seam):
    """남쪽 앞면 세 줄(0x40·0x50·0x60 줄), 골이 난 자리는 0x44·0x40 짝."""
    d = ups(t)
    left, right = R.shift(d, -1, 0), R.shift(d, 1, 0)
    f = np.where(right > d, 0x32 + 16 * d, np.where(left > d, np.where((d < 3) | (right == 3), 0x30 + 16 * d, 0x66),
                                                   np.where(right < d, 0x33 + 16 * d, 0x31 + 16 * d)))
    f = np.where((d >= 1) & (d <= 3), f, 0)
    for y, x in zip(*np.nonzero(seam)):
        for d in (1, 2, 3):
            if y + d < f.shape[0] and f[y + d, x] == 0x31 + 16 * d and f[y + d, x + 1] == 0x31 + 16 * d:
                f[y + d, x], f[y + d, x + 1] = 0x34 + 16 * d, 0x30 + 16 * d
            else:
                break
    return f


def ups(t, n=5):
    """칸마다 위쪽으로 높은 땅까지의 거리(0 = 높은 땅, 9 = n 칸 안에 없음)."""
    out = np.full(t.shape, 9)
    for d in range(n, -1, -1):
        out[R.shift(t, 0, -d)] = d
    return out


def shadows(t):
    """앞면·옆면의 왼쪽 땅에 지는 그림자."""
    d = ups(t)
    r, r2 = R.shift(d, 1, 0), R.shift(d, 1, -2)
    out = np.where((r == 1) | (r == 2) | (r == 0) & (r2 <= 2), 0x48, np.where(r == 0, 0x38, np.where(r == 3, 0x58, 0)))
    return np.where(~t & (d > 3), out, 0)


class Painter:
    def __init__(self, go, body, rooms, rng, ground, close=None):
        self.h, self.w = go.shape
        self.go, self.body, self.rooms, self.rng, self.ground = go, body, rooms, rng, ground
        self.close = np.zeros(go.shape, bool) if close is None else close     # 절벽을 물리지 않을 자리
        yy, xx = np.mgrid[:self.h, :self.w]
        self.phase = xx % 4 + yy % 4 * 16
        self.floor = GRASS + self.phase
        self.main = np.full(go.shape, 1)
        self.top = np.full(go.shape, NONE)
        self.depth = np.full(go.shape, FLAT)
        self.sand = np.zeros(go.shape, bool)        # 걸어 다니는 모래밭(king_bay.py): 나무는 서지 않는다

    def at(self, room):
        return PAD + room[0] * SW, PAD + room[1] * SH

    # ---- 땅 모양 ----
    def coast_zone(self):
        z = np.zeros(self.go.shape, bool)
        for room, y0 in COAST.items():
            x, y = self.at(room)
            tail = np.logical_and.accumulate(~self.go[y:y + SH, x:x + SW][::-1], 0)[::-1]
            tail[:y0] = False
            z[y:y + SH, x:x + SW] = tail
            z[y + SH:y + SH + 12, x:x + SW] = ~self.inside[y + SH:y + SH + 12, x:x + SW]
            for side, d in ((x - 1, -1), (x + SW, 1)):       # 옆이 빈 곳이면 바닷가가 화면 밖으로 이어진다
                if side >= 0 and side < self.w and not self.inside[y + SH - 1, side]:
                    a, b = (side - 9, side + 1) if d < 0 else (side, side + 10)
                    z[y + y0:y + SH + 12, max(a, 0):b] = True
        return z

    def shape(self):
        self.inside = np.zeros(self.go.shape, bool)
        for room in self.rooms:
            x, y = self.at(room)
            self.inside[y:y + SH, x:x + SW] = True
        go, no, rng = self.go, ~self.go, self.rng
        zone = self.coast_zone()
        t = R.high_ground(no & ~zone, 6)
        # 방 안에 외따로 선 절벽은 방마다 다르게: 어떤 방에서는 나무·바위기둥으로
        lab, n = nd.label(t)
        for k, sl in enumerate(nd.find_objects(lab), 1):
            size = (lab[sl] == k).sum()
            if size <= 45 and rng.random() < 0.45:
                t[sl] &= lab[sl] != k
        # 길가 절벽도 군데군데 물려 들어가 그 자리에 나무·바위기둥이 선다
        near = nd.binary_dilation(go, np.ones((9, 9), bool))
        keep = ~self.inside         # 이웃 방이 없는 쪽(왼 오른 아래)의 화면 끝 세 칸은 절벽으로 닫아 둔다
        for dx, dy in ((-3, 0), (3, 0), (0, 3)):
            keep |= R.shift(~self.inside, dx, dy)
        near &= ~keep
        bite = near & (R.noise(rng, self.h, self.w, 2.6) > 1.0)
        self.bites = nd.label(bite)[0]
        bite &= ~self.close
        t = R.high_ground(no & ~zone & ~bite, 6) & t
        t = R.drop_small(R.opened(t, 2, 3), 6)
        self.plan = []              # 물린 자리를 막을 바위기둥
        t = self.notch_walls(t, no & ~zone)
        self.t = t
        self.rim, seam = rims(t, rng)
        self.face = faces(t, seam)
        self.wall = t | (self.face > 0)
        # 턱 아래(바닷가): 길과 절벽에서 한 칸 띄운다
        low = zone & ~nd.binary_dilation(go | self.wall, np.ones((3, 3), bool))
        self.low = self.notch_shore(R.drop_small(R.opened(low, 2, 3), 12)) if low.any() else low

    def runs(self, edge, across):
        """곧은 변: edge 가 이어지는 (줄, 시작, 끝). across = 가로로 이어지는 변인가. 방 안만, 방이 달라도 이어 본다."""
        a = (edge & self.inside) if across else (edge & self.inside).T
        out = []
        for i in np.nonzero(a.any(1))[0]:
            d = np.diff(np.concatenate([[0], a[i].astype(int), [0]]))
            out += [(int(i), int(p), int(q)) for p, q in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0])]
        return out

    def spans(self, a, b, width, gap):
        """[a, b) 안에 폭 width() 의 홈 자리를 gap() 칸씩 띄워 고른다."""
        x = a + int(self.rng.integers(0, 3))
        while True:
            w = width()
            if x + w > b:
                return
            yield x, w
            x += w + gap()

    def in_view(self, name, x, y):
        """물건이 한 방 안에 다 들어가는가. 윗방이 없는 화면 위로는 절벽처럼 잘려도 된다."""
        rooms = set()
        for dx, dy in OBJECTS[name][0]:
            i, j = x + dx, y + dy
            if self.inside[j, i]:
                rooms.add(((i - PAD) // SW, (j - PAD) // SH))
            elif not self.inside[y + OBJECTS[name][2], i] or self.inside[j, i]:
                return False
        return len(rooms) == 1

    def notch_walls(self, t, room_for):
        """곧게 뻗은 절벽을 군데군데 물린다. 물러난 자리는 바위기둥 밑동으로 꼭 맞게 막힌다."""
        rng = self.rng

        def cut(x, y, w, h, *things):
            """t 의 (x, y, w, h) 를 없애도 신4 타일로 그릴 수 있는 모양이고 앞면이 길을 덮지 않으면 없앤다."""
            if not all(self.in_view(name, ox, oy) for name, ox, oy in things):
                return
            y0, y1, x0, x1 = max(y - 9, 0), y + h + 10, max(x - 9, 0), x + w + 9
            old = t[y0:y1, x0:x1]
            new = old.copy()
            new[y - y0:y - y0 + h, x - x0:x - x0 + w] = False
            u = ups(new)
            wall = new | (u <= 3)
            core = np.s_[5:-5, 5:-5]
            if (R.opened(new, 2, 3) != new)[core].any() or (wall & ~room_for[y0:y1, x0:x1])[core].any():
                return
            feet = [(ox + dx, oy + dy) for name, ox, oy in things for dx, dy in OBJECTS[name][1]]
            if any(wall[j - y0, i - x0] or self.go[j, i] for i, j in feet):
                return
            t[y:y + h, x:x + w] = new[y - y0:y - y0 + h, x - x0:x - x0 + w]
            self.plan.extend(things)

        def pillars(x, w, foot):
            """폭 w 의 홈을 밑동 줄 foot 에서 막는 바위기둥."""
            return [('spire_flat', x, foot - 3)] if w == 3 else [('crag', x + i, foot - 2) for i in range(0, w, 2)]

        pick = lambda: int(rng.choice((2, 3, 4), p=(.4, .3, .3)))
        gap = lambda: int(rng.integers(2, 6))
        for _ in range(4):
            u = ups(t)
            south = (u == 3) & ~R.shift(u <= 3, 0, 1)
            for y, a, b in self.runs(south, True):          # 앞면 밑동
                if b - a >= 6:
                    for x, w in self.spans(a + 1, b - 1, pick, gap):
                        k = 1 + int(rng.random() < 0.4)
                        cut(x, y - 2 - k, w, k, *pillars(x, w, y))
            for y, a, b in self.runs(t & ~R.shift(t, 0, -1), True):     # 위쪽 테두리
                if b - a >= 6:
                    for x, w in self.spans(a + 1, b - 1, pick, gap):
                        k = 1 + int(rng.random() < 0.4)
                        cut(x, y, w, k, *pillars(x, w, y + k - 1))
        for dx in (1, -1):                                  # 옆벽: 앞면 세 줄과 바위기둥 두 줄이 들어가는 홈
            for x, a, b in self.runs(t & ~R.shift(t, dx, 0), False):
                if b - a >= 7:
                    for y, h in self.spans(a + 1, b - 1, lambda: 5, gap):
                        cut(x - 1 if dx > 0 else x, y, 2, h, ('crag', x - 1 if dx > 0 else x, y + h - 3))
        return t

    def notch_shore(self, low):
        """바닷가 턱도 같은 방법으로 아래로 물린다."""
        for y, a, b in self.runs(low & ~R.shift(low, 0, -1), True):
            if b - a < 7:
                continue
            for x, w in self.spans(a + 1, b - 1, lambda: 4, lambda: int(self.rng.integers(3, 7))):
                new = low.copy()
                new[y, x:x + w] = False
                win = np.s_[y - 4:y + 5, x - 5:x + w + 5]
                feet = np.s_[y - 1, x + 1:x + 3]
                if (R.opened(new, 2, 3) != new)[win].any() or self.go[feet].any() or self.wall[feet].any() or not self.inside[feet].all():
                    continue
                low = new
                self.plan.append(('crag', x + 1, y - 3))
        return low

    # ---- 바닥 ----
    def roads(self):
        """방마다 출구와 출구를 잇는 돌길. 방 경계를 넘는 자리는 두 방이 함께 정한다."""
        go, rng, wall = self.go, self.rng, self.wall
        far = nd.distance_transform_cdt(go, 'chessboard')
        cross = {}
        cost = np.where(go, 1 + 1.6 * np.abs(R.noise(rng, self.h, self.w, 2.2)) + 1.5 * (far < 3) + 5.0 * (far < 2), 1e6)
        from heapq import heappop, heappush
        road = np.zeros(go.shape, bool)
        for (rx, ry), sides in self.rooms.items():
            x0, y0 = self.at((rx, ry))
            ends = []
            for s in sides:
                key = (rx + (s == 'R'), ry, 'V') if s in 'LR' else (rx, ry + (s == 'D'), 'H')
                if key not in cross:
                    lo, hi = ((6, 11) if s in 'LR' else (13, 19))
                    cross[key] = int(rng.integers(lo, hi))
                c = cross[key]
                ends.append({'L': (x0, y0 + c), 'R': (x0 + SW - 1, y0 + c), 'U': (x0 + c, y0), 'D': (x0 + c, y0 + SH - 1)}[s])
            if len(ends) == 1:
                ends.append((x0 + SW // 2, y0 + SH // 2))
            box = (x0, y0, x0 + SW, y0 + SH)
            hub = ends[0]
            for goal in ends[1:]:
                best, todo, prev = {hub: 0}, [(0, hub)], {}
                while todo:
                    d, p = heappop(todo)
                    if p == goal:
                        break
                    if d > best[p]:
                        continue
                    for dx, dy in R.DIRS:
                        q = p[0] + dx, p[1] + dy
                        if not (box[0] <= q[0] < box[2] and box[1] <= q[1] < box[3]):
                            continue
                        nd_ = d + cost[q[1], q[0]] * (1.4 if dx and dy else 1)
                        if nd_ < best.get(q, 1e18):
                            best[q], prev[q] = nd_, p
                            heappush(todo, (nd_, q))
                p = goal
                while p != hub:
                    road[p[1], p[0]] = True
                    p = prev[p]
                road[hub[1], hub[0]] = True
        near = nd.distance_transform_edt(~road)
        wide = near + 0.75 * R.noise(rng, self.h, self.w, 1.6) <= 1.9
        wide &= nd.binary_erosion(go, np.ones((3, 3), bool), border_value=1)
        wide |= nd.binary_dilation(road, np.ones((3, 3), bool)) & ~nd.binary_dilation(wall, np.ones((3, 3), bool))
        spots = (R.noise(rng, self.h, self.w, 1.5) > 2.1) & (far >= 2)      # 길에서 떨어진 작은 돌바닥
        wide = R.opened((wide | spots) & go, 2, 2)
        self.stone = R.drop_small(wide, 4) & go

    def ground_tiles(self):
        ph = self.phase
        self.floor = np.where(self.stone, STONE + ph, self.floor)
        self.main = np.where(self.stone, R.ring(self.stone, 0x08, 0x19), self.main)
        # 풀빛이 다른 4×4 조각
        grass = ~self.stone & ~self.wall & ~self.low
        for y in range(PAD, self.h - PAD, 4):
            for x in range(PAD, self.w - PAD, 4):
                j, i = y + int(self.rng.integers(3)), x + int(self.rng.integers(3))
                if self.rng.random() < 0.06 and grass[j:j + 4, i:i + 4].all():
                    self.floor[j:j + 4, i:i + 4] = np.arange(0x100, 0x104) + np.arange(4)[:, None] * 16
                    grass[j:j + 4, i:i + 4] = False
        dark = shadows(self.t)
        self.main = np.where((dark > 0) & ~self.stone & ~self.wall & ~self.low, dark, self.main)

    def cliffs(self):
        t, rim, face = self.t, self.rim, self.face
        white = (rim == 0x21) | (rim == 0x23) | (rim == 0x24)
        self.floor = np.where(white, WHITE + self.phase, self.floor)
        self.main = np.where(rim > 0, 0x8000 | (rim - 0x0c), self.main)
        self.main = np.where(rim == 0x34, 0x8028, self.main)
        self.main = np.where(face > 0, 0x8000 | (face - 0x0c), self.main)
        self.main = np.where(face == 0x66, 0x8064, self.main)
        # 넓은 높은 땅에는 한 층 더, 그 둘레에 바위기둥
        inner = rim == 0x21
        deep = nd.binary_erosion(t, np.ones((3, 3), bool), border_value=1)
        t2 = R.high_ground(deep & (nd.distance_transform_cdt(t, 'chessboard') + 1.3 * R.noise(self.rng, self.h, self.w, 1.8) >= 3.2), 8)
        r2, seam = rims(t2, self.rng)
        f2 = faces(t2, seam)
        f2 = np.where(f2 == 0x66, 0x66, np.where(f2 >= 0x60, f2 + 0x10, f2))
        second = np.where(r2 > 0, r2, f2)
        self.has2 = (second > 0) & (second != 0x21)
        self.top = np.where(self.has2, second, self.top)
        dark = shadows(t2)
        self.top = np.where((dark > 0) & inner & ~self.has2, dark, self.top)
        self.plain_top = inner & (self.top == NONE) & ~t2 | inner & t2 & ~self.has2

    def shore(self):
        """갈색 턱, 모래밭, 물가."""
        low, ph, rng = self.low, self.phase, self.rng
        self.water = np.zeros(low.shape, bool)
        if not low.any():
            self.lip = low
            return
        up = ~low
        rim = R.rims(up)
        lip = up & (rim != 0x21) & nd.binary_dilation(low, np.ones((3, 3), bool)) & ~self.wall
        self.lip = lip
        self.main = np.where(lip, rim + 0x1f0, self.main)
        self.top = np.where(lip, NONE, self.top)
        self.floor = np.where(lip, GRASS + ph, self.floor)
        self.floor = np.where(low, BEACH + ph, self.floor)
        self.main = np.where(low, 1, self.main)
        self.top = np.where(low, NONE, self.top)
        u = ups(up, 3)
        d = np.where(low, u, 0)
        for y, x in zip(*np.nonzero(d == 1)):
            left, right = u[y, x - 1], u[y, min(x + 1, self.w - 1)]
            k, tuft = ((0x272, 0x2db) if right > 1 else (0x270, (0x2ec, 0x2eb)[rng.integers(2)]) if left > 1
                       else (0x243, 0x2ea) if right < 1 else (0x271, (0x2d9, 0x2da)[rng.integers(2)]))
            self.main[y, x], self.top[y, x] = k, tuft
        for y, x in zip(*np.nonzero(d > 1)):
            if x + 1 < self.w:
                r = u[y, x + 1]
                if r in (0, 1):
                    self.main[y, x] = 0x264 if r == 0 else 0x274
        self.sea(np.where(low, d, 0))

    def sea(self, d):
        """물가 선은 두 칸마다 한 줄씩만 오르내린다(배치 236 의 물가 타일 짝)."""
        low = self.low
        lab, n = nd.label(nd.binary_dilation(low, np.ones((1, 5), bool)))
        for k in range(1, n + 1):
            part = low & (lab == k)
            cols = np.nonzero(part.any(0))[0]
            x0, x1 = cols[0] - cols[0] % 2, cols[-1] + 1
            pairs = range(x0, x1, 2)
            bottom = np.nonzero(part.any(1))[0][-1]
            need = []
            for x in pairs:
                ys = [np.nonzero(part[:, i])[0][0] for i in (x, x + 1) if i < self.w and part[:, i].any()]
                # 턱 앞면(1줄)과 모래 두 줄은 남긴다
                need.append(max(ys) + 2 if ys else 0)
            wave = R.noise(self.rng, 1, len(need) + 1, 2.0)[0]
            edge = [max([v - abs(i - j) for j, v in enumerate(need)] + [v - abs(i - j - 1) for j, v in enumerate(need)])
                    for i in range(len(need) + 1)]
            edge = [int(round(e + max(0, 0.7 * v))) for e, v in zip(edge, wave)]
            for a in range(1, len(edge)):
                edge[a] = max(edge[a], edge[a - 1] - 1)
            for a in range(len(edge) - 2, -1, -1):
                edge[a] = max(edge[a], edge[a + 1] - 1)
            for a in range(1, len(edge)):
                edge[a] = min(edge[a], edge[a - 1] + 1)
            line = {}
            for i, x in enumerate(pairs):
                a, b = edge[i], edge[i + 1]
                first, code = (a, 0x260) if b > a else (a - 1, 0x2c0) if b < a else (a - 1, 0x290)
                for c in (0, 1):
                    if x + c >= self.w:
                        continue
                    line[x + c] = first
                    for j in range(3):
                        self.sea_put(part, x + c, first + j, 0x8000 | code + 16 * j + c)
                    for y in range(first + 3, bottom + 1):
                        self.sea_put(part, x + c, y, 0x82ff)
                    self.water[first + 1:bottom + 1, x + c] |= part[first + 1:bottom + 1, x + c]

    def sea_put(self, part, x, y, k):
        if 0 <= y < self.h and part[y, x] and self.main[y, x] < 0x200:
            self.main[y, x], self.top[y, x] = k, NONE

    # ---- 물건 ----
    def objects(self):
        rng, h, w = self.rng, self.h, self.w
        go, body, wall, top = self.go, self.body, self.wall, self.top
        rest = ~go & ~wall & ~self.low & ~self.lip & self.inside
        covered = np.zeros(go.shape, bool)
        free = (top == NONE) & ~self.low & ~self.lip
        placed = []

        def room_of(cells):
            r = {((x - PAD) // SW, (y - PAD) // SH) for x, y in cells}
            return len(r) == 1 and r.pop() in self.rooms

        def put(name, x, y, on=None, planned=False):
            cells, foot, base = OBJECTS[name]
            at = [(x + dx, y + dy) for dx, dy in cells]
            if not all(0 <= i < w and 0 <= j < h for i, j in at) or not (self.in_view(name, x, y) if planned else room_of(at)):
                return False
            if not all(free[j, i] and not (name == 'tree' and body[j, i] and wall[j, i]) and (self.main[j, i] == 1 or not covered[j, i] or dy < base)
                       for (i, j), (dx, dy) in zip(at, cells)):
                return False
            feet = [(x + dx, y + dy) for dx, dy in foot]
            if not all((rest if on is None else on)[j, i] and not (on is None and covered[j, i]) for i, j in feet):
                return False
            if name == 'tree':
                if any(self.sand[j, i] for i, j in feet):
                    return False
                if any(n == 'tree' and abs(x - a) < 5 and abs(y - b) < 4 for n, a, b in placed):
                    return False
                # 잎에 꽉 가려 막힌 줄 모를 칸은 밑동 둘레 밖에 하나까지만(성긴 잎 밑은 돌이 비쳐 보인다)
                if sum(bool(rest[y + dy, x + dx]) and (dx, dy) not in HIDES['tree'] for dx, dy in DENSE) > 1:
                    return False
            for (dx, dy), k in cells.items():
                i, j = x + dx, y + dy
                # 밑동 줄은 칸 층에 두어 앞에 서는 물건의 윗부분이 위 층에서 겹칠 수 있게 한다
                if on is None and dy >= base - (name in ('tree', 'spire')) and self.main[j, i] == 1:
                    self.main[j, i] = k
                    continue
                top[j, i] = k
                if not wall[j, i]:
                    self.depth[j, i] = self.ground + max(0, min(1 + stand(name, dx, dy) - dy, 5))
                free[j, i] = False
            for dx, dy in HIDES[name]:
                covered[y + dy, x + dx] = True
            placed.append((name, x, y))
            return True

        self.placed = placed
        spots = [(x, y) for y in range(PAD, h - PAD) for x in range(PAD, w - PAD) if rest[y, x]]
        self.missed = [p for p in self.plan if not put(*p, planned=True)]
        # 방마다 나무가 많은 곳과 바위기둥이 많은 곳을 달리한다
        taste = {room: rng.random() for room in self.rooms}
        for name, share in (('tree', 0.75), ('spire', 0.8), ('tree', 1), ('spire', 1), ('spire_flat', 1), ('crag', 1)):
            _, foot, _ = OBJECTS[name]
            fx, fy = foot[0]
            rng.shuffle(spots)
            for x, y in spots:
                r = taste.get(((x - PAD) // SW, (y - PAD) // SH), .5)
                if share == 1 or rng.random() < share * (r if name == 'tree' else 1 - r):
                    put(name, x - fx, y - fy)
        left = rest & ~covered & (free | (self.main == 1))
        for y, x in zip(*np.nonzero(left)):
            k = BOULDER[rng.choice(4, p=(.35, .35, .15, .15))]
            if self.main[y, x] == 1:
                self.main[y, x] = k
            else:
                top[y, x] = k
            free[y, x] = False
        self.singles, self.left = int(left.sum()), left
        self.bare = rest & ~covered & ~left & (self.main == 1) & (top == NONE)
        self.leaf = rest & ~covered & ~left & ~self.bare
        # 높은 땅 위의 바위기둥
        plain = self.plain_top & free
        ys, xs = np.nonzero(plain & self.inside)
        for i in rng.permutation(len(ys))[:len(ys) // 9]:
            put(('spire', 'crag')[rng.integers(2)], xs[i], ys[i], plain)
        # 풀밭의 잔돌
        for y, x in zip(*np.nonzero(go & free & ~self.stone & (self.main == 1))):
            if rng.random() < 0.018:
                self.main[y, x] = PEBBLES[rng.integers(3)]

    def paint(self):
        self.shape()
        self.roads()
        self.ground_tiles()
        self.cliffs()
        self.shore()
        self.objects()
        return self


def layout(O, wd):
    rec, table = O.rec(wd[0]), O.rec(wd[1])
    walk = R.Walk(rec, O.rec(wd[3]))
    places = R.room_reach(walk, rec, table)
    screens = {(i % 16, i // 16): table[i * 10] & 31 for i in range(256) if not table[i * 10] & 0x80}
    step = dict(L=(-1, 0), R=(1, 0), U=(0, -1), D=(0, 1))
    rooms = {r: list(R.SIDES[q]) for r, q in screens.items()}
    go = np.zeros((16 * SH + 2 * PAD, 16 * SW + 2 * PAD), bool)
    body = go.copy()
    for (rx, ry), q in screens.items():
        ox, oy = PAD + rx * SW - (q & 3) * SW, PAD + ry * SH - (q >> 2) * SH
        for x, y, z in places[q]:
            for c in (0, 1):
                if (x + c) // SW == q & 3:
                    go[oy + y, ox + x + c] = True
                    body[max(PAD + ry * SH, oy + y - 3):oy + y + 1, ox + x + c] = True
    ground = int(np.bincount([p[2] for v in places.values() for p in v]).argmax()) - 1
    return walk, places, screens, rooms, go, body, ground


class Tiles:
    """N 과 같되 타일셋 TILES 의 빈 번호에 EXTRA 를 넣어 준다."""
    def __init__(self, N):
        self.N = N
        ts = N.tiles(TILES).copy()
        for k, (s, i) in EXTRA.items():
            assert not ts[k][..., 3].any()
            ts[k] = N.tiles(s)[i]
        ts[king_bay.FRINGE] = ts[0x09]
        ts[king_bay.FRINGE][6:12, 8:13] = 0
        self.sheet = ts

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def make(M, O, N, out, wd, seed=47):
    """(maps.tsv 줄, 그린 결과)."""
    walk, places, screens, rooms, go, body, ground = layout(O, wd)
    close = np.zeros(go.shape, bool)
    for _ in range(8):
        p = Painter(go, body, rooms, np.random.default_rng(seed), ground, close).paint()
        # 절벽을 물린 자리에 큰 물건이 못 들어가 돌만 널리면 그 자리는 도로 절벽으로
        lab, n = nd.label(p.left, np.ones((3, 3), bool))
        heap = np.isin(lab, np.nonzero(np.bincount(lab.ravel())[1:] >= 5)[0] + 1)
        ids = set(p.bites[nd.binary_dilation(heap, np.ones((3, 3), bool)) & ~close]) - {0}
        if not ids:
            break
        close |= np.isin(p.bites, list(ids))
    world = np.stack([p.floor, p.main, p.top, p.depth], -1)
    bay, here = king_bay.bay_painter(sys.modules[__name__], p, king_bay.SEED)
    world[here] = np.stack([bay.floor, bay.main, bay.top, bay.depth], -1)[here]
    base = np.stack([walk.v.copy(), np.full((H, W), NONE), np.full((H, W), KEEP_OLD), np.full((H, W), NONE), np.full((H, W), NONE)], -1)
    cut, lines = {}, []
    for room, q in screens.items():
        x, y = p.at(room)
        cut[room] = world[y:y + SH, x:x + SW]
        sx, sy = (q & 3) * SW, (q >> 2) * SH
        if base[sy, sx, 2] == KEEP_OLD:
            base[sy:sy + SH, sx:sx + SW, 1:] = cut[room]
    deco = 'road_' + SCENE.replace('#', '_')
    os.makedirs(os.path.join(out, 'deco'), exist_ok=True)
    base.astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines.append('scene\t%s\t%d\t%d\t%s\t-' % (SCENE, TILES, COMP, deco))
    for (rx, ry), q in sorted(screens.items()):
        a = base.copy()
        sx, sy = (q & 3) * SW, (q >> 2) * SH
        a[sy:sy + SH, sx:sx + SW, 1:] = cut[rx, ry]
        name = '%s_%d_%d' % (deco, rx, ry)
        a.astype('<u2').tofile(os.path.join(out, 'deco', name + '.bin'))
        lines.append('room\t%s\t%d\t%d\t%s' % (SCENE, rx, ry, name))
    lines.append('made\t' + SCENE)
    lines += king_bay.lines(sys.modules[__name__], N, out, screens)
    layers = np.frombuffer(O.rec(wd[3])[:8192], np.uint8).reshape(512, 16)
    seen = np.zeros((H, W), bool)
    for q, ps in places.items():
        y0 = (q >> 2) * SH
        for x, y, z in ps:
            seen[max(y0, y - 3):y + 1, x:x + 2] = True
    for y, x in zip(*np.nonzero(seen)):
        v = int(walk.v[y, x])
        if v >= 0x8000:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (SCENE, x, y, k) for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]
    # 물가에 밀려왔다 나가는 파도: 놓은 칸의 합성만
    used = {int(v) & 0x7fff for c in cut.values() for v in np.unique(c[..., 1]) if v & 0x8000}
    lines += ['anim\t%s\t%d\t%d\t%d\t%d\t%d' % ((SCENE,) + a) for a in M.layout_anims(N, SEA_LAYOUT) if a[0] in used]
    os.makedirs(os.path.join(out, 'water'), exist_ok=True)
    for k, e in M.water_effects(N, SEA_LAYOUT):
        wname = '%d_%d' % (SEA_LAYOUT, k)
        Image.fromarray(M.water_source(N, SEA_LAYOUT, N.tiles(TILES), N.comp(COMP), e[9]), 'RGB').save(
            os.path.join(out, 'water', wname + '.png'))
        lines.append('water\t%s\t%s\t%s' % (SCENE, '\t'.join(str(v) for v in e[:9]), wname))
    ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines, p


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd)
    return lines, [(SCENE, M.tag(wd[0]), '231·236·237', '-', '-', '-', '필딘–보른 왕도도로(king_road.py): t%d c%d 방마다 따로' % (TILES, COMP))]
