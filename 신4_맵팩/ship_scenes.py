"""배 장면(프라네토스호·정기선·라다의 배)의 신4 그림. make_map_pack.py 가 부른다.

신4 는 이 장면들을 다시 만들어 배치로는 짝이 맞지 않지만, 배 타일셋은 구4 와 같은 번호에 같은 조각을 다시 그려 두었다
(구4 D#57 ↔ 신4 36, 구4 D#46·F#57 ↔ 신4 389·390). 그래서 구4 맵과 구4 합성표를 그대로 두고 타일만 신4 것으로 그린다.
합성 레이어 깊이가 구4 그대로라 인물 가림도 구4 와 같다.

- 뱃머리가 위인 프라네토스호(F#55·G#100)는 신4 배치 384 가 같은 자리의 같은 배라 그 배치 그림을 쓴다.
  앞 돛대만은 뺀다: 구4 처럼 스프라이트(신4_스프라이트팩/bowsprit_model.py)가 그린다.
- 뱃머리가 아래인 프라네토스호(D#75·F#50·F#51·G#87)는 신4 정기선 타일셋 36 을 신4 프라네토스호(389)의 색으로 바꾼다.
  두 타일셋에 같은 조각이 있으면 389 의 타일을 그대로 쓴다.
- 정기선과 라다의 배(D#38~42·D#55)는 신4 정기선 타일셋 390·36.
- 해적선은 신4 에 없다. D#41 왼쪽의 해적선 뱃머리는 구4 타일로 그리고, 해적선 갑판 D#50 은 바다 칸만 신4 물로 바꾼다.

구4 는 바다와 갑판 널을 합성의 바탕(레이어 0 이나 번호와 같은 원본 타일)에 그렸고, 신4 는 바다를 물 타일(엔진이 물 텍스처를
비춤)로, 갑판 널을 바닥 레이어(3×3 칸 무늬)로 옮겼다. 바탕이 바다면 레이어 0 을 물 타일로, 아니면 갑판 널 바닥을 깐다.
"""
import os
from collections import Counter

import numpy as np
from PIL import Image

W, H = 128, 80
SEA_D, SEA_F = {0x40, 0x41, 0x42}, {0x47, 0x57, 0x67, 0x60, 0x72}
SEA_PIRATE = {2, 3}       # 구4 D#53(해적선 갑판)의 바다 타일
# 가라앉는 배 둘레의 물거품 타일(구4 D#46 번호). 신4 타일셋에는 구4 의 바둑판 무늬가 그대로 남아 있어 흰 거품으로 바꾼다.
FOAM = ({r | c for r in (0x40, 0x50, 0x60) for c in range(8, 14)}
        | {0x89, 0x9c, 0xbe, 0xbf, 0xc6, 0xd4, 0xd5, 0xef, 0xff})
# 해적선 뱃머리 타일(구4 D#46 번호)
PIRATE = ({0xa8, 0xa9, 0xaa, 0xab, 0xac, 0xad, 0xae, 0xaf, 0xb8, 0xb9, 0xba, 0xbb, 0xbc, 0xbd, 0xc0}
          | set(range(0xc1, 0xd0)) | set(range(0xd0, 0xe0)) | set(range(0xe0, 0xe7)) | set(range(0xf0, 0xf7))
          | {0xed, 0xee, 0xfd, 0xfe}) - FOAM

# 장면 → 방법
SCENES = {
    'F#55': 'layout', 'G#100': 'layout',
    'D#75': 'planetos', 'F#50': 'planetos', 'F#51': 'planetos', 'G#87': 'planetos',
    'D#38': 'liner', 'D#39': 'liner', 'D#40': 'liner', 'D#41': 'liner', 'D#42': 'liner',
    'D#55': 'liner_down',
    'D#50': 'pirate',
}
# 방법 → 구4 격자 안쪽 타일, 신4 물을 가져올 배치, 신4 타일셋의 물 타일
GRATE_OLD = {'planetos': 0x21, 'liner_down': 0x21, 'liner': 0x30}
WATER_OF = {'layout': 384, 'planetos': 384, 'liner': 385, 'liner_down': 391, 'pirate': 385}
BOWSPRIT = (slice(2, 16), slice(47, 49))   # 배치 384 위 레이어의 앞 돛대 칸
# 신4 36 의 격자 바닥(뱃머리 갑판, 승강구). 구4 는 격자 안쪽을 타일 21 하나로 그렸고 신4 는 비우고 바닥에 깐다.
GRATE_BOW, GRATE_HATCH = 272, 273
# 신4 389·390 의 뱃머리 격자 바닥(구4 D#46 타일 30)
GRATE_F = 275
SEA_TILE = {'planetos': 0x47, 'liner': 0x47, 'liner_down': 0x40}


