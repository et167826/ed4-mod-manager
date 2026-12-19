r"""용어 사전 데이터: 용어_후보.tsv 의 넣기 = 0 줄 → Lantern lua/glossary_data.lua

python -X utf8 glossary_build.py <용어_후보.tsv> <구4_엔진\lua\glossary_data.lua>
항목 이름은 언어 표의 ui:<이름>, 화자는 게임 이름의 열쇠(wkey, 언어팩 ja 표의 ko 칸으로 찾음)로 언어마다 보임.
그 뒤 glossary_spots.py 로 선택 대사의 자리(lua/glossary_spots.lua, 미니맵 사전 대사 마커)도 다시 만듦.

모드 대사는 모드 언어 표(lang\ja.tsv 의 id)의 열쇠(key)도 적음: 엔진은 데이터에서 그 열쇠가 붙은 글을 찾고 본
대사도 그 열쇠로 봄(모드가 글을 고쳐도 그대로). 원작 대사는 원본 백업 데이터에서 그 op 0f 가 있는 레코드·자리를 찾아 적음(엔진은 그 자리의 글을
읽어 본 대사인지(seen.lua 키)와 보일 글(언어 표)을 얻음). 모드 대사는 자리를 모르므로 장면과 글만
적고, 엔진이 그 장면 레코드에서 글이 맞는 op 0f 를 찾음.

대사 칸이 원작 대사의 일부(이어진 줄들)면 그 대사를 찾아 lines = {첫 줄, 끝 줄} 을 적음: 줄은
op 0f 글을 줄바꿈 01·쪽 넘김 02·11 로 나눈 것(1부터), 엔진은 그 줄들만 보임. 일부는 줄 경계에서
시작하고 끝나야 함. 한국어 화면은 from·to(일부의 앞뒤 여섯 글자, 공백 뺌)로 자름: 맞춤법 모드가
띄어쓰기·줄바꿈을 옮겨도 맞음. 줄 번호는 일본어 등 다른 언어에서 씀.

한 항목에서 바로 앞 대사와 같은 레코드의 이어진 대화(앞 대사 뒤, 사이에 다른 op 0f 가 GAP 개 이하)면
cont = true: 엔진은 앞 대사와 묶어 보임(사이 줄 없이, 왼쪽 세로 막대). 모드 대사는 모드 언어 표의
줄 순서로 봄(같은 장면, 사이 줄 GAP 개 이하). 모드 대사가 모드 언어 표 한 줄의 일부면 원작처럼
lines·from·to 를 적음. 원작 대사 바로 뒤의 같은 장면·화자 모드 대사 일부(모드가 그 대사에 덧붙인
쪽)도 cont.

주석 칸: 그 대사 아래 회색으로 붙는 설명. 글은 lua/glossary_notes.lua(같은 폴더)에 모으고 대사엔 그
번호(note = n): 사전 데이터는 언어 검사에서 빠지므로 글을 따로 둬서 언어 표 ui: 로 옮겨지게 함. 모드가 원고를 옮겨 고친
대사처럼 사용자가 밝혀 두고 싶은 것만. 글의 \n 은 줄바꿈.
대사 칸이 빈 줄의 주석은 항목의 것(항목의 note = n): 그 항목의 대사를 다 본 뒤 끝에 보임.

갈래 칸이 '선택'인 줄(진행하면 누구나 보는 장면이 아닌 대사: 말 걸기·조사·의뢰·고르기로만 보는 것)은
side = true(스토리 진행만으로는 못 보는 대사의 표시).

장면 칸이 '엔딩'인 줄은 엔딩의 에필로그(한 장면에 뜨는 글 일곱 쪽) 전체: 엔진이 프로그램에서 글을
읽고, 엔딩에서 에필로그가 나온 뒤 본 것으로 침.
"""
import sys, os, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import speakers as sp
from speakers import ed4vm

ORDER = ['영웅', '둘가', '진실의 섬의 잊혀진 신', '4정령', '발두스도 오크툼도 아닌', '우연은 없다, 우주의 흐름',
         '발두스와 오크툼', '봉인의 땅', '전위문', '신보', '에류시온', '가가브']
