"""필딘 지하수로(J#61·J#55)와 발크드 지하수로(J#195·J#180)를 신4 하수도 타일로 그린다. make_map_pack.py 가 부른다.

신4 는 지하수로를 배치부터 새로 만들어(배치 319, 타일셋 63) 구4 맵과 짝이 맞지 않는다. 그래서 구4 맵·합성표를 그대로 두고
구4 타일마다 신4 하수도 타일을 대응시켜(P) 칸 그림을 만든다. 길·벽·물·물건의 자리와 인물 가림은 구4 그대로다.
  - 벽·바닥·잔해·널빤지·배수구: 신4 타일셋 63 의 같은 물건
  - 물: 신4 하수도의 물(배치 319 의 물 효과). 둑 밑의 그늘은 신4 처럼 물을 어둡게 한다
  - 끊어진 돌다리와 갈라진 돌판, 난간, 물줄기: 신4 하수도에 없어 구4 타일의 윤곽·금·명암에 신4 의 돌·물 무늬를 입힌다(reskin)
  - 계단: 신4 바닥 돌에 구4 계단의 단 자리를 밝은 단 끝과 어두운 단 면으로 낸다
칸 그림은 한 장(바닥 레이어)으로 합치고 깊이를 칸 높이에 두어, 인물 가림은 구4 합성 레이어의 모양만 따른다.
"""
import os

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

import ship_scenes

W, H = 128, 80
LAYOUT, TILES, SHEET = 319, 63, 905
SCENES = ('J#61', 'J#55', 'J#195', 'J#180')
NONE, AT_CELL = 0xffff, 0xfffe
OPAQUE = 32
OPEN, SHADE = 20, 28            # 물 칸의 어둡기(신4 물 타일 111 과 둑 밑 151 의 불투명도, 32 단계)
STONE = 22                      # 돌판 무늬를 가져오는 타일셋(금 간 돌보, 타일 a5·a6)

# 구4 타일 → 신4 타일(63), 16진. 왼쪽:오른쪽, + 는 겹쳐 그림, - 는 그리지 않음
TABLE = """
04:78 05:7b 24:79 25:7a 26:7a 27:79 34:89 35:8a 44:a6 45:a7 54:b6 55:b7 64:96 65:97 36:88 37:8b 46:98 47:9b 14:ab 15:a8
56:a9 57:aa 66:b9 67:ba 10:a9 72:aa 71:ab 78:a8 79:a9 11:aa 82:88 83:88 89:88 75:8b 80:8b 87:8b 88:8b 70:98 3a:5a 4a:5b
58:5b 59:5b 68:6b 69:6a 77:8b 01:126
a0:1d6 a1:1d7 a2:1d8 a3:1d9 a4:1da a5:1db a6:1dc a7:1dd a8:1de a9:1df b0:1e6 b1:1e7 b2:1e8 b3:1e9 b4:1ea b5:1eb b6:1ec
b7:1ed b8:1ee b9:1ef c0:1f6 c1:1f7 c2:1f8 c7:1fd c8:1fe c9:1ff c3:1e0 c4:1e1 c5:1e2 c6:1e3 d3:1f0 d4:1f1 d5:1f2 d6:1f3
30:105 31:106 32:107 33:108 40:115 41:116 42:117 43:118 50:125 51:126 52:127 53:128 60:135 61:136 62:137 63:138
5a:10a 5b:10b 5c:10c 5d:10d 5e:10e 6a:119 6b:11a 6c:11b d7:1a3 e7:1b3 e8:1b4 f7:1c3 f8:1c4 d0:86 d1:87
06:145 07:146 16:165 17:166 12:178 13:178 22:178 23:178 bb:11f cb:12f ba:11e ca:12e ab:10f aa:10e 7a:129 7b:12a 7c:12b
8a:139 8b:13a 9a:148 9b:149 8c:11c 8d:11d 7d:157 fe:13c ff:13d f9:13e 21:13b
85:- 86:- 76:- 90:- 91:- 92:- 93:- 94:- 95:- 96:- 97:- d8:- d9:-
"""
P = {int(a, 16): [int(v, 16) for v in b.split('+') if v != '-'] for a, b in (s.split(':') for s in TABLE.split())}
VOID = 0x0d
FLOOR = {0x38, 0x39, 0x81, 0xd2, 0xe0, 0xe1, 0xe3, 0xe6, 0xf0, 0xf1, 0xf6, 0xfa, 0x02, 0x03, 0xe9, 0xee, 0xef,
         0x18, 0x19, 0x28, 0x29}
