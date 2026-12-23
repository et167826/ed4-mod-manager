"""신4 동굴의 바위 기둥: 좁은 어둠이 앞으로 나와 끝나는 곳의 밑동 둘레에 돌더미가 쌓인 모습(배치 291·401·402 의 기둥과 같은 타일).

앞면은 y+1..y+4 줄. 돌더미까지 모두 막힌 칸이어야 한다.
쓰는 차례는 cave_ponds 와 같다: Plan(things=marks(..), trees=keeps(..), open=opens(..)) 로 짓고 build 뒤에 draw.
"""
import os

import numpy as np

from cave_ponds import comp_index
from road_scenes import FLAT, H, KEEP_OLD, NONE, W

C = 0x8000
MARK = 0xca
# (바깥으로 몇 칸, 테두리 아랫줄에서 몇 줄) → 타일(겹치면 밑에서 위로). 0 = 앞면 끝 열, 1·2 = 돌더미
LEFT = {
    (1, -2): (0x20,), (1, -1): (1, 0x1b), (0, -1): (0x16, 0x23), (1, 0): (0x38, 0x2b), (0, 0): (0x30,),
    (1, 1): (0x48, 0x3b), (0, 1): (0x40,), (2, 2): (0x4a,), (1, 2): (0x48, 0x4b), (0, 2): (0x50,),
    (2, 3): (0x5a,), (1, 3): (0x5b,), (0, 3): (0x60,), (1, 4): (0x6b,), (0, 4): (1, 0x6c),
}
RIGHT = {
    (1, -2): (0x22,), (1, -1): (0x1e,), (0, -1): (0x16, 0x24), (1, 0): (1, 0x2e), (0, 0): (0x32,),
    (1, 1): (1, 0x3e), (0, 1): (0x42,), (2, 2): (0x4f,), (1, 2): (1, 0x4e), (0, 2): (0x52,),
    (2, 3): (0x5f,), (1, 3): (0x5e,), (0, 3): (0x62,), (1, 4): (0x6e,), (0, 4): (1, 0x6d),
}
OVER = {(0, 2): 0x7a, (0, 3): 0x8a}      # 왼쪽 밑동에 얹히는 위 타일


class Pillar:
    """side = -1 왼쪽 밑동, 1 오른쪽 밑동. x = 그쪽 앞면 끝 열, y = 어둠 테두리의 맨 아랫줄.
    free = 돌더미 칸 가운데 벽도 턱도 아니어서 돌이 들어설 수 있는 칸들(표시해 둔다)."""
    def __init__(s, x, y, side, free=()):
        s.x, s.y, s.side, s.free = x, y, side, free
        s.cells = {(x + side * i, y + j): ks for (i, j), ks in (LEFT if side < 0 else RIGHT).items()}
        s.rubble = [(x + side * i, y + j) for i, j in LEFT if i and j > -2]
        s.gap = [(x + 2 * side, y + j) for j in range(-3, 2) if y + j >= y // 16 * 16]       # 기둥 옆이 이웃 벽과 떨어져 보이게
        s.foot = [(x, y + 1), (x - side, y + 1)]                    # 어둠은 y 줄에서 끝난다
        s.dark = [(x + side * i, y + j) for i, j in ((0, 0), (-1, 0), (0, -1), (-1, -1), (1, -2), (0, -2), (1, -3), (0, -3)) if y + j >= y // 16 * 16]


def marks(pillars):
    return [({(0, 0): MARK}, x, y) for p in pillars for x, y in p.free]


def keeps(pillars):
    """어둠이 깎이지 않게 붙들 칸(Plan.trees 꼴, 그리는 것은 없음)."""
    return [({(0, 0): NONE}, x, y) for p in pillars for x, y in p.dark]


def opens(pillars):
    return [c for p in pillars for c in p.rubble + p.gap + p.foot]


def draw(N, look, out, deco, pillars):
    path = os.path.join(out, 'deco', deco + '.bin')
    a = np.fromfile(path, '<u2').reshape(H, W, 5).astype(int)
    find = comp_index(N.comp(look.comp))
    for p in pillars:
        for (x, y), ks in p.cells.items():
            c = a[y, x]
            assert c[2] != KEEP_OLD and c[4] == FLAT, ('갈 수 있는 칸에 기둥', x, y)
            assert (x, y) not in p.rubble or c[3] in (MARK, NONE) or c[2] != 1, ('다른 물건과 겹침', x, y, hex(int(c[3])))
            c[2] = ks[0] if len(ks) == 1 else C | find[ks]
            c[3] = NONE
        a[p.y - 2, p.x, 2] = 0x16           # 돌더미 자리를 비우느라 생긴 안쪽 모서리의 돌을 지운다
        if p.side < 0:
            for (i, j), k in OVER.items():
                a[p.y + j, p.x + i, 3] = k
    a.astype('<u2').tofile(path)
