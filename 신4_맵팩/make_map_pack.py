"""Lantern 신4 맵 팩 만들기.

사용: python -X utf8 make_map_pack.py <구4 게임 폴더(DATA_A.DAT …)> <신4 LIB 폴더> <팩 출력 폴더> [--all | --exclude 장면,…]
(--all = EXCLUDED 장면도 넣음, 비교·시험용. --exclude C#0,C#1 = EXCLUDED 대신 이 장면들만 뺌)
신4 가 다시 만든 맵은 구4 타일·배치 그대로 색만 신4 쪽으로 바꾼다(palette_swap.py, maps.tsv 의 palette 줄과
palette/<구4 타일셋>.txt, 장면마다 방법·뺀 까닭은 palette.tsv).

구4 장면마다 신4 타일셋·합성표 짝을 정하고, 칸 배치가 같은 맵은 신4 가 그 자리에 그린 칸(바닥·칸·위 레이어)을
칸마다 뽑는다. 충돌·높이·칸 값은 구4 그대로(엔진이 구4 맵을 쓰고 그림만 바꾼다).
그림은 모두 신4 로 하고, 소드 길드·마법 길드·알선소 간판(SIGNS)만 구4 그림을 그 칸의 신4 그림 위에 얹는다
(sign_overlays). 신4 exe 가 따로 그리는 자리(거의 투명한 물·폭포, 바닥 없는 그림자)만 구4 타일로 둔다(Coverage).
다만 신4 물(배치 효과표의 물 텍스처, WATER_EFFECT)은 엔진이 그리므로, 그 물로 덮이는 칸은 신4 그림 그대로 둔다(EngineWater).
신4 는 합성 칸 밑에 원본 타일(번호 < 256)을 깔지 않고 바닥 레이어를 깐다. 그래서 바닥이 있는 칸은 원본 타일을
그리지 않는다(엔진 Scene::pack_cell 도 같음).
신4 가 그 자리에 그린 물건의 높이 마스크(합성표 15번째 u16)가 구4 칸과 다른 칸은 장식 대신 구4 칸 값과 같은 번호의
신4 합성으로 그려, 그림이 구4 의 걷는 판정과 맞게 한다(collision.tsv).
배 장면(프라네토스호·정기선)은 배치가 달라도 구4 배치에 신4 타일을 번호대로 깔아 따로 만든다(ship_scenes.py).
신4 배치가 구4 와 많이 다른 맵(SAME_MIN, SAME_HEIGHT_MIN)과 신4 가 새로 지은 왕궁(REBUILT)은 팩에서 뺀다.

신4 MAP.DAT (아카이브 3, 시나리오 머리말 w1 = 배치, w2 = 타일셋, w3 = 합성표):
  타일셋  타일 n개 × 772바이트 = u16 0, u16 플래그(0x8000 불투명, 0x4000 투명 있음, 0 반투명),
          RGB555 16×16(512바이트), 알파 16×16 바이트(0..255). 1024·512·256 타일, 끝에 16바이트가 붙은 것도 있음.
          자홍색 픽셀은 신4 exe 가 따로 그리는 빛·불 자리 표시(New.tiles 에서 지움).
  합성표  1024(또는 512) × 15 u16 = 레이어 타일 14개 + 막힘 마스크. 구4 합성표(512 × 14바이트 + u16)를 u16 으로 넓힌 것.
  배치    'MAP3' + 128×100 칸 × 10바이트:
          [0] 높이  [1] 속성  [2] 비트1 = 합성(아니면 원본 타일)  [3]
          [4] u16 칸 번호(구4 칸 (v>>6) 과 같은 번호 체계)  [6] u16 위 레이어 타일(ffff 없음)  [8] u16 바닥 타일
          그리는 순서: 바닥 → 칸(합성이면 번호 < 256 일 때 그 원본 타일, 다음 레이어 0..13) → 위 레이어.
구4 맵 칸 u16: 낮은 6비트 높이, 0x8000 이상 = 합성 (v>>6)&0x1ff, 0x4000 미만 = 원본 타일 (v>>6)&0xff.

출력(엔진 src/map_pack.h 가 읽는 형식):
  maps.tsv          scene <구4 장면> <신4 타일셋 번호> <신4 합성표 번호> <장식 파일 이름 또는 -> <남김 파일 이름>
  maps.tsv          water <구4 장면> <슬롯> <xs> <ys> <xa> <ya> <xf> <yf> <xp> <yp> <원본 이름>: 엔진이 그리는 신4 물 텍스처
  maps.tsv          anim <구4 장면> <합성> <프레임 수> <걸음> <주기> <멈춤>: 신4 타일 애니메이션(배치 효과표 종류 0,
                    시나리오 op 0c). 합성 c 칸은 c + 걸음×i 프레임으로 그린다(엔진 map_pack.h)
  maps.tsv          oldanim <구4 장면> <x> <y> <레이어> <빼는 색 비트>: 신4 그림 위에 얹는 구4 합성 레이어(op 24 프레임을
                    따름, OLD_ANIM_OVER), 빼는 색은 구4 가 그린 바탕
  water/NAME.png    물 텍스처 원본 64×64 RGB(신4 배치 80..83 줄의 4×4 칸)
  water/sea.png, water/sea_pal.png  효과 종류 24(이계 공간)의 빛 그림 256×256(값은 빨강)과 색 512×64(알파 = 불투명도)
  tiles/tNNN.png    타일셋, 16타일씩 한 줄, RGBA
  tiles/tNNN.mask   줄마다 '타일 비트'(16진, 비트 256개 = 64자리, 픽셀 0 이 첫 자리 맨 위 비트): 플래그 0x20 타일의
                    색 비트 15 픽셀(합성 겹치기에서 밑 레이어를 지우는 자리)
  tiles/tNNN.flags  줄마다 '타일 플래그'(16진): 타일 첫 u16 낮은 바이트의 물 비트 0x66(없는 타일은 줄 없음)
  comp/cNNN.txt     합성표 1024줄, 줄마다 레이어 14개(16진 u16)
  floor/tNNN_cNNN.txt  칸 값 → 기본 바닥 타일(신4 배치 통계): 줄마다 '키 바닥'(16진, 키 = 합성이면 0x8000|번호,
                    원본이면 번호), 바닥 fffd = 그 값은 구4 타일로 그림
  deco/<맵>_<배치>.bin  128×80 칸 × u16 5개(구4 원래 칸 값, 바닥, 칸, 위, 위 레이어 깊이): 칸 = 0x8000|합성 번호 /
                    원본 타일 번호, ffff = 없음, 칸 fffe = 이 칸은 장식 안 씀(높이가 다름), fffd = 구4 타일로 그림(신4 가
                    거의 투명: 물·폭포는 신4 exe 가 따로 그린다). 신4 바닥 0 은 없음으로 바꿈.
                    위 레이어 깊이 = 신4 칸 바이트 [1](위 레이어가 있는 칸에서만 뜻이 있음, ffff = 위 레이어 없음): 그 깊이
                    이하의 인물 조각을 위 레이어가 가린다. 0 은 그림자처럼 인물 밑, 0x4d 는 나무 윗부분처럼 늘 위.
                    구4 합성 레이어 깊이(칸 높이 + 레이어)와 같은 눈금이다(구4 물건을 신4 가 위 레이어로 옮긴 칸에서
                    가장 흔한 차이가 0).
  keep/<장면>.txt   간판 칸: 줄마다 'x y sign 타일:깊이 …' = 그 칸의 신4 그림 위에 얹을 구4 타일과 합성 레이어
                    깊이(원본 타일은 0). 타일이 없는 줄은 칸 전체를 구4 로 그림
  report.tsv        구4 맵마다 짝 지은 배치와 일치율, 뺀 맵
  collision.tsv     장면마다 신4 장식과 구4 높이 마스크가 다른 칸 수(장식 대신 같은 번호 합성으로 그린 칸)와
                    같은 번호 합성도 마스크가 달라 남은 칸 수
  keep.tsv          장면마다 구4 간판 칸 수, 자리표시라 구4 로 그리는 칸 수와 그중 신4 가 아무것도 그리지 않는 칸(맵 바깥) 수,
                    신4 문장을 옆 벽 칸으로 덮은 칸 수, 신4 가 비운 구4 물건 칸 수, 구4 배치에 맞춘 신4 바닥 무늬 칸 수
  changes.tsv       장면마다 문장 덮기·바닥 무늬 맞추기로 바꾼 자리(이어진 칸 덩어리의 가운데 칸과 칸 수)
"""
import hashlib
import os
import struct
import sys
from collections import Counter, defaultdict

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), '신4_스프라이트팩'))
import ed4lib  # noqa: E402
import ed4dec  # noqa: E402
import palette_swap  # noqa: E402
import ship_scenes  # noqa: E402

FILES = ['DATA_%s' % c for c in 'ABCDEFGHIJ'] + ['DATA10', 'DATA11', 'DATA12', 'DATA13']
# 엔진 기본 팔레트 16색 (B,R,G 4비트), 12~15 는 장면마다
BASEPAL = bytes.fromhex('0000000c0106010d04070b0c0503090e060b030f090d0e0e060e0a030a06000602050204') + bytes(12)
W, H = 128, 80

# 장식을 쓰는 맵: 배치 전체 칸 값 일치율·높이 일치율 하한
DECO_CELL, DECO_HEIGHT = 0.7, 0.97
# 신4 합성표가 구4 합성표와 이 비율 이상 같아야 번호대로 그린다(장식 맵은 바뀐 칸에만 번호를 쓰므로 낮게)
COMP_MIN, COMP_MIN_DECO = 0.75, 0.5
# 신4 가 다시 만든 맵은 팩에서 빼고 구4 그림 그대로 둔다: 가장 같은 신4 배치의 높이+칸 일치율이나
# 높이 일치율이 하한보다 낮은 맵, 그리고 필딘 왕궁(A#23, 신4 가 전부 새로 지음)
SAME_MIN, SAME_HEIGHT_MIN = 0.8, 0.9
REBUILT = {'A#23'}
# 신4 가 다시 만든 맵은 구4 타일·배치 그대로 두고 색만 신4 쪽으로 바꾼다(palette_swap.py, palette.tsv). 그러지 않는 장면:
PALETTE_SKIP = {
    # B#19·G#108 과 같은 맵(배치 246)의 온통 푸른 판인데 신4 에는 그 판이 없어 낮 색이 된다
    'D#63': '신4 에 같은 판이 없음(B#19 맵의 푸른 판)',
}
# 신4 에 같은 그림이 없는 장면: C#8 은 C#2 마을의 눈 덮인 판인데 신4 배치(211)에는 여름 타일셋만 있다.
# D#71(진실의 섬에서 보는 묘지 영상)은 F#18 묘지의 온통 푸른 판인데 신4 에는 제 색 타일셋(29)만 있다
NO_NEW4_LOOK = {'C#8', 'D#71'}
# 구4 물 칸의 높이 마스크가 이 값보다 작으면 물 면·물풀(울트 냇물 1·5·9·d·1d), 크면 서 있는 물건(등잔 받침 81·101)
WATER_LOW_MASK = 0x20
# 신4 칸 그림이 이 비율보다 덜 덮으면 구4 타일로 그린다(물·폭포 자리표시)
KEEP_BELOW = 0.5

# 신4 그림으로 바꾸지 않고 구4 그대로 두는 장면(장소별). 신4 배치가 같아도 신4 그림이 구4 와 어울리지 않는 곳.
EXCLUDED = {
    # 필딘
    'A#10', 'A#14', 'A#15', 'A#16', 'A#26', 'A#27',
    # 울트 마을
    'A#0', 'G#120',
    # 보른
    'B#0', 'B#1',
    # 뉴보른
    'B#2', 'B#3',
    # 베네키아 수도원
    'B#9', 'B#10', 'B#14', 'G#96',
    # 가든힐
    'B#18',
    # 기아(마을·술집·하숙)
    'C#20', 'C#21', 'C#22',
    # 기아 공장
    'C#28', 'C#29', 'C#30', 'C#31', 'C#32', 'C#37', 'G#92',
    # 바로아
    'D#0', 'D#1',
    # 바로아 쪽 건물(에밀리·노만), 세타 항구(바로아행 정기편)
    'D#14', 'D#18',
    # 발크드
    'E#11', 'E#12', 'E#13', 'E#14',
    # 발크드 신전
    'E#21', 'E#25', 'E#26', 'E#27', 'E#28', 'E#29', 'E#30', 'E#35', 'G#79',
    # 브리작
    'F#5', 'F#6', 'F#10', 'F#14', 'G#83',
    # 카나피아
    'F#34',
    # 추운 코르나(강 얼음 C#0, 눈 C#2)
    'C#0', 'C#2',
    # 키트 바닷가(스코티아 쪽)
    'E#2', 'E#3', 'E#9', 'G#116',
    # 현자의 관(건물은 괜찮고 동굴 쪽이 어긋남)
    'A#34', 'A#35', 'G#112',
}

