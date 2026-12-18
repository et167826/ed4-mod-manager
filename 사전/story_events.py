"""스토리 기록 후보: 메인 퀘스트 길잡이 단계(lua/mainguide_data.lua)마다 그 단계를 끝내는 사건의 대사.

python -X utf8 story_events.py <출력 폴더>
  씀: 스토리_후보.tsv (사건마다 대사, 사용자가 고르기 칸 표시), 스토리_사건.tsv (사건 목록)

- 단계의 done 플래그를 켜는(flag_set) 자리를 모든 장면·하위 스크립트에서 찾음. 단계 장면·ref 에 적힌
  장면에 있는 자리를 먼저 씀.
- 그 자리가 든 스크립트 토막('end' 로 끝나는 토막)에서 앞뒤로 이어진 연출 토막(대사 또는 이동·방향·
  카메라·대기 같은 연출 명령만 있는 토막)을 따라가며 대사를 모음. 상점·배회·조건 분기만 있는 토막에서 멈춤.
- 오프닝·엔딩과 길잡이 단계에 없는 사건(EXTRA)은 장면 대사를 통째로.
"""
import sys, os, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import speakers
from speakers import ed4vm, name_table, load_codes, scene_names, clean
from select_people import write_tsv

GUIDE = r'D:\영웅전설 관련\도구\구4_엔진\lua\mainguide_data.lua'
OPENING = [('오프닝', ['A#55', 'A#56'])]
ENDING = [('엔딩', ['G#79', 'G#83', 'G#87', 'G#91', 'G#92', 'G#96', 'G#100', 'G#104', 'G#108', 'G#112', 'G#128'])]
# 길잡이 단계에 없지만 스토리로 넣는 사건: (앞에 놓을 단계 id, 이름, 장면들, 메모)
EXTRA = [('31', '정령의 영굴', ['C#12', 'C#45'], '종장 선택 이벤트')]
# 연출 토막으로 보는 명령(대사 없는 토막이라도 이것만 있으면 이어진 사건으로 봄)
CUT_OPS = ('face', 'redraw', 'walk', 'cam', 'wait', 'se ', 'bgm', 'end', 'talk_end', 'page_wait', 'spk_',
           'text', 'flag_set', 'flag_clear', 'party_', 'jmp', 'show', 'hide', 'obj', 'fade', 'pal', 'anim',
           'x6', 'set_objfield', 'eval', 'builtin', 'shake', 'flash', 'give', 'take', 'item')
STOP_OPS = ('shop', 'wander', 'inn', 'switch')
MAX_SEG = 25
SMALL_SCENE = 40


def parse_guide():
    src = open(GUIDE, encoding='utf-8').read()
    steps = []
    for m in re.finditer(r'\{ id = "([^"]+)", text = "([^"]*)", scene = "([^"]*)"(?:, place = "([^"]*)")?(.*?)\n    ref = "([^"]*)"',
                         src, re.S):
        body = m.group(5)
        done = re.search(r'done = \{([^}]*)\}', body)
        done = re.findall(r'"(0x[0-9a-f]+)"', done.group(1)) if done else []
        on = re.search(r'on = \{([^}]*)\}', body)
        on = re.findall(r'"!?(0x[0-9a-f]+)"', on.group(1)) if on else []
        steps.append({'id': m.group(1), 'text': m.group(2), 'scene': m.group(3), 'place': m.group(4) or '',
                      'done': [int(x, 16) for x in done], 'on': [int(x, 16) for x in on], 'ref': m.group(6),
                      'optional': 'optional = true' in body, 'auto': 'auto = true' in body})
    return steps


