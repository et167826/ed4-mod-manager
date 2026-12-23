"""프레아우드(J#46)를 신4 프레아우드(배치 275·419, 타일셋 498·합성표 157) 그림으로 만든다.

방을 지도에 놓인 자리대로 한 장에 펴서 한꺼번에 그리고 방마다 잘라 maps.tsv room 줄로 준다. 같은 화면을 쓰는 방도 그림이 다르고
이웃 방과는 절벽·수관·흙길이 그대로 이어진다.
  - 갈 수 있는 칸: 이끼 낀 땅. 벽 밑에는 밝은 풀, 가운데로 흙길, 군데군데 키 큰 풀
  - 길 가장자리: 구4 처럼 수관이 갈 수 있는 땅 위까지 덮고, 그 밑으로 들어간 인물은 가려진다
  - 막힌 칸: 바위벽으로 둘러싸인 고원과 그 위를 덮는 수관. 수관은 군데군데 물러나 흙과 테두리 돌이 드러나고 벽 앞으로 늘어지기도 한다
  - 고원이 안 들어가는 막힌 칸: 길가는 늘어진 수관, 길 가운데는 나무나 작은 바위 언덕
  - 바닥 높이가 바뀌는 자리: 벽과 같은 돌 테두리와 앞면으로 구4 의 단 수만큼 턱을 그린다(이 타일셋에는 턱이 없어 벽 테두리에서 흙을 비워 쓴다)
걷는 판정·높이는 구4 그대로다.
"""
import os
from collections import defaultdict

import numpy as np
from scipy import ndimage as nd

import baldk_west as B
import cathedral_scenes as K
import jijiki_road as J
import king_road as Q
import road_scenes as R
import ship_scenes
from cathedral_scenes import FACE, TOP
from road_scenes import FLAT, H, KEEP_OLD, NONE, W, ring, shift

SCENE, TILES, COMP = 'J#46', 498, 157
SEED = 45
WAVE = 45         # 큰 물결의 난수
# 바닥 4×4 무늬의 첫 타일
MOSS, TRACK, GRASS = 0x84, 0xc0, 0xc4
MOSS_RING, TRACK_RING = 0xd8, 0x08
MOSS_EDGE = (0xd8, 0xda, 0xe8, 0xea, 0xf8, 0xfa)
C = 0x8000
SH, SW, PAD = 16, 32, 16
BOX3 = np.ones((3, 3), bool)
# 수관: 바깥 테두리 한 겹, 그 안쪽 한 겹, 가운데 3×3 무늬
LEAF, LEAF_IN, LEAF_CORE = 0xa8, {(0, 0): 0xab, (0, 1): 0xac, (0, 2): 0xad, (1, 0): 0xbb, (1, 2): 0xbd, (2, 0): 0xcb, (2, 1): 0xcc, (2, 2): 0xcd}, 0xdb
# 키 큰 풀의 윗줄·가운뎃줄·아랫줄(합성 번호의 왼쪽 칸)
TUFT = (0x70, 0x60, 0x80)
SPROUTS, FLOWERS = (2, 3, 4), (0x81, 0x82, 0x83)


def block(rows, x0, y0):
    return {(x + x0, y + y0): t for y, r in enumerate(rows) for x, t in enumerate(r) if t}


# 나무: 기준은 뿌리 아랫줄의 줄기 왼쪽 칸. 줄기는 두 칸 너비이고, 한 줄 위(뿌리 윗줄)가 막힌 칸에 놓인다. TRUNK = 큰 나무 밑동의 두 장이 겹치는 칸(빈 번호에 만든다)
TRUNK = 0x1c4
ROOT = [[0x4c, 0x4d, 0x4e, 0x4f], [0x5c, 0x5d, 0x5e]]
TREES = dict(
    big={**block([[0, 0, 0x102, 0x103, 0x104], *([0x110 + 16 * j + i if 0x110 + 16 * j + i not in (0x110, 0x116, 0x126, 0x140) else 0 for i in range(7)] for j in range(4))], -2, -6),
         **block([ROOT[0] + [0x155], ROOT[1]], -1, -1), (2, -1): TRUNK},
    small={**block([[0x107 + 16 * j + i if 0x107 + 16 * j + i not in (0x107, 0x137) else 0 for i in range(5)] for j in range(4)], -1, -5), **block(ROOT, -1, -1)},
    dead={**block([[0, 0xd, 0xe, 0xf], [0x1c, 0x1d, 0x1e, 0x1f], [0x2c, 0x2d, 0x2e, 0x2f], [0, 0x3d, 0x3e, 0x3f]], -1, -5), **block(ROOT, -1, -1)})
FOOT = ((-1, 0), (0, 0), (1, 0), (0, -1))
# 길 위 턱의 테두리(벽 테두리 번호 → 빈 번호)
RIM = {0x30: 0x30c, 0x31: 0x30d, 0x32: 0x30e, 0x20: 0x30f, 0x22: 0x31c, 0x23: 0x31d, 0x24: 0x31e,
       0x10: 0x31f, 0x11: 0x32c, 0x12: 0x32d, 0x13: 0x32e, 0x14: 0x32f}
K_RIM = {K.RIM[a]: RIM[b] for a, b in ((0x5a, 0x30), (0x5b, 0x31), (0x3a, 0x32), (0x77, 0x20), (0x67, 0x22), (0x6e, 0x23), (0x6f, 0x24))}
K_RIM |= {a: RIM[b] for a, b in zip((K.BACK_W, K.BACK_N, K.BACK_E, K.BACK_IN_W, K.BACK_IN_E), (0x10, 0x11, 0x12, 0x13, 0x14))}
SPARE = (0x33c, 0x33d, 0x33e, 0x33f, 0x34c, 0x34d, 0x34e, 0x34f, 0x35c, 0x35d, 0x35e, 0x35f, 0x36c, 0x36d, 0x36e, 0x36f, 0x37c, 0x37d, 0x37e, 0x37f, 0x38c, 0x38d, 0x38e, 0x38f, 0x39c, 0x39d,
         0x39e, 0x39f, 0x3ac, 0x3ad, 0x3ae, 0x3af, 0x3bc, 0x3bd, 0x3be, 0x3bf, 0x3cc, 0x3dc, 0x3ec, 0x3fc, 0x147, 0x148, 0x149, 0x14a, 0x14b, 0x157, 0x158, 0x159, 0x15a, 0x15b, 0x162, 0x163,
         0x16a, 0x16b, 0x16c, 0x173, 0x183, 0x193, 0x194, 0x195, 0x196, 0x1a2, 0x1a3, 0x1a4, 0x1a6, 0x1b2, 0x1b3, 0x1b4, 0x1b6, 0x1c0, 0x1c1, 0x1c2, 0x1c3)
