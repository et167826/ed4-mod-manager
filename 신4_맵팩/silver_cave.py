"""바로아은광산의 자연 동굴 구역(J#141)을 신4 은광산(배치 336·337) 타일로 만든다. make_map_pack.py 가 부른다.

구4 는 이 구역에 지지키·톨카스 동굴과 같은 맵을 쓴다. 신4 은광산에는 짝이 없어, 걷는 판정·높이는 구4 그대로 두고 그림만 새로 짠다.
  - 벽(CELLS): 신4 광산 배치 336~341 에서 실제로 맞닿은 칸끼리만 이었다. 갱도로 나가는 북쪽은 널벽과 등불, 나머지는 생바위
  - 턱: 광산 타일에는 없어 신4 동굴 타일셋 475 의 마른 턱(cave_scenes.ledges)
  - 물건: 막힌 칸에만. 신4 은광산의 통·상자·광차·판자, 타일셋 475 의 종유석과 돌무더기
  - 바닥 4×4 무늬·어둠·등불 깜박임·입구 빛은 은광산 갱도(mine_scenes.py)와 같다
"""
import os
from types import SimpleNamespace

import numpy as np

import cave_scenes as CS
import front_land
import mine_scenes
import road_scenes
import ship_scenes
from road_scenes import FLAT, H, KEEP_OLD, NONE, W, pad

