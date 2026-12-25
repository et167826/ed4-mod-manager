"""스토리 초고 디테일 추가 모드: 동굴(A#39) 연출의 구4 시트와 프레임표.

구4 그림에서는 마일이 평소 걷는 그림(DATA12#17 왼쪽) 그대로이고, 던지는 자세는 신4 그래픽의 팩 모델에만 있다
(신4_스프라이트팩/cave_acts_model.py, 타일 번호가 같음). 부메랑·단도는 그 모델의 그림을 구4 색으로 옮기고,
마티의 영창 빛은 구4 전투의 시전 빛 타일 그대로.

출력: 모드 폴더 sprites/cave_acts.bin (4플레인 타일), cave_acts_f1.bin(프레임 0~7), cave_acts_f2.bin(8~13)
usage: python draft_throw_build.py [미리보기.png]
"""
import os, sys
T = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [T, os.path.join(T, '신4_스프라이트팩')]
import numpy as np
from PIL import Image
import ed4lib
from ed4_extract import tile_px, pal_brg
from eleanor_door_build import enc_tile
from cart_riders_model import chips_np, frame, old_chips, res4
from common import old_rec
import cave_acts_model as M

OUT = r'D:\영웅전설 관련\모드\구4\초고_복원\sprites'


def main(preview=None):
    pal = np.array(list(pal_brg()), float).reshape(-1, 3)[:12]
    lab = lambda a: np.stack([a @ (0.299, 0.587, 0.114), (a[..., 0] - a[..., 1]) * 0.6, (a[..., 2] - a[..., 1]) * 0.45], -1)
    pics = M.pictures(lambda t: chips_np(res4(t)), res4)
    cells = M.cast_cells(old_rec)
    frames, tiles = M.layout(pics, cells)
    fx = old_rec('DATA12#36')
    old = list(pics)
    for f in range(4):                                   # 몸 둘 = 평소 그림, 옆 둘 = 빈 칸
        old[f] = frame(old_chips('DATA12#17'), 'DATA12#263', f) if f < 2 else np.zeros_like(pics[f])
    data = b''
    for f, r, c in tiles:
        if f >= 9:
            v = cells[f - 9][c * 4 + 3 - r]
            data += fx[(v - 1) * 128:v * 128] if v else enc_tile(bytes([15] * 256))
            continue
        a = old[f][r * 16:r * 16 + 16, c * 16:c * 16 + 16]
        w = (0.4, 1.6, 1) if 4 <= f < 8 else (1, 1, 1)   # 부메랑은 붉은 기를 살림
        near = ((lab(a[..., :3].astype(float))[:, :, None] - lab(pal)[None, None]) ** 2 * w).sum(-1).argmin(-1)
        data += enc_tile(bytes(int(v) for v in np.where(a[..., 3] > 127, near, 15).ravel()))
    data += enc_tile(bytes([15] * 256)) * (-len(tiles) % 16)
    os.makedirs(OUT, exist_ok=True)
    fr = [bytes(x) for x in frames] + [bytes(8)] * (16 - len(frames))
    for n, b in (('cave_acts.bin', data), ('cave_acts_f1.bin', b''.join(fr[:8])), ('cave_acts_f2.bin', b''.join(fr[8:]))):
        open(os.path.join(OUT, n), 'wb').write(b)
    print('타일 %d장, 슬롯 %d칸' % (len(tiles), len(data) // 2048))
    if preview:
        W = Image.new('RGB', (len(pics) * 100, 400), (70, 90, 70))
        for f, im in enumerate(pics):
            old = np.zeros_like(im)
            for i, v in enumerate(frames[f]):
                if v:
                    px = np.array(list(tile_px(data, (v - 1) * 128))).reshape(16, 16)
                    t = np.zeros((16, 16, 4), np.uint8)
                    t[px != 15, :3] = np.array(list(pal_brg())).reshape(-1, 3)[px[px != 15]]
                    t[px != 15, 3] = 255
                    old[(3 - i % 4) * 16:(4 - i % 4) * 16, i // 4 * 16:i // 4 * 16 + 16] = t
            for y, a in ((0, im), (200, old)):
                p = Image.fromarray(a, 'RGBA').resize((96, 192), 0)
                W.paste(p, (f * 100, y), p)
        W.save(preview)


if __name__ == '__main__':
    main(*sys.argv[1:])
