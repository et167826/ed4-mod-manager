"""지지키 동굴(J#59·J#60·J#53)을 신4 그림으로 만든다: 동굴 앞 골짜기 J#59 는 신4 지지키산길(RD05000·RD05100), 안쪽 J#60·J#53 은
신4 지지키 동굴(CV02000·CV02100·CV02200) 타일.

구4 는 동굴마다 같은 맵과 타일셋을 함께 쓴다. 그림은 장면마다 따로 정하므로(maps.tsv 의 scene 줄과 장식 파일) 이 장면만 바뀐다.
구4 의 걷는 판정에서 갈 수 있는 칸을 뽑아 그 칸은 모두 바닥으로 두고, 막힌 칸에 신4 배치의 이웃 규칙대로
  - 높은 땅(동굴 안은 어둠)과 그 테두리: 아래로 벽 앞면까지 막힌 칸인 자리
  - 높은 땅 남쪽의 벽 앞면(동굴 네 줄, 산길 세 줄), 벽 왼쪽 땅의 그늘
  - 벽이 안 들어가는 좁은 칸: 종유석·바위·통·상자·나무
를 깐다. 바닥 무늬(자갈밭·흙길)는 신4 배치에 있는 무늬를 하나씩 모양 그대로 옮긴다.
걷는 판정·높이는 구4 그대로이고, 인물이 지나는 칸의 구4 가림은 uncover 줄로 뺀다.
"""
import os

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import road_scenes
import ship_scenes
from road_scenes import H, W, FLAT, KEEP_OLD, NONE, drop_small, opened, pad, shift

C = 0x8000


class Look:
    """타일셋 하나의 규칙. cave = 동굴 안(어둠과 네 줄 벽, 턱), 아니면 산길(높은 땅과 세 줄 절벽)."""
    def __init__(s, cave, tiles, comp, layouts, rows, base, top, patch, stone, rock, pebbles):
        s.cave, s.tiles, s.comp, s.layouts, s.rows = cave, tiles, comp, layouts, rows
        s.base, s.top, s.patch = base, top, patch       # 바닥·높은 땅·바닥 무늬의 4×4 무늬 첫 타일
        s.stone, s.rock, s.pebbles = stone, rock, pebbles


CAVE_ROWS, HILL_ROWS = 4, 3              # 앞면의 줄 수


def cave_look(tiles, layouts):
    """동굴 안. 신4 동굴 다섯 곳(61·474·475·484·485)은 타일 번호와 합성표가 같고 색이 다르다."""
    return Look(True, tiles, 158, layouts, CAVE_ROWS, 0xc4, 0xc4, 0xc0, 0x1c0, 0x1a0, (0x105, 0x106, 0x107))


def hill_look(tiles, layouts):
    """동굴 앞 산길. 산길 다섯 곳(488·487·473·486·465)은 절벽·바닥의 타일 번호와 합성표가 같다."""
    return Look(False, tiles, 156, layouts, HILL_ROWS, 0xc0, 0x100, 0x84, 0x197, 0x177, (0x3, 0x4))


CAVE = cave_look(61, (287, 404, 405))
HILL = hill_look(488, (407, 286))
# 동굴: 테두리 타일 → 합성 칸
RIM = {0x10: C, 0x11: C | 1, 0x12: C | 2, 0x13: C | 3, 0x14: C | 4, 0x16: C | 5, 0x20: C | 0x10, 0x21: C | 0x11, 0x22: C | 0x12,
       0x23: C | 0x13, 0x24: C | 0x14, 0x30: C | 0x20, 0x31: C | 0x21, 0x32: C | 0x22, 0x34: C | 0x24, 0xa3: C | 0x27, 0xa4: C | 0x28}
CRACK = {3: C | 0x4d, 4: C | 0x5d, 5: 0x3f}         # 앞면 가운데의 부서진 줄
DRY = 0x8e                          # 턱 앞면의 아랫줄(빈 번호): 0xa6 은 물에 잠긴 것이라 물빛을 뺀 것
SPOT = 0x1a2                        # 한 칸짜리 그늘(빈 번호): 위아래가 다 흐려진다
SHADE = (0x38, 0x48, 0x58, SPOT)    # 오른쪽 벽·턱의 그늘: 흐려지며 시작, 가운데, 흐려지며 끝, 한 칸
SPILL = {0: C | 0x5c, 2: C | 0x5e}                   # 앞면 양 끝 맨 아랫줄에 돌이 흘러내린 변형
TUFT = {0: 0xd8, 1: 0xd9, 2: 0xda}                   # 산길: 절벽 밑의 풀

# ---- 물건: {(dx, dy): 타일 또는 타일들(밑에서 위로)}, dy 0 = 땅에 닿는 줄(막힌 칸), 그 위는 인물이 뒤로 지나감 ----


def block(first, w, h, x0=0, y0=0):
    """타일 그림의 w×h 네모. 맨 아랫줄이 (x0.., y0)."""
    return {(x0 + x, y0 + y - h + 1): first + 16 * y + x for y in range(h) for x in range(w)}


def stack(*parts):
    """뒤에서 앞 차례로 겹친다."""
    out = {}
    for p in parts:
        for at, k in p.items():
            out[at] = out.get(at, ()) + (k,)
    return out


