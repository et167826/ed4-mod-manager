"""새로 짠 길과 동굴에서 앞의 높은 땅이 뒤의 낮은 땅에 선 인물을 가리게 한다.

칸 층에만 그린 땅은 인물 밑에 깔린다. 구4 가 걷는 높은 땅으로 뒤의 인물을 가리는 칸은 땅 그림을 그 땅의 높이로 위 층에 한 번 더 얹는다.
테두리가 있는 칸은 테두리 바깥의 낮은 땅을 비운다. 보이는 그림은 그대로다.
구4 에서 딛고 서는 바위를 평지의 바위로 그린 자리는 턱이 아니므로 두고, 물은 엔진이 움직이므로 굽지 않는다.
"""
import os
import struct
from collections import defaultdict

import numpy as np
import scipy.ndimage as nd
from PIL import Image

import aiton_road
import kite_road
import silver_mine
import silver_road
import aiton_scenes
import cave_scenes
import golda_road
import golda_scenes
import great_valley
import jijiki_road
import pregon_scenes
import road_scenes as R
import tolkas_scenes

C = 0x8000
# 방 표가 없이 한 구역으로 이어진 장면 → (구역, 나드는 곳)
AREAS = {'J#58': ((0, 0, 32, 32), jijiki_road.SLOPE_DOORS), 'J#93': (great_valley.AREA, great_valley.DOORS),
         'J#94': (golda_road.AREA, golda_road.DOORS), 'J#121': (golda_road.AREA, golda_road.DOORS),
         'J#184': (golda_road.AREA, golda_road.DOORS), 'J#186': (aiton_road.AREA, aiton_road.DOORS),
         'J#187': (kite_road.AREA, kite_road.DOORS), 'J#123': (silver_road.AREA, silver_road.DOORS),
         'J#124': (silver_mine.AREA, silver_mine.DOORS)}
AREAS.update((s, e[1]) for m in (cave_scenes, tolkas_scenes, pregon_scenes, golda_scenes, aiton_scenes) for s, e in m.SCENES.items() if e[1])
FLAT, NONE = R.FLAT, R.NONE
PATH, CAVE = 'path', 'cave'
KIND = {154: PATH, 156: PATH, 158: CAVE, 165: CAVE}         # 합성표 → 턱 테두리의 번호 체계(숲길 157 은 제 파일이 물건으로 세운다)
NORTH = {PATH: {0x381, 0x382, 0x383, 0x1b3, 0x1b4, 0x1c4}, CAVE: {0x45, 0x47, 0x69}}       # 줄마다 돌 위쪽이 낮은 땅
LEFT = {PATH: {0x398}, CAVE: {0x57}}                        # 돌 왼쪽이 낮은 땅
RIGHT = {PATH: {0x3a0}, CAVE: {0x55}}
SOAKED = {C | 0x48: 0x69, C | 0x17: 0x47, C | 0x18: 0x45}   # 진흙에 잠긴 테두리(합성) → 그 테두리


def over(pics):
    """그림(RGBA)을 차례로 겹친 것."""
    c, a = np.zeros((16, 16, 3)), np.zeros((16, 16, 1))
    for t in pics:
        b = t[..., 3:] / 255
        out = b + a * (1 - b)
        c = (t[..., :3] * b + c * a * (1 - b)) / np.maximum(out, 1e-6)
        a = out
    return np.dstack([c, a * 255])


def picture(S, floor, mid, top):
    """바닥, 칸, 위 층을 겹친 그림. 칸의 합성에서는 지우는 픽셀이 있는 타일이 밑의 층을 비운다."""
    c = np.zeros((16, 16, 4))
    for i in mid:
        c = over([c, S.tiles[i]])
        c[S.clear[i], 3] = 0
    return np.round(over([*S.tiles[floor], c, *S.tiles[top]])).astype(np.uint8)


def outline(solid):
    """세로줄마다 테두리가 시작하는 높이. 돌과 돌 사이라 빈 줄은 옆 줄에 맞춘다."""
    has = np.flatnonzero(solid.any(0))
    return np.ceil(np.interp(np.arange(16), has, solid.argmax(0)[has]))


