"""사용자 결정 반영: 구4 그림 유지 시트, 오브젝트별 신4 조형 지정. 결과 = 사용자_결정.tsv, mapping.tsv '사용' 열, contact/decisions.png.
사용: python decisions.py <결과 폴더>"""
import sys, csv, pickle, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from PIL import ImageDraw, ImageFont
OUT = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, '작업자료')                 # old_sheets.pkl·sheets4.pkl·recolor_maps.json
OLD = pickle.load(open(os.path.join(WORK, 'old_sheets.pkl'), 'rb'))
S4 = pickle.load(open(os.path.join(WORK, 'sheets4.pkl'), 'rb'))

# 시트 단위: 구4 그림을 그대로 씀
KEEP_OLD = [
    ('A#89', '봉인 문 (네프티스)', '신4는 잘 문(CHR#168) 모양만 엘류시온에 씀 → 4종 모두 구4'),
    ('B#76', '봉인 문 (이둔)', '봉인 문 4종 모두 구4'),
    ('E#89', '봉인 문 (스코티아)', '봉인 문 4종 모두 구4'),
    ('F#64', '봉인 문 (잘)', '봉인 문 4종 모두 구4'),
    ('A#100', '승병 (세피아 회상판)', '신4에서 디자인이 너무 많이 바뀜'),
    ('A#93', '시녀', '구4 그림 유지'),
    ('C#101', '리오·몬타·랜드·페로', '지미 조형(CHR#15)이 매칭됨 → 구4 그림'),
    ('J#281', '와크라', 'DATA12#265 계열과 따로: make_pack.py 가 wakura_model 로 바꿈'),
    ('DATA12#317', '(소품)', '구4 그림'),
    ('G#161', '(소품·고리)', '구4 그림'),
    ('DATA12#30', '물 정령 (윈디네~우로보로스)', '원본과 달라서: 신4는 물의 여인을 푸른 용(뱀)으로 다시 그림'),
    ('DATA12#32', '바람 정령 (진~메비우스)', '원본과 달라서: 신4는 초록 머리 여인을 날개 달린 황록 용으로 다시 그림'),
    ('G#162', '(소품)', '구4 그림'),
    ('D#114', '졸 아이멜', '신4 CHR#147 은 눈 뜬 프레임이 구4 그림이라 섞여 보임 → 구4 그림'),
    ('G#139', '졸 아이멜 (엔딩)', 'D#114와 같은 그림 → 구4 그림'),
    ('D#116', '졸 마일', '신4 CHR#149 는 돌아보는 프레임이 구4 그림이라 섞여 보임 → 구4 그림'),
    ('G#140', '졸 마일 (엔딩)', 'D#116과 같은 그림 → 구4 그림'),
]
# 시트 단위: 쓸 신4 모델 (색 대응표를 입히면 + 세피아/파랑)
SHEET = [
    ('DATA12#265', '나무꾼·블코·스노우 등 (도구점 주인·섀넌 아버지 제외)', 'CHR#20', '시트 짝'),
    ('DATA12#275', '도구점 안주인·리라 등 (여관 주인 제외)', 'CHR#30', '시트 짝'),
    ('DATA12#292', '승려·파브로·타오제 등', 'CHR#49', '신4 신관 조형(신관 카리온 등)'),
    ('DATA12#274', '도구점·무기점 주인·마일 아버지·필딘과 브리작 술집 주인·파로스 제외 전부', 'CHR#29', '시트 짝'),
    ('B#82', '레이톨', 'CHR#87', '신4 레이톨 조형'),
    ('D#151', '레이톨 회상판 (파랑)', 'CHR#3', '신4 전용 회상판'),
    ('DATA12#272', '로벨·루네·제랄 등', 'CHR#27', '시트 짝'),
    ('B#81', '매드람 (칼 든)', 'COMMON#37', '신4 칼 든 매드람 (칩 64개 중 앞 48개가 같은 배치)'),
    ('D#162', '매드람 (칼 든)', 'COMMON#37', '신4 칼 든 매드람'),
    ('E#106', '매드람 (칼 든)', 'COMMON#37', '신4 칼 든 매드람'),
    ('F#87', '매드람 (세피아)', 'CHR#92', '신4 매드람 세피아판'),
    ('A#95', '어린 아이멜 (세피아)', 'CHR#65 + 세피아 색 대응표', '신4 어린 아이멜에 세피아'),
    ('C#96', '아이멜 (파랑)', 'CHR#12', '신4 아이멜 파랑판'),
    ('A#97', '오레시아 (세피아)', 'CHR#66 + 세피아 색 대응표', '신4 CHR#66에 세피아'),
    ('DATA12#284', '체리 등 (맥스 제외)', 'CHR#39', '시트 짝'),
    ('E#102', '크로월', 'CHR#96', '신4 크로월 조형'),
    ('DATA12#279', '페이 등 (알선소 직원 제외)', 'CHR#34', '시트 짝'),
    ('A#109', '소녀', 'CHR#126', ''),
    ('C#84', '(장면 전용)', 'CHR#121', ''),
    ('C#99', '루카', 'CHR#19', ''),
    ('G#169', '루카', 'CHR#19', 'C#99와 같은 그림'),
    ('C#100', '볼게이드', 'COMMON#44', ''),
    ('D#161', '볼게이드', 'COMMON#44', ''),
    ('E#105', '볼게이드', 'COMMON#44', 'C#100·D#161과 같은 그림'),
    ('B#78', '베네키아 수도원 수녀 (미스런·에레타·프랑·누브)', 'CHR#51', '신4 수녀 조형, 타일 배치 같음'),
    ('G#170', '베네키아 수도원 수녀 (엔딩)', 'CHR#51', 'B#78과 같은 그림'),
    ('D#142', '(장면 전용)', 'CHR#222', ''),
    ('DATA12#277', '안젤라·스완 할머니 등', 'CHR#32', ''),
    ('DATA12#280', '네페레·치르르 등', 'CHR#35', ''),
    ('DATA12#286', '관리·병사·문지기 등', 'CHR#41', ''),
    ('DATA12#288', '스틸·듀카 공작', 'CHR#43', ''),
    ('DATA12#290', '뮤레트', 'CHR#45', ''),
    ('DATA12#295', '광부·페르나 등', 'CHR#62', ''),
    ('DATA12#313', '섀넌 (장면 전용)', 'CHR#99', ''),
    ('D#157', '칼 든 어빈', 'CHR#18', ''),
    ('D#139', '상자 (파랑)', 'CHR#124 + 푸른 오두막 색', '오두막 영상(D#59) 상자: A#4 상자(CHR#124)를 푸른 오두막 색으로'),
    # 소환 정령 필드 시트: 파티원 정령 계열 → ds:0x2523 표(cs:14a4), 정령 기록 +0x26 도 같은 시트. 신4 COMMON#65~69 가 같은 순서
    ('DATA12#29', '땅 정령 (아라크네~오베론)', 'COMMON#65', '같은 그림, 색만 조금 다름'),
    ('DATA12#31', '불 정령 (사라만다~우라에우스)', 'COMMON#67', '같은 구도, 신4가 더 붉고 어두움'),
    ('DATA12#33', '프리티다미 알파', 'COMMON#69', '같은 그림'),
]
# 시트 일부만 신4: (구4 시트, 칩 범위, 신4, 설명)
PARTIAL = [('DATA12#320', '칩 0~2 (표지판)', 'CHR#127 첫 그림(표지판)', '나머지 칩은 구4 그림')]
SPARE = [('CHR#21', '섀넌 어머니·식당 안주인 등 신4 공용 여성 조형', 'NPC에 줄 수 있는 예비 조형')]
# 오브젝트 단위: 공용 시트를 쓰는 인물에게 신4 전용 조형
SAILOR_SCENES = {}
OBJ = [
    ('선원 토마스', 'D#75 obj3, F#14 obj4, F#34 obj9, F#38 obj1, F#50 obj1, F#51 obj1, F#55 obj1', 'D#158 / F#80', 'CHR#586', '신4 토마스 전용 조형'),
    ('토마스·캡틴 토마스', 'G#83 obj3, G#87 obj1', 'G#171', 'CHR#586', '신4 토마스 전용 조형'),
    ('도구점 주인', 'A#30 obj7, C#1 obj7, C#2 obj8, D#34 obj1', 'DATA12#265', 'CHR#855', '신4 도구점 주인 조형'),
    ('도구점 주인', 'A#10 obj11, B#0 obj13, B#2 obj33, B#18 obj2, C#21 obj13, D#0 obj19, D#2 obj11, F#5 obj8, G#120 obj4, E#0 obj3, E#12 obj13, F#34 obj3·10', 'DATA12#274', 'CHR#855', '신4 도구점 주인 조형'),
    ('무기점 주인', 'A#10 obj10, B#0 obj15, B#2 obj37, B#18 obj1, C#21 obj11, D#0 obj18, D#2 obj13, F#5 obj7, E#0 obj2, E#12 obj12, F#34 obj2', 'DATA12#274', 'CHR#858', '신4 무기점 주인 조형'),
    ('알선소 직원 (알선계원·알선계·알선원)', 'B#2 obj35, D#0 obj20, E#12 obj10, C#21 obj7, D#2 obj14', 'DATA12#279', 'CHR#850', '신4 여관 주인(宿屋のおかみ) 조형: 접수 창구 직원으로. 신4 알선소 직원 엘시는 CHR#47 시녀(메이드)'),
    ('알선소 직원 (필딘, 이름 없음)', 'A#10 obj8', 'DATA12#279', 'CHR#850',
     '신4 여관 주인 조형(다른 알선소 직원과 같음). 그 앞 카운터 조사(13,42 너비 3)가 알선소 op 62. 신4 필딘(TN05000)은 이 자리에 바텐더, 술집 자리(15,53)에 알선소 엘시(CHR#47)를 두어 둘이 바뀜'),
    ('여관 주인', 'A#26 obj1, B#1 obj2, B#3 obj1, C#21 obj10, D#1 obj1, D#4 obj1, E#13 obj1, F#6 obj1', 'DATA12#275', 'CHR#47',
     '신4 시녀(메이드) 조형: 여관 주인 조형은 알선소 직원에 씀. 신4는 이 여덟 자리 모두 CHR#850 (TN05400·TN12010·TN13010·TN25000·TN33010·TN37100·TN41100·TN53015). 여관 op 4b 가 든 장면의 주인'),
    ('술집 주인 (전부)', 'A#10 obj9, F#5 obj9, B#0 obj14, B#2 obj34, C#21 obj9, D#0 obj13, D#2 obj12, E#12 obj11', 'DATA12#274', 'CHR#851',
     '신4 바텐더(バーテン) 조형: 신4 필딘·브리작(TN05000·TN53000)과 보른·뉴보른·기아·바로아·세타·발크드 술집 주인이 CHR#851'),
    ('선원 술집 아저씨', 'F#14 obj7', 'DATA12#274', 'CHR#57', '신4 선원 술집 마스터(マスター) 조형, 선장 모습'),
    ('아리사', 'C#21 obj14', 'DATA12#279', 'CHR#47', '신4 시녀(메이드) 조형: 대사에서 여관의 메이드가 직업'),
    ('파로스', 'F#10 obj2', 'DATA12#274', 'CHR#853', '신4 집사 로날드(執事ロナルド) 조형: 집사 모습'),
    ('도리아 교수', 'C#41 obj1, C#28 obj16, C#31 obj5', 'DATA12#273', 'CHR#217', '신4 시온 학장(シオン学長) 전용 조형. C#28·C#31 은 초기 시나리오 복원 모드의 레어메탈 방패 장면(모드가 덧붙인 오브젝트)'),
    ('로웨이', 'J#53 obj15, J#84 obj1, J#159 obj2, J#176 obj6, J#191 obj4', 'DATA12#284', 'CHR#847', '신4 모험가(잭·실바·딕) 조형: 워스를 쫓는 젊은 검사'),
    ('내쉬', 'J#53 obj14, J#84 obj3, J#159 obj3, J#176 obj7, J#191 obj5', 'DATA12#285', 'CHR#17', '신4 수상한 상인 조형: 정보상 시트를 쓰는 과묵한 일행'),
    ('네페레', 'J#80 obj3, J#82 obj2, J#176 obj4, J#178 obj5, J#191 obj2', 'DATA12#280', 'CHR#37', '신4 쿠쿠리·여행자 조형: 흑마법사 소녀'),
    ('니플', 'J#80 obj2, J#82 obj1, J#176 obj3, J#178 obj4, J#191 obj1', 'DATA12#270', 'CHR#486', '신4 수녀 슈나 조형: 백마법사 소녀(대사에서 네페레와 함께 여자아이 둘)'),
    ('창 든 승려 (E#21 북쪽 끝·E#25와 E#26 남쪽 끝 신관)', 'E#21 obj6·7, E#25 obj12·13, E#26 obj24·25', 'DATA12#292', 'CHR#50', '신4 승병 조형(창 든 승려)'),
    ('토마스 외 모든 선원', 'D#158·F#80 쓰는 선원 전부', 'D#158 / F#80', 'CHR#56', '초록 머리 선원'),
    ('선원 (세피아)', 'F#11 obj3·4', 'F#88', 'CHR#56 + 세피아 색 대응표', '초록 머리 선원의 회상판'),
    ('섀넌 아버지', 'A#30 obj5, G#104 obj4', 'DATA12#265', 'CHR#54', '신4 모델 포트 모드와 같음'),
    ('맥스 (기아)', 'C#20 obj32', 'DATA12#284', 'CHR#852', '신4 모델 포트 모드와 같음'),
    ('지미', 'D#2 obj16, J#161 obj2', 'DATA12#269', 'CHR#15', '신4 모델 포트 모드와 같음'),
    ('리타', 'E#0 obj6·18, E#1 obj8, E#147 obj8, G#116 obj1, E#43 obj19', 'DATA12#270', 'CHR#488', '신4 모델 포트 모드와 같음'),
    ('리타 (푸른 색판)', 'D#67 obj39', 'D#152', 'CHR#488 + 파랑 색 대응표', '신4 모델 포트 모드와 같음'),
    ('마일 아버지', 'A#0 obj4, G#120 obj7', 'DATA12#274', 'CHR#483', '신4 모델 포트 모드와 같음'),
    ('마일 어머니', 'A#0 obj5, G#120 obj8', 'DATA12#275', 'CHR#484', '신4 모델 포트 모드와 같음'),
    ('어린 아이멜 (제 색)', 'A#35 obj9, J#46 obj5', 'A#95', 'CHR#65', '스토리 초고 디테일 추가 모드가 이 장면들에 더하는 오브젝트: 회상 색이 아닌 신4 제 색'),
    ('오레시아 (제 색)', 'A#35 obj10, J#46 obj6', 'A#97', 'CHR#66', '스토리 초고 디테일 추가 모드가 이 장면들에 더하는 오브젝트: 회상 색이 아닌 신4 제 색'),
]

