"""한 번만: Lantern 문구 표 ja/ui.tsv 를 옛 조각 번역(ja/_pieces.tsv)에서 만든다.

  python ui_migrate.py <lua 폴더>
"""
import sys, os, re
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lang_common as C
import ui_extract as U


def main():
    P = {r['ko']: r['text'] for r in C.read_tsv(os.path.join(HERE, 'ja', '_pieces.tsv'))}
    old = {r['id']: r for r in C.read_tsv(os.path.join(HERE, 'ja', 'ui.tsv'))}
    lits = []
    d = sys.argv[1]
    for f in sorted(os.listdir(d)):
        if f.endswith('.lua'): lits += U.scan(os.path.join(d, f))[0]
    rows = []; seen = set(); miss = 0
    for v, f, ln in lits:
        k = U.ui_show(v)
        if k in seen: continue
        seen.add(k)
        r = old.get('ui:' + k)
        t = r['text'] if r and r.get('text') else ''
        if not t:
            body = k.strip(' ')
            lead, trail = k[:len(k) - len(k.lstrip(' '))], k[len(k.rstrip(' ')):]
            t = P.get(k) or (P.get(body) and lead + P[body] + trail) or ''
            if not t and '^' in k:
                b2 = k.replace('^', '')
                t = P.get(b2) or P.get(b2.strip(' ')) or ''
        if not t: miss += 1
        rows.append(dict(id='ui:' + k, ko=k, text=t, note='%s:%d' % (f, ln)))
    C.write_tsv(os.path.join(HERE, 'ja', 'ui.tsv'), ['id', 'ko', 'text', 'note'], rows)
    print('ui %d, 번역 없음 %d' % (len(rows), miss))


if __name__ == '__main__':
    main()
