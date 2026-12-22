"""보레아스다리(J#89)와 티아다리(J#122)를 신4 같은 다리(CH06000·CH16000, 배치 187)의 그림으로 만든다.

두 장면은 구4 맵 한 장(DATA12#32)을 함께 쓰고 그 안의 다른 화면을 본다. 신4 는 두 다리를 한 배치에 위아래로 두었다.
  - 티아다리: 구4 (64..127, 0..15) ↔ 신4 (0..63, 0..19)
  - 보레아스다리: 구4 는 서쪽 끝 (64..95, 16..31), 가운데 (0..63, 32..47), 동쪽 끝 (96..127, 16..31) 세 토막을 문으로 잇고,
    신4 는 (0..127, 20..39) 한 장이다. 토막을 이으면 칸 수와 난간 기둥 자리가 같다
신4 다리는 바닥이 한 줄 깊어, 바닥 널 한 줄(CUT)을 접어 아래 난간과 다리 밑을 구4 줄에 맞춘다.
양 끝의 땅은 신4 가 길을 좁혀 앞쪽 언덕이 구4 에서 걸을 수 있는 칸을 덮으므로, 언덕 가장자리를 걸을 수 있는 칸 밖으로
물리고 드러난 칸에 그 자리의 땅을 깐다(ENDS). 걷는 판정·높이는 구4 그대로.
"""
import os

import numpy as np
from PIL import Image

import ship_scenes

W, H, ROWS = 128, 80, 16
LAYOUT, TILES, COMP = 187, 55, 150
NONE, KEEP_OLD = 0xffff, 0xfffd
CUT = 7                     # 접는 신4 줄(다리 토막 안)
# 장면 → [(구4 왼쪽 위 칸, 너비, 신4 왼쪽 위 칸)]
SCENES = {
    'J#89': [((64, 16), 32, (0, 20)), ((0, 32), 64, (32, 20)), ((96, 16), 32, (96, 20))],
    'J#122': [((64, 0), 64, (0, 0))],
}
# 언덕 가장자리의 합성: 왼쪽 위·위·오른쪽 위 모서리, 왼쪽 변, 안으로 꺾인 모서리(왼쪽·오른쪽), 위 변 바로 밑
SNOW = dict(a=0x240, b=0x241, c=0x242, l=0x250, p=0x270, q=0x271, i=0x14)
GRASS = dict(a=0x213, b=0x214, c=0x235, l=0x223, p=0x280, q=0x281, i=0x14)
# 다리 끝의 땅: 신4 왼쪽 위 칸, 너비, 언덕 가장자리 합성, 접지 않는 열, 언덕 바닥(4×4 무늬 첫 타일),
#   땅 바닥 {글자: (4×4 무늬 첫 타일, 줄 밀기)}, 고치는 줄 {구4 줄: 칸마다 한 글자}
#   글자: g·d = 땅 바닥, a b c l p q i = 가장자리, s = 언덕 속, . = 신4 그대로
ENDS = [
    dict(at=(0, 0), hill=SNOW, whole=range(0, 9), top=0x280, ground={'g': (0x2c4, 0), 'd': (0x100, 0)}, rows={
        9: 'gg.......', 10: 'ggg......', 11: 'bbbcddabb', 12: 'iiiqbbpii', 13: 'ssssiisss'}, under='gggdddddd'),
    dict(at=(0, 20), hill=SNOW, whole=range(0, 9), top=0x280, ground={'g': (0x2c0, -1), 'd': (0x100, 0)}, rows={
        9: 'gg.......', 10: 'ggg......', 11: 'bbbcddabb', 12: 'iiiqbbpii', 13: 'ssssiisss', 15: '.........s'}, under='gggdddddd'),
    dict(at=(55, 0), hill=GRASS, whole=range(1, 9), top=0x2c0, ground={'g': (0x2c8, 0), 'd': (0x100, 0)}, rows={
        9: '.......gg', 10: '.....gggg', 11: 'abcddabbb', 12: 'liqbbpiii', 13: '.ssiissss', 15: 'l........'}, under='ddddddggg'),
    dict(at=(117, 20), hill=SNOW, whole=range(2, 11), top=0x280, ground={'g': (0x2c0, 0), 'd': (0x100, 0)}, rows={
        9: '......ggggg', 10: '....ggggggg', 11: 'abbbcggabbb', 12: 'liiiqbbpiii', 13: 'lsssssiisss', 14: '..ss.......'}, under='ddddggggggg'),
]
# 바닥 4×4 무늬가 든 타일 범위(줄마다 16씩, 네 줄이 한 무늬)
PATTERNS = ((0x100, 0x140), (0x280, 0x2c0), (0x2c0, 0x300), (0x300, 0x340))


def rephase(floor, dy):
    """dy 줄 옮긴 칸의 바닥 타일: 위쪽 바닥과 무늬가 이어지게 같은 무늬 안의 줄을 옮긴다."""
    for lo, hi in PATTERNS:
        if lo <= floor < hi:
            return lo + (floor - lo + 16 * dy) % 64
    return floor