C = 0x8000
SCENE = 'J#141'
TILES, LAYOUTS, ROCKS = 460, (336, 337), 475
SHEET = 930
AREA, DOORS = (0, 32, 32, 48), ((15, 79), (15, 33))
FLOOR = mine_scenes.FLOOR
MINE = 1024                             # 은광산 타일의 번호를 이만큼 민다. 그 밑은 타일셋 475 의 번호 그대로
# 칸마다 신4 합성표 161 의 번호. ... = 바닥, a..·b..·c.. = 벽 왼쪽의 그늘
CELLS = """
 41  41  41  41  41  41  41  41  41  41  41  42  52  62 ... ... ... ...  33  24  41  41  41  41  42  51  51  40  41  41  41  41
 41  41  41  41  41  41  41  41  41  41  41  44  62  72 ... ... ... ...   4  41  41  42  51  51  57  66   8  54  40  41  41  41
 41  41  41  41  41  41  41  41  42  51  51  52  72  82 ... ... ... a..  43  41  42  52  26  65  67  76  18  64  54  40  41  41
 41  41  41  41  42  51  51  51  57  65  25  62  82 ... ... ... ... a..  50  51  52  62  36  75  77  86  28  74 142  43  41  41
 41  41  41  42  57  90  91  92  67  75  35  72 ... ... ... ... ... a..  60  61  62  72  46  85  87 ... c..  84 152  43  41  41
 41  41  42  57  67  a0  a1  a2  77  85  45  82 ... ... ... ... ... a..  70  71  72  82 ... ... ... ... ... c.. 162  43  41  41
 41  41  44 143  77  55  b1  56  87 ... ... ... ... ... ... ... ... c..  80  81  82 ... ... ... ... ... ... ... 182  14  41  41
 41  41  44 153  87 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...   0   5  20  41  41
 41  41  13  3f ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...  33  20  30  41  41
 41  41  23  34 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...   0  14  30  41  41  41
 41  41  41  44 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... 170  33  24  41  41  41  41
 41  41  42  52 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...   4  30  41  41  41  41
 41  42  52  62 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... b..  43  41  41  41  41  41
 42  52  62  72 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... a..  50  40  41  41  41  41
 44  62  72  82 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... a..  60  50  40  41  41  41
 13  49  82 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... a..  70  60  43  41  41  41
 22  3d   1   2 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... c..  80  70  50  40  41  41
 32  22  11  34 171 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... c..  80  60  43  41  41
 41  41  21   3 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... a..  70  43  41  41
 41  41  41  44 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... c..  3a  14  41  41
 41  41  41  13  39 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...   6  24  41  41
 41  41  41  23  34 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...   0  14  30  41  41
 41  41  41  41  44 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...  33  24  41  41  41
 41  41  41  41  44 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...   4  41  41  41  41
 41  41  41  41  13   2 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...  43  41  41  41  41
 41  41  41  41  23  12   1   1   2 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...   0   1  14  41  41  41  41
 41  41  41  41  32  22  11  11  34 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... 170  33  11  24  41  41  41  41
 41  41  41  41  32  32  21  21  13   2 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ...   4  21  30  41  41  41  41
 41  41  41  41  41  41  41  41  23  12   1   1   2 ... ... ... ... ... ...   0   1   2 ... ...  37  14  41  41  41  41  41  41
 41  41  41  41  41  41  41  41  32  22  11  11  34 ... ... ... ... ...   0  10  11  12   2 ...   6  24  41  41  41  41  41  41
 41  41  41  41  41  41  41  41  41  41  21  21   3 ... ... ... ... ...  33  20  21  22  12   1  14  30  41  41  41  41  41  41
 41  41  41  41  41  41  41  41  41  41  41  42  52 ... ... ... ... ...   4  30  41  32  22  11  24  41  41  41  41  41  41  41
 41  41  41  41  41  41  41  41  42  51  51  52  62 ... ... ... ... b..  50  40  41  32  32  21  30  41  41  41  41  41  41  41
 41  41  41  41  41  41  41  42  52  61  61  62  72 ... ... ... ... a..  60  43  41  41  41  41  41  41  41  41  41  41  41  41
 41  41  41  42  51  51  51  52  62  71  71  72  82 ... ... ... ... a..  70  43  30  41  41  41  41  41  41  41  41  41  41  41
 41  41  42  52  61  61  61  62  72  81  81  82 ... ... ... ... ... c..  80  50  40  41  41  41  41  41  41  41  41  41  41  41
 41  42  52  62  71  71  71  72  82 ... ... ... ... ... ... ... ... ... a..  60  50  51  40  41  41  41  41  41  41  41  41  41
 42  52  62  72  81  81  81  82 ... ... ... ... ... ... ... ... ... ... a..  70  60  63  50  51  40  41  41  41  41  41  41  41
 44  62  72  82 ... ... ... ... ... ... ... ... ... ... ... ... ... ... c..  80  70  73  60  63  50  40  41  41  41  41  41  41
 13  49  82 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... c..  80  83  70  73  60  43  41  41  41  41  41  41
 22  3d   1   2 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... c..  80  83  70  43  41  30  41  41  41  41
 32  22  11  34 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... c..  80  43  30  41  41  41  41  41
 41  32  21  13   2 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... a..  50  40  41  41  30  41  41
 41  41  41  23  12   1   1   1   2 ... ... ... ... ... ... ... ... ... ... ... ... ... ... ... a..  60  43  41  30  41  41  41
 41  41  41  32  22  11  11  11  12   2 ... ... ... ... ... ... ... ... ... ... ... ... ... ... a..  70  43  30  41  41  41  41
 41  41  41  32  32  21  21  21  22  12   1   1   1   2 ... ... ...   0   1   2 ... ... ... ... c..  3a  14  41  41  41  41  41
 41  41  41  41  41  41  41  41  41  22  11  11  11  12   2 ... ...  33  11  12   2 ... ... ...   0   5  20  41  41  41  41  41
 41  41  41  41  41  41  41  41  41  32  21  21  21  22  34 171 ...   4  21  23  12   1   1   1  10  20  30  41  41  41  41  41
"""
SHADE = {'a': 0x06, 'b': 0xe0, 'c': 0xf0}
# 바닥이 보이는 칸: 옆벽의 가는 선, 아래쪽 테두리의 윗선과 모서리
EDGE = {0, 1, 2, 0x15, 0x16, 0x1d, 0x185, 0x37, 0x38, 0x39, 0x4e, 0x182, 0x183, 0x144, 0x145, 0x154, 0x155, 0x164, 0x165,
        0x170, 0x171, 0x172, 0x173, 0x174, 0x175, 0x184}


