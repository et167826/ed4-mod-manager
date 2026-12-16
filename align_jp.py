#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""구4 일본어 원문(팬 영역 시트 xlsx) ↔ 한국 DOS판 대사 정렬.

입력
  - 일본어: 구4대사집\\구4 일본 대사\\DATA_?.xlsx (id, jpn, eng, speaker, comment)
      id = text_<오프셋>_<op> (시트의 CFG 레코드) 또는 <리소스ID>_<오프셋>_<op> (공용 NPC 레코드 등)
      리소스ID = 파일<<12 | 레코드 (0=DATA_A … 9=DATA_J)
  - 한국어: 게임 DATA_?.DAT 시나리오 레코드에서 op 0f 텍스트를 직접 뽑음

한글화로 텍스트 길이가 바뀌어 레코드 안 오프셋은 서로 다르므로, 레코드마다 대사 순서대로
동적계획법 정렬(화자·내레이션 표시·페이지 수·치환코드·길이 비슷한 정도로 점수)을 한다.
같은 번호 레코드가 안 맞으면(일본어판과 레코드 번호가 다른 경우) 전체 레코드에서 가장 잘 맞는 것을 찾는다.

사용법: python align_jp.py [출력폴더]
"""
import sys, os, re, math, struct, datetime, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ed4lib
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
sys.stdout.reconfigure(encoding="utf-8")

GAME = r'D:\두기런처\Games\ED4_230725\ED4'
XL = r'D:\영웅전설 관련\영웅전설 설정\4편 관련\구4대사집\구4 일본 대사'
OUT = r'D:\영웅전설 관련\영웅전설 설정\4편 관련\구4대사집\원문대조'
LET = 'ABCDEFGHIJ'
KNAMES = '어빈 마일 뮤즈 마티 루키어스 엘레노아 알쳄 더글라스 라엘 콘로드 루티스 가웨인 미첼'.split()
# 영어 시트 화자명 → 파티 캐릭터 번호
EN_PARTY = {'avin': 0, 'mile': 1, 'mue': 2, 'muse': 2, 'myuz': 2, 'marty': 3, 'martie': 3, 'lukyus': 4, 'lucius': 4,
            'lucias': 4, 'rukias': 4, 'eleanor': 5, 'elenore': 5, 'eleanore': 5, 'elenoa': 5, 'alchem': 6, 'arechem': 6,
            'arukem': 6, 'douglas': 7, 'rael': 8, 'conrad': 9, 'konrad': 9, 'lutis': 10, 'rutis': 10, 'rutice': 10,
            'gawain': 11, 'gawaine': 11, 'michael': 12, 'mitchell': 12, 'michel': 12}
CTRL = {1: '\n', 2: '{p}\n', 3: '{clear}', 4: '{erase}', 0x14: '{c4}', 0x17: '{c7}', 0x18: '{c8}'}
SUBST = {5: '{location}', 6: '{item}', 7: '{rose}', 8: '{name}'}
OKCTRL = set(CTRL) | set(SUBST)


# ---------------------------------------------------------------- 한국어 쪽
def kr_render(raw):
    o = []; i = 0
    while i < len(raw):
        b = raw[i]
        if b in SUBST:
            o.append(SUBST[b]); i += 1
            if i < len(raw) and raw[i] == 0x5e: i += 1      # '^' 자리표시
            continue
        if b in CTRL: o.append(CTRL[b]); i += 1; continue
        if b >= 0xa1: o.append(raw[i:i + 2].decode('cp949', 'replace')); i += 2; continue
        o.append(chr(b)); i += 1
    return ''.join(o)


def kr_valid(raw):
    if not raw or len(raw) > 4000: return False
    i = 0; wide = 0
    while i < len(raw):
        b = raw[i]
        if b < 0x20:
            if b not in OKCTRL: return False
            i += 1
        elif b < 0x80: i += 1
        elif 0xa1 <= b <= 0xfe and i + 1 < len(raw) and 0xa1 <= raw[i + 1] <= 0xfe:
            wide += 1; i += 2
        else: return False
    return wide > 0 or re.fullmatch(rb'?[0-9]{3,6}', raw) is not None     # 숫자만 있는 줄(도박 배율 등)


def kr_names(d):
    m = re.search(rb'[A-Z]{2}\d{5}\x00', d[:0x2000])
    if not m: return []
    out = []
    for s in d[m.end():m.end() + 1200].split(b'\0'):
        try: t = s.decode('cp949')
        except UnicodeDecodeError: break
        if not t or not re.fullmatch(r'[가-힣A-Za-z0-9 .·\-]+', t): break
        out.append(t)
    return out


def kr_texts(d):
    names = kr_names(d)
    out = []; i = 0; last = None
    while True:
        i = d.find(b'\x0f', i)
        if i < 0: break
        j = d.find(b'\0', i + 1)
        if j < 0: break
        raw = d[i + 1:j]
        if not kr_valid(raw): i += 1; continue
        # 화자: 바로 앞 op
        spk = None; party = None
        if i >= 2 and d[i - 2] == 0x13 and d[i - 1] < 13: party = d[i - 1]; spk = KNAMES[party]
        elif i >= 2 and d[i - 2] == 0x12:
            k = d[i - 1]; spk = names[k - 1] if 0 < k <= len(names) else 'NPC#%d' % k
        elif i >= 1 and d[i - 1] == 0x11: spk = last[0] if last else None; party = last[1] if last else None
        elif i >= 2 and d[i - 1] == 0 and d[i - 2] == 0x15: spk = '내레이션'
        else:
            k = d.rfind(b'\x15', max(0, i - 24), i)
            if k >= 0 and d[i - 1] == 0:
                try:
                    nm = d[k + 1:i - 1].decode('cp949')
                    if re.fullmatch(r'[가-힣A-Za-z.·\- ]{1,16}', nm): spk = nm
                except UnicodeDecodeError: pass
        if raw[:1] == b'\x14' and spk is None: spk = '내레이션'
        last = (spk, party)
        out.append(dict(off=i, raw=raw, text=kr_render(raw), spk=spk, party=party))
        i = j + 1
    return out


# ---------------------------------------------------------------- 일본어 쪽
def clean(v):
    if v is None or str(v) == 'None': return None
    v = str(v)
    m = re.match(r'=IFERROR\(.*?,"(.*)"\)\s*$', v, re.S)
    if m: v = m.group(1).replace('""', '"')
    return v


def load_jp():
    groups = collections.OrderedDict()     # rid -> [row]
    for letter in 'ABCDEFGJ':
        fi = LET.index(letter)
        wb = openpyxl.load_workbook(os.path.join(XL, 'DATA_%s.xlsx' % letter), read_only=True, data_only=True)
        cfg = {}
        data_sheets = [w.title for w in wb.worksheets if w.title != 'CFG']
        for ri, row in enumerate(wb['CFG'].iter_rows(min_row=2, values_only=True)):
            if len(row) < 3 or row[0] is None: continue
            if ri == 0: row = (row[0], None, data_sheets[0])     # 둘째 줄 = 첫 데이터 시트 (이름 칸이 수식)
            if row[2] is None: continue
            f = row[0]
            if isinstance(f, datetime.datetime): nums = sorted([f.month, f.day])   # 엑셀이 "11 12"를 날짜로 바꿈
            else: nums = [int(float(x)) for x in str(f).split()]
            cfg[str(row[2]).replace("'", "")] = [(fi << 12) | n for n in nums]
        for ws in wb.worksheets:
            if ws.title == 'CFG': continue
            recs = cfg.get(ws.title, [])
            seg = 0; prev = -1
            for r in ws.iter_rows(min_row=2, values_only=True):
                if not r or not r[0]: continue
                r = list(r) + [None] * 5  # 메모는 E열부터 J열까지 여러 칸에 나뉘어 있음
                sid = str(r[0])
                m = re.fullmatch(r'([0-9a-f]{4})_([0-9a-f]{4})_([0-9a-f]{2})', sid)
                if m:
                    # 접두 레코드 번호는 시트에 따라 16진(0x2045=C#69)일 때도, '파일+10진 3자리'(2045=C#45)일 때도 있음
                    p = m.group(1); off, op = int(m.group(2), 16), m.group(3)
                    label = p; cands = [int(p, 16)]
                    if p.isdigit(): cands.append((int(p[0]) << 12) | int(p[1:]))
                else:
                    m = re.fullmatch(r'text_([0-9a-f]{4})_([0-9a-f]{2})', sid)
                    if not m or not recs: continue
                    off, op = int(m.group(1), 16), m.group(2)
                    if off < prev and seg + 1 < len(recs): seg += 1
                    prev = off; label = 'cfg%d' % seg
                    cands = [recs[seg]] + [x for x in recs if x != recs[seg]]
                if op != '0f' or not r[1]: continue
                g = groups.setdefault((letter, ws.title, label), dict(cands=list(dict.fromkeys(cands)), rows=[]))
                g['rows'].append(dict(file=letter, sheet=ws.title, id=sid, off=off, jp=clean(r[1]), en=clean(r[2]),
                                      spk=clean(r[3]), note='\n'.join(x for x in map(clean, r[4:]) if x) or None))
    for g in groups.values(): g['rows'].sort(key=lambda x: x['off'])
    return groups


# ---------------------------------------------------------------- 특징·점수
PUNCT = [('?', '？?'), ('!', '！!'), ('…', '・…·'), ]


def feat_jp(e):
    t = e['jp']
    body = re.sub(r'\{[^}]*\}|\s', '', t)
    sp = (e['spk'] or '').lower().split()
    party = EN_PARTY.get(sp[0]) if sp else None
    return dict(n=t.startswith('{c4}') or t.startswith('{c4}'), pages=t.count('{p}'),
                subs=tuple(sorted(re.findall(r'\{(item|rose|location|name)\}', t))),
                clear=('{clear}' in t), length=len(body), party=party, hasspk=bool(e['spk']),
                end=end_class(body))


def feat_kr(e):
    t = e['text']
    body = re.sub(r'\{[^}]*\}|\s', '', t)
    return dict(n=e['raw'][:1] == b'\x14', pages=t.count('{p}'),
                subs=tuple(sorted(re.findall(r'\{(item|rose|location|name)\}', t))),
                clear=('{clear}' in t), length=len(body), party=e['party'], spk=e['spk'], end=end_class(body))


def end_class(s):
    s = s.rstrip('。.」』)）')
    if not s: return ''
    c = s[-1]
    for k, cs in PUNCT:
        if c in cs: return k
    return 'x'


def sim(a, b):
    s = 0.0
    s += 2 if a['n'] == b['n'] else -3
    s += 2 if a['pages'] == b['pages'] else -1.5 * min(abs(a['pages'] - b['pages']), 3)
    s += 1.5 if a['subs'] == b['subs'] else -2.5
    if a['clear'] == b['clear']: s += 0.3
    if a['party'] is not None:
        if b['party'] is not None: s += 3 if a['party'] == b['party'] else -3
        elif b['spk'] and b['spk'] != '내레이션': s -= 1
    elif b['party'] is not None:
        s -= 2 if a['hasspk'] else 0.5
    r = math.log((b['length'] + 4) / (a['length'] + 4))
    s += 1.5 - 3 * abs(r)
    if a['end'] and a['end'] == b['end']: s += 0.7
    return s


GAP = -1.5


def align(J, K):
    """J, K: 특징 목록. 반환 (점수, [(ji|None, ki|None, s)])"""
    n, m = len(J), len(K)
    S = [[0.0] * (m + 1) for _ in range(n + 1)]
    B = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1): S[i][0] = S[i - 1][0] + GAP; B[i][0] = 1
    for j in range(1, m + 1): S[0][j] = S[0][j - 1] + GAP; B[0][j] = 2
    for i in range(1, n + 1):
        a = J[i - 1]; Si = S[i]; Sp = S[i - 1]; Bi = B[i]
        for j in range(1, m + 1):
            d = Sp[j - 1] + sim(a, K[j - 1]); u = Sp[j] + GAP; l = Si[j - 1] + GAP
            if d >= u and d >= l: Si[j] = d; Bi[j] = 0
            elif u >= l: Si[j] = u; Bi[j] = 1
            else: Si[j] = l; Bi[j] = 2
    path = []; i, j = n, m
    while i or j:
        b = B[i][j]
        if b == 0: path.append((i - 1, j - 1, sim(J[i - 1], K[j - 1]))); i -= 1; j -= 1
        elif b == 1: path.append((i - 1, None, None)); i -= 1
        else: path.append((None, j - 1, None)); j -= 1
    path.reverse()
    return S[n][m], path


def quality(path, nj):
    good = sum(1 for a, b, s in path if a is not None and b is not None and s >= 2)
    return good / max(nj, 1)


# ---------------------------------------------------------------- 본체
def main(out=OUT):
    os.makedirs(out, exist_ok=True)
    print('한국어 레코드 읽는 중…')
    KR = {}
    for fi, letter in enumerate(LET):
        for r, rec in enumerate(ed4lib.parse_archive(os.path.join(GAME, 'DATA_%s.DAT' % letter))):
            try: d = ed4lib.decomp_record(rec)
            except Exception: continue
            t = kr_texts(d)
            if len(t) >= 1: KR[(fi << 12) | r] = t
    KF = {rid: [feat_kr(e) for e in t] for rid, t in KR.items()}
    print('일본어 시트 읽는 중…')
    JPG = load_jp()

    def rname(rid): return '%s#%d' % (LET[rid >> 12], rid & 0xfff)

    # 1) 일본어 묶음마다 대응 한국어 레코드 결정
    choice = {}
    for key, g in JPG.items():
        rows = g['rows']; JF = [feat_jp(e) for e in rows]; n = len(JF)
        best = None
        for k in g['cands']:
            if k in KF:
                sc, path = align(JF, KF[k]); q = quality(path, n)
                if best is None or (q, sc) > best[:2]: best = (q, sc, k)
        if best is None or best[0] < 0.9:
            pn = sum(f['pages'] for f in JF); nn = sum(f['n'] for f in JF)
            cl = []
            for k, kf in KF.items():
                if not 0.6 * n - 2 <= len(kf) <= 1.6 * n + 4: continue
                cl.append((abs(len(kf) - n) * 2 + abs(sum(f['pages'] for f in kf) - pn) + abs(sum(f['n'] for f in kf) - nn), k))
            cl.sort()
            for _, k in cl[:25]:
                sc, path = align(JF, KF[k]); q = quality(path, n)
                if q >= 0.85 and (best is None or q > best[0] + 0.15): best = (q, sc, k)
        choice[key] = best[2] if best else None
        print('  %s %s [%s] %d줄 → %s  일치율 %.0f%%' % (key[0], key[1], key[2], n,
              rname(best[2]) if best else '없음', 100 * best[0] if best else 0))

    # 2) 한국어 레코드별로 일본어 줄을 모아 한 번에 정렬
    byk = collections.OrderedDict()
    nomatch = []
    for key, g in JPG.items():
        k = choice[key]
        if k is None: nomatch.append(g); continue
        byk.setdefault(k, []).append(key)

    wb = openpyxl.Workbook()
    summ = wb.active; summ.title = '요약'
    summ.append(['한국어 레코드', '일본어 시트', '일본어 묶음(접두)', '일본어 줄', '한국어 줄', '짝지은 줄', '일본어만', '한국어만', '점수 낮음', '짝 비율'])
    head = ['장소', '일본어ID', '한국어 위치', '화자(영)', '화자(한)', '일본어 원문', '한국어', '영어(팬역)', '점수', '상태', '번역자 메모']
    sheets = {}
    wrap = Alignment(wrap_text=True, vertical='top')
    fills = {'일본어만': PatternFill('solid', fgColor='FFD6D6'), '한국어만': PatternFill('solid', fgColor='D6E4FF'),
             '점수 낮음': PatternFill('solid', fgColor='FFF2C2')}
    tot = collections.Counter(); sus = []
    for krid in sorted(byk):
        keys = byk[krid]
        seen = set(); rows = []
        for key in keys:
            for e in JPG[key]['rows']:
                if e['id'] in seen and e['id'][0].isdigit(): continue
                seen.add(e['id']); rows.append(e)
        rows.sort(key=lambda e: e['off'])
        K = KR[krid]
        sc, path = align([feat_jp(e) for e in rows], KF[krid])
        letter = LET[krid >> 12]
        if letter not in sheets:
            ws = wb.create_sheet('DATA_' + letter); ws.append(head); sheets[letter] = ws
        ws = sheets[letter]
        c = collections.Counter(); place = rows[0]['sheet']
        for a, b, s in path:
            e = rows[a] if a is not None else None
            k = K[b] if b is not None else None
            if e is not None: place = e['sheet']
            if e is not None and k is not None: st = '점수 낮음' if s < 0.5 else '정상'
            elif e is not None: st = '일본어만'
            else: st = '한국어만'
            c[st] += 1
            row = [place, e['id'] if e else '', '%s@%04x' % (rname(krid), k['off']) if k else rname(krid),
                   (e['spk'] or '') if e else '', (k['spk'] or '') if k else '', e['jp'] if e else '', k['text'] if k else '',
                   (e['en'] or '') if e else '', round(s, 1) if s is not None else '', st, (e['note'] or '') if e else '']
            ws.append(row)
            if st != '정상':
                for cell in ws[ws.max_row]: cell.fill = fills[st]
                sus.append(row)
        pair = c['정상'] + c['점수 낮음']
        summ.append([rname(krid), ', '.join(dict.fromkeys(k[1] for k in keys)), ', '.join(k[2] for k in keys),
                     len(rows), len(K), pair, c['일본어만'], c['한국어만'], c['점수 낮음'], round(100 * c['정상'] / max(len(rows), 1))])
        tot.update(c); tot['jp'] += len(rows); tot['kr'] += len(K)
    for g in nomatch:
        for e in g['rows']:
            sus.append([e['sheet'], e['id'], '', e['spk'] or '', '', e['jp'], '', e['en'] or '', '', '대응 레코드 없음', e['note'] or ''])
        summ.append(['없음', g['rows'][0]['sheet'], '', len(g['rows']), 0, 0, len(g['rows']), 0, 0, 0])
        tot['jp'] += len(g['rows']); tot['일본어만'] += len(g['rows'])
    unused = [k for k in KR if k not in byk and len(KR[k]) >= 3]
    for ws in sheets.values():
        for col, w in zip('ABCDEFGHIJK', [16, 15, 13, 14, 12, 50, 50, 50, 6, 9, 30]):
            ws.column_dimensions[col].width = w
        for row in ws.iter_rows(min_row=2):
            for cell in row: cell.alignment = wrap
        ws.freeze_panes = 'A2'; ws.auto_filter.ref = ws.dimensions
    sw = wb.create_sheet('의심')
    sw.append(head)
    for r in sus: sw.append(r)
    for col, w in zip('ABCDEFGHIJK', [16, 15, 13, 14, 12, 50, 50, 50, 6, 9, 30]): sw.column_dimensions[col].width = w
    for row in sw.iter_rows(min_row=2):
        for cell in row: cell.alignment = wrap
    sw.freeze_panes = 'A2'; sw.auto_filter.ref = sw.dimensions
    uw = wb.create_sheet('일본어 시트에 없는 레코드')
    uw.append(['한국어 위치', '화자(한)', '한국어'])
    for k in sorted(unused):
        for e in KR[k]: uw.append(['%s@%04x' % (rname(k), e['off']), e['spk'] or '', e['text']])
    for col, w in zip('ABC', [14, 12, 70]): uw.column_dimensions[col].width = w
    for row in uw.iter_rows(min_row=2):
        for cell in row: cell.alignment = wrap
    uw.freeze_panes = 'A2'
    for ws in wb.worksheets:
        for cell in ws[1]: cell.font = Font(bold=True)
    summ.freeze_panes = 'A2'; summ.auto_filter.ref = summ.dimensions
    for col, w in zip('ABCDEFGHIJ', [12, 30, 20, 8, 8, 8, 8, 8, 8, 8]): summ.column_dimensions[col].width = w
    path = os.path.join(out, '구4_일한대조.xlsx')
    wb.save(path)
    print('\n일본어 %d줄 / 한국어 %d줄: 정상 %d, 점수 낮음 %d, 일본어만 %d, 한국어만 %d' % (
        tot['jp'], tot['kr'], tot['정상'], tot['점수 낮음'], tot['일본어만'], tot['한국어만']))
    print('일본어 시트에 없는 한국어 레코드(대사 3줄 이상):', ' '.join('%s(%d)' % (rname(k), len(KR[k])) for k in sorted(unused)))
    print('저장:', path)


if __name__ == '__main__':
    main(*sys.argv[1:])
