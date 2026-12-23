"""시프가도(J#44)를 신4 시프가도(배치 229·230·458, 타일셋 398·합성표 399) 그림으로 짠다.

구4 화면은 뉴보른–기아·베네키아도로와 같은 것을 나눠 쓰고, 신4 타일셋 398 은 268 과 절벽·돌길·키 큰 풀·바위기둥의 번호가 같다.
그래서 benekia_road.py 의 규칙을 따로 읽어 들여 이 길의 값으로 바꿔 쓴다: 장면, 타일셋, 나무 그림, 빈 번호.
  - 갈 수 있는 칸: 풀밭과 노란 돌길, 짙은 키 큰 풀
  - 막힌 칸: 흰 바위 고원. 풀밭에는 나무가 서고 바위기둥은 고원 위에 선다
타일셋 398 은 필딘–보른 왕도도로와 함께 쓰므로 king_road.py 가 빈 번호에 넣은 그림도 그대로 담는다(PARTS 에서 king_road 뒤).
"""
import importlib.util
import os

import numpy as np

import king_road

SCENE, TILES, COMP, SEED = 'J#44', 398, 399, 142

_spec = importlib.util.spec_from_file_location('sipga_base', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'benekia_road.py'))
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)
A = B.A

A.SCENE, A.TILES, A.COMP, A.SEED = SCENE, TILES, COMP, SEED
A.ENEMIES = ((115, 24), (56, 7))        # 의뢰의 적이 서는 칸
A.SIGNS = {(12, 7): (20, 10)}           # 갈림길 이정표

# 나무: 칸 (dx, dy) → 타일. dy 0 = 막힌 맨 아랫줄(뿌리 윗줄). 배치 229·230·458 에 선 것과 칸마다 같다
TREE = {**{(i, -5): 0x10b + i for i in range(4)},
        **{(i - 1, j - 5): 0x10a + 16 * j + i for j in range(1, 5) for i in range(6)},
        **{(i, 0): 0x4c + i for i in range(4)}, **{(i, 1): 0x5c + i for i in range(4)}}
A.TREE = TREE
A.THINGS['tree'] = (TREE, *A.THINGS['tree'][1:])
A.HALVES['tree'] = A.half(TREE)

# 반 칸 옮긴 물건과 겹친 물건을 넣을 빈 번호: 그림도 없고 합성표도 쓰지 않는 것. king_road 가 쓰는 0x3f0~ 은 뺀다
B.SPARE = [k for a, b in ((0x15a, 0x174), (0x17a, 0x184), (0x18a, 0x1a4), (0x1aa, 0x1b4), (0x1ba, 0x1c4), (0x1ca, 0x1d4), (0x1da, 0x1e4), (0x1ea, 0x200),
                          (0x80, 0x8a), (0xb2, 0xbd), (0x396, 0x3a0), (0x3d6, 0x3e0), (0x3e6, 0x3f0)) for k in range(a, b)]
B.renumber()
THINGS, NONE, K, make = A.THINGS, A.NONE, A.K, A.make


# 신4 풀밭에는 바위기둥이 없다: 길 가운데의 자리는 나무를 두 번에 바위 한 번꼴로 고른다
def greener(spot):
    wood = [g for g in spot if any(p[0][:4] == 'tree' for p in g)]
    bare = [g for g in spot if g not in wood]
    return (wood * 2)[:max(2, len(wood))] + bare[:1] if wood else spot


A.MIDDLE = {q: [greener(spot) for spot in spots] for q, spots in A.MIDDLE.items()}
for q, i in ((3, 3), (7, 4), (2, 1)):      # 옆 자리의 나무와 줄기나 잎이 겹치지 않게 바위로
    A.MIDDLE[q][i] = A.MIDDLE[q][i][-1:]
B.WANT = 1.5            # 고원이 막힌 칸을 덮으려는 정도


def longest(s):
    """영역 s 의 가장 긴 곧은 가장자리."""
    best = 0
    for d in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        e = s & ~A.shift(s, *d)
        e = np.pad(e.T if d[0] else e, ((0, 0), (1, 1))).ravel()
        cut = np.flatnonzero(~e)
        best = max(best, int(np.diff(cut).max()) - 1)
    return best


CROWN = {(dx, dy) for dx, dy in TREE if dy < 0}


