"""wd/ED4_S*.txt (dump.py) -> exit_parts.lua : 장면 -> 구역(갈 수 있는 출구, 자리), 입구 -> 구역"""
import glob,collections,sys,os
OUT=os.path.abspath(sys.argv[1]); os.chdir(os.path.dirname(os.path.abspath(__file__)))
WD="../../../임시/lantern/길잡이표/wd/"
HEAD_P="""-- Scenes in parts not joined on foot, for the guides (lua/jobguide.lua route): scene -> its
-- parts, { recs = the exit records reached in it (named as in lua/exit_spots.lua), at = the cells it covers, as boxes
-- { room = ry * 16 + rx (0 in a scrolling scene), x0, y0, x1, y1 } }, and by = entrance come in
-- by -> the part's number. A scene not here is one part with all its exits; one with a single
-- part has exits no one reaches on foot.
-- An entrance with 0: a place of its own in no part here. Where the player stands goes before
-- the entrance (net.here).
-- ways: from one part to another by no exit record: record stepped on (a lift, a mine cart, a
-- crossing the script walks) = { the part it leads to, x, y of its mark }.
-- join: with that item had, until flag `till` is set, the parts are one (오오스동굴's ring).
-- Written by 구4_도구/길잡이표 (dump.py, gen.py), which walks every scene from its entrances.
"""
HEAD_C="""-- What crossing a scene costs the guides' ways (lua/jobguide.lua route): 1 = a town or a scene
-- without monsters (those not here). With monsters: by the rooms on the way across and the
-- chance of a battle; the four 전위문 scenes 4, so that a short way on foot is taken first.
-- Written by 구4_도구/길잡이표/gen.py.
"""
ST=collections.defaultdict(set)
V=collections.defaultdict(lambda:[set(),set(),set(),0]); edges=collections.defaultdict(set); ents=set()
ATS={tuple(l.rstrip("\n").split("\t")) for l in open("입구.tsv",encoding="utf-8")}
for f in sorted(glob.glob(WD+"ED4_S*.txt")):
    for l in open(f,encoding="utf-8",errors="replace"):
        r=l.rstrip("\n").split("\t")
        if r[0]=="PART":
            if (r[1],r[2],r[-1]) not in ATS: continue
            if r[1:3]==["E#12","0"] and r[7].startswith("126,33"): continue      # 지하수로 앞에 서는 자리: 선 자리로 구역을 앎
            ents.add((r[1],int(r[2])))
            if r[3]=="ok":
                v=V[r[1],int(r[2])]; I=lambda s:{int(x) for x in s.split(",") if x}
                v[0]|=I(r[4]); v[1]|=I(r[5]); v[2]|=set(r[6].split()); v[3]+=1
                x,y,z=map(int,r[7].split(",")); ST[r[1],int(r[2])].add(f"{x//2}:{y//2}")
        elif r[0]=="EDGE": edges[r[1]].add(int(r[2]))
