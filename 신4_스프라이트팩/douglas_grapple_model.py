"""트라스와 맞붙은 더글라스(C#49)의 자세 둘: 신4 "격투 더글라스"(CHR#460, 표 CHR#461 프레임 2·3)를 혼자 서게 다듬은 것.

make_pack.py 가 걷기 시트 COMMON#59 의 모델에 pose 24·25 로 붙인다.

신4 는 맞붙은 어빈과 더글라스를 한 그림으로 그려 가운데에서 세로로 잘랐다. 그래서 더글라스 쪽에 어빈의
머리카락이 남고, 1픽셀 왼쪽으로 간 프레임 3 의 코와 손은 어빈 쪽(프레임 7 의 오른쪽 끝 열)에 들어 있다.
  - 머리 앞의 갈색(어빈 머리카락)을 지우고, 머리 안쪽 것은 더글라스 머리 색으로 메움
  - 프레임 3 에 어빈 쪽으로 넘어간 한 줄을 되돌림
  - 어빈 손과 맞닿아 윤곽이 없던 손끝에 윤곽선을 그림
"""
import struct
import numpy as np

SHEET, TABLE = 'CHR#460', 'CHR#461'
FRAMES = {24: 2, 25: 3}                         # 자세 번호 -> 표의 프레임
ERVIN = 7                                       # 프레임 3 과 맞붙은 어빈
HAIR_EDGE, HAIR = (16, 32, 49), (32, 32, 139)
BROWN, DARK = (98, 41, 0), (32, 8, 0)


def compose(chips, fr):
    im = np.zeros((64, 64, 4), np.uint8)
    for i, k in enumerate(fr):
        if k != 0xffff:
            x, y = i // 4 * 16, (3 - i % 4) * 16
            im[y:y + 16, x:x + 16] = chips[k]
    return im


def poses(chips, table):
    """{자세 번호: 64x64 그림}. chips = SHEET 의 칩, table = TABLE 의 내용."""
    v = struct.unpack('<%dH' % (len(table) // 2), table)
    frame = lambda f: compose(chips, v[f * 16:f * 16 + 16])
    out = {}
    for n, f in FRAMES.items():
        im = frame(f)
        left = 17 if n == 24 else 16            # 머리 앞 윤곽이 있는 열
        im[22:32, :left] = 0
        im[23:26, left] = HAIR_EDGE + (255,)
        im[24, left + 1] = HAIR + (255,)
        if n == 25:
            im[35:42, 15] = frame(ERVIN)[35:42, 47]
        for y, c in ((37, BROWN), (38, BROWN), (39, DARK)):
            im[y, left - 2] = c + (255,)
        out[n] = im
    return out


def cut(im):
    """64x64 그림 → (칩들, 프레임 16칸의 칩 번호 또는 None)."""
    chips, fr = [], []
    for i in range(16):
        x, y = i // 4 * 16, (3 - i % 4) * 16
        c = im[y:y + 16, x:x + 16]
        fr.append(len(chips) if c[..., 3].any() else None)
        if fr[-1] is not None:
            chips.append(c)
    return chips, fr
