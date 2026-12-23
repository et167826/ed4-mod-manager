"""노토스 미궁 입구(A#43)와 성스러운 미궁 입구(E#39)를 신4 숲 속 폐허 타일로 그린다. make_map_pack.py 가 부른다.

신4 의 미궁 입구(배치 174·226, 타일셋 57)는 구4 와 같은 물건을 쓰지만 배치가 다르다. 그래서 구4 맵·합성표를 그대로 두고
같은 자리에 신4 타일을 놓는다. 길·벽·물건의 자리와 인물 가림은 구4 그대로다.
  - 흙·이끼·석판 바닥: 구4 타일의 픽셀이 차지한 넓이를 맵 전체에서 부드럽게 만들어 신4 바닥 무늬를 나눠 깐다. 그늘도 구4 의
    밝기를 부드럽게 만들어 곱한다. 칸 단위로 바꾸지 않으므로 네모난 경계가 없다
  - 벽·바위·기둥·무너진 천장·잎·고목: 타일셋 57 의 같은 조각(TABLE)
  - 57 에 없는 벽 끝과 지하 방의 벽돌: 같은 번호의 조각이 있는 신4 타일셋 11 을 57 의 색으로
  - 잔가지·뿌리·풀 끝: 구4 의 모양에 57 의 나무색·풀 무늬
  - 바닥이 열리는 그림 일곱 단계: 신4 배치 226 의 같은 칸 짜임을 그대로. 스크립트가 이 칸들을 바깥 바닥에 복사한다
칸 그림은 한 장(바닥 레이어)으로 합치고 깊이를 칸 높이에 두어, 인물 가림은 구4 합성 레이어의 모양만 따른다.
"""
import os

import numpy as np
from scipy.ndimage import gaussian_filter

import ship_scenes

W, H = 128, 80
TILES, WALLS, SHEET = 57, 11, 906
STAGE_LAYOUT, STAGE_COMP = 226, 153
SCENES = ('A#43', 'E#39')
NONE, AT_CELL = 0xffff, 0xfffe

# 구4 타일 → 신4 타일(57), 16진. m = 좌우를 뒤집음
TABLE = """
01:108 10:140 11:141 20:150 21:151 60:190 61:191 70:1a0 71:1a1 80:1b0 81:1b1 90:1c0 91:1c1 f2:127 69:150 6a:151 6e:191
22:160 23:117 30:160 31:161 40:170 41:171 50:180 51:181 65:193 28:170 29:160 2a:193 6c:160 6d:180 6f:161 79:160
72:180 73:1fe 74:180 75:1fe a7:1b2 a8:1b3 b7:1c2 b8:1c3 b6:131
64:192 63:m192 35:163 45:173 55:183 32:m163 42:m173 52:m183 09:192 19:m192 1a:183 18:m183 08:m173
66:1d2 67:1d3 76:1e2 77:1e3 a5:1f0 a6:1f1
82:100 83:101 84:102 92:110 93:133 94:112 a2:120 a3:121 a4:122 b2:130 b3:131 b4:132
c3:103 c4:104 d3:113 d4:114 e3:123 e4:124 f3:11b f4:11c 2b:12b 2c:12c
a0:105 a1:106 b0:115 b1:116 f0:125 f1:126
3d:1c7 3e:1c8 3f:1c9 4d:1d7 4e:1d8 4f:1d9 5d:1e7 5e:1e8 5f:1e9
0d:197 0e:198 0f:199 1d:1a7 1e:1a8 1f:1a9 2d:1b7 2e:1b8 2f:1b9
43:1d 44:1e 34:1f 53:2d 54:2e 33:2f b9:3d ba:3e bb:3f c9:4d ca:4e cb:4f d9:4d da:4e db:4f e9:5d ea:5e eb:5f f9:6d fa:6e fb:6f
"""
P = {int(a, 16): (int(b.lstrip('m'), 16), b[0] == 'm') for a, b in (s.split(':') for s in TABLE.split())}
DEEP = {0x1e, 0x89, 0x8a, 0x99, 0x9a, 0xa9, 0xaa, 0xab, 0xc8, 0xd8, 0xe8}      # 숲 안쪽의 어두운 잎
TWIG = DEEP - {0x1e}                                        # 어두운 잎 위의 잔가지
SOIL = ({r | c for r in (0xc0, 0xd0, 0xe0) for c in (0, 1, 2, 0xd, 0xe, 0xf)} | {0xfc, 0xfd, 0xfe, 0xff}
        | {0xbc, 0xbd, 0xbe, 0xbf, 0xcc, 0xdc, 0xec, 0xaf, 0x1b, 0x1c, 0x87, 0x88, 0x47, 0x36, 0x37, 0x38, 0x46, 0x48,
           0x56, 0x57, 0x58})
