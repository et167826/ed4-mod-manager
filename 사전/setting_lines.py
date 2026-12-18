"""인물 사전 설정 대사 후보: 인물의 정체·관계·직업·내력을 말해 주는 대사를 뽑음.

python -X utf8 setting_lines.py <사전 폴더> <speakers.py 새 출력 폴더>
  읽음: 인물_선정.tsv, 인물_선정_대사.tsv(본인 대사, 모드 대사 포함), 화자_대사.tsv(남의 대사)
  씀:   인물_설정_대사.tsv

- 본인 소개: 본인 대사 가운데 자기 이름·직함을 대거나 "나는/저는 …" 으로 자기를 설명하는 것
- 남의 설명: 다른 화자 대사 가운데 이 인물 이름과 관계·직업·내력 낱말이 같이 나오는 것
낱말 맞추기라 빠짐·잘못 걸림이 있음. 사람이 보고 고르는 후보 표.
"""
import sys, os, re, collections
from select_people import read_tsv, write_tsv

TITLES = {'선생', '원장', '교수', '사신관', '최고도사', '도사', '선원', '캡틴', '해적', '대상인', '암살자',
          '촌장', '할머니', '할아버지', '아저씨', '아줌마'}
# 관계·직업·내력·정체를 말할 때 흔한 낱말
DESC = ('딸', '아들', '아버지', '어머니', '아빠', '엄마', '부모', '형', '동생', '누나', '언니', '오빠', '남매', '할아버지',
        '할머니', '손자', '손녀', '조카', '스승', '제자', '사모님', '부인', '남편', '아내', '약혼', '친구', '동료', '부하',
        '주인', '집사', '왕', '왕녀', '왕자', '공주', '여왕', '공작', '귀족', '도사', '박사', '교수', '선생', '학자', '현자',
        '선장', '선원', '두목', '수령', '단장', '대장', '병사', '기사', '사제', '신관', '무녀', '수녀', '원장', '촌장',
        '상인', '작가', '기술자', '광부', '의사', '명의', '용병', '모험가', '마법사', '마술사', '도적', '해적', '암살자',
        '사교', '출신', '태생', '고향', '살고', '사는', '살던', '일하', '맡고', '맡은', '모시', '섬기', '키워', '길러',
        '소문', '유명', '전설', '옛날', '예전', '과거', '년 전', '어릴', '어렸', '태어', '죽었', '돌아가',
        '라는 사람', '라는 남자', '라는 여자', '라는 녀석', '라는 분', '라는 아이', '이라는')
SELF = re.compile(r'(^|[^가-힣])(나는|난|저는|전|내가|제가|내 이름|제 이름|이 몸|우리는)')
PART = r'(?:씨|님|군|양|경|아저씨|아줌마|할머니|할아버지|할아범|선생|교수|원장|이|가|은|는|을|를|의|에게|한테|와|과|도|에|라|이라|야|아|여|[^가-힣]|$)'


def cores(names):
    out = set()
    for n in names:
        if '의 ' in n:
            continue
        ws = [w for w in n.split() if w not in TITLES] or n.split()
        w = re.sub(r'[0-9]+세$', '', ws[-1])
        if len(w) > 2 and w[-1] == '경':
            w = w[:-1]
        out.add(w)
    return out


def name_rx(names):
    cs = cores(names)
    if not cs:
        return None
    alts = []
    for c in sorted(cs, key=len, reverse=True):
        if len(c) == 1:          # 한 글자 이름은 호칭이 붙은 것만
            alts.append(re.escape(c) + '(?=씨|님|아저씨|아줌마|군|양)')
        else:
            alts.append(re.escape(c) + '(?=' + PART + ')')
    return re.compile('(?<![가-힣])(?:' + '|'.join(alts) + ')')


def desc_hits(s):
    return [w for w in DESC if w in s]


def order(tag):
    m = re.match(r'([A-Z])#(\d+)', tag or '')
    return (m.group(1), int(m.group(2))) if m else ('~', 0)


def main(dict_dir, fresh_dir, self_cap=12, other_cap=20):
    _, people = read_tsv(os.path.join(dict_dir, '인물_선정.tsv'))
    _, own = read_tsv(os.path.join(dict_dir, '인물_선정_대사.tsv'))
    _, alll = read_tsv(os.path.join(fresh_dir, '화자_대사.tsv'))
    own_by = collections.defaultdict(list)
    for l in own:
        own_by[l['인물']].append(l)

    out = []
    for pr in people:
        p = pr['인물']
        names = [n.strip() for n in pr['화자 이름들'].split('/') if n.strip()]
        rx = name_rx(names + [p])
        mine = set(names) | {p}

        cand = []
        for l in own_by[p]:
            s = l['대사']
            named = bool(rx and rx.search(s))
            selfy = bool(SELF.search(s))
            d = desc_hits(s)
            score = (3 if named and selfy else 0) + (2 if selfy and d else 0) + (1 if named else 0) + min(len(d), 2)
            if (named and selfy) or (selfy and d):
                cand.append((score, '본인 소개', l))
        cand.sort(key=lambda c: (-c[0], -len(c[2]['대사'])))
        picked = cand[:self_cap]

        if rx:
            oc = []
            for l in alll:
                if l['화자'] in mine or l['인물'] == p:
                    continue
                s = l['대사']
                if not rx.search(s):
                    continue
                d = desc_hits(s)
                if not d:
                    continue
                oc.append((len(d), '남의 설명', l))
            oc.sort(key=lambda c: (-c[0], -len(c[2]['대사'])))
            # 같은 장면에 몰리지 않게 장면마다 셋까지
            per = collections.Counter()
            for c in oc:
                if len([x for x in picked if x[1] == '남의 설명']) >= other_cap:
                    break
                if per[c[2]['장면']] >= 3:
                    continue
                per[c[2]['장면']] += 1
                picked.append(c)

        # 걸린 것이 적으면 처음 나오는 대사 몇 줄로 채움
        if len(picked) < 3:
            got = {id(c[2]) for c in picked}
            first = sorted(own_by[p], key=lambda l: (l.get('출처') != '원작', order(l['장면'])))
            for l in first[:4 - len(picked)]:
                if id(l) not in got:
                    picked.append((0, '첫 등장', l))
        rank = {'본인 소개': 0, '첫 등장': 1, '남의 설명': 2}
        picked.sort(key=lambda c: (rank[c[1]], order(c[2]['장면'])))
        for score, kind, l in picked:
            out.append({'고르기': '', '인물': p, '종류': kind, '화자': l['화자'],
                        '출처': l.get('출처') or '원작', '장면': l['장면'], '장면 이름': l['장면 이름'],
                        '걸린 낱말': ', '.join(desc_hits(l['대사'])[:4]), '대사': l['대사']})
    cols = ['고르기', '인물', '종류', '화자', '출처', '장면', '장면 이름', '걸린 낱말', '대사']
    write_tsv(os.path.join(dict_dir, '인물_설정_대사.tsv'), cols, out)
    c = collections.Counter(r['인물'] for r in out)
    print('후보', len(out), '인물', len(c), '없음', [pr['인물'] for pr in people if not c[pr['인물']]])


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
