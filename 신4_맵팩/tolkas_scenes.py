"""톨카스 동굴(J#77·J#103)과 그 입구(J#88)를 신4 톨카스 동굴(CV16000·CV16100·CV16200)과 톨카스 폐도(RD32000·RD32100) 타일로 만든다.

벽·턱·바닥은 cave_scenes 의 규칙 그대로이고, 여기서는 신4 톨카스 배치에 있는 것만 더한다.
  - 막힌 칸을 메우는 것: 벽에서 흘러내린 회색 돌무더기(신4 톨카스 배치에는 cave_scenes 의 갈색 바위·종유석이 없다)
  - 구덩이: 막힌 칸에만. 뒤쪽은 안벽(5·6·7), 옆은 바깥 칸의 테두리 줄, 앞은 어둠과 테두리의 합성 칸
  - 말뚝에 밧줄을 맨 울타리, 통, 상자
  - 입구 산길: 마른 나무와 절벽 색의 작은 돌
"""
import os

import numpy as np
from scipy import ndimage as nd

import cave_scenes as CS
from road_scenes import FLAT, H, NONE, W, shift

C = 0x8000
CAVE, HILL = CS.cave_look(484, (289, 290, 403) * 3), CS.hill_look(486, (292, 410))     # 방이 많아 바닥 무늬는 세 번까지 쓴다
HILL.pebbles = (1,)                     # 폐도 바닥에는 잔돌이 없다
CAVE.pebbles = (0x105,)                 # 갈 수 있는 바닥에는 작은 돌가루만. 돌무더기는 막힌 칸의 표시다

# ---- 물건 ----
HOLE = 0x33
POST, POST2 = {0: 0x5c, -1: 0x3c, -2: 0x2c}, {0: 0x5c, -1: 0x140, -2: 0x130}


def fence(w):
    """폭 w 칸의 울타리: 양 끝 말뚝과 그 사이 밧줄(신4 배치 289 의 38..42, 52..54)."""
    out = {(0, dy): k for dy, k in POST.items()}
    out.update({(w - 1, dy): k for dy, k in POST2.items()})
    rope = [0xd] + [0xe] * (w - 4) + [0xf] if w > 3 else [0xe]
    out.update({(1 + i, -1): k for i, k in enumerate(rope)})
    return out


HEAP = {(0, -1): 0x4a, (1, -1): 0x4f, (0, 0): 0x6b, (1, 0): 0x6e}
HEAP3 = {(0, -1): 0x4a, (1, -1): 0x4b, (2, -1): 0x4f, (0, 0): 0x6b, (1, 0): 0x6c, (2, 0): 0x6e}
TALL = {(0, -2): 0x4a, (1, -2): 0x4f, (0, -1): 0x5a, (1, -1): 0x5f, (0, 0): 0x6b, (1, 0): 0x6e}
DEAD = {at: k for at, k in CS.DEAD_TREE.items() if at != (0, 0)}
RUBBLE = (TALL, HEAP3, HEAP)
# cave_scenes 가 두 칸·한 칸짜리 바위로 메운 자리의 타일 → 이곳의 타일
CAVE_ROCK = {0x1a0: 0x4a, 0x1a1: 0x4f, 0x1b0: 0x6b, 0x1b1: 0x6e}
STONE = 0x1c0


class Plan(CS.Plan):
    """pits = [{y: (x0, x1)}] 구덩이의 칸, fences = [(왼쪽 말뚝 x, y, 폭)]."""
    def __init__(s, things=(), pits=(), fences=(), open=(), **k):
        s.pits, s.fences = [{(x, y) for y, (a, b) in p.items() for x in range(a, b + 1)} for p in pits], fences
        for x, y, w in fences:              # 구덩이는 말뚝 사이까지 이어진다
            next(p for p in s.pits if (x + 1, y - 1) in p).update((x + i, y) for i in range(1, w - 1))
        holes = set().union(*s.pits)
        rows = [({(0, 0): HOLE}, x, y) for x, y in sorted(holes)]
        posts = [(fence(w), x, y) for x, y, w in fences]
        feet = {(x + i, y) for x, y, w in fences for i in range(w)}
        super().__init__(rows + posts + list(things), open=sorted(holes | feet | set(open)), **{'filler': RUBBLE, **k})