def low_side(t, i, kind):
    """테두리 타일 i 에서 낮은 땅인 픽셀. 테두리가 아니면 None."""
    stone = (t[..., 3] > 0) & (t[..., :3].sum(-1) > 0)
    if i in NORTH[kind]:
        if t[..., 3].all() or not stone.any():
            return None
        solid = t[..., 3] > 0 if kind == CAVE else stone
        line, has = outline(solid), np.flatnonzero(solid.any(0))
        if line[0] > 7:                             # 모서리에서 테두리가 밑변으로 빠져나간 뒤의 줄은 모두 바깥이다
            line[:has[0]] = 16
        if line[-1] > 7:
            line[has[-1] + 1:] = 16
        return np.arange(16)[:, None] < line
    if i in LEFT[kind] or i in RIGHT[kind]:
        a = t[..., 3] > 0
        a = a if i in LEFT[kind] else a[:, ::-1]
        if not a.any():
            return np.zeros((16, 16), bool)
        out = np.arange(16) < outline(a.T)[:, None]
        return out if i in LEFT[kind] else out[:, ::-1]
    return None


class Set:
    """타일셋 하나: 빈 번호에 앞 땅의 그림을 넣는다."""
    def __init__(self, M, out, ts, used):
        self.M = M
        self.path = os.path.join(out, 'tiles', 't%03d.png' % ts)
        sheet = np.asarray(Image.open(self.path).convert('RGBA'))
        self.tiles = sheet.reshape(-1, 16, 16, 16, 4).swapaxes(1, 2).reshape(-1, 16, 16, 4).copy()
        self.flags, self.clear = np.zeros(1024, int), np.zeros((1024, 16, 16), bool)
        with open(os.path.join(out, 'tiles', 't%03d.flags' % ts), encoding='ascii') as f:
            for l in f:
                i, v = l.split()
                self.flags[int(i, 16)] = int(v, 16)
        with open(os.path.join(out, 'tiles', 't%03d.mask' % ts), encoding='ascii') as f:
            for l in f:
                i, bits = l.split()
                self.clear[int(i, 16)] = np.unpackbits(np.frombuffer(bytes.fromhex(bits), np.uint8)).reshape(16, 16)
        self.waters = None
        for ext in ('flags', 'mask', 'cover'):
            p = os.path.join(out, 'tiles', 't%03d.%s' % (ts, ext))
            if os.path.exists(p):
                with open(p, encoding='ascii') as f:
                    for l in f:
                        w = l.split()
                        used = used | ({int(i, 16) for i in w[1:]} if w and w[0] == 'outline' else {int(w[0], 16)} if w else set())
        self.free = sorted((i for i in range(0x200, 1024) if i not in used), key=lambda i: bool(self.tiles[i, ..., 3].any()))     # 빈 번호부터, 구4 칸이 쓸 수 있는 번호는 뺀다
        self.made = {}

    def water(self, comp):
        if self.waters is None:
            self.waters = self.M.EngineWater(self.tiles, self.flags, comp, self.clear)
        return self.waters

    def add(self, pic):
        key = pic.tobytes()
        if key not in self.made:
            k = self.made[key] = self.free.pop(0)
            self.tiles[k] = pic
        return self.made[key]

    def write(self):
        sheet = self.tiles.reshape(-1, 16, 16, 16, 4).swapaxes(1, 2).reshape(-1, 256, 4)
        Image.fromarray(sheet).save(self.path)


def layers(cell, comp):
    """칸의 (바닥, 칸 층들, 위) 타일 번호."""
    _, floor, main, top, _ = cell
    if main == NONE:
        mid = []
    else:
        mid = [i for i in comp[main & 0x7fff][:14] if i] if main & C else [main]
    return ([floor] if floor not in (0, NONE) else []), mid, ([top] if top != NONE else [])


def front(cell, comp, S, kind):
    """칸의 땅 그림에서 높은 땅 쪽만 남긴 것. 위 층에 따로 얹힌 물건은 뺀다."""
    tiles = S.tiles
    floor, mid, top = layers(cell, comp)
    ids = floor + mid + (top if cell[4] == FLAT else [])
    pic = picture(S, floor, mid, top if cell[4] == FLAT else [])
    out = np.zeros((16, 16), bool)
    if cell[2] in SOAKED and kind == CAVE:
        out |= low_side(tiles[SOAKED[cell[2]]], SOAKED[cell[2]], kind)
    for i in ids:
        o = low_side(tiles[i], i, kind)
        if o is not None:
            out |= o
    water = S.water(comp).kind(cell[2]) if cell[2] < 0xfffd else None
    if water is not None:                           # 물이 비치는 픽셀
        over_floor, q = water
        out |= (q < 32) & ((q > 0) | (not over_floor))
    pic[out | (pic[..., 3] < 255)] = 0             # 반투명한 그늘은 두 번 그리면 짙어진다
    return pic


