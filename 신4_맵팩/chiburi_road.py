"""치브리산길(J#45)을 신4 치브리가도(배치 315·316·421, 타일셋 308·합성표 309) 그림으로 짠다.

필딘–보른 왕도도로(king_road.py)처럼 방을 지도에 놓인 자리대로 한 장에 펴서 그리고 방마다 잘라 maps.tsv room 줄로 준다.
  - 갈 수 있는 칸: 풀밭. 절벽 밑은 짙은 풀, 가운데로 끊어졌다 이어지는 흙길. 덤불과 꽃은 지나다니는 칸에만
  - 갈 수 없는 칸: 갈색 절벽의 고원, 길 북동쪽을 따라 흐르는 강(RIVER 의 방), 나머지는 나무와 바위
강은 막힌 칸에만 두고, 강가 땅의 테두리·물에 잠긴 절벽·그늘은 신4 배치가 이웃 칸에 따라 쓰는 번호 그대로다.
걷는 판정은 구4 그대로다.
"""
import copy
import os

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import baldk_west as B
import jijiki_road as J
import king_road as K
import road_scenes as R
import ship_scenes
from king_road import H, PAD, SH, SW, W
from road_scenes import DARK, DIRT, FLAT, GRASS, KEEP_OLD, NONE, SAND, ring, shift

SCENE = 'J#45'
TILES, COMP, WATER_LAYOUT = 308, 309, 315
C = 0x8000
# 강이 보이는 방: 강이 있는 변, 줄 범위(변이 R·L)
RIVER = {(6, 1): ('R', 9, 16), (6, 2): ('R', 0, 16), (6, 3): ('RB', 0, 16), (5, 4): ('R', 0, 16), (5, 5): ('R', 0, 10),
         (6, 8): ('R', 5, 16), (6, 9): ('R', 0, 16), (6, 10): ('R', 0, 16), (6, 11): ('T', 0, 16), (7, 11): ('T', 0, 16), (8, 11): ('T', 0, 16), (8, 10): ('L', 0, 16),
         (9, 10): ('T', 0, 16), (10, 10): ('TR', 0, 16), (10, 11): ('R', 0, 16), (10, 12): ('R', 0, 16), (10, 13): ('R', 0, 16), (10, 14): ('RB', 0, 16), (9, 15): ('RB', 0, 16)}
CORNER = {(6, 11): (26, 32), (8, 11): (0, 6)}       # 변 T 가 이 열에서만
EVENTS = {(5, 3): (10, 0, 16, 7), (5, 6): (18, 8, 23, 13), (10, 10): (12, 1, 16, 6)}      # 사건 인물이 서는 자리(x0, y0, x1, y1): 물건으로 가리지 않는다

# 물건만 따로 다시 놓는 방: 시나리오 복원 모드의 해질녘 고개 팻말과 그 옆에 나오는 마수, 섀넌을 구하는 장면에서 둘러선 일행이 나뭇잎에 가리지 않게 한다
OPEN = {(10, 10): [(13, 0, 29, 6)], (5, 3): [(10, 2, 23, 7), (16, 0, 18, 2)]}      # (5, 3) 의 둘째는 나란한 바위를 끊는 자리
STAND = {(5, 3): [(24, 5)]}      # 그 방에서 먼저 세우는 나무: 밑동 왼쪽 아래 칸

# 물: 4×4 무늬, 물에 뜬 풀잎, 물풀, 갈대
WATER = np.array(((0x1aa, 0x1ab, 0x18e, 0x18f), (0x1ba, 0x1bb, 0x19e, 0x19f), (0x1ac, 0x1ad, 0x1ae, 0x1af), (0x1bc, 0x1bd, 0x1be, 0x1bf)))
LILY = K.block([(0x10b, 0x10c, 0x10d), (0x11b, 0x11c, 0x11d), (0x12b, 0x12c, 0x12d)])
SEDGE = K.block([(0x1b1,), (0x1c1,), (0x1a1,)])
REED = K.block([range(0x192 + 16 * j, 0x196 + 16 * j) for j in range(4)])

# 물건: 칸 (dx, dy) → 타일. 나무의 기준은 밑동 왼쪽 아래 칸
TREE = {k: v for k, v in R.TREE.items()}
LEAVES = [k for (_, dy), k in TREE.items() if dy <= -2]
ROCK = {(0, 0): 0x3a8, (1, 0): 0x3a9, (0, 1): 0x3aa, (1, 1): 0x3ab}
STONES = (0x3ac, 0x3ad)
# 이 타일셋에는 바위가 없어 같은 갈색 절벽의 신4 산길(타일셋 505)에서 옮겨 온다
EXTRA = dict(zip((*ROCK.values(), *STONES), (0xdb, 0xdc, 0xeb, 0xec, 0xfb, 0xfc)))
EXTRA_FROM = 505
PEBBLES = (2, 3, 4)
YELLOW = [K.block([range(a + 16 * j, a + 3 + 16 * j) for j in range(3)]) for a in (0x35, 0x96)]
WHITE = (0x113, 0x114, 0x123, 0x124)
BUSHES = [K.block([(5, *[6] * n, 7), (0x15, *[0x16] * n, 0x17)]) for n in (1, 1, 2)]


