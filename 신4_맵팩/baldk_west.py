"""발크드 서쪽 길(텔초중간로, J#168)을 신4 キト間道(RD26000·RD26105, 배치 310·416) 그림으로 만든다.

걷는 칸을 뽑는 법과 절벽 규칙은 road_scenes.py(석별의 길)와 같고, 바닥·길·물건은 이곳 신4 그림을 따른다.
  - 절벽: 아래층과 위층이 같은 갈색 절벽. 좁은 자리까지 두 칸 너비의 절벽을 세운다
  - 절벽 밑: 밝은 풀이 들쭉날쭉 붙고, 위층 절벽의 밑에도 붙는다
  - 흙길: 방의 드나드는 변끼리 잇는 좁고 구불구불한 길. 변에서는 늘 같은 자리라 옆방의 길과 이어진다
  - 절벽이 안 들어가는 막힌 칸: 마른 나무와 갈색 바위. 덤불은 지나다니는 칸에만 둔다
한 화면을 여러 방이 쓰면 방마다 따로 깐다(maps.tsv 의 room 줄). 막힌 칸은 같고 길·나무·풀·위층 절벽이 다르다.
"""
import heapq
import os
from collections import defaultdict

import numpy as np
from scipy import ndimage as nd

import road_scenes as R
import ship_scenes
from road_scenes import FLAT, H, KEEP_OLD, NONE, W, pad, ring, same_outside, shift

SCENE, TILES, COMP = 'J#168', 472, 156
# 바닥 4×4 무늬의 첫 타일: 풀, 밝은 풀, 흙, 높은 땅
GRASS, LIGHT, DIRT, SAND = 0xc0, 0xc4, 0x84, 0x100
LIGHT_RING, DIRT_RING = 0xd8, 0x08
PEBBLES = (0x02, 0x03, 0x04)
# 물건: 칸 (dx, dy) → 위 타일. 나무의 기준은 밑동 왼쪽 아래 칸
TREE = {(x - 1, y - 5): 0x0c + 16 * y + x for y in range(6) for x in range(4) if (x, y) not in ((0, 0), (0, 3), (3, 5))}
TREE_FOOT = [(0, 0), (1, 0), (0, -1), (1, -1)]
TRUNK = TREE_FOOT + [(0, -2), (1, -2), (-1, 0), (-1, -1), (2, -1)]
ROCKS = [{(0, 0): t, (1, 0): t + 1, (0, 1): t + 16, (1, 1): t + 17} for t in (0x1d8,)]
STONES = (0x1f8, 0x1f9, 0x78)
BUSH = {(x, y): 5 + 16 * y + x for y in range(2) for x in range(3)}
EXIT = dict(L=(0, 7), U=(16, 0), R=(31, 7), D=(16, 15))     # 흙길이 변과 만나는 칸
SIGN = {(8, 13): (20, 9)}      # 표지판이 선 칸(방 → 화면 안 칸): 둘레에 물건을 겹쳐 놓지 않는다


def high_ground(no, least):
    """road_scenes.high_ground 와 같되 두 칸 너비까지 둔다."""
    t = no & shift(no, 0, 1) & shift(no, 0, 2) & shift(no, 0, 3)
    for _ in range(4):
        t = R.opened(t, 2, 2)
        for x in range(t.shape[1]):
            ys = np.nonzero(t[:, x])[0]
            for y0, y1 in zip(ys, ys[1:]):
                if 1 < y1 - y0 <= 5 and no[y0:y1, x].all():
                    t[y0:y1, x] = True
    return R.drop_small(t, least)


def bites(no, rng):
    """화면 가장자리와 이어진 막힌 땅의 곧은 변에서 절벽을 안으로 물릴 칸. 그 칸은 막힌 채라 바위·나무로 채운다."""
    h, w = no.shape
    lab, _ = nd.label(no)
    edge = set(lab[8:h - 8, [8, w - 9]].ravel()) | set(lab[[8, h - 9], 8:w - 8].ravel())
    big = no & np.isin(lab, list(edge - {0}))
    out = np.zeros((h, w), bool)
    for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):      # 열린 쪽
        side = big & ~shift(no, dx, dy)
        lines = range(8, h - 8) if dy else range(8, w - 8)
        for n in lines:
            row = side[n, 8:w - 8] if dy else side[8:h - 8, n]
            runs, k = nd.label(row)
            for i in range(1, k + 1):
                at = np.nonzero(runs == i)[0]
                p, end = at[0] + int(rng.integers(0, 2)), at[-1]
                while p + 2 <= end:
                    size = min(int(rng.integers(2, 6)), end - p + 1)
                    for q in range(p, p + size):
                        for deep in range(1 if q in (p, p + size - 1) else 2):
                            x, y = (8 + q, n - dy * deep) if dy else (n - dx * deep, 8 + q)
                            if big[y, x]:
                                out[y, x] = True
                    p += size + int(rng.integers(2, 5))
    # 화면 끝에 닿은 자리는 바깥으로도 물린다
    return pad(out[8:-8, 8:-8]) & no