def load_scripts():
    """[(tag, 표시 tag, data, walk dict, names)]: 장면 스크립트와 거기서 부르는 하위 스크립트"""
    out = []
    allrec = {f: dict(ed4vm.records(f)) for f in ed4vm.FILES}
    subs = set()
    for f in ed4vm.FILES:
        for k, d in allrec[f].items():
            if not ed4vm.is_scene(d):
                continue
            tag = '%s#%d' % (f, k)
            roots = list(ed4vm.scene_roots(d))
            try:
                w = ed4vm.Dis(d).walk(roots)
            except Exception:
                continue
            names = name_table(d)
            out.append((tag, tag, d, w, names))
            for t in w.values():
                if ' subscript ' in t:
                    v = int(t.split('subscript ')[1].split()[0], 16)
                    subs.add((v >> 12, v & 0xfff, tag, tuple(names)))
    done = set()
    for fi, n, parent, names in sorted(subs):
        f = ed4vm.FILES[fi] if fi < len(ed4vm.FILES) else None
        d = allrec.get(f, {}).get(n) if f else None
        if d is None or (f, n, parent) in done:
            continue
        done.add((f, n, parent))
        try:
            w = ed4vm.Dis(d).walk([0])
        except Exception:
            continue
        out.append(('%s#%d' % (f, n), parent, d, w, list(names)))
    return out


def segments(w):
    keys = sorted(a for a in w if not w[a].startswith('!!'))
    segs, cur = [], []
    for a in keys:
        cur.append(a)
        if w[a].split()[-1:] == ['end'] or re.search(r'\s end\s*$', w[a]):
            segs.append(cur)
            cur = []
    if cur:
        segs.append(cur)
    return segs


def op_name(line):
    # "0x.. hex bytes    name args" → name
    parts = re.split(r'\s{2,}', line.strip(), maxsplit=1)
    return parts[1] if len(parts) > 1 else line


def seg_kind(w, seg):
    names = [op_name(w[a]) for a in seg]
    if any(n.startswith(STOP_OPS) for n in names):
        return 'stop'
    if any(n.startswith('text') for n in names):
        return 'text'
    if any(n.startswith('if') for n in names):
        return 'stop'
    return 'cut' if all(n.startswith(CUT_OPS) or n == 'end' for n in names) else 'stop'


def lines_of(d, w, seg_addrs, names, party):
    out = []
    spk = None
    for a in seg_addrs:
        o = d[a]
        if o == 0x12:
            k = d[a + 1]
            spk = names[k] if k < len(names) else None
        elif o == 0x13:
            spk = party.get(d[a + 1])
        elif o == 0x15:
            j = d.find(0, a + 1)
            spk = bytes(d[a + 1:j]).decode('cp949', 'replace').strip() or None
        elif o == 0x10:
            spk = None
        elif o == 0x0f:
            j = d.find(0, a + 1)
            raw = bytes(d[a + 1:j])
            if b'\x04' in raw:
                spk = None
            s = clean(raw.decode('cp949', 'replace'))
            if s:
                out.append((a, spk or '', s))
    return out


def guard_map(w):
    """[(시작, 끝, {플래그})]: if 로 갈리는 구간마다 시험하는 플래그.
    open_call·call 로 부르는 토막은 부르는 자리의 조건을 물려받음."""
    out = []
    for a, line in w.items():
        name = op_name(line)
        if not name.startswith('if'):
            continue
        m = re.search(r'@0x([0-9a-f]+)', name)
        if not m:
            continue
        t = int(m.group(1), 16)
        fl = {int(x, 16) for x in re.findall(r'(0x[0-9a-f]+) flag', name)}
        fl |= {int(x, 16) for x in re.findall(r'flag_(?:set|clear) (0x[0-9a-f]+)', name)}
        if t > a and fl:
            out.append((a, t, fl))
    keys = sorted(w)
    for _ in range(3):           # 부름이 겹친 것까지 몇 번 물려줌
        add = []
        for a, line in w.items():
            name = op_name(line)
            if name.startswith('if'):
                continue
            m = re.search(r'call @0x([0-9a-f]+)', name)
            if not m:
                continue
            g = guards_at(out, a)
            if not g:
                continue
            t = int(m.group(1), 16)
            i = next((k for k, x in enumerate(keys) if x >= t), None)
            if i is None:
                continue
            j = i
            while j < len(keys) and op_name(w[keys[j]]) != 'end':
                j += 1
            hi = keys[j] + 1 if j < len(keys) else t + 1
            add.append((t - 1, hi, g))
        out += [x for x in add if x not in out]
    return out


