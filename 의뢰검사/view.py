"""기준.tsv 를 사람이 볼 화면으로: 보기/index.html (맵 그림 위에 마커).

  python -X utf8 view.py
맵 그림은 시연판의 lantern.exe --map-shot 으로 한 번만 만들어 보기/맵/ 에 둠 (다시 만들려면 그 폴더를 비움).
"""
import collections, json, re, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from run import DEMO, HERE, WORK, STAGES, BASE, read

OUT = HERE / "보기"
MAPS = OUT / "맵"
MAPS.mkdir(parents=True, exist_ok=True)

stages = read(STAGES)
marks = read(BASE)
tags = sorted({t for s in stages for t in s[10].split()} | {m[3] for m in marks if m[3]})

def shot(tag):
    name = tag.replace("#", "_")
    jpg, info = MAPS / f"{name}.jpg", MAPS / f"{name}.json"
    if not info.exists():
        bmp = WORK / f"{name}.bmp"
        subprocess.run([str(DEMO / "lantern.exe"), "--map-shot", tag, bmp.name], cwd=WORK,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        im = Image.open(bmp).convert("RGB")
        bmp.unlink()
        x0, y0, x1, y1 = im.getbbox() or (0, 0, 32, 32)
        x0, y0, x1, y1 = x0 // 16, y0 // 16, -(-x1 // 16), -(-y1 // 16)
        im = im.crop((x0 * 16, y0 * 16, x1 * 16, y1 * 16))
        im.resize((im.width // 2, im.height // 2), Image.LANCZOS).save(jpg, quality=80)
        info.write_text(json.dumps([x0, y0, x1 - x0, y1 - y0]), "utf-8")
    return tag, [name, *json.loads(info.read_text("utf-8"))]

with ThreadPoolExecutor(8) as ex: maps = dict(ex.map(shot, tags))

subprocess.run([str(WORK / "lantern.exe"), "--headless", "--ticks", "3", "--check", "x", "--check-out", "x.txt",
                "--scene-labels-dump", "labels.tsv"], cwd=WORK, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
label = {r[0]: r[2] for r in (l.split("\t") for l in (WORK / "labels.tsv").read_text("utf-8-sig").split("\n")) if len(r) > 2}
L = lambda t: label.get(t, t)

names = {}
for m in marks:
    for t, k, n in re.findall(r"(\S+) ((?:talk|anim)\d+)'([^']*)'", m[5]): names[t, k] = n

def place(t, k, x="", y=""):
    n = names.get((t, k))
    what = (n or "인물") if k.startswith(("talk", "anim")) else "조사 자리·출구" if k.startswith("record") else \
        "아이템을 쓰는 곳" if k.startswith("item") else "장면에서 일어나는 일"
    return f"{L(t)}: {what}" + (f" ({x},{y})" if x not in ("", "nil") else "")

def done(s):
    m = re.match(r"(\S+#\d+) ((?:talk|anim|record|scene|item)\d+)", s)
    return place(m[1], m[2]) if m else s

def goals(s):
    out = [place(*g) for g in re.findall(r"(\S+) ([a-z]+\d+)(?:'[^']*')?\(([^,]*),([^)]*)\)", s)]
    return list(dict.fromkeys(out))

by = collections.defaultdict(list)
for m in marks:
    if m[0].startswith("세이브"): continue
    j, ch, no, t, k = m[0].split("/")
    by[j, ch, no].append((t, m))

CH = {"1": "전장", "2": "중장", "3": "종장"}
jobs = []
last = None
for j, title, ch, how, save, no, par, did, state, chg, tg in stages:
    if last is None or last["key"] != f"{j}/{ch}":
        last = {"key": f"{j}/{ch}", "id": j, "name": title, "ch": CH[ch], "how": how, "save": save, "st": []}
        jobs.append(last)
    rows = by[j, ch, no]
    home = [m for t, m in rows if m[4] != "ERROR"]
    goal = next((m[5] for m in home if m[5]), "")
    views = collections.OrderedDict()
    for t, m in rows:
        key = (m[3], m[7], m[2], m[1])
        views.setdefault(key, []).append(m)
    vs = []
    for (t, mk, stt, jj), ms in views.items():
        pts = [[int(a), int(b), r or "", bool(e)] for a, b, r, e in re.findall(r"(\d+),(\d+)(@\d+)?( 출구)?", mk)]
        vs.append({"t": t, "m": pts, "from": [list(map(int, m[8].split(","))) for m in ms if m[8]],
                   "next": [L(x) for x in ms[0][6].split()], "ok": bool(pts), "s": stt, "j": jj})
    last["st"].append({"no": no, "par": par, "did": done(did), "state": state, "goal": goals(goal), "v": vs,
                       "alt": any(s["state"] == "3" for s in last["st"])})
data = {"jobs": jobs, "maps": maps, "label": {t: L(t) for t in maps}}
(OUT / "index.html").write_text((HERE / "view.html").read_text("utf-8").replace("/*DATA*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":"))), "utf-8")
print(len(jobs), "줄,", len(maps), "맵 ->", OUT / "index.html")
