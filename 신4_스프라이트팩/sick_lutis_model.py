"""병들어 초록으로 변하며 쓰러지는 루티스(D#119 = E#88)를 신4 무릎 꿇기 그림으로 만든 Lantern 팩 모델.

사용: python -X utf8 sick_lutis_model.py <출력 폴더> [미리보기.png]   (팩에는 make_pack.py 가 write() 로 넣음)

신4는 이 시트를 다시 그리지 않았다(CHR#151 = 구4 그림). 구4 모드(구4_도구/sick_lutis.py, 루티스_신4모습 0.2.6)와
같은 자리에 같은 그림을 넣되, 16색으로 줄이지 않고 신4 색 그대로 쓴다.
  프레임(시트 안 타일 번호)  주황 A 128,129/112,113/96,97   주황 B 130,131/114,115/96,97
                             머리 초록 132,133/116,117/104,105   다리만 주황 134,135/120,121/104,105
                             초록 1 136,137/120,121/104,105     초록 2 138,139/122,123/106,107
  1~5 = 신4 루티스(COMMON#82, 표 COMMON#95) 프레임 15 무릎 꿇기(구4 모드의 'A8' = 빈 프레임을 뺀 9번째), 초록은 단계별(주황·주황·머리·머리+몸·전부),
  2 = 몸·다리 음영 경계 8픽셀만 바꿈(구4 원래 1·2번 차이와 같은 크기), 6 = 전부 초록 좌우 반전.
  나머지 타일(팔 벌린 루티스, 쓰러짐, 독 효과)은 구4 그림을 구4 색 그대로.
초록: 픽셀마다 가장 가까운 구4 색 i 를 찾아 구4 주황판→초록판 변환표 GREEN[i] = j 로 바꿀 색이면
      신4 색 + (구4 색 j − 구4 색 i). 신4의 잔 음영은 남고 색만 초록 쪽으로 옮는다.
모델 파일: <이름>.png(칩 144) + <이름>.frames(프레임 없음: 엔진이 구4 프레임을 칩 번호로 그림).
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import numpy as np
from PIL import Image
from common import old_rec, ent4, PAL as PAL_BYTES
from ed4_extract import tile_px

NAME = 'LUTIS_SICK'
SHEET = 'D#119'
SHEETS = ('D#119', 'E#88')   # E#88 = D#119 바이트 그대로 (발크드 E#29)
CHIP = 832
KNEEL = 15         # COMMON#95 프레임 15 = 무릎 꿇기
PAL = np.array(list(PAL_BYTES[:36]), np.float32).reshape(12, 3)
SKIP = {3, 4}            # 머리 하이라이트가 초록 계열로 잡히지 않게 (sprite_port --skip 3,4 와 같음)
FAMILIES = ({2, 6, 8, 9, 10}, {1, 5, 11})   # 같은 계열 음영끼리만 (주황·살색·갈색 / 파랑)
FLICKER = 8       # 2번 프레임에서 음영만 바꿀 픽셀 수 (구4 원래 1·2번 차이와 같음)


def shade_flicker(px, n=FLICKER):
    """구4 원래 흔들림 흉내: 윤곽(투명과 닿은 칸)은 그대로, 몸·다리(16줄 아래) 안쪽에서 두 음영의 경계 픽셀 n개를
    이웃의 다른 음영으로 바꿈. 네 타일(몸 좌·우, 다리 좌·우)에 고르게, 서로 4픽셀 이상 떨어지게."""
    cand = {q: [] for q in range(4)}
    for y in range(17, 47):
        for x in range(1, 31):
            v = px[y][x]
            nb = [px[y + dy][x + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx]
            if v in (0, 15) or 15 in nb:
                continue
            fam = next((f for f in FAMILIES if v in f), None)
            if fam is None:
                continue
            other = [c for c in nb if c != v and c in fam]
            if len(other) < 3:
                continue
            new = max(set(other), key=other.count)
            cand[(y >= 32) * 2 + (x >= 16)].append((x, y, new))
    out = [row[:] for row in px]
    picked = []
    for i in range(n):
        q = i % 4
        for x, y, new in cand[q][::-1] if i // 4 % 2 else cand[q]:
            if all(abs(x - a) + abs(y - b) >= 4 for a, b in picked):
                out[y][x] = new
                picked.append((x, y))
                break
    return out


# 구4 주황판 → 초록판 색 번호 (같은 모양 프레임에서 뽑음)
GREEN = {0: 0, 1: 4, 2: 4, 3: 3, 4: 4, 5: 5, 6: 3, 7: 7, 8: 3, 9: 4, 10: 11, 11: 11, 15: 15}


def chips_np(b):
    """make_pack.chips_np 와 같음(알파 바이트 포함)."""
    n = len(b) // CHIP
    raw = np.frombuffer(b[:n * CHIP], dtype=np.uint8).reshape(n, CHIP)
    a = raw[:, :16 * 18 * 2].view('<u2').reshape(n, 16, 18)
    alpha = raw[:, 16 * 18 * 2:16 * 18 * 2 + 256].reshape(n, 16, 16)
    px = a[:, :, 2:18].astype(np.int32)
    bits = (a[:, :, 0][:, :, None] >> (15 - np.arange(16))) & 1
    out = np.zeros((n, 16, 16, 4), np.uint8)
    out[..., 0] = ((px >> 10) & 31) * 255 // 31
    out[..., 1] = ((px >> 5) & 31) * 255 // 31
    out[..., 2] = (px & 31) * 255 // 31
    out[..., 3] = np.where(bits == 1, 0, alpha)
    return out


def new4_frame(k):
    """신4 루티스 프레임 k (64x64 RGBA)."""
    ch = chips_np(ent4('COMMON.DAT', 82))
    b = ent4('COMMON.DAT', 95)
    tab = struct.unpack('<%dH' % (len(b) // 2), b)
    im = np.zeros((64, 64, 4), np.uint8)
    for i, v in enumerate(tab[k * 16:(k + 1) * 16]):
        if v != 0xffff:
            c, r = i // 4, i % 4
            im[(3 - r) * 16:(4 - r) * 16, c * 16:c * 16 + 16] = ch[v]
    return im


def nearest_index(rgb):
    r, g, b = [rgb[..., i].astype(np.float32) for i in range(3)]
    best = np.zeros(rgb.shape[:-1], np.int32)
    bd = np.full(rgb.shape[:-1], 1e18, np.float32)
    for i, (R, G, B) in enumerate(PAL):
        if i in SKIP:
            continue
        rm = (r + R) / 2
        d = (2 + rm / 256) * (r - R) ** 2 + 4 * (g - G) ** 2 + (2 + (255 - rm) / 256) * (b - B) ** 2
        upd = d < bd
        best[upd], bd[upd] = i, d[upd]
    return best


def to_green(px, idx):
    out = px.copy()
    for i, j in GREEN.items():
        if i == j or i >= 12:
            continue
        m = (idx == i) & (px[..., 3] > 0)
        shifted = px[..., :3].astype(np.int32) + (PAL[j] - PAL[i]).astype(np.int32)
        out[..., :3][m] = np.clip(shifted, 0, 255)[m].astype(np.uint8)
    return out


def flicker(px, idx):
    """shade_flicker 가 고르는 픽셀을 그 이웃 가운데 새 색 번호를 가진 픽셀의 신4 색으로."""
    ind = [[15 if px[y, x, 3] < 128 else int(idx[y, x]) for x in range(32)] for y in range(48)]
    new = shade_flicker(ind)
    out = px.copy()
    for y in range(48):
        for x in range(32):
            if new[y][x] != ind[y][x]:
                nb = [(abs(dy) + abs(dx), y + dy, x + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                      if (dy or dx) and ind[y + dy][x + dx] == new[y][x]]
                _, yy, xx = min(nb)
                out[y, x] = px[yy, xx]
    return out


def tile(px, row, col):
    return px[row * 16:row * 16 + 16, col * 16:col * 16 + 16]


def build():
    old = old_rec(SHEET)
    n = len(old) // 128
    chips = np.zeros((n, 16, 16, 4), np.uint8)
    for k in range(n):
        p = np.frombuffer(tile_px(old, k * 128), np.uint8).reshape(16, 16)
        chips[k, ..., :3] = PAL[np.minimum(p, 11)].astype(np.uint8)
        chips[k, ..., 3] = np.where(p == 15, 0, 255)
    f8 = new4_frame(KNEEL)
    assert not f8[:16].any() and not f8[:, :16].any() and not f8[:, 48:].any(), '무릎 꿇기가 32x48 밖으로 나감'
    k8 = f8[16:64, 16:48].copy()
    idx = nearest_index(k8[..., :3])
    k8g = to_green(k8, idx)
    k8m, k8mg = k8[:, ::-1].copy(), k8g[:, ::-1].copy()
    k8s = flicker(k8, idx)

    def pair(t, px, row):
        chips[t], chips[t + 1] = tile(px, row, 0), tile(px, row, 1)

    pair(96, k8, 0)                                   # 주황 머리 (1·2)
    for t in (112, 116):                              # 주황 몸 (1·3)
        pair(t, k8, 1)
    pair(114, k8s, 1); pair(130, k8s, 2)              # 2 = 음영 경계만 바뀐 몸·다리
    for t in (128, 132, 134):                         # 주황 다리 (1·3·4)
        pair(t, k8, 2)
    pair(104, k8g, 0); pair(120, k8g, 1); pair(136, k8g, 2)       # 초록 머리(3~5)·몸(4·5)·다리(5)
    pair(106, k8mg, 0); pair(122, k8mg, 1); pair(138, k8mg, 2)    # 6 = 좌우 반전 초록
    return chips


def frames_preview(chips, old):
    seq = [((128, 129), (112, 113), (96, 97)), ((130, 131), (114, 115), (96, 97)), ((132, 133), (116, 117), (104, 105)),
           ((134, 135), (120, 121), (104, 105)), ((136, 137), (120, 121), (104, 105)), ((138, 139), (122, 123), (106, 107))]
    fall = [(None, 124, 108), (141, 125, 109), (142, 126, 110), (None, 127, 111)]
    o = Image.new('RGBA', (6 * 40 + 72, 2 * 56), (96, 128, 96, 255))
    for row, ch in enumerate((old, chips)):
        def draw(t, x, y):
            if t is not None:
                o.alpha_composite(Image.fromarray(ch[t], 'RGBA'), (x, y))
        for j, (bot, mid, top) in enumerate(seq):
            for r, pr in enumerate((top, mid, bot)):
                for c in range(2):
                    draw(pr[c], j * 40 + 4 + c * 16, row * 56 + 4 + r * 16)
        for c, col in enumerate(fall):
            for r, t in enumerate(col[::-1]):
                draw(t, 6 * 40 + 4 + c * 16, row * 56 + 4 + r * 16)
    return o.resize((o.width * 3, o.height * 3), Image.NEAREST)


def write(out):
    """모델 파일을 out 에 쓰고 (모델 이름, 이 모델을 쓰는 구4 시트들)을 돌려줌. make_pack.py 가 부름."""
    os.makedirs(out, exist_ok=True)
    chips = build()
    n = len(chips)
    im = np.zeros((16 * ((n + 15) // 16), 256, 4), np.uint8)
    for i in range(n):
        im[(i // 16) * 16:(i // 16) * 16 + 16, (i % 16) * 16:(i % 16) * 16 + 16] = chips[i]
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w', newline='\n').close()
    return NAME, SHEETS, chips


if __name__ == '__main__':
    name, sheets, chips = write(sys.argv[1])
    if len(sys.argv) > 2:
        old = old_rec(SHEET)
        oc = np.zeros_like(chips)
        for k in range(len(chips)):
            p = np.frombuffer(tile_px(old, k * 128), np.uint8).reshape(16, 16)
            oc[k, ..., :3] = PAL[np.minimum(p, 11)].astype(np.uint8)
            oc[k, ..., 3] = np.where(p == 15, 0, 255)
        frames_preview(chips, oc).save(sys.argv[2])
    print(name, len(chips), '칩', ' '.join(sheets))
