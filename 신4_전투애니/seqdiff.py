"""구4 ↔ 신4 전투 애니 동작 차이 찾기: 시퀀스(프레임 순서·시간·명령)와 프레임별 실루엣 비교."""
import sys, os, json
sys.argv = sys.argv[:1] + sys.argv[1:]
import numpy as np
import compare as C

def sil(im):
    return np.asarray(im)[..., 3] > 0

def iou(a, b):
    u = (a | b).sum()
    return 1.0 if u == 0 else (a & b).sum() / u

def frames_of(seq):
    return [s[0] for s in seq if s[0] != 'cmd']

def run():
    rows = []
    for nl, ns in C.pairs():
        ol, os_ = nl - 5, ns - 5
        if ol >= 179:
            continue
        try:
            _, oseqs = C.old_layout(ol)
            nseqs = [C.normalize_new(s) for s in C.new_layout(nl)[1]]
        except Exception as e:
            continue
        allf = sorted({f for q in oseqs + nseqs for f in frames_of(q)})
        ofr = C.old_frames(ol, os_, allf)
        nfr = C.new_frames(nl, ns, allf)
        fi = {}
        for f in allf:
            if f in ofr and f in nfr:
                fi[f] = iou(sil(ofr[f]), sil(nfr[f]))
        for k in range(max(len(oseqs), len(nseqs))):
            o = oseqs[k] if k < len(oseqs) else []
            n = nseqs[k] if k < len(nseqs) else []
            of, nf = frames_of(o), frames_of(n)
            od = [s[1] for s in o if s[0] != 'cmd']; nd = [s[1] for s in n if s[0] != 'cmd']
            ocmd = [tuple(s[1:]) for s in o if s[0] == 'cmd']; ncmd = [tuple(s[1:]) for s in n if s[0] == 'cmd']
            low = sorted({f for f in set(of) | set(nf) if fi.get(f, 0) < 0.9})
            ot = sum(d if d else 30 for d in od); nt = sum(d if d else 30 for d in nd)
            rows.append(dict(old=ol, new=nl, seq=k, same_frames=of == nf, same_time=od == nd,
                             o_frames=of, n_frames=nf, o_t=ot, n_t=nt, ocmd=ocmd, ncmd=ncmd,
                             low_iou={f: round(fi.get(f, 0), 2) for f in low}))
    return rows

if __name__ == '__main__':
    rows = run()
    json.dump(rows, open(sys.argv[1], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for r in rows:
        if not r['same_frames'] or r['low_iou']:
            print(r['old'], r['new'], 'a%d' % r['seq'], 'frames:', 'same' if r['same_frames'] else '%s -> %s' % (r['o_frames'], r['n_frames']),
                  't %d->%d' % (r['o_t'], r['n_t']), 'low', r['low_iou'])
