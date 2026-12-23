"""시공간미궁(G#30~G#60)의 전송 무늬를 밟을 때 나오는 구슬·사라지는 어빈·빛줄기를 신4 그림으로 한 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.
구4 는 시트 DATA12#317 과 프레임표 DATA12#305 의 여덟 프레임(구슬 셋, 어빈 셋, 빛줄기 둘)을 쓴다. 신4 미궁(CV19005·19105·
19205)은 같은 차례의 여덟 프레임을 제 시트 CHR#109 와 프레임표 CHR#261 로 그린다.
구4 시트는 다른 곳에서는 구4 그림을 쓰므로(사용자_결정.tsv) 미궁의 오브젝트에만 건다.
모델 파일: <이름>.png = CHR#109 의 칩 그대로, <이름>.frames = 신4 프레임 16칩 + 그 프레임이 대신할 구4 가운데 두 열 8칩.
"""
import os
import struct

import numpy as np
from PIL import Image

NAME = 'MAZE_BEAM'
CHIPS, TABLE = 'CHR#109', 'CHR#261'
# 구4 프레임표 DATA12#305: 타일 번호 1 부터, 0 = 빈 칸 (왼쪽 열 아래→위, 오른쪽 열 아래→위)
OLD_FRAMES = """
00 18 16 00 00 19 17 00
00 1c 1a 00 00 1d 1b 00
00 20 1e 00 00 00 1f 00
05 03 01 00 06 04 02 00
0b 09 07 00 0c 0a 08 00
11 0f 0d 00 12 10 0e 00
13 13 13 13 14 14 14 14
00 00 00 00 15 15 15 15
"""
OBJECTS = tuple(('G#%d' % s, o) for s in range(30, 61) for o in range(1, 6))


def write(out, chips_of, res4):
    """모델을 out 에 쓰고 (이름, 오브젝트들)을 돌려줌. chips_of(태그) = 칩 (n,16,16,4)."""
    chips, table = chips_of(CHIPS), res4(TABLE)
    sheet = np.zeros(((len(chips) + 15) // 16 * 16, 256, 4), np.uint8)
    for k, c in enumerate(chips):
        sheet[k // 16 * 16:k // 16 * 16 + 16, k % 16 * 16:k % 16 * 16 + 16] = c
    Image.fromarray(sheet, 'RGBA').save(os.path.join(out, NAME + '.png'))
    with open(os.path.join(out, NAME + '.frames'), 'w', encoding='ascii') as f:
        for k, old in enumerate(OLD_FRAMES.split('\n')[1:-1]):
            new = struct.unpack_from('<16H', table, k * 32)
            of = [int(v, 16) - 1 & 0xffff for v in old.split()]
            f.write(' '.join('%04x' % v for v in list(new) + of) + '\n')
    return NAME, OBJECTS
