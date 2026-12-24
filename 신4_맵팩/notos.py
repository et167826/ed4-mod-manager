"""노토스숲(J#48)을 신4 노토스숲(배치 274·418, 타일셋 60·합성표 157) 그림으로 만든다.

프레아우드(freawood.py)와 산포도숲(sanpodo.py)의 규칙을 불러 쓰되 경계는 거의 나무로 그린다: 막힌 땅은 대부분 평지에 선 숲이고
절벽은 턱이 와 닿는 데와 몇 군데에만 남으며, 절벽 위와 숲 가장자리에 밑동이 보이는 나무가 선다. 타일셋 60 은 다른 장면도 쓰므로 겹친 나무를 넣은 사본을 SHEET 로 내준다.
"""
import heapq
import importlib.util
import os

import numpy as np
from scipy import ndimage as nd

import road_scenes as R

SCENE, TILES, COMP, SHEET = 'J#48', 60, 157, 917


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('notos_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Rooms:
    """road_scenes 와 같되 GROVE 도 화면 번호로 친다."""
    SIDES = {**dict(enumerate(R.SIDES)), 102: 'UD'}

    def __getattr__(self, name):
        return getattr(R, name)


P = own('sanpodo')
F = P.F
SH, SW, PAD = F.SH, F.SW, F.PAD
F.SCENE, F.TILES, F.COMP, F.R = SCENE, SHEET, COMP, Rooms()
F.SEED, F.WAVE = 76, 5
P.DECK, P.PONDS, P.TAILS, P.JAGGED, P.COPSE = {}, {}, {}, {}, {}
# 길 가운데의 막힌 자리에 선 나무(freawood.py 와 같은 꼴)
F.THINGS = {
    (13, 5): ((5, 6, 'small_h'),),
    (12, 5): ((14, 11, 'small'), (23, 11, 'small_h')), (11, 11): ((14, 11, 'big'), (23, 11, 'small_h')),
    (11, 5): ((15, 10, 'small'), (4, 13, 'small_h')), (10, 11): ((15, 10, 'big'), (4, 13, 'small_h')),
    (11, 8): ((16, 9, 'big'), (19, 10, 'small')), (10, 13): ((16, 8, 'small'), (18, 10, 'small')),
    (10, 15): ((10, 7, 'small_h'), (15, 10, 'small_h'))}
F.OPEN = {}
# 길 가운데에 바위 언덕 대신 나무가 서는 방: 바위 언덕이 있는 화면(6번)을 나드는 변과 그루터기가 같은 다른 번호로 바꾼다
GROVE = 102
PLAIN = {(11, 8): GROVE, (10, 13): GROVE}
# 수관이 물러나는 정도의 바탕값과 흔들리는 폭, 벽 위에서 가장 깊이 물러나는 칸 수, 크게 나온 수관을 남기는 세기
BARE, SWING, DEEP, BULGE = .45, .6, 5, 2
# 절벽 위의 나무: 자리를 고르는 씨앗, 걷는 땅에서 떨어질 수 있는 칸 수, 우듬지가 걷는 칸 위로 나올 수 있는 칸 수, 나무끼리 겹칠 수 있는 칸을 모두 더한 수
GROW, FAR, OVER, LEAN, EDGE, LAPS = 61, 6.5, 4, 12, 2.9, 45
# 절벽 자리를 고르는 씨앗, 절벽을 남기는 문턱(클수록 적게 남는다)
RIDGE, CLIFFS = 87, .9
LUSH = -.15        # 숲 가장자리의 풀숲이 드문 정도
TRIM = 59
SHOWN = 50          # 이보다 적게 드러나는 절벽은 두지 않는다 (칸)
F.CLIFF, F.BEVEL = {}, {}
F.MOUNDS = {k: F.MOUNDS[min(k, 6)] for k in (2, 5, 6, GROVE)}
# 수관 끝에 드러난 나무뿌리: 첫 줄은 수관 밑에 걸린다
ROOTS = {(1, 0): 0x91, (2, 0): 0x92, (3, 0): 0x93, (0, 1): 0xa0, (1, 1): 0xa1, (2, 1): 0xa2, (3, 1): 0xa3, (0, 2): 0xb0, (1, 2): 0xb1, (2, 2): 0xb2}


class Source:
    """N 과 같되 타일셋 SHEET 를 물으면 TILES 를 준다."""
    def __init__(self, N):
        self.N = N

    def tiles(self, s):
        return self.N.tiles(TILES if s == SHEET else s)

    def map(self, s):
        return self.N.map(TILES if s == SHEET else s)

    def __getattr__(self, name):
        return getattr(self.N, name)


_layout = P.layout


def layout(O, wd):
    """sanpodo.py 의 것에 맵 밖으로 나가는 오른쪽 길을 화면 밖까지 잇는다."""
    walk, places, rooms, go, body, low, perch = _layout(O, wd)
    for r, q in rooms.items():
        if 'R' in R.SIDES[q] and (r[0] + 1, r[1]) not in rooms:
            x0, y0 = F.Forest.at(r)
            for a in (go, low):
                a[y0:y0 + SH, x0 + SW:x0 + SW + PAD] = a[y0:y0 + SH, x0 + SW - 1:x0 + SW]
    return walk, places, rooms, go, body, low, perch


F.layout = layout


class Forest(P.Forest):
    def __init__(self, go, body, low, rooms, *a):
        super().__init__(go, body, low, {r: PLAIN.get(r, q) for r, q in rooms.items()}, *a)

        self.args, self.bare = (go, body, low, rooms, *a), None

    def paint(self):
        # 먼저 한 번 그려 보고, 숲 틈으로 조금만 비치는 절벽은 처음부터 평지로 둔다
        probe = Forest(*self.args)
        for step in (probe.ground, probe.drop, probe.paths, probe.canopy):
            step()
        cliff = probe.wall & ~probe.hill
        lab, _ = nd.label(R.opened(cliff & ~probe.leaf & probe.screen, 2, 2), F.BOX3)
        self.bare = cliff & ~nd.binary_dilation((lab > 0) & (np.bincount(lab.ravel())[lab] >= SHOWN), np.ones((9, 9), bool))
        return super().paint()

    def waves(self, big):
        """고원은 갈 수 있는 땅에 바로 맞대고, 네 칸 넘게 곧은 테두리만 막힌 쪽으로 물려 꺾는다. 물린 자리는 앞면 세 줄이 채우므로
        옆은 한 칸, 앞뒤는 두 칸만 비워 풀밭으로 보이는 막힌 칸을 거의 남기지 않는다."""
        super().waves(big)
        rng, nook = np.random.default_rng([F.SEED, 41]), self.nook()
        near = nd.distance_transform_cdt(~self.go, 'chessboard')
        inside = nd.binary_dilation(self.screen, F.BOX3)
        # 절벽은 군데군데만 남기고 나머지 막힌 땅은 평지로 두어 숲이 경계를 이룬다
        self.notch[:] = big & (R.noise(np.random.default_rng([F.SEED, RIDGE]), self.h, self.w, 7) < CLIFFS)
        if self.bare is not None:
            self.notch |= big & self.bare
        self.notch &= ~nd.binary_dilation((self.kind == F.FACE) & self.go, np.ones((9, 9), bool))        # 턱이 와 닿는 데는 절벽으로 받는다
        lab, _ = nd.label(F.B.high_ground(big & ~self.notch, 8))
        self.notch |= big & nd.binary_dilation((lab > 0) & (np.bincount(lab.ravel())[lab] < 45), np.ones((9, 5), bool))
        ys, xs = np.nonzero(self.screen)
        y0, x0 = ys.min() - 8, xs.min() - 8
        box = np.s_[y0:ys.max() + 9, x0:xs.max() + 9]
        big, near, nook, inside, notch = big[box], near[box], nook[box], inside[box], self.notch[box]
        for _ in range(12):
            rim, more = R.rims(F.B.high_ground(big & ~notch, 8)), False
            for kinds, dy, dx in (((0x20,), 0, -1), ((0x22,), 0, 1), ((0x30, 0x31, 0x32), 1, 0), ((0x10, 0x11, 0x12), -1, 0)):
                a = np.isin(rim, kinds) & inside
                for i, b, e in list(F.runs(a.T if dx else a)):
                    if e - b <= (4 if dx else 5):
                        continue
                    size = 1 if dx else 2
                    for m in rng.permutation(np.arange(b + 1, e - size)):
                        cells = [(c, i) if dx else (i + 3 * (dy > 0), c) for c in range(m, m + size)]       # 앞쪽은 앞면의 밑동 줄
                        cells = [p for p in cells if big[p]]
                        if cells and not any(nook[p] for p in cells) and all(near[p] <= (4 if dx else 2) for p in cells):
                            for p in cells:
                                notch[p] = True
                            more = True
                            break
            if not more:
                break

    def spine(self):
        """방마다 들고 나는 변을 잇는 세 칸 너비의 길. 수관이 덮지 않는다."""
        out = np.zeros(self.go.shape, bool)
        wide = nd.binary_erosion(self.go, F.BOX3)
        room_ = nd.distance_transform_cdt(self.go, 'chessboard')
        for r, q in self.rooms.items():
            ox, oy = self.at(r)
            box = np.s_[oy:oy + SH, ox:ox + SW]
            free, cost = wide[box], 1 + 3. / np.maximum(room_[box], 1) - .5 * self.track[box]
            ends = [min(zip(*np.nonzero(free)), key=lambda p: abs(p[0] - y) + abs(p[1] - x)) for x, y in (F.EXIT[k] for k in F.R.SIDES[q])]
            for end in ends[1:]:
                far, last, heap = {ends[0]: 0}, {}, [(0, ends[0])]
                while heap:
                    d, p = heapq.heappop(heap)
                    if p == end:
                        break
                    if d > far[p]:
                        continue
                    for v in ((p[0] - 1, p[1]), (p[0] + 1, p[1]), (p[0], p[1] - 1), (p[0], p[1] + 1)):
                        if 0 <= v[0] < SH and 0 <= v[1] < SW and free[v] and d + cost[v] < far.get(v, 1e9):
                            far[v], last[v] = d + cost[v], p
                            heapq.heappush(heap, (far[v], v))
                while end in last:
                    out[oy + end[0], ox + end[1]] = True
                    end = last[end]
                out[oy + end[0], ox + end[1]] = True
        return nd.binary_dilation(out, F.BOX3) & self.go

    def canopy(self):
        """수관이 군데군데 바위벽 너머로 물러나 흙이 드러난다. 앞면이 안 보이는 고원은 평지로 읽히니 한두 칸만 드러낸다."""
        super().canopy()
        rng, wall, full = np.random.default_rng([F.SEED, TRIM]), self.wall & ~self.hill, self.leaf
        tree, clear = self.busy()
        spine, inside = self.spine(), nd.binary_dilation(self.screen, F.BOX3)
        fixed = self.shade_leaf | self.below
        ban = tree | clear | self.hill | self.middle | self.bank | self.toe | self.cliff | (self.step > 0) & self.go | self.track | spine
        may = (full | self.no) & ~ban | fixed             # 수관이 놓일 수 있는 칸
        inner = np.where(wall, nd.distance_transform_edt(wall), -nd.distance_transform_edt(~wall))
        front = nd.distance_transform_edt(~((self.face >= 0x60) & ~self.hill))
        gap = R.noise(rng, self.h, self.w, 3.4) * SWING + BARE + .5 * np.exp(-front / 3)
        for y, x in self.tops:          # 길 쪽으로 크게 나온 수관은 남긴다
            gap -= BULGE * np.exp(-((self.yy - y) ** 2 + (self.xx - x) ** 2) / 2 / 2.2 ** 2)
        most = np.clip(DEEP - .9 * np.maximum(front - 4, 0), 1.5, DEEP)
        floor = np.clip(gap * 5, -6, most) + R.noise(rng, self.h, self.w, .8) * .8
        plain = self.no & ~self.wall & ~self.middle & ~self.bank & ~self.toe & ~self.cliff          # 벽도 물건도 없이 막힌 칸
        self.leaf = R.opened(full & may & (inner >= floor) | plain & ~ban | fixed, 2, 2)

        def reach(y, x, dy, dx, size):
            """(y, x) 를 덮는 둥근 끝에서 숲까지 이어지는 수관."""
            arm, slant = np.zeros(self.leaf.shape, bool), rng.uniform(-.5, .5)
            for k in range(-1, 10):
                arm |= np.hypot(self.xx - x - dx * k - (dy != 0) * slant * k, self.yy - y - dy * k - (dx != 0) * slant * k) < size + .25 * k
                if k > 1 and (arm & self.leaf).sum() > 12:
                    break
            self.leaf |= arm & may

        def push():
            """수관과 벽이 이어져 곧은 경계가 된 데는 수관을 길 쪽으로 내민다."""
            nonlocal may
            ground = ~(self.leaf | self.wall | crown)
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                a = ground & ~F.shift(ground, dx, dy) & self.screen & ~nd.binary_dilation(self.hill, F.BOX3)
                for i, b, e in list(F.runs(a.T if dx else a)):
                    if e - b > 5:
                        m = int(rng.integers(b + 1, e - 1))
                        y, x = (m, i) if dx else (i, m)
                        may = may | (np.hypot(self.xx - x, self.yy - y) < rng.uniform(1.5, 2.6)) & (self.go | plain) & ~ban
                        reach(y + dy, x + dx, dy, dx, rng.uniform(1.6, 2.4))
        crown = np.zeros(self.leaf.shape, bool)
        # 세로길의 양옆은 수관이 세 칸 넘게 드나든다
        for r, q in self.rooms.items():
            if F.R.SIDES[q] != 'UD':
                continue
            ox, oy = self.at(r)
            for dx in (-1, 1):
                box = np.s_[oy:oy + SH, ox:ox + SW]
                for _ in range(8):
                    ground = ~(self.leaf | self.wall)[box]
                    end = [np.nonzero(v)[0][0 if dx < 0 else -1] for v in ground]
                    if np.ptp(end) > 3:
                        break
                    y = int(rng.integers(3, SH - 3))
                    extra = np.hypot(self.xx - ox - end[y], (self.yy - oy - y) * rng.uniform(.8, 1)) < rng.uniform(2.4, 3.6)
                    may |= extra & self.go & ~ban & ~nd.binary_dilation(self.track, F.BOX3)
                    reach(oy + y, ox + int(end[y]), 0, dx, rng.uniform(2, 3))
        for turn in range(6):
            before = self.leaf.copy()
            # 곧게 드러난 테두리는 숲에서 뻗어 나온 수관으로 끊는다
            for kinds, dy, dx in (((0x30, 0x31, 0x32, 0x34), -1, 0), ((0x10, 0x11, 0x12), 1, 0), ((0x20,), 0, 1), ((0x22,), 0, -1)):
                a = np.isin(self.rim, kinds) & ~self.leaf & inside & ~self.hill
                for i, b, e in list(F.runs(a.T if dx else a)):
                    if e - b > (4 if dx else 5):
                        m = int(rng.integers(b + 1, e - 1))
                        reach(*((m, i) if dx else (i, m)), dy, dx, rng.uniform(1.6, 2.6))
            push()
            # 벽도 물건도 없이 막힌 칸이 세 칸 넘게 이어진 데와 벽에서 떨어진 막힌 칸은 숲에서 이어진 수관으로 덮는다
            lab, _ = nd.label(plain & ~self.leaf & inside, F.BOX3)
            need = (plain & ~nd.binary_dilation(self.wall, F.BOX3) | (lab > 0) & (np.bincount(lab.ravel())[lab] > 2)) & may
            lab, _ = nd.label(self.leaf | need)
            size = np.bincount(lab.ravel())
            for i, box in enumerate(nd.find_objects(lab), 1):
                blob = lab[box] == i
                if (blob & fixed[box]).any() or not (blob & inside[box]).any() or size[i] > 60 and not (blob & (need & ~self.leaf)[box]).any():
                    continue
                blob = lab == i
                if size[i] > 60:
                    self.leaf |= blob
                    continue
                if not (blob & need).any():
                    self.leaf &= ~blob
                    continue
                for k in range(1, 7):
                    grown = nd.binary_dilation(blob, F.BOX3, iterations=k) & may
                    if (grown & self.leaf & ~blob).any():
                        break
                self.leaf |= grown
            self.leaf = R.opened(self.leaf, 2, 2)
            lab, _ = nd.label(~self.leaf)        # 땅과 이어지지 않고 숲 속에 홀로 드러난 자리는 덮는다
            self.leaf |= may & ~np.isin(lab, np.unique(lab[self.go & ~self.leaf]))
            self.notch |= plain & ~self.leaf
            if turn == 1:
                self.bend(ban & self.go)
            elif turn > 1 and (self.leaf == before).all():
                break
        self.leaf = R.opened(self.leaf & ~tree & ~self.nook(), 2, 2)          # 올라선 인물이 수관에 잘리지 않게
        self.grove(tree | self.nook())
        ban, may, crown = ban & ~(clear & ~tree & ~self.nook() & ~spine & ~self.track & (self.step == 0)) | self.wood, may & ~self.wood, self.crown
        for _ in range(14):
            push()
            lab, _ = nd.label(self.wall & ~self.hill & ~self.leaf)          # 숲 사이로 점처럼 비치는 흙은 덮는다
            self.leaf |= (lab > 0) & (np.bincount(lab.ravel())[lab] < 12) & may
            self.leaf = R.opened(self.leaf, 2, 2)
        self.brow()
        self.cover = self.leaf & self.go

    def grove(self, shut):
        """절벽 위에 설 나무의 자리를 고른다. 밑동 둘레의 수관은 가까운 땅까지 이어지게 걷어, 흙이 숲 속의 구멍이 아니라 절벽 끝의 빈터로 보인다."""
        rng, inside = np.random.default_rng([F.SEED, GROW]), self.screen
        flat = self.no & ~self.wall & ~self.middle & ~self.bank & ~self.toe & ~self.cliff & inside
        soil = self.t & ~self.hill & inside & (self.rim == 0x21) | flat
        far, (gy, gx) = nd.distance_transform_edt(~(self.go & ~self.leaf & inside), return_indices=True)
        rock = self.wall | (self.step > 0) & self.go
        seen = far + rng.random(soil.shape) * 3
        rough = R.noise(rng, self.h, self.w, 1.1) * .7
        bad = shut | self.leaf & self.go | self.shade_leaf | (self.step > 0) & self.go | ~inside
        self.high, wood, feet, way, laps = [], np.zeros(soil.shape, int), np.zeros(soil.shape, bool), np.zeros(soil.shape, bool), 0
        for y, x in sorted(zip(*np.nonzero(F.shift(soil, 0, -1) & (far < FAR))), key=lambda p: seen[p]):
            for sort in ('big', 'small') if rng.random() < .55 else ('small', 'big'):
                at = np.array(list(F.TREES[sort])) + (x, y)
                foot = at[at[:, 1] >= y - 1]
                level = flat[y - 1, x:x + 2].all() and not rock[y - 2:y + 2, x - 2:x + 5].any()          # 평지의 나무는 줄기만 막힌 칸이면 되고 뿌리는 길섶으로 나온다
                if (at < 0).any() or not (level and (soil | self.go & ~self.track)[foot[:, 1], foot[:, 0]].all() or soil[foot[:, 1], foot[:, 0]].all()):
                    continue
                u, v = at.T
                lap = int((wood[v, u] > 0).sum())
                if level and far[y - 1, x:x + 2].max() > EDGE or bad[v, u].any() or feet[v, u].any() or wood[y - 1:y + 2, x - 1:x + 3].any() or lap > 5 or laps + lap > LAPS or self.go[v, u].sum() > (LEAN if level else OVER):
                    continue
                if len({(int(i) - PAD) // SW for i in u}) > 1 or len({(int(j) - PAD) // SH for j in v}) > 1:
                    continue
                self.high.append((x, y, sort))
                laps += lap
                wood[v, u] += 1
                feet[y - 2:y + 2, x - 1:x + 3] = True
                ty, tx = gy[y, x], gx[y, x]
                if level:
                    self.leaf[y - 1:y + 1, x - 1:x + 3] &= ~flat[y - 1:y + 1, x - 1:x + 3]
                    way[y - 1:y + 1, x - 1:x + 3] = True
                for k in () if level else np.linspace(0, 1, 8):
                    cy, cx = y + (ty - y) * k, x + .5 + (tx - x - .5) * k
                    size = 2.7 - 1.0 * k
                    away = (np.hypot(self.xx - cx, (self.yy - cy) * 1.35) + rough < size) & (self.wall | flat) & ~self.go
                    self.leaf &= ~away
                    if k > .3:
                        way |= away
                break
        self.high.sort(key=lambda p: p[1])
        self.leaf = R.opened(self.leaf, 2, 2)
        clear = feet | way
        for _ in range(12):          # 빈터의 곧은 가장자리로는 수관이 들쭉날쭉 나온다
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                a = self.leaf & F.shift(self.t & ~self.leaf, dx, dy) & inside
                for i, b, e in list(F.runs(a.T if dx else a)):
                    if e - b > 3:
                        m = int(rng.integers(b + 1, e - 1))
                        cy, cx = (m, i + dx) if dx else (i + dy, m)
                        self.leaf |= (np.hypot(self.xx - cx, self.yy - cy) < rng.uniform(1.1, 2)) & self.wall & ~self.go & ~clear & ~shut
        self.leaf = R.opened(self.leaf, 2, 2)
        self.crown = wood > 0
        self.wood = nd.binary_dilation(feet, F.BOX3) | (wood > 0) | way

    def raise_trees(self):
        """절벽 위의 나무. 인물이 닿지 않는 수관은 칸 층으로 내리고 그 위에 나무를 얹는다."""
        near = self.go.copy()
        for k in range(1, 4):           # 걷는 칸에 선 인물의 몸이 겹치는 칸
            near |= F.shift(self.go, 0, k)
        core = set(F.LEAF_IN.values()) | {F.LEAF_CORE + 16 * j + i for j in range(3) for i in range(3)}
        done, hang = set(), self.depth.copy()
        for x, y, sort in self.high:
            for (dx, dy), k in F.TREES[sort].items():
                at = y + dy, x + dx
                if self.leaf[at] and not self.go[at] and at not in done and (not near[at] or (self.sheet[k][..., 3] > 127).mean() > .45):       # 나무가 거의 덮는 칸은 나무가 인물을 가린다
                    if int(self.top[at]) not in core:           # 성긴 수관 밑의 흙은 바닥 층으로 내린다
                        under = int(self.main[at])
                        tiles = [t for t in self.layers[under - F.C] if t != 1] if under >= F.C else [under] if under > 1 else []
                        if len(tiles) > 1:
                            continue
                        if tiles and (self.sheet[tiles[0]][..., 3] < 128).any():
                            continue
                        if tiles:
                            self.floor[at] = tiles[0]
                    self.main[at], self.top[at], self.depth[at] = self.top[at], F.NONE, F.FLAT
            self.plant(x, y, sort)
            for dx, dy in F.TREES[sort]:            # 수관과 겹친 데는 수관의 깊이를 따른다
                at = y + dy, x + dx
                if self.leaf[at]:
                    self.depth[at] = max(self.depth[at], hang[at])
            done |= {(y + dy, x + dx) for dx, dy in F.TREES[sort]}

    def grow(self, spots):
        self.raise_trees()
        self.thicket()
        super().grow(spots)

    def thicket(self):
        """절벽 밑과 숲 가장자리를 따라 우거진 키 큰 풀."""
        rng = np.random.default_rng([F.SEED, 71])
        clear = self.go & (self.main == 1) & (self.top == F.NONE) & self.screen & ~self.leaf & ~self.nook()
        clear &= ~nd.binary_dilation(self.track | (self.step > 0), F.BOX3)
        edge = nd.distance_transform_edt(~(self.leaf | self.wall | self.middle))
        bush = R.opened(clear & (R.noise(rng, self.h, self.w, 1.5) - .16 * np.maximum(edge - 1.5, 0) > LUSH), 3, 2)
        for y, x in zip(*np.nonzero(bush)):
            row = 0 if not bush[y - 1, x] else 2 if not bush[y + 1, x] else 1
            col = 0 if not bush[y, x - 1] else 2 if not bush[y, x + 1] else 1
            self.main[y, x] = F.C | F.TUFT[row] + col

    def brow(self):
        """넓게 드러난 흙과 맞닿은 수관 끝을 나무뿌리 한 그루가 들어갈 만큼 고른다."""
        rng, leaf = np.random.default_rng([F.SEED, 51]), self.leaf
        soil = self.t & ~self.hill & (self.rim == 0x21) & self.screen
        spots = []
        for y, x in zip(*np.nonzero(soil & leaf & ~F.shift(leaf, 0, 1))):
            under, head = np.s_[y + 1:y + 3, x:x + 4], np.s_[y - 1:y + 1, x:x + 4]
            if soil[under].all() and self.wall[head].all() and leaf[y - 1, x:x + 4].all() and leaf[under].sum() <= 4 and not self.wood[y:y + 3, x:x + 4].any():
                spots.append((y, x))
        rng.shuffle(spots)
        got = []
        for y, x in spots:
            if all(abs(x - a) > 6 or abs(y - b) > 4 for a, b in got):
                got.append((x, y))
                leaf[y, x:x + 4], leaf[y + 1:y + 3, x:x + 4] = True, False
        self.leaf = R.opened(leaf, 2, 2)

    def things(self):
        for y in np.nonzero(self.shade_leaf.any(1))[0]:         # 언덕 덤불은 한 줄이 같은 깊이다
            for i, b, e in F.runs(self.shade_leaf[y:y + 1]):
                self.depth[y, b:e] = self.depth[y, b:e].max()
        super().things()
        self.stumps()

    def stumps(self):
        """수관이 물러난 고원의 흙에 나무뿌리를 둔다."""
        rng = np.random.default_rng([F.SEED, 21])
        soil = self.t & ~self.hill & (self.rim == 0x21) & (self.main < 0xff00) & self.screen
        ok = np.ones(soil.shape, bool)
        for (dx, dy) in ROOTS:
            ok &= F.shift(soil, dx, dy) & (F.shift(self.leaf, dx, dy) == (dy == 0))
        spots = list(zip(*np.nonzero(ok)))
        rng.shuffle(spots)
        self.roots_at = []
        for y, x in spots:
            if all(abs(x - a) > 6 or abs(y - b) > 4 for a, b in self.roots_at):
                self.roots_at.append((x, y))
                for (dx, dy), k in ROOTS.items():
                    self.main[y + dy, x + dx] = k


F.Forest = Forest


def build(M, O, N, out, wd, keep=None):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개, keep = 그린 Forest 를 담을 목록."""
    P.Forest.find = P.comp_index(N.comp(COMP))
    Forest.sheet = N.tiles(TILES)
    P.Forest.layers = [[int(v) for v in row[:14] if v] for row in N.comp(COMP)]
    lines, _ = F.build(M, O, Source(N), out, wd, keep)
    return lines, [(SCENE, M.tag(wd[0]), '274·418', '-', '-', '-', '노토스숲(notos.py): t%d(%d) c%d 방마다 따로' % (SHEET, TILES, COMP))]
