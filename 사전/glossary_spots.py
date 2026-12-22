r"""용어 사전 선택 대사의 자리: lua/glossary_data.lua 의 side 대사마다 그 대사를 내는 사람·조사 자리와 조건
→ Lantern lua/glossary_spots.lua (미니맵 사전 대사 마커, lua/glossguide.lua)

python -X utf8 glossary_spots.py <구4_엔진\lua\glossary_data.lua> <구4_엔진\lua\glossary_spots.lua> [<모드 묶음 DAT 폴더>]

- 대사 장면(scene)의 말 걸기(talk n)·움직임(anim n)·조사(touch n) 뿌리마다 스크립트를 따라가 대사의 op 0f
  (rec·at)에 닿는지 봄. call·open_call 은 들어갔다 나오고, op 5f 하위 스크립트는 그 레코드 처음부터.
- 닿는 길마다 조건: if_not 을 지나면 식이 참, 뛰면 거짓. 아는 식만 조건으로 적음
    f flag / ! → 플래그 f 켜짐 / 꺼짐,  {flag_set f} 참 → f 꺼져 있었음(처음),
    {job_get j} s == / != → 의뢰 j 상태,  b[0x8df] x == → 맡은 의뢰,  {item_has i} → 아이템,
    switch 가 의뢰 상태나 맡은 의뢰로 갈라지면 갈래마다 그 값,
    eval 로 상수를 넣어 둔 바이트로 switch 가 갈라지면 그 값의 갈래만 따라감(동료들이 함께 쓰는 E#63 은 말 걸기에서
    0xb15 에 넣은 사람 번호로 갈라짐),
    && → 참이면 둘 다, 거짓이면 어느 한쪽이 거짓인 길로 갈라짐. 그 밖의 식(이벤트 번호, 고르기 값 등)은 적지 않음(늘 맞는 것으로 봄).
- 대사 자리마다 길 조건은 가지가 여럿일 수 있음(ways): 하나라도 맞으면 그 자리에 마커.
- 모드 대사(at 없음)는 셋째 인자 폴더(모드를 깐 DAT, 예: 시연판 mods\scenario-restore+mistranslation)의
  레코드에서 글로 op 0f 를 찾아 같은 식으로 따라감. 그 자리 번호는 그 묶음 기준이고, mod = 모드 id 를 적어
  엔진은 그 모드가 깔렸을 때만 씀. 폴더가 없으면 모드 대사는 뺌.
- 장면에 들어가자마자 저절로 나오는 대사(w7·w9 뿌리)는 말 걸 자리가 없어 뺌. 다만 그 장면으로 들어가는 문을
  손으로 적은 것(MANUAL)은 그 문 자리에 마커: 정령의 영굴 C#45 은 얼음의 신전 C#12 에 4정령을 모두 되돌린 뒤
  처음 들어가면(C#12 w7: !0x8b 0x7a 0x7b 0x7c 0x7d !0x8c → 이벤트 0x19 → C#45) 저절로 넘어가므로, C#12 로 가는
  C#14 조사 1(문) 자리.
  초기 시나리오 복원의 엘레노아 의뢰 설명(A#21 스튜워트)은 A#22 성문 칸(조사 4)에서 장면을 넘겨
  보이므로 그 칸 자리: 의뢰를 맡았고(맡음 2) 설명 전(el_brief: 깐 묶음의 플래그 번호), 엘레노아가 일행이 아님.
  봉인의 땅 전이문 방(G#74)은 처음 들어설 때(입구 2, 플래그 0xe01 처음) w7 이 대사를 띄우므로, 그 방으로
  들어가는 G#74 조사 1(문) 자리.
- same 이 있는 대사(같은 글이 다른 장면에도 있음)는 그 열쇠의 자리도 함께: 자리마다 장면(scene)을 적음.
  진실의 섬 북쪽 벽화(D#24 조사 4)는 처음 볼 때(플래그 0xa14) 이벤트 번호만 켜고 대사는 장면 틀(w9)이 내므로
  그 조사 자리를 손으로 적음.
- {in_party c} → party:c (c 가 일행).
"""
import sys, os, re, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from speakers import ed4vm

MAX_STATES = 200000
SPIRIT_CAVE = [{'scene': 'C#14', 'kind': 'rec', 'n': 1,
                'ways': [['!0x8b', '0x7a', '0x7b', '0x7c', '0x7d', '!0x8c']]}]
ELEANOR_BRIEF = [{'scene': 'A#22', 'kind': 'rec', 'n': None,
                  'ways': [['job:{eleanor}=2', '!{el_brief}', '!party:5']]}]
