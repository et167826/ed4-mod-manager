"""프레곤 동굴을 신4 그림으로 만든다: 입구 J#183 은 신4 프레곤산길(RD25000), 안쪽 J#193·J#178 은 신4 프레곤 동굴 타일.

벽·바닥·턱은 cave_scenes 가 깔고, 여기서는 프레곤만의 것을 더한다.
  - 낭떠러지: 바닥 남쪽의 막힌 칸을 파서 바닥 끝이 어둠으로 떨어지고 그 아래를 돌 테두리가 두른다(신4 배치 306 의 73..86, 21..33 과
    배치 400 의 52..65, 13..22 가 이웃 칸에 따라 쓰는 번호 그대로). 갈 수 있는 칸은 건드리지 않는다.
  - 밧줄 울타리, 통과 상자, 벽의 나무판
"""
import os
import struct

import numpy as np
from scipy import ndimage as nd

import cave_scenes as CS
import road_scenes
from cave_scenes import C, H, W, Plan, shift
from road_scenes import FLAT, NONE, opened, pad

CAVE, HILL = CS.cave_look(475, (306, 307, 400)), CS.hill_look(473, (311,))
HILL.rock, HILL.stone = 0x1da, 0x1fa     # 풀밭에 어울리는 이끼 낀 바위
B = 0x33                                # 어둠
STONES = (0x1c0,)
ROCK = {0x1b0: 1, 0x1b1: -1}            # 두 칸 바위의 아랫줄 → 짝이 되는 칸


def fence(n):
    """기둥 둘 사이에 밧줄을 건 울타리, 폭 n 칸(4 이상). 신4 배치 307 의 45..49, 6..9."""
    out = {(0, 0): 0x5c, (0, -1): 0x4c, (0, -2): 0x3c, (0, -3): 0x2c,
           (n - 1, 0): 0x5c, (n - 1, -1): 0x4c, (n - 1, -2): 0x5d, (n - 1, -3): 0x130}
    for x in range(1, n - 1):
        k = 0 if x == 1 else 2 if x == n - 2 else 1
        out[x, -2], out[x, 0] = 0xd + k, 0x132 + k
    return out


# 신4 배치 311 의 78..82, 12..18 에 선 나무. 밑동 두 칸이 막힌 칸에 서고 양옆의 뿌리는 길 위에 얹힌다
TREE = {(x - 2, y - 6): 0x201 + 16 * y + x for y, xs in enumerate(((2, 3), range(5), range(5), range(5), range(4), range(4), (1, 2))) for x in xs}
TREE = {(dx + 1, dy): k for (dx, dy), k in TREE.items()}
ROOTS = {-1: 0x261, 2: 0x264}
TREES = [(67, 12), (69, 26), (84, 25), (86, 15)]


class Pit:
    """낭떠러지 하나: 파도 되는 네모(맵 칸 x0, y0, x1, y1, 끝은 안 들어감)와 넓이."""
    def __init__(s, x0, y0, x1, y1, size, seed=0):
        s.box, s.size, s.seed = (x0, y0, x1, y1), size, seed


def plan(things=(), fences=(), **kw):
    """fences = (x, 기둥 밑의 줄, 폭, 높은 땅을 비울 줄)."""
    things, holes = list(things), list(kw.pop('open', ()))
    for x, y, n, row in fences:
        holes += [(x + i, row) for i in range(n)]
        things.append((fence(n), x, y))
    return Plan(things, open=holes, filler=CS.NATURE, **kw)


