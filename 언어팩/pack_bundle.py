"""설치 묶음(ed4mm build 출력)에 그 묶음 전용 언어 팩을 만들어 넣기.

  python pack_bundle.py <원본 ED4 폴더> <묶음 폴더> <lantern.exe>

원본 폴더에 게임 전체(HANGUL.FNT 등)가 없으면(ed4mm_원본백업처럼 DAT 만) lantern.ini 의 data_dir 를 쓴다.
1) lantern --data <원본> --mod <묶음> --headless --strings-dump <묶음>\\lang\\strings.tsv  (첫 줄 #digest)
2) 언어팩\\<언어>\\ 표가 있는 언어마다 build.py <언어> <묶음>\\lang\\<언어> --dump … --mods <묶음> --lua <exe 폴더>\\lua
엔진은 쓰는 모드 묶음의 lang\\<언어>\\ 를 먼저 읽으므로(lua/lang.lua) 묶음과 팩이 늘 같이 다닌다.
ed4mm.py build --lantern <exe> 가 묶음을 쓴 뒤 이것을 부른다."""
import os, sys, subprocess, time

HERE = os.path.dirname(os.path.abspath(__file__))
LANGS = ('ja', 'ko')        # 언어팩\<언어>\ 표가 있는 언어


def ini_data_dir(exe):
    """lantern.exe 옆 lantern.ini 의 data_dir (상대 경로는 exe 폴더 기준)"""
    p = os.path.join(os.path.dirname(exe), 'lantern.ini')
    if not os.path.exists(p): return None
    for line in open(p, encoding='utf-8', errors='replace'):
        k, _, v = line.partition('=')
        if k.strip().replace('_', '-') in ('data-dir', 'data') and v.strip():
            v = v.strip()
            return v if os.path.isabs(v) else os.path.join(os.path.dirname(exe), v)
    return None


def build_packs(vanilla, bundle, exe):
    vanilla, bundle, exe = (os.path.abspath(p) for p in (vanilla, bundle, exe))
    if not os.path.exists(os.path.join(vanilla, 'HANGUL.FNT')):
        vanilla = ini_data_dir(exe) or vanilla
    d = os.path.join(bundle, 'lang')
    os.makedirs(d, exist_ok=True)
    dump = os.path.join(d, 'strings.tsv')
    t0 = time.time() - 1
    subprocess.run([exe, '--data', vanilla, '--mod', bundle, '--headless', '--strings-dump', dump],
                   cwd=os.path.dirname(exe), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not os.path.exists(dump) or os.path.getmtime(dump) < t0:
        raise RuntimeError('글 목록을 못 뽑음: %s --data %s --strings-dump (게임 전체 폴더가 필요)' % (exe, vanilla))
    lua = os.path.join(os.path.dirname(exe), 'lua')
    for lang in LANGS:
        if not os.path.isdir(os.path.join(HERE, lang)): continue
        cmd = [sys.executable, '-X', 'utf8', os.path.join(HERE, 'build.py'), lang, os.path.join(d, lang),
               '--dump', dump, '--mods', bundle]
        if os.path.isdir(lua): cmd += ['--lua', lua]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        print(r.stdout.rstrip())
        if r.returncode != 0:
            raise RuntimeError('언어 팩 %s 실패: %s' % (lang, r.stderr.strip()[-500:]))


if __name__ == '__main__':
    build_packs(*sys.argv[1:4])
