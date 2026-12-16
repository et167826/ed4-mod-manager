"""한 번만 쓰는 옮기기: 예전 일본어 팩(일본어팩\\make_pack.py, 한국어 문장을 열쇠로 한 표)의 일본어를
글 번호 표(언어팩\\ja\\script.tsv·names.tsv)로 옮긴다.

엔진 글 목록(--strings-dump) 두 개 — 원본 DAT 만, 그리고 설치된 묶음(원본+모드) — 의 글마다 번호를 정하고
(lang_common.resolve), 예전 팩에서 그 한국어로 정확히 찾은 일본어를 그 번호의 줄로 적는다.
찾지 못한 글은 빈 줄로 남긴다(빠짐 목록에 나옴).

  python migrate_ja.py <원본 글 목록.tsv> <설치 글 목록.tsv>
"""
import sys, os, struct, tempfile
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), '일본어팩')); sys.path.insert(0, os.path.dirname(HERE))
import lang_common as C
import make_pack as MP


BLOBS = {}


def old_pack():
    out = tempfile.mkdtemp(prefix='ja_old_')
    sys.argv = ['make_pack', '--out', out]
    MP.main()
    rev = {code: ch for ch, code in MP.CODES.map.items()}
    t = open(os.path.join(out, 'text.bin'), 'rb').read()
    T = {1: {}, 2: {}, 3: {}, 4: {}}
    pos = 4
    while pos < len(t):
        kind, n = struct.unpack_from('<BH', t, pos); k = t[pos + 3:pos + 3 + n]; pos += 3 + n
        n2, = struct.unpack_from('<H', t, pos); v = t[pos + 2:pos + 2 + n2]; pos += 2 + n2
        if kind in T: T[kind][k] = v
        elif kind == 5: BLOBS[k.decode()] = v

    def text(v):
        out = []; i = 0
        while i < len(v):
            b = v[i]
            if 0x81 <= b <= 0x9f and i + 1 < len(v):
                out.append(rev.get(b << 8 | v[i + 1], '?')); i += 2
            elif b < 0x20: out.append(C.NAMES.get(b, '{x%02x}' % b)); i += 1
            else: out.append(chr(b)); i += 1
        return ''.join(out)
    return T, text


def main():
    van = C.read_dump(sys.argv[1]); ins = C.read_dump(sys.argv[2])
    T, text = old_pack()
    rows = {}                      # id -> row

    def find(s):
        if s.kind == 'T' and s.op in ('0f', '3b'):
            return T[1].get(s.rec.encode() + b'\0' + s.raw) or T[2].get(s.raw) or T[3].get(MP.core(s.raw))
        if s.kind == 'N':
            return T[4].get(s.scene.encode() + b'\0' + s.raw) or T[3].get(MP.core(s.raw))
        return T[3].get(MP.core(s.raw))
    for dump in (van, ins):
        for s, i in C.resolve(dump, van):
            if not C.has_korean(s.raw): continue
            r = rows.get(i)
            v = find(s)
            if r is None or (not r['text'] and v):
                rows[i] = dict(id=i, ko=C.ko_text(s.raw), text=text(v) if v else '', note='')
    # 이름은 같은 한국어 이름이면 같은 일본어(다른 장면에서 찾은 것)로 채운다
    known = {}
    for r in rows.values():
        if (':n' in r['id'] or '.n' in r['id']) and r['text']: known.setdefault(r['ko'], r['text'])
    for r in rows.values():
        if (':n' in r['id'] or '.n' in r['id']) and not r['text'] and r['ko'] in known:
            r['text'] = known[r['ko']]; r['note'] = '같은 이름'
    script = [r for r in rows.values() if '.n' not in r['id'] and ':n' not in r['id']]
    names = [r for r in rows.values() if r not in script]
    key = lambda r: r['id']
    os.makedirs(os.path.join(HERE, 'ja'), exist_ok=True)
    C.write_tsv(os.path.join(HERE, 'ja', 'script.tsv'), ['id', 'ko', 'text', 'note'], sorted(script, key=key))
    C.write_tsv(os.path.join(HERE, 'ja', 'names.tsv'), ['id', 'ko', 'text', 'note'], sorted(names, key=key))
    # 임시: 아직 번호가 없는 화면 문구(한국어 조각 → 일본어). 2·3단계에서 번호로 바뀌면 없앰.
    pieces = [dict(ko=C.ko_text(k), text=text(v)) for k, v in sorted(T[3].items())]
    C.write_tsv(os.path.join(HERE, 'ja', '_pieces.tsv'), ['ko', 'text'], pieces)
    # 오프닝·에필로그·크레디트: 줄마다 (2바이트 글자·반각 공백, 00 00 = 줄 끝, FF FF = 끝)
    blob_rows = []
    for name in ('opening', 'ending', 'credits'):
        v = BLOBS[name]; i = 0; ln = []; k = 0
        while i + 1 < len(v):
            if v[i] == 0xff and v[i + 1] == 0xff: break
            if v[i] == 0 and v[i + 1] == 0:
                blob_rows.append(dict(id='%s.%03d' % (name, k), text=''.join(ln))); ln = []; k += 1; i += 2; continue
            if v[i] == 0x20: ln.append(' '); i += 1; continue
            if v[i] == 0x20 and v[i + 1] == 0x20: ln.append('\u3000'); i += 2; continue
            ln.append(text(v[i:i + 2])); i += 2
    C.write_tsv(os.path.join(HERE, 'ja', 'story.tsv'), ['id', 'text'], blob_rows)
    hang = ''.join(text(BLOBS['hang'][i:i + 2]) for i in range(0, len(BLOBS['hang']), 2))
    open(os.path.join(HERE, 'ja', '_hang.txt'), 'w', encoding='utf-8').write(hang)
    print('조각', len(pieces), '이야기 줄', len(blob_rows))
    for nm, rs in (('script', script), ('names', names)):
        print(nm, len(rs), '빈 줄', sum(1 for r in rs if not r['text']))


if __name__ == '__main__':
    main()
