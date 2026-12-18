"""인물 후보 표(사용자가 넣기 칸에 0 표시)에서 사전에 넣을 인물을 골라 냄.

python -X utf8 select_people.py <사용자 표> <speakers.py 새 출력 폴더> <출력 폴더>

- 넣기 = 0 인 행만 인물로. 신·정령은 세계관 쪽으로 따로 뺌.
- 같은 사람으로 확인된 행은 합침(MERGE).
- 원작 화자로는 대사가 적어도 모드에서 대사가 있는 인물은 모드 대사도 붙임(MOD_LINES).
- 다른 대사에서 불린 수는 speakers.py 새 계산값(직함·경칭 뗀 이름으로 셈)으로 바꿈.
"""
import sys, os, re, collections

# 신·정령: 인물이 아니라 세계관 쪽. 세계관 표에는 둘가만 따로(정령들은 둘가 항목에서 다룸)
WORLD = ['오크툼신', '둘가', '네프티스', '이둔', '스코티아', '잘']
WORLD_ENTRIES = ['둘가']
# 단계별로 보이는 세계관 항목
WORLD_NOTES = {'둘가': '진실의 섬 옛 신앙 항목과 따로 둠. 둘이 같다고 밝혀지는 대사를 본 뒤 두 항목 끝에 그 대사를 붙이고 서로 이음'}
# 이름이 단계별로 바뀌는 인물
STAGED = {'매드람'}
# 같은 사람: 붙일 행 → 남길 행
MERGE = {'오레시아': '오레시아 원장', '노라': '노라 할머니'}
# 표에서 0 을 안 적었지만 여러 의뢰·이야기에 걸쳐 나와 넣는 인물
EXTRA = ['노라 할머니', '안젤라', '사가', '루카', '지작']
# 모드 대사: (모드 폴더, 표시 이름, {npc id: 인물})
MOD = r'D:\영웅전설 관련\모드\구4\초기시나리오_복원\mod.toml'
MOD_NAME = '초기 시나리오 복원'
MOD_SPEAKERS = {'npc:el_stew': '스튜워트', 'npc:bt': '스튜워트'}


def read_tsv(p):
    raw = open(p, 'rb').read()
    for enc in ('utf-8-sig', 'cp949'):
        try:
            t = raw.decode(enc)
            break
        except UnicodeDecodeError:
            pass
    rows = [l.split('\t') for l in t.splitlines() if l]
    head = rows[0]
    out = []
    for r in rows[1:]:
        r = [c[1:-1].replace('""', '"') if len(c) > 1 and c[0] == c[-1] == '"' else c for c in r]
        out.append(dict(zip(head, r + [''] * (len(head) - len(r)))))
    return head, out


def write_tsv(p, head, rows):
    with open(p, 'w', encoding='utf-8-sig', newline='') as f:
        f.write('\t'.join(head) + '\r\n')
        for r in rows:
            f.write('\t'.join(str(r.get(h, '')).replace('\t', ' ') for h in head) + '\r\n')


def mod_lines():
    """mod.toml 에서 MOD_SPEAKERS 화자 대사: [(인물, 장면, 대사)]
    이름 없는 { lines = [...] } 쪽은 바로 앞 화자의 다음 쪽."""
    out = []
    scene = ''
    cur = None
    for l in open(MOD, encoding='utf-8'):
        if l.startswith('[['):
            cur = None
        m = re.match(r'\s*scene\s*=\s*"([^"]+)"', l)
        if m:
            scene = m.group(1)
        m = re.search(r'\{ (?:speaker = "([^"]+)", )?lines = \[(.*?)\] \}', l)
        if not m:
            continue
        if m.group(1) is not None:
            cur = m.group(1)
        if cur in MOD_SPEAKERS:
            text = ' '.join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(2)))
            out.append((MOD_SPEAKERS[cur], scene, text))
    return out


