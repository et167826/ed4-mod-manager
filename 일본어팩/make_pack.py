#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lantern 일본어 팩 만들기 (lua/ja.lua 가 읽음).

출력 폴더(기본 임시\\lantern\\ja\\pack):
  glyphs.bin  글자 그림: (u16 BE 코드, 16행 × u16 BE) 반복. 코드는 Lantern 전용
              (앞 바이트 0x81~0x9F, 뒤 바이트 0x80~0xFE) — 게임 글꼴(KS X 1001)과 겹치지 않아
              한국어와 일본어가 한 화면에 섞여도 둘 다 그려진다.
  text.bin    'LJA1' + 항목 반복: u8 종류, u16 LE 길이+키, u16 LE 길이+값
                1 dlg  키 = 장면 tag .. "\\0" .. 한국어 원바이트 (op 0f 대사, op 3b 선택지)
                2 any  키 = 한국어 원바이트 (장면 상관없이, 같은 문장이 여러 곳에 있을 때)
                3 str  키 = 조각(제어 바이트로 자른 것, 앞뒤 공백·맨 앞 ^ 뗌) — 이름·메뉴·화면 문구
                4 npc  키 = 장면 tag .. "\\0" .. 이름표의 한국어 이름
                5 blob 키 = 이름(opening, ending, hang)
글자 그림은 이 PC 의 MS ゴシック(msgothic.ttc, 16px 비트맵)으로 그린다 — 배포 전에는 자유 글꼴로 바꿀 것.

입력: extract.py 와 같은 원본·모드 DAT, 팬 시트, 그리고 work 폴더의
  done_dialogue_*.tsv (모드 대사), ui_done.tsv (화면 문구), manual.tsv (그 밖에 손으로 옮긴 것: kr\\tja)