# 신4 가 길드·상점 간판 둘레 벽에 그린 문장(모험가 길드의 금빛 교차검, 교회·마법의 저울·십자). 구4 간판(SIGNS)을
# 얹는 곳에서 신4 문장이 따로 보이므로, 이 그림이 든 장식 칸은 같은 줄 옆의 벽 칸으로 덮는다(emblem_cover).
# (신4 타일셋, 타일 번호): 그림을 확인한 곳. 다른 타일셋의 같은 그림은 모양으로 찾는다(Emblems).
EMBLEM_REFS = [
    (357, 0x200), (357, 0x201), (357, 0x210), (357, 0x211),    # 금빛 교차검 2×2 (B#2 뉴보른 SWORD 밑)
    (13, 0x16a), (13, 0x16b), (13, 0x17a), (13, 0x17b),        # 같은 교차검 주황 판 (D#0 바로아 SWORD 밑)
    (25, 0x1a9), (25, 0x1aa), (25, 0x1b9), (25, 0x1ba),        # 같은 교차검, 빛 자리표시가 섞인 판 (E#12 발크드 SWORD 밑)
    (467, 0x203), (467, 0x204), (467, 0x213), (467, 0x214),    # 저울 2×2 (F#5 브리작 MAGIC 밑)
    (427, 0x2a5), (427, 0x2a6), (427, 0x2b5), (427, 0x2b6),    # 저울 2×2 다른 틀 (A#14 필딘 MAGIC 옆)
    (467, 0x234), (427, 0x2d6),                                # 십자 (MAGIC 양옆)
]
# 신4 가 벽에 건 판(위 레이어) 중 구4 에 없는 것: 위 레이어만 빼서 밑 벽이 보이게 한다(emblem_cover).
BOARD_REFS = [
    (8, 0x220), (8, 0x221), (8, 0x230), (8, 0x231),            # 화살 꽂힌 원판 2×2 (B#0 보른 SWORD 옆 벽)
    (8, 0x224), (8, 0x225), (8, 0x234), (8, 0x235),            # 같은 원판 다른 판 (B#0 보른 마법 길드 방 벽)
]
EMBLEM_MASK, EMBLEM_CORR = 0.75, 0.9
# 기본 바닥(floor_table)을 타일 하나가 아니라 무늬(floor_textures)로 세어 고르는 신4 합성표. 신4 바닥은 여러 타일이
# 되풀이되는 무늬라 무늬 안의 타일 하나하나는 드물고, 타일 하나로 세면 다른 무늬의 몇 칸이 이긴다. 합성표 102(기아
# 술집·하숙, 배치 210): 원본 타일 28 밑은 흙 바닥 무늬가 41칸인데 타일 하나로는 푸른 돌 바닥 15c(6칸)가 가장 많아,
# 술집 카운터 왼쪽 계단 옆 칸과 카운터 둘레 길이 푸른 돌로, 방바닥(fa)이 신4 에 없는 판자로 그려졌다.
# 모든 합성표에 쓰면 같은 칸 값을 방마다 다른 바닥으로 깐 맵(브리작 창고 F#14: 합성표 97)에서 다른 방의 바닥이 이겨
# 오히려 어긋나므로, 확인한 합성표만.
FLOOR_BY_TEXTURE = {102}
# 신4 가 치우거나 옮긴 구4 물건 덩어리로 보는 최대 칸 수(장식 맵, removed)
OBJECT_MOST = 100
# 구4 간판에서 이만큼(가로 칸) 안의 문장 칸은 간판이 붙은 벽으로 덮는다(emblem_cover)
EMBLEM_NEAR = 6
# 땅 무늬 조각 바꾸기(floor_fragments, floor_textures):
#   FLOOR_PERIOD 무늬 자리 주기(신4 땅 무늬 2·3칸의 공배수), FLOOR_JOIN 두 타일을 한 무늬로 보는 맞닿은 횟수 비율,
#   FLOOR_CUT 테두리 없이 잘린 무늬로 볼 가장자리 칸 비율, FLOOR_OPEN 열린 땅의 조각으로 볼 둘레 비율,
#   FLOOR_MINOR 조각 무늬 칸 수 상한(둘레 무늬 칸 수에 대한 비율), FLOOR_EMPTY 빈 칸 레이어로 볼 불투명 픽셀 비율,
#   FLOOR_PIECE_MOST 조각 최대 칸 수, FLOOR_PLAIN 되풀이 무늬로 볼 비율
FLOOR_PERIOD, FLOOR_JOIN, FLOOR_CUT, FLOOR_OPEN, FLOOR_MINOR, FLOOR_EMPTY = 6, 0.7, 0.8, 0.5, 0.3, 0.05
FLOOR_PIECE_MOST, FLOOR_PLAIN = 300, 0.7
# 그늘진 타일(shaded_tiles): 밝은 타일에 대한 평균 밝기 비율 상한, 무늬 상관 하한, 오차 상한(0~255)
SHADE_MOST, SHADE_CORR, SHADE_ERR = 0.85, 0.96, 8.0
# 물건 타일로 볼 불투명 픽셀 수 하한(shadow_once, LostShade)
OBJECT_PIXELS = 16
# 신4 가 안 쓰는 번호라 구4 로 그릴 덩어리 최소 칸 수
STALE_MIN = 8
# 번호로만 그리는 칸의 바닥(number_floors): FLOOR_SEEN 바닥이 비치는 픽셀 비율, FLOOR_AROUND 이웃 중 바닥이 있는 칸 비율,
# FLOOR_SHARE 견줄 이웃 바닥의 최소 비율, FLOOR_FAR 딴 바닥으로 볼 평균색 차이, FLOOR_LIKE 같은 바닥 무늬로 볼 평균색 차이
FLOOR_SEEN, FLOOR_AROUND, FLOOR_SHARE, FLOOR_FAR, FLOOR_LIKE = 0.05, 0.6, 0.08, 40, 12
# 그중 바닥을 채우지 않는 합성: 신4 합성표 → {번호}
FLOOR_NONE = {
    95: {0x81ad},    # 바로아 성 앞(D#14) 기둥 몸통: 양옆 틈의 검정이 벽 그늘
}
# 자리표시·바닥 없는 칸 채우기(fill_placeholders, fill_floor): 그림을 찾는 거리
FILL_NEAR = 4
# 신4 그림으로 바꾸지 않고 구4 물건을 그대로 두는 자리: 구4 맵 → [(x, y), ...]
HOLD = {
    'B#4': [(119, 67), (120, 67), (119, 68), (120, 68)],     # 보른 화단의 큰 바위
    # 도쿠스 북쪽 담 아래 자갈(구4 높이 6, 마스크 1): 신4 는 그 자리에 담 아랫면 타일 c2(높이 7)를 두었는데, 신4 담은 이
    # 칸만 빼고 모두 구4 칸이라 그 타일만 땅 위에 검은 네모로 남는다
    'D#35': [(19, 6)],
}
# 구4 그대로(구4 타일) 그리는 구역: 구4 맵 → [(x0, y0, x1, y1), ...] (x1·y1 은 포함 안 함). 구4 맵 자체가 부서진
# 모습인데 신4 는 같은 배치를 멀쩡하게 다시 지었고 신4 에 부서진 판 배치가 없는 곳.
OLD_AREA = {
    # 베네키아 수도원 종탑 꼭대기: 구4 는 무너진 지붕·돌무더기·뚫린 바닥(이 장면 대사도 부서진 종탑을 말함), 신4 배치
    # 189 는 멀쩡한 종탑이고 이 구역과 맞는 다른 신4 배치가 없다(값 일치 0.52, 다른 배치는 0.01 이하)
    'B#11': [(0, 0, 24, 16)],
    'G#97': [(0, 0, 24, 16)],
}
# 신4 그림을 옮겨 그리는 자리: 구4 맵 → [((원래 x, y), (옮길 x, y), 너비, 높이), ...]
MOVE = {
    # 보른 부두 길가 큰 바위(2x2, 아랫줄이 막음) 자리에 신4 계선주(2x2, 아랫줄이 막음, 같은 발자국)
    'B#4': [((47, 39), (52, 33), 2, 2)],
}
# 신4 exe 가 물을 그리는 자리의 타일: 신4 타일셋 → 타일 번호. 신4 는 물 칸에 물 밑바닥(돌 바닥 레이어)을 깔고, 칸
# 레이어로는 완전히 투명한 타일(bb)이나 반투명 그림자·물가 타일(ca·9b·ab 검정, 55·8e 푸른빛)만 둔다. 물은 exe 가 따로
# 그린다. 바닥이 있어 Coverage 로는 덮인 칸으로 보이므로, 칸 레이어가 모두 이 타일이고 위 레이어가 없는 칸은 구4
# 타일(물)로 그린다. 바로아(타일셋 13, D#6): 구4 의 물길·바다 자리가 모두 그런 칸(신4 높이 0)이고, 신4 그림으로 두면 물
# 없이 마른 돌 바닥이나 그림자 진 돌 바닥만 남는다. 엔진이 신4 물(EngineWater)로 덮는 칸은 빼고.
WATER_TILES = {
    13: {0xbb, 0xca, 0x9b, 0xab, 0x55, 0x8e},
}
# 구4 에서 물인 칸 값: 구4 맵 → 칸 값(원본 타일 번호, 합성은 0x8000|번호). 물 높이(0, 물보라는 1)의 이 칸은 구4 타일로 그린다.
# 바로아는 섬·건물 둘레 물길의 그늘 진 물(69·6d·6e·6f·7d·7e·7f·9b)과 물결(bb·ca, 합성 1ea·1ec·1ee)을 신4 가 물에 잠긴
# 벽돌 벽·돌 바닥으로 다시 그린 곳이 있어, 신4 그림으로 두면 물 대신 벽과 돌이 보인다. 물에 닿은 벽 밑동(59·49 등)은
# 신4 벽 그대로.
# 장식 파일이 없는 장면(신4 배치가 달라 칸 번호로만 그리는 장면)은 keep 파일에 이 칸을 통째로 구4 로 그리는 줄을 넣는다.
_BARROA_WATER = {0x69, 0x6d, 0x6e, 0x6f, 0x7d, 0x7e, 0x7f, 0x9b, 0xbb, 0xca, 0x81ea, 0x81ec, 0x81ee}
WATER_OLD = {
    'D#6': _BARROA_WATER,
}
# 구4 물 칸 번호 중 신4 합성표의 같은 번호가 물이 아닌 것: 구4 맵 → {칸 값}. 신4 배치가 그 자리에 엔진 물을 둔 칸은
# 신4 배치 그림으로 그린다(아래 new_water). 번호를 이 합성표의 다른 신4 배치가 쓰고 있어 '쓰지 않는 번호' 규칙에 걸리지 않는다.
NEW_WATER_OLD = {
    # 필딘 도서관 해자: 구4 물 합성 12e(op 24 로 도는 물결). 신4 합성 12e 는 분홍 점이 박힌 검은 타일 c0 두 장이라
    # 구4 번호로 그리면 해자가 검게 나오고, 엔진은 op 24 칸을 구4 타일로 돌린다. 신4 배치 180 은 그 자리에 물 1f5(슬롯 5).
    'A#18': {0x812e},
}
# 신4 가 뺀 구4 물건을 신4 그림 위에 구4 타일로 얹는 자리: 구4 맵 → [(x0, y0, x1, y1, 얹는 것), ...] (x1·y1 은 포함
# 안 함). 구역 안 칸은 신4 가 그 자리에 그린 그대로 그리고(장식을 안 쓰는 칸이 다른 자리 그림을 빌려 오지 않게), 그 위에
# 구4 레이어를 keep 파일의 sign 줄로 얹는다. 얹는 것:
#   'part'  합성 레이어 1 이상 중 반투명 타일(불투명 픽셀 OBJECT_OPAQUE 미만)만: 빨래·줄처럼 바닥 위에 걸린 물건.
#           구4 가 그 칸에 같이 둔 불투명 바닥 타일은 얹지 않는다.
#   'all'   합성 레이어 1 이상 전부, 높이가 신4 와 다른 원본 타일 칸은 타일 전체: 불투명한 돌 탁자.
OLD_OBJECTS = {
    # 울트 마을 북쪽 다리 밑 냇물의 널다리 위 바구니(구4 합성 333 의 레이어 2): 신4 는 바구니를 뺌. G#121 은 같은 맵
    'A#1': [(39, 28, 40, 29, 'part')],
    'G#121': [(39, 28, 40, 29, 'part')],
    'D#6': [
        (47, 37, 49, 40, 'all'),      # 가운데 섬 돌 탁자(구4 원본 타일 50, 높이 7): 신4 는 의자 둘만 두고 탁자를 뺌
        (35, 60, 42, 69, 'part'),     # 남쪽 마당 빨래 줄 세 줄(신4 는 빈 마당에 말뚝 둘)
        (64, 53, 72, 57, 'part'),     # 동쪽 물가 벽의 빨래(신4 는 맨 벽)
    ],
}
OBJECT_OPAQUE = 0.95
# 합성 마스크 비트 0(높이 L+0)만 다른 칸을 같은 칸으로 보는 구4 맵(울트·치브리 마을, 진실의 섬 마당). 비트 0 은 칸 높이 L 까지 이미 단단하므로 걷는 판정에
# 아무 일도 안 한다. 울트 풀밭은 구4 가 원본 타일 땅(마스크 0)·풀 합성(1)을, 신4 가 풀 합성(1)·원본 타일 땅(0)을 제각각
# 두어, 그 칸들이 장식을 안 쓰고 구4 번호 그림으로 그려져 풀밭 가장자리에 네모 격자가 생긴다(A#31·G#105 치브리 마을도 같음).
# 모든 맵에 켜면 가구 칸(바로아
# 술집 의자·탁자 등)이 신4 그림을 빌려 와 조각이 섞이므로 확인한 맵만.
MASK_BIT0_SAME = {'A#1', 'G#121', 'A#31', 'G#105', 'D#25'}
# 신4 가 맨물(엔진 물이 칸의 WATER_BARE 이상)로 그린 자리에 구4 가 둔 물 위 물건을 얹는 구역: 구4 맵 → [(x0, y0, x1, y1)].
# 걷기는 구4 그대로라 그 칸이 막혀 있는데 신4 그림에는 아무것도 없어 보이지 않는 벽이 된다. 얹는 타일은 water_object.
WATER_OBJECTS = {
    # 울트 마을 냇물·북쪽 못가: 갈대(ca·da), 연잎(2b), 말뚝(7a·f7), 그루터기(d9). 수초 칸은 op 24 로 돌지 않는다
    # (울트의 op 24 는 물 f9·105 뿐).
    'A#1': [(0, 0, 128, 80)],
    'G#121': [(0, 0, 128, 80)],   # 울트 마을 엔딩(같은 배치 177)
    # 가든힐 물속 돌무더기(f0·f1·07, 마스크 3). 다른 후보는 뺐다: 코르나 얼음굴 C#16 은 신4 가 제 고드름을 따로 두었고,
    # 스코티아굴 E#44 는 그 슬롯이 빛나는 바닥, 동굴 B#43·키트 E#10·바로아 D#6 은 기슭 조각이다.
    'B#21': [(0, 0, 128, 80)],
}
WATER_BARE = 0.97
# 신4 배치 그림을 그대로 그리는 구역: 구4 맵 → [(x0, y0, x1, y1), ...]. 구4 와 신4 의 짜임이 달라 장식을 안 쓰는 칸이
# 다른 자리 그림을 빌려 와 조각이 뒤섞이는 곳.
NEW_AREA = {
    # 울트 마을 북쪽 동굴 못: 신4 는 못 바닥을 높이 5 로 낮춰 다시 깔아(원본 타일 256 번 이상) 장식을 못 쓰고, 구4 번호로
    # 그리면 신4 타일셋에 남은 옛 조각(검은 동굴 안·물방울·물결)과 신4 물이 칸마다 섞인다. 구4·신4 모두 벼랑과 막힌 물
    # 칸(마스크 있음)에 둘러싸인 못이다.
    'A#1': [(33, 6, 42, 17)],
    # 바로아 북동쪽 무기점 건물 왼쪽 줄: 구4 는 야자 화분을 둔 돌 턱 계단, 신4 는 청록 돌길과 건물 기둥이라 갈색 바닥
    # 조각·벽돌·화분이 섞여 그려졌다
    'D#6': [(66, 25, 69, 38)],
    # 진실의 섬 마당(D#22) 구멍 둘레 포장길: 구멍으로 내려가는 비탈(합성 마스크)이라 장식을 안 쓰고 구4 그림으로 남는다
    'D#25': [(108, 24, 119, 38), (110, 38, 116, 43)],
    # 진실의 섬 지하(D#23·D#24) 북서쪽 내려가는 계단: 구4 는 단마다 다른 바닥, 신4 는 돌 계단이라 조각이 섞인다
    'D#26': [(70, 5, 74, 9)],
}
# 장식을 안 쓰는 칸이 다른 자리 그림을 빌려 와 홀로 튀는 칸을 신4 배치 그림으로: 구4 맵 → [(x, y), ...].
# 아래 COPY_PICTURE 와 함께 다른 규칙을 다 적용한 뒤에 그리고, 이 칸들이 다른 칸이 빌려 가던 그림을 바꾸지 않게 한다.
NEW_SPOT = {
    # 바로아 북동쪽 돌 턱 밑 (67,38): 구4 는 화분 받침 밑동(합성 153), 신4 는 청록 바닥
    'D#6': [(67, 38)],
}
# 신4 가 그린 칸 그림을 다른 칸에 옮겨 그림: 구4 맵 → [((원래 x, y), (옮길 x, y), 너비, 높이), ...]. 옮기는 그림은
# 원래 칸이 엔진에서 그려지는 그대로(빌려 오는 칸이면 빌려 온 그림).
COPY_PICTURE = {
    'F#7': [
        # 브리작 도구점(x 62~65, 55~57 줄): 구4 는 선반 두 줄(54~55) 밑에 벽 두 줄(56~57)과 물병 간판, 신4 는 선반을 한 줄로
        # 줄여 벽과 간판이 한 줄 위(55~56)에 있다. 높이가 같은 55 줄만 신4 그림이 되어 간판 윗부분이 두 번 나온다.
        # 선반 아랫줄은 같은 짜임의 왼쪽 가게(53~56, 55) 그림으로, 벽 윗줄은 신4 의 55 줄을 한 줄 내려서, 벽 아랫줄은 간판
        # 양옆만 왼쪽 가게(53, 57) 그림으로(간판 아랫부분 63~64 는 제자리).
        ((53, 55), (62, 55), 4, 1), ((62, 55), (62, 56), 4, 1),
        ((53, 57), (62, 57), 1, 1), ((53, 57), (65, 57), 1, 1),
    ],
    'C#23': [
        # 기아 대장간 안쪽 화로(구4 x 109~111, 52~55 줄, 그 위 들보 51 줄, 왼쪽 삽, 뒤 벽 굴뚝 구멍 x 111, 49~50 줄): 신4 는
        # 화로를 세 줄 위(49~52 줄)에 두고 들보를 뺐다. 같은 칸 값·짜임인 북쪽 화로(78~81, 9~13 줄, 굴뚝 구멍 81, 7~8 줄)
        # 그림으로.
        ((78, 7), (108, 49), 4, 7), ((79, 9), (112, 51), 1, 1),
        # 그 위 48 줄 x 108~112 의 들보와 46~47 줄 x 110~111 의 굴뚝(신4 화로 자리에 딸린 것): 구4 는 민 벽. 같은 무늬
        # 자리(가로 4 칸·세로 4 줄 주기)의 민 벽 그림으로.
        ((96, 46), (108, 46), 2, 3), ((98, 46), (110, 46), 2, 2), ((98, 44), (110, 48), 2, 1),
        ((96, 48), (112, 48), 1, 1),
        # 들보 위 굴뚝 구멍 줄(49~50 줄 x 108~112): 북쪽 화로 그림은 굴뚝 뒤가 어두운 벽이고 x 112 에는 신4 화로 벽이
        # 남는다. 같은 칸 값의 굴뚝 구멍(81, 25~26 줄)은 신4 도 민 벽 앞 굴뚝이라 그 줄 그림으로.
        ((78, 25), (108, 49), 5, 2),
        # 그 오른쪽 수레(구4 x 113~115, 48~52 줄)와 들보 오른쪽 끝 기둥머리(구4 113, 51): 신4 는 기둥을 x 113 의 48 줄부터
        # 세워 기둥머리가 수레 위 끝(113, 48)에 오고 수레 왼쪽 줄이 기둥에 가린다. 수레 왼쪽 줄은 같은 값의 수레(64, 34~36)
        # 그림으로, 기둥머리는 51 줄로.
        ((64, 34), (113, 48), 1, 3), ((113, 48), (113, 51), 1, 1),
    ],
    'E#22': [
        # 발크드 안뜰 비석(x 47~49, 43~50 줄)과 그 왼쪽 그림자(x 46, 48~50 줄): 구4 는 걸어 다니는 빈 잔디. 같은 무늬
        # 자리(가로 4 칸·세로 4 줄 주기)의 잔디 그림으로.
        ((51, 43), (47, 43), 1, 8), ((44, 43), (48, 43), 1, 8),
        ((45, 43), (49, 43), 1, 4), ((45, 43), (49, 47), 1, 3), ((45, 50), (49, 50), 1, 1),
        ((50, 48), (46, 48), 1, 3),
    ],
    'D#7': [
        # 세타 등대 계단 위 짧은 돌기둥(x 87, 머리 6 줄·몸 7 줄): 구4 기둥머리 칸(합성, 마스크 1)은 신4 가 아무것도 두지
        # 않은 바닥이라 신4 바닥만 남고 몸만 뚜껑 없이 선다. 같은 짜임(머리 마스크 1, 몸 높이 12)의 서쪽 돌기둥 머리(82, 9) 그림으로.
        ((82, 9), (87, 6), 1, 1),
    ],
    'E#10': [
        # 키트 배 뱃머리 갑판의 신4 사슬 쇠기둥 둘(x 91·100, 16~17 줄): 구4 는 갑판 가장자리(16 줄)와 낮은 네모 블록(17 줄)
        # 이라 걸어 다닌다. 같은 값의 가장자리(92·99, 16)와 블록(90·101, 19) 그림으로.
        ((92, 16), (91, 16), 1, 1), ((90, 19), (91, 17), 1, 1),
        ((99, 16), (100, 16), 1, 1), ((101, 19), (100, 17), 1, 1),
    ],
    'D#6': [
        # 바로아 북동쪽 무기점 건물의 두 벽 줄 왼쪽 끝 돌기둥 벽을 그 왼쪽 두 칸(구4 는 높은 벽돌 턱·벽, 신4 는 청록
        # 바닥)에도. 아래 줄은 맨 왼쪽 기둥을 두 칸 더 아래로(구4 의 ┌ 자 턱): 기둥머리 셋, 기둥 몸 셋.
        ((68, 26), (66, 26), 2, 4), ((68, 31), (66, 31), 2, 4),
        ((68, 31), (66, 32), 1, 1), ((68, 31), (66, 33), 1, 1), ((68, 32), (66, 34), 1, 3),
        # 물길 오른쪽 청록 마당·그 동쪽 돌 턱 밑의 구4 의자(합성 120 또는 160 위에 153, 마스크 3): 신4 는 그 자리에
        # 의자를 두지 않아 빌려 온 벽돌 조각이 남는다. 가운데 섬 돌 탁자 옆 같은 값의 의자 (50, 37~38) 그림으로.
        ((50, 37), (60, 32), 1, 2),
        # 그 동쪽 돌 턱 밑 구4 화분(x 67, 35~37 줄, 합성 140·150·160): 오른쪽 기둥 위 신4 화분(x 70, 합성 190·150·160)
        # 그림으로. 화분 받침·밑동은 같은 값 칸 (70, 35~36) 그대로, 꽃 윗부분은 PUT_TILE 로.
        ((70, 35), (67, 36), 1, 2),
        # 서쪽 물품 창고 앞 나무 상자 넷 중 (10~11, 31~32) 상자: 신4 는 그 자리에 상자가 없어 윗면 칸(구4 f407·f447)이
        # 바닥만 된다. 같은 값의 (8~9, 30) 상자 윗면 그림으로.
        ((8, 30), (10, 31), 2, 1),
        # 북동쪽 사슬 기둥 사이 두 아치 중 위 아치(87~88, 28): 신4 는 아래 아치(87~88, 32)만 두었다. 같은 그림으로.
        ((87, 32), (87, 28), 2, 1),
        # 남동쪽 마법 길드 줄(신4 그림): MAGIC 간판 오른쪽(64, 55~56)에 왼쪽 끝과 같은 크림색 블록을 하나 더
        ((61, 55), (64, 55), 1, 2),
    ],
}
# 바닥은 신4 배치 그대로 두고 칸 레이어만 구4 칸 번호의 신4 그림으로 그리는 칸: 구4 맵 → [(x, y), ...]. 신4 가 치운 구4 물건은
# 높이 마스크가 달라 구4 번호로 그리지만, 그 옆 그림자 칸은 마스크가 같아 신4 배치의 빈 바닥이 되어 그림자가 물건 칸
# 경계에서 잘린다. COPY_PICTURE 와 같은 단계에서 적용.
OLD_NUMBER = {
    # 브리작 북서쪽 창고 마당의 나무 상자 윗면 둘(신4 배치에 이 상자 그림이 없어 LostShade 의 위아래 짝에 안 걸림)
    'F#7': [(44, 25), (45, 25), (43, 29), (44, 29)],
    'D#7': [
        # 세타 술통 왼쪽 그림자(구4 원본 타일 2, 신4 2 도 같은 그림자). 장식을 쓰는 장면은 항만 D#3 뿐
        (113, 22), (113, 24), (115, 25), (70, 57), (70, 59), (51, 72),
        # 창고 남쪽 겹친 두 술통이 만나는 칸(합성 f6 = 뒤 술통 오른쪽 밑 + 앞 술통 오른쪽 위): 신4 는 이 자리에 다른 술통의
        # 왼쪽 밑(합성 84)을 두어 앞 술통이 잘리고 검은 그림자 네모가 남는다
        (120, 25),
        # 창고 술통 왼쪽 밑(합성 84): 빌려 오는 첫 장식 칸(19,11)에 바닥이 없어 갈색·검정 원본 타일 84 가 비친다
        (118, 11), (123, 27), (121, 28),
        # 그 밖에 구4 물건(병 상자·나무 상자·기둥·술통)이 남은 자리의 왼쪽 그림자(구4 원본 타일 2·14·16·23, 신4 도 같은 그림자).
        # 오른쪽 칸의 물건을 신4 가 치우거나 옮긴 곳만
        (86, 7), (115, 8), (32, 9), (35, 10), (32, 11), (69, 11), (81, 11), (33, 12), (30, 13),
        (37, 13), (55, 15), (109, 17), (81, 18), (38, 19), (99, 19), (59, 20), (13, 21), (98, 21),
        (90, 22), (123, 23), (23, 24), (56, 24), (19, 25), (25, 25), (29, 25), (57, 25), (22, 26),
        (119, 28), (82, 31), (78, 32), (82, 32), (34, 42), (21, 45), (18, 46), (21, 47), (33, 49),
        (33, 50), (57, 51), (23, 53), (72, 54), (33, 55), (48, 55), (73, 56), (84, 57), (48, 58),
        (58, 64), (7, 66), (58, 66), (81, 66), (87, 66), (50, 67), (7, 68), (57, 69), (8, 70),
        (14, 70), (15, 72), (12, 73), (57, 73), (84, 73), (12, 74), (12, 75),
        # 구4 나무 상자 윗면(합성 1d0·1d1, 마스크가 없어 신4 빈 바닥이 됨): 아랫면(원본 타일 ac·ad)만 남은 곳
        (13, 17), (14, 17), (124, 22), (125, 22), (24, 23), (25, 23), (26, 24), (27, 24), (30, 24),
        (31, 24), (23, 25), (24, 25), (58, 50), (59, 50), (49, 54), (50, 54), (54, 66), (55, 66),
        (15, 69), (16, 69), (57, 70), (16, 71), (17, 71), (58, 72), (59, 72),
    ],
}
# 구4 물건에 딸린 그림자·조각을 되살리는 규칙(LostShade)에서 빼는 것: 구4 맵 → 칸 (x, y) 또는 칸 번호. None 은 맵 전체.
LOST_SKIP = {
    'A#1': {(49, 18)},               # 울트 풀숲: 신4 풀숲은 둘레 풀밭에 녹아들어 그림자 네모만 뜬다
    'B#5': {(94, 65), (110, 72)},    # 뉴보른 부두: 구4 는 높은 통, 신4 는 납작한 생선 바구니
    'A#17': {0x80dc},                # 필딘 벽 윗단: 신4 는 벽을 한 줄로 줄여 그려 윗줄이 딴 벽돌로 남는다
    'A#18': {0x8080},
    'D#26': None,                    # 진실의 섬 지하: 신4 가 바닥 높낮이를 고르게 다시 깐 곳
}
# 신4 배치가 메우거나 치운 구4 지형을 구4 칸 번호의 신4 그림으로만 그리는 칸(신4 배치의 바닥·위 레이어는 안 씀): 구4 맵 →
# [(y, x0, x1), ...] (x1 포함 안 함). 같은 단계에서 적용. 타일셋에는 그 번호의 신4 그림이 남아 있다.
OLD_PICTURE = {
    # 진실의 섬 마당(D#22)의 무너진 구멍: 신4 는 포장길로 메웠다. 구멍 아래의 포장길은 NEW_AREA
    'D#25': [(25, 114, 118), (26, 111, 119), (27, 110, 119), (28, 109, 119), (29, 109, 118), (30, 110, 117),
             (31, 110, 113)],
    'D#26': [
        # 진실의 섬 지하(D#23·D#24): 그 구멍 밑에 쌓인 흙더미(신4 는 빈 바닥)
        (69, 95, 96), (69, 102, 103), (71, 99, 102), (72, 94, 96), (72, 98, 103), (73, 92, 103), (74, 92, 103),
        (75, 92, 102), (76, 92, 93),
        # 그 위 한 단 낮은 바닥의 북쪽 계단 턱과 오른쪽 그늘
        (66, 95, 99), (67, 95, 99), (68, 95, 99), (69, 96, 99),
        # 통로 북동쪽 구석의 한 단 높은 턱(x 113~116): 신4 는 평지로 만들어 높이가 다른 칸만 조각으로 남는다
        (50, 113, 117), (51, 113, 117), (52, 114, 117), (53, 115, 117),
        # 동쪽 통로 구석의 같은 턱(x 122~125)
        (40, 124, 126), (41, 122, 126), (42, 124, 126),
        # 동쪽 통로 북쪽의 낮은 바닥(테두리 턱)과 그 남쪽 두 단 낮은 바닥. 아래쪽 테두리(합성 f·1e·1f)는 TWO_TILES
        (14, 121, 125), (15, 121, 125), (16, 121, 125), (17, 121, 125), (18, 121, 125), (19, 121, 125),
        (20, 122, 124), (21, 121, 122), (21, 124, 125),
        (33, 120, 122), (34, 120, 122), (35, 120, 122), (36, 120, 122), (37, 120, 122),
    ],
}
# 안 쓰는 타일을 빨갛게 칠해 둔 신4 타일셋: {타일셋: 같은 번호의 제 색 그림이 있는 타일셋}. 빨간 타일만 바꾼다.
RED_TILES = {
    358: 22,    # 진실의 섬 지하 ← 진실의 섬 마당(흙더미 94·e9·ea·f9·fa·dc·14e·14f, 돌 a2)
}
# 그중 같은 번호의 그림이 서로 다른 타일: {타일: 색을 따올 타일}. 빨간 그림의 모양에 그 타일의 색을 입힌다.
RED_PAINT = {0x76: 0xa2}    # 흙더미 옆 돌
# 타일 두 장(바닥, 칸)으로 직접 그리는 칸: 구4 맵 → [((x, y), 바닥 타일, 칸 타일), ...]. OLD_PICTURE 뒤에 적용.
TWO_TILES = {
    # 진실의 섬 지하 흙더미 왼쪽 아래 모서리: 구4 합성 53 의 모서리 타일 32 는 신4 에서 마당의 누런 흙이라, 신4 배치가 그 자리에
    # 둔 바위 테두리 1f 를 흙더미 94 위에
    'D#26': [
        ((92, 75), 0x94, 0x1f),
        # 동쪽 통로 낮은 바닥의 아래쪽 테두리: 구4 합성 f·1e·1f 의 밝은 바닥 타일 35·34 가 신4 에는 없어 같은 자리의 보통 바닥
        # (테두리 25, 길 9, 그늘 a)으로
        ((121, 20), 0x25, 0x25), ((124, 20), 0x25, 0x25), ((122, 21), 0x25, 0x25), ((123, 21), 0x25, 0x25),
        ((120, 38), 0x9, 0x9), ((121, 38), 0xa, 0xa), ((120, 39), 0x9, 0x9), ((121, 39), 0x9, 0x9),
    ],
}
# 칸 그림의 칸 레이어 자리에 신4 합성의 한 레이어 타일을 둠: 구4 맵 → [((놓을 x, y), (가져올 x, y), 레이어), ...].
# 놓을 칸의 칸 레이어는 완전히 투명한 원본 타일이어야 한다(바닥은 그대로). COPY_PICTURE 뒤에 적용.
PUT_TILE = {
    # 바로아 북동쪽 화분(위 COPY_PICTURE)의 꽃 윗부분: (70,34) 합성 190 의 레이어 4(꽃), 뒤의 벽돌 레이어는 빼고
    'D#6': [((67, 35), (70, 34), 4)],
}
# 물 위에 선 신4 물건(기둥머리·화분): 구4 칸은 물(합성 레이어 0 의 구4 물 타일) 위 물건인데, 신4 는 그 자리가 마른 바닥이라
# 물건 뒤로 신4 돌바닥이 비친다. 구4 맵 → [(x, y), ...]. 구4 물 타일 위에 그 칸의 신4 그림(바닥 빼고)을 얹은 새 타일로 그린다.
# COPY_PICTURE·PUT_TILE 뒤, 손그림(custom) 앞에 적용.
WATER_UNDER = {
    # 바로아 서쪽 물길 남쪽 벽 위 돌기둥 둘과 화분(45 줄), 북동쪽 물길 둑 기둥(56,35)
    'D#6': [(33, 45), (40, 45), (41, 45), (56, 35)]
    # 서쪽 물길 남쪽 벽 윗단(46 줄): 구4 는 물 위 벽, 신4 벽 그림 위쪽 빈 몇 픽셀로 돌바닥이 비침
    + [(x, 46) for x in [*range(8, 17), *range(23, 33), *range(34, 40), 54, 55]],
}
# 장식을 안 쓰는(신4 배치의 높이가 많이 다른) 맵 중, 칸 그림은 구4 번호로 그리되 바닥은 신4 배치가 그 자리에 깐 것으로 까는 맵.
# 번호마다 하나뿐인 기본 바닥(floor_table)은 투명한 데가 있는 칸에서 다른 방의 바닥으로 비친다.
LAYOUT_FLOOR = {
    # 브리작 창고: 신4 는 통·병 상자를 치우고 푸른 벽돌 바닥만 깔았다. 기본 바닥으로는 통 밑에 청록 조각, 병 상자 위에 흰
    # 조각, 빈 바닥에 철망이 나온다.
    'F#15',
    'G#84',    # 같은 배치 205 (G#83)
}
# 손으로 그린 칸 그림: custom/<구4 맵>.png(칸당 16×16, 왼쪽 위가 origin 칸)와 custom/<구4 맵>.txt
#   origin <x> <y>      그림 왼쪽 위 칸
#   cell <x> <y>        이 칸은 그림의 그 자리 16×16 을 그대로 쓴다(나머지 칸은 그림이 있어도 안 씀)
# 쓰는 칸 그림은 장면 타일셋 PNG 끝에 붙인 새 타일이 되고, 장식 칸은 그 원본 타일 하나(바닥 없음)로 그린다.
# 신4 타일에 없는 그림(구4 의 높은 턱처럼 신4 가 다른 높이로 다시 지은 곳)을 넣는 자리. custom_template.py 가 밑그림을 만든다.
CUSTOM_DIR = os.path.join(HERE, 'custom')