GRASS = {0x4a, 0x39, 0x3a, 0x3b, 0x49, 0x4b, 0x59, 0x5a, 0x5b, 0x5c}
PAVE = {0x02, 0x03, 0x04, 0x05, 0x06, 0x0b, 0x0c, 0x14, 0x15, 0x24, 0x25, 0x68, 0x78, 0xc7, 0xd7, 0xd5, 0x98, 0x6b, 0x7b}
GROUND = [(SOIL, 0x47), (GRASS, 0x4a), (PAVE, 0x02)]        # 바닥 갈래와 밝기의 기준 타일
ROOTS = {0x87, 0x88, 0xcf, 0xdf, 0xed, 0xee, 0xef, 0xfc, 0xfd, 0xfe, 0xff}
STONES = {0x1b: (0x125, False), 0x1c: (0x126, False), 0xaf: (0x126, False), 0xec: (0x126, True)}   # 흙에 묻힌 돌
TREE_TOP = {0x43: 0x0d, 0x44: 0x0e, 0x34: 0x0f}             # 고목의 맨 위 줄은 바로 위 칸에 그린다
TUFT = {0x7c, 0x7d, 0xe7, 0xf7, 0xf8}
BLACK, SHADOW = 0x17, 0x62
BRICK = {0x3c, 0xb5, 0xc5, 0xc6, 0xd6, 0xe5, 0xe6, 0xf5, 0xf6}
STRIP = [(64 + 8 * i, 0) for i in range(4)] + [(64 + 8 * i, 7) for i in range(3)]   # 바닥이 열리는 일곱 단계(8×7 칸)
# 바깥의 돌판 테: (안쪽 칸 x, y, 너비, 높이)를 큰 바닥 문 자리에서 잰 것
PLATES = [(0, 8, 2, 2), (5, 8, 4, 3)]
DOOR = {'A#43': (39, 18), 'E#39': (18, 18)}                 # 스크립트가 열린 바닥을 복사하는 자리


def noise(h, w, seed=5):
    n = gaussian_filter(np.random.RandomState(seed).rand(h, w), .55)
    return (n - n.mean()) / n.std()


