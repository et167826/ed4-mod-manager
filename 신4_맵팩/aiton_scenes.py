"""아이톤 동굴(J#185·J#194·J#179)을 신4 그림으로 만든다: 동굴 앞 골짜기 J#185 는 신4 아이톤산길(RD35000), 안쪽 J#194·J#179 는
신4 아이톤 동굴(배치 305·397) 타일.

벽·턱·물건은 cave_scenes 의 규칙 그대로이고, 아이톤에만 있는 것을 그 결과 위에 그린다.
  - 진흙 단: 한 단 낮은 바닥은 모두 진흙(배치 397 처럼 진흙은 늘 턱 아래에 있다)
  - 구덩이: Den.pits 에 적은 막힌 칸. 테두리는 배치 305·397 의 구덩이와 같은 타일
  - 산길의 풀: 절벽 밑을 따라 풀, 가운데는 흙(배치 314)
"""
import numpy as np
from scipy import ndimage as nd

import cave_ponds
import cave_scenes as CS
from road_scenes import NONE, drop_small, opened, pad, shift

C = 0x8000
CAVE = CS.cave_look(485, (305, 397))
MIRE = 397                                  # 진흙이 움직이는 배치
HILL = CS.hill_look(465, (314,))
HILL.rock, HILL.stone = 0xdb, 0xfb          # 이 타일셋에서 절벽과 색이 맞는 바위(다른 산길의 0x177 은 흙과 같은 색)
TREE = {(x, y - 5): 16 * y + 0xc + x for y in range(6) for x in range(4) if (x, y) not in ((0, 0), (3, 5))}    # 마른 나무(배치 314). 왼쪽 위 칸은 뒤의 막힌 칸에 돌이 놓이게 비운다
GRASS, TURF_EDGE = 0xc4, 0xd8               # 산길의 풀 바닥, 풀에 둘러싸인 흙의 테두리(3×3)


class Den(CS.Plan):
    """pits = 구덩이마다 {줄: (왼쪽 칸, 오른쪽 칸)}. 모두 막힌 칸이어야 하고 앞뒤 줄까지 바닥 높이가 같아야 한다.
    rubble = 돌 대신 납작한 돌무더기를 까는 막힌 칸(이벤트 인물이 반쯤 걸쳐 서는 자리). brink = 곧은 절벽 끝에 얹는 돌."""
    def __init__(s, *things, pits=(), rubble=(), brink=(), **kw):
        rows = [({(i, 0): CAVE.stone for i in range(b - a + 1)}, a, y) for pit in pits for y, (a, b) in pit.items()]
        super().__init__(list(things) + rows, **kw)
        s.rubble, s.brink = rubble, brink
        s.pits = {(x, y) for pit in pits for y, (a, b) in pit.items() for x in range(a, b + 1)}


def den(*things, **kw):
    return Den(*things, filler=CS.NATURE, **kw)


