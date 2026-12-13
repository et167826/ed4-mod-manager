"""타오제(J#152 obj1, J#161 obj7)를 신4 앉은 신선 그림(CHR#178)으로 만든 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 타오제는 승려 시트(DATA12#292: 파란 둥근 모자, 긴 수염)를 쓰고 J#161 에서 걷는다(anim7 run_x·run_y).
CHR#178 은 신4가 이 모습을 책상다리로 앉은 신선으로 다시 그린 것으로, 신4 어느 장면에도 놓이지 않았다.
  CHR#178 칩 32개 = 방향 넷(왼쪽·뒤·오른쪽·앞)마다 32x48: 머리 위 (2i, 2i+1), 머리 아래 (16+2i, 17+2i), 몸 (8+2i, 9+2i).
  걷는 그림이 없으므로 구4 NPC 프레임(DATA12#263, 프레임 f = 타일 r*16 + 2f + c, r 0..2 위→아래)에 맞춰
  짝수 프레임(서 있기) = 앉은 그림, 홀수 프레임(걷기 한 발) = 같은 그림을 LIFT 픽셀 올린 것.
  걸으면 두 프레임이 번갈아 나와 앉은 채 둥둥 떠서 움직인다. 구4 방향 순서: 0·1 왼쪽, 2·3 뒤, 4·5 오른쪽, 6·7 앞.
모델 파일: <이름>.png(칩 48, 구4 타일 번호 그대로) + <이름>.frames(프레임 없음: 엔진이 구4 프레임을 칩 번호로 그림).
"""
import os
import numpy as np
from PIL import Image

NAME = 'TAOJE_FLOAT'
CHR = 178
OBJECTS = (('J#152', 1), ('J#161', 7))
LIFT = 2
DIRS = (0, 1, 2, 3)          # 구4 방향 d(0 왼쪽, 1 뒤, 2 오른쪽, 3 앞) → CHR#178 그림 번호


def figure(src, i):
    fig = np.zeros((48, 32, 4), np.uint8)
    for ci, x, y in ((2 * i, 0, 0), (2 * i + 1, 16, 0), (16 + 2 * i, 0, 16), (17 + 2 * i, 16, 16),
                     (8 + 2 * i, 0, 32), (9 + 2 * i, 16, 32)):
        fig[y:y + 16, x:x + 16] = src[ci]
    return fig


def write(out, chips_of):
    """모델을 out 에 쓰고 (이름, [(장면, 오브젝트)])를 돌려줌. chips_of(번호) = CHR 칩 (n,16,16,4)."""
    src = chips_of(CHR)
    im = np.zeros((48, 256, 4), np.uint8)          # 칩 0..47 = 3줄 x 16
    for d, i in enumerate(DIRS):
        fig = figure(src, i)
        up = np.zeros_like(fig)
        up[:48 - LIFT] = fig[LIFT:]
        for k, pic in ((0, fig), (1, up)):
            f = 2 * d + k
            im[:, f * 32:f * 32 + 32] = pic
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w', newline='\n').close()
    return NAME, OBJECTS