SCENES = {
    'J#183': (HILL, ((64, 0, 32, 32), ((94, 22), (79, 1))), {(64, 0): Plan([(TREE, x, y) for x, y in TREES], mouth=(79, 1),
              open=[(86, y) for y in range(10, 15)])}, {}),
    'J#193': (CAVE, ((0, 32, 32, 48), ((15, 79), (15, 33), (0, 40))), {(0, 32): plan([(CS.BARRELS, 4, 47), (CS.SPIRE, 23, 48)],
              glow={(15, 78): C | 0x87, (16, 78): C | 0x13c, (15, 79): C | 0x97, (16, 79): C | 0x14c})}, {}),
    'J#178': (CAVE, None, {
        (0, 0): plan(),
        (0, 16): plan([(CS.BARREL, 6, 23)]),
        (0, 32): plan([(CS.BARREL, 6, 36)]),
        (0, 64): plan([(CS.CRATE, 23, 68), (CS.SPIKE, 12, 67)]),
        (32, 0): plan(fences=[(35, 3, 5, -1)]),
        (32, 16): plan(fences=[(36, 30, 5, 30)]),
        (32, 32): plan(),
        (32, 64): plan([(CS.BARREL, 39, 67)]),
        (64, 0): plan([(CS.BARREL, 82, 6), (CS.CRATE, 68, 4)]),
        (64, 16): plan([(CS.CRATE, 80, 25), (CS.SPIKE, 90, 19)]),
        (64, 32): plan([(CS.CRATE, 75, 35)]),
        (64, 48): plan([(CS.CRATE, 70, 51)], shutter=True),
        (96, 0): plan([(CS.CRATE, 111, 4), (CS.SPIKE, 117, 9), (CS.BARREL, 124, 4)], fences=[(99, 15, 5, 15)]),
        (96, 16): plan(),
        (96, 32): plan([(CS.BARREL, 100, 41), (CS.CRATE, 103, 35), (CS.SPIKE, 107, 41)]),
    }, {        # 같은 화면을 쓰는 방 가운데 다르게 그릴 방
        (5, 14): ((0, 32), plan([(CS.CRATE, 6, 36)], shutter=True)),
        (3, 13): ((0, 64), plan([(CS.BARREL, 12, 67)], shutter=True)),
        (4, 11): ((32, 0), plan([(CS.CRATE, 36, 3)], fences=[(46, 15, 5, 15)])),
        (2, 13): ((32, 32), plan([(CS.BARREL, 55, 39)], fences=[(39, 46, 4, 46)])),
        (7, 9): ((64, 0), plan([(CS.SPIKE, 68, 4)])),
        (2, 11): ((64, 0), plan(shutter=True, open=[(84, 1), (84, 2)])),
        (3, 11): ((96, 0), plan([(CS.SPIKE, 110, 4), (CS.CRATE, 124, 4)])),
        (4, 14): ((96, 0), plan([(CS.CRATE, 99, 3), (CS.SPIKE, 124, 4), (CS.BARREL, 117, 9)], shutter=True)),
        (5, 10): ((96, 16), plan(shutter=True)),
        (8, 8): ((96, 32), plan([(CS.SPIKE, 103, 35), (CS.SPIKE, 107, 41)])),
        (5, 9): ((96, 32), plan([(CS.CRATE, 100, 41), (CS.BARREL, 103, 35), (CS.SPIKE, 118, 35), (CS.CRATE, 107, 41)], shutter=True)),
        (1, 11): ((96, 32), plan([(CS.SPIKE, 103, 35), (CS.CRATE, 118, 35), (CS.SPIKE, 107, 41)], fences=[(122, 46, 4, 46)])),
    }),
}
PITS = {                                # 장면 → {방(None = 바탕): [낭떠러지]}
    'J#193': {None: [Pit(1, 53, 16, 62, 26)]},
    'J#178': {None: [Pit(20, 24, 31, 31, 24), Pit(114, 24, 127, 31, 28), Pit(85, 58, 91, 63, 16), Pit(50, 43, 57, 47, 13),
                     Pit(71, 12, 77, 16, 10), Pit(24, 12, 30, 16, 9)],
              (5, 14): [Pit(1, 43, 9, 48, 12)],
              (3, 13): [Pit(24, 76, 30, 80, 9)],
              (2, 11): [Pit(71, 12, 77, 16, 10)],
              (5, 10): [Pit(114, 24, 127, 31, 28, 1)],
              (8, 8): [Pit(118, 44, 126, 48, 12)]},
}