"""
import sys, os, re, struct, argparse, collections, unicodedata
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import ed4lib
import align_jp as A
import glossary as GL
import extract as X
sys.stdout.reconfigure(encoding='utf-8')

WORK = r'D:\영웅전설 관련\임시\lantern\ja\work'   # extract.py 결과·빠짐 목록
TRANS = os.path.join(HERE, '번역')                 # 손으로 옮긴 일본어 (done_dialogue_*, ui_done, manual*)
FONT = os.path.join(HERE, '글꼴', 'shnmk16.bdf')   # 東雲 16 도트 고딕 (JIS X 0208, 퍼블릭 도메인, LICENSE_shinonome.txt)

# ---------------------------------------------------------------- 표기 → 바이트
CTRL = [('{p}\n', 2), ('{p}', 2), ('\n', 1), ('{clear}', 3), ('{erase}', 4), ('{location}', 5), ('{item}', 6),
        ('{rose}', 7), ('{name}', 8), ('{c4}', 0x14), ('{c7}', 0x17), ('{c8}', 0x18)]


class Codes:
    def __init__(self): self.map = {}; self.next = (0x81, 0x80)

    def code(self, ch):
        c = self.map.get(ch)
        if c is None:
            lead, trail = self.next
            c = self.map[ch] = lead << 8 | trail
            trail += 1
            if trail > 0xfe: lead, trail = lead + 1, 0x80
            assert lead <= 0x9f, '글자 칸이 모자람'
            self.next = (lead, trail)
        return c


CODES = Codes()


def norm(s):
    s = s.replace('\r', '')
    # 반각 가타카나 → 전각, 물결표 통일
    s = ''.join(unicodedata.normalize('NFKC', ch) if '\uff61' <= ch <= '\uff9f' else ch for ch in s)
    return s.replace('\u301c', '\uff5e')


def encode(t):
    """일본어 표기 문자열 → Lantern 바이트(제어 코드 + 전용 2바이트 코드 + ASCII)."""
    t = norm(t)
    out = bytearray(); i = 0
    while i < len(t):
        for k, v in CTRL:
            if t.startswith(k, i): out.append(v); i += len(k); break
        else:
            m = re.match(r'\{x([0-9A-Fa-f]{2})\}', t[i:])
            if m: out.append(int(m.group(1), 16)); i += m.end(); continue
            ch = t[i]; i += 1
            if ch == '\\' and i < len(t) and t[i] == 'n': out.append(1); i += 1; continue
            if 0x20 <= ord(ch) < 0x7f: out.append(ord(ch)); continue
            c = CODES.code(ch); out += bytes((c >> 8, c & 0xff))
    return bytes(out)


def kr_bytes(t):
    """한국어 표기(ui_todo 형식: \\n, {xNN}) → cp949 바이트."""
    out = bytearray(); i = 0
    while i < len(t):
        m = re.match(r'\{x([0-9A-Fa-f]{2})\}', t[i:])
        if m: out.append(int(m.group(1), 16)); i += m.end(); continue
        if t.startswith('\\n', i): out.append(1); i += 2; continue
        if t.startswith('\\\\', i): out.append(0x5c); i += 2; continue
        out += t[i].encode('cp949'); i += 1
    return bytes(out)


def core(b):
    b = b.strip(b' ')
    if b.startswith(b'^'): b = b[1:]
    return b.strip(b' ')


# ---------------------------------------------------------------- 글자 그림
def read_bdf(path):
    """BDF (JIS X 0208 인코딩) → {JIS 코드: 16줄 비트 (u16, 왼쪽이 최상위 비트)}."""
    out, enc, bbx, rows = {}, None, None, None
    for line in open(path, encoding='latin-1'):
        w = line.split()
        if not w: continue
        if w[0] == 'ENCODING': enc = int(w[1])
        elif w[0] == 'BBX': bbx = [int(v) for v in w[1:5]]
        elif w[0] == 'BITMAP': rows = []
        elif w[0] == 'ENDCHAR':
            bw, bh, bx, by = bbx
            img = [0] * 16
            top = 14 - (bh + by)                    # FONT_ASCENT 14 기준
            for k, r in enumerate(rows):
                y = top + k
                if 0 <= y < 16:
                    v = int(r, 16) << (16 - 4 * len(r))   # 왼쪽 맞춤
                    img[y] = (v >> bx) & 0xffff
            out[enc] = img
            rows = None
        elif rows is not None: rows.append(w[0])
    return out


def jis_of(ch):
    """유니코드 글자 → JIS X 0208 코드 (EUC-JP, 안 되면 CP932 를 거쳐), 없으면 None."""
    ch = {'\u00b7': '\u30fb'}.get(ch, ch)          # 가운뎃점 · → ・
    for codec in ('euc_jp', 'cp932'):
        try: b = ch.encode(codec)
        except UnicodeEncodeError: continue
        if len(b) != 2: continue
        if codec == 'euc_jp': return (b[0] - 0x80) << 8 | (b[1] - 0x80)
        c1, c2 = b                                   # Shift_JIS → JIS
        c1 = (c1 - (0x70 if c1 < 0xa0 else 0xb0)) * 2
        if c2 >= 0x9f: c2 -= 0x7e
        else:
            c1 -= 1
            c2 -= 0x1f if c2 < 0x80 else 0x20
        return c1 << 8 | c2
    return None


def glyph_blob():
    bdf = read_bdf(FONT)
    out = bytearray()
    lost = []
    for ch, code in sorted(CODES.map.items(), key=lambda x: x[1]):
        img = [0] * 16
        if ch != '\u3000':
            j = jis_of(ch)
            if j in bdf: img = bdf[j]
            else: lost.append(ch)
        out += struct.pack('>H', code)
        for v in img: out += struct.pack('>H', v)
    if lost: print('  글꼴에 없는 글자 %d: %s' % (len(lost), ''.join(lost)))
    return bytes(out)


# ---------------------------------------------------------------- op 3b·58·15 (선택지·지명 표시·이름)
OPS = {'3b': 5, '58': 2, '15': 1}      # 문자열 앞 피연산자 바이트 수


def kr_op_strings(d, op):
    code = int(op, 16); skip = OPS[op]; out = []; i = 0
    while True:
        i = d.find(bytes((code,)), i)
        if i < 0: break
        j = i + skip
        e = d.find(b'\0', j)
        raw = d[j:e] if e > j else b''
        if e > j and A.kr_valid(raw) and (op != '3b' or b'\x01' in raw):
            out.append((i, raw)); i = e
        i += 1
    return out


def other_ops(vanilla):
    """일본어 시트의 op 3b/58/15 줄 ↔ 같은 레코드 한국어의 같은 op 문자열, 순서대로."""
    import openpyxl
    jp = collections.defaultdict(lambda: collections.defaultdict(list))   # rid -> op -> [(jp_off, jp)]
    for letter in 'ABCDEFGJ':
        wb = openpyxl.load_workbook(os.path.join(A.XL, 'DATA_%s.xlsx' % letter), read_only=True, data_only=True)
        for ws in wb.worksheets:
            if ws.title == 'CFG': continue
            rows = [r for r in ws.iter_rows(min_row=2, values_only=True) if r and r[0]]
            ids = [str(r[0]) for r in rows]
            recs = [X.ROWREC.get((letter, ws.title, i)) for i in ids]
            for k, r in enumerate(rows):
                m = re.search(r'_([0-9a-f]{4})_([0-9a-f]{2})$', ids[k])
                if not m or m.group(2) not in OPS or not r[1] or str(r[1]) == 'None': continue
                rid = None
                for dist in range(1, len(rows)):
                    for kk in (k - dist, k + dist):
                        if 0 <= kk < len(rows) and recs[kk] is not None and ids[kk].split('_')[0] == ids[k].split('_')[0]:
                            rid = recs[kk]; break
                    if rid is not None: break
                if rid is None: continue
                jp[rid][m.group(2)].append((int(m.group(1), 16), A.clean(r[1])))
    pairs = []
    for rid, ops in jp.items():
        d = vanilla.get(rid)
        if d is None: continue
        for op, rows in ops.items():
            rows.sort()
            kr = kr_op_strings(d, op)
            if len(kr) != len(rows):
                print('  %s op %s: 일본어 %d / 한국어 %d — 건너뜀' % (X.tag(rid), op, len(rows), len(kr)))
                continue
            for (off, raw), (_, j) in zip(kr, rows): pairs.append((rid, op, raw, j))
    return pairs


# ---------------------------------------------------------------- 표 읽기
def read_tsv(path):
    if not os.path.exists(path): return []
    rows = [l.rstrip('\n').split('\t') for l in open(path, encoding='utf-8-sig')]
    h = rows[0]
    return [dict(zip(h, r + [''] * (len(h) - len(r)))) for r in rows[1:] if any(r)]


def unesc(s): return s.replace('\\n', '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vanilla', default=X.ini_value('data_dir'))
    ap.add_argument('--mod', default=os.path.join(X.DEMO, (X.ini_value('mod') or '').replace('/', os.sep)))
    ap.add_argument('--out', default=r'D:\영웅전설 관련\임시\lantern\ja\pack')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    A.GAME = GL.GAME = a.vanilla
    E = []                                   # (종류, 키 바이트, 값 바이트)
    stat = collections.Counter()
    miss = []

    def put(kind, key, val_t):
        E.append((kind, key, encode(val_t))); stat[kind] += 1

    # 1) 바닐라 대사
    pairs = X.vanilla_pairs()
    anyc = collections.defaultdict(collections.Counter)
    for rid, k, e, st in pairs:
        if e is None or not e['jp']: continue
        put(1, X.tag(rid).encode() + b'\0' + k['raw'], e['jp'])
        anyc[k['raw']][e['jp']] += 1
    # 2) 모드 대사 (todo/done 의 tag+off → 모드 DAT 의 원바이트)
    done = {}
    for n in (1, 2):
        for r in read_tsv(os.path.join(TRANS, 'done_dialogue_%d.tsv' % n)):
            if r.get('ja'): done[(r['tag'], int(r['off'], 16))] = unesc(r['ja'])
    modrec = {}
    for letter in X.LET:
        md = X.records(a.mod, letter)
        if md: modrec[letter] = md
    for r in read_tsv(os.path.join(WORK, 'mod_dialogue.tsv')):
        letter, num = r['tag'].split('#'); off = int(r['off'], 16)
        d = modrec[letter][int(num)]
        raw = d[off + 1:d.index(b'\0', off + 1)]
        ja = unesc(r['바닐라jp']) if r['종류'] == '바닐라 문장' else done.get((r['tag'], off))
        if not ja: miss.append(('대사', r['tag'], r['off'], r['kr'])); continue
        put(1, r['tag'].encode() + b'\0' + raw, ja)
        anyc[raw][ja] += 1
    # 선택지(3b)는 대사처럼, 지명 표시(58)·이름(15)은 조각으로
    vrec = {}
    for fi, letter in enumerate(X.LET):
        for r, d in enumerate(X.records(a.vanilla, letter)):
            if d is not None: vrec[(fi << 12) | r] = d
    late_terms = []
    for rid, op, raw, j in other_ops(vrec):
        if op == '3b':
            put(1, X.tag(rid).encode() + b'\0' + raw, j); anyc[raw][j] += 1
        else:
            late_terms.append((raw, j))
    # 아이템 설명 등 DATA12 #10~12 (MISC 'Items desc 1~3')
    import openpyxl
    wb = openpyxl.load_workbook(os.path.join(A.XL, 'MISC.xlsx'), read_only=True, data_only=True)
    for k in (1, 2, 3):
        rows = []
        for r in wb['Items desc %d' % k].iter_rows(min_row=2, values_only=True):
            if not r or not r[0] or not r[1]: continue
            m = re.fullmatch(r'text_([0-9a-f]{4})_0f', str(r[0]))
            if m: rows.append(dict(id=r[0], off=int(m.group(1), 16), jp=A.clean(r[1]), spk=None))
        for folder in (a.mod, a.vanilla):
            p12 = os.path.join(folder, 'DATA12.DAT')
            if not os.path.exists(p12): continue
            d = ed4lib.decomp_record(ed4lib.parse_archive(p12)[9 + k])
            K = A.kr_texts(d)
            sc, path = A.align([A.feat_jp(e) for e in rows], [A.feat_kr(e) for e in K])
            for x, y, s_ in path:
                if x is None or y is None: continue
                put(1, ('DATA12#%d' % (9 + k)).encode() + b'\0' + K[y]['raw'], rows[x]['jp'])
                anyc[K[y]['raw']][rows[x]['jp']] += 1
    for raw, c in anyc.items():
        put(2, raw, c.most_common(1)[0][0])

    # 3) 용어: 파티·아이템·마법·소환·칭호·몬스터·지명·의뢰 (원본·모드 DATA11/12 둘 다 키로)
    J = GL.jp_misc()
    strs = {}

    def term(kr, jp):
        if not kr or not jp: return
        kb = core(kr.encode('cp949', 'replace'))
        if kb and kb not in strs: strs[kb] = jp
    tables = []
    for folder in (a.mod, a.vanilla):
        saved = GL.GAME
        try:
            if all(os.path.exists(os.path.join(folder, f)) for f in ('DATA11.DAT', 'DATA12.DAT')):
                GL.GAME = folder; tables.append(GL.kr_tables())
        finally: GL.GAME = saved
    for T in tables:
        for r in J['Names']:
            k = int(r[0].split('_')[1])
            if k < 13: term(T['파티'][k], r[1])
        for r in J['Items']:
            k = int(r[0].split('_')[1])
            if r[1] and not r[1].startswith('ITEM') and not r[1].startswith('---') and k < len(T['아이템']): term(T['아이템'][k], r[1])
        for r in J['SkillMagic']:
            k = int(r[0].split('_')[1])
            if k < len(T['마법']): term(T['마법'][k], r[1])
        for r in J['Summons']:
            k = int(r[0].split('_')[1])
            if k < len(T['소환']): term(T['소환'][k], r[1])
        for i, r in enumerate(J['Ranks']):
            if i < len(T['칭호']): term(T['칭호'][i], r[1])
        for r in J['Monsters']:
            k = int(r[0].split('_')[1])
            if k < len(T['몬스터']): term(T['몬스터'][k], r[1])
        for r in J['Locations']:
            k = int(r[0].split('_')[1]) - 1
            if 0 <= k < len(T['지명']): term(T['지명'][k], r[1])
        for r in J['Quests']:
            mm = re.fullmatch(r'(req|title|desc)_(\d+)', r[0] or '')
            if not mm or not r[1]: continue
            q = T['의뢰'].get(int(mm.group(2)))
            if not q: continue
            kr = q[['req', 'title', 'desc'].index(mm.group(1))]
            if mm.group(1) != 'desc': term(kr, r[1]); continue
            kl = [x for x in kr.split('\n')]; jl = r[1].split('\n')
            if len(kl) == len(jl):
                for x, y in zip(kl, jl): term(x, y)
            else:
                term(kl[0], r[1])
                for x in kl[1:]: term(x, '')
    # 장면 이름표(NPC)
    KRrec = {}
    for fi, letter in enumerate(X.LET):
        for r, d in enumerate(X.records(a.vanilla, letter)):
            if d is not None: KRrec['%s#%d' % (letter, r)] = A.kr_names(d)
    npcs = collections.defaultdict(collections.Counter)
    for c, i, jp, en, kr in GL.npc_names(KRrec):
        if not jp or not kr: continue
        rec = i.split(' ')[-1]
        put(4, rec.encode() + b'\0' + kr.encode('cp949', 'replace'), jp)
        npcs[kr][jp] += 1
    for kr, c in npcs.items(): term(kr, c.most_common(1)[0][0])
    for raw, j in late_terms:
        kb = core(raw)
        if kb and kb not in strs: strs[kb] = j

    # 4) 화면 문구, 손 번역
    for r in read_tsv(os.path.join(TRANS, 'ui_done.tsv')):
        if r.get('ja') and r['ja'] != '-':
            kb = core(kr_bytes(r['kr']))
            if kb: strs[kb] = unesc(r['ja'])
    for r in read_tsv(os.path.join(TRANS, 'manual.tsv')) + read_tsv(os.path.join(TRANS, 'manual_me.tsv')):
        if r.get('ja'):
            kb = core(kr_bytes(r['kr']))
            if kb: strs[kb] = unesc(r['ja'])
    for kb, jp in strs.items(): put(3, kb, jp)

    # 5) 오프닝·에필로그·크레디트 (DATA_H#0 / DATA_I#0 프로그램이 그리는 글: 줄마다 2바이트 글자와
    #    반각 공백, 00 00 = 줄 끝, FF FF = 끝). 한 줄 칸 수를 넘으면 원래 프로그램이 어긋나므로 자른다.
    def story(lines, cells2):
        out = bytearray()
        for ln in lines:
            ln = norm(ln).rstrip('\u3000 ')
            b = bytearray(); w = 0
            for ch in ln:
                if ch == '\u3000': cw, enc = 2, b'  '
                elif ch == ' ': cw, enc = 1, b' '
                else:
                    c = CODES.code(ch); cw, enc = 2, bytes((c >> 8, c & 0xff))
                if w + cw > cells2: break
                b += enc; w += cw
            out += b + b'\0\0'
        return bytes(out + b'\xff\xff')
    wbo = openpyxl.load_workbook(os.path.join(A.XL, 'OPENING.xlsx'), read_only=True, data_only=True)
    op = [A.clean(r[1]) for r in wbo['Opening'].iter_rows(min_row=2, values_only=True) if r and r[0] and str(r[0]).startswith('op_')]
    lines = []
    for t in op:
        pg = (t or '').split('\n')[:5]; lines += pg + [''] * (5 - len(pg))
    E.append((5, b'opening', story(lines, 60)))
    wbe = openpyxl.load_workbook(os.path.join(A.XL, 'ENDING.xlsx'), read_only=True, data_only=True)
    ep = [A.clean(r[1]) for r in wbe['Ending'].iter_rows(min_row=2, values_only=True) if r and r[0] and str(r[0]).startswith('end_')]
    lines = []
    for t in ep:
        pg = (t or '').split('\n')[:5]; lines += pg + [''] * (5 - len(pg))
    E.append((5, b'ending', story(lines, 56)))
    cr = [A.clean(r[1]) for r in wbe['Credits'].iter_rows(min_row=2, values_only=True) if r and r[0] and str(r[0]).startswith('credits_')]
    lines = []
    for k, t in enumerate(cr):
        if k: lines += ['', '']
        lines += (t or '').split('\n')
    E.append((5, b'credits', story(lines, 36)))

    # 6) 줄 끝에 매달 수 있는 닫는 문장부호
    hang = bytearray()
    for ch in '、。，．・：；？！゛゜ヽヾゝゞ々ー’”）〕］｝〉》」』】…‥':
        c = CODES.code(ch); hang += bytes((c >> 8, c & 0xff))
    E.append((5, b'hang', bytes(hang)))

    with open(os.path.join(a.out, 'text.bin'), 'wb') as f:
        f.write(b'LJA1')
        for kind, k, v in E:
            f.write(struct.pack('<BH', kind, len(k)) + k + struct.pack('<H', len(v)) + v)
    g = glyph_blob()
    open(os.path.join(a.out, 'glyphs.bin'), 'wb').write(g)
    with open(os.path.join(WORK, 'pack_missing.tsv'), 'w', encoding='utf-8') as f:
        f.write('종류\ttag\toff\tkr\n')
        for m in miss: f.write('\t'.join(m) + '\n')
    print('항목', dict(stat), '글자', len(CODES.map), '빠짐', len(miss))
    print('출력:', a.out)


if __name__ == '__main__':
    main()