def cell_runs(edge):
    """가로로 이어진 칸: [(줄, 시작, 끝)]."""
    out = []
    for i in np.nonzero(edge.any(1))[0]:
        d = np.flatnonzero(np.diff(np.concatenate(([0], edge[i].astype(int), [0]))))
        out += [(int(i), int(a), int(b)) for a, b in zip(d[::2], d[1::2])]
    return out


def short_gaps(low):
    """위아래가 땅인 다섯 칸보다 짧은 물: 잠긴 절벽이 다 들어가지 않는 자리."""
    pinched = np.zeros(low.shape, bool)
    for k in range(1, 5):
        n = shift(~low, 0, -1)
        run = low & n
        for _ in range(k - 1):
            run = low & shift(run, 0, -1)
        end = run & shift(~low, 0, 1)
        for j in range(k):
            pinched = pinched | shift(end, 0, j)
    return pinched


def water_tiles(low, phase):
    """물 자리 low 의 칸 타일: 북쪽 땅의 잠긴 절벽과 그늘, 나머지는 물 무늬."""
    u = K.ups(~low, 6)
    l, r = shift(u, -1, 0), shift(u, 1, 0)
    out = WATER[phase >> 4, phase & 3]

    def put(d, *cases, plain):
        at = u == d
        v = np.full(low.shape, plain)
        for on, k in reversed(cases):
            v = np.where(on, k, v)
        out[at] = v[at]
    put(1, (r > 1, 0x132), (l > 1, 0x130), (r < 1, 0x143), plain=0x131)
    put(2, (r > 2, 0x142), (l > 2, 0x140), (r < 2, 0x153), plain=0x141)
    put(3, (r > 3, 0x152), ((l > 3) & (r == 0), 0x146), (l > 3, 0x150), (r < 3, 0x153), plain=0x151)
    put(4, (r > 4, 0x198), (l > 4, 0x196), (r < 4, 0x163), plain=0x161)
    put(5, (r > 5, 0x162), ((l > 5) & (r < 4), 0x148), (l > 5, 0x160), (r < 5, 0x1a7), plain=0x197)
    side = np.select([r == 0, r <= 3, r == 4], [0, 0x135, 0x145], 0)       # 오른쪽 절벽이 물에 드리우는 그늘
    own = out.copy()
    out = np.where((u == 6) & (l <= 6) & ((r == 5) | (r == 6)), 0x171, out)
    out = np.where((u >= 6) & (side > 0), side, out)
    end = (u > 6) & (r == 0) & (shift(u, 1, 1) > 0)
    return np.where(low, np.where(end, 0x177, out), own)


def bank_tiles(low):
    """물가 땅의 테두리 타일, 0 = 물가가 아님."""
    n, s, w, e = (shift(low, *d) for d in ((0, -1), (0, 1), (-1, 0), (1, 0)))
    k = np.zeros(low.shape, int)
    for (dx, dy), t in (((-1, -1), 0x13), ((1, -1), 0x14), ((-1, 1), 0x23), ((1, 1), 0x24)):
        k = np.where(shift(low, dx, dy), t, k)
    k = np.where(w, 0x110, np.where(e, 0x112, k))
    k = np.where(n, np.where(w, 0x8209, np.where(e, 0x8208, 0x101)), k)
    k = np.where(s, np.where(w, 0x120, np.where(e, 0x122, 0x121)), k)
    return np.where(low, 0, k)


