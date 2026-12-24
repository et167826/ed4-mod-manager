"""마차 장면(D#77~D#80)이 함께 쓰는 맵을 신도의 길(shindo_road.py)과 같은 그림으로 짠다.

구4 는 가로로 곧은 길 세 화면을 이어 두고 넷째 화면에 첫 화면을 되풀이해, 달리는 마차를 비출 때 처음으로 돌아간다. 아래 줄 네 화면도 위와 같다.
그래서 길을 세 화면마다 되풀이되게 짠다: 여러 바퀴를 나란히 펴 놓고, 땅 모양을 고치거나 물건을 놓을 때마다 바퀴마다 같은 자리에 똑같이 한다.
반 칸 옮긴 물건과 겹친 물건은 이 맵만의 시트(SHEET)에 담는다. 걷는 판정은 구4 그대로다.
"""
import importlib.util
import os

import numpy as np
from scipy import ndimage as nd

import road_scenes as R
import ship_scenes
from road_scenes import KEEP_OLD, NONE, shift

SCENES, SHEET, SEED = ('D#77', 'D#78', 'D#79', 'D#80'), 913, 14

_spec = importlib.util.spec_from_file_location('cart_base', os.path.join(os.path.dirname(os.path.abspath(R.__file__)), 'shindo_road.py'))
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)

G, A = F.G, F.A
SW, SH, PAD, C = G.SW, G.SH, G.PAD, G.C
SCREENS, TURNS = 3, 3           # 한 바퀴의 화면 수, 나란히 펴는 바퀴 수
P = SCREENS * SW
MID = PAD + TURNS // 2 * P      # 가운데 바퀴의 첫 열
GROUND = 2                      # 길의 높이
G.SHEET = A.TILES = SHEET
A.SIGNS, G.WOODS = {}, {}
# 구4 에 나무가 선 자리 둘레의 나무: 화면 번호 → (왼쪽 열, 밑동 줄)
TREES = {0: ((6, 5), (16, 4), (22, 14)), 1: ((5, 4), (9, 13)), 2: ((10, 4), (27, 4), (28, 14))}
A.MIDDLE = {q: [[[('tree', x, y)]] for x, y in at] for q, at in TREES.items()}
A.KNOLL = {}
F.BUSH = 3.5                    # 방마다 키 큰 풀 덩이의 수
# 마차 잔해와 인물이 서는 자리: 화면 번호 → (열, 줄)
G.FOLK = {1: tuple((x, 13) for x in range(16, 24, 2)) + tuple((x, y) for y in (10, 12) for x in range(24, 32, 2)) + ((31, 14),),
          2: ((0, 8), (1, 13), (16, 14), (20, 14), (26, 7))}
STAND = (44, 90)                # 잔해와 인물이 놓이는 열: 아래쪽 끝줄까지 구4 의 갈 수 있는 칸을 남긴다


def wrap(a):
    """가운데 바퀴를 모든 바퀴에 되풀이한다."""
    return a[:, MID + (np.arange(a.shape[1]) - MID) % P]


def noise(rng, h, w, *rest, raw=R.noise):
    """바퀴 끝과 처음이 매끄럽게 이어지는 얼룩."""
    a = raw(rng, h, w, *rest)
    n = 12
    k = (np.arange(n) + 1) / (n + 1)
    a[:, MID + P - n:MID + P] = a[:, MID + P - n:MID + P] * (1 - k) + a[:, MID - n:MID] * k
    return wrap(a)