# 두 항목을 잇는 대사: 이 대사를 보면 두 항목 끝에 붙고 서로 이어짐
LINKS = [('둘가', '진실의 섬의 잊혀진 신', 'C#41', '도리아 교수', '진실의 섬과도 관계가')]
GAP = 3                          # 묶음: 사이에 낀 다른 대사(op 0f) 수 한도
MOD_IDS = {'초기 시나리오 복원': 'initial-scenario-restore'}
# 모드 언어 표: 칸 id(글의 열쇠), ko(한국어). 모드 대사의 묶음은 이 표의 줄 순서로 봄: 같은 장면에서 사이 줄이 GAP 개 이하
MOD_LANG = {'initial-scenario-restore': r'D:\영웅전설 관련\모드\구4\초기시나리오_복원\lang\ja.tsv'}


# 화자 이름의 열쇠를 찾는 표(열 id, ko)
LANG_JA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '언어팩', 'ja')
NAME_TABLES = ('names', 'fill_script', 'ds', 'monster', 'script')


def name_index():
    """이름 → [열쇠]: 제어 표기({c8}·\\n)는 뺌. 게임 표, 그다음 모드 표"""
    out = {}
    rows = [r for t in NAME_TABLES for r in read_tsv(os.path.join(LANG_JA, t + '.tsv'))]
    rows += [r for p in MOD_LANG.values() if os.path.exists(p) for r in read_tsv(p)]
    for r in rows:
        if r.get('text'):
            name = re.sub(r'\{\w+\}|\\n', '', r['ko']).strip()
            out.setdefault(name.replace('전이문', '전위문') if name.startswith('(') else name, []).append(r['id'])
    return out


def name_key(index, q):
    """화자 이름의 열쇠: 대사 레코드·장면의 이름 칸, 주인공들(ds), 그 밖의 게임 이름 순서"""
    ids = index.get(q['who'], [])
    here = [i for i in ids if i.split('.n')[0].split('@')[0] in (q['rec'], q['scene'])]
    party = [i for i in ids if i.startswith('ds.')]
    return (here or party or ids or [None])[0]


def mod_table(mod):
    """모드 언어 표의 줄 [(열쇠, 장면, 한국어)]: 장면은 열쇠의 <모드 id>. 다음(A#21.event1.14 → A#21)"""
    p = MOD_LANG.get(mod)
    if not p or not os.path.exists(p):
        return []
    return [(r['id'], re.match(r'[A-Z]#\d+|', r['id'].removeprefix(mod + '.')).group(0), r['ko'])
            for r in read_tsv(p)]


def rows_for(mod, scene):
    """장면 scene 의 줄 먼저, 그다음 나머지(장면이 부르는 서브스크립트의 글은 열쇠가 그 레코드)"""
    rows = mod_table(mod)
    return [r for r in rows if r[1] == scene] + [r for r in rows if r[1] != scene]


def mod_lines(mod, scene, part):
    """part 가 모드 언어 표 한 줄(장면 scene)의 이어진 일부면 (첫 줄, 끝 줄) 1부터: 줄은 데이터처럼
    {p}·\\n 으로 나눈 것({p} 바로 뒤 \\n 은 한 번), 전체이거나 아니면 None"""
    for _, _, ko in rows_for(mod, scene):
        ls = [' '.join(x.split()) for x in re.split(r'\{p\}\\n|\{p\}|\\n', ko)]
        if ' '.join(x for x in ls if x) == part:
            return None
        full = re.sub(r'\s+', '', ' '.join(ls))
        for a in range(len(ls)):
            if not ls[a] or not part.startswith(ls[a]):
                continue
            for b in range(a, len(ls)):
                got = ' '.join(x for x in ls[a:b + 1] if x)
                if got == part:
                    return (a + 1, b + 1) + cut_marks(full, re.sub(r'\s+', '', part))
                if not part.startswith(got):
                    break
    return None


def cut_marks(full, bare):
    """엔진 glossary.lua cut_at 이 full 에서 bare 만 자르는 앞뒤 글: 앞은 full 에서 한 번만 나오는
    가장 짧은 머리(6자부터), 뒤는 그 자리 뒤 처음 나오는 곳이 bare 의 끝인 가장 짧은 꼬리"""
    start = full.find(bare)
    k = 6
    while k < len(bare) and full.count(bare[:k]) > 1:
        k += 1
    head = bare[:k]
    a = full.find(head)
    k = 6
    while k < len(bare) and full.find(bare[-k:], a) + k != start + len(bare):
        k += 1
    return head, bare[-k:]


