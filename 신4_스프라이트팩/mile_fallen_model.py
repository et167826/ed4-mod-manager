"""쓰러진 마일이 고개를 들고 돌아보는 그림(구4 시트 G#140)을 신4 그림으로 채운 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 G#140(16칸) = 마지막 싸움 뒤 GT40000(G#10)에 쓰러진 마일, 프레임표 G#181:
  k 0 = 다리 조각(칩 5·2), k 1 = 눈 감고 누움(위 0·1, 가운데 3·4, 아래 6·7),
  k 2 = 머리를 조금 든 그림(0 → 8, 4 → 9), k 3 = 눈을 뜨고 돌아봄(0 → 10, 4 → 12, 1 → 11).
  스크립트: obj4 프레임 9 → 0xb(「둘가가··· 나를 데리러 왔다···」) → 9.
신4 CHR#149 는 칩 0~7 만 다시 그리고 머리 칩 8~12 는 구4 그림 그대로라 돌아보는 순간 머리만 구4가 된다.
여기서는 CHR#149 칩을 그대로 쓰되 8~12 를 신4 그림으로 짜 맞춘다:
  8 = 0, 9 = 4(머리 든 그림도 눈 감은 신4 머리), 11 = 1, 12 = 4,
  10 = 칩 0 에 신4 마일(COMMON#53) 정면 왼눈(그림 16~21줄, 10~15칸)을 90도 돌려 감은 눈 자리에 그린 것.
G#140 에만 쓴다(같은 CHR#149 를 쓰는 D#116 은 그대로).
모델 파일: <이름>.png(칩 32, 구4 타일 번호 그대로) + <이름>.frames(프레임 없음: 엔진이 구4 프레임을 칩 번호로 그림).
"""
import os
import numpy as np
from PIL import Image

NAME = 'MILE_FALLEN'
SHEETS = ('G#140',)
EYE_AT = (8, 12)          # 눈 조각을 그릴 칩 0 안의 왼쪽 위 (x, y) — 프레임 그림으로는 (8, 28)


def front(src):
    fig = np.zeros((48, 32, 4), np.uint8)
    for r in range(3):
        for c in range(2):
            fig[r * 16:r * 16 + 16, c * 16:c * 16 + 16] = src[r * 16 + 12 + c]
    return fig


def is_eye(p):
    r, g, b = (int(v) for v in p[:3])
    return p[3] > 0 and (b > r or r + g + b < 90)


def open_eye(chip, eye):
    out = chip.copy()
    e = np.rot90(eye, -1)
    ox, oy = EYE_AT
    for y in range(e.shape[0]):
        for x in range(e.shape[1]):
            if oy + y < 16 and ox + x < 16 and is_eye(e[y, x]):
                out[oy + y, ox + x] = e[y, x]
    return out


def write(out, chips_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of('태그') = 칩 (n,16,16,4)."""
    chips = chips_of('CHR#149').copy()
    eye = front(chips_of('COMMON#53'))[16:22, 10:16]
    chips[8], chips[9] = chips[0], chips[4]
    chips[10], chips[11], chips[12] = open_eye(chips[0], eye), chips[1], chips[4]
    n = len(chips)
    im = np.zeros((((n + 15) // 16) * 16, 256, 4), np.uint8)
    for i in range(n):
        im[(i // 16) * 16:(i // 16) * 16 + 16, (i % 16) * 16:(i % 16) * 16 + 16] = chips[i]
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w', newline='\n').close()
    return [(NAME, SHEETS)]
