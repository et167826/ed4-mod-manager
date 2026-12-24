"""마차에 앉은 인물(구4 시트 D#113 = E#87, 엔딩 G#145)을 신4 그림으로 짜 맞춘 Lantern 팩 모델 둘.

사용: python -X utf8 cart_riders_model.py <출력 폴더> [미리보기.png]   (팩에는 make_pack.py 가 write() 로 넣음)

구4 시트의 프레임(프레임표 D#169 = E#127, G#186, 두 장씩 = 덜컹거림)
  D#113  0·1 어빈 정면  2·3 마일 정면  4·5 어빈 왼쪽  6·7 마일 왼쪽  8·9 루티스 왼쪽  10·11 바스터  12·13 고개 돌린 마일
  G#145  0·1 어빈 정면  2·3 마일 정면  4·5 어빈 오른쪽  6·7 마일 왼쪽  8·9 섀넌 왼쪽  10·11 고개 돌린 마일
         12·13 아이멜 오른쪽  14·15 가웨인 오른쪽
신4 짝 CHR#145 는 어빈·마일의 옆모습과 바스터만 다시 그렸고, 엔딩의 짝 CHR#172 는 전부 구4 그림 그대로다.

구4 의 앉은 그림은 걷는 그림을 몇 픽셀 옮기고 다리만 새로 그린 것이다. 여기서도 신4 걷는 그림을 같은 만큼 옮기고,
구4 에서 새로 그린 자리(다리·내민 팔)만 아래 표의 픽셀로 그린다.
  어빈·마일 옆모습  CHR#145 (엔딩의 오른쪽 보는 어빈은 좌우 반전)
  정면              걷는 정면을 구4 와 같은 줄에서 자름
  고개 돌린 마일    CHR#145 의 앉은 몸 + 걷는 정면의 머리
  루티스            걷는 윗몸 + 단도 자세의 굽힌 다리 + 웅크린 그림의 치마 (모두 신4 그림)
모델 파일: <이름>.png(칩 번호 = 구4 타일 번호) + 빈 <이름>.frames(엔진이 구4 프레임표대로 그림).
"""
import os
import struct
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from collections import defaultdict
import numpy as np
from PIL import Image
from common import old_rec, old_tiles, old_tile_img, ent4
from sick_lutis_model import chips_np

WALK4, WALK = 'COMMON#70', 'DATA12#263'      # 걷기 프레임표 (신4, 구4)


def res4(tag):
    a, n = tag.split('#')
    return ent4(a + '.DAT', int(n))


def old_chips(sheet):
    return np.stack([np.array(old_tile_img(t)) for t in old_tiles(sheet)])


