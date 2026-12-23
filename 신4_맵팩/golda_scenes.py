"""골다 동굴(J#82·J#110·J#95)을 신4 그림으로 만든다: 안쪽 J#82·J#110 은 신4 골다 동굴(배치 291·401·402) 타일,
동굴 앞 J#95 는 신4 골다산길(RD13000) 타일. 벽·바닥·턱은 cave_scenes, 물웅덩이는 cave_ponds, 바위 기둥은 cave_pillar.
"""
import os

import numpy as np
from scipy import ndimage as nd

import cave_pillar as CR
import cave_ponds as CP
import cave_scenes as CS
from cave_pillar import Pillar
from cave_ponds import Pond
from road_scenes import FLAT, H, NONE, W, drop_small, opened

CAVE, HILL = CS.cave_look(474, (291, 401, 402)), CS.hill_look(487, (293,))
HILL.rock, HILL.stone = 0x1da, 0x1fa      # 풀밭 색에 맞는 이끼 낀 바위
WATER_LAYOUT = 401                      # 물 흐름을 가져오는 배치
# 산길의 굴 입구(배치 293 의 110..113, 4..9): 옆 절벽보다 한 층 높다. 구4 는 굴이 맵 맨 위라 앞면을 한 줄 줄여 테두리까지 보이게 한다
GATE_TOP = ((0x294, 0x295, 0x296, 0x297), (0x2a4, 0x2a5, 0x2a6, 0x2a7))

# 골다산길의 나무는 폭이 좁다. 공용 표의 나머지 칸은 이 타일셋에서 다른 물건이다
TREE = {k: v for k, v in CS.GREEN_TREE.items() if v not in (0x226, 0x236, 0x245, 0x246, 0x255, 0x256, 0x265, 0x266)}

# 산길의 밝은 풀 바닥(4×4 무늬의 첫 타일)과, 짙은 풀 쪽에 얹는 경계(3×3)
TURF, TURF_EDGE, TURF_SEED = 0xc4, 0xd8, 296

# 바깥으로 나가는 굴 어귀의 빛(배치 401 의 110..111, 70..71)
EXIT_LIGHT = {(15, 78): 0x8087, (16, 78): 0x813c, (15, 79): 0x8097, (16, 79): 0x814c}

# 벽과 턱 사이에 낀 막힌 한 칸을 막는 돌: 장식 이름 → 칸
WEDGED = {'cave_J_82': [(11, 18)], 'cave_J_82_12_9': [(109, 20)]}


def plan(ponds=(), pillars=(), bare=(), **kw):
    """bare = 벽이 한 칸 폭으로 남거나 다섯 칸 넘게 곧아서 더 비우는 막힌 칸(돌이 막는다)."""
    p = CS.Plan(things=list(kw.pop('things', ())) + CP.marks(ponds) + CR.marks(pillars), trees=CR.keeps(pillars),
                filler=kw.pop('filler', CS.NATURE), open=CP.opens(ponds) + CR.opens(pillars) + list(bare), **kw)
    p.pillars = pillars
    return p


SCENES = {
    'J#95': (HILL, ((96, 0, 32, 32), ((111, 31), (111, 1))), {(96, 0): CS.Plan(
        trees=[(TREE, 98, 3), (CS.DEAD_TREE, 124, 2)], mouth=(111, 1))}, {}),
    'J#110': (CAVE, ((0, 64, 32, 16), ((15, 79), (15, 65))), {(0, 64): plan([Pond(4, 75, '....', '~~~~', '~~~~', '~~~~')], [Pillar(23, 68, -1, ((21, 70), (21, 71), (22, 71), (22, 72)))],
        bare=((8, 75), (8, 76), (20, 67), (24, 70)), glow=EXIT_LIGHT)}, {}),
    'J#82': (CAVE, None, {
        (0, 16): plan([Pond(20, 25, '..', '~~', '~~...', '.~~~~', ' ~~~~', '  ~~~')]),
        (0, 32): plan(),
        (0, 48): plan(),
        (0, 64): plan(),
        (32, 0): plan([Pond(38, 8, ' ..', ' ~~.', ' ~~~', '.~~~', '~~~~', '~~~~')], [Pillar(48, 5, 1, ((50, 7), (50, 8), (49, 8), (49, 9)))], bare=((40, 7), (41, 7), (41, 8))),
        (32, 16): plan((), [Pillar(43, 19, 1, ((45, 21), (44, 23)))]),
        (32, 64): plan((), [Pillar(48, 69, 1, ((50, 71), (50, 72), (49, 72), (49, 73)))]),
        (64, 0): plan([Pond(72, 9, '    ..', '    ~~', '    ~~.', '....~~~', '~~~~~~~', '~~~~~~~', '.    ..')], [Pillar(85, 5, -1, ((83, 7),))], bare=((71, 14),)),
        (64, 16): plan(),
        (64, 32): plan([Pond(70, 42, ' ...', ' ~~~', '.~~~', '~~~~', '~~~~', '   .')], bare=((74, 42), (74, 43), (74, 44), (74, 45), (74, 46))),
        (64, 48): plan([Pond(88, 59, '....', '~~~~', '~~~~', '~~~~')]),
        (64, 64): plan([Pond(84, 73, '..   ..', '~~   ~~', '~~...~~', '.~~~~~~', ' ~~~~~~', '  ~~~~~', '     .')]),
        (96, 0): plan(bare=((110, 0),)),
        (96, 16): plan([Pond(116, 26, '    ...', '    ~~~', '....~~~', '~~~~~~~', '~~~~~~~', '   .')], bare=((123, 25),)),
        (96, 32): plan(),
        (96, 48): plan([Pond(98, 56, '..', '~~', '~~', '~~.', '~~~..', '~~~~~', ' ~~~~')], [Pillar(117, 50, -1, ((115, 52), (115, 53)))], bare=((103, 60), (103, 61), (114, 48))),
    }, {        # 같은 화면을 쓰는 방 가운데 다르게 그릴 방
        (12, 10): ((0, 48), plan()),
        (11, 10): ((32, 64), plan()),
        (12, 12): ((32, 64), plan([Pond(38, 72, ' ..', ' ~~.', ' ~~~', '.~~~', '~~~~', '~~~~')], bare=((40, 71), (41, 71), (41, 72)))),
        (7, 9): ((64, 16), plan()),
        (13, 10): ((64, 32), plan()),
        (12, 9): ((96, 16), plan()),
    }),
}