class Shape(A.Shape):
    def run(self, t, rng, tries, spots):
        """가운데 바퀴에서 고친 것을 다른 바퀴에도 똑같이 적는다."""
        t = wrap(t)
        spots = spots[(spots[:, 1] >= MID) & (spots[:, 1] < MID + P)]
        tries //= TURNS
        sizes = ((1, 4), (1, 6), (2, 5), (4, 1), (6, 1), (3, 7), (6, 4), (1, 1), (1, 2), (2, 1), (2, 2), (1, 3), (3, 1), (2, 3), (3, 2), (3, 3), (2, 4), (4, 3), (3, 5), (5, 4))
        for n in range(tries):
            y, x = spots[rng.integers(len(spots))]
            b, a = sizes[rng.integers(len(sizes))]
            on = rng.random() < .5
            if y < 9 or y + b + 9 > t.shape[0]:
                continue
            box = t[y:y + b, x:x + a]
            if box.all() if on else not box.any():
                continue
            s = np.s_[y - 8:y + b + 8, x - 7:x + a + 7]
            new = t[s].copy()
            new[8:8 + b, 7:7 + a] = on
            got = self.cost(new, s)
            if got is None:
                continue
            was = self.cost(t[s], s)
            if was is None or got <= was or rng.random() < np.exp((was - got) / (self.heat * (1 - n / tries) ** 2 + 0.02)):
                for j in range(x % P - P, t.shape[1], P):
                    i = np.arange(j, j + a)
                    i = i[(i >= 0) & (i < t.shape[1])]
                    t[y:y + b, i] = on
        return t


A.Shape = Shape