def cells(tab, k):
    """구4 프레임 k 의 (칩 번호, 줄 0 = 맨 위, 열)들."""
    b = old_rec(tab)[k * 8:k * 8 + 8]
    return [(v - 1, 3 - i % 4, i // 4) for i, v in enumerate(b) if v]


def frame(chips, tab, k):
    im = np.zeros((64, 32, 4), np.uint8)
    for v, r, c in cells(tab, k):
        if v < len(chips):
            im[r * 16:r * 16 + 16, c * 16:c * 16 + 16] = chips[v]
    return im


def walk4(sheet, k, table=WALK4, left=16):
    """신4 프레임 k(64x64)에서 left 열부터 32열."""
    b = res4(table)
    im = np.zeros((64, 64, 4), np.uint8)
    chips = chips_np(res4(sheet))
    for i, v in enumerate(struct.unpack('<%dH' % (len(b) // 2), b)[k * 16:k * 16 + 16]):
        if v != 0xffff:
            im[(3 - i % 4) * 16:(4 - i % 4) * 16, i // 4 * 16:i // 4 * 16 + 16] = chips[v]
    return im[:, left:left + 32]


def shift(a, dy, dx=0):
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = \
        a[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def grow(m):
    p = np.pad(m, 1)
    return p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]


def rgb(h):
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def draw(a, pal, rows):
    """(줄, 왼쪽 열, 글자들): 글자 = pal 의 색, '.' = 투명."""
    a = a.copy()
    for y, x0, s in rows:
        for i, ch in enumerate(s):
            a[y, x0 + i] = 0 if ch == '.' else rgb(pal[ch]) + [255]
    return a


def seated(seat, old_walk, new_walk, dy, dx, top):
    """구4 앉은 그림 seat 가 구4 걷는 그림을 (dy, dx) 옮긴 것과 같은 자리는 신4 걷는 그림을 같은 만큼 옮겨 쓰고,
    다른 자리는 top 줄부터 구4 모양에 신4 색(걷는 그림에서 같은 구4 색 자리의 신4 색 가운데 값)을 입힘."""
    o, n = shift(old_walk, dy, dx), shift(new_walk, dy, dx)
    on = seat[..., 3] > 0
    same = (seat == o).all(-1) & on
    low = np.arange(64)[:, None] >= top
    gone = (o[..., 3] > 0) & ~on & low
    n[low & ~on & ~(grow(same) & ~gone)] = 0
    ramp = defaultdict(list)
    for y in range(30, 64):
        for x in range(32):
            if old_walk[y, x, 3] and new_walk[y, x, 3] == 255:
                ramp[tuple(old_walk[y, x, :3])].append(new_walk[y, x, :3])
    ramp = {k: np.median(np.array(v), 0).astype(np.uint8) for k, v in ramp.items()}
    for y, x in zip(*np.where(on & ~same & low)):
        n[y, x, :3] = ramp.get(tuple(seat[y, x, :3]), seat[y, x, :3])
        n[y, x, 3] = 255
    return n


def shannon(chips):
    a = seated(frame(chips, 'G#186', 8), frame(old_chips('DATA12#297'), WALK, 0), walk4('CHR#77', 0), -9, 1, 30)
    a = draw(a, dict(k='100000', d='622000', s='ac6231', m='cd8b41', h='eeac62', H='ffcd83', w='eeeede', b='62bdee',
                     r='8b4110', t='002031'), [
        (38, 6, 'kk.'), (39, 5, 'kmhk'), (40, 5, 'khhm'), (41, 5, 'khhm'), (42, 5, 'ksmm'), (43, 6, 'kssk'),
        (44, 5, 'kshhm'), (45, 5, 'kmhHHh'), (46, 5, 'ksmhHhhd'), (47, 6, 'ksmhhhmdt'), (47, 18, 'tk.'),
        (48, 7, 'kdsmhwbkkkk..'), (49, 8, 'kwwbdk'), (50, 9, 'kbwrdk'), (51, 10, 'krrdk'), (52, 11, 'krdk'),
        (53, 12, 'kk')])
    p = a[46:52, 17:24].astype(int)          # 치마 밑에 남은 걷는 발
    a[46:52, 17:24][(p[..., 0] > p[..., 1] + 40) & (p[..., 2] < 110)] = 0
    return a, shift(a, -2)


def aimel(chips):
    a = seated(frame(chips, 'G#186', 12), frame(old_chips('DATA12#296'), WALK, 4), walk4('CHR#76', 4), 1, 0, 46)
    a = draw(a, dict(d='4a1000', r='8b4a00', s='ac6a20', c='e6ac76', h='ffcd83', K='080010', b='102031'), [
        (57, 9, 'bb'), (58, 10, 'Kbbb'), (59, 12, 'Kbbbbb'), (60, 18, 'dchcd'), (61, 18, 'dsrsd'), (62, 18, 'drrsd'),
        (63, 18, 'dddd')])
    return a, shift(a, -2)


def gawain(chips):
    a = seated(frame(chips, 'G#186', 14), frame(old_chips('DATA12#27'), WALK, 4), walk4('COMMON#63', 4), 0, 0, 36)
    a[(a[..., :3] == rgb('4a2931')).all(-1) & (a[..., 3] > 0), :3] = rgb('2a1408')      # 팔·발 윤곽
    p = a[56:62, 4:18].astype(int)           # 망토 밑에 남은 걷는 발 → 망토 그늘
    a[56:62, 4:18, :3][(p[..., 3] > 0) & (p[..., 0] > p[..., 2] + 30) & (p[..., 1] < 0x40)] = rgb('102031')
    return a, shift(a, -1)


def lutis():
    """윗몸 = 걷는 왼쪽(COMMON#62), 앞다리 = 단도 자세(COMMON#82, 표 COMMON#95 프레임 17)의 굽힌 앞다리와 장화,
    엉덩이 = 웅크린 루티스(CHR#187 칩 0c·0d, 1c·1d, 2c·2d)의 치마."""
    body = shift(walk4('COMMON#62', 0), 2)
    body[53:] = 0
    body[51:53, :14] = body[51:53, 20:] = 0          # 걷는 다리
    ch = chips_np(res4('CHR#187'))
    hip = np.zeros((64, 32, 4), np.uint8)
    for r in range(3):
        for c in range(2):
            hip[16 + r * 16:32 + r * 16, c * 16:c * 16 + 16] = ch[r * 16 + 12 + c]
    hip[:45] = hip[56:] = 0
    hip[:, :20] = 0
    hip = shift(hip, 4, -6)
    leg = walk4('COMMON#82', 17, 'COMMON#95', 13)    # 장화 앞코가 앞에 앉은 바스터 뒤에 가려지는 자리
    leg[:50] = 0
    leg[:53, :11] = 0                                # 내민 손
    leg[:, 25:] = 0                                  # 뒷다리
    leg[60:, 18:] = 0
    leg[63, 6] = 0                                   # 바스터 그림의 틈으로 비치는 한 픽셀
    a = np.zeros_like(body)
    for layer in (hip, leg, body):
        on = layer[..., 3] == 255
        a[on] = layer[on]
    b = shift(a, -2)
    tail = b.copy()                          # 둘째 장: 머리끝이 오른쪽 위로 한 픽셀 날림
    tail[44:52, 22:27] = 0
    tail[43:51, 23:28] = b[44:52, 22:27]
    return a, np.where(tail[..., 3:] > 0, tail, b)


def front(seat, sheet, k, dy):
    """걷는 정면을 dy 옮겨 구4 앉은 그림의 맨 아랫줄에서 자름. 아랫줄은 앉은 자리 그늘."""
    a = shift(walk4(sheet, k), dy)
    on = seat[..., 3] > 0
    a[~grow(on)] = 0
    y = np.where(on.any(1))[0].max()
    a[y + 1:] = 0
    lit = a[y, :, 3] > 0
    a[y, lit, :3] = (a[y, lit, :3] * np.array([.35, .35, .4])).astype(np.uint8)
    a[y, on[y] & ~lit] = (10, 8, 16, 255)
    return a


def mile_turned(new, k, dy):
    """앉은 옆모습(k)의 목 위를 걷는 정면의 머리로 바꿈. 턱 밑에는 그늘 한 픽셀."""
    a, head = frame(new, 'D#169', k), shift(walk4('COMMON#53', 6), dy, -1)
    neck = 37 + dy
    a[:neck] = head[:neck]
    for x in range(9, 19):
        low = None
        for y in range(neck, neck + 4):
            p = head[y, x]
            if p[3] and (p[0] > 150 and p[1] > 90 or y == neck):
                a[y, x] = p
                low = y
        if low is not None and a[low, x, 0] > 200:
            a[low + 1, x] = rgb('622900') + [255]
    return a


def put(chips, tab, k, im):
    for v, r, c in cells(tab, k):
        chips[v] = im[r * 16:r * 16 + 16, c * 16:c * 16 + 16]


def build():
    """[(모델 이름, 시트들, 프레임표, 칩들)]"""
    new = chips_np(res4('CHR#145'))
    road, end = old_chips('D#113'), old_chips('G#145')
    faces = [front(frame(road, 'D#169', k), s, w, dy) for k, s, w, dy in
             ((0, 'COMMON#52', 7, 0), (1, 'COMMON#52', 7, -2), (2, 'COMMON#53', 6, -1), (3, 'COMMON#53', 6, -3))]
    turned = [mile_turned(new, 6, 2), mile_turned(new, 7, 0)]
    a = new.copy()
    for k, im in list(enumerate(faces)) + list(enumerate(lutis(), 8)) + list(enumerate(turned, 12)):
        put(a, 'D#169', k, im)
    b = np.zeros_like(end)
    side = [frame(new, 'D#169', k) for k in (4, 5, 6, 7)]
    ims = faces + [side[0][:, ::-1], side[1][:, ::-1], side[2], side[3]]
    ims += list(shannon(end)) + turned + list(aimel(end)) + list(gawain(end))
    for k, im in enumerate(ims):
        put(b, 'G#186', k, im)
    return [('CART_RIDERS', ('D#113', 'E#87'), 'D#169', a), ('CART_RIDERS_END', ('G#145',), 'G#186', b)]


def write(out):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌."""
    made = []
    for name, sheets, _, chips in build():
        n = len(chips)
        im = np.zeros((16 * ((n + 15) // 16), 256, 4), np.uint8)
        for i in range(n):
            im[i // 16 * 16:i // 16 * 16 + 16, i % 16 * 16:i % 16 * 16 + 16] = chips[i]
        Image.fromarray(im, 'RGBA').save(os.path.join(out, name + '.png'))
        open(os.path.join(out, name + '.frames'), 'w', newline='\n').close()
        made.append((name, sheets))
    return made


def preview(path, s=4):
    """시트마다 위 줄 구4, 아래 줄 새 그림."""
    rows = []
    for _, sheets, tab, chips in build():
        n = 14 if tab == 'D#169' else 16
        for ch in (old_chips(sheets[0]), chips):
            rows.append([frame(ch, tab, k) for k in range(n)])
    o = Image.new('RGBA', (16 * 36, len(rows) * 66), (120, 120, 160, 255))
    for j, r in enumerate(rows):
        for i, a in enumerate(r):
            o.alpha_composite(Image.fromarray(a), (i * 36 + 2, j * 66))
    o.resize((o.width * s, o.height * s), Image.NEAREST).convert('RGB').save(path)


if __name__ == '__main__':
    os.makedirs(sys.argv[1], exist_ok=True)
    for name, sheets in write(sys.argv[1]):
        print(name, ' '.join(sheets))
    if len(sys.argv) > 2:
        preview(sys.argv[2])
