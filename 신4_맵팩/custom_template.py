"""손으로 그릴 칸 그림(make_map_pack.py 의 CUSTOM_DIR)의 밑그림 만들기.

사용: python -X utf8 custom_template.py <구4 게임 폴더> <신4 LIB 폴더> <만든 팩 폴더> <장면> <x0> <y0> <x1> <y1> [--force]
  (x1·y1 은 포함 안 함)

만든 팩이 엔진에서 그리는 그대로 구역을 칸당 16×16 으로 그리고, 구4 가 신4 보다 높은 칸(구4 높이 8 이상, 신4 가 그
자리를 낮게 다시 지은 칸 = 신4 그림이 없는 높은 턱)을 같은 장면 신4 낮은 돌담 조각으로 채운다:
  위쪽 가장자리 칸(북쪽 칸이 높지 않음) = 돌담 석판, 그 아래 칸 = 벽돌 앞면(높이 차만큼 칸이 이어져 벽이 길어짐),
  한 칸짜리(위·아래 다 가장자리) = 위 반 석판, 아래 반 앞면, 서쪽·동쪽 끝 = 돌담 끝 기둥 조각.
쓰는 파일(custom/ 안, <맵> = 구4 맵 이름, 예 D_6):
  <맵>.png          칸당 16×16 그림(그림판으로 고치는 파일). 'cell' 칸만 팩에 들어간다
  <맵>.txt          origin(그림 왼쪽 위 칸)과 cell(쓰는 칸) 줄
  <맵>_보기.png      3배 확대
  <맵>_안내.png      3배 확대에 칸 줄, 칸마다 구4 높이, 쓰는 칸 테두리
<맵>.png·.txt 가 이미 있으면 덮지 않는다(--force 로 덮음). 안내·보기 그림은 늘 지금 <맵>.png 로 다시 만든다.
"""
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

import make_map_pack as M

# 같은 장면의 신4 낮은 돌담(바로아 D#6 남서쪽 물길 남쪽 길가, x 9~16, y 50~51): 끝 기둥·석판·벽돌 앞면 칸
LOW_WALL = {
    'D#6': {'top': {'w': (9, 50), 'm': (12, 50), 'e': (16, 50)},
            'face': {'w': (9, 51), 'm': (12, 51), 'e': (16, 51)}},
}
RAISED_MIN = 8


def blit(img, t, opaque=False):
    al = np.ones((16, 16, 1), np.float32) if opaque else t[..., 3:4].astype(np.float32) / 255
    img[..., :3] = (img[..., :3] * (1 - al) + t[..., :3] * al).astype(np.uint8)


