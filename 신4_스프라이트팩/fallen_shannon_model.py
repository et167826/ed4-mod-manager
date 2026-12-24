"""루티스 단도 장면 시트(구4 D#117 = 신4 CHR#150)에 섞인 쓰러진 섀넌을 신4 그림으로 채운 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

세타 근처 길의 마차 장면 DT20001(D#78)에서 마차 옆에 쓰러진 섀넌은 이 시트의 32x48 한 프레임(표 D#173 프레임 12)이다.
신4 CHR#150 은 이 여섯 칩만 구4 그림 그대로다. 같은 자세로 다시 그린 쓰러진 섀넌 CHR#99 프레임 0 의 칩으로 바꾼다.
모델 파일: LUTIS_KNIFE.png(CHR#150 칩, 여섯 칩만 바뀜) + LUTIS_KNIFE.frames(CHR#150 의 프레임 그대로).
"""
import os
import numpy as np
from PIL import Image

NAME = 'LUTIS_KNIFE'
SHEETS = ('D#117',)
CHIPS = ((0x37, 0), (0x38, 1), (0x3a, 2), (0x4d, 3), (0x4e, 4), (0x4f, 5))      # CHR#150 칩, CHR#99 칩


def write(out, chips_of, frames_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of('CHR#n') = 칩 (n,16,16,4), frames_of('CHR#n') = 16칩 프레임들."""
    chips, src = chips_of('CHR#150').copy(), chips_of('CHR#99')
    for a, b in CHIPS:
        chips[a] = src[b]
    im = np.zeros(((len(chips) + 15) // 16 * 16, 256, 4), np.uint8)
    for i, a in enumerate(chips):
        im[i // 16 * 16:i // 16 * 16 + 16, i % 16 * 16:i % 16 * 16 + 16] = a
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    with open(os.path.join(out, NAME + '.frames'), 'w', newline='\n') as f:
        f.writelines(' '.join('%04x' % v for v in fr) + '\n' for fr in frames_of('CHR#150'))
    return [(NAME, SHEETS)]
