#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lantern 일본어 팩 1단계: 한국어 문자열을 모으고 일본어 원문과 짝짓는다.

입력
  - 원본(바닐라) DAT: --vanilla (기본 = Lantern 시연 lantern.ini 의 data_dir)
  - 모드 DAT: --mod (시연판이 겹쳐 읽는 모드 폴더, 바뀐 DAT 만 들어 있음)
  - 일본어 원문: 팬 시트(align_jp.py 와 같은 것)

출력 (--out 폴더, UTF-8 TSV)
  vanilla_dialogue.tsv  tag, off, kr(표기), jp(표기), 상태   — 바닐라 op 0f 대사 ↔ 일본어
  mod_dialogue.tsv      tag, off, 종류, kr, 바닐라kr, 바닐라jp — 모드 DAT 에서 바닐라와 달라진 대사
  names.tsv             종류, tag, kr, jp                      — 장면 이름표, 용어(MISC)

표기: 줄 \\n, 쪽 {p}\\n, {clear} {erase} {c4} {c7} {c8} {location} {item} {rose} {name}
"""
import sys, os, re, struct, argparse, collections, difflib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ed4lib
import align_jp as A
import glossary as GL

sys.stdout.reconfigure(encoding='utf-8')
DEMO = r'D:\영웅전설 관련\게임\Lantern 시연'
LET = 'ABCDEFGHIJ'


def ini_value(key):
    for line in open(os.path.join(DEMO, 'lantern.ini'), encoding='utf-8'):
        line = line.strip()
        if line.startswith(key + '='): return line.split('=', 1)[1].strip()
    return None


def records(folder, letter):
    p = os.path.join(folder, 'DATA_%s.DAT' % letter)
    if not os.path.exists(p): return None
    out = []
    for rec in ed4lib.parse_archive(p):
        try: out.append(ed4lib.decomp_record(rec))
        except Exception: out.append(None)
    return out


ROWREC = {}   # (시트 파일, 시트, id) -> 짝지은 한국어 레코드 (vanilla_pairs 가 채움)


def vanilla_pairs():
    """align_jp.main 의 짝짓기 부분: [(rid, kr_entry, jp_row|None, 상태)]"""
    KR = {}
    for fi, letter in enumerate(LET):
        for r, d in enumerate(records(A.GAME, letter)):
            if d is None: continue
            t = A.kr_texts(d)
            if t: KR[(fi << 12) | r] = t
    KF = {rid: [A.feat_kr(e) for e in t] for rid, t in KR.items()}
    JPG = A.load_jp()
    choice = {}
    for key, g in JPG.items():
        rows = g['rows']; JF = [A.feat_jp(e) for e in rows]; n = len(JF)
        best = None
        for k in g['cands']:
            if k in KF:
                sc, path = A.align(JF, KF[k]); q = A.quality(path, n)
                if best is None or (q, sc) > best[:2]: best = (q, sc, k)
        if best is None or best[0] < 0.9:
            pn = sum(f['pages'] for f in JF); nn = sum(f['n'] for f in JF)
            cl = []
            for k, kf in KF.items():
                if not 0.6 * n - 2 <= len(kf) <= 1.6 * n + 4: continue
                cl.append((abs(len(kf) - n) * 2 + abs(sum(f['pages'] for f in kf) - pn) + abs(sum(f['n'] for f in kf) - nn), k))
            cl.sort()
            for _, k in cl[:25]:
                sc, path = A.align(JF, KF[k]); q = A.quality(path, n)
                if q >= 0.85 and (best is None or q > best[0] + 0.15): best = (q, sc, k)
        choice[key] = best[2] if best else None
    byk = collections.OrderedDict()
    for key in JPG:
        if choice[key] is not None: byk.setdefault(choice[key], []).append(key)
    out = []
    for krid in sorted(KR):
        K = KR[krid]
        if krid not in byk:
            for e in K: out.append((krid, e, None, '일본어 없음'))
            continue
        seen = set(); rows = []
        for key in byk[krid]:
            for e in JPG[key]['rows']:
                if e['id'] in seen and e['id'][0].isdigit(): continue
                seen.add(e['id']); rows.append(e)
        rows.sort(key=lambda e: e['off'])
        sc, path = A.align([A.feat_jp(e) for e in rows], KF[krid])
        for a, b, s in path:
            if b is None: continue
            e = rows[a] if a is not None else None
            if e is not None: ROWREC[(e['file'], e['sheet'], e['id'])] = krid
            st = '일본어 없음' if e is None else ('점수 낮음' if s < 0.5 else '정상')
            out.append((krid, K[b], e, st))
    return out


def tag(rid): return '%s#%d' % (LET[rid >> 12], rid & 0xfff)


def esc(s): return (s or '').replace('\t', ' ').replace('\r', '').replace('\n', '\\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vanilla', default=ini_value('data_dir'))
    ap.add_argument('--mod', default=os.path.join(DEMO, (ini_value('mod') or '').replace('/', os.sep)))
    ap.add_argument('--out', default=r'D:\영웅전설 관련\임시\lantern\ja\work')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    A.GAME = GL.GAME = a.vanilla
    print('바닐라:', a.vanilla); print('모드:', a.mod)

    pairs = vanilla_pairs()
    with open(os.path.join(a.out, 'vanilla_dialogue.tsv'), 'w', encoding='utf-8') as f:
        f.write('tag\toff\tkr\tjp\t상태\tjp_id\n')
        for rid, k, e, st in pairs:
            f.write('%s\t%04x\t%s\t%s\t%s\t%s\n' % (tag(rid), k['off'], esc(k['text']), esc(e['jp'] if e else ''), st, e['id'] if e else ''))
    vjp = {}   # (tag, raw) -> jp
    gjp = {}   # raw -> jp (어느 장면이든)
    for rid, k, e, st in pairs:
        if e is not None:
            vjp.setdefault((tag(rid), k['raw']), e['jp'])
            gjp.setdefault(k['raw'], e['jp'])
    print('바닐라 대사 %d줄, 일본어 짝 %d' % (len(pairs), sum(1 for p in pairs if p[2] is not None)))

    # 모드 DAT: 바닐라와 달라진 op 0f 대사
    rows = []
    for fi, letter in enumerate(LET):
        md = records(a.mod, letter)
        if md is None: continue
        vd = records(a.vanilla, letter)
        for r, d in enumerate(md):
            if d is None: continue
            v = vd[r] if r < len(vd) else None
            if v == d: continue
            T = A.kr_texts(d)
            V = A.kr_texts(v) if v else []
            vr = [e['raw'] for e in V]; mr = [e['raw'] for e in T]
            sm = difflib.SequenceMatcher(None, vr, mr, autojunk=False)
            t = '%s#%d' % (letter, r)
            for op, i1, i2, j1, j2 in sm.get_opcodes():
                if op == 'equal': continue
                for j in range(j1, j2):
                    e = T[j]
                    vk = vj = ''; kind = '새 대사'
                    if op == 'replace' and (i2 - i1) == (j2 - j1):
                        ve = V[i1 + j - j1]; vk = ve['text']; vj = vjp.get((t, ve['raw']), ''); kind = '바뀐 대사'
                    if e['raw'] in gjp: kind = '바닐라 문장'; vk = e['text']; vj = gjp[e['raw']]
                    rows.append((t, e['off'], kind, e['text'], vk, vj, e['spk'] or ''))
    with open(os.path.join(a.out, 'mod_dialogue.tsv'), 'w', encoding='utf-8') as f:
        f.write('tag\toff\t종류\t화자\tkr\t바닐라kr\t바닐라jp\n')
        for t, off, kind, kt, vk, vj, spk in rows:
            f.write('%s\t%04x\t%s\t%s\t%s\t%s\t%s\n' % (t, off, kind, spk, esc(kt), esc(vk), esc(vj)))
    c = collections.Counter(r[2] for r in rows)
    print('모드 대사: %s' % dict(c))


if __name__ == '__main__':
    main()
