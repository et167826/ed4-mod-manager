"""왕도도로 보른–보레아스다리(J#62)를 신4 왕도가도(배치 238·241, 타일셋 398·합성표 399) 그림으로 짠다.

구4 화면이 신도의 길·타루가도로와 같고 신4 타일셋 398 은 58·268 과 절벽·돌길·키 큰 풀·바위의 번호가 같으므로, shindo_road.py 와 그것이 부르는
baroa_road.py 의 규칙을 따로 읽어 이 길의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 풀밭과 노란 돌길, 짙은 키 큰 풀 덩이, 잔돌
  - 막힌 칸: 두 층으로 솟은 흰 바위 고원과 나무. 바위기둥은 고원 위에 선다
타일셋 398 은 필딘–보른 왕도도로와 시프가도도 쓰므로 반 칸 옮긴 물건과 겹친 물건은 번호를 따로 매긴 시트(SHEET)에 담는다. 합성표는 고치지 않는다.
걷는 판정은 구4 그대로다.
"""
import importlib.util
import os

import numpy as np
from scipy import ndimage as nd

import road_scenes as R
from road_scenes import NONE, shift

SCENE, TILES, COMP, SHEET, SEED = 'J#62', 398, 399, 916, 15

_spec = importlib.util.spec_from_file_location('boreas_base', os.path.join(os.path.dirname(os.path.abspath(R.__file__)), 'shindo_road.py'))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

G = P.G
A, B, I, THINGS, PAD = G.A, G.B, G.I, G.THINGS, G.PAD
G.SCENE, G.TILES, G.COMP, G.SHEET, G.SEED = SCENE, TILES, COMP, SHEET, SEED
A.SCENE, A.TILES, A.COMP, A.SEED = SCENE, SHEET, COMP, SEED
A.SIGNS = {(10, 13): (20, 9), (7, 11): (14, 10)}        # 갈림길 이정표의 왼쪽 열, 밑동 줄
G.FOLK, G.WOODS = {}, {}
A.BIG = 58              # 가운데의 덩이가 이 칸 수부터는 늘 낮은 고원. 그보다 작으면 방마다 고원이거나 나무
# 위쪽 절벽이 화면 끝까지 물러나는 자리: 방 → (첫 칸, 끝 칸). 막힌 줄이 셋뿐이라 두지 않으면 밑선이 일자로 보인다
BAYS = {(5, 8): ((5, 9), (13, 16), (20, 24)), (7, 9): ((3, 7), (11, 15), (20, 24)), (9, 11): ((10, 17), (22, 27)), (10, 13): ((14, 19),), (11, 13): ((12, 16),)}
# 옆 절벽의 가장자리: (방, 옆) → 화면 끝에서 잰 절벽 너비를 줄마다 적은 것. '.' 은 그대로 둔다. 두지 않으면 두 칸 너비로 곧게 내려간다
SIDES = {((5, 9), 'L'): '....34221', ((7, 9), 'R'): '...22', ((7, 10), 'L'): '2113',
         ((7, 11), 'L'): '.........22334', ((7, 12), 'R'): '.......3344', ((9, 11), 'R'): '...12',
         ((9, 12), 'R'): '.11223', ((9, 13), 'L'): '....33112', ((10, 14), 'L'): '22213.....12322',
         ((10, 15), 'L'): '.....2233'}

# 나무: 칸 (dx, dy) → 타일. dy 0 = 막힌 맨 아랫줄(뿌리 윗줄). 배치 238·241 에 선 것과 칸마다 같다
TREE = {**{(i, -5): 0x10b + i for i in range(4)},
        **{(i - 1, j - 5): 0x10a + 16 * j + i for j in range(1, 5) for i in range(6)},
        **{(i, 0): 0x4c + i for i in range(4)}, **{(i, 1): 0x5c + i for i in range(4)}}
# 원본에서 비어 있는 번호, 그리고 이 길이 쓰지 않아 비워서 쓰는 번호(SHEET 는 이 길만 쓴다)
SPARE = [k for a, b in ((0x85, 0x8a), (0x90, 0x99), (0xa0, 0xa9), (0xb2, 0xbd), (0x15a, 0x164), (0x16a, 0x174), (0x17a, 0x184), (0x18a, 0x194), (0x19a, 0x1a4),
                        (0x1aa, 0x1b4), (0x1ba, 0x1c4), (0x1ca, 0x1d4), (0x1da, 0x1e4), (0x1ea, 0x200), (0x247, 0x250), (0x257, 0x260), (0x269, 0x270), (0x29b, 0x2a0),
                        (0x2ab, 0x2b0), (0x2bb, 0x2c0), (0x2cb, 0x2d0), (0x369, 0x370), (0x379, 0x380), (0x389, 0x390), (0x396, 0x3a0), (0x3d6, 0x3e0), (0x3e6, 0x400))
         for k in range(a, b)]
