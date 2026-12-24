"""자동 진행이 적은 이벤트(capture.lua)에 제목을 붙여 구4_엔진/data/events/*.tsv 를 만듦.

  python -X utf8 gen.py 이름 이벤트파일... [--jobs 의뢰_이벤트폴더]     이름: restore(복원 모드 켬) / original(끔)

skip.tsv(name, key, 까닭)에 적힌 첫 대사의 의뢰 이벤트는 뺌.
titles.tsv(chapter, title, scene, key)에 있는 이벤트만 그 순서로 넣음. key 는 첫 대사의 글 키(여럿이면 빈칸으로),
대사 없는 장면은 "-". 의뢰는 제목 없이 의뢰 번호로 넣음(보기 화면이 의뢰 이름을 읽음).
뽑는 법: README.md
"""
import re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "구4_엔진/data/events"
COLS = ["chapter", "title", "kind", "scene", "entrance", "near", "turn", "seed", "input", "state", "lines"]
KEEP = 8                 # 적어 둘 첫 대사 수


def read(path):
    out = []
    for l in Path(path).read_text("utf-8", "replace").split("\n"):
        c = l.split("\t")
        if c[0] == "EVENT":
            e = dict(zip(["kind", "scene", "entrance", "near", "turn", "seed", "input", "key", "state", "job", "end"], c[1:]))
            out.append(e); e["said"] = []
        elif c[0] == "LINE" and out: out[-1]["said"].append((c[3], c[2], c[1], c[5] if len(c) > 5 else ""))
    return out


def row(chapter, title, e):
    lines = " ".join(f"{who if who[:1] == 'p' or scene == e['scene'] else ''}={key}" for who, key, scene, _ in e["said"][:KEEP]) or "-"
    return "\t".join([chapter, title] + [e[c] for c in COLS[2:10]] + [lines])


def main():
    a = sys.argv[1:]
    jobs = None
    if "--jobs" in a: i = a.index("--jobs"); jobs = Path(a[i + 1]); del a[i:i + 2]
    name, events = a[0], [e for f in a[1:] for e in read(f)]
    rows, lost = [], []
    skip = {c[1] for l in (HERE / "skip.tsv").read_text("utf-8-sig").split("\n")[1:] if (c := l.split("\t"))[0] == name}
    for l in (HERE / "titles.tsv").read_text("utf-8-sig").split("\n")[1:]:
        if not l: continue
        chapter, title, scene, keys = l.split("\t")
        for e in events:
            if e["scene"] == scene and e["key"] in keys.split(): rows.append(row(chapter, title, e)); break
        else: lost.append((title, scene, keys))
    if jobs:
        have = {l.split("\t")[-1].split(" ")[0].split("=")[-1] for l in rows}
        for num, ch in enumerate(("전장", "중장", "종장"), 1):
            files = [(int(m[1]), f) for f in jobs.glob("ev_*.txt") if (m := re.match(rf"ev_(\d+)_{num}\.", f.name))]
            for j, f in sorted(files):
                n = 0
                for e in read(f):
                    if len(e["said"]) < 3 or e["key"] in skip or e["key"] in have or e["job"] not in (str(j),): continue
                    have.add(e["key"]); n += 1
                    rows.append(row(f"의뢰 ({ch})", f"job {j} {n}", e))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.tsv").write_text("\t".join(COLS) + "\n" + "\n".join(rows) + "\n", "utf-8", newline="\n")
    print(name, len(rows), "개", (OUT / f"{name}.tsv").stat().st_size // 1024, "KB")
    for x in lost: print("  못 찾음", *x)


if __name__ == "__main__": main()
