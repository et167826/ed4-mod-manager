"""길잡이 표의 재료: 장면마다 입구에서 걸어 닿는 출구와 자리를 세이브마다 뽑아 임시\\lantern\\길잡이표\\wd 에 적음.

  python -X utf8 dump.py all     모든 세이브 (6분쯤)
  python -X utf8 gen.py 결과폴더/exit_parts.lua     exit_parts.lua 와 scene_cost.lua 를 만듦 -> 구4_엔진/lua 에 넣음

lua_걷기/ : 걷기 탐색이 들어 있는 옛 엔진 스크립트 (이 표를 뽑을 때만 씀). ride_probe.py : 거기 rides_data.lua 를 만드는 도구.
입구.tsv : 입구마다 실제로 도착하는 자리. recs.tsv·rate.tsv : 조사 기록과 출구, 장면의 방 수·전투 확률.
"""
import sys,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
H=Path(__file__).resolve().parent
W=H.parents[2]/"임시/lantern/길잡이표"; W.mkdir(parents=True,exist_ok=True)
Q=Path("D:/영웅전설 관련/도구/구4_도구/의뢰검사"); sys.path.insert(0,str(Q)); import run
src=(Q/"check.lua").read_text("utf-8")
a=src.index("      local j = r8(0x8df)\n      local ts, why = J.targets()"); b=src.index("    end)\n    if not ok then put(id",a)
D=r'''
      while not J.done() do J.ready(1) end
      local function p2(...) local t = { ... } for i = 1, #t do t[i] = tostring(t[i]) end put(table.unpack(t)) end
      if tag == "" then J.dump_parts(p2, {}) return end
      local x, y, z = at:match("^(%d+),(%d+),(%d+)")
      if G.code.rid ~= res.id(tag) then put("PART", tag, en, "M", res.tag(G.code.rid), "", "", at) return end
      J.dump_parts(p2, { { tag, tonumber(en), { tonumber(x), tonumber(y), tonumber(z) } } })
'''
t=W/"chk"; t.mkdir(exist_ok=True); (t/"check.lua").write_text(src[:a]+D+src[b:],"utf-8",newline="\n")
run.WORK=W/"wd"; h=run.HERE; run.HERE=t; run.prepare(H/"lua_걷기"); run.HERE=h
ENT=run.read(H/"입구.tsv")
S=run.saves(); pick=S if 'all' in sys.argv else [S[i*(len(S)-1)//9] for i in range(10)]
PARTS=2
def one(s):
    n,g=s; t0=time.time(); nm=f"{n[:8]}_{g}"
    rows=ENT[g::PARTS]+([["","",""]] if g==0 else [])
    (run.WORK/f"{nm}.in").write_text("".join(f"x\t{n}\t\t{t}\t{k}\t{a}\n" for t,k,a in rows),"utf-8",newline="\n")
    out=run.WORK/f"{nm}.txt"; out.unlink(missing_ok=True)
    run.engine("--check","marks","--check-saves-dir","saves","--check-out",out.name,"--log",out.name+".log","--check-in",nm+".in",timeout=500)
    return s,round(time.time()-t0),out.stat().st_size if out.exists() else 0
with ThreadPoolExecutor(18) as ex:
    for r in ex.map(one,[(p,g) for p in pick for g in range(PARTS)]): print(*r,flush=True)
