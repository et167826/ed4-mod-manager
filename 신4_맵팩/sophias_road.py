"""왕도도로 마법대학교 쪽(J#117·J#121)을 신4 소피아스가도(배치 303, 타일셋 58·합성표 154) 그림으로 짠다.

J#117 길: 구4 화면이 신도의 길·타루가도로와 같으므로 shindo_road.py 와 그것이 부르는 baroa_road.py 의 규칙을 따로 읽어 이 길의 값으로 바꿔 쓴다.
  - 갈 수 있는 칸: 금빛 풀밭과 돌길, 짙은 키 큰 풀 덩이, 잔돌
  - 막힌 칸: 두 층으로 솟은 흰 바위 고원과 나무, 바위
J#121 다리: 구4 맵이 골다산길의 고갯길(golda_road.py 의 J#94)과 같아 그 규칙을 따로 읽어 이 타일셋의 번호로 바꿔 쓴다. 배치 303 에는 물과 다리가 없어
  신4 치브리가도(배치 421, 타일셋 308)의 나무다리와 개울을 옮겨 온다. 개울에 들어선 인물은 발이 잠긴다.
타일셋 58 은 다른 큰길들도 쓰므로 새로 만든 타일은 번호를 따로 매긴 시트(SHEET)에 담는다. 합성표는 고치지 않는다.
걷는 판정·높이는 구4 그대로다.
"""
import importlib.util
import os
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as nd

import cave_ponds
import cave_scenes as CS
import road_scenes as R
from road_scenes import FLAT, NONE, shift

