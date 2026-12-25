"""필딘 채굴소(J#52·J#54), 바로아은광산 갱도(J#127), 기아광산(J#129·J#132~J#139)을 신4 광산 타일로 그린다. make_map_pack.py 가 부른다.

신4 는 이 광산들의 배치를 다시 짰지만 타일셋(채굴소 459, 은광 460, 기아광산 64)은 구4 광산 타일셋 J#18 과 번호가 같다. 그래서 구4 배치와
구4 합성표를 그대로 두고 타일만 신4 것으로 그린다. 합성 레이어의 깊이가 구4 그대로라 인물 가림도 구4 와 같다. 다른 것:
  - 바닥: 신4 는 바닥 타일(05)을 비워 두고 4×4 칸 무늬(10c~)를 바닥 레이어에 깐다
  - 벽에 세운 삽(0c·1c)과 곡괭이(27·37·38): 신4 는 다른 번호(141~163)에 세 줄로 그렸다. 두 줄에 맞춰 올려 넣는다
  - 굴 입구: 신4 처럼 빛이 드는 그림을 입구 위 세 줄에 얹는다
  - 등불: 신4 효과표의 두 장 움직임(종류 0), 어둠(종류 7)과 등불 빛(종류 8)
"""
import os

import numpy as np

import ship_scenes

W, H = 128, 80
NONE = 0xffff
COMP = 161                                # 신4 광산의 합성표(등불의 자리를 읽는다)
# 장면 → (신4 타일셋, 효과표를 가져올 신4 배치)
SCENES = {'J#52': (459, 338), 'J#54': (459, 339), 'J#127': (460, 336), 'J#129': (64, 340)}
SCENES.update({'J#%d' % i: (64, 341) for i in range(132, 140)})
SHEETS = 926                              # 타일셋과 구4 합성표의 짝마다 하나씩
FLOOR, VOID, EMPTY = 0x10c, 0x6e, 0
ENTRY = 0xb4                              # 입구 문턱의 바닥
LIGHT = ((0x14b, 0x14c, 0x14d), (0x17f, 0x18f, 0x19f))      # 입구의 왼쪽·오른쪽 칸, 위에서 아래로
LIGHT_AT = 4
LAMP = (0xe1, 0xe2, 0xe3, 0xf1, 0xf2, 0xf3)                 # 등불의 첫 장. 둘째 장은 번호 + 3
LAMP_FOOT = 0xf2


def lifted(new, *columns):
    """신4 에서 세 줄로 그린 물건을 밑동이 둘째 줄 끝에 오게 올린다: 두 줄의 타일들. 두 줄보다 큰 곡괭이는 자루 끝 한 픽셀이 잘린다."""
    pic = np.concatenate([np.concatenate([new[t] for t in c], 0) for c in columns], 1)
    foot = int(np.nonzero(pic[..., 3].any(1))[0][-1]) + 1
    pic = pic[foot - 32:foot]
    return [[pic[16 * r:16 * r + 16, 16 * c:16 * c + 16] for c in range(len(columns))] for r in range(2)]


def tiles(N, ts):
    new = N.tiles(ts).copy()
    (new[0x0c],), (new[0x1c],) = lifted(new, (0x141, 0x151, 0x161))
    (new[0x27], _), (new[0x37], new[0x38]) = lifted(new, (0x142, 0x152, 0x162), (0x143, 0x153, 0x163))
    new[EMPTY] = new[VOID]
    return new


def effects(M, N, scene, lay, lamps):
    """maps.tsv dark·glow 줄. 등불 빛은 신4 처럼 등불 아랫줄 가운데 칸에 둔다."""
    (r, g, b, *val), = (e[1:9] for e in M.layout_effects(N, lay, 7))
    lines = ['dark\t%s\t%02x%02x%02x\t%s' % (scene, r, g, b, '\t'.join(map(str, val)))]
    (_, _, value, *glow), = (e[:7] for e in M.layout_effects(N, lay, 8))
    assert LAMP_FOOT in N.comp(COMP)[value][:14]
    if lamps:
        lines.append('glow\t%s\t%d\t%d\t%d\t%d\t%s' % (scene, *glow, ';'.join('%d,%d' % c for c in lamps)))
    return lines


