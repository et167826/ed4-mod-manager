"""명상에 든(잠든) 레이톨(구4 시트 B#73·G#137·D#136)을 신4 레이톨 잠 그림(CHR#474)으로 만든 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음.

구4: 레이톨이 명상에 들어 눈 감고 있는 그림 시트 세 장. 칸 배치가 같다.
  B#73 = 명상 중인 레이톨 BT03100(B#19, obj2 를 obj_sprite 0x830 으로 바꿈),
  G#137 = 엔딩 EN01050(G#108), D#136 = 부적을 이마에 붙이는 장면 DT04200(D#63).
  프레임표 B#83·G#179·D#198(같은 내용) 프레임 k = 32x48, 위 줄 칩 (2k, 2k+1), 가운데 (16+2k, 17+2k), 아래 (8+2k, 9+2k):
    k 0 = 명상, k 1~3 = 파랗게 → 하늘색 → 흰빛으로 바래는 그림,
    k 8~10 = 깨어나는 그림(위·아래 줄은 k 0 그대로, 가운데 줄만 칩 32+2(k-8), 33+2(k-8)).
  스크립트: 프레임 8(k 0) → 0x10·0x11·0x12(k 8~10) → 보통 레이톨 시트로 바꿈
  (G#108 은 G#176 = 신4 CHR#87, D#63 은 D#151 = 신4 회상판 CHR#3).
  신4 짝 CHR#102·CHR#205 는(B#73·G#137 → CHR#102) 구4 그림 그대로라 깨어나는 순간 머리색이 파랑에서 보라로 바뀌었다.
CHR#474(レイトル眠り) 표 CHR#495 프레임 1 = 눈 감고 선 정면 그림(신4가 침대에 누운 모습으로 씀)을
가운데 32x48 로 잘라 k 0·8~10 에 넣고, k 1~3 은 그 그림을 구4처럼 파랑·하늘색·흰빛으로 칠한다.
D#136 판은 다음에 이어지는 CHR#3 처럼 파란 단색: CHR#87 과 CHR#3 의 같은 자리 픽셀로 밝기 → 색 표를 만들어 칠한다.
모델 파일: <이름>.png(칩 48, 구4 타일 번호 그대로) + <이름>.frames(프레임 없음: 엔진이 구4 프레임을 칩 번호로 그림).
"""
import os
import struct
import numpy as np
from PIL import Image

MODELS = (('RAYTOL_SLEEP', ('G#137', 'B#73'), False), ('RAYTOL_SLEEP_MEMORY', ('D#136',), True))
CHR, TABLE, FRAME = 474, 495, 1
FADE = ((0.55, (24, 72, 200)), (0.75, (120, 190, 240)), (1.0, (240, 240, 220)))


def lum(rgb):
    return rgb[..., 0] * 0.30 + rgb[..., 1] * 0.59 + rgb[..., 2] * 0.11


def sleep_figure(chips, table):
    v = struct.unpack('<%dH' % (len(table) // 2), table)[FRAME * 16:FRAME * 16 + 16]
    im = np.zeros((64, 64, 4), np.uint8)
    for c in range(4):
        for r in range(4):
            x = v[c * 4 + r]
            if x != 0xffff:
                im[(3 - r) * 16:(4 - r) * 16, c * 16:c * 16 + 16] = chips[x]
    return im[16:64, 16:48]


def memory_recolor(fig, normal, memory):
    """CHR#87(보통) → CHR#3(회상판)처럼 fig 를 파란 단색으로 칠함: 밝기 분포 맞추기.
    fig 픽셀 밝기가 CHR#87 밝기 분포에서 차지하는 백분위 → CHR#3 의 같은 백분위 색."""
    nl = np.sort(lum(normal[normal[..., 3] > 0][:, :3].astype(np.float32)))
    mp = memory[memory[..., 3] > 0][:, :3]
    order = np.argsort(lum(mp.astype(np.float32)), kind='stable')
    mp = mp[order]
    out = fig.copy()
    vis = fig[..., 3] > 0
    q = np.searchsorted(nl, lum(fig[vis][:, :3].astype(np.float32))) / len(nl)
    out[vis, :3] = mp[np.minimum((q * len(mp)).astype(int), len(mp) - 1)]
    return out


def tint(fig, amount, rgb):
    out = fig.copy()
    out[..., :3] = (fig[..., :3] * (1 - amount) + np.array(rgb) * amount).astype(np.uint8)
    return out


def chips_for(fig):
    chips = np.zeros((48, 16, 16, 4), np.uint8)
    figs = [fig] + [tint(fig, a, c) for a, c in FADE]
    for k, f in enumerate(figs):
        for row, base in ((0, 2 * k), (1, 16 + 2 * k), (2, 8 + 2 * k)):
            chips[base] = f[row * 16:row * 16 + 16, 0:16]
            chips[base + 1] = f[row * 16:row * 16 + 16, 16:32]
    for k in range(3):                       # 깨어나는 그림: 가운데 줄도 명상 그림 그대로
        chips[32 + 2 * k], chips[33 + 2 * k] = chips[16], chips[17]
    return chips


def write(out, chips_of, res_of):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of('CHR#n') = 칩 (n,16,16,4), res_of('CHR#n') = 바이트."""
    fig = sleep_figure(chips_of('CHR#%d' % CHR), res_of('CHR#%d' % TABLE))
    made = []
    for name, sheets, memory in MODELS:
        f = memory_recolor(fig, chips_of('CHR#87'), chips_of('CHR#3')) if memory else fig
        chips = chips_for(f)
        im = np.zeros((48, 256, 4), np.uint8)
        for i in range(48):
            im[(i // 16) * 16:(i // 16) * 16 + 16, (i % 16) * 16:(i % 16) * 16 + 16] = chips[i]
        Image.fromarray(im, 'RGBA').save(os.path.join(out, name + '.png'))
        open(os.path.join(out, name + '.frames'), 'w', newline='\n').close()
        made.append((name, sheets))
    return made
