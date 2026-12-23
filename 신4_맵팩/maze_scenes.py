"""시공간미궁(G#30~G#60)을 신4 타일셋 65 로 그린다. make_map_pack.py 가 부른다.

31장면이 지도 한 장(G#61)을 같이 쓴다. 신4 는 이 미궁의 배치를 다시 짰지만 타일셋 65 는 구4 타일셋(G#62)과 거의 같은 번호에
같은 물건이 있다. 그래서 구4 배치를 그대로 두고 칸마다 같은 번호의 신4 타일을 구4 레이어 차례로 겹친다. 다른 것:
  - 풀밭(2f)과 벽돌 바닥(79): 신4 는 비워 두고 4×4 칸 무늬(106~, 10a~)를 바닥에 깐다
  - 전송 무늬(08~3d): 구4 는 벽돌에 그려 넣었고 신4 는 투명 배경이다. 벽돌 무늬를 깔고 얹은 뒤, 가운데 구슬에 구4 의 색(초록·파랑·빨강)을 입힌다
  - 풀에 묻힌 벽돌(5e·5f): 신4 에 없어 구4 의 벽돌 픽셀 자리에 신4 벽돌 무늬를 넣는다
  - 성문(109~114, 33~38): 안쪽 바닥과 문 위의 돌은 신4 에 그 번호의 그림이 없어 같은 타일셋의 벽돌·벽으로 채운다
  - 허공: 신4 는 배치 효과표 종류 24 로 초록·파랑·보라로 바뀌며 흐르는 허공을 그린다. 칸 그림에서 비워 두고 maps.tsv void 줄로 엔진에 맡긴다
칸 그림은 한 장으로 합치고 깊이를 칸 높이에 두어, 인물 가림은 구4 합성 레이어의 모양만 따른다.
"""
import os

import numpy as np
from PIL import Image

import ship_scenes

W, H = 128, 80
TILES, SHEET = 65, 908
SCENES = tuple('G#%d' % i for i in range(30, 61))
NONE, AT_CELL = 0xffff, 0xfffe
GRASS, BRICK = 0x2f, 0x79
GRASS_AT, BRICK_AT = 0x106, 0x10a         # 4×4 칸 무늬의 왼쪽 위 타일
VOID, BLACK = 0x3f, {0x07}                # 허공은 비워 두고 엔진이 신4 의 흐르는 허공(효과 종류 24)을 비춘다. 성 안의 어둠은 검정
SUNK = {0x5e, 0x5f}
DOORWAY = {0x45, 0x55}                    # 성문 안의 어두워지는 벽돌 바닥: 신4 는 그늘만 있어 벽돌 무늬 위에 얹는다
SIDE_WALL = {0xc0: -1, 0xc2: 1}          # 밑 레이어 없이 놓인 옆벽 → 빈 픽셀이 있는 쪽. 그쪽이 땅이면 땅을 이어 깐다
GATE_TOP = {0xd0, 0xd2, 0xe3, 0xe5}      # 성문 둘레의 윗돌: 돌 사이로 비치는 것은 성 안의 어둠
LINTEL, WALL_TOP = 0xe4, 0xd1             # 성문 위 가운데 돌: 신4 에는 빈 자리 표시라 옆 벽 윗면으로 그린다
ARCH, ARCH_LEFT, ARCH_RIGHT = 0x4e, 0x59, 0x5a    # 성문 아치의 가운데: 신4 성문은 두 칸 좁아 쓰지 않는 구4 그림이라 양옆 조각을 이어 만든다
PORTAL = {r << 4 | c for r in range(4) for c in (8, 9, 0xa, 0xb)}
# 가운데 네 칸은 구슬 색마다 따로 있다: 구4 타일 → (신4 타일, 구슬 색)
GREEN, BLUE, RED = (70, 200, 110), (60, 130, 255), (255, 80, 50)
ORB = {t: (t, GREEN) for t in (0x19, 0x1a, 0x29, 0x2a)}
ORB.update({t: (n, c) for c, first in ((BLUE, 0x0c), (RED, 0x2c))
            for t, n in ((first, 0x19), (first + 1, 0x1a), (first + 16, 0x29), (first + 17, 0x2a))})


