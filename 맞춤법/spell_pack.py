"""맞춤법 수정 표(후보_전체.tsv) -> 원본 글 키 표(모드\\구4\\맞춤법_수정\\맞춤법_표.tsv: id, ko, text).
사용: python -X utf8 spell_pack.py <후보_전체.tsv> <추출 폴더(A.tsv~J.tsv, 같은 대사 칸)> <출력 맞춤법_표.tsv>
- id = 원본 글 키(레코드@오프셋, 언어팩 lang_common.text_id 와 같음). 같은 대사가 여러 자리에 있으면 자리마다 한 줄.
- 원래 대사가 원본 글 목록(언어팩\\원본_글목록.tsv)의 그 자리 글과 같은지, 고친 대사의 줄 폭(56)·쪽 수를 검사.
- 이 표는 lantern_merge.py 가 오역 수정과 합쳐 Lantern 모드 lantern-korean-fix 의 lang\\ko_fix.tsv 로 만든다."""
import sys, os, re, csv
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), '언어팩'))
import lang_common as C

TOK = re.compile(r' // | / |\{([0-9a-f]{2})\}')

def enc(s):
    """후보 표 표기(줄 ' / ', 쪽 ' // ', 코드 {xx}) -> 바이트"""
    out = bytearray(); p = 0
    for m in TOK.finditer(s):
        out += s[p:m.start()].encode('cp949')
        t = m.group(0)
        out += b'\x02' if t == ' // ' else b'\x01' if t == ' / ' else bytes([int(m.group(1), 16)])
        p = m.end()
    out += s[p:].encode('cp949')
    return bytes(out)

def width(b):
    return max(len(re.sub(rb'[\x00-\x1f^]', b'', ln)) for ln in re.split(rb'[\x01-\x04]', b))

def tid(loc):
    rec, off = loc.split('@')
    return '%s@%04x' % (rec, int(off, 16))

def rd(p):
    return list(csv.reader(open(p, encoding='utf-8-sig'), delimiter='\t', quoting=csv.QUOTE_NONE))

def main(table, folder, out):
    vanilla = {C.text_id(s): s.raw for s in C.read_dump(os.path.join(os.path.dirname(HERE), '언어팩', '원본_글목록.tsv'))
               if s.kind == 'T'}
    same = {}
    for f in 'ABCDEFGHIJ':
        p = os.path.join(folder, f + '.tsv')
        if os.path.exists(p):
            for r in rd(p)[1:]: same[r[0]] = [x for x in r[1].split(' ') if x]
    rows, bad = [], []
    for r in rd(table)[1:]:
        loc, o, n = r[0], r[3], r[4]
        if not n: continue
        ob, nb = enc(o), enc(n)
        if width(nb) > 56: bad.append((loc, '줄 폭 %d' % width(nb)))
        if ob.count(b'\x02') != nb.count(b'\x02'): bad.append((loc, '쪽 수'))
        for l in [loc] + same.get(loc, []):
            k = tid(l)
            if vanilla.get(k) != ob: bad.append((l, '원본 글 목록의 그 자리 글과 다름')); continue
            rows.append(dict(id=k, ko=C.ko_text(ob), text=C.ko_text(nb)))
    for b in bad: print('검사', *b)
    if bad: sys.exit(1)
    C.write_tsv(out, ['id', 'ko', 'text'], rows)
    print('줄', len(rows), '->', out)

if __name__ == '__main__':
    main(*sys.argv[1:4])
