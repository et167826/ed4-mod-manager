"""바로아은광산 앞마당(J#124)을 신4 부호의 길 끝의 은광산 앞마당(RD19000, 배치 304, 타일셋 461·합성표 156) 그림으로 만든다.

구4 맵이 대계곡 굴 앞(J#93)과 같아 땅 모양·모랫길·풀밭은 great_valley.py 의 gate 를 이 배치의 값으로 불러 쓴다.
굴 입구에는 배치 304 의 나무 갱문을 달고, 막힌 자리에는 그 앞마당의 상자·나무통·광차·작업대와 마른 나무를 놓는다.
걷는 판정·높이는 구4 그대로다. 구4 에서 밟고 올라서는 낮은 바위 자리에는 윗면이 평평한 상자와 통을 놓는다.
"""
import os

import numpy as np

import cave_scenes as CS
import road_scenes as R
import silver_road as S

SCENE = 'J#124'
TILES, COMP, SHEET = 461, 156, 921
SEED = 1
V = S.own('great_valley')                       # 이 장면만의 사본
AREA, DOORS = (32, 0, 32, 32), ((32, 23), (47, 1))      # 왼쪽 출구, 갱문

LOOK = CS.hill_look(SHEET, (304,))
LOOK.rock, LOOK.stone, LOOK.pebbles = 0xdb, 0xfb, (1,)
# 갱문(배치 304 의 103..110, 6..10): 가운데 네 칸은 GATES 로, 양옆의 버팀목은 WINGS 로
CS.GATES[SHEET] = ((0x2a3, 0x2a4, 0x2a5, 0x2a6), (0x2b3, 0x2b4, 0x2b5, 0x2b6), (0x2c3, 0x114, 0x114, 0x2c6), (0x2d3, 0x124, 0x124, 0x2d6), (0x2e3, None, None, 0x2e6))
WINGS = {(-4, 0): 0x2a0, (-3, 0): 0x2a1, **{(-2, j): 0x2a2 + 16 * j for j in range(5)}, **{(3, j): 0x2a7 + 16 * j for j in range(5)}}
CRATE, BARREL, CART = (CS.block(k, w, h) for k, w, h in ((0x13e, 2, 2), (0x10e, 2, 3), (0x15d, 3, 3)))
BENCH = {**CS.block(0x14b, 1, 4), **CS.block(0x10b, 2, 4, 1)}
STONE = {(0, 0): 2}                                     # 앞마당에 놓인 옅은 색 돌
# 길목의 말뚝 울타리(배치 304 의 앞마당 어귀): (폭, 왼쪽 칸, 줄). 절벽 끝에 이어 세워 길만 틔운다
FENCES = ((2, 34, 17), (5, 44, 17))
STEPS = ((CRATE, 43, 11), (BARREL, 37, 25), (CRATE, 40, 26), (CRATE, 52, 25))     # 밟고 올라서는 물건: 뒤에 선 인물만 가리고, 올라선 인물은 가리지 않는다
# 물건: (그림, 밑줄의 왼쪽 칸, 밑줄). 맵 칸
THINGS = STEPS + ((CART, 49, 14), (CART, 55, 28), (BENCH, 58, 12), (STONE, 34, 19), *((S.fence(w), x, y) for w, x, y in FENCES))
YARD = [(x, y) for xs, ys in ((range(45, 52), (13, 14)), (range(44, 49), range(15, 19)), (range(58, 61), range(9, 14)),
                              (range(34, 36), range(15, 21)), (range(55, 59), (27, 28))) for x in xs for y in ys]

V.GATE, V.HILL, V.AREA, V.DOORS, V.DEAD, V.BARE = SCENE, LOOK, AREA, DOORS, ((35, 12),), ()
V.MOUTH = {SCENE: (LOOK, (AREA, DOORS), {AREA[:2]: CS.Plan(THINGS, mouth=DOORS[1], open=YARD)}, {})}


class Sheet:
    """N 과 같되 SHEET 를 타일셋 TILES 로 내준다. 갱문 위 테두리에 붙은 풀은 고원의 흙으로 바꾼다."""
    def __init__(self, N):
        self.N = N

    def tiles(self, s):
        if s != SHEET:
            return self.N.tiles(s)
        t = self.N.tiles(TILES).copy()
        for i in range(8):
            lintel, soil = t[0x2a0 + i], t[0x110 + i % 4]
            c = lintel[..., :3].astype(int)
            leaf = (c[..., 1] >= c[..., 0]) & (np.arange(16)[:, None] < 6)
            lintel[leaf] = soil[leaf]
        return t

    def map(self, s):
        return self.N.map(TILES if s == SHEET else s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def ground(a, M, O, wd):
    """풀밭과 모랫길을 실버산길과 같은 규칙으로 다시 깐다."""
    x0, y0, w, h = AREA
    box = np.s_[y0:y0 + h, x0:x0 + w]
    pics = [a[box][..., k].astype(int) for k in range(1, 5)]
    rec = O.rec(wd[0])
    go = np.zeros((h, w), bool)
    for x, y, _ in CS.screens((AREA, DOORS), R.Walk(rec, O.rec(wd[3])), rec, None)[0][4]:
        go[y - y0, x - x0:x - x0 + 2] = True
    main = pics[1]
    wall = main >= CS.C
    plain = np.zeros((h, w), bool)
    plain[:7, 13:19] = True                     # 갱문 안과 앞은 맨흙
    S.Q.meadow(pics, dict(go=go, wall=wall, plain=plain), np.zeros((h, w), bool), np.random.default_rng([304, SEED]))
    top = pics[2]
    for n, (y, x) in enumerate(np.argwhere(top == LOOK.stone)):
        top[y, x] = (0xfb, 0xfc)[n % 2]
    for k in range(4):
        a[box][..., k + 1] = pics[k]


def build(M, O, N, out, wd):
    lines, _ = V.gate(M, O, Sheet(N), out, wd)
    deco = 'cave_' + SCENE.replace('#', '_')
    path = os.path.join(out, 'deco', deco + '.bin')
    a = np.fromfile(path, '<u2').reshape(R.H, R.W, 5)
    for (dx, dy), k in WINGS.items():
        a[DOORS[1][1] + dy, DOORS[1][0] + dx, 3] = k
    for cells, x, y in STEPS:
        for dx, dy in cells:
            if a[y + dy, x + dx, 4] != R.FLAT:
                a[y + dy, x + dx, 4] = 7
    ground(a, M, O, wd)
    a.tofile(path)
    return lines, [(SCENE, M.tag(wd[0]), '304', '-', '-', '-', '바로아은광산(silver_mine.py): t%d(%d) c%d %s' % (SHEET, TILES, COMP, deco))]
