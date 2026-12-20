"""지지키동굴에 광부 차림으로 케이트를 찾으러 온 영(J#53 obj17)의 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4는 이 장면에서 영에게 공용 광부 시트(DATA12#295)를 입힌다. 신4 광부(CHR#62)는 안전모 밑 머리가 청회색이라
평소의 영(DATA12#284 → CHR#39, 갈색 머리에 초록 눈)과 달라 보인다. CHR#62 의 머리카락과 눈만 CHR#39 의 색으로 바꾼다.
청회색은 바지·소매에도 쓰이므로 프레임마다 머리카락이 있는 칸 안에서만 바꾼다.
모델 파일: <이름>.png(칩 48, 구4 타일 번호 그대로) + 빈 <이름>.frames(구4 프레임표대로 그림).
"""
import os
import numpy as np
from PIL import Image

NAME = 'YOUNG_MINER'
CHR = 62
OBJECTS = (('J#53', 17),)
# CHR#62 머리 색 → CHR#39 머리 색 (어두운 것부터)
HAIR = {(0, 0, 16): (32, 0, 0), (0, 32, 49): (65, 0, 0), (32, 65, 82): (98, 32, 0),
        (65, 98, 115): (139, 65, 16), (98, 131, 148): (172, 98, 49)}
# CHR#62 눈 색(파랑) → CHR#39 눈 색(초록, 빛나는 점은 옅은 하늘색). 빛나는 점의 색은 소매에도 있어 눈높이에서만 바꾼다.
EYE = {(98, 189, 238): (164, 222, 255), (16, 98, 205): (49, 156, 82), (41, 65, 82): (0, 57, 0)}
EYE_ROWS = (17, 20)                # 짝수 프레임 기준
# 프레임 0·2·4·6(왼쪽, 뒤, 오른쪽, 앞)의 머리카락 칸 x0, x1, y1. 홀수 프레임은 1픽셀 위.
BOX = ((13, 32, 24), (6, 27, 27), (0, 17, 25), (0, 32, 21))


def write(out, chips_of):
    """모델을 out 에 쓰고 (이름, [(장면, 오브젝트)])를 돌려줌. chips_of(번호) = CHR 칩 (n,16,16,4)."""
    src = chips_of(CHR)
    im = np.zeros((48, 256, 4), np.uint8)
    for i in range(48):
        y, x = i // 16 * 16, i % 16 * 16
        im[y:y + 16, x:x + 16] = src[i]
    old = im.copy()
    for f in range(8):
        x0, x1, y1 = BOX[f // 2]
        hair = np.s_[:y1 - f % 2, f * 32 + x0:f * 32 + x1]
        eye = np.s_[EYE_ROWS[0] - f % 2:EYE_ROWS[1] - f % 2, f * 32:f * 32 + 32]
        for part, colors in ((hair, HAIR), (eye, EYE)):
            for a, b in colors.items():
                hit = (old[part][..., :3] == a).all(-1) & (old[part][..., 3] > 0)
                im[part][hit, :3] = b
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w', newline='\n').close()
    return NAME, OBJECTS