ROAD, PASS = SCENES = ('J#117', 'J#121')
SHEET, SEED = 918, 14


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('sophias_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P, F = own('shindo_road'), own('taruga_road')
G = P.G
A, B, I, L, THINGS, PAD, TILES, COMP = G.A, G.B, G.I, G.L, G.THINGS, G.PAD, G.TILES, G.COMP
G.SCENE, G.SHEET, G.SEED = ROAD, SHEET, SEED
A.SCENE, A.TILES, A.SEED = ROAD, SHEET, SEED
A.SIGNS = {}

# ---- J#121 의 타일 ----
D = own('golda_road')
J, U = D.J, D.U
own_numbers = {*J.RIM.values(), *J.STUB.values(), 0x1c4}     # front_land.py 가 턱으로 알아보는 번호
SPARE = [k for k in G.SPARE if k not in own_numbers]
SPARE, extra = SPARE[:-80], SPARE[-80:]
J.FILLED = dict(zip(J.FILLED, extra))
D.MOVED = dict(zip(D.MOVED, extra[len(J.FILLED):]))
D.SUNK = dict(zip(D.SUNK, extra[-40:-36]))                      # 물에 선 절벽 밑동: 붙은 풀을 지운 것
moved = {k: i for i, k in enumerate(A.HALF.values())}
for name in ('tree_h', 'crag_h'):
    cells = THINGS[name][0]
    for at, k in cells.items():
        cells[at] = SPARE[moved[k]]
A.HALF = {pair: SPARE[moved[k]] for pair, k in A.HALF.items()}
I.STACK = SPARE[len(A.HALF):]
SOAKED = dict(zip(((i, k) for i in D.SUNK.values() for k in THINGS['crag_h'][0].values()), extra[-36:]))      # 물에 선 절벽 밑동 앞의 바위
G.FOLK, G.WOODS = {}, {}
A.BIG = 56              # 가운데의 덩이가 이 칸 수부터는 늘 낮은 고원. 그보다 작으면 방마다 고원이거나 나무
# 위쪽 절벽이 화면 끝까지 물러나는 자리: 방 → (첫 칸, 끝 칸). 막힌 줄이 셋뿐이라 두지 않으면 밑선이 일자로 보인다
BAYS = {(4, 2): ((14, 18), (21, 25)), (5, 5): ((3, 9), (15, 20), (25, 29)), (6, 7): ((3, 8), (17, 22))}
# 옆 절벽의 가장자리: (방, 옆) → 화면 끝에서 잰 절벽 너비를 줄마다 적은 것. '.' 은 그대로 둔다. 두지 않으면 두 칸 너비로 곧게 내려간다
SIDES = {((4, 4), 'L'): '..31122'}
SHUT = (((5, 0), 'R'), ((7, 6), 'R'))      # 길이 없는데 한 칸 폭으로만 막혀 고원이 저절로는 닫지 못하는 변
# 길가의 정해진 물건. (31, 4)의 바위는 그렇게 닫혀 곧게 내려가는 테두리를 끊는다. 바위기둥은 배치 303 의 고원에 선 것
STAND = {(5, 0): (('crag_h', 31, 4),), (7, 6): (('crag_h', 31, 4), ('spire', 18, 8), ('spire', 21, 9)), (4, 2): (('spire', 17, 8), ('spire', 12, 9))}

# 길 가운데의 막힌 자리에 서는 물건: 화면 번호 → 자리마다 고를 수 있는 묶음들. 구4 화면이 같은 앞의 길들과 다른 자리에 세운다
A.MIDDLE.update({
    2: [[[('crag', 23, 6)]], [[('tree', 9, 7)]], [[('tree', 16, 10), ('crag', 14, 9)]]],
    4: [[[('crag_h', 9, 7)], [('tree_h', 8, 7)]], [[('tree', 8, 11)], [('crag', 8, 10), ('crag', 10, 12)]], [[('crag', 20, 12)], [('tree', 19, 12)]], []],
    6: [[[('crag_h', 21, 4)], [('tree_h', 20, 4)]], [[('crag', 12, 11)], [('tree', 11, 11)]], [[('crag_h', 24, 12)]], [[('tree', 13, 6), ('tree', 8, 9), ('crag', 5, 6)]]],
    7: [[[('crag', 4, 4)], [('tree', 3, 4)]], [[('tree', 11, 6), ('crag', 8, 5)], [('tree', 7, 6), ('crag', 11, 5)]], [[('tree', 18, 6), ('crag', 22, 6)], [('tree', 21, 6), ('crag', 19, 5)]],
        [[('crag', 17, 7)], [('tree', 16, 7)]], [[('tree', 9, 10), ('crag', 13, 9)], [('tree', 12, 10), ('crag', 10, 9)]], [[('crag_h', 12, 12)], [('tree_h', 11, 12)]]],
    8: [[[('crag_h', 6, 4)]], [[('tree', 17, 4)], [('crag', 18, 4)]], [[('tree', 9, 7), ('crag', 7, 6)], [('tree', 6, 6), ('crag', 10, 7)]], [[('crag', 5, 9)], [('tree', 4, 9)]], [[('crag_h', 9, 9)]]],
    9: [[[('tree', 6, 4)], [('crag', 7, 4)]], [[('crag', 24, 5)], [('tree', 23, 5)]], A.MIDDLE[9][2]],
    11: [[[('crag', 22, 10)]], [[('crag_h', 19, 12)], [('tree_h', 18, 12)]]]})
A.KNOLL[4] = {3: (16, 8)}         # 길 가운데의 넓은 덩이는 구4 처럼 고원


class Shape(A.Shape):
    edge = None             # SHUT 의 화면 끝에서 막힌 칸: 틈이 남으면 나가는 길로 보이므로 고원이 덮게 한다

    def __init__(self, no, free, shut, mood, want, *rest):
        super().__init__(no, free, shut, mood, want + 12. * self.edge if want.any() else want, *rest)


A.Shape = Shape


class Painter(P.Painter):
    def shape(self):
        Shape.edge = edge = np.zeros(self.go.shape, bool)
        for r, side in SHUT:
            x, y = self.at(r)
            x += G.SW - 1 if side == 'R' else 0
            edge[y:y + G.SH, x] = ~self.go[y:y + G.SH, x]
        super().shape()

    def retreat(self, no):
        out = super().retreat(no)
        for r, spans in BAYS.items():
            x, y = self.at(r)
            for a, b in spans:
                out[y + 2:y + 5, x + a:x + b] = True
                out[y + 1, x + a + 1:x + b - 1] = True
        for (r, side), widths in SIDES.items():
            x, y = self.at(r)
            for j, c in enumerate(widths):
                if c != '.':
                    row = out[y + j, x:x + G.SW][::1 if side == 'L' else -1]
                    row[:int(c)], row[int(c):6] = False, True
        return out & no

    def things(self):
        super().things()
        for r, spots in STAND.items():
            x, y = self.at(r)
            for name, a, b in spots:
                self.put(name, x + a, y + b)

    def paths(self):
        """배치 303 처럼 너비가 서너 칸에서 예닐곱 칸으로 달라지는 돌길."""
        super(P.Painter, self).paths()

    def grass(self):
        self.pillars()          # 풀 위에 바위가 얹히면 밑의 풀이 앞에 선 인물을 덮으므로 풀보다 먼저
        F.Painter.grass(self)


G.Painter = A.Painter = Painter


class Tiles(G.Tiles):
    """baroa_road 와 같되 J#121 의 턱 테두리와 옮겨 온 물·다리를 더한다."""
    def __init__(self, N, stacks=()):
        super().__init__(N, stacks)
        t = self.sheet
        made = [*J.RIM.values(), *J.STUB.values(), *J.FILLED.values(), *D.MOVED.values(), *D.SUNK.values()]
        assert len(set(made)) == len(made) == len(J.RIM) * 2 + len(J.STUB) + len(D.MOVED) + len(D.SUNK)
        for i, k in D.MOVED.items():
            t[k] = N.tiles(D.WET[0])[i]
        for i, k in D.SUNK.items():
            t[k] = t[i]
            r, g, b = (t[k][..., c].astype(int) for c in range(3))
            t[k][np.minimum(r, g) - b > 24, 3] = 0
        for (i, c), k in SOAKED.items():
            t[k] = np.where(t[c][..., 3:] > 127, t[c], t[i])
        for i, k in J.RIM.items():
            t[k] = J.bare_rim(t[i], i)
            t[J.FILLED[i]] = J.bare_rim(t[i], i, t[L.DIRT + 0x11])
        for (i, way), k in J.STUB.items():
            t[k] = t[J.RIM[i]]
            t[k][{'U': np.s_[9:, :, 3], 'L': np.s_[:, 10:, 3], 'R': np.s_[:, :6, 3]}[way]] = 0

    def map(self, s):
        """타일 자료: 옮겨 온 타일은 물 표시까지 원본 그대로."""
        if s != SHEET:
            return self.N.map(s)
        b, src = bytearray(self.N.map(TILES)), self.N.map(D.WET[0])
        for i, k in D.MOVED.items():
            b[k * 772:k * 772 + 772] = src[i * 772:i * 772 + 772]
        return bytes(b)


A.Tiles = Tiles


def road(M, O, N, out, wd, seed=SEED):
    """J#117 의 (maps.tsv 줄, 그린 결과)."""
    return G.make(M, O, N, out, wd, seed)


# ---- J#121 ----
STEP, MARK = 0x600, 0x700                                   # 그리는 동안만 쓰는 번호: 바닥 무늬의 테두리, 한 칸짜리 막힌 자리
J.TILES, J.GRASS, J.LIGHT, J.TRACK, J.SAND = SHEET, L.DIRT, L.DIRT, L.STONE, L.TURF
J.TRACK_RING, J.LIGHT_RING, J.STONE = 0x08, STEP, MARK
J.ROCK = {(x, y + 1): k for (x, y), k in L.CRAG.items()}       # 기준은 아래 두 줄의 왼쪽 위 칸
J.GREEN = J.DEAD = {(x - 1, y): k for (x, y), k in L.TREE.items()}      # 기준은 밑동 왼쪽 칸
ROOTS = {0x4c, 0x4f, 0x5c, 0x5d, 0x5e, 0x5f}                # 앞에 선 인물이 밟는 뿌리
D.WATER = np.array([[D.MOVED[k] for k in row] for row in ((0x1aa, 0x1ab, 0x18e, 0x18f), (0x1ba, 0x1bb, 0x19e, 0x19f), (0x1ac, 0x1ad, 0x1ae, 0x1af), (0x1bc, 0x1bd, 0x1be, 0x1bf))])
U.SAND, U.STONES, U.ROCK, U.B = L.TURF, (MARK,), {}, J.B
TREES = (('dead', 13, 24), ('green', 7, 27))
PASS_SEED = 20


def pass_(M, O, N, out, wd, seed=PASS_SEED, infos=None):
    """J#121 의 maps.tsv 줄."""
    rec, cp = O.rec(wd[0]), O.rec(wd[3])
    walk = R.Walk(rec, cp)
    v, _, highest = J.seen_height(walk)
    layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
    (x0, y0, w, h, places), = CS.screens((D.AREA, D.DOORS), walk, rec, None)
    go, body, low = J.ground(places, x0, y0, h, w)
    box = np.s_[y0:y0 + h, x0:x0 + w]
    stand = np.zeros((h, w), int)               # 칸마다 딛고 서는 가장 높은 땅: 그 위로 솟은 덤불은 땅으로 치지 않는다
    for x, y, z in places:
        at = np.s_[y - y0, x - x0:x - x0 + 2]
        stand[at] = np.maximum(stand[at], z - 1)
    high = np.where(go, np.minimum(highest[box], stand), highest[box])
    row, col = D.LOG_ROW, D.LOG_COL
    high[row - 1:row + 1, col:col + D.LOG] = D.BANK
    cells = J.blank(walk)
    pics, info = J.paint(go, body, low, high, v[box], '', D.ENDS, np.random.default_rng([121, seed]), things=TREES, low_road=9)
    floor, main, top, depth = pics
    tidy(pics, info)
    D.brook(pics, info, walk.v[box] & 63, N.comp(COMP))
    finish(pics, info)
    for a, b in zip(cells[1:], pics):
        a[box] = b
    if infos is not None:
        infos[PASS, None] = dict(info, cells=[a[box].copy() for a in cells], at=(x0, y0))
    deco = 'road_J_121'
    np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (PASS, SHEET, COMP, deco), 'made\t' + PASS]
    for y, x in zip(*np.nonzero(body)):
        k = int(walk.v[y0 + y, x0 + x])
        if k >= G.C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (PASS, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0]]
    flow = cave_ponds.water(M, N, SimpleNamespace(tiles=D.WET[0], comp=D.WET[1]), out, PASS, D.WET[2])
    return lines + flow + [line.replace('\t0\t', '\t%d\t' % D.SINK_SLOT, 1) for line in flow] + ['sink\t%s\t%d\t%d' % (PASS, D.SINK_SLOT, D.SINK)]


