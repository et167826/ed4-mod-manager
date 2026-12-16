#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""구4 고유명사 일·한 대조표 + 대사 속 표기 점검.

일본어: 4편 원작 대사\\MISC.xlsx(파티·아이템·마법·소환·칭호·몬스터·지명·의뢰), 각 DATA_?.xlsx 의 name_ 행(장면별 NPC 이름표)
한국어(DOS판 데이터 직접):
  파티/아이템/마법/소환/칭호 = DATA11#0(메인 코드, DS=파일 0xF480)
    아이템 표 ds:0x440E (u16 이름 포인터 + 필드, 이름이 바로 뒤따름) 256개
    마법 = '주술에 걸린다'부터 널 구분 연속 (spell_i = i번째)
    소환 = 0x105b4 부터 0x40 간격
    칭호 = '테메리다'(전사 10) / '모데스토어포슬'(마법사 36)부터 널 구분
  몬스터 = DATA12 레코드 326+i (64바이트, 이름 +46)
  지명 = DATA12#8 '오두막'부터 널 구분 (location_i = i-1번째)
  의뢰 = DATA12#9 (8바이트 × n: 이름, ?, 제목 오프셋, 보수) 본문은 제목 뒤
  NPC 이름 = 각 시나리오 레코드의 이름표(align_jp.kr_names), 레코드는 구4_일한대조.xlsx 결과로 결정