DIM = {0x02, 0x03}                                          # 아치 밑의 어두운 바닥
STEP = {0x18, 0x19, 0x28, 0x29}                             # 앞을 보는 계단
SIDE = {0x39, 0x19, 0x29}                                   # 오른쪽이 그늘진 바닥
WATER = {0x20, 0x98, 0x99, 0x4b, 0x4e}
FACE = {0x48, 0x49, 0xae, 0xaf, 0xbe, 0xbf, 0xce, 0xcf}     # 물가 둑의 앞면
FOOT = {0x4c, 0x4d, 0xde, 0xdf}                             # 둑 밑의 물
DRAIN = {0x6d, 0x6e, 0x6f}                                  # 배수구 밑의 물
BANK = {8: (0x15e, 0x14e), 9: (0x15b, 0x14b)}               # 물 옆 바닥의 가장자리(짝수 줄, 홀수 줄)
SLAB = {0x0a, 0x0b, 0x0c, 0x0e, 0x0f, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f, 0x2a, 0x2b, 0x2c, 0x2d, 0x2e, 0x2f,
        0x3b, 0x3c, 0x3d, 0x3e, 0x9c, 0x9d, 0xac, 0xad, 0xbc, 0xbd, 0xcc, 0xcd, 0xdc, 0xdd, 0xec, 0xed, 0xfc, 0xfd}
RAIL = {0xda, 0xdb, 0xea, 0xeb, 0xfb, 0xe2, 0xf2, 0xf3}
SPOUT = {0x3f, 0x7e, 0x7f, 0x4f, 0x8e, 0x8f, 0x5f, 0x9e, 0x9f}
STICK = {0xe4, 0xe5, 0xf4, 0xf5}                            # 부서진 널빤지에서 늘어진 막대
SPLASH = {0x5f, 0x9e, 0x9f}
PLANK_BITS = {0xd7, 0xe7, 0xe8, 0xf7, 0xf8}                 # 신4 타일의 널빤지 밑 그늘이 짙어 옅게 하는 것
# 계단 한 단(세로)과 옆이 그늘진 바닥(가로), 옆으로 오르내리는 단(가로)의 밝기
STEP_LIGHT = np.array([.95, 1, 1.04, 1.08, 1.1, 1.12, 1.14, 1.18, 1.3, 1.42, .52, .42, .36, .32, .28, .4])
SIDE_LIGHT = np.array([1, 1, 1, 1, 1, 1, .97, .93, .88, .82, .75, .67, .58, .49, .4, .32])
EDGE_LIGHT = np.array([.22, .3, .42, 1.38, 1.25] + [1] * 11)


def ramp(v, lo, hi, dark, light):
    n = np.clip((v - lo) / (hi - lo), 0, 1)[..., None]
    return np.array(dark, float) * (1 - n) + np.array(light, float) * n


