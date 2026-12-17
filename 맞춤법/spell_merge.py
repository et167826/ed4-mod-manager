"""맞춤법 검사 결과(임시\\spell\\*_결과.tsv) 합치기 + 기계 검사 + 호칭 띄어쓰기.
사용: python -X utf8 spell_merge.py <spell 폴더> <names.txt> <출력 tsv>
- 원래 대사가 추출본과 같은지, 특수 코드·^·쪽 수가 그대로인지, 줄 56바이트·쪽 3줄(원래 4줄이면 4) 이하인지
- 추가_고침.tsv(있으면): 위치(* = 전부)·찾을 글·바꿀 글·종류, 묶음 사이 기준 맞추기와 원문 대조 결과
- 고친 대사(없으면 원래 대사)에 이름 뒤 호칭 띄어쓰기를 적용(예외 표의 '그대로' 는 뺌)
출력 열: 위치, 종류, 고친 곳, 원래 대사, 고친 대사, 메모, 검사"""
import sys, os, re, csv, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from honorific import H, JOSA, NOUN

folder, namef, out = sys.argv[1:4]
names = sorted({l.strip() for l in open(namef, encoding='utf-8') if l.strip()}, key=len, reverse=True)
pat = re.compile('(?<![가-힣])(%s)(%s)' % ('|'.join(names), '|'.join(H)))
KEEP = {('영', '양'), ('루티스', '군.')}

def rd(p):
    return list(csv.reader(open(p, encoding='utf-8-sig'), delimiter='\t', quoting=csv.QUOTE_NONE))

src = {}
for p in glob.glob(os.path.join(folder, '[A-J].tsv')):
    for r in rd(p)[1:]:
        src[r[0]] = r[2]

def honor(x):
    def f(m):
        name, h = m.group(1), m.group(2)
        after = x[m.end():m.end() + 1]
        if (name, h) in KEEP or (name, h + after) in KEEP: return m.group(0)
        if h == '군' and after in ('', '.') and name == '루티스': return m.group(0)
        s = name + ' ' + h
        if after in NOUN: s += ' '
        return s
    return pat.sub(f, x)

extra = []
ep = os.path.join(folder, '추가_고침.tsv')
if os.path.exists(ep):
    extra = [r for r in rd(ep)[1:] if len(r) >= 4]

def apply_extra(loc, x, kind, fix):
    for el, a, b, k in extra:
        if el not in ('*', loc) or a not in x: continue
        x = x.replace(a, b)
        if el == loc: kind = ','.join(t for t in kind.split(',') if t and t != '보류')
        kind = ','.join(dict.fromkeys(filter(None, kind.split(',') + [k])))
        fix = '; '.join(filter(None, [fix, a + ' → ' + b]))
    return x, kind, fix

def w(s): return len(re.sub(r'\{[0-9a-f ]+\}|\^', '', s).encode('cp949'))
CODE = r'\{[0-9a-f ]+\}|\^'
rows = {}
for p in sorted(glob.glob(os.path.join(folder, '*_결과.tsv'))):
    for r in rd(p)[1:]:
        if len(r) < 5: r += [''] * (5 - len(r))
        rows[r[0]] = r[:5]
res = []
for loc, o in src.items():
    r = rows.get(loc)
    new = r[2] if r and r[2] else o
    kind = r[4].replace(' ', '') if r else ''
    fix = r[3] if r else ''
    new, kind, fix = apply_extra(loc, new, kind, fix)
    hn = honor(new)
    if hn != new:
        kind = ','.join(filter(None, [kind, '호칭'])); fix = '; '.join(filter(None, [fix, '호칭 띄움']))
    if not kind and hn == o: continue
    bad = []
    if r and r[1] != o: bad.append('원래 대사 다름')
    if hn != o:
        if re.findall(CODE, o) != re.findall(CODE, hn): bad.append('특수 코드')
        po, pn = o.split(' // '), hn.split(' // ')
        if len(po) != len(pn): bad.append('쪽 수')
        for a, b in zip(po, pn):
            if len(b.split(' / ')) > max(3, len(a.split(' / '))): bad.append('줄 수')
            if any(w(x) > 56 for x in b.split(' / ')): bad.append('줄 폭')
    if kind == '보류': hn = ''
    res.append([loc, kind, fix, o, hn if hn != o else '', '', ','.join(bad)])
def key(r):
    a, b = r[0].split('@'); return (a[0], int(a[2:]), int(b, 16))
res.sort(key=key)
with open(out, 'w', encoding='utf-8-sig') as f:
    f.write('위치\t종류\t고친 곳\t원래 대사\t고친 대사\t메모\t검사\n')
    for r in res: f.write('\t'.join(r) + '\n')
from collections import Counter
print('행', len(res), '고침', sum(1 for r in res if r[4]), '검사 걸림', Counter(r[6] for r in res if r[6]))
print(Counter(k for r in res for k in r[1].split(',') if k))