SEAL_GATE = [{'scene': 'G#74', 'kind': 'rec', 'n': 1, 'ways': [['!0xe01']]}]
MURAL = [{'scene': 'D#24', 'kind': 'rec', 'n': 4, 'ways': [['!0xa14']]}]
# (rec, scene, 모드 대사인가) → 자리들 (scene: 그 자리의 장면)
MANUAL = {('C#45', 'C#45', False): SPIRIT_CAVE, ('A#21', 'A#21', True): ELEANOR_BRIEF,
          ('G#74', 'G#74', False): SEAL_GATE, ('D#24', 'D#24', False): MURAL}
MAX_WAYS = 4


def read_quotes(path):
    src = open(path, encoding='utf-8').read()
    out = []
    for line in src.splitlines():
        if 'side = true' not in line:
            continue
        g = lambda k: (re.search(k + r' = "([^"]*)"', line) or [None, None])[1]
        at = re.search(r'at = (0x[0-9a-f]+)', line)
        q = {'rec': g('rec'), 'scene': g('scene'), 'who': g('who'), 'mod': g('mod'), 'text': g('text'), 'key': g(r'\bkey'),
             'at': int(at.group(1), 16) if at else None}
        same = re.search(r'same = \{([^}]*)\}', line)
        q['same'] = re.findall(r'"([^"]+)"', same.group(1)) if same else []
        q['key'] = q['key'] or '%s@%04x' % (q['rec'], q['at'])
        if q['key'] not in [x['key'] for x in out]:
            out.append(q)
    return out


_recs = {}
MOD_DIR = None


def record(tag, mod=False):
    key = (tag, mod)
    if key not in _recs:
        f, k = tag.split('#')
        if mod:
            old = ed4vm.BK
            ed4vm.BK = MOD_DIR
            try:
                _recs[key] = dict(ed4vm.records(f)).get(int(k))
            finally:
                ed4vm.BK = old
        else:
            _recs[key] = dict(ed4vm.records(f)).get(int(k))
    return _recs[key]


def clean(s):
    return re.sub(r'[\s\x00-\x1f|^]', '', s)


def find_text(tag, text):
    """모드 데이터에서 글이 text 로 시작하거나 text 를 담은 op 0f: (레코드, 자리), 레코드 tag 먼저, 없으면 그 파일 전체"""
    want = clean(text)[:16]

    def look(t):
        d = record(t, True)
        if d is None:
            return None
        try:
            w = ed4vm.Dis(d).walk(list(ed4vm.scene_roots(d)) if ed4vm.is_scene(d) else [0])
        except Exception:
            return None
        for a in sorted(w):
            if d[a] == 0x0f:
                j = d.index(0, a + 1)
                s = re.sub(r'\x0e[^\x0e]*\x0e?', '', bytes(d[a + 1:j]).decode('cp949', 'replace'))
                if want in clean(s):        # 처음, 또는 긴 대사의 일부(용어 사전 lines)
                    return a
        return None

    a = look(tag)
    if a is not None:
        return tag, a
    f = tag.split('#')[0]
    old = ed4vm.BK
    ed4vm.BK = MOD_DIR
    try:
        ks = [k for k, d in ed4vm.records(f) if d is not None]
    finally:
        ed4vm.BK = old
    for k in ks:
        t = '%s#%d' % (f, k)
        a = look(t)
        if a is not None:
            return t, a
    return None


def tokens(s):
    out, i = [], 0
    while i < len(s):
        if s[i] == ' ':
            i += 1
        elif s[i] == '{':
            j, depth = i, 0
            while True:
                if s[j] == '{': depth += 1
                elif s[j] == '}':
                    depth -= 1
                    if depth == 0: break
                j += 1
            out.append(s[i:j + 1]); i = j + 1
        else:
            j = s.find(' ', i)
            j = len(s) if j < 0 else j
            out.append(s[i:j]); i = j
    return out


def tree(expr):
    """Dis 식 글(RPN) → 나무, 모르면 None"""
    st = []
    for t in tokens(expr):
        if t == 'end':
            break
        if t.startswith('{'):
            p = t[1:-1].split()
            st.append(('op', p[0], int(p[1], 16) if len(p) > 1 and p[1].startswith('0x') else (int(p[1]) if len(p) > 1 and p[1].isdigit() else None)))
        elif t == 'flag':
            st.append(('flag', st.pop()))
        elif t == '!':
            st.append(('not', st.pop()))
        elif t in ('&&', '==', '!=', '<', '>', '&', '|', '+', '-', '*', '/', '%', '^'):
            b, a = st.pop(), st.pop()
            st.append((t, a, b))
        elif t in ('deref', 'neg'):
            st.append((t, st.pop()))
        elif re.fullmatch(r'[bw]\[0x[0-9a-f]+\]', t):
            st.append(('mem', t[0], int(t[2:-1], 16)))
        elif re.fullmatch(r'0x[0-9a-f]+|\d+', t):
            st.append(('const', int(t, 0)))
        else:
            return None
    return st[-1] if len(st) == 1 else None


