"""맞춤법 검사용 대사 목록: 바닐라 DATA_x 의 텍스트 명령(0f..00) 중 다른 모드(복원·오역 수정)가 바꾸지 않은 것.
사용: python -X utf8 spell_extract.py <바닐라 폴더> <모드 빌드 폴더> <파일 글자들 예 A> <출력.tsv>
출력 열: 위치(파일#레코드@오프셋), 같은 대사 다른 위치, 대사(줄 = ' / ', 쪽 = ' // ', 특수 코드 = {xx}), 최대 줄 폭"""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ed4lib import parse_archive, decomp_record
from mistrans_locate import show

def texts(d):
    p = 0
    while True:
        s = d.find(b'\x0f', p)
        if s < 0: return
        e = d.find(b'\0', s + 1)
        if e < 0: return
        t = d[s + 1:e]; p = s + 1
        if len(t) < 2 or b'\x0f' in t: continue
        try: x = re.sub(rb'[\x00-\x1f]', b' ', t).decode('cp949')
        except Exception: continue
        if not re.search('[가-힣]', x): continue
        yield s, t; p = e

def recs(folder, f):
    out = []
    for r in parse_archive(os.path.join(folder, 'DATA_%s.DAT' % f)):
        try: out.append(bytes(decomp_record(r)))
        except Exception: out.append(b'')
    return out

def width(t):
    return max(len(re.sub(rb'[\x00-\x1f]', b'', ln)) for ln in re.split(rb'[\x01-\x04]', t))

van, built, files, out = sys.argv[1:5]
modded = set()
for f in 'ABCDEFGJ':
    for d in recs(built, f):
        for s, t in texts(d): modded.add(t)
seen = {}; skipped = 0
for f in files:
    for i, d in enumerate(recs(van, f)):
        for s, t in texts(d):
            if t not in modded: skipped += 1; continue
            seen.setdefault(t, []).append('%s#%d@%x' % (f, i, s))
with open(out, 'w', encoding='utf-8-sig') as o:
    o.write('위치\t같은 대사\t대사\t최대 줄 폭\n')
    for t, locs in seen.items():
        o.write('%s\t%s\t%s\t%d\n' % (locs[0], ' '.join(locs[1:]), show(t), width(t)))
print('대사', len(seen), '다른 모드가 바꾼 것 제외', skipped)
