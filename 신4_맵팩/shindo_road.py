"""신도의 길 세타–발크드(J#144)를 신4 성도가도(배치 284·285, 타일셋 58·합성표 154) 그림으로 짠다.

구4 화면과 타일셋이 티아다리–바로아 왕도도로와 같으므로 baroa_road.py 의 규칙을 따로 읽어 이 길의 값으로 바꿔 쓴다.
걷는 길이 최대한 넓어 보이게 한다: 고원은 막힌 칸 안에 바짝 붙어 갈 수 있는 칸을 덜 덮고, 돌길은 벽 밑의 풀밭 한두 칸만 남기고 퍼지며,
나무는 돌길을 덜 가리는 자리에만 선다. 배치 284·285 처럼 나무가 드물고 길가의 키 큰 풀 덩이가 크다. 길 가운데의 막힌 덩이는 되도록 낮은 고원으로 앉힌다.
반 칸 옮긴 물건과 겹친 물건은 이 길만의 시트(SHEET)에 담는다. 합성표는 고치지 않는다.
걷는 판정은 구4 그대로다.
"""
import importlib.util
import os

import numpy as np
from scipy import ndimage as nd

import road_scenes as R
from road_scenes import NONE, shift

SCENE, SHEET, SEED = 'J#144', 912, 20

_spec = importlib.util.spec_from_file_location('shindo_base', os.path.join(os.path.dirname(os.path.abspath(R.__file__)), 'baroa_road.py'))
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)

A, B, THINGS, PAD, TILES, COMP = G.A, G.B, G.THINGS, G.PAD, G.TILES, G.COMP
G.SCENE, G.SHEET, G.SEED = SCENE, SHEET, SEED
A.SCENE, A.TILES, A.SEED = SCENE, SHEET, SEED
A.SIGNS = {(6, 11): (20, 9), (6, 13): (23, 9)}        # 갈림길 이정표의 왼쪽 열, 밑동 줄
# 의뢰의 여행자와 라켈타용이 서는 자리: 화면 번호 → (열, 줄)
G.FOLK = {8: ((13, 8), (12, 8), (15, 8)), 11: ((16, 11),)}
G.WOODS = {(13, 6): (5, 3, 28, 12), (8, 9): (3, 3, 28, 12), (3, 14): (5, 3, 28, 12), (12, 8): (5, 3, 28, 12)}      # 낮은 고원 대신 나무가 설 칸: 방 → (왼쪽, 위, 오른쪽, 아래)
A.BIG = 36              # 가운데의 덩이가 이 칸 수부터는 늘 낮은 고원
for q, spots in A.KNOLL.items():        # 고원이 앉을 수 있는 자리는 나무 묶음을 하나만 남겨 고원이 더 자주 뽑히게
    for i in spots:
        A.MIDDLE[q][i] = A.MIDDLE[q][i][:1]
BUSH = 1.5              # 방마다 키 큰 풀 덩이의 수
ROAD = (-1.2, -.9, -.6, -.3, 0.)       # 돌길을 한 겹씩 넓히는 문턱(작을수록 넓다)
OVER = 2.5             # 고원 윗부분이 갈 수 있는 칸을 덮는 데 매기는 값
G.BITES, B.WANT = 1, 4.     # 고원이 물러나는 자리의 수, 막힌 칸을 덮으려는 정도


_wavy = G.I.wavy


def wavy(a, add, cut, rng, least=4):
    """꺾다가 돌길 안에 생긴 작은 구멍을 메운다."""
    ok = add | cut | a
    for _ in range(3):
        a = _wavy(a, add, cut, rng, least)
        lab, _ = nd.label(~a)
        a = a | (np.bincount(lab.ravel()) < 9)[lab] & ok
    return a


G.I.wavy = wavy


class Shape(A.Shape):
    def __init__(self, *a):
        super().__init__(*a)
        self.straight *= 2.5

    def cost(self, t, s):
        c = super().cost(t, s)
        return c if c is None else c + OVER * (t & ~self.no[s])[4:-4, 3:-3].sum()


A.Shape = Shape