class Painter(K.Painter):
    open = {}
    stand = {}

    # ---- 땅 모양 ----
    def zone(self):
        """강이 들어갈 수 있는 칸: 정한 변에서 막힌 칸을 따라 안으로, 그리고 그 바깥."""
        z = np.zeros(self.go.shape, bool)
        dry = self.inside.copy()
        for room, (sides, y0, y1) in RIVER.items():
            x, y = self.at(room)
            dry[y + y0:y + y1, x:x + SW] = False
            no = ~self.go[y:y + SH, x:x + SW]
            a, b = CORNER.get(room, (0, SW))
            for s in sides:
                got = np.zeros((SH, SW), bool)
                if s == 'R':
                    got = np.logical_and.accumulate(no[:, ::-1], 1)[:, ::-1]
                elif s == 'L':
                    got = np.logical_and.accumulate(no, 1)
                elif s == 'B':
                    got = np.logical_and.accumulate(no[::-1], 0)[::-1]
                elif s == 'T':
                    got = np.logical_and.accumulate(no, 0)
                got[:, :a] = got[:, b:] = got[:y0] = got[y1:] = False
                z[y:y + SH, x:x + SW] |= got
        for dx, dy in ((1, 0), (-1, 0), (0, -1), (0, 1)):       # 길이 없는 쪽 화면 밖으로 이어진다
            for _ in range(12):
                z |= shift(z, dx, dy) & ~self.inside
        return z & ~nd.binary_dilation(dry, np.ones((5, 5), bool))      # 강이 없는 줄에는 화면 끝에 물가만 남지 않게 한다

    def shape(self):
        self.inside = np.zeros(self.go.shape, bool)
        for room in self.rooms:
            x, y = self.at(room)
            self.inside[y:y + SH, x:x + SW] = True
        go, no = self.go, ~self.go
        near = nd.binary_dilation(go, np.ones((3, 3), bool))
        low = R.drop_small(R.opened(R.opened(self.zone() & ~near, 6, 2), 2, 3), 14)
        while short_gaps(low).any():
            low = R.drop_small(R.opened(low & ~short_gaps(low), 2, 3), 14)
        self.low = self.wind(low)
        beside = nd.binary_dilation(self.low, np.ones((5, 5), bool))      # 고원은 물가에서 떨어뜨려 두 테두리가 나란히 서지 않게 한다
        # 길 한가운데의 작은 막힌 자리에는 고원 대신 나무와 바위
        lab, _ = nd.label(no)
        size = np.bincount(lab.ravel())
        self.island = no & (size[lab] < 90)
        high = [k for k in range(1, len(size)) if 45 <= size[k] < 90 and self.rng.random() < 0.4]
        t = B.high_ground(no & (~self.island | np.isin(lab, high)) & ~beside, 6)
        lab, _ = nd.label(t)            # 기둥처럼 가는 고원은 두지 않는다
        for i, box in enumerate(nd.find_objects(lab), 1):
            if (lab[box] == i).sum() < 40:
                t[box] &= (lab[box] != i) | R.opened(np.pad(lab[box] == i, 2), 2, 4)[2:-2, 2:-2]
        t = R.opened(t, 2, 3)
        self.plan = []
        self.t = t = self.notch(t, no & ~beside)
        self.rim, self.face = R.rims(t), B.faces(t)
        self.wall = t | (self.face > 0)
        self.bank = bank_tiles(self.low)

    def wind(self, low):
        """곧은 물가를 두세 칸짜리 땅으로 끊는다."""
        rng = self.rng
        for _ in range(3000):
            todo = []
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                edge = low & ~shift(low, dx, dy) & self.inside
                if dx:              # 위쪽 땅의 절벽이 가리는 줄은 물가 선이 아니다
                    edge &= K.ups(~low, 6) > 4
                todo += [(dx, dy, r) for r in cell_runs(edge if dy else edge.T) if r[2] - r[1] > 4]
            if not todo:
                break
            dx, dy, (i, a, b) = todo[rng.integers(len(todo))]
            n = 2 if rng.random() < 0.7 else 3
            p = int(rng.integers(a, b - n + 1))
            new = low.copy()
            new[(slice(i, i + 1), slice(p, p + n)) if dy else (slice(p, p + n), slice(i, i + 1))] = False
            win = (slice(i - 6, i + 7), slice(p - 6, p + n + 6)) if dy else (slice(p - 6, p + n + 6), slice(i - 6, i + 7))
            if (R.opened(new[win], 2, 2) == new[win])[2:-2, 2:-2].all() and not short_gaps(new[win])[1:-1, 1:-1].any():
                low = new
        return low

    def notch(self, t, whole):
        """곧은 절벽을 군데군데 물리고 그 자리를 바위로 막는다."""
        rng = self.rng
        view = self.inside

        def longs(t):
            out = []
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                edge = t & ~shift(t, dx, dy)
                seen = shift(view, 0, 3) if dy > 0 else view
                out += [(dx, dy, r) for r in cell_runs(edge & seen if dy else (edge & seen).T) if r[2] - r[1] > 4]
            return out
        todo = longs(t)
        for _ in range(6000):
            if not todo:
                break
            dx, dy, (i, a, b) = todo[rng.integers(len(todo))]
            if dy:
                w, k = 2 * int(rng.integers(1, 3)), int(rng.integers(1, 3))
                x, y = int(rng.integers(a, b - w + 1)), i if dy < 0 else i - k + 1
                w, h = w, k
                foot = y + k - 1 if dy < 0 else i + 3
                rocks = [(x + j, foot - 1) for j in range(0, w, 2)]
            else:
                w, h = 2, int(rng.integers(5, 7))
                if b - a < h:
                    continue
                y, x = int(rng.integers(a, b - h + 1)), i if dx < 0 else i - 1
                rocks = [(x, y + h - 2)]
                if not view[y, x + w + 1 if dx < 0 else x - 2]:       # 화면 끝에 테두리만 남기지 않는다
                    continue
            win = np.s_[y - 8:y + h + 9, x - 5:x + w + 5]
            s, core = t[win].copy(), np.s_[3:-3, 3:-3]
            s[8:8 + h, 5:5 + w] = False
            u = K.ups(s, 4)
            wall = u <= 3
            tight = ~s & ((u == 4) | wall) & (K.ups(s[::-1], 4)[::-1] + u <= 4)
            if (R.opened(s, 2, 3) != s)[core].any() or (wall & ~whole[win])[core].any() or (tight & (u + K.ups(s[::-1], 4)[::-1] < 5))[core].any():
                continue
            cells = {(rx + dx_, ry + dy_) for rx, ry in rocks for dx_, dy_ in ROCK}
            feet = [(rx + c, ry + 1) for rx, ry in rocks for c in (0, 1)]
            old = K.ups(t[win], 3) <= 3
            fresh = np.argwhere(old & ~wall) + (y - 8, x - 5)
            if any(wall[v - y + 8, u_ - x + 5] or self.go[v, u_] for u_, v in feet) or not all((fx, fy) in cells for fy, fx in fresh):
                continue
            rooms = {((u_ - PAD) // SW, (v - PAD) // SH) for u_, v in cells if view[v, u_]}
            if len(rooms) != 1 or not all(view[v, u_] for u_, v in cells):
                continue
            t = t.copy()
            t[win] = s
            self.plan += rocks
            todo = longs(t)
        self.long = len(todo)
        return t

    # ---- 바닥 ----
    def ground_tiles(self):
        rng, h, w = self.rng, self.h, self.w
        ph, wall, low, go = self.phase, self.wall, self.low, self.go
        solid = wall | low
        for room, s in self.outer:
            x, y = self.at(room)
            a = {'L': np.s_[y:y + SH, x - 8:x + 2], 'R': np.s_[y:y + SH, x + SW - 2:x + SW + 8], 'U': np.s_[y - 8:y + 2, x:x + SW], 'D': np.s_[y + SH - 2:y + SH + 8, x:x + SW]}[s]
            b = {'L': np.s_[y:y + SH, x + 2:x + 3], 'R': np.s_[y:y + SH, x + SW - 3:x + SW - 2], 'U': np.s_[y + 2:y + 3, x:x + SW], 'D': np.s_[y + SH - 3:y + SH - 2, x:x + SW]}[s]
            self.stone[a] = self.stone[b]
        far = nd.distance_transform_cdt(~wall, 'chessboard')
        bank = self.bank > 0
        # 물가 테두리 바깥에 흙을 한 칸 더 두고, 풀이 흩어져 들어오는 타일은 그 바깥 칸에 그린다
        least = nd.binary_dilation(nd.binary_dilation(low, np.ones((3, 3), bool)), np.ones((3, 3), bool))
        sand = J.rough(least | nd.binary_dilation(low, np.ones((7, 7), bool)) & (R.noise(rng, h, w, 1.3) > 0.4), rng)
        sand = R.opened(sand | least | wall, 2, 2) & ~wall & ~low
        dirt = self.stone & ((R.noise(rng, h, w, 1.7) < 0.95) | self.gates() | self.narrow()) & ~nd.binary_dilation(sand | wall, np.ones((3, 3), bool))
        whole = dirt & self.narrow()
        dirt = R.drop_small(R.opened(J.rough(dirt, rng) & self.stone | whole, 2, 2), 6)
        grass = R.opened(~solid & ((far >= 2) & (far + R.noise(rng, h, w, 1.5) * 1.4 >= 2.6)), 2, 2)
        grass |= nd.binary_dilation(dirt | sand, np.ones((3, 3), bool))
        grass = J.rough(J.bitten(grass, rng), rng)
        grass |= nd.binary_dilation(dirt | sand, np.ones((3, 3), bool))
        grass = R.opened(grass | nd.binary_dilation(sand, np.ones((3, 5), bool)), 2, 2) & ~solid
        self.grass, self.dirt, self.sand = grass, dirt, sand
        self.floor = np.where(sand | low, SAND, np.where(dirt, DIRT, np.where(grass, GRASS, DARK))) + ph
        main = np.where(dirt, ring(dirt, 0x92, 1), np.where(grass, ring(grass | low | sand, 0x08, 1), 1))
        main = np.where(sand & ~bank, ring(sand | low | wall, 0x92, 1), main)
        dark, top = R.shadows(self.t)
        main = np.where((main == 1) & (dark > 0) & ~low, dark, main)
        self.top = np.where((top > 0) & ~solid & ~dirt & ~bank, top, self.top)
        main = np.where(bank, self.bank, main)
        self.main = np.where(low, water_tiles(low, ph), main)

    def narrow(self):
        """막힌 칸 사이로 좁게 지나는 자리: 흙길을 끊지 않는다."""
        no = ~self.go
        l, r, u, d = (np.zeros(no.shape, bool) for _ in range(4))
        for k in range(1, 5):
            l, r, u, d = l | shift(no, -k, 0), r | shift(no, k, 0), u | shift(no, 0, -k), d | shift(no, 0, k)
        return nd.binary_dilation(l & r | u & d, np.ones((5, 5), bool))

    def gates(self):
        """방과 방이 만나는 변 둘레: 흙길을 끊지 않는다."""
        g = np.zeros(self.go.shape, bool)
        for room, sides in self.rooms.items():
            x, y = self.at(room)
            for s in sides:
                g[{'L': np.s_[y:y + SH, x:x + 3], 'R': np.s_[y:y + SH, x + SW - 3:x + SW], 'U': np.s_[y:y + 3, x:x + SW], 'D': np.s_[y + SH - 3:y + SH, x:x + SW]}[s]] = True
        return g

    def cliffs(self):
        rng, h, w, t, rim, face = self.rng, self.h, self.w, self.t, self.rim, self.face
        main = np.where(rim > 0, C | (rim - 0x0c), self.main)
        main = np.where(face > 0, C | (face - 0x0c), main)
        inner = rim == 0x21
        floor = np.where((rim >= 0x13) & ~np.isin(rim, (0x10, 0x11, 0x12)), SAND + self.phase, self.floor)
        # 넓은 고원에는 같은 절벽 한 층 더, 그 밑과 군데군데 풀
        deep = nd.binary_erosion(t, np.ones((5, 5), bool), border_value=1)
        t2 = B.high_ground(deep & (R.noise(rng, h, w, 2.2) > -0.7), 8)
        r2, f2 = R.rims(t2), B.faces(t2)
        second = np.where(r2 > 0, r2, f2)
        has2 = (second > 0) & (second != 0x21)
        # 풀은 흰 테두리에서 한 칸 떨어뜨려 그 사이 흙 칸에 풀이 흩어지는 타일이 들어가게 한다
        core = nd.binary_erosion(t, np.ones((5, 5), bool), border_value=1) & (~t2 | nd.binary_erosion(t2, np.ones((5, 5), bool)))
        near = nd.binary_dilation(f2 > 0, np.ones((3, 3), bool))
        turf = R.opened(core & ~np.isin(r2, tuple(range(0x10, 0x33))) & (near & (R.noise(rng, h, w, 1.3) > -0.4) | (R.noise(rng, h, w, 1.6) > 0.5)), 2, 2)
        turf |= R.opened(nd.binary_erosion(t2, np.ones((5, 5), bool)) & (R.noise(rng, h, w, 1.6) > 0.1), 2, 2)
        turf = J.rough(J.bitten(turf, rng), rng) & core & inner & ~has2
        flat = inner & ~turf
        floor = np.where(turf, GRASS + self.phase, floor)
        main = np.where(flat, ring(~turf, 0x92, 0x8015), main)
        self.main, self.floor = main, floor
        dark = R.shadows(t2)[0]
        self.top = np.where(has2, second, np.where((dark > 0) & inner, dark, self.top))
        self.plain_top = inner & ~has2 & (self.top == NONE)

    # ---- 물건 ----
    def objects(self):
        rng, h, w = self.rng, self.h, self.w
        go, body, wall, low, top, main = self.go, self.body, self.wall, self.low, self.top, self.main
        bank = self.bank > 0
        rest = ~go & ~wall & ~low & ~bank & self.inside
        base = np.isin(main, (1, 0x48, 0x58, 0x38)) | (main < 0x100) & ~wall
        clear = np.zeros(go.shape, bool)
        for room, boxes in {**{r: [b] for r, b in EVENTS.items()}, **self.open}.items():
            x, y = self.at(room)
            for x0, y0, x1, y1 in boxes:
                clear[y + y0:y + y1, x + x0:x + x1] = True
        free = ((top == NONE) | (top < 0x100) & ~wall) & ~low
        covered, low_leaf = np.zeros(go.shape, bool), np.zeros(go.shape, bool)
        placed = self.placed = []
        lead = np.zeros(go.shape, int)         # 그 칸에 잎을 드리운 나무의 밑동 줄

        def one_room(cells):
            cells = [(i, j) for i, j in cells if self.inside[j, i] or not over]
            return all(self.inside[j, i] for i, j in cells) and len({((i - PAD) // SW, (j - PAD) // SH) for i, j in cells}) == 1

        def put(cells, x, y, foot, wood=False):
            for (dx, dy), k in cells.items():
                i, j = x + dx, y + dy
                if dy >= foot and base[j, i] and (wood or rest[j, i] and not covered[j, i]) and (main[j, i] == 1 or not free[j, i]):
                    main[j, i] = k          # 밑동 줄은 칸 층에 두어 앞에 서는 물건이 위 층에서 겹칠 수 있게 한다
                    base[j, i] = False
                    continue
                if wood and dy == foot - 1 and lead[j, i] > y:      # 앞에 선 나무의 잎 뒤로 들어간다
                    main[j, i], base[j, i] = k, False
                    continue
                if low_leaf[j, i]:          # 앞에 선 나무의 잎이 덮는 뒤쪽 나무 줄기는 칸 층으로 내린다
                    main[j, i], base[j, i], low_leaf[j, i] = top[j, i], False, False
                elif wood and dy == foot - 1 and base[j, i]:
                    low_leaf[j, i] = True
                top[j, i] = k
                if not wall[j, i] or over:
                    self.depth[j, i] = self.ground + max(0, min(1 + foot - dy, 5))
                free[j, i] = False
                if wood:
                    lead[j, i] = y

        over = False            # 잎이 길 없는 화면 밖으로 나가고 절벽 앞을 덮어도 되는가

        def tree(x, y, feet, least, on=rest):
            """밑동 왼쪽 아래 칸 (x, y). feet = 막힌 칸이어야 하는 밑동."""
            cells = [(x + dx, y + dy) for dx, dy in TREE]
            if not one_room(cells) or sum(bool(on[y + dy, x + dx]) for dx, dy in feet) < least or not on[y - 1, x + 1] or not on[y - 1, x + 2]:
                return False
            if any(clear[j, i] or body[j, i] and wall[j, i] and not over for i, j in cells) or any(abs(x - a) < 7 and abs(y - b) < 3 for a, b in trees):
                return False
            if not all(free[j, i] or low_leaf[j, i] and dy < -2 or base[j, i] and (dy >= -1 or dy == -2 and lead[j, i] > y) for (i, j), (_, dy) in zip(cells, TREE)):
                return False
            if any(covered[y + dy, x + dx] for dx, dy in ((1, -1), (2, -1))):
                return False
            put(TREE, x, y, -1, True)
            for dx, dy in ((0, -1), (1, -1), (2, -1), (0, 0), (1, 0), (2, 0), (0, -2), (1, -2), (2, -2), (3, -2)):
                covered[y + dy, x + dx] = True
            trees.append((x, y))
            placed.append(('tree', x, y))
            return True

        path = self.dirt & self.narrow()

        def hides(x, y):
            """그 자리의 나무가 좁은 길목의 흙길을 가리는 칸 수."""
            return sum(bool(path[y + dy, x + dx]) for dx, dy in TREE)

        def rock(x, y, least, planned=False):
            """왼쪽 위 칸 (x, y) 의 바위."""
            on = [(x + dx, y + dy) for dx, dy in ROCK]
            if not one_room(on) or not all((rest | bank | wall)[y + 1, x + c] for c in (0, 1)) or not any(rest[j, i] for i, j in on):
                return False
            if not planned and sum(bool(rest[j, i] and not covered[j, i]) for i, j in on) < least:
                return False
            if any(covered[j, i] and not wall[j, i] and j > y or low[j, i] or not (free[j, i] or planned or j > y and base[j, i] and main[j, i] == 1) or clear[j, i] for i, j in on):
                return False
            put(ROCK, x, y, 1)
            for i, j in on:
                covered[j, i] = True
            placed.append(('rock', x, y))
            return True
        trees = []
        for x, y in self.plan:
            rock(x, y, 0, True)
        spots = [(int(x), int(y)) for y, x in np.argwhere(rest)]
        rng.shuffle(spots)
        six = R.TREE_FOOT
        over = True
        for room, at in self.stand.items():
            x, y = self.at(room)
            for i, j in at:
                assert tree(x + i, y + j, six, 4), (room, i, j)
        over = False
        # 길 한가운데로 나온 막힌 자리마다 먼저 한 그루씩, 그다음 남은 자리와 길가에
        lab, n = nd.label(rest & ~nd.binary_dilation(wall | low | bank | ~self.inside, np.ones((3, 3), bool)))
        middle = [[(int(x), int(y)) for y, x in np.argwhere(lab == i)] for i in range(1, n + 1)]
        for cells in sorted(middle, key=len, reverse=True):
            at = sorted(((x - dx, y + 1) for x, y in cells for dx in (1, 2)), key=lambda p: hides(*p))
            any(tree(x, y, six, least) for least in (6, 5, 4, 3, 2) for x, y in at)
        for least, share in ((6, 1), (5, 1), (4, 1), (3, 0.6), (2, 0.3)):
            for x, y in spots:
                if lab[y, x] or rng.random() < share:
                    any(hides(x - dx, y + 1) < 3 and tree(x - dx, y + 1, six, least) for dx in (1, 2))
        self.middle = lab
        for least in (4, 3, 2, 2, 1):
            for x, y in sorted(spots, key=lambda p: (p[1], p[0])):
                for dx, dy in ((0, 0), (0, 1), (1, 0), (1, 1)):
                    if rock(x - dx, y - dy, least):
                        break
        self.astride(free, put, low | go)
        left = rest & ~covered
        for y, x in np.argwhere(left):
            k = STONES[rng.integers(2)]
            if free[y, x]:
                top[y, x], free[y, x] = k, False
                self.depth[y, x] = self.ground + 1
            elif main[y, x] == 1 or not self.sand[y, x] or top[y, x] not in LEAVES:       # 잎에 다 가린 칸은 바닥 무늬의 가장자리를 남긴다
                main[y, x] = k
        self.left, self.rest = left, rest
        self.covered = covered
        # 고원 위의 나무
        up = 0
        ys, xs = np.nonzero(self.plain_top & self.inside)
        for i in rng.permutation(len(ys)):
            if up < 6 and all((self.plain_top & free)[ys[i] + dy, xs[i] + dx] for dx, dy in six):
                up += tree(int(xs[i]), int(ys[i]), six, 6, self.plain_top)
        # 덤불은 절벽 밑과 길가의 지나다니는 칸에, 노란 꽃과 흰 꽃은 풀밭에
        open_ = go & free & (top == NONE) & ~self.dirt & ~self.sand & ~clear & ~self.gates()
        near = nd.binary_dilation(wall | rest, np.ones((5, 5), bool))
        cells = [(int(x), int(y)) for y, x in np.argwhere(open_)]
        rng.shuffle(cells)
        bush, flower = [], []
        for x, y in cells:
            b = BUSHES[rng.integers(len(BUSHES))]
            on = [(x + dx, y + dy) for dx, dy in b]
            if near[y, x] and all(0 <= j < h and open_[j, i] for i, j in on) and one_room(on) and sum(abs(x - i) + 2 * abs(y - j) < 26 for i, j in bush) < 3 \
                    and all(abs(x - i) + 2 * abs(y - j) > 5 for i, j in bush):
                put(b, x, y, 1)
                for i, j in on:
                    open_[j, i] = False
                    self.depth[j, i] = self.ground + 1 if j == y + 1 else self.ground + 2
                bush.append((x, y))
        for x, y in cells:
            f = YELLOW[rng.integers(2)]
            on = [(x + dx, y + dy) for dx, dy in f]
            if all(open_[j, i] and main[j, i] == 1 and self.grass[j, i] for i, j in on) and all(abs(x - i) + 2 * abs(y - j) > 22 for i, j in flower):
                for (dx, dy), k in f.items():
                    main[y + dy, x + dx] = k
                flower.append((x, y))
        for x, y in cells:
            if open_[y, x] and main[y, x] == 1 and rng.random() < 0.035:
                if rng.random() < 0.45:
                    main[y, x] = WHITE[rng.integers(4)]
                else:
                    main[y, x] = PEBBLES[rng.integers(3)]
        # 물 위의 풀잎·물풀·갈대
        plain = low & self.inside & np.isin(main, WATER)
        ys, xs = np.nonzero(plain)
        got = []
        for i in rng.permutation(len(ys)):
            x, y = int(xs[i]), int(ys[i])
            for what in (REED, LILY, SEDGE):
                on = [(x + dx, y + dy) for dx, dy in what]
                if all(plain[j, k] for k, j in on) and one_room(on) and all(abs(x - a) + abs(y - b) > 6 for a, b in got) and rng.random() < 0.7:
                    for (dx, dy), k in what.items():
                        main[y + dy, x + dx] = k
                        plain[y + dy, x + dx] = False
                    got.append((x, y))
                    break

    def grounded(self):
        """밑동 한쪽이 절벽 앞면 가운데에 걸려 공중에 떠 보이는 바위는 빼고, 막힌 칸의 밑동 자리에 작은 돌을 둔다."""
        face, rim, top = self.face > 0, self.rim, self.top
        for a in [a for a in self.placed if a[0] == 'rock']:
            _, x, y = a
            if not any(face[y + 1, i] and face[y + 2, i] or 0x30 <= rim[y + 1, i] <= 0x32 for i in (x, x + 1)):
                continue
            self.placed.remove(a)
            for (dx, dy), k in ROCK.items():
                at = y + dy, x + dx
                if top[at] == k:
                    stone = dy and self.rest[at]
                    top[at] = STONES[(x + y) % 2] if stone else NONE
                    self.depth[at] = self.ground + 1 if stone else FLAT
                elif self.main[at] == k:        # 밑동 줄이 칸 층에 든 것
                    self.main[at] = STONES[(x + y) % 2]

    def astride(self, free, put, no):
        """물릴 두께가 없어 곧게 남은 절벽 테두리에는 바위를 걸쳐 끊는다. 길이 없는 화면 끝에서는 바위가 잘려도 된다."""
        t, wall, view = self.t, self.wall, self.inside
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            edge = t & ~shift(t, dx, dy) & view & free
            for i, a, b in cell_runs(edge if dy else edge.T):
                p = a
                while b - p > 4:
                    m = min(p + int(self.rng.integers(2, 5)), b - 2)
                    for q in (m, m - 1, m + 1):
                        x, y = (q, i) if dy else (i - (dx > 0), q)
                        on = [(x + c, y + d) for c, d in ROCK]
                        if all(wall[v, u] and (free[v, u] or not view[v, u]) for u, v in on):
                            put(ROCK, x, y, 1)
                            self.placed.append(('rock', x, y))
                            break
                    p = m + 2

    def paint(self):
        self.shape()
        self.roads()
        self.ground_tiles()
        self.cliffs()
        self.bare = copy.deepcopy(self)
        self.objects()
        self.grounded()
        return self


class Tiles:
    """N 과 같되 타일셋 TILES 의 빈 번호에 EXTRA 를 넣어 준다."""
    def __init__(self, N):
        self.N, self.sheet = N, N.tiles(TILES).copy()
        rocks = N.tiles(EXTRA_FROM)
        for k, i in EXTRA.items():
            self.sheet[k] = rocks[i]

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def make(M, O, N, out, wd, seed=53):
    """(maps.tsv 줄, 그린 결과)."""
    walk, places, screens, rooms, go, body, ground = K.layout(O, wd)
    # 다른 장면으로 나가는 변에서는 길이 화면 밖으로도 이어진 것으로 보고 그린다
    step = dict(L=(-1, 0), R=(1, 0), U=(0, -1), D=(0, 1))
    outer = [(r, s) for r, ss in rooms.items() for s in ss if (r[0] + step[s][0], r[1] + step[s][1]) not in rooms]
    for (rx, ry), s in outer:
        x, y = PAD + rx * SW, PAD + ry * SH
        a, b = {'L': (np.s_[y:y + SH, x - PAD:x], np.s_[y:y + SH, x:x + 1]), 'R': (np.s_[y:y + SH, x + SW:x + SW + PAD], np.s_[y:y + SH, x + SW - 1:x + SW]),
                'U': (np.s_[y - PAD:y, x:x + SW], np.s_[y:y + 1, x:x + SW]), 'D': (np.s_[y + SH:y + SH + PAD, x:x + SW], np.s_[y + SH - 1:y + SH, x:x + SW])}[s]
        go[a] = go[b]
    p = Painter(go, body, rooms, np.random.default_rng(seed), ground)
    p.outer = outer
    p.paint()
    # 바닥은 같고 물건만 다르므로 OPEN 의 방만 바꿔 넣는다
    for room, boxes in OPEN.items():
        q = copy.deepcopy(p.bare)
        q.open = {room: boxes}
        q.stand = {room: STAND[room]} if room in STAND else {}
        q.objects()
        q.grounded()
        x, y = p.at(room)
        box = np.s_[y:y + SH, x:x + SW]
        assert (p.floor[box] == q.floor[box]).all()
        for name in ('main', 'top', 'depth', 'covered', 'left'):
            getattr(p, name)[box] = getattr(q, name)[box]
        p.placed = [a for a in p.placed if not (x <= a[1] < x + SW and y <= a[2] <= y + SH)] + [a for a in q.placed if x <= a[1] < x + SW and y <= a[2] <= y + SH]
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
        y0 = (q >> 2) * SH
        for x, y, z in ps:
            seen[max(y0, y - 3):y + 1, x:x + 2] = True
    for y, x in zip(*np.nonzero(seen)):
        v = int(walk.v[y, x])
        if v >= C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (SCENE, x, y, k) for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]
    os.makedirs(os.path.join(out, 'water'), exist_ok=True)
    for k, e in M.water_effects(N, WATER_LAYOUT):
        wname = '%d_%d' % (WATER_LAYOUT, k)
        Image.fromarray(M.water_source(N, WATER_LAYOUT, N.tiles(TILES), N.comp(COMP), e[9]), 'RGB').save(os.path.join(out, 'water', wname + '.png'))
        lines.append('water\t%s\t%s\t%s' % (SCENE, '\t'.join(str(v) for v in e[:9]), wname))
    ship_scenes.write_new4_set(M, Tiles(N), out, TILES, COMP)
    return lines, p


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd)
    return lines, [(SCENE, M.tag(wd[0]), '315·316·421', '-', '-', '-', '치브리산길(chiburi_road.py): t%d c%d 방마다 따로' % (TILES, COMP))]