def same_tiles(old_a, old_b):
    """구4 타일셋 a 의 타일 → 똑같은 그림의 타일셋 b 번호."""
    where = {}
    for i in range(256):
        where.setdefault(old_b[i].tobytes(), i)
    return {i: where[old_a[i].tobytes()] for i in range(256) if old_a[i].tobytes() in where}


def planetos_tiles(M, N, old_d, old_f):
    """신4 36(뱃머리가 아래인 정기선)을 신4 389(프라네토스호) 색으로. 390 과 389 는 같은 배를 색만 달리 그린 짝이라
    같은 자리 픽셀에서 색 대응을 얻는다."""
    down, liner, white = N.tiles(36), N.tiles(390), N.tiles(389)
    a, b = liner[:256], white[:256]
    skip = np.zeros(256, bool)
    for t in SEA_F | FOAM | PIRATE:
        skip[t] = True
    use = (a[..., 3] == 255) & (b[..., 3] == 255) & ~skip[:, None, None]
    src, dst = a[use][:, :3].astype(np.int32), b[use][:, :3].astype(np.float64)
    key = src[:, 0] << 16 | src[:, 1] << 8 | src[:, 2]
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    mean = np.stack([np.bincount(inv, dst[:, i]) / cnt for i in range(3)], -1)
    pts = np.stack([uniq >> 16, uniq >> 8 & 255, uniq & 255], -1).astype(np.float64)
    out = down.copy()
    cache = {}

    def swap(c):
        if c not in cache:
            d = ((pts - np.array(c)) ** 2).sum(1)
            near = np.argsort(d, kind='stable')[:12]
            w = cnt[near] / (d[near] + 16.0)
            cache[c] = tuple(int(round(v)) for v in (mean[near] * w[:, None]).sum(0) / w.sum())
        return cache[c]
    same = same_tiles(old_d, old_f)
    for t in list(range(256)) + [GRATE_BOW, GRATE_HATCH]:
        if t in same:
            out[t] = white[same[t]]
            continue
        for y, x in zip(*np.nonzero(down[t][..., 3])):
            out[t, y, x, :3] = swap(tuple(int(v) for v in down[t, y, x, :3]))
    return out