def barrel(x=0, y=0):
    return {(x - 1, y): 0x12d, **block(0x10e, 2, 3, x, y)}


def crate(x=0, y=0):
    return block(0x13e, 2, 2, x, y)


SPIRE = block(0x1b4, 3, 4)
SPIKE = block(0x1c2, 2, 3)
BARREL = stack(barrel())
BARRELS = stack(barrel(1, -1), barrel(0, 0), barrel(2, 0))      # 뒤에 하나, 앞에 둘
CRATE = stack(crate())
CRATES = stack(crate(1, -1), crate(0, 0), crate(2, 0))
CRATE_STEP = stack(crate(-1, -1), crate(0, 0))                  # 비스듬히 둘
DEAD_TREE = {(x, y - 5): 16 * y + 0xc + x for y in range(6) for x in range(4) if (x, y) not in ((0, 0), (0, 3), (3, 5))}
GREEN_TREE = {(x, y - 6): 0x201 + 16 * y + x for y in range(7) for x in range(6) if (x, y) not in ((0, 0), (1, 0), (4, 0), (5, 0), (5, 1))}
SHUTTER = {(0, 0): 0xab, (1, 0): 0xac, (0, 1): 0xbb, (1, 1): 0xbc}  # 벽 앞면 둘째·셋째 줄의 나무 창살
# 산길마다의 동굴 입구(폭 두 칸, 양옆 한 칸씩의 앞면까지). 첫 줄 = 테두리 줄, 마지막 줄 = 문턱 밑의 그늘
GATES = {
    # 지지키산길(배치 286 의 113..116, 4..8), 프레곤산길(배치 311 의 112..115, 1..5)
    488: ((None, 0x2a4, 0x2a5, 0x2a6), (0x2b3, 0x2b4, 0x2b5, 0x2b6), (0x2c3, 0x114, 0x114, 0x2c6), (0x2d3, 0x124, 0x124, 0x2d6), (0x2e3, None, None, 0x2e6)),
    473: ((None, 0x2a4, 0x2a5, 0x2a6), (0x2b3, 0x2b4, 0x2b5, 0x2b6), (0x2c3, 0x114, 0x114, 0x2c6), (0x2d3, 0x124, 0x124, 0x2d6), (0x2e3, None, None, 0x2e6)),
    # 골다산길(배치 293 의 110..113, 5..10)
    487: ((0x2a4, 0x2a5, 0x2a6, 0x2a7), (0x2b4, 0x2b5, 0x2b6, 0x2b7), (0x2c4, 0x2c5, 0x2c6, 0x2c7), (0x2d4, 0x114, 0x114, 0x2d7), (0x2e4, 0x124, 0x124, 0x2e7), (0x2f4, None, None, 0x2f7)),
    # 톨카스 폐도(배치 292 의 110..113, 3..8): 나무 문틀
    486: ((None, 0x131, 0x132, None), (0x2a2, 0x2a3, 0x2a4, 0x2a5), (0x2b2, 0x2b3, 0x2b4, 0x2b5), (0x2c2, 0x114, 0x114, 0x2c5), (0x2d2, 0x124, 0x124, 0x2d5), (0x2e2, None, None, 0x2e5)),
    # 아이톤산길(배치 314 의 109..112, 6..11)
    465: ((None, 0x132, 0x133, None), (0x283, 0x284, 0x285, 0x286), (0x293, 0x294, 0x295, 0x296), (0x2a3, 0x114, 0x114, 0x2a6), (0x2b3, 0x124, 0x124, 0x2b6), (0x2c3, None, None, 0x2c6)),
}


# 윗변 테두리의 합성 칸 → 타일
LIP = {True: {C: 0x10, C | 1: 0x11, C | 2: 0x12}, False: {C | 4: 0x10, C | 5: 0x11, C | 6: 0x12}}


class Plan:
    """화면 하나에 손으로 정한 것. 자리는 맵 칸. mouth = 굴 입구(위쪽 줄의 왼쪽 칸)."""
    def __init__(s, things=(), trees=(), filler=(), glow=(), mouth=None, shutter=None, open=()):
        s.things, s.trees, s.filler, s.glow, s.mouth, s.shutter, s.open = things, trees, filler, dict(glow), mouth, shutter, open


NATURE = (SPIRE, SPIKE)
STEPS = 6000                            # 테두리 굴곡을 고르는 횟수
# 장면 → (모습, 보이는 구역·출구(방 장면은 None), {화면 왼쪽 위: 정한 것}, {방: (화면 왼쪽 위, 정한 것)})
SCENES = {
    'J#59': (HILL, ((96, 0, 32, 32), ((111, 31), (111, 1))), {(96, 0): Plan(
        [(DEAD_TREE, 108, 16)], [(GREEN_TREE, 124, 10)], mouth=(111, 1), open=[(108, 15), (109, 15), (108, 16), (109, 16)])}, {}),
    'J#60': (CAVE, ((0, 32, 32, 48), ((15, 79), (15, 33))), {(0, 32): Plan(
        filler=NATURE, glow={(15, 78): C | 0x87, (16, 78): C | 0x13c, (15, 79): C | 0x97, (16, 79): C | 0x14c})}, {}),
    'J#53': (CAVE, None, {
        (64, 0): Plan([(CRATE, 82, 6), (BARREL, 65, 4)]),
        (64, 16): Plan([(BARREL, 80, 25), (CRATE_STEP, 88, 24)]),
        (96, 16): Plan(),
        (0, 32): Plan(shutter=True),
        (32, 32): Plan([(CRATE, 55, 39)]),
        (64, 32): Plan([(BARREL, 75, 35)]),
        (96, 48): Plan([(BARRELS, 103, 55), (CRATES, 107, 55)]),
        (64, 64): Plan([(BARREL, 84, 74)]),
    }, {        # 같은 화면을 쓰는 두 방 가운데 다르게 그릴 방
        (7, 14): ((64, 16), Plan(filler=NATURE)),
        (7, 13): ((96, 16), Plan([(BARREL, 115, 27)])),
        (9, 11): ((64, 64), Plan([(CRATE, 84, 74)])),
    }),
}