def wedge(out, deco):
    path = os.path.join(out, 'deco', deco + '.bin')
    a = np.fromfile(path, '<u2').reshape(H, W, 5)
    for x, y in WEDGED.get(deco, ()):
        assert a[y, x, 2] == 1 and a[y, x, 3] == NONE and a[y, x, 4] == FLAT, ('빈 막힌 칸이 아님', x, y)
        a[y, x, 3] = CAVE.stone
    a.tofile(path)


def gate(out, x, y):
    """입구의 맨 윗줄에 테두리를. x, y = GATES 의 왼쪽 위 칸."""
    path = os.path.join(out, 'deco', 'cave_J_95.bin')
    a = np.fromfile(path, '<u2').reshape(H, W, 5)
    for j, row in enumerate(GATE_TOP):
        for i, k in enumerate(row):
            a[y + j, x + i, 3] = k
    a.tofile(path)


def turf(out, x0, y0, w, h, mouth):
    """입구: 배치 293 처럼 절벽 밑을 따라 밝은 풀을 두르고 가운데는 짙은 풀로 둔다. 흙길과 굴 앞은 짙은 풀."""
    path = os.path.join(out, 'deco', 'cave_J_95.bin')
    a = np.fromfile(path, '<u2').reshape(H, W, 5).astype(int)
    part = a[y0:y0 + h, x0:x0 + w]
    floor, main = part[..., 1], part[..., 2]
    rng = np.random.default_rng(TURF_SEED)
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    wall = main >= 0x8000
    far = nd.distance_transform_edt(np.pad(~wall, 8, mode='edge'))[8:-8, 8:-8]
    rough = nd.gaussian_filter(rng.standard_normal((h, w)), 1.5)
    soil = (floor & ~0x33) == HILL.patch
    door = np.zeros((h, w), bool)
    door[mouth[1] - y0:mouth[1] - y0 + 9, mouth[0] - x0:mouth[0] - x0 + 2] = True
    door[mouth[1] - y0 + 5:mouth[1] - y0 + 9] |= nd.binary_dilation(door, np.ones((1, 3), bool))[mouth[1] - y0 + 5:mouth[1] - y0 + 9] & (rough[mouth[1] - y0 + 5:mouth[1] - y0 + 9] > 0)
    must = (nd.binary_dilation(soil, np.ones((3, 3), bool)) | door) & ~wall
    dark = (far + rough / rough.std() * 0.9 >= 3) & ~wall | must
    dark = opened(drop_small(opened(dark, 2, 3) | opened(dark, 3, 2), 12), 2, 2) & ~wall | must
    dark = ~drop_small(~dark & ~wall, 6) & ~wall        # 외딴 작은 풀 조각
    light = ~dark & ~wall
    n, e, s, west = (np.roll(np.pad(light, 1), d, (0, 1))[1:-1, 1:-1] for d in ((1, 0), (0, -1), (-1, 0), (0, 1)))
    edge = TURF_EDGE + np.where(n, 0, np.where(s, 32, 16)) + np.where(west, 0, np.where(e, 2, 1))
    main[np.isin(main, list(CS.TUFT.values()))] = 1
    on = dark & (main == 1) & (n | e | s | west)
    main[on] = edge[on]
    under = wall & nd.binary_dilation(light, np.ones((3, 3), bool)) & (floor & ~0x33 == HILL.base)     # 테두리 돌 틈으로 비치는 바닥
    floor[light | under] = (TURF + phase)[light | under]
    a.astype('<u2').tofile(path)


def build(M, O, N, out, recs):
    lines, report = CS.build(M, O, N, out, recs, SCENES, '골다 동굴(golda_scenes.py)')
    for name, _ in recs:
        look, _, plans, rooms = SCENES[name]
        deco = 'cave_' + name.replace('#', '_')
        if name == 'J#95':
            gate(out, 110, 0)
            turf(out, 96, 0, 32, 32, (111, 1))
            continue
        for tail, own in [('', plans)] + [('_%d_%d' % r, {**plans, at: p}) for r, (at, p) in rooms.items()]:
            CR.draw(N, look, out, deco + tail, [c for p in own.values() for c in p.pillars])
            CP.draw(N, look, out, deco + tail)
            wedge(out, deco + tail)
        lines += CP.water(M, N, look, out, name, WATER_LAYOUT)
    return lines, report
