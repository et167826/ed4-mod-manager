"""모드의 언어 표 맞추기: 모드가 넣거나 바꾼 한국어 글마다 키를 정해 <모드>\\lang\\ko.tsv 에 적는다.

  python mod_lang.py <모드 폴더> <모드만 설치한 글 목록.tsv> [--seed <lang>] [--origins <text_origins.tsv>]

글 목록은 모드 하나만 빌드한 DAT 로 lantern --strings-dump 해서 만든다:
  python ed4mm.py build <원본 DAT 폴더> <출력> <모드 폴더>
  lantern --headless --data <원본 DAT 폴더> --mod <출력> --strings-dump <글 목록.tsv> --ticks 1

모드 언어 표 (모드 폴더 lang\\, 설치 때 ed4mm 이 묶음의 lang\\<모드 id>\\ 로 복사):
  ko.tsv      id, where, text — 모드 글의 키와 그 한국어. where = 나오는 곳(lang_common.where_of: 장면,
              <장면>.n, place, mon, job, ds.<주소>). 엔진은 이 한국어를 보고 그 자리의 글이 어느 키인지 안다.
              id 가 원본 키(A#0@10d0 같은)면 원본 글의 한국어만 고친 것: 다른 언어는 원본 번역을 그대로 쓴다.
  <lang>.tsv  id, ko, text — 그 언어 번역. ko 는 번역할 때의 한국어(바뀌면 팩 만들 때 알림).

모드가 [[text]]·[[obj_name]] 으로 원본 줄을 고친 글은 원본 키를 쓴다(ed4mm build 가 묶음 lang\\text_origins.tsv 에
적은 것; --origins 가 없으면 글 목록 옆의 text_origins.tsv). [[patch]] 로 같은 자리·같은 길이로 고친 글도 그 자리 원본 키. 그래서 다른 언어는 원본 번역을 쓰고, 그 줄을 따로
번역하려면 모드의 <lang>.tsv 에 원본 키로 적는다(그 모드가 설치되면 그 번역이 원본 번역을 덮음).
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
    op = sys.argv[sys.argv.index('--origins') + 1] if '--origins' in sys.argv else os.path.join(os.path.dirname(dump), 'text_origins.tsv')
    mid = tomllib.load(open(os.path.join(folder, 'mod.toml'), 'rb'))['id']
    van = C.read_dump(VANILLA)
    ldir = os.path.join(folder, 'lang')
    old = C.read_tsv(os.path.join(ldir, 'ko.tsv'))
    origin = {}                                                      # 이 모드가 고친 원본 줄: 새 한국어 바이트 -> 원본 키
    for r in C.read_tsv(op):
        if r['mod'] == mid: origin.setdefault(C.ko_bytes(r['ko']), r['key'])
    van_at = {C.runtime_key(s): s for s in van}                      # [[patch]] 로 제자리에서 같은 길이로 고친 글: 그 자리 원본 키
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
    new_ko, new_tr, keys, renamed = [], {}, {}, {}
    for s, i in C.resolve(C.read_dump(dump), van):
        if ':' not in i or not C.has_korean(s.raw): continue          # 원본 그대로인 글: 원본 표로
        w, ko = C.where_of(s), C.ko_text(s.raw)
        if (w, ko) in keys: continue
        # 같은 글은 같은 키 (여러 장면이 부르는 보조 스크립트의 글은 장면마다 한 줄)
        k = origin.get(s.raw)
        v = van_at.get(C.runtime_key(s))
        if k is None and v is not None and len(v.raw) == len(s.raw) and v.scene == s.scene: k = C.text_id(v)
        if k and have.get((w, ko)) not in (None, k): renamed[have[(w, ko)]] = k   # 옛 모드 키 → 원본 키 (번역 표도 옮김)
        k = k or have.get((w, ko)) or keys.get(('text', s.kind, ko)) or by_text.get(ko)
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
    for f in os.listdir(ldir) if renamed else []:                      # 번역 표의 옛 키를 원본 키로
        if f.endswith('.tsv') and f != 'ko.tsv':
            p = os.path.join(ldir, f)
            rs = C.read_tsv(p)
            h = list(rs[0].keys()) if rs else ['id', 'ko', 'text', 'note']
            for r in rs: r['id'] = renamed.get(r['id'], r['id'])
            C.write_tsv(p, h, rs)
            print('  %s: 키 옮김 %d' % (f, sum(1 for r in rs if r['id'] in renamed.values())))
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