def guards_at(gm, a):
    g = set()
    for lo, hi, fl in gm:
        if lo < a < hi:
            g |= fl
    return g


def event_lines(d, w, addr, names, party):
    segs = segments(w)
    i = next((k for k, s in enumerate(segs) if addr in s), None)
    if i is None:
        return []
    lo = hi = i
    while lo > 0 and i - lo < MAX_SEG and seg_kind(w, segs[lo - 1]) != 'stop':
        lo -= 1
    while hi + 1 < len(segs) and hi - i < MAX_SEG and seg_kind(w, segs[hi + 1]) != 'stop':
        hi += 1
    addrs = [a for s in segs[lo:hi + 1] for a in s]
    return lines_of(d, w, addrs, names, party)


def whole_scene(scripts, tag, party):
    out = []
    for t, parent, d, w, names in scripts:
        if t == tag and parent == tag:
            out += lines_of(d, w, sorted(a for a in w if not w[a].startswith('!!')), names, party)
    for t, parent, d, w, names in scripts:
        if parent == tag and t != tag:
            out += lines_of(d, w, sorted(a for a in w if not w[a].startswith('!!')), names, party)
    return out


def main(outdir):
    party, _ = load_codes()
    snames = scene_names()
    scripts = load_scripts()
    steps = parse_guide()

    # flag_set 자리 색인
    fset = collections.defaultdict(list)
    for t, parent, d, w, names in scripts:
        for a, line in w.items():
            m = re.search(r'flag_set (0x[0-9a-f]+)', line)
            if m:
                fset[int(m.group(1), 16)].append((t, parent, a))
    smap = {(t, parent): (d, w, names) for t, parent, d, w, names in scripts}

    events = []   # (순서 이름, 단계, 장소, 메모, [(장면, 주소, 화자, 대사)])
    allrec = {f: dict(ed4vm.records(f)) for f in ed4vm.FILES}

    def event_scene(tag, talk_objs):
        """장면의 사건 스크립트(초기·매 프레임·애니·밟기, 말 걸기는 talk_objs 만)와 그 하위 스크립트 대사"""
        f, n = tag.split('#')
        d = allrec[f].get(int(n))
        if d is None or not ed4vm.is_scene(d):
            return []
        names = name_table(d)
        roots = [a for a, nm in ed4vm.scene_roots(d).items()
                 if not nm.startswith('talk') or int(nm[4:]) in talk_objs]
        try:
            w = ed4vm.Dis(d).walk(roots)
        except Exception:
            return []
        gm = guard_map(w)
        tr = [a for a, nm in ed4vm.scene_roots(d).items() if nm.startswith('talk') and int(nm[4:]) in talk_objs]
        try:
            tw = ed4vm.Dis(d).walk(tr) if tr else {}
        except Exception:
            tw = {}
        TARGET = -2      # 목표 인물 말 걸기에서 나온 줄 표시
        out = [(a, spk, s, tag, guards_at(gm, a) | ({TARGET} if a in tw else set())) for a, spk, s in lines_of(d, w, sorted(x for x in w if not w[x].startswith('!!')), names, party)]
        calls = collections.defaultdict(set)     # 하위 스크립트 → 부르는 자리의 조건 플래그
        for a, v in w.items():
            if ' subscript ' in v:
                calls[int(v.split('subscript ')[1].split()[0], 16)] |= guards_at(gm, a) | {-1} | ({TARGET} if a in tw else set())
        for t in sorted(calls):
            sf = ed4vm.FILES[t >> 12] if (t >> 12) < len(ed4vm.FILES) else None
            sd = allrec.get(sf, {}).get(t & 0xfff) if sf else None
            if sd is None:
                continue
            try:
                sw = ed4vm.Dis(sd).walk([0])
            except Exception:
                continue
            sgm = guard_map(sw)
            cg = calls[t] - {-1}
            out += [(a, spk, s, '%s#%d' % (sf, t & 0xfff), guards_at(sgm, a) | cg) for a, spk, s in
                    lines_of(sd, sw, sorted(x for x in sw if not sw[x].startswith('!!')), names, party)]
        return out

    def add_whole(label, tags, note, step=''):
        rows = []
        for tag in tags:
            for a, spk, s in whole_scene(scripts, tag, party):
                rows.append((tag, a, spk, s))
        events.append((label, step, ', '.join(snames.get(t, t) for t in tags), note, rows))

    for label, tags in OPENING:
        add_whole(label, tags, '오프닝 장면 전체')
    extra = {e[0]: e for e in EXTRA}
    src = open(GUIDE, encoding='utf-8').read()
    for st in steps:
        if st['id'] in extra:
            _, name, tags, note = extra[st['id']]
            add_whole(name, tags, note)
        want = [st['scene']] + [t for t in dict.fromkeys(re.findall(r'[A-J]#\d+', st['ref'])) if t != st['scene']]
        # 목표 인물(kind obj)의 말 걸기
        blk = src[src.index('id = "%s"' % st['id']):]
        blk = blk[:blk.index('ref = ')]
        objs = collections.defaultdict(set)
        for m in re.finditer(r'kind = "obj", n = (\d+)(?:[^}]*?scene = "([A-J]#\d+)")?', blk):
            objs[m.group(2) or st['scene']].add(int(m.group(1)))
        rows = []
        fl = set(st['on']) | set(st['done'])
        for tag in want:
            got = event_scene(tag, objs.get(tag, set()))
            small = len(got) <= SMALL_SCENE
            for a, spk, s2, root, g in got:
                # 줄이 많은 장면(마을)은 이 단계 플래그로 갈리는 줄만, 작은 장면(동굴·사건 장면)은 전부
                if not small and not (g & fl) and -2 not in g:
                    continue
                rows.append((tag if root == tag else '%s(%s)' % (tag, root), a, spk, s2, g - {-2}))
        note = []
        if st['optional']:
            note.append('선택')
        events.append((st['text'], st['id'], st['place'], ', '.join(note), rows))
    for label, tags in ENDING:
        add_whole(label, tags, '엔딩 장면 전체')

    # 한 줄이 여러 단계 장면에 걸리면, 그 줄을 가르는 조건 플래그가 단계의 on/done 플래그와 가장 많이 겹치는
    # 단계에 줌(같으면 앞 단계). 조건 플래그가 어느 단계와도 안 겹치면 처음 나온 단계.
    flags_of = {st['id']: set(st['on']) | set(st['done']) for st in steps}
    best = {}
    for i, (label, sid, place, note, rows) in enumerate(events):
        if not sid:
            continue
        for r in rows:
            key = (r[0], r[1], r[3])
            sc = len(r[4] & flags_of[sid])
            if key not in best or sc > best[key][0]:
                best[key] = (sc, i)
    events = [(label, sid, place, note,
               [r[:4] for r in rows if not sid or best[(r[0], r[1], r[3])][1] == i])
              for i, (label, sid, place, note, rows) in enumerate(events)]

    out, summ = [], []
    seen_text = set()
    for n, (label, sid, place, note, rows) in enumerate(events, 1):
        kept = 0
        for tag, a, spk, s in rows:
            dup = (spk, s) in seen_text
            seen_text.add((spk, s))
            if dup:
                continue
            kept += 1
            base = tag.split('(')[0]
            out.append({'고르기': '', '사건': n, '단계': sid, '사건 이름': label, '장소': place,
                        '장면': tag, '장면 이름': snames.get(base, ''), '주소': '%04x' % a,
                        '화자': spk, '대사': s})
        summ.append({'사건': n, '단계': sid, '사건 이름': label, '장소': place, '대사 수': kept, '메모': note})
    write_tsv(os.path.join(outdir, '스토리_후보.tsv'),
              ['고르기', '사건', '단계', '사건 이름', '장소', '장면', '장면 이름', '주소', '화자', '대사'], out)
    write_tsv(os.path.join(outdir, '스토리_사건.tsv'), ['사건', '단계', '사건 이름', '장소', '대사 수', '메모'], summ)
    print('사건', len(events), '대사', len(out), '대사 없는 사건', [s['단계'] or s['사건 이름'] for s in summ if not s['대사 수']])


if __name__ == '__main__':
    main(sys.argv[1])
