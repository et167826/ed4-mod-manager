"""Lantern 용 한국어 수정 모드 만들기: 오역 수정 모드 + 맞춤법 표를 한 모드로.

  python -X utf8 lantern_merge.py <원본 게임 폴더> <오역_수정 폴더> <맞춤법 표,...(맞춤법_수정\\맞춤법_표.tsv(대사, spell_pack.py),맞춤법_아이템.tsv(아이템 설명))> <출력 모드 폴더> <lantern.exe> [--tmp <임시 폴더>]

원본 게임 폴더 = DAT 와 HANGUL.FNT 가 다 있는 폴더(글 목록을 뽑을 때 씀).
오역 수정의 원고(mod.toml)는 DOS 용 그대로 두고, Lantern 쪽은 이것으로 다시 만든다.

출력 모드(id lantern-korean-fix):
  mod.toml          오역 수정의 [[patch]]·[[obj_name]], 말하는 사람을 나누는 [[text]] (한국어 팩으로 못 하는 것만 DAT 로)
  lang/ko_fix.tsv   id, kind, ko, text, spell — 원본 글 키 → 고친 한국어. 맞춤법 표(kind spell) 위에 오역 수정 [[text]] 의 글
                    (kind mistranslation, 같은 줄이면 오역 수정). lantern.ini spelling=0 은 spell 만 끈다.
                    spell = 같은 줄에 맞춤법 고침도 있고 오역 수정이 글귀 바꾸기(mistrans_gen EXTRA)뿐일 때, 둘 다 고친 글
                    (맞춤법을 켜면 이것, 끄면 text)
  lang/ja.tsv       오역 수정의 일본어 표
  lang/ko.tsv       이 모드의 DAT 가 바꾼 글의 키 (mod_lang.py)
한국어 팩(언어팩 build.py ko)은 lang/order.txt 순서로 고침 층과 DAT 를 쌓아 뒤의 것을 쓴다.
"""
import os, sys, re, shutil, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
LANGDIR = os.path.join(TOOLS, '언어팩')
sys.path.insert(0, LANGDIR)
import lang_common as C

MOD_ID = 'lantern-korean-fix'
VERSION = '1.0.0'
HEADER = '''id      = "%s"
name    = "한국어 수정 (Lantern: 오역 수정 + 맞춤법)"
version = "%s"
game    = "구4-DOS-한국판"
requires  = []
conflicts = ["mistranslation-fix"]

# Lantern 전용. 오역 수정(mistranslation-fix)과 맞춤법·띄어쓰기 수정을 합친 모드입니다.
# 대사 고침은 lang/ko_fix.tsv(원본 글 키 → 고친 한국어)로 Lantern 한국어 팩에 들어가고, DAT 는 거의 그대로입니다.
# 여기 남은 항목은 한국어 팩으로 할 수 없는 것(이름표, 오프닝·엔딩, 아이템·몬스터 이름, 말하는 사람 나눔)입니다.
# 오역 수정 번역은 Claude(Anthropic의 AI)가 했고, 모드 제작자는 번역에 손대지 않았습니다.
# 맞춤법·띄어쓰기도 Claude 가 고쳤습니다(대화창 한 줄 56바이트 안, 쪽 수는 원래대로).
# 생성: 도구\\구4_도구\\맞춤법\\lantern_merge.py (원고: 오역_수정\\mod.toml, 맞춤법 후보_전체.tsv)
'''


def blocks(text):
    """mod.toml → (머리, [(종류, 블록 글)]). 블록 바로 앞의 주석·빈 줄은 그 블록에 붙인다."""
    lines = text.split('\n')
    heads = [i for i, l in enumerate(lines) if re.match(r'\[\[\w+\]\]\s*$', l)]
    starts = []
    for h in heads:
        s = h
        while s > 0 and (lines[s - 1].startswith('#') or not lines[s - 1].strip()): s -= 1
        starts.append(s)
    out = []
    for n, (s, h) in enumerate(zip(starts, heads)):
        e = starts[n + 1] if n + 1 < len(starts) else len(lines)
        out.append((lines[h].strip()[2:-2], '\n'.join(lines[s:e]).rstrip() + '\n'))
    return '\n'.join(lines[:starts[0]] if starts else lines), out


def field(block, name):
    m = re.search(r'^%s\s*=\s*"([^"]*)"' % name, block, re.M)
    return m.group(1) if m else None


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', **kw)
    if r.returncode != 0:
        sys.exit('실패: %s\n%s\n%s' % (' '.join(cmd), r.stdout[-1500:], r.stderr[-1500:]))
    return r.stdout