def const(n):
    return n[1] if n and n[0] == 'const' else None


def terms(n, truth):
    """식 n 이 truth 일 때의 조건들(목록), 적을 수 없으면 []"""
    if n is None:
        return []
    k = n[0]
    if k == 'flag' and const(n[1]) is not None:
        return ['%s0x%x' % ('' if truth else '!', const(n[1]))]
    if k == 'not':
        return terms(n[1], not truth)
    if k == 'op' and n[1] == 'flag_set' and n[2] is not None:
        return ['%s0x%x' % ('!' if truth else '', n[2])]
    if k == 'op' and n[1] == 'in_party' and n[2] is not None:
        return ['%sparty:%d' % ('' if truth else '!', n[2])]
    if k == 'op' and n[1] == 'item_has' and n[2] is not None:
        return ['%sitem:%d' % ('' if truth else '!', n[2])]
    if k == '&&':
        return terms(n[1], True) + terms(n[2], True) if truth else []
    if k in ('==', '!=') and const(n[2]) is not None:
        eq = (k == '==') == truth
        a, v = n[1], const(n[2])
        if a[0] == 'op' and a[1] == 'job_get' and a[2] is not None:
            return ['%sjob:%d=%d' % ('' if eq else '!', a[2], v)]
        if a[0] == 'mem' and a[2] == 0x8df:
            return ['%staken:%d' % ('' if eq else '!', v)]
    return []


def branches(n, truth):
    """식 n 이 truth 일 수 있는 길들: 조건 묶음의 목록 (&& 가 거짓이면 왼쪽이 거짓, 오른쪽이 거짓)"""
    if n is not None and n[0] == 'not':
        return branches(n[1], not truth)
    if n is not None and n[0] == '&&':
        if not truth:
            return branches(n[1], False) + branches(n[2], False)
        return [a + b for a in branches(n[1], True) for b in branches(n[2], True)]
    return [terms(n, truth)]


def cases(txt, known=None):
    """switch 의 갈래 [(주소, 조건)]: 의뢰 상태·맡은 의뢰로 갈라지면 그 값, else 는 나머지 값이 모두 아님.
    known: 갈라지는 값을 알면 그 값의 갈래만"""
    m = re.fullmatch(r'switch \((.*)\) \{(.*)\}', txt.strip())
    e = tree(m.group(1))
    out, values = [], []
    for c in m.group(2).split(', '):
        v, to = c.split(':@')
        if v == 'else':
            way = [t for x in values for t in terms(('!=', e, ('const', x)), True)] if e else []
        else:
            values.append(int(v, 0))
            way = terms(('==', e, ('const', values[-1])), True) if e else []
        out.append((int(to, 16), way))
    if known is not None:
        return [out[values.index(known)]] if known in values else [(to, way) for (to, way), c in
                zip(out, m.group(2).split(', ')) if c.startswith('else:')]
    return out


def assigned(txt, mem):
    """eval 이 상수를 넣으면 mem((주소, 값) 묶음)에 적고, 모르는 값을 넣으면 그 주소를 지움"""
    m = re.match(r'eval \((0x[0-9a-f]+|\d+) (.*)\)$', txt.strip())
    if not m:
        return mem
    at, rest = int(m.group(1), 0), m.group(2)
    out = [x for x in mem if x[0] != at]
    v = re.fullmatch(r'(0x[0-9a-f]+|\d+) =', rest)
    if v:
        out.append((at, int(v.group(1), 0)))
    return tuple(sorted(out))


def switch_value(txt, mem):
    """switch 가 mem 에 적힌 바이트 하나로 갈라지면 그 값, 아니면 None"""
    e = tree(re.match(r'switch \((.*)\) \{', txt.strip()).group(1))
    return dict(mem).get(e[2]) if e and e[0] == 'mem' else None


def simplest(ways):
    """다른 길의 조건을 모두 담은 길은 뺌"""
    return [w for i, w in enumerate(ways)
            if not any(set(v) < set(w) or (j < i and set(v) == set(w)) for j, v in enumerate(ways))]


