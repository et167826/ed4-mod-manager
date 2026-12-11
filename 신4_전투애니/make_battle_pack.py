"""신4(Windows) BATTLE.DAT 의 전투 접사 그림으로 Lantern 전투 팩을 만든다.

구4 DATA13 레코드 i = 신4 BATTLE.DAT 레코드 i+5 (시트·레이아웃 순서 같음).
팩 형식은 Lantern 의 src/battle_pack.h 참고:

  battle.tsv      anim <DATA13 태그> <출처> <anim 파일 | -> <시트 모델 | -> <메모>
  <모델>.png      칩 16x16, 한 줄 16개, 알파 0 = 투명, 255 = 불투명, 그 사이 = 반투명 (신4 칩은 RGB555 직접 색 + 픽셀 알파)
  <이름>.anim     sheet / frame / script 줄 (아래 write_anim)

신4 레이아웃 = u16 격자 6144 (32 프레임 x 6줄 x 32칸, ffff 빈칸) + 4 x u16 항목
(cmd | 시간 << 8, 프레임, dx, dy), cmd ff = 시퀀스 끝. 구4 와 맞춘 해석:
  cmd 0        프레임 표시. 칸 밀기 = dx + 32*dy (구4 의 1차원 밀기와 같음), 시간 = 구4 b2
  cmd 1..10    구4 FF 명령 b1 = cmd - 1, 인수 = 프레임 칸 (cmd 1 = 지우기는 시간 칸이 0 이 아니면 그 값)
  cmd 11       배경색(구4 FF b1 비트 80): R = 프레임 칸, G = dx 아래 바이트, B = dy 아래 바이트 (8비트)
시퀀스 고르기: 파티(#13~25)는 같은 번호. 그 밖은 프레임 목록이 같은 신4 시퀀스, 없으면
아직 안 쓴 것 중 프레임 목록이 가장 비슷한 것(비율 0.6 이상), 그래도 없으면 같은 번호. 구4 에서 빈 시퀀스는 비워 둔다.
신4 에 짝 시퀀스가 없지만 구4 시퀀스의 프레임이 신4 레이아웃에 모두 그려져 있으면 구4 시퀀스를 신4 그림으로
재생한다(#158 네프티스 통한의 일격).

사용: python make_battle_pack.py <출력 폴더>
"""
import difflib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare as C   # noqa: E402  (pairs, ED4_도구 의 export_gfx)
import lib4, old4      # noqa: E402
from PIL import Image  # noqa: E402

eg = C.eg
DATA13_COUNT = 250
PARTY = range(13, 26)
# 팔레트 순환으로 그리는 화면 효과 부품: 구4 그대로
KEEP_OLD = {k: '화면 효과 부품(팔레트 순환)' for k in range(242, 250)}
# 신4 레이아웃이 없는 레코드: 구4 레이아웃 + 같은 시트를 쓰는 신4 시트
OLD_LAYOUT_NEW_SHEET = {119: 91}   # 구4 #119 는 #118 과 구4 시트 #86 을 같이 씀 (신4 #124 비어 있음)
# 투명 자리에 남은 검은 점을 지울 신4 시트 (구4 #180 바위 = 신4 레이아웃 #185, 시트 #175)
CLEAN_SHEETS = {175}


def old_scripts(d):
    base = 0x1800 if len(d) > 0x1800 else 0xf00
    out, cur = [], []
    for o in range(base, len(d) - 2, 3):
        a, b, c = d[o], d[o + 1], d[o + 2]
        if a == 0xfe:
            out.append(cur); cur = []
        elif a == 0xff:
            cur.append(('rgb', ) + rgb4(b, c) if b & 0x80 else ('c', b, c))
        else:
            cur.append(('f', a, b - 256 if b & 0x80 else b, c))
    return out


def rgb4(b1, b2):
    f = lambda v: 0 if v == 0 else min(255, ((v * 4 + 3) << 2) | ((v * 4 + 3) >> 4))
    return (f(b2 >> 4), f(b1 & 15), f(b2 & 15))