def faces(t):
    f = R.faces(t)
    return np.where(f == 0x66, 0x60, f)


def trail(ok, sides, rng):
    """드나드는 변끼리 잇는 흙길의 가운데 줄(16×32). ok = 길이 지날 수 있는 칸."""
    h, w = ok.shape
    # 화면 끝을 따라가면 길이 잘려 보이므로 끝 두 줄은 드나드는 자리에서만 지난다
    inside = np.zeros((h, w), bool)
    inside[3:h - 2, 3:w - 3] = True
    for s in sides:
        x, y = EXIT[s]
        inside[(slice(max(0, y - 3), y + 4), x) if s in 'UD' else (y, slice(max(0, x - 3), x + 4))] = True
    ok = ok & inside
    room = nd.distance_transform_cdt(np.pad(ok, 1, mode='edge'), 'chessboard')[1:-1, 1:-1]
    cost = np.exp(R.noise(rng, h, w, 1.6) * 0.9) + np.select([room <= 1, room == 2], [12, 3], 0)
    line = np.zeros((h, w), bool)
    todo = [EXIT[s] for s in sides]
    line[todo[0][1], todo[0][0]] = True
    for x1, y1 in todo[1:]:
        best, come, heap = {}, {}, []
        for y, x in zip(*np.nonzero(line)):
            best[x, y] = 0
            heapq.heappush(heap, (0, int(x), int(y)))
        while heap:
            d, x, y = heapq.heappop(heap)
            if (x, y) == (x1, y1):
                break
            if d > best[x, y]:
                continue
            for dx, dy in R.DIRS:
                i, j = x + dx, y + dy
                if 0 <= i < w and 0 <= j < h and ok[j, i]:
                    e = d + cost[j, i] * (1.4 if dx and dy else 1)
                    if e < best.get((i, j), 1e9):
                        best[i, j], come[i, j] = e, (x, y)
                        heapq.heappush(heap, (e, i, j))
        assert (x1, y1) in come, sides
        p = (x1, y1)
        while p in come:
            line[p[1], p[0]] = True
            p = come[p]
    return line