def box(x0, y0, x1, y1):
    return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]


BARREL, BARRELS, CRATE, CRATES, STEP = CS.BARREL, CS.BARRELS, CS.CRATE, CS.CRATES, CS.CRATE_STEP

# 방이 화면을 나눠 쓰는 곳은 방마다 물건·구덩이·벽 굴곡을 다르게 한다
PIT_NE = {23: (87, 88), 24: (87, 89), 25: (87, 89), 26: (88, 90)}
SCENES = {
    'J#88': (HILL, ((96, 0, 32, 32), ((111, 31), (111, 1))), {(96, 0): CS.Plan(
        [(DEAD, 98, 12), (DEAD, 102, 17), (DEAD, 121, 12)], mouth=(111, 1))}, {}),
    'J#103': (CAVE, ((0, 32, 32, 48), ((15, 79), (15, 33))), {(0, 32): Plan(
        [(CRATES, 4, 47), (BARREL, 7, 45), (BARREL, 11, 47)],
        pits=[{42: (26, 27), 43: (26, 27), 44: (26, 27), 45: (25, 27), 46: (23, 27), 47: (23, 27), 48: (23, 27)}], fences=[(24, 49, 4)],
        open=box(25, 40, 27, 41), glow={(15, 78): C | 0x87, (16, 78): C | 0x13c, (15, 79): C | 0x97, (16, 79): C | 0x14c})}, {}),
    'J#77': (CAVE, None, {
        (0, 0): Plan([(BARREL, 28, 5)], open=box(26, 1, 29, 5)),
        (0, 32): Plan([(CRATE, 6, 36)]),
        (0, 64): Plan(),
        (32, 0): Plan(pits=[{7: (40, 41), 8: (39, 41), 9: (39, 41), 10: (39, 42)}], fences=[(38, 11, 5)]),
        (32, 32): Plan([(CRATE, 55, 39)]),
        (32, 48): Plan([(STEP, 58, 52)], open=box(56, 48, 60, 52)),
        (64, 0): Plan([(BARREL, 82, 6)]),
        (64, 16): Plan([(CRATE, 80, 25)], pits=[PIT_NE], fences=[(87, 27, 3)], open=box(87, 28, 88, 28)),
        (64, 32): Plan(),
        (64, 48): Plan(),
        (64, 64): Plan(pits=[{73: (84, 85), 74: (83, 85), 75: (84, 88), 76: (84, 88), 77: (85, 87)}], open=box(84, 77, 88, 77)),
        (96, 0): Plan([(BARREL, 115, 4)], open=box(115, 0, 116, 4) + box(101, 15, 102, 15) + box(116, 15, 117, 15)),
        (96, 16): Plan([(BARREL, 115, 28)]),
        (96, 32): Plan([(BARREL, 120, 36)], pits=[{39: (102, 103), 40: (100, 103), 41: (100, 103)},
                                                  {40: (118, 119), 41: (118, 121), 42: (118, 120), 43: (118, 120)}], fences=[(118, 44, 3)]),
    }, {
        (6, 9): ((0, 32), Plan([(BARREL, 6, 36)])),
        (4, 9): ((32, 0), Plan()),
        (6, 5): ((32, 32), Plan([(BARREL, 55, 39)])),
        (8, 5): ((32, 32), Plan(open=box(37, 45, 38, 45))),
        (3, 9): ((32, 32), Plan([(CRATE, 55, 39)], open=box(41, 46, 42, 46) + box(59, 46, 60, 46))),
        (8, 4): ((64, 16), Plan([(BARREL, 80, 25)])),
        (7, 7): ((64, 16), Plan([(BARREL, 80, 25)], pits=[PIT_NE], open=box(87, 27, 89, 28))),
        (7, 10): ((64, 16), Plan([(CRATE, 80, 25)], open=box(71, 29, 73, 29))),
        (7, 5): ((64, 32), Plan(pits=[{41: (74, 75), 42: (71, 75), 43: (71, 75)}], open=box(74, 40, 75, 40))),
        (3, 8): ((64, 64), Plan([(BARREL, 84, 74)])),
        (7, 6): ((96, 16), Plan([(CRATE, 115, 27)])),
        (7, 9): ((96, 16), Plan(open=box(102, 28, 103, 28))),
        (6, 8): ((96, 32), Plan([(BARREL, 120, 36)], pits=[{39: (102, 103), 40: (100, 103), 41: (100, 103)}])),
    }),
}
# 구덩이 바로 위 벽 앞면의 맨 아랫줄과 그 밑: 어둠으로 흐려진다(신4 배치 289·403)
FADE = {0x60: (0x102, 0x18d), 0x61: (0x101, 0x18c), 0x62: (0x100, 0x18b), 0x63: (0x103, 0x18e), 0x64: (0x104, 0x18f),
        0x5c: (0x102, 0x18d), 0x5d: (0x101, 0x18c), 0x5e: (0x100, 0x18b)}