def boxes(cells,other):
    """구역 자리를 덮는 상자들: 벽·빈 곳은 덮어도 되고 다른 구역만의 자리는 안 됨"""
    P=lambda S:{tuple(map(int,c.split(":"))) for c in S}
    A,F=P(cells),P(other-cells); out=[]
    for rm in sorted({c[0] for c in A}):
        S={c[1:] for c in A if c[0]==rm}; X={c[1:] for c in F if c[0]==rm}
        bx0,bx1,by0,by1=min(x for x,_ in S),max(x for x,_ in S),min(y for _,y in S),max(y for _,y in S)
        while S:
            best=None
            for sx,sy in sorted(S)[::max(1,len(S)//12)]:
                x0=x1=sx;y0=y1=sy; go=True
                while go:
                    go=False
                    if x0>bx0 and not any((x0-1,y) in X for y in range(y0,y1+1)): x0-=1;go=True
                    if x1<bx1 and not any((x1+1,y) in X for y in range(y0,y1+1)): x1+=1;go=True
                    if y0>by0 and not any((x,y0-1) in X for x in range(x0,x1+1)): y0-=1;go=True
                    if y1<by1 and not any((x,y1+1) in X for x in range(x0,x1+1)): y1+=1;go=True
                n=sum(x0<=x<=x1 and y0<=y<=y1 for x,y in S)
                if not best or n>best[0]: best=(n,x0,y0,x1,y1)
            n,x0,y0,x1,y1=best
            S={(x,y) for x,y in S if not(x0<=x<=x1 and y0<=y<=y1)}
            if n>=3 or not out: out.append((rm,x0*2,y0*2,x1*2+1,y1*2+1))
    return out
import re
# 표에서는 기록을 번호가 아니라 칸 이름(스크립트 주소를 뺀 바이트)으로 적음. 여기 안에서는 recs.tsv 의 번호로 셈
KEY=collections.defaultdict(dict)
for l in open("recs.tsv",encoding="utf-8"):
    p=l.rstrip("\n").split("\t")
    if p[0]=="REC": KEY[p[1]][int(p[2])]=",".join(p[3].split(",")[:-2])
SP=collections.defaultdict(dict)       # 출구 화살표 자리
for l in open("../../구4_엔진/lua/exit_spots.lua",encoding="utf-8"):
    m=re.match(r'  \["(.+?)"\] = \{(.*)',l)
    if m:
        for a,b in re.findall(r"\[\"([\d,]+)\"\] = \{((?: \{ \d+, \d+(?:, (?:\"\w+\"|part = -?\d+))? \},?)+)",m[2].split("from =")[0]): 
            for n in [n for n,k in KEY[m[1]].items() if k==a]: SP[m[1]][n]=[tuple(map(int,q)) for q in re.findall(r"\{ (\d+), (\d+)",b)]
def close(t,k,cells):
    s=SP[t].get(k)
    if not s: return True
    C={tuple(map(int,c.split(":")))[1:] for c in cells}
    return any((x//2+i,y//2+j) in C for x,y in s for i in(-1,0,1) for j in(-2,-1,0,1,2))
def home(t,k):
    """입구 k 로 들어와 선 자리 바로 곁의 출구 (그리로 되돌아 나감)"""
    b=min(((abs(x-int(c.split(":")[0])*2)+abs(y-int(c.split(":")[1])*2),r) for r,l in SP[t].items() for x,y in l for c in ST[t,k]),default=None)
    return b[1] if b and b[0]<=6 else None
def has(t,k,j):
    """입구 k 의 구역에 입구 j 로 들어와 서는 자리가 있나"""
    return any(c.split(":",1)[1] in ST[t,j] for c in V[t,k][2])
# 곁에 있을 뿐인 출구(두 칸 안)는, 그 출구를 실제로 밟는 구역이 따로 있으면 뺌: 벽 너머 옆 구역의 출구임
for t,k in list(V):
    V[t,k][1]-={r for r in V[t,k][1]-V[t,k][0] if any(u==t and r in v[0] and not v[2]&V[t,k][2] for (u,j),v in list(V.items()))}
# 장면 안의 여닫는 문: 아래 칸(위로 밀기 1)과 두 칸 위(아래로 밀기 2)의 기록 한 쌍, 출구가 아닌 것
EX=collections.defaultdict(set); RC=collections.defaultdict(list); XR=collections.defaultdict(dict)
for l in open("recs.tsv",encoding="utf-8"):
    p=l.rstrip("\n").split("\t")
    if p[0]=="EXIT":
        EX[p[1]].add(p[2])
        if p[2].isdigit() and p[3]!="nil,nil": rx,ry=map(int,p[3].split(",")); XR[p[1]][int(p[2])]=ry*16+rx
    else:
        b=list(map(int,p[3].split(","))); rm=0
        if p[4]=="1": rm=b[1]*16+b[0]; b=b[2:]
        RC[p[1]].append((p[2],rm,b))
doors=[]
for t,l in RC.items():
    l=[(rm,b) for i,rm,b in l if i not in EX[t] and b[0]<128 and b[1]<128]
    for rm,a in l:
        if a[3]&0x3f!=1: continue
        if any(q==rm and b[3]&0x3f==2 and b[0]==a[0] and b[1]==a[1]-2 and b[2]==a[2] for q,b in l): doors.append((t,rm,a[0],a[1]))
opened=set(); go=True
while go:
    go=False
    for t,rm,x,y in doors:
        A,B=f"{rm}:{x//2}:{y//2}",f"{rm}:{x//2}:{(y-2)//2}"
        ks=[k for (u,k) in list(V) if u==t and (A in V[u,k][2] or B in V[u,k][2]) and len(V[u,k][2])>=12]
        if not(any(A in V[t,k][2] for k in ks) and any(B in V[t,k][2] for k in ks)): continue
        a=set().union(*(V[t,k][0]|V[t,k][1] for k in ks)); c=set().union(*(V[t,k][2] for k in ks))
        for k in ks:
            if not(a<=V[t,k][0] and c<=V[t,k][2]):
                if not a<=V[t,k][0]|V[t,k][1]: opened.add((t,x,y))
                V[t,k][0]|=a; V[t,k][2]|=c; go=True
print("문",len(set(doors)),"구역을 이은 문",sorted(opened))
# 기아광산: 턱에서 뛰어내릴 수만 있고 되돌아갈 때는 광차를 타야 함 (기록 -> 가는 쪽의 입구, 자리)
CART={"J#136":{2:(1,107,61),3:(0,117,18)},"J#138":{2:(0,114,23),3:(1,75,12)}}
joined=[]; leaks=[]
for t in {t for t,_ in ents}:
    ks=[k for (u,k) in list(V) if u==t and len(V[u,k][2])>=12]
    if any(not c.startswith("0:") for k in ks for c in V[t,k][2]): continue      # 방 장면: 방끼리 좌표가 겹침
    for k in ks:
        for j in ks:
            if j==k or not has(t,k,j): continue
            if has(t,j,k):          # 서로 오감: 한 구역 (들어선 자리 곁 출구도 같이)
                a=V[t,k][0]|V[t,j][0]|({home(t,j),home(t,k)}-{None}); c=V[t,k][2]|V[t,j][2]
                if not a<=V[t,k][0]|V[t,k][1]: joined.append((t,k,j,sorted(a-V[t,k][0]-V[t,k][1])))
                V[t,k][0]|=a; V[t,k][2]|=c
    if t in CART: continue
    for k in ks:
        for j in ks:
            if j!=k and has(t,k,j) and not has(t,j,k):   # 한쪽으로만: 지붕·빈 곳으로 샌 것
                h=home(t,j)
                o=home(t,k)
                if h is not None and o is not None and o!=h and o not in V[t,j][0]|V[t,j][1] and h in V[t,k][0]|V[t,k][1]:
                    leaks.append((t,k,j,h)); V[t,k][0].discard(h); V[t,k][1].discard(h); V[t,k][2]-=V[t,j][2]
T={}; dropped=[]
for t in sorted({t for t,_ in ents},key=lambda t:(t[0],int(t[2:]))):
    ar=[];by={}
    for (tt,k),v in sorted(V.items()):
        if tt!=t: continue
        if len(v[2])<12 or not v[0]|v[1]: continue      # 몇 칸뿐인 잘못 선 자리, 출구에 안 닿은 자리: 모름
        near={q for q in v[0]|v[1] if close(t,q,v[2])}
        far={q for q in v[0]-near if any(close(t,q,w[2]) for (u,j),w in V.items() if u==t and j!=k)}
        if far: dropped.append((t,k,sorted(far)))      # 지붕·맵 가장자리로 닿은 줄: 화살표 자리는 다른 구역에 있음
        rec=(v[0]|near)-far
        if not rec: continue
        for i,a in enumerate(ar):      # 같은 구역: 출구가 같고 자리가 거의 겹침
            if a[0]==rec and len(a[1]&v[2])>=0.9*min(len(a[1]),len(v[2])): a[1]|=v[2]; by[k]=i; break
        else: ar.append([set(rec),set(v[2])]); by[k]=len(ar)-1
    miss=[k for (tt,k) in ents if tt==t and k not in by]
    if len(ar)>1 or ar and ar[0][0]!=edges[t]: T[t]=(ar,by,miss)
# 표에 손으로 더하는 것: 서발크드 입구 0(동발크드에서)은 마을 쪽, 오오스동굴은 반지(0xc9)로 건넘
T["E#12"][1][0]=0; MORE={"J#191":", join = { item = 0xc9, till = 0xc25 }"}
assert T["E#12"][0][1][0]=={1,5} and len(T["J#191"][0])==2
# A#21: 입구 1 쪽 걸음은 지붕 위로 새어 닫힌 작은 방(입구 0)의 출구 곁까지 감
ar,by,_=T["A#21"]; assert ar[by[1]][0]=={0,1,12,13}; ar[by[1]][0]-={0,12}
# G#30: 처음 들어온 자리(입구 0)는 첫 구역
ar,by,_=T["G#30"]; assert 0 not in by and ar[0][0]=={0,2}; by[0]=0
# 문 세 개를 잇달아 지나야 해서 입구에서 걸은 것으로는 이어지지 않지만 한 구역임
assert [a[0] for a in T.pop("A#35")[0]]==[{0},{1}]
# 승강대(1 -> 위층, 3 -> 아래층)와 건너는 자리(9, 10)로 이어진 굴: 출구 기록이 아니라 걸어서는 안 나옴
for t in ("A#47","B#49","E#43","F#22"):
    ar,by,miss=T[t]; assert [a[0] for a in ar]==[{0},{7}]
    ar[0][0]|={1}; ar[1][0]|={7,10}; ar.append([{3,9},{f"0:{x}:{y}" for x in range(24,56) for y in range(23,39)}]); by.update({1:0,2:2})
    MORE[t]=", ways = { [1] = { 3, 15, 28 }, [3] = { 1, 79, 72 }, [9] = { 2, 79, 55 }, [10] = { 3, 79, 34 } }"
for t,w in CART.items():
    ar,by,miss=T[t]; assert sorted(map(len,(a[0] for a in ar)))==[1,2]
    lo,hi=sorted(ar,key=lambda a:len(a[0])); hi[1]-=lo[1]      # 뛰어내려 닿는 자리는 아래쪽 구역 것
    for r,(en,x,y) in w.items(): ar[1-by[en]][0].add(r)
    MORE[t]=", ways = { "+", ".join(f"[{r}] = {{ {by[en]+1}, {x}, {y} }}" for r,(en,x,y) in w.items())+" }"
o=["return {"]; nr=0
for t,(ar,by,miss) in T.items():
    p=[]
    for rec,cells in ar:
        q="{ "+", ".join(f'"{k}"' for k in dict.fromkeys(KEY[t][r] for r in sorted(rec)))+" }"
        if len(ar)>1:
            R=boxes(cells,set().union(*(c for _,c in ar))); nr+=len(R); q+=", at = { "+", ".join("{ %d, %d, %d, %d, %d }"%r for r in R)+" }"
        p.append("{ recs = "+q+" }")
    o.append(f'  ["{t}"] = {{ '+", ".join(p)+", by = { "+", ".join(f"[{k}] = {i+1}" for k,i in sorted({**{m:-1 for m in miss},**by}.items()))+" }"+re.sub(r"\[(\d+)\]",lambda m:f'["{KEY[t][int(m[1])]}"]',MORE.get(t,""))+" },")
o.append("}\n")
s=HEAD_P+"\n".join(o); open(OUT,"w",encoding="utf-8",newline="\n").write(s)
print("장면",len(T),"구역 나뉨",sum(len(a)>1 for a,_,_ in T.values()),"사각형",nr,"크기",len(s),"모르는 입구",[(t,m) for t,(a,b,m) in T.items() if m])
print("뺀 것",dropped)
print("합침",joined)
print("샌 것",leaks)

# 장면을 지나는 값: 1 = 마을 하나. 몬스터가 나오는 방은 걷는 시간과 싸울 확률로 더함, 전위문은 따로
RATE={l.split()[0]:tuple(map(int,l.split()[1:])) for l in open("rate.tsv",encoding="utf-8")}
GATE={"A#60","D#83","E#51","G#74"}; GATE_COST=4
cost={}
for t,(n,m,su) in RATE.items():
    if not m: continue
    ds=[]
    for (u,k),v in V.items():
        if u!=t: continue
        R={int(c.split(":")[0]) for c in v[2]}; ex=[XR[t][q] for q in v[0]|v[1] if q in XR[t]]
        for a in ex:
            d={a:1}; q=[a]
            for c in q:
                for o in (1,-1,16,-16):
                    if c+o in R and c+o not in d: d[c+o]=d[c]+1; q.append(c+o)
            ds+=[d[b] for b in ex if b!=a and b in d]
    if ds: rooms=sum(ds)/len(ds)
    else: rooms=n/2
    cost[t]=(max(2,round(1+rooms*(0.2+su/n*0.027))),round(rooms))
for t in GATE: cost[t]=(GATE_COST,0)
open(os.path.join(os.path.dirname(OUT),"scene_cost.lua"),"w",encoding="utf-8",newline="\n").write(HEAD_C+"return {\n"+"".join(f'  ["{t}"] = {c},\n' for t,(c,_) in sorted(cost.items(),key=lambda x:(x[0][0],int(x[0][2:]))))+"}\n")
lab={r[0]:r[1] for r in (l.rstrip("\n").split("\t") for l in open("labels.tsv",encoding="utf-8-sig")) if len(r)>2}
print("값",", ".join(f"{lab.get(t,t)}({t}) {c}/{q}방" for t,(c,q) in cost.items()))
