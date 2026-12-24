"""타루가도로(J#169)를 신4 타루가가도(배치 294~297, 타일셋 268·합성표 155) 그림으로 짠다.

구4 화면이 신도의 길·티아다리–바로아 왕도도로와 같으므로 shindo_road.py 와 그것이 부르는 baroa_road.py 의 규칙을 따로 읽어 이 길의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 갈색 흙바닥. 가운데로 이어지는 돌길, 절벽 밑과 나무 둘레의 키 큰 풀 덩이, 잔돌
  - 막힌 칸: 풀이 덮인 두 층의 고원과 돌벽. 길 가운데의 막힌 덩이는 낮은 고원이나 나무이고, 바위기둥은 고원 위에 선다
타일셋 268 은 뉴보른–기아 왕도도로도 쓰므로 반 칸 옮긴 물건과 겹친 물건은 번호를 따로 매긴 시트(SHEET)에 담는다. 합성표는 고치지 않는다.
걷는 판정은 구4 그대로다.
"""
import importlib.util
import os

import numpy as np
from scipy import ndimage as nd

import road_scenes as R
from road_scenes import NONE, shift

SCENE, TILES, COMP, SHEET, SEED = 'J#169', 268, 155, 915, 30

_spec = importlib.util.spec_from_file_location('taruga_base', os.path.join(os.path.dirname(os.path.abspath(R.__file__)), 'shindo_road.py'))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

G = P.G
A, B, I, THINGS, PAD = G.A, G.B, G.I, G.THINGS, G.PAD
G.SCENE, G.TILES, G.COMP, G.SHEET, G.SEED = SCENE, TILES, COMP, SHEET, SEED
A.SCENE, A.TILES, A.COMP, A.SEED = SCENE, SHEET, COMP, SEED
A.SIGNS = {(4, 10): (14, 10), (7, 10): (20, 10)}        # 석비의 왼쪽 열, 밑동 줄
# 길을 막은 청갑 개구리와 그 앞의 사람들, 모험자가 서는 자리: 화면 번호 → (열, 줄)
G.FOLK = {2: ((30, 9),), 3: ((15, 7),), 6: ((18, 7), (14, 11), (8, 10), (4, 7)), 10: ((12, 12), (9, 13), (11, 10))}
for q, i in ((14, 1), (15, 0)):          # 네모반듯한 고원밖에 안 들어가는 덩이에는 나무를 세운다
    del A.KNOLL[q][i]
A.MIDDLE[15][1] = [[('crag', 23, 8)]]       # 아래의 넓은 덩이에 나무가 설 수 있게
A.KNOLL[4] = {len(A.MIDDLE[4]): (16, 8)}     # 길 가운데의 넓은 덩이는 구4 처럼 고원
A.MIDDLE[4] = [*A.MIDDLE[4], []]
A.BIG = 58              # 가운데의 덩이가 이 칸 수부터는 늘 낮은 고원. 그보다 작으면 방마다 고원이거나 나무
G.WOODS = {(7, 11): (5, 3, 28, 12)}            # 낮은 고원 대신 나무가 설 칸: 방 → (왼쪽, 위, 오른쪽, 아래)
# 위쪽 절벽이 화면 끝까지 물러나는 자리: 방 → (첫 칸, 끝 칸). 막힌 줄이 셋뿐이라 두지 않으면 밑선이 일자로 보인다
BAYS = {(4, 8): ((2, 7), (14, 20)), (8, 11): ((9, 14), (20, 26)), (12, 11): ((5, 11), (17, 21), (26, 30))}
SHUT = ((2, 7),)        # 길이 없는 왼쪽 변이 한 칸 폭으로만 막혀 고원이 저절로는 닫지 못하는 방

# 합성표도 배치도 이 길도 쓰지 않는 번호. 뒤의 것은 원본 그림이 있어 비워서 쓴다(SHEET 는 이 길만 쓴다)
SPARE = [k for a, b in ((0x100, 0x105), (0x106, 0x113), (0x116, 0x11f), (0x120, 0x200), (0x280, 0x28a), (0x290, 0x29d), (0x2a0, 0x2ad), (0x2b0, 0x2bd),
                        (0x378, 0x390), (0x393, 0x3a0), (0x3a3, 0x3b0), (0x3b3, 0x3c0)) for k in range(a, b)]
G.FREED = [*range(0x202, 0x219), *range(0x222, 0x26c), *range(0x2bd, 0x301), *range(0x302, 0x319), *range(0x31a, 0x378)]
SPARE += G.FREED
moved = {k: i for i, k in enumerate(A.HALF.values())}
for name in ('tree_h', 'crag_h'):
    cells = THINGS[name][0]
    for at, k in cells.items():
        cells[at] = SPARE[moved[k]]
A.HALF = {pair: SPARE[moved[k]] for pair, k in A.HALF.items()}
I.STACK = SPARE[len(A.HALF):]


class Shape(A.Shape):
    edge = None             # SHUT 의 화면 끝에서 막힌 칸: 틈이 남으면 나가는 길로 보이므로 고원이 덮게 한다

    def __init__(self, no, free, shut, mood, want, *rest):
        super().__init__(no, free, shut, mood, want + 12. * self.edge if want.any() else want, *rest)


A.Shape = Shape


class Painter(P.Painter):
    def shape(self):
        Shape.edge = edge = np.zeros(self.go.shape, bool)
        for r in SHUT:
            x, y = self.at(r)
            edge[y:y + G.SH, x] = ~self.go[y:y + G.SH, x]
        super().shape()

    def retreat(self, no):
        out = super().retreat(no)
        for r, spans in BAYS.items():
            x, y = self.at(r)
            for a, b in spans:
                out[y + 2:y + 5, x + a:x + b] = True
                out[y + 1, x + a + 1:x + b - 1] = True
        return out & no

    def paths(self):
        """배치 294~297 처럼 너비가 서너 칸에서 예닐곱 칸으로 달라지는 돌길."""
        super(P.Painter, self).paths()

    def grass(self):
        """shindo_road 의 키 큰 풀 덩이와 잔돌. 덩이마다 그 둘레의 칸만 셈한다."""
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


    def sink_walls(self):
        self.pillars()
        super().sink_walls()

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
    return lines, [(SCENE, M.tag(wd[0]), '294·295·296·297', '-', '-', '-', '타루가도로(taruga_road.py): t%d(%d) c%d 방마다 따로' % (SHEET, TILES, COMP))]