class Painter(G.Painter):
    def plots(self):
        """길가의 막힌 덩이에는 나무보다 낮은 고원을 먼저 앉힌다. 같은 화면의 방 넷에 하나꼴로만 나무에 내준다."""
        out = super().plots() & (R.noise(self.rng, *self.go.shape, 6) > 0.6)
        for r, (x0, y0, x1, y1) in G.WOODS.items():
            x, y = self.at(r)
            out[y + y0:y + y1, x + x0:x + x1] = True
        return out

    def gates(self):
        """방과 방이 만나는 변에서 돌길을 끊지 않을 칸: 가운뎃길 둘레만."""
        return super().gates() & nd.binary_dilation(self.path, np.ones((5, 5), bool))

    def paths(self):
        """배치 284·285 처럼 군데군데 넓게 퍼진 돌길."""
        super().paths()
        s, room = self.stone, self.roomy & (self.main == 1) & ~nd.binary_dilation(self.wall, G.BOX3)
        inner = nd.binary_erosion(room, G.BOX3)
        room &= inner | (R.noise(self.rng, self.h, self.w, 1.4) > 0.2) | s      # 벽을 따라 반듯하게 붙지 않게
        for scale, least in zip((2.6, 2.2, 2.6, 2.2, 2.6), ROAD):
            s = s | nd.binary_dilation(s, G.BOX3) & room & (R.noise(self.rng, self.h, self.w, scale) > least)
        s = R.opened(s, 2, 2) | self.stone
        holes, _ = nd.label(~s)
        s |= (np.bincount(holes.ravel()) < 9)[holes] & room         # 돌길 안에 남은 작은 구멍
        self.touch(s, room)
        self.stone = s

    def things(self):
        """비게 된 막힌 자리를 길가의 나무를 심기 전에 채워, 둘레의 나무가 그 물건을 비켜 서게 한다."""
        super().things()
        self.lonely()

    def fill(self):
        """나무를 고를 때 가운뎃길뿐 아니라 넓은 돌길을 가리는 것도 셈한다."""
        path, self.path = self.path, self.path | self.stone & (np.add.outer(np.arange(self.h), np.arange(self.w)) % 2 == 0)
        super().fill()
        self.path = path

    def grass(self):
        """절벽 밑과 나무 둘레의 키 큰 풀. 둥근 덩이 서넛이 비스듬히 이어진다. 풀밭에는 잔돌."""
        rng, main, L = self.rng, self.main, G.L
        shaded = (self.top == self.shade) & (self.shade != NONE)
        free = self.go & self.inside & ~self.wall & (main == 1) & ((self.top == NONE) | shaded) & ~nd.binary_dilation(self.stone, G.BOX3) & ~self.sign & (self.folk == 0) & ~self.gates()
        side = nd.binary_dilation(self.wall, np.ones((5, 5), bool))
        for n, x, y, up in self.placed:
            if n[0] == 't' and not up:
                side[y - 2:y + 2, x - 1:x + 5] = True
        yy, xx = np.mgrid[:self.h, :self.w]
        got = []
        for least, most in ((13, 40), (8, 24), (4, 9)):       # 큰 덩이부터 자리를 잡는다
            ys, xs = np.nonzero(free & side)
            for i in rng.permutation(len(ys)):
                y, x = int(ys[i]), int(xs[i])
                if len(got) > BUSH * len(self.rooms) or any(abs(x - a) + 2 * abs(y - b) < 12 + least // 2 for a, b in got):
                    continue
                q, lean = np.zeros(free.shape, bool), rng.choice((-1, 1))
                n = 1 + least // 4
                for k in range(n):
                    d = k - (n - 1) / 2
                    q |= ((xx - x - 2.1 * d - rng.uniform(-.6, .6)) / rng.uniform(1.4, 2.3)) ** 2 + ((yy - y - lean * .8 * d - rng.uniform(-.7, .7)) / rng.uniform(1, 1.7)) ** 2 <= 1
                q = nd.binary_opening(q & free, np.ones((2, 2), bool))
                if not least <= q.sum() <= most or nd.label(q)[1] != 1 or q.sum() > 7 and q[np.ix_(q.any(1), q.any(0))].all() or len({((int(b) - PAD) // G.SW, (int(a) - PAD) // G.SH) for a, b in np.argwhere(q)}) > 1:
                    continue
                up, down, left, right = (shift(q, *d) for d in ((0, -1), (0, 1), (-1, 0), (1, 0)))
                for j, i_ in zip(*np.nonzero(q)):
                    main[j, i_] = G.C | L.TUFT[0 if not up[j, i_] else 2 if not down[j, i_] else 1][0 if not left[j, i_] else 2 if not right[j, i_] else 1]
                    self.top[j, i_] = NONE
                free &= ~nd.binary_dilation(q, G.BOX3)
                got.append((x, y))
        for y, x in np.argwhere(free & (main == 1) & (self.top == NONE)):
            if rng.random() < 0.025:
                main[y, x] = L.PEBBLES[rng.integers(3)]


G.Painter = A.Painter = Painter


def make(M, O, N, out, wd, seed=SEED):
    return G.make(M, O, N, out, wd, seed)


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd)
    return lines, [(SCENE, M.tag(wd[0]), '284·285', '-', '-', '-', '신도의 길 세타–발크드(shindo_road.py): t%d(%d) c%d 방마다 따로' % (SHEET, TILES, COMP))]
