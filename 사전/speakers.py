"""구4 인물 사전 후보 표: 대사창 이름표(화자)를 전 장면·보조 스크립트에서 모아 센다.

화자 = op 12(장면 이름표 k번째) / op 13(파티 k번) / op 15(이름 문자열). 대사 = op 0f.
스크립트를 흐름대로 읽은 op 자리(ed4vm.Dis.walk)를 주소 순으로 훑어, 대사 앞의 마지막
화자를 그 대사의 화자로 본다(op 10 창 닫기에서 끊음). 별칭 묶음은
PSP판_일러스트\\인물_코드.tsv 의 speaker_aliases 를 쓴다.

사용: python -X utf8 speakers.py <출력 폴더>
출력: 인물_후보.tsv (UTF-8 BOM), 화자_대사.tsv (화자별 대사 전부, 대표 대사 고를 때 씀)
"""
import sys, os, re, struct, collections
sys.path.insert(0, r'D:\영웅전설 관련\도구\구4_도구\스크립트VM')
sys.path.insert(0, r'D:\영웅전설 관련\도구\구4_도구')
import ed4vm

CODES = r'D:\영웅전설 관련\영웅전설 설정\4편 관련\PSP판_일러스트\인물_코드.tsv'
SCENE_NAMES = r'D:\영웅전설 관련\도구\구4_엔진\lua\scene_names.lua'

# 일반 화자: 이름표의 낱말을 이 낱말들로만 쪼갤 수 있으면 직함·호칭뿐인 화자로 본다
# ("노라 할머니"·"카보촌장"처럼 고유 이름이 붙은 것은 이름 있는 인물).
WORDS = set("""
사람 사람들 남자 남자들 여자 여성 남성 아이 여자아이 소년 소녀 노인 할머니 할아버지 아저씨 아주머니 아줌마
병사 경비병 경비 경비원 위병 승병 신관 신관장 사신관 수도사 수녀 승려 선원 주인 안주인 점원 직원 계원 상인 대상인
손님 여행자 모험가 모험자 기사 마법사 학생 광부 어부 농부 해적 도적 산적 부하 두목 두령 시녀 하녀 메이드
요리사 청년 젊은이 아가씨 처녀 꼬마 아기 어린 젊은 귀여운 한심한 엄마 아빠 어머니 아버지 형 누나 언니 오빠
목소리 소리 비명 남편 아내 부인 친구 사내 녀석 노파 대장 대원 마을 마을사람 마을사람들 주민 촌장 장로 왕 왕비
공주 왕자 대신 재상 장관 문지기 경관 보초 파수꾼 사냥꾼 나무꾼 묘지기 호위 일동 승객 승객들 해설 정보상
정보원 도박사 박사 관리 관리관 관리계 광산 사무원 조사원 사서관 판매원 티켓 접수 안내양 알선원 고양이 개
술집 선원술집 도구점 무기점 무기상 도구상 여관 의 들 계
""".split())


def segmentable(t):
    if not t:
        return True
    return any(t.startswith(w) and segmentable(t[len(w):]) for w in WORDS)


def generic(n):
    n = re.sub(r'[A-Za-z0-9]+$', '', n)
    return all(segmentable(t) for t in n.split())


def is_document(n):
    return n[:1] in '<[「'


def scene_names():
    out = {}
    for m in re.finditer(r'\["([A-J]#\d+)"\]\s*=\s*"([^"]*)"', open(SCENE_NAMES, encoding='utf-8').read()):
        out[m.group(1)] = m.group(2)
    return out


def load_codes():
    party, alias = {}, {}
    rows = open(CODES, encoding='utf-8-sig').read().splitlines()
    head = rows[0].split('\t')
    for r in rows[1:]:
        c = dict(zip(head, r.split('\t')))
        names = [s.strip() for s in c['speaker_aliases'].split('/') if s.strip()]
        for n in names:
            alias[n] = c['name']
        if c['code'].startswith('c'):
            party[int(c['code'][1:])] = c['name']
    return party, alias


def name_table(d):
    o = struct.unpack_from('<H', d, 34)[0]
    out = []
    while o < len(d):
        j = d.find(0, o)
        if j < 0:
            break
        out.append(bytes(d[o:j]).decode('cp949', 'replace'))
        o = j + 1
        if len(out) > 120:
            break
    return out