CHASM_W = {54: (104, 105), 55: (103, 106), 56: (104, 106)}
CHASM_E = {54: (110, 111), 55: (109, 111), 56: (109, 110), 57: (109, 110)}
HOLE_64_16 = {23: (87, 88), 24: (87, 89), 25: (87, 89), 26: (88, 89)}
HOLE_96_32_W = {39: (102, 103), 40: (100, 104), 41: (100, 103)}
HOLE_96_32_E = {y: (118, 119) for y in range(40, 44)}
SCENES = {
    'J#185': (HILL, ((96, 0, 32, 32), ((111, 31), (111, 1))), {(96, 0): Den(
        (TREE, 108, 16), trees=[(TREE, 124, 10)], mouth=(111, 1), open=[(x, y) for x in (108, 109) for y in (15, 16)],
        brink=[(96, 8), (96, 12)])}, {}),
    'J#194': (CAVE, ((0, 32, 32, 48), ((15, 79), (15, 33))), {(0, 32): den(
        pits=[{45: (4, 7), 46: (4, 7), 47: (4, 6)}, {46: (23, 25), 47: (23, 25), 48: (23, 25)}],
        glow={(15, 78): C | 0x87, (16, 78): C | 0x13c, (15, 79): C | 0x97, (16, 79): C | 0x14c})}, {}),
    'J#179': (CAVE, None, {
        (0, 0): den(), (32, 0): den(), (96, 0): den(),
        (0, 16): den(open=[(6, 16), (7, 16)], pits=[{25: (20, 21), 26: (19, 21)}]),
        (32, 16): den(),
        (64, 16): den(pits=[HOLE_64_16]),
        (96, 16): den(),
        (0, 32): den(), (32, 32): den(), (64, 32): den(),
        (96, 32): den(pits=[HOLE_96_32_W, HOLE_96_32_E]),
        (32, 48): den(shutter=True),
        (96, 48): den(pits=[CHASM_W, CHASM_E]),
        (0, 64): den(), (32, 64): den(),
    }, {        # 같은 화면을 쓰는 방마다 다르게
        (8, 6): ((0, 0), den(shutter=True)),
        (10, 10): ((0, 32), den()),
        (12, 8): ((0, 64), den(shutter=True)),
        (9, 6): ((32, 0), den()),
        (7, 7): ((32, 32), den()),
        (9, 10): ((32, 64), den(rubble=[(46, 72)])),
        (10, 9): ((64, 16), den()),
        (10, 6): ((64, 32), den(open=[(87, 33), (88, 33)], rubble=[(87, 37), (88, 37)])),
        (8, 7): ((64, 32), den(shutter=True)),
        (11, 8): ((96, 0), den()),
        (10, 7): ((96, 16), den()),
        (10, 8): ((96, 48), den(pits=[CHASM_W])),
    }),
}


def around(a):
    return [shift(a, *d) for d in ((0, -1), (1, 0), (0, 1), (-1, 0), (-1, -1), (1, -1), (1, 1), (-1, 1))]


PLAIN = (1, *CAVE.pebbles)
SOAKED = {CS.DRY: 0xa6, 0xb5: C | 0x79, 0xb7: C | 0x7b, 0x105: C | 0x170, 0x106: C | 0x180, 0x107: C | 0x170}     # 진흙 위의 턱 그늘·잔돌
FOOT = {C | 0x60 + i: 0x70 + i for i in range(5)} | {C | 0x5c: 0x6c, C | 0x5e: 0x6d}       # 앞면 맨 아랫줄: 합성 칸 → 앞면 타일
SHORE = {0x69: (C | 0x48, 0x56), 0x47: (C | 0x17, 0xa9), 0x45: (C | 0x18, 0xa8)}      # 턱의 뒤쪽 테두리 → 뒤가 진흙인 것 (칸, 위)


def mud(main, top, deck, wall, hole):
    """한 단 낮은 바닥을 진흙으로."""
    low = ~deck & ~wall & ~hole
    behind = shift(low, 0, -1)
    for y, x in zip(*np.nonzero(low)):
        k = int(main[y, x])
        if k in SOAKED or k in (1, *CS.SHADE, 0x3f):
            main[y, x] = SOAKED.get(k, C | 9)
    for y, x in zip(*np.nonzero(behind)):
        if deck[y, x] and not wall[y, x]:
            main[y, x] = SHORE.get(int(main[y, x]), (main[y, x],))[0]
            top[y, x] = SHORE.get(int(top[y, x]), (0, top[y, x]))[1]
        elif wall[y, x] and int(main[y, x]) in (C, C | 1, C | 2):
            main[y, x] += 0xc0
    for y, x in zip(*np.nonzero(wall & shift(low, 0, 1))):      # 앞면 맨 아랫줄의 비치는 데도 진흙
        k = FOOT.get(int(main[y, x]))
        if k and top[y, x] == NONE:
            main[y, x], top[y, x] = C | 9, k


