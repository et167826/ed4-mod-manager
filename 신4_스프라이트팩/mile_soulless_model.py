"""봉인의 땅(G#9)에서 혼이 빠진 마일: 신4 마일(COMMON#53)에 구4 의 빛 없는 눈과 얼굴의 푸른 그늘을 얹은 모델.

구4 G#173 은 평소 마일(DATA12#17)과 얼굴의 10~24픽셀만 다르다. 신4 는 이 시트를 다시 그리지 않았다(CHR#72 = 구4 그림).
그래서 두 구4 시트가 다른 픽셀을 신4 마일의 얼굴 자리로 옮긴다. 신4 의 정면 얼굴은 구4 보다 1픽셀 아래에 있다.
"""
import os
import numpy as np
from PIL import Image
from wakura_model import strip

NAME, SHEET = 'MILE_SOULLESS', 'G#173'
NORMAL, NEW = 'DATA12#17', 'COMMON#53'
EYE_TOP, EYE, LID = (41, 65, 82), (74, 98, 115), (8, 0, 16)  # 신4 마일 눈의 회색 두 단계, 속눈썹
SHADE = {(109, 190, 239): (131, 189, 222), (28, 109, 207): (57, 115, 180)}   # 푸른 그늘 (신4 색 단계)
# 방향마다 눈 칸 x, y0, y1 (짝수 프레임 기준, 홀수 프레임은 1픽셀 위), 그늘을 내릴 픽셀 수
EYES = {0: ((11, 17, 20),), 4: ((19, 17, 20),), 6: ((12, 18, 22), (18, 18, 22))}
GLINT = {0: (12, 16), 4: (20, 16)}                          # 눈 칸 밖의 빛나는 점
DOWN = {0: 0, 4: 0, 6: 1}


def write(out, chips_of, old_chips):
    """모델을 out 에 쓰고 [(이름, [구4 시트])]. chips_of(태그) = 신4 칩, old_chips(시트) = 구4 타일."""
    im = strip(chips_of(NEW))
    a, b = strip(old_chips(NORMAL)), strip(old_chips(SHEET))
    diff = (a != b).any(-1)
    for f in range(8):
        d, up = f // 2 * 2, f % 2
        if d not in EYES:
            continue
        fr = im[:, f * 32:f * 32 + 32]
        for y, x in zip(*np.nonzero(diff[:, f * 32:f * 32 + 32])):
            c = SHADE.get(tuple(int(v) for v in b[y, f * 32 + x, :3]))
            if c:
                fr[y + DOWN[d], x, :3] = c
        for x, y0, y1 in EYES[d]:
            fr[y0 - up:y1 - up, x:x + 2, :3] = EYE
            fr[y0 - up, x:x + 2, :3] = EYE_TOP
        if d in GLINT:
            x, y = GLINT[d]
            fr[y - up, x, :3] = LID
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w', newline='\n').close()
    return [(NAME, [SHEET])]