def screens(area, walk, rec, table):
    """[(x0, y0, 가로, 세로, 갈 수 있는 자리)]."""
    if area is None:
        return [((q & 3) * 32, (q >> 2) * 16, 32, 16, p) for q, p in sorted(road_scenes.room_reach(walk, rec, table).items())]
    (x0, y0, w, h), doors = area
    walk.x0, walk.x1, walk.y0, walk.y1, walk.top, walk.end = x0, x0 + w - 2, y0, y0 + h - 1, y0, y0 + h
    starts = []
    for x, y in doors:
        for z in range(62, 0, -1):
            wall, floor = walk.probe(x, y, z)
            if floor and not wall:
                starts.append((x, y, z))
                break
    return [(x0, y0, w, h, walk.reach(starts))]


def patches(M, N, look):
    """신4 배치에 있는 바닥 무늬 하나하나: [{(dx, dy): 칸}] (dx, dy 는 무늬의 왼쪽 위에서)."""
    out = []
    edge = {a + 16 * b + c for a in (8,) for b in range(3) for c in range(3)} | {1}
    for lay in look.layouts:
        a = N.layout(lay)
        _, v, c = M.new_cells(a)
        fl = a[..., 8] | a[..., 9] << 8
        lab, n = nd.label(fl & ~0x33 == look.patch)
        for k in range(1, n + 1):
            ys, xs = np.nonzero(lab == k)
            if not 12 <= len(ys) <= 90 or np.ptp(xs) > 15 or np.ptp(ys) > 15:
                continue
            if ys.min() < 1 or xs.min() < 1 or xs.max() > W - 2 or ys.max() > H - 2:
                continue
            m = {(int(x - xs.min()), int(y - ys.min())): int(v[y, x]) for y, x in zip(ys, xs)
                 if not c[y, x] and int(v[y, x]) in edge}
            if len(m) == len(ys):
                out.append(m)
    return out


def high_ground(no, rows):
    """막힌 칸 no 안에 앞면까지 들어가는 높은 땅. 위아래 높은 땅 사이가 앞면보다 좁으면 메운다."""
    t = no.copy()
    for d in range(1, rows + 1):
        t &= shift(no, 0, d)
    for _ in range(4):
        t = opened(t, 2, 2)
        for x in range(t.shape[1]):
            ys = np.nonzero(t[:, x])[0]
            for a, b in zip(ys, ys[1:]):
                if 1 < b - a <= rows + 1 and no[a:b, x].all():
                    t[a:b, x] = True
    return drop_small(t, 4)


def capped(t, up, rows):
    """화면 위로 벗어나는 앞면이 있는 곳의 테두리를 첫 줄(8)로 내린다. 이어진 벽 안의 앞뒤 차이는 그대로 두어, 더 뒤로 물러난 열은 테두리가 화면 밖이다.
    (테두리를 더한 높은 땅, 내린 열)"""
    face = (up[8] >= 1) & (up[8] < rows)
    lab, n = nd.label(face)
    cut = np.zeros(t.shape[1], bool)
    for k in range(1, n + 1):
        on = lab == k
        if up[8][on].min() < rows - 1:      # 앞면이 한 줄만 보이는 벽은 테두리 없이 화면 밖으로 이어진다
            cut |= on & (up[8] == up[8][on].min())
    t = t.copy()
    t[7:9, cut] = True
    return t, cut


def straight(t):
    """화면에 보이는 테두리에서 (네 칸, 다섯 칸)이 곧게 이어지는 자리의 수."""
    four = five = 0
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        e = (t & ~shift(t, dx, dy))[8:-8, 8:-8]
        e = e.T if dx else e
        r = e[:, :-3] & e[:, 1:-2] & e[:, 2:-1] & e[:, 3:]
        four += int(r.sum())
        five += int((r[:, :-1] & e[:, 4:]).sum())
    return four, five