class Placed:
    """J#193 은 시작 스크립트가 맵의 (32, 64) 화면을 (0, 32) 로 옮겨 놓고 쓴다. 그 맵을 옮긴 뒤의 모습으로 읽는다."""
    def __init__(s, O, rid):
        s.O, s.rid = O, rid

    def rec(s, k):
        r = s.O.rec(k)
        if k != s.rid:
            return r
        v = np.frombuffer(r[:W * H * 2], '<u2').reshape(H, W).copy()
        v[32:48, :32] = v[64:80, 32:64]
        return v.tobytes() + r[W * H * 2:]


def at(a, dx, dy):
    """(dx, dy) 옆에서 본 값. 둘레에 여유가 있는 배열이라 돌려 쓴다."""
    return np.roll(a, (-dy, -dx), (0, 1))


def grow(a):
    a = a | at(a, 1, 0) | at(a, -1, 0)
    return a | at(a, 0, 1) | at(a, 0, -1)


def thin(a):
    """2×2 네모가 안 들어가는 칸."""
    k = a & at(a, 1, 0)
    k &= at(k, 0, 1)
    k |= at(k, -1, 0)
    return a & ~(k | at(k, 0, -1))


def carve(pit, go, main, top, x0, y0, w, h):
    """화면 하나에서 낭떠러지로 팔 칸. 여유 여덟 칸을 두른 배열끼리."""
    X, Y = 8 - x0, 8 - y0
    dark = np.isin(main, list(CS.RIM.values()))
    solid = ~go
    stone = np.isin(top, STONES) & solid
    rock = np.isin(top, list(ROCK)) & solid
    # 아래에 벽 앞면이 달린 높은 땅의 밑 두 줄과 화면 가장자리는 남긴다
    may = np.zeros(go.shape, bool)
    a, b, c, d = pit.box
    may[b + Y:d + Y, a + X:c + X] = True
    keep = dark & ~(shift(dark, 0, 1) & shift(dark, 0, 2) & shift(dark, 0, 3))
    may &= (dark & ~keep) | stone | rock
    edge = np.zeros(go.shape, bool)
    edge[8:-8, 10:-10] = True
    may &= edge
    half = may & rock                       # 두 칸 바위는 두 칸 다 팔 수 있을 때만
    may &= ~rock | half & (at(half, 1, 0) & (top == 0x1b0) | at(half, -1, 0) & (top == 0x1b1))
    if not may.any():
        raise ValueError(('팔 자리가 없음', pit.box))
    # 네모 둘레만 떼어 셈한다
    cut = np.s_[max(0, b + Y - 6):d + Y + 6, max(0, a + X - 6):c + X + 6]
    whole = np.zeros(go.shape, bool)
    dark, may, stone, rock = dark[cut], may[cut], stone[cut], rock[cut]
    pairs = [(y, x, x + 1) for y, x in zip(*np.nonzero(may & (top[cut] == 0x1b0)))]

    def sound(p):
        t, floor = dark & ~p, ~dark & ~p
        near = grow(grow(p))
        if (p & at(floor, 0, 1)).any():                          # 남쪽은 늘 돌 테두리
            return False
        if (p & at(t, 0, -1)).any():                                # 북쪽은 늘 바닥(돌 테두리 밑이면 벽이 있어야 한다)
            return False
        if (thin(p)).any() or (thin(t) & near).any():
            return False
        if any(p[y, i] != p[y, j] for y, i, j in pairs):
            return False
        for m in (p, t):                                            # 비스듬히만 맞닿지 않는다
            a, b, c, d = m[:-1, :-1], m[:-1, 1:], m[1:, :-1], m[1:, 1:]
            if ((a & d & ~b & ~c | b & c & ~a & ~d) & near[:-1, :-1]).any():
                return False
        if (at(p, 1, 0) & at(p, -1, 0) & ~p).any() or (at(p, 0, 1) & at(p, 0, -1) & ~p).any():
            return False
        # 바닥 칸의 모서리가 하나로 정해지는가
        l, r = floor & at(p, -1, 0), floor & at(p, 1, 0)
        if (l & at(floor, -1, -1) & at(floor, -1, 1)).any() or (r & at(floor, 1, -1) & at(floor, 1, 1)).any():
            return False
        return nd.label(p)[1] <= 1

    rng = np.random.default_rng([ord('p'), *pit.box, pit.seed])
    waste = stone | rock
    lip = at(~dark & ~waste, 0, -1) & may

    def straight(m, t):
        """테두리에서 (네 칸, 다섯 칸)이 곧게 이어지는 자리의 수."""
        four = five = 0
        for dx, dy in ((0, -1), (-1, 0), (1, 0)):
            e = m & ~at(m, dx, dy)
            if m is not t:
                e &= ~at(t, dx, dy)
            e = e.T if dx else e
            r = e[:, :-3] & e[:, 1:-2] & e[:, 2:-1] & e[:, 3:]
            four += int(r.sum())
            five += int((r[:, :-1] & e[:, 4:]).sum())
        return four, five

    def cost(p):
        t = dark & ~p
        (a, b), (c, d) = straight(t, t), straight(p, t)
        return 0.8 * (a + c) + 12 * (b + d) + 1.2 * abs(int(p.sum()) - pit.size) - 0.8 * int((p & lip).sum()) - 0.7 * int((p & waste).sum())

    best, low = None, 1e9
    ys, xs = np.nonzero(may)
    for start in range(3):
        now = np.zeros(dark.shape, bool)
        level = cost(now)
        for step in range(900):
            heat = 2.5 * (1 - step / 900) + 0.05
            k = int(rng.integers(len(ys)))
            bw, bh = int(rng.integers(1, 5)), int(rng.integers(1, 4))
            box = np.s_[ys[k]:ys[k] + bh, xs[k]:xs[k] + bw]
            new = now.copy()
            new[box] = may[box] if rng.random() < 0.62 else False
            if (new == now).all():
                continue
            c = cost(new)
            if (c <= level or rng.random() < np.exp((level - c) / heat)) and sound(new):
                now, level = new, c
                if c < low and now.any():
                    best, low = new, c
    if best is None:
        raise ValueError(('낭떠러지를 못 팜', pit.box))
    whole[cut] = best
    return whole


