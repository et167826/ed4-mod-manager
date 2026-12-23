"""산포도숲(J#69·J#96)을 신4 나무 정령의 숲(배치 270·271·272·273, 타일셋 499·합성표 157) 그림으로 만든다."""
import importlib.util
import os
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as nd

import cave_ponds
import cave_scenes as CS
import jijiki_road as J
import road_scenes as R
import ship_scenes

WOOD, PASS = SCENES = ('J#69', 'J#96')
TILES, COMP = 499, 157
NORTH, SOUTH = 100, 101          # J#96 의 위아래 반쪽(J#69 의 화면 번호와 겹치지 않는 값)


def own(name):
    """신4_맵팩 의 규칙 파일을 이 길만의 사본으로 읽는다."""
    spec = importlib.util.spec_from_file_location('sanpodo_' + name, os.path.join(os.path.dirname(os.path.abspath(R.__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


F = own('freawood')
F.SCENE, F.TILES, F.COMP = WOOD, TILES, COMP
F.SEED, F.WAVE = 69, 5


class Rooms:
    """road_scenes 와 같되 화면마다 나드는 변이 이 숲의 것이다."""
    SIDES = {**dict(enumerate(R.SIDES)), 17: 'Dn', 18: 'Le', 19: 'Rw', NORTH: 'Ub', SOUTH: 'tD'}

    def __getattr__(self, name):
        return getattr(R, name)


F.R = Rooms()
SH, SW, PAD = F.SH, F.SW, F.PAD


# 막다른 방에서 흙길이 닿고 수관이 가로막지 않는 안쪽 끝
F.EXIT |= dict(n=(17, 7), e=(22, 11), w=(16, 6), b=(14, 5), t=(14, 2))
# 길 가운데의 막힌 자리에 선 나무(freawood.py 와 같은 꼴)
F.THINGS = {
    (10, 7): ((14, 11, 'big'), (23, 11, 'dead_h')), (6, 8): ((14, 11, 'dead'), (23, 11, 'small_h')), (8, 10): ((14, 11, 'small'), (23, 11, 'dead_h')),
    (8, 8): ((26, 6, 'small_h'), (19, 7, 'dead_h'), (14, 11, 'small_h')), (8, 12): ((26, 6, 'dead_h'), (19, 7, 'small_h'), (14, 11, 'dead_h')),
    (7, 14): ((10, 7, 'dead_h'), (15, 10, 'small_h')), (7, 12): ((15, 10, 'big'), (4, 13, 'dead_h')), (9, 8): ((15, 9, 'dead_h'),),
    (7, 8): ((20, 7, 'big'),), (9, 10): ((20, 7, 'dead'),),
    (9, 5): ((8, 5, 'small_h'), (10, 8, 'dead_h')), (7, 6): ((8, 5, 'dead_h'), (10, 8, 'small_h')),
    (1, 2): ((7, 12, 'small'),)}
F.OPEN = {(10, 10): (15, 0, 27, 11), (11, 7): (8, 8, 21, 13), (5, 8): (3, 3, 24, 10), (9, 12): (7, 6, 24, 11)}
# 위의 자리에 더해 비우는 줄마다의 오른쪽 끝(숲 가장자리가 곧지 않게)
JAGGED = {(10, 10): (31, 31, 31, 30, 28, 27, 27, 28, 30, 31, 31, 29)}
# 숲이 덮는 고원: 방 → 줄마다의 왼쪽 끝(오른쪽 화면 끝까지)
COPSE = {(10, 10): dict(enumerate((30, 29, 28, 28, 29, 30, 31, 31, 30, 29, 28, 28, 29), 1))}
F.CLIFF, F.BEVEL = {}, {}
# 구4 에서 밟고 올라서는 그루터기와 통나무(너비가 두 칸을 넘으면 한 칸씩 밀어 잇는다)
F.MOUNDS = {2: ((17, 7), (11, 10)), 5: ((16, 12), (17, 12), (18, 12), (19, 12)), 6: ((21, 4),), 16: ((15, 8),), 19: ((11, 7),), SOUTH: ((17, 2), (18, 2), (19, 2))}
MIDDLE = dict(zip((-2, -1, 0, 1), F.STACK[-4:]))         # 넓은 바위의 가운데 칸
F.STACK = F.STACK[:-4] + (0x79, 0x7f, 0x8d, 0x8e, 0x8f, 0x90, 0x9a, 0xee, 0xef, 0xfe, 0xff, 0x2b0, 0x2b2, 0x2bf, 0x2c3, 0x2c9, 0x2ca, 0x2d3, 0x2da, 0x2e3, 0x2ea, 0x2f3, 0x2fa, 0x301)

# 못: 방 → {칸 x: (물이 시작하는 줄, 숲이 덮기 시작하는 줄)}. 물이 시작하는 칸의 윗칸에 물가 턱이 놓인다
PONDS = {
    (5, 8): dict(zip(range(11, 23), ((12, 13), (11, 14), (10, 15), (9, 15), (9, 14), (10, 13), (10, 14), (11, 15), (11, 15), (12, 14), (12, 14), (13, 14)))),
    (9, 12): dict(zip(range(8, 26), ((13, 14), (12, 15), (12, 16), (12, 16), (13, 16), (13, 15), (12, 15), (11, 16), (11, 16), (12, 16), (12, 15), (13, 15), (13, 15), (11, 15), (11, 16), (12, 16),
                                     (12, 15), (13, 14)))),
    (7, 12): dict(zip(range(24, 31), ((11, 13), (10, 14), (10, 14), (11, 15), (14, 15), (14, 15), (15, 15)))),
    (7, 14): dict(zip(range(25, 32), ((15, 16), (14, 15), (12, 14), (11, 14), (11, 15), (11, 15), (11, 14))))}
# 벽의 앞면이 한 칸 폭으로 처지는 막힌 칸: 앞면은 윗줄에서 맺는다
TAILS = {(9, 12): (18, 8), (10, 10): (17, 10), (11, 7): (17, 10)}

# J#96: 개울과 다리. 구4 의 다리(난간까지 다섯 칸)는 신4 치브리가도(타일셋 308, 배치 421)의 나무다리와 너비가 같다
HALVES = {(1, 1): NORTH, (1, 2): SOUTH}
AREA, DOORS = (32, 32, 32, 32), ((47, 62), (47, 34))
BANK, CREEK = 8, 7                      # 설 수 있는 높이: 남쪽 기슭, 개울
BROOK = dict(zip(range(25), (12, 12, 12, 11, 11, 10, 10, 10, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 10, 10, 11, 11, 12, 12)))       # 칸 x: 물이 시작하는 줄
BROOK_END = {0: 18, 1: 18, 23: 17, 24: 16}      # 막힌 칸으로 이어지는 물의 끝 줄
BANKED = 20, 15          # 바위 모서리와 물가가 겹치지 않게 기슭으로 그리는 개울 가장자리 칸
BRIDGE_COLS, DECK_TOP, DECK_END = slice(12, 17), 7, 16      # 바닥이 시작하는 줄, 남쪽 기둥 밑이 놓이는 줄
TRAILS = (((16, -3), (15.5, 2), (15, 5), (14.5, 7)), ((14.5, 17), (12.5, 19), (8.5, 20.5), (9, 23.5), (11, 26.5), (14.5, 29), (16, 34)))        # 흙길이 지나는 점들
DECK_FROM = 308
DECK = dict(zip((*range(0x180, 0x187), 0x190, 0x191, 0x1a0, 0x1b0, 0x1c0), (*range(0x3c0, 0x3c8), *range(0x3d0, 0x3d4))))     # 치브리가도의 번호 → 이 숲이 안 쓰는 번호
SINK_SLOT, SINK = 20, CREEK * 16    # 배치 270 의 물 번호, 발이 잠기는 높이
FLOW = 270              # 물 흐름을 가진 배치
WATER, RIM, SUNK = 0x3b1, 0x336, (0x326, 0x3a1)         # 물, 북쪽 물가 턱과 그 밑의 물에 잠긴 벽


def layout(O, wd):
    """(걷기, 화면마다 설 수 있는 자리, 방 → 화면, 갈 수 있는 칸, 인물이 덮는 칸, 가장 낮은 땅, 밟고 올라서는 막힌 칸)."""
    walk = R.Walk(O.rec(wd[0]), O.rec(wd[3]))
    table = O.rec(wd[1])
    rooms = {(i % 16, i // 16): table[i * 10] & 31 for i in range(256) if not table[i * 10] & 0x80}
    shape = 16 * SH + 2 * PAD, 16 * SW + 2 * PAD
    go, body, low, perch = np.zeros(shape, bool), np.zeros(shape, bool), np.full(shape, 99), np.zeros(shape, bool)
    places = R.room_reach(walk, O.rec(wd[0]), table)
    for r, q in rooms.items():
        (x0, y0), ox, oy = F.Forest.at(r), (q & 3) * SW, (q >> 2) * SH
        for x, y, z in places[q]:
            s = np.s_[y0 + y - oy, x0 + x - ox:x0 + min(x - ox + 2, SW)]
            go[s], low[s] = True, np.minimum(low[s], z)
            body[y0 + max(0, y - oy - 3):y0 + y - oy + 1, s[1]] = True
            if any((x, y, k) in places[q] for k in range(z)):       # 땅에도 서고 그보다 높이도 서는 자리: 바로 앞에서 받치는 칸이 밟는 물건
                for i in (x, x + 1):
                    if walk.solid(i, y + 1, z - 1):
                        perch[y0 + y - oy + 1, x0 + i - ox] = True
    for r, q in rooms.items():      # 맵 밖으로 나가는 남쪽 길은 화면 밖까지 잇는다
        if 'D' in F.R.SIDES[q] and (r[0], r[1] + 1) not in rooms:
            x0, y0 = F.Forest.at(r)
            for a in (go, low):
                a[y0 + SH:y0 + SH + PAD, x0:x0 + SW] = a[y0 + SH - 1, x0:x0 + SW]
    return walk, places, rooms, go, body, low, perch & ~go


F.layout = layout


class Tiles(F.Tiles):
    def __init__(self, N, stacks=()):
        super().__init__(N, stacks)
        t = self.sheet
        assert not any(t[k][..., 3].any() for k in MIDDLE.values())
        whole = np.pad(np.concatenate([t[k + 1] for k, _ in F.MOUND_ROWS]), ((8, 8), (0, 0), (0, 0)))
        for j, k in MIDDLE.items():
            t[k] = whole[16 * (j + 2):16 * (j + 3)]
        for i, k in DECK.items():
            t[k] = N.tiles(DECK_FROM)[i]

    def map(self, s):
        """타일 자료: 옮겨 온 타일은 표시까지 원본 그대로."""
        b = self.N.map(s)
        if s == TILES:
            b, src = bytearray(b), self.N.map(DECK_FROM)
            for i, k in DECK.items():
                b[k * 772:k * 772 + 772] = src[i * 772:i * 772 + 772]
        return bytes(b)


F.Tiles = Tiles


def comp_index(comp):
    """{겹친 타일들: 합성 번호}."""
    out = {}
    for i, row in enumerate(comp):
        out.setdefault(tuple(int(v) for v in row[:14] if v), i)
    return out


class Forest(F.Forest):
    wade = False            # 물에 걸어 들어갈 수 있는가
    find, layers = None, None       # 합성표 COMP 의 {겹친 타일들: 번호}와 번호마다의 타일들

    def __init__(self, *a):
        super().__init__(*a)
        for r, (x, y) in TAILS.items():
            if r in self.rooms:
                at = self.at(r)[1] + y, self.at(r)[0] + x
                assert self.no_go(at) and self.kind[at] == F.FACE, '앞면이 아닌 칸'
                self.n[at[0] - 1, at[1]] = self.d[at[0] - 1, at[1]]
                self.kind[at], self.lvl[at], self.d[at], self.n[at] = F.TOP, self.lvl[at[0] + 1, at[1]], 0, 0
                self.bank[at] = self.toe[at] = False
        self.pond, self.veil = np.zeros(self.go.shape, bool), np.zeros(self.go.shape, bool)
        for r, cols in PONDS.items():
            if r not in self.rooms:
                continue
            ox, oy = self.at(r)
            for x, (top, leaf) in cols.items():
                self.pond[oy + top:oy + SH, ox + x] = True
                self.veil[oy + leaf:oy + SH, ox + x] = True
        assert not (self.pond & self.go).any(), '갈 수 있는 칸에 물'

    def no_go(self, at):
        return not self.go[at]

    def busy(self):
        tree, clear = super().busy()
        for r, ends in JAGGED.items():
            if r in self.rooms:
                ox, oy = self.at(r)
                for y, x in enumerate(ends):
                    clear[oy + y, ox + 20:ox + x + 1] = True
        return tree, clear

    def ground(self):
        super().ground()
        for r, (x, y) in TAILS.items():
            if r in self.rooms:
                self.middle[self.at(r)[1] + y, self.at(r)[0] + x] = True

    def waves(self, big):
        super().waves(big)
        self.near_pond = nd.binary_dilation(self.pond, np.ones((11, 5), bool)) & self.no
        self.notch |= self.near_pond & big
        self.bay = np.maximum(self.bay, np.clip(self.noise(2.4) * .5, 0, 1))

    def drop(self):
        """못은 고원도 숲도 아닌 칸으로 비워 둔다."""
        super().drop()
        self.wet = self.pond & ~self.veil
        self.cliff |= nd.binary_dilation(self.wet, np.array([[0, 1, 0], [0, 1, 0], [0, 0, 0]], bool))
        self.below |= self.veil
        for r, rows in COPSE.items():
            if r in self.rooms:
                ox, oy = self.at(r)
                for y, x in rows.items():
                    self.below[oy + y, ox + x:ox + SW] = self.no[oy + y, ox + x:ox + SW]
        self.notch &= ~self.pond
        self.rest &= ~self.pond

    def canopy(self):
        """물과 북쪽 물가는 숲이 덮지 않는다."""
        super().canopy()
        shore = nd.binary_dilation(self.wet, np.array([[0, 1, 0]] * 3 + [[0, 0, 0]] * 2, bool)) & ~self.veil
        if self.wade:
            shore |= nd.binary_dilation(self.pond, F.BOX3)
        beside = nd.binary_dilation(self.shade_leaf, np.ones((5, 5), bool)) & self.go & ~self.shade_leaf        # 언덕 덤불과 깊이가 다른 수관은 맞닿지 않게 뗀다
        self.leaf = F.R.opened(self.leaf & ~shore & ~beside, 2, 2)
        self.bend(shore | beside)
        self.cover = self.leaf & self.go

    def bend(self, keep):
        """여섯 칸 넘게 곧은 수관 가장자리는 가운데 두세 칸을 물리거나 내밀어 끊는다."""
        rng, leaf = np.random.default_rng([F.SEED, 11]), self.leaf
        tree, clear = self.busy()
        keep = keep | nd.binary_dilation(self.track | (self.step > 0) & self.go | tree, F.BOX3) | clear | self.hill | (self.base > 0) | self.bank | self.toe | self.cliff | self.middle | self.door & self.go
        fixed = self.no & ~self.wall & ~self.notch | self.shade_leaf | self.below
        bare = self.wall & ~leaf
        for _ in range(40):
            before = leaf.copy()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                a = leaf & ~F.shift(leaf, dx, dy) & self.screen
                for i, b, e in list(F.runs(a.T if dx else a)):
                    if e - b < 6:
                        continue
                    wide = int(rng.integers(2, 4))
                    m = int(rng.integers(b + 1, e - wide))
                    line = [(c, i) if dx else (i, c) for c in range(m, m + wide)]
                    out = [(y + dy, x + dx) for y, x in line]
                    if rng.random() < .5 and not any(keep[p] for p in out):
                        for p in out:
                            leaf[p] = True
                    elif not any(fixed[p] for p in line) and all(leaf[y - k * dy, x - k * dx] for y, x in line for k in (1, 2)):
                        for p in line:
                            leaf[p] = False
            leaf[:] = F.R.opened(leaf, 2, 2)
            if (leaf == before).all():
                break
        lab, _ = nd.label(self.wall & ~self.hill & ~leaf, F.BOX3)       # 물린 자리에 새로 드러난 작은 바위 조각은 다시 덮는다
        fresh = np.bincount(lab.ravel(), (bare == 0).ravel())[lab] > 0
        leaf |= (lab > 0) & fresh & (np.bincount(lab.ravel())[lab] < 14)

    def floors(self):
        super().floors()
        self.flood()

    def flood(self):
        """못의 물과 물가. 이웃 칸에 따라 쓰는 번호는 cave_ponds.py 와 같은 규칙이다(이 타일셋은 0x300 을 더한 번호)."""
        find, main = self.find, self.main
        wet, land = self.pond, ~self.pond
        n, e, s, w = (F.shift(land, *d) for d in ((0, -1), (1, 0), (0, 1), (-1, 0)))
        se, sw, ne, nw = (F.shift(wet, *d) for d in ((1, 1), (-1, 1), (1, -1), (-1, -1)))
        pic = np.where(wet, WATER, 0)

        def below(y, x, *ks):
            for k in ks:
                if not wet[y, x]:
                    return
                pic[y, x] = k
                y += 1
        for y, x in zip(*np.nonzero(land & ~s)):
            assert self.wade or self.no[y, x] and n[y, x], ('북쪽 물가가 막힌 칸이 아니거나 한 줄', x, y)
            below(y + 1, x, *((0x337, 0x3b2) if not w[y, x] else (0x335, 0x3b0) if not e[y, x] else SUNK))
        main[wet] = pic[wet]
        for y, x in zip(*np.nonzero(land)):
            k = 0
            if not s[y, x]:
                k = 0x327 if not w[y, x] else 0x325 if not e[y, x] else RIM
            elif not n[y, x]:
                main[y, x] = F.C | find[WATER, 0x347 if not w[y, x] else 0x345 if not e[y, x] else 0x356]
                continue
            elif not w[y, x]:
                k = 0x357
            elif not e[y, x]:
                k = 0x355
            elif se[y, x] or sw[y, x]:
                k = 0x383 if se[y, x] else 0x384
            elif ne[y, x] or nw[y, x]:
                k = 0x393 if ne[y, x] else 0x394
            else:
                continue
            main[y, x] = k

    def things(self):
        super().things()
        for r, q in self.rooms.items():
            ox, oy = self.at(r)
            spots = F.MOUNDS.get(q, ())
            for x, y in spots:
                if (x - 1, y) in spots:
                    for dy, k in MIDDLE.items():
                        at = oy + y + dy, ox + x
                        (self.top if dy < 0 else self.main)[at] = k
        self.sink_walls()

    def sink_walls(self):
        """위 층에 깊이를 적은 칸에서는 합성표의 층도 제 높이로 올라가 절벽이 앞에 선 인물을 덮는다.
        그런 칸은 합성 대신 타일 하나로 적어 칸 높이에 눕힌다."""
        for y, x in np.argwhere((self.depth != FLAT) & (self.main >= F.C) & (self.main != NONE)):
            tiles = [t for t in self.layers[int(self.main[y, x]) - F.C] if t != 1]        # 1 은 빈 타일
            if len(tiles) == 1:
                self.main[y, x] = tiles[0]
            elif self.leaf[y, x]:       # 잎에 다 덮인 물가
                assert tiles[0] == WATER and (self.leaf[y - 1, x] or not self.screen[y, x]), ('잎 가장자리와 겹친 물가', x, y)
                self.main[y, x] = WATER
            else:       # 물가선 밑의 물은 합성표의 마스크가 지우므로 합성을 두고 물건 쪽을 눕힌다
                self.depth[y, x] = FLAT


F.Forest = Forest


class Pass(Forest):
    """J#96: 북쪽 둔덕과 남쪽 기슭 사이로 개울이 흐르고 다리가 놓인다."""
    wade, creek = True, None

    def __init__(self, *a):
        super().__init__(*a)
        self.kind[self.kind == F.FACE] = F.TOP         # 높낮이가 바뀌는 자리는 다리와 물가뿐이다
        self.bank[:] = self.toe[:] = False
        self.pond = self.creek
        self.veil = np.zeros(self.go.shape, bool)

    def paths(self):
        """물가가 턱을 대신하고, 흙길은 TRAILS 를 따라 굽이친다."""
        super().paths()
        self.step[:] = 0
        ox, oy = self.at((1, 1))
        far = np.full(self.go.shape, 99.0)
        for line in TRAILS:
            p = np.array(line, float) + (ox, oy)
            for a, b in zip(p, p[1:]):
                for k in np.linspace(0, 1, 40):
                    x, y = a + (b - a) * k
                    far = np.minimum(far, np.hypot(self.xx + .5 - x, self.yy + .5 - y))
        bare = self.go & ~self.wall & ~self.rest & ~self.cliff & ~self.roots() & ~nd.binary_dilation(self.step > 0, F.BOX3) & ~nd.binary_dilation(self.pond, F.BOX3)
        self.track = F.R.drop_small(F.R.opened(J.rough((far + self.noise(1.4) * .5 < 1.7) & bare, self.rng) & bare, 2, 2), 12)
        self.swell &= ~nd.binary_dilation(self.track, F.BOX3)

    def grow(self, spots):
        """새싹과 꽃은 넓은 숲에서와 같은 성기기로 남긴다."""
        super().grow(spots)
        small = [p for p in spots if self.main[p] in F.SPROUTS + F.FLOWERS]
        for p in small[12:]:
            self.main[p] = 1

    def things(self):
        super().things()
        box = np.s_[PAD + SH + DECK_TOP:PAD + SH + DECK_END, PAD + SW + BRIDGE_COLS.start:PAD + SW + BRIDGE_COLS.stop]
        self.main[box], self.top[box], self.depth[box] = [DECK[k] for k in range(0x182, 0x187)], NONE, FLAT
        posts = [DECK[k] for k in (0x180, 0x190, *[0x191] * (DECK_END - DECK_TOP - 5), 0x1a0, 0x1b0, 0x1c0, 0x181)]
        for x in (box[1].start, box[1].stop - 1):
            self.top[box[0].start:box[0].stop + 1, x] = posts
            self.depth[box[0].stop, x] = FLAT


NONE, FLAT = F.NONE, F.FLAT


def pass_(M, O, N, out, wd, keep):
    """J#96 의 (maps.tsv 줄, 겹친 나무)."""
    rec, cp = O.rec(wd[0]), O.rec(wd[3])
    walk = R.Walk(rec, cp)
    (x0, y0, w, h, places), = CS.screens((AREA, DOORS), walk, rec, None)
    shape = 16 * SH + 2 * PAD, 16 * SW + 2 * PAD
    go, body, low, perch = np.zeros(shape, bool), np.zeros(shape, bool), np.full(shape, 99), np.zeros(shape, bool)
    ox, oy = Forest.at((1, 1))
    dx, dy = ox - x0, oy - y0
    for x, y, z in places:
        s = np.s_[y + dy, x + dx:x + dx + 2]
        go[s], low[s] = True, np.minimum(low[s], z)
        body[y + dy - 3:y + dy + 1, s[1]] = True
        if any((x, y, k) in places for k in range(z)):
            for i in (x, x + 1):
                if walk.solid(i, y + 1, z - 1):
                    perch[y + dy + 1, i + dx] = True
    logs = np.zeros(shape, bool)
    for x, y in F.MOUNDS[SOUTH]:
        logs[oy + SH + y, ox + x:ox + x + 2] = True
    creek = go & (low == CREEK)
    for x, top in BROOK.items():
        col = creek[oy:oy + 2 * SH, ox + x]
        end = BROOK_END.get(x, np.nonzero(col)[0].max() + 1 if col.any() else DECK_END - 1)
        creek[oy + top:oy + end, ox + x] = True
    low[creek] = BANK
    creek[oy + BANKED[1], ox + BANKED[0]] = False
    deck = np.s_[oy + DECK_TOP:oy + DECK_END + 1, ox + BRIDGE_COLS.start:ox + BRIDGE_COLS.stop]
    go[deck] = True
    low[deck] = BANK
    low[oy + DECK_TOP:oy + DECK_TOP + 3, deck[1]] = BANK + 1
    for a in (go, low):             # 위아래 출구는 화면 밖까지
        a[oy - PAD:oy, ox:ox + SW] = a[oy, ox:ox + SW]
        a[oy + 2 * SH:oy + 2 * SH + PAD, ox:ox + SW] = a[oy + 2 * SH - 1, ox:ox + SW]
    Pass.creek = creek
    f = Pass(go, body, low, HALVES, PASS_SEED, np.zeros(shape, bool), perch & ~go & logs).paint()
    if keep is not None:
        keep.append(f)
    cells = J.blank(walk)
    for r in HALVES:
        x, y = x0, y0 + (r[1] - 1) * SH
        for a, b in zip(cells[1:], f.cut(r)):
            a[y:y + SH, x:x + SW] = b
    deco = 'road_J_96'
    np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (PASS, TILES, COMP, deco), 'made\t' + PASS]
    layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
    for y, x in zip(*np.nonzero(body[oy:oy + h, ox:ox + w])):
        k = int(walk.v[y0 + y, x0 + x])
        if k >= F.C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (PASS, x0 + x, y0 + y, i) for i in np.nonzero(layers[(k >> 6) & 511][:14])[0]]
    return lines + ['sink\t%s\t%d\t%d' % (PASS, SINK_SLOT, SINK)], f


PASS_SEED = 96


def build(M, O, N, out, recs, keep=None):
    """(maps.tsv 줄, report 줄). keep = 그린 Forest 를 담을 목록."""
    lines, report, stacks = [], [], {}
    Forest.find = comp_index(N.comp(COMP))
    Forest.layers = [[int(v) for v in row[:14] if v] for row in N.comp(COMP)]
    look = SimpleNamespace(tiles=TILES, comp=COMP)
    spare = F.STACK
    for name, wd in recs:
        got = []
        if name == WOOD:
            a, b = F.build(M, O, N, out, wd, got)
        else:
            a, f = pass_(M, O, N, out, wd, got)
            b = [(PASS, M.tag(wd[0]), '270', '-', '-', '-', '산포도숲 앞길(sanpodo.py): t%d c%d road_J_96' % (TILES, COMP))]
        lines += a + cave_ponds.water(M, N, look, out, name, FLOW)
        report += b
        stacks |= got[0].stacks
        F.STACK = spare[len(stacks):]
        if keep is not None:
            keep += got
    F.STACK = spare
    ship_scenes.write_new4_set(M, Tiles(N, stacks), out, TILES, COMP)
    return lines, report
