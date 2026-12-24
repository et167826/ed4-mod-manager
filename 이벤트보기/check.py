"""이벤트 보기 전수 검사 (창 없음).  python -X utf8 check.py 시험폴더 [--off] [--party "1,5,-"] [--only N] [--upto N] [--tag 이름]
시험폴더: lantern.exe 와 lua·data·팩이 든 사본(시연판에서 돌리지 말 것). 12개로 나눠 동시에 돌림.
--upto N: 앞의 N개만. --tag: 같은 폴더에서 둘을 함께 돌릴 때 결과 파일 이름을 가름(--off 는 ini 를 바꾸므로 따로).
선택지는 늘 첫 대답을 고르므로 도박·연습처럼 "한 번 더"를 묻는 의뢰 몇은 "안 끝남"으로 나온다."""
import subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent
a = sys.argv[1:]; W = Path(a[0]).resolve()
def opt(n): return a[a.index(n) + 1] if n in a else None
main = W / "lua/main.lua"
if b"event_check" not in main.read_bytes():
    with open(main, "ab") as f: f.write(b'\nif engine.arg("check-out") then require("event_check")(G) end\n')
(W / "lua/event_check.lua").write_bytes((HERE / "check.lua").read_bytes())
full = W / "full.ini"                       # 시험폴더에 처음 넣은 lantern.ini 의 사본
if not full.exists(): full.write_bytes((W / "lantern.ini").read_bytes())
ini = full.read_text("utf-8")
if "--off" in a: ini = "\n".join(l for l in ini.split("\n") if not l.startswith("mod="))
(W / "lantern.ini").write_text(ini, "utf-8")
N = 12
T = opt("--tag") or ""
def one(k):
    o = W / f"chk{T}_{k}.txt"; o.unlink(missing_ok=True)
    c = [str(W / "lantern.exe"), "--headless", "--save-dir", "saves", "--ticks", "100000000", "--fast", "1", "--auto-advance", "1",
         "--check-out", o.name, "--check-from", f"{k}/{N}"]
    if opt("--only"): c[-1] = f"{opt('--only')}/100000"; c += ["--check-lines", "1"]
    if opt("--upto"): c += ["--check-upto", opt("--upto")]
    if opt("--party"): c += ["--event-party", opt("--party")]
    with open(W / f"chk{T}_{k}.err", "w") as e: rc = subprocess.run(c, cwd=W, stdout=subprocess.DEVNULL, stderr=e).returncode
    t = o.read_text("utf-8", "replace") if o.exists() else ""
    err = [l for l in (W / f"chk{T}_{k}.err").read_text("utf-8", "replace").split("\n") if "lua:" in l]
    return k, rc, t, err
t0 = time.time()
with ThreadPoolExecutor(N) as ex: res = list(ex.map(one, [1] if opt("--only") else range(1, N + 1)))
ends, bad = [], 0
for k, rc, t, err in res:
    ends += [l.split("\t")[1:] for l in t.split("\n") if l.startswith("END")]
    if "--only" in a: print(t)
    if "DONE" not in t: bad += 1; print("멈춤", k, rc, t.strip().split("\n")[-1], err[:3])
for e in sorted(ends, key=lambda e: int(e[0])):
    if e[3] != e[4] or e[1] not in ("이벤트 끝", "엔딩 프로그램"): bad += 1; print(*e)
print(len(ends), "개, 문제", bad, f"{time.time() - t0:.0f}초")
