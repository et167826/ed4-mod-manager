"""쓰러진 마일 곁에서 내려다보는 어빈(구4 시트 G#154)을 신4 무릎 꿇은 어빈(CHR#688)으로 만든 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 G#154(16칸) = 마지막 싸움 뒤 GT40000(G#10)에서 어빈이 self_sprite 0xb10 으로 바꿔 입는 그림.
  프레임표 G#196 프레임 0 = 32x48: 위 줄 칩 (0, 1), 가운데 (2, 3), 아래 (4, 5).
신4 짝 CHR#230 은 구4 그림 그대로라 이 순간만 구4 어빈이 된다.
CHR#688(신4 어느 장면에도 놓이지 않은 어빈 동작 묶음, 칩 48 = 16 x 3줄)에서
고개 숙여 완전히 무릎 꿇은 그림(칩 13·14 / 29·30 / 45·46, 머리카락 끝이 왼쪽 칩 28·44 로 3픽셀 넘침)을 넣는다.
모델 파일: <이름>.png(칩 0~5 = 구4 타일 번호 그대로, 6·7 = 왼쪽으로 넘친 조각) +
  <이름>.frames 한 줄(가운데 두 열이 구4 G#196 프레임 0 과 같은 64x64 프레임, 왼쪽 열에 넘친 조각).
"""
import os
import numpy as np
from PIL import Image

NAME = 'ERVIN_KNEEL'
CHR = 688
SHEETS = ('G#154',)
SRC = ((13, 14), (29, 30), (45, 46))     # 신4 칩: 위·가운데·아래 줄 (왼쪽, 오른쪽)
DST = ((0, 1), (2, 3), (4, 5))           # 구4 G#154 칩
SPILL = ((28, 6), (44, 7))               # 왼쪽으로 넘친 칩 → 모델 칩 (가운데 줄, 아래 줄)
# 열마다 아래→위(r0 아래): 왼쪽 열 = 넘친 조각, 가운데 두 열 = 구4 G#196 프레임 0
FRAME = (7, 6, 0xffff, 0xffff, 4, 2, 0, 0xffff, 5, 3, 1, 0xffff, 0xffff, 0xffff, 0xffff, 0xffff)


def write(out, chips_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of(번호) = CHR 칩 (n,16,16,4)."""
    src = chips_of(CHR)
    chips = np.zeros((16, 16, 16, 4), np.uint8)
    for s, d in zip(SRC, DST):
        for a, b in zip(s, d):
            chips[b] = src[a]
    for a, b in SPILL:
        chips[b] = src[a]
    im = np.zeros((16, 256, 4), np.uint8)
    for i in range(16):
        im[:, i * 16:i * 16 + 16] = chips[i]
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    with open(os.path.join(out, NAME + '.frames'), 'w', newline='\n') as f:
        f.write(' '.join('%04x' % v for v in FRAME) + '\n')
    return [(NAME, SHEETS)]