def paint(go, body, ground, sides, rng, sign=None):
    """한 화면의 (바닥, 칸, 위, 위 깊이)."""
    screen = np.pad(np.ones(go.shape, bool), 8)
    path = trail(go, sides, rng)
    go, body, path = pad(go), pad(body), pad(path)
    h, w = go.shape
    yy, xx = np.mgrid[:h, :w]
    phase = xx % 4 + yy % 4 * 16
    no = ~go
    t = high_ground(no & ~bites(no, rng), 4)
    rim, face = R.rims(t), faces(t)
    wall = t | (face > 0)
    rest = no & ~wall & screen
    # 바닥: 절벽 밑은 밝은 풀, 나머지는 풀, 가운데로 흙길
    far = nd.distance_transform_cdt(~wall, 'chessboard')
    keep = nd.binary_dilation(path, np.ones((3, 3), bool)) & ~wall
    dirt = nd.binary_dilation(path, np.ones((2, 2), bool)) | (nd.binary_dilation(path, np.ones((3, 3), bool)) & (R.noise(rng, h, w, 1.2) > -0.3))
    dirt = R.opened(dirt & go, 2, 2)
    dirt = same_outside(R.drop_small(dirt, 6))
    grass = same_outside(R.opened(~wall & (keep | dirt | (far + R.noise(rng, h, w, 1.0) * 0.9 >= 1.9)), 2, 2)) & ~wall | dirt
    dirt &= ~wall
    floor = np.where(dirt, DIRT, np.where(grass, GRASS, LIGHT)) + phase
    main = np.where(dirt, ring(dirt, DIRT_RING, 1), np.where(grass, ring(grass | wall, LIGHT_RING, 1), 1))
    top, depth = np.full((h, w), NONE), np.full((h, w), FLAT)

    def shade(shadow, where):
        """절벽 왼쪽 옆의 그늘: 칸이 비었으면 칸에, 아니면 위에."""
        on = (shadow > 0) & where
        main[on & (main == 1)] = shadow[on & (main == 1)]
        over = on & (main != shadow) & (top == NONE)
        top[over] = shadow[over]
    shade(R.shadows(t)[0], ~wall)
    main = np.where(rim > 0, 0x8000 | (rim - 0x0c), main)
    main = np.where(face > 0, 0x8000 | (face - 0x0c), main)
    inner = rim == 0x21
    floor = np.where((rim >= 0x13) & ~np.isin(rim, (0x10, 0x11, 0x12)), SAND + phase, floor)
    # 높은 땅 위: 같은 절벽 한 층 더, 그 밑에 밝은 풀
    deep = np.logical_and.reduce([shift(t, dx, dy) for dx in range(-2, 3) for dy in range(-2, 2)])
    t2 = high_ground(deep & same_outside(R.noise(rng, h, w, 2.0) > -0.9), 6)
    # 화면 밖에만 있는 위층은 그늘과 풀만 화면 끝에 비치므로 뺀다
    lab, _ = nd.label(t2 | (faces(t2) > 0))
    t2 &= np.isin(lab, np.unique(lab[screen & (lab > 0)]))
    r2, f2 = R.rims(t2), faces(t2)
    second = np.where(r2 > 0, r2, f2)
    flat = inner & (second == 0)
    near = nd.binary_dilation(f2 > 0, np.ones((3, 3), bool)) | shift(f2, 0, -2) > 0
    turf = flat & near & (R.noise(rng, h, w, 1.2) > -0.5)
    under = (f2 >= 0x60) | np.isin(r2, (0x10, 0x11, 0x12))
    floor = np.where(turf | under & (f2 >= 0x60), LIGHT + phase, floor)
    main = np.where(flat & ~turf, ring(~turf, LIGHT_RING, 0x8015), main)
    has2 = (second > 0) & (second != 0x21)
    shade(R.shadows(t2)[0], flat)
    top = np.where(has2, second, top)
    free = ~has2 & ((top == NONE) | ~wall)
    clear = np.zeros((h, w), bool)
    if sign:
        clear[8 + sign[1] - 2:8 + sign[1] + 2, 8 + sign[0] - 1:8 + sign[0] + 3] = True

    def put(cells, x, y, foot=None):
        """foot = 땅에 닿는 줄(그 위는 인물이 뒤로 지나감), None = 깔린 것."""
        for (dx, dy), k in cells.items():
            i, j = x + dx, y + dy
            if 0 <= i < w and 0 <= j < h:
                top[j, i] = k
                depth[j, i] = FLAT
                if foot is not None and not main[j, i] & 0x8000:
                    depth[j, i] = ground + min(1 + foot - dy, 5)
                free[j, i] = False
    trees = []

    def tree(x, y):
        """밑동 왼쪽 칸이 (x, y) 인 나무를 둘 수 있으면 둔다."""
        if any(abs(x - a) < 4 and abs(y - b) < 4 for a, b in trees):
            return False
        on = [(x + dx, y + dy) for dx, dy in TREE]
        if not all(8 <= i < w - 8 and 8 <= j < h - 8 and free[j, i] and not clear[j, i] and not (body[j, i] and wall[j, i]) for i, j in on):
            return False
        # 가지 사이로 비치는 막힌 칸에는 돌을 깐다
        for i, j in on:
            if rest[j, i] and (i - x, j - y) not in TRUNK:
                main[j, i] = STONES[(i + j) % 3]
        put(TREE, x, y, 0)
        trees.append((x, y))
        return True
    spots = [(x, y) for y in range(8, h - 8) for x in range(8, w - 8)]
    rng.shuffle(spots)
    for x, y in spots:
        if len(trees) < 6 and all(rest[y + dy, x + dx] for dx, dy in TREE_FOOT):
            tree(x, y)
    up = 0
    for x, y in spots:
        if up < 1 and all((flat & ~turf)[y + dy, x + dx] for dx, dy in TREE_FOOT):
            up += tree(x, y)
    for need in (4, 3, 2):
        for y in range(8, h - 8):
            for x in range(8, w - 9):
                rock = ROCKS[0]
                on = [(x + dx, y + dy) for dx, dy in rock]
                if (all(free[j, i] and not wall[j, i] and not clear[j, i] for i, j in on) and rest[y + 1, x] and rest[y + 1, x + 1]
                        and sum(rest[j, i] for i, j in on) >= need):
                    put(rock, x, y, 1)
    for y, x in zip(*np.nonzero(rest & free)):
        put({(0, 0): STONES[rng.integers(3)]}, x, y)
    # 지나다니는 칸의 덤불과 잔돌
    bushes = []
    for x, y in spots:
        on = [(x + dx, y + dy) for dx, dy in BUSH]
        if len(bushes) < 3 and all(8 <= i < w - 8 and 8 <= j < h - 8 and go[j, i] and free[j, i] and not clear[j, i] and grass[j, i] and not dirt[j, i] and not wall[j, i]
                                   and top[j, i] == NONE for i, j in on) and all(abs(x - a) + abs(y - b) > 7 for a, b in bushes):
            put(BUSH, x, y)
            depth[y, x:x + 3], depth[y + 1, x:x + 3] = ground + 2, ground + 1      # 두 줄 모두 선 풀: 안에 선 인물은 허리까지 묻힌다
            bushes.append((x, y))
    for x, y in spots:
        if free[y, x] and go[y, x] and main[y, x] == 1 and rng.random() < 0.02:
            main[y, x] = PEBBLES[rng.integers(3)]
    return [a[8:-8, 8:-8] for a in (floor, main, top, depth)]


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    rec, cp = O.rec(wd[0]), O.rec(wd[3])
    table = O.rec(wd[1])
    walk = R.Walk(rec, cp)
    reach = R.room_reach(walk, rec, table)
    users = defaultdict(list)
    for i in range(256):
        if not table[i * 10] & 0x80:
            users[table[i * 10] & 31].append((i % 16, i // 16))
    layers = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)

    def blank():
        return [walk.v.copy(), np.full((H, W), NONE), np.full((H, W), KEEP_OLD), np.full((H, W), NONE), np.full((H, W), NONE)]
    deco = 'road_' + SCENE.replace('#', '_')
    base, extra, uncover = blank(), [], []
    for q, places in sorted(reach.items()):
        x0, y0 = (q & 3) * 32, (q >> 2) * 16
        go, body = np.zeros((16, 32), bool), np.zeros((16, 32), bool)
        for x, y, z in places:
            for c in (0, 1):
                if x + c - x0 < 32:
                    go[y - y0, x + c - x0] = True
                    body[max(0, y - y0 - 3):y - y0 + 1, x + c - x0] = True
        ground = int(np.bincount([p[2] for p in places]).argmax()) - 1
        for n, (rx, ry) in enumerate(users[q]):
            cells = blank() if n else base
            rng = np.random.default_rng([168, rx, ry])
            for a, b in zip(cells[1:], paint(go, body, ground, R.SIDES[q], rng, SIGN.get((rx, ry)))):
                a[y0:y0 + 16, x0:x0 + 32] = b
            if n:
                extra.append((rx, ry, cells))
        for y, x in zip(*np.nonzero(body)):
            v = int(walk.v[y0 + y, x0 + x])
            if v >= 0x8000:
                uncover += ['uncover\t%s\t%d\t%d\t%d' % (SCENE, x0 + x, y0 + y, k)
                            for k in np.nonzero(layers[(v >> 6) & 511][:14])[0]]

    def save(name, cells):
        np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', name + '.bin'))
    save(deco, base)
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (SCENE, TILES, COMP, deco)]
    for rx, ry, cells in extra:
        name = '%s_%d_%d' % (deco, rx, ry)
        save(name, cells)
        lines.append('room\t%s\t%d\t%d\t%s' % (SCENE, rx, ry, name))
    lines += ['made\t' + SCENE] + uncover
    ship_scenes.write_new4_set(M, N, out, TILES, COMP)
    return lines, [(SCENE, M.tag(wd[0]), '310·416', '-', '-', '-', '발크드 서쪽 길(baldk_west.py): t%d c%d %s' % (TILES, COMP, deco))]
