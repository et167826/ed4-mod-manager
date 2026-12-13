"""키를 잡은 오스카(구4 시트 E#75)를 신4 오스카(CHR#39) 그림으로 만든 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 E#75 = 배를 몰 때 오스카 전용 16칸 시트, 프레임표 E#108 의 세 프레임으로 키를 돌린다
(배 타고 가는 장면 E#3·E#9). 신4 짝 CHR#108 은 구4 그림 그대로라 이 장면만 구4 모습이 된다.
  E#108 프레임 f(0..2) = 32x48: 머리 줄 칩 (0, 1) 공용, 가운데 줄 (2+4f, 3+4f), 아래 줄 (4+4f, 5+4f).
  구4 그림: 프레임 0 = 두 팔 내림, 1 = 왼팔(화면 왼쪽)을 가슴 앞으로 접음, 2 = 오른팔을 접음.
CHR#39 정면 그림(NPC 프레임 6 = 칩 12·13 / 28·29 / 44·45)에서 아래팔·손 조각을 잘라
90도 돌려 몸 앞에 붙여 접은 팔을 만든다. 팔은 그림 22줄부터라 머리 줄 칩은 세 프레임이 같다.
모델 파일: <이름>.png(칩 16, 구4 타일 번호 그대로) + <이름>.frames(프레임 없음: 엔진이 구4 프레임을 칩 번호로 그림).
"""
import os
import numpy as np
from PIL import Image

NAME = 'OSCAR_HELM'
CHR = 39
SHEETS = ('E#75',)
# 접을 팔: (자를 줄 y0:y1, 칸 x0:x1, 돌리는 방향 np.rot90 k, 붙일 왼쪽 x 또는 오른쪽 끝, 붙일 윗줄)
ARMS = {'L': (25, 32, 0, 7, -1), 'R': (25, 35, 24, 32, 1)}
TOP = 22


def front(src):
    fig = np.zeros((48, 32, 4), np.uint8)
    for r in range(3):
        for c in range(2):
            fig[r * 16:r * 16 + 16, c * 16:c * 16 + 16] = src[r * 16 + 12 + c]
    return fig


def fold(fig, side):
    y0, y1, x0, x1, k = ARMS[side]
    out = fig.copy()
    blk = fig[y0:y1, x0:x1].copy()
    out[y0:y1, x0:x1] = 0
    r = np.rot90(blk, k)                    # 손이 몸 쪽을 향하게
    h, w = r.shape[:2]
    X = 3 if side == 'L' else 29 - w
    m = r[..., 3] > 0
    out[TOP:TOP + h, X:X + w][m] = r[m]
    return out


def write(out, chips_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of(번호) = CHR 칩 (n,16,16,4)."""
    f0 = front(chips_of(CHR))
    figs = (f0, fold(f0, 'L'), fold(f0, 'R'))
    chips = np.zeros((16, 16, 16, 4), np.uint8)
    chips[0], chips[1] = f0[0:16, 0:16], f0[0:16, 16:32]
    for f, fig in enumerate(figs):
        for row, base in ((1, 2 + 4 * f), (2, 4 + 4 * f)):
            chips[base] = fig[row * 16:row * 16 + 16, 0:16]
            chips[base + 1] = fig[row * 16:row * 16 + 16, 16:32]
    im = np.zeros((16, 256, 4), np.uint8)
    for i in range(16):
        im[:, i * 16:i * 16 + 16] = chips[i]
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w', newline='\n').close()
    return [(NAME, SHEETS)]