class Painter:
    def __init__(self, old, new, comp):
        self.old, self.new, self.comp = old, new.astype(float), comp
        self.new[ARCH] = np.concatenate([self.new[ARCH_RIGHT][:, :8], self.new[ARCH_LEFT][:, 8:]], 1)
        self.full = (old[..., 3] > 0).all((1, 2))
        # 신4 그림에 빈 픽셀이 있는 타일(성벽 윗돌의 톱니 등)은 구4 에서 꽉 찬 타일이라도 밑 레이어가 비친다
        self.cover = self.full & (new[:len(old), ..., 3] == 255).all((1, 2))
        self.cover[[VOID, GRASS, BRICK, LINTEL, *BLACK, *DOORWAY]] = True
        self.cover[[t for t in PORTAL | set(ORB) if self.full[t]]] = True
        self.orb = self.orb_pixels()

    def layers(self, v):
        """구4 칸 값의 타일들(아래부터). 신4 그림으로 다 덮이는 밑은 뺀다."""
        if v >= 0x8000:
            row = [int(t) for t in self.comp[(v >> 6) & 0x1ff][:14] if t]
            at = max((l for l, t in enumerate(row) if self.cover[t]), default=0)
            return row[at:]
        return [] if v >= 0x4000 else [(v >> 6) & 0xff]

    def orb_pixels(self):
        """가운데 네 타일(19·1a·29·2a)에서 구슬(동그라미 안) 픽셀. 중심은 세로로 19·1a 의 가운데, 가로로 두 타일의 경계."""
        yy, xx = np.mgrid[:32, :32]
        on = (xx - 15.5) ** 2 + (yy - 7.5) ** 2 < 4.2 ** 2
        return {0x19: on[:16, :16], 0x1a: on[:16, 16:], 0x29: on[16:, :16], 0x2a: on[16:, 16:]}

    def floor(self, first, x, y):
        return self.new[first + x % 4 + 16 * (y % 4)]

    def paint(self, row, x, y):
        out = np.zeros((16, 16, 4))
        for t in row:
            if t == VOID:
                out[:] = 0
            elif t in BLACK:
                out[:] = 0, 0, 0, 255
            elif t == GRASS:
                self.over(out, self.floor(GRASS_AT, x, y))
            elif t == BRICK:
                self.over(out, self.floor(BRICK_AT, x, y))
            elif t in SUNK:
                o = self.old[t].astype(int)
                p = self.floor(BRICK_AT, x, y).copy()
                p[..., 3] = np.where((o[..., 3] > 0) & (o[..., 0] + 8 >= o[..., 1]) & (o[..., 0] + 8 >= o[..., 2]), 255, 0)
                self.over(out, p)
            elif t in PORTAL or t in ORB:
                n, colour = ORB.get(t, (t, None))
                if self.full[t]:
                    self.over(out, self.floor(BRICK_AT, x, y))
                p = self.new[n].copy()
                if colour:
                    on = self.orb[n]
                    k = p[on][:, :3].mean(1, keepdims=True) / 255
                    p[on, :3] = np.array(colour) * (.45 + .55 * k) + 70 * k ** 3
                    p[on, 3] = 255
                self.over(out, p)
            elif t in DOORWAY:
                self.over(out, self.floor(BRICK_AT, x, y))
                self.over(out, self.new[t])
            elif t == LINTEL:
                out[:] = 0, 0, 0, 255
                p = self.new[WALL_TOP].copy()
                p[:4, :, 3] = 0
                self.over(out, p)
            else:
                if t in GATE_TOP:
                    out[:] = 0, 0, 0, 255
                self.over(out, self.new[t])
        return out.clip(0, 255)

    @staticmethod
    def over(d, p):
        """p 를 d 위에 얹는다(둘 다 RGBA 0~255)."""
        a, b = p[..., 3:] / 255., d[..., 3:] / 255.
        o = a + b * (1 - a)
        d[..., :3] = np.where(o > 0, (p[..., :3] * a + d[..., :3] * b * (1 - a)) / np.maximum(o, 1e-6), 0)
        d[..., 3:] = o * 255


