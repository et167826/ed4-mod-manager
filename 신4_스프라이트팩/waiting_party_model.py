"""고용을 기다리는 동료 9명(구4 시트 DATA12#325, 프레임표 DATA12#312 프레임 0~17)을 신4 그림으로 짜 맞춘 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4 그림은 걷는 그림을 옮기고 다리·팔만 새로 그린 것 → 신4 걷는 그림을 같은 만큼 옮기고, 새로 그린 자리만 채움.
신4 짝 CHR#247 은 마티(표 CHR#427 프레임 2·3)만 다시 그렸으므로 마티는 그 두 장을 그대로 씀.
한 사람에 두 장이고, 둘째 장은 구4 의 둘째 장과 같은 자리가 움직임(엘레노아는 구4 도 두 장이 같음).
모델 파일: <이름>.png(칩 번호 = 구4 타일 번호) + 빈 <이름>.frames(엔진이 구4 프레임표대로 그림).
"""
from cart_riders_model import (WALK, Image, draw, frame, np, old_chips, os, put, rgb, seated, shift, walk4)

NAME = 'WAITING_PARTY'
SHEETS = ('DATA12#325',)
TAB = 'DATA12#312'
OLD = old_chips('DATA12#325')
#        이름        구4 걷기·신4 걷기·프레임·dy·dx·새로 그린 줄 시작
WHO = [('뮤즈', 18, 54, 1, -15, 0, 30), ('마티',), ('루키어스', 20, 56, 5, -16, -2, 30), ('엘레노아', 21, 57, 1, -15, 2, 30),
       ('알쳄', 22, 58, 5, -16, 0, 34), ('더글라스', 23, 59, 6, 0, 0, 38), ('라엘', 24, 60, 6, 0, 0, 38),
       ('콘로드', 25, 61, 6, 0, 0, 40), ('가웨인', 27, 63, 7, 0, 0, 44)]
# 자동으로 고른 색이 탁한 자리: 구4 색 → 신4 색
FIX = {'뮤즈': {'000000': '080010', 'efefdf': 'fffff6', '6dbeef': '7bbdee', 'ae6d3c': 'ac6a31', 'efae6d': 'ffcd83'},
       '엘레노아': {'000000': '200800', 'efae6d': 'ffcd83', 'ae6d3c': 'cd8b41', 'df4d1c': 'de6210', '6d2c00': '9c1800', 'efefdf': 'ffeea4'},
       '알쳄': {'000000': '200800', 'efae6d': 'ffcd83', 'ae6d3c': 'cd8b41', 'efefdf': 'ffeea4', '2c4d5d': '294152',
              '6d2c00': '6a2900', '6dbeef': '629ccd', '1c6dcf': '295a8b', '3c9e5d': '739c52'}}
ARM = dict(D='395a10', M='5a7b31', m='739c52', l='8bbd73', L='acde94', s='313900', K='080010', N='102031', o='de7b10',
           y='ffc552', Y='ffd573', b='6a2900', d='4a1000', h='ac6a20', c='cd8b41', e='eeac62', E='ffcd83')
hx = lambda p: '%02x%02x%02x' % tuple(p[:3])


def muse_lap(a, s):
    """꼰 다리: 남색 바지에 위에서 받는 빛, 허벅지에 늘어진 신4 초록 천."""
    lap = np.array([[s[y, x, 3] > 0 and hx(s[y, x]) == '2c4d5d' for x in range(32)] for y in range(64)])
    lap[:32] = lap[43:] = False
    for x in range(32):
        ys = np.where(lap[:, x])[0]
        for y in ys:
            k = y - ys[0]
            a[y, x, :3] = rgb('4a6273' if k == 0 else '294152' if k < 3 else '102031')
            a[y, x, 3] = 255
    return a


def pair(i):
    n = WHO[i][0]
    if n == '마티':
        return [walk4('CHR#247', k, 'CHR#427') for k in (2, 3)]
    _, o, c, f, dy, dx, top = WHO[i]
    ow, nw = frame(old_chips('DATA12#%d' % o), WALK, f), walk4('COMMON#%d' % c, f)
    w = shift(ow, dy, dx)
    r = []
    for k in (0, 1):
        s = frame(OLD, TAB, 2 * i + k)
        a = seated(s, ow, nw, dy, dx, top)
        new = (s != w).any(-1) & (s[..., 3] > 0)
        new[:top] = False
        for y, x in zip(*np.where(new)):
            v = FIX.get(n, {}).get(hx(s[y, x]))
            if v:
                a[y, x, :3] = rgb(v)
        r.append(muse_lap(a, s) if n == '뮤즈' else a)
    if n == '더글라스':                       # 눈 감기: 기절 그림(COMMON#92 프레임 15)의 감은 눈
        shut = walk4('COMMON#79', 15, 'COMMON#92')
        r[1] = r[0].copy()
        r[1][32:37, 11:20] = shut[37:42, 11:20]
    if n == '가웨인':                         # 어깨는 그대로, 팔이 안으로 접히며 소맷단이 기울고 손이 내려옴
        r[1] = draw(r[0], ARM, [(37, 28, 'LM..'), (39, 24, 'sDMMmMD.'), (40, 24, 'sMMmlMD.'), (41, 24, 'KMmlMDD.'),
                                (42, 24, 'KDMDoyb.'), (43, 24, 'KdoyYb..'), (44, 24, 'KKhcb...'), (45, 24, 'KNeEb...'),
                                (46, 24, 'KNNbcb..'), (47, 24, 'KNNKcb..')])
    return r


def write(out):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌."""
    chips = np.zeros_like(OLD)
    for i in range(len(WHO)):
        for k, im in enumerate(pair(i)):
            put(chips, TAB, 2 * i + k, im)
    n = len(chips)
    im = np.zeros((16 * ((n + 15) // 16), 256, 4), np.uint8)
    for i in range(n):
        im[i // 16 * 16:i // 16 * 16 + 16, i % 16 * 16:i % 16 * 16 + 16] = chips[i]
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w', newline='\n').close()
    return [(NAME, SHEETS)]
