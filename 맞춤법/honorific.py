"""이름 뒤 호칭 띄어쓰기 후보: 모든 장면 대사에서 「이름+호칭」(어빈씨, 레뮤라스공 …)을 찾아 「이름 호칭」 안을 만든다.
사용: python -X utf8 honorific.py <바닐라 폴더> <names.txt> <출력 폴더>
출력: 호칭_자동.tsv(바로 고칠 것), 호칭_예외.tsv(사람이 볼 것)
예외 = 한 글자 이름, 모음으로 끝나는 이름 뒤 말끝 「군」(감탄 어미일 수 있음), 호칭 뒤에 조사 아닌 글자가 이어짐."""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ed4lib import parse_archive, decomp_record
from mistrans_locate import show

H = sorted('공작 백작 형님 씨 군 양 공 경 아저씨 아줌마 아주머니 언니 오빠 누나 형 할아버지 할머니 선생 선생님 부인 왕자 공주 사제 박사 교수 원장 촌장 대장 일행 아가씨 어르신 도사 녀석 님들'.split(), key=len, reverse=True)
JOSA = '은는이가을를의에와과도만께요야여랑로으입인일라란들네까뿐지죠시군나한께'
NOUN = {'댁': '댁', '집': '집', '아': '아'}   # 호칭 뒤에 붙은 낱말 -> 그 앞도 띄움 (에딘씨댁 -> 에딘 씨 댁, 어빈군아냐 -> 어빈 군 아냐)

def texts(folder):
    for f in 'ABCDEFGJ':
        for i, r in enumerate(parse_archive(os.path.join(folder, 'DATA_%s.DAT' % f))):
            try: d = bytes(decomp_record(r))
            except Exception: continue
            p = 0
            while True:
                s = d.find(b'\x0f', p)
                if s < 0: break
                e = d.find(b'\0', s + 1)
                if e < 0: break
                t = d[s + 1:e]; p = s + 1
                try: x = show(t)
                except Exception: continue
                if re.search('[가-힣]', x): yield '%s#%d@%x' % (f, i, s), x; p = e

def final(ch):
    return (ord(ch) - 0xac00) % 28 if '가' <= ch <= '힣' else 0

def main():
    van, namef, out = sys.argv[1:4]
    names = sorted({l.strip() for l in open(namef, encoding='utf-8') if l.strip()}, key=len, reverse=True)
    pat = re.compile('(?<![가-힣])(%s)(%s)' % ('|'.join(names), '|'.join(H)))
    seen = {}
    for loc, x in texts(van):
        seen.setdefault(x, []).append(loc)
    auto, exc = [], []
    for x, locs in seen.items():
        for m in pat.finditer(x):
            name, h = m.group(1), m.group(2)
            after = x[m.end():m.end() + 1]
            why = []
            if len(name) == 1: why.append('한 글자 이름')
            if h == '군' and final(name[-1]) == 0 and (after == '' or after in '.!?·, /'): why.append('말끝 「-군」일 수 있음')
            if after and '가' <= after <= '힣' and after not in JOSA: why.append('호칭 뒤에 글자가 이어짐')
            fix = name + ' ' + h
            if after in NOUN and '호칭 뒤에 글자가 이어짐' in why:
                fix += ' '; why = [w for w in why if w != '호칭 뒤에 글자가 이어짐'] + ['뒤 낱말도 띄움']
            if name == '영' and h == '양': why.append('「영양」 = 낱말일 수 있음')
            ctx = x[max(0, m.start() - 20):m.end() + 20]
            row = [locs[0], ' '.join(locs[1:]), m.group(0) + (after if fix.endswith(' ') else ''), fix + (after if fix.endswith(' ') else ''), ctx, '; '.join(why)]
            (exc if why else auto).append(row)
    for fn, rows, head in (('호칭_자동.tsv', auto, ''), ('호칭_예외.tsv', exc, '\t판단(띄움/그대로)')):
        with open(os.path.join(out, fn), 'w', encoding='utf-8-sig') as o:
            o.write('위치\t같은 대사\t원래\t띄운 안\t앞뒤\t왜 예외' + head + '\n')
            for r in rows: o.write('\t'.join(r) + ('\t' if head else '') + '\n')
    print('자동', len(auto), '예외', len(exc))


if __name__ == '__main__':
    main()
