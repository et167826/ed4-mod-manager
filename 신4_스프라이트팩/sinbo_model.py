"""카테드랄 제단(F#0)에 놓이는 여섯 신보(구4 시트 F#72)를 신4 그림으로 바꾼 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 F#72(16칸, 표 F#104)는 프레임 0~5 가 신보 하나씩(맨 아랫줄 두 칩)이다. 신4 의 같은 번호 짝 CHR#210 은 구4 그림 그대로이고, 새로 그린
신보는 CHR#520(표 CHR#519)의 프레임 0~5 에 있다. 신4 오브젝트 이름으로 0 카베사, 1 쿠엘포, 2 데레피에, 3 데레브라, 4 이스브라, 5 이스피에.
구4 는 이름이 없어 이렇게 짝지었다.
  4·5  어빈이 쓰러진 마차 장면(DATA12#323)에 떨어진 두 신보와 같은 그림 = 카베사·쿠엘포. 신4 의 그 장면(CHR#146)도 같은 자리에 0·1 을 그린다
  1·0·2·3  유령이 나열하라는 차례(카베사, 쿠엘포, 데레브라, 이스브라, 데레피에, 이스피에)를 놓인 자리(윗줄 왼쪽부터 4 5 1, 아랫줄 0 2 3)에 맞춤
모델 파일: SINBO.png(칩 번호 = 구4 타일 번호 그대로) + 빈 SINBO.frames(구4 프레임표대로 그림).
"""
import os
import struct
import numpy as np
from PIL import Image

NAME, SHEET = 'SINBO', 'F#72'
SOURCE, TABLE = 'CHR#520', 'CHR#519'
KINDS = (4, 3, 2, 5, 0, 1)       # 구4 프레임 0~5 → 신4 프레임


def write(out, chips_of, old_np, res4):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of(태그) = 신4 칩, old_np(태그) = 구4 칩 (n,16,16,4)."""
    chips, table, new = chips_of(SOURCE), res4(TABLE), old_np(SHEET).copy()
    for f, kind in enumerate(KINDS):
        cells = struct.unpack_from('<16H', table, kind * 32)
        for i, k in enumerate((4, 8)):                  # 가운데 두 열의 맨 아랫칸
            v = cells[k]
            new[f * 2 + i] = chips[v] if v < len(chips) else np.zeros((16, 16, 4), np.uint8)
    sheet = Image.new('RGBA', (256, 16 * ((len(new) + 15) // 16)))
    for t, chip in enumerate(new):
        sheet.paste(Image.fromarray(chip, 'RGBA'), (t % 16 * 16, t // 16 * 16))
    sheet.save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w').close()
    return [(NAME, (SHEET,))]