def build(M, O, N, out, scene_recs):
    """(maps.tsv 줄, report 줄). scene_recs = [(장면, 머리말 4개)]."""
    lines, report, sheets, decos = [], [], {}, {}
    for name, w in scene_recs:
        ts, lay = SCENES[name]
        key = ts, w[3]
        if key not in sheets:
            new = tiles(N, ts)
            sheet = ship_scenes.Sheet(new, [0] * len(new))
            sheet.comp = [tuple(int(t) for t in r[:14]) for r in np.frombuffer(O.rec(w[3])[:8192], np.uint8).reshape(512, 16)]
            sheets[key] = sheet, SHEETS + len(sheets), {}
        sheet, no, moving = sheets[key]
        at = key + (w[0],)
        if at not in decos:
            o = np.frombuffer(O.rec(w[0])[:W * H * 2], '<u2').reshape(H, W).astype(int)
            rec = np.stack([o] + [np.full((H, W), NONE)] * 4, -1)
            row_of = lambda v: list(sheet.comp[(v >> 6) & 0x1ff]) if v >= 0x8000 else [(v >> 6) & 0xff] + [0] * 13
            rows = {}
            for y in range(H):
                for x in range(W):
                    v = int(o[y, x])
                    if 0x4000 <= v < 0x8000:
                        continue
                    rec[y, x, 1] = FLOOR + x % 4 + 16 * (y % 4)
                    rec[y, x, 2] = 0x8000 | (v >> 6) & 0x1ff if v >= 0x8000 else (v >> 6) & 0xff
                    rows[x, y] = row_of(v)
            entry = sorted(c for c, r in rows.items() if r[0] == ENTRY)
            lit = {}
            if len(entry) == 2 and not any(any(rows[c][1:4]) for c in entry):       # 선로가 지나는 문턱은 뺀다
                for (x, y), light in zip(entry, LIGHT):
                    for i, t in enumerate(light):
                        r = rows[x, y - 2 + i]
                        r[LIGHT_AT] = t
                        lit[x, y - 2 + i] = r
            lamps = []
            for (x, y), r in rows.items():
                if set(r) & set(LAMP):
                    pair = tuple(r), tuple(t + 3 if t in LAMP else t for t in r)
                    if pair not in moving:
                        moving[pair] = len(sheet.comp)
                        sheet.comp += pair
                    rec[y, x, 2] = 0x8000 | moving[pair]
                    if LAMP_FOOT in r:
                        lamps.append((x, y))
                elif (x, y) in lit:
                    rec[y, x, 2] = 0x8000 | len(sheet.comp)
                    sheet.comp.append(tuple(r))
            assert len(sheet.comp) <= 1024
            deco = 'mine_%d_%s' % (no, M.tag(w[0]).replace('#', '_'))
            rec.astype('<u2').tofile(os.path.join(out, 'deco', deco + '.bin'))
            decos[at] = deco, sorted(lamps, key=lambda c: c[::-1])
        deco, lamps = decos[at]
        lines.append('scene\t%s\t%d\t%d\t%s\t-' % (name, no, no, deco))
        lines += effects(M, N, name, lay, lamps)
        report.append((name, M.tag(w[0]), '-', '-', '-', '-', '광산(mine_scenes.py): t%d(%d) %s' % (no, ts, deco)))
    for sheet, no, _ in sheets.values():
        sheet.write(out, no)
    frames = {no: sorted(moving.values()) for _, no, moving in sheets.values()}
    for line in [l.split('\t') for l in lines if l.startswith('scene')]:
        (_, _, _, count, _, period, pause), = (e[:7] for e in M.layout_effects(N, SCENES[line[1]][1], 0))
        lines += ['anim\t%s\t%d\t2\t1\t%d\t%d' % (line[1], c, period, pause) for c in frames[int(line[2])]]
    return lines, report