def mine(rows, y0=0):
    """은광산 타일의 네모: 맨 아랫줄이 dy = y0."""
    return {(x, y0 + y - len(rows) + 1): (MINE + k,) for y, r in enumerate(rows) for x, k in enumerate(r) if k is not None}


def block(first, w, h):
    return mine([[first + 16 * y + x for x in range(w)] for y in range(h)])


def rock(first, w, h):
    return {at: (k,) for at, k in CS.block(first, w, h).items()}


# ---- 물건: {(dx, dy): 타일들}, dy 0 = 땅에 닿는 줄 ----
BARREL = mine(((0x0a, 0x0b), (0x1a, 0x1b), (0x2a, 0x2b)))
CRATE = mine(((0x103, 0x104), (0x113, 0x114)))
CART = mine(((0xc1, 0xc2, 0xc3), (0xd1, 0xd2, 0xd3), (0x2d, 0x2e, 0x2f)))
EMPTY_CART = mine(((0x0d, 0x0e, 0x0f), (0x1d, 0x1e, 0x1f), (0x2d, 0x2e, 0x2f)))
PLANKS = mine(((0xe7, 0xe8, 0xe9), (0xf7, 0xf8, 0xf9)))
PILLAR = mine(((0x3d, 0x3e, 0x3f), (0x4d, 0x4e, 0x4f), (0xad, 0xae, 0xaf), (0xbd, 0xbe, 0xbf), (0xcd, 0xce, 0xcf), (0xdd, 0xde, 0xdf)))
SPIKE, STONE = rock(0x1c2, 2, 3), rock(0x1c0, 1, 1)
HEAP = {(0, -1): (0x4a,), (1, -1): (0x4f,), (0, 0): (0x6b,), (1, 0): (0x6e,)}
# (물건, 왼쪽 칸, 땅에 닿는 줄). 뒤에서 앞 차례로
THINGS = (
    (CART, 9, 40), (CRATE, 25, 36), (CRATE, 26, 37), (HEAP, 19, 40), (HEAP, 25, 41),
    (CRATE, 5, 45), (CRATE, 7, 45), (BARREL, 3, 47), (PLANKS, 5, 47), (BARREL, 23, 48), (EMPTY_CART, 24, 49),
    (SPIKE, 11, 47), (CRATE, 11, 50), (PILLAR, 13, 54), (STONE, 12, 54), (STONE, 16, 49), (STONE, 14, 55),
    (STONE, 13, 63), (STONE, 13, 65), (STONE, 8, 69), (STONE, 21, 72),
)
# 벽에 세운 삽과 곡괭이, 바닥에 흘린 것(그 위를 걷는다)
HUNG = tuple((8, 37 + i, 0x141 + 16 * i) for i in range(3)) + tuple((23 + c, 35 + i, 0x142 + c + 16 * i) for i in range(3) for c in range(2))
PEBBLES, BOARD = (0xb1, 0xb2, 0xb3), (0x39, 0x3a)


def raw_tiles(N):
    """타일셋 475 뒤에 은광산 타일을 이은 것."""
    a = np.zeros((2048, 16, 16, 4), np.uint8)
    for first, ts in ((0, ROCKS), (MINE, TILES)):
        t = N.tiles(ts)
        a[first:first + len(t)] = t
    a[0] = 0
    CS.ledge_tiles(a)
    return a


def cells():
    """(벽·테두리의 합성 번호 또는 -1, 그늘 타일 또는 0, 벽인가)."""
    grid = [r.split() for r in CELLS.strip('\n').split('\n')]
    num = np.array([[-1 if '.' in k else int(k, 16) for k in r] for r in grid])
    shade = np.array([[SHADE.get(k[0], 0) if '.' in k else 0 for k in r] for r in grid])
    return num, shade, (num >= 0) & ~np.isin(num, list(EDGE))


