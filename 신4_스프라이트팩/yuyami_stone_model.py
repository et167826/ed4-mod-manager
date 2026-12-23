"""해질녘 고개(초기 시나리오 복원 모드, J#45)의 석비를 신4 그림으로 한 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.
모드의 구4 조형(yuyami/stone.bin)은 묘지 F#18 돌비의 타일 여섯 장이고, 신4 타일셋 29 에도 같은 번호에 같은 돌비가 있다.
모델 파일: <이름>.png(칩 번호 = 모드 시트 타일 번호) + 빈 <이름>.frames(구4 프레임표대로 그림).
"""
import os
import sys

import numpy as np
from PIL import Image

NAME = 'YUYAMI_STONE'
OBJECTS = (('J#45', 8),)         # 모드가 이 장면에 처음으로 더하는 오브젝트
TILESET = 29
TILES = (0xac, 0xad, 0xbc, 0xbd, 0xcc, 0xcd)


def write(lib, out):
    """모델을 out 에 쓰고 (이름, 오브젝트들)을 돌려줌. lib = 신4 LIB 폴더."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '신4_맵팩'))
    import make_map_pack
    tiles = make_map_pack.New(lib).tiles(TILESET)
    sheet = np.zeros((16, 256, 4), np.uint8)
    for k, t in enumerate(TILES):
        sheet[:, k * 16:k * 16 + 16] = tiles[t]
    Image.fromarray(sheet, 'RGBA').save(os.path.join(out, NAME + '.png'))
    open(os.path.join(out, NAME + '.frames'), 'w').close()
    return NAME, OBJECTS