def contradicts(ts, t):
    neg = t[1:] if t.startswith('!') else '!' + t
    return neg in ts


def ways_to(rec_tag, at, scene_tag, roots, mod=False):
    """뿌리 (주소, 이름) 들에서 rec_tag@at 의 op 0f 까지 가는 길의 조건들: {뿌리 이름: [조건 묶음]}"""
    found = {}
    for root, name in roots:
        ways = []
        seen = set()
        todo = [(scene_tag, root, (), (), ())]   # (레코드, 주소, 조건, 돌아갈 곳 [(레코드, 주소)], 넣어 둔 값 [(주소, 값)])
        n = 0
        while todo and n < MAX_STATES and len(ways) < MAX_WAYS:
            tag, a, ts, ret, mem = todo.pop()
            n += 1
            key = (tag, a, ts, ret, mem)
            if key in seen:
                continue
            seen.add(key)
            d = record(tag, mod)
            if d is None or a >= len(d):
                continue
            dis = ed4vm.Dis(d)
            try:
                nxt, txt = dis.op(a)
            except Exception:
                continue
            op = d[a]
            if tag == rec_tag and a == at and op == 0x0f:
                if list(ts) not in ways:
                    ways = simplest(ways + [list(ts)])
                continue
            name_ = txt.split(' ', 1)[0]
            if op in (0x00, 0x28, 0x14):
                if ret:
                    (rt, ra), rest = ret[-1], ret[:-1]
                    todo.append((rt, ra, ts, rest, mem))
                continue
            if op == 0x02:
                todo.append((tag, struct.unpack_from('<H', d, a + 1)[0], ts, ret, mem))
                continue
            if op == 0x01:
                tgt = struct.unpack_from('<H', d, nxt - 2)[0]
                e = tree(txt[len('if_not ('):txt.rindex(')')])
                for truth, to in ((True, nxt), (False, tgt)):
                    for way in branches(e, truth):
                        now = set(ts) | set(way)
                        if not any(contradicts(now, t) for t in way):
                            todo.append((tag, to, tuple(sorted(now)), ret, mem))
                continue
            if op == 0x03:
                v = switch_value(txt, mem)
                for t, way in cases(txt, v):
                    now = set(ts) | set(way)
                    if not any(contradicts(now, x) for x in way):
                        todo.append((tag, t, tuple(sorted(now)), ret, mem))
                continue
            if op in (0x07, 0x0e) and len(ret) < 6:
                todo.append((tag, struct.unpack_from('<H', d, a + 1)[0], ts, ret + ((tag, nxt),), mem))
                continue
            if op == 0x5f and len(ret) < 6:
                v = struct.unpack_from('<H', d, a + 1)[0]
                if (v >> 12) < len(ed4vm.FILES):
                    sub = '%s#%d' % (ed4vm.FILES[v >> 12], v & 0xfff)
                    todo.append((sub, 0, ts, ret + ((tag, nxt),), mem))
                continue
            todo.append((tag, nxt, ts, ret, assigned(txt, mem)))
        if ways:
            found[name] = ways
    return found


def eleanor_gate():
    """깐 모드 묶음의 A#22 성문 칸: (조사 번호, el_brief 플래그, 의뢰 번호). 엘레노아 의뢰(맡음 2)와 엘레노아(5)
    일행을 묻는 조사 → 부르는 곳의 처음 두 갈래(엘레노아 일행인가, 그다음 플래그 하나가 el_brief)"""
    d = record('A#22', True)
    if d is None:
        return None
    for a, nm in ed4vm.scene_roots(d).items():
        if not nm.startswith('touch'):
            continue
        dis = ed4vm.Dis(d)
        nx, t = dis.op(a)
        job = re.match(r'if_not \(\{job_get (0x[0-9a-f]+)\} 2 == \{in_party 0x5\}', t)
        if not job:
            continue
        nx, t = dis.op(nx)
        if not t.startswith('open_call'):
            continue
        b = struct.unpack_from('<H', d, nx - 2)[0]
        _, t = dis.op(b)
        if not t.startswith('if_not ({in_party 0x5}'):
            continue
        _, t = dis.op(int(t.rsplit('@', 1)[1], 16))
        m = re.match(r'if_not \((0x[0-9a-f]+) flag end\)', t)
        if m:
            return int(nm[5:]), m.group(1), int(job.group(1), 16)
    return None