def draw_pits(cells, box, go, pits):
    """낭떠러지를 화면 하나(cells = 바닥·칸·위·위 깊이)에 그린다. 판 칸을 돌려준다."""
    y0, x0 = box[0].start, box[1].start
    h, w = go.shape
    floor, main, top, depth = (pad(a[box].astype(int)) for a in cells)
    gp = pad(go)
    dark = np.isin(main, list(CS.RIM.values()))
    p = np.zeros(gp.shape, bool)
    for pit in pits:
        p |= carve(pit, gp, main, top, x0, y0, w, h)
    yy, xx = np.mgrid[:gp.shape[0], :gp.shape[1]]
    base = CAVE.base + xx % 4 + yy % 4 * 16
    for y, x in zip(*np.nonzero(p)):        # 판 자리의 바위를 치운다
        if top[y, x] in ROCK:
            top[y - 1, x], depth[y - 1, x] = NONE, FLAT
    main[p], top[p], depth[p], floor[p] = B, NONE, FLAT, B
    t = dark & ~p
    land = ~dark & ~p
    n, s, e, wst = (shift(land, *d) for d in ((0, -1), (0, 1), (1, 0), (-1, 0)))
    # 바닥이 떨어지는 앞면
    first = p & n
    for y, x in zip(*np.nonzero(first)):
        k = 5 if wst[y, x] else 7 if e[y, x] else 6
        main[y, x], floor[y, x] = k, base[y, x]
        if k != 6 and p[y + 1, x]:
            main[y + 1, x] = {5: 0x15, 7: 0x17}[k]
    # 돌 테두리는 어둠 위에
    near = nd.binary_dilation(p, np.ones((3, 3), bool))
    rim = CS.rims(t, {})
    for y, x in zip(*np.nonzero(t & near)):
        main[y, x] = CS.RIM[rim[y, x]]
        side = [p[y + b, x + a] for a, b in ((0, -1), (-1, 0), (1, 0))]
        if any(side):
            floor[y, x] = B
        if rim[y, x] in (0x10, 0x12) and n[y, x] and any(side[1:]):    # 바닥 끝이 테두리 뒤로 이어지는 모서리
            main[y, x], floor[y, x] = C | (0xb5 if rim[y, x] == 0x10 else 0xb6), base[y, x]
    # 바닥 쪽 가장자리의 선
    ps, pw, pe = shift(p, 0, 1), shift(p, -1, 0), shift(p, 1, 0)
    for y, x in zip(*np.nonzero(land & (ps | pw | pe))):
        at = lambda a, b: land[y + b, x + a]
        if ps[y, x]:
            ks = [0x84 if at(1, 1) else 0x83 if at(-1, 1) else 0x36]
        elif pe[y, x]:
            ks = [0x83 if at(1, -1) else 0x93 if at(1, 1) else 0x55]
        else:
            ks = [0x84 if at(-1, -1) else 0x94 if at(-1, 1) else 0x57]
        for k in ks:
            if main[y, x] == 1:
                main[y, x] = k
            elif top[y, x] == NONE:
                top[y, x], depth[y, x] = k, FLAT
    for a, b in zip(cells, (floor, main, top, depth)):
        a[box] = b[8:-8, 8:-8]
    return p[8:-8, 8:-8]


