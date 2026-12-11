"""네 정령 신전의 이동대(오르내리는 발판)에 탄 어빈을 신4 그림으로 만든 Lantern 팩 모델 넷.

팩에는 make_pack.py 가 write() 로 넣음.

구4 는 발판에 탄 어빈(앞·뒤)과 발판 밑면을 신전마다 봉인 문과 같은 시트 왼쪽 네 열에 둔다. 신4 의 같은 시트
(CHR#162·164·166)는 이 어빈이 옛 그림 그대로이고, 신4 신전 장면(TN02005 등)은 다시 그린 CHR#434 를 쓴다.
  CHR#434 = 신전마다 네 열(스코티아·네프티스·이둔·잘 순서): 줄 0~3 = 앞모습 32x64·뒷모습 32x64, 줄 4 앞 두 칩 = 밑면
칩 번호 배치가 구4 시트와 같아 그 신전의 네 열을 0~3 열로 옮긴다. 봉인 문을 비롯한 나머지 칩은 구4 타일로 그린다(old 줄).
"""
import os
import numpy as np
from PIL import Image

CHR = 434
# 모델 이름, CHR#434 에서의 신전 순서, 구4 시트
MODELS = (('LIFT_SCOTIA', 0, 'E#89'), ('LIFT_NEPTIS', 1, 'A#89'), ('LIFT_IDUN', 2, 'B#76'), ('LIFT_ZALL', 3, 'F#64'))
CHIPS = [r * 16 + c for r in range(4) for c in range(4)] + [0x40, 0x41]


def write(out, chips_of):
    """네 모델을 out 에 쓰고 [(이름, 시트들)]을 돌려줌. chips_of(번호) = CHR 칩 (n,16,16,4)."""
    src = chips_of(CHR)
    done = []
    for name, k, sheet in MODELS:
        im = np.zeros((16 * 5, 256, 4), np.uint8)
        for t in CHIPS:
            r, c = t >> 4, t & 15
            im[r * 16:r * 16 + 16, c * 16:c * 16 + 16] = src[t + k * 4]
        Image.fromarray(im, 'RGBA').save(os.path.join(out, name + '.png'))
        with open(os.path.join(out, name + '.frames'), 'w', newline='\n') as f:
            f.write('old ' + ' '.join('%04x' % t for t in range(0x50) if t not in CHIPS) + '\n')
        done.append((name, (sheet,)))
    return done
