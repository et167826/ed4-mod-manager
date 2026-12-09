"""구4 ↔ 신4 동작이 다른 것만 모아 GIF + HTML. 1칸 = 16픽셀.
사용: python diffpage.py <출력 폴더>"""
import sys, os, json, html
import compare as C
from seqdiff import frames_of, sil, iou
C.UNIT = 16
TYPE = {0: '공격', 1: '필살기(통한의 일격)', 2: '받기·피하기', 3: '마법 시전'}
SEC = lambda ol: '파티' if ol < 26 else '보스' if ol < 66 else '몬스터'

def main(out):
    os.makedirs(out, exist_ok=True)
    items = []
    for nl, ns in C.pairs():
        ol, os_ = nl - 5, ns - 5
        if ol >= 179 or ol < 13:
            continue
        try:
            _, oseqs = C.old_layout(ol)
            nseqs = [C.normalize_new(s) for s in C.new_layout(nl)[1]]
        except Exception:
            continue
        allf = sorted({f for q in oseqs + nseqs for f in frames_of(q)})
        ofr = C.old_frames(ol, os_, allf); nfr = C.new_frames(nl, ns, allf)
        fi = {f: iou(sil(ofr[f]), sil(nfr[f])) for f in allf if f in ofr and f in nfr}
        nf_all = [frames_of(q) for q in nseqs]
        used = set()
        for k, o in enumerate(oseqs):
            of = frames_of(o)
            if not of:
                continue
            # 같은 프레임 순서인 신4 시퀀스를 먼저 찾음(보스는 순서가 바뀌어 있음)
            m = next((j for j, f in enumerate(nf_all) if f == of and j not in used), None)
            exact = m is not None
            if m is None:
                m = k if k < len(nseqs) else None
            if m is not None:
                used.add(m)
            n = nseqs[m] if m is not None else []
            nf = frames_of(n)
            bad = sorted(f for f in set(of) | set(nf) if fi.get(f, 0) < 0.8)
            if exact and not bad:
                continue
            tag = 'o%03d_a%d' % (ol, k)
            ot = C.timeline(o, ofr); nt = C.timeline(n, nfr) if n else ([], 0)
            ok = C.pair_gif(ot + (ofr,), (nt + (nfr,)) if nt[0] else None, os.path.join(out, tag + '.gif'))
            items.append(dict(sec=SEC(ol), old=ol, new=nl, k=k, new_k=m, type=TYPE.get(k, str(k)),
                              o_t=ot[1], n_t=nt[1], o_n=len(of), n_n=len(nf), bad=bad, gif=tag + '.gif' if ok else None,
                              same_frames=of == nf))
        # 신4에만 있는 시퀀스
        for j, q in enumerate(nseqs):
            if j in used or not frames_of(q):
                continue
            tag = 'o%03d_new%d' % (ol, j)
            nt = C.timeline(q, nfr)
            ok = C.pair_gif(None, nt + (nfr,), os.path.join(out, tag + '.gif'))
            items.append(dict(sec=SEC(ol), old=ol, new=nl, k=None, new_k=j, type='신4에만 있음', o_t=0, n_t=nt[1],
                              o_n=0, n_n=len(frames_of(q)), bad=[], gif=tag + '.gif' if ok else None, same_frames=False))
        C.contact(ofr, nfr, os.path.join(out, 'o%03d_frames.png' % ol))
        print(ol, sum(1 for i in items if i['old'] == ol), flush=True)
    json.dump(items, open(os.path.join(out, 'diff.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    rows = []
    for it in items:
        sec = it['sec']
        rows.append('<tr><td>%s</td><td>구4 #%d<br>신4 #%d</td><td>%s</td><td>%s → %s틱<br>프레임 %d → %d개</td><td>%s</td><td>%s</td><td><a href="o%03d_frames.png">프레임</a></td></tr>' % (
            sec, it['old'], it['new'], html.escape(it['type']) + ('' if it['k'] is None or it['new_k'] == it['k'] else ' (신4 %d번 칸)' % it['new_k']),
            it['o_t'], it['n_t'], it['o_n'], it['n_n'],
            ('모양 다른 프레임 ' + ', '.join(map(str, it['bad']))) if it['bad'] else '',
            '<img src="%s">' % it['gif'] if it['gif'] else '', it['old']))
    with open(os.path.join(out, '동작_차이.html'), 'w', encoding='utf-8') as f:
        f.write('<!doctype html><meta charset="utf-8"><title>구4·신4 동작 차이</title><style>body{background:#282c34;color:#ddd;font-family:Malgun Gothic}td{border-top:1px solid #555;padding:6px;vertical-align:top}img{max-width:900px}</style>'
                '<h2>구4와 신4 전투 동작이 다른 것</h2><p>GIF 위 = 구4, 아래 = 신4. 좌우 이동 1칸 = 16픽셀. 1틱 = 1/60초.</p><table>' + '\n'.join(rows) + '</table>')

if __name__ == '__main__':
    main(sys.argv[1])