G.FREED = [k for a, b in ((0x200, 0x20f), (0x212, 0x21f), (0x220, 0x22f), (0x230, 0x23d), (0x290, 0x29b), (0x2a0, 0x2ab), (0x2b0, 0x2bb), (0x2c3, 0x2cb), (0x2d5, 0x2dc),
                          (0x2e5, 0x2ed), (0x2f5, 0x2fc), (0x300, 0x306), (0x310, 0x316), (0x321, 0x326), (0x330, 0x336), (0x340, 0x346), (0x360, 0x366), (0x370, 0x376),
                          (0x390, 0x396), (0x3a0, 0x3a6), (0x3c0, 0x3c6), (0x3d0, 0x3d6)) for k in range(a, b)]
SPARE += G.FREED
A.TREE = TREE
A.HALVES = {'tree': A.half(TREE), 'crag': A.half(A.CRAG)}
pairs = sorted({p for t in A.HALVES.values() for p in t.values()})
A.HALF, I.STACK = dict(zip(pairs, SPARE)), SPARE[len(pairs):]
THINGS['tree'] = (TREE, *THINGS['tree'][1:])
for name, foot in (('tree', (1, 0)), ('crag', (0, 0))):
    cells = {at: A.HALF[p] for at, p in A.HALVES[name].items()}
    THINGS[name + '_h'] = cells, (foot,), tuple(p for p in cells if p[1] >= 0 and p != foot)
# 길 가운데의 막힌 자리에 서는 물건: 화면 번호 → 자리마다 고를 수 있는 묶음들. 구4 화면이 같은 앞의 길들과 다른 자리에 세운다
A.MIDDLE.update({
    1: [[[('tree_h', 7, 6)]], [[('tree', 10, 6), ('crag_h', 14, 5)]], *A.MIDDLE[1][2:]],
    2: [[[('tree', 22, 6)]], [[('crag', 10, 7)]], [[('tree', 13, 10), ('crag', 18, 10)]]],
    3: [[[('tree', 4, 5), ('crag', 8, 5)]], [[('crag', 21, 4)]], [[('tree_h', 17, 5)]], [[('crag', 6, 8)]], [[('tree', 14, 10)]]],
    5: [[[('tree', 17, 5), ('tree', 12, 6), ('crag', 7, 10), ('tree_h', 18, 11), ('crag', 3, 8), ('crag_h', 14, 8), ('crag', 11, 9)],
         [('tree', 14, 5), ('tree', 17, 10), ('tree', 2, 8), ('crag', 18, 6), ('crag', 11, 9), ('crag', 7, 10)]]],
    7: [[[('tree', 10, 5), ('tree', 18, 5), ('tree', 13, 10), ('tree', 24, 10), ('crag', 22, 6), ('crag', 4, 4), ('crag', 10, 10)],
         [('tree', 7, 5), ('tree', 20, 5), ('tree', 16, 7), ('tree', 10, 10), ('crag', 4, 4), ('crag', 12, 6), ('crag', 13, 9), ('crag_h', 12, 12)]]],
    13: [[[('tree', 9, 6), ('tree', 12, 9), ('tree', 24, 9), ('crag', 17, 7), ('crag', 21, 7), ('crag', 6, 11)]]],
    15: [[[('tree', 13, 6), ('tree', 17, 6), ('tree', 20, 11), ('tree', 25, 12), ('crag', 22, 6), ('crag', 24, 8), ('crag', 11, 9), ('crag', 17, 9), ('crag', 9, 12)]]]})
for q in (5, 7, 13, 15):        # 이 화면들의 자리는 묶음 하나로 정했으므로 낮은 고원은 두지 않는다
    A.KNOLL.pop(q, None)
A.MIDDLE[9][1] = [[('crag', 24, 5)], [('tree', 23, 5)]]
I.CROWNS = {n: {p for p in THINGS[n][0] if p[1] < 0} for n in ('tree', 'tree_h')}