def strips(layout, comp):
    """신4 배치의 다리 두 토막을 구4 높이(16줄)로: {신4 윗줄: (바닥, 칸, 위, 위 깊이)}."""
    fl = layout[..., 8] | layout[..., 9] << 8
    main = layout[..., 4] | layout[..., 5] << 8
    main = np.where(layout[..., 2] & 2, 0x8000 | main, main)
    # 다리 동쪽 끝의 땅은 높이 0 칸의 층 6 에 땅 타일 하나를 올린 합성이다. 구4 는 그 칸 자체의 높이가 6 이라 그대로 두면
    # 땅이 인물을 덮으므로 같은 타일을 원본 타일로 깐다
    for k in np.unique(main[(main >= 0x8000) & (layout[..., 0] == 0)]):
        used = np.nonzero(comp[k & 0x7fff][:14])[0]
        if used.tolist() == [6]:
            main[(main == k) & (layout[..., 0] == 0)] = comp[k & 0x7fff][6]
    top = layout[..., 6] | layout[..., 7] << 8
    src = np.stack([np.where(fl == 0, NONE, fl), main, top, np.where(top == NONE, NONE, layout[..., 1])])
    out = {}
    for y0 in (0, 20):
        whole = {e['at'][0] + c for e in ENDS if e['at'][1] == y0 for c in e['whole']}
        a = np.empty((4, ROWS, W), int)
        for x in range(W):
            for y in range(ROWS):
                dy = int(y >= CUT and x not in whole)
                a[:, y, x] = src[:, y0 + y + dy, x]
                a[0, y, x] = rephase(int(a[0, y, x]), -dy)
        out[y0] = a
    for e in ENDS:
        (x0, y0), a = e['at'], out[e['at'][1]]

        def pattern(first, shift, x, y):
            return first + x % 4 + 16 * ((y + shift) % 4)
        for y, row in e['rows'].items():
            for c, k in enumerate(row):
                x = x0 + c
                if k == '.':
                    continue
                if k in e['ground']:
                    cell = pattern(*e['ground'][k], x, y), 0x1e
                elif k == 's':
                    cell = pattern(e['top'], 0, x, y), 0x1e
                elif k in 'abcl':
                    under = e['under'][c] if k != 'l' else 'd'
                    cell = pattern(*e['ground'][under], x, y), 0x8000 | e['hill'][k]
                else:
                    cell = pattern(e['top'], 0, x, y), 0x8000 | e['hill'][k]
                a[:, y, x] = *cell, NONE, NONE
    return out


def build(M, O, N, out, scene_recs):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)]."""
    lines, report = [], []
    if not scene_recs:
        return lines, report
    strip = strips(N.layout(LAYOUT), N.comp(COMP))
    anims = {c: (f, st, per, pa) for c, f, st, per, pa in M.layout_anims(N, LAYOUT)}
    for name, wd in scene_recs:
        rec = O.rec(wd[0])
        o = np.frombuffer(rec[:W * H * 2], '<u2').reshape(H, W).astype(int)
        layers = np.frombuffer(O.rec(wd[3])[:8192], np.uint8).reshape(512, 16)
        cells = np.stack([o, np.full((H, W), NONE), np.full((H, W), KEEP_OLD), np.full((H, W), NONE), np.full((H, W), NONE)])
        uncover = []
        for (x, y), w, (nx, ny) in SCENES[name]:
            cells[1:, y:y + ROWS, x:x + w] = strip[ny][:, :, nx:nx + w]
            for j in range(y, y + ROWS):
                for i in range(x, x + w):
                    if o[j, i] >= 0x8000:       # 가림은 신4 난간의 층과 위 타일 깊이로만
                        uncover += ['uncover\t%s\t%d\t%d\t%d' % (name, i, j, k)
                                    for k in np.nonzero(layers[(o[j, i] >> 6) & 511][:14])[0]]
        deco = 'bridge_' + name.replace('#', '_')
        np.stack(cells, -1).astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
        lines.append('scene\t%s\t%d\t%d\t%s\t-' % (name, TILES, COMP, deco))
        lines += ['anim\t%s\t%d\t%d\t%d\t%d\t%d' % (name, c, *a) for c, a in sorted(anims.items())]
        os.makedirs(os.path.join(out, 'water'), exist_ok=True)
        for k, e in M.water_effects(N, LAYOUT):
            wname = '%d_%d' % (LAYOUT, k)
            Image.fromarray(M.water_source(N, LAYOUT, N.tiles(TILES), N.comp(COMP), e[9]), 'RGB').save(
                os.path.join(out, 'water', wname + '.png'))
            lines.append('water\t%s\t%s\t%s' % (name, '\t'.join(str(v) for v in e[:9]), wname))
        lines += uncover
        report.append((name, M.tag(wd[0]), LAYOUT, '-', '-', '-', '다리(bridge_scenes.py): t%d c%d %s' % (TILES, COMP, deco)))
    ship_scenes.write_new4_set(M, N, out, TILES, COMP)
    return lines, report