def load_custom(mt):
    base = os.path.join(CUSTOM_DIR, mt.replace('#', '_'))
    if not os.path.exists(base + '.txt') or not os.path.exists(base + '.png'):
        return None
    ox = oy = 0
    cells = []
    for line in open(base + '.txt', encoding='utf-8-sig'):
        q = line.split('#')[0].split()
        if len(q) == 3 and q[0] == 'origin':
            ox, oy = int(q[1]), int(q[2])
        elif len(q) == 3 and q[0] == 'cell':
            cells.append((int(q[1]), int(q[2])))
    img = np.array(Image.open(base + '.png').convert('RGBA'))
    chips = {}
    for x, y in cells:
        px, py = (x - ox) * 16, (y - oy) * 16
        if 0 <= px and 0 <= py and px + 16 <= img.shape[1] and py + 16 <= img.shape[0]:
            c = img[py:py + 16, px:px + 16].copy()
            c[..., 3] = 255
            chips[x, y] = c
    return chips
# 장식 칸의 위 레이어 값에 붙여 두는 위 레이어 깊이(신4 칸 바이트 [1])의 자리
TOP_SHIFT = 16
# 물 판(water_sheet): 타일의 이 비율 이상이 반투명(불투명도 WATER_ALPHA 사이)이면 신4 의 물 판
WATER_SHEET, WATER_ALPHA = 0.9, (32, 230)
# 물 칸으로 보는, 물 판이 아닌 레이어가 덮는 비율 상한
WATER_OTHER = 0.25

# 구4 그림으로 남기는 간판 타일(128바이트 sha1): 소드 길드·마법 길드·알선소. 그 밖의 칸은 모두 신4 그림.
# 같은 그림이 여러 마을 타일셋에 들어 있어 sha1 로 찾는다. 기준 타일셋 번호는 그림을 확인한 곳.
# 값 = (이름, 왼쪽 L / 오른쪽 R 반쪽). 간판은 두 칸 너비라, 같은 간판의 왼쪽·오른쪽 반쪽이 나란히 있는 칸만 간판으로 본다
# (A#26 하수도처럼 같은 그림을 다른 물건에 쓴 칸은 빼기 위해).
SIGNS = {
    # 소드 길드 'SORD' 간판(파랑 글자, 2타일) A#19 238·239 — lua/fixes.lua sword-guild-sign 이 고치는 그림
    'f917c3e0702bbc1df817a0b10bba56f0b6047e00': ('소드 길드', 'L'),
    'c82a31f83365fcb6339e4938fe2e8edf8a0d8d59': ('소드 길드', 'R'),
    # 마법 길드 'MAGIC' 간판(주황 글자) A#19 254·255
    '1542847ed3ef68e2e41aaf9f10ab1bb5894176ea': ('마법 길드', 'L'),
    '3469a4609de2a99c3167b25260b22d8cb546914f': ('마법 길드', 'R'),
    # 깃펜·종이 그림(알선소로 봄) A#12 206·207 / 222·223
    '55b45d1f567141edd8e77377570c5c1042dd0932': ('알선소', 'L'),
    '8cd93bd143ac198039916d4f54acfa5e2f55509e': ('알선소', 'R'),
    '255a1f88128b2167d4df4a7dc26e818f5219fb9f': ('알선소', 'L'),
    '2f92cfc852de5f83e74b4441094d072daf84cef0': ('알선소', 'R'),
}


def c4to8(v):
    if v == 0:
        return 0
    x = v * 4 + 3
    return (x << 2) | (x >> 4)


class Old:
    """구4 데이터."""
    def __init__(self, root):
        self.root, self.arch, self.cache = root, {}, {}

    def rec(self, rid):
        if rid in self.cache:
            return self.cache[rid]
        f = FILES[rid >> 12]
        if f not in self.arch:
            self.arch[f] = ed4lib.parse_archive(os.path.join(self.root, f + '.DAT'))
        a = self.arch[f]
        i = rid & 0xfff
        d = None
        if i < len(a):
            try:
                d = ed4lib.decomp_record(a[i])
            except Exception:
                d = a[i]
        self.cache[rid] = d
        return d

    def scenes(self):
        for f in range(10):
            self.rec(f << 12)
            for i in range(len(self.arch[FILES[f]])):
                d = self.rec(f << 12 | i)
                if d and is_scene(d):
                    yield f << 12 | i, d


def tag(rid):
    f = rid >> 12
    return ('%s#%d' % ('ABCDEFGHIJ'[f], rid & 0xfff)) if f < 10 else 'DATA%d#%d' % (f, rid & 0xfff)


def is_scene(d):
    if len(d) < 0x30:
        return False
    n = struct.unpack_from('<H', d, 22)[0] - 1
    o = struct.unpack_from('<H', d, 34)[0]
    if n < 0 or n > 120 or o + 8 > len(d):
        return False
    s = d[o:o + 7]
    return all(65 <= c <= 90 for c in s[:2]) and all(48 <= c <= 57 for c in s[2:7])


def old_tile_index(ts):
    """구4 타일셋 → (256,16,16) 색 번호."""
    b = np.frombuffer(ts[:0x8000], np.uint8).reshape(256, 4, 16, 2)
    bits = np.unpackbits(b, axis=3).reshape(256, 4, 16, 16)
    return (bits * (1 << np.arange(4))[None, :, None, None]).sum(1)


def old_tiles_rgba(ts):
    """구4 타일셋(256 × 128바이트 + 색 12·13) → (256,16,16,4). 색 15 = 투명."""
    pal = bytearray(BASEPAL)
    extra = ts[0x8000:0x8006] if len(ts) >= 0x8006 else b''
    if extra and all(v <= 15 for v in extra):
        pal[36:42] = extra
    P = np.array([[c4to8(pal[i * 3 + 1]), c4to8(pal[i * 3 + 2]), c4to8(pal[i * 3])] for i in range(16)], np.uint8)
    b = np.frombuffer(ts[:0x8000], np.uint8).reshape(256, 4, 16, 2)
    bits = np.unpackbits(b, axis=3).reshape(256, 4, 16, 16)
    idx = (bits * (1 << np.arange(4))[None, :, None, None]).sum(1)
    out = np.zeros((256, 16, 16, 4), np.uint8)
    out[..., :3] = P[idx]
    out[..., 3] = np.where(idx == 15, 0, 255)
    return out


