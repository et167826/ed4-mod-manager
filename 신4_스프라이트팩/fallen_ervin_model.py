"""쓰러진 어빈(구4 DATA12#323)을 신4 그림(CHR#146)으로 만든 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 DATA12#323(16칸, 표 DATA12#311) = 세타 근처 길의 마차 장면(D#78~D#80)과 대계곡(J#93)에서 쓰러진 어빈.
  프레임 0 = 왼쪽 32x48, 1 = 오른쪽 16x48, 2 = 눈 뜬 왼쪽(D#78 에서 일어서기 직전), 3 = 바닥에 떨어진 신보.
신4 짝으로 잡히는 CHR#190 은 구4 그림 그대로다. 신4 의 같은 장면은 CHR#146(표 CHR#309 프레임 0)을 쓴다.
왼쪽 오브젝트가 신4 그림을 통째로 그리고 오른쪽은 빈 칩을 그린다. 자리는 구4 몸의 가운데와 바닥선에 맞춘다.
눈 뜬 그림은 신4 에 없어 구4 눈 여섯 픽셀을 신4 얼굴의 감은 눈 자리에 옮긴다.
신보(칩 8~b)는 CHR#146 의 같은 번호 칩.
모델 파일: ERVIN_FALLEN.png(칩 0~f = 구4 번호, 10 = 빈 칩, 그 뒤 = 쓰러진 그림) + ERVIN_FALLEN.frames.
"""
import struct
import numpy as np
from sick_lutis_model import frame_line, save

NAME = 'ERVIN_FALLEN'
SHEETS = ('DATA12#323',)
TABLE = 'DATA12#311'
NONE = 0xffff
SHIFT = (18, -6)                # 신4 64x64 그림을 옮기는 거리
GEM = range(8, 12)              # 신보 칩
BLACK, BLUE = (0, 0, 0), (16, 98, 205)
EYE = ((29, 42, BLACK), (30, 42, BLACK), (29, 43, BLUE), (30, 43, BLACK), (31, 43, BLACK), (31, 44, BLACK))


def picture(chips, columns):
    """신4 프레임을 SHIFT 만큼 옮긴 64x64."""
    im = np.zeros((64, 64, 4), np.uint8)
    for i, v in enumerate(columns):
        if v != NONE:
            c, r = i // 4, i % 4
            im[(3 - r) * 16:(4 - r) * 16, c * 16:c * 16 + 16] = chips[v]
    y, x = np.nonzero(im[..., 3])
    out = np.zeros_like(im)
    out[y + SHIFT[1], x + SHIFT[0]] = im[y, x]
    return out


def write(out, chips_of, res_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of('CHR#n') = 칩 (n,16,16,4), res_of('CHR#n') = 바이트."""
    src = chips_of('CHR#146')
    asleep = picture(src, struct.unpack('<16H', res_of('CHR#309')[:32]))
    awake = asleep.copy()
    for x, y, rgb in EYE:
        awake[y, x] = rgb + (255,)
    blank = np.zeros((16, 16, 4), np.uint8)
    chips = [src[i] if i in GEM else blank for i in range(16)] + [blank]

    def columns(im, base=None):
        """열마다 아래→위 칩 번호. base = (그림, 그 번호): 같은 칸은 그 번호를 다시 씀."""
        cols = []
        for c in range(4):
            col = []
            for r in range(4):
                box = np.s_[48 - r * 16:64 - r * 16, c * 16:c * 16 + 16]
                if base and (im[box] == base[0][box]).all():
                    col.append(base[1][c][r])
                elif im[box][..., 3].any():
                    col.append(len(chips))
                    chips.append(im[box])
                else:
                    col.append(NONE)
            cols.append(col)
        return cols

    closed = columns(asleep)
    opened = columns(awake, (asleep, closed))
    none = [NONE] * 4
    save(out, NAME, chips, [
        frame_line(closed, TABLE, 0),
        frame_line([none, [16] + none[1:], none, none], TABLE, 1),
        frame_line(opened, TABLE, 2)])
    return [(NAME, SHEETS)]