def new_layout(i):
    b = lib4.entry('BATTLE.DAT', i)
    grid = struct.unpack_from('<6144H', b)
    t = struct.unpack_from('<%dH' % ((len(b) - 12288) // 2), b, 12288)
    seqs, cur = [], []
    for k in range(0, len(t) - 3, 4):
        a, fr, dx, dy = t[k:k + 4]
        cmd, dur = a & 0xff, a >> 8
        sdx = dx - 0x10000 if dx & 0x8000 else dx
        sdy = dy - 0x10000 if dy & 0x8000 else dy
        if cmd == 0xff:
            seqs.append(cur); cur = []
        elif cmd == 0:
            cur.append(('f', fr, sdx + 32 * sdy, dur))
        elif cmd == 11:
            cur.append(('rgb', fr & 0xff, dx & 0xff, dy & 0xff))
        elif cmd == 1:
            cur.append(('c', 0, dur if dur else fr))
        elif cmd <= 10:
            cur.append(('c', cmd - 1, fr & 0xff))
        else:
            raise ValueError('BATTLE #%d: command %d' % (i, cmd))
    return grid, seqs   # 끝 표시 뒤 남은 항목은 버림


def frames_of(s):
    return [e[1] for e in s if e[0] == 'f']


def drawn(grid, f):
    return f < 32 and any(v != 0xffff for v in grid[f * 192:(f + 1) * 192])


def pick(ol, oseqs, nseqs, grid):
    """구4 시퀀스마다 쓸 신4 시퀀스 번호 (None = 빈 시퀀스, 'old' = 구4 시퀀스 그대로). 실패하면 이유 문자열."""
    out, notes = [], []
    for k, o in enumerate(oseqs):
        fo = frames_of(o)
        if not o:
            out.append(None); continue
        if ol in PARTY:
            if k >= len(nseqs) or not nseqs[k]:
                return None, '시퀀스 %d 없음' % k
            out.append(k); continue
        fn = [frames_of(n) for n in nseqs]
        if k < len(fn) and fn[k] == fo:
            out.append(k); continue
        same = [j for j, f in enumerate(fn) if f == fo]
        if same:
            out.append(same[0]); notes.append('%d<-신%d' % (k, same[0])); continue
        r = [(difflib.SequenceMatcher(None, fo, f).ratio(), j) for j, f in enumerate(fn) if f and j not in out]
        best = max(r) if r else (0, None)
        if best[0] >= 0.6:
            out.append(best[1]); notes.append('%d~신%d(%.2f)' % (k, best[1], best[0])); continue
        if k < len(nseqs) and nseqs[k]:
            out.append(k); notes.append('%d=신%d(다름)' % (k, k)); continue
        if all(drawn(grid, f) for f in fo):
            out.append('old'); notes.append('%d=구4 시퀀스' % k); continue
        return None, '시퀀스 %d 짝 없음' % k
    return out, ' '.join(notes)


def ticks(e):
    """항목 하나가 차지하는 시간 (플레이어: 프레임 = b2+1, 지우기 c 0 = b2+1, 그 밖 명령 0)."""
    if e[0] == 'f':
        return e[3] + 1
    if e[0] == 'c' and e[1] == 0:
        return e[2] + 1
    return 0


def evade_gap(s):
    """(c 4 위치, c 4 뒤 첫 c 2/c 3 위치, c 4 뒤 첫 c 3 까지 시간). c 4 가 하나가 아니거나 뒤에 c 3 이 없으면 None."""
    at = [q for q, e in enumerate(s) if e[:2] == ('c', 4)]
    if len(at) != 1:
        return None
    q4 = at[0]
    m = next((q for q in range(q4 + 1, len(s)) if s[q][0] == 'c' and s[q][1] in (2, 3)), None)
    h = next((q for q in range(q4 + 1, len(s)) if s[q][:2] == ('c', 3)), None)
    if h is None:
        return None
    return q4, m, sum(ticks(e) for e in s[q4 + 1:h])


def keep_evade_time(o, n):
    """회피(c 4)부터 맞는 순간(c 4 뒤 첫 c 3)까지 구4 시간을 지킨다.

    c 4 는 상대 쪽 회피 스크립트를 시작하고, 구4 는 그 뒤 회피가 끝날 만큼 자세를 멈춰 둔 다음
    휘두른다. 신4 레이아웃은 이 멈춤이 짧거나(#13 어빈 등) c 4 를 멈춤 뒤로 옮겨 놓아(#22, #24)
    회피가 휘두른 뒤에야 보인다. 그래서 신4 의 c 4 를 구4 시각에 걸친 프레임까지는 앞으로 당기고,
    그래도 모자라면 c 4 와 첫 효과음(c 2, 휘두름) 사이 프레임을 비율대로 늘린다.
    반환: (새 시퀀스, 늘어난 c 4~c 3 시간)
    """
    go, gn = evade_gap(o), evade_gap(n)
    if not go or not gn or gn[2] >= go[2]:
        return n, 0
    n = list(n)
    t_old = sum(ticks(e) for e in o[:go[0]])
    q4, gap = gn[0], gn[2]
    while gap < go[2] and q4 > 0:
        e = n[q4 - 1]
        if not (e[0] == 'f' or e[:2] == ('c', 2)):
            break
        if sum(ticks(x) for x in n[:q4]) <= t_old:      # 이 항목이 구4 의 c 4 시각보다 먼저 끝남
            break
        n[q4 - 1], n[q4] = n[q4], e
        q4 -= 1
        gap += ticks(e)
    need = go[2] - gap
    m = evade_gap(n)[1]
    fr = [q for q in range(q4 + 1, m) if n[q][0] == 'f']
    if need > 0 and fr:
        base = sum(n[q][3] + 1 for q in fr)
        left = need
        for k, q in enumerate(fr):
            e = n[q]
            add = left if k == len(fr) - 1 else (e[3] + 1) * need // base
            add = min(add, 255 - e[3])
            n[q] = ('f', e[1], e[2], e[3] + add)
            left -= add
    return n, evade_gap(n)[2] - gn[2]


def clean_chip(px):
    """px: 16x16 [(r,g,b) | None]. 검은 점(최대 성분 < 20)이 3개 이하로 뭉쳐 있고 밝은 칠 옆이 아니면 지움."""
    dark = lambda p: p is not None and max(p) < 20
    seen, removed = set(), 0
    for y in range(16):
        for x in range(16):
            if (x, y) in seen or not dark(px[y][x]):
                continue
            comp, stack, touch = [], [(x, y)], False
            seen.add((x, y))
            while stack:
                cx, cy = stack.pop(); comp.append((cx, cy))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nx, ny = cx + dx, cy + dy
                        if not (0 <= nx < 16 and 0 <= ny < 16) or (nx, ny) in seen:
                            continue
                        p = px[ny][nx]
                        if dark(p):
                            seen.add((nx, ny)); stack.append((nx, ny))
                        elif p is not None:
                            touch = True
            if len(comp) <= 3 and not touch:
                for cx, cy in comp:
                    px[cy][cx] = None
                removed += len(comp)
    return removed


def sheet_png(ns, path):
    """칩 832바이트 = 16행 x (u16 마스크, u16 행 플래그, u16 x16 RGB555) + 16x16 바이트 알파.
    알파 255 = 불투명, 그 밖 = 반투명 (신4_스프라이트팩/make_pack.py chips_np 와 같은 형식).
    엘렉트로 큐브(#187, 시트 #177)의 화면 가득 파란 칩(알파 61·128·189)과 번개 둘레 빛(알파 8~)이
    이 알파로 섞여 그려진다. PNG 알파에 그대로 옮기고, Lantern 은 1~254 를 반투명으로 섞는다."""
    b = lib4.entry('BATTLE.DAT', ns)
    n = len(b) // eg.CHIP
    rows = (n + 15) // 16
    im = Image.new('RGBA', (256, rows * 16), (0, 0, 0, 0))
    removed = 0
    for c in range(n):
        px = [[None] * 16 for _ in range(16)]
        al = b[c * eg.CHIP + 576:c * eg.CHIP + 832]
        for r in range(16):
            p = c * eg.CHIP + r * 36
            m = struct.unpack_from('<H', b, p)[0]
            v = struct.unpack_from('<16H', b, p + 4)
            for i in range(16):
                if not (m >> (15 - i)) & 1 and al[r * 16 + i]:
                    px[r][i] = eg.rgb(v[i])[:3]
        if ns in CLEAN_SHEETS:
            removed += clean_chip(px)
        for r in range(16):
            for i in range(16):
                if px[r][i] is not None:
                    im.putpixel(((c % 16) * 16 + i, (c // 16) * 16 + r), px[r][i] + (al[r * 16 + i],))
    im.save(path)
    return n, removed


def write_anim(path, head, sheet, grid, empty, scripts):
    """grid: 프레임 f 칸 i 값 = grid[f*192+i], empty 값은 빈칸."""
    L = ['# ' + head, 'sheet ' + sheet]
    for f in range(len(grid) // 192):
        cells = grid[f * 192:(f + 1) * 192]
        if all(v == empty for v in cells):
            continue
        L.append('frame %d' % f)
        for r in range(6):
            L.append(' '.join('ffff' if v == empty else '%04x' % v for v in cells[r * 32:(r + 1) * 32]))
    for k, s in enumerate(scripts):
        L.append('script %d' % k)
        for e in s:
            if e[0] == 'f':
                L.append('f %d %d %d' % e[1:])
            elif e[0] == 'c':
                L.append('c %d %d' % e[1:])
            else:
                L.append('rgb %02x %02x %02x' % e[1:])
    with open(path, 'w', encoding='utf-8', newline='\n') as fp:
        fp.write('\n'.join(L) + '\n')


def main(out):
    os.makedirs(out, exist_ok=True)
    rows, sheets = [], {}

    def model(ns):
        if ns not in sheets:
            name = 's%03d' % ns
            n, removed = sheet_png(ns, os.path.join(out, name + '.png'))
            sheets[ns] = name
            if removed:
                print('sheet %d: %d stray dark pixel(s) removed' % (ns, removed))
        return sheets[ns]

    pairs = {nl - 5: (nl, ns) for nl, ns in C.pairs() if nl - 5 < DATA13_COUNT}
    for ol in range(DATA13_COUNT):
        tag = 'DATA13#%d' % ol
        if ol in OLD_LAYOUT_NEW_SHEET:
            ns = OLD_LAYOUT_NEW_SHEET[ol]
            d = old4.rec('DATA13', ol)
            name = 'a%03d' % ol
            write_anim(os.path.join(out, name + '.anim'), '%s: 구4 레이아웃·스크립트, 신4 시트 BATTLE #%d' % (tag, ns),
                       model(ns), list(d[:0xf00]), 0xff, old_scripts(d))
            rows.append((tag, 'old+new_sheet', name + '.anim', model(ns), '신4 레이아웃 없음, 구4 #118 과 같은 시트'))
            continue
        if ol not in pairs:
            continue
        nl, ns = pairs[ol]
        if ol in KEEP_OLD:
            rows.append((tag, 'old', '-', '-', KEEP_OLD[ol])); continue
        d = old4.rec('DATA13', ol)
        oseqs = old_scripts(d)
        try:
            grid, nseqs = new_layout(nl)
        except Exception as e:
            rows.append((tag, 'old', '-', '-', '신4 읽기 실패 %s' % e)); continue
        sel, note = pick(ol, oseqs, nseqs, grid)
        if sel is None:
            rows.append((tag, 'old', '-', '-', note)); continue
        scripts = [[] if j is None else oseqs[k] if j == 'old' else nseqs[j] for k, j in enumerate(sel)]
        bad = [e for s in scripts for e in s if e[0] == 'f' and e[1] >= 32]
        if bad:
            rows.append((tag, 'old', '-', '-', '프레임 번호 32 이상')); continue
        fixed = []
        for k in range(len(scripts)):
            if scripts[k] and k < len(oseqs):
                scripts[k], more = keep_evade_time(oseqs[k], scripts[k])
                if more:
                    fixed.append('%d+%d' % (k, more))
        if fixed:
            note = (note + ' ' if note else '') + '회피 멈춤 ' + ','.join(fixed)
        name = 'a%03d' % ol
        write_anim(os.path.join(out, name + '.anim'),
                   '%s <- BATTLE.DAT #%d (시트 #%d)' % (tag, nl, ns), model(ns), list(grid), 0xffff, scripts)
        rows.append((tag, 'new', name + '.anim', model(ns), ('BATTLE #%d' % nl) + (' ' + note if note else '')))

    with open(os.path.join(out, 'battle.tsv'), 'w', encoding='utf-8', newline='\n') as fp:
        fp.write('# Lantern 전투 팩: 신4(Windows) BATTLE.DAT 의 전투 접사 그림 (make_battle_pack.py)\n')
        fp.write('# kind\trecord\tsource\tanim\tsheet\tnote\n')
        for r in rows:
            fp.write('anim\t' + '\t'.join(r) + '\n')
    n_new = sum(r[1] == 'new' for r in rows)
    print('%d record(s): %d new, %d old+new sheet, %d old' % (
        len(rows), n_new, sum(r[1] == 'old+new_sheet' for r in rows), sum(r[1] == 'old' for r in rows)))


if __name__ == '__main__':
    main(sys.argv[1])