with open(os.path.join(OUT, '사용자_결정.tsv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f, delimiter='\t')
    w.writerow(['단위', '인물', '장면·오브젝트', '구4 시트', '쓸 그림', '이유'])
    for s, n, why in KEEP_OLD:
        w.writerow(['시트', n, '그 시트 쓰는 곳 전부', s, '구4 그림', why])
    w.writerow(['규칙', '신4에서도 옛 그림인 시트(해적 등)·신4 대응 없는 시트(칸 등)', '', '', '구4 그림', '그대로 씀'])
    for sh, n, new, why in SHEET:
        w.writerow(['시트', n, '그 시트 쓰는 곳(오브젝트 지정 제외)', sh, new, why])
    for n, where, s, new, why in OBJ:
        w.writerow(['오브젝트', n, where, s, new, why])
    for sh, rng, new, why in PARTIAL:
        w.writerow(['시트 일부', rng, '', sh, new, why])
    for m, n, why in SPARE:
        w.writerow(['예비', n, '', '', m, why])

# mapping.tsv 에 '사용' 열
p = os.path.join(OUT, 'mapping.tsv')
rows = list(csv.DictReader(open(p, encoding='utf-8-sig'), delimiter='\t'))
keep = {s for s, _, _ in KEEP_OLD}
cols = list(rows[0].keys())
if '사용' not in cols: cols.append('사용')
for r in rows:
    sheet_use = {sh: new for sh, _, new, _ in SHEET}
    part = {sh: (rng, new) for sh, rng, new, _ in PARTIAL}
    if r['구4 시트'] in part: r['사용'] = '구4 그림, %s만 %s (사용자 결정)' % part[r['구4 시트']]
    elif r['구4 시트'] in keep: r['사용'] = '구4 그림 (사용자 결정)'
    elif r['구4 시트'] in sheet_use: r['사용'] = sheet_use[r['구4 시트']] + ' (사용자 결정)'
    elif not r['신4 모델']: r['사용'] = '구4 그림 (신4 대응 없음)'
    elif r['신4 그림'] == '옛 그림': r['사용'] = '구4 그림 (신4도 옛 그림)'
    else: r['사용'] = r['신4 모델']
with open(p, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=cols, delimiter='\t'); w.writeheader(); w.writerows(rows)

# 그림: 구4 | 쓸 그림
t70 = table4(70)
def old_sheet(name):                    # 정령 시트(DATA12#29~33)는 old_sheets.pkl 에 없음
    return OLD[name] if name in OLD else old_np(name)
def fr(arr, fno): return frame4(t70, fno, [np_img(a) for a in arr]).crop((8, 8, 56, 64))
def rid(s):
    a, n = s.split('#'); return {'CHR': 5, 'COMMON': 0, 'BATTLE': 2}[a] << 12 | int(n)
import json
MAPS = {k: {int(i): v[0] for i, v in m.items() if int(i) < 12}
        for k, m in json.load(open(os.path.join(WORK, 'recolor_maps.json'))).items()}
P = np.array(list(PAL[:36]), np.float32).reshape(12, 3)
def recolor(a, kind):
    out = a.copy(); d = ((a[..., :3].astype(np.float32)[..., None, :] - P) ** 2 * np.array([2, 4, 3])).sum(-1)
    mp = np.array([MAPS[kind][i] for i in range(12)]); out[..., :3] = P[mp[d.argmin(-1)]].astype(np.uint8); return out
font = ImageFont.truetype(r'C:\Windows\Fonts\malgun.ttf', 15)
items = [(s, None, n + ' → 구4 그림 유지\n' + why) for s, n, why in KEEP_OLD]
for sh, n, new, why in SHEET:
    items.append((sh, new.split(' ')[0], '%s → %s\n%s' % (n, new, why)))
for n, where, s, new, why in OBJ:
    items.append((s.split(' / ')[0], new.split(' ')[0], '%s → %s\n%s' % (n, new, where)))
S = 2; cw = 48 * S + 4; RH = 56 * S + 8
W = 4 * cw + 30 + 4 * cw + 30 + 620
im = Image.new('RGBA', (W, RH * len(items) + 40), (80, 110, 80, 255)); dr = ImageDraw.Draw(im)
dr.text((4, 8), '구4', font=font, fill=(255, 255, 0)); dr.text((4 * cw + 34, 8), '쓸 그림', font=font, fill=(255, 255, 0))
for j, (old, new, txt) in enumerate(items):
    Y = 40 + j * RH
    for i, fno in enumerate((6, 0, 2, 4)):
        im.alpha_composite(fr(old_sheet(old), fno).resize((48 * S, 56 * S), Image.NEAREST), (i * cw, Y))
        if new:
            src = S4[rid(new)]
            kind = 'sepia' if '세피아 색 대응표' in txt else 'blue' if '파랑 색 대응표' in txt else None
            if kind: src = [recolor(x, kind) for x in src]
        else:
            src = old_sheet(old)
        im.alpha_composite(fr(src, fno).resize((48 * S, 56 * S), Image.NEAREST), (4 * cw + 30 + i * cw, Y))
    dr.multiline_text((8 * cw + 70, Y + 20), old + '  ' + txt, font=font, fill=(255, 255, 255))
im.save(os.path.join(OUT, 'contact', 'decisions.png'))
print('ok', len(items))
