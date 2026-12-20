"""신보 반환식(E#29)에서 아이멜을 찌르는 매드람(구4 시트 E#98)을 신4 그림으로 짜 맞춘 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 E#98(32칸) = 오브젝트 22 '도'(왼쪽 두 열, 칼끝)와 21 '매드람 졸'(오른쪽 두 열, 등 보인 몸)을 나란히 놓은 그림.
프레임표 E#142 의 16바이트 한 줄 = 칼끝 + 몸 한 쌍, 네 쌍이 돌아가며 나온다(둘째·넷째는 1픽셀 낮음).
신4 짝 CHR#191 은 구4 그림 그대로라 이 장면만 구4 매드람이 된다.
  몸   = COMMON#37(칼 든 매드람) 걷기 뒷모습 프레임 3·2. 오른쪽 어깨의 붉은 것은 그 그림에 있는 칼.
  칼끝 = CHR#222 왼쪽으로 칼을 뻗은 프레임의 칼날만, 위아래를 뒤집어 몸 뒤에 둠.
모델 파일: <이름>.png(칩 번호 = 구4 타일 번호 그대로) + 빈 <이름>.frames(구4 프레임표대로 그림).
"""
import os
import struct
import numpy as np
from PIL import Image

NAME = 'MADRAM_STAB'
SHEETS = ('E#98',)
BODY, BODY_TABLE, BODY_FRAMES = 'COMMON#37', 'COMMON#70', (3, 2, 3, 2)
SWORD, SWORD_TABLE, SWORD_FRAME = 'CHR#222', 'CHR#394', 1
BLADE = (0, 41, 13, 46)          # 칼 뻗은 프레임(64x64) 안의 칼날 (손잡이 제외)
BLADE_AT = (23, 34)              # 칼끝 + 몸을 이은 64x64 그림에서 칼날 자리
# 쌍마다 쓰는 구4 타일: (칼끝, (몸 왼쪽 열 아래→위), (몸 오른쪽 열 아래→위))
TILES = ((0x10, (0x0c, 0x11, 0x01), (0x0d, 0x12, 0x02)),
         (0x13, (0x0e, 0x14, 0x04), (0x0f, 0x15, 0x05)),
         (0x16, (0x1c, 0x17, 0x07), (0x1d, 0x18, 0x08)),
         (0x19, (0x1e, 0x1a, 0x0a), (0x1f, 0x1b, 0x0b)))


def frame(chips, table, f):
    im = Image.new('RGBA', (64, 64))
    for k, v in enumerate(struct.unpack_from('<16H', table, f * 32)):
        if v < len(chips):
            im.paste(Image.fromarray(chips[v], 'RGBA'), (k // 4 * 16, (3 - k % 4) * 16))
    return im


def write(out, chips_of, res4):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of(태그) = 칩 (n,16,16,4)."""
    blade = frame(chips_of(SWORD), res4(SWORD_TABLE), SWORD_FRAME).crop(BLADE)
    blade = blade.transpose(Image.FLIP_TOP_BOTTOM)
    body_chips, body_table = chips_of(BODY), res4(BODY_TABLE)
    sheet = Image.new('RGBA', (256, 32))
    for i, (tip, left, right) in enumerate(TILES):
        im = Image.new('RGBA', (64, 64))
        im.alpha_composite(blade, (BLADE_AT[0], BLADE_AT[1] + i % 2))
        im.alpha_composite(frame(body_chips, body_table, BODY_FRAMES[i]).crop((16, 0, 48, 64)), (32, 0))
        cells = [(tip, 1, 1)] + [(t, 2, r) for r, t in enumerate(left)] + [(t, 3, r) for r, t in enumerate(right)]
        for t, c, r in cells:
            x, y = c * 16, (3 - r) * 16
            sheet.paste(im.crop((x, y, x + 16, y + 16)), (t % 16 * 16, t // 16 * 16))
    sheet.save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w').close()
    return [(NAME, SHEETS)]
