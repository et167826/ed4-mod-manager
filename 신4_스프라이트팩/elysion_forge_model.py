"""카테드랄(F#0) 에류시온 조합에 쓰는 신4 제작 장면(시나리오 171, TN3101Y)의 그림과 효과음.

팩에는 make_pack.py 가 write() 로 넣음. 시트를 대신하는 모델이 아니라 엔진의 lua/elysion_forge.lua 가 화면에 얹는 그림이라
sprites.tsv 에는 줄이 없다.

ELYSION_FORGE.png: 64x64 프레임, 한 줄에 16개.
  0~5    신보 여섯(카베사·쿠엘포·데레피에·데레브라·이스브라·이스피에)  CHR#520, 표 CHR#519 의 프레임 0~5
  6, 7   신보 뒤의 빛무리, 검 모양의 흰 빛                              같은 시트, 프레임 56, 57
  16~47  빛살 8장씩 네 조각(왼쪽 위, 오른쪽 위, 왼쪽 아래, 오른쪽 아래)  CHR#648, 표 CHR#698
ELYSION_FORGE_1~3.wav: 신보가 빛날 때(SE.DAT 0x13c), 빛살(0xd5), 흰 화면(0x13d)
"""
import os
import struct
import wave
import numpy as np
from PIL import Image

NAME = 'ELYSION_FORGE'
FRAMES = [(520, 519, f, f) for f in range(6)] + [(520, 519, 56, 6), (520, 519, 57, 7)] + \
         [(648, 698, f, 16 + f) for f in range(32)]          # 시트, 표, 프레임, 놓을 자리
SOUNDS = (0x13c, 0xd5, 0x13d)


def frame(chips, table, f):
    im = np.zeros((64, 64, 4), np.uint8)
    for k, v in enumerate(struct.unpack_from('<16H', table, f * 32)):
        if v < len(chips):
            y, x = (3 - k % 4) * 16, k // 4 * 16
            im[y:y + 16, x:x + 16] = chips[v]
    return im


def write(lib, out, chips_of, res4):
    chips = {s: chips_of('CHR#%d' % s) for s in {f[0] for f in FRAMES}}
    tables = {t: res4('CHR#%d' % t) for t in {f[1] for f in FRAMES}}
    sheet = np.zeros((3 * 64, 16 * 64, 4), np.uint8)
    for s, t, f, at in FRAMES:
        y, x = at // 16 * 64, at % 16 * 64
        sheet[y:y + 64, x:x + 64] = frame(chips[s], tables[t], f)
    Image.fromarray(sheet, 'RGBA').save(os.path.join(out, NAME + '.png'))
    # SE.DAT: 앞 8바이트 뒤에 u32 개수, 0x10 부터 자리. 소리 = 'PCM1', u32, u32 길이, 22050Hz 16비트 스테레오
    d = open(os.path.join(lib, 'SE.DAT'), 'rb').read()
    for k, i in enumerate(SOUNDS):
        at = struct.unpack_from('<I', d, 16 + 4 * i)[0]
        assert d[at:at + 4] == b'PCM1'
        n = struct.unpack_from('<I', d, at + 8)[0]
        with wave.open(os.path.join(out, '%s_%d.wav' % (NAME, k + 1)), 'wb') as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(d[at + 12:at + 12 + n // 4 * 4])