class Painter(F.Painter):
    def retreat(self, no):
        return wrap(super().retreat(no))

    def plots(self):
        return wrap(super().plots())

    def shape(self):
        super().shape()
        self.k, self.high, self.t2, self.no = (wrap(a) for a in (self.k, self.high, self.t2, self.no))
        self.t = self.high | self.k
        self.rim = np.where(self.k, R.rims(self.k), R.rims(self.high))
        self.wall = (A.ups(self.high, 3) <= 3) | (A.ups(self.k, 2) <= 2)
        self.over = self.t & self.go

    def things(self):
        screens = self.screens
        self.screens = {r: q for r, q in screens.items() if r[0] // SCREENS == TURNS // 2}
        super().things()
        self.screens = screens

    def paths(self):
        super().paths()
        self.stone, self.path = wrap(self.stone), wrap(self.path)
        # 이제부터 물건은 가운데 바퀴의 방에만 심는다. 나머지는 put 이 채운다
        self.rooms = {r: s for r, s in self.rooms.items() if r[0] // SCREENS == TURNS // 2}

    def cliffs(self):
        super().cliffs()
        for k in ('floor', 'main', 'top', 'depth', 'turf', 'rim', 'face', 'hole'):
            setattr(self, k, wrap(getattr(self, k)))

    def put(self, name, x, y, on_turf=False):
        dx = [p[0] for p in A.THINGS[name][0]]
        for j in range(x % P - P, self.w, P):
            if j + min(dx) >= 0 and j + max(dx) < self.w:
                super().put(name, j, y, on_turf)

    def pillars(self):
        """걸어 다니지 않는 길이라 막힌 칸을 채우지 않는다."""

    def grass(self):
        inside = self.inside
        self.inside = inside & (np.arange(self.w) >= MID) & (np.arange(self.w) < MID + P)
        super().grass()
        self.inside, self.main, self.top = inside, wrap(self.main), wrap(self.top)


def lane(walk):
    """갈 수 있는 칸 한 바퀴. 구4 에서 길바닥 높이인 칸이되, 화면 위 세 줄과 맨 아랫줄은 절벽이 보이게 막고 길에 외따로 선 작은 것은 비운다."""
    go = walk[:SH, :P] == GROUND
    go[:3] = go[SH - 1:] = False
    go[SH - 2, [x for x in range(P) if not STAND[0] <= x < STAND[1]]] = False
    wide = np.pad(np.tile(go, 3), ((1, 1), (0, 0)))
    edge = nd.binary_opening(~wide, np.ones((1, 4), bool))      # 기둥처럼 좁게 튀어나온 절벽은 두지 않는다
    lab, _ = nd.label(edge)
    edge = np.isin(lab, (lab[0, 0], lab[-1, 0]))
    go = ~edge[1:-1, P:2 * P]
    for q, at in TREES.items():
        for x, y in at:
            for j, a, b in (-1, -3, 6), (0, -1, 5), (1, 0, 3):       # 밑동이 고원에 걸치지 않게 둘레를 비운다. 아래로 갈수록 좁게
                go[y + j, q * SW + x + a:q * SW + x + b] = True
            for dx, dy in A.THINGS['tree'][1]:
                go[y + dy, q * SW + x + dx] = False
    return go


def road(rng):
    """방마다 가운뎃길이 지나는 줄. 한 바퀴를 돌면 제자리로 온다."""
    x = np.arange(P) * 2 * np.pi / P
    y = 8 + 1.1 * np.sin(x + rng.uniform(0, 6)) + .8 * np.sin(3 * x + rng.uniform(0, 6)) + .5 * np.sin(5 * x + rng.uniform(0, 6))
    return np.round(y).astype(int)


def draw(M, O, N, wd, seed=SEED):
    walk = R.Walk(O.rec(wd[0]), O.rec(wd[3]))
    height = M.old_cells(O.rec(wd[0]))[1]
    n = SCREENS * TURNS
    go = np.zeros((SH + 2 * PAD, n * SW + 2 * PAD), bool)
    go[PAD:PAD + SH] = lane(height)[:, (np.arange(go.shape[1]) - PAD) % P]
    rng = np.random.default_rng(seed)
    line, turn = road(rng), [0]

    def cheapest(cost, a, b):
        i = turn[0] % SCREENS * SW
        turn[0] += 1
        ys = line[i:i + SW]
        return [(int(y), x) for x in range(SW) for y in range(min(ys[x], line[(i + x + 1) % P]), max(ys[x], line[(i + x + 1) % P]) + 1)]

    p = Painter(go, go.copy(), {(i, 0): ['L', 'R'] for i in range(n)}, rng, GROUND)
    p.screens, p.comp = {(i, 0): i % SCREENS for i in range(n)}, N.comp(G.COMP)
    old = R.noise, A.cheapest, G.I.wavy
    R.noise, A.cheapest, G.I.wavy = noise, cheapest, lambda *a, **k: wrap(old[2](*a, **k))
    try:
        p.paint()
    finally:
        R.noise, A.cheapest, G.I.wavy = old
    return walk, p


def make(M, O, N, out, wd, seed=SEED):
    walk, p = draw(M, O, N, wd, seed)
    one = np.stack([p.floor, p.main, p.top, p.depth], -1)[PAD:PAD + SH, MID:MID + P]
    base = np.stack([walk.v.copy(), *(np.full(walk.v.shape, k) for k in (NONE, KEEP_OLD, NONE, NONE))], -1)
    for y in (0, SH):
        base[y:y + SH, :, 1:] = one[:, np.arange(4 * SW) % P]
    base[4 * SH:5 * SH, :SW, 1:] = one[:, SW:2 * SW]           # 따로 떨어진 화면 하나
    deco = 'road_D_77'
    os.makedirs(os.path.join(out, 'deco'), exist_ok=True)
    base.astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    layers = np.frombuffer(O.rec(wd[3])[:8192], np.uint8).reshape(512, 16)
    seen = nd.binary_dilation(lane(M.old_cells(O.rec(wd[0]))[1]), np.ones((4, 1), bool), origin=(1, 0))[:, np.arange(4 * SW) % P]
    lines = []
    for s in SCENES:
        lines += ['scene\t%s\t%d\t%d\t%s\t-' % (s, SHEET, G.COMP, deco), 'made\t' + s]
        for y, x in np.argwhere(np.concatenate([seen, seen])):
            v = int(walk.v[y, x])
            if v >= C:
                lines += ['uncover\t%s\t%d\t%d\t%d' % (s, x, y, k) for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]
    table, used = N.comp(G.COMP), set()
    for k in np.unique(one[..., :3]).tolist():
        if k < 0xfffd:
            used |= {int(i) for i in table[k & 0x7fff][:14]} if k & C else {k}
    lost = used & set(G.FREED) - set(A.HALF.values()) - set(p.stacks.values())
    assert not lost, ('비운 번호를 쓰는 칸', lost)
    ship_scenes.write_new4_set(M, A.Tiles(N, p.stacks), out, SHEET, G.COMP)
    return lines, p


def build(M, O, N, out, scene_recs):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)]."""
    if not scene_recs:
        return [], []
    wd = scene_recs[0][1]
    assert all((w[0], w[2], w[3]) == (wd[0], wd[2], wd[3]) for _, w in scene_recs)
    lines, _ = make(M, O, N, out, wd)
    return lines, [(s, M.tag(wd[0]), '284·285', '-', '-', '-', '마차 장면(shindo_cart.py): t%d(%d) c%d' % (SHEET, G.TILES, G.COMP)) for s, _ in scene_recs]