def hides(cell, comp, tiles, ground, z):
    """높이 z 의 조각을 가리는 픽셀."""
    _, _, main, top, deep = cell
    on = np.zeros((16, 16), bool)
    if deep == FLAT:
        return on
    if top != NONE and deep >= z:
        on |= tiles[top][..., 3] == 255
    if main & C and main < 0xfffd:
        for j, i in enumerate(comp[main & 0x7fff][:14]):
            if i and ground + j >= z:
                on |= tiles[i][..., 3] == 255
    return on


def wanted(view, old_top, ground, comp, cells, S, kind):
    """{(y, x): (높은 땅의 높이, 땅 그림)}: 구4 는 인물을 가리는데 새 그림은 못 가리는 칸."""
    x0, y0, w, h, places = view
    stand = defaultdict(int)
    for x, y, z in places:
        for u in (x, x + 1):
            stand[u, y] = max(stand[u, y], z - 1)
    # 턱의 테두리가 있는 덩어리만 높은 땅이다
    level = np.zeros((R.H, R.W), int)
    for (x, y), z in stand.items():
        if x < R.W and z > ground[y, x]:
            level[y, x] = min(z, old_top[y, x])
    rim = np.zeros((R.H, R.W), bool)
    for y, x in zip(*np.nonzero(level)):
        ids = [i for part in layers(cells[y, x].tolist(), comp) for i in part] + [SOAKED.get(int(cells[y, x, 2]), 0)]
        rim[y, x] = any(low_side(S.tiles[i], i, kind) is not None for i in ids)
    lab, _ = nd.label(level > 0, np.ones((3, 3)))
    ledge = np.isin(lab, np.unique(lab[rim]))
    # 뒤의 낮은 땅과 맞닿았는데 테두리가 없는 칸은 낮은 땅으로 보인다: 테두리가 나올 때까지 아래로 뺀다
    for y, x in zip(*np.nonzero(ledge)):
        if y == y0 or rim[y, x]:
            continue
        if level[y - 1, x]:
            low = not ledge[y - 1, x] or level[y - 1, x] < level[y, x]
        else:
            low = (x, y - 1) in stand
        ledge[y, x] = not low
    out, seen = {}, set()
    for x, y, z in places:
        for k in range(4):                          # 인물은 두 칸 너비, 네 줄 높이
            for u in (x, x + 1):
                v = y - k
                at = u, v, z + k
                if at in seen or not (x0 <= u < x0 + w and y0 <= v < y0 + h):
                    continue
                seen.add(at)
                high = int(level[v, u])
                if not (ledge[v, u] and ground[v, u] < z + k <= high):
                    continue
                cell = cells[v, u].tolist()
                pic = front(cell, comp, S, kind)
                if ((pic[..., 3] == 255) & ~hides(cell, comp, S.tiles, int(ground[v, u]), z + k)).any():
                    out[v, u] = high, pic
    return out


def highest(rec, cp):
    """구4 의 칸마다 그림이 올라오는 가장 높은 층의 높이."""
    walk = R.Walk(rec, cp)
    v = walk.v.astype(int)
    rows = np.frombuffer(cp[:8192], np.uint8).reshape(512, 16)[:, :14]
    top = np.where(rows.any(1), 13 - (rows[:, ::-1] > 0).argmax(1), 0)
    ground = v & 63
    return ground, np.where(v & C, ground + top[(v >> 6) & 511], ground)