def build(M, O, N, out, wd):
    x0, y0, w, h = AREA
    rec, cp = O.rec(wd[0]), O.rec(wd[3])
    walk = road_scenes.Walk(rec, cp)
    places = CS.screens((AREA, DOORS), walk, rec, None)[0][4]
    go, low, body = (np.zeros((h, w), bool) for _ in range(3))
    for x, y, z in places:
        for c in (0, 1):
            if x + c - x0 < w and 0 <= y - y0 < h:
                go[y - y0, x + c - x0] = True
                low[y - y0, x + c - x0] |= z == 7
                body[max(0, y - y0 - 3):y - y0 + 1, x + c - x0] = True
    box = np.s_[y0:y0 + h, x0:x0 + w]
    high = walk.v[box] & 63
    num, shade, wall = cells()
    assert num.shape == (h, w) and not (wall & go).any(), np.argwhere(wall & go).tolist()
    raw, comp = raw_tiles(N), N.comp(mine_scenes.COMP)
    rng = np.random.default_rng([ord(c) for c in SCENE])

    # 칸마다 밑에서 위로 겹칠 타일
    pics = [[[] for _ in range(w)] for _ in range(h)]
    for y in range(h):
        for x in range(w):
            if num[y, x] >= 0:
                pics[y][x] = [MINE + int(k) for k in comp[num[y, x]][:14] if k]
            elif shade[y, x]:
                pics[y][x] = [MINE + int(shade[y, x])]
    # 턱
    deck = CS.terrace(pad(go), pad(low), pad(high), np.pad(wall, 8, constant_values=True))
    ledge = np.zeros((h, w), bool)
    for y, x, k in CS.ledges(deck):
        y, x = y - 8, x - 8
        if 0 <= y < h and 0 <= x < w and not wall[y, x]:
            pics[y][x].append(k)
            ledge[y, x] |= k not in CS.SHADE
    deck = deck[8:-8, 8:-8]
    # 물건
    top, depth, stood = [[[] for _ in range(w)] for _ in range(h)], np.full((h, w), FLAT), np.zeros((h, w), bool)
    for item, x, y in THINGS:
        x, y = x - x0, y - y0
        feet = [x + dx for dx, dy in item if dy == 0]
        assert not (go | wall)[y, feet].any(), ('막힌 바닥이 아님', x + x0, y + y0)
        if item is not PILLAR:
            around = deck[y - 1:y + 2, feet]
            assert (around == around[1, 0]).all(), ('바닥 높이가 고르지 않음', x + x0, y + y0)
        z = 7 + int(deck[y, feet[0]])
        for (dx, dy), ks in item.items():
            i, j = x + dx, y + dy
            assert item is not PILLAR or not go[j, i]
            stood[j, i] = True
            if go[j, i]:
                top[j][i] += ks
                depth[j, i] = z + min(-dy, 4)
            else:
                pics[j][i] += ks
        if item[0, 0][0] >= MINE and item is not PILLAR and x and not wall[y, x - 1] and num[y, x - 1] < 0 and not stood[y, x - 1]:
            pics[y][x - 1].append(MINE + SHADE['a'])        # 물건 왼쪽의 그늘
    # 바닥의 잔돌과 널조각
    plain = [(x, y) for y in range(h) for x in range(w) if go[y, x] and not pics[y][x] and not top[y][x]]
    for x, y in plain:
        r = rng.random()
        if r < 0.13:
            pics[y][x].append(MINE + PEBBLES[rng.integers(3)])
        elif r < 0.16 and (x + 1, y) in plain and not pics[y][x + 1]:
            pics[y][x] += [MINE + BOARD[0]]
            pics[y][x + 1] += [MINE + BOARD[1]]
    for x, y, k in HUNG:
        pics[y - y0][x - x0].append(MINE + k)
    for i, column in enumerate(mine_scenes.LIGHT):          # 입구로 드는 빛
        for j, k in enumerate(column):
            pics[h - 3 + j][15 + i].append(MINE + k)

    # 앞의 높은 땅이 뒤의 낮은 땅에 선 인물을 가린다
    rows, index = [(0,) * 14], {}

    def row(ks):
        ks = tuple(ks)
        assert len(ks) <= 14
        if ks not in index:
            index[ks] = len(rows)
            rows.append(ks + (0,) * (14 - len(ks)))
        return C | index[ks]
    fake = np.zeros((H, W, 5), int)
    fake[..., 2], fake[..., 3], fake[..., 4] = C, NONE, FLAT
    for y in range(h):
        for x in range(w):
            i, j = x + x0, y + y0
            fake[j, i] = 0, MINE + FLOOR + i % 4 + 16 * (j % 4), row(pics[y][x]), NONE, FLAT
    ground, old_top = front_land.highest(rec, cp)
    dry = SimpleNamespace(tiles=raw, clear=np.zeros((2048, 16, 16), bool), water=lambda comp: SimpleNamespace(kind=lambda v: None))
    fronts = front_land.wanted((x0, y0, w, h, places), old_top, ground, rows, fake, dry, front_land.CAVE)

    # 겹친 그림을 한 장씩 구워 이 장면의 타일셋을 만든다
    sheet = ship_scenes.Sheet(np.zeros((2, 16, 16, 4), np.uint8), [0, 0])
    floor = [[sheet.add(raw[MINE + FLOOR + x + 16 * y]) for x in range(4)] for y in range(4)]

    def bake(ks):
        return sheet.same(np.round(front_land.over([raw[k] for k in ks])).astype(np.uint8), 0) if ks else 1
    rec5 = np.stack([walk.v.astype(int), *(np.full((H, W), v) for v in (NONE, KEEP_OLD, NONE, NONE))], -1)
    lamps, moving = [], {}
    for y in range(h):
        for x in range(w):
            i, j = x + x0, y + y0
            ks = pics[y][x]
            main = bake(ks)
            if {k - MINE for k in ks} & set(mine_scenes.LAMP):
                pair = main, bake([k + 3 if k - MINE in mine_scenes.LAMP else k for k in ks])
                if pair not in moving:
                    moving[pair] = len(sheet.comp)
                    sheet.comp += [(t,) + (0,) * 13 for t in pair]
                main = C | moving[pair]
                if MINE + mine_scenes.LAMP_FOOT in ks:
                    lamps.append((i, j))
            t, d = bake(top[y][x]) if top[y][x] else NONE, int(depth[y, x])
            if (j, i) in fronts:
                z, pic = fronts[j, i]
                if t == NONE:
                    t, d = sheet.same(pic, 0), int(z)
                else:                       # 물건 밑의 땅도 가린다
                    t, d = sheet.same(np.round(front_land.over([pic, sheet.tiles[t]])).astype(np.uint8), 0), max(d, int(z))
            rec5[j, i, 1:] = floor[j % 4][i % 4], main, t, d
    assert len(sheet.tiles) <= 1024
    deco = 'silver_cave'
    rec5.astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    sheet.write(out, SHEET)
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (SCENE, SHEET, SHEET, deco), 'made\t' + SCENE]
    lines += mine_scenes.effects(M, N, SCENE, LAYOUTS[0], lamps)
    (_, _, _, count, _, period, pause), = (v[:7] for v in M.layout_effects(N, LAYOUTS[0], 0))
    lines += ['anim\t%s\t%d\t2\t1\t%d\t%d' % (SCENE, c, period, pause) for c in moving.values()]
    layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
    for y, x in zip(*np.nonzero(body)):
        v = int(walk.v[y0 + y, x0 + x])
        if v >= C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (SCENE, x0 + x, y0 + y, k) for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]
    return lines, [(SCENE, M.tag(wd[0]), '·'.join(map(str, LAYOUTS)), '-', '-', '-', '은광산 자연 동굴(silver_cave.py): t%d(%d·%d) %s' % (SHEET, TILES, ROCKS, deco))]
