"""손으로 그릴 칸 그림(make_map_pack.py 의 CUSTOM_DIR)의 밑그림 만들기.

사용: python -X utf8 custom_template.py <구4 게임 폴더> <신4 LIB 폴더> <만든 팩 폴더> <장면> <x0> <y0> <x1> <y1> [--force]
  (x1·y1 은 포함 안 함)

만든 팩이 엔진에서 그리는 그대로 구역을 칸당 16×16 으로 그리고, SHORT_PILLARS 의 신4 돌기둥을 구4 높이에 맞게 줄인다:
기둥 칸 세로 줄에서 구4 가 신4 보다 높은 칸(구4 높이 8 이상)의 가장 높은 높이와 그 줄의 가장 낮은 높이의 차가 단 수,
한 단 = 16px. 기둥 = 기둥머리(맨 위 16px) + 기둥 몸 맨 아래 (단 수 × 16)px, 밑은 원래 기둥 밑 그대로. 비는 위 칸은
신4 배치 그림(뒤의 바닥·돌 턱).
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

# 구4 높이에 맞게 줄일 신4 돌기둥: 구4 맵 → [(x, 맨 위 y, 맨 아래 y), ...] (지금 팩 그림의 기둥 칸 세로 줄)
SHORT_PILLARS = {
    # 바로아 북동쪽 무기점 건물 왼쪽 두 칸(구4 는 높이 8·9 의 높은 턱, 신4 는 높이 7 바닥 위 건물 끝 기둥 그림)
    'D#6': [(66, 26, 29), (67, 26, 29), (66, 31, 36), (67, 31, 34)],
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

    a = N.layout(int(deco.rsplit('_', 1)[1]))
    nh, nv, nc = M.new_cells(a)

    def lay_cell(x, y):
        img = np.zeros((16, 16, 3), np.uint8)
        fl, tp = int(a[y, x, 8] | a[y, x, 9] << 8), int(a[y, x, 6] | a[y, x, 7] << 8)
        if fl not in (0, 0xffff):
            blit(img, tiles[fl])
        if nv[y, x] != 0xffff:
            if nc[y, x]:
                k = int(nv[y, x])
                if k < 256 and fl in (0, 0xffff):
                    blit(img, tiles[k])
                for t in comp[k]:
                    if t:
                        blit(img, tiles[t])
            else:
                blit(img, tiles[int(nv[y, x])])
        if tp != 0xffff:
            blit(img, tiles[tp])
        return img

    W, H = x1 - x0, y1 - y0
    pic = np.zeros((H * 16, W * 16, 3), np.uint8)
    for y in range(y0, y1):
        for x in range(x0, x1):
            pic[(y - y0) * 16:(y - y0) * 16 + 16, (x - x0) * 16:(x - x0) * 16 + 16] = cell(x, y)
    raised = (oh >= RAISED_MIN) & (oh > nh) & ~oe
    cells, cuts = [], []
    for x, ya, yb in SHORT_PILLARS.get(mt, ()):
        col = np.concatenate([cell(x, y) for y in range(ya, yb + 1)])
        hs = [int(oh[y, x]) for y in range(ya, yb + 1)]
        up = [int(oh[y, x]) for y in range(ya, yb + 1) if raised[y, x]]
        steps = (max(up) - min(hs)) if up else 0
        keep = 16 + 16 * steps
        new = np.concatenate([lay_cell(x, y) for y in range(ya, yb + 1)])
        if keep < len(col):
            new[len(col) - keep:len(col) - keep + 16] = col[:16]
            new[len(col) - keep + 16:] = col[len(col) - 16 * steps:]
        else:
            new = col
        cuts.append((x, ya, yb, len(col), keep, steps))
        pic[(ya - y0) * 16:(yb - y0) * 16 + 16, (x - x0) * 16:(x - x0) * 16 + 16] = new
        cells += [(x, y) for y in range(ya, yb + 1)]
    name = mt.replace('#', '_')
    os.makedirs(M.CUSTOM_DIR, exist_ok=True)
    png = os.path.join(M.CUSTOM_DIR, name + '.png')
    txt = os.path.join(M.CUSTOM_DIR, name + '.txt')
    if force or not os.path.exists(png):
        Image.fromarray(pic).save(png)
    if force or not os.path.exists(txt):
        with open(txt, 'w', encoding='utf-8') as f:
            f.write('# %s 장면 %s 의 손으로 그린 칸 그림(%s.png, 칸당 16x16). make_map_pack.py 를 다시 돌리면 팩에 들어간다.\n'
                    % (mt, scene, name))
            f.write('# origin = 그림 왼쪽 위 칸, cell = 그림을 쓰는 칸\n')
            for x, ya, yb, h0, h1, st in cuts:
                f.write('# 기둥 x %d, %d~%d 줄: %d px -> %d px (기둥머리 16 + 몸 %d단 x 16, %d px 잘라 냄)\n'
                        % (x, ya, yb, h0, h1, st, h0 - h1))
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