def main(user_tsv, fresh_dir, outdir):
    head, user = read_tsv(user_tsv)
    _, fresh = read_tsv(os.path.join(fresh_dir, '인물_후보.tsv'))
    _, lines = read_tsv(os.path.join(fresh_dir, '화자_대사.tsv'))
    fresh = {r['인물']: r for r in fresh}
    mentions = {k: v['다른 대사에서 불린 수'] for k, v in fresh.items()}

    picked = [r['인물'] for r in user if r['넣기'].strip() == '0']
    people = [p for p in picked if p not in WORLD]
    people += [p for p in EXTRA if p not in people]
    for a, b in MERGE.items():
        if b in people and a not in people:
            people.append(a)

    by_person = collections.defaultdict(list)
    for l in lines:
        by_person[MERGE.get(l['인물'], l['인물'])].append(l)
    mods = mod_lines()

    rows = []
    rowmap = {r['인물']: r for r in user}
    for p in people:
        if p in MERGE:
            continue
        r = dict(rowmap[p])
        r['다른 대사에서 불린 수'] = mentions.get(p, r['다른 대사에서 불린 수'])
        for a, b in MERGE.items():
            if b == p:
                ra = rowmap[a]
                r['화자 이름들'] = ' / '.join(sorted(set(r['화자 이름들'].split(' / ')) | set(ra['화자 이름들'].split(' / '))))
                r['대사 수'] = int(r['대사 수']) + int(ra['대사 수'])
                r['장면 수'] = len({l['장면'] for l in by_person[p]})
                r['나오는 장면'] = ra['나오는 장면'] + ', ' + r['나오는 장면']
                r['확인할 것'] = '%s 행 합침' % a
        n = sum(1 for m in mods if m[0] == p)
        r['모드 대사 수'] = n or ''
        if n:
            r['확인할 것'] = (MOD_NAME + ' 대사 있음')
        notes = [n.strip() for n in r['확인할 것'].split(',') if n.strip()]
        notes = [n for n in notes if n != '정체 단계 확인' or p in STAGED]
        r['확인할 것'] = ', '.join(notes)
        r.pop('넣기', None)
        rows.append(r)
    cols = ['인물', '분류', '화자 이름들', '대사 수', '모드 대사 수', '장면 수', '다른 대사에서 불린 수',
            '나오는 장면', '예시 대사', '확인할 것']
    write_tsv(os.path.join(outdir, '인물_선정.tsv'), cols, rows)

    # 대표 대사 고르기용: 고른 인물의 대사 전부(원작 + 모드)
    lc = ['인물', '화자', '출처', '장면', '장면 이름', '대사']
    out = []
    for r in rows:
        p = r['인물']
        for l in by_person[p]:
            out.append({'인물': p, '화자': l['화자'], '출처': '원작', '장면': l['장면'],
                        '장면 이름': l['장면 이름'], '대사': l['대사']})
        for who, scene, text in mods:
            if who == p:
                out.append({'인물': p, '화자': who, '출처': MOD_NAME, '장면': scene,
                            '장면 이름': '', '대사': text})
    write_tsv(os.path.join(outdir, '인물_선정_대사.tsv'), lc, out)

    # 세계관: 신·정령
    wrows, wl = [], []
    for p in WORLD_ENTRIES:
        f = fresh.get(p)
        if not f:
            continue
        wrows.append({'항목': p, '분류': '신·정령', '대사 수': f['대사 수'], '장면 수': f['장면 수'],
                      '다른 대사에서 불린 수': f['다른 대사에서 불린 수'], '나오는 장면': f['나오는 장면'],
                      '예시 대사': f['예시 대사'], '확인할 것': WORLD_NOTES.get(p, '')})
        for l in by_person[p]:
            wl.append({'인물': p, '화자': l['화자'], '출처': '원작', '장면': l['장면'],
                       '장면 이름': l['장면 이름'], '대사': l['대사']})
    write_tsv(os.path.join(outdir, '세계관_후보.tsv'),
              ['항목', '분류', '대사 수', '장면 수', '다른 대사에서 불린 수', '나오는 장면', '예시 대사', '확인할 것'], wrows)
    write_tsv(os.path.join(outdir, '세계관_후보_대사.tsv'), lc, wl)
    print('인물', len(rows), '대사', len(out), '세계관', len(wrows), '모드 대사', len(mods))


if __name__ == '__main__':
    main(*sys.argv[1:4])
