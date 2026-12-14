"""발크드 여관 침대에 누운 루티스(구4 시트 E#91)를 신4 그림으로 짜 맞춘 Lantern 팩 모델.

사용: python -X utf8 bed_lutis_model.py <신4 LIB 폴더> <출력 폴더> [미리보기.png]   (팩에는 make_pack.py 가 write() 로 넣음)

구4 E#91(16칸) = ET02201(E#27) 가운데 방 침대에 누운 루티스, 프레임표 E#133 = 32x64 세 프레임:
  위 줄 칩 (0,1)·(0,1)·(2,3), 둘째 줄 (4,5)·(12,13)·(6,7), 셋째 (8,9), 넷째 (10,11)
  프레임 0 = 눈 감음, 1 = 눈 감고 입 벌림, 2 = 눈 뜸. 침대째 그린 그림이라 맵에는 그 자리에 침대가 없다.
신4 짝 CHR#181 은 구4 그림 그대로다.
신4 는 눈 감은 루티스(CHR#468, 표 CHR#469: 프레임 0 눈 감음, 1 눈 뜸, 32x48)를 맵 침대 위에 얹는다.
여기서는 같은 맵(신4 타일셋 27, 발크드 여관 옆방 침대 칸 타일)의 침대 32x64 를 깔고, 그 위에 CHR#468 을 맨 위에 맞춰
얹은 뒤, 침대 아래 절반(이불 두 줄)을 다시 덮는다. 구4 프레임 0·1 은 눈 감은 그림, 2 는 눈 뜬 그림.
모델 파일: <이름>.png(칩 16, 구4 타일 번호 그대로) + <이름>.frames(프레임 없음: 엔진이 구4 프레임을 칩 번호로 그림).
"""
import os
import struct
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), '신4_맵팩'))
import numpy as np
from PIL import Image

NAME = 'LUTIS_BED'
SHEETS = ('E#91',)
CHR, TABLE = 468, 469
TILESET = 27
BED = ((0x8c, 0x8d), (0x9c, 0x9d), (0xac, 0xad), (0xbc, 0xbd))   # 머리판, 베개, 이불 위, 이불 아래 (왼쪽, 오른쪽)
COVER = 2                       # 이 줄부터 침대 그림이 루티스를 덮음
# 구4 칩 번호: 줄마다 (왼쪽, 오른쪽), 신4 프레임
ROWS = (((0, 1), 0), ((2, 3), 1),              # 위 줄
        ((4, 5), 0), ((12, 13), 0), ((6, 7), 1),  # 둘째 줄
        ((8, 9), 0), ((10, 11), 0))            # 셋째·넷째 줄
ROW_OF = {0: 0, 2: 0, 4: 1, 12: 1, 6: 1, 8: 2, 10: 3}


def figure(chips, table, k):
    """CHR#468 프레임 k 의 가운데 32x48."""
    v = struct.unpack('<%dH' % (len(table) // 2), table)[k * 16:k * 16 + 16]
    im = np.zeros((64, 64, 4), np.uint8)
    for i, x in enumerate(v):
        if x != 0xffff:
            c, r = i // 4, i % 4
            im[(3 - r) * 16:(4 - r) * 16, c * 16:c * 16 + 16] = chips[x]
    assert not im[:16].any() and not im[:, :16].any() and not im[:, 48:].any(), 'CHR#468 이 32x48 밖으로 나감'
    return im[16:64, 16:48]


def over(dst, src):
    a = src[..., 3:4].astype(np.float32) / 255
    out = dst.copy()
    out[..., :3] = (src[..., :3] * a + dst[..., :3] * (1 - a)).astype(np.uint8)
    out[..., 3] = np.maximum(dst[..., 3], src[..., 3])
    return out


def bed_picture(lib):
    from make_map_pack import New
    tiles = New(lib).tiles(TILESET)
    bed = np.zeros((64, 32, 4), np.uint8)
    for r, pair in enumerate(BED):
        for c, t in enumerate(pair):
            bed[r * 16:r * 16 + 16, c * 16:c * 16 + 16] = tiles[t]
    return bed


def build(lib, chips_of, res_of):
    bed = bed_picture(lib)
    ch, tab = chips_of('CHR#%d' % CHR), res_of('CHR#%d' % TABLE)
    pics = []
    for k in (0, 1):
        p = bed.copy()
        p[:48] = over(p[:48], figure(ch, tab, k))
        p[COVER * 16:] = bed[COVER * 16:]
        pics.append(p)
    chips = np.zeros((16, 16, 16, 4), np.uint8)
    for (a, b), k in ROWS:
        r = ROW_OF[a]
        chips[a] = pics[k][r * 16:r * 16 + 16, 0:16]
        chips[b] = pics[k][r * 16:r * 16 + 16, 16:32]
    return chips


def write(lib, out, chips_of, res_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of('CHR#n') = 칩 (n,16,16,4), res_of('CHR#n') = 바이트."""
    chips = build(lib, chips_of, res_of)
    im = np.zeros((16, 256, 4), np.uint8)
    for i in range(16):
        im[:, i * 16:i * 16 + 16] = chips[i]
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w', newline='\n').close()
    return [(NAME, SHEETS)]


def preview(chips):
    """구4 프레임 세 개를 E#133 칩 배치대로 (세로 4줄)."""
    seq = (((0, 1), (4, 5)), ((0, 1), (12, 13)), ((2, 3), (6, 7)))
    o = Image.new('RGBA', (3 * 40 + 4, 72), (120, 30, 30, 255))
    for j, (top, mid) in enumerate(seq):
        for r, pr in enumerate((top, mid, (8, 9), (10, 11))):
            for c in range(2):
                o.alpha_composite(Image.fromarray(chips[pr[c]], 'RGBA'), (j * 40 + 4 + c * 16, 4 + r * 16))
    return o.resize((o.width * 4, o.height * 4), Image.NEAREST)


if __name__ == '__main__':
    lib, out = sys.argv[1:3]
    from make_map_pack import New
    from sick_lutis_model import chips_np
    new = New(lib)
    res_of = lambda t: new.entry('CHR.DAT', int(t.split('#')[1]))
    chips_of = lambda t: chips_np(res_of(t))
    os.makedirs(out, exist_ok=True)
    chips = build(lib, chips_of, res_of)
    write(lib, out, chips_of, res_of)
    if len(sys.argv) > 3:
        preview(chips).save(sys.argv[3])
    print(NAME, ' '.join(SHEETS))