def lua_str(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def place(kind, n, d):
    """사람은 번호, 조사 자리는 칸 이름(스크립트 주소를 뺀 바이트: 모드가 조사표에 더 넣어도 안 바뀜)"""
    if kind != 'rec':
        return 'n = %d' % int(n)
    w = lambda k: struct.unpack_from('<H', d, 2 * k)[0]
    z = 10 if w(1) else 8
    p = w(14) + z * int(n)
    return 'rec = "%s"' % ','.join(map(str, d[p:p + z - 2]))


def main(data_lua, out):
    qs = read_quotes(data_lua)
    L = ['-- lang: dev-fields key scene who',
         '-- Places of the glossary\'s side lines (lua/glossguide.lua): made by',
         '-- 구4_도구\\사전\\glossary_spots.py from lua/glossary_data.lua and the scripts. A line',
         '-- (its key, as glossary.lua names it) and the places that say it: kind obj n (talk / animation of object n) or rec',
         '-- (examine record, named by its place as in lua/exit_spots.lua) of scene `scene` (a place\'s own scene: the way into the line\'s scene,',
         '-- when it plays by itself on entering), and the ways: lists of terms (mainguide_data\'s',
         '-- forms, and "job:j=s" job j in state s, "taken:j" job j taken, "party:c" c in the party),',
         '-- one of which must hold.',
         '-- A mod\'s line has the places of that mod\'s data.',
         'return {']
    none = []
    for q in qs:
        mod = bool(q['mod'])
        if mod:
            if not MOD_DIR:
                none.append(q); continue
            hit = find_text(q['rec'], q['text'])
            if hit is None:
                none.append(q); continue
            q['in'], q['at'] = hit
        d = record(q['scene'], mod)
        if d is None or not ed4vm.is_scene(d):
            none.append(q); continue
        roots = [(a, nm) for a, nm in ed4vm.scene_roots(d).items()
                 if nm.startswith(('talk', 'anim', 'touch'))]
        found = ways_to(q.get('in', q['rec']), q['at'], q['scene'], roots, mod)
        spots = []
        if not found and (q['rec'], q['scene'], mod) in MANUAL:
            for m in MANUAL[(q['rec'], q['scene'], mod)]:
                if m['n'] is None:              # 엘레노아 의뢰 설명: 깐 묶음에서 칸·플래그를 읽음
                    g = eleanor_gate()
                    if g is None:
                        continue
                    m = dict(m, n=g[0], ways=[[t.replace('{el_brief}', g[1]).replace('{eleanor}', str(g[2]))
                                               for t in w] for w in m['ways']])
                w = ', '.join('{ ' + ', '.join(lua_str(t) for t in way) + ' }' for way in m['ways'])
                spots.append('{ scene = %s, kind = "%s", %s, ways = { %s } }' % (
                    lua_str(m['scene']), m['kind'], place(m['kind'], m['n'], record(m['scene'], bool(MOD_DIR))), w))
        for nm, ways in sorted(found.items()):
            kind, n = re.match(r'(talk|anim|touch)(\d+)', nm).groups()
            kind = 'rec' if kind == 'touch' else 'obj'
            w = ', '.join('{ ' + ', '.join(lua_str(t) for t in way) + ' }' for way in ways)
            spots.append('{ kind = "%s", %s, ways = { %s } }' % (kind, place(kind, n, d), w))
        for k in q['same']:
            tag, at = k.split('@')
            roots = [(a, nm) for a, nm in ed4vm.scene_roots(record(tag)).items()
                     if nm.startswith(('talk', 'anim', 'touch'))]
            for nm, ways in sorted(ways_to(tag, int(at, 16), tag, roots).items()):
                kind, n = re.match(r'(talk|anim|touch)(\d+)', nm).groups()
                w = ', '.join('{ ' + ', '.join(lua_str(t) for t in way) + ' }' for way in ways)
                kind = 'rec' if kind == 'touch' else 'obj'
                spots.append('{ scene = %s, kind = "%s", %s, ways = { %s } }' % (
                    lua_str(tag), kind, place(kind, n, record(tag)), w))
        if not spots:
            none.append(q); continue
        L.append('  { key = %s, scene = %s, who = %s, spots = {' % (
            lua_str(q['key']), lua_str(q['scene']), lua_str(q['who'])))
        for s in spots:
            L.append('    ' + s + ',')
        L.append('  } },')
    L.append('}')
    open(out, 'w', encoding='utf-8', newline='').write('\r\n'.join(L) + '\r\n')
    print('대사', len(qs), '자리 있음', len(qs) - len(none), '못 찾음', [(q['scene'], q['who']) for q in none])


if __name__ == '__main__':
    if len(sys.argv) > 3:
        MOD_DIR = sys.argv[3]
    main(sys.argv[1], sys.argv[2])
