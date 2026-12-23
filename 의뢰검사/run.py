"""의뢰 길잡이 마커 검사: 모든 의뢰의 단계마다, 관련 장면의 입구마다 마커가 어디 찍히는지 뽑아 기준과 비교.

  python -X utf8 run.py          지금 엔진 소스의 lua 로 뽑아 기준.tsv 와 비교
  python -X utf8 run.py 기준     뽑은 것을 새 기준으로
  python -X utf8 run.py 단계     세이브에서 의뢰 단계를 다시 만듦 (의뢰가 바뀌는 모드를 넣었을 때)
  python -X utf8 run.py --lua 폴더   다른 lua 폴더로

단계.tsv 는 한 번 만든 뒤 그대로 씀(길잡이가 바뀌어도 같은 상황으로 비교). 세이브/ 에 새 세이브를 넣으면
그 세이브 그대로의 마커도 함께 비교. 게임 창은 띄우지 않고, 시연판 폴더는 읽기만 함.
"""
import collections, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DEMO = ROOT / "게임/Lantern 시연"
WORK = ROOT / "임시/lantern/의뢰검사"
SAVES = HERE / "세이브"
STAGES, ENTR, BASE, NOW = (HERE / n for n in ("단계.tsv", "입구.tsv", "기준.tsv", "지금.tsv"))
JOBS, BATCH = 12, int(os.environ.get("BATCH", 25))

def engine(*args, timeout=900):
    return subprocess.run([str(WORK / "lantern.exe"), "--headless", "--fast", "1", "--ticks", "5", *map(str, args)],
                          cwd=WORK, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)

def prepare(lua):
    WORK.mkdir(parents=True, exist_ok=True)
    for p in [DEMO / "lantern.exe", DEMO / "lantern.ini", *DEMO.glob("*.dll")]:
        shutil.copy2(p, WORK / p.name)
    for d in ("data", "mods", "lang"):
        shutil.copytree(DEMO / d, WORK / d, dirs_exist_ok=True)
    shutil.copytree(lua, WORK / "lua", dirs_exist_ok=True)
    shutil.copytree(SAVES, WORK / "saves", dirs_exist_ok=True)
    (WORK / "cache").mkdir(exist_ok=True)
    engine("--guide-cache-build", 1, "--log", "cache.log")
    with open(WORK / "lua/main.lua", "ab") as f:
        f.write((HERE / "check.lua").read_bytes())

def check(mode, name, *args, timeout=900):
    # 엔진에 주는 경로는 작업 폴더 안의 이름으로 (한글 경로를 못 여는 곳이 있음)
    out = WORK / name
    out.unlink(missing_ok=True)
    engine("--check", mode, "--check-saves-dir", "saves", "--check-out", name, "--log", name + ".log", *args, timeout=timeout)
    rows = [l.split("\t") for l in out.read_text("utf-8", "replace").split("\n") if l] if out.exists() else [["FATAL", "결과 없음"]]
    for r in rows:
        if r[0] == "FATAL": sys.exit("엔진 오류: " + r[1] + "  " + str(out) + ".log")
    return rows

def write(path, head, rows):
    path.write_text("\ufeff" + "\n".join("\t".join(r) for r in [head, *rows]) + "\n", "utf-8", newline="\n")

def read(path):
    return [l.split("\t") for l in path.read_text("utf-8-sig").split("\n")[1:] if l]

def saves():
    return sorted(p.name for p in SAVES.glob("ED4_S*.DAT"))

def make_stages():
    rows = check("stages", "stages.txt", "--check-saves", ",".join(saves()))
    tags = {(r[1], r[2]): r[5] for r in rows if r[0] == "END"}
    for r in rows:
        if r[0] == "END" and r[3] != "끝남": print("끝까지 이어지지 않은 의뢰:", r[1], "장", r[2])
        if r[0] in ("WHY", "NOBASE"): print("  ", *r)
    st = [[*r[1:], tags[r[1], r[3]]] for r in rows if r[0] == "STAGE"]
    write(STAGES, ["의뢰", "이름", "장", "세이브 고른 까닭", "바탕 세이브", "단계", "앞 단계", "한 일", "의뢰 상태", "바꾼 것", "장면"], st)
    write(ENTR, ["장면", "입구", "선 자리"], [r[1:] for r in rows if r[0] == "ENTR"])
    print(len({r[0] for r in st}), "개 의뢰,", len(st), "단계")

def cases():
    en = collections.defaultdict(list)
    for t, k, at in read(ENTR): en[t].append((k, at))
    out = []
    for job, title, ch, how, save, no, par, by, state, chg, tags in read(STAGES):
        for t in tags.split():
            for k, at in en.get(t) or [("0", "")]:
                out.append([f"{job}/{ch}/{no}/{t}/{k}@{at}", save, chg, t, k, at])
    for s in saves(): out.append(["세이브/" + s, s, "", "", "", ""])
    return out

