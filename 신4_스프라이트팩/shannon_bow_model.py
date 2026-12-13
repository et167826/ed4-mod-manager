"""엔딩 오두막에서 인사하는 섀넌(구4 시트 G#163)을 신4 섀넌 인사 그림(CHR#831)으로 만든 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 G#163(16칸) = 엔딩 EN01100(G#128)에서 섀넌이 obj_sprite 0x2718 로 바꿔 입는 그림.
  프레임표 G#207 프레임 24 = 선 모습: 위 줄 칩 (0, 1), 가운데 (4, 5), 아래 (8, 9).
  프레임 25 = 고개 숙인 모습: 위 (2, 3), 가운데 (6, 7), 아래 (10, 11).
신4 짝 CHR#236 은 구4 그림 그대로라 이 순간만 구4 섀넌이 된다.
CHR#831(신4 어느 장면에도 놓이지 않은 섀넌 인사 그림, 칩 12):
  선 모습 = 머리 0·1, 몸 2·3, 다리 6·7 / 고개 숙인 모습 = 머리 8·9, 몸 10·11, 다리 6·7.
모델 파일: <이름>.png(칩 번호 = 구4 타일 번호 그대로) + 빈 <이름>.frames(구4 프레임표대로 그림).
"""
import os
import numpy as np
from PIL import Image

NAME = 'SHANNON_BOW'
CHR = 831
SHEETS = ('G#163',)
# (신4 칩, 구4 칩)
PAIRS = ((0, 0), (1, 1), (2, 4), (3, 5), (6, 8), (7, 9),
         (8, 2), (9, 3), (10, 6), (11, 7), (6, 10), (7, 11))


def write(out, chips_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of(번호) = CHR 칩 (n,16,16,4)."""
    src = chips_of(CHR)
    chips = np.zeros((16, 16, 16, 4), np.uint8)
    for a, b in PAIRS:
        chips[b] = src[a]
    im = np.zeros((16, 256, 4), np.uint8)
    for i in range(16):
        im[:, i * 16:i * 16 + 16] = chips[i]
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w').close()
    return [(NAME, SHEETS)]