def mod_key(mod, scene, part):
    """모드 대사(전체 또는 일부 part)의 모드 언어 표 열쇠: 엔진은 이 열쇠로 대사를 찾고
    본 대사인지 봄(seen.lua), 글이 바뀌어도 그대로"""
    want = re.sub(r'\s+', '', part)
    for key, at, ko in rows_for(mod, scene):
        have = re.sub(r'\s+', '', ko.replace('{p}', '').replace('\\n', ''))
        # 그 줄의 일부, 또는 게임 대사 뒤에 모드가 붙인 쪽(그 줄이 대사 안에)
        if want in have or (at == scene and len(have) >= 12 and have in want):
            return key
    return None


def mod_order(mod):
    """(장면, 공백 정리한 글) → 모드 언어 표 줄 번호"""
    out = {}
    for n, (_, scene, ko) in enumerate(mod_table(mod)):
        out.setdefault((scene, ' '.join(ko.replace('{p}', ' ').replace('\\n', ' ').split())), n)
    return out


def read_tsv(p):
    t = open(p, encoding='utf-8-sig').read().splitlines()
    h = t[0].split('\t')
    return [dict(zip(h, l.split('\t'))) for l in t[1:] if l]


def index_lines():
    """clean 글 → [(레코드 tag, op 자리, 부모 장면)]"""
    idx = collections.defaultdict(list)
    allrec = {f: dict(ed4vm.records(f)) for f in ed4vm.FILES}

    def take(rec_tag, parent, d, roots):
        try:
            w = ed4vm.Dis(d).walk(roots)
        except Exception:
            return set()
        subs = set()
        for a, line in w.items():
            if line.startswith('!!'):
                continue
            if d[a] == 0x0f:
                j = d.find(0, a + 1)
                raw = bytes(d[a + 1:j])
                s = sp.clean(raw.decode('cp949', 'replace'))
                idx[s].append((rec_tag, a, parent, raw))
            if ' subscript ' in line:
                subs.add(int(line.split('subscript ')[1].split()[0], 16))
        return subs

    for f in ed4vm.FILES:
        for k, d in allrec[f].items():
            if not ed4vm.is_scene(d):
                continue
            tag = '%s#%d' % (f, k)
            for v in take(tag, tag, d, list(ed4vm.scene_roots(d))):
                sf = ed4vm.FILES[v >> 12] if (v >> 12) < len(ed4vm.FILES) else None
                sd = allrec.get(sf, {}).get(v & 0xfff) if sf else None
                if sd is not None:
                    take('%s#%d' % (sf, v & 0xfff), tag, sd, [0])
    return idx


def raw_lines(raw):
    """op 0f 글 → 줄들(엔진 glossary.lua 와 같이: 0x0e 지시 빼고 01·02·11 로 나눔), 각 줄 clean"""
    raw = re.sub(rb'\x0e[^\x0e]*\x0e?', b'', raw)
    return [sp.clean(p.decode('cp949', 'replace')) for p in re.split(rb'[\x01\x02\x11]', raw)]


def line_range(raw, part):
    """part 가 raw 의 이어진 줄들이면 (첫 줄, 끝 줄) 1부터, 아니면 None"""
    ls = raw_lines(raw)
    for a in range(len(ls)):
        if not ls[a] or not part.startswith(ls[a]):
            continue
        for b in range(a, len(ls)):
            got = ' '.join(x for x in ls[a:b + 1] if x)
            if got == part:
                return a + 1, b + 1
            if not part.startswith(got):
                break
    return None


_dis = {}


def runs_on(rec, a, b):
    """rec 에서 자리 a 의 대사 뒤로 b 까지 끊기지 않고 이어지는가: 사이에 end·talk_end 나 b 너머로 뛰는 jmp 없음"""
    if rec not in _dis:
        f, k = rec.split('#')
        d = dict(ed4vm.records(f))[int(k)]
        roots = list(ed4vm.scene_roots(d)) if ed4vm.is_scene(d) else [0]
        try:
            _dis[rec] = ed4vm.Dis(d).walk(roots)
        except Exception:
            _dis[rec] = {}
    w = _dis[rec]
    for t in sorted(x for x in w if a < x < b):
        op = w[t][40:].split()
        if not op:
            continue
        if op[0] in ('end', 'talk_end', 'abort', 'goto_scene'):
            return False
        if op[0] == 'jmp' and int(op[1].lstrip('@'), 16) > b:
            return False
    return bool(w)


