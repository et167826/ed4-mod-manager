"""베네키아도로(J#67)를 신4 성녀의 길(배치 269, 타일셋 58·합성표 154) 그림으로 짠다.

구4 화면은 뉴보른–기아 왕도도로와 같은 것을 나눠 쓰고, 신4 타일셋 58 은 268 과 절벽·돌길·물건의 번호가 같다.
그래서 alte_road.py 의 규칙을 따로 읽어 들여 이 길의 값으로 바꿔 쓴다: 장면, 타일셋, 빈 번호, 석비 자리, 적이 서는 칸.
  - 갈 수 있는 칸: 금빛 풀밭과 돌길, 짙은 키 큰 풀
  - 막힌 칸: 흰 바위 고원. 위에 한 층 더 있고 바위기둥이 드문드문 선다
"""
import importlib.util
import os

import numpy as np

SCENE, TILES, COMP, SEED = 'J#67', 58, 154, 202

_spec = importlib.util.spec_from_file_location('benekia_base', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'alte_road.py'))
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)

A.SCENE, A.TILES, A.COMP, A.SEED = SCENE, TILES, COMP, SEED
A.ENEMIES = ()
A.SIGNS = {(6, 13): (17, 10)}

# 반 칸 옮긴 물건과 겹친 물건을 넣을 빈 번호
SPARE = range(0x300, 0x400)


def renumber():
    """THINGS 의 반 칸 옮긴 물건을 이 타일셋의 빈 번호로 고친다."""
    pairs = sorted({p for t in A.HALVES.values() for p in t.values()})
    A.HALF = dict(zip(pairs, SPARE))
    for name in A.HALVES:
        _, foot, soft = A.THINGS[name + '_h']
        A.THINGS[name + '_h'] = {at: A.HALF[p] for at, p in A.HALVES[name].items()}, foot, soft
    A.STACK = SPARE[len(pairs):]


renumber()
THINGS, NONE, K, Tiles, make = A.THINGS, A.NONE, A.K, A.Tiles, A.make

# 낮은 고원이 앉는 자리에서는 고원과 나무가 든 묶음만 번갈아 쓴다: 신4 의 바위기둥은 고원 위에 주로 서고 풀밭에는 드물다
A.MIDDLE = {q: [[g for g in spot if any(p[0][:4] == 'tree' for p in g)] or spot if i in A.KNOLL.get(q, {}) else spot for i, spot in enumerate(spots)]
            for q, spots in A.MIDDLE.items()}
A.MIDDLE[7][1], A.MIDDLE[7][3] = A.MIDDLE[7][1][:1], A.MIDDLE[7][3][1:]       # 앞뒤 두 줄의 나무가 한 줄기로 겹쳐 보이지 않게 비켜 세운다
A.MIDDLE[14][0], A.MIDDLE[14][3] = A.MIDDLE[14][0][:1], A.MIDDLE[14][3][1:]


class Shape(A.Shape):
    """고원을 더 오래 고쳐 가며 앉혀, 덮이지 않은 막힌 칸을 줄인다."""
    def __init__(self, no, free, shut, mood, want, *rest):
        super().__init__(no, free, shut, mood, want * WANT, *rest)

    def run(self, t, rng, tries, spots):
        return super().run(t, rng, tries * MORE, spots)


WANT, MORE = 1.5, 3


def wiggle(stone, room, rng):
    """돌길의 곧은 가장자리(다섯 칸부터)를 두세 칸씩 물리거나 내민다. room = 돌길이 깔릴 수 있는 칸."""
    for _ in range(12):
        cuts = 0
        for turn in (False, True):
            s, r = (stone.T, room.T) if turn else (stone, room)      # 뷰라서 고치면 그대로 stone 에 남는다
            for d in (-1, 1):
                edge = s & ~A.shift(s, 0, d)
                for y in np.nonzero(edge.any(1))[0]:
                    e = np.flatnonzero(np.diff(np.r_[0, edge[y].astype(int), 0]))
                    for a, b in zip(e[::2], e[1::2]):
                        if b - a < 5 or not 3 < y < s.shape[0] - 4:
                            continue
                        n = int(rng.integers(2, 4))
                        x = int(rng.integers(a + 1, b - n))
                        out, back = np.s_[y + d, x:x + n], np.s_[y, x:x + n]
                        if r[out].all() and (rng.random() < .6 or not s[y - 3 * d, x:x + n].all() or not s[y - 2 * d, x:x + n].all()):
                            s[out] = True
                        elif s[y - d, x:x + n].all() and s[y - 2 * d, x:x + n].all():
                            s[back] = False
                        else:
                            continue
                        cuts += 1
        if not cuts:
            break
    return stone


def joined(stone, path, room, bare):
    """좁은 길목에서 끊긴 돌길을 잇는다: path 의 칸마다 두 칸 네모를 되도록 갈 수 있는 칸 room 에, 모자라면 빈 막힌 칸 bare 까지 써서 깐다."""
    out = stone.copy()
    for y, x in zip(*np.nonzero(path & ~A.R.opened(stone, 2, 2))):
        spots = [np.s_[y - j:y - j + 2, x - i:x - i + 2] for j in (0, 1) for i in (0, 1)]
        spots = [(int(room[b].sum()), int(stone[b].sum()), -n, b) for n, b in enumerate(spots) if bare[b].all()]
        if spots:
            out[max(spots, key=lambda p: p[:3])[3]] = True
    return out


class Painter(A.Painter):
    def paths(self):
        super().paths()
        bare = (self.main == 1) & ~self.wall
        s = self.stone & (A.R.opened(self.stone, 3, 3) | A.nd.binary_dilation(self.path, A.BOX3))        # 두 칸 폭으로 삐져나온 토막은 지운다
        s = wiggle(s, self.roomy & A.nd.binary_dilation(s), self.rng)
        s = joined(s, self.path, self.roomy, bare)
        self.stone = A.R.drop_small(A.R.opened(s, 2, 2) & (self.main == 1), 14)


A.Shape, A.Painter = Shape, Painter


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd, SEED)
    return lines, [(SCENE, M.tag(wd[0]), '269', '-', '-', '-', '베네키아도로(benekia_road.py): t%d c%d 방마다 따로' % (TILES, COMP))]