def tidy(pics, info):
    """산길의 그림 규칙을 이 타일셋에 맞춘다: 풀밭은 한 가지, 고원 위에는 풀이 없고, 나무뿌리는 칸 층에 둔다. 통나무 자리에는 바위(brook 이 그 옆에 풀숲을 더한다)."""
    floor, main, top, depth = pics
    yy, xx = np.mgrid[:floor.shape[0], :floor.shape[1]]
    phase = xx % 4 + yy % 4 * 16
    inner = nd.binary_erosion(np.pad(info['t'], 1, mode='edge'), np.ones((3, 3), bool))[1:-1, 1:-1]
    floor[inner] = (L.TURF + phase)[inner]
    main[inner & (main >= STEP) & (main < STEP + 0x40)] = 0x8015
    main[(main >= STEP) & (main < STEP + 0x40)] = 1
    roots = np.isin(top, list(ROOTS)) & ~info['wall']
    main[roots & (main == 1)] = top[roots & (main == 1)]
    top[roots], depth[roots] = NONE, FLAT
    log = np.s_[D.LOG_ROW - 2:D.LOG_ROW + 1, D.LOG_COL - 1:D.LOG_COL + D.LOG + 1]
    top[log][np.isin(top[log], [*J.ROCK.values(), MARK])] = NONE
    boulder(pics, info, D.LOG_ROW, D.LOG_COL, {(dx, dy - 1): k for (dx, dy), k in J.ROCK.items()})