def ragged(t, solid, look, rng, fixed):
    """테두리에 신4 처럼 굴곡을 낸다(신4 배치의 테두리는 곧은 데가 거의 네 칸 이하). 높은 땅만 깎으므로 갈 수 있는 칸은 그대로다.
    다섯 칸 넘게 곧은 데를 없애되, 깎아서 드러나는 막힌 칸(바위가 막는다)은 적게."""
    rows = look.rows
    h, w = t.shape
    first = t.copy()
    broad = opened(first, 1, 3)
    fixed = fixed | ~nd.binary_dilation(~first, np.ones((3, 3), bool), iterations=3)   # 테두리에서 세 칸 안쪽까지만

    def sound(t):
        """그릴 타일이 있는 모양인가: 두 칸보다 가는 데가 없고, 비스듬히 맞닿지 않고, 위아래 틈이 한 칸이 아님."""
        if (opened(t, 2, 2) != t).any() or (opened(pad_true(~t), 2, 1)[1:-1, 1:-1] != ~t).any():
            return False
        a, b, c, d = t[:-1, :-1], t[:-1, 1:], t[1:, :-1], t[1:, 1:]
        if (a & d & ~b & ~c | b & c & ~a & ~d).any():
            return False
        if (~t[1:-1] & t[:-2] & t[2:]).any() or (t[8] & ~t[7] & first[7]).any():
            return False
        lab, n = nd.label(~t)               # 높은 땅 속의 구덩이는 안 됨
        return len(np.unique(lab[~first & ~t])) == n

    def cost(t):
        up = drop(t, rows)
        four, five = straight(capped(t, up, rows)[0] if look.cave else t)
        bare = solid & ~t & ~((up >= 1) & (up <= rows))
        line = bare[8:-8, 8:-8]             # 드러난 칸이 셋 넘게 줄지으면 돌이 일자로 선다
        lines = (line[2:] & line[1:-1] & line[:-2]).sum() + (line[:, 2:] & line[:, 1:-1] & line[:, :-2]).sum()
        return 4 * int(lines) + 12 * five + 1.5 * four + 0.8 * bare[8:-8, 8:-8].sum() + 0.35 * (first & ~t).sum() + 4 * (broad & t & ~opened(t, 1, 3)).sum()

    best, now, low = t, t, cost(t)
    at = low
    for step in range(STEPS):
        heat = 3.0 * (1 - step / STEPS) + 0.05
        bw, bh = int(rng.integers(1, 5)), int(rng.integers(1, 5))
        y, x = int(rng.integers(3, h - 7)), int(rng.integers(5, w - 9))
        box = np.s_[y:y + bh, x:x + bw]
        new = now.copy()
        new[box] = first[box] if rng.random() < 0.35 else False
        if (new == now).all() or (new != now)[fixed].any() or not sound(new):
            continue
        c = cost(new)
        if c <= at or rng.random() < np.exp((at - c) / heat):
            now, at = new, c
            if c < low:
                best, low = new, c
    return best


def pad_true(a):
    return np.pad(a, 1, constant_values=True)


def drop(t, rows):
    """칸마다 위쪽 높은 땅까지의 거리(0 = 높은 땅, 9 = 앞면보다 멂)."""
    d = np.full(t.shape, 9)
    for k in range(rows + 1, -1, -1):
        d[shift(t, 0, -k)] = k
    return d


def folds(t, up, rng):
    """벽이 곧은 곳의 세로 주름: {열 자리 (x, 앞면이 시작하는 줄)} → 4(왼쪽)·0(오른쪽)."""
    out = {}
    for y in range(1, t.shape[0]):
        x = 0
        while x < t.shape[1]:
            e = x
            while e < t.shape[1] and up[y, e] == 1:
                e += 1
            at = x + int(rng.integers(1, 3))
            while at + 2 < e:
                if rng.random() < 0.7:
                    out[at, y], out[at + 1, y] = 4, 0
                at += int(rng.integers(3, 6))
            x = max(e, x + 1)
    return out