def dig(main, top, depth, wall, hole):
    """막힌 칸 hole 에 구덩이를 판다. 위쪽 두 모서리는 둥근 테두리 칸, 나머지는 어둠이고 바깥 칸에 가는 테두리를 얹는다."""
    n, e, s, w = around(hole)[:4]
    left, right = hole & ~n & ~w & e & s, hole & ~n & ~e & w & s
    dark = hole & ~left & ~right
    top[hole], depth[hole] = NONE, CS.FLAT
    main[dark] = 0x33
    main[dark & ~n] = 6
    main[left], main[right] = 5, 7
    main[dark & shift(left, 0, -1)], main[dark & shift(right, 0, -1)] = 0x15, 0x17
    n, e, s, w, nw, ne, se, sw = around(dark)
    for y, x in zip(*np.nonzero(~hole & (n | e | s | w | nw | ne | se | sw))):
        if wall[y, x]:
            if n[y, x] and int(main[y, x]) in (C, C | 1, C | 2):
                main[y, x] += 0xf0
            continue
        ks = [k for k, on in ((0x36, s), (0x69, n), (0x55, e), (0x57, w), (0x83, se & ~s & ~e), (0x84, sw & ~s & ~w),
                              (0x93, ne & ~n & ~e), (0x94, nw & ~n & ~w)) if on[y, x]]
        if int(main[y, x]) in PLAIN:
            main[y, x] = ks.pop(0)
        if ks and top[y, x] == NONE:
            top[y, x] = ks[0]


def spikes(look, main, top, depth, go, deck, rng):
    """바위의 절반쯤을 같은 자리에 앉는 종유석으로(배치 397). 깊이는 cave_scenes 의 put 과 같게 밑바닥에서 잰다."""
    for y, x in zip(*np.nonzero(top == look.rock + 16)):
        if y < 2 or (top[y - 2, x:x + 2] != NONE).any() or rng.random() > 0.55:
            continue
        for (dx, dy), k in CS.SPIKE.items():
            top[y + dy, x + dx] = k
            if go[y + dy, x + dx]:
                depth[y + dy, x + dx] = 7 + int(deck[y, x]) + min(-dy, 4)


def gravel(floor, main, top, field, share, rng, shapes):
    """바닥 무늬를 field 안에만. 신4 배치의 무늬 모양을 하나씩 옮긴다."""
    h, w = field.shape
    clear = field & np.isin(main, PLAIN) & (top == NONE)
    clear[:2] = clear[-2:] = False
    clear[:, :2] = clear[:, -2:] = False
    used, goal = 0, share * field.sum()
    for k in rng.permutation(len(shapes)):
        m = shapes[k]
        if used + len(m) > goal * 1.25:
            continue
        spots = [(x, y) for y in range(h) for x in range(w)
                 if all(y + dy < h and x + dx < w and clear[y + dy, x + dx] for dx, dy in m)]
        if not spots:
            continue
        x, y = spots[rng.integers(len(spots))]
        for (dx, dy), v in m.items():
            i, j = x + dx, y + dy
            main[j, i], floor[j, i] = v, CAVE.patch + i % 4 + j % 4 * 16
            clear[max(0, j - 2):j + 3, max(0, i - 2):i + 3] = False
        used += len(m)


def turf(floor, main, top, wall, mouth, rng):
    """절벽 밑을 따라 풀, 가운데는 흙. 흙길 무늬가 있는 칸과 그 둘레는 흙으로 둔다."""
    h, w = wall.shape
    yy, xx = np.mgrid[:h, :w]
    far = nd.distance_transform_cdt(pad(~wall), 'chessboard')[8:-8, 8:-8]
    rough = nd.gaussian_filter(rng.standard_normal((h, w)), 1.6)
    path = floor & ~0x33 == HILL.patch
    door = np.zeros((h, w), bool)
    door[mouth[1]:mouth[1] + 6, mouth[0]:mouth[0] + 2] = True       # 굴에서 나오는 자리도 흙
    dirt = (far + rough / rough.std() * 0.8 >= 1.9) & ~wall | nd.binary_dilation(path, np.ones((3, 3), bool)) | door & ~wall
    dirt = drop_small(opened(dirt, 2, 3) | opened(dirt, 3, 2), 12) & ~wall
    dirt = ~drop_small(~dirt, 4) & ~wall
    dirt = opened(dirt, 2, 2) | path
    grass = ~dirt & ~wall
    n, e, s, west = around(grass)[:4]
    ring = 0xd8 + np.where(n, 0, np.where(s, 32, 16)) + np.where(west, 0, np.where(e, 2, 1))
    plain = np.isin(main, (1, *HILL.pebbles, *CS.TUFT.values()))
    main[plain & (grass | dirt) & ~np.isin(main, HILL.pebbles)] = 1
    edge = dirt & plain & (n | e | s | west) & ~path
    main[edge] = ring[edge]
    floor[grass] = (GRASS + xx % 4 + yy % 4 * 16)[grass]


