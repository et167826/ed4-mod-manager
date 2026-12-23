"""이코느도로(J#143)를 신4 이코느가도(배치 318·420, 타일셋 308·합성표 309) 그림으로 짠다.

구4 화면은 시프가도·베네키아도로와 같은 것을 나눠 쓴다. 절벽을 앉히고 길을 잇고 나무를 심는 규칙은 sipga_road.py 를, 물과 풀밭 바닥은
같은 타일셋을 쓰는 치브리산길(chiburi_road.py)을 따로 읽어 들여 이 길의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 풀밭, 절벽 밑의 짙은 풀, 끊어졌다 이어지는 흙길. 덤불과 꽃은 지나다니는 칸에만
  - 막힌 칸: 갈색 절벽의 고원과 그 위의 한 층, 나무. 길의 앞쪽 절반은 배치 318 처럼 남서쪽으로 강이 따라 흐르고(RIVER 의 방),
    뒤쪽 절반은 배치 420 처럼 고원 사이를 지난다
타일셋 308 은 치브리산길과 함께 쓰므로 그 빈 번호의 그림도 그대로 담는다(PARTS 에서 chiburi_road 뒤).
걷는 판정은 구4 그대로다.
"""
import importlib.util
import itertools
import os

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import baldk_west as W4
import jijiki_road as J
import road_scenes as R
from road_scenes import DARK, DIRT, FLAT, GRASS, NONE, SAND, ring, shift

