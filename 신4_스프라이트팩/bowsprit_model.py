"""배 뱃머리 앞 긴 돛대(제1사장)를 신4 배 그림으로 만든 Lantern 팩 모델 셋.

사용: python -X utf8 bowsprit_model.py <신4 LIB 폴더> <출력 폴더>   (팩에는 make_pack.py 가 write() 로 넣음)

구4 는 이 돛대를 스프라이트로 그린다(뱃머리 위 D#130 = F#68 = G#146, 아래 D#131 = F#69 = G#147). 신4 의 같은 시트
CHR#199·200 은 구4 색 그대로인 옛 그림이고, 다시 그린 돛대는 맵 배치 384(위, 타일셋 389)·385(위, 타일셋 390)·391(아래, 타일셋 36)에 있다.
389 는 프라네토스호, 390 은 정기선·라다의 배로, 돛대 밑동 양옆 선체 조각의 색이 다르다.
모두 칸과 길이가 꼭 같아 맵 조각을 칩 번호 자리에 옮긴다.
  칩 0~1f = 돛대 32x256 (네 프레임 x 32x64), 20·21 = 건널판(신4 정기선 타일셋 390 의 타일 272·273)
  뱃머리 아래의 위쪽 네 칸은 양옆이 밧줄: 배 그림의 밧줄과 이어지게 CHR#200 의 밧줄을 두고 돛대 폭만 신4 그림으로.
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), '신4_맵팩'))
import numpy as np
from PIL import Image

# 모델 이름, 신4 시트, (배치, 타일셋, 돛대가 시작하는 줄), 쓰는 구4 시트
MODELS = (('BOWSPRIT_UP', 199, (384, 389, 2), ('F#68', 'G#146')),
          ('BOWSPRIT_UP_LINER', 199, (385, 390, 2), ('D#130',)),
          ('BOWSPRIT_DOWN', 200, (391, 36, 59), ('D#131', 'F#69', 'G#147')))
COL = 47                  # 세 배치 모두 돛대 왼쪽 칸
ROPE_ROWS = 4             # BOWSPRIT_DOWN: 밧줄이 있는 칸 줄 수
PLANK = (390, 272)        # 건널판 왼쪽 칸(오른쪽은 다음 번호)
MAST = slice(8, 24)       # 그 줄들에서 돛대가 차지하는 가로 픽셀


def write(lib, out, chips_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]을 돌려줌. chips_of(번호) = CHR 칩 (n,16,16,4)."""
    from make_map_pack import New
    new = New(lib)
    done = []
    for name, chr_no, (lay, ts, row), sheets in MODELS:
        chips = chips_of(chr_no).copy()
        a, tiles = new.layout(lay), new.tiles(ts)
        for r in range(16):
            # 프레임 f = 칸 줄 4개: 칩 4f, 4f+16, 4f+2, 4f+18 (오른쪽 칸은 +1)
            k = r // 4 * 4 + r % 4 // 2 * 2 + r % 2 * 16
            cells = a[row + r, COL:COL + 2]
            pic = np.zeros((16, 32, 4), np.uint8)
            for c, v in enumerate(cells):
                top, main = v[6] | v[7] << 8, v[4] | v[5] << 8
                pic[:, c * 16:c * 16 + 16] = tiles[main if top == 0xffff else top]
            if name == 'BOWSPRIT_DOWN' and r < ROPE_ROWS:
                old = np.concatenate([chips[k], chips[k + 1]], 1)
                old[:, MAST] = pic[:, MAST]
                pic = old
            chips[k], chips[k + 1] = pic[:, :16], pic[:, 16:]
        chips[0x20], chips[0x21] = new.tiles(PLANK[0])[PLANK[1]:PLANK[1] + 2]
        n = len(chips)
        im = np.zeros((16 * ((n + 15) // 16), 256, 4), np.uint8)
        for i in range(n):
            im[i // 16 * 16:i // 16 * 16 + 16, i % 16 * 16:i % 16 * 16 + 16] = chips[i]
        Image.fromarray(im, 'RGBA').save(os.path.join(out, name + '.png'))
        open(os.path.join(out, name + '.frames'), 'w', newline='\n').close()
        done.append((name, sheets))
    return done


if __name__ == '__main__':
    import ed4dec
    lib, out = sys.argv[1:3]
    d = open(os.path.join(lib, 'CHR.DAT'), 'rb').read()
    offs = struct.unpack_from('<%dI' % (struct.unpack_from('<I', d, 8)[0] + 1), d, 16)

    def chips_of(i):
        b = ed4dec.entry(d, offs[i])
        raw = np.frombuffer(b[:len(b) // 832 * 832], np.uint8).reshape(-1, 832)
        a = raw[:, :576].copy().view('<u2').reshape(-1, 16, 18)
        px = a[:, :, 2:].astype(np.int32)
        t = np.zeros((len(raw), 16, 16, 4), np.uint8)
        for c, s in enumerate((10, 5, 0)):
            t[..., c] = ((px >> s) & 31) * 255 // 31
        t[..., 3] = np.where((a[:, :, :1] >> (15 - np.arange(16))) & 1, 0, raw[:, 576:].reshape(-1, 16, 16))
        return t

    os.makedirs(out, exist_ok=True)
    for m in write(lib, out, chips_of):
        print(*m)