class Painter:
    def __init__(self, M, N, old, comp):
        self.old, self.new, self.comp = old, N.tiles(TILES), comp
        self.wet_tile = (M.tile_flags(N, TILES) & 0x02) > 0
        stone = np.concatenate(list(N.tiles(STONE)[0xa5:0xa7]), 1)[..., :3].astype(float)
        self.grain = np.clip(stone / gaussian_filter(stone.mean(-1), 4)[..., None], .72, 1.25)
        block = self.new[0x115][..., :3].astype(float)
        self.block = np.clip(block / block.mean((0, 1)), .6, 1.4)

    def layers(self, v):
        """구4 칸 값의 타일들(아래부터). None = 빈 칸."""
        if v >= 0x8000:
            return [int(t) for t in self.comp[(v >> 6) & 0x1ff][:14] if t]
        return None if v >= 0x4000 else [(v >> 6) & 0xff]

    def smooth(self, t, sigma):
        """구4 타일의 바둑판 무늬를 지운 밝기와 모양."""
        on = (self.old[t][..., 3] > 0).astype(float)
        light = self.old[t][..., :3].astype(float).mean(-1)
        return gaussian_filter(light * on, sigma) / np.maximum(gaussian_filter(on, sigma), 1e-3), on

    def reskin(self, t, x):
        """구4 돌판 타일의 윤곽·금·명암에 신4 돌 무늬. 푸른 색으로 그린 앞면은 하수도 벽돌 색으로."""
        c = self.old[t][..., :3].astype(float)
        light, on = self.smooth(t, .75)
        blue = gaussian_filter((c[..., 2] > c[..., 0] + 15) * on, 1.1) / np.maximum(gaussian_filter(on, .75), 1e-3)
        crack = gaussian_filter(((c.mean(-1) < 14) & (on > 0)).astype(float), .6)
        top = ramp(light, 18, 96, (30, 31, 24), (134, 137, 108)) * self.grain[:, x % 2 * 16:x % 2 * 16 + 16]
        side = ramp(light, 6, 80, (16, 22, 20), (84, 98, 86)) * self.block
        k = np.clip((blue - .18) / .3, 0, 1)[..., None]
        return np.dstack([((top * (1 - k) + side * k) * (1 - .45 * crack[..., None])).clip(0, 255), on * 255])

    def rail(self, t, x):
        light, on = self.smooth(t, .8)
        px = self.new[0x115 + x % 4][..., :3] * (.35 + 1.15 * (light / max(light[on > 0].max(), 1))[..., None])
        return np.dstack([px.clip(0, 255), on * 255])

    def spout(self, t, x, y):
        c = self.old[t].astype(float)
        light, on = self.smooth(t, .8)
        blue = gaussian_filter((c[..., 2] > c[..., 0] + 15).astype(float), .7) > .35
        water = self.new[0x8c + x % 4 + 16 * (y % 4)][..., :3] * .6 + np.array([49, 84, 98.])
        px = np.where(blue[..., None], water * (light / 90).clip(.4, 1.4)[..., None],
                      light[..., None] * np.array([.94, 1.1, .99]))
        return np.dstack([px.clip(0, 255), gaussian_filter(on, .6) * 230 if t in SPLASH else on * 255])

    def stick(self, t):
        """늘어진 막대: 구4 모양에 신4 널빤지 색. 물에 비친 푸른 부분은 뺀다."""
        c = self.old[t].astype(int)
        on = (c[..., 3] > 0) & (c[..., 0] >= c[..., 2])
        wood = self.new[0x1f1][..., :3].astype(float)
        wood = wood[(self.new[0x1f1][..., 3] > 250) & (wood.max(-1) > 60)].mean(0)
        return np.dstack([(wood * (c[..., :3].mean(-1, keepdims=True) / 80.)).clip(0, 255), on * 255])

    def cell(self, at, x, y):
        """칸 그림 (rgb, q). q = 32 는 불투명, 그 밑은 물이 비치는 픽셀의 어둡기. at(x, y) = 그 칸의 타일들(없으면 None)."""
        rgb, q = np.zeros((16, 16, 3)), np.full((16, 16), OPAQUE)
        here = at(x, y)
        first = lambda i, j: (at(i, j) or [None])[0]
        shore = lambda i, j: first(i, j) in FOOT | DRAIN
        late = []

        def put(p):
            a = p[..., 3:] / 255.
            wet = q < OPAQUE
            on = wet & (a[..., 0] >= .5)
            soft = wet & ~on
            q[soft] = np.maximum(q, OPAQUE - ((OPAQUE - q) * (1 - a[..., 0])).astype(int)).clip(0, OPAQUE - 1)[soft]
            rgb[~wet] = (rgb * (1 - a) + p[..., :3] * a)[~wet]
            rgb[on] = p[on][:, :3]
            q[on] = OPAQUE

        def new(t):
            """신4 타일. 물이 비치는 타일은 물 칸에서 불투명한 픽셀만 얹고 나머지는 물의 어둡기로."""
            p = self.new[t].astype(float)
            if self.wet_tile[t] and (q < OPAQUE).any():
                wet = (q < OPAQUE) & (p[..., 3] < 250)
                q[wet] = np.maximum(q, (p[..., 3] * 32 / 255).astype(int))[wet]
                p[wet, 3] = 0
            put(p)

        def water(row):
            """물. row 0 = 둑 바로 밑, 1 = 그 다음 줄, None = 트인 물. 그늘은 옆이 트인 물이면 그쪽으로 옅어진다."""
            rgb[:] = 0
            q[:] = OPEN
            if row is None:
                return
            k = np.ones(16)
            for i, edge in ((x - 1, np.linspace(.05, 1, 16)), (x + 1, np.linspace(1, .05, 16))):
                if first(i, y - row) in WATER:
                    k = np.minimum(k, edge)
            down = np.ones(16) if row == 0 else np.linspace(1, 0, 16)
            q[:] = np.rint(OPEN + (SHADE - OPEN) * down[:, None] * k[None])

        def floor():
            q[:] = OPAQUE
            put(self.new[0xc8 + x % 8 + 16 * (y % 4)].astype(float))

        for n, t in enumerate(here):
            if t == VOID:
                if n == 0:
                    rgb[:], q[:] = 0, OPAQUE
            elif t in WATER:
                water(1 if shore(x, y - 1) else None)
            elif t in BANK and here[0] == VOID:
                floor()
                rgb *= (EDGE_LIGHT if t == 9 else EDGE_LIGHT[::-1])[None, :, None]
            elif t in BANK:
                if n == 0:
                    water(None)
                new(BANK[t][y % 2])
            elif t in FLOOR:
                floor()
                light = np.ones((16, 16, 1))
                if t in STEP:
                    light = light * STEP_LIGHT[:, None, None]
                if t in SIDE:
                    light = light * SIDE_LIGHT[None, :, None]
                rgb *= light * (.55 if t in DIM else 1)
                if t == 0xfa:                               # 난간 끝이 걸린 바닥
                    on = self.smooth(0xfb, .8)[1][:, ::-1]
                    late.append(np.dstack([(self.new[0x115][..., :3] * 1.1).clip(0, 255), on * 255]))
                if first(x, y + 1) in FACE | {0x7d}:
                    new(0x121)
            elif t in FACE:
                new(0x131)
            elif t in FOOT or t in DRAIN:
                water(0)
                p = self.new[0x167 if t in DRAIN else 0x151].astype(float)
                p[p[..., 3] < 250] = 0
                put(p)
            elif t in SLAB or t in RAIL or t in SPOUT:
                if n == 0 and t in SLAB:
                    water(1 if shore(x, y - 1) else None)
                late.append(self.reskin(t, x) if t in SLAB else self.rail(t, x) if t in RAIL else self.spout(t, x, y))
            elif t in STICK:
                late.append(self.stick(t))
            elif t in P:
                if n == 0 and P[t] and (self.new[P[t][0]][..., 3] < 250).any():
                    floor()
                for k in P[t]:
                    if t in PLANK_BITS:
                        p = self.new[k].astype(float)
                        p[p[..., :3].max(-1) < 48, 3] *= .35
                        put(p)
                    else:
                        new(k)
            elif t:                                         # 빈 자리 표시 타일(74 등)은 구4 그대로
                put(self.old[t].astype(float))
        for p in late:
            put(p)
        return rgb, q


