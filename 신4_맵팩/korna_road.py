"""왕도도로 기아–코르나–티아다리(J#113)를 신4 길 셋의 그림으로 짠다.

  - 아놀가도(배치 280·281, 타일셋 268·합성표 155): 기아 쪽 출구에서 티아다리 쪽 갈림길까지
  - 코르나산길(배치 301·302, 타일셋 489·합성표 156): 갈림길 북쪽부터
  - 설원길(배치 492, 타일셋 490·합성표 491): 코르나와 바딘산길 앞의 열한 방
한 장면은 타일셋을 하나만 쓰므로 세 타일셋을 번호를 옮겨 한 시트(SHEET)에 담는다. 구역마다 따로 짜고(같은 땅 모양 규칙을 쓰는 앞 길의
파일을 따로 읽어 값만 바꾼다), 두 구역이 만나는 방(JOINTS)에서는 코르나 쪽 고원이 낮은 쪽 고원 위로 한 층 올라타게 겹친다.
땅은 산길의 풀이 흙 위로, 눈이 자갈 위로 흩어지며 바뀐다.
걷는 판정은 구4 그대로다.
"""
import importlib.util
import os

import numpy as np
from scipy import ndimage as nd

import king_road as K
import road_scenes as R
import ship_scenes
from road_scenes import FLAT, KEEP_OLD, NONE, ring, shift

SCENE, SHEET = 'J#113', 909
H, W, SH, SW, PAD = K.H, K.W, K.SH, K.SW, K.PAD
C = 0x8000
SPAN = 0x1000                       # 구역마다 시트에서 차지하는 번호. 그 뒤는 구워 만든 타일
BOX3, BOX5 = np.ones((3, 3), bool), np.ones((5, 5), bool)
PLAIN, HILL, SNOW = 0, 1, 2
SETS = ((268, 155), (489, 156), (490, 491))
SEEDS = (11, 46, 17)


