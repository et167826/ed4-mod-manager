"""도리아 교수(C#77)의 말에 당황하는 루티스의 자세 여덟: 신4 CHR#879, 표 CHR#909 프레임 1~8.

신4 는 어빈이 함께 가자고 할 때의 루티스(시나리오 86)에 쓴다. 프레임 1 = 눈 감은 옆모습,
2~4 = 가슴께에 손을 올리고 눈을 뜸, 5~8 = 이리저리 보는 눈.
make_pack.py 가 걷기 시트 COMMON#62 의 모델에 pose 31~38 로 붙인다. 엔진은 lua/leader.lua 가 정한 때에만 그린다.
"""
import struct
from douglas_grapple_model import compose, cut      # noqa: F401  (cut 은 make_pack.py 가 부름)

SHEET, TABLE = 'CHR#879', 'CHR#909'
FIRST = 30


def poses(chips, table):
    v = struct.unpack('<%dH' % (len(table) // 2), table)
    return {FIRST + f: compose(chips, v[f * 16:f * 16 + 16]) for f in range(1, 9)}