def rims(t, fold):
    n, e, s, w = (shift(t, *d) for d in ((0, -1), (1, 0), (0, 1), (-1, 0)))
    nw, ne, se, sw = (shift(t, *d) for d in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
    out = np.zeros(t.shape, int)
    for y, x in zip(*np.nonzero(t)):
        if not n[y, x]:
            k = 0x10 if not w[y, x] else 0x12 if not e[y, x] else 0x11
        elif not s[y, x]:
            k = 0x30 if not w[y, x] else 0x32 if not e[y, x] else {4: 0x34, 0: 0x30}.get(fold.get((x, y + 1)), 0x31)
        elif not w[y, x]:
            k = 0x20
        elif not e[y, x]:
            k = 0x22
        elif not nw[y, x]:
            k = 0x13
        elif not ne[y, x]:
            k = 0x14
        else:
            above = out[y - 1, x] if y else 0       # 테두리 바로 밑은 어둠으로 내려가는 줄
            k = {0x11: 0x21, 0x13: 0xa3, 0x14: 0xa4}.get(above, 0x16)
            low = 0x23 if not sw[y, x] else 0x24 if not se[y, x] else 0
            k = low or k
        out[y, x] = k
    return out


def cave_walls(t, up, main, rng):
    """어둠의 테두리와 벽 앞면을 main 에. 부서진 줄이 있는 열을 돌려준다."""
    face = (up >= 1) & (up <= CAVE_ROWS)
    fold = folds(t, up, rng)
    # 화면 위로 벗어나는 벽은 테두리를 첫 줄로 내리고 앞면을 그만큼 줄인다(가운데 줄부터 뺀다)
    top, cut = capped(t, up, CAVE_ROWS)
    row = up.copy()
    for x in np.nonzero(cut)[0]:
        if up[8, x] < CAVE_ROWS - 1:        # 테두리 바로 밑은 앞면 첫 줄
            row[9, x] = 1
    t = top
    rim = rims(t, {(x, 9 if cut[x] and y == 9 - up[8, x] else y): v for (x, y), v in fold.items()})
    left, right = shift(up, -1, 0), shift(up, 1, 0)
    crack = {}
    for y, x in zip(*np.nonzero(t | face)):
        if t[y, x]:
            main[y, x] = RIM[rim[y, x]]
            continue
        r, a, b = up[y, x], left[y, x], right[y, x]
        first = (x, y - r + 1)
        i = 2 if b > r else 0 if a > r else 3 if b < r else fold.get(first, 1)
        main[y, x] = C | (0x20 + 16 * row[y, x] + i)
        if r == CAVE_ROWS and i in SPILL and rng.random() < 0.35:
            main[y, x] = SPILL[i]
        if i == 1 and a == b == r:
            if r == 3 and first not in crack:
                crack[first] = rng.random() < 0.2 and not crack.get((x - 1, first[1]))
            if r >= 3 and crack.get(first):
                main[y, x] = CRACK[r]
    return {(x, y + CAVE_ROWS) for (x, y), k in crack.items() if k}


def hill_walls(t, up, main, rng):
    """높은 땅의 테두리와 절벽 앞면(배치 407: 합성 칸 = 타일 번호 - 0x0c)."""
    rim, face = road_scenes.rims(t), road_scenes.faces(t)
    main[rim > 0] = C | (rim[rim > 0] - 0x0c)
    on = (face > 0) & ~t
    main[on] = C | (face[on] - 0x0c)
    main[on & (face == 0x66)] = C | (0x60 - 0x0c)
    left, right = shift(up, -1, 0), shift(up, 1, 0)
    for y, x in zip(*np.nonzero(up == HILL_ROWS + 1)):
        if rng.random() < 0.7:
            main[y, x] = TUFT[0 if left[y, x] > up[y, x] else 2 if right[y, x] > up[y, x] else 1]
    return set()


def terrace(go, low, high, wall):
    """한 단 높은 바닥(구4 칸 높이 7, 낮은 바닥은 6). 높은 칸의 윗면은 한 줄 위에 보이고 맨 아랫줄은 앞면이다.
    low = 낮은 높이로 설 수 있는 칸. 막힌 칸과 벽 밑은 가까운 바닥을 따른다."""
    up = high == 7
    pit = ~up & shift(up, 0, -1) & low                  # 앞면 바로 밑의 낮은 바닥(한 줄짜리 구덩이도)
    lab = go & (up | shift(up, 0, 1)) & ~pit
    known = go.copy()
    foot = ~go & ~wall & up & shift(lab, 0, -1)         # 앞면 줄
    lab |= foot
    known |= foot
    lab = lab[tuple(nd.distance_transform_edt(~known, return_distances=False, return_indices=True))]
    lab = drop_small(opened(lab, 2, 2), 8)              # 높은 바닥이 두 칸보다 가늘면 그릴 타일이 없다
    lab = ~drop_small(~lab, 2)
    # 다섯 칸 넘게 곧은 턱은 가운데 두 칸을 한 칸 물리거나 내민다
    for _ in range(4):
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            edge = lab & ~shift(lab, dx, dy) & ~wall
            for line in range(8, (edge.shape[1] if dx else edge.shape[0]) - 8):
                row = edge[:, line] if dx else edge[line]
                k = 8
                while k < len(row) - 8:
                    e = k
                    while e < len(row) - 8 and row[e]:
                        e += 1
                    if e - k >= 5:
                        for m, on in ((m, on) for m in (k + (e - k) // 2 - 1, k + (e - k) // 2, k + 2, e - 4) for on in (False, True)):
                            new = lab.copy()
                            c = line + (dx + dy if on else 0)
                            new[(slice(m, m + 2), c) if dx else (c, slice(m, m + 2))] = on
                            if (opened(new, 2, 2) == new).all() and (opened(~new, 1, 2) | opened(~new, 2, 1) == ~new).all():
                                lab = new
                                break
                    k = max(e, k + 1)
    return lab


def ledge_tiles(tiles):
    """타일들(번호, 16, 16, 4)의 빈 번호 DRY·SPOT 에 물빛 없는 턱 앞면과 한 칸짜리 그늘을 넣는다."""
    assert not tiles[[DRY, SPOT]][..., 3].any()
    front, start, end = tiles[0xa6], tiles[SHADE[0]], tiles[SHADE[2]]
    tiles[DRY] = np.where(front[..., 3:] == 255, front, 0)
    tiles[SPOT] = np.where(start[..., 3:] < end[..., 3:], start, end)


def ledges(t):
    """높은 바닥 t 의 턱: [(y, x, 타일)]. 남쪽은 짧은 앞면, 다른 쪽은 가는 선(신4 배치 287 의 이웃 규칙, 물 없는 앞면 타일)."""
    n, e, s, w = (shift(t, *d) for d in ((0, -1), (1, 0), (0, 1), (-1, 0)))
    nw, ne, se, sw = (shift(t, *d) for d in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
    out = []
    for y, x in zip(*np.nonzero(t)):
        if not s[y, x]:
            k, k2 = (0xa7, 0xb7) if not w[y, x] else (0xa5, 0xb5) if not e[y, x] else (0x36, DRY)
            out += [(y, x, k)] + ([(y + 1, x, k2)] if y + 1 < t.shape[0] else [])
        elif not n[y, x]:
            out.append((y, x, 0x47 if not w[y, x] else 0x45 if not e[y, x] else 0x69))
        else:
            out += [(y, x, k) for k, no in ((0x57, ~w), (0x55, ~e)) if no[y, x]]
        if s[y, x]:
            out += [(y, x, k) for k, on in ((0x84, w & ~sw), (0x83, e & ~se)) if on[y, x]]
        if n[y, x]:
            out += [(y, x, k) for k, on in ((0x94, w & ~nw), (0x93, e & ~ne)) if on[y, x]]
    # 오른쪽이 높은 낮은 바닥의 그늘
    side = ~t & e & ne & ~n
    up, down = shift(side, 0, -1), shift(side, 0, 1)
    out += [(y, x, (SHADE[1] if down[y, x] else SHADE[2]) if up[y, x] else SHADE[0] if down[y, x] else SPOT) for y, x in zip(*np.nonzero(side))]
    return out


def paint(look, go, low, high, plan, x0, y0, rng, pool):
    """한 화면의 (바닥, 칸, 위, 위 깊이). low = 낮은 높이로 설 수 있는 칸, high = 구4 칸 높이, pool = 아직 안 쓴 바닥 무늬."""
    gh, gw = go.shape
    go, low, high = pad(go), pad(low), pad(high)
    h, w = go.shape
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    X, Y = 8 - x0, 8 - y0                   # 맵 칸 → 배열 자리
    solid = ~go
    if plan.mouth:                          # 입구 위쪽은 절벽이 덮는다
        mx, my = plan.mouth[0] + X, plan.mouth[1] + Y
        solid[:my + look.rows + 1, mx:mx + 2] = True
    t = high_ground(solid, look.rows)
    fixed = np.zeros((h, w), bool)
    if plan.mouth:
        fixed[:my + look.rows + 2, mx - 3:mx + 5] = True
    for cells, x, y in plan.trees:
        for dx, dy in cells:                # 밑동 자리는 높은 땅으로 남긴다
            if dy > -2 and 0 <= y + Y + dy < h and 0 <= x + X + dx < w:
                fixed[y + Y + dy, x + X + dx] = True
    for x, y in plan.open:                  # 절벽 대신 물건이 막는 칸
        t[y + Y, x + X] = False
    if plan.shutter:                        # 창살은 가장 넓게 곧은 앞면 가운데. 그 벽은 네 칸을 곧게 둔다
        up = drop(t, look.rows)
        best = max(((x, y) for y in range(9, h - 9) for x in range(9, w - 11)
                    if (up[y, x - 1:x + 3] == 2).all() and (up[y + 1, x - 1:x + 3] == 3).all()), key=lambda p: (p[1], -abs(p[0] - w // 2)))
        fixed[best[1] - 6:best[1] + 3, best[0] - 1:best[0] + 3] = True
    t = ragged(t, solid, look, rng, fixed)
    up = drop(t, look.rows)
    face = (up >= 1) & (up <= look.rows)
    wall = t | face
    main, top, depth = np.full((h, w), 1), np.full((h, w), NONE), np.full((h, w), FLAT)
    crumbs = (cave_walls if look.cave else hill_walls)(t, up, main, rng)
    # 높은 땅의 위·옆 테두리는 바깥 땅 위에 얹힌 그림
    inner = t & shift(t, 0, -1) & (shift(t, -1, 0) & shift(t, 1, 0) | ~shift(t, 0, 1))
    # 앞면이 끝나기 전에 다시 나온 높은 땅: 테두리 뒤로 앞면이 이어진다
    above = shift(up, 0, -1)
    shown = capped(t, up, look.rows)[0] if look.cave else t
    for y, x in zip(*np.nonzero(t & ~shift(shown, 0, -1) & (above >= 1) & (above < look.rows))):
        lip = LIP[look.cave][main[y, x]]
        r = above[y, x] + 1
        first = (0x20 if look.cave else 0x24) + 16 * r
        side = (int(main[y - 1, x]) & 0x7fff) - first + 16       # 바로 위 앞면의 왼끝·가운데·오른끝을 잇는다
        main[y, x] = C | (first + (side if 0 <= side <= (4 if look.cave else 2) else 1))
        top[y, x] = lip
    floor = np.where(inner, look.top, look.base) + phase
    right = shift(up, 1, 0)
    shades = {look.rows: 0x58, look.rows - 1: 0x48, look.rows - 2: 0x38}
    for y, x in zip(*np.nonzero(~wall)):
        main[y, x] = shades.get(int(right[y, x]), 0x3f if (x, y) in crumbs else main[y, x])
    deck = np.zeros((h, w), bool)           # 한 단 높은 바닥
    if look.cave:
        deck = terrace(go, low, high, wall)
        for y, x, k in ledges(deck):
            if wall[y, x]:
                continue
            if wall[y - 1, x]:              # 벽의 그늘에서 이어진다
                k = {SHADE[0]: SHADE[1], SPOT: SHADE[2]}.get(k, k)
            if main[y, x] == 1 or k not in SHADE and (main[y, x] == 0x3f or k & C and main[y, x] in SHADE):      # 합성 칸은 위 층에 못 놓는다
                main[y, x] = k
            elif k not in SHADE and top[y, x] == NONE:
                top[y, x] = k
    # 턱의 앞면이거나 높은 바닥 바로 옆·밑이라 막힌 칸은 턱이 막는다. 물건은 그 밖의 막힌 칸에만 놓는다
    n, e, s, west = (shift(deck, *d) for d in ((0, -1), (1, 0), (0, 1), (-1, 0)))
    blocked = solid & ~wall & ~(deck & ~s) & ~(~deck & (n | e | west))
    free = blocked.copy()

    def level(cells, x, y):
        """물건이 앉는 바닥이 앞뒤 줄까지 한 높이인가."""
        at = deck[y - 1:y + 2, [x + dx for dx, dy in cells if dy == 0 and cells[dx, dy] not in (0x12d, (0x12d,))]]
        return bool((at == at[1, 0]).all())

    def put(cells, x, y):
        """물건을 놓는다. 땅에 닿는 줄은 막힌 칸이어야 한다(그늘 12d 는 빼고). 뒤에 선 인물만 가리게 깊이는 밑바닥에서 잰다."""
        z = 7 + int(deck[y, x])             # 그 바닥에 선 인물의 높이
        for (dx, dy), ks in cells.items():
            i, j = x + dx, y + dy
            ks = ks if isinstance(ks, tuple) else (ks,)
            if not (8 <= i < w - 8 and 8 <= j < h - 8) or ks == (0x12d,) and top[j, i] != NONE:
                continue
            ks = tuple(k for k in ks if k != 0x12d) or ks
            if main[j, i] in SHADE and top[j, i] != NONE:       # 물건 밑에는 그늘보다 턱의 테두리를 남긴다
                main[j, i] = top[j, i]
            if len(ks) > 1:
                main[j, i] = C | UNDER[ks[-2]]
            top[j, i] = ks[-1]
            if go[j, i]:
                depth[j, i] = 0 if ks == (0x12d,) else z + min(-dy, 4)
            if ks != (0x12d,):
                free[j, i] = False

    for cells, x, y in plan.things:
        feet = [(x + X + dx, y + Y) for (dx, dy), k in cells.items() if dy == 0 and k not in (0x12d, (0x12d,))]
        assert all(free[j, i] for i, j in feet), ('막힌 칸이 아님', x, y)
        assert not look.cave or level(cells, x + X, y + Y), ('바닥 높이가 고르지 않음', x, y)
        put(cells, x + X, y + Y)
    for cells, x, y in plan.trees:          # 절벽 위의 나무
        for (dx, dy), k in cells.items():
            i, j = x + X + dx, y + Y + dy
            if 8 <= i < w - 8 and 8 <= j < h - 8:
                assert not go[j, i], ('나무가 길을 덮음', i - X, j - Y)
                top[j, i] = k
    rock = {(dx, dy - 1): look.rock + 16 * dy + dx for dy in (0, 1) for dx in (0, 1)}
    for cells, need in [(c, 0) for c in plan.filler] + [(rock, 0), (rock, 1), ({(0, 0): look.stone}, 0)]:
        for y in range(8, h - 8):
            for x in range(8, w - 8):
                on = [(x + dx, y + dy, dy) for dx, dy in cells]
                if all(8 <= i < w - 8 and 8 <= j < h - 8 and (free[j, i] or need and dy < 0 and go[j, i] and top[j, i] == NONE)
                       for i, j, dy in on) and (len(cells) == 1 or level(cells, x, y)):
                    put(cells, x, y)
    if plan.shutter:
        put(SHUTTER, *best)
    if plan.mouth:
        gate = GATES[look.tiles]
        above = 5 - len(gate)               # 여섯 줄짜리 입구는 한 줄 위에서 시작한다
        for j, row in enumerate(gate, above):
            for i, k in enumerate(row):
                y, x = my + j, mx - 1 + i
                if k is None:
                    continue
                top[y, x] = k
                if i in (1, 2):
                    depth[y, x] = high[my + 3, mx] + {2: 3, 3: 2}.get(j, 5)
                    if j != above:
                        main[y, x], floor[y, x] = 1, look.base + phase[y, x]
        for y in range(8, my + above):      # 입구 안으로 들어간 인물은 절벽에 가린다
            for x in (mx, mx + 1):
                top[y, x], depth[y, x] = look.top + phase[y, x], 0x4d
    for (x, y), k in plan.glow.items():
        main[y + Y, x + X] = k
    # 바닥 무늬: 신4 의 무늬를 갈 수 있는 빈 바닥에, 서로 떨어뜨려서
    clear = go & (main == 1) & (top == NONE) & ~wall
    clear[:10] = clear[-10:] = False
    clear[:, :10] = clear[:, -10:] = False
    used, goal = 0, 0.16 * go[8:-8, 8:-8].sum()
    for m in sorted(pool, key=lambda m: -len(m) + 30 * rng.random()):
        if used + len(m) > goal * 1.25:
            continue
        spots = [(x, y) for y in range(8, h - 8) for x in range(8, w - 8)
                 if all(y + dy < h - 8 and x + dx < w - 8 and clear[y + dy, x + dx] for dx, dy in m)]
        if not spots:
            continue
        x, y = spots[rng.integers(len(spots))]
        for (dx, dy), k in m.items():
            main[y + dy, x + dx], floor[y + dy, x + dx] = k, look.patch + phase[y + dy, x + dx]
            clear[max(0, y + dy - 2):y + dy + 3, max(0, x + dx - 2):x + dx + 3] = False
        pool.remove(m)
        used += len(m)
    for y, x in zip(*np.nonzero(go & (main == 1) & (top == NONE) & ~wall & (floor == look.base + phase))):
        if rng.random() < 0.02:
            main[y, x] = look.pebbles[rng.integers(len(look.pebbles))]
    hidden = wall & go
    if plan.mouth:
        hidden[:my + look.rows + 1, mx:mx + 2] = False
    assert not hidden.any() and not free[8:-8, 8:-8].any(), (x0, y0, int(hidden.sum()), int(free[8:-8, 8:-8].sum()))
    return [a[8:-8, 8:-8] for a in (floor, main, top, depth)]


# 겹친 물건에서 뒤쪽 타일을 담은 합성 칸(1 + 타일)
UNDER = {0x10e: 0x134, 0x10f: 0x135, 0x11e: 0x144, 0x11f: 0x145, 0x12e: 0x154, 0x12f: 0x155, 0x13e: 0x106, 0x13f: 0x107, 0x14e: 0x116, 0x14f: 0x117}


def build(M, O, N, out, scene_recs, scenes=SCENES, note='지지키 동굴(cave_scenes.py)'):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)], scenes = SCENES 꼴의 표(다른 동굴의 파일이 자기 표를 넘긴다)."""
    lines, report = [], []
    pools = {id(look): patches(M, N, look) for look in {id(e[0]): e[0] for e in scenes.values()}.values()}
    for name, wd in sorted(scene_recs, key=lambda r: list(scenes).index(r[0])):     # 무늬를 나눠 쓰는 차례
        look, area, plans, rooms = scenes[name]
        rec, cp = O.rec(wd[0]), O.rec(wd[3])
        walk = road_scenes.Walk(rec, cp)
        o = walk.v
        cells = [o.copy(), np.full((H, W), NONE), np.full((H, W), KEEP_OLD), np.full((H, W), NONE), np.full((H, W), NONE)]
        layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)
        un, other = [], []
        for x0, y0, w, h, places in screens(area, walk, rec, O.rec(wd[1])):
            go, low, body = (np.zeros((h, w), bool) for _ in range(3))
            for x, y, z in places:
                for c in (0, 1):
                    if 0 <= x + c - x0 < w and 0 <= y - y0 < h:
                        go[y - y0, x + c - x0] = True
                        low[y - y0, x + c - x0] |= z == 7
                        body[max(0, y - y0 - 3):y - y0 + 1, x + c - x0] = True
            box = np.s_[y0:y0 + h, x0:x0 + w]

            def draw(plan, seed):
                return paint(look, go, low, o[box] & 63, plan, x0, y0, np.random.default_rng([ord(c) for c in name] + [x0, y0, seed]), pools[id(look)])
            for a, b in zip(cells[1:], draw(plans[x0, y0], 0)):
                a[box] = b
            other += [(room, box, draw(plan, 1)) for room, (at, plan) in rooms.items() if at == (x0, y0)]
            for y, x in zip(*np.nonzero(body)):
                v = int(o[y0 + y, x0 + x])
                if v >= 0x8000:
                    un += ['uncover\t%s\t%d\t%d\t%d' % (name, x0 + x, y0 + y, k)
                           for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]
        deco = 'cave_' + name.replace('#', '_')

        def save(c, tail=''):
            np.stack(c, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + tail + '.bin'))
        save(cells)
        lines.append('scene\t%s\t%d\t%d\t%s\t-' % (name, look.tiles, look.comp, deco))
        for (rx, ry), box, pics in other:
            c2 = [a.copy() for a in cells]
            for a, b in zip(c2[1:], pics):
                a[box] = b
            save(c2, '_%d_%d' % (rx, ry))
            lines.append('room\t%s\t%d\t%d\t%s_%d_%d' % (name, rx, ry, deco, rx, ry))
        lines += ['made\t' + name] + un
        report.append((name, M.tag(wd[0]), '·'.join(map(str, look.layouts)), '-', '-', '-',
                       '%s: t%d c%d %s' % (note, look.tiles, look.comp, deco)))
        ship_scenes.write_new4_set(M, N, out, look.tiles, look.comp)
        if np.isin(cells[2:4], (DRY, SPOT)).any():
            path = os.path.join(out, 'tiles', 't%03d.png' % look.tiles)
            sheet = np.array(Image.open(path).convert('RGBA'))
            tiles = sheet.reshape(-1, 16, 16, 16, 4).swapaxes(1, 2).reshape(-1, 16, 16, 4).copy()
            ledge_tiles(tiles)
            Image.fromarray(tiles.reshape(-1, 16, 16, 16, 4).swapaxes(1, 2).reshape(sheet.shape)).save(path)
    return lines, report