def own(name, tag):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('korna_%s_%s' % (tag, name), os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P, I, J = own('sipga_road', 'plain'), own('ikon_road', 'hill'), own('ikon_road', 'snow')
RULES = (P.A, I.A, J.A)
JR = own('jijiki_road', 'hill')

# 구역이 나뉘는 방: 방 → (낮은 쪽, 높은 쪽)
JOINTS = {(1, 12): (PLAIN, HILL), (0, 12): (PLAIN, HILL), (7, 4): (HILL, SNOW), (6, 4): (HILL, SNOW)}
SNOWY = {(9, 0), (9, 1), (7, 2), (8, 2), (9, 2), (10, 2), (7, 3), (10, 3), (10, 4), (11, 4)}
LOWLAND = {(1, 13), (2, 13), (2, 14), (3, 14), (4, 14), (2, 15)}

# 게임이 세우는 이정표의 왼쪽 열, 밑동 줄
SIGNS = {(2, 14): (14, 10), (1, 12): (15, 8), (2, 7): (20, 10), (9, 2): (22, 9)}
# 모드가 세우는 인물의 자리(방 안의 칸): 물건을 두지 않는다
EVENTS = {(3, 14): (8, 2, 15, 10)}


# ---- 물건 ----
def lifted(cells, dx=1, dy=1):
    """밑동 왼쪽 아래 칸 기준의 물건을 '가장 넓은 뿌리 줄, 줄기는 1·2 열' 기준으로."""
    return {(x + dx, y + dy): k for (x, y), k in cells.items()}


GREEN, DEAD = lifted(JR.GREEN), lifted(JR.DEAD)
BOULDER = {(0, -1): 0x1da, (1, -1): 0x1db, (0, 0): 0x1ea, (1, 0): 0x1eb}
TRUNK = {(1 + i, j): 0xa6 + 16 * j + i for j in range(-4, 2) for i in (0, 1)}
SHADOW = {(0, 0): 0xa8, (0, 1): 0xb8}            # 밑동 왼쪽의 그늘: 바위땅에 드리운 그림이라 그늘만 떼어 쓴다
SNOWROCK = {(i, j - 2): 0x3a + 16 * j + i for j in range(3) for i in range(2)}      # 성녀의 길(타일셋 58)의 흰 바위
ROCK_FROM, ROCK_TO = 58, 0x400


def crowned(top, x0, y0, trunk_from):
    """배치 492 의 (x0, y0) 에 밑동이 선 나무: 위 층의 잎과 줄기."""
    return {(x - x0 + 1, y - y0 + 1): (int(top[y, x]) if top[y, x] != NONE else 0, 0) for y, x in np.argwhere(top != NONE)}


class Sheet:
    """구역 하나의 타일: 원본 1024 개 뒤에 반 칸 옮긴 것과 겹친 것을 더한다."""
    def __init__(self, N, zone):
        self.t = np.zeros((SPAN, 16, 16, 4), np.uint8)
        src = N.tiles(SETS[zone][0])
        self.t[:len(src)] = src
        self.next = 0x420

    def add(self, tile):
        self.t[self.next] = tile
        self.next += 1
        assert self.next < SPAN
        return self.next - 1

    def halves(self, cells):
        """왼쪽으로 반 칸 옮긴 물건."""
        out = {}
        for (x, y), (a, b) in RULES[0].half(cells).items():
            pic = np.zeros((16, 16, 4), np.uint8)
            if a:
                pic[:, :8] = self.t[a][:, 8:]
            if b:
                pic[:, 8:] = self.t[b][:, :8]
            if pic[..., 3].any():
                out[x, y] = self.add(pic)
        return out


def over(low, high):
    """타일 low 위에 high 를 얹은 한 장."""
    a = high[..., 3:].astype(float) / 255
    b = low[..., 3:].astype(float) / 255 * (1 - a)
    s = a + b
    return np.round(np.concatenate([(high[..., :3] * a + low[..., :3] * b) / np.maximum(s, 1e-6), s * 255], -1)).astype(np.uint8)


TREE_FEET = ((1, 0), (2, 0))
FULL_TREE, FULL_ROCK = ((0, 0), (1, 0), (2, 0), (3, 0), (1, -1), (2, -1)), ((0, 0), (1, 0), (0, -1), (1, -1))
HALF_TREE, HALF_ROCK = ((0, 0), (1, 0), (2, 0), (1, -1)), ((0, 0), (0, -1))


def stock(rules, sheet, trees, rock):
    """구역의 물건 표. trees = 이름 → 그림. 첫 나무가 자리를 재는 기준이다."""
    things, full = {}, {}
    for tag, cells in trees.items():
        soft = tuple(p for p in cells if p[1] >= 0 and p not in TREE_FEET)
        things['tree' + tag], full['tree' + tag] = (cells, TREE_FEET, soft), FULL_TREE
        h = sheet.halves(cells)
        things['tree' + tag + '_h'] = h, ((1, 0),), tuple(p for p in h if p[1] >= 0 and p != (1, 0))
        full['tree' + tag + '_h'] = HALF_TREE
    things['crag'], full['crag'] = (rock, ((0, 0), (1, 0)), ()), FULL_ROCK
    h = sheet.halves(rock)
    things['crag_h'], full['crag_h'] = (h, ((0, 0),), tuple(p for p in h if p[1] == 0 and p != (0, 0))), HALF_ROCK
    rules.A.THINGS.clear()
    rules.A.THINGS.update(things)
    rules.A.FULL.clear()
    rules.A.FULL.update(full)
    rules.THINGS = rules.S.THINGS = rules.A.THINGS
    rules.CROWNS = {n: {p for p in c if p[1] < 0} for n, (c, _, _) in things.items() if n[0] == 't'}
    rules.LEAVES = ()
    rules.leaves = {n: [p for p, k in c.items() if p[1] < -1 and (sheet.t[k][..., 3] > 0).mean() > .85] for n, (c, _, _) in things.items() if n[0] == 't'}


# ---- 화면 가운데의 막힌 자리: 구역이 나뉘는 방과 인물이 서는 방은 번호를 따로 둔다 ----
JOINT = {(1, 12): 100, (7, 4): 200, (0, 12): 400, (6, 4): 500}
P.A.MIDDLE[15], P.A.KNOLL[15] = I.A.MIDDLE[15], I.A.KNOLL[15]
P.A.KNOLL[100 + PLAIN] = P.A.KNOLL.get(14, {})
P.A.MIDDLE[300] = [P.A.MIDDLE[2][0], [[('crag', 10, 7)]], P.A.MIDDLE[2][2]]
P.A.KNOLL[300] = P.A.KNOLL.get(2, {})


def wooded(spots):
    """두 원본의 땅에는 바위가 거의 없으니 나무가 설 수 있는 자리에는 나무만 세운다."""
    out = []
    for spot in spots:
        got = []
        for g in spot:
            t = [p for p in g if p[0][0] == 't']
            if t and t not in got:
                got.append(t)
        out.append(got or spot)
    return out


P.A.MIDDLE[100 + PLAIN] = wooded(P.A.MIDDLE[14])[:3] + [[[('tree', 14, 11)]]]
for m in (I, J):
    m.A.MIDDLE = {q: wooded(spots) for q, spots in m.A.MIDDLE.items()}
I.A.MIDDLE[100 + HILL] = []
I.A.MIDDLE[200 + HILL] = [I.A.MIDDLE[8][i] for i in (0, 2, 3, 4)]
I.A.KNOLL[200 + HILL] = {1: (9, 6)}
J.A.MIDDLE[200 + SNOW] = [[[('crag', 18, 4)]]]
P.A.MIDDLE[400 + PLAIN], P.A.KNOLL[400 + PLAIN] = P.A.MIDDLE[0], P.A.KNOLL.get(0, {})
I.A.MIDDLE[500 + HILL], I.A.KNOLL[500 + HILL] = I.A.MIDDLE[3], I.A.KNOLL.get(3, {})
J.A.MIDDLE[9] = J.A.MIDDLE[9][:2] + [[J.A.MIDDLE[9][2][0], J.A.MIDDLE[9][2][2]]]       # 아래의 막힌 자리까지 나무가 채운다
J.A.MIDDLE[4] = J.A.MIDDLE[4] + [[[('crag', 8, 11)]]]       # 나무 밑동 옆의 막힌 자리
I.A.MIDDLE[400 + HILL] = J.A.MIDDLE[500 + SNOW] = []
I.B.WANT, J.B.WANT = 2.2, 2.4         # 고원이 막힌 칸을 덮으려는 정도


def screen_of(room, q, zone):
    if room == (3, 14):
        return 300
    return JOINT[room] + zone if room in JOINT else q


# ---- 구역의 경계 ----
def border(p, room, rng):
    """구역이 나뉘는 방에서 높은 쪽이 차지하는 칸(펴 놓은 지도 전체)."""
    x, y = p.at(room)
    out = np.zeros(p.go.shape, bool)
    yy, xx = np.mgrid[:p.h, :p.w]
    if room == (1, 12):         # 북쪽이 산길: 왼쪽 고원은 옆방 위에서부터, 오른쪽은 튀어나온 벽 밑에서 바뀐다
        line = np.interp(np.arange(p.w), (x - 13, x - 8, x - 3, x, x + 4, x + 7, x + 10, x + 13, x + 17, x + 20, x + 25, x + 32, x + 40), (-9, 0, 4, 4, 6, 4, 3, 5, 3, 6, 9, 10, 10))
        line = np.round(line + 1.3 * nd.gaussian_filter1d(rng.standard_normal(p.w), 1.2)).astype(int) + y
        out = (yy < line[None]) & (yy > y - 40) & (xx > x - 40) & (xx < x + 200)
    else:                       # 동쪽이 눈길: 위 고원은 옆방에서부터, 아래 고원은 가운데부터
        line = np.interp(np.arange(p.h), (y - 40, y - 1, y + 1, y + 3, y + 5, y + 7, y + 9, y + 10, y + 12, y + 14, y + 20, y + 40), (4, 1, -2, -3, 3, 8, 6, 9, 5, 2, -3, -8))
        line = np.round(line + 1.2 * nd.gaussian_filter1d(rng.standard_normal(p.h), 1.2)).astype(int) + x
        out = xx >= line[:, None]
    return out


class Zoned:
    """세 구역이 함께 쓰는 단계."""
    ban = None          # 다른 구역이 차지해 이 구역은 땅으로 보는 칸
    keep = None         # 다른 구역의 벽과 물건: 겹쳐 세우지 않는다
    given = None        # 다른 구역의 땅: 밑동을 두지 않는다
    edge = None

    def on_sign(self, name, x, y):
        cells, foot, _ = self.rules.A.THINGS[name]
        if self.given is not None and any(self.given[y + dy, x + dx] for dx, dy in foot):
            return True
        if self.edge is not None and any(self.ban[y + dy, x + dx] for dx, dy in cells):     # 낮은 구역으로 걸치면 그림이 잘린다
            return True
        return any(self.sign[y + dy, x + dx] or self.keep is not None and self.keep[y + dy, x + dx] or self.event[y + dy, x + dx] for dx, dy in cells)

    def events(self):
        self.event = np.zeros(self.go.shape, bool)
        for r, (x0, y0, x1, y1) in EVENTS.items():
            if r in self.rooms:
                x, y = self.at(r)
                self.event[y + y0:y + y1, x + x0:x + x1] = True
                for a, b in (((10, 7), (12, 8)),):        # 그 자리의 낮은 바위는 둔다
                    self.event[y + a[1] - 2:y + b[1], x + a[0]:x + b[0]] = False


class Plain(Zoned, P.Painter):
    rules = P

    def things(self):
        self.events()
        super().things()
        self.shown |= self.given


class High(Zoned):
    """ikon_road.py 의 규칙을 쓰는 두 구역."""
    def things(self):
        self.events()
        super().things()
        if self.given is not None:
            self.shown |= self.given

    def variant(self, name, x, y, on_turf):
        """같은 나무가 잇따르지 않게 나무 그림을 돌려 고른다."""
        if name[0] != 't':
            return name
        tail = '_h' if name.endswith('_h') else ''
        near = sorted((abs(a - x) + abs(b - y), n) for n, a, b, _ in self.placed if n[0] == 't')[:2]
        used = [n.replace('_h', '') for d, n in near if d < 40]
        room = ((x + 1 - PAD) // SW, (y - PAD) // SH)
        kinds = [n for n in self.KINDS if not on_turf or n in self.UPPER]
        order = sorted(self.rng.permutation(len(kinds)), key=lambda i: used.count(kinds[i]))
        for i in order:
            n = kinds[i] + tail
            if (self.fits(n, x, y, room) if n == name else self.free(n, x, y, room)) and not self.clash(n, x, y) and (not on_turf or all(self.plain[y + b, x + a] for a, b in self.rules.THINGS[n][0])):
                return n
        return name

    def put(self, name, x, y, on_turf=False):
        name = self.variant(name, x, y, on_turf)
        super().put(name, x, y, on_turf)
        for dx, dy in self.rules.leaves.get(name, ()):
            self.shown[y + dy, x + dx] = True

    def reach(self):
        """인물은 비스듬히도 걸으니 모서리만 닿은 칸도 갈 수 있는 칸으로 남긴다."""
        stand = self.go & shift(self.go, 1, 0)
        lab, _ = nd.label(stand, BOX3)
        size = np.bincount(lab.ravel())
        size[0] = 0
        main = lab == size.argmax()
        return main | shift(main, -1, 0)

    def shape(self):
        super().shape()
        self.strip = np.zeros(self.go.shape, bool)
        if self.edge is not None:       # 낮은 구역과 닿는 가장자리
            wide = nd.binary_dilation(self.edge, BOX5)
            self.strip = wide & ~self.edge | shift(self.edge, 0, -3) & ~self.edge | shift(self.edge, -3, 0) & ~self.edge

    def paths(self):
        super().paths()
        self.path &= ~nd.binary_dilation(self.strip | self.ban, BOX3)
        self.stone &= ~nd.binary_dilation(self.strip | self.ban, BOX3)


class Hill(High, I.Painter):
    """코르나산길: 잿빛 자갈땅, 절벽 밑의 짙은 풀, 끊어졌다 이어지는 돌길, 누런 고원."""
    rules, KINDS, UPPER = I, ('tree', 'treed', 'treed'), ('tree', 'treed')
    TURF, GRAVEL, PAVED, SAND, TURF_RING, PAVED_RING = 0xc4, 0xc0, 0x84, 0x100, 0xd8, 0x08

    def grounds(self):
        rng, h, w, ph, wall = self.rng, self.h, self.w, self.phase, self.wall
        stone = self.stone & ~nd.binary_dilation(wall, BOX3)
        whole = stone & (self.narrow() | self.gates() | nd.binary_dilation(self.path, BOX3) & (R.noise(rng, h, w, 1.7) < 1.5))
        dirt = R.opened(whole | stone & (R.noise(rng, h, w, 1.7) < 0.7), 2, 2)
        can = ~nd.binary_dilation(wall | self.strip, BOX3)
        dirt = R.drop_small(I.wavy(dirt, can & nd.binary_dilation(dirt, BOX3), dirt & ~self.path, rng), 6)
        far = nd.distance_transform_cdt(~wall, 'chessboard')
        must = nd.binary_dilation(dirt, BOX3) & ~wall
        may = ~wall & (far >= 2) & ~self.strip
        gravel = R.opened(may & (far + R.noise(rng, h, w, 1.5) * 1.5 >= 2.6) | must, 2, 2)
        gravel = (JR.rough(JR.bitten(gravel, rng), rng) | must) & ~wall & ~self.strip
        gravel = R.opened(gravel | wall, 2, 2) & ~wall & ~self.strip | must
        green = I.wavy(~gravel | wall, may & ~must, ~gravel & (far >= 2) & ~self.strip, rng)
        gravel = ~green & ~wall
        self.grass, self.dirt, self.sand = gravel, dirt, np.zeros(wall.shape, bool)
        self.floor = np.where(dirt, self.PAVED, np.where(gravel, self.GRAVEL, self.TURF)) + ph
        main = np.where(dirt, ring(dirt, self.PAVED_RING, 1), np.where(gravel, ring(gravel, self.TURF_RING, 1), 1))
        dark = self.rules.A.shadows(self.high)
        self.shade = np.where((dark > 0) & ~wall, dark, NONE)
        self.top = np.where(self.top != NONE, self.top, self.shade)
        self.main = np.where(wall, self.main, main)

    def cliffs(self):
        A, rng, h, w, rim, t2 = self.rules.A, self.rng, self.h, self.w, self.rim, self.t2
        none = np.zeros(self.t.shape, bool)
        face = K.faces(self.high, none)
        self.seams(rim, face, 0.12)
        low = A.low_faces(self.k)
        face = np.where(self.k | (face > 0), face, np.where((low >= 0x50) & (low < 0x60), low - 0x10, low))
        self.face = face = np.where(face == 0x66, 0x60, face)
        r2, f2 = R.rims(t2), K.faces(t2, none)
        self.seams(r2, f2, 0.1)
        f2 = np.where(f2 == 0x66, 0x60, f2)
        second = np.where(r2 > 0, r2, f2)
        has2 = (second > 0) & (second != 0x21)
        main = np.where(rim > 0, C | (rim - 0x0c), self.main)
        main = np.where(face > 0, C | (face - 0x0c), main)
        inner = rim == 0x21
        floor = np.where((rim >= 0x13) & ~np.isin(rim, (0x10, 0x11, 0x12)), self.SAND + self.phase, self.floor)
        # 위층 절벽의 밑동에는 풀이 붙어 있으니 그 둘레는 풀밭
        deep = nd.binary_erosion(self.t, BOX5, border_value=1) & ~self.over
        foot = nd.binary_dilation(f2 >= 0x60, np.ones((3, 5), bool))
        bed = deep & ~t2
        turf = R.opened(bed & (foot | (R.noise(rng, h, w, 1.7) > 2.0)), 2, 2)
        turf = JR.rough(turf | bed & foot, rng) & bed & inner
        turf = R.drop_small(I.wavy(turf, bed & inner, turf & ~foot, rng), 6)
        self.main = np.where(inner & ~turf & ~self.over, ring(~turf, self.TURF_RING, C | 0x15), main)
        self.floor = np.where(turf, self.TURF + self.phase, floor)
        self.turf = turf
        # 풀밭이 닿지 않는 밑동은 풀을 걷은 타일로, 그늘은 비스듬한 첫 칸부터 온전히 질 때만
        sand = has2 & (f2 >= 0x60) & (r2 == 0) & ~shift(turf, 0, 1)
        second = np.where(sand, np.vectorize(lambda k: self.feet.get(int(k), k), otypes=[int])(second), second)
        dark = A.shadows(t2)
        free = (dark > 0) & inner & (self.top == NONE) & ~self.over & ~has2
        for y, x in np.argwhere(free & (dark != 0x38)):       # 위에서 아래로
            if not free[y - 1, x]:
                free[y, x] = False
        dark = np.where(free, dark, 0)
        self.top = np.where(has2, second, np.where((dark > 0) & inner & (self.top == NONE) & ~self.over, dark, self.top))
        self.cover(rim)
        self.plain = inner & ~has2 & ~self.over & (self.top == NONE) & ~turf

    def cover(self, rim):
        """갈 수 있는 칸을 덮은 고원은 그 뒤로 들어간 인물을 가린다."""
        first = np.zeros(self.t.shape, int)
        for n in range(1, self.rules.A.COVER + 1):
            first = np.where((first == 0) & self.over & shift(~self.go, 0, n), n, first)
        assert (first[self.over & self.inside] > 0).all()
        self.top = np.where(self.over, np.where(rim == 0x21, self.SAND + self.phase, rim), self.top)
        self.depth = np.where(self.over, self.ground + 1 + first, self.depth)

    def grass(self):
        """덤불은 절벽 밑과 길가의 지나다니는 칸에, 잔돌은 드문드문."""
        rng, main, top = self.rng, self.main, self.top
        open_ = self.go & self.inside & ~self.wall & ((top == NONE) | (self.shade == top)) & ~nd.binary_dilation(self.dirt, BOX3) & ~self.sign & ~self.event & ~self.gates() & ~self.ban
        near = nd.binary_dilation(self.wall, BOX5)
        cells = [(int(x), int(y)) for y, x in np.argwhere(open_)]
        rng.shuffle(cells)
        bush = []
        for x, y in cells:
            b = I.Q.BUSHES[rng.integers(len(I.Q.BUSHES))]
            on = [(x + dx, y + dy) for dx, dy in b]
            if (near[y, x] or rng.random() < .1) and all(open_[j, i] for i, j in on) and len({((i - PAD) // SW, (j - PAD) // SH) for i, j in on}) == 1 \
                    and len(bush) < 1.6 * len(self.rooms) and all(abs(x - i) + 2 * abs(y - j) > 17 for i, j in bush):
                for (dx, dy), k in b.items():
                    top[y + dy, x + dx] = k
                    self.depth[y + dy, x + dx] = self.ground + 2 - dy
                    open_[y + dy, x + dx] = False
                bush.append((x, y))
        for x, y in cells:
            if open_[y, x] and main[y, x] == 1 and rng.random() < 0.02:
                main[y, x] = I.Q.PEBBLES[rng.integers(3)]


# ---- 설원길 ----
_ups, _filled = J.A.ups, J.A.filled


def short_ups(t, n):
    """앞면이 두 줄인 절벽을 세 줄 규칙으로 재게, 앞면의 칸을 한 줄씩 늘려 센 거리. 낮은 고원을 재는 두 줄은 그대로."""
    u = _ups(t, n)
    return u if n == 2 else np.where((u > 0) & (u < 9), np.where(u + 1 > n + 1, 9, u + 1), u).astype(np.int8)


def short_filled(no, shut, rows=2):
    J.A.ups = _ups
    try:
        return _filled(no, shut, 2)
    finally:
        J.A.ups = short_ups


J.A.ups, J.A.filled = short_ups, short_filled
RIM = {0x10: 0xa0, 0x11: 0xa1, 0x12: 0xa2, 0x20: 0xb0, 0x21: 2, 0x22: 0xb2, 0x30: 0xc0, 0x31: 0xc1, 0x32: 0xc2, 0x24: 0x12, 0x23: 0x13, 0x14: 0x22, 0x13: 0x23}
ROCKY, WHITE, OLIVE = 2, 0xe3, 0x140
# 앞면의 (첫째 줄, 둘째 줄): 열 = 왼끝, 가운데, 오른끝, 오른쪽이 한 단 낮아지는 자리
FRONT = {ROCKY: ((0xa3, 0xa4, 0xa5, 0xc3), (0xb3, 0xb4, 0xb5, 0xd4)), WHITE: ((0xd0, 0xd1, 0xd2, 0xc3), (0xe0, 0xe1, 0xe2, 0xd3)),
         OLIVE: ((0xa3, 0xa4, 0xa5, 0xc3), (0x93, 0x94, 0x95, 0xc4))}
# 절벽 왼쪽 땅의 그늘: 옆면, 옆면의 맨 위, 밑동
SHADE = {ROCKY: (4, 5, 3), WHITE: (0xe5, 0xe7, 0xe6), OLIVE: (0x102, 0x104, 0x103)}
EDGE = {WHITE: 0x60, OLIVE: 0x63}


class Snow(High, J.Painter):
    """설원길: 잿빛 바위땅과 고원을 눈이 덮는다. 바닥·고원·한 층 위까지 한 장으로 구워 칸 층에 둔다."""
    rules, KINDS, UPPER = J, ('tree', 'treew', 'treex'), ('tree', 'treex')

    def patch(self, room, share, rng):
        """바닥 무늬 하나: 넓게 이어지는 덩이의 가장자리를 칸마다 꺾는다."""
        a = R.opened(room & (R.noise(rng, self.h, self.w, 2.6) + 0.5 * R.noise(rng, self.h, self.w, 1.2) < share), 2, 2)
        a = JR.rough(JR.bitten(a, rng), rng) & room
        return R.drop_small(J.wavy(R.opened(a, 2, 2), room, a, rng), 8)

    def grounds(self):
        rng = self.rng
        all_ = np.ones(self.go.shape, bool)
        out = ~self.ban
        self.white = self.patch(out, 0.85, rng) | self.strip
        self.white = R.opened(self.white, 2, 2) & out
        self.olive = self.patch(out & ~nd.binary_dilation(self.white, BOX5), 0.4, rng) & all_
        self.dirt, self.sand, self.grass = self.white, np.zeros(self.go.shape, bool), self.white
        self.shade = np.full(self.go.shape, NONE)

    def pick(self, y, x, kinds):
        """땅에 따라 그림이 다른 칸. kinds = 땅 → 타일. 눈·풀의 테두리 칸은 두 그림을 테두리 모양대로 나눠 쓴다."""
        pic = self.sheet.t[kinds[ROCKY]]
        for what, ring_ in ((OLIVE, self.rolive), (WHITE, self.rwhite)):
            k = int(ring_[y, x])
            if k:
                on = self.sheet.t[k]
                on = (on[..., :3].astype(int).sum(-1) > 480) if what == WHITE else (on[..., 0].astype(int) - on[..., 2] > 52)
                on = np.ones((16, 16), bool) if k == what else on
                pic = np.where(on[..., None], self.sheet.t[kinds[what]], pic)
        return pic

    def cliffs(self):
        t, t2, rng = self.t, self.t2, self.rng
        u, u2 = _ups(t, 4), _ups(t2, 4)
        rim, rim2 = R.rims(t), R.rims(t2)
        inner = rim == 0x21
        wall2 = (u2 <= 2)
        ring_of = lambda a, first, mid: np.where(a, ring(a, first, mid), 0)
        self.rwhite, self.rolive = ring_of(self.white, 0x60, WHITE), ring_of(self.olive, 0x63, OLIVE)
        # 고원 위의 눈: 테두리에서 한 칸 뗀다
        room = inner & nd.binary_erosion(inner, BOX3, border_value=1) & (rim2 == 0) | (rim2 == 0x21) & nd.binary_erosion(rim2 == 0x21, BOX3, border_value=1)
        bed = self.patch(room, 0.35, rng) & room
        bed = R.drop_small(R.opened(bed, 2, 2), 8)
        lying = ring_of(bed, 0x60, WHITE)
        none = np.zeros(t.shape, int)

        def side(u):
            left, right = shift(u, -1, 0), shift(u, 1, 0)
            return np.where(right > u, 2, np.where(left > u, 0, np.where(right < u, 3, 1)))

        def dark(u, rim):
            r = shift(u, 1, 0)
            first = np.isin(shift(rim, 1, 0), (0x20, 0x13)) & np.isin(shift(rim, 1, -1), (0x10,))
            corner = shift(rim, 1, 0) == 0x10
            return np.where((u > 2) & (r <= 2) & ~corner, np.where(r == 2, 3, np.where(first, 2, 1)), 0)
        s, s2, dk, dk2 = side(u), side(u2), dark(u, rim), dark(u2, rim2)
        main = np.full(t.shape, 0)
        seen = nd.binary_dilation(self.inside, BOX5)
        for y, x in np.argwhere(seen):
            y, x = int(y), int(x)
            flat = self.pick(y, x, {k: k for k in (ROCKY, WHITE, OLIVE)})
            d = int(u[y, x])
            if d in (1, 2):
                pic = self.pick(y, x, {k: FRONT[k][d - 1][int(s[y, x])] for k in FRONT})
                pic = over(flat, pic)
            elif d == 0 and not self.over[y, x]:
                pic = over(self.under(y, x, flat, rim), self.sheet.t[RIM[int(rim[y, x])]]) if not inner[y, x] else self.sheet.t[ROCKY]
                self.rwhite, keep = lying, self.rwhite
                self.rolive, keep2 = none, self.rolive
                if inner[y, x]:
                    base = self.pick(y, x, {k: k for k in (ROCKY, WHITE, OLIVE)})
                    e = int(u2[y, x])
                    if e in (1, 2):
                        base = self.pick(y, x, {k: FRONT[k][e - 1][int(s2[y, x])] for k in FRONT})
                    elif e == 0 and rim2[y, x] != 0x21:
                        base = over(base, self.sheet.t[RIM[int(rim2[y, x])]])
                    elif dk2[y, x]:
                        base = self.pick(y, x, {k: SHADE[k][int(dk2[y, x]) - 1] for k in SHADE})
                    pic = base
                self.rwhite, self.rolive = keep, keep2
            elif dk[y, x]:
                pic = self.pick(y, x, {k: SHADE[k][int(dk[y, x]) - 1] for k in SHADE})
            else:
                pic = flat
            main[y, x] = self.baked(pic)
        self.main, self.floor = main, np.full(t.shape, ROCKY)
        self.face = np.where((u == 1) | (u == 2), 0x40 + 16 * u, 0)
        first = np.zeros(t.shape, int)
        for n in range(1, self.rules.A.COVER + 1):
            first = np.where((first == 0) & self.over & shift(~self.go, 0, n), n, first)
        assert (first[self.over & self.inside] > 0).all()
        top = np.vectorize(lambda r: RIM.get(int(r), ROCKY))(rim)
        self.top = np.where(self.over, top, self.top)
        self.depth = np.where(self.over, self.ground + 1 + first, self.depth)
        self.plain = inner & ~wall2 & ~self.over & (self.top == NONE) & (dk2 == 0)

    def under(self, y, x, flat, rim):
        """비스듬한 뒤쪽 테두리 바깥으로 보이는 땅: 산길과 겹치는 데서는 산길의 고원."""
        if self.below is not None and int(rim[y, x]) in (0x10, 0x11, 0x12):
            out = [(x - 1, y)] * (rim[y, x] == 0x10) + [(x, y - 1)] + [(x + 1, y)] * (rim[y, x] == 0x12)
            if any(self.ban[b, a] and self.below[1][b, a] for a, b in out):
                return self.below[0](y, x)
        return flat

    def baked(self, pic):
        key = pic.tobytes()
        if key not in self.done:
            self.done[key] = self.sheet.add(pic)
        return self.done[key]

    def grass(self):
        """눈이 없는 자리의 잔 덤불."""
        rng, top = self.rng, self.top
        open_ = self.go & self.inside & ~self.wall & (top == NONE) & ~nd.binary_dilation(self.white, BOX3) & ~self.sign & ~self.gates()
        got = []
        for i in rng.permutation(len(np.argwhere(open_))):
            y, x = (int(v) for v in np.argwhere(open_)[i])
            on = [(x + a, y + b) for b in (0, 1) for a in range(3)]
            if len(got) < 0.5 * len(self.rooms) and all(open_[j, k] for k, j in on) and (x - PAD) // SW == (x + 2 - PAD) // SW and (y - PAD) // SH == (y + 1 - PAD) // SH \
                    and all(abs(x - a) + 2 * abs(y - b) > 20 for a, b in got):
                for n, (k, j) in enumerate(on):
                    top[j, k] = 0x105 + n % 3 + 16 * (n // 3)
                    self.depth[j, k] = self.ground + 2 - n // 3
                got.append((x, y))

    def sink_walls(self):
        pass


PAINTERS = (Plain, Hill, Snow)


class World:
    """세 구역을 겹쳐 놓은 결과."""
    def at(self, room):
        return PAD + room[0] * SW, PAD + room[1] * SH


def flatten(sheet, comp, *cells):
    """칸의 여러 층(번호)을 한 장으로."""
    pic = np.zeros((16, 16, 4), np.uint8)
    for k in cells:
        k = int(k)
        if k in (NONE, KEEP_OLD):
            continue
        for i in ([int(v) for v in comp[k - C][:14] if v] if k >= C else [k]):
            pic = over(pic, sheet.t[i])
    return pic


def bare_foot(pic, even=False):
    """절벽 밑동 타일에 함께 그려진 풀을 걷는다: 열마다 아래에서부터 풀빛이 절반 넘게 이어지는 데까지. even 이면 옆 열과 높이를 고른다."""
    out = pic.copy()
    green = pic[..., 1].astype(int) > pic[..., 0].astype(int) + 4
    cut = np.array([next((y for y in range(16) if green[y, x] and green[y:, x].mean() >= .5), 16) for x in range(16)])
    if even:
        cut = np.round(np.polyval(np.polyfit(np.arange(16), nd.median_filter(cut.astype(float), 7, mode='nearest'), 1), np.arange(16))).clip(0, 16).astype(int)
    for x in range(16):
        out[cut[x]:, x, 3] = 0
    return out


def compose(O, N, wd, seeds=SEEDS):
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
    zones = [{r for r in rooms if r in LOWLAND or r in JOINTS and PLAIN in JOINTS[r]},
             {r for r in rooms if r not in LOWLAND and r not in SNOWY},
             {r for r in rooms if r in SNOWY or r in JOINTS and SNOW in JOINTS[r]}]
    sheets = [Sheet(N, z) for z in range(3)]
    for (x, y), k in SNOWROCK.items():
        sheets[SNOW].t[ROCK_TO + (y + 2) * 2 + x] = N.tiles(ROCK_FROM)[k]
    snowrock = {(x, y): ROCK_TO + (y + 2) * 2 + x for x, y in SNOWROCK}
    # 물건
    A = P.A
    big = {n: A.THINGS[n] for n in ('spire',)}
    plain_tree = {(1, -5): 0x6c, (2, -5): 0x6a, (3, -5): 0x6b, **{(i, -4): 0xc + i for i in range(4)}, (4, -4): 0x7f, **{(i, -3): 0x1c + i for i in range(4)}, (4, -3): 0x1b,
                  **{(i, -2): 0x2c + i for i in range(4)}, (4, -2): 0x2b, **{(i, -1): 0x3c + i for i in range(4)}, **{(i, 0): 0x4c + i for i in range(4)}, **{(i, 1): 0x5c + i for i in range(4)}}
    crag = A.THINGS['crag'][0]
    h_tree, h_crag = sheets[PLAIN].halves(plain_tree), sheets[PLAIN].halves(crag)
    A.THINGS.update(tree=(plain_tree, *A.THINGS['tree'][1:]), tree_h=(h_tree, *A.THINGS['tree_h'][1:]), crag_h=(h_crag, *A.THINGS['crag_h'][1:]), **big)
    P.THINGS = A.THINGS
    P.CROWN = {p for p in plain_tree if p[1] < 0}
    stock(I, sheets[HILL], {'': GREEN, 'd': DEAD}, BOULDER)
    Hill.feet = {k: sheets[HILL].add(bare_foot(sheets[HILL].t[k], True)) for k in range(0x60, 0x66)}
    a = N.layout(SETS[SNOW][0] + 2)
    top = a[..., 6].astype(int) | a[..., 7].astype(int) << 8

    bare = sheets[SNOW].t[ROCKY][..., :3].astype(float).sum(-1)
    shadow = {}
    for at, k in SHADOW.items():
        dark = np.zeros((16, 16, 4), np.uint8)
        a = 1 - sheets[SNOW].t[k][..., :3].astype(float).sum(-1) / np.maximum(bare, 1)
        dark[..., 3] = np.where(a > .08, np.clip(a, 0, .6) * 255, 0)
        shadow[at] = sheets[SNOW].add(dark)

    def wood(x0, y0, x1, y1, fx, fy, rows):
        """배치 492 의 네모 안에 선 나무: 밑동 줄기의 왼쪽 아래 칸이 (fx, fy). rows = 줄기가 보이는 줄 수."""
        cells = {}
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                pic = np.zeros((16, 16, 4), np.uint8)
                if x in (fx, fx + 1) and 0 <= fy - y < rows:
                    pic = over(pic, sheets[SNOW].t[0xb6 - 16 * (fy - y) + x - fx])
                    if top[y, x] == NONE:
                        cells[x - fx + 1, y - fy + 1] = 0xb6 - 16 * (fy - y) + x - fx
                        continue
                if top[y, x] != NONE:
                    cells[x - fx + 1, y - fy + 1] = int(top[y, x]) if not pic[..., 3].any() else sheets[SNOW].add(over(pic, sheets[SNOW].t[int(top[y, x])]))
        for at in SHADOW:
            cells.setdefault(at, shadow[at])
        return cells
    stock(J, sheets[SNOW], {'': wood(82, 48, 87, 55, 84, 55, 6), 'w': wood(29, 62, 37, 70, 32, 70, 6), 'x': {**TRUNK, **shadow}}, snowrock)
    for m in (I, J):
        m.Q.RIVER, m.Q.CORNER = {}, {}
        m.A.ENEMIES = ()
    P.A.ENEMIES = ()
    got = [None] * 3
    lines = np.random.default_rng(7)
    first = K.Painter(go, body, rooms, lines, ground)
    upper = {HILL: border(first, (1, 12), lines), SNOW: border(first, (7, 4), lines)}
    for z in (SNOW, HILL, PLAIN):
        rules = RULES[z]
        rules.SIGNS = {r: v for r, v in SIGNS.items() if r in zones[z]}
        ban = np.zeros(go.shape, bool) if z == PLAIN else ~upper[z]
        near = np.zeros(go.shape, bool)
        for r, (_, high) in JOINTS.items():
            if high == z:
                x, y = first.at(r)
                near[max(y - 24, 0):y + 40, max(x - 40, 0):x + 60] = True
        for r in zones[z]:
            if r not in JOINTS:
                x, y = first.at(r)
                near[y:y + SH, x:x + SW] = False
        ban &= near
        base = PAINTERS[z]
        p = base(go | ban, body, {r: rooms[r] for r in sorted(zones[z])}, np.random.default_rng(seeds[z]), ground)
        p.screens = {r: screen_of(r, screens[r], z) for r in sorted(zones[z])}
        p.comp, p.sheet, p.ban, p.done, p.below = N.comp(SETS[z][1]), sheets[z], ban, {}, None
        p.edge = ban if z != PLAIN else None
        got[z] = p
        up = got[z + 1] if z < SNOW else None
        if up is not None:
            own_ = ~up.ban & up.inside & nd.binary_dilation(up.ban, np.ones((41, 41), bool))
            p.keep = own_ & (up.wall | (up.top != NONE))
            p.given = ~up.ban & up.inside
        rules.STACK = range(sheets[z].next + 0, SPAN)
        if z == PLAIN:
            stack = P.A.STACK = range(0x800, SPAN)
        else:
            stack = PAINTERS[z].rules.STACK = range(0x800 if z == HILL else 0xd00, SPAN)
        if z == SNOW:
            p.below = None
        p.paint()
        for (i, j), k in p.stacks.items():
            sheets[z].t[k] = over(sheets[z].t[j], sheets[z].t[i])
    return got, sheets, (walk, places, screens, rooms, go, body, ground, zones)


def merged(got, sheets, info):
    """구역마다의 그림을 한 장으로: 번호를 옮기고, 만나는 방에서는 높은 쪽을 낮은 쪽 위에 겹친다."""
    walk, places, screens, rooms, go, body, ground, zones = info
    made = []
    done = {}

    def bake(pic):
        key = pic.tobytes()
        if key not in done:
            done[key] = 3 * SPAN + len(made)
            made.append(pic)
        return done[key]

    def moved(a, z, comps=True):
        a = a.astype(int)
        return np.where((a == NONE) | (a == KEEP_OLD), a, np.where(a >= C, a + 1024 * z, a + SPAN * z))
    out = World()
    out.rooms, out.screens, out.go, out.body, out.ground = rooms, screens, go, body, ground
    out.h, out.w = go.shape
    shape = go.shape
    owner = np.full(shape, PLAIN)
    for z in range(3):
        for r in zones[z]:
            if r not in JOINTS:
                x, y = out.at(r)
                owner[y:y + SH, x:x + SW] = z
    for r, (low, high) in JOINTS.items():
        x, y = out.at(r)
        s = np.s_[y:y + SH, x:x + SW]
        owner[s] = np.where(got[high].ban[s] & ~got[high].wall[s], low, high)
        # 높은 쪽 절벽의 왼쪽 땅이 낮은 쪽 절벽과 겹치면 낮은 쪽 절벽을 높은 쪽 절벽까지 잇는다
        a, b = got[low], got[high]
        near = np.zeros(shape, bool)
        near[s] = True
        more = near & (owner == high) & a.wall & ~b.wall & (b.front < 0)
        grown = (owner == low) & a.wall
        for _ in range(6):
            grown |= more & (shift(grown, -1, 0) | shift(grown, 0, 1) | shift(grown, 0, -1))
        owner[grown & more] = low
        if high == SNOW:        # 눈이 닿지 않은 경계 칸은 산길 땅으로 둔다
            owner[near & (owner == high) & ~b.white & ~b.wall & (b.front < 0) & nd.binary_dilation(b.ban, BOX3)] = low
    out.owner = owner
    got[PLAIN].dirt = got[PLAIN].stone
    pick = lambda name: np.choose(owner, [getattr(p, name) for p in got])
    out.floor, out.main, out.top = (np.choose(owner, [moved(getattr(p, n), z) for z, p in enumerate(got)]) for n in ('floor', 'main', 'top'))
    out.depth = pick('depth')
    for n in ('wall', 't', 'over', 'dirt', 'inside', 'left', 'path', 'shown'):
        setattr(out, n, pick(n).astype(bool))
    out.inside = np.logical_or.reduce([p.inside for p in got])
    out.placed = [(n, x, y, up) for z, p in enumerate(got) for n, x, y, up in p.placed if out.inside[y, x]]
    for r, (low, high) in JOINTS.items():
        a, b = got[low], got[high]
        x0, y0 = out.at(r)
        for y in range(y0, y0 + SH):
            for x in range(x0, x0 + SW):
                if owner[y, x] == low:
                    if a.top[y, x] == NONE and shift_at(b.wall, x + 1, y) and owner[y, min(x + 1, out.w - 1)] == high and not a.wall[y, x]:       # 높은 쪽 절벽의 왼쪽 그늘
                        out.top[y, x] = 0x48 + SPAN * low
                    continue
                if b.top[y, x] == NONE and a.top[y, x] != NONE and not b.wall[y, x]:       # 낮은 쪽 나무의 잎이 높은 쪽 땅 위로 나온 것
                    if a.front[y, x] >= 0:
                        out.top[y, x], out.depth[y, x] = moved(a.top[y:y + 1, x:x + 1], low)[0, 0], a.depth[y, x]
        # 높은 쪽 절벽의 비스듬한 뒤쪽 테두리 밖으로는 낮은 쪽 그림이 비친다
        # 땅이 바뀌는 자리
        s = np.s_[y0 - 1:y0 + SH + 1, x0 - 1:x0 + SW + 1]
        mine = np.zeros(shape, bool)
        mine[s] = b.ban[s] & ~b.wall[s]
        if high == HILL:        # 산길의 풀이 흙 위로
            grass = ring(b.ban | b.wall, Hill.TURF_RING, 0)
            for y, x in np.argwhere(mine & ~a.wall & (grass > 0) & (owner == low)):
                pic = flatten(a.sheet, a.comp, a.floor[y, x], a.main[y, x])
                out.main[y, x] = bake(over(pic, b.sheet.t[int(grass[y, x])]))
            side = nd.binary_dilation((owner == low), BOX3) | a.wall & nd.binary_dilation((owner == low), BOX5)
            for y, x in np.argwhere(side & (owner == high) & b.wall & (b.face > 0) & (b.face % 16 != 2) & ~b.over & ~a.over):       # 비스듬한 절벽 앞면 밖으로 보이는 낮은 쪽 그림
                if y0 <= y < y0 + SH and x0 <= x < x0 + SW:
                    pic = flatten(a.sheet, a.comp, a.floor[y, x], a.main[y, x], a.top[y, x] if a.front[y, x] < 0 else NONE)
                    face = flatten(b.sheet, b.comp, b.main[y, x])
                    out.main[y, x] = bake(over(pic, bare_foot(face) if b.face[y, x] >= 0x60 else face))
            for y, x in np.argwhere((owner == low) & a.t & np.isin(a.rim, (0x10, 0x11, 0x12))):
                if owner[y - 1, x] == high and not b.wall[y - 1, x]:
                    out.floor[y, x] = Hill.TURF + int(b.phase[y, x]) + SPAN * high
        else:                   # 눈이 자갈 위로
            edge = ring(b.white, 0x60, 0)
            for y, x in np.argwhere((owner == high) & ~b.ban & (edge > 0) & nd.binary_dilation(owner == low, BOX3)):
                if not (y0 <= y < y0 + SH and x0 <= x < x0 + SW) or b.t[y, x] and not np.isin(b.rim[y, x], (0x10, 0x11, 0x12)):
                    continue
                on = b.sheet.t[int(edge[y, x])][..., :3].astype(int).sum(-1) > 480
                pic = flatten(a.sheet, a.comp, a.floor[y, x], a.main[y, x])
                own_ = b.sheet.t[int(b.main[y, x])]
                if not b.wall[y, x]:
                    out.main[y, x] = bake(np.where(on[..., None], own_, pic))
        for y, x in np.argwhere((owner == high) & b.t & np.isin(b.rim, (0x10, 0x11, 0x12))):       # 낮은 고원 위에 얹힌 뒤쪽 테두리
            if not (y0 <= y < y0 + SH and x0 <= x < x0 + SW):
                continue
            k = int(b.rim[y, x])
            nb = [(x, y - 1)] + [(x - 1, y)] * (k == 0x10) + [(x + 1, y)] * (k == 0x12)
            if any(owner[j, i] == low and a.wall[j, i] for i, j in nb):
                pic = flatten(a.sheet, a.comp, a.floor[y, x], a.main[y, x], a.top[y, x] if a.front[y, x] < 0 else NONE)
                out.main[y, x] = bake(over(pic, b.sheet.t[k if high == HILL else RIM[k]]))
    out.made = made
    return out


def shift_at(a, x, y):
    return bool(a[y, min(x, a.shape[1] - 1)])


def write_sheet(M, N, sheets, made, out):
    """세 타일셋과 합성표, 구운 타일을 시트 하나로."""
    tiles = np.concatenate([s.t for s in sheets] + [np.array(made, np.uint8).reshape(-1, 16, 16, 4)])
    flags, clear = np.zeros(len(tiles), int), np.zeros((len(tiles), 16, 16), bool)
    comp = []
    for z, (ts, cp) in enumerate(SETS):
        f, c = M.tile_flags(N, ts), M.tile_clear(N, ts)
        flags[z * SPAN:z * SPAN + len(f)], clear[z * SPAN:z * SPAN + len(c)] = f, c
        comp += [tuple(int(v) + z * SPAN if v else 0 for v in row[:14]) for row in N.comp(cp)[:1024]]
    s = ship_scenes.Sheet(tiles, flags)
    s.comp = comp
    s.write(out, SHEET)
    with open(os.path.join(out, 'comp', 'c%03d.txt' % SHEET), 'w', encoding='ascii') as f:
        f.writelines(' '.join('%x' % v for v in row) + '\n' for row in comp)
    with open(os.path.join(out, 'tiles', 't%03d.mask' % SHEET), 'w', encoding='ascii') as f:
        for k in np.nonzero(clear.any((1, 2)))[0].tolist():
            f.write('%x %s\n' % (k, np.packbits(clear[k].ravel()).tobytes().hex()))
    return tiles, comp


def make(M, O, N, out, wd, seeds=SEEDS):
    """(maps.tsv 줄, 그린 결과)."""
    got, sheets, info = compose(O, N, wd, seeds)
    p = merged(got, sheets, info)
    walk, places, screens = info[:3]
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
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (SCENE, SHEET, SHEET, deco)]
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
    p.tiles, p.comps = write_sheet(M, N, sheets, p.made, out)
    p.got = got
    return lines, p


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd)
    return lines, [(SCENE, M.tag(wd[0]), '280·281·301·302·492', '-', '-', '-', '기아–코르나–티아다리 왕도도로(korna_road.py): t%d 세 타일셋을 한 시트로, 방마다 따로' % SHEET)]