def holes(d, go, pit):
    """구덩이 하나. d = 장식 칸, go = 갈 수 있는 칸인가, pit = {(x, y)}. 신4 배치 289·290·403 의 타일 순서:
    뒤쪽은 안벽(5·6·7)과 그 밑의 흐려지는 줄(15·17), 앞쪽 모서리는 비스듬한 합성 칸(어둠 + 테두리), 앞변은 바깥 줄의 합성 칸 8d.
    합성 칸은 테두리 바깥의 어둠을 비워 바닥이 보인다."""
    floor, main, top, depth = (d[..., i] for i in (1, 2, 3, 4))
    front, dot = C | 0x8d, {0x83, 0x84, 0x93, 0x94}
    ledge = {0x36, 0xa5, CS.DRY, 0xa7, 0xb5, 0xb7, 0x45, 0x47, 0x55, 0x57, 0x69, front} | dot
    hole = np.zeros((H, W), bool)
    for x, y in pit:
        assert not go[y, x], ('구덩이가 길에', x, y)
        hole[y, x] = True
    wall = main >= C
    out = ~hole & ~wall                     # 테두리를 그릴 바깥 바닥

    def is_out(x, y):
        return 0 <= x < W and 0 <= y < H and bool(out[y, x])

    def line(y, x, k):
        """바깥 바닥의 테두리 줄. 이미 줄이 있으면 겹친다."""
        if main[y, x] in CAVE.pebbles or main[y, x] < 0x100 and floor[y, x] & ~0x33 != CAVE.patch and (
                main[y, x] not in ledge or main[y, x] in dot and k not in dot):
            main[y, x] = k
        elif top[y, x] == NONE:
            top[y, x], depth[y, x] = 0x69 if k == front else k, FLAT
    lip = out | (main >= C) & (main <= C + 2)       # 벽의 위쪽 테두리 칸도 옆에서는 바깥 바닥이다

    def beside(x, y):
        return 0 <= x < W and bool(lip[y, x])
    back = {}                               # 칸 → 그 칸의 안벽 타일
    for x, y in sorted(pit, key=lambda p: (p[1], p[0])):
        n, s, w, e = is_out(x, y - 1), is_out(x, y + 1), beside(x - 1, y), beside(x + 1, y)
        ground = CAVE.base + x % 4 + y % 4 * 16
        if top[y, x] == HOLE:
            top[y, x] = NONE
        rim = int(main[y + 1, x]) if y + 1 < H and wall[y + 1, x] else 0
        # 앞을 막은 벽의 위쪽 테두리: 구덩이의 끝이면 비스듬히, 아니면 어둠 위에 얹는다
        if rim in (C, C + 1, C + 2):
            if rim == C and (w or is_out(x - 1, y + 1)):
                main[y + 1, x] = C | 0xb3
            elif rim == C + 2 and (e or is_out(x + 1, y + 1)):
                main[y + 1, x] = C | 0xb4
            elif w or e:
                s = True
            else:
                main[y + 1, x] = rim + 0xf0
        floor[y, x], main[y, x] = HOLE, 1
        if n:                               # 안벽
            k = back[x, y] = 5 if w else 7 if e else 6
            main[y, x] = k
            if k != 6:
                floor[y, x] = ground
            line(y - 1, x, {5: 0x83, 6: 0x36, 7: 0x84}[k])
        else:
            above = back.get((x, y - 1))
            if y and int(main[y - 1, x]) - C in FADE:
                main[y - 1, x], main[y, x] = FADE[int(main[y - 1, x]) - C]
            elif above in (5, 7):
                main[y, x] = above + 0x10
            if s and w != e:                # 앞쪽 모서리
                floor[y, x] = ground
                main[y, x] = C | ((0x7c if above == 5 else 0x7f) if w else 0x7e if above == 7 else 0x6f)
                if is_out(x, y + 1):
                    line(y + 1, x, 0x93 if w else 0x94)
                continue
            if w:
                line(y, x - 1, 0x55)
            if e:
                line(y, x + 1, 0x57)
        if is_out(x, y + 1):
            line(y + 1, x, front)
            if w and is_out(x - 1, y + 1):
                line(y + 1, x - 1, 0x93)
            if e and is_out(x + 1, y + 1):
                line(y + 1, x + 1, 0x94)


