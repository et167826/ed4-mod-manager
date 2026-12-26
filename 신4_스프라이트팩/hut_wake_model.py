"""전망 좋은 오두막(A#4) 오프닝: 침대의 레뮤라스와 놀라 튀어오르는 어빈을 신4 그림으로 만든 Lantern 팩 모델 둘.

팩에는 make_pack.py 가 write() 로 넣음.

LEMURAS_BED = 구4 A#76(표 A#111). 프레임 0 눈 뜸, 1 눈을 크게 뜨고 두 팔을 벌림, 2 눈 감음, 3 고개를 떨굼.
  신4 CHR#98 에는 눈 뜬 그림(칩 0~5)과 감은 그림(칩 2·3 대신 6·7)만 있다.
  1 = 신4 눈 뜬 그림에서 눈썹과 눈을 지우고 구4 의 큰 눈을 옮긴 것. 팔은 신4 어깨를 잘라 베개로 메운 뒤
      구4 팔을 옮기고 신4 옷의 초록과 살색을 입힌다. 구4 팔 아래의 검은 칸은 침대라 신4 침대가 그대로 보이게 둔다.
  3 = 감은 그림의 머리를 왼쪽으로 1픽셀.
ERVIN_STARTLE = 구4 A#77(표 A#112), 프레임 둘. 바로아 등대(D#14)의 D#109 도 픽셀까지 같은 그림이라 함께 쓴다. 신4 짝 CHR#104 는 구4 그림 그대로다.
  몸 = 왼쪽을 보며 두 손을 내민 신4 어빈(CHR#688 칩 0·1, 4·5 열), 발 = 신4 전투 그림(COMMON#72, 표 COMMON#85 프레임 16)의
  구부린 장화, 크게 뜬 눈과 땀방울 = 구4. 그림자는 엔진이 그린다.
"""
import struct
import numpy as np
from common import old_np
from sick_lutis_model import frame_line, old_rec, save

NONE = 0xffff
WHITE, SKY, BLUE, NAVY = (238, 238, 222), (98, 189, 238), (16, 98, 205), (32, 65, 82)
GREEN, SKIN, TAN = (60, 158, 93), (238, 172, 98), (172, 98, 49)
DARK_SKIN = (205, 139, 65)

# 구4 두 팔이 있는 칸: 줄 → (처음 x, 끝 x)
LEFT = {17: (18, 21), 18: (18, 21), 19: (17, 21), 20: (16, 21), 21: (16, 21), 22: (16, 21), 23: (17, 19)}
RIGHT = {16: (41, 43), 17: (41, 44), 18: (41, 45), 19: (41, 46), 20: (41, 47), 21: (41, 47), 22: (41, 46)}
# 그 가운데 팔 아래로 침대가 보이는 칸
BED = {(20, 20), (19, 21), (20, 21), (21, 21), (19, 22), (20, 22), (21, 22), (19, 23),
       (43, 20), (41, 20), (41, 21), (42, 21), (43, 21), (44, 21), (41, 22), (42, 22), (43, 22), (44, 22)}
# 소매 색: 윤곽, 위, 아래, 어깨 줄 (신4 그림은 오른쪽이 밝음)
SLEEVE = {'L': ((0, 57, 0), (16, 123, 49), (0, 90, 16), (49, 156, 82)),
          'R': ((0, 57, 0), (49, 156, 82), (16, 123, 49), (82, 189, 115))}
HAND = ((98, 32, 0), (238, 172, 98), (172, 98, 49), (255, 222, 156))      # 윤곽, 살, 그늘, 빛

# 눈 감은 신4 그림에서 머리(윤곽 포함)가 있는 칸: 줄 → (처음 x, 끝 x)
HEAD = {2: (29, 34), 3: (27, 36), 4: (26, 37), 5: (25, 38), 6: (24, 39), 7: (23, 40), 8: (23, 40),
        9: (22, 41), 10: (22, 41), 11: (22, 41), 12: (22, 41), 13: (22, 41), 14: (22, 41), 15: (23, 40),
        16: (25, 38), 17: (25, 38), 18: (25, 38), 19: (24, 39), 20: (26, 37), 21: (26, 37), 22: (26, 37)}


def near(p, q, t=44):
    return sum(abs(int(a) - b) for a, b in zip(p, q)) < t


def old_frame(sheet, table, k):
    """구4 프레임 k 를 64x64 가운데 두 열에."""
    chips = old_np(sheet)
    im = np.zeros((64, 64, 4), np.uint8)
    for j, v in enumerate(old_rec(table)[k * 8:k * 8 + 8]):
        if 0 <= v - 1 < len(chips):
            x, y = 16 + j // 4 * 16, (3 - j % 4) * 16
            im[y:y + 16, x:x + 16] = chips[v - 1]
    return im


