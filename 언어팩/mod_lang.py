"""모드의 언어 표 맞추기: 모드가 넣거나 바꾼 한국어 글마다 키를 정해 <모드>\\lang\\ko.tsv 에 적는다.

  python mod_lang.py <모드 폴더> <모드만 설치한 글 목록.tsv> [--seed <lang>]

글 목록은 모드 하나만 빌드한 DAT 로 lantern --strings-dump 해서 만든다:
  python ed4mm.py build <원본 DAT 폴더> <출력> <모드 폴더>
  lantern --headless --data <원본 DAT 폴더> --mod <출력> --strings-dump <글 목록.tsv> --ticks 1

모드 언어 표 (모드 폴더 lang\\, 설치 때 ed4mm 이 묶음의 lang\\<모드 id>\\ 로 복사):
  ko.tsv      id, where, text — 모드 글의 키와 그 한국어. where = 나오는 곳(lang_common.where_of: 장면,
              <장면>.n, place, mon, job, ds.<주소>). 엔진은 이 한국어를 보고 그 자리의 글이 어느 키인지 안다.
              id 가 원본 키(A#0@10d0 같은)면 원본 글의 한국어만 고친 것: 다른 언어는 원본 번역을 그대로 쓴다.
  <lang>.tsv  id, ko, text — 그 언어 번역. ko 는 번역할 때의 한국어(바뀌면 팩 만들 때 알림).

이미 ko.tsv 에 있는 글(where·한국어가 같음)은 그 키를 그대로 쓴다. 새 글은 <모드 id>.<장면 등>.<번호> 키를
새로 받는다. 원본 줄을 고치기만 한 글을 원본 키로 돌리려면 ko.tsv 의 id 를 원본 키로 바꿔 적으면 된다.
--seed <lang>: 언어팩\\<lang>\\ 표에 이 글의 번역(장면:해시 번호)이 있으면 옮겨 온다 — 그 번역이 원본 줄의
번역과 같으면 원본 키로 잡는다.
"""
import sys, os, re, tomllib
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lang_common as C

VANILLA = os.path.join(HERE, '원본_글목록.tsv')


def base_of(s):
    """새 키의 가운데 칸."""
    if s.kind in 'TN': return s.scene
    if s.kind == 'D': return 'ds'
    return {'P': 'place', 'M': 'mon', 'J': 'job'}[s.kind]


def load_base(lang):
    import build
    return build.load_tables(lang)


def main():
    folder, dump = sys.argv[1:3]
    seed = sys.argv[sys.argv.index('--seed') + 1] if '--seed' in sys.argv else None
    mid = tomllib.load(open(os.path.join(folder, 'mod.toml'), 'rb'))['id']
    van = C.read_dump(VANILLA)
    ldir = os.path.join(folder, 'lang')
    old = C.read_tsv(os.path.join(ldir, 'ko.tsv'))
    have = {(r['where'], r['text']): r['id'] for r in old}
    by_text = {}
    for r in old: by_text.setdefault(r['text'], r['id'])
    used = {}
    for r in old:
        m = re.match(re.escape(mid) + r'\.(.+)\.n?(\d+)$', r['id'])
        if m: used[m.group(1)] = max(used.get(m.group(1), 0), int(m.group(2)))
    rows = load_base(seed) if seed else {}
    # 원본 줄: 나오는 곳·번역 → 원본 키 (seed 번역이 원본 번역과 같으면 원본 키로)
    van_ja = {}
    for s in van:
        r = rows.get(C.text_id(s))
        if r and r.get('text') and r['text'] != '=':
            van_ja.setdefault((C.where_of(s), r['text']), C.text_id(s))
    new_ko, new_tr, keys = [], {}, {}
    for s, i in C.resolve(C.read_dump(dump), van):
        if ':' not in i or not C.has_korean(s.raw): continue          # 원본 그대로인 글: 원본 표로
        w, ko = C.where_of(s), C.ko_text(s.raw)
        if (w, ko) in keys: continue
        # 같은 글은 같은 키 (여러 장면이 부르는 보조 스크립트의 글은 장면마다 한 줄)
        k = have.get((w, ko)) or keys.get(('text', s.kind, ko)) or by_text.get(ko)
        tr = rows.get(i) if seed else None
        if k is None and tr and tr.get('text'):
            k = van_ja.get((w, tr['text']))                              # 원본 줄 고침: 원본 키
        if k is None:
            b = base_of(s)
            used[b] = used.get(b, 0) + 1
            k = '%s.%s.%s%03d' % (mid, b, 'n' if s.kind == 'N' else '', used[b])
            if tr and tr.get('text'): new_tr[k] = dict(id=k, ko=ko, text=tr['text'], note=tr.get('note', ''))
        keys[(w, ko)] = k
        keys.setdefault(('text', s.kind, ko), k)
        new_ko.append(dict(id=k, where=w, text=ko))
    gone = [r for r in old if (r['where'], r['text']) not in keys]
    os.makedirs(ldir, exist_ok=True)
    C.write_tsv(os.path.join(ldir, 'ko.tsv'), ['id', 'where', 'text'], new_ko)
    if seed and new_tr:
        p = os.path.join(ldir, seed + '.tsv')
        cur = {r['id']: r for r in C.read_tsv(p)}
        for k, r in new_tr.items(): cur.setdefault(k, r)
        C.write_tsv(p, ['id', 'ko', 'text', 'note'], list(cur.values()))
    ov = sum(1 for r in new_ko if not r['id'].startswith(mid + '.'))
    print('%s: 글 %d (키 %d, 원본 키 %d), 번역 옮김 %d, 없어진 줄 %d' % (
        mid, len(new_ko), len(set(r['id'] for r in new_ko)), ov, len(new_tr), len(gone)))
    for r in gone[:20]: print('  없어짐:', r['id'], r['where'], r['text'][:40])


if __name__ == '__main__':
    main()