def dress(d, look, go, plan, x0, y0, w, h):
    """cave_scenes 의 결과 한 화면을 다듬는다. go = 칸마다 설 수 있는 가장 낮은 높이(0 = 갈 수 없음)."""
    main, top, depth = (d[..., i] for i in (2, 3, 4))
    at = np.zeros((H, W), bool)
    at[y0:y0 + h, x0:x0 + w] = True
    if look is HILL:                        # 폐도에는 큰 바위가 없다: 절벽 색의 작은 돌로
        r = look.rock
        mx, my = plan.mouth
        sill = main[my:my + 6, mx:mx + 2]   # 문턱에는 풀이 없다
        sill[np.isin(sill, list(CS.TUFT.values()))] = 1
        over = at & ((top == r) | (top == r + 1))
        top[over & (go > 0)], depth[over] = NONE, FLAT
        for y, x in zip(*np.nonzero(at & np.isin(top, (look.stone, r, r + 1, r + 16, r + 17)))):
            top[y, x] = (2, 4, 3)[(x + y) % 3]
        return
    for a, b in CAVE_ROCK.items():
        top[at & (top == a)] = b
    pits = set().union(*getattr(plan, 'pits', ()))
    for p in getattr(plan, 'pits', ()):
        holes(d, (go > 0) & at, p)
    wall = main >= C
    for y, x in zip(*np.nonzero(at & (top == STONE))):
        def side(dx, dy):
            i, j = x + dx, y + dy
            return x0 <= i < x0 + w and y0 <= j < y0 + h and bool(wall[j, i])
        above = y > y0 and not wall[y - 1, x] and top[y - 1, x] == NONE and (x, y - 1) not in pits
        if side(0, -1):
            top[y, x] = 0x3f
        elif (side(-1, 0) or side(1, 0)) and above:
            a, b = (0x4f, 0x6e) if side(-1, 0) else (0x4a, 0x6b)
            top[y, x], top[y - 1, x] = b, a
            if go[y - 1, x]:                # 바로 뒤에 선 인물만 가린다
                depth[y - 1, x] = go[y - 1, x] + 1
        else:
            main[y, x], top[y, x] = 0x107 if main[y, x] == 1 else main[y, x], 0x106