class New:
    """신4 데이터."""
    def __init__(self, lib):
        self.lib, self.arch, self.cache = lib, {}, {}

    def entry(self, name, i):
        key = (name, i)
        if key in self.cache:
            return self.cache[key]
        if name not in self.arch:
            d = open(os.path.join(self.lib, name), 'rb').read()
            n = struct.unpack_from('<I', d, 8)[0]
            self.arch[name] = (d, struct.unpack_from('<%dI' % (n + 1), d, 16))
        d, offs = self.arch[name]
        r = None
        if i + 1 < len(offs) and offs[i + 1] > offs[i]:
            try:
                r = ed4dec.entry(d, offs[i])
            except Exception:
                r = None
        self.cache[key] = r
        return r

    def count(self, name):
        self.entry(name, 0)
        return len(self.arch[name][1]) - 1

    def map(self, i):
        return self.entry('MAP.DAT', i)

    def scenarios(self):
        """[(번호, 코드, 배치, 타일셋, 합성표)] (SCENARIO.KAT, 없으면 .DAT)."""
        out = []
        for name in ('SCENARIO.KAT', 'SCENARIO.DAT'):
            for i in range(self.count(name)):
                if any(s[0] == i for s in out):
                    continue
                b = self.entry(name, i)
                if not b or len(b) < 0x30:
                    continue
                w = struct.unpack_from('<24H', b, 0)
                if (w[1] >> 12, w[2] >> 12, w[3] >> 12) != (3, 3, 3):
                    continue
                code = b[w[11]:w[11] + 8].split(b'\0')[0].decode('ascii', 'replace')
                out.append((i, code, w[1] & 0xfff, w[2] & 0xfff, w[3] & 0xfff))
        return out

    def tiles(self, i):
        """(n,16,16,4) RGBA."""
        b = self.map(i)
        n = len(b) // 772
        a = np.frombuffer(b[:n * 772], np.uint8).reshape(n, 772)
        px = a[:, 4:516].copy().view('<u2').reshape(n, 16, 16).astype(np.int32)
        out = np.zeros((n, 16, 16, 4), np.uint8)
        out[..., 0] = ((px >> 10) & 31) * 255 // 31
        out[..., 1] = ((px >> 5) & 31) * 255 // 31
        out[..., 2] = (px & 31) * 255 // 31
        out[..., 3] = a[:, 516:772].reshape(n, 16, 16)
        # 자홍색 자리표시(빛·불 구멍 등을 신4 exe 가 따로 그리는 자리): 타일 대부분이 자홍이면 그 픽셀을
        # 검정(석상 받침 구멍 등 어두운 구멍), 일부면 투명으로.
        r, g, b = (out[..., i].astype(np.int32) for i in range(3))
        vis = out[..., 3] > 0
        m = vis & (r > 150) & (b > 120) & (g < 110) & (np.abs(r - b) < 70) & (r - g > 90)
        most = m.sum((1, 2)) > 0.8 * np.maximum(vis.sum((1, 2)), 1)
        black = m & most[:, None, None]
        out[black] = (0, 0, 0, 255)
        out[m & ~black, 3] = 0
        if i in RED_TILES:
            src = self.tiles(RED_TILES[i])
            v, c = out[..., 3] > 0, out[..., :3].astype(np.int32)
            red = (np.abs(c[..., 1] - c[..., 2]) < 10) & (c[..., 0] - c[..., 1] > 60)
            for t in np.nonzero(v.any((1, 2)) & ((red & v).sum((1, 2)) >= 0.5 * v.sum((1, 2))))[0]:
                if t < len(src) and ((src[t][..., 3] > 0) != v[t]).mean() < 0.05:
                    out[t] = src[t]
                elif t in RED_PAINT:
                    # 같은 번호가 다른 그림: 밝기 순서를 맞춰 RED_PAINT 타일의 색으로
                    k = RED_PAINT[t]
                    pal = src[k][v[k]][:, :3]
                    pal = pal[np.argsort(pal.astype(np.int32).sum(1), kind='stable')]
                    lum = c[t].sum(-1)
                    ref_ = np.sort(c[k].sum(-1)[v[k]])
                    at_ = np.searchsorted(ref_, lum[v[t]], 'right') + np.searchsorted(ref_, lum[v[t]], 'left')
                    out[t][v[t], :3] = pal[np.minimum(at_ // 2, len(pal) - 1)]
        return out

    def comp(self, i):
        b = self.map(i)
        return np.frombuffer(b[:len(b) // 30 * 30], '<u2').reshape(-1, 15)

    def layout(self, i):
        """(80,128,10) 칸 바이트."""
        b = self.map(i)
        return np.frombuffer(b[4:4 + 128000], np.uint8).reshape(100, 128, 10)[:H].astype(np.int32)


def old_cells(m):
    o = np.frombuffer(m[:W * H * 2], '<u2').reshape(H, W).astype(np.int32)
    comp = o >= 0x8000
    empty = (o >= 0x4000) & ~comp
    idx = np.where(comp, (o >> 6) & 0x1ff, (o >> 6) & 0xff)
    return o, o & 63, idx, comp, empty


def new_cells(a):
    return a[..., 0], a[..., 4] | a[..., 5] << 8, (a[..., 2] & 2) > 0


def old_mask(o, cp_old):
    """구4 칸마다 합성 높이 마스크(합성 항목 +14 u16, 원본 타일은 0)."""
    c = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16).astype(np.int32)
    m = c[:, 14] | c[:, 15] << 8
    return np.where(o >= 0x8000, m[(o >> 6) & 0x1ff], 0)


def new_mask(nv, nc, comp):
    """신4 칸마다 합성 높이 마스크(합성표 줄의 15번째 u16, 원본 타일은 0)."""
    m = comp[:, 14].astype(np.int32)
    return np.where(nc & (nv < len(m)), m[np.minimum(nv, len(m) - 1)], 0)


def comp_agree(old_cp, new_cp):
    """구4 합성표 항목 중 쓰는 것(레이어가 하나라도 있는 것)이 신4 와 레이어까지 같은 비율."""
    o = np.frombuffer(old_cp[:512 * 16], np.uint8).reshape(512, 16)[:, :14].astype(np.int32)
    n = new_cp[:512, :14]
    if len(n) < 512:
        return 0.0
    used = (o != 0).any(1)
    return float((o == n).all(1)[used].mean()) if used.any() else 0.0


def colour_dist(old_t, new_t):
    """타일 0..255 평균색 차이(둘 다 반 이상 덮인 타일)."""
    def mean(t):
        a = t[..., 3:4].astype(np.float32) / 255
        cov = a.mean((1, 2, 3))
        m = (t[..., :3] * a).sum((1, 2)) / np.maximum(a.sum((1, 2)), 1e-3)
        return m, cov
    mo, co = mean(old_t)
    mn, cn = mean(new_t[:256])
    ok = (co > 0.5) & (cn > 0.5)
    if not ok.any():
        return 1e9
    return float(np.median(np.abs(mo - mn)[ok].sum(1)))


def colour_copy(old_t, new_t):
    """신4 타일 0..255 가 구4 타일을 색만 바꿔 옮긴 사본인가: 구4 픽셀 색마다 같은 자리 신4 색이 한 가지."""
    n = min(len(old_t), len(new_t), 256)
    o = old_t[:n, ..., :3].reshape(-1, 3).astype(np.int32)
    w = new_t[:n, ..., :3].reshape(-1, 3).astype(np.int32)
    ok = old_t[:n, ..., 3].reshape(-1) > 0
    ko = (o[:, 0] << 16 | o[:, 1] << 8 | o[:, 2])[ok]
    kw = (w[:, 0] << 16 | w[:, 1] << 8 | w[:, 2])[ok]
    pairs = np.unique(np.stack([ko, kw], 1), axis=0)
    return len(pairs) == len(np.unique(ko))


def sign_overlays(o, cp_old, ts_old, opaque):
    """간판 칸: {(x, y): [(타일, 깊이), ...]} — 칸에 보이는 SIGNS 타일과 그 합성 레이어 깊이(원본 타일은 0).
    엔진은 그 칸을 신4 로 그린 위에 이 구4 타일만 얹는다(바닥·벽은 신4 이웃과 같게)."""
    name = {k: SIGNS.get(hashlib.sha1(ts_old[k * 128:k * 128 + 128]).hexdigest()) for k in range(256)}
    if not any(name.values()):
        return {}, Counter()
    per_value = {}
    for v in np.unique(o).tolist():
        if v >= 0x8000:
            k = (v >> 6) & 0x1ff
            stack = ([(k, 0)] if k < 256 else []) + [(int(t), l) for l, t in enumerate(cp_old[k, :14]) if t]
        elif v < 0x4000:
            stack = [((v >> 6) & 0xff, 0)]
        else:
            stack = []
        vis, cover = [], np.zeros((16, 16), bool)
        for t, l in reversed(stack):
            if (opaque[t] & ~cover).any():
                vis.append((t, l))
            cover |= opaque[t]
        per_value[v] = [(t, l) for t, l in reversed(vis) if name[t]]
    def halves(x, y):
        if not (0 <= x < W and 0 <= y < H):
            return set()
        return {name[t] for t, _ in per_value[int(o[y, x])]}

    out, names = {}, Counter()
    for y in range(H):
        for x in range(W):
            sl = per_value[int(o[y, x])]
            if not sl:
                continue
            n, half = name[sl[0][0]]
            pair = (n, 'R') in halves(x + 1, y) if half == 'L' else (n, 'L') in halves(x - 1, y)
            if pair:
                out[(x, y)] = sl
                names[n] += 1
    return out, names


class Emblems:
    """타일셋마다 EMBLEM_REFS 와 같은 그림인 타일 번호. 타일셋마다 색조가 달라(금빛 교차검이 주황·노랑) 불투명 자리가
    EMBLEM_MASK 이상 같고, 둘 다 불투명한 픽셀의 밝기 상관이 EMBLEM_CORR 보다 큰 타일을 같은 그림으로 본다."""
    def __init__(self, new, refs=EMBLEM_REFS):
        self.new, self.cache = new, {}
        self.refs = [new.tiles(ts)[k] for ts, k in refs]

    def __call__(self, ts):
        if ts not in self.cache:
            t = self.new.tiles(ts)
            ta = t[..., 3] > 128
            tl = t[..., :3].astype(np.float32).mean(-1)
            found = set()
            for r in self.refs:
                ra = r[..., 3] > 128
                rl = r[..., :3].astype(np.float32).mean(-1)
                for k in np.nonzero((ta == ra[None]).mean((1, 2)) >= EMBLEM_MASK)[0].tolist():
                    both = ta[k] & ra
                    if both.sum() < 64:
                        continue
                    x, y = tl[k][both], rl[both]
                    x, y = x - x.mean(), y - y.mean()
                    if (x * y).sum() > EMBLEM_CORR * np.sqrt((x * x).sum() * (y * y).sum()) + 1e-6:
                        found.add(k)
            self.cache[ts] = found
        return self.cache[ts]


def grow(region, seed, most):
    """region 의 4방향 연결 덩어리 중 seed 칸이 있고 칸 수가 most 이하인 덩어리의 칸들."""
    out = np.zeros_like(region)
    seen = np.zeros_like(region)
    for sy, sx in zip(*np.nonzero(region & seed)):
        if seen[sy, sx]:
            continue
        comp, stack = [], [(sy, sx)]
        seen[sy, sx] = True
        while stack:
            y, x = stack.pop()
            comp.append((y, x))
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < H and 0 <= xx < W and region[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        if len(comp) <= most:
            for y, x in comp:
                out[y, x] = True
    return out


def blobs(region, diag=False):
    """region 의 연결 덩어리마다 [(y, x), ...]. diag 이면 8방향, 아니면 4방향으로 잇는다."""
    out, seen = [], np.zeros_like(region)
    steps = [(-1, 0), (1, 0), (0, -1), (0, 1)] + ([(-1, -1), (-1, 1), (1, -1), (1, 1)] if diag else [])
    for sy, sx in zip(*np.nonzero(region)):
        if seen[sy, sx]:
            continue
        comp, stack = [], [(sy, sx)]
        seen[sy, sx] = True
        while stack:
            y, x = stack.pop()
            comp.append((y, x))
            for dy, dx in steps:
                yy, xx = y + dy, x + dx
                if 0 <= yy < H and 0 <= xx < W and region[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        out.append(comp)
    return out


def blocks(o, om):
    """구4 칸이 둘레 땅에 선 인물을 막는가. 둘레(4방향) 칸 중 합성 마스크 없는 칸(땅)의 가장 낮은 높이 G 를 땅으로 보고
    (여러 칸짜리 물건의 옆 칸은 땅이 아니므로; 땅 칸이 없으면 제 높이), 인물은 그 위(z = G + 1)에 선다. 칸 높이 L 과 합성
    마스크 비트 d 로 높이 L + d 가 막힌다(Scene::solid, cs:bd7a). 막힌 높이가 G + 1 이상이면 막는다."""
    L = o & 63
    pad = np.pad(np.where(om == 0, L, 99), 1, constant_values=99)
    G = np.minimum.reduce([pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:]])
    G = np.where(G == 99, L, G)
    top_bit = np.zeros_like(L)
    for d in range(14):
        top_bit = np.where((om >> d) & 1, d, top_bit)
    return (L >= G + 1) | ((om != 0) & (L + top_bit >= G + 1))


def water_sheet(main, comp, tiles):
    """신4 칸 레이어(바닥·위 레이어 빼고)에 칸 전체를 덮는 반투명 물빛 판(신4 의 물: 울트 냇물 타일은 불투명도 162 로
    고르다)이 있는 칸. 신4 는 그 밑을 바닥이나 exe 가 그리는 물로 채운다. 검은 반투명 판은 그림자라 뺀다."""
    a = tiles[..., 3].astype(np.int32)
    sheet = (((a >= WATER_ALPHA[0]) & (a <= WATER_ALPHA[1])).mean((1, 2)) >= WATER_SHEET)
    # 그림자 판(검정)은 빼고 물빛(파랑이 빨강보다 진함)만
    rgb = (tiles[..., :3].astype(np.float32) * (a[..., None] > 0)).sum((1, 2)) / np.maximum((a > 0).sum((1, 2)), 1)[:, None]
    sheet &= (rgb.max(1) >= 16) & (rgb[:, 2] > rgb[:, 0])
    out = np.zeros(main.shape, bool)
    for v in np.unique(main).tolist():
        if v >= 0xfffd:
            continue
        ts = [int(t) for t in comp[v & 0x7fff][:14] if t] if v & 0x8000 and (v & 0x7fff) < len(comp) else [v]
        ts = [t for t in ts if t < len(sheet)]
        if not any(sheet[t] for t in ts):
            continue
        # 물 판 말고 다른 레이어(난간·말뚝 등)가 칸을 WATER_OTHER 이상 덮으면 물 칸이 아니다(갈대 정도만 허용)
        clear = np.ones((16, 16), np.float32)
        for t in ts:
            if not sheet[t]:
                clear *= 1 - a[t] / 255
        if ((1 - clear) >= 0.95).mean() < WATER_OTHER:
            out |= main == v
    return out


def cell_tiles(floor, main, top, comp):
    """장식 칸 하나의 신4 타일들(바닥, 칸, 위 레이어)."""
    top = top & 0xffff if top != 0xffff else top
    ts = []
    if floor != 0xffff:
        ts.append(int(floor))
    if main < 0xfffd:
        if main & 0x8000:
            k = main & 0x7fff
            if k < len(comp):
                ts += [int(t) for t in comp[k][:14] if t]
        else:
            ts.append(int(main))
    if top != 0xffff:
        ts.append(int(top))
    return ts


def water_cells(main, comp, tiles_set):
    """칸 레이어(원본 타일, 또는 합성의 레이어 전부)가 모두 tiles_set 의 타일인 칸(WATER_TILES)."""
    out = np.zeros(main.shape, bool)
    if not tiles_set:
        return out
    for v in np.unique(main).tolist():
        if v >= 0xfffd:
            continue
        if v & 0x8000:
            k = v & 0x7fff
            ts_ = [int(t) for t in comp[k][:14] if t] if k < len(comp) else []
        else:
            ts_ = [v]
        if ts_ and all(t in tiles_set for t in ts_):
            out |= main == v
    return out


def spots(cells):
    """칸 목록을 8방향으로 이은 덩어리마다 (가운데 x, 가운데 y, 칸 수)."""
    left, out = set(cells), []
    while left:
        stack = [left.pop()]
        comp = []
        while stack:
            y, x = stack.pop()
            comp.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if (y + dy, x + dx) in left:
                        left.discard((y + dy, x + dx))
                        stack.append((y + dy, x + dx))
        ys, xs = zip(*comp)
        out.append(((min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2, len(comp)))
    return sorted(out, key=lambda e: (e[1], e[0]))


def emblem_cover(floor, main, top, comp, emblem, oh, o, ft, signs, boards=frozenset()):
    """신4 문장 타일이 보이는 칸을 옆 벽 그림으로 덮는다. 바꾼 칸 목록.
    구4 간판(signs) 가까이(가로 EMBLEM_NEAR 칸, 세로 2칸 안)의 문장 칸은 간판이 붙은 벽을 그대로 잇는다: 간판 줄에서 간판
    바로 왼쪽(없으면 오른쪽)의 문장 없는 칸을 찾아 그 세로줄의 같은 줄 칸 그림을 쓴다(윗줄은 윗줄, 아랫줄은 아랫줄).
    그 밖의 문장 칸은 같은 줄의 가장 가까운 칸(구4 높이가 같고 문장이 없는 칸) 그림을 쓴다.
    장식을 쓰지 않는 칸(fffe: 구4 칸 번호의 신4 합성과 기본 바닥 ft 로 그림)도 그 그림에 문장이 있으면 바꾸고, 그런 칸도
    옆 칸 그림으로 쓴다. 벽에 건 판(boards)이 위 레이어에만 있는 칸은 위 레이어만 뺀다."""
    emblem = emblem | boards
    def picture(y, x):
        """(바닥, 칸, 위) 또는 None(구4 타일로 그리는 칸)."""
        if main[y, x] == 0xfffd:
            return None
        if main[y, x] != 0xfffe:
            return int(floor[y, x]), int(main[y, x]), int(top[y, x])
        v = int(o[y, x])
        if 0x4000 <= v < 0x8000:
            return None
        key = 0x8000 | ((v >> 6) & 0x1ff) if v >= 0x8000 else (v >> 6) & 0xff
        fl = ft.get(key, 0xffff)
        return None if fl == 0xfffd else (fl, key, 0xffff)

    pic = {(y, x): picture(y, x) for y in range(H) for x in range(W)}
    has = {k for k, p in pic.items() if p and emblem.intersection(cell_tiles(*p, comp))}
    sign = {(y, x) for x, y in signs}

    def plain(y, x):
        return 0 <= x < W and (y, x) not in has and (y, x) not in sign and pic[y, x] is not None

    def wall_column(sy, sx):
        """간판 칸 (sy, sx) 이 붙은 벽: 간판 줄에서 간판 바로 왼쪽(없으면 오른쪽)의 문장 없는 칸 세로줄."""
        xl = sx
        while (sy, xl - 1) in sign:
            xl -= 1
        xr = sx
        while (sy, xr + 1) in sign:
            xr += 1
        for start, step in ((xl - 1, -1), (xr + 1, 1)):
            for d in range(EMBLEM_NEAR):
                c = start + step * d
                if plain(sy, c):
                    return c
        return None

    src = {}
    for y, x in has:
        near = [(abs(sx - x) + abs(sy - y), sy, sx) for sy, sx in sign
                if abs(sx - x) <= EMBLEM_NEAR and abs(sy - y) <= 2]
        if near:
            _, sy, sx = min(near)
            c = wall_column(sy, sx)
            if c is not None and plain(y, c):
                src[y, x] = pic[y, c]
                continue
        for d in range(1, 6):
            for xx in (x - d, x + d):
                if plain(y, xx) and oh[y, xx] == oh[y, x]:
                    src[y, x] = pic[y, xx]
                    break
            if (y, x) in src:
                break
    only_top = {k for k in has if main[k] < 0xfffd and pic[k] and int(top[k]) & 0xffff in boards
                and not emblem.intersection(cell_tiles(pic[k][0], pic[k][1], 0xffff, comp))}
    for k in only_top:
        src[k] = (int(floor[k]), int(main[k]), 0xffff)
    for (y, x), (f, m, t) in src.items():
        floor[y, x], main[y, x], top[y, x] = f, m, t
    return list(src)


def fill_placeholders(floor, main, top, key, ft):
    """장식을 쓰지 않는 칸(fffe) 중 기본 바닥표가 구4 타일로 그리라는(fffd: 신4 그 번호 타일이 자리표시) 원본 타일 칸을,
    FILL_NEAR 칸 안의 가장 가까운 같은 구4 칸 값의 장식 칸(신4 가 그 자리에 그린 그림) 그림으로 채운다. 높이가 달라 장식을
    못 쓴 칸이 구4 땅 무늬로 튀어 보이는 것(현자의 관 북쪽 문 둘레)을 막는다. 바꾼 칸 목록. 물처럼 신4 도 자리표시로
    두는 번호는 같은 번호 장식 칸도 자리표시라 그대로 남는다."""
    src = {}
    for y, x in zip(*np.nonzero(main == 0xfffe)):
        k = int(key[y, x])
        if k >= 0x8000 or ft.get(k, 0xffff) != 0xfffd:
            continue
        best = None
        for yy in range(max(0, y - FILL_NEAR), min(H, y + FILL_NEAR + 1)):
            for xx in range(max(0, x - FILL_NEAR), min(W, x + FILL_NEAR + 1)):
                if int(key[yy, xx]) == k and main[yy, xx] < 0xfffd:
                    d = abs(yy - y) + abs(xx - x)
                    if best is None or d < best[0]:
                        best = (d, yy, xx)
        if best:
            src[y, x] = best[1:]
    for (y, x), (yy, xx) in src.items():
        floor[y, x], main[y, x], top[y, x] = floor[yy, xx], main[yy, xx], top[yy, xx]
    return [(int(y), int(x)) for y, x in src]


def fill_floor(floor, main, top, key, ft):
    """장식을 쓰지 않는 칸(fffe) 중 기본 바닥표에 바닥이 없는(신4 배치가 그 번호를 쓰지 않아 통계가 없는) 칸은 신4 합성만
    바닥 없이 그려져, 반투명 그림자 픽셀이 검게 나온다(세타 창고 술통 옆 검은 초승달·잘린 모서리). 그런 칸을 장식
    칸으로 바꿔 구4 칸 값의 신4 합성·타일을 그대로 쓰고, 바닥은 FILL_NEAR 칸 안의 가장 가까운(같은 줄 우선) 바닥 있는
    칸의 바닥을 깐다. 바꾼 칸 목록."""
    def floor_at(y, x):
        if main[y, x] == 0xfffd:
            return None
        if main[y, x] == 0xfffe:
            f = ft.get(int(key[y, x]), 0xffff)
            return None if f in (0xffff, 0xfffd) else f
        return None if floor[y, x] == 0xffff else int(floor[y, x])
    src = {}
    for y, x in zip(*np.nonzero(main == 0xfffe)):
        k = int(key[y, x])
        if ft.get(k, 0xffff) != 0xffff:
            continue
        best = None
        for yy in range(max(0, y - FILL_NEAR), min(H, y + FILL_NEAR + 1)):
            for xx in range(max(0, x - FILL_NEAR), min(W, x + FILL_NEAR + 1)):
                f = floor_at(yy, xx)
                if f is not None:
                    d = (abs(yy - y) * 2 + abs(xx - x), yy, xx)
                    if best is None or d < best[0]:
                        best = (d, f)
        if best:
            src[y, x] = (best[1], k)
    for (y, x), (f, k) in src.items():
        floor[y, x], main[y, x], top[y, x] = f, k, 0xffff
    return [(int(y), int(x)) for y, x in src]


def number_floors(scenes, ft, comp, tiles, wet):
    """구4 칸 번호만으로 그리는 칸(장식 없는 장면)의 기본 바닥을 구4 맵의 이웃 칸 바닥에 맞춘다: {번호: 바닥 타일}.
    기본 바닥(floor_table)은 신4 배치에서 센 것이라, 신4 배치가 안 쓰는 합성은 바닥이 없어 번호가 같은 원본 타일이 물건 뒤로
    비치고(항구 술병 상자 da 의 마개 둘레), 신4 가 다른 곳에 쓴 합성은 그곳의 바닥이 나온다(같은 상자 2b).
    scenes: [(칸 번호, 바닥, 번호로 그리는 칸인가)] 격자들. wet(번호): 엔진이 물을 그리는 칸(바닥은 안 보임). 바닥이 비치는 합성마다 이웃 8칸(같은 번호 제외)의 바닥을 세어,
    바닥이 있는 이웃이 FLOOR_AROUND 이상일 때 바닥이 없거나 이웃 바닥들과 색이 동떨어진 것만 가장 많은 바닥으로 바꾼다.
    물건에 가려 안 보이는 바닥은 엉뚱한 타일일 수 있어 비치는 비율만큼만 세고, 색이 비슷한 바닥끼리 한 무늬로 묶어 고른다.
    물·빈 공간 위의 합성은 이웃에도 바닥이 없어 그대로 남는다."""
    alpha = tiles[..., 3].astype(np.float32) / 255
    mean = (tiles[..., :3] * alpha[..., None]).mean((1, 2))
    seen = {}

    def open_(k):
        """칸 번호 k(합성 또는 원본 타일)에서 바닥이 비치는 픽셀 비율."""
        if k not in seen:
            c = np.ones((16, 16), np.float32)
            for t in (comp[k & 0x7fff][:14] if (k & 0x7fff) < len(comp) else ()) if k & 0x8000 else (k,):
                if t and t < len(alpha):
                    c = c * (1 - alpha[t])
            seen[k] = float((c > 0.05).mean())
        return seen[k]

    def hole(k):
        """바닥이 없어 번호가 같은 원본 타일이 비치는 합성."""
        return 0x8000 <= k < 0x8100 and ft.get(k, 0xffff) == 0xffff and open_(k) > FLOOR_SEEN and alpha[k & 0xff].any()
    votes, total, floored = defaultdict(Counter), Counter(), Counter()
    for key, fl, num in scenes:
        for y, x in zip(*np.nonzero(num & (key >= 0x8000))):
            k = int(key[y, x])
            for j in range(max(y - 1, 0), min(y + 2, H)):
                for i in range(max(x - 1, 0), min(x + 2, W)):
                    n = int(key[j, i])
                    if n == k or num[j, i] and hole(n):
                        continue
                    total[k] += 1
                    if 0 <= fl[j, i] < 0xfffd:
                        floored[k] += 1
                        # 장식 칸(num 아님)의 그림은 구4 번호와 다를 수 있어 다 보이는 것으로 친다
                        votes[k][int(fl[j, i])] += (0 if wet(n) else open_(n)) if num[j, i] else 1
    out = {}
    for k, c in votes.items():
        f = ft.get(k, 0xffff)
        seen_ = sum(c.values())
        if f == 0xfffd or open_(k) <= FLOOR_SEEN or not seen_ or floored[k] < FLOOR_AROUND * total[k]:
            continue
        near = [a for a, n in c.items() if n >= FLOOR_SHARE * seen_]
        if f == 0xffff or near and min(np.abs(mean[f] - mean[a]).max() for a in near) > FLOOR_FAR:
            like = {a: sum(n for b, n in c.items() if np.abs(mean[a] - mean[b]).max() <= FLOOR_LIKE) for a in c}
            best = max(like.values())
            out[k] = max((a for a in c if like[a] >= 0.9 * best), key=lambda a: (c[a], -a))
    return out


def floor_textures(surf, cand):
    """땅 타일 → 무늬 번호. 위아래·옆으로 붙은 횟수가 두 타일 중 적은 쪽 개수의 FLOOR_JOIN 이상인 타일끼리 한 무늬
    (되풀이 무늬의 타일들, 깔개와 그 테두리·둘레 바닥). 무늬가 다른 땅이 맞닿은 경계는 그보다 훨씬 드물다."""
    freq = Counter(surf[cand].tolist())
    adj = Counter()
    for a, b, m in ((surf[:, :-1], surf[:, 1:], cand[:, :-1] & cand[:, 1:]),
                    (surf[:-1], surf[1:], cand[:-1] & cand[1:])):
        for p, q in zip(a[m].tolist(), b[m].tolist()):
            if p != q:
                adj[min(p, q), max(p, q)] += 1
    parent = {t: t for t in freq}

    def find(t):
        while parent[t] != t:
            parent[t] = parent[parent[t]]
            t = parent[t]
        return t
    for (p, q), n in adj.items():
        if n >= FLOOR_JOIN * min(freq[p], freq[q]):
            parent[find(p)] = find(q)
    return {t: find(t) for t in freq}


def floor_fragments(floor, main, top, o, tiles):
    """열린 땅 한가운데 신4 가 다른 무늬로 깐 조각(필딘 광장 회색 둥근 포장 속의 밝은 네모 포장 등)을 둘레 땅으로
    바꾼다. 바꾼 칸 목록. 신4 는 구4 의 바닥 타일이 다른 자리(구4 의 불규칙한 자갈 자리 등)를 다른 무늬로 깔아, 벽·기둥과
    맞지 않는 모서리가 바닥 한가운데 생긴다.

    칸의 땅 타일은 칸 레이어가 원본 타일이고 비어 있지 않으면(불투명 픽셀 FLOOR_EMPTY 이상) 그것(바닥 위에 까는 둥근
    무늬 등), 아니면 바닥 타일(구4 빈 칸 = 맵 바깥은 뺀다). 땅 타일을 무늬(floor_textures)로 묶고, 같은 무늬로 이어진
    덩어리가 다음을 모두 만족하면 조각으로 본다.
    - FLOOR_PIECE_MOST 칸 이하다.
    - 둘레 칸의 FLOOR_OPEN 이상이 덩어리와 구4 높이가 같고 한 무늬(둘레 무늬)의 안쪽 타일(네 이웃이 같은 무늬로만 쓰인
      타일)이다: 평평한 열린 땅에 잘려 들어간 덩어리. 벽·물건으로 둘러싸인 방 바닥, 경계 타일로 이어지는 풀밭·흙은 둔다.
    - 덩어리 가장자리 칸의 땅 타일이 FLOOR_CUT 이상 덩어리 안쪽에도 쓰이고, (칸, 위) 레이어가 FLOOR_CUT 이상 덩어리
      안쪽이나 둘레에도 쓰이는 것이다: 테두리 없이 잘린 무늬. 테두리 타일을 두른 깔개는 둔다.
    - 그 무늬가 맵에서 둘레 무늬의 FLOOR_MINOR 이하다.
    - 덩어리와 둘레의 둘레 무늬 칸 모두 2·3칸 이하 주기로 되풀이되는 포장 무늬다(무늬 자리마다 가장 많은 타일이
      FLOOR_PLAIN 이상): 절벽·방 바닥처럼 손으로 그린 땅은 두기 위해.
    칸마다 둘레 무늬 칸 중 구4 칸 값이 같은 칸(없으면 아무 칸)의 같은 무늬 자리(x·y 를 FLOOR_PERIOD, 2, 3 으로 나눈
    나머지) (바닥, 칸) 짝으로 바꾼다(칸 레이어가 합성 물건이면 바닥만)."""
    cand = (main < 0xfffd) & (floor != 0xffff) & ~((o >= 0x4000) & (o < 0x8000))
    empty = {m for m in np.unique(main[cand]).tolist()
             if m < len(tiles) and (tiles[m][..., 3] > 128).mean() < FLOOR_EMPTY}
    on_main = cand & (main < 0x8000) & ~np.isin(main, list(empty) or [-1])
    surf = np.where(on_main, main, floor)
    tex = floor_textures(surf, cand)
    T = lambda c: tex[int(surf[c])]
    ys, xs = np.nonzero(cand)
    cells_all = list(zip(ys.tolist(), xs.tolist()))
    total = Counter(T(c) for c in cells_all)

    def near(y, x):
        return ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))
    inner_t = defaultdict(set)
    for y, x in cells_all:
        t = T((y, x))
        if all(0 <= yy < H and 0 <= xx < W and cand[yy, xx] and T((yy, xx)) == t for yy, xx in near(y, x)):
            inner_t[t].add(int(surf[y, x]))

    def periodic(cells):
        """칸들의 땅 타일이 2·3칸 이하 주기로 되풀이되는가: 무늬 자리마다 가장 많은 타일이 칸의 FLOOR_PLAIN 이상."""
        for p in (1, 2, 3):
            by = defaultdict(Counter)
            for y, x in cells:
                by[y % p, x % p][int(surf[y, x])] += 1
            if sum(c.most_common(1)[0][1] for c in by.values()) >= FLOOR_PLAIN * len(cells):
                return True
        return False

    pieces, left = [], set(cells_all)
    while left:
        stack = [left.pop()]
        comp = set(stack)
        t = T(stack[0])
        while stack:
            for c in near(*stack.pop()):
                if c in left and T(c) == t:
                    left.discard(c)
                    comp.add(c)
                    stack.append(c)
        if len(comp) > FLOOR_PIECE_MOST:
            continue
        ring = {c for y, x in comp for c in near(y, x) if c not in comp and 0 <= c[0] < H and 0 <= c[1] < W}
        rt = Counter(T(c) for c in ring if cand[c])
        if not rt:
            continue
        r = rt.most_common(1)[0][0]
        heights = {int(o[c]) & 63 for c in comp}
        open_ = sum(1 for c in ring if cand[c] and T(c) == r and int(surf[c]) in inner_t[r]
                    and int(o[c]) & 63 in heights)
        if open_ < FLOOR_OPEN * len(ring) or total[t] > FLOOR_MINOR * total[r]:
            continue
        if not periodic(comp) or not periodic([c for c in ring if cand[c] and T(c) == r]):
            continue
        edge = [c for c in comp if any(n not in comp for n in near(*c))]
        inside = comp - set(edge)
        tiles_in = {int(surf[c]) for c in inside}
        seen = {(int(main[c]), int(top[c])) for c in inside | ring}
        if sum(int(surf[c]) in tiles_in for c in edge) < FLOOR_CUT * len(edge) or \
           sum((int(main[c]), int(top[c])) in seen for c in edge) < FLOOR_CUT * len(edge):
            continue
        pieces.append((comp, r))

    own, any_ = defaultdict(Counter), defaultdict(Counter)   # (무늬, 칸 값, 주기, 자리) / (무늬, 주기, 자리) → (바닥, 칸)
    for y, x in cells_all:
        e = (int(floor[y, x]), int(main[y, x]))
        for p in (FLOOR_PERIOD, 2, 3):
            own[T((y, x)), int(o[y, x]), p, y % p, x % p][e] += 1
            any_[T((y, x)), p, y % p, x % p][e] += 1
    out = []
    for comp, r in pieces:
        for y, x in sorted(comp):
            v = int(o[y, x])
            # 같은 무늬 자리 칸이 적으면(한두 칸은 무늬가 아닌 타일일 수 있다) 2·3칸 주기 자리로 고른다
            cs = [own.get((r, v, p, y % p, x % p)) for p in (FLOOR_PERIOD, 2, 3)]
            cs += [any_.get((r, p, y % p, x % p)) for p in (FLOOR_PERIOD, 2, 3)]
            c = next((c for c in cs if c and c.most_common(1)[0][1] >= 2), None)
            if not c:
                continue
            f, m = c.most_common(1)[0][0]
            if int(main[y, x]) >= 0x8000:
                floor[y, x] = f
            else:
                floor[y, x], main[y, x] = f, m
            out.append((y, x))
    return out


# 신4 물(엔진 src/map_pack.h 가 그림): 신4 배치 끝 효과표(128000 칸 바이트 뒤 u32 개수, 0x44바이트 항목: i32 종류,
# 인자 …)의 종류 2 항목이 64×64 물 텍스처를 텍스처 슬롯(인자 0)에 채우고 흐르게 한다(ED4_XP.exe 4660a0·466160).
# 텍스처 원본은 배치의 80..83 줄(맵 밖), 인자 9 ×4 열부터 4×4 칸의 타일(466320). 플래그(타일 첫 u16 의 낮은 바이트)
# 0x02·0x04 가 있는 타일의 반투명 픽셀(불투명도 q/32)은 슬롯 q 의 텍스처(없으면 슬롯 0)를 비춘다(4850e0).
# 종류 5(466440)도 같은 인자 자리에 인자 10 = 섞는 주기(프레임)를 더한 물 텍스처다. 원본을 어둡게 하지 않고(466740 은
# DrawMapChip), 같은 슬롯의 앞 종류 5 효과가 있으면 두 텍스처를 주기마다 오가며 섞어 슬롯에 건다(466570·4668b0).
# 엔진 map_pack.h. 같은 슬롯을 종류 25 도 쓰면 그 슬롯은 엔진이 그리지 않는다.
WATER_EFFECT = 2
WATER_BLEND_EFFECT = 5


def water_effects(N, lay):
    """배치 lay 의 엔진 물: [(번호, (슬롯, xs, ys, xa, ya, xf, yf, xp, yp, 원본 열, 섞는 주기))], 섞는 주기는 종류 2 이면 0."""
    b = N.map(lay)
    off = 4 + 128000
    if not b or len(b) < off + 4:
        return []
    n = struct.unpack_from('<I', b, off)[0]
    if len(b) < off + 4 + n * 0x44:
        return []
    ent = [struct.unpack_from('<17i', b, off + 4 + k * 0x44) for k in range(n)]
    other = {e[1] for e in ent if e[0] == 25}
    return [(k, e[1:11] + ((e[11] if e[0] == WATER_BLEND_EFFECT else 0),)) for k, e in enumerate(ent)
            if e[0] in (WATER_EFFECT, WATER_BLEND_EFFECT) and 0 <= e[1] < 32 and e[1] not in other and 0 <= e[10] < 32
            and (e[0] == WATER_EFFECT or e[11] > 0)]


def water_slots(effects):
    m = 0
    for _, e in effects:
        m |= 1 << e[0]
    return m


# 효과표 종류 24(엔진 src/map_sea.h, ED4_XP.exe 433640, 최종 장면 배치 457·477~479 와 TS00005 의 388)는 텍스처 슬롯 0 에 반짝임을 그리고
# (433c50, 어둡게 하지 않음) 물 칸 위에 빛을 얹는다(4337a0·4374f0). 빛 그림은 EFFECT.DAT 0x38(272×256 값, 뒤 16 열은
# 앞 16 열의 되풀이), 색은 0x39(512색 × 64 줄 RGB555 와 0..32 불투명도 면, 불투명도는 모든 줄이 같다). 둘 다 8바이트
# 머리(u32 너비, u32 높이) 뒤. 팩은 water/sea.png(256×256, 값은 빨강)와 water/sea_pal.png(512×64, 불투명도는
# 0..32 를 ×255>>5 한 알파, 첫 줄 것)로 옮긴다.
SEA_EFFECT = 24
# 물·타일 애니메이션을 다른 신4 배치에서 가져오는 배치. 388(시나리오 TS00005, 구4 D#3 의 짝 386·387)은 세타 본 맵 배치 196(TN37000·
# 37005·37010·37015)의 사본(높이 99.8%, 칸 97.5% 같음)이다. TS 시나리오는 모두 마을 배치의 사본에 대사 없는 짧은
# 스크립트(388 은 212바이트, 인물 '도구점 안주인' 하나)이고, 388 의 효과표는 종류 24 하나뿐이다. 종류 24 는 그 밖에
# 최종 장면 배치(457: EV05100·EV05101, 477~479: CV19005·CV19105·CV19205)에만 있는 이계 공간 효과다. 388 의
# 물 자리표시 타일(9b: 불투명도 16 → 슬롯 16, bb·ab)은 196 이 종류 2 로 채우는 슬롯 0·16 에 맞춰져 있어, 평소의
# 세타 항만 물은 196 의 종류 2 다. 배수구 물줄기도 196 을 쓰는 TN37000 의 op 0c 가 돌린다(합성 1ce·1de·1ea·1ec·1ee,
# 합성표 387 과 93 에서 같은 타일 차례).
WATER_LAYOUT = {388: 196}
# 신4 가 다시 그리며 뺀, 구4 가 op 24 로 움직이는 작은 그림을 신4 그림 위에 얹는 칸: 구4 맵 → [(x, y)]. 엔진은 그 칸이
# 지금 보이는 구4 합성(op 24 프레임)의 레이어를 그린다(maps.tsv oldanim 줄). 얹는 레이어는 칸 값 합성에서 타일이 있는
# 레이어, 빼는 색은 그 타일에서 가장 많은 색(구4 가 그린 바탕).
# 울트 북쪽 동굴 못 물방울(합성 f9·fa 레이어 2 = 타일 235·251, 바탕은 검은 못 물빛): 신4 배치 177 은 그 자리를 원본
# 타일과 물 텍스처로 다시 그려 합성 249 를 두지 않는다(시나리오 op 0c 는 남음). G#121 은 같은 맵의 엔딩.
OLD_ANIM_OVER = {
    'A#1': [(37, 8), (36, 9), (39, 9)],
    'G#121': [(37, 8), (36, 9), (39, 9)],
}


def sea_effect(N, lay):
    """배치 lay 의 효과표에 종류 24 가 있는가."""
    b = N.map(lay)
    off = 4 + 128000
    if not b or len(b) < off + 4:
        return False
    n = struct.unpack_from('<I', b, off)[0]
    if len(b) < off + 4 + n * 0x44:
        return False
    return any(struct.unpack_from('<i', b, off + 4 + k * 0x44)[0] == SEA_EFFECT for k in range(n))


def engine_slots(N, lay):
    """배치 lay 에서 엔진이 채우는 텍스처 슬롯 비트(물 텍스처, 종류 24 는 슬롯 0)."""
    return water_slots(water_effects(N, lay)) | (1 if sea_effect(N, lay) else 0)


def sea_pictures(N):
    """(256×256 값, 64×512 RGB555, 512 불투명도 0..32), 없으면 None."""
    a, b = N.entry('EFFECT.DAT', 0x38), N.entry('EFFECT.DAT', 0x39)
    if not a or not b:
        return None
    w, h = struct.unpack_from('<2I', a, 0)
    pw, ph = struct.unpack_from('<2I', b, 0)
    if (w, h) != (272, 256) or (pw, ph) != (512, 64) or len(a) < 8 + w * h or len(b) < 8 + pw * ph * 3:
        return None
    img = np.frombuffer(a, np.uint8, w * h, 8).reshape(h, w)
    if not (img[:, 256:] == img[:, :16]).all():
        return None
    col = np.frombuffer(b, '<u2', pw * ph, 8).reshape(ph, pw)
    alpha = np.frombuffer(b, np.uint8, pw * ph, 8 + pw * ph * 2).reshape(ph, pw)
    if not (alpha == alpha[0]).all() or alpha.max() > 32:
        return None
    return img[:, :256].copy(), col.copy(), alpha[0].copy()


def water_object(t):
    """구4 타일(16×16 RGBA)이 물 위 물건인가: 불투명 픽셀이 10%~OBJECT_OPAQUE 이고, 그 픽셀의 95% 이상이 상하좌우로
    다른 불투명 픽셀과 이어진 덩어리. 그늘·물결 점무늬(바둑판 점, 흩어진 점: 이어진 비율 0~0.6)와 칸을 거의 다 덮는
    물·기슭 바닥 타일을 뺀다."""
    o = t[..., 3] > 128
    n = int(o.sum())
    if not 0.1 <= n / 256 < OBJECT_OPAQUE:
        return False
    nb = np.zeros_like(o)
    nb[1:] |= o[:-1]
    nb[:-1] |= o[1:]
    nb[:, 1:] |= o[:, :-1]
    nb[:, :-1] |= o[:, 1:]
    return (o & nb).sum() >= 0.95 * n


def shadow_pixels(t):
    """타일(16×16 RGBA)의 그림자 픽셀: 검정 반투명."""
    return (t[..., :3].max(-1) == 0) & (t[..., 3] > 0) & (t[..., 3] < 255)


def shaded_tiles(tiles):
    """다른 타일의 그늘진 판인 불투명 타일: {타일: (밝은 타일, 열마다 어두운 정도 16개)}. 열마다 밝기 비율 하나로 맞는 것만
    (신4 의 그늘 타일은 온 칸이 고르게 어둡거나 오른쪽으로 갈수록 어둡다)."""
    op = [i for i in range(len(tiles)) if (tiles[i][..., 3] == 255).all() and tiles[i][..., :3].std() > 4]
    if not op:
        return {}
    a = np.stack([tiles[i][..., :3] for i in op]).astype(np.float32).transpose(0, 2, 1, 3).reshape(len(op), 16, 48)
    n = (a * a).sum(-1)
    z = a.reshape(len(op), -1)
    z = z - z.mean(1, keepdims=True)
    out = {}
    for i in range(len(op)):
        k = np.einsum('cp,jcp->jc', a[i], a) / np.maximum(n, 1)        # a[i] ≈ k × a[j]
        near = np.nonzero((k.mean(1) < SHADE_MOST) & (k.max(1) <= 1.02) & (k.min(1) > 0.2)
                          & ((k[:, 1:] - k[:, :-1]).max(1) < 0.06))[0]
        best = None
        for j in near:
            f = a[j] * k[j][:, None]
            err = float(np.sqrt(((a[i] - f) ** 2).mean()))
            f_, g_ = f - f.mean(), a[i] - a[i].mean()
            corr = float((f_ * g_).sum() / max(np.sqrt((f_ ** 2).sum() * (g_ ** 2).sum()), 1))
            if corr >= SHADE_CORR and err < SHADE_ERR and (best is None or err < best[0]):
                best = (err, op[j], np.clip(1 - k[j], 0, 1))
        if best:
            out[op[i]] = best[1:]
    return out


def shadow_once(comp, tiles, flags, shaded, new_tile):
    """합성 안에서 두 번 겹치는 그림자를 한 겹으로 한 합성표. 물건 타일에 제 그림자(검정 반투명)가 그려져 있는데 밑 레이어도
    그림자이거나 그늘진 바닥(shaded_tiles)이면 신4 는 둘을 겹쳐 그려 물건 밑에 더 검은 조각이 생긴다(술통 밑 초승달). 그
    픽셀이 둘 중 진한 쪽 하나만큼만 어둡도록 불투명도를 줄인 사본 타일을 쓴다. 온통 그림자인 타일끼리 겹친 것은 벽 밑
    그늘처럼 일부러 둔 것으로 보고 그대로 둔다. 엔진 물을 쓰는 타일(플래그 06)이 든 합성은 불투명도가 물 슬롯 번호라 뺀다.
    new_tile(그림) 은 새 타일 번호를 준다."""
    comp, copies = comp.copy(), {}
    for row in comp:
        ls = [l for l in range(14) if row[l] and row[l] < len(tiles)]
        if len(ls) < 2 or any(flags[int(row[l])] & 0x06 for l in ls):
            continue
        dark = np.zeros((16, 16), np.float32)
        for l in ls:
            t = int(row[l])
            al = tiles[t][..., 3].astype(np.float32) / 255
            own = shadow_pixels(tiles[t])
            if own.any() and (al == 1).sum() >= OBJECT_PIXELS:
                once = np.where(own, np.maximum(0, 1 - (1 - al) / np.maximum(1 - dark, 1 / 255)), al)
                if ((al - once) > 0.05).sum() >= 4:
                    c = tiles[t].copy()
                    c[..., 3] = np.where(own, np.round(once * 255), c[..., 3]).astype(np.uint8)
                    c[c[..., 3] == 0] = 0
                    if (t, c.tobytes()) not in copies:
                        copies[t, c.tobytes()] = new_tile(c)
                    row[l] = copies[t, c.tobytes()]
            floor_dark = np.broadcast_to(shaded[t][1], (16, 16)) if t in shaded else 0
            dark = np.where(own, np.maximum(dark, al), np.where(al == 1, floor_dark, dark))
    return comp


class LostShade:
    """신4 배치가 치운 구4 물건은 구4 번호로 그리는데, 그 물건에 딸린 칸 중 높이 마스크가 신4 와 같은 칸(왼쪽 그림자, 상자
    윗면)은 신4 배치의 빈 바닥이 되어 그림자나 물건이 잘린다. 그런 칸을 찾는다."""

    def __init__(self, tiles, comp, shaded):
        self.tiles, self.comp, self.shaded = tiles, comp, shaded

    def layers(self, v):
        v = int(v)
        if v >= 0xfffd:
            return []
        if v & 0x8000:
            k = v & 0x7fff
            return [int(t) for t in self.comp[k][:14] if t and t < len(self.tiles)] if k < len(self.comp) else []
        return [v] if v < len(self.tiles) else []

    def clear(self, v):
        """아무것도 그리지 않는 칸 값."""
        return all(self.tiles[t][..., 3].max() == 0 for t in self.layers(v))

    def shadow(self, v):
        """그림자만 그리는 칸 값."""
        ls = self.layers(v)
        al = [self.tiles[t] for t in ls if self.tiles[t][..., 3].max()]
        return bool(al) and all((shadow_pixels(t) | (t[..., 3] == 0)).all() for t in al)

    def object(self, v):
        """바닥이 아닌 물건이 있는 칸 값: 일부만 불투명한 타일이 든 합성."""
        return bool(int(v) & 0x8000) and any(
            OBJECT_PIXELS <= (self.tiles[t][..., 3] == 255).sum() < 256 for t in self.layers(v))

    def lost(self, key, shown, top):
        """구4 번호 key 는 그림자인데 그려지는 shown 에는 없음."""
        if top != 0xffff or shown >= 0xfffd or key == shown:
            return False
        if self.shadow(key):
            return self.clear(shown)
        return key in self.shaded and self.shaded[key][0] == shown


def tile_clear(N, ts):
    """타일마다 지우는 픽셀(16×16 bool): 플래그 0x20 타일의 색 u16 비트 15 픽셀. 합성 겹치기(4843b4)에서 그 픽셀은
    겹친 픽셀을 불투명도 0 으로 만든다(물가 밑 마른 땅 자리에서 칸의 물 레이어를 지움, 엔진 map_pack.h)."""
    b = N.map(ts)
    n = len(b) // 772
    a = np.frombuffer(b[:n * 772], np.uint8).reshape(n, 772)
    px = a[:, 4:516].copy().view('<u2').reshape(n, 16, 16)
    return ((px & 0x8000) != 0) & ((a[:, 0] & 0x20) != 0)[:, None, None]


def tile_flags(N, ts):
    """타일마다 플래그 바이트(첫 u16 의 낮은 바이트) 중 물 비트 0x66."""
    b = N.map(ts)
    n = len(b) // 772
    return np.frombuffer(b[:n * 772], np.uint8).reshape(n, 772)[:, 0] & 0x66


def water_source(N, lay, tiles, comp, col):
    """물 텍스처 원본 64×64 RGB: 배치 lay 의 80..83 줄, col*4.. 열 칸의 타일(합성이면 레이어를 겹친 것)."""
    b = N.map(lay)
    a = np.frombuffer(b[4:4 + 128000], np.uint8).reshape(100, 128, 10).astype(np.int32)
    img = np.zeros((64, 64, 3), np.uint8)
    for j in range(4):
        for i in range(4):
            c = a[80 + j, col * 4 + i]
            v = int(c[4] | c[5] << 8)
            ts_ = [int(t) for t in comp[v][:14] if t] if c[2] & 2 and v < len(comp) else [v]
            px = np.zeros((16, 16, 3), np.float32)
            for t in ts_:
                if t < len(tiles):
                    al = tiles[t][..., 3:4].astype(np.float32) / 255
                    px = px * (1 - al) + tiles[t][..., :3] * al if al.min() < 1 else tiles[t][..., :3].astype(np.float32)
            img[j * 16:j * 16 + 16, i * 16:i * 16 + 16] = np.round(px).astype(np.uint8)
    return img


def script_anims(b, ncomp):
    """신4 시나리오 스크립트의 타일 애니메이션 op 0c(469e90): 0c <u16 합성> <u16 프레임 수> <u16 주기> <u16 멈춤>.
    스크립트 머리(바로 앞이 op 00 끝)에서 이어지는 0c 줄만 본다(초기화 스크립트가 이렇게 시작한다).
    [(합성, 프레임 수, 주기, 멈춤)]."""
    out, p = [], 0
    while p < len(b) - 9:
        if b[p] == 0x0c and (p == 0 or b[p - 1] == 0x00):
            q, chain = p, []
            while q < len(b) - 9 and b[q] == 0x0c:
                c, f, per, pa = struct.unpack_from('<4H', b, q + 1)
                if not (c < ncomp and 1 <= f <= 64 and 1 <= per <= 600 and pa <= 600):
                    break
                chain.append((c, f, per, pa))
                q += 9
            if chain and (q >= len(b) or b[q] in (0x00, 0x01, 0x02, 0x0c, 0x0d, 0x16, 0x38, 0x3c, 0x5e)):
                # 줄 첫 0c 의 앞 바이트가 op 00 끝이 아닐 수 있다(TN54000: 62 6d 0c 9a…, 첫 항목 앞이 다른 op).
                # 9바이트 앞에도 맞는 0c 항목이 이어 붙어 있으면 그 항목도 같은 줄이다.
                r = p - 9
                while r >= 0 and b[r] == 0x0c:
                    c, f, per, pa = struct.unpack_from('<4H', b, r + 1)
                    if not (c < ncomp and 1 <= f <= 64 and 1 <= per <= 600 and pa <= 600):
                        break
                    chain.insert(0, (c, f, per, pa))
                    r -= 9
                out += chain
                p = q
                continue
        p += 1
    return out


def layout_anims(N, lay):
    """배치 효과표 종류 0 항목(4573d0 → 457290): e[1] 합성부터 한 줄 16개로 e[2]×e[3] 덩어리, 프레임 e[4], 걸음 e[2],
    주기 e[5], 멈춤 e[6]. [(합성, 프레임 수, 걸음, 주기, 멈춤)]."""
    b = N.map(lay)
    off = 4 + 128000
    if not b or len(b) < off + 4:
        return []
    n = struct.unpack_from('<I', b, off)[0]
    if len(b) < off + 4 + n * 0x44:
        return []
    out = []
    for k in range(n):
        e = struct.unpack_from('<17i', b, off + 4 + k * 0x44)
        if e[0] != 0 or not (0 < e[2] <= 16 and 0 < e[3] <= 64 and e[4] >= 1 and e[5] >= 1 and e[6] >= 0):
            continue
        for r in range(e[3]):
            for c in range(e[2]):
                out.append((e[1] + 16 * r + c, e[4], e[2], e[5], e[6]))
    return out


def anim_frames(anims, v):
    """칸 값 v(합성이면 0x8000|번호)가 애니메이션 동안 보이는 칸 값들."""
    if v >= 0xfffd or not v & 0x8000 or (v & 0x7fff) not in anims:
        return [v]
    f, st, _, _ = anims[v & 0x7fff]
    return [0x8000 | ((v & 0x7fff) + st * i) for i in range(f)]


class EngineWater:
    """칸 값마다 엔진이 신4 물을 그리는 픽셀(엔진 MapPackSet::water_cell, Scene::pack_water 와 같은 규칙): 레이어를
    0..32 불투명도로 겹치고(4843b4), 플래그 OR 의 텍스처 비트가 있고 겹친 불투명도가 고르지 않으면(4848f0·4846d4) 불투명도
    q < 32 픽셀이 물(슬롯 q 가 채워졌으면 그것, 아니면 바닥 위 종류가 아닐 때 슬롯 0)."""
    def __init__(self, tiles, flags, comp, clear=None):
        self.clear = clear
        self.q = (tiles[..., 3].astype(np.int32) * 32) // 255
        self.rgb = tiles[..., :3].astype(np.int32) * 31 // 255
        self.flags, self.comp, self.cache = flags, comp, {}

    def kind(self, v):
        if v in self.cache:
            return self.cache[v]
        if v & 0x8000:
            k = v & 0x7fff
            ls = [int(t) for t in self.comp[k][:14] if t and t < len(self.q)] if k < len(self.comp) else []
        else:
            ls = [v] if v < len(self.q) else []
        q = np.zeros((16, 16), np.int32)
        pix = np.zeros((16, 16, 3), np.int32)
        bits = 0
        for t in ls:
            bits |= int(self.flags[t]) if t < len(self.flags) else 0
            bl, c = self.q[t], self.rgb[t]
            full, empty = bl == 32, (q == 0) & (bl < 32)
            mix = ~full & ~empty & (bl > 0)
            pix = np.where((full | empty)[..., None], c, np.where(mix[..., None], (pix * (32 - bl[..., None]) >> 5) + (c * bl[..., None] >> 5), pix))
            q = np.where(full, 32, np.where(empty, bl, np.where(mix, 32 - ((32 - q) * (32 - bl) >> 5), q)))
            if self.clear is not None and t < len(self.clear):
                q = np.where(self.clear[t], 0, q)
        r = None
        if bits & 0x06 and (q != 32).any():
            varies = (q != q.flat[0]).any()
            pv = (pix != pix[0, 0]).any()
            b = (0x02 if varies else 0x10 if pv else 0x04) | ((0x40 if varies else 0x20) if bits & 0x60 else 0)
            kind = (8 if b & 0x02 else 0) if b & 0x60 else 5
            if kind:
                r = (kind == 8, q)
        self.cache[v] = r
        return r

    def mask(self, v, slots):
        """16×16 bool: 칸 값 v 에서 엔진이 물을 그리는 픽셀(slots = 채워진 슬롯 비트), 없으면 None."""
        if not slots or v >= 0xfffd or v == 0xffff:
            return None
        r = self.kind(int(v))
        if r is None:
            return None
        over_floor, q = r
        m = (q < 32) & (((q > 0) & ((slots >> np.minimum(q, 31)) & 1).astype(bool)) | (not over_floor and bool(slots & 1)))
        return m if m.any() else None


class Coverage:
    """신4 칸 그림이 덮는 비율(바닥·칸·위 레이어를 겹친 불투명도 95% 이상인 픽셀). 신4 의 물·폭포 칸은
    거의 투명한 자리표시 타일이고 그림은 exe 가 따로 그리므로, 덮는 비율이 낮은 칸은 구4 타일로 둔다.
    반투명한 그림자 타일만 있고 밑에 바닥이 없는 칸(물 위 다리 그림자 등)도 덮지 못한 것으로 센다.
    water(EngineWater)·slots 를 주면 엔진이 신4 물을 그리는 픽셀은 덮인 것으로 센다.
    anims({합성: (프레임 수, 걸음, 주기, 멈춤)})를 주면 애니메이션 칸 값은 프레임 중 가장 많이 덮는 것으로 센다."""
    def __init__(self, tiles, comp, water=None, slots=0, anims=None):
        self.a = tiles[..., 3].astype(np.float32) / 255
        self.comp, self.cache = comp, {}
        self.water, self.slots, self.anims = water, slots, anims or {}

    def __call__(self, floor, main, top, seen=False):
        """seen: 덮는 비율 대신 조금이라도 보이는 픽셀(불투명도 5% 이상)의 비율."""
        top = int(top) & 0xffff
        key = (int(floor), int(main), top, seen)
        if key in self.cache:
            return self.cache[key]
        fr = anim_frames(self.anims, int(main))
        if len(fr) > 1:
            r = max(self._one(floor, v, top, seen) for v in fr)
            self.cache[key] = r
            return r
        r = self._one(floor, main, top, seen)
        self.cache[key] = r
        return r

    def _one(self, floor, main, top, seen):
        ts = []
        if floor != 0xffff:
            ts.append(floor)
        if main != 0xffff and main & 0x8000:
            k = main & 0x7fff
            if k < 256 and floor == 0xffff:
                ts.append(k)
            if k < len(self.comp):
                ts += [int(t) for t in self.comp[k][:14] if t]
        elif main != 0xffff:
            ts.append(main)
        if top != 0xffff:
            ts.append(top)
        clear = np.ones((16, 16), np.float32)
        for t in ts:
            if t < len(self.a):
                clear *= 1 - self.a[t]
        cover = (1 - clear) >= (0.05 if seen else 0.95)
        wm = self.water.mask(main, self.slots) if self.water is not None else None
        if wm is not None:
            cover |= wm
        return float(cover.mean())


def main(argv):
    old_root, lib, out = argv[:3]
    excluded = set() if '--all' in argv[3:] else EXCLUDED
    if '--exclude' in argv[3:]:
        excluded = set(argv[argv.index('--exclude') + 1].split(','))
    for d in ('tiles', 'comp', 'floor', 'deco', 'keep'):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    O, N = Old(old_root), New(lib)
    scen = N.scenarios()
    by_layout = defaultdict(set)
    by_comp = defaultdict(set)
    ts_codes = defaultdict(set)
    for _, code, lay, ts, cp in scen:
        by_layout[lay].add((ts, cp))
        by_comp[cp].add(ts)
        ts_codes[ts].add(code)

    def night_ts(ts):
        return all(c[-1:].isalpha() for c in ts_codes[ts])
    layouts = {}
    for lay in sorted(by_layout):
        b = N.map(lay)
        if b and b[:4] == b'MAP3' and len(b) >= 4 + 128000:
            layouts[lay] = N.layout(lay)
    comps = {cp: N.comp(cp) for cp in sorted(by_comp) if N.map(cp)}
    print('신4: 시나리오 %d, 배치 %d, 합성표 %d' % (len(scen), len(layouts), len(comps)), flush=True)

    # 구4 맵마다 가장 같은 신4 배치
    best_layout = {}
    report = []
    scenes = list(O.scenes())
    for rid, d in scenes:
        w = struct.unpack_from('<4H', d, 0)
        mt = tag(w[0])
        if mt in best_layout:
            continue
        m = O.rec(w[0])
        if not m or len(m) < W * H * 2:
            best_layout[mt] = None
            continue
        _, oh, ov, oc, oe = old_cells(m)
        best = None
        for lay, a in layouts.items():
            nh, nv, nc = new_cells(a)
            hm = oh == nh
            cm = (ov == nv) & (oc == nc)
            sc = float((hm & cm).mean())
            # 같은 점수면 시나리오가 많이 쓰는 배치(이벤트 전용 사본보다 본 맵)
            if best is None or (round(sc, 3), len(by_layout[lay])) > (round(best[0], 3), len(by_layout[best[1]])):
                best = (sc, lay, float(hm.mean()), float(cm.mean()))
        best_layout[mt] = best
    print('구4 맵 %d 대조' % len(best_layout), flush=True)

    # 기본 바닥: 같은 합성표를 쓰는 신4 배치들에서 칸 값별로 가장 흔한 바닥(0 = 없음은 빼고).
    # 구4 칸 값(원본 256 + 합성 512)마다. 바닥 fffd = 이 값은 구4 타일로 그림.
    stats, floors = {}, {}

    used = {}

    def used_keys(cp):
        """이 합성표를 쓰는 신4 배치들에 나오는 칸 값(합성이면 0x8000|번호)."""
        if cp not in used:
            k = set()
            for lay, a in layouts.items():
                if any(c == cp for _, c in by_layout[lay]):
                    nh, nv, nc = new_cells(a)
                    k |= set(np.unique(np.where(nc, 0x8000 | nv, nv)).tolist())
            used[cp] = k
        return used[cp]

    used_t = {}

    def used_tiles(cp):
        """이 합성표를 쓰는 신4 배치들이 그리는 타일(칸의 원본 타일, 쓰는 합성의 레이어, 바닥·위 레이어)."""
        if cp not in used_t:
            t = set()
            for lay, a in layouts.items():
                if any(c == cp for _, c in by_layout[lay]):
                    nh, nv, nc = new_cells(a)
                    for v in np.unique(nv[nc]).tolist():
                        if v < len(comps[cp]):
                            t |= {int(x) for x in comps[cp][v][:14] if x}
                    t |= set(np.unique(nv[~nc]).tolist())
                    t |= set(np.unique(a[..., 8] | a[..., 9] << 8).tolist()) | set(np.unique(a[..., 6] | a[..., 7] << 8).tolist())
            used_t[cp] = t
        return used_t[cp]

    waters, flags_of, anim_cache = {}, {}, {}

    def shade_of(ts):
        if ts not in shades:
            shades[ts] = shaded_tiles(N.tiles(ts))
        return shades[ts]

    def stacked(cp):
        """이 합성표를 쓰는 신4 배치들에서 위아래로 맞닿은 칸 값 짝 {(위, 아래)}."""
        if cp not in pairs_of:
            k = set()
            for lay, a in layouts.items():
                if any(c == cp for _, c in by_layout[lay]):
                    nh, nv, nc = new_cells(a)
                    m = np.where(nc, 0x8000 | nv, nv)
                    k |= set(zip(m[:-1].ravel().tolist(), m[1:].ravel().tolist()))
            pairs_of[cp] = k
        return pairs_of[cp]

    def engine_water(ts, cp):
        if (ts, cp) not in waters:
            if ts not in flags_of:
                flags_of[ts] = tile_flags(N, ts)
            waters[ts, cp] = EngineWater(N.tiles(ts), flags_of[ts], comps[cp], tile_clear(N, ts))
        return waters[ts, cp]

    def pair_slots(ts, cp):
        """짝 (ts, cp) 를 쓰는 신4 배치 모두가 엔진 물로 채우는 슬롯 비트. 물 효과가 하나도 없는 배치는 물 칸도 없는
        배치(세타 본 맵 TN37000 의 배치 196 과 짝 466·93 을 같이 쓰는 배치 217 은 물 칸 0)라 빼고 본다."""
        m = None
        for lay in layouts:
            if (ts, cp) in by_layout[lay]:
                s_ = engine_slots(N, lay)
                if not s_:
                    continue
                m = s_ if m is None else m & s_
        return m or 0

    def scene_water(ts, cp, lay):
        """장면에 넣는 물: 장면의 신4 배치(lay, 그 배치가 이 짝을 쓰면)의 물 전부(WATER_LAYOUT 이면 그 배치의 물),
        아니면 짝을 쓰는 배치 하나에서 pair_slots 의 슬롯만. [(배치, 번호, 인자)]."""
        if lay is not None and (ts, cp) in by_layout[lay]:
            if lay in WATER_LAYOUT:
                return [(WATER_LAYOUT[lay], k, e) for k, e in water_effects(N, WATER_LAYOUT[lay])]
            return [(lay, k, e) for k, e in water_effects(N, lay)]
        slots = pair_slots(ts, cp)
        if not slots:
            return []
        for l2 in layouts:
            if (ts, cp) in by_layout[l2]:
                return [(l2, k, e) for k, e in water_effects(N, l2) if slots >> e[0] & 1]
        return []

    def scene_sea(ts, cp, lay):
        """장면에 넣는 종류 24 의 배치, 없으면 None. scene_water 와 같이 장면의 신4 배치, 아니면 짝을 쓰는 배치
        모두가 슬롯 0 을 채울 때 그 가운데 종류 24 가 있는 배치."""
        if lay is not None and (ts, cp) in by_layout[lay]:
            lay = WATER_LAYOUT.get(lay, lay)
            return lay if sea_effect(N, lay) else None
        if not pair_slots(ts, cp) & 1:
            return None
        for l2 in layouts:
            if (ts, cp) in by_layout[l2] and sea_effect(N, l2):
                return l2
        return None

    def scene_anims(ts, cp, lay):
        """장면에 넣는 타일 애니메이션: 장면의 신4 배치(lay, 그 배치가 이 짝을 쓰면)의 효과표 종류 0 과, 그 배치·짝을 쓰는
        시나리오의 op 0c. 같은 합성은 시나리오에서 가장 흔한 것, 배치 효과표가 있으면 그것.
        {합성: (프레임 수, 걸음, 주기, 멈춤)}."""
        if lay is None or (ts, cp) not in by_layout[lay]:
            return {}
        if lay in WATER_LAYOUT:
            # 그 배치의 애니메이션(그 배치를 쓰는 시나리오의 op 0c 와 효과표 종류 0)
            l2 = WATER_LAYOUT[lay]
            return scene_anims(*sorted(by_layout[l2])[0], l2)
        if (lay, ts, cp) in anim_cache:
            return anim_cache[lay, ts, cp]
        ncomp = len(comps[cp])
        cnt = defaultdict(Counter)
        for i, _, l2, t2, c2 in scen:
            if (l2, t2, c2) != (lay, ts, cp):
                continue
            b = N.entry('SCENARIO.KAT', i) or N.entry('SCENARIO.DAT', i)
            for c, f, per, pa in script_anims(b or b'', ncomp):
                cnt[c][(f, 1, per, pa)] += 1
        out = {c: n.most_common(1)[0][0] for c, n in cnt.items()}
        for c, f, st, per, pa in layout_anims(N, lay):
            out[c] = (f, st, per, pa)
        out = {c: a for c, a in out.items() if c + a[1] * (a[0] - 1) < ncomp and a[0] - 1 + a[3] >= 1}
        anim_cache[lay, ts, cp] = out
        return out

    def floor_table(ts, cp):
        if (ts, cp) in floors:
            return floors[ts, cp]
        if cp not in stats:
            cnt = defaultdict(Counter)
            grids = []
            for lay, a in layouts.items():
                if not any(c == cp for _, c in by_layout[lay]):
                    continue
                nh, nv, nc = new_cells(a)
                key = np.where(nc, 0x8000 | nv, nv).ravel()
                fl = a[..., 8] | a[..., 9] << 8
                grids += [fl, np.zeros((1, W), fl.dtype)]
                for k, f in zip(key.tolist(), fl.ravel().tolist()):
                    if f not in (0, 0xffff):
                        cnt[k][f] += 1
            tex = {}
            if cp in FLOOR_BY_TEXTURE and grids:
                surf = np.concatenate(grids)
                tex = floor_textures(surf, (surf != 0) & (surf != 0xffff))
            stats[cp] = (cnt, tex)
        cnt, tex = stats[cp]
        # 엔진 물: 이 짝을 쓰는 신4 배치 모두가 채우는 슬롯만(어느 장면에도 그 물이 들어간다, scene_water)
        slots = pair_slots(ts, cp)
        ew = engine_water(ts, cp)
        cov = Coverage(N.tiles(ts), comps[cp], ew, slots)
        t = {}
        for k in list(range(256)) + [0x8000 | i for i in range(512)]:
            fl = cnt[k].most_common(1)[0][0] if cnt.get(k) else 0xffff
            if cnt.get(k) and cp in FLOOR_BY_TEXTURE:
                by_tex = Counter()
                for f, n in cnt[k].items():
                    by_tex[tex.get(f, f)] += n
                best = max(by_tex.values())
                # 가장 많은 무늬(같으면 가장 많은 타일이 든 무늬) 안에서 가장 많은 타일
                fl = max(cnt[k].items(), key=lambda e: (by_tex[tex.get(e[0], e[0])] == best, e[1]))[0]
            wet = ew.mask(k, slots) is not None
            if cov(fl, k, 0xffff) < KEEP_BELOW or (not wet and water_cells(np.array([k]), comps[cp], WATER_TILES.get(ts)).any()):
                fl = 0xfffd
            t[k] = fl
        floors[ts, cp] = t
        return t

    tiles_done, comp_done, water_done, flags_done = set(), {}, set(), set()
    shades, pairs_of = {}, {}
    deco_recs, deco_blank, deco_clash = {}, {}, {}
    deco_removed, deco_emblem, deco_floor, deco_stale, deco_fill, deco_nofloor = {}, {}, {}, {}, {}, {}
    deco_raised, deco_attached, deco_level, deco_water = {}, {}, {}, {}
    deco_nonblock, deco_cuttop, deco_moved, deco_oldarea = {}, {}, {}, {}
    deco_newwater = {}
    deco_oldobj = {}
    deco_objects, deco_newspot, deco_lost = {}, {}, {}
    extra_tiles = defaultdict(list)
    emblems, boards = Emblems(N), Emblems(N, BOARD_REFS)
    deco_done = {}
    lines = []
    swaps = defaultdict(list)
    floor_need = set()
    by_number = defaultdict(dict)    # (타일셋, 합성표) → {(맵, 장식): (장면, 칸 번호, 바닥, 번호로 그리는 칸)}
    agree_cache = {}
    keep_report, clash_report, change_report = [], [], []
    ships = []
    for rid, d in scenes:
        w = struct.unpack_from('<4H', d, 0)
        mt, tt, ct = tag(w[0]), tag(w[2]), tag(w[3])
        ts_old, cp_old = O.rec(w[2]), O.rec(w[3])
        if not ts_old or len(ts_old) < 0x8000 or not cp_old or len(cp_old) < 512 * 16:
            continue
        bl = best_layout.get(mt)
        if tag(rid) in ship_scenes.SCENES:    # 배 장면은 ship_scenes.py 가 따로 만든다
            ships.append((tag(rid), w))
            continue
        if tag(rid) in excluded:
            report.append((tag(rid), mt, '-', '-', '-', '-', '제외(EXCLUDED)'))
            continue
        if mt in REBUILT or tag(rid) in NO_NEW4_LOOK or not bl or bl[0] < SAME_MIN or bl[2] < SAME_HEIGHT_MIN:
            report.append((tag(rid), mt, bl[1] if bl else '-', '%.4f' % bl[0] if bl else '-',
                           '%.4f' % bl[2] if bl else '-', '%.4f' % bl[3] if bl else '-',
                           '제외(신4 가 다시 만든 맵)'))
            swaps[w[2]].append((tag(rid), w, bl[1] if bl else None))
            continue
        cands = set()
        use_deco = False
        if bl and bl[3] >= 0.6:
            cands |= by_layout[bl[1]]
            use_deco = bl[3] >= DECO_CELL and bl[2] >= DECO_HEIGHT
        if ct not in agree_cache:
            agree_cache[ct] = {cp: comp_agree(cp_old, comps[cp]) for cp in comps}
        agree = agree_cache[ct]
        lim = COMP_MIN_DECO if use_deco else COMP_MIN
        cands = {(ts, cp) for ts, cp in cands if agree.get(cp, 0) >= lim}
        if not cands:
            use_deco = False
            for cp, a in agree.items():
                if a >= 0.9:
                    cands |= {(ts, cp) for ts in by_comp[cp]}
        if not cands:
            report.append((tag(rid), mt, '-', '-', '-', '-', '짝 없음'))
            continue
        # 신4 의 밤·저녁 판 타일셋(코드 끝이 글자인 시나리오, TN4801Z 등)이 후보이면 같은 합성표를 쓰는 낮 타일셋도 후보에
        # 넣고(타일 번호가 같은 짝), 구4 타일과 색이 가까운 쪽을 고른다. 키트 E#1·E#147 은 구4 가 낮 색이라 24, 구4 도
        # 푸른 밤 색인 D#59 는 밤 판 그대로.
        cands |= {(t2, c) for t, c in cands if night_ts(t) for t2 in by_comp[c] if not night_ts(t2)}
        old_t = old_tiles_rgba(ts_old)
        ts, cp = min(cands, key=lambda c: (colour_dist(old_t, N.tiles(c[0])), c))
        # 신4 타일셋이 구4 타일을 색만 옮긴 사본(구4 색 하나가 늘 같은 신4 색 하나, 256 타일 전부)이고 신4 배치·합성표도
        # 구4 와 같으면 신4 가 다시 그리지 않은 맵이다(길 J#26: 신4 배치 172·타일셋 53, 시나리오 RD24000 은 251바이트로
        # 이벤트가 없음). 팩에 넣으면 구4 그림을 색만 바꿔 그리면서 op 24 물 움직임만 잃으므로 뺀다.
        if bl and bl[0] >= 0.999 and colour_copy(old_t, N.tiles(ts)):
            report.append((tag(rid), mt, bl[1], '%.4f' % bl[0], '-', '-', '제외(구4 사본: 신4 가 다시 그리지 않음)'))
            continue
        if ts not in tiles_done:
            t = N.tiles(ts)
            n = len(t)
            img = np.zeros((((n + 15) // 16) * 16, 256, 4), np.uint8)
            for k in range(n):
                img[(k // 16) * 16:(k // 16) * 16 + 16, (k % 16) * 16:(k % 16) * 16 + 16] = t[k]
            Image.fromarray(img, 'RGBA').save(os.path.join(out, 'tiles', 't%03d.png' % ts))
            tiles_done.add(ts)
        comp_done.setdefault(cp, set()).add(ts)
        floor_need.add((ts, cp))
        deco = '-'
        if use_deco:
            lay = bl[1]
            deco = '%s_%d' % (mt.replace('#', '_'), lay)
            if deco not in deco_done:
                o, oh, ov, oc, oe = old_cells(O.rec(w[0]))
                a = layouts[lay]
                nh, nv, nc = new_cells(a)
                # 위 레이어는 타일 번호에 신4 칸 바이트 [1](위 레이어 깊이, TOP_SHIFT)을 붙여 들고 다닌다
                top = a[..., 6] | a[..., 7] << 8
                top = np.where(top == 0xffff, 0xffff, top | a[..., 1] << TOP_SHIFT)
                floor = a[..., 8] | a[..., 9] << 8
                main = np.where(nc, 0x8000 | nv, nv)
                main = np.where(nv == 0xffff, 0xffff, main)
                new_main = main.copy()
                # 높이가 같은 칸은 신4 가 그 자리에 그린 그대로(칸·위 레이어·바닥). 높이가 다르면 장식을 쓰지 않는다.
                # 걷는 판정은 구4 그대로(칸 값·높이·합성 마스크)이므로, 신4 가 그 자리에 그린 물건의 높이
                # 마스크(합성표 15번째 u16)가 구4 칸의 마스크와 다르면 그 칸은 장식을 쓰지 않고, 구4 칸 값과
                # 같은 번호의 신4 합성(레이어가 같은 짝)으로 그린다.
                om, nm = old_mask(o, cp_old), new_mask(nv, nc, comps[cp])
                ok = (oh == nh) & ~oe
                clash = ok & ((om | 1) != (nm | 1) if mt in MASK_BIT0_SAME else om != nm)
                # 구4 물건이 마스크는 있어도 둘레 땅에 선 인물을 막지 않는 칸(보른 화단의 작은 자갈: 높이 5, 마스크 3 = 높이 5·6
                # 만 막혀 땅 높이 6 위로는 지나감)에 신4 가 아무것도 두지 않았으면 신4 그림을 쓴다(구4 물건만 남기면 신4 바닥
                # 사이에 구4 번호 그림이 네모로 남는다). HOLD 자리는 구4 물건을 그대로 둔다.
                # 물건 단위(4방향으로 이어진 그런 칸 덩어리)로 본다: 바위 윗줄처럼 그 칸만은 지나가도 아랫줄이 막으면 물건 전체를 둔다.
                # 높이가 한 층 다른 칸도 신4 가 그 자리에 원본 타일(땅)만 두었으면 같다(보른 부두 길 자갈: 구4 높이 5, 신4 땅 6).
                # 신4 에만 있는 원본 타일(256 번 이상) 칸은 신4 가 그 구역을 다른 짜임으로 다시 깐 것이라 넣지 않는다(울트 양배추밭:
                # 구4 양배추는 땅보다 낮아 지나가지만, 신4 는 양배추를 다른 칸에 둠).
                cand = (clash | ((oh != nh) & ~oe & (np.abs(nh - oh) <= 1) & ~nc & (nv != 0xffff))) & (nm == 0) & (om != 0)
                cand &= nc | (nv < 256)
                stop = blocks(o, om)
                hold = np.zeros((H, W), bool)
                for hx, hy in HOLD.get(mt, ()):
                    hold[hy, hx] = True
                stop |= hold
                nonblock = np.zeros((H, W), bool)
                for comp_ in blobs(cand):
                    ys, xs = map(np.array, zip(*comp_))
                    if not stop[ys, xs].any():
                        nonblock[ys, xs] = True
                clash &= ~nonblock
                deco_nonblock[deco] = list(zip(*np.nonzero(nonblock)))
                deco_clash[deco] = (clash & (nm & ~om != 0), clash & (om & ~nm != 0))
                ok &= ~clash
                # 신4 가 구4 물건을 치우거나 옮긴 자리(세타 창고의 술통·상자 등): 높이 마스크가 다른 칸만 구4 번호로 그리면
                # 여러 칸짜리 물건이 반쪽만 남거나 신4 물건과 겹친다. 그래서 칸 값이 신4 와 다른 칸끼리 이어진 덩어리에
                # 마스크가 다른 칸이 하나라도 있으면 덩어리 전체를 구4 칸 번호로 그린다. 물건 무더기 크기(OBJECT_MOST 칸)까지만:
                # 그보다 큰 덩어리는 신4 가 그 구역을 다시 꾸민 것이라 신4 그림을 그대로 둔다.
                # 덩어리는 구4 합성 칸 중 그 번호를 신4 도 이 합성표의 배치에서 쓰는 칸만 잇는다(원본 타일 칸은 땅이 많고,
                # 신4 가 쓰지 않는 번호는 신4 합성표에 옛 조각이 남아 있다).
                differ = (oh == nh) & ~oe & ~((ov == nv) & (oc == nc)) & (o >= 0x8000)
                differ &= np.isin(0x8000 | ((o >> 6) & 0x1ff), list(used_keys(cp)))
                removed = grow(differ, clash, OBJECT_MOST) & ok
                deco_removed[deco] = int(removed.sum())
                ok &= ~removed
                key = np.where(o >= 0x8000, 0x8000 | ((o >> 6) & 0x1ff), (o >> 6) & 0xff)
                unused = ~np.isin(key, list(used_keys(cp)))
                # 높이가 다른 구4 물건 칸(마스크 있음)인데 신4 가 그 자리를 두 층 이상 높게 다시 지은 칸(필딘 작은 분수의 벽돌
                # 턱): 둘 다 막힌 물건이라 신4 그림을 쓴다. 구4 번호의 신4 합성은 신4 가 다른 자리(큰 분수)에 쓰는 흰 돌 턱이라
                # 벽돌 사이에 베이지 줄로 보인다.
                raised = (oh != nh) & ~oe & (om != 0) & ~unused & (nh - oh >= 2)
                # 그 턱에 붙은, 높이는 같고 마스크만 다른 칸(턱 윗줄)도 같은 신4 벽돌이다
                raised = grow(raised | clash, raised, OBJECT_MOST)
                clash &= ~raised
                ok |= raised
                deco_raised[deco] = list(zip(*np.nonzero(raised)))
                # 구4 번호로 그리는 물건에 붙은 칸 중 신4 가 다른 원본 타일을 둔 칸도 구4 번호로 그린다.
                # 물건 = 높이 마스크가 다른 칸, 위 덩어리, 높이가 한 층 다르고 신4 가 쓰지 않는 번호의 마스크 칸. 잇는 칸:
                # - 구4 번호를 신4 가 이 합성표에서 안 쓰는 원본 타일 칸: 구4 물건의 나머지 조각이다(뉴보른 부두 계선주: 윗부분만
                #   구4 번호로 그리면 밑동이 신4 땅으로 지워짐).
                # - 신4 에만 있는 원본 타일(256 번 이상) 칸: 신4 가 그 구역을 다른 짜임으로 다시 깐 것이라 섞으면 신4 물건이
                #   반쪽 난다(울트 양배추밭: 신4 는 두 칸짜리 양배추를 다른 칸에 둠, 보른 화단: 신4 는 두 화단을 큰 화단 하나로).
                # 신4 합성 물건 칸은 잇지 않는다(그 물건이 반쪽 난다).
                low = (oh != nh) & ~oe & (om != 0) & unused & (np.abs(nh - oh) <= 1) & ~nonblock
                # HOLD 물건은 그 칸만 구4 로 남기고 둘레 신4 그림(보른 화단의 풀밭·나무)은 그대로 둔다
                seed = (clash | removed | low) & ~hold
                differ_raw = (oh == nh) & ~oe & ~((ov == nv) & (oc == nc)) & ~nc & (nv != 0xffff)
                attached = grow((differ_raw & (unused | (nv >= 256))) | seed, seed, OBJECT_MOST) & ok & ~seed
                ok &= ~attached
                ok |= nonblock
                deco_attached[deco] = list(zip(*np.nonzero(attached)))
                main = np.where(ok, main, 0xfffe)
                floor = np.where(floor == 0, 0xffff, floor)
                # 장식을 쓰지 않는 칸(fffe)은 구4 칸 값과 같은 번호의 신4 합성·타일로 그리는데, 신4 가 그 자리를 구4 보다
                # 높게(절벽 등) 다시 그렸고 이 합성표의 신4 배치가 그 번호를 쓰지 않으면, 합성표에 남은 번호의 그림이 구4 와
                # 맞지 않아 구4 에서 지나가는 자리가 막혀 보인다(현자의 관 북쪽 동굴 입구). 그런 칸은 구4 타일로 그린다.
                stale = (main == 0xfffe) & ~((o >= 0x4000) & (o < 0x8000)) & unused & (nh > oh)
                # 한두 칸짜리는 두고 지나가는 자리 크기(STALE_MIN 칸 이상)이면서 신4 가 두 층 이상 높게 그린 칸이 있는
                # 덩어리만(한 층 차이는 밭·덤불처럼 신4 가 땅을 조금 돋운 것)
                stale &= ~grow(stale, stale, STALE_MIN - 1)
                stale = grow(stale, stale & (nh - oh >= 2), H * W)
                # 덩어리 안에서 구4 높이도 한 가지, 신4 높이도 한 가지이고 신4 칸이 모두 원본 타일(합성 물건 없음)이면 땅 높이만
                # 옮긴 평지다(뉴보른 부두 위 광장: 구4 의 낮은 흙길을 신4 는 광장 높이의 모래로 깜). 구4 타일로 그리면 둘레 신4
                # 모래 사이에 구4 흙과 자갈 테두리가 띠로 남으므로, 같은 높이 짝의 장식 안 쓰는 칸까지 신4 그림으로 그린다.
                level = np.zeros((H, W), bool)
                for comp_ in blobs(stale):
                    ys, xs = zip(*comp_)
                    ys, xs = np.array(ys), np.array(xs)
                    if len(set(oh[ys, xs].tolist())) == 1 and len(set(nh[ys, xs].tolist())) == 1 and not nc[ys, xs].any():
                        pair = (main == 0xfffe) & ~oe & (oh == oh[ys[0], xs[0]]) & (nh == nh[ys[0], xs[0]])
                        level |= grow(pair, np.isin(np.arange(H * W).reshape(H, W), ys * W + xs), H * W)
                stale &= ~level
                main = np.where(level, new_main, main)
                deco_level[deco] = list(zip(*np.nonzero(level)))
                main = np.where(stale, 0xfffd, main)
                deco_stale[deco] = list(zip(*np.nonzero(stale)))
                d_slots = water_slots([(k, e) for _, k, e in scene_water(ts, cp, lay)])
                if scene_sea(ts, cp, lay) is not None:
                    d_slots |= 1
                d_anims = scene_anims(ts, cp, lay)
                d_cov = Coverage(N.tiles(ts), comps[cp], engine_water(ts, cp), d_slots, d_anims)
                # 장식을 안 쓰는 칸(높이·마스크가 신4 와 다름) 중 구4 가 막은 칸(마스크 있음)이고, 구4 칸 번호를 이 합성표의 신4
                # 배치가 쓰지 않거나 NEW_WATER_OLD 의 번호이며, 신4 는 그 자리에 엔진이 그리는 물(KEEP_BELOW 이상)을 둔 칸은
                # 신4 배치 그림으로 그린다.
                # 쓰지 않는 번호의 신4 합성은 합성표에 남은 옛 조각이라 물 한가운데 풀·흙 네모로 나온다(울트 냇물: 구4 연잎
                # 합성 bd 의 신4 합성 bd 는 풀 타일 2b). 구4 도 막은 물 칸이라 걷는 판정과 그림이 어긋나지 않는다.
                # 구4 마스크가 낮은 칸(WATER_LOW_MASK 미만: 물 면·물풀)만: 엔진 물 슬롯은 빛나는 바닥에도 쓰여(스코티아굴
                # E#43), 높이 마스크가 높은 구4 물건(등잔 받침 101·81)을 신4 바닥으로 지우면 막힌 자리가 빈 바닥으로 보인다.
                lay_floor_ = a[..., 8] | a[..., 9] << 8
                lay_floor_ = np.where(lay_floor_ == 0, 0xffff, lay_floor_)
                lay_top_ = a[..., 6] | a[..., 7] << 8
                lay_top_ = np.where(lay_top_ == 0xffff, 0xffff, lay_top_ | a[..., 1] << TOP_SHIFT)
                new_water = np.zeros((H, W), bool)
                if d_slots:
                    for y, x in zip(*np.nonzero((main == 0xfffe) & (om != 0) & (om < WATER_LOW_MASK) & ~oe & (new_main < 0xfffd))):
                        v = int(new_main[y, x])
                        k_ = int(key[y, x])
                        if not unused[y, x] and k_ not in NEW_WATER_OLD.get(mt, ()):
                            continue
                        if (engine_water(ts, cp).mask(v, d_slots) is not None
                                and d_cov(lay_floor_[y, x], v, lay_top_[y, x]) >= KEEP_BELOW):
                            new_water[y, x] = True
                floor = np.where(new_water, lay_floor_, floor)
                main = np.where(new_water, new_main, main)
                top = np.where(new_water, lay_top_, top)
                deco_newwater[deco] = list(zip(*np.nonzero(new_water)))
                # 남은 장식 안 쓰는 칸 중 구4 가 막은 물건 칸(마스크 있음)이고, 같은 구4 칸 값의 장식 칸이 없어(엔진이 빌려 올
                # 그림이 없음) 칸 번호로 그려지는데, 그 번호의 신4 합성이 이 합성표의 신4 배치들이 어디에도 쓰지 않는 타일로만
                # 된 칸은 구4 타일로 그린다. 합성표·타일셋에 남은 옛 조각이라 엉뚱한 그림이 나온다(스코티아굴 E#43 (68,61):
                # 구4 등잔 불꽃 합성 104(마스크 101)의 신4 합성 104 는 어느 배치도 안 쓰는 파란 네모 타일 105 한 장).
                lend = np.isin(o, np.unique(o[main != 0xfffe]))
                stale_pic = np.zeros((H, W), bool)
                ut_ = used_tiles(cp)
                for y, x in zip(*np.nonzero((main == 0xfffe) & unused & (om != 0) & ~oe & ~new_water & ~lend)):
                    k_ = int(key[y, x])
                    ls_ = [int(t) for t in comps[cp][k_ & 0x7fff][:14] if t] if k_ & 0x8000 and (k_ & 0x7fff) < len(comps[cp]) else []
                    stale_pic[y, x] = bool(ls_) and not any(t in ut_ for t in ls_)
                old_obj = stale_pic
                main = np.where(old_obj, 0xfffd, main)
                deco_oldobj[deco] = list(zip(*np.nonzero(old_obj)))
                # 신4 가 그 자리에 반투명 물 판(WATER_SHEET)만 깐 물 칸 중 다음 칸은 구4 타일로 그린다(신4 바닥이 없는 물 칸이
                # Coverage 로 구4 타일인 것과 같게).
                # - 장식을 안 쓰는 칸: 구4 번호로 그리면 신4 가 그 번호에 둔 흙 타일이 물 한가운데 네모로 나온다.
                # - 구4 는 물 위에 물건(합성 레이어: 연잎·갈대)을 둔 칸인데 신4 는 다른 칸 값으로 맨물만 둔 칸: 신4 물에는 그 수초
                #   그림이 없어 신4 그림으로 두면 빠진다(울트 냇물·남쪽 물가).
                ocomp = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16)[:, :14]
                on_water = (o >= 0x8000) & (ocomp[(o >> 6) & 0x1ff] != 0).any(-1) & ~((ov == nv) & (oc == nc))
                water = water_sheet(new_main, comps[cp], N.tiles(ts)) & (main != 0xfffd) & ~oe
                water &= (main == 0xfffe) | on_water
                water &= ~new_water
                water |= water_cells(new_main, comps[cp], WATER_TILES.get(ts)) & (top == 0xffff) & ~oe & (main != 0xfffd)
                water |= (oh <= 1) & np.isin(np.where(oc, 0x8000 | ov, ov), list(WATER_OLD.get(mt, ()))) & ~oe & (main != 0xfffd)
                # 엔진이 신4 물을 그리는 칸(신4 칸 그림과 물이 칸을 KEEP_BELOW 이상 덮는 칸)은 신4 그림 그대로
                # 신4 타일 애니메이션(scene_anims) 칸도 엔진이 신4 프레임으로 그리므로 같다.
                if d_slots or d_anims:
                    for y, x in zip(*np.nonzero(water)):
                        v = int(new_main[y, x])
                        moving = len(anim_frames(d_anims, v)) > 1 or any(
                            engine_water(ts, cp).mask(f_, d_slots) is not None for f_ in anim_frames(d_anims, v))
                        if moving and d_cov(floor[y, x], new_main[y, x], top[y, x]) >= KEEP_BELOW:
                            water[y, x] = False
                deco_water[deco] = list(zip(*np.nonzero(water)))
                main = np.where(water, 0xfffd, main)
                deco_fill[deco] = fill_placeholders(floor, main, top, key, floor_table(ts, cp))
                deco_nofloor[deco] = fill_floor(floor, main, top, key, floor_table(ts, cp))
                deco_floor[deco] = floor_fragments(floor, main, top, o, N.tiles(ts))
                cpa = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16).astype(np.int32)
                signs = sign_overlays(o, cpa, ts_old, old_t[..., 3] > 128)[0]
                deco_emblem[deco] = emblem_cover(floor, main, top, comps[cp], emblems(ts), oh, o, floor_table(ts, cp),
                                                 signs, boards(ts))
                # 신4 위 레이어 물건(나무 등, 8방향으로 이어진 위 레이어 칸)의 칸 중 절반 이상이 신4 장식을 쓰지 않으면(구4 번호·구4
                # 타일로 그림) 그 칸들에서는 위 레이어가 빠져 물건 가장자리 조각만 남는다(보른 화단 양옆 나뭇잎 조각: 신4 의 큰 화단
                # 나무 두 그루 자리에 구4 화단 둘). 그런 물건은 위 레이어를 통째로 뺀다. 빠진 칸이 적으면(벽 윗단 몇 칸 등) 물건이
                # 거의 온전하므로 둔다. 그림자(위 레이어 깊이 0)는 물건으로 치지 않는다.
                has_top = (a[..., 6] | a[..., 7] << 8) != 0xffff
                cut = np.zeros((H, W), bool)
                for comp_ in blobs(has_top & (a[..., 1] != 0), True):
                    ys, xs = map(np.array, zip(*comp_))
                    if (main[ys, xs] >= 0xfffd).sum() * 2 >= len(ys):
                        cut[ys, xs] = True
                cut &= (top != 0xffff) & (main < 0xfffd) & ((top >> TOP_SHIFT) != 0)
                deco_cuttop[deco] = list(zip(*np.nonzero(cut)))
                top = np.where(cut, 0xffff, top)
                # MOVE: 신4 그림 한 덩어리를 다른 자리에도 그린다(신4 에 없는 구4 막는 물건 자리에, 같은 발자국의 신4 물건).
                # 원본 타일 칸은 구4 칸 높이로 깊이가 정해지므로, 옮긴 자리 칸이 원래 자리보다 낮으면 그 타일을 원래 자리 높이
                # 깊이의 위 레이어로 올리고 밑은 옮긴 자리의 신4 바닥 타일로 깐다(인물 가림이 원래 자리와 같게).
                moved = []
                for (sx, sy), (tx, ty), mw, mh in MOVE.get(mt, ()):
                    for dy in range(mh):
                        for dx in range(mw):
                            s_, t_ = (sy + dy, sx + dx), (ty + dy, tx + dx)
                            base = main[t_]
                            floor[t_], main[t_], top[t_] = floor[s_], main[s_], top[s_]
                            if main[t_] < 0xfffd and not main[t_] & 0x8000 and oh[s_] > oh[t_] and top[t_] == 0xffff:
                                top[t_] = main[t_] | oh[s_] << TOP_SHIFT
                                main[t_] = 0xffff
                                if floor[t_] == 0xffff and base < 0xfffd and not base & 0x8000:
                                    floor[t_] = base
                            moved.append(t_)
                deco_moved[deco] = moved
                cov = d_cov
                blank = np.zeros((H, W), bool)   # 신4 가 거의 아무것도 그리지 않는 칸(맵 바깥)
                for y in range(H):
                    for x in range(W):
                        if main[y, x] != 0xfffe and cov(floor[y, x], main[y, x], top[y, x]) < KEEP_BELOW:
                            blank[y, x] = cov(floor[y, x], main[y, x], top[y, x], True) < 0.05
                            main[y, x] = 0xfffd
                deco_blank[deco] = blank
                # OLD_AREA 구역은 구4 타일로 그린다.
                # 엔진은 장식을 쓰지 않는 칸(fffe)을 같은 구4 칸 값의 첫 장식 칸(행 우선) 그림으로 그린다(Scene::pack_cell).
                # 걷기를 막지 않는 물건·옮긴 물건·위 레이어를 뺀 칸·OLD_AREA 칸이 그 첫 칸이 되면 다른 fffe 칸이 그 그림을 빌려
                # 간다(보른 화단 위 흰 벽에 길바닥 구멍). 그런 값의 fffe 칸에는 그 칸들을 빼고 본 첫 장식 칸 그림(없으면 구4 번호
                # 그대로)을 적는다.
                old_area = np.zeros((H, W), bool)
                for x0, y0, x1, y1 in OLD_AREA.get(mt, ()):
                    old_area[y0:y1, x0:x1] = True
                old_area &= ~oe
                main = np.where(old_area, 0xfffd, main)
                deco_oldarea[deco] = list(zip(*np.nonzero(old_area)))
                newrule = nonblock | cut | old_area | new_water
                for t_ in moved:
                    newrule[t_] = True
                ft_ = floor_table(ts, cp)
                first_any, first_old = {}, {}
                for i in np.nonzero(main.ravel() != 0xfffe)[0].tolist():
                    v = int(o.flat[i])
                    first_any.setdefault(v, i)
                    if not newrule.flat[i]:
                        first_old.setdefault(v, i)
                def shown(yy, xx):
                    """엔진이 (yy, xx) 칸에 그릴 그림(바닥, 칸, 위). fffe 는 같은 값의 첫 장식 칸 그림을 빌린다."""
                    if main[yy, xx] != 0xfffe:
                        return floor[yy, xx], main[yy, xx], top[yy, xx]
                    i_ = first_any.get(int(o[yy, xx]))
                    if i_ is not None and newrule.flat[i_]:
                        i_ = first_old.get(int(o[yy, xx]))
                    if i_ is not None:
                        return floor.flat[i_], main.flat[i_], top.flat[i_]
                    k_ = int(key[yy, xx])
                    return ft_.get(k_, 0xffff), k_, 0xffff

                # 빌려 갈 첫 칸이 걷기를 막지 않아 신4 그림으로 바꾼 같은 물건(보른 길가 자갈)이면, 이 칸도 걷기를 막지 않는 같은
                # 물건이다. 신4 가 그 칸을 다른 짜임(256 번 이상 타일)으로 깔아 신4 그림을 못 쓰므로, 옆(4방향) 땅 칸(구4 마스크
                # 없음, 높이 같음) 중 가장 많은 구4 칸 값의 칸에 그려지는 그림으로 그린다(보른 화단 옆 자갈).
                loose = (om != 0) & ~blocks(o, om) & (nm == 0) & ~oe & (np.abs(nh - oh) <= 1) & ~hold
                side, todo = [], []
                for y, x in zip(*np.nonzero(main == 0xfffe)):
                    i = first_any.get(int(o[y, x]))
                    if i is not None and newrule.flat[i]:
                        todo.append((y, x, nonblock.flat[i] and loose[y, x]))
                pics = {}
                for y, x, lo in todo:
                    if lo:
                        near = [(yy, xx) for yy, xx in ((y, x - 1), (y, x + 1), (y - 1, x), (y + 1, x))
                                if 0 <= yy < H and 0 <= xx < W and om[yy, xx] == 0 and oh[yy, xx] == nh[y, x]]
                        if near:
                            vals = [int(o[c]) for c in near]
                            best = max(near, key=lambda c: vals.count(int(o[c])))
                            f_, m_, _ = shown(*best)
                            if m_ < 0xfffd:
                                pics[y, x] = (f_, m_, 0xffff)
                                side.append((y, x))
                                continue
                    j = first_old.get(int(o[y, x]))
                    if j is not None:
                        pics[y, x] = (floor.flat[j], main.flat[j], top.flat[j])
                    else:
                        k = int(key[y, x])
                        pics[y, x] = (ft_.get(k, 0xffff), k, 0xffff)
                for (y, x), (f_, m_, t_) in pics.items():
                    floor[y, x], main[y, x], top[y, x] = f_, m_, t_
                deco_nonblock[deco] += side
                # OLD_OBJECTS·NEW_AREA 구역은 신4 배치 그림 그대로, OLD_OBJECTS 는 그 위에 구4 물건 레이어를 얹는다(keep 파일의 sign 줄).
                objs = {}
                lay_top = a[..., 6] | a[..., 7] << 8
                lay_top = np.where(lay_top == 0xffff, 0xffff, lay_top | a[..., 1] << TOP_SHIFT)
                lay_floor = a[..., 8] | a[..., 9] << 8
                lay_floor = np.where(lay_floor == 0, 0xffff, lay_floor)
                old_alpha = (old_t[..., 3] > 128).mean((1, 2))
                areas = [r[:4] + (r[4],) for r in OLD_OBJECTS.get(mt, ())] + [r + (None,) for r in NEW_AREA.get(mt, ())]
                for x0, y0, x1, y1, how in areas:
                    for y in range(y0, y1):
                        for x in range(x0, x1):
                            if oe[y, x]:
                                continue
                            floor[y, x], main[y, x], top[y, x] = lay_floor[y, x], new_main[y, x], lay_top[y, x]
                            v = int(o[y, x])
                            if how is None:
                                continue
                            if v >= 0x8000:
                                tl = [(int(t_), l) for l, t_ in enumerate(ocomp[(v >> 6) & 0x1ff]) if t_ and l >= 1
                                      and (how == 'all' or old_alpha[t_] < OBJECT_OPAQUE)]
                            elif how == 'all' and oh[y, x] != nh[y, x]:
                                tl = [((v >> 6) & 0xff, 0)]
                            else:
                                tl = []
                            if tl:
                                objs[x, y] = tl
                # WATER_OBJECTS: 신4 가 맨물로 그린 칸에 구4 물 위 물건(수초·말뚝 등)을 얹는다(keep 파일의 sign 줄).
                for x0, y0, x1, y1 in WATER_OBJECTS.get(mt, ()):
                    for y in range(y0, y1):
                        for x in range(x0, x1):
                            v = int(o[y, x])
                            if oe[y, x] or v < 0x8000 or om[y, x] == 0 or main[y, x] >= 0xfffd:
                                continue
                            wm = engine_water(ts, cp).mask(int(main[y, x]), d_slots) if d_slots else None
                            if wm is None or float(np.mean(wm)) < WATER_BARE:
                                continue
                            tl = [(int(t_), l) for l, t_ in enumerate(ocomp[(v >> 6) & 0x1ff])
                                  if t_ and l >= 1 and water_object(old_t[t_])]
                            if tl:
                                objs[x, y] = tl
                deco_objects[deco] = objs
                # NEW_SPOT·COPY_PICTURE: 엔진이 fffe 칸에 빌려 주는 그림(같은 구4 칸 값의 첫 장식 칸, 행 우선)을 먼저 적어 두고,
                # 바꾼 뒤 빌려 주는 칸이 달라진 fffe 칸에는 전에 빌려 오던 그림을 직접 적는다.
                def lenders():
                    d_ = {}
                    for j in np.nonzero(main.ravel() != 0xfffe)[0]:
                        d_.setdefault(int(o.flat[j]), int(j))
                    return d_
                def drawn(y, x, d_):
                    j = y * W + x if main[y, x] != 0xfffe else d_.get(int(o[y, x]))
                    if j is None:
                        k = int(key[y, x])
                        return floor_table(ts, cp).get(k, 0xffff), k, 0xffff
                    return floor.flat[j], main.flat[j], top.flat[j]
                spot_new, spot_copy = NEW_SPOT.get(mt, ()), COPY_PICTURE.get(mt, ())
                custom = load_custom(mt)
                # 구4 물건에 딸린 그림자·물건 조각이 신4 빈 바닥이 된 칸(LostShade)
                before = lenders()
                ls_ = LostShade(N.tiles(ts), comps[cp], shade_of(ts))
                lost = {}

                def kept(yy, xx):
                    """신4 배치에 없는 구4 칸 번호의 물건이 그려지는 칸."""
                    k_ = int(key[yy, xx])
                    return (not oe[yy, xx] and int(new_main[yy, xx]) != k_ and not ls_.clear(k_) and not ls_.shadow(k_)
                            and k_ not in shade_of(ts) and int(drawn(yy, xx, before)[1]) == k_)
                skip_ = LOST_SKIP.get(mt, ())
                for y, x in zip(*np.nonzero((main < 0xfffd) & ~oe)) if skip_ is not None else ():
                    k_, m_ = int(key[y, x]), int(main[y, x])
                    if k_ == m_ or k_ in skip_ or (x, y) in skip_:
                        continue
                    if x + 1 < W and ls_.lost(k_, m_, top[y, x]) and kept(y, x + 1):
                        lost[y, x] = 'shade'
                    elif (y + 1 < H and k_ & 0x8000 and top[y, x] == 0xffff and not ls_.clear(k_) and not ls_.shadow(k_)
                          and (ls_.clear(m_) or ls_.shadow(m_)) and kept(y + 1, x)
                          and (k_, int(key[y + 1, x])) in stacked(cp)):
                        lost[y, x] = 'part'
                # 장식을 안 쓰는 칸이 바닥 없는 그림을 빌려 와 합성 번호와 같은 원본 타일이 비치는 칸: 신4 배치의 바닥을 깐다
                for y, x in zip(*np.nonzero((main == 0xfffe) & ~oe & (oh == nh) & (lay_floor != 0xffff))):
                    f_, m_, t_ = drawn(y, x, before)
                    if f_ == 0xffff and m_ & 0x8000 and m_ < 0x8100 and int(m_) == int(key[y, x]) and ls_.object(m_):
                        lost[y, x] = 'floor'
                deco_lost[deco] = lost
                if lost or spot_new or spot_copy or OLD_NUMBER.get(mt) or OLD_PICTURE.get(mt) or PUT_TILE.get(mt) or WATER_UNDER.get(mt) or custom:
                    pics = {}
                    for (y, x), why in lost.items():
                        f_, m_, t_ = drawn(y, x, before)
                        if why == 'floor':
                            pics[y, x] = (lay_floor[y, x], m_, t_)
                        else:
                            k_ = int(key[y, x])
                            pics[y, x] = (f_, k_, t_)
                    for (sx, sy), (dx, dy), cw, ch in spot_copy:
                        for j_ in range(ch):
                            for i_ in range(cw):
                                pics[dy + j_, dx + i_] = drawn(sy + j_, sx + i_, before)
                    for x, y in spot_new:
                        pics[y, x] = (lay_floor[y, x], new_main[y, x], lay_top[y, x])
                    for x, y in OLD_NUMBER.get(mt, ()):
                        f_, _, t_ = drawn(y, x, before)
                        pics[y, x] = (lay_floor[y, x] if f_ == 0xffff else f_, int(key[y, x]), t_)
                    for y, x0, x1 in OLD_PICTURE.get(mt, ()):
                        for x in range(x0, x1):
                            pics[y, x] = (0xffff, int(key[y, x]), 0xffff)
                    for (x, y), f_, m_ in TWO_TILES.get(mt, ()):
                        pics[y, x] = (f_, m_, 0xffff)
                    for (x, y), (sx, sy), l_ in PUT_TILE.get(mt, ()):
                        f_, m_, t_ = pics.get((y, x)) or drawn(y, x, before)
                        sf, sm, st = drawn(sy, sx, before)
                        tiles_ = N.tiles(ts)
                        assert m_ < 0x8000 and tiles_[m_][..., 3].max() == 0 and sm & 0x8000 and sm < 0xfffd
                        pics[y, x] = (f_, int(comps[cp][sm & 0x7fff][l_]), t_)
                    if WATER_UNDER.get(mt):
                        tiles_ = N.tiles(ts)
                        ocomp_ = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16)
                        first_extra = (len(tiles_) + 15) // 16 * 16
                        for x, y in WATER_UNDER[mt]:
                            v = int(o[y, x])
                            assert v >= 0x8000 and ocomp_[(v >> 6) & 0x1ff][0], (mt, x, y)
                            chip = old_t[int(ocomp_[(v >> 6) & 0x1ff][0])].astype(np.float32)
                            f_, m_, t_ = pics.get((y, x)) or drawn(y, x, before)
                            assert m_ < 0xfffd, (mt, x, y)
                            ups = [int(t) for t in comps[cp][m_ & 0x7fff][:14] if t] if m_ & 0x8000 else [m_]
                            for t in ups + ([t_ & 0xffff] if t_ != 0xffff else []):
                                a_ = tiles_[t][..., 3:4].astype(np.float32) / 255
                                chip[..., :3] = chip[..., :3] * (1 - a_) + tiles_[t][..., :3] * a_
                            chip[..., 3] = 255
                            extra_tiles[ts].append(chip.astype(np.uint8))
                            pics[y, x] = (0xffff, first_extra + len(extra_tiles[ts]) - 1, 0xffff)
                    if custom:
                        first_extra = (len(N.tiles(ts)) + 15) // 16 * 16
                        for (x, y), chip in custom.items():
                            extra_tiles[ts].append(chip)
                            pics[y, x] = (0xffff, first_extra + len(extra_tiles[ts]) - 1, 0xffff)
                    for (y, x), (f_, m_, t_) in pics.items():
                        floor[y, x], main[y, x], top[y, x] = f_, m_, t_
                    after = lenders()
                    for y, x in zip(*np.nonzero(main == 0xfffe)):
                        v = int(o[y, x])
                        if before.get(v) != after.get(v) and before.get(v) is not None:
                            j = before[v]
                            floor[y, x], main[y, x], top[y, x] = floor.flat[j], main.flat[j], top.flat[j]
                    deco_newspot[deco] = [(y, x) for y, x in pics]
                depth = np.where(top == 0xffff, 0xffff, top >> TOP_SHIFT)
                rec = np.stack([o, floor, main, top & 0xffff, depth], -1).astype('<u2')
                rec.tofile(os.path.join(out, 'deco', deco + '.bin'))
                deco_recs[deco] = rec
                deco_done[deco] = int(ok.sum())
        if deco == '-' and mt in LAYOUT_FLOOR:
            deco = '%s_%d' % (mt.replace('#', '_'), bl[1])
            if deco not in deco_done:
                o, oh, _, _, oe = old_cells(O.rec(w[0]))
                lay_ = layouts[bl[1]]
                lf = lay_[..., 8] | lay_[..., 9] << 8
                key = np.where(o >= 0x8000, 0x8000 | ((o >> 6) & 0x1ff), (o >> 6) & 0xff)
                ft = floor_table(ts, cp)
                base = np.vectorize(lambda k: ft.get(int(k), 0xffff))(key)
                use = (oh == lay_[..., 0]) & ~oe & (lf != 0) & (lf != 0xffff) & (lf != base) & (base != 0xfffd)
                # 엔진은 장식 없는 칸에 같은 구4 값의 첫 장식 칸 그림을 빌려 주므로, 그런 값의 나머지 칸은 기본 바닥을 직접 적는다
                same = ~use & ~oe & np.isin(o, np.unique(o[use]))
                none = np.full_like(o, 0xffff)
                rec = np.stack([o, np.where(use, lf, base), np.where(use | same, key, 0xfffe), none, none], -1).astype('<u2')
                rec.tofile(os.path.join(out, 'deco', deco + '.bin'))
                deco_done[deco] = int(use.sum())
        o = old_cells(O.rec(w[0]))[0]
        cp_arr = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16).astype(np.int32)
        so, names = sign_overlays(o, cp_arr, ts_old, old_t[..., 3] > 128)
        for c, tl in deco_objects.get(deco, {}).items():
            so[c] = so.get(c, []) + tl
        if deco == '-' and mt in WATER_OLD:
            _, oh_, ov_, oc_, oe_ = old_cells(O.rec(w[0]))
            wet = (oh_ <= 1) & np.isin(np.where(oc_, 0x8000 | ov_, ov_), list(WATER_OLD[mt])) & ~oe_
            for y, x in zip(*np.nonzero(wet)):
                so[int(x), int(y)] = []
        keep = tag(rid).replace('#', '_')
        with open(os.path.join(out, 'keep', keep + '.txt'), 'w', encoding='ascii') as f:
            for (x, y), tl in sorted(so.items(), key=lambda e: (e[0][1], e[0][0])):
                f.write(('%d %d sign %s' % (x, y, ' '.join('%d:%d' % e for e in tl))).rstrip() + '\n')
        # 구4 타일로 그리는 칸(신4 자리표시: 덮는 비율이 낮은 칸) 수
        rec = deco_recs.get(deco)
        ft = floor_table(ts, cp)
        key = np.where(o >= 0x8000, 0x8000 | ((o >> 6) & 0x1ff), (o >> 6) & 0xff)
        empty = (o >= 0x4000) & (o < 0x8000)
        held = np.vectorize(lambda k: ft.get(int(k), 0xffff) == 0xfffd)(key)
        # 구4 칸 값과 같은 번호의 신4 합성으로 그리는 칸 중 높이 마스크가 다른 칸(신4 합성표가 다른 짝)
        om = old_mask(o, cp_old)
        k9 = (o >> 6) & 0x1ff
        nmk = comps[cp][:, 14].astype(np.int32)
        vm = np.where(o >= 0x8000, np.where(k9 < len(nmk), nmk[np.minimum(k9, len(nmk) - 1)], 0), 0)
        vclash = (om != vm) & ~empty
        blank = np.zeros_like(held)
        if rec is not None:
            at = (rec[..., 0] == o) & (rec[..., 2] != 0xfffe)
            held = np.where(at, rec[..., 2] == 0xfffd, held)
            blank = at & deco_blank[deco]
            vclash &= ~at
            fixed = [int((c & (rec[..., 0] == o)).sum()) for c in deco_clash[deco]]
        else:
            fixed = [0, 0]
        if deco == '-' or rec is not None:
            fl_ = np.vectorize(lambda k: ft.get(int(k), 0xffff))(key)
            num_ = ~empty
            for x, y in so:
                num_[y, x] &= bool(so[x, y])
            if rec is not None:
                src_ = {}
                for j in np.nonzero(rec[..., 2].ravel() != 0xfffe)[0].tolist():
                    src_.setdefault(int(rec[..., 0].flat[j]), j)
                at_ = np.vectorize(lambda v: src_.get(int(v), -1))(o)
                at_ = np.where(at, np.arange(W * H).reshape(H, W), at_)
                fl_ = np.where(at_ >= 0, rec[..., 1].ravel()[at_], fl_)
                num_ &= at_ < 0
            by_number[ts, cp].setdefault((mt, deco), (tag(rid), key, np.where(empty, 0xffff, fl_), num_))
        clash_report.append((tag(rid), fixed[0], fixed[1], int((vclash & (vm & ~om != 0)).sum()),
                             int((vclash & (om & ~vm != 0)).sum())))
        keep_report.append((tag(rid), mt, tt, ts, ' '.join('%s %d' % e for e in sorted(names.items())),
                            int((held & ~empty).sum()), int((held & ~empty & blank).sum()),
                            len(deco_emblem.get(deco, ())), deco_removed.get(deco, 0),
                            len(deco_floor.get(deco, ()))))
        for kind, cells in (('문장 덮음', deco_emblem.get(deco, ())), ('바닥 무늬 맞춤', deco_floor.get(deco, ())),
                            ('신4 가 안 쓰는 번호라 구4 로', deco_stale.get(deco, ())),
                            ('자리표시 칸을 옆 장식으로', deco_fill.get(deco, ())),
                            ('바닥 없는 칸에 옆 바닥', deco_nofloor.get(deco, ())),
                            ('신4 가 높이 다시 지은 구4 물건 칸을 신4 그림으로', deco_raised.get(deco, ())),
                            ('구4 번호 물건에 붙은 칸도 구4 번호로', deco_attached.get(deco, ())),
                            ('땅 높이만 옮긴 평지는 신4 그림으로', deco_level.get(deco, ())),
                            ('신4 물 판 칸은 구4 타일로', deco_water.get(deco, ())),
                            ('구4 가 막은 물 칸의 남은 옛 조각 대신 신4 물', deco_newwater.get(deco, ())),
                            ('걷기를 막지 않는 구4 물건 칸은 신4 그림으로', deco_nonblock.get(deco, ())),
                            ('잘린 신4 위 레이어 물건을 뺌', deco_cuttop.get(deco, ())),
                            ('구4 막는 물건 자리에 신4 물건을 옮겨 그림', deco_moved.get(deco, ())),
                            ('부서진 구4 구역은 구4 타일로', deco_oldarea.get(deco, ())),
                            ('신4 가 뺀 구4 물건을 얹음', [(y, x) for x, y in deco_objects.get(deco, {})]),
                            ('홀로 튀는 칸·옮겨 그린 칸',
                             [c for c in deco_newspot.get(deco, ()) if c not in deco_lost.get(deco, {})]),
                            ('구4 물건에 딸린 그림자', [c for c, w_ in deco_lost.get(deco, {}).items() if w_ == 'shade']),
                            ('구4 물건의 잘린 조각', [c for c, w_ in deco_lost.get(deco, {}).items() if w_ == 'part']),
                            ('바닥 없는 빌린 칸에 바닥', [c for c, w_ in deco_lost.get(deco, {}).items() if w_ == 'floor'])):
            for x, y, n in spots(cells):
                change_report.append((tag(rid), kind, x, y, n))
        lines.append('scene\t%s\t%d\t%d\t%s\t%s' % (tag(rid), ts, cp, deco, keep))
        # 장식 없는 장면도 칸 번호의 신4 합성으로 그리므로, 신4 가 그 합성을 돌리면(457290 은 그 합성인 칸을 모두 돌림)
        # 같은 애니메이션을 넣는다(바로아 성 앞 D#14 배수구 물줄기 1ce·1de·1ee: 시나리오 TN34000 의 op 0c).
        # 장식 없는 장면의 짝(ts, cp)을 그 배치가 쓰지 않으면(세타 D#2: 배치 388 은 이벤트 TS00005 만 쓰고, 짝 466·93 은
        # 본 맵 TN37000 의 배치 196), 같은 짝을 쓰는 신4 배치들의 애니메이션을 쓴다. 칸 번호를 그 짝의 합성으로 그리므로
        # 그 짝을 쓰는 신4 장면이 돌리는 합성이 같은 그림이다. 배치마다 다르면 많은 쪽.
        anims_ = scene_anims(ts, cp, bl[1]) if bl else {}
        if bl and deco == '-' and not anims_:
            votes = defaultdict(Counter)
            for l2 in sorted(layouts):
                for c, a_ in scene_anims(ts, cp, l2).items():
                    votes[c][a_] += 1
            anims_ = {c: n.most_common(1)[0][0] for c, n in votes.items()}
        if bl:
            for c, (f, st, per, pa) in sorted(anims_.items()):
                lines.append('anim\t%s\t%d\t%d\t%d\t%d\t%d' % (tag(rid), c, f, st, per, pa))
        if OLD_ANIM_OVER.get(mt):
            oi_ = old_tile_index(ts_old)
            for x, y in OLD_ANIM_OVER[mt]:
                v = int(o[y, x])
                if v < 0x8000:
                    continue
                for l, t_ in enumerate(cp_arr[(v >> 6) & 0x1ff][:14].tolist()):
                    if t_:
                        bg = int(np.bincount(oi_[t_].ravel(), minlength=16).argmax())
                        lines.append('oldanim\t%s\t%d\t%d\t%d\t%x' % (tag(rid), x, y, l, 1 << bg))
        for l2, k, e in scene_water(ts, cp, bl[1] if bl else None):
            name = '%d_%d' % (l2, k)
            if name not in water_done:
                os.makedirs(os.path.join(out, 'water'), exist_ok=True)
                # 원본 칸은 그 배치의 타일셋·합성표로 그린다(WATER_LAYOUT 은 장면과 다른 짝)
                sts, scp = (ts, cp) if (ts, cp) in by_layout[l2] else sorted(by_layout[l2])[0]
                Image.fromarray(water_source(N, l2, N.tiles(sts), comps[scp] if scp in comps else N.comp(scp), e[9]), 'RGB').save(
                    os.path.join(out, 'water', name + '.png'))
                water_done.add(name)
            lines.append('water\t%s\t%s\t%s%s' % (tag(rid), '\t'.join(str(v) for v in e[:9]), name,
                                                  '\t%d' % e[10] if e[10] else ''))
        if scene_sea(ts, cp, bl[1] if bl else None) is not None:
            if 'sea' not in water_done:
                sp = sea_pictures(N)
                if sp is not None:
                    img, col, alpha = sp
                    os.makedirs(os.path.join(out, 'water'), exist_ok=True)
                    Image.fromarray(np.stack([img, img, img], -1), 'RGB').save(os.path.join(out, 'water', 'sea.png'))
                    c = col.astype(np.int32)
                    rgba = np.zeros((64, 512, 4), np.uint8)
                    for i, sh in enumerate((10, 5, 0)):
                        rgba[..., i] = (((c >> sh) & 31) * 255 + 15) // 31
                    rgba[..., 3] = (alpha.astype(np.int32) * 255 >> 5)[None, :]
                    Image.fromarray(rgba, 'RGBA').save(os.path.join(out, 'water', 'sea_pal.png'))
                    water_done.add('sea')
            if 'sea' in water_done:
                lines.append('sea\t%s\tsea' % tag(rid))
        if ts not in flags_done:
            fl_ = tile_flags(N, ts)
            with open(os.path.join(out, 'tiles', 't%03d.flags' % ts), 'w', encoding='ascii') as f:
                for k in np.nonzero(fl_)[0].tolist():
                    f.write('%x %x\n' % (k, int(fl_[k])))
            cl_ = tile_clear(N, ts)
            with open(os.path.join(out, 'tiles', 't%03d.mask' % ts), 'w', encoding='ascii') as f:
                for k in np.nonzero(cl_.any((1, 2)))[0].tolist():
                    f.write('%x %s\n' % (k, np.packbits(cl_[k].ravel()).tobytes().hex()))
            flags_done.add(ts)
        report.append((tag(rid), mt, bl[1] if bl else '-', '%.4f' % bl[0] if bl else '-',
                       '%.4f' % bl[2] if bl else '-', '%.4f' % bl[3] if bl else '-',
                       't%d c%d %s 합성표 일치 %.3f' % (ts, cp, deco, agree[cp])))

    ship_lines, ship_report = ship_scenes.build(sys.modules[__name__], O, N, out, ships)
    lines += ship_lines
    report += ship_report

    # 신4 가 다시 만든 맵: 구4 타일셋마다 색 파일 하나(palette_swap.choose), 장면마다 palette 줄
    palette_report = []
    for tsr, sc in swaps.items():
        name = tag(tsr).replace('#', '_')
        old_t = old_tiles_rgba(O.rec(tsr))
        why = {t: '신4 에 같은 판이 없음(NO_NEW4_LOOK)' for t, _, _ in sc if t in NO_NEW4_LOOK}
        why.update({t: PALETTE_SKIP[t] for t, _, _ in sc if t in PALETTE_SKIP})
        use = [e for e in sc if e[0] not in why]
        base, note = None, ''
        if use:
            numbered = {}
            for _, w, _ in use:
                for cp, tab in comps.items():
                    if comp_agree(O.rec(w[3]), tab) >= 0.9:
                        numbered.update({ts: N.tiles(ts) for ts in by_comp[cp]})
            base, per, note = palette_swap.choose(
                [(O.rec(w[0]), O.rec(w[3]), lay) for _, w, lay in use], O.rec(tsr), N, by_layout,
                lambda c: min(c, key=lambda e: (colour_dist(old_t, N.tiles(e[0])), e)), numbered)
        if base is not None:
            os.makedirs(os.path.join(out, 'palette'), exist_ok=True)
            palette_swap.write(os.path.join(out, 'palette', name + '.txt'), base, per)
            lines += ['palette\t%s\t%s' % (t, name) for t, _, _ in use]
        for t, w, _ in sc:
            palette_report.append((t, tag(w[0]), tag(tsr), name if base is not None and t not in why else '-',
                                   why.get(t, note)))

    for ts, cp in sorted(floor_need):
        ft = dict(floor_table(ts, cp))
        near = number_floors([g[1:] for g in by_number[ts, cp].values()], ft, comps[cp], N.tiles(ts),
                             lambda k: engine_water(ts, cp).mask(k, pair_slots(ts, cp)) is not None)
        near = {k: f_ for k, f_ in near.items() if k not in FLOOR_NONE.get(cp, ())}
        for tag_, key, _, num in by_number[ts, cp].values():
            for x, y, n in spots(list(zip(*np.nonzero(num & np.isin(key, list(near)))))):
                change_report.append((tag_, '번호로 그리는 칸의 바닥을 이웃 바닥으로', x, y, n))
        ft.update(near)
        with open(os.path.join(out, 'floor', 't%03d_c%03d.txt' % (ts, cp)), 'w', encoding='ascii') as f:
            for k, fl in sorted(ft.items()):
                if fl != 0xffff:
                    f.write('%x %x\n' % (k, fl))

    with open(os.path.join(out, 'maps.tsv'), 'w', encoding='utf-8') as f:
        f.write('# Lantern 신4 맵 팩 (make_map_pack.py): scene <구4 장면> <신4 타일셋> <신4 합성표> <장식> <남김>\n')
        f.write('#   palette <구4 장면> <palette/ 의 색 파일>  (구4 타일 그대로, 색만 신4 쪽으로)\n')
        f.write('#   anim <구4 장면> <합성> <프레임 수> <걸음> <주기> <멈춤>  (신4 타일 애니메이션)\n')
        f.write('#   oldanim <구4 장면> <x> <y> <레이어> <빼는 색 비트>  (신4 그림 위 구4 op 24 레이어)\n')
        f.write('#   water <구4 장면> <슬롯> <xs> <ys> <xa> <ya> <xf> <yf> <xp> <yp> <water/ 의 원본>  (엔진이 그리는 신4 물)\n')
        f.write('#   sea <구4 장면> <water/ 의 그림>  (엔진이 그리는 효과 종류 24)\n')
        f.write('\n'.join(lines) + '\n')
    with open(os.path.join(out, 'report.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t맵\t신4 배치\t높이+칸 일치\t높이 일치\t칸 일치\t짝\n')
        for r in report:
            f.write('\t'.join(map(str, r)) + '\n')
    with open(os.path.join(out, 'palette.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t맵\t구4 타일셋\t색 파일(- = 구4 색 그대로)\t방법 또는 뺀 까닭\n')
        for r in palette_report:
            f.write('\t'.join(map(str, r)) + '\n')
    for cp, tss in sorted(comp_done.items()):
        rows_ = comps[cp]
        if len(tss) == 1:    # 타일셋 여럿이 같이 쓰는 합성표는 새 타일 번호를 맞출 수 없어 그대로
            ts = min(tss)

            def new_tile(c):
                extra_tiles[ts].append(c)
                return (len(N.tiles(ts)) + 15) // 16 * 16 + len(extra_tiles[ts]) - 1
            rows_ = shadow_once(rows_, N.tiles(ts), tile_flags(N, ts), shade_of(ts), new_tile)
        with open(os.path.join(out, 'comp', 'c%03d.txt' % cp), 'w', encoding='ascii') as f:
            for row in rows_:
                f.write(' '.join('%x' % v for v in row[:14]) + '\n')
    # 손으로 그린 칸 그림(CUSTOM_DIR)은 타일셋 PNG 끝에 붙인다
    for ts, chips in extra_tiles.items():
        pth = os.path.join(out, 'tiles', 't%03d.png' % ts)
        img = np.array(Image.open(pth).convert('RGBA'))
        rows = (len(chips) + 15) // 16
        add = np.zeros((rows * 16, 256, 4), np.uint8)
        for k, c in enumerate(chips):
            add[(k // 16) * 16:(k // 16) * 16 + 16, (k % 16) * 16:(k % 16) * 16 + 16] = c
        Image.fromarray(np.concatenate([img, add]), 'RGBA').save(pth)
    with open(os.path.join(out, 'keep.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t맵\t구4 타일셋\t신4 타일셋\t구4 간판 칸\t자리표시라 구4 로 그리는 칸\t그중 신4 가 아무것도 그리지 않는 칸(맵 바깥)'
                '\t신4 문장을 옆 벽으로 덮은 칸\t신4 가 비운 구4 물건 칸(구4 번호로 그림)\t구4 배치에 맞춘 신4 바닥 무늬 칸\n')
        for r in keep_report:
            f.write('\t'.join(map(str, r)) + '\n')
    with open(os.path.join(out, 'changes.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t바꾼 것\t가운데 x\t가운데 y\t칸 수\n')
        for r in change_report:
            f.write('\t'.join(map(str, r)) + '\n')
    with open(os.path.join(out, 'collision.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t신4 물건이 구4 빈 자리(장식 대신 같은 번호 합성)\t신4 빈 자리가 구4 물건(장식 대신 같은 번호 합성)'
                '\t남은 것: 신4 물건이 구4 빈 자리\t남은 것: 신4 빈 자리가 구4 물건\n')
        for r in clash_report:
            f.write('\t'.join(map(str, r)) + '\n')
    print('장면 %d 짝, 타일셋 %d, 장식 맵 %d' % (sum(l.startswith('scene\t') for l in lines), len(tiles_done), len(deco_done)))


if __name__ == '__main__':
    main(sys.argv[1:])
