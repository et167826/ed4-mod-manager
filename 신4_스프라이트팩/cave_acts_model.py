"""디너켄이 있는 동굴(스토리 초고 디테일 추가 모드, A#39)에서 마일이 부메랑을 던지고 마티가 마법을 모으는 연출의 그림.

팩에는 make_pack.py 가 write() 로 넣음. 모드의 구4 시트(sprites/cave_acts.bin)와 타일 번호가 같다.
모드 쪽 파일은 구4_도구\\draft_throw_build.py 가 이 모듈의 layout() 으로 만든다.

  마일 자세  신4 필드 전투 시트 COMMON#73, 표 #86 의 왼쪽 공격 프레임 16(치켜듦)·17(던짐). 세 열이라 몸(두 열)과 옆(한 열)으로 나눔.
  부메랑     프레임 16 이 든 부메랑을 네 방향으로 돌린 것
  단도       바스터가 떨어뜨리는 단도(가로로 놓인 한 칸)
  영창 빛    구4 전투의 시전 빛(DATA12#36, 프레임 c8~cc)과 신4 「魔法詠唱アニメ」(BATTLE#258, 표 #259 의 프레임 0~4)
"""
import os
import struct

import numpy as np
from PIL import Image

NAME = 'CAVE_ACTS'
OBJECTS = tuple(('A#39', n) for n in range(8, 13))      # 모드가 이 장면에 더하는 셋째~일곱째 오브젝트
BOOM = (47, 26, 64, 52)                                 # 프레임 16 안의 부메랑 (망토는 아래 색 조건으로 뺌)
KNIFE = ('................', '................', '................', '................', '................', '................',
         '................', '................', '................', '................', '................',
         '....K...........', '.KKKGKKKKKKKK...', 'KBbBGWWWWWWLLK..', '.KKKGKKKKKKKK...', '....K...........')
KNIFE_RGB = dict(K=(0, 0, 0), B=(172, 106, 49), b=(98, 32, 0), G=(222, 164, 65), W=(255, 255, 246), L=(123, 189, 238))


def frame4(chips, table, k):
    """신4 프레임 k 를 64x64 그림으로."""
    im = np.zeros((64, 64, 4), np.uint8)
    for i, v in enumerate(struct.unpack_from('<16H', table, k * 32)):
        if v < len(chips):
            im[(3 - i % 4) * 16:(4 - i % 4) * 16, i // 4 * 16:i // 4 * 16 + 16] = chips[v]
    return im


def knife():
    im = np.zeros((64, 32, 4), np.uint8)
    for y, row in enumerate(KNIFE):
        for x, c in enumerate(row):
            if c != '.':
                im[48 + y, x] = KNIFE_RGB[c] + (255,)
    return im


def boomerang(raised):
    x0, y0, x1, y1 = BOOM
    cut = raised[y0:y1, x0:x1].copy()
    r, g, b = (cut[..., i].astype(int) for i in range(3))
    on = cut[..., 3] > 0
    keep = on & (r > 130) & (g < 50) & (b < 50)          # 붉은 몸통
    for _ in range(3):                                   # 이어진 주황 날·파란 보석
        p = np.pad(keep, 1)
        near = p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:] | p[:-2, 2:] | p[2:, 2:]
        keep |= near & on & ((r > g + 80) | (b > r + 60) & (g < 110))
    ys, xs = np.where(keep)
    cut = cut[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    cut[6:, :2] = 0                                      # 손과 망토 끝
    out = []
    for k in range(4):
        r = np.rot90(cut, k)
        im = np.zeros((64, 32, 4), np.uint8)
        y, x = 48 - r.shape[0] // 2, 16 - r.shape[1] // 2
        im[y:y + r.shape[0], x:x + r.shape[1]] = r
        out.append(im)
    return out


def pictures(chips_of, res4):
    """프레임 14장(높이 64, 너비 32): 0·1 몸, 2·3 옆, 4~7 부메랑, 8 단도, 9~13 영창 빛."""
    c, t = chips_of('COMMON#73'), res4('COMMON#86')
    up, down = frame4(c, t, 16), frame4(c, t, 17)
    side = [np.zeros((64, 32, 4), np.uint8) for _ in range(2)]
    side[0][:, :16], side[1][:, :16] = up[:, 48:], down[:, :16]
    c, t = chips_of('BATTLE#258'), res4('BATTLE#259')
    return [up[:, 16:48], down[:, 16:48]] + side + boomerang(up) + [knife()] + [frame4(c, t, k)[:, 16:48] for k in range(5)]


def layout(pics, old_cells):
    """프레임마다 여덟 칸(열마다 아래→위)의 타일 번호 + 1 과, 타일 → (프레임, 줄, 열). old_cells = 영창 빛의 구4 프레임 다섯. 몸은 구4 에서 평소 그림이 들어가므로 여섯 칸 모두."""
    frames, tiles = [], []
    for f, im in enumerate(pics):
        row = []
        for i in range(8):
            r, c = 3 - i % 4, i // 4
            cell = im[r * 16:r * 16 + 16, c * 16:c * 16 + 16, 3]
            if cell.any() or (f < 2 and r) or (f >= 9 and old_cells[f - 9][i]):
                tiles.append((f, r, c))
                row.append(len(tiles))
            else:
                row.append(0)
        frames.append(row)
    return frames, tiles


def write(out, chips_of, res4, old_rec):
    """모델을 out 에 쓰고 (이름, 오브젝트들)을 돌려줌. chips_of(태그) = 신4 칩, res4(태그) = 신4 레코드, old_rec(태그) = 구4 레코드."""
    pics = pictures(chips_of, res4)
    frames, tiles = layout(pics, cast_cells(old_rec))
    sheet = np.zeros(((len(tiles) + 15) // 16 * 16, 256, 4), np.uint8)
    for k, (f, r, c) in enumerate(tiles):
        sheet[k // 16 * 16:k // 16 * 16 + 16, k % 16 * 16:k % 16 * 16 + 16] = pics[f][r * 16:r * 16 + 16, c * 16:c * 16 + 16]
    Image.fromarray(sheet, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w').close()
    return NAME, OBJECTS


def cast_cells(old_rec):
    """구4 시전 빛: 전투 프레임 c8~cc = DATA12#34 의 8~12."""
    b = old_rec('DATA12#34')
    return [b[k * 8:k * 8 + 8] for k in range(8, 13)]
