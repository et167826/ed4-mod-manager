"""맞춤법 수정 표(후보_전체.tsv) -> Lantern 용 spelling.bin.
사용: python -X utf8 spell_pack.py <후보_전체.tsv> <바닐라 폴더> <출력 spelling.bin>
- 열쇠는 원래 대사 바이트 그대로(같은 대사가 여러 곳에 있으면 모두 고침). 모드가 바꾼 대사는 바이트가 달라 저절로 빠짐.
- 형식: 'SPL1', 그 뒤 항목마다 u16 길이 + 원래 바이트, u16 길이 + 고친 바이트 (lua/lang.lua 가 읽음)
- 원래 대사가 바닐라 텍스트 명령(0f..00)에 실제로 있는지, 고친 대사의 줄 폭(56)·쪽 수를 검사"""
import sys, os, re, csv, struct
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ed4lib import parse_archive, decomp_record
from mistrans_locate import show

def texts(d):
    """레코드 안 텍스트 명령 0f..00 (spell_extract.py 와 같은 기준)"""
    p = 0
    while True:
        s = d.find(b'\x0f', p)
        if s < 0: return
        e = d.find(b'\0', s + 1)
        if e < 0: return
        t = d[s + 1:e]; p = s + 1
        if len(t) < 2 or b'\x0f' in t: continue
        yield s, t; p = e

def recs(folder, f):
    out = []
    p = os.path.join(folder, 'DATA_%s.DAT' % f)
    if not os.path.exists(p): return out
    for r in parse_archive(p):
        try: out.append(bytes(decomp_record(r)))
        except Exception: out.append(b'')
    return out

TOK = re.compile(r' // | / |\{([0-9a-f]{2})\}')

def enc(s):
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

def main(table, van, out):
    vanilla = set()
    for f in 'ABCDEFGHIJ':
        for d in recs(van, f):
            for _, t in texts(d): vanilla.add(t)
    rows = list(csv.reader(open(table, encoding='utf-8-sig'), delimiter='\t', quoting=csv.QUOTE_NONE))[1:]
    pairs, bad = {}, []
    for r in rows:
        loc, o, n = r[0], r[3], r[4]
        if not n: continue
        ob, nb = enc(o), enc(n)
        if show(ob) != o: bad.append((loc, '원래 대사 되돌리기 다름'))
        if ob not in vanilla: bad.append((loc, '바닐라에 없는 대사'))
        if width(nb) > 56: bad.append((loc, '줄 폭 %d' % width(nb)))
        if ob.count(b'\x02') != nb.count(b'\x02'): bad.append((loc, '쪽 수'))
        if ob in pairs and pairs[ob] != nb: bad.append((loc, '같은 대사에 다른 고침'))
        pairs[ob] = nb
    for b in bad: print('검사', *b)
    if bad: sys.exit(1)
    with open(out, 'wb') as f:
        f.write(b'SPL1')
        for ob, nb in pairs.items():
            f.write(struct.pack('<H', len(ob)) + ob + struct.pack('<H', len(nb)) + nb)
    print('항목', len(pairs), '->', out)

if __name__ == '__main__':
    main(*sys.argv[1:4])