def build(M, O, N, out, recs):
    recs = list(recs)
    wd = dict(recs)
    O = Placed(O, wd['J#193'][0])
    lines, report = CS.build(M, O, N, out, recs, SCENES, '프레곤 동굴(pregon_scenes.py)')
    path = os.path.join(out, 'deco', 'cave_J_183.bin')
    a = np.fromfile(path, '<u2').reshape(H, W, 5)
    for x, y in TREES:
        for dx, k in ROOTS.items():
            if a[y, x + dx, 3] == NONE:
                a[y, x + dx, 3], a[y, x + dx, 4] = k, FLAT
    a.tofile(path)
    add_pits(O, out, wd)
    return lines, report


def add_pits(O, out, wd):
    """cave_scenes 가 만든 장식 파일에 낭떠러지를 그린다."""
    for name, rooms in PITS.items():
        rec, cp = O.rec(wd[name][0]), O.rec(wd[name][3])
        shown = {s[:2]: s for s in CS.screens(SCENES[name][1], road_scenes.Walk(rec, cp), rec, O.rec(wd[name][1]))}
        own = SCENES[name][3]
        done = None                         # 바탕 그림. 방의 그림은 자기 화면만 다르다
        for room in [None] + sorted(own):
            path = os.path.join(out, 'deco', 'cave_%s%s.bin' % (name.replace('#', '_'), '' if room is None else '_%d_%d' % room))
            a = np.fromfile(path, '<u2').reshape(H, W, 5).astype(int)
            cells = [a[..., i].copy() for i in range(1, 5)]
            if room is not None:
                x0, y0, w, h, _ = shown[own[room][0]]
                box = np.s_[y0:y0 + h, x0:x0 + w]
                for c, d in zip(cells, done):
                    mine = c[box].copy()
                    c[:] = d
                    c[box] = mine
            for x0, y0, w, h, places in shown.values():
                pits = [q for q in rooms.get(room, ()) if x0 <= q.box[0] < x0 + w and y0 <= q.box[1] < y0 + h]
                if not pits:
                    continue
                assert room is None or own[room][0] == (x0, y0), ('방의 화면이 아님', room)
                go = np.zeros((h, w), bool)
                for x, y, z in places:
                    for c in (0, 1):
                        if 0 <= x + c - x0 < w and 0 <= y - y0 < h:
                            go[y - y0, x + c - x0] = True
                p = draw_pits(cells, np.s_[y0:y0 + h, x0:x0 + w], go, pits)
                assert not (p & go).any(), ('갈 수 있는 칸을 팜', name, x0, y0)
            if room is None:
                done = cells
            np.stack([a[..., 0]] + cells, -1).astype('<u2').tofile(path)