def marks():
    todo = cases()
    # 한 번 띄운 엔진에 몇 가지씩만: 오래 이어 돌리면 앞 경우의 것이 남아 섞임
    def part(i):
        name, some = f"p{i}", todo[i:i + BATCH]
        (WORK / f"{name}.tsv").write_text("\n".join("\t".join(c) for c in some) + "\n", "utf-8", newline="\n")
        try:
            rows = check("marks", f"{name}.txt", "--check-in", f"{name}.tsv", timeout=60)
        except subprocess.TimeoutExpired:
            rows = []
        return {r[0]: r for r in rows if r[4] != "ERROR"}
    by = {}
    with ThreadPoolExecutor(JOBS) as ex:
        for d in ex.map(part, range(0, len(todo), BATCH)): by.update(d)
    # 멈추거나 오류가 난 것은 하나씩 새로 띄워 다시
    for c in todo:
        if c[0] not in by:
            (WORK / "again.tsv").write_text("\t".join(c) + "\n", "utf-8", newline="\n")
            by[c[0]] = check("marks", "again.txt", "--check-in", "again.tsv", timeout=60)[0]
    for p in WORK.glob("p[0-9]*.*"): p.unlink()
    missing = [c[0] for c in todo if c[0] not in by]
    if missing: sys.exit(f"결과가 빠진 것 {len(missing)}건: {missing[:5]}")
    return [by[c[0]] for c in todo]

HEAD = ["경우", "의뢰", "상태", "장면", "까닭", "목표", "다음 장면", "마커", "선 자리", "장면 수"]

# 마커가 절대 가리키면 안 되는 곳: 돈 받고 귀띔만 하는 정보원(필딘 A#10, 기아 C#20). 안 거쳐도 의뢰가 끝남
NEVER = re.compile(r"(A#10 talk6|C#20 talk11)\b")

def never(rows):
    bad = [r for r in rows if NEVER.search(r[5])]
    for r in bad[:10]: print("금지된 목표", r[0], "의뢰", r[1], r[5])
    return len(bad)

def same_marks(a, b):
    """같은 출구 안에서 몇 칸 옮겨 찍힌 것은 같은 마커 (길잡이가 앞서 보여 준 자리를 기억해 생기는 차이)."""
    f = lambda s: [(int(x), int(y), r, e) for x, y, r, e in re.findall(r"(\d+),(\d+)(@\d+)?( 출구)?", s)]
    a, b = f(a), f(b)
    return len(a) == len(b) and all(p == q or p[2:] == q[2:] and p[3] and abs(p[0] - q[0]) + abs(p[1] - q[1]) <= 4
                                    for p, q in zip(a, b))

def compare(old, new):
    a, b = {r[0]: r for r in old}, {r[0]: r for r in new}
    names = {r[0]: r[1] for r in read(STAGES)}
    diff = collections.defaultdict(lambda: collections.defaultdict(list))
    for k, r in b.items():
        o = a.get(k)
        if o is None: diff["새로 생긴 경우"]["", ""].append(k)
        elif o[1:7] != r[1:7] or not same_marks(o[7], r[7]): diff[k.split("/")[0] if k[0] != "세" else r[1]][f"목표 {o[5]} | 마커 {o[7]}", f"목표 {r[5]} | 마커 {r[7]}"].append(k)
    gone = [k for k in a if k not in b]
    if gone: diff["없어진 경우"]["", ""] = gone
    print(len(new), "가지 경우,", "바뀐 의뢰", len(diff))
    for j, g in sorted(diff.items(), key=lambda t: (len(t[0]), t[0])):
        print(f"\n[{j}] {names.get(j, '')}: {sum(map(len, g.values()))}건, 그중 마커가 바뀐 것 {sum(len(k) for (x, y), k in g.items() if x.split(" | ")[-1] != y.split(" | ")[-1])}건")
        for (x, y), ks in sorted(g.items(), key=lambda t: t[0][0].split(" | ")[-1] == t[0][1].split(" | ")[-1])[:12]:
            print("  ", ", ".join(ks[:3]), f"외 {len(ks) - 3}" if len(ks) > 3 else "")
            if x: print("     전:", x, "\n     후:", y)
        if len(g) > 12: print("   ... 나머지는 지금.tsv 와 기준.tsv 비교")
    return len(diff)

if __name__ == "__main__":
    a = sys.argv[1:]
    lua = ROOT / "도구/구4_엔진/lua"
    if "--lua" in a:
        i = a.index("--lua"); lua = Path(a[i + 1]); del a[i:i + 2]
    prepare(lua)
    if "단계" in a:
        make_stages()
    else:
        rows = marks()
        bad = [r for r in rows if r[4] == "ERROR"]
        for r in bad[:10]: print("오류", r[0], r[5])
        wrong = never(rows)
        if "기준" in a:
            if wrong: sys.exit("금지된 목표가 있어 기준을 바꾸지 않음")
            write(BASE, HEAD, rows); print("기준", len(rows), "가지, 오류", len(bad))
        else:
            write(NOW, HEAD, rows); sys.exit(1 if compare(read(BASE), rows) or wrong else 0)
