"""언어 표에 글이 없는 키 찾기: 화면에 나올 수 있는 한국어 글과 Lantern 문구를 모두 그 언어의 표와 맞춰 본다.

  python missing.py <언어> <모드 묶음 폴더> <글 목록.tsv> [<lua 폴더>]

글 목록은 그 묶음을 쓰는 데이터에서 뽑는다(창 안 뜸):
  lantern --headless --mod <묶음> --strings-dump <글 목록.tsv> --ticks 1
표: 언어팩\\<언어>\\*.tsv 다음에 묶음 lang\\<모드 id>\\<언어>.tsv. lua 폴더를 주면 Lantern 문구(ui_extract.py)도 본다.
출력: 줄마다 id, ko — 모드의 글이면 그 모드 lang\\<언어>.tsv 에 text 를 채워 넣으면 된다.
"""
import sys, os
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lang_common as C
import ui_extract as U


def ids_of(folder, names):
    return {r['id'] for f in names for r in C.read_tsv(os.path.join(folder, f)) if r.get('text')}


def main():
    lang, bundle, dump = sys.argv[1:4]
    d = os.path.join(HERE, lang)
    have = ids_of(d, [f for f in os.listdir(d) if f.endswith('.tsv')])
    known = ids_of(os.path.join(HERE, 'ko'), ['ds.tsv'])
    mods = os.path.join(bundle, 'lang')
    for m in os.listdir(mods) if os.path.isdir(mods) else []:
        have |= ids_of(os.path.join(mods, m), [lang + '.tsv'])
    need = {}
    for s in C.read_dump(dump):
        raw, _, key = s.raw.partition(b'\x0c')
        key = key.decode('ascii') or C.text_id(s)
        if C.has_korean(raw) and (s.kind != 'D' or key in known):     # ds 표에 없는 바이트는 글이 아님(표의 숫자)
            need.setdefault(key, C.ko_text(raw))
    if len(sys.argv) > 4:
        for f in sorted(os.listdir(sys.argv[4])):
            if f.endswith('.lua'):
                for v, _, _ in U.scan(os.path.join(sys.argv[4], f))[0]: need.setdefault('ui:' + U.ui_show(v), U.ui_show(v))
    lost = [k for k in need if k not in have]
    for k in lost: print(k + '\t' + need[k])
    print('글 %d, 빠짐 %d' % (len(need), len(lost)), file=sys.stderr)


if __name__ == '__main__':
    main()
