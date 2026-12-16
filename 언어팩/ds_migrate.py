"""한 번만: 프로그램 문자열(ds)·지명·몬스터 이름·의뢰 글 표 ja/ds.tsv, place.tsv, monster.tsv, job.tsv 를 옛 조각 번역(ja/_pieces.tsv)에서 만든다.

  python ds_migrate.py <설치 글 목록.tsv> <원본 글 목록.tsv>
"""
import sys, os
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lang_common as C

# 조각에 없던 글
NEW = {'드라이브': 'ドライブ', '로제': 'ロゼ', '알선소직원': '斡旋係', 'ＧＡＭＥ  ＯＶＥＲ': 'ＧＡＭＥ  ＯＶＥＲ', '수    동': '手    動'}
# 글자처럼 읽히지만 표의 숫자 바이트인 것(주소)
DATA = {0x1adf, 0x1ae7, 0x1aef, 0x1af7, 0x1aff, 0x2d08, 0x2d24, 0x308e, 0x1b07, 0x1b0f, 0x1b17, 0x1b1f, 0x1b27, 0x1b2f, 0x1b37, 0x1e9e, 0x256f, 0x2577, 0x25ad, 0x25c3,
        0x28ad, 0x28b3, 0x2ad5, 0x2cf8, 0x2d07, 0x308c, 0x3473, 0x348b, 0x34a5, 0x34bc, 0x34d8, 0x34e8, 0x3504,
        0x3570, 0x3580, 0x3b9e, 0x3bbe, 0x3eef, 0x3ef3, 0x4076, 0x407e, 0x4097, 0x40a8}


def main():
    P = {r['ko']: r['text'] for r in C.read_tsv(os.path.join(HERE, 'ja', '_pieces.tsv'))}
    import re
    def compose(raw):
        """제어 바이트로 나눈 조각마다 옛 번역, 하나라도 없으면 ''."""
        out = []
        for part in re.split(rb'([\x00-\x1f])', raw):
            if not part: continue
            if len(part) == 1 and part[0] < 0x20: out.append(C.ko_text(part)); continue
            k = C.ko_text(part)
            if not C.has_korean(part): out.append(k); continue
            lead = k[:len(k) - len(k.lstrip(' '))]; trail = k[len(k.rstrip(' ')):]
            t = P.get(k) or P.get(k.strip(' '))
            if not t: return ''
            out.append(lead + t + trail if not P.get(k) else t)
        return ''.join(out)
    rows = []; miss = []; tables = {'P': [], 'M': [], 'J': []}
    ins, van = C.read_dump(sys.argv[1]), C.read_dump(sys.argv[2])
    seen = set()
    for s, i in C.resolve(ins, van) + C.resolve(van, van):
        if i in seen: continue
        seen.add(i)
        if s.kind in tables and C.has_korean(s.raw):
            ko = C.ko_text(s.raw)
            t = compose(s.raw)
            if not t: miss.append(ko)
            tables[s.kind].append(dict(id=i, ko=ko, text=t, note=''))
        if s.kind != 'D': continue
        ko = C.ko_text(s.raw)
        if s.off in DATA: t = '='
        else: t = P.get(ko) or P.get(ko.lstrip('^(')) or NEW.get(ko, '')
        if not t: miss.append(ko)
        rows.append(dict(id=i, ko=ko, text=t, note=''))
    C.write_tsv(os.path.join(HERE, 'ja', 'ds.tsv'), ['id', 'ko', 'text', 'note'], rows)
    for k, name in (('P', 'place'), ('M', 'monster'), ('J', 'job')):
        C.write_tsv(os.path.join(HERE, 'ja', name + '.tsv'), ['id', 'ko', 'text', 'note'], tables[k])
        print('%s %d' % (name, len(tables[k])))
    print('ds %d, 번역 없음 %d %s' % (len(rows), len(miss), miss))


if __name__ == '__main__':
    main()