def clean(s):
    s = re.sub(r'[\x00-\x1f]', ' ', s)
    s = s.replace('^', '').replace('|', '')
    return re.sub(r'\s+', ' ', s).strip()


def scan(tag, d, roots, names, party, out):
    """out: list of (tag, speaker, text)."""
    ds = ed4vm.Dis(d)
    try:
        lines = ds.walk(roots)
    except Exception:
        return
    spk = None
    for a in sorted(lines):
        if lines[a].startswith('!!'):
            continue
        o = d[a]
        if o == 0x12:
            k = d[a + 1]
            spk = names[k] if k < len(names) else '?%d' % k
        elif o == 0x13:
            spk = party.get(d[a + 1], '파티%d' % d[a + 1])
        elif o == 0x15:
            j = d.find(0, a + 1)
            spk = bytes(d[a + 1:j]).decode('cp949', 'replace').strip() or None
        elif o == 0x10:
            spk = None
        elif o == 0x0f:
            j = d.find(0, a + 1)
            raw = bytes(d[a + 1:j])
            if b'\x04' in raw:          # 이름 줄 지움: 그 뒤는 이름 없는 서술
                spk = None
            out.append((tag, spk, clean(raw.decode('cp949', 'replace'))))


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    party, alias = load_codes()
    snames = scene_names()
    texts = []
    allrec = {f: dict(ed4vm.records(f)) for f in ed4vm.FILES}
    subs = set()
    for f in ed4vm.FILES:
        for k, d in allrec[f].items():
            if not ed4vm.is_scene(d):
                continue
            tag = '%s#%d' % (f, k)
            roots = ed4vm.scene_roots(d)
            names = name_table(d)
            scan(tag, d, list(roots), names, party, texts)
            for t in ed4vm.Dis(d).walk(list(roots)).values():
                if ' subscript ' in t:
                    v = int(t.split('subscript ')[1].split()[0], 16)
                    subs.add((v >> 12, v & 0xfff, tag, tuple(names)))
    for fi, n, parent, names in sorted(subs):
        f = ed4vm.FILES[fi] if fi < len(ed4vm.FILES) else None
        d = allrec.get(f, {}).get(n) if f else None
        if d is not None:
            scan(parent, d, [0], list(names), party, texts)
    # 같은 대사가 여러 길로 읽힌 것은 한 번만
    seen, uniq = set(), []
    for t in texts:
        if t not in seen:
            seen.add(t); uniq.append(t)
    texts = uniq

    by = collections.defaultdict(lambda: {'lines': 0, 'scenes': collections.Counter(), 'sample': ''})
    for tag, spk, s in texts:
        if not spk or not s:
            continue
        e = by[spk]
        e['lines'] += 1
        e['scenes'][tag] += 1
        if not e['sample'] or (len(e['sample']) < 12 and len(s) > len(e['sample'])):
            e['sample'] = s[:60]
    all_text = [s for _, _, s in texts]

    def core(name):
        # 직함·경칭을 뗀 이름: "사신관 볼게이드" → 볼게이드, "카라무스 선생" → 카라무스, "베리어스경" → 베리어스
        # "마일의 아버지"처럼 남에 기대는 이름은 통째로
        if '의 ' in name:
            return name
        titles = {'선생', '원장', '교수', '사신관', '최고도사', '도사', '선원', '캡틴', '해적', '대상인', '암살자', '촌장'}
        ws = [w for w in name.split() if not generic(w) and w not in titles] or [name]
        w = re.sub(r'\(.*?\)|[0-9]+세$', '', ws[-1])
        if len(w) > 2 and w[-1] in '경님씨공':
            w = w[:-1]
        return w

    def mentions(names):
        keys = {core(n) for n in names} | set(names)
        keys = {k for k in keys if len(k) >= 2}
        return sum(1 for s in all_text if any(k in s for k in keys))

    # 묶음: 인물_코드.tsv 별칭, "X의 목소리" → X, "직함 X" → X (X 가 다른 화자 이름일 때)
    def group_of(spk):
        if spk in alias:
            return alias[spk]
        m = re.fullmatch(r'(.+)의 목소리', spk)
        if m and m.group(1) in by:
            return group_of(m.group(1))
        parts = spk.split()
        if len(parts) > 1 and parts[-1] in by and len(parts[-1]) >= 2 and not generic(parts[-1]):
            return group_of(parts[-1])
        return spk

    groups = collections.defaultdict(list)
    for spk in by:
        groups[group_of(spk)].append(spk)

    rows = []
    for person, spks in groups.items():
        lines = sum(by[s]['lines'] for s in spks)
        scenes = collections.Counter()
        for s in spks:
            scenes.update(by[s]['scenes'])
        is_party = person in party.values()
        doc = all(is_document(s) for s in spks)
        gen = not is_party and person not in alias.values() and (doc or all(generic(s) for s in spks))
        kind = '파티' if is_party else '책·글' if doc else '일반 화자' if gen else '이름 있는 인물'
        notes = []
        if len(spks) > 1:
            notes.append('별칭 여럿')
        if any(re.search(r'의문|수수께끼|정체|\?|유령|목소리|그림자', s) for s in spks):
            notes.append('정체 단계 확인')
        if lines <= 2 and not is_party and not gen:
            notes.append('대사 적음')
        first = sorted(scenes, key=lambda t: (t[0], int(t.split('#')[1])))
        shown = ', '.join(('%s %s' % (t, snames.get(t, ''))).strip() for t in first[:3])
        if len(first) > 3:
            shown += ' 외 %d곳' % (len(first) - 3)
        sample = max((by[s]['sample'] for s in spks), key=len)
        rows.append({
            '넣기': '' if not gen else 'X',
            '인물': person, '분류': kind, '화자 이름들': ' / '.join(sorted(spks)),
            '대사 수': lines, '장면 수': len(scenes), '다른 대사에서 불린 수': mentions(spks) if not gen else mentions([person]),
            '나오는 장면': shown, '예시 대사': sample, '확인할 것': ', '.join(notes),
        })
    # 비슷한 이름(한쪽이 다른 쪽을 품음, 또는 같은 길이에 한 글자만 다름): 같은 사람인지 확인
    named = [r for r in rows if r['분류'] in ('파티', '이름 있는 인물')]
    def bare(n):
        return re.sub(r'[\s()0-9세]', '', n)
    for r in named:
        a = bare(r['인물'])
        sim = []
        for q in named:
            b = bare(q['인물'])
            if q is r or len(a) < 2 or len(b) < 2:
                continue
            if (a in b or b in a) or (len(a) == len(b) >= 3 and sum(x != y for x, y in zip(a, b)) == 1):
                sim.append(q['인물'])
        odd = [ch for ch in r['인물'] if '가' <= ch <= '힣' and ch.encode('cp949')[0] < 0xb0]
        if odd:
            r['확인할 것'] = ', '.join(filter(None, [r['확인할 것'], '이름 글자 깨짐 의심']))
        if sim:
            r['확인할 것'] = ', '.join(filter(None, [r['확인할 것'], '비슷한 이름: ' + ' / '.join(sim)]))
    order = {'파티': 0, '이름 있는 인물': 1, '일반 화자': 2, '책·글': 3}
    rows.sort(key=lambda r: (order[r['분류']], -r['대사 수']))
    cols = ['넣기', '인물', '분류', '화자 이름들', '대사 수', '장면 수', '다른 대사에서 불린 수', '나오는 장면', '예시 대사', '확인할 것']
    with open(os.path.join(outdir, '인물_후보.tsv'), 'w', encoding='utf-8-sig', newline='') as fo:
        fo.write('\t'.join(cols) + '\r\n')
        for r in rows:
            fo.write('\t'.join(str(r[c]).replace('\t', ' ') for c in cols) + '\r\n')
    with open(os.path.join(outdir, '화자_대사.tsv'), 'w', encoding='utf-8-sig', newline='') as fo:
        fo.write('인물\t화자\t장면\t장면 이름\t대사\r\n')
        for tag, spk, s in texts:
            if spk and s:
                fo.write('\t'.join([alias.get(spk, spk), spk, tag, snames.get(tag, ''), s]) + '\r\n')
    c = collections.Counter(r['분류'] for r in rows)
    print('대사', len(texts), '인물 행', len(rows), dict(c))


if __name__ == '__main__':
    main(sys.argv[1])