class Sheet:
    """장면 무리 하나가 쓰는 타일셋과 합성표."""

    def __init__(self, tiles, flags):
        self.tiles, self.flags = [t for t in tiles], [int(f) for f in flags]
        self.comp, self.index, self.made = [(0,) * 14], {}, {}

    def add(self, tile, flag=0):
        self.tiles.append(tile)
        self.flags.append(flag)
        return len(self.tiles) - 1

    def cell(self, layers):
        key = tuple(layers)
        if key not in self.index:
            self.index[key] = len(self.comp)
            self.comp.append(key)
            assert len(self.comp) <= 1024
        return 0x8000 | self.index[key]

    def on_water(self, layers, row, old, sea_base):
        """물 위 칸의 레이어. 엔진(신4 와 같음)은 합친 픽셀의 불투명도 q/32 와 같은 번호의 물 텍스처를 비추므로, 반투명
        픽셀은 신4 배 장면이 채우는 슬롯에 맞춰 물 타일에 합친다: 물 6, 거품 15. 나머지 레이어에는 불투명한 픽셀만
        남기고(고물 옆 칸의 옅은 그늘·물살 조각은 둘레와 이어지지 않아 뺀다), 그 위에 거품이 있으면 그 자리를 비운다. row = 구4 레이어(물거품이 있는 칸만)."""
        q = np.full((16, 16), 6)
        if row is not None and not sea_base:
            q[:] = 15                    # 구4 는 이 칸 바탕에 돛대 조각을 두고 둘레를 거품으로 덮었다
        out = [0] * 14
        for l in range(14):
            t = row[l] if row is not None else 0
            if t in FOAM:
                on = old[t][..., 3] > 0
                q[on] = 15
                for k in range(l):
                    if out[k]:
                        out[k] = self.part(out[k], ~on)
                continue
            if not layers[l]:
                continue
            c = self.tiles[layers[l]]
            out[l] = self.part(layers[l], c[..., 3] >= 128)
        tile = self.tiles[self.sea].copy()
        tile[q == 15] = (236, 246, 250, 120)
        if out[0]:                       # 레이어 0 의 물건은 물 타일 하나로 합친다
            c = self.tiles[out[0]]
            on = c[..., 3] > 0
            tile[on] = c[on]
        out[0] = self.same(tile, self.flags[self.sea])
        return out

    def part(self, t, keep):
        """타일 t 에서 keep 픽셀만 불투명하게 남긴 타일(0 = 남는 것 없음)."""
        c = self.tiles[t].copy()
        keep = keep & (c[..., 3] > 0)
        if keep.all() and (c[..., 3] == 255).all():
            return t
        if not keep.any():
            return 0
        c[keep, 3] = 255
        c[~keep] = 0
        return self.same(c, 0)

    def same(self, tile, flag):
        key = tile.tobytes(), flag
        if key not in self.made:
            self.made[key] = self.add(tile, flag)
        return self.made[key]

    def write(self, out, n):
        k = len(self.tiles)
        img = np.zeros(((k + 15) // 16 * 16, 256, 4), np.uint8)
        for i, t in enumerate(self.tiles):
            img[i // 16 * 16:i // 16 * 16 + 16, i % 16 * 16:i % 16 * 16 + 16] = t
        Image.fromarray(img, 'RGBA').save(os.path.join(out, 'tiles', 't%03d.png' % n))
        with open(os.path.join(out, 'tiles', 't%03d.flags' % n), 'w', encoding='ascii') as f:
            f.writelines('%x %x\n' % (i, v) for i, v in enumerate(self.flags) if v)
        open(os.path.join(out, 'tiles', 't%03d.mask' % n), 'w').close()
        with open(os.path.join(out, 'comp', 'c%03d.txt' % n), 'w', encoding='ascii') as f:
            for i in range(1024):
                f.write(' '.join('%x' % v for v in (self.comp[i] if i < len(self.comp) else (0,) * 14)) + '\n')
        open(os.path.join(out, 'floor', 't%03d_c%03d.txt' % (n, n)), 'w').close()


def deck_phase(o, sea, templates):
    """칸마다 갑판 널 무늬의 기준(배에 붙은 자리). 배(바다가 아닌 칸 덩어리)마다 템플릿 배와 같은 칸 값이 가장 많이 겹치는
    밀기를 찾는다: 조각마다 무늬가 배에 붙어 있어야 배가 움직일 때 널이 어긋나지 않는다."""
    px, py = np.meshgrid(np.arange(W), np.arange(H))
    seen = sea.copy()
    for sy, sx in zip(*np.nonzero(~sea)):
        if seen[sy, sx]:
            continue
        seen[sy, sx] = True
        todo, cells = [(sy, sx)], []
        while todo:
            y, x = todo.pop()
            cells.append((y, x))
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < H and 0 <= xx < W and not seen[yy, xx]:
                    seen[yy, xx] = True
                    todo.append((yy, xx))
        votes = Counter()
        for y, x in cells:
            for ty, tx in templates.get(int(o[y, x]), ()):
                votes[y - ty, x - tx] += 1
        if votes:
            dy, dx = votes.most_common(1)[0][0]
            for y, x in cells:
                px[y, x], py[y, x] = x - dx, y - dy
    return px, py


def build(M, O, N, out, scene_recs):
    """scene_recs: [(장면 이름, 장면 레코드 머리말의 u16 넷: 맵, -, 타일셋, 합성표)]. (maps.tsv 줄, 보고 줄)을 돌려준다."""
    R = lambda f, i: O.rec('ABCDEFGHIJ'.index(f) << 12 | i)
    ts_d, ts_f = R('D', 57), R('F', 57)
    old_d, old_f = M.old_tiles_rgba(ts_d), M.old_tiles_rgba(ts_f)
    old_of = {'liner': old_f, 'pirate': M.old_tiles_rgba(R('D', 53))}
    sheets, decos, lines, report = {}, {}, [], []

    def sheet(kind):
        if kind not in sheets:
            if kind == 'planetos':
                white = N.tiles(389)
                mine = planetos_tiles(M, N, old_d, old_f)
                s = Sheet(mine[:256], [0] * 256)
                s.grate = [s.add(mine[GRATE_BOW]), s.add(mine[GRATE_HATCH])]
                s.sea = s.add(white[0x47], int(M.tile_flags(N, 389)[0x47]))
                deck = [[white[288 + 16 * j + i] for i in range(3)] for j in range(3)]
                s.deck = [[s.add(t) for t in row] for row in deck]
            elif kind == 'pirate':
                s = Sheet(old_of[kind][:256], [0] * 256)
                s.sea = s.add(N.tiles(390)[0x47], int(M.tile_flags(N, 390)[0x47]))
            else:
                n = 36 if kind == 'liner_down' else 390
                tiles, flags = N.tiles(n), M.tile_flags(N, n)
                s = Sheet(tiles[:256], [0] * 256)
                s.sea = s.add(tiles[SEA_TILE[kind]], int(flags[SEA_TILE[kind]]))
                at = (lambda i, j: 258 + 16 * ((j + 1) % 3) + i) if n == 36 else (lambda i, j: 288 + 16 * j + i)
                s.deck = [[s.add(tiles[at(i, j)]) for i in range(3)] for j in range(3)]
                s.grate = [s.add(tiles[g]) for g in ((GRATE_BOW, GRATE_HATCH) if n == 36 else (GRATE_F, GRATE_F))]
            s.swap = {}
            if kind == 'liner':
                s.swap[0x70] = 0x12      # 구4 타일이 그대로 남은 갑판 그늘 → 신4 갑판 그늘
                for t in PIRATE:
                    s.swap[t] = s.add(old_f[t])
            sheets[kind] = s
        return sheets[kind]

    def picture(kind, o, cp_old):
        """구4 칸 값마다 (신4 합성 칸, 바탕이 바다인가)."""
        s = sheet(kind)
        seas = {'liner': SEA_F, 'pirate': SEA_PIRATE}.get(kind, SEA_D)
        old = old_of.get(kind, old_d)
        C = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16)
        full = (old[..., 3] > 0).all((1, 2))
        pics = {}
        for v in np.unique(o).tolist():
            if 0x4000 <= v < 0x8000:
                pics[v] = None
                continue
            if v >= 0x8000:
                k = (v >> 6) & 0x1ff
                row = [int(t) for t in C[k][:14]]
                if not row[0] and k < 256:
                    row[0] = k
            else:
                row = [(v >> 6) & 0xff] + [0] * 13
            # 바탕 = 구4 에서 칸을 다 덮는 가장 위 타일. 그 밑은 구4 에서 안 보이는데 신4 타일은 비어 있을 수 있어 뺀다
            at = max([l for l, t in enumerate(row) if t and full[t]], default=0)
            base = row[at]
            layers = [0] * at + [s.swap.get(t, t) if t else 0 for t in row[at:]]
            foam = [t for t in row[at:] if t in FOAM] if kind == 'liner' else []
            wet = base in seas or bool(foam)
            if wet:
                layers = s.on_water([t if t not in seas else 0 for t in layers], row if foam else None,
                                    old, base in seas or base in FOAM)
            elif kind == 'pirate':
                pics[v] = None          # 배는 구4 타일 그대로
                continue
            elif v < 0x4000 and base == 0:
                layers[0] = 1           # 구4 의 검은 칸
            pics[v] = (s.cell(layers), wet, row[at:])
        return pics

    def template(rec, x1):
        """맵 rec 의 x < x1 에 있는 배의 {칸 값: [(y, x)]}. 흔한 값(갑판)은 자리를 못 가려 뺀다."""
        o = np.frombuffer(rec[:W * H * 2], '<u2').reshape(H, W).astype(np.int32)
        v, c = np.unique(o, return_counts=True)
        few = set(v[c <= 24].tolist())
        t = {}
        for y in range(H):
            for x in range(x1):
                if int(o[y, x]) in few:
                    t.setdefault(int(o[y, x]), []).append((y, x))
        return t
    temps = {}

    sheet_no = {'planetos': 901, 'liner': 902, 'liner_down': 903, 'pirate': 904}
    for name, w in scene_recs:
        kind = SCENES[name]
        mrec, cp_old = O.rec(w[0]), O.rec(w[3])
        o = np.frombuffer(mrec[:W * H * 2], '<u2').reshape(H, W).astype(np.int32)
        lay = WATER_OF[kind]
        none = np.full((H, W), 0xffff)
        if kind == 'layout':
            ts, cp, deco = 389, 129, 'ship_%d' % lay
        else:
            ts = cp = sheet_no[kind]
            deco = 'ship_' + M.tag(w[0]).replace('#', '_') + '_' + kind
        if deco not in decos:
            decos[deco] = True
            if kind == 'layout':
                a = N.layout(lay)
                _, nv, nc = M.new_cells(a)
                top = a[..., 6] | a[..., 7] << 8
                top[BOWSPRIT] = 0xffff      # 앞 돛대는 스프라이트(BOWSPRIT_UP)가 그림: 그 앞에 선 인물을 덮지 않게
                fl = a[..., 8] | a[..., 9] << 8
                rec = [o, np.where(fl == 0, 0xffff, fl), np.where(nc, 0x8000 | nv, nv), top,
                       np.where(top == 0xffff, 0xffff, a[..., 1])]
            else:
                s = sheet(kind)
                pics = picture(kind, o, cp_old)
                vals, cnt = np.unique(o, return_counts=True)
                sea = o == vals[cnt.argmax()]
                if kind == 'liner':
                    if 'liner' not in temps:
                        temps['liner'] = template(R('D', 43), 64)
                elif 'down' not in temps:
                    temps['down'] = template(R('D', 76), W)
                px, py = deck_phase(o, sea, temps['liner' if kind == 'liner' else 'down'])
                main, floor = np.full((H, W), 0xfffd), none.copy()
                for y in range(H):
                    for x in range(W):
                        p = pics[int(o[y, x])]
                        if p is None:
                            continue
                        main[y, x] = p[0]
                        if not p[1]:
                            floor[y, x] = s.deck[py[y, x] % 3][px[y, x] % 3]
                            if GRATE_OLD[kind] in p[2]:
                                side = [pics[int(o[y, i])] for i in (x - 2, x - 1, x + 1, x + 2) if 0 <= i < W]
                                floor[y, x] = s.grate[any(q and {0x20, 0x22} & set(q[2]) for q in side)]
                rec = [o, floor, main, none, none]
            np.stack(rec, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
        lines.append('scene\t%s\t%d\t%d\t%s\t-' % (name, ts, cp, deco))
        if kind == 'layout':
            for c, f, st, per, pa in M.layout_anims(N, lay):
                lines.append('anim\t%s\t%d\t%d\t%d\t%d\t%d' % (name, c, f, st, per, pa))
            lines += M.shade_lines(N, name, lay)
        lts, lcp = {384: (389, 129), 385: (390, 130), 391: (36, 131)}[lay]
        os.makedirs(os.path.join(out, 'water'), exist_ok=True)
        for k, e in M.water_effects(N, lay):
            wname = '%d_%d' % (lay, k)
            pth = os.path.join(out, 'water', wname + '.png')
            Image.fromarray(M.water_source(N, lay, N.tiles(lts), N.comp(lcp), e[9]), 'RGB').save(pth)
            lines.append('water\t%s\t%s\t%s' % (name, '\t'.join(str(v) for v in e[:9]), wname))
        report.append((name, M.tag(w[0]), lay, '-', '-', '-', '배 장면(ship_scenes.py): t%d c%d %s' % (ts, cp, deco)))
    for kind, s in sheets.items():
        s.write(out, sheet_no[kind])
    if any(SCENES[n] == 'layout' for n, _ in scene_recs):
        write_new4_set(M, N, out, 389, 129)
    return lines, report


def write_new4_set(M, N, out, ts, cp):
    """신4 타일셋·합성표 하나를 그대로 팩에."""
    s = Sheet(N.tiles(ts), M.tile_flags(N, ts))
    s.comp = [tuple(int(v) for v in row[:14]) for row in N.comp(cp)]
    s.write(out, ts)
    os.replace(os.path.join(out, 'comp', 'c%03d.txt' % ts), os.path.join(out, 'comp', 'c%03d.txt' % cp))
    os.replace(os.path.join(out, 'floor', 't%03d_c%03d.txt' % (ts, ts)), os.path.join(out, 'floor', 't%03d_c%03d.txt' % (ts, cp)))
    cl = M.tile_clear(N, ts)
    with open(os.path.join(out, 'tiles', 't%03d.mask' % ts), 'w', encoding='ascii') as f:
        for k in np.nonzero(cl.any((1, 2)))[0].tolist():
            f.write('%x %s\n' % (k, np.packbits(cl[k].ravel()).tobytes().hex()))
