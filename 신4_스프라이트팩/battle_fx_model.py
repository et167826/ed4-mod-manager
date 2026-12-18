"""전투 맵의 상태 이펙트(구4 시트 DATA12#36)에 신4 상태 이펙트 그림을 더한 Lantern 팩 모델.

팩에는 make_pack.py 가 write() 로 넣음. 엔진은 lua/battle_fx4.lua 가 'pose n' 으로 그린다.

구4 DATA12#36(240칸) = 전투 효과 오브젝트(쓰러짐 표, 시전 빛, 타격, 안티매직, 수면, 바인드, 미스트 ...).
칩 0..239 는 'old' = 구4 타일 그대로라 구4 효과는 신4 그래픽에서도 구4 그림으로 그려진다.
그 뒤(240~)에 신4 BATTLE.DAT 시트를 붙이고 신4 프레임표를 pose 로 쓴다 (신4 표는 열 c*4+칸 r, 팩 .frames 와 같은 순서):

  pose   0.. 48   BATTLE#268 (시트 267) 버프 고리·구슬: 0~15 빨강(임팩트), 16~31 파랑(프로텍션), 32~47 하늘(매직 쉴드)
                  각 16프레임 중 0~7 = 걸릴 때 고리, 8~15 = 도는 구슬(8~11 앞, 12~15 뒤)
  pose  64..115   BATTLE#270 (시트 269) 상태이상: 무리 b = 0 흰(슬로우)·8 초록(포이즌)·16 검정(바인드)·
                  24 보라(사일런스)·32 주황(컨퓨전) — b = 덮는 무늬, b+1~b+4 = 구름; 40~45 수면 구름, 48~51 zzz
  pose 128..135   BATTLE#272 (시트 271) 대쉬 고리 0~7 (신4 대쉬는 고리만)
  pose 144..155   BATTLE#318 (시트 317) 안티매직 고리 0~7, 도는 초승달 8~11 (12~15 는 신4 표에 없음 = 빈 칸)
"""
import os
import struct
import numpy as np
from PIL import Image

NAME = 'BATTLE_FX'
SHEETS = ('DATA12#36',)
OLD_TILES = 240                 # 구4 DATA12#36 타일 수
# (신4 시트, 표, 첫 pose, 프레임 수)
PARTS = ((267, 268, 0, 49), (269, 270, 64, 52), (271, 272, 128, 8), (317, 318, 144, 16))


def write(out, chips_of, res4):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of(태그) = 신4 칩 (n,16,16,4), res4(태그) = 신4 레코드."""
    parts, lines = [np.zeros((OLD_TILES, 16, 16, 4), np.uint8)], []
    base = OLD_TILES
    for sheet, table, first, count in PARTS:
        c = chips_of('BATTLE#%d' % sheet)
        b = res4('BATTLE#%d' % table)
        v = struct.unpack('<%dH' % (len(b) // 2), b)
        for f in range(count):
            fr = v[f * 16:(f + 1) * 16] if (f + 1) * 16 <= len(v) else (0xffff,) * 16
            lines.append('pose %d ' % (first + f) + ' '.join('ffff' if x == 0xffff else '%04x' % (x + base) for x in fr))
        parts.append(c)
        n = len(c)
        pad = (n + 15) // 16 * 16 - n
        if pad:
            parts.append(np.zeros((pad, 16, 16, 4), np.uint8))
        base += n + pad
    a = np.concatenate(parts)
    n = len(a)
    im = np.zeros((16 * ((n + 15) // 16), 256, 4), np.uint8)
    for i in range(n):
        im[(i // 16) * 16:(i // 16) * 16 + 16, (i % 16) * 16:(i % 16) * 16 + 16] = a[i]
    Image.fromarray(im, 'RGBA').save(os.path.join(out, NAME + '.png'))
    with open(os.path.join(out, NAME + '.frames'), 'w', newline='\n') as f:
        f.write('old ' + ' '.join('%04x' % k for k in range(OLD_TILES)) + '\n')
        for line in lines:
            f.write(line + '\n')
    return [(NAME, SHEETS)]
