"""봉인의 땅의 돌문 동굴(G#0~G#5)과 유적 안(G#19~G#24)을 신4 타일로 그린다. make_map_pack.py 가 부른다.

구4 배치를 그대로 두고 칸마다 같은 번호의 신4 타일을 구4 레이어 차례로 겹친다.
  - 유적 안: 신4 봉인의 땅 유적(CV14005, 배치 356)의 타일셋 34. 바닥(18·19·28·29)은 신4 가 비워 두고 4×4 칸 무늬(100~)를 깐다.
    기둥 밑의 구덩이(1e)는 반투명이고 엔진이 물 효과로 흐르는 안개를 비춘다
  - 돌문 동굴: 대계곡 사당(TN19005, 배치 248)과 같은 맵이라 타일셋 12 의 번호가 맞다. 바닥은 4×4 칸 무늬(160~).
    벽·테두리·돌의 색은 신4 봉인의 땅 상층(CV13000, 타일셋 66)에서 밝기 차례가 같은 색으로 바꾸고, 바닥은 그 타일셋의 무늬를 깐다
칸 그림은 한 장으로 합치고 깊이를 칸 높이에 두어, 인물 가림은 구4 합성 레이어의 모양만 따른다.
"""
import os

import numpy as np

from PIL import Image
from scipy import ndimage as nd

import ship_scenes

W, H = 128, 80
NONE, AT_CELL = 0xffff, 0xfffe
CAVE = tuple('G#%d' % i for i in range(6))
RUINS = tuple('G#%d' % i for i in range(19, 25))
SCENES = CAVE + RUINS
CAVE_SHEET, RUIN_SHEET = 922, 923
MIST_LAYOUT = 356
DUSK, DARK = 0x01, 0x33                    # 구4 의 문 안쪽 그늘(점무늬)과 어둠
LAVA, BRINK = 0x1e, (0x34, 0xa8, 0xcd, 0xdc)
SHADE = (0x12f, 0x11f, 0x10f)              # 신4 의 문 안쪽 그늘, 문턱부터 한 줄씩 짙어진다

# ---- 돌문 동굴의 색 ----
COLOURS = 66
LID = {r << 4 | c for r in range(6) for c in range(0xc, 0x10)}      # 움직이는 돌
EDGE = {0xa3, 0xa5, 0xb3, 0xb5, 0xc4}          # 구멍 앞쪽의 테두리
ROCK_FROM = (0x10, 0x11, 0x12, 0x20, 0x22, 0x13, 0x14, 0x23, 0x24) + tuple(r << 4 | c for r in (3, 4, 5, 6) for c in (0, 1, 2, 4))     # 테두리와 벽
STONE_FROM = (0x3c, 0x3d, 0x4c, 0x4d, 0x4e, 0x5e, 0x5f, 0x6d, 0x6e, 0x6f, 0x7d, 0x7e, 0x7f)      # 고원의 큰 바위
FLOOR, FLOOR_FROM = 0x160, 0xc4            # 4×4 칸 바닥 무늬


def light(p):
    return p[..., :3].astype(float) @ (.3, .59, .11)


def ramp(tiles, first):
    """타일들의 불투명한 픽셀을 밝기 차례로."""
    p = tiles[list(first)].reshape(-1, 4)
    p = p[p[:, 3] == 255][:, :3].astype(float)
    return p[np.argsort(light(p), kind='stable')]