class Painter(B.Painter):
    def paths(self):
        """모서리로만 맞닿은 돌길은 옆 칸을 채워 잇고, 여섯 칸 넘게 곧은 가장자리는 없어질 때까지 다듬는다."""
        super().paths()
        room = self.roomy & (self.main == 1)
        for _ in range(30):
            self.touch(self.stone, room)
            if longest(self.stone & self.inside) < 6:
                break
            s = B.wiggle(self.stone.copy(), room & A.nd.binary_dilation(self.stone), self.rng) | self.path & room
            s = A.R.opened(s, 2, 2) & room | self.stone & ~room
            if A.nd.label(s, A.BOX3)[1] <= A.nd.label(self.stone, A.BOX3)[1]:
                self.stone = s

    @staticmethod
    def touch(s, room):
        for y, x in np.argwhere((s[:-1, :-1] == s[1:, 1:]) & (s[:-1, 1:] == s[1:, :-1]) & (s[:-1, :-1] != s[:-1, 1:])):
            if y < 1 or x < 1 or s[y:y + 2, x:x + 2].sum() != 2:
                continue
            boxes = [np.s_[y + j:y + j + 2, x + i:x + i + 2] for j, i in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1))]
            for b in boxes:
                if (room | s)[b].all():
                    s[b] = True
                    break

    def fill(self):
        """길가의 막힌 칸에는 나무부터 심고 남은 자리를 바위기둥으로 막는다. 방마다 여러 차례로 심어 보고 막힌 칸을 많이 가리고 돌길은 덜 가리는 것을 쓴다."""
        rest, (cells, foot, soft) = ~self.go & ~self.wall & self.inside, THINGS['tree']
        for room in sorted(self.rooms):
            rx, ry = self.at(room)
            old = [(a, b) for n, a, b, _ in self.placed if n[:4] == 'tree' and rx <= a + 1 < rx + A.SW and ry <= b < ry + A.SH]
            spots = [(rx + int(x) - 1, ry + int(y)) for y, x in np.argwhere(rest[ry:ry + A.SH, rx:rx + A.SW])]
            spots = [p for p in spots if self.plantable(*p, room, rest)]
            best = ()
            for _ in range(TRIES if spots else 0):
                got = []
                for i in self.rng.permutation(len(spots)):
                    x, y = spots[i]
                    if not any(abs(a - x) < 5 and abs(b - y) < 4 or abs(a - x) < 3 and abs(b - y) < 6 or self.halved((a, b), (x, y)) for a, b in old + got):
                        got.append((x, y))
                seen = {(y + dy, x + dx) for x, y in got for dx, dy in A.FULL['tree']}
                score = sum(bool(rest[p] and not self.shown[p]) for p in seen) - 1.5 * sum(bool(self.path[y + dy, x + dx]) for x, y in got for dx, dy in cells if dy < 0)
                if not best or score > best[0]:
                    best = score, got
            for x, y in sorted(best[1] if best else (), key=lambda p: p[1]):
                at = [(y + dy, x + dx) for dx, dy in cells if (dx, dy) not in soft and self.top[y + dy, x + dx] != NONE]
                if not (all(y < self.back[p] for p in at) or all(y > self.front[p] for p in at)):
                    continue
                for dx, dy in cells:
                    if dy >= 0 and self.main[y + dy, x + dx] in (0x38, 0x48, 0x58):
                        self.main[y + dy, x + dx] = 1
                self.put('tree', x, y)
        super().fill()

    def grass(self):
        """네모반듯한 풀 덩이는 윗줄과 아랫줄의 한쪽 끝을 깎는다. 두 줄짜리는 깎으면 한 줄만 남아 밑이 잘리므로 폭을 줄인다."""
        super().grass()
        kinds = [A.C | k for row in A.TUFT for k in row]
        lab, _ = A.nd.label(np.isin(self.main, kinds))
        for i, (ys, xs) in enumerate(A.nd.find_objects(lab), 1):
            q = lab[ys, xs] == i
            h, w = q.shape
            if not q.all() or w < 4:
                continue
            if h < 3:
                q[:, 4:] = False
            for y in (0, h - 1) if h > 2 else ():
                n = int(self.rng.integers(1, max(2, w // 2 - 1) + 1))
                q[y, :n] &= self.rng.random() < .5
                if q[y, 0]:
                    q[y, w - n:] = False
            q = np.pad(q, 1)
            up, down, left, right = (A.shift(q, *d) for d in ((0, -1), (0, 1), (-1, 0), (1, 0)))
            box = self.main[ys, xs]
            for y, x in np.ndindex(h, w):
                p = y + 1, x + 1
                box[y, x] = A.C | A.TUFT[0 if not up[p] else 2 if not down[p] else 1][0 if not left[p] else 2 if not right[p] else 1] if q[p] else 1

    def halved(self, p, q):
        """앞뒤 두 나무의 잎이 한 칸에 겹쳐, 그 사이에 선 인물이 한쪽 칸만 가려지는가."""
        if abs(p[0] - q[0]) > 5 or abs(p[1] - q[1]) > 4 or p[1] == q[1]:
            return False
        (a, b), (x, y) = sorted((p, q), key=lambda t: t[1])
        back = {(a + dx, b + dy) for dx, dy in CROWN}
        front = {(x + dx, y + dy) for dx, dy in CROWN}
        for i, j in back & front:
            for n in (i - 1, i + 1):
                if (n, j) in back and (n, j) not in front:
                    if any(self.go[k, min(i, n):min(i, n) + 2].all() for k in range(max(b, j), min(y, j + 4))):
                        return True
        return False

    def plantable(self, x, y, room, rest):
        """왼쪽 뿌리 칸이 (x, y) 인 나무가 설 수 있는가."""
        cells, foot, soft = THINGS['tree']
        hard = [(y + dy, x + dx) for dx, dy in cells if (dx, dy) not in soft]
        return (self.fits('tree', x, y, room) and not self.on_sign('tree', x, y) and all(rest[y + dy, x + dx] for dx, dy in foot)
                and not any(self.over[p] or self.top[p] != NONE and self.front[p] < 0 for p in hard)
                and not any(y >= b and a <= p[1] <= a + 1 and b - 3 <= p[0] <= b for a, b in self.bodies for p in hard)
                and all(not self.wall[y + dy, x + dx] and self.main[y + dy, x + dx] in (1, 0x38, 0x48, 0x58) for dx, dy in (*soft, *foot)))


TRIES = 51              # 방마다 나무를 심어 보는 횟수
A.Painter = Painter


class Tiles(A.Tiles):
    def __init__(self, N, stacks=()):
        super().__init__(king_road.Tiles(N), stacks)


A.Tiles = Tiles


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd, SEED)
    return lines, [(SCENE, M.tag(wd[0]), '229·230·458', '-', '-', '-', '시프가도(sipga_road.py): t%d c%d 방마다 따로' % (TILES, COMP))]
