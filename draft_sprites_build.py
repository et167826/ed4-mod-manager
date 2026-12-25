"""스토리 초고 디테일 추가 모드: 어린 아이멜·젊은 오레시아의 제 색 시트.

구4에는 두 사람의 회상용 갈색 시트(A#95, A#97)만 있다. 타일 배치가 같은 신4 그림(CHR#65, CHR#66)에서
같은 자리 픽셀의 색을 보고 색 번호 0~11 가운데 가장 가까운 것으로 바꾼다. 윤곽선(0)과 투명(15)은 그대로.

출력: 모드 폴더 sprites/child_aimel.bin, sprites/oresia.bin ([[sprite]] 4플레인, 슬롯 3칸)
"""
import os, sys
T = r'D:\영웅전설 관련\도구\구4_도구'
sys.path.insert(0, T)
import numpy as np
from PIL import Image
import ed4lib
from ed4_extract import tile_px, pal_brg
from eleanor_door_build import enc_tile

V = r'D:\영웅전설 관련\게임\백업\ED4_230725_원본_20261205\ED4'
CHR = r'D:\영웅전설 관련\영웅전설 설정\4편 관련\신4_그래픽\캐릭터칩_전체'
OUT = r'D:\영웅전설 관련\모드\구4\초고_복원\sprites'
SHEETS = ((95, 'CHR_065', 'child_aimel.bin', (0, 1, 2, 5, 6, 7, 8, 9, 10, 11)),
          (97, 'CHR_066', 'oresia.bin', (0, 1, 5, 7, 8, 9, 10, 11)))


def main(out=OUT):
    arc = ed4lib.parse_archive(os.path.join(V, 'DATA_A.DAT'))
    pal = np.array(list(pal_brg(ed4lib.decomp_record(arc[8])[0x8000:0x8006])), float).reshape(-1, 3)
    os.makedirs(out, exist_ok=True)
    for rid, name, fn, use in SHEETS:
        old = ed4lib.decomp_record(arc[rid])
        img = np.array(Image.open(os.path.join(CHR, name, 'chips.png')).convert('RGBA')).astype(float)
        res = b''
        for t in range(48):
            px = np.array(list(tile_px(old, t * 128))).reshape(16, 16)
            new = img[t // 16 * 16:t // 16 * 16 + 16, t % 16 * 16:t % 16 * 16 + 16]
            d = ((new[:, :, None, :3] - pal[list(use)][None, None]) ** 2 * (0.3, 0.59, 0.11)).sum(-1)
            near = np.array(use)[d.argmin(-1)]
            q = np.where((px == 15) | (px == 0) | (new[..., 3] < 128), px, near)
            res += enc_tile(bytes(int(v) for v in q.ravel()))
        open(os.path.join(out, fn), 'wb').write(res)


if __name__ == '__main__':
    main(*sys.argv[1:])