class Painter(P.Painter):
    def retreat(self, no):
        out = super().retreat(no)
        for r, spans in BAYS.items():
            x, y = self.at(r)
            for a, b in spans:
                out[y + 2:y + 5, x + a:x + b] = True
                out[y + 1, x + a + 1:x + b - 1] = True
        for (r, side), widths in SIDES.items():
            x, y = self.at(r)
            for j, c in enumerate(widths):
                if c != '.':
                    row = out[y + j, x:x + G.SW][::1 if side == 'L' else -1]
                    row[:int(c)], row[int(c):6] = False, True
        return out & no

    def paths(self):
        """신4 왕도가도처럼 너비가 서너 칸에서 예닐곱 칸으로 달라지는 돌길."""
        super(P.Painter, self).paths()

    def grass(self):
        """shindo_road 의 키 큰 풀 덩이와 잔돌. 덩이마다 그 둘레의 칸만 셈한다."""
        self.pillars()          # 풀 위에 바위가 얹히면 밑의 풀이 앞에 선 인물을 덮으므로 풀보다 먼저
        rng, main, L, N9 = self.rng, self.main, G.L, G.BOX3
        shaded = (self.top == self.shade) & (self.shade != NONE)
        free = self.go & self.inside & ~self.wall & (main == 1) & ((self.top == NONE) | shaded) & ~nd.binary_dilation(self.stone, N9) & ~self.sign & (self.folk == 0) & ~self.gates()
        side = nd.binary_dilation(self.wall, np.ones((5, 5), bool))
        for n, x, y, up in self.placed:
            if n[0] == 't' and not up:
                side[y - 2:y + 2, x - 1:x + 5] = True
        got = []
        for least, most in ((13, 40), (8, 24), (4, 9)):       # 큰 덩이부터 자리를 잡는다
            ys, xs = np.nonzero(free & side)
            for i in rng.permutation(len(ys)):
                y, x = int(ys[i]), int(xs[i])
                if len(got) > P.BUSH * len(self.rooms) or any(abs(x - a) + 2 * abs(y - b) < 12 + least // 2 for a, b in got):
                    continue
                y0, x0 = max(y - 9, 0), max(x - 13, 0)
                near = np.s_[y0:y + 10, x0:x + 14]
                yy, xx = np.ogrid[near]
                q, lean, n = np.zeros(free[near].shape, bool), rng.choice((-1, 1)), 1 + least // 4
                for k in range(n):
                    d = k - (n - 1) / 2
                    q |= ((xx - x - 2.1 * d - rng.uniform(-.6, .6)) / rng.uniform(1.4, 2.3)) ** 2 + ((yy - y - lean * .8 * d - rng.uniform(-.7, .7)) / rng.uniform(1, 1.7)) ** 2 <= 1
                q = nd.binary_opening(q & free[near], np.ones((2, 2), bool))
                if not least <= q.sum() <= most or nd.label(q)[1] != 1 or q.sum() > 7 and q[np.ix_(q.any(1), q.any(0))].all() \
                        or len({((int(b) + x0 - PAD) // G.SW, (int(a) + y0 - PAD) // G.SH) for a, b in np.argwhere(q)}) > 1:
                    continue
                up, down, left, right = (shift(q, *d) for d in ((0, -1), (0, 1), (-1, 0), (1, 0)))
                for j, i_ in zip(*np.nonzero(q)):
                    main[y0 + j, x0 + i_] = G.C | L.TUFT[0 if not up[j, i_] else 2 if not down[j, i_] else 1][0 if not left[j, i_] else 2 if not right[j, i_] else 1]
                    self.top[y0 + j, x0 + i_] = NONE
                free[near] &= ~nd.binary_dilation(q, N9)
                got.append((x, y))
        for y, x in np.argwhere(free & (main == 1) & (self.top == NONE)):
            if rng.random() < 0.025:
                main[y, x] = L.PEBBLES[rng.integers(3)]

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
        near = nd.binary_dilation(self.t | self.wall, G.BOX3)
        for n, x, y, _ in self.placed:
            for dx, dy in THINGS[n][0]:
                if dy >= -1:
                    solid[y + dy, x + dx] = True
        shaded = self.clear_shade()
        for y, x in np.argwhere(~go & ~solid & ~near & self.inside)[::-1]:
            y, x = int(y), int(x)
            room = (x - PAD) // G.SW, (y - PAD) // G.SH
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


G.Painter = A.Painter = Painter


def make(M, O, N, out, wd, seed=SEED):
    return G.make(M, O, N, out, wd, seed)


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd)
    return lines, [(SCENE, M.tag(wd[0]), '238·241', '-', '-', '-', '왕도도로 보른–보레아스다리(boreas_road.py): t%d(%d) c%d 방마다 따로' % (SHEET, TILES, COMP))]