# 한 칸짜리 막힌 자리에 서는 나무: 줄기 가운데가 그 칸 가운데에 오게 왼쪽으로 반 칸 민다. (왼쪽 타일, 오른쪽 타일) → 빈 번호
HALVES = {n: {(x, y): (TREES[n].get((x, y), 0), TREES[n].get((x + 1, y), 0)) for a, y in TREES[n] for x in (a - 1, a)} for n in ('small', 'dead')}
SPARE += (0x10c, 0x13c, 0x150, 0x15f, 0x1e9, 0x1f9, 0x219, 0x27b, 0x27f, 0x283, 0x288, 0x28a, 0x28b, 0x28f, 0x290, 0x292, 0x298, 0x29a, 0x29b, 0x29f, 0x2a0, 0x2aa, 0x2ab)
HALF = dict(zip(sorted({p for t in HALVES.values() for p in t.values()}), SPARE))
STACK = SPARE[len(HALF):-8]       # 나무를 잎이나 다른 나무 위에 겹친 그림을 만드는 빈 번호
TREES |= {n + '_h': {at: HALF[p] for at, p in t.items()} for n, t in HALVES.items()}
# 한 칸 너비로 내민 수관(위로, 아래로, 왼쪽으로, 오른쪽으로): 모서리 두 장을 반씩 붙인다
TIP = {(0, -1): 0x1cd, (0, 1): 0x1ce, (-1, 0): 0x1cf, (1, 0): 0x1d9}
EXIT = dict(L=(0, 7), R=(31, 7), U=(16, 0), D=(16, 15))         # 흙길이 변과 만나는 칸

# 길 가운데의 바위 언덕이 있는 화면. 왼쪽은 앞면 세 줄로 높여 올라설 수 있는 낮은 땅과 구별하고, 그 낮은 땅 앞의 오른쪽 끝(HUMP_LOW 부터)은 두 줄로 두어 덤불로 덮는다
HUMP, HUMP_X, HUMP_LOW = 6, (15, 22), 21
BUSH = (20, 6, 3, 3)      # 덤불의 왼쪽 위 칸과 너비, 높이
# 길 가운데의 막힌 자리에 선 나무: 방 → (x, y, 종류). 줄기가 막힌 칸을 벗어나지 않게 막힌 줄의 한 줄 밑을 기준으로 놓는다. 뒤에 선 나무부터 적는다
THINGS = {
    (10, 0): ((13, 11, 'dead_h'),),
    (9, 3): ((15, 10, 'small'), (4, 13, 'dead_h')), (8, 6): ((15, 10, 'dead'), (4, 13, 'small_h')), (7, 8): ((15, 10, 'small'), (4, 13, 'dead_h')), (5, 9): ((15, 10, 'dead'), (4, 13, 'small_h')),
    (9, 6): ((16, 8, 'dead_h'), (19, 10, 'small_h')), (7, 9): ((15, 9, 'small_h'),),
    (6, 9): ((26, 6, 'small_h'), (19, 7, 'dead_h'), (14, 11, 'small_h')), (6, 12): ((26, 6, 'dead_h'), (19, 7, 'small_h'), (14, 11, 'dead_h')),
    (9, 10): ((14, 11, 'dead'), (23, 11, 'small_h')), (7, 12): ((14, 11, 'small'), (23, 11, 'dead_h')),
    (8, 10): ((21, 9, 'small'), (18, 12, 'dead'))}
# 구4 에서 밟고 올라서는 그루터기 자리의 한 단 높은 땅: 화면 번호 → 막힌 두 칸의 왼쪽 칸
MOUNDS = {2: ((17, 7), (11, 10)), 4: ((16, 6), (17, 9)), 6: ((21, 4),), 13: ((15, 9),)}
MOUND_ROWS = ((0x10, 0x12), (0x30, 0x32), (0x60, 0x62))        # 윗면 두 줄과 앞면 한 줄. 통째로 반 칸 내려 네 줄에 담는다
MOUND = {(i, j - 2): SPARE[-8 + 2 * j + i] for j in range(4) for i in range(2)}


# 수관을 내밀지 않는 자리(이벤트 인물이 서는 곳): 방 → (x0, y0, x1, y1)
OPEN = {(10, 6): (9, 0, 25, 11), (4, 15): (5, 7, 23, 15)}
# 길 남쪽의 낭떠러지: 방 → (첫 칸 x, 칸마다 그 밑으로 보이는 숲의 우듬지가 시작하는 줄). 걷는 땅 끝의 테두리에서 바위벽이 바로 떨어진다
CLIFF = {(4, 15): (5, (12, 12, 13, 13, 14, 14, 14, 15, 15, 14, 14, 15, 15, 15, 14, 14, 13, 12, 12))}
# 골의 네모난 귀를 깎는 칸: 방 → (x, 윗땅의 마지막 줄). 그 밑 한 줄이 앞면
BEVEL = {(4, 15): ((9, 7), (11, 7), (20, 6))}
SHORT = {0x30: 0x1c7, 0x31: 0x1c8, 0x32: 0x1c9, 0x20: 0x201, 0x22: 0x1c6}         # 밑에 앞면이 없는 테두리, 벽 밑에서 시작하는 옆 테두리(빈 번호)

# 테두리 돌의 아래 끝(0x20 은 위 끝)이 지나는 점들
STONE_END = {0x30: ((0, 0), (2, 3), (4, 9), (8, 11), (11, 12), (15, 16)), 0x31: ((0, 12), (4, 11), (8, 14), (11, 13), (15, 12)), 0x32: ((0, 13), (6, 11), (10, 10), (13, 8), (15, 1)),
             0x20: ((0, 9), (3, 4), (6, 2), (9, 1), (12, 3), (15, 7)), 0x22: ((0, 7), (3, 3), (6, 1), (9, 2), (12, 4), (15, 9))}


