"""카테드랄(F#0)에서 볼게이드가 루티스에게 주문을 거는 그림(구4 시트 F#71)을 신4 그림으로 바꾼 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 F#71(128칸, 프레임표 F#103)의 프레임 9 는 두 팔을 든 뒷모습, 10·11 은 그 몸이 붉게 달아오르는 두 단계, 나머지는 주문의 빛이다.
신4 의 같은 번호 짝 CHR#207 은 구4 그림 그대로이고, 볼게이드가 두 팔을 든 신4 뒷모습은 COMMON#102(표 COMMON#107)의 프레임 18 이다.
  9       그 프레임
  10, 11  그 프레임에 구4 가 쓴 색 단계를 입힘(살과 옷을 따로, 어두운 데서 밝은 데로)
  나머지  구4 그림
신4 망토가 구4 의 두 열보다 넓어 <이름>.frames 에 프레임을 새로 적는다(뒤의 8칩 = 대신할 구4 프레임).
"""
import os
import struct
import numpy as np
from PIL import Image

NAME, SHEET, TABLE = 'BOLGADE_CAST', 'F#71', 'F#103'
BODY, BODY_TABLE, BODY_FRAME = 'COMMON#102', 'COMMON#107', 18
CAST = 9
# 구4 프레임 → (옷의 색 단계, 살의 색 단계), 어두운 것부터
BROWN, RED, ORANGE, TAN, SKIN = (109, 44, 0), (223, 77, 28), (255, 158, 60), (174, 109, 60), (239, 174, 109)
GLOW = {10: ((BROWN, RED), (BROWN, TAN, SKIN)),
        11: ((RED, ORANGE), (RED, SKIN, SKIN))}


def body(chips, table):
    im = np.zeros((64, 64, 4), np.uint8)
    for k, v in enumerate(struct.unpack_from('<16H', table, BODY_FRAME * 32)):
        if v < len(chips):
            y, x = (3 - k % 4) * 16, k // 4 * 16
            im[y:y + 16, x:x + 16] = chips[v]
    return im


def glow(im, ramps):
    out, on, c = im.copy(), im[..., 3] > 0, im[..., :3].astype(float)
    skin = on & (c[..., 0] > c[..., 1]) & (c[..., 0] - c[..., 2] > 50)
    light = c @ (.299, .587, .114)
    for part, ramp in ((on & ~skin, ramps[0]), (skin, ramps[1])):
        low, high = np.percentile(light[part], (10, 85))
        t = np.clip((light[part] - low) / (high - low), 0, 1) * (len(ramp) - 1)
        for k in range(3):
            out[part, k] = np.rint(np.interp(t, range(len(ramp)), [r[k] for r in ramp]))
    return out


def write(out, chips_of, old_np, old_rec, res4):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of(태그) = 신4 칩, old_np(태그) = 구4 칩 (n,16,16,4)."""
    man = body(chips_of(BODY), res4(BODY_TABLE))
    pictures = {CAST: man, **{f: glow(man, r) for f, r in GLOW.items()}}
    tiles, table, lines = list(old_np(SHEET)), old_rec(TABLE), []
    for f in range(len(table) // 8):
        old = [v - 1 & 0xffff for v in table[f * 8:f * 8 + 8]]
        if set(old) == {0xffff}:
            continue
        new = [0xffff] * 4 + old + [0xffff] * 4
        if f in pictures:
            for i in range(16):
                y, x = (3 - i % 4) * 16, i // 4 * 16
                chip = pictures[f][y:y + 16, x:x + 16]
                new[i] = len(tiles) if chip[..., 3].any() else 0xffff
                if new[i] != 0xffff:
                    tiles.append(chip)
        lines.append(' '.join('%04x' % v for v in new + old))
    sheet = Image.new('RGBA', (256, 16 * ((len(tiles) + 15) // 16)))
    for t, chip in enumerate(tiles):
        sheet.paste(Image.fromarray(chip, 'RGBA'), (t % 16 * 16, t // 16 * 16))
    sheet.save(os.path.join(out, NAME + '.png'))
    with open(os.path.join(out, NAME + '.frames'), 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    return [(NAME, (SHEET,))]