class Painter:
    def __init__(self, M, N, old, comp, stage):
        self.old, self.new, self.wall, self.comp = old, N.tiles(TILES).astype(float), N.tiles(WALLS).astype(float), comp
        self.stage = stage
        self.full = (old[..., 3] > 0).all((1, 2))
        self.soil, self.grass = self.tiled(0xcc), self.tiled(0xc4)
        wood = self.new[[0x2e, 0x3e, 0x4e, 0x5e]].reshape(-1, 4)
        wood = wood[wood[:, 3] > 250][:, :3]
        self.wood = wood[np.argsort(wood.mean(1))]
        rock = self.new[[0x160, 0x161, 0x170, 0x171, 0x140, 0x141, 0x150, 0x151]][..., :3].reshape(-1, 3)
        self.rock = rock[np.argsort(rock.mean(1))]

    def tiled(self, first):
        rows = [np.concatenate([self.new[first + 16 * j + i][..., :3] for i in range(4)], 1) for j in range(4)]
        return np.concatenate(rows, 0)

    def layers(self, v):
        """구4 칸 값의 타일들(아래부터). None = 빈 칸."""
        if v >= 0x8000:
            k = (v >> 6) & 0x1ff
            row = [int(t) for t in self.comp[k][:14]]
            if not row[0] and k < 256:
                row[0] = k
            at = max((l for l, t in enumerate(row) if t and self.full[t]), default=0)   # 그 밑은 구4 에서 가려진다
            return [t for t in row[at:] if t]
        return None if v >= 0x4000 else [(v >> 6) & 0xff]

    @staticmethod
    def shaded(palette, light):
        """밝기 순으로 늘어놓은 색에서 light(0~1) 자리의 색."""
        n = len(palette)
        k = (light.clip(0, 1) * (n - 1)).astype(int)
        return np.stack([palette[np.clip(k + d, 0, n - 1)] for d in (-n // 60, 0, n // 60)]).mean(0)

    def stamp(self, t):
        """바닥이 아닌 구4 타일의 신4 그림(RGBA)."""
        o = self.old[t].astype(float)
        light = o[..., :3].mean(-1)
        if t in P:
            n, flip = P[t]
            p = self.new[n]
            return p[:, ::-1] if flip else p
        if t in TWIG:
            p = self.new[0x1a8].copy()
            on = (o[..., 3] > 0) & (o[..., 0] > o[..., 2] + 40)
            p[on, :3] = self.shaded(self.wood, light / 190)[on]
            return p
        p = self.wall[t].copy()
        if t in BRICK:                                      # 갈색 벽돌은 붉은 기를 덜어 석판과 어울리게
            grey = p[..., :3].mean(-1, keepdims=True) * np.array([1.02, 1, .86])
            p[..., :3] = (p[..., :3] * .3 + grey * .7) * .85
            return p
        if p[..., 3].max() == 0:
            return o
        p[..., :3] = self.shaded(self.rock, p[..., :3].mean(-1) / 185)
        return p

    def pave(self, h, w, phase):
        """신4 석판 바닥: 2×2 칸 무늬 몇 가지를 섞는다."""
        kinds = [(0x0b, 0x0c, 0x1b, 0x1c)] * 5 + [(0x2b, 0x2c, 0x3b, 0x3c)] * 2 + [(0x18a, 0x18b, 0x19a, 0x19b)] * 2 + [
            (0x18c, 0x18d, 0x19c, 0x19d)]
        pick = np.random.RandomState(11).randint(0, len(kinds), (h // 2 + 2, w // 2 + 2))
        out = np.zeros((h * 16, w * 16, 3))
        for y in range(h):
            for x in range(w):
                i, j = x + phase, y
                t = kinds[pick[j // 2, i // 2]][i % 2 + 2 * (j % 2)]
                out[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = self.new[t][..., :3]
        return out

    def paint(self, grid, phase=0, laid=()):
        """칸마다의 구4 타일들 → 그림(높이, 너비, 3). laid = 바닥 그림을 정해 둔 칸들 (x, y, 그림)."""
        h, w = len(grid), len(grid[0])
        cls = np.zeros((3, h * 16, w * 16))
        lum = np.zeros((h * 16, w * 16))
        dark = np.zeros((h * 16, w * 16))
        deep = np.zeros((h * 16, w * 16))
        split = {}
        for y in range(h):
            for x in range(w):
                s = np.s_[y * 16:y * 16 + 16, x * 16:x * 16 + 16]
                rest = []
                for t in grid[y][x] or []:
                    c = next((k for k, g in enumerate(GROUND) if t in g[0]), None)
                    if c is None or rest and c != 1:
                        rest.append(t)
                        deep[s] = np.maximum(deep[s], t in DEEP)
                        if t == SHADOW:
                            dark[s] = self.old[t][..., 3] > 0
                        continue
                    if rest:                                # 물건 위에 난 풀
                        rest.append(t)
                        continue
                    on = self.old[t][..., 3] > 0
                    cls[(slice(None),) + s] *= ~on
                    cls[(c,) + s] += on
                    lum[s] = np.where(on, self.old[t][..., :3].astype(float).mean(-1), lum[s])
                split[y, x] = rest
        out = np.zeros((h * 16, w * 16, 3))
        yy, xx = np.mgrid[:h * 16, :w * 16]
        looks = [self.soil[yy % 64, xx % 64], self.grass[yy % 64, xx % 64], self.pave(h, w, phase)]
        # 구4 바닥 타일에 드문드문 난 투명 픽셀은 빈 곳으로 보지 않는다
        some = cls.max(0).reshape(h, 16, w, 16).mean((1, 3)) > .5
        any_ground = np.maximum(cls.max(0), some.repeat(16, 0).repeat(16, 1)) > 0
        rough = noise(h * 16, w * 16)
        cover = np.stack([gaussian_filter(c, 2.6) for c in cls])
        cover /= np.maximum(cover.sum(0), 1e-6)
        # 풀은 흙·석판 위로 낱낱이 흩어지고, 흙과 석판 사이는 덜 흩어진다
        cover[1] += rough * .2 * (cover[1] > .06)
        cover[0] += noise(h * 16, w * 16, 9) * .12 * (cover[0] > .04)
        best = cover.argmax(0)
        light = np.ones((h * 16, w * 16))
        for k, (_, ref) in enumerate(GROUND):
            on = cls[k]
            base = self.old[ref][..., :3].astype(float).mean()
            near = gaussian_filter(on, 5)
            f = gaussian_filter(lum * on, 5) / np.maximum(near, 1e-4) / base
            f = np.where(near > 1e-3, f, 1)
            light = np.where(best == k, f.clip(.3, 1.12), light)
            out = np.where((best == k)[..., None], looks[k], out)
        out *= light[..., None]
        out[~any_ground] = 0
        for x, y, p in laid:
            out[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = p
        soft = gaussian_filter(dark, 3)[..., None] * .8
        deep = gaussian_filter(deep, 9)[..., None]
        for (y, x), rest in split.items():
            s = np.s_[y * 16:y * 16 + 16, x * 16:x * 16 + 16]
            if any(t in ROOTS for t in grid[y][x] or []):
                t = [t for t in grid[y][x] if t in ROOTS][0]
                o = self.old[t].astype(float)
                on = o[..., 0] > 150
                out[s][on] = self.shaded(self.wood, o[..., :3].mean(-1) / 210)[on]
            for t in (t for t in grid[y][x] or [] if t in STONES):
                n, flip = STONES[t]
                self.over(out[s], self.new[n][:, ::-1] if flip else self.new[n])
            for t in rest:
                if t in (0xe7, 0xf7) and grid[y][x][0] in GRASS:    # 풀밭 위의 풀 끝은 티가 나지 않아야 한다
                    continue
                if t == BLACK:
                    out[s] = 0
                elif t == SHADOW:
                    out[s] *= 1 - soft[s]
                elif t in GRASS or t in TUFT:
                    o = self.old[t].astype(float)
                    k = (o[..., :3].mean(-1) / 75).clip(.3, 1.25)[..., None]
                    self.over(out[s], np.dstack([self.grass[yy[s] % 64, xx[s] % 64] * k, o[..., 3]]))
                else:
                    p = self.stamp(t).copy()
                    if 0x197 <= P.get(t, (0,))[0] <= 0x1e9 and P[t][0] & 15 in (7, 8, 9) or t in TWIG:
                        p[..., :3] *= 1 - .38 * deep[s]
                    self.over(out[s], p)
        for (y, x), rest in split.items():
            for t in rest:
                if t in TREE_TOP and y:
                    self.over(out[y * 16 - 16:y * 16, x * 16:x * 16 + 16], self.new[TREE_TOP[t]])
        return out.clip(0, 255)

    @staticmethod
    def over(d, p):
        a = p[..., 3:] / 255.
        d[:] = d * (1 - a) + p[..., :3] * a

    def laid(self, door):
        """바닥 문과 작은 돌판 자리의 바닥 그림 [(x, y, 그림)]. 신4 의 닫힌 바닥 문에서 테를 가져온다."""
        cell = lambda x, y: self.stage[y * 16:y * 16 + 16, x * 16:x * 16 + 16]
        x0, y0 = door
        out = [(x0 + i, y0 + j, cell(i, j)) for j in range(7) for i in range(8)]
        for px, py, w, h in PLATES:
            for j in range(-1, h + 1):
                for i in range(-1, w + 1):
                    if not (0 <= i < w and 0 <= j < h):
                        sx = 0 if i < 0 else 7 if i == w else 2 + i % 4
                        out.append((x0 + px + i, y0 + py + j, cell(sx, 0 if j < 0 else 6 if j == h else 2 + j % 2)))
        return out


def build(M, O, N, out, scene_recs):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)]."""
    import road_list
    lines, report = [], []
    if not scene_recs:
        return lines, report
    stage = road_list.new_layout(N, STAGE_LAYOUT, TILES, STAGE_COMP)[:14 * 16, 64 * 16:96 * 16]
    for n, (name, w) in enumerate(scene_recs):
        comp = np.frombuffer(O.rec(w[3])[:8192], np.uint8).reshape(512, 16)
        paint = Painter(M, N, M.old_tiles_rgba(O.rec(w[2])), comp, stage)
        o = np.frombuffer(O.rec(w[0])[:W * H * 2], '<u2').reshape(H, W).astype(int)
        grid = [[paint.layers(int(v)) for v in row] for row in o]
        # 바깥 기둥 왼쪽의 그늘은 구4 가 계단 옆면 타일로 그렸다. 석판의 그늘로 바꾼다
        out_side = [[c and x < 64 and [0x25 if t == 0xc5 else t for t in c] or c for x, c in enumerate(row)] for row in grid]
        im = paint.paint(out_side, (DOOR[name][0] + 1) % 2, paint.laid(DOOR[name]))
        for x, y in STRIP:
            im[y * 16:y * 16 + 112, x * 16:x * 16 + 128] = stage[y * 16:y * 16 + 112, (x - 64) * 16:(x - 64) * 16 + 128]
        clear = np.zeros((16, 16, 4), np.uint8)
        sheet = ship_scenes.Sheet([clear] * 768, [0] * 768)
        sheet.comp = [(256 + k,) + (0,) * 13 for k in range(512)]
        tile = lambda p: np.dstack([np.rint(p).astype(np.uint8), np.full((16, 16), 255, np.uint8)])
        rec = np.stack([o] + [np.full((H, W), NONE)] * 3 + [np.full((H, W), AT_CELL)], -1)
        for y in range(H):
            for x in range(W):
                if grid[y][x] is not None:
                    rec[y, x, 1] = sheet.same(tile(im[y * 16:y * 16 + 16, x * 16:x * 16 + 16]), 0)
        # 스크립트가 맵에 없던 칸 값을 놓으면 그 번호의 타일(앞 256 장)이나 합성(다음 512 장)으로 그린다
        alone = [[None] * 64 for _ in range(48)]
        for k in range(1, 768):
            alone[k // 32 * 2][k % 32 * 2] = paint.layers(k << 6 if k < 256 else 0x8000 | (k - 256) << 6)
        one = paint.paint(alone)
        for k in range(1, 768):
            y, x = k // 32 * 32, k % 32 * 32
            sheet.tiles[k] = tile(one[y:y + 16, x:x + 16])
        number, deco = SHEET + n, 'labyrinth_' + M.tag(w[0]).replace('#', '_')
        rec.astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
        sheet.write(out, number)
        lines.append('scene\t%s\t%d\t%d\t%s\t-' % (name, number, number, deco))
        report.append((name, M.tag(w[0]), STAGE_LAYOUT, '-', '-', '-',
                       '미궁 입구(labyrinth_scenes.py): t%d c%d %s' % (number, number, deco)))
    return lines, report