def bubbles(M, N, look, out, scene):
    """진흙의 움직임: 배치 397 의 효과표 그대로 출렁이는 무늬(슬롯 12, 합성 칸의 b6 자리에 비친다)와 거품(합성 170·180 부터 여덟 장),
    그리고 낮은 바닥에 선 인물의 발밑 한 칸이 진흙에 잠기는 높이(신4 는 바닥 4·5 에 80, 구4 는 6·7 이라 112)."""
    lines = cave_ponds.water(M, N, look, out, scene, MIRE)
    lines.append('sink\t%s\t12\t%d' % (scene, 7 * 16))
    return lines + ['anim\t%s\t%d\t%d\t%d\t%d\t%d' % (scene, *a) for a in M.layout_anims(N, MIRE)]


def build(M, O, N, out, recs):
    """(maps.tsv 줄, report 줄). cave_scenes 의 build 가 화면마다 부르는 paint 뒤에 아이톤의 바닥을 얹는다."""
    shapes = CS.patches(M, N, CAVE)
    paint, ragged, terrace = CS.paint, CS.ragged, CS.terrace
    seen = {}

    def keep_sides(t, solid, look, rng, fixed):
        """옆 화면과 이어지는 길목의 벽은 깎지 않는다(두 방의 그림이 변에서 맞는다). 길이 없는 옆변과 아랫변은 바깥 어둠이 끝까지
        닫는다: 벽 앞면이나 바닥이 변에 닿으면 그 너머로 굴이 이어지는 것처럼 보인다."""
        go = ~solid[8:-8, 8:-8]
        fixed = fixed.copy()
        for band, on, n in ((fixed[:9], go[0], 3), (fixed[-9:], go[-1], 3), (fixed.T[:9], go[:, 0], 5), (fixed.T[-9:], go[:, -1], 5)):
            band[:, nd.binary_dilation(np.pad(on, 8), iterations=n)] = True
        fixed[:, :9] = fixed[:, -9:] = True
        fixed[-9:, 8:-8] |= ~go[-2]
        return ragged(t, solid, look, rng, fixed)

    def keep_deck(*a):
        seen['deck'] = terrace(*a)
        return seen['deck']

    def draw(look, go, low, high, plan, x0, y0, rng, pool):
        floor, main, top, depth = paint(look, go, low, high, plan, x0, y0, rng, [] if look.cave else pool)
        wall = (main >= C)
        if not look.cave:
            turf(floor, main, top, wall, (plan.mouth[0] - x0, plan.mouth[1] - y0), rng)
            for x, y in plan.brink:
                top[y - y0, x - x0] = look.stone
            return floor, main, top, depth
        deck = seen['deck'][8:-8, 8:-8]
        hole = np.zeros(go.shape, bool)
        for x, y in plan.pits:
            hole[y - y0, x - x0] = True
        assert not (hole & (go | wall)).any(), ('구덩이가 막힌 바닥이 아님', x0, y0)
        for x, y in plan.rubble:
            assert top[y - y0, x - x0] == look.stone and not go[y - y0, x - x0], ('돌이 있는 칸이 아님', x, y)
            main[y - y0, x - x0], top[y - y0, x - x0] = look.pebbles[0], NONE
        for y, x in zip(*np.nonzero(top == look.stone)):        # 작은 돌은 두 가지
            top[y, x] += int(rng.integers(2))
        spikes(look, main, top, depth, go, deck, rng)
        mud(main, top, deck, wall | np.isin(main, [k for k, _ in plan.glow.items()]), hole)
        dig(main, top, depth, wall, hole)
        gravel(floor, main, top, deck & go & ~wall, 0.3, rng, shapes)
        return floor, main, top, depth
    CS.paint, CS.ragged, CS.terrace = draw, keep_sides, keep_deck
    try:
        lines, report = CS.build(M, O, N, out, recs, SCENES, '아이톤 동굴(aiton_scenes.py)')
    finally:
        CS.paint, CS.ragged, CS.terrace = paint, ragged, terrace
    for name, _ in recs:
        if SCENES[name][0].cave:
            lines += bubbles(M, N, SCENES[name][0], out, name)
    return lines, report