SCENE, TILES, COMP, WATER_LAYOUT, SEED = 'J#143', 308, 309, 318, 113


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('ikon_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S, Q = own('sipga_road'), own('chiburi_road')
A, B = S.A, S.B
K, C, BOX3, SW, SH, PAD = A.K, A.C, A.BOX3, A.SW, A.SH, A.PAD
A.SCENE, A.TILES, A.COMP, A.SEED = SCENE, TILES, COMP, SEED
A.ENEMIES = ()
A.SIGNS = {(6, 14): (14, 10)}       # 게임이 세우는 나무 팻말의 왼쪽 열, 밑동 줄

# 강이 보이는 방: 강이 있는 변, 줄 범위
Q.RIVER = {(2, 4): ('L', 0, 16), (2, 5): ('L', 0, 16), (5, 6): ('L', 0, 16), (5, 7): ('L', 0, 8), (4, 7): ('T', 0, 16),
           (3, 7): ('TL', 0, 16), (3, 8): ('L', 0, 16), (3, 9): ('L', 0, 16), (5, 10): ('L', 0, 16),
           (7, 11): ('L', 0, 16), (6, 12): ('TL', 0, 16), (6, 13): ('L', 0, 16), (6, 14): ('L', 0, 16)}
Q.CORNER = {(2, 5): (0, 9), (3, 9): (0, 9), (5, 10): (0, 9)}       # 강이 이 열에서만

# 나무: 칸 (dx, dy) → 타일. dy 0 = 막힌 맨 아랫줄(뿌리 윗줄). 배치 318·420 에 선 것과 칸마다 같다
TREE = {(x, y + 1): k for (x, y), k in R.TREE.items()}
ROCK = {(x, y - 1): k for (x, y), k in Q.ROCK.items()}
SPARE = [k for a, b in ((0x3a, 0x3b), (0x4a, 0x4c), (0x5a, 0x5c), (0x67, 0x68), (0x6a, 0x6c), (0x6d, 0x70), (0x76, 0x7b), (0x7d, 0x80), (0x82, 0x84), (0x87, 0x88), (0x8b, 0x8c), (0x90, 0x92),
                        (0xa0, 0xa1), (0xb0, 0xb1), (0x104, 0x105), (0x10e, 0x110), (0x11e, 0x120), (0x12f, 0x130), (0x179, 0x17a), (0x17f, 0x180), (0x19d, 0x19e), (0x1fb, 0x1fc),
                        (0x209, 0x20a), (0x20b, 0x20c), (0x218, 0x21c), (0x227, 0x228), (0x229, 0x22a), (0x22b, 0x22c), (0x238, 0x23c), (0x248, 0x24c), (0x258, 0x25c), (0x265, 0x266),
                        (0x267, 0x26c), (0x276, 0x27c), (0x27d, 0x280), (0x287, 0x28c), (0x293, 0x294), (0x2a0, 0x2a1), (0x2a2, 0x2a5), (0x2b0, 0x2b2), (0x2b3, 0x2b4), (0x304, 0x305),
                        (0x30e, 0x310), (0x31e, 0x320), (0x32f, 0x330), (0x339, 0x33b), (0x33f, 0x340), (0x348, 0x349), (0x357, 0x359), (0x361, 0x362), (0x363, 0x364), (0x375, 0x377),
                        (0x378, 0x37a), (0x37f, 0x380), (0x387, 0x38a), (0x38e, 0x390), (0x396, 0x39a), (0x39d, 0x3a0), (0x3a1, 0x3a2), (0x3a7, 0x3a8), (0x3ae, 0x3b0), (0x3ba, 0x3c0),
                        (0x3cb, 0x3cc), (0x3f6, 0x3f7), (0x3fb, 0x3fc)) for k in range(a, b)]      # 그림이 없거나 번호표만 있고 합성표도 배치도 쓰지 않는 번호

A.TREE, A.CRAG = TREE, ROCK
A.HALVES = {'tree': A.half(TREE), 'crag': A.half(ROCK)}
pairs = sorted({p for t in A.HALVES.values() for p in t.values()})
A.HALF, STACK = dict(zip(pairs, SPARE)), SPARE[len(pairs):]
A.THINGS = {'tree': (TREE, ((1, 0), (2, 0)), ((0, 0), (3, 0), (0, 1), (1, 1), (2, 1))),
            'tree_h': ({at: A.HALF[p] for at, p in A.HALVES['tree'].items()}, ((1, 0),), ((-1, 0), (0, 0), (2, 0), (3, 0), (-1, 1), (0, 1), (1, 1), (2, 1))),
            'crag': (ROCK, ((0, 0), (1, 0)), ()),
            'crag_h': ({at: A.HALF[p] for at, p in A.HALVES['crag'].items()}, ((0, 0),), ((-1, 0), (1, 0)))}
A.FULL = {'tree': ((0, 0), (1, 0), (2, 0), (3, 0), (1, -1), (2, -1)), 'tree_h': ((0, 0), (1, 0), (2, 0), (1, -1)),
          'crag': ((0, 0), (1, 0), (0, -1), (1, -1)), 'crag_h': ((0, 0), (0, -1))}
S.THINGS = THINGS = A.THINGS
CROWNS = {n: {(x, y) for x, y in THINGS[n][0] if y < 0} for n in ('tree', 'tree_h')}
LEAVES = tuple((x, y) for y in (-4, -3, -2) for x in range(4))      # 잎이 칸을 거의 다 덮는 자리


def leafy(group):
    """바위기둥이 든 묶음은 나무로 바꾼다. 다른 나무와 붙는 자리는 바위로."""
    out = [p for p in group if p[0] != 'spire']
    for _, x, y in (p for p in group if p[0] == 'spire'):
        near = any(n[:4] == 'tree' and abs(a - x) < 6 and abs(b - y + 1) < 4 for n, a, b in out)
        out.append(('crag' if near else 'tree', x, y - 1))
    return out


A.MIDDLE = {q: [[leafy(g) for g in spot] for spot in spots] for q, spots in A.MIDDLE.items()}
A.MIDDLE[15] = [[[('tree', 15, 5)]], [[('tree', 23, 8)], [('crag', 23, 8)]], [[('tree', 11, 9)], [('tree', 16, 10)]], [[('tree', 21, 12)], [('tree', 20, 11), ('crag', 26, 12)]], [[('crag', 9, 12)]]]
# 같은 화면을 여러 방이 쓰므로 한 자리에 설 수 있는 것을 여러 벌 적어 둔다
A.MIDDLE[2] = [[[('tree', 22, 6)], [('crag', 23, 6)]], [[('crag', 10, 7)], [('tree', 9, 7)]], [[('tree', 17, 10), ('crag', 14, 9)], [('tree', 15, 10), ('crag', 18, 9)], [('crag', 15, 9), ('crag', 17, 10)]]]
A.MIDDLE[3] = [[[('tree', 8, 5), ('crag', 5, 4)], [('tree', 4, 5), ('crag', 9, 5)], [('crag', 5, 5), ('crag', 8, 4)], [('tree', 5, 5), ('crag', 9, 5)]],
               [[('crag', 21, 4)]], [[('tree_h', 17, 5)], [('crag_h', 18, 5)]], [[('crag', 6, 8)], [('tree', 5, 8)]], [[('tree', 14, 10)], [('crag', 15, 10)]]]
A.MIDDLE[7] = [[[('crag', 4, 4)]], [[('tree', 8, 5), ('crag', 12, 6)], [('tree', 11, 6), ('crag', 8, 5)], [('tree', 7, 6), ('crag', 11, 5)]],
               [[('tree', 20, 6)], [('tree', 18, 6), ('crag', 23, 6)], [('tree', 22, 6), ('crag', 19, 6)]], [[('crag', 17, 7)], [('tree', 16, 7)]],
               [[('tree', 12, 9), ('crag', 10, 10)], [('tree', 9, 10), ('crag', 14, 10)], [('tree', 13, 10), ('crag', 10, 9)]], [[('crag_h', 12, 12)], [('tree_h', 11, 12)]]]
A.KNOLL[7] = {1: (10, 5), 2: (21, 5), 4: (12, 9)}
A.MIDDLE[8] = [[[('crag_h', 6, 4)]], [[('crag', 18, 4)]], [[('tree', 8, 6)], [('tree', 6, 6), ('crag', 10, 7)], [('tree', 9, 7), ('crag', 7, 6)], [('crag', 8, 7)]],
               [[('tree', 4, 9)], [('crag', 5, 9)]], [[('crag_h', 9, 9)], [('tree_h', 8, 9)]]]
A.MIDDLE[9] = [[[('crag', 7, 4)]], [[('tree', 23, 5)], [('crag', 24, 4)], [('tree', 22, 5)], [('crag', 23, 5)]],
               [[('tree', 7, 11)], [('tree', 7, 9), ('crag', 7, 12)], [('tree', 7, 10)]]]        # 벼랑 끝과 고원 사이의 막힌 목
A.KNOLL[15] = {0: (16, 5), 2: (13, 9), 3: (22, 11)}


def same(a, b):
    """물건 목록 a 와 b 에서 같은 것이 한 칸 안쪽 자리에 되풀이되는 비율."""
    return sum(any(n[:4] == m[:4] and abs(x - u) < 2 and abs(y - v) < 2 for m, u, v in b) for n, x, y in a) / max(len(a), len(b), 1)


def slim(a):
    """두 칸보다 가는 데의 칸 수."""
    return int(((R.opened(a, 2, 2) != a) | (R.opened(~a, 2, 2) != ~a))[2:-2, 2:-2].sum())


def wavy(a, add, cut, rng, least=4):
    """바닥 무늬 a 의 곧은 가장자리(least 칸부터)를 한두 칸씩 내밀거나 물려 꺾는다. add = 새로 넣어도 되는 칸, cut = 빼도 되는 칸. 두 칸보다 가는 데는 만들지 않는다."""
    a = a.copy()
    for _ in range(14):
        done = 0
        for turn in (False, True):
            s, p, m = (z.T if turn else z for z in (a, add, cut))       # 뷰라서 고치면 그대로 a 에 남는다
            for d in (-1, 1):
                edge = s & ~shift(s, 0, d)
                for y in np.nonzero(edge.any(1))[0]:
                    if not 4 < y < s.shape[0] - 5:
                        continue
                    e = np.flatnonzero(np.diff(np.r_[0, edge[y].astype(int), 0]))
                    for x0, x1 in zip(e[::2], e[1::2]):
                        if x1 - x0 < least or x0 < 5 or x1 > s.shape[1] - 5:
                            continue
                        n = 2 if x1 - x0 < 6 else int(rng.integers(2, 4))
                        x = int(rng.integers(x0, x1 - n + 1))
                        out, back = np.s_[y + d, x:x + n], np.s_[y, x:x + n]
                        win = np.s_[y - 4:y + 5, x - 4:x + n + 4]
                        for box, new, ok in ((out, True, p[out].all()), (back, False, m[back].all()))[::1 if rng.random() < .5 else -1]:
                            if not ok:
                                continue
                            old, thin = s[box].copy(), slim(s[win])
                            s[box] = new
                            if slim(s[win]) <= thin:
                                done += 1
                                break
                            s[box] = old
        if not done:
            break
    return a


class Painter(S.Painter):
    # ---- 땅 모양 ----
    def zone(self):
        """강이 들어갈 수 있는 칸. 길이 없는 아래쪽 화면 밖으로는 화면 끝에서 보이던 너비 그대로 이어진다."""
        z = Q.Painter.zone(self)
        for r in Q.RIVER:
            x, y = self.at(r)
            if not self.inside[y + SH, x]:
                z[y + SH:y + SH + 8, x:x + SW] = z[y + SH - 1, x:x + SW]
                if (r[0] + 1, r[1]) in self.rooms:
                    z[y + SH:y + SH + 8, x + SW:x + SW + 14] = False
        for r, doors in self.rooms.items():         # 강이 없는 방의 막힌 변 바깥에는 절벽이 설 자리를 남긴다
            x, y = self.at(r)
            if r not in Q.RIVER:
                if 'U' not in doors:
                    z[y - 8:y, x - 3:x + SW + 3] &= self.inside[y - 8:y, x - 3:x + SW + 3]
                if 'D' not in doors:
                    z[y + SH:y + SH + 8, x - 3:x + SW + 3] &= self.inside[y + SH:y + SH + 8, x - 3:x + SW + 3]
        return z

    def shape(self):
        """강을 먼저 앉히고 남은 막힌 칸에 고원을 앉힌다."""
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
                cost = sum(same(have, b) ** 2 for b in before), sum((m + n + i + q) % len(ways[i]) for i, (m, _) in enumerate(pick))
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
        near = nd.binary_dilation(go | self.wander, BOX3)
        low = R.drop_small(R.opened(R.opened(self.zone() & ~near, 6, 2), 2, 3), 14)
        while Q.short_gaps(low).any():
            low = R.drop_small(R.opened(low & ~Q.short_gaps(low), 2, 3), 14)
        self.low = low = Q.Painter.wind(self, low)
        self.bank = Q.bank_tiles(low)
        beside = nd.binary_dilation(low, np.ones((7, 7), bool))      # 고원은 물가에서 떨어뜨린다
        no = ~go & ~self.middle & ~beside
        tight = go & ~nd.binary_opening(go, np.ones((5, 1), bool))
        shut = doors | self.wander | tight | nd.binary_dilation(self.middle, BOX3) | beside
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
        k = A.filled(knoll | no & ~around, doors | self.wander | around | beside | nd.binary_dilation(self.middle & ~knoll, BOX3) | tight4, 2)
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
            if on.shape[1] < 4 or not (bulk[box] & on).any() and (on.all() or on.sum() < 14):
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
        self.t2 = R.drop_small(t2, 10)

    # ---- 물건 ----
    def put(self, name, x, y, on_turf=False):
        """밑동 끝은 바닥 무늬를 지우지 않게 위 층에 눕혀 두고, 겹치는 칸은 뒤 물건 위에 앞 물건을 얹은 한 장으로."""
        cells, foot, soft = THINGS[name]
        for (dx, dy), k in cells.items():
            at = y + dy, x + dx
            flat = on_turf or (dx, dy) in soft
            old = int(self.top[at])
            if old != NONE:
                pair = (old, k) if y < self.back[at] else (k, old)
                if pair not in self.stacks:
                    self.stacks[pair] = STACK[len(self.stacks)]
                k = self.stacks[pair]
            self.top[at] = k
            self.back[at], self.front[at] = min(self.back[at], y), max(self.front[at], y)
            if not flat:
                base = max((b for a, b in foot if a == dx), default=0)
                deep = self.ground + 1 + min(max(base - dy, 0), 4)
                self.depth[at] = deep if self.depth[at] == FLAT else max(deep, self.depth[at])
        for dx, dy in (*A.FULL[name], *(LEAVES if name[:4] == 'tree' else ())):
            self.shown[y + dy, x + dx] = True
        self.placed.append((name, x, y, on_turf))

    def things(self):
        """길 가운데의 막힌 자리: 나무부터 세우고, 바위는 나무 곁이라 이미 막혀 보이는 자리에는 두지 않는다."""
        shape = self.go.shape
        self.placed, self.stacks, self.shown = [], {}, self.sign.copy()
        self.back, self.front = np.full(shape, 9999), np.full(shape, -1)
        for r, q in sorted(self.screens.items()):
            x, y = self.at(r)
            got = [p for i, spot in enumerate(A.MIDDLE[q]) if self.choice[r, i] < len(spot) for p in spot[self.choice[r, i]]]
            for name, a, b in sorted(got, key=lambda p: (p[0][0] == 'c', p[2])):
                a, b = x + a, y + b
                if name[0] == 't' and self.clash(name, a, b):       # 앞뒤로 한 줄기로 겹쳐 보일 나무는 바위로
                    name, a = 'crag' + name[4:], a + 1
                assert all(~self.go[b + dy, a + dx] for dx, dy in THINGS[name][1]), (r, name, a - x, b - y)
                if self.on_sign(name, a, b) or name[0] == 'c' and (any(self.shown[b + dy - 1:b + dy + 2, a + dx - 1:a + dx + 2].any() for dx, dy in THINGS[name][1])
                                                                  or any(self.top[b + dy, a + dx] != NONE for dx, dy in THINGS[name][0])):
                    continue
                self.put(name, a, b)

    def clash(self, name, x, y):
        """이미 선 나무와 앞뒤로 겹쳐 한 줄기로 보이거나, 두 나무의 잎 사이에 선 인물이 한쪽 칸만 가려지는가."""
        return any(abs(a - x) < 3 and abs(b - y) < 7 or self.halved((n, a, b), (name, x, y)) for n, a, b, _ in self.placed if n[0] == 't')

    def halved(self, p, q):
        if abs(p[1] - q[1]) > 8 or abs(p[2] - q[2]) > 5 or p[2] == q[2]:
            return False
        (n, a, b), (m, x, y) = sorted((p, q), key=lambda t: t[2])
        back = {(a + dx, b + dy) for dx, dy in CROWNS[n]}
        front = {(x + dx, y + dy) for dx, dy in CROWNS[m]}
        return any((i + s, j) in back and (i + s, j) not in front and any(self.go[k, min(i, i + s):min(i, i + s) + 2].all() for k in range(max(b, j), min(y, j + 4)))
                   for i, j in back & front for s in (-1, 1))

    def free(self, name, x, y, room):
        """물건이 앉을 수 있는가: 한 방 안, 물·벽·팻말을 피하고, 겹치는 칸에서는 앞뒤가 뚜렷하다."""
        cells = THINGS[name][0]
        if not self.fits(name, x, y, room) or self.on_sign(name, x, y):
            return False
        at = [(y + dy, x + dx) for dx, dy in cells]
        if any(self.over[p] or self.low[p] or self.top[p] != NONE and self.front[p] < 0 for p in at):
            return False
        ground = [(y + dy, x + dx) for dx, dy in (*THINGS[name][1], *THINGS[name][2])]
        if any(self.wall[p] or self.bank[p] for p in ground):       # 잎은 물가 흙 위로 걸쳐도 된다
            return False
        mixed = [p for p in at if self.top[p] != NONE]
        return len(self.stacks) + len(mixed) <= len(STACK) and (all(y < self.back[p] for p in mixed) or all(y > self.front[p] for p in mixed))

    def fits(self, name, x, y, room):
        rx, ry = self.at(room)
        return all(rx <= x + dx < rx + SW and ry <= y + dy < ry + SH for dx, dy in THINGS[name][0])

    def plantable(self, x, y, room, rest):
        return all(rest[y + dy, x + dx] for dx, dy in THINGS['tree'][1]) and self.free('tree', x, y, room)

    # ---- 바닥 ----
    def grounds(self):
        """풀밭, 절벽 밑의 짙은 풀, 흙길, 물가의 흙. 서로 닿는 가장자리는 칸마다 꺾인다."""
        rng, h, w, ph, wall, low = self.rng, self.h, self.w, self.phase, self.wall, self.low
        solid = wall | low
        bank = self.bank > 0
        # 물가 테두리 바깥에 흙을 한 칸 더 두고, 풀이 흩어져 들어오는 타일은 그 바깥 칸에 그린다
        least = nd.binary_dilation(low, np.ones((5, 5), bool))
        room = nd.binary_dilation(low, np.ones((9, 9), bool)) & ~solid & ~nd.binary_dilation(wall, BOX3)      # 절벽 밑동은 늘 풀밭
        brink = room & ~self.go & nd.binary_dilation(self.bank > 0, np.ones((5, 9), bool))      # 물가 쪽의 못 가는 칸은 흙으로 이어 벼랑 끝임을 보인다
        sand = J.rough(least | brink | room & (R.noise(rng, h, w, 1.3) > 0.4), rng) | brink
        sand = R.opened(sand & room | least | wall, 2, 2) & ~solid
        out = nd.binary_dilation(room, np.ones((5, 5), bool)) & ~solid & ~nd.binary_dilation(wall, BOX3)
        sand = wavy(sand | solid, out, sand & ~least & ~brink, rng) & ~solid
        stone = self.stone & ~nd.binary_dilation(sand | wall, BOX3)
        whole = stone & (self.narrow() | self.gates() | nd.binary_dilation(self.path, BOX3) & (R.noise(rng, h, w, 1.7) < 0.7))
        dirt = R.opened(whole | stone & (R.noise(rng, h, w, 1.7) < 0.95), 2, 2)
        can = ~nd.binary_dilation(sand | wall, BOX3) & ~solid
        dirt = R.drop_small(wavy(dirt, can & nd.binary_dilation(dirt, BOX3), dirt & ~self.path, rng), 6)
        far = nd.distance_transform_cdt(~wall, 'chessboard')
        must = nd.binary_dilation(dirt | sand, BOX3) & ~solid
        may = ~solid & (far >= 2)
        grass = R.opened(may & (far + R.noise(rng, h, w, 1.5) * 1.4 >= 2.6) | must, 2, 2)
        grass = (J.rough(J.bitten(grass, rng), rng) | must) & ~solid
        grass = R.opened(grass | solid, 2, 2) & ~solid | must
        dark = ~grass & ~solid
        dark = wavy(dark | wall, may & ~must, dark & (far >= 2), rng)
        grass = ~dark & ~solid
        self.grass, self.dirt, self.sand = grass, dirt, sand
        self.floor = np.where(sand | low, SAND, np.where(dirt, DIRT, np.where(grass, GRASS, DARK))) + ph
        main = np.where(dirt, ring(dirt, 0x92, 1), np.where(grass, ring(grass | low | sand, 0x08, 1), 1))
        main = np.where(sand & ~bank, ring(sand | low | wall, 0x92, 1), main)
        shade, top = R.shadows(self.high)       # 낮은 고원 옆에는 그늘을 두지 않는다
        main = np.where((main == 1) & (shade > 0) & ~low, shade, main)
        self.shade = np.where((top > 0) & ~solid & ~dirt & ~bank, top, NONE)
        self.top = np.where(self.top != NONE, self.top, self.shade)
        main = np.where(bank, self.bank, main)
        main = np.where(low, Q.water_tiles(low, ph), main)
        self.main = np.where(wall, self.main, main)

    def gates(self):
        return Q.Painter.gates(self)

    def narrow(self):
        return Q.Painter.narrow(self)

    def cliffs(self):
        rng, h, w, rim, t2 = self.rng, self.h, self.w, self.rim, self.t2
        none = np.zeros(self.t.shape, bool)
        face = K.faces(self.high, none)
        self.seams(rim, face, 0.75)
        face = np.where(self.k | (face > 0), face, A.low_faces(self.k))
        self.seams(rim, face, 0.75, 2)
        self.face = face = np.where(face == 0x66, 0x60, face)
        r2, f2 = R.rims(t2), K.faces(t2, none)
        self.seams(r2, f2, 0.6)
        f2 = np.where(f2 == 0x66, 0x60, f2)
        second = np.where(r2 > 0, r2, f2)
        has2 = (second > 0) & (second != 0x21)
        main = np.where(rim > 0, C | (rim - 0x0c), self.main)
        main = np.where(face > 0, C | (face - 0x0c), main)
        inner = rim == 0x21
        floor = np.where((rim >= 0x13) & ~np.isin(rim, (0x10, 0x11, 0x12)), SAND + self.phase, self.floor)
        # 고원 위의 풀: 테두리에서 두 칸 안쪽부터. 위층 절벽의 밑동에는 풀이 붙어 있으니 그 둘레는 늘 풀밭
        deep = nd.binary_erosion(self.t, np.ones((5, 5), bool), border_value=1) & ~self.over
        foot = nd.binary_dilation(f2 >= 0x60, np.ones((3, 5), bool))
        bed = deep & ~t2
        up = nd.binary_erosion(t2, np.ones((5, 5), bool))
        turf = R.opened(bed & (foot | (R.noise(rng, h, w, 1.7) > 0.1)), 2, 2) | R.opened(up & (R.noise(rng, h, w, 1.6) > -0.1), 2, 2)
        turf = J.rough(J.bitten(turf, rng) | bed & foot, rng) & (bed | up) & inner
        turf = R.drop_small(wavy(turf, (bed | up) & inner, turf & ~foot, rng), 9)
        floor = np.where(turf, GRASS + self.phase, floor)
        lawn = ring(~turf, 0x92, C | 0x15)
        main = np.where(inner & ~turf & ~self.over, lawn, main)
        self.main, self.floor, self.turf = main, floor, turf
        dark = A.shadows(t2)
        self.top = np.where(has2, second, np.where((dark > 0) & inner & (self.top == NONE) & ~self.over, dark, self.top))
        # 갈 수 있는 칸을 덮은 고원은 그 뒤로 들어간 인물을 가린다
        first = np.zeros(self.t.shape, int)
        for n in range(1, A.COVER + 1):
            first = np.where((first == 0) & self.over & shift(~self.go, 0, n), n, first)
        assert (first[self.over & self.inside] > 0).all()
        self.top = np.where(self.over, np.where(inner, SAND + self.phase, rim), self.top)
        self.depth = np.where(self.over, self.ground + 1 + first, self.depth)
        self.plain = inner & ~has2 & ~self.over & (self.top == NONE)

    def clear_shade(self):
        """그늘 타일은 물건이 앉을 자리를 막지 않게 걷었다가 빈 칸에만 도로 깐다."""
        on = (self.top == self.shade) & (self.shade != NONE) & (self.front < 0)
        self.top[on] = NONE
        return on

    def leaks(self):
        """양쪽이 갈 수 있는 땅이고 사이의 막힌 칸이 비어 있어 지나갈 수 있어 보이는 자리: [칸 목록]. 두 칸 너비부터."""
        solid = self.t | self.wall | self.low | self.over | (self.bank > 0) | self.sign
        for n, a, b, up in self.placed:
            for dx, dy in () if up else A.FULL[n]:
                solid[b + dy, a + dx] = True
        bare = ~self.go & ~solid & self.inside
        out = []
        for turn in (False, True):
            m, g = (bare.T, self.go.T) if turn else (bare, self.go)
            cross = np.zeros(m.shape, bool)
            for x in np.nonzero(m.any(0))[0]:
                e = np.flatnonzero(np.diff(np.r_[0, m[:, x].astype(int), 0]))
                for a, b in zip(e[::2], e[1::2]):
                    if g[a - 1, x] and g[b, x]:
                        cross[a:b, x] = True
            lab, _ = nd.label(cross)
            for i, box in enumerate(nd.find_objects(lab), 1):
                if box[1].stop - box[1].start >= 2:
                    at = np.argwhere(lab == i)
                    out.append([(int(q[1]), int(q[0])) if not turn else (int(q[0]), int(q[1])) for q in at])
        return out

    def seal(self, rest):
        """지나갈 수 있어 보이는 막힌 띠를 바위로 끊는다."""
        given_up = set()
        while True:
            todo = [z for z in self.leaks() if z[0] not in given_up]
            if not todo:
                return
            zone = max(todo, key=len)
            span = set(zone)
            ways = []
            for x, y in zone:
                for name in ('crag', 'crag_h'):
                    for fx, fy in THINGS[name][1]:
                        for down in (0, 1):
                            i, j = x - fx, y - fy + down
                            if all(rest[j + dy, i + dx] for dx, dy in THINGS[name][1]) and self.free(name, i, j, ((x - PAD) // SW, (y - PAD) // SH)) \
                                    and all(self.top[j + dy, i + dx] in (NONE, self.shade[j + dy, i + dx]) for dx, dy in THINGS[name][0]) \
                                    and not any(abs(a - i) < 3 and abs(b - j) < 2 for n, a, b, _ in self.placed if n[0] == 'c'):
                                ways.append((name, i, j))
            if not ways:
                given_up.add(zone[0])
                continue
            cx, cy = np.mean(zone, 0)
            self.put(*max(ways, key=lambda w: (sum((w[1] + dx, w[2] + dy) in span for dx, dy in A.FULL[w[0]]), -abs(w[1] + .5 - cx) - abs(w[2] - .5 - cy))))

    def plug(self, rest):
        """길이 없는 화면 끝에서 벽과 물 사이로 열려 보이는 틈을 바위로 막는다."""
        for r, doors in sorted(self.rooms.items()):
            x, y = self.at(r)
            for side, line in (('L', [(x, y + i) for i in range(SH)]), ('R', [(x + SW - 1, y + i) for i in range(SH)]), ('U', [(x + i, y) for i in range(SW)]), ('D', [(x + i, y + SH - 1) for i in range(SW)])):
                if side in doors:
                    continue
                gap = [bool(rest[j, i] and not self.t[j, i] and self.top[j, i] in (NONE, self.shade[j, i])) for i, j in line]
                e = np.flatnonzero(np.diff(np.r_[0, np.array(gap, int), 0]))
                for a, b in zip(e[::2], e[1::2]):
                    if b - a < 2:
                        continue
                    ways = []
                    for k in range(a, b):
                        i, j = line[k]
                        ways += [(name, i + dx, j + dy) for name in ('crag', 'crag_h') for dx in (-1, 0) for dy in (0, 1)]
                    span = {line[k] for k in range(a, b)}
                    ways = [(name, i, j) for name, i, j in ways if all(rest[j + dy, i + dx] for dx, dy in THINGS[name][1]) and self.free(name, i, j, r)
                            and all(self.top[j + dy, i + dx] == NONE for dx, dy in THINGS[name][0])
                            and not any(abs(p - i) < 3 and abs(q - j) < 2 for n, p, q, _ in self.placed if n[0] == 'c')]
                    if ways:
                        self.put(*max(ways, key=lambda w: sum((w[1] + dx, w[2] + dy) in span for dx, dy in A.FULL[w[0]])))

    def fill(self):
        """길가의 막힌 칸에 나무를 심고, 나무가 못 들어가는 자리만 바위로 막는다."""
        rng = self.rng
        shaded = self.clear_shade()
        self.shown |= self.bank > 0       # 물가 벼랑 끝은 그 자체로 막혀 보인다
        self.rest = rest = ~self.go & ~self.wall & ~self.low & (self.bank == 0) & self.inside
        cells = THINGS['tree'][0]
        self.plug(rest)
        trees = {}
        slack = np.zeros(rest.shape, bool)       # 비워 두면 지나갈 수 있어 보이는 띠. 나무는 여기부터 선다
        for z in self.leaks():
            for x, y in z:
                slack[y, x] = True
        for room in sorted(self.rooms):
            rx, ry = self.at(room)
            before = trees.setdefault(self.screens[room], [])
            old = [(n, a, b) for n, a, b, _ in self.placed if n[:4] == 'tree' and rx - 4 <= a + 1 < rx + SW + 4 and ry - 4 <= b < ry + SH + 4]
            spots = [(rx + int(x) - 1, ry + int(y)) for y, x in np.argwhere(rest[ry:ry + SH, rx:rx + SW])]
            spots = [p for p in spots if self.plantable(*p, room, rest)]
            best = ()
            for _ in range(2 * S.TRIES if spots else 0):
                got = []
                for i in rng.permutation(len(spots)):
                    x, y = spots[i]
                    if not any(abs(a - x) < 6 and abs(b - y) < 4 or abs(a - x) < 3 and abs(b - y) < 7 or self.halved((n, a, b), ('tree', x, y)) for n, a, b in old + got):
                        got.append(('tree', x, y))
                seen = {(y + dy, x + dx) for _, x, y in got for dx, dy in A.FULL['tree']}
                score = sum(3. * slack[p] or bool(rest[p] and not self.shown[p]) for p in seen) - 1.5 * sum(bool(self.path[y + dy, x + dx]) for _, x, y in got for dx, dy in cells if dy < 0) \
                    - 14 * sum(same([(n, a - rx, b - ry) for n, a, b in got], o) ** 2 for o in before)
                if not best or score > best[0]:
                    best = score, got
            before.append([(n, a - rx, b - ry) for n, a, b in (best[1] if best else ())])
            for _, x, y in sorted(best[1] if best else (), key=lambda p: p[2]):
                if self.free('tree', x, y, room) and any(rest[y + dy, x + dx] and not self.shown[y + dy, x + dx] for dx, dy in A.FULL['tree']):
                    self.put('tree', x, y)
        spots = [(int(x), int(y)) for y, x in np.argwhere(rest)]
        rng.shuffle(spots)
        for name, least, room_for in (('tree_h', 1, 7), ('crag', 3, 5), ('crag', 2, 5), ('crag_h', 1, 4)):
            for x, y in spots:
                if self.shown[y, x] or (self.shown | self.wall)[y - 1:y + 2, x - 1:x + 2].any():      # 벽이나 물건에 붙은 칸은 그대로 막혀 보인다
                    continue
                for fx, fy in THINGS[name][1]:
                    ox, oy, r = x - fx, y - fy, ((x - PAD) // SW, (y - PAD) // SH)
                    if any(not rest[oy + dy, ox + dx] for dx, dy in THINGS[name][1]) or not self.free(name, ox, oy, r) or name[0] == 't' and self.clash(name, ox, oy) \
                            or name[0] == 'c' and any(self.top[oy + dy, ox + dx] != NONE for dx, dy in THINGS[name][0]):
                        continue
                    if sum(bool(rest[oy + dy, ox + dx] and not self.shown[oy + dy, ox + dx]) for dx, dy in A.FULL[name]) < least:
                        continue
                    if any(abs(a - ox) < room_for and abs(b - oy) < (4 if name[0] == 't' else 3) for n, a, b, _ in self.placed if n[0] == name[0]):
                        continue
                    self.put(name, ox, oy)
                    break
        # 벽에서도 물건에서도 떨어진 막힌 칸이 세 칸 넘게 뭉쳐 남으면 간격을 좁혀 바위를 둔다
        for _ in range(3):
            lab, n = nd.label(rest & ~nd.binary_dilation(self.shown | self.wall, BOX3), BOX3)
            for i in range(1, n + 1):
                bare = np.argwhere(lab == i)
                ways = [(name, int(x) - fx, int(y) - fy) for name in ('crag', 'crag_h') for y, x in bare for fx, fy in THINGS[name][1]] if len(bare) > 3 else []
                ways = [(name, x, y) for name, x, y in ways if all(rest[y + dy, x + dx] for dx, dy in THINGS[name][1]) and self.free(name, x, y, ((x + 1 - PAD) // SW, (y - PAD) // SH))
                        and all(self.top[y + dy, x + dx] == NONE for dx, dy in THINGS[name][0])
                        and not any(abs(a - x) < 4 and abs(b - y) < 2 or abs(a - x) < 2 and abs(b - y) < 3 for m, a, b, _ in self.placed if m[0] == 'c')]
                if ways:
                    self.put(*ways[int(rng.integers(len(ways)))])
        self.seal(rest)
        self.left = rest & ~self.shown
        # 고원 위의 나무
        ys, xs = np.nonzero(self.plain & self.inside)
        up = []
        for i in rng.permutation(len(ys)):
            x, y = int(xs[i]), int(ys[i])
            room = ((x - PAD) // SW, (y - PAD) // SH)
            at = [(y + dy, x + dx) for dx, dy in cells]
            if len(up) < 0.35 * len(self.rooms) and self.fits('tree', x, y, room) and all(self.plain[p] and self.top[p] == NONE for p in at) and all(abs(x - a) + abs(y - b) > 24 for a, b in up):
                self.put('tree', x, y, True)
                up.append((x, y))
        back = shaded & (self.top == NONE)
        self.top[back] = self.shade[back]

    def grass(self):
        """덤불은 절벽 밑과 길가의 지나다니는 칸에, 노란 꽃과 흰 꽃은 풀밭에. 물에는 풀잎·물풀·갈대."""
        rng, h, w, main, top = self.rng, self.h, self.w, self.main, self.top
        plain = (top == NONE) | (self.shade == top)
        open_ = self.go & self.inside & ~self.wall & plain & ~self.dirt & ~self.sand & ~self.sign & ~self.wander & ~self.gates()
        near = nd.binary_dilation(self.wall, np.ones((5, 5), bool))
        cells = [(int(x), int(y)) for y, x in np.argwhere(open_)]
        rng.shuffle(cells)
        bush, flower = [], []
        for x, y in cells:
            b = Q.BUSHES[rng.integers(len(Q.BUSHES))]
            on = [(x + dx, y + dy) for dx, dy in b]
            if near[y, x] and all(open_[j, i] for i, j in on) and len({((i - PAD) // SW, (j - PAD) // SH) for i, j in on}) == 1 and sum(abs(x - i) + 2 * abs(y - j) < 26 for i, j in bush) < 3 \
                    and all(abs(x - i) + 2 * abs(y - j) > 5 for i, j in bush):
                for (dx, dy), k in b.items():
                    top[y + dy, x + dx] = k
                    self.depth[y + dy, x + dx] = self.ground + 2 - dy
                    open_[y + dy, x + dx] = False
                bush.append((x, y))
        for x, y in cells:
            f = Q.YELLOW[rng.integers(2)]
            on = [(x + dx, y + dy) for dx, dy in f]
            if all(open_[j, i] and main[j, i] == 1 and top[j, i] == NONE and self.grass_[j, i] for i, j in on) and all(abs(x - i) + 2 * abs(y - j) > 22 for i, j in flower):
                for (dx, dy), k in f.items():
                    main[y + dy, x + dx] = k
                flower.append((x, y))
        for x, y in cells:
            if open_[y, x] and main[y, x] == 1 and rng.random() < 0.035:
                main[y, x] = Q.WHITE[rng.integers(4)] if rng.random() < 0.45 else Q.PEBBLES[rng.integers(3)]
        free = self.low & self.inside & np.isin(main, Q.WATER) & (top == NONE)
        ys, xs = np.nonzero(free)
        got = []
        for i in rng.permutation(len(ys)):
            x, y = int(xs[i]), int(ys[i])
            for what in (Q.REED, Q.LILY, Q.SEDGE):
                on = [(x + dx, y + dy) for dx, dy in what]
                if all(free[j, k] for k, j in on) and len({((i_ - PAD) // SW, (j - PAD) // SH) for i_, j in on}) == 1 and all(abs(x - a) + abs(y - b) > 6 for a, b in got) and rng.random() < 0.7:
                    for (dx, dy), k in what.items():
                        main[y + dy, x + dx], free[y + dy, x + dx] = k, False
                    got.append((x, y))
                    break

    def reach(self):
        """길과 이어지지 않아 걸어 들어갈 수 없는 칸은 막힌 땅으로 그린다. 인물은 두 칸 너비로 선다."""
        stand = self.go & shift(self.go, 1, 0)
        lab, _ = nd.label(stand)
        size = np.bincount(lab.ravel())
        size[0] = 0
        main = lab == size.argmax()
        return main | shift(main, -1, 0)

    def paint(self):
        self.go = self.reach()
        self.shape()
        self.things()
        self.paths()
        self.grounds()
        self.cliffs()
        self.fill()
        self.grass_ = self.__dict__.pop('grass')        # 풀밭 모양과 같은 이름의 단계를 가른다
        self.grass()
        self.sink_walls()
        return self


A.Painter = Painter


class Tiles(A.Tiles):
    """치브리산길이 빈 번호에 넣은 바위에 이 길의 반 칸 옮긴 물건과 겹친 물건을 더한다."""
    def __init__(self, N, stacks=()):
        base = Q.Tiles(N)
        for k in (*A.HALF.values(), *dict(stacks).values()):
            base.sheet[k] = 0           # 번호표를 지운다
        super().__init__(base, stacks)


A.Tiles = Tiles


def outer_doors(p):
    """다른 장면으로 나가는 방과 변."""
    step = dict(L=(-1, 0), R=(1, 0), U=(0, -1), D=(0, 1))
    return [(r, s) for r, ss in p.rooms.items() for s in ss if (r[0] + step[s][0], r[1] + step[s][1]) not in p.rooms]


Painter.outer = property(outer_doors)


def make(M, O, N, out, wd, seed=SEED):
    lines, p = A.make(M, O, N, out, wd, seed)
    os.makedirs(os.path.join(out, 'water'), exist_ok=True)
    for k, e in M.water_effects(N, WATER_LAYOUT):
        name = '%d_%d' % (WATER_LAYOUT, k)
        Image.fromarray(M.water_source(N, WATER_LAYOUT, N.tiles(TILES), N.comp(COMP), e[9]), 'RGB').save(os.path.join(out, 'water', name + '.png'))
        lines.append('water\t%s\t%s\t%s' % (SCENE, '\t'.join(str(v) for v in e[:9]), name))
    return lines, p


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd)
    return lines, [(SCENE, M.tag(wd[0]), '318·420', '-', '-', '-', '이코느도로(ikon_road.py): t%d c%d 방마다 따로' % (TILES, COMP))]