def boulder(pics, info, y, x, crag=THINGS['crag_h'][0]):
    """밑동이 (y, x) 인 바위. 따로 주지 않으면 반 칸 옮긴 것. 빈 자리와 물에 선 절벽 밑동 앞에만."""
    top, depth = pics[2:]
    ground = D.CREEK if pics[1][y, x] in D.WATER else info['lvl'][y, x]
    if all(0 <= x + dx < 32 and 0 <= y + dy < 32 and (top[y + dy, x + dx] == NONE or (top[y + dy, x + dx], k) in SOAKED) for (dx, dy), k in crag.items()):
        for (dx, dy), k in crag.items():
            main = int(pics[1][y + dy, x + dx])
            if G.C | 0x34 <= main < G.C | 0x58:         # 합성 칸의 벽면은 위 층에 깊이가 붙으면 앞에 선 인물 위로 올라온다: 같은 그림의 타일로 바꾼다
                pics[1][y + dy, x + dx] = (main & 0x7fff) + 0x0c
            top[y + dy, x + dx], depth[y + dy, x + dx] = SOAKED.get((top[y + dy, x + dx], k), k), ground + 1 - dy


def finish(pics, info):
    """물을 깐 뒤: 물에 선 절벽 밑동과 기슭 끝을 잇고, 한 칸짜리 막힌 자리에 반 칸 옮긴 바위를 놓는다."""
    floor, main, top, depth = pics
    yy, xx = np.mgrid[:floor.shape[0], :floor.shape[1]]
    water = D.WATER[yy % 4, xx % 4]
    stands = info['wall'] & shift(info['wet'], 0, 1) & (top == NONE)
    for i, k in D.SUNK.items():
        on = stands & ((main == k) | (main == 0x8000 + i - 0x0c))
        top[on], main[on] = k, water[on]
    ends = (top == J.FILLED[0x13]) & shift(info['wall'], 1, 0) & shift(np.isin(main, D.WATER), 0, -1)
    top[ends] = J.FILLED[0x11]
    lone = (main == MARK) | (top == MARK)
    main[main == MARK], top[top == MARK] = 1, NONE
    for y, x in np.argwhere(lone)[::-1]:
        boulder(pics, info, y, x)


def build(M, O, N, out, recs):
    """(maps.tsv 줄, report 줄). recs = [(장면, 머리말 4개)]."""
    lines, report = [], []
    for name, wd in recs:
        lines += road(M, O, N, out, wd)[0] if name == ROAD else pass_(M, O, N, out, wd)
        report.append((name, M.tag(wd[0]), '303', '-', '-', '-', '왕도도로 마법대학교 쪽(sophias_road.py): t%d(%d) c%d' % (SHEET, TILES, COMP)))
    return lines, report