def recolour(tiles, sample):
    """타일셋 12 의 256 장과 바닥 무늬를 sample 의 색으로. 갈래마다 밝기 순위가 같은 색을 준다."""
    out = tiles.copy()
    for j in range(4):
        out[FLOOR + 16 * j:FLOOR + 16 * j + 4] = sample[FLOOR_FROM + 16 * j:FLOOR_FROM + 16 * j + 4]
    # 벽과 테두리는 타일 안에서 이어지므로 한 색표로 바꿔야 타일 경계가 드러나지 않는다
    groups = [(sorted(LID), STONE_FROM), ([t for t in range(1, 256) if t not in LID], ROCK_FROM)]
    for of, source in groups:
        p = tiles[of]
        on = (p[..., 3] > 0) & (light(p) > 6)
        v = light(p)[on]
        r = ramp(sample, source)
        r = r[light(r) > 6]
        grey = np.sort(v)
        rank = (np.searchsorted(grey, v, 'left') + np.searchsorted(grey, v, 'right')) / 2 / len(grey)
        c = r[(rank * (len(r) - 1)).astype(int)]
        n = max(1, len(r) // 48)                # 가까운 순위의 색을 고르게 섞어 점무늬를 줄인다
        k = np.cumsum(np.vstack([np.zeros(3), r]), 0)
        at = (rank * (len(r) - 1)).astype(int)
        a, b = np.clip(at - n, 0, len(r)), np.clip(at + n + 1, 0, len(r))
        c = (k[b] - k[a]) / (b - a)[:, None]
        q = p.copy()
        q[on, :3] = c
        out[of] = q
    y, x = np.mgrid[:16, :16]                   # 구멍 테두리의 위 모서리에 함께 그려진 대계곡 바닥은 비운다
    out[0x47][x + y < 6, 3] = 0
    out[0x49][15 - x + y < 6, 3] = 0
    return out


class Painter:
    def __init__(self, old, new, flags, comp, ground, floor, lid):
        """lid = 돌 타일이 있는 맵인가, ground = 비워 두고 무늬를 까는 구4 타일들, floor = 4×4 무늬의 첫 타일."""
        self.new, self.comp, self.ground, self.floor = new.astype(float), comp, ground, floor
        self.lid = lid
        self.wet = {t for t in range(256) if flags[t] & 6}
        for t in self.wet:                      # 물 칸의 옅은 무늬는 불투명하게, 바탕의 불투명도(물 번호)는 그대로
            a = self.new[t][..., 3]
            a[a > 140] = 255
        self.over = old[..., 3] > 0
        full = self.over.all((1, 2))
        self.cover = {t for t in range(256) if full[t]}

    def layers(self, v):
        if v >= 0x8000:
            row = [int(t) for t in self.comp[(v >> 6) & 0x1ff][:14] if t]
            return row[max((l for l, t in enumerate(row) if t in self.cover), default=0):]
        return [] if v >= 0x4000 else [(v >> 6) & 0xff]

    def paint(self, row, x, y):
        out = np.zeros((16, 16, 4))
        if not row:
            return out
        if row[0] not in self.wet or not self.lid and row[0] in BRINK:
            out[:] = self.new[self.floor + x % 4 + 16 * (y % 4)]
        for k, t in enumerate(row):
            if t not in self.ground:
                p = self.new[t]
                if self.lid:                    # 구4 에서 위 타일이 덮는 돌과 구멍은 신4 타일이 비어 있어도 안 보인다
                    p = p.copy()
                    for u in row[k + 1:]:
                        if t in LID or u in EDGE:
                            p[self.over[u], 3] = 0
                a, b = p[..., 3:] / 255., out[..., 3:] / 255.
                o = a + b * (1 - a)
                out[..., :3] = np.where(o > 0, (p[..., :3] * a + out[..., :3] * b * (1 - a)) / np.maximum(o, 1e-6), 0)
                out[..., 3:] = o * 255
                if not self.lid and t in BRINK:
                    lava = (p[..., 3] > 0) & (p[..., 3] < 255)
                    out[lava] = p[lava]
        return out.clip(0, 255)


def brink(tiles):
    """끊어진 다리 끝(BRINK)은 신4 타일셋에도 구4 바닥이 그대로 남아 있다. 깨진 돌만 남기고 바닥은 비우고, 용암은 LAVA 와 같게 한다."""
    out = tiles.copy()
    for t in BRINK:
        p = tiles[t]
        lava = p[..., 3] < 255
        lab, _ = nd.label((p[..., 0] >= 160) & ~lava, np.ones((3, 3)))
        near = np.unique(lab[nd.binary_dilation(lava, np.ones((3, 3)))])
        out[t][~np.isin(lab, near[near > 0]), 3] = 0
        out[t][lava] = tiles[LAVA][0, 0]
    return out


def doorways(rows, ground):
    """문 안쪽의 점무늬 그늘(DUSK)을 신4 배치처럼 바닥에 겹치는 그늘 세 줄(SHADE)로 바꾼다. rows[y][x] = 레이어 타일들."""
    for x in range(W):
        for y in range(H):
            row = rows[y][x]
            if DUSK not in row or row[0] == DARK:
                continue
            i = row.index(DUSK)
            rows[y][x] = row[:i] + [SHADE[0]] + row[i + 1:]
            if row[0] not in ground:            # 벽 위의 그늘
                continue
            for k, shade in enumerate(SHADE[1:], 1):
                up = rows[y - k][x]
                if up[:1] != [DARK]:
                    break
                rows[y - k][x] = [row[0], shade] + [t for t in up if t not in (DARK, DUSK)]
    for line in rows:
        for x, row in enumerate(line):
            line[x] = [t for t in row if t != DUSK] or [DARK]


def draw(M, O, out, w, sheet_no, prefix, names, new, flags, ground, floor, blank):
    comp = np.frombuffer(O.rec(w[3])[:8192], np.uint8).reshape(512, 16)
    paint = Painter(M.old_tiles_rgba(O.rec(w[2])), new, flags, comp, ground, floor, prefix == 'sealcave')
    sheet = ship_scenes.Sheet([np.zeros((16, 16, 4), np.uint8)] * 768, [0] * 768)
    sheet.comp = [(256 + k,) + (0,) * 13 for k in range(512)]
    tile = lambda p: np.rint(p).astype(np.uint8)
    flag = lambda t: 0 if (t[..., 3] == 255).all() else 2
    o = np.frombuffer(O.rec(w[0])[:W * H * 2], '<u2').reshape(H, W).astype(int)
    rec = np.stack([o] + [np.full((H, W), NONE)] * 3 + [np.full((H, W), AT_CELL)], -1)
    rows = [[paint.layers(int(v)) for v in line] for line in o]
    for line in rows:                           # 빈칸무늬
        line[:] = [[blank] if r in ([], [0]) else r for r in line]
    if prefix == 'sealruin':
        doorways(rows, ground)
    for y in range(H):
        for x in range(W):
            t = tile(paint.paint(rows[y][x], x, y))
            rec[y, x, 2] = sheet.same(t, flag(t))
    # 스크립트가 맵에 없던 칸 값을 놓으면 그 번호의 타일이나 합성으로 그린다
    for k in range(1, 768):
        row = paint.layers(k << 6 if k < 256 else 0x8000 | (k - 256) << 6)
        if prefix == 'sealruin':
            row = [SHADE[0] if t == DUSK else t for t in row]
        sheet.tiles[k] = tile(paint.paint(row, 0, 0))
        sheet.flags[k] = flag(sheet.tiles[k])
    deco = '%s_%s' % (prefix, M.tag(w[0]).replace('#', '_'))
    rec.astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    return sheet, deco, ['scene\t%s\t%d\t%d\t%s\t-' % (n, sheet_no, sheet_no, deco) for n in names]


def build(M, O, N, out, scene_recs):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)]."""
    lines, report, maps = [], [], {}
    for name, w in scene_recs:
        maps.setdefault(tuple(w), []).append(name)
    for w, names in maps.items():
        if names[0] in CAVE:
            base, no, prefix = 12, CAVE_SHEET, 'sealcave'
            new, args = recolour(N.tiles(base), N.tiles(COLOURS)), ({0x01}, FLOOR, 0x31)
        else:
            base, no, prefix = 34, RUIN_SHEET + (names[0] != 'G#19'), 'sealruin'
            new, args = brink(N.tiles(base)), ({0x18, 0x19, 0x28, 0x29}, 0x100, 0x33)
        sheet, deco, rows = draw(M, O, out, w, no, prefix, names, new, M.tile_flags(N, base), *args)
        sheet.write(out, no)
        lines += rows
        if base == 34:
            os.makedirs(os.path.join(out, 'water'), exist_ok=True)
            for k, e in M.water_effects(N, MIST_LAYOUT):
                pic = '%d_%d' % (MIST_LAYOUT, k)
                Image.fromarray(M.water_source(N, MIST_LAYOUT, N.tiles(34), N.comp(126), e[9]), 'RGB').save(os.path.join(out, 'water', pic + '.png'))
                lines += ['water\t%s\t%s\t%s' % (n, '\t'.join(str(v) for v in e[:9]), pic) for n in names]
        report += [(n, M.tag(w[0]), '-', '-', '-', '-', '봉인의 땅(seal_ruins.py): t%d(%d) %s' % (no, base, deco)) for n in names]
    return lines, report