def lua_str(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def main(tsv, out):
    rows = [r for r in read_tsv(tsv) if r['넣기'].strip() == '0']
    idx = index_lines()
    items = collections.OrderedDict((n, []) for n in ORDER)
    missing = []
    item_notes = {}                 # 항목 → 주석 번호 (대사 칸이 빈 줄)
    names = name_index()
    notes = []                      # 주석 글: lua/glossary_notes.lua (언어 표 ui: 로 옮겨짐)
    for r in rows:
        name = r['항목']
        if name not in items:
            items[name] = []
        q = {'who': r['화자'], 'text': r['대사'], 'scene': r['장면']}
        if r.get('갈래', '').strip() == '선택':
            q['side'] = True
        if r.get('주석', '').strip():
            if r['주석'].strip() not in notes:
                notes.append(r['주석'].strip())
            q['note'] = notes.index(r['주석'].strip()) + 1
        if not r['대사']:
            item_notes[name] = q['note']
            continue
        if r['장면'] == '엔딩':
            q['ending'] = True              # 엔딩 에필로그(DATA_I #0), 엔진이 글을 읽음
            q['rec'] = 'DATA_I#0'
        elif r.get('출처', '원작') != '원작':
            q['mod'] = MOD_IDS.get(r['출처'], r['출처'])
            q['rec'] = r['장면']
            q['key'] = mod_key(q['mod'], r['장면'], r['대사'])
            if not q['key']:
                missing.append((name, r['장면'], r['대사'][:30] + ' (모드 열쇠 없음)'))
            rng = mod_lines(q['mod'], r['장면'], r['대사'])
            if rng:                         # 긴 모드 대사의 일부: 원작 대사의 일부처럼 줄·앞뒤 글
                q['lines'] = rng[:2]
                q['from'], q['to'] = rng[2:]
        else:
            hits = idx.get(r['대사'], [])
            pick = [h for h in hits if h[2] == r['장면']] or hits
            rng = None
            if not pick:
                part = [h for k, hs in idx.items() if r['대사'] in k for h in hs]
                part = [h for h in part if h[2] == r['장면']] or part
                for h in part:
                    rng = line_range(h[3], r['대사'])
                    if rng:
                        pick = [h]
                        break
            if not pick:
                missing.append((name, r['장면'], r['대사'][:30]))
                continue
            q['rec'], q['at'], q['scene'] = pick[0][:3]
            if rng:
                q['lines'] = rng
                # 한국어로는 글로 자름(맞춤법 모드가 띄어쓰기·줄바꿈을 옮겨도 맞게): 앞뒤 몇 글자, 공백 뺌
                bare = re.sub(r'\s+', '', r['대사'])
                q['from'], q['to'] = bare[:6], bare[-6:]
        if q['who']:
            q['wkey'] = name_key(names, q)
            if not q['wkey']:
                missing.append((name, r['장면'], q['who'] + ' (이름 열쇠 없음)'))
        items[name].append(q)

    def quote_lua(q, ind):
        parts = ['rec = %s' % lua_str(q['rec']), 'scene = %s' % lua_str(q['scene'])]
        if 'at' in q:
            parts.append('at = 0x%04x' % q['at'])
        if q.get('ending'):
            parts.append('ending = true')
        if 'lines' in q:
            parts.append('lines = { %d, %d }' % q['lines'])
        if 'from' in q:
            parts.append('from = %s, to = %s' % (lua_str(q['from']), lua_str(q['to'])))
        if 'mod' in q:
            parts.append('mod = %s' % lua_str(q['mod']))
        if q.get('key'):
            parts.append('key = %s' % lua_str(q['key']))
        if q.get('side'):
            parts.append('side = true')
        if q.get('cont'):
            parts.append('cont = true')
        if q.get('note'):
            parts.append('note = %d' % q['note'])
        parts.append('who = %s' % lua_str(q['who']))
        if q.get('wkey'):
            parts.append('wkey = %s' % lua_str(q['wkey']))
        parts.append('text = %s' % lua_str(q['text']))
        return ind + '{ ' + ', '.join(parts) + ' },'

    L = ['-- lang: dev-fields rec scene from to mod key who wkey text',
         '-- Glossary entries (lua/glossary.lua): made by 구4_도구\\사전\\glossary_build.py from',
         '-- the picked lines of 용어_후보.tsv. A quote is a line of the game: rec / at the record and',
         '-- offset of its op 0f in the original data; a mod\'s line has no `at` (glossary.lua looks',
         '-- for the op 0f of rec whose text is `text`). who: the speaker, or the book\'s title;',
         '-- wkey: its key in the language tables. name: shown by the tables\' ui:<name>.',
         '-- key: a mod\'s line, its key in the mod\'s language table (found and known seen by it).',
         '-- text: the Korean, to find a mod\'s line by when the data has none with its key.',
         '-- links: a quote that, once seen, joins two entries (shown at the end of both).',
         '-- side: a line seen only by talking, looking or choosing, not in a scene every play',
         '-- goes through.',
         '-- cont: the line goes on from the quote before it in the entry (the same talk).',
         '-- note: n of lua/glossary_notes.lua, a remark shown under the line (a mod\'s line moved',
         '-- from the draft, ...); of an item: shown at its end once all its lines are seen.',
         'return {', '  items = {']
    texts = {}                      # 레코드 → op 0f 자리들(정렬)
    for k, hs in idx.items():
        for h in hs:
            texts.setdefault(h[0], set()).add(h[1])
    mods = {}
    for qs in items.values():
        for a, b in zip(qs, qs[1:]):
            if 'at' in a and 'at' in b and a['rec'] == b['rec'] and b['at'] > a['at']:
                between = [t for t in texts.get(a['rec'], ()) if a['at'] < t < b['at']]
                if len(between) <= GAP and runs_on(a['rec'], a['at'], b['at']):
                    b['cont'] = True
            elif a.get('mod') and a.get('mod') == b.get('mod') and a['rec'] == b['rec']:
                order = mods.setdefault(a['mod'], mod_order(a['mod']))
                na = order.get((a['rec'], ' '.join(a['text'].split())))
                nb = order.get((b['rec'], ' '.join(b['text'].split())))
                if na is not None and nb is not None and 0 < nb - na <= GAP + 1:
                    b['cont'] = True
            elif b.get('mod') and not a.get('mod') and a['scene'] == b['scene'] and a['who'] == b['who'] \
                    and b.get('lines'):
                # 모드가 원작 대사에 덧붙인 쪽(같은 장면·화자, 모드 대사의 일부): 원작 대사에 이어 보임
                b['cont'] = True

    for name, qs in items.items():
        if not qs:
            continue
        note = 'note = %d, ' % item_notes[name] if name in item_notes else ''
        L.append('    { name = %s, %squotes = {' % (lua_str(name), note))
        for q in qs:
            L.append(quote_lua(q, '      '))
        L.append('    } },')
    L.append('  },')
    L.append('  links = {')
    for a, b, scene, who, frag in LINKS:
        hit = None
        for name, qs in items.items():
            for q in qs:
                if q['scene'] == scene and q['who'] == who and frag in q['text']:
                    hit = q
        if hit:
            L.append('    { a = %s, b = %s, quote = %s },' % (lua_str(a), lua_str(b), quote_lua(dict(hit, cont=False), '').rstrip(',')))
    L.append('  },')
    L.append('}')
    open(out, 'w', encoding='utf-8', newline='').write('\r\n'.join(L) + '\r\n')
    N = ['-- Notes of glossary lines (lua/glossary.lua, glossary_data.lua note = n): made by',
         '-- 구4_도구\\사전\\glossary_build.py from the 주석 column of 용어_후보.tsv. Text of the',
         '-- language tables (K, ui:), not the game\'s.',
         'return {']
    for t in notes:
        N.append('  %s,' % lua_str(t).replace('\\\\n', '\\n'))
    N.append('}')
    open(os.path.join(os.path.dirname(out), 'glossary_notes.lua'), 'w', encoding='utf-8', newline='').write(
        '\r\n'.join(N) + '\r\n')
    print('항목', sum(1 for v in items.values() if v), '대사', sum(len(v) for v in items.values()), '못 찾음', missing)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