def bed(chips, order):
    """신4 침대 그림(32x48)을 64x64 의 위 48줄, 가운데 두 열에."""
    im = np.zeros((64, 64, 4), np.uint8)
    for j, v in enumerate(order):
        im[j // 2 * 16:j // 2 * 16 + 16, 16 + j % 2 * 16:32 + j % 2 * 16] = chips[v]
    return im


def wide_eyes(im, old):
    out = im.copy()
    for y in range(14, 21):                         # 신4 눈썹과 눈을 살색으로
        for x in range(25, 40):
            r, g, b = map(int, im[y, x, :3])
            if (r > 195 and g > 195 and b > 180) or (b > 55 and r < 60) or (r < 30 and g < 30) or (r < 60 and g > 140):
                if y >= 19 and 29 <= x <= 35:       # 콧수염
                    continue
                out[y, x] = (SKIN if 27 <= x <= 37 else DARK_SKIN) + (255,)
    for y in range(10, 18):
        for x in range(23, 41):
            if y == 17 and x in (31, 32):
                continue
            hit = [q for q in (WHITE, SKY, BLUE, NAVY) if near(old[y, x], q)]
            if hit:
                out[y + 1, x] = hit[-1] + (255,)
    return out


def spread_arms(im, old):
    out = im.copy()
    for x in list(range(16, 22)) + list(range(41, 48)):
        for y in range(17, 25):
            r, g, b = map(int, im[y, x, :3])
            if g > r + 15 and g > b + 15 and (x != 41 or y > 22):
                out[y, x] = im[y - 7 if y < 24 else 17, x]
    for side, rows in (('L', LEFT), ('R', RIGHT)):
        edge, upper, lower, stripe = SLEEVE[side]
        for y, (a, b) in rows.items():
            for x in range(a, b + 1):
                p = old[y, x]
                if not p[3] or (x, y) in BED:
                    continue
                if p[:3].sum() < 30:
                    c = HAND[0] if y >= 19 and (x <= 18 if side == 'L' else x >= 45) else edge
                elif near(p, NAVY):
                    c = upper if y <= 19 else lower
                elif near(p, GREEN):
                    c = stripe
                elif near(p, SKIN):
                    c = HAND[1]
                elif near(p, TAN):
                    c = HAND[2]
                elif near(p, WHITE):
                    c = HAND[3]
                else:
                    continue
                out[y + 1, x + (side == 'R')] = c + (255,)
    return out


def droop(im):
    """머리만 왼쪽으로 1픽셀(구4 와 같은 쪽). 오른쪽에 드러나는 칸은 바로 바깥의 침대와 옷깃으로 채운다."""
    out = im.copy()
    for y, (a, b) in HEAD.items():
        out[y, a - 1:b] = im[y, a:b + 1]
        out[y, b] = im[y, b + 1]
    return out


def startled(chips, fight, col, old):
    """몸(CHR#688 의 두 열) + 구부린 장화 + 구4 눈과 땀방울."""
    fig = np.zeros((64, 64, 4), np.uint8)
    for r in range(3):
        for k in range(2):
            fig[16 + r * 16:32 + r * 16, 16 + k * 16:32 + k * 16] = chips[r * 16 + col + k]
    shadow = (fig[..., 3] < 255) | (fig[..., :3].sum(-1) == 0) & (np.arange(64)[:, None] >= 54)
    fig[shadow] = 0
    body = np.zeros_like(fig)
    body[:60] = fig[4:]
    for y in range(26, 33):
        for x in range(24, 30):
            if near(old[y, x], WHITE) or (x, y) == (27, 30) and near(old[y, x], NAVY):
                body[y + 1, x - (3 if col == 4 else 2)] = old[y, x]
    for y in range(8, 20):
        for x in range(36, 50):
            if old[y, x, 3] and (near(old[y, x], WHITE) or near(old[y, x], SKY)):
                body[y, x - 2] = old[y, x]
    body[53:] = 0
    out = np.zeros_like(fig)
    for (y0, y1, x0, x1), dy, dx in (((39, 64, 31, 41), 9, 0), ((38, 44, 0, 30), 13, 2)):
        ys, xs = np.nonzero(fight[y0:y1, x0:x1, 3])
        ys, xs = ys + y0, xs + x0
        out[ys + dy, xs + dx] = fight[ys, xs]
    m = body[..., 3] > 0
    out[m] = body[m]
    return np.roll(out, (-2, 2), (0, 1))


def model(out, name, table, pictures):
    chips, lines = [], []
    for k, im in enumerate(pictures):
        cols = []
        for c in range(4):
            col = []
            for r in range(4):
                t = im[48 - r * 16:64 - r * 16, c * 16:c * 16 + 16]
                if t[..., 3].any():
                    col.append(len(chips))
                    chips.append(t)
                else:
                    col.append(NONE)
            cols.append(col)
        lines.append(frame_line(cols, table, k))
    save(out, name, np.stack(chips), lines)


def write(out, chips_of, res_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of('CHR#n') = 칩 (n,16,16,4), res_of('CHR#n') = 바이트."""
    c = chips_of('CHR#98')
    awake, asleep = bed(c, (0, 1, 2, 3, 4, 5)), bed(c, (0, 1, 6, 7, 4, 5))
    old = old_frame('A#76', 'A#111', 1)
    model(out, 'LEMURAS_BED', 'A#111',
          [awake, spread_arms(wide_eyes(awake, old), old), asleep, droop(asleep)])
    c, f = chips_of('CHR#688'), chips_of('COMMON#72')
    fight = np.zeros((64, 64, 4), np.uint8)
    for j, v in enumerate(struct.unpack('<16H', res_of('COMMON#85')[16 * 32:17 * 32])):
        if v < len(f):
            fight[(3 - j % 4) * 16:(4 - j % 4) * 16, j // 4 * 16:j // 4 * 16 + 16] = f[v]
    model(out, 'ERVIN_STARTLE', 'A#112',
          [startled(c, fight, col, old_frame('A#77', 'A#112', k)) for k, col in enumerate((0, 4))])
    return [('LEMURAS_BED', ('A#76',)), ('ERVIN_STARTLE', ('A#77', 'D#109'))]
