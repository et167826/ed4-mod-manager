"""엔딩 브리작 선착장(G#83)에서 어빈이 미첼에게 에류시온을 건네는 신4 그림 여섯 장(CHR#749, 표 CHR#759 프레임 0~5).

신4 는 마주 선 두 사람을 64x64 한 장으로 그렸다. 왼쪽 반(미첼)은 COMMON#64, 오른쪽 반(어빈)은 COMMON#52 의 모델에
make_pack.py 가 pose 30~35 로 붙인다. 엔진은 lua/elysion_give.lua 가 정한 때에만 그린다.
ELYSION_GIVE.wav: 칼을 넘겨받을 때의 소리(SE.DAT 0xfc).
"""
import os
import struct
import wave
import numpy as np
from douglas_grapple_model import compose, cut      # noqa: F401  (cut 은 make_pack.py 가 부름)

SHEET, TABLE = 'CHR#749', 'CHR#759'
FIRST, COUNT = 30, 6
SOUND = 0xfc


class Half:
    """한 사람 몫. x0 = 신4 그림에서 그 사람이 있는 32열의 왼쪽 끝."""
    SHEET, TABLE = SHEET, TABLE
    cut = staticmethod(cut)

    def __init__(self, x0):
        self.x0 = x0

    def poses(self, chips, table):
        v = struct.unpack('<%dH' % (len(table) // 2), table)
        out = {}
        for f in range(COUNT):
            im = np.zeros((64, 64, 4), np.uint8)
            im[:, 16:48] = compose(chips, v[f * 16:f * 16 + 16])[:, self.x0:self.x0 + 32]
            out[FIRST + f] = im
        return out


MICHEL, ERVIN = Half(0), Half(32)


def write_sound(lib, out):
    d = open(os.path.join(lib, 'SE.DAT'), 'rb').read()
    at = struct.unpack_from('<I', d, 16 + 4 * SOUND)[0]
    assert d[at:at + 4] == b'PCM1'
    n = struct.unpack_from('<I', d, at + 8)[0]
    with wave.open(os.path.join(out, 'ELYSION_GIVE.wav'), 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(d[at + 12:at + 12 + n // 4 * 4])