def void_lines(M, N, out, scenes):
    """효과 종류 24 의 그림(water/void.png, void_pal.png)을 쓰고 maps.tsv void 줄을 돌려준다."""
    img, col, alpha = M.sea_pictures(N)
    folder = os.path.join(out, 'water')
    os.makedirs(folder, exist_ok=True)
    Image.fromarray(np.stack([img] * 3, -1), 'RGB').save(os.path.join(folder, 'void.png'))
    c = col.astype(np.int32)
    pal = np.zeros((64, 512, 4), np.uint8)
    for i, sh in enumerate((10, 5, 0)):
        pal[..., i] = ((c >> sh & 31) * 255 + 15) // 31
    pal[..., 3] = (alpha.astype(np.int32) * 255 >> 5)[None, :]
    Image.fromarray(pal, 'RGBA').save(os.path.join(folder, 'void_pal.png'))
    return ['void\t%s\tvoid' % name for name in scenes]


def build(M, O, N, out, scene_recs):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)]."""
    if not scene_recs:
        return [], []
    w = scene_recs[0][1]
    assert all((r[0], r[2], r[3]) == (w[0], w[2], w[3]) for _, r in scene_recs)
    comp = np.frombuffer(O.rec(w[3])[:8192], np.uint8).reshape(512, 16)
    paint = Painter(M.old_tiles_rgba(O.rec(w[2])), N.tiles(TILES), comp)
    o = np.frombuffer(O.rec(w[0])[:W * H * 2], '<u2').reshape(H, W).astype(int)
    sheet = ship_scenes.Sheet([np.zeros((16, 16, 4), np.uint8)] * 768, [0] * 768)
    sheet.comp = [(256 + k,) + (0,) * 13 for k in range(512)]
    tile = lambda p: np.rint(p).astype(np.uint8)
    # 비치는 픽셀이 있는 타일은 물 비트를 세워 엔진이 밑에 허공을 그리게 한다
    flag = lambda t: 0 if (t[..., 3] == 255).all() else 2
    rec = np.stack([o] + [np.full((H, W), NONE)] * 3 + [np.full((H, W), AT_CELL)], -1)
    for y in range(H):
        for x in range(W):
            row = paint.layers(int(o[y, x]))
            if len(row) == 1 and row[0] in SIDE_WALL:
                row = [b for b in paint.layers(int(o[y, x + SIDE_WALL[row[0]]]))[:1] if b in (GRASS, BRICK)] + row
            t = tile(paint.paint(row, x, y))
            rec[y, x, 2] = sheet.same(t, flag(t))
    # 스크립트가 맵에 없던 칸 값을 놓으면 그 번호의 타일(앞 256 장)이나 합성(다음 512 장)으로 그린다
    for k in range(1, 768):
        sheet.tiles[k] = tile(paint.paint(paint.layers(k << 6 if k < 256 else 0x8000 | (k - 256) << 6), 0, 0))
        sheet.flags[k] = flag(sheet.tiles[k])
    deco = 'maze_' + M.tag(w[0]).replace('#', '_')
    rec.astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
    sheet.write(out, SHEET)
    lines = ['scene\t%s\t%d\t%d\t%s\t-' % (name, SHEET, SHEET, deco) for name, _ in scene_recs]
    lines += void_lines(M, N, out, [name for name, _ in scene_recs])
    report = [(name, M.tag(w[0]), '-', '-', '-', '-', '시공간미궁(maze_scenes.py): t%d c%d %s' % (SHEET, SHEET, deco))
              for name, _ in scene_recs]
    return lines, report
