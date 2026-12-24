"""왕도도로 티아다리–바로아(J#131)를 신4 아놀가도 뒤쪽(배치 282·283, 타일셋 58·합성표 154) 그림으로 짠다.

땅 모양을 앉히고 길 가운데의 막힌 자리와 나무를 고르는 규칙은 구4 화면이 같은 이코느도로(ikon_road.py)의 것을, 돌길·절벽·고원 위의 그림은
타일 번호가 같은 알테가도(alte_road.py)의 것을 따로 읽어 이 길의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 금빛 풀밭과 돌길, 짙은 키 큰 풀
  - 막힌 칸: 두 층으로 솟은 흰 바위 고원과 나무. 바위기둥은 고원 위에 선다
베네키아도로도 타일셋 58 을 쓰므로 반 칸 옮긴 물건과 겹친 물건은 번호를 따로 매긴 시트(SHEET)에 담는다. 합성표는 고치지 않는다.
걷는 판정은 구4 그대로다.
"""
import importlib.util
import itertools
import os

import numpy as np
from scipy import ndimage as nd

import road_scenes as R
from road_scenes import FLAT, NONE, ring, shift

SCENE, TILES, COMP, SHEET, SEED = 'J#131', 58, 154, 910, 6


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('baroa_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


I, L = own('ikon_road'), own('alte_road')
A, B, S, Q = I.A, I.B, I.S, I.Q
K, C, BOX3, SW, SH, PAD = A.K, A.C, A.BOX3, A.SW, A.SH, A.PAD
A.SCENE, A.TILES, A.COMP, A.SEED = SCENE, SHEET, COMP, SEED
A.ENEMIES = ()
A.SIGNS = {(7, 11): (18, 9)}          # 갈림길 이정표의 왼쪽 열, 밑동 줄
Q.RIVER, Q.CORNER = {}, {}
# 의뢰의 인물과 적이 서는 자리: 화면 번호 → (열, 줄). 나무와 고원이 가리지 않는다
FOLK = {8: ((13, 8), (12, 9), (11, 8)), 11: ((22, 7), (20, 10), (14, 11), (8, 10))}
B.WANT = 2.2            # 고원이 막힌 칸을 덮으려는 정도

# 그림이 없고 합성표도 배치도 쓰지 않는 번호
SPARE = [k for a, b in ((0x353, 0x400), (0x280, 0x28a), (0x290, 0x299), (0x29a, 0x29d), (0x2a0, 0x2a9), (0x2aa, 0x2ad), (0x2b0, 0x2bd),
                        (0x180, 0x18a), (0x190, 0x19d), (0x1a0, 0x1ad), (0x1b0, 0x1bd)) for k in range(a, b)]
# 이 길이 쓰지 않는 원본 그림의 번호. SHEET 는 이 길만 쓰므로 비워서 쓴다
FREED = [*range(0x2bd, 0x353), *range(0x1bd, 0x280)]
SPARE += FREED

# ---- 물건: 배치 282·283 에 선 것과 칸마다 같다 ----
TREE, CRAG, SPIRE = L.TREE, L.CRAG, L.SPIRE
A.TREE, A.CRAG = TREE, CRAG
A.HALVES = {'tree': A.half(TREE), 'crag': A.half(CRAG)}
pairs = sorted({p for t in A.HALVES.values() for p in t.values()})
A.HALF, I.STACK = dict(zip(pairs, SPARE)), SPARE[len(pairs):]
THINGS = {n: v for n, v in L.THINGS.items() if n[-2:] != '_h'}
for name, foot in (('tree', (1, 0)), ('crag', (0, 0))):
    cells = {at: A.HALF[p] for at, p in A.HALVES[name].items()}
    THINGS[name + '_h'] = cells, (foot,), tuple(p for p in cells if p[1] >= 0 and p != foot)
A.THINGS = S.THINGS = I.THINGS = THINGS
A.FULL = L.FULL
I.CROWNS = {n: {p for p in THINGS[n][0] if p[1] < 0} for n in ('tree', 'tree_h')}
I.LEAVES = ((1, -4), (2, -4), (0, -3), (1, -3), (2, -3), (3, -3), (1, -2), (2, -2))


def wooded(spots):
    """원본의 풀밭에는 바위가 없으니 나무가 설 수 있는 자리에는 나무만 세운다."""
    out = []
    for spot in spots:
        got = []
        for g in spot:
            t = [p for p in g if p[0][0] == 't']
            if t and t not in got:
                got.append(t)
        out.append(got or spot)
    return out


A.MIDDLE = {q: wooded(spots) for q, spots in A.MIDDLE.items()}
# 같은 화면을 여러 방이 쓰므로 가운데의 큰 덩이도 방마다 낮은 고원이거나 나무
A.MIDDLE[2][0].append([('crag', 23, 6)])
A.MIDDLE[2][1].append([('crag', 10, 7)])
A.MIDDLE[3][1:] = [[[('crag', 21, 4)]], [[('crag_h', 18, 5)], [('tree_h', 17, 5)]], [[('tree', 5, 8)], [('crag', 6, 8)]], [[('crag', 15, 10)], [('tree', 14, 10)]]]
A.MIDDLE[6].append([[('tree', 5, 6), ('tree', 11, 9)], [('tree', 13, 6), ('tree', 7, 9)]])
A.MIDDLE[11][0].append([('crag', 22, 10)])
A.MIDDLE[14][0], A.MIDDLE[14][3] = [[('tree', 14, 7)]], [[('tree', 11, 12)]]
A.KNOLL[6] = {3: (8, 6)}
A.BIG = 60              # 가운데의 덩이가 이 칸 수부터는 늘 낮은 고원

# 낮은 고원 대신 나무가 설 칸: 방 → (왼쪽, 위, 오른쪽, 아래)
WOODS = {(4, 12): (5, 3, 28, 12), (5, 11): (5, 3, 28, 12), (5, 9): (5, 5, 28, 11), (7, 6): (5, 3, 28, 12), (7, 12): (15, 2, 24, 7)}


class Painter(I.Painter):
    def reach(self):
        """인물은 두 칸 너비로 서고 비스듬히도 걷는다."""
        stand = self.go & shift(self.go, 1, 0)
        lab, _ = nd.label(stand, BOX3)
        size = np.bincount(lab.ravel())
        size[0] = 0
        main = lab == size.argmax()
        return main | shift(main, -1, 0)

    def retreat(self, no):
        """같은 화면을 쓰는 방끼리 절벽의 굴곡이 다르게, 길가 고원이 물러나 나무에 자리를 내주는 칸. 화면 끝 두 칸은 절벽으로 남긴다."""
        out, turn = np.zeros(no.shape, bool), {}
        yy, xx = np.mgrid[:self.h, :self.w]
        for r, q in sorted(self.screens.items()):
            n = turn[q] = turn.get(q, -1) + 1
            x, y = self.at(r)
            box = np.zeros(no.shape, bool)
            x0, x1 = (0 if 'L' in self.rooms[r] else 2), SW - (0 if 'R' in self.rooms[r] else 2)
            box[y + 5:y + SH - (0 if 'D' in self.rooms[r] else 1), x + x0:x + x1] = True
            near = box & no & nd.binary_dilation(self.go, np.ones((5, 5), bool))
            spots = np.argwhere(near)
            for _ in range(BITES if len(spots) else 0):
                b, a = spots[int(self.rng.integers(len(spots)))]
                out |= box & (((xx - a) / self.rng.uniform(1.8, 3.2)) ** 2 + ((yy - b) / self.rng.uniform(1.3, 2.3)) ** 2 <= 1)
        return out & no

    def plots(self):
        """길가에 외따로 막힌 덩이 가운데, 이 방에서는 낮은 고원 대신 나무가 설 것. 같은 화면의 방마다 번갈아 고른다."""
        lab, _ = nd.label(~self.go & ~self.middle)
        size, out, turn = np.bincount(lab.ravel()), np.zeros(lab.shape, bool), {}
        for r, q in sorted(self.screens.items()):
            n = turn[q] = turn.get(q, -1) + 1
            x, y = self.at(r)
            x0, y0, x1, y1 = WOODS.get(r, (0, 0, 0, 0))
            out[y + y0:y + y1, x + x0:x + x1] = True
            for i, k in enumerate(k for k in np.unique(lab[y:y + SH, x:x + SW]) if k and size[k] < A.ISLAND):
                if (n + i + q) % 3 == 0:
                    out |= lab == k
        return out

    def shape(self):
        """이코느도로의 땅 모양 규칙에서 강을 빼고, 같은 화면을 쓰는 방끼리 달라지게 고원이 물러날 자리(retreat)와 낮은 고원 대신 나무가 설 덩이(plots)를 더했다."""
        go, rng, shape = self.go, self.rng, self.go.shape
        self.inside, self.bodies = np.zeros(shape, bool), []
        doors, self.wander = np.zeros(shape, bool), np.zeros(shape, bool)
        for r, q in self.screens.items():
            x, y = self.at(r)
            self.inside[y:y + SH, x:x + SW] = True
            for s in self.rooms[r]:
                doors[{'L': np.s_[y + 3:y + 12, x - 3:x + 3], 'R': np.s_[y + 3:y + 12, x + SW - 3:x + SW + 3], 'U': np.s_[y - 3:y + 3, x + 9:x + 23], 'D': np.s_[y + SH - 3:y + SH + 3, x + 9:x + 23]}[s]] = True
        self.sign = np.zeros(shape, bool)
        for r, (a, b) in A.SIGNS.items():
            x, y = self.at(r)
            self.sign[y + b - 2:y + b + 1, x + a:x + a + 2] = True
            self.wander[y + b - 3:y + b + 2, x + a - 1:x + a + 3] = True
        self.folk = np.zeros(shape, int)            # 그 자리에 선 인물의 발 줄
        for r, q in self.screens.items():
            x, y = self.at(r)
            for a, b in FOLK.get(q, ()):
                self.folk[y + b - 3:y + b + 1, x + a:x + a + 2] = y + b
        self.wander |= self.folk > 0
        lab, _ = nd.label(~go, BOX3)
        size = np.bincount(lab.ravel())
        self.middle = ~go & (size[lab] < A.ISLAND)
        knoll = self.middle & (size[lab] >= A.BIG)
        bulk = knoll.copy()
        self.choice, turn = {}, {}
        tight4 = go & ~nd.binary_opening(go, np.ones((4, 1), bool))
        self.alike = {}         # 화면마다 앞서 짠 방들에 선 물건
        for r, q in sorted(self.screens.items()):
            n = turn[q] = turn.get(q, -1) + 1
            x, y = self.at(r)
            ways = []
            for i, spot in enumerate(A.MIDDLE[q]):
                kind = A.KNOLL.get(q, {}).get(i)
                hill = kind and not A.boxy(lab == lab[y + kind[1], x + kind[0]], go & tight4)
                ways.append([(m, spot[m] if m < len(spot) else [('hill', *kind)]) for m in range(len(spot) + bool(hill))])
            before = self.alike.setdefault(q, [])
            best = None
            for pick in itertools.product(*ways):
                have = [p for _, g in pick for p in g]
                cost = sum(I.same(have, b) ** 2 for b in before), sum((m + n + i + q) % len(ways[i]) for i, (m, _) in enumerate(pick))
                if best is None or cost < best[0]:
                    best = cost, pick, have
            for i, (m, g) in enumerate(best[1] if best else ()):
                self.choice[r, i] = m
                if g[0][0] == 'hill':
                    knoll |= lab == lab[y + g[0][2], x + g[0][1]]
            before.append(best[2] if best else [])
        for (r, i), m in self.choice.items():        # 물건이 서는 칸은 고원이 덮지 않는다
            x, y = self.at(r)
            spot = A.MIDDLE[self.screens[r]][i]
            for name, a, b in spot[m] if m < len(spot) else ():
                for dx, dy in THINGS[name][0]:
                    self.wander[max(y + b + dy, 0), x + a + dx] = True
        self.low, self.bank = np.zeros(shape, bool), np.zeros(shape, int)
        side = ~go & ~self.middle
        no = side & ~self.retreat(side)
        tight = go & ~nd.binary_opening(go, np.ones((5, 1), bool))
        shut = doors | self.wander | tight | nd.binary_dilation(self.middle, BOX3)
        mood = 0.55 * R.noise(rng, *shape, 1.5) + 0.35 * R.noise(rng, *shape, 3)
        mood[~self.inside] = 0
        t = A.filled(no, shut)
        edge = nd.binary_dilation(go, np.ones((13, 13), bool)) & nd.binary_dilation(self.inside, np.ones((9, 5), bool)) & (no | nd.binary_dilation(no, np.ones((7, 3), bool)))
        t = A.Shape(no, self.inside, shut, mood, np.full(shape, 2.2)).run(t, rng, 6000 * len(self.rooms), np.argwhere(edge))
        lab2, _ = nd.label(t)
        wide = np.array([True] + [b[1].stop - b[1].start > 3 for b in nd.find_objects(lab2)])
        t &= (np.bincount(lab2.ravel()) >= 9)[lab2] & wide[lab2]      # 기둥처럼 좁은 고원은 두지 않는다
        self.no = no
        # 길 가운데와 길가의 낮은 고원
        around = nd.binary_dilation(self.wall_of(t), BOX3)
        k = A.filled(knoll | no & ~around, doors | self.wander | around | self.plots() | nd.binary_dilation(self.middle & ~knoll, BOX3) | tight4, 2)
        for _ in range(8):          # 앞뒤 변이 다섯 칸보다 곧게 이어지면 한쪽 끝을 줄인다
            cuts = 0
            for edge in (k & ~shift(k, 0, -1), k & ~shift(k, 0, 1)):
                for y, a, b in self.runs(edge, True):
                    if b - a > 5 and k[y, a:b].all():
                        n, left = max(b - a - 5, 1), rng.random() < .5
                        k[y - 4:y + 5, a:a + n] &= not left
                        k[y - 4:y + 5, b - n:b] &= bool(left)
                        cuts += 1
            k = A.filled_again(k)
            if not cuts:
                break
        lab2, _ = nd.label(k)
        for i, box in enumerate(nd.find_objects(lab2), 1):
            on = lab2[box] == i
            if on.shape[1] < 4 or not (bulk[box] & on).any() and (on.all() or on.sum() < LEAST):
                k[box] &= ~on
        self.k = k = R.drop_small(k, 6)
        self.high = t
        self.t = t | k
        self.rim = np.where(k, R.rims(k), R.rims(t))
        self.wall = (A.ups(t, 3) <= 3) | (A.ups(k, 2) <= 2)
        self.over = self.t & go
        # 한 층 위
        deep = nd.binary_erosion(t & no, BOX3, border_value=1)
        far = nd.distance_transform_cdt(self.t, 'chessboard')
        mood2 = 0.8 * R.noise(rng, *shape, 2.2) + 0.12 * np.minimum(far, 6) - 0.45
        t2 = R.high_ground(deep & (mood2 > 0), 8)
        spots = np.argwhere(deep & nd.binary_dilation(self.inside, np.ones((9, 9), bool)))
        t2 = A.Shape(deep, self.inside, np.ones(shape, bool), mood2, np.zeros(shape), 0.8).run(t2, rng, 1200 * len(self.rooms), spots)
        holes, _ = nd.label(nd.binary_fill_holes(t2) & ~t2)
        self.t2 = R.drop_small(t2 | (holes > 0) & (np.bincount(holes.ravel()) < 16)[holes], 10)

    def on_sign(self, name, x, y):
        return super().on_sign(name, x, y) or any(0 < self.folk[y + dy, x + dx] <= y for dx, dy in THINGS[name][0] if (dx, dy) not in THINGS[name][2])

    def grounds(self):
        """금빛 풀밭과 돌길. 돌길의 가장자리는 칸마다 꺾는다."""
        rng, ph, wall = self.rng, self.phase, self.wall
        room = self.roomy & ~nd.binary_dilation(wall, BOX3)
        s = self.stone
        self.stone = s = R.drop_small(I.wavy(s, room & nd.binary_dilation(s, BOX3), s & ~self.path & ~self.gates(), rng), 6)
        self.dirt, self.sand, self.grass = s, np.zeros(wall.shape, bool), ~s & ~wall
        self.floor = np.where(s, L.STONE, L.DIRT) + ph
        self.main = np.where(s, ring(s, 0x08, 0x19), self.main)
        dark = L.shadows(self.high)
        self.shade = np.where((dark > 0) & ~wall & ~s, dark, NONE)
        self.top = np.where(self.top != NONE, self.top, self.shade)

    def cliffs(self):
        L.Painter.cliffs(self)

    def one_room(self, *a):
        return L.Painter.one_room(self, *a)

    def lonely(self):
        """인물이나 팻말, 옆의 물건 때문에 비게 된 길 가운데의 막힌 자리에 들어가는 물건을 찾아 세운다. 끝내 없으면 팻말 밑동이나 앞뒤 나무 사이에 걸치는 바위라도 둔다."""
        drawn = self.t | self.wall
        for n, x, y, _ in self.placed:
            for dx, dy in THINGS[n][0]:
                drawn[y + dy, x + dx] = True
        lab, _ = nd.label(self.middle, BOX3)
        for i, box in enumerate(nd.find_objects(lab), 1):
            on = lab == i
            if (drawn & on).any():
                continue
            spots = [(int(x), int(y)) for y, x in np.argwhere(on)][::-1]
            room = (spots[0][0] - PAD) // SW, (spots[0][1] - PAD) // SH
            for loose in (False, True):
                ways = [(name, x - fx, y - fy) for name in ('tree', 'tree_h', 'crag', 'crag_h') for x, y in spots for fx, fy in THINGS[name][1]]
                ways = [w for w in ways if all(on[w[2] + dy, w[1] + dx] for dx, dy in THINGS[w[0]][1]) and not (w[0][0] == 't' and self.clash(*w))
                        and (self.free(*w, room) or loose and w[0] == 'crag_h' and self.fits(*w, room) and all(self.top[p] == NONE or w[2] < self.back[p] or self.front[p] in range(w[2]) for p in ((w[2] + dy, w[1] + dx) for dx, dy in THINGS['crag_h'][0])))]
                if ways:
                    self.put(*ways[0])
                    break

    def lined(self, name, x, y):
        """(x, y)에 바위를 더 세우면 바위 셋이 사이에 한 칸도 두지 않고 가로로 늘어서는가."""
        mid = lambda n, a: a - .5 * (n == 'crag_h')
        rocks = [(mid(n, a), b) for n, a, b, up in self.placed if n[0] == 'c' and not up]
        me = mid(name, x), y
        near = sorted(p for p in rocks if abs(p[0] - me[0]) <= 7 and abs(p[1] - y) <= 2) + [me]
        follow = lambda p, q: 1 < q[0] - p[0] < 3 and abs(q[1] - p[1]) <= 1
        return any(me in (p, q, r) and follow(p, q) and follow(q, r) for p in near for q in near for r in near)

    def pillars(self):
        """구4 의 기둥처럼 벽에서 떨어져 두 칸만 막힌 자리에 바위를 세운다. bar 는 세 칸 넘게 이어진 자리만 채운다."""
        go, solid = self.go, self.t | self.wall | self.sign
        near = nd.binary_dilation(self.t | self.wall, BOX3)
        for n, x, y, _ in self.placed:
            for dx, dy in THINGS[n][0]:
                if dy >= -1:
                    solid[y + dy, x + dx] = True
        shaded = self.clear_shade()
        for y, x in np.argwhere(~go & ~solid & ~near & self.inside)[::-1]:
            y, x = int(y), int(x)
            room = (x - PAD) // SW, (y - PAD) // SH
            two = np.s_[y, x:x + 2]
            if go[two].any() or solid[two].any() or near[two].any() or not (go[y - 1, x:x + 2].all() or go[y + 1, x:x + 2].all()):
                continue
            for name, ox in (('crag', x), ('crag_h', x), ('crag_h', x + 1), ('tree', x - 1), ('tree_h', x - 1), ('tree_h', x)):
                if self.free(name, ox, y, room) and not (self.clash(name, ox, y) if name[0] == 't' else self.rowed(ox, y) or self.lined(name, ox, y)):
                    self.put(name, ox, y)
                    for dx, dy in THINGS[name][0]:
                        if dy >= -1:
                            solid[y + dy, ox + dx] = True
                    break
        self.left &= ~self.shown
        back = shaded & (self.top == NONE)
        self.top[back] = self.shade[back]

    def sink_walls(self):
        self.lonely()
        self.pillars()
        super().sink_walls()

    def fill(self):
        """길가에는 나무, 고원 위에는 바위기둥."""
        self.plain = np.zeros(self.go.shape, bool)
        super().fill()
        self.crowd()
        rng, up = self.rng, []
        free = self.turf & (self.top == NONE)
        ys, xs = np.nonzero(free & self.inside)
        for i in rng.permutation(len(ys)):
            name = 'spire' if rng.random() < .68 else 'crag'
            x, y = int(xs[i]), int(ys[i])
            d = min((abs(x - a) + abs(y - b) for a, b in up), default=99)
            if len(up) < 1.1 * len(self.rooms) and (d > 13 or 3 < d < 6 and rng.random() < .3) and all(free[y + dy, x + dx] and self.top[y + dy, x + dx] == NONE for dx, dy in THINGS[name][0]) \
                    and self.fits(name, x, y, ((x - PAD) // SW, (y - PAD) // SH)):
                self.put(name, x, y, True)
                up.append((x, y))

    def crowd(self):
        """막혔는데 풀밭으로 비어 보이는 자리에, 이미 선 나무 가까이라도 하나 더 세운다. 많이 가리는 것부터."""
        rest, shaded = self.rest, self.clear_shade()
        while True:
            bare = R.drop_small(rest & ~self.shown, 6)
            best = None
            for y, x in np.argwhere(bare):
                room = ((x - PAD) // SW, (y - PAD) // SH)
                for name, least in (('tree', 5), ('tree_h', 4), ('crag', 4)):
                    fx, fy = THINGS[name][1][0]
                    ox, oy = int(x) - fx, int(y) - fy
                    got = sum(bool(bare[oy + dy, ox + dx]) for dx, dy in A.FULL[name])
                    if got < least or best and got <= best[0] or not all(rest[oy + dy, ox + dx] for dx, dy in THINGS[name][1]) or not self.free(name, ox, oy, room):
                        continue
                    if self.clash(name, ox, oy) if name[0] == 't' else any(abs(a - ox) < 5 and abs(b - oy) < 3 for n, a, b, _ in self.placed if n[0] == 'c') or any(self.top[oy + dy, ox + dx] != NONE for dx, dy in THINGS[name][0]):
                        continue
                    best = got, name, ox, oy
            if best is None:
                break
            self.put(*best[1:])
        self.bar()
        self.left = rest & ~self.shown
        back = shaded & (self.top == NONE)
        self.top[back] = self.shade[back]

    def bumps(self):
        """걸어가다 막히는데 그 자리에 막는 그림이 없는 칸. 세 칸 넘게 이어진 것만."""
        solid, go = self.t | self.wall | self.sign, self.go
        for n, x, y, _ in self.placed:
            for dx, dy in THINGS[n][0]:
                if dy >= -1:
                    solid[y + dy, x + dx] = True
        bare = ~go & ~solid & self.inside
        pair = np.zeros(go.shape, bool)
        pair[:, :-1] = go[:, :-1] & go[:, 1:]       # 두 칸 너비의 인물이 서는 왼쪽 칸
        hit = np.zeros(go.shape, bool)
        for d in (-1, 1):
            a, b = shift(~go, 0, -d), shift(~go, -1, -d)      # 한 줄 앞의 왼쪽, 오른쪽 칸이 막혔는가
            p, q = shift(bare, 0, -d), shift(bare, -1, -d)
            on = pair & (a | b) & (~a | p) & (~b | q)
            hit |= shift(on & a, 0, d) | shift(on & b, 1, d)
        hit |= shift(pair, -1, 0) & bare | shift(pair, 2, 0) & bare
        lab, n = nd.label(bare, BOX3)
        many = np.bincount(lab.ravel(), (hit & bare).ravel(), n + 1) >= 3
        many[0] = False
        return hit & many[lab]

    def bar(self):
        """막는 그림이 없는 자리의 가장자리에 나무와 바위를 세운다. 많이 막는 것부터 놓고, 바위 셋을 잇달아 붙이지 않는다."""
        rest = self.rest
        while True:
            hit, best = self.bumps(), None
            for y, x in np.argwhere(hit):
                room = ((x - PAD) // SW, (y - PAD) // SH)
                for name, more in (('tree', 1.), ('tree_h', .5), ('crag', .5), ('crag_h', 0.)):
                    for fx, fy in THINGS[name][1]:
                        for j in (0, 1):
                            ox, oy = int(x) - fx, int(y) - fy + j
                            if not all(rest[oy + dy, ox + dx] for dx, dy in THINGS[name][1]):
                                continue
                            got = sum(bool(hit[oy + dy, ox + dx]) for dx, dy in THINGS[name][0] if dy >= -1)
                            if got < 1 + (name[0] == 't') or best and got + more <= best[0] or not self.free(name, ox, oy, room):
                                continue
                            if self.clash(name, ox, oy) if name[0] == 't' else self.rowed(ox, oy):
                                continue
                            best = got + more, name, ox, oy
            if best is None:
                return
            self.put(*best[1:])

    def rowed(self, x, y):
        """(x, y)에 바위를 더 세우면 바위 셋이 잇달아 붙는가."""
        near = lambda p, q: abs(p[0] - q[0]) < 3 and abs(p[1] - q[1]) < 2 or abs(p[0] - q[0]) < 2 and abs(p[1] - q[1]) < 4
        rocks = [(a, b) for n, a, b, _ in self.placed if n[0] != 't']
        mine = [p for p in rocks if near(p, (x, y))]
        return len(mine) > 1 or any(near(p, q) and p != q for p in mine for q in rocks)

    def grass(self):
        """절벽 밑과 나무 둘레의 키 큰 풀 덩이, 잔돌."""
        rng, main = self.rng, self.main
        shaded = (self.top == self.shade) & (self.shade != NONE)
        free = self.go & self.inside & ~self.wall & (main == 1) & ((self.top == NONE) | shaded) & ~nd.binary_dilation(self.stone, BOX3) & ~self.sign & (self.folk == 0) & ~self.gates()
        wood = np.zeros(free.shape, bool)
        for n, x, y, up in self.placed:
            if n[0] == 't' and not up:
                wood[y - 2:y + 2, x - 1:x + 5] = True
        side = nd.binary_dilation(self.wall, np.ones((5, 5), bool)) | wood
        yy, xx = np.mgrid[:self.h, :self.w]
        got = []
        ys, xs = np.nonzero(free & side)
        for i in rng.permutation(len(ys)):
            y, x = int(ys[i]), int(xs[i])
            if len(got) > TUFTS * len(self.rooms) or any(abs(x - a) + 2 * abs(y - b) < 13 for a, b in got):
                continue
            q = np.zeros(free.shape, bool)
            for _ in range(int(rng.integers(1, 4))):
                q |= ((xx - x - rng.uniform(-2.2, 2.2)) / rng.uniform(1.3, 2.4)) ** 2 + ((yy - y - rng.uniform(-1.6, 1.6)) / rng.uniform(1, 1.9)) ** 2 <= 1
            q = nd.binary_opening(q & free, np.ones((2, 2), bool))
            lab, n = nd.label(q)
            if n != 1 or q.sum() < 4 or q.sum() > 7 and q[np.ix_(q.any(1), q.any(0))].all() or len({((int(b) - PAD) // SW, (int(a) - PAD) // SH) for a, b in np.argwhere(q)}) > 1:
                continue
            up, down, left, right = (shift(q, *d) for d in ((0, -1), (0, 1), (-1, 0), (1, 0)))
            for j, i_ in zip(*np.nonzero(q)):
                main[j, i_] = C | L.TUFT[0 if not up[j, i_] else 2 if not down[j, i_] else 1][0 if not left[j, i_] else 2 if not right[j, i_] else 1]
                self.top[j, i_] = NONE
            free &= ~q
            got.append((x, y))
        for y, x in np.argwhere(free & (main == 1) & (self.top == NONE)):
            if rng.random() < 0.025:
                main[y, x] = L.PEBBLES[rng.integers(3)]


BITES = 1               # 방마다 고원이 물러나는 자리의 수
LEAST = 8               # 길가의 낮은 고원은 이 칸 수부터
TUFTS = 1.8             # 방마다 키 큰 풀 덩이의 수
A.Painter = Painter


class Tiles:
    """타일셋 TILES 의 빈 번호에 반 칸 옮긴 물건과 겹친 물건을 넣어 SHEET 로 내준다. 나머지는 N 과 같다."""
    def __init__(self, N, stacks=()):
        self.N = N
        t = self.sheet = N.tiles(TILES).copy()
        t[FREED] = 0
        used = (*A.HALF.values(), *dict(stacks).values())
        assert len(set(used)) == len(used) and not any(t[k][..., 3].any() for k in used)
        for (a, b), k in A.HALF.items():
            t[k] = np.concatenate([t[i][:, c] if i else np.zeros((16, 8, 4), t.dtype) for i, c in ((a, np.s_[8:]), (b, np.s_[:8]))], 1)
        for (a, b), k in dict(stacks).items():      # 뒤 물건 b 위에 앞 물건 a
            on = t[a][..., 3:] / 255.
            t[k] = np.concatenate([t[a][..., :3] * on + t[b][..., :3] * (1 - on), np.maximum(t[a][..., 3:], t[b][..., 3:])], -1).astype(t.dtype)

    def tiles(self, s):
        return self.sheet if s == SHEET else self.N.tiles(s)

    def map(self, s):
        return self.N.map(TILES if s == SHEET else s)

    def __getattr__(self, name):
        return getattr(self.N, name)


A.Tiles = Tiles


def make(M, O, N, out, wd, seed=SEED):
    lines, p = A.make(M, O, N, out, wd, seed)
    table, used = N.comp(COMP), set()
    for k in np.unique([p.floor, p.main, p.top]).tolist():
        if k < 0xfffd:
            used |= {int(i) for i in table[k & 0x7fff][:14]} if k & 0x8000 else {k}
    lost = used & set(FREED) - set(A.HALF.values()) - set(p.stacks.values())
    assert not lost, ('비운 번호를 쓰는 칸', lost)
    return lines, p


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd)
    return lines, [(SCENE, M.tag(wd[0]), '282·283', '-', '-', '-', '티아다리–바로아 왕도도로(baroa_road.py): t%d(%d) c%d 방마다 따로' % (SHEET, TILES, COMP))]