사용법: python glossary.py
출력: 구4대사집\\원문대조\\구4_용어대조.xlsx
"""
import sys, os, re, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ed4lib, align_jp as A
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

GAME = A.GAME
XL = A.XL
OUT = A.OUT


def kr_tables():
    d = ed4lib.decomp_record(ed4lib.parse_archive(os.path.join(GAME, 'DATA11.DAT'))[0])
    B = 0xF480
    T = {}
    T['파티'] = A.KNAMES[:]
    items = []; cur = 0x440E
    while len(items) < 256:
        p = struct.unpack_from('<H', d, B + cur)[0]
        e = d.index(b'\0', B + p); items.append(d[B + p:e].decode('cp949', 'replace')); cur = e - B + 1
    T['아이템'] = items
    i = d.find('주술에 걸린다'.encode('cp949'))
    T['마법'] = [x.decode('cp949', 'replace') for x in d[i:i + 1200].split(b'\0')[:92]]
    T['소환'] = [d[0x105b4 + 0x40 * k:].split(b'\0')[0].decode('cp949', 'replace') for k in range(22)]
    i = d.find('테메리다'.encode('cp949'))
    fighter = [x.decode('cp949', 'replace') for x in d[i:].split(b'\0')[:10]]
    i = d.find('모데스토어포슬'.encode('cp949'))
    mage = [x.decode('cp949', 'replace') for x in d[i:].split(b'\0')[:36]]
    T['칭호'] = fighter + mage
    a12 = ed4lib.parse_archive(os.path.join(GAME, 'DATA12.DAT'))
    mons = []
    for r in range(326, 326 + 67):
        m = re.match(rb'((?:[\xa1-\xfe][\xa1-\xfe]|[\x20-\x7e])*)\x00', a12[r][46:])
        mons.append(m.group(1).decode('cp949', 'replace') if m else '')
    T['몬스터'] = mons
    nt = ed4lib.decomp_record(a12[8])
    T['지명'] = [x.decode('cp949', 'replace') for x in nt[nt.find('오두막'.encode('cp949')):].split(b'\0')]
    q = ed4lib.decomp_record(a12[9])

    def s(o):
        e = q.index(b'\0', o); return q[o:e].decode('cp949', 'replace'), e + 1
    quests = {}
    n = struct.unpack_from('<H', q, 0)[0] // 8
    for k in range(1, n):
        o0, o1, o2, rew = struct.unpack_from('<4H', q, k * 8)
        name, _ = s(o0); title, nx = s(o2); desc, _ = s(nx)
        quests[k] = (name, title, A.kr_render(desc.encode('cp949', 'replace')) if desc else '')
    T['의뢰'] = quests
    return T


def jp_misc():
    wb = openpyxl.load_workbook(os.path.join(XL, 'MISC.xlsx'), read_only=True, data_only=True)

    def rows(t):
        return [[A.clean(x) for x in (list(r) + [None] * 5)[:5]] for r in wb[t].iter_rows(min_row=2, values_only=True) if r and r[0]]
    return {t: rows(t) for t in ['Names', 'Items', 'SkillMagic', 'Summons', 'Ranks', 'Monsters', 'Locations', 'Quests']}


def npc_names(KRrec):
    """장면별 이름표: 일본어 시트 name_ 행 ↔ 한국어 레코드 이름표."""
    wb = openpyxl.load_workbook(os.path.join(OUT, '구4_일한대조.xlsx'), read_only=True)
    # (시트, 접두) → 한국어 레코드
    m = {}
    for ws in wb.worksheets:
        if not ws.title.startswith('DATA_'): continue
        for r in ws.iter_rows(min_row=2, values_only=True):
            jid, loc = r[1], r[2]
            if not jid or not loc or '@' not in loc: continue
            rec = loc.split('@')[0]
            mm = re.fullmatch(r'([0-9a-f]{4})_[0-9a-f]{4}_0f', jid)
            key = (r[0], mm.group(1) if mm else '')
            m.setdefault(key, collections.Counter())[rec] += 1
    out = []
    for letter in 'ABCDEFGJ':
        wbj = openpyxl.load_workbook(os.path.join(XL, 'DATA_%s.xlsx' % letter), read_only=True, data_only=True)
        for ws in wbj.worksheets:
            if ws.title == 'CFG': continue
            for r in ws.iter_rows(min_row=2, values_only=True):
                if not r or not r[0]: continue
                mm = re.fullmatch(r'name_(?:([0-9a-f]{4})_)?(\d+)', str(r[0]))
                if not mm or not r[1]: continue
                c = m.get((ws.title, mm.group(1) or ''))
                if not c: continue
                rec = c.most_common(1)[0][0]
                names = KRrec.get(rec)
                if names is None: continue
                k = int(mm.group(2))
                out.append(('NPC', '%s %s' % (ws.title, rec), A.clean(r[1]), A.clean(r[2]) or '', names[k] if k < len(names) else ''))
    return out


def main():
    T = kr_tables(); J = jp_misc()
    G = []   # (분류, ID, 일본어, 영어, 한국어)
    for r in J['Names']:
        k = int(r[0].split('_')[1]); G.append(('파티', r[0], r[1], r[2], T['파티'][k] if k < 13 else ''))
    for r in J['Items']:
        k = int(r[0].split('_')[1])
        if r[1] and not r[1].startswith('ITEM') and not r[1].startswith('---'): G.append(('아이템', r[0], r[1], r[2], T['아이템'][k]))
    for r in J['SkillMagic']:
        k = int(r[0].split('_')[1])
        if r[1]: G.append(('마법', r[0], r[1], r[2], T['마법'][k] if k < len(T['마법']) else ''))
    for r in J['Summons']:
        k = int(r[0].split('_')[1]); G.append(('소환', r[0], r[1], r[2], T['소환'][k]))
    for i, r in enumerate(J['Ranks']):
        if r[1]: G.append(('칭호', r[0], r[1], r[2], T['칭호'][i] if i < len(T['칭호']) else ''))
    for r in J['Monsters']:
        k = int(r[0].split('_')[1]); G.append(('몬스터', r[0], r[1], r[2], T['몬스터'][k] if k < len(T['몬스터']) else ''))
    for r in J['Locations']:
        k = int(r[0].split('_')[1]) - 1
        if r[1]: G.append(('지명', r[0], r[1], r[3] or r[2], T['지명'][k] if 0 <= k < len(T['지명']) else ''))
    for r in J['Quests']:
        mm = re.fullmatch(r'(req|title|desc)_(\d+)', r[0])
        if not mm or not r[1]: continue
        q = T['의뢰'].get(int(mm.group(2)))
        if q: G.append(('의뢰', r[0], r[1], r[2], q[['req', 'title', 'desc'].index(mm.group(1))]))
    # NPC 이름표
    KRrec = {}
    for fi, letter in enumerate(A.LET):
        for r, rec in enumerate(ed4lib.parse_archive(os.path.join(GAME, 'DATA_%s.DAT' % letter))):
            try: d = ed4lib.decomp_record(rec)
            except Exception: continue
            KRrec['%s#%d' % (letter, r)] = A.kr_names(d)
    npc = npc_names(KRrec)

    # ---- 같은 일본어에 한국어 표기가 여러 개
    var = collections.defaultdict(collections.Counter); where = collections.defaultdict(list)
    for c, i, jp, en, kr in G + npc:
        if not jp or not kr: continue
        var[jp][kr] += 1; where[(jp, kr)].append('%s %s' % (c, i))

    # ---- 대사 속 표기 점검 (가타카나가 들어간 용어만)
    wb = openpyxl.load_workbook(os.path.join(OUT, '구4_일한대조.xlsx'), read_only=True)
    pairs = []
    for ws in wb.worksheets:
        if not ws.title.startswith('DATA_'): continue
        for r in ws.iter_rows(min_row=2, values_only=True):
            if r[5] and r[6]: pairs.append((r[2], r[5], r[6]))
    terms = {}
    for c, i, jp, en, kr in G + npc:
        if c in ('의뢰',) or not jp or not kr: continue
        if not re.search(r'[ァ-ヴー]{2,}', jp) or len(jp) < 3: continue
        terms.setdefault(jp, (c, var[jp].most_common(1)[0][0], en))
    chk = []
    ns = lambda s: re.sub(r'[\s·・\-－=]', '', s)
    for jp, (c, kr, en) in sorted(terms.items(), key=lambda x: -len(x[0])):
        hit = [p for p in pairs if jp in p[1]]
        if not hit: continue
        bad = [p for p in hit if ns(kr) not in ns(p[2])]
        chk.append((c, jp, en, kr, len(hit), len(bad), bad[:4]))

    # ---- 저장
    wo = openpyxl.Workbook()
    wrap = Alignment(wrap_text=True, vertical='top')
    ws = wo.active; ws.title = '용어'
    ws.append(['분류', 'ID', '일본어', '영어(팬역)', '한국어(게임)', '같은 일본어의 다른 한국어 표기'])
    for c, i, jp, en, kr in G:
        others = [k for k in var[jp] if k != kr] if jp else []
        ws.append([c, i, jp, en, kr, ', '.join(others)])
        if others:
            for cell in ws[ws.max_row]: cell.fill = PatternFill('solid', fgColor='FFF2C2')
    for col, w in zip('ABCDEF', [8, 12, 30, 30, 30, 30]): ws.column_dimensions[col].width = w
    ws2 = wo.create_sheet('NPC 이름표')
    ws2.append(['장면(시트 레코드)', '일본어', '영어(팬역)', '한국어(게임)'])
    for c, i, jp, en, kr in npc: ws2.append([i, jp, en, kr])
    for col, w in zip('ABCD', [30, 24, 28, 24]): ws2.column_dimensions[col].width = w
    ws3 = wo.create_sheet('표기 흔들림')
    ws3.append(['일본어', '한국어 표기(횟수)', '어디서'])
    for jp, cnt in sorted(var.items()):
        if len(cnt) < 2: continue
        ws3.append([jp, ' / '.join('%s(%d)' % kv for kv in cnt.most_common()),
                    ' | '.join('%s: %s' % (k, ', '.join(where[(jp, k)][:3])) for k in cnt)])
    for col, w in zip('ABC', [26, 40, 90]): ws3.column_dimensions[col].width = w
    ws4 = wo.create_sheet('대사 속 표기')
    ws4.append(['분류', '일본어', '영어', '한국어(공식)', '대사 등장', '공식 표기 아닌 줄', '예시(위치 | 한국어)'])
    for c, jp, en, kr, n, nb, ex in chk:
        ws4.append([c, jp, en, kr, n, nb, '\n'.join('%s | %s' % (p[0], p[2].replace('\n', ' ')[:80]) for p in ex)])
        if nb:
            for cell in ws4[ws4.max_row]: cell.fill = PatternFill('solid', fgColor='FFD6D6' if nb / n > 0.5 else 'FFF2C2')
    for col, w in zip('ABCDEFG', [8, 22, 22, 18, 8, 8, 100]): ws4.column_dimensions[col].width = w
    for w_ in wo.worksheets:
        for cell in w_[1]: cell.font = Font(bold=True)
        for row in w_.iter_rows(min_row=2):
            for cell in row: cell.alignment = wrap
        w_.freeze_panes = 'A2'; w_.auto_filter.ref = w_.dimensions
    path = os.path.join(OUT, '구4_용어대조.xlsx')
    wo.save(path)
    print('용어 %d, NPC 이름 %d, 표기 흔들림 %d, 대사 점검 %d(어긋남 있는 용어 %d)' % (
        len(G), len(npc), sum(1 for c in var.values() if len(c) > 1), len(chk), sum(1 for x in chk if x[5])))
    print('저장:', path)


if __name__ == '__main__':
    main()