def views(rec, table, cp, s, decos):
    """장면 s 의 화면마다 (장식 이름, x0, y0, 너비, 높이, 설 수 있는 자리)."""
    walk = R.Walk(rec, cp)
    if s in AREAS:
        return [(decos[None], *v) for v in cave_scenes.screens(AREAS[s], walk, rec, None)]
    reach, out = R.room_reach(walk, rec, table), {}
    for i in range(256):
        q = table[i * 10] & 31
        if not table[i * 10] & 0x80 and q in reach:
            out[decos.get((i % 16, i // 16), decos[None]), q] = reach[q]
    return [(name, q % 4 * 32, q // 4 * 16, 32, 16, places) for (name, q), places in out.items()]


def apply(M, O, out):
    """팩 out 의 새로 짠 장면을 고친다. 제 파일에서 이미 가리게 한 장면(stand_behind)은 뺀다. 돌려주는 것: {장면: 고친 칸 수}."""
    with open(os.path.join(out, 'maps.tsv'), encoding='utf-8') as f:
        lines = [l.rstrip('\n').split('\t') for l in f if not l.startswith('#')]
    own = {s for part in M.PARTS if hasattr(part, 'stand_behind') for s in M.part_scenes(part)}
    pair, decos = {}, defaultdict(dict)                # 장면 → {방(None = 나머지): 장식 이름}
    for l in lines:
        if l[0] == 'scene':
            pair[l[1]] = int(l[2]), int(l[3])
            decos[l[1]][None] = l[4]
        elif l[0] == 'room':
            decos[l[1]][int(l[2]), int(l[3])] = l[4]
    comps, comp_rows = {}, defaultdict(set)         # 쓰는 합성 줄
    used = defaultdict(set)                         # 타일셋 → 쓰는 번호
    for s, (ts, cp) in pair.items():
        if cp not in comps:
            with open(os.path.join(out, 'comp', 'c%03d.txt' % cp), encoding='ascii') as f:
                comps[cp] = [[int(i, 16) for i in l.split()] for l in f if l.strip()]
        for name in set(decos[s].values()) - {'-'}:
            p = os.path.join(out, 'deco', name + '.bin')
            d = np.fromfile(p, '<u2').reshape(-1, 5)
            mains = set(np.unique(d[:, 2]).tolist())
            comp_rows[cp] |= {i & 0x7fff for i in mains if C <= i < 0xfffd}
            used[ts] |= set(np.unique(d[:, [1, 3]]).tolist()) | mains
    for l in lines:                                 # 움직이는 칸이 돌려쓰는 줄
        if l[0] == 'anim':
            a = int(l[2])
            comp_rows[pair[l[1]][1]] |= set(range(a & 0x7fff, (a & 0x7fff) + int(l[3]) * int(l[4]) + 1))
    for s, (ts, cp) in pair.items():
        used[ts] |= {i for r in comps[cp] for i in r}
        p = os.path.join(out, 'floor', 't%03d_c%03d.txt' % (ts, cp))
        if os.path.exists(p):
            with open(p, encoding='ascii') as f:
                used[ts] |= {int(l.split()[1], 16) for l in f if l.strip()}
    sets, rows, report = {}, {}, {}
    for s in [l[1] for l in lines if l[0] == 'made' and l[1] not in own]:
        ts, cp = pair[s]
        if cp not in KIND:
            continue
        area, i = s.split('#')
        wd = struct.unpack_from('<4H', O.rec('ABCDEFGHIJ'.index(area) << 12 | int(i)), 0)
        if not wd[1] and s not in AREAS:        # 방 표가 없는 장면(마차 장면)은 한 높이의 길뿐이다
            continue
        rec, old_cp = O.rec(wd[0]), O.rec(wd[3])
        T = sets.get(ts)
        if T is None:
            T = sets[ts] = Set(M, out, ts, used[ts])
        comp, kind = comps[cp], KIND[cp]
        if cp not in rows:
            rows[cp] = {}, [i for i in range(len(comp) - 1, 511, -1) if i not in comp_rows[cp] and not any(comp[i])]
        ground, old_top = highest(rec, old_cp)
        books, n = {}, 0
        for name, *view in views(rec, O.rec(wd[1]), old_cp, s, decos[s]):
            if name not in books:
                p = os.path.join(out, 'deco', name + '.bin')
                d = np.fromfile(p, '<u2').reshape(R.H, R.W, 5)
                books[name] = p, d, d.copy()
            _, cells, plain = books[name]
            for (y, x), (high, pic) in wanted(view, old_top, ground, comp, plain, T, kind).items():
                cell = cells[y, x]
                _, floor, main, top, deep = cell.tolist()
                _, mid, tops = layers(cell.tolist(), comp)
                bare = tops and deep == FLAT and (T.tiles[top][..., 3] > pic[..., 3]).any()
                if bare and (T.flags[mid] & 0x06).any():
                    continue
                k = T.add(pic)
                n += 1
                if deep == FLAT:
                    if bare:                        # 위 층을 비우려고 있던 그림은 칸 층으로 내린다
                        mid = [i for i in mid if i != 1]
                        cell[2] = top if not mid else T.add(picture(T, [], mid, tops))
                    cell[3], cell[4] = k, high
                    continue
                made, spare = rows[cp]
                key = main, k, high - int(ground[y, x])
                if key not in made:
                    i = made[key] = spare.pop(0)
                    r = list(comp[main & 0x7fff]) if main & C and main < 0xfffd else [0 if main in (1, NONE) else main] + [0] * (len(comp[0]) - 1)
                    r[key[2]] = k
                    comp[i] = r
                cell[2] = C | made[key]
        for p, cells, _ in books.values():
            cells.tofile(p)
        report[s] = n
    for T in sets.values():
        T.write()
    for cp, (made, _) in rows.items():
        if made:
            with open(os.path.join(out, 'comp', 'c%03d.txt' % cp), 'w', encoding='ascii', newline='\n') as f:
                f.write(''.join(' '.join('%x' % i for i in r) + '\n' for r in comps[cp]))
    return report