def main(argv):
    old_root, lib, pack, scene = argv[:4]
    x0, y0, x1, y1 = map(int, argv[4:8])
    force = '--force' in argv
    O = M.Old(old_root)
    N = M.New(lib)
    f, i = scene.split('#')
    rid = 'ABCDEFGHIJ'.index(f) << 12 | int(i)
    w = struct.unpack_from('<4H', O.rec(rid), 0)
    mt = M.tag(w[0])
    o, oh, ov, oc, oe = M.old_cells(O.rec(w[0]))
    told = M.old_tiles_rgba(O.rec(w[2]))
    cpo = np.frombuffer(O.rec(w[3])[:512 * 16], np.uint8).reshape(512, 16)
    for line in open(os.path.join(pack, 'maps.tsv'), encoding='utf-8'):
        q = line.split()
        if q and q[0] == 'scene' and q[1] == scene:
            ts, cp, deco, keep = int(q[2]), int(q[3]), q[4], q[5]
    tiles = np.array(Image.open(os.path.join(pack, 'tiles', 't%03d.png' % ts)).convert('RGBA'))
    tiles = tiles.reshape(-1, 16, 16, 16, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 16, 4)
    comp = [[int(v, 16) for v in l.split()] for l in open(os.path.join(pack, 'comp', 'c%03d.txt' % cp))]
    ft = {int(a, 16): int(b, 16) for a, b in (l.split() for l in open(os.path.join(pack, 'floor', 't%03d_c%03d.txt' % (ts, cp))))}
    rec = np.fromfile(os.path.join(pack, 'deco', deco + '.bin'), '<u2').reshape(80, 128, 5).astype(np.int32)
    whole = set()
    kp = os.path.join(pack, 'keep', keep + '.txt')
    if os.path.exists(kp):
        for l in open(kp):
            q = l.split()
            if len(q) == 3:
                whole.add((int(q[0]), int(q[1])))
    lend = {}
    for yy in range(80):
        for xx in range(128):
            if rec[yy, xx, 2] != 0xfffe:
                lend.setdefault(int(rec[yy, xx, 0]), rec[yy, xx])

    def old_cell(x, y):
        img = np.zeros((16, 16, 3), np.uint8)
        if oc[y, x]:
            k = ov[y, x]
            if k < 256:
                blit(img, told[k], True)
            for l in range(14):
                if cpo[k][l]:
                    blit(img, told[cpo[k][l]])
        else:
            blit(img, told[ov[y, x]], True)
        return img

    def cell(x, y):
        v = int(o[y, x])
        if 0x4000 <= v < 0x8000 or (x, y) in whole:
            return old_cell(x, y)
        key = 0x8000 | ((v >> 6) & 0x1ff) if v >= 0x8000 else (v >> 6) & 0xff
        d = rec[y, x] if rec[y, x, 0] == v and rec[y, x, 2] != 0xfffe else lend.get(v)
        fl, mn, tp = (int(d[1]), int(d[2]), int(d[3])) if d is not None else (ft.get(key, 0xffff), key, 0xffff)
        if mn == 0xfffd or fl == 0xfffd:
            return old_cell(x, y)
        img = np.zeros((16, 16, 3), np.uint8)
        if fl != 0xffff:
            blit(img, tiles[fl])
        if mn != 0xffff and mn & 0x8000:
            k = mn & 0x7fff
            if k < 256 and fl == 0xffff:
                blit(img, tiles[k])
            for t in comp[k]:
                if t:
                    blit(img, tiles[t])
        elif mn != 0xffff:
            blit(img, tiles[mn])
        if tp != 0xffff:
            blit(img, tiles[tp])
        return img

    W, H = x1 - x0, y1 - y0
    pic = np.zeros((H * 16, W * 16, 3), np.uint8)
    for y in range(y0, y1):
        for x in range(x0, x1):
            pic[(y - y0) * 16:(y - y0) * 16 + 16, (x - x0) * 16:(x - x0) * 16 + 16] = cell(x, y)
    a = N.layout(int(deco.rsplit('_', 1)[1]))
    nh = M.new_cells(a)[0]
    raised = (oh >= RAISED_MIN) & (oh > nh) & ~oe
    cells = [(x, y) for y in range(y0, y1) for x in range(x0, x1) if raised[y, x]]
    name = mt.replace('#', '_')
    os.makedirs(M.CUSTOM_DIR, exist_ok=True)
    png = os.path.join(M.CUSTOM_DIR, name + '.png')
    txt = os.path.join(M.CUSTOM_DIR, name + '.txt')
    if force or not os.path.exists(png):
        wall = LOW_WALL[mt]
        r = lambda x, y: bool(raised[y, x])
        for x, y in cells:
            end = 'w' if not r(x - 1, y) else 'e' if not r(x + 1, y) else 'm'
            top, face = cell(*wall['top'][end]), cell(*wall['face'][end])
            if not r(x, y - 1) and not r(x, y + 1):
                chip = np.concatenate([top[:8], face[8:]])
            elif not r(x, y - 1):
                chip = top
            else:
                chip = face
            pic[(y - y0) * 16:(y - y0) * 16 + 16, (x - x0) * 16:(x - x0) * 16 + 16] = chip
        Image.fromarray(pic).save(png)
    if force or not os.path.exists(txt):
        with open(txt, 'w', encoding='utf-8') as f:
            f.write('# %s 장면 %s 의 손으로 그린 칸 그림(%s.png, 칸당 16x16). make_map_pack.py 를 다시 돌리면 팩에 들어간다.\n'
                    % (mt, scene, name))
            f.write('# origin = 그림 왼쪽 위 칸, cell = 그림을 쓰는 칸(구4 가 신4 보다 높은 턱 칸)\n')
            f.write('origin %d %d\n' % (x0, y0))
            for x, y in cells:
                f.write('cell %d %d\n' % (x, y))
    # 보기·안내 그림은 지금 그림 파일로
    cur = np.array(Image.open(png).convert('RGB'))
    use = set()
    for line in open(txt, encoding='utf-8-sig'):
        q = line.split('#')[0].split()
        if len(q) == 3 and q[0] == 'cell':
            use.add((int(q[1]), int(q[2])))
    S = 3
    big = Image.fromarray(cur).resize((cur.shape[1] * S, cur.shape[0] * S), Image.NEAREST)
    big.save(os.path.join(M.CUSTOM_DIR, name + '_보기.png'))
    g = big.copy()
    d = ImageDraw.Draw(g)
    for x in range(x0, x1 + 1):
        d.line([((x - x0) * 16 * S, 0), ((x - x0) * 16 * S, H * 16 * S)], fill=(255, 255, 255))
    for y in range(y0, y1 + 1):
        d.line([(0, (y - y0) * 16 * S), (W * 16 * S, (y - y0) * 16 * S)], fill=(255, 255, 255))
    for y in range(y0, y1):
        for x in range(x0, x1):
            X, Y = (x - x0) * 16 * S, (y - y0) * 16 * S
            if (x, y) in use:
                d.rectangle([X + 1, Y + 1, X + 16 * S - 2, Y + 16 * S - 2], outline=(255, 0, 0), width=3)
            d.text((X + 3, Y + 2), '%d,%d' % (x, y), fill=(255, 255, 0))
            d.text((X + 3, Y + 16 * S - 14), 'h%d' % oh[y, x], fill=(0, 255, 255))
    g.save(os.path.join(M.CUSTOM_DIR, name + '_안내.png'))
    print('%s: %d 칸, %s' % (name, len(use), png))


if __name__ == '__main__':
    main(sys.argv[1:])