def raise_deck(deck, must, still):
    """높은 바닥으로만 설 수 있는 칸(must)이 낮게 그려지지 않게 높은 바닥을 넓힌다. 높은 바닥은 두 칸, 낮은 바닥은 한 칸에 두 칸보다
    가늘면 그릴 타일이 없어 그런 자리는 그대로 둔다. still = 물건이 앉아 있어 바꾸지 않는 칸."""
    def drawable(a):
        return (CS.opened(a, 2, 2) == a).all() and (CS.opened(~a, 1, 2) | CS.opened(~a, 2, 1) == ~a).all()
    while True:
        best = None
        for y, x in zip(*np.nonzero(must & ~deck)):
            for h in range(1, 5):
                for w in range(1, 5):
                    for j in range(y - h + 1, y + 1):
                        for i in range(x - w + 1, x + 1):
                            new = deck.copy()
                            new[j:j + h, i:i + w] = True
                            n = int((new & ~deck).sum())
                            if (best is None or n < best[0]) and not (new & ~deck & still).any() and drawable(new):
                                best = n, new
        if best is None:
            return deck
        deck = best[1]


def build(M, O, N, out, recs):
    paint, ragged, terrace = CS.paint, CS.ragged, CS.terrace
    seat = {}

    def closed_sides(t, solid, look, rng, fixed):
        """길이 없는 옆변과 아랫변은 바깥 어둠이 끝까지 닫는다. 벽 앞면이나 바닥이 변에 닿으면 그 너머로 굴이 이어지는 것처럼 보인다."""
        if look.cave:
            go = ~solid[8:-8, 8:-8]
            fixed = fixed.copy()
            for band, on, n in ((fixed[:9], go[0], 3), (fixed[-9:], go[-1], 3), (fixed.T[:9], go[:, 0], 5), (fixed.T[-9:], go[:, -1], 5)):
                band[:, nd.binary_dilation(np.pad(on, 8), iterations=n)] = True
            fixed[:, :9] = fixed[:, -9:] = True
            fixed[-9:, 8:-8] |= ~go[-2]
        return ragged(t, solid, look, rng, fixed)

    def deck(go, low, high, wall):
        must = np.zeros(go.shape, bool)
        must[8:-8, 8:-8] = (go & ~low)[8:-8, 8:-8]
        return raise_deck(terrace(go, low, high, wall), must, seat['still'])

    def draw(look, go, low, high, plan, x0, y0, rng, pool):
        still = seat['still'] = np.zeros([n + 16 for n in go.shape], bool)
        for cells, x, y in plan.things:
            for dx in {dx for (dx, dy), k in cells.items() if dy == 0 and k not in (0x12d, (0x12d,))}:
                still[y - y0 + 7:y - y0 + 10, x - x0 + 8 + dx] = True
        return paint(look, go, low, high, plan, x0, y0, rng, pool)
    CS.paint, CS.ragged, CS.terrace = draw, closed_sides, deck
    try:
        lines, report = CS.build(M, O, N, out, recs, SCENES, '톨카스동굴(tolkas_scenes.py)')
    finally:
        CS.paint, CS.ragged, CS.terrace = paint, ragged, terrace
    report = [tuple('·'.join(dict.fromkeys(v.split('·'))) if i == 2 else v for i, v in enumerate(r)) for r in report]
    for name, wd in recs:
        look, area, plans, rooms = SCENES[name]
        rec = O.rec(wd[0])
        walk = CS.road_scenes.Walk(rec, O.rec(wd[3]))
        views = {}
        for x0, y0, w, h, places in CS.screens(area, walk, rec, O.rec(wd[1])):
            go = np.zeros((H, W), int)      # 설 수 있는 가장 낮은 높이, 0 = 갈 수 없음
            for x, y, z in places:
                for i in range(x, min(x + 2, W)):
                    go[y, i] = min(go[y, i] or z, z)
            views[x0, y0] = go, w, h
        for tail, alt in [('', None)] + [('_%d_%d' % r, r) for r in rooms]:
            path = os.path.join(out, 'deco', 'cave_%s%s.bin' % (name.replace('#', '_'), tail))
            d = np.fromfile(path, '<u2').reshape(H, W, 5).astype(int)
            for at, (go, w, h) in views.items():
                dress(d, look, go, rooms[alt][1] if alt and rooms[alt][0] == at else plans[at], *at, w, h)
            d.astype('<u2').tofile(path)
    return lines, report