def tile_of(rgb, q):
    """(RGBA 타일, 물 플래그)."""
    out = np.zeros((16, 16, 4), np.uint8)
    out[..., :3] = rgb.clip(0, 255)
    out[..., 3] = 255
    wet = q < OPAQUE
    out[wet] = 0
    out[wet, 3] = np.ceil(q[wet] * 255 / 32)
    return out, 0x02 if wet.any() else 0


def build(M, O, N, out, scene_recs):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)]."""
    lines, report = [], []
    if not scene_recs:
        return lines, report
    w0 = scene_recs[0][1]
    comp = np.frombuffer(O.rec(w0[3])[:8192], np.uint8).reshape(512, 16)
    paint = Painter(M, N, M.old_tiles_rgba(O.rec(w0[2])), comp)
    # 앞의 256 장은 구4 원본 타일, 다음 512 장은 구4 합성의 자리: 스크립트가 맵에 없던 칸 값을 놓으면 그 번호로 그린다
    clear = np.zeros((16, 16, 4), np.uint8)
    sheet = ship_scenes.Sheet([clear] * 768, [0] * 768)
    sheet.comp = [(256 + k,) + (0,) * 13 for k in range(512)]
    under = [sheet.add(N.tiles(TILES)[0xc8 + i % 8 + 16 * (i // 8)]) for i in range(32)]
    alone = {}
    decos = {}
    for name, w in scene_recs:
        assert (w[2], w[3]) == (w0[2], w0[3])
        deco = 'sewer_' + M.tag(w[0]).replace('#', '_')
        if deco not in decos:
            o = np.frombuffer(O.rec(w[0])[:W * H * 2], '<u2').reshape(H, W).astype(int)
            grid = [[paint.layers(int(v)) for v in row] for row in o]
            at = lambda x, y: grid[y][x] if 0 <= x < W and 0 <= y < H else None
            rec = np.stack([o] + [np.full((H, W), NONE)] * 3 + [np.full((H, W), AT_CELL)], -1)
            for y in range(H):
                for x in range(W):
                    if grid[y][x] is None:
                        continue
                    tile, flag = tile_of(*paint.cell(at, x, y))
                    n = sheet.same(tile, flag)
                    v = int(o[y, x])
                    alone.setdefault(256 + (v >> 6 & 511) if v >= 0x8000 else v >> 6 & 255, (tile, flag))
                    if flag:                                # 물은 칸 값(main)의 타일에만 비친다
                        rec[y, x, 1:3] = under[x % 8 + 8 * (y % 4)], n
                    else:
                        rec[y, x, 1] = n
            rec.astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
            decos[deco] = True
        lines.append('scene\t%s\t%d\t%d\t%s\t-' % (name, SHEET, SHEET, deco))
        os.makedirs(os.path.join(out, 'water'), exist_ok=True)
        for k, e in M.water_effects(N, LAYOUT):
            wname = '%d_%d' % (LAYOUT, k)
            Image.fromarray(M.water_source(N, LAYOUT, N.tiles(TILES), N.comp(160), e[9]), 'RGB').save(
                os.path.join(out, 'water', wname + '.png'))
            lines.append('water\t%s\t%s\t%s' % (name, '\t'.join(str(v) for v in e[:9]), wname))
        report.append((name, M.tag(w[0]), LAYOUT, '-', '-', '-', '지하수로(sewer_scenes.py): t%d c%d %s' % (SHEET, SHEET, deco)))
    for n in range(1, 768):
        if n not in alone:
            v = n << 6 if n < 256 else 0x8000 | (n - 256) << 6
            own = paint.layers(v)
            if not own:
                continue
            alone[n] = tile_of(*paint.cell(lambda x, y: own if (x, y) == (0, 0) else None, 0, 0))
        sheet.tiles[n], sheet.flags[n] = alone[n]
    sheet.write(out, SHEET)
    return lines, report
