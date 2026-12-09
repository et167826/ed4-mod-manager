"""구4 DATA13 읽기."""
import sys, os
sys.path.insert(0, r'D:/영웅전설 관련/도구/구4_도구')
from ed4lib import parse_archive, decomp_record
P = r'D:/영웅전설 관련/게임/백업/ED4_230725_원본_20261205/ED4/'
_a = {}
def rec(f, i):
    if f not in _a:
        _a[f] = parse_archive(P + f + '.DAT')
    x = _a[f][i]
    try:
        return decomp_record(x)
    except Exception:
        return x

sys.path.insert(0, r'D:/영웅전설 관련/도구/구4_도구')
from ed4_extract import tile_px, pal_brg
import numpy as np
from PIL import Image

def tiles(i, pal=None, trans=15):
    """레코드 i 의 128바이트 4플레인 타일 -> RGBA 배열 (n,16,16,4)."""
    d = rec('DATA13', i)
    pal = pal or pal_brg()
    P = np.array(list(pal[:48]), np.uint8).reshape(-1, 3)
    n = len(d) // 128
    out = np.zeros((n, 16, 16, 4), np.uint8)
    for k in range(n):
        px = np.frombuffer(tile_px(d, k * 128), np.uint8).reshape(16, 16)
        out[k, ..., :3] = P[np.minimum(px, 15)]
        out[k, ..., 3] = np.where(px == trans, 0, 255)
    return out

SLOT_W, SLOT_ROWS = 32, 6

def layout(i):
    """(grid bytes, sequences). 격자 = 32칸 x 6줄 x 20 프레임(u8 타일 번호, ff 빈칸), 0xF00 부터 3바이트 항목."""
    d = rec('DATA13', i)
    grid = d[:0xf00]
    seqs, cur = [], []
    for o in range(0xf00, len(d) - 2, 3):
        a, b, c = d[o], d[o + 1], d[o + 2]
        if a == 0xfe:
            seqs.append(cur); cur = []
        elif a == 0xff:
            cur.append(('cmd', b, c))
        else:
            cur.append((a, c, b - 256 if b & 0x80 else b))   # (frame, dur, dx)
    if cur:
        seqs.append(cur)
    return grid, seqs

def frame_img(grid, tl, slot):
    im = Image.new('RGBA', (SLOT_W * 16, SLOT_ROWS * 16), (0, 0, 0, 0))
    for r in range(SLOT_ROWS):
        for c in range(SLOT_W):
            v = grid[(slot * SLOT_ROWS + r) * SLOT_W + c]
            if v != 0xff and v < len(tl):
                im.alpha_composite(Image.fromarray(tl[v], 'RGBA'), (c * 16, r * 16))
    return im