def build_dump(game, mod, out, exe):
    """모드 하나만 묶은 DAT 와 그 글 목록(lang/strings.tsv), text_origins.tsv."""
    os.makedirs(out, exist_ok=True)
    run([sys.executable, '-X', 'utf8', os.path.join(TOOLS, 'ed4mm.py'), 'build', game, out, mod])
    dump = os.path.join(out, 'lang', 'strings.tsv')
    if os.path.exists(dump): os.replace(dump, dump + '.old')
    subprocess.run([exe, '--data', game, '--mod', out, '--headless', '--strings-dump', dump],
                   cwd=os.path.dirname(exe), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not os.path.exists(dump): sys.exit('글 목록을 못 뽑음: ' + exe)
    return dump, os.path.join(out, 'lang', 'text_origins.tsv')


def main():
    game, src, dst, exe = (os.path.abspath(sys.argv[i]) for i in (1, 2, 4, 5))
    spells = [os.path.abspath(p) for p in sys.argv[3].split(',')]
    tmp = os.path.abspath(sys.argv[sys.argv.index('--tmp') + 1]) if '--tmp' in sys.argv else \
        os.path.join(os.path.dirname(os.path.dirname(TOOLS)), '임시', 'lantern', 'lantern_merge')

    # 1) 오역 수정만 빌드: [[text]]·[[obj_name]] 이 바꾼 원본 글의 키와 새 한국어
    _, origins_p = build_dump(game, src, os.path.join(tmp, 'mistranslation'), exe)
    origins = [r for r in C.read_tsv(origins_p) if r['mod'] == 'mistranslation-fix']
    src_ko = {r['id']: r for r in C.read_tsv(os.path.join(src, 'lang', 'ko.tsv'))}

    # 2) mod.toml: DAT 로 남길 것만
    head, bl = blocks(open(os.path.join(src, 'mod.toml'), encoding='utf-8').read())
    version = VERSION
    keep, kept_text = [], []
    for kind, b in bl:
        if kind == 'text' and 'speaker' not in b: continue
        keep.append(b)
        if kind == 'text': kept_text.append((field(b, 'scene'), field(b, 'expect')))
    in_dat = set()                                   # DAT 가 고치는 원본 글: 한국어 팩으로 다시 덮지 않음
    for r in origins:
        rec = r['key'].split('@')[0]
        if '@' not in r['key'] or any(rec == sc and ex in r['ko'] for sc, ex in kept_text): in_dat.add(r['key'])
    from_origin = {r['key'] for r in origins}
    in_dat |= {k for k in src_ko if k not in from_origin}          # [[patch]] 가 고친 글

    # 3) 고침 표: 맞춤법 위에 오역 수정
    fix = {}
    for r in (r for sp in spells for r in C.read_tsv(sp)): fix[r['id']] = dict(id=r['id'], ko=r['ko'], text=r['text'], kind='spell', spell='')
    sys.path.insert(0, TOOLS)
    from mistrans_gen import EXTRA                   # 같은 오기 바꾸기 (위치, 옛 글귀, 새 글귀)
    terms = {}
    for k, a, b, _ in EXTRA: terms.setdefault(k, []).append((a, b))
    over = 0; kept = 0; dropped = []
    for r in origins:
        k = r['key']
        if k in in_dat: continue
        new = r['ko'].rstrip(' ')
        alt = ''                                     # 맞춤법까지 고친 글: 오역 수정이 글귀 바꾸기뿐이면 맞춤법 글에도 같은 바꾸기
        if k in fix:
            over += 1
            sp = fix[k]
            t, u = sp['ko'], sp['text']
            for a, b in terms.get(k, []): t, u = t.replace(a, b), u.replace(a, b)
            if terms.get(k) and t.rstrip(' ') == new and all(b in u for _, b in terms[k]): alt = u; kept += 1
        old = fix.get(k, {}).get('ko')
        fix[k] = dict(id=k, ko=old or '', text=new, kind='mistranslation', spell=alt)
    for k in sorted(in_dat & set(fix)):
        dropped.append(k); del fix[k]
    van = {C.text_id(s): C.ko_text(s.raw) for s in C.read_dump(os.path.join(LANGDIR, '원본_글목록.tsv'))}
    for r in fix.values():
        if not r['ko']: r['ko'] = van.get(r['id'], '')

    # 4) 쓰기
    os.makedirs(os.path.join(dst, 'lang'), exist_ok=True)
    with open(os.path.join(dst, 'mod.toml'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(HEADER % (MOD_ID, version) + '\n' + '\n'.join(keep))
    C.write_tsv(os.path.join(dst, 'lang', 'ko_fix.tsv'), ['id', 'kind', 'ko', 'text', 'spell'],
                list(fix.values()))
    shutil.copy2(os.path.join(src, 'lang', 'ja.tsv'), os.path.join(dst, 'lang', 'ja.tsv'))
    C.write_tsv(os.path.join(dst, 'lang', 'ko.tsv'), ['id', 'where', 'text'],
                [r for k, r in src_ko.items() if k in in_dat])

    # 5) 이 모드만 빌드해 ko.tsv 키 맞추기
    dump, origins2 = build_dump(game, dst, os.path.join(tmp, 'merged'), exe)
    print(run([sys.executable, '-X', 'utf8', os.path.join(LANGDIR, 'mod_lang.py'), dst, dump, '--origins', origins2]).rstrip())
    print('mod.toml 블록 %d/%d (text %d), ko_fix %d (오역 수정이 맞춤법을 덮음 %d, 그중 맞춤법 글도 둠 %d), DAT 쪽 글 %d, 맞춤법을 뺀 DAT 줄 %d %s' % (
        len(keep), len(bl), len(kept_text), len(fix), over, kept, len(in_dat), len(dropped), ' '.join(dropped)))


if __name__ == '__main__':
    main()