class Tiles:
    """N 과 같되 타일셋 TILES 의 빈 번호에 턱 테두리와 반 칸 민 나무, 겹친 나무를 넣어 준다."""
    def __init__(self, N, stacks=()):
        self.N, self.sheet = N, N.tiles(TILES).copy()
        t = self.sheet
        assert len(HALF) == len({p for t in HALVES.values() for p in t.values()})
        assert not any(t[k][..., 3].any() for k in (*RIM.values(), *STACK, *HALF.values(), *TIP.values()))
        assert not t[TRUNK][..., 3].any()
        t[TRUNK] = np.where(t[0x154][..., 3:] > 127, t[0x154], t[0x4f])
        for i, k in RIM.items():
            t[k] = J.bare_rim(t[i], i)
        for (a, b), k in HALF.items():
            t[k] = np.concatenate([t[i][:, c] if i else np.zeros((16, 8, 4), t.dtype) for i, c in ((a, np.s_[8:]), (b, np.s_[:8]))], 1)
        yy, xx = np.mgrid[:16, :16]
        for i, k in SHORT.items():
            assert not t[k][..., 3].any() and k not in (*RIM.values(), *STACK, *TIP.values())
            t[k] = t[RIM[i]]
            at = np.interp(np.arange(16), *zip(*STONE_END[i]))
            t[k][..., 3] = t[k][..., 3] * np.clip((yy - at) / 2 if i in (0x20, 0x22) else 1 - (yy - at) / 3, 0, 1)
        tl, tr, bl, br = (t[LEAF + i] for i in (0, 2, 32, 34))
        for d, (a, b) in {(0, -1): (tl, tr), (0, 1): (bl, br), (-1, 0): (tl, bl), (1, 0): (tr, br)}.items():
            t[TIP[d]] = np.concatenate([a[:, :8], b[:, 8:]], 1) if d[1] else np.concatenate([a[:8], b[8:]])

        assert not any(t[k][..., 3].any() for k in MOUND.values())
        for (i, j), k in MOUND.items():
            whole = np.pad(np.concatenate([t[row[i]] for row in MOUND_ROWS]), ((8, 8), (0, 0), (0, 0)))
            t[k] = whole[16 * (j + 2):16 * (j + 3)]
        for (a, b), k in dict(stacks).items():
            t[k] = np.where(t[a][..., 3:] > 127, t[a], t[b])

    def tiles(self, s):
        return self.sheet if s == TILES else self.N.tiles(s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def leaves(q, yy, xx):
    """수관 q 의 타일, 0 = 없음."""
    out = np.where(q, ring(q, LEAF, LEAF + 17), 0)
    deep = q & nd.binary_erosion(q, BOX3, border_value=1)
    r = ring(deep, 0, 0)
    for (j, i), k in LEAF_IN.items():
        out[deep & (r == 16 * j + i)] = k
    core = deep & (ring(deep, 1, 0) == 0)
    return np.where(core, LEAF_CORE + xx % 3 + yy % 3 * 16, out)


def heights(go, low):
    """길의 (종류, 높이, 앞면의 줄, 앞면 줄 수, 앞면인 막힌 칸, 밑동만 이어 준 막힌 칸). 막힌 칸을 사이에 둔 턱은 아래 땅 바로 위의 막힌 칸들이 앞면이다."""
    v = np.where(go, low - 1, 0)
    for x in range(go.shape[1]):
        ys = np.nonzero(go[:, x])[0]
        for a, b in zip(ys, ys[1:]):
            drop = v[a, x] - v[b, x]
            if b - a > 1 and 0 < drop <= b - a - 1 <= 4:
                v[a:b, x] = v[a, x]
                v[b - drop:b, x] = v[a, x] - np.arange(drop)
    kind, lvl, d, n = K.levels(go, v)
    bank = (kind == FACE) & ~go
    K.fill_levels(kind, lvl, d, n)
    foot = np.zeros(go.shape, bool)
    # 높은 땅 바로 밑의 막힌 칸은 앞면으로 잇는다
    for y, x in zip(*np.nonzero(~go[1:-1] & go[:-2] & (kind[1:-1] == TOP) & (kind[:-2] == TOP) & go[2:])):
        y += 1
        if lvl[y - 1, x] > v[y + 1, x]:
            kind[y, x], lvl[y, x], d[y, x], n[y, x], foot[y, x] = FACE, lvl[y - 1, x], 1, 1, True
    # 아랫줄이 길에 막혀 빠진 앞면은 그 줄에서 밑동으로 맺는다
    n = np.where((kind == FACE) & ~((shift(kind, 0, 1) == FACE) & (shift(lvl, 0, 1) == lvl)), d, n)
    return kind, lvl, d, n, bank, foot & ~bank


def runs(a):
    """a 의 줄마다 이어진 구간 (줄, 처음, 끝+1)."""
    e = np.diff(np.pad(a.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    for y in np.nonzero(e.any(1))[0]:
        yield from ((y, p, q) for p, q in zip(np.nonzero(e[y] > 0)[0], np.nonzero(e[y] < 0)[0]))


class Forest:
    def __init__(self, go, body, low, rooms, seed, old_leaf, perch):
        self.perch = perch
        self.old_leaf = old_leaf
        self.go, self.body, self.rooms, self.rng = go, body, rooms, np.random.default_rng(seed)
        self.h, self.w = go.shape
        self.yy, self.xx = np.mgrid[:self.h, :self.w]
        self.phase = self.xx % 4 + self.yy % 4 * 16
        self.screen = np.zeros(go.shape, bool)
        for r in rooms:
            x, y = self.at(r)
            self.screen[y:y + SH, x:x + SW] = True
        self.lo = low
        self.kind, self.lvl, self.d, self.n, self.bank, self.toe = heights(go, low)
        kind, lvl, d, n = self.kind, self.lvl, self.d, self.n
        for r, at in BEVEL.items():
            ox, oy = self.at(r)
            for x, y in at:
                kind[oy + y, ox + x], d[oy + y, ox + x], n[oy + y, ox + x] = TOP, 0, 0
                s = oy + y + 1, ox + x
                kind[s], lvl[s], d[s], n[s] = FACE, lvl[oy + y, ox + x], 1, 1
                self.toe[s] = not go[s]
        self.cliff, self.below = np.zeros(go.shape, bool), np.zeros(go.shape, bool)
        for r, (x0, tops) in CLIFF.items():
            ox, oy = self.at(r)
            for x, top in enumerate(tops, x0):
                y = np.nonzero(go[oy:oy + SH, ox + x])[0].max() + 1
                if kind[oy + y, ox + x] == FACE and kind[oy + y - 1, ox + x] == TOP and lvl[oy + y - 1, ox + x] < lvl[oy + y, ox + x]:
                    y += 1
                s, rows = np.s_[oy + y:oy + SH + 1, ox + x], SH + 1 - y
                kind[s], lvl[s], d[s], n[s] = FACE, lvl[oy + y - 1, ox + x], np.arange(1, rows + 1), rows + 1
                self.cliff[s], self.below[oy + top:oy + SH + 1, ox + x] = True, True

    @staticmethod
    def at(r):
        return PAD + r[0] * SW, PAD + r[1] * SH

    def noise(self, s):
        return R.noise(self.rng, self.h, self.w, s)

    def paint(self):
        self.ground()
        self.drop()
        self.paths()
        self.canopy()
        self.floors()
        self.things()
        return self

    def ground(self):
        """고원과 벽. 길 가운데의 막힌 자리(middle)는 따로 둔다."""
        self.no = ~self.go
        self.foot = np.zeros(self.go.shape, int)        # 그 언덕 앞면의 밑동 줄
        self.base = np.zeros(self.go.shape, int)        # 앞면까지 넣은 것
        self.shade_leaf = np.zeros(self.go.shape, bool)
        lab, _ = nd.label(self.no, BOX3)
        small = np.isin(lab, np.nonzero(np.bincount(lab.ravel()) < 120)[0])
        self.middle = small & self.no & ~self.bank
        big = self.no & ~self.bank & ~self.middle
        self.waves(big)
        t = B.high_ground(big & ~self.notch, 8)
        knoll = np.zeros(self.go.shape, bool)
        bank = np.full(self.go.shape, 9)          # 앞면에서 몇째 줄인가(1 = 첫 줄, 2 = 가운데, 3 = 밑동), 0 = 윗면
        for r, q in self.rooms.items():
            if q != HUMP:
                continue
            ox, oy = self.at(r)
            for x in range(HUMP_X[0], HUMP_X[1] + 1):
                e = np.nonzero(self.middle[oy + 5:oy + 11, ox + x])[0].max() + 5
                rows, top = ((2, 3), 6) if x >= HUMP_LOW else ((1, 2, 3), 4 if x < 17 else 5)
                f = oy + e - len(rows) + 1
                knoll[oy + top:f, ox + x] = True
                bank[oy + top:f, ox + x], bank[f:oy + e + 1, ox + x] = 0, rows
                self.foot[oy + top:f, ox + x] = oy + e
                self.base[oy + top:oy + e + 1, ox + x] = oy + e
                self.middle[oy + 4:oy + e + 1, ox + x] = False
            x, y, w, h = BUSH
            self.shade_leaf[oy + y:oy + y + h, ox + x:ox + x + w] = True
        self.middle |= self.perch
        self.hill = self.base > 0
        self.t = t
        self.rim, seam = Q.rims(t, self.rng)
        self.face = Q.faces(t, seam)
        left, right = shift(bank, -1, 0), shift(bank, 1, 0)
        low = 16 * bank + np.where(right > bank, 0x32, np.where(left > bank, np.where((bank < 3) | (right == 3), 0x30, 0x36), np.where(right < bank, 0x33, 0x31)))
        low = np.where((bank > 0) & (bank < 9), low, 0)
        self.t = t = t | knoll
        self.rim = np.where(knoll, R.rims(knoll), self.rim)
        self.face = np.where(low > 0, low, self.face)
        self.wall = t | (self.face > 0)
        self.middle &= ~self.wall

    def busy(self):
        """(나무가 차지하는 칸, 수관을 내밀지 않는 이벤트 자리)."""
        go = self.go
        tree, clear = np.zeros(go.shape, bool), np.zeros(go.shape, bool)
        for r in self.rooms:
            ox, oy = self.at(r)
            for x, y, sort in THINGS.get(r, ()):
                for dx, dy in TREES[sort]:
                    tree[oy + y + dy, ox + x + dx] = True
            for x, y in MOUNDS.get(self.rooms[r], ()):
                tree[oy + y - 2:oy + y + 2, ox + x:ox + x + 2] = True
                clear[oy + max(y - 4, 0):oy + y + 3, ox + x - 2:ox + x + 4] = True
            if r in OPEN:
                x0, y0, x1, y1 = OPEN[r]
                clear[oy + y0:oy + y1 + 1, ox + x0:ox + x1 + 1] = True
        return tree, clear

    def nook(self):
        """높은 땅에 올라선 인물이 차지하는 칸."""
        out = np.zeros(self.go.shape, bool)
        for r, q in self.rooms.items():
            ox, oy = self.at(r)
            for x, y in MOUNDS.get(q, ()):
                out[oy + y - 4:oy + y + 1, ox + x - 1:ox + x + 3] = True
        return out

    def roots(self):
        """나무뿌리 두 줄과 높은 땅이 놓이는 칸."""
        out = np.zeros(self.go.shape, bool)
        for r in self.rooms:
            ox, oy = self.at(r)
            for x, y, sort in THINGS.get(r, ()):
                for dx, dy in TREES[sort]:
                    if dy > -2:
                        out[oy + y + dy, ox + x + dx] = True
            for x, y in MOUNDS.get(self.rooms[r], ()):
                out[oy + y - 1:oy + y + 2, ox + x - 1:ox + x + 3] = True       # 둘레 한 칸은 풀밭
        return out

    def waves(self, big):
        """큰 물결. swell = 길 쪽으로 서너 칸 나온 큰 수관, bay = 수관이 깊이 물러나는 정도(0~1), notch = 절벽 선을 한두 칸씩 물려 꺾는 칸.
        흙길은 swell 을 비켜 굽이친다."""
        go, rng = self.go, np.random.default_rng([SEED, WAVE])
        tree, clear = self.busy()
        shut = nd.binary_dilation((self.kind == FACE) & go | tree, BOX3) | nd.binary_dilation(self.middle, np.ones((5, 5), bool)) | clear | self.toe | self.bank | self.middle
        self.door = np.zeros(go.shape, bool)       # 방과 방이 만나는 데는 늘 트여 있다
        for r, q in self.rooms.items():
            ox, oy = self.at(r)
            for side in R.SIDES[q]:
                x, y = EXIT[side]
                m = 3 if side in 'LR' else 2
                self.door[oy + y - 2:oy + y + (4 if m == 3 else 3), ox + x - m:ox + x + m + 1] = True
        shut |= self.door & go
        rough = R.noise(rng, self.h, self.w, 1.0)
        near = nd.distance_transform_cdt(~go, 'chessboard')
        self.swell, self.bay, self.notch = np.zeros(go.shape, bool), np.zeros(go.shape), np.zeros(go.shape, bool)

        doors = {r: [EXIT[side] for side in R.SIDES[q]] for r, q in self.rooms.items()}

        def parts():
            """방마다 첫 문에서 이어지지 않는 문의 수(네 칸 너비, 세 칸 너비로 지나갈 때)."""
            out = []
            for wide in (4, 3):
                free = nd.binary_erosion(go & ~self.swell, np.ones((wide, wide), bool))
                for r, at in doors.items():
                    ox, oy = self.at(r)
                    lab, _ = nd.label(free[oy:oy + SH, ox:ox + SW])
                    near_door = [set(np.unique(lab[max(y - 3, 0):y + 4, max(x - 3, 0):x + 4])) - {0} for x, y in at]
                    out.append(sum(not near_door[0] & g for g in near_door))
            return np.array(out)
        count = parts()
        spots = list(zip(*np.nonzero(big & nd.binary_dilation(go, BOX3) & self.screen)))
        rng.shuffle(spots)
        tops, bays = [], []
        far = lambda y, x, ps: min((np.hypot(y - a, x - b) for a, b in ps), default=99)
        for y, x in spots:
            if far(y, x, tops) < 8.5:
                continue
            size, out = rng.uniform(4, 5.6), rng.uniform(3, 4.6)
            m = 11
            box = np.s_[max(y - m, 0):y + m + 1, max(x - m, 0):x + m + 1]
            gone = np.hypot(self.yy[box] - y, self.xx[box] - x)
            j, i = np.unravel_index(np.argmin(np.where(near[box] >= size - out, gone, 99)), gone.shape)
            cy, cx = self.yy[box][j, i], self.xx[box][j, i]
            d = np.hypot((self.xx[box] - cx) / rng.uniform(1, 1.25), (self.yy[box] - cy) / rng.uniform(.85, 1.1)) + .6 * rough[box]
            before = self.swell.copy()
            while size > 3:
                q = d <= size
                if not (q & shut[box] & ~big[box]).any() and (q & go[box]).sum() > 9:
                    self.swell[box] |= q
                    if (parts() <= count).all():
                        tops.append((y, x))
                        break
                    self.swell[:] = before
                size -= .4
        for y, x in spots:
            if far(y, x, tops) > 5 and far(y, x, bays) > 6:
                bays.append((y, x))
                self.bay = np.maximum(self.bay, np.exp(-((self.yy - y) ** 2 + (self.xx - x) ** 2) / 2 / rng.uniform(2.5, 3.6) ** 2))
        self.tops, self.bays = tops, bays
        nook = self.nook()
        for dy, dx in ((0, 1), (0, -1), (-1, 0), (1, 0)):
            a = big & shift(go, dx, dy)
            for i, b, e in list(runs(a.T if dx else a)):
                c, deep = b, int(rng.integers(0, 3))
                while e - b > 3 and c < e:
                    n = int(rng.integers(1, 4)) if deep != 1 else int(rng.integers(1, 3))
                    for m in range(c, min(c + n, e)):
                        for k in range(deep):
                            p = (m, i - dx * k) if dx else (i - dy * k, m)
                            self.notch[p] = big[p] and not nook[p]
                    c += n
                    deep = 1 if deep != 1 else int(rng.choice((0, 2)))

    def drop(self):
        """낭떠러지 자리의 고원을 비우고 둘레의 테두리를 다시 고른다."""
        self.t &= ~self.cliff
        rim, _ = Q.rims(self.t & ~self.hill, np.random.default_rng(SEED))
        for r in CLIFF:
            ox, oy = self.at(r)
            box = np.s_[oy + 8:oy + SH, ox:ox + SW]
            self.rim[box] = rim[box]
        self.wall = self.t | (self.face > 0)
        self.bank |= self.cliff
        self.toe &= ~self.cliff
        self.middle &= ~(self.cliff | self.toe)
        self.rest = self.no & ~self.bank & ~self.middle & ~self.hill & ~self.wall & ~self.toe & ~self.notch     # 고원이 안 들어간 막힌 칸

    def canopy(self):
        """수관: 크기가 다른 둥근 덩이를 막힌 칸에 심어 합친다. 덩이는 고원 안에 머물기도 하고 벽과 길 위로 나오기도 하며, 길 위로 나온 데는 그 밑의 인물을 가린다.
        흙길, 턱, 나무, 바위 언덕, 이벤트 자리에 닿는 덩이는 자르지 않고 줄인다."""
        go, rest, rng = self.go, self.rest | self.notch, np.random.default_rng([SEED, 9])
        side = self.no & ~self.middle & ~self.hill & ~self.bank & ~self.toe
        tree, clear = self.busy()
        hard = self.track | (self.step > 0) & go | self.hill | (self.base > 0) | self.bank | self.toe | self.cliff | self.middle | tree
        keep = nd.binary_dilation(self.track | (self.step > 0) & go | tree, BOX3) | nd.binary_dilation(self.hill | (self.base > 0), np.ones((5, 5), bool)) | clear | hard
        keep = (keep | self.door & go) & ~rest
        near = nd.distance_transform_cdt(~go, 'chessboard').astype(float)
        mood, rough = R.noise(rng, self.h, self.w, 3.2), R.noise(rng, self.h, self.w, 0.8)
        old = nd.binary_dilation(self.old_leaf & go, np.ones((5, 5), bool))
        inside = nd.binary_dilation(self.screen, np.ones((5, 5), bool))
        leaf = self.t & (near > 6 + 2 * self.bay) | self.swell

        def lump(y, x, size, keep, over):
            """(y, x) 둘레의 둥근 덩이. 비울 칸에 닿으면 줄이고, 너무 작아지면 없다."""
            a, b, m = rng.uniform(1, 1.3), rng.uniform(.8, 1), 9
            box = np.s_[max(y - m, 0):y + m + 1, max(x - m, 0):x + m + 1]
            far = np.hypot((self.xx[box] - x) / a, (self.yy[box] - y) / b) + .55 * rough[box]
            while size > 1.7:
                q = far <= size
                if (q & keep[box]).sum() <= over * q.sum():
                    return box, q & ~keep[box]
                size -= .4
            return None

        def put(y, x, size, keep=keep, over=.06):
            got = lump(y, x, min(size, 6.5), keep, over)
            if got:
                leaf[got[0]] |= got[1]
            return got is not None
        spots = [p for p in zip(*np.nonzero(side & inside & (near < 7)))]
        rng.shuffle(spots)
        taken = np.zeros(go.shape, bool)
        for y, x in spots:
            if taken[y, x]:
                continue
            gap = int(rng.integers(2, 4))
            taken[y - gap:y + gap + 1, x - gap:x + gap + 1] = True
            out = 1 + 1.2 * mood[y, x] + rng.uniform(-.8, .8) + old[y, x] - 4.5 * self.bay[y, x]
            put(y, x, near[y, x] + min(out, 4))
        # 길이 없는데 땅이 화면 끝까지 이어지는 변은 숲으로 두툼하게 막는다
        for r, q in self.rooms.items():
            ox, oy = self.at(r)
            for way, x in (('L', 0), ('R', SW - 1)):
                if way in R.SIDES[q]:
                    continue
                for y in range(1, SH - 1, 2):
                    if go[oy + y, ox + min(x, SW - 4):ox + min(x, SW - 4) + 4].any():
                        put(oy + y, ox + x, rng.uniform(2.4, 3.6))
        # 고원이 안 들어간 막힌 칸은 모두 덮는다
        for y, x in spots:
            if rest[y, x] and not leaf[y, x]:
                put(y, x, rng.uniform(2, 3.2)) or put(y, x, 2.6, hard & ~rest, .3)
        # 갈 수 있는 땅과의 경계가 곧게 드러난 데는 덩이로 덮어 끊는다
        for _ in range(12):
            for dy, dx in ((0, 1), (0, -1), (-1, 0), (1, 0)):
                a = side & ~self.notch & shift((go | self.notch) & ~leaf, dx, dy) & inside
                for i, b, e in list(runs(a.T if dx else a)):
                    if e - b > (3 if dx else 4):
                        m, back = int(rng.integers(b + 1, e - 1)), int(rng.integers(0, 3))
                        y, x = (m, i - dx * back) if dx else (i - dy * back, m)
                        put(y, x, back + rng.uniform(1.6, 3))
        room = side | go & ~keep
        # 한 칸짜리 틈과 작은 흙 구멍을 메운다
        leaf |= nd.binary_closing(leaf, BOX3) & room
        lab, _ = nd.label(~leaf & side & ~self.notch)
        leaf |= (lab > 0) & (np.bincount(lab.ravel())[lab] < 10) & ~keep
        leaf = R.opened(leaf, 2, 2)
        for _ in range(12):         # 곧은 잎 가장자리는 한두 칸 내밀거나 물린다
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                a = leaf & ~shift(leaf, dx, dy) & inside
                for i, b, e in list(runs(a.T if dx else a)):
                    if e - b < 4:
                        continue
                    wide = min(int(rng.integers(1, 3)) + (e - b > 5), e - b - 2)
                    m = int(rng.choice((b, e - wide))) if rng.random() < .6 else int(rng.integers(b + 1, e - wide))
                    out = [(c, i + dx) if dx else (i + dy, c) for c in range(m, m + wide)]
                    cut = [(c, i) if dx else (i, c) for c in range(m, m + wide)]
                    if wide > 1 and rng.random() < .5 and all(room[p] for p in out):
                        for p in out:
                            leaf[p] = True
                    elif all(not rest[p] and leaf[p[0] - dy, p[1] - dx] and leaf[p[0] - 2 * dy, p[1] - 2 * dx] for p in cut):
                        for p in cut:
                            leaf[p] = False
            leaf = R.opened(leaf, 2, 2)
        for y, x in zip(*np.nonzero(rest & inside & ~nd.binary_dilation(R.opened(leaf, 3, 3), BOX3))):
            put(y, x, 2.6, hard & ~rest, .3)
        leaf &= nd.binary_dilation(R.opened(leaf, 3, 3), BOX3) | rest       # 두 칸 너비로 길게 늘어진 가닥은 자른다
        leaf = R.opened(leaf, 2, 2)
        lab, _ = nd.label(leaf)
        leaf &= (np.bincount(lab.ravel())[lab] > 40) | np.isin(lab, np.unique(lab[rest]))
        for _ in range(3):          # 잎 사이로 홀로 드러난 바위 조각과, 앞면이 안 보여 걸을 수 있는 땅처럼 보이는 고원은 덮는다
            lab, _ = nd.label(self.wall & ~self.hill & ~self.bank & ~leaf, BOX3)
            front = np.bincount(lab.ravel(), (self.face > 0).ravel())[lab]
            bit = (lab > 0) & ((np.bincount(lab.ravel())[lab] < 14) | (front < 4)) & inside
            leaf |= R.opened(leaf | nd.binary_dilation(bit, BOX3) & room, 2, 2)
        # 높은 땅에 올라선 인물의 머리가 묻히지 않게 그 뒤의 숲은 물러난다
        nook = self.nook()
        leaf = R.opened(leaf & ~nook, 2, 2)
        self.notch |= nook & rest
        rest = rest & ~nook
        # 남은 막힌 칸은 두 칸 너비로 잇고, 그럴 자리가 없으면 반씩 붙인 한 장을 쓴다
        self.tips = {}
        for y, x in zip(*np.nonzero(rest & inside)):
            if leaf[y, x]:
                continue
            best = min(((hard[s] & ~rest[s]).any() * 99 + (keep[s] & ~leaf[s]).sum() - 2 * leaf[s].sum() - (rest[s] | self.wall[s]).sum(), k) for k, s in
                       enumerate(np.s_[y - j:y - j + 2, x - i:x - i + 2] for j in (0, 1) for i in (0, 1)))
            if best[0] < 50:
                j, i = divmod(best[1], 2)
                leaf[y - j:y - j + 2, x - i:x - i + 2] = True
        lab, _ = nd.label(leaf)         # 따로 떠 있는 작은 덩이는 키 큰 풀로 바꾼다
        alone = leaf & (np.bincount(lab.ravel())[lab] < 16)
        leaf &= ~alone
        self.notch |= alone & rest
        rest = rest & ~self.notch
        for y, x in zip(*np.nonzero(rest & inside & ~leaf)):
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if leaf[y + dy, x + dx]:
                    self.tips[y, x] = TIP[-dx, -dy]
                    break
        leaf |= self.shade_leaf | self.below
        self.rest = rest & ~leaf
        for p in self.tips:
            self.rest[p] = False
        self.cover = leaf & go
        self.leaf = leaf
    def paths(self):
        """턱과 흙길."""
        go, wall = self.go, self.wall
        solid = wall | self.rest | self.cliff | self.swell | self.roots()
        step, dark = K.ledges(self.kind, self.lvl, self.d, self.n, wall)
        step = np.where(wall | ~nd.binary_dilation(self.screen, np.ones((9, 9), bool)), 0, step)
        self.step = step
        track = np.zeros(go.shape, bool)
        bare = go & ~solid & (step == 0)
        plain = nd.binary_erosion(bare, BOX3)
        for r, q in self.rooms.items():
            x, y = self.at(r)
            box = np.s_[y - 8:y + SH + 8, x - 8:x + SW + 8]
            ends = [(8 + EXIT[s][1], 8 + EXIT[s][0]) for s in R.SIDES[q]]
            gate = np.ones((SH + 16, SW + 16), bool)
            got = K.route(plain[box], bare[box], ends, gate, self.rng)
            track[y:y + SH, x:x + SW] |= got[8:-8, 8:-8]
        broad = R.opened(track, 4, 4)
        track &= ~broad | J.bitten(track, self.rng)
        track = R.drop_small(R.opened(J.rough(track, self.rng), 2, 2), 4) & bare
        for _ in range(8):          # 흙길의 곧은 가장자리를 굽힌다
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                a = track & ~shift(track, dx, dy) & self.screen
                for i, b, e in list(runs(a.T if dx else a)):
                    if e - b < 5:
                        continue
                    wide = int(self.rng.integers(2, 4))
                    m = int(self.rng.integers(b + 1, e - wide))
                    out = [(c, i + dx) if dx else (i + dy, c) for c in range(m, m + wide)]
                    if all(plain[p] for p in out):
                        for p in out:
                            track[p] = True
                    else:
                        cut = [(c, i) if dx else (i, c) for c in range(m, m + wide)]
                        if all(track[p[0] - k * dy, p[1] - k * dx] for p in cut for k in (1, 2)):
                            for p in cut:
                                track[p] = False
        track = R.drop_small(R.opened(track, 2, 2) & bare, 40)        # 토막 난 흙길은 지운다
        self.track = track

    def floors(self):
        go, wall, step, track = self.go, self.wall, self.step, self.track
        far = nd.distance_transform_cdt(~(wall | self.no & self.leaf), 'chessboard')
        crest = nd.binary_dilation(step > 0, BOX3)
        # 벽 밑과 막다른 데는 밝은 풀, 흙길 둘레는 이끼
        grass = ~wall & (far + self.noise(1.6) * 1.4 < 2.0)
        grass |= ~wall & (self.noise(2.5) > 1.7)
        grass &= ~nd.binary_dilation(track, BOX3) & ~crest
        grass = R.drop_small(R.opened(J.rough(grass & ~wall, self.rng) & ~crest & ~nd.binary_dilation(track, BOX3) | wall, 2, 2) & ~wall, 5)
        for r, q in self.rooms.items():         # 앞면 밑동에 풀이 그려져 있어 둘레도 풀밭으로 잇는다
            ox, oy = self.at(r)
            for x, y in MOUNDS.get(q, ()):
                for dy, a, b in ((-2, 0, 2), (-1, -1, 3), (0, -2, 4), (1, -2, 4), (2, -1, 3)):
                    s = np.s_[oy + y + dy, ox + x + a:ox + x + b]
                    grass[s] |= ~(wall | track | crest)[s]
        moss = ~grass & ~wall
        moss = R.opened(moss | wall, 2, 2) & ~wall
        for _ in range(30):         # 풀밭의 곧은 가장자리는 이끼로 물려 끊는다
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                a = moss & ~shift(moss | wall, dx, dy)
                for i, p, q in list(runs(a.T if dx else a)):
                    if q - p > 3:
                        m = int(self.rng.integers(p + 1, q - 1))
                        for c in range(int(self.rng.integers(1, 3))):
                            v, u = (m + c, i + dx) if dx else (i + dy, m + c)
                            moss[v, u] |= not wall[v, u]
        edge = ring(moss | wall, MOSS_RING, 0)
        blur = moss & (edge == 0) & nd.binary_dilation(edge > 0, BOX3) & (self.rng.random(go.shape) < 0.18) & ~nd.binary_dilation(track, BOX3)
        edge[blur] = self.rng.choice(MOSS_EDGE, int(blur.sum()))
        self.floor = np.where(track, TRACK + self.phase, np.where(moss, np.where((edge > 0) & ~track, edge, MOSS + self.phase), GRASS + self.phase))
        main = np.where(track, ring(track, TRACK_RING, 1), 1)
        front = np.isin(step, [k for k in K_RIM if K_RIM[k] in (RIM[0x30], RIM[0x31], RIM[0x32])])
        beside = shift(front, 1, 0) | shift(front, -1, 0)       # 턱 테두리가 옆에서 와 닿는 앞면은 귀가 없는 그림
        shade = R.shadows(self.t)[0]
        main = np.where((shade > 0) & ~wall & ~track & ~self.notch, shade, main)
        hill = self.kind == FACE
        for y, x in zip(*np.nonzero(step)):
            k = int(step[y, x])
            if k == K.RIM[0x5b]:        # 더 높은 앞면에 부딪혀 끝나는 테두리는 귀를 말아 올린다
                for dx, i in ((1, 0x3a), (-1, 0x5a)):
                    if hill[y, x + dx] and self.lvl[y, x + dx] > self.lvl[y, x]:
                        k = K.RIM[i]
            row = 0x60 if self.d[y, x] == self.n[y, x] else 0x40 if self.d[y, x] == 1 and self.n[y, x] > 2 else 0x50
            if k in J.SIDE:
                # 낮은 턱에는 높은 절벽의 그늘진 모서리(안쪽 3, 옆으로 이어지는 0)를 쓰지 않는다: 한 칸만 검게 박혀 보인다
                i = J.SIDE[k]
                main[y, x] = row + (1 if beside[y, x] or not self.cliff[y, x] and (i == 3 or i == 0 and hill[y, x - 1]) else i)
            else:
                main[y, x] = K_RIM[k]
        for y, x in zip(*np.nonzero(self.cliff)):       # 밝은 앞면 밑은 끝까지 밝은 앞면
            if main[y, x] == 0x50 and main[y - 1, x] in (0x41, 0x51):
                main[y, x] = 0x51
        bare = ~hill & ~wall
        for i, k in SHORT.items():
            main[(main == RIM[i]) & (shift(wall, 0, -1) if i in (0x20, 0x22) else shift(bare, 0, 1))] = k
        main = np.where(self.rim > 0, C | (self.rim - 0x0c), main)
        # 잎 밑에 묻힌 옆 테두리는 이끼로 바꾼다: 잎 사이로 곧은 금이 비치지 않게
        hid = np.isin(self.rim, (0x20, 0x22)) & self.leaf & shift(self.leaf, 0, 1) & shift(self.leaf, 0, -1)
        main[hid] = 1
        self.floor[hid] = MOSS + self.phase[hid]
        self.main = np.where(self.face == 0x66, C | 0x64, np.where(self.face > 0, C | (self.face - 0x0c), main))
        q = self.leaf.copy()
        for p in self.tips:
            q[p] = True
        self.top = np.where(q, leaves(q, self.yy, self.xx), NONE)
        for p, k in self.tips.items():
            self.top[p] = k
        self.depth = np.full(go.shape, FLAT)
        # 잎은 모두 같은 깊이로 앞에 둔다. 칸마다 다르면 그 밑에 선 인물이 반만 잘려 보인다
        height = nd.maximum_filter(np.where(self.go, self.lvl, 0), 9)
        self.depth[self.leaf] = height[self.leaf] + 5
        for y, x in zip(*np.nonzero((self.foot > 0) | (self.base > 0) & (go | self.leaf))):        # 바위 언덕 뒤로 지나는 인물은 윗면에 가린다
            if self.top[y, x] == NONE:
                self.top[y, x] = self.rim[y, x] or self.face[y, x]
            self.depth[y, x] = self.lvl[self.base[y, x] + 1, x] + min(1 + self.base[y, x] - y, 5)

    def things(self):
        rng = self.rng
        spots = list(zip(*np.nonzero(self.screen)))
        rng.shuffle(spots)
        # 길 가운데의 나무
        self.trees, self.stacks = [], {}
        for r in sorted(self.rooms):
            ox, oy = self.at(r)
            for x, y in MOUNDS.get(self.rooms[r], ()):
                for (dx, dy), k in MOUND.items():
                    at = oy + y + dy, ox + x + dx
                    if dy < 0:      # 뒤에 선 인물은 가리고 위에 올라선 인물은 가리지 않는다
                        self.top[at], self.depth[at] = k, self.lvl[oy + y + 1, ox + x] - dy
                    else:
                        self.main[at] = k
            for x, y, sort in THINGS.get(r, ()):
                self.plant(ox + x, oy + y, sort)
        self.grow(spots)
        self.check()

    def check(self):
        """나무마다 모든 칸이 그려져 있어야 한다(앞 나무에 가린 칸은 그 밑에). 잎이나 풀에 잘린 나무, 방 밖으로 나간 나무가 있으면 멈춘다."""
        parts = {v: k for k, v in self.stacks.items()}
        for x, y, sort in self.trees:
            for (dx, dy), k in TREES[sort].items():
                at = y + dy, x + dx
                top = int(self.top[at])
                assert self.screen[at] and k in (*parts.get(top, (top,)), int(self.main[at])), ('끊긴 나무', x, y, sort, dx, dy)
            stem = [x] if sort.endswith('_h') else [x, x + 1]
            assert not self.go[y - 1, stem].any(), ('줄기가 걷는 칸에 있다', x, y, sort)
            assert not self.perch[y - 1, stem].any(), ('올라설 수 있는 자리에 나무가 있다', x, y, sort)
        stand = np.zeros(self.go.shape, bool)
        for r, q in self.rooms.items():
            ox, oy = self.at(r)
            for x, y in MOUNDS.get(q, ()):
                stand[oy + y, ox + x:ox + x + 2] = True
        assert (stand == self.perch).all(), '올라설 수 있는 자리와 높은 땅이 어긋난다'

    def plant(self, x, y, sort):
        base = self.lvl[y, x]
        for (dx, dy), k in TREES[sort].items():
            i, j = x + dx, y + dy
            if dy == 0 and self.main[j, i] < C and self.top[j, i] == NONE:        # 막힌 줄 앞의 뿌리 끝은 인물이 밟고 선다
                self.main[j, i] = k
                continue
            old, deep = int(self.top[j, i]), base + min(-dy, 5)
            if old != NONE and self.main[j, i] == 1 and not self.leaf[j, i]:
                self.main[j, i] = old       # 뒤 나무의 겹친 데는 칸 층으로 내린다
            elif old != NONE:       # 잎이나 물건이 있는 데는 그 위에 나무를 겹친 한 장으로 그린다
                k = self.stacks.setdefault((k, old), STACK[len(self.stacks)] if len(self.stacks) < len(STACK) else None)
                assert k, '겹친 나무를 넣을 빈 번호가 모자란다'
                deep = max(deep, self.depth[j, i])
            self.top[j, i], self.depth[j, i] = k, deep
        self.trees.append((x, y, sort))

    def grow(self, spots):
        """키 큰 풀, 새싹, 꽃."""
        rng = self.rng
        clear = self.go & (self.main == 1) & (self.top == NONE) & ~self.track & self.screen
        roomy = clear & ~nd.binary_dilation(self.track | (self.step > 0), BOX3)
        # 절벽이 물러난 막힌 칸에는 키 큰 풀이 우거진다
        bush = R.opened(self.notch & ~self.leaf & ~self.wall & (self.main == 1) & (self.top == NONE) & (self.step == 0), 2, 2)
        for y, x in zip(*np.nonzero(bush)):
            row = 0 if not bush[y - 1, x] else 2 if not bush[y + 1, x] else 1
            col = 0 if not bush[y, x - 1] else 2 if not bush[y, x + 1] else 1
            self.main[y, x] = C | TUFT[row] + col
        self.bush = bush
        got = []
        for y, x in spots:
            if len(got) >= 26 or any(abs(x - a) + 2 * abs(y - b) < 26 for a, b in got):
                continue
            tuft, a, wide = np.zeros((9, 14), bool), 4, int(rng.integers(3, 5))
            rows = int(rng.choice((2, 3, 4, 5, 6), p=(.3, .25, .2, .15, .1)))
            for j in range(rows):
                tuft[1 + j, a:a + wide] = True
                a = min(max(a + int(rng.integers(-1, 2)), 1), 13 - wide)
            v, u = np.nonzero(tuft)
            if y + 9 > self.h or x + 14 > self.w or not roomy[y + v, x + u].all():
                continue
            for j, i in zip(v, u):
                row = 0 if not tuft[j - 1, i] else 2 if not tuft[j + 1, i] else 1
                col = 0 if not tuft[j, i - 1] else 2 if not tuft[j, i + 1] else 1
                self.main[y + j, x + i] = C | TUFT[row] + col
                clear[y + j, x + i] = False
            got.append((x, y))
        self.tufts = got
        some = 0
        for y, x in spots:
            if clear[y, x] and some < 70:
                lush = GRASS <= self.floor[y, x] < 0xf8 and self.floor[y, x] & 0xcc == GRASS
                self.main[y, x] = (FLOWERS if lush and some % 2 else SPROUTS)[rng.integers(3)]
                some += 1

    def cut(self, r):
        x, y = self.at(r)
        s = np.s_[y:y + SH, x:x + SW]
        return [a[s] for a in (self.floor, self.main, self.top, self.depth)]


def shade(O, wd, rooms):
    """구4 에서 잎이 머리 위(합성 여섯째 레이어)를 덮는 칸."""
    cell = np.frombuffer(O.rec(wd[0])[:W * H * 2], '<u2').reshape(H, W).astype(int)
    six = np.frombuffer(O.rec(wd[3])[:8192], np.uint8).reshape(512, 16)[:, 6] > 0
    old = (cell >= C) & six[(cell >> 6) & 511]
    out = np.zeros((16 * SH + 2 * PAD, 16 * SW + 2 * PAD), bool)
    for r, q in rooms.items():
        x, y = Forest.at(r)
        out[y:y + SH, x:x + SW] = old[(q >> 2) * SH:(q >> 2) * SH + SH, (q & 3) * SW:(q & 3) * SW + SW]
    return out


def layout(O, wd):
    walk = R.Walk(O.rec(wd[0]), O.rec(wd[3]))
    table = O.rec(wd[1])
    rooms = {(i % 16, i // 16): table[i * 10] & 31 for i in range(256) if not table[i * 10] & 0x80}
    shape = 16 * SH + 2 * PAD, 16 * SW + 2 * PAD
    go, body, low, perch = np.zeros(shape, bool), np.zeros(shape, bool), np.full(shape, 99), np.zeros(shape, bool)
    places = R.room_reach(walk, O.rec(wd[0]), table)
    for r, q in rooms.items():
        x0, y0 = PAD + r[0] * SW, PAD + r[1] * SH
        for x, y, z in places[q]:
            x, y = x - (q & 3) * SW, y - (q >> 2) * SH
            s = np.s_[y0 + y, x0 + x:x0 + min(x + 2, SW)]
            go[s], low[s] = True, np.minimum(low[s], z)
            body[y0 + max(0, y - 3):y0 + y + 1, s[1]] = True
        for x, y, z in places[q]:       # 땅에도 서고 그보다 높이도 서는 자리: 바로 앞에서 받치는 칸이 밟는 물건
            if any((x, y, k) in places[q] for k in range(z)):
                for i in (x, x + 1):
                    if walk.solid(i, y + 1, z - 1):
                        perch[y0 + y - (q >> 2) * SH + 1, x0 + i - (q & 3) * SW] = True
        for side, (dx, dy) in dict(L=(-1, 0), R=(1, 0), U=(0, -1), D=(0, 1)).items():      # 맵 밖으로 나가는 길은 화면 밖까지 잇는다
            if side in R.SIDES[q] and (r[0] + dx, r[1] + dy) not in rooms:
                for a in (go, low):
                    if dx:
                        a[y0:y0 + SH, x0 - PAD:x0] = a[y0:y0 + SH, x0:x0 + 1]
                    else:
                        a[y0 - PAD:y0, x0:x0 + SW] = a[y0:y0 + 1, x0:x0 + SW]
    return walk, places, rooms, go, body, low, perch & ~go


def build(M, O, N, out, wd, keep=None):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    walk, places, rooms, go, body, low, perch = layout(O, wd)
    f = Forest(go, body, low, rooms, SEED, shade(O, wd, rooms), perch).paint()
    if keep is not None:
        keep.append(f)
    deco = 'road_' + SCENE.replace('#', '_')
    lines, base, done = ['scene\t%s\t%d\t%d\t%s\t-' % (SCENE, TILES, COMP, deco)], J.blank(walk), set()

    def put(cells, r):
        y, x = (rooms[r] >> 2) * SH, (rooms[r] & 3) * SW
        for a, b in zip(cells[1:], f.cut(r)):
            a[y:y + SH, x:x + SW] = b
        return cells

    def save(name, cells):
        np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', name + '.bin'))
    for r, q in sorted(rooms.items()):
        if q not in done:
            done.add(q)
            put(base, r)
            continue
        name = '%s_%d_%d' % ((deco,) + r)
        save(name, put(J.blank(walk), r))
        lines.append('room\t%s\t%d\t%d\t%s' % (SCENE, *r, name))
    save(deco, base)
    layers = np.frombuffer(O.rec(wd[3])[:8192], np.uint8).reshape(512, 16)
    seen = np.zeros((H, W), bool)
    for q, ps in places.items():
        for x, y, z in ps:
            seen[max((q >> 2) * SH, y - 3):y + 1, x:x + 2] = True
    for y, x in zip(*np.nonzero(seen)):
        v = int(walk.v[y, x])
        if v >= C:
            lines += ['uncover\t%s\t%d\t%d\t%d' % (SCENE, x, y, k) for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]
    ship_scenes.write_new4_set(M, Tiles(N, f.stacks), out, TILES, COMP)
    return lines + ['made\t' + SCENE], [(SCENE, M.tag(wd[0]), '275', '-', '-', '-', '프레아우드(freawood.py): t%d c%d %s' % (TILES, COMP, deco))]
