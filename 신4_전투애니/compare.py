"""구4 DATA13 ↔ 신4 BATTLE.DAT 전투 애니 나란히 비교.

구4 레코드 i = 신4 레코드 i+5 (시트·레이아웃 순서 동일).
구4 레이아웃: 격자 u8 (0xF00 = 20칸, 0x1800 = 32칸) + 3바이트 (프레임, dx, 시간) 항목,
            ff = 명령(op, arg), fe = 시퀀스 끝.
신4 레이아웃: 격자 u16 6144 + 4×u16 (cmd|시간<<8, 프레임, dx, dy).
시간 단위는 둘 다 1/60초로 그림. dx 단위는 미확인이라 UNIT 픽셀로 그림.

사용: python compare.py <출력 폴더>
"""
import os, struct, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, r'D:/영웅전설 관련/도구/ED4_도구')
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import battle_anim as ba, export_gfx as eg
import lib4, old4

UNIT = 4
BG = (40, 44, 52)
HOLD = 30
FONT = ImageFont.truetype(r'C:/Windows/Fonts/malgun.ttf', 14)


# ---------- 구4 ----------
def old_layout(i):
    d = old4.rec('DATA13', i)
    gsz = 0x1800 if len(d) > 0x1800 + 3 and d[0xf00:0x1800].count(0xff) > 0x800 else 0xf00
    grid, seqs, cur = d[:gsz], [], []
    for o in range(gsz, len(d) - 2, 3):
        a, b, c = d[o], d[o + 1], d[o + 2]
        if a == 0xfe:
            if cur:
                seqs.append(cur)
            cur = []
        elif a == 0xff:
            cur.append(('cmd', b, c))
        else:
            cur.append((a, c, b - 256 if b & 0x80 else b, 0))
    if cur:
        seqs.append(cur)
    return grid, seqs


def old_frames(lay, sheet, need):
    grid, _ = old_layout(lay)
    tl = old4.tiles(sheet)
    out = {}
    for f in need:
        if (f + 1) * 6 * 32 <= len(grid):
            out[f] = old4.frame_img(grid, tl, f)
    return out


# ---------- 신4 ----------
def new_layout(i):
    b = lib4.entry('BATTLE.DAT', i)
    t = struct.unpack_from('<%dH' % ((len(b) - 12288) // 2), b, 12288)
    seqs, cur = [], []
    for k in range(0, len(t) - 3, 4):
        a, fr, dx, dy = t[k:k + 4]
        cmd, dur = a & 0xff, a >> 8
        if cmd == 0xff:
            if cur:
                seqs.append(cur)
            cur = []
        elif cmd == 0:
            cur.append((fr, dur, dx - 0x10000 if dx & 0x8000 else dx, dy - 0x10000 if dy & 0x8000 else dy))
        else:
            cur.append(('cmd', cmd, fr))
    if cur:
        seqs.append(cur)
    return struct.unpack_from('<6144H', b), seqs


_chips = {}
def new_frames(lay, sheet, need):
    grid, _ = new_layout(lay)
    if sheet not in _chips:
        _chips.clear()
        _chips[sheet] = eg.chips(lib4.entry('BATTLE.DAT', sheet))
    ch = _chips[sheet]
    return {f: ba.frame_image(grid, ch, f) for f in need if f < 32}


def normalize_new(seq):
    """신4 는 걸어 나간 상태를 dx+32 로 적음. 큰 점프가 나오면 기준을 바꿔 구4 좌표로 맞춤."""
    out, off, prev = [], 0, None
    for s in seq:
        if s[0] == 'cmd':
            out.append(s); continue
        f, dur, dx, dy = s
        if prev is not None and abs(dx - prev) >= 20:
            off = -32 if dx >= 16 else 0
        prev = dx
        out.append((f, dur, dx + off, dy))
    return out


# ---------- 공통 ----------
def timeline(seq, frames):
    """[(tick, frame, x, y)] 와 총 길이. 시간 0 항목은 마지막만 유지."""
    ev, t = [], 0
    shown = [s for s in seq if s[0] != 'cmd' and s[0] in frames]
    for k, (f, dur, dx, dy) in enumerate(shown):
        if dur == 0 and k != len(shown) - 1:
            continue
        ev.append((t, f, dx * UNIT, dy * UNIT))
        t += dur if dur else HOLD
    return ev, t


def bbox(ev, frames):
    bs = []
    for _, f, x, y in ev:
        b = frames[f].getbbox()
        if b:
            bs.append((b[0] + x, b[1] + y, b[2] + x, b[3] + y))
    if not bs:
        return None
    return (min(b[0] for b in bs) - 4, min(b[1] for b in bs) - 4,
            max(b[2] for b in bs) + 4, max(b[3] for b in bs) + 4)


def at(ev, t):
    cur = None
    for e in ev:
        if e[0] <= t:
            cur = e
        else:
            break
    return cur


def pair_gif(o, n, path, scale=2):
    """o, n = (ev, total, frames) 또는 None. 위 구4, 아래 신4."""
    sides = [s for s in (o, n)]
    bx = [bbox(s[0], s[2]) for s in sides if s and s[0]]
    bx = [b for b in bx if b]
    if not bx:
        return False
    U = (min(b[0] for b in bx), min(b[1] for b in bx), max(b[2] for b in bx), max(b[3] for b in bx))
    boxes = [U if s else None for s in sides]
    W = U[2] - U[0]
    H = [U[3] - U[1], U[3] - U[1]]
    total = max(s[1] for s in sides if s) + 20
    ticks = sorted({0} | {e[0] for s in sides if s for e in s[0]})
    ticks = [t for t in ticks if t < total]
    LH = 18
    imgs, durs = [], []
    for k, t in enumerate(ticks):
        nxt = ticks[k + 1] if k + 1 < len(ticks) else total
        can = Image.new('RGB', (W * scale, (H[0] + H[1]) * scale + LH * 2), BG)
        dr = ImageDraw.Draw(can)
        y0 = 0
        for si, (s, b, h, lab) in enumerate(zip(sides, boxes, H, ('구4 (DOS)', '신4 (Win)'))):
            dr.text((4, y0 + 1), lab, fill=(230, 230, 230), font=FONT)
            if s and b:
                e = at(s[0], t)
                if e:
                    _, f, x, y = e
                    lay = Image.new('RGBA', (W, h), BG + (255,))
                    lay.alpha_composite(s[2][f], (x - b[0], y - b[1]))
                    can.paste(lay.convert('RGB').resize((W * scale, h * scale), Image.NEAREST), (0, y0 + LH))
            elif not s:
                dr.text((4, y0 + LH + 4), '없음', fill=(200, 120, 120), font=FONT)
            y0 += LH + h * scale
        imgs.append(can)
        durs.append(max(20, round((nxt - t) * 1000 / 60 / 10) * 10))
    if not imgs:
        return False
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=durs, loop=0)
    return True


def strip(frames, scale=2, maxw=2400):
    ims = []
    for f in sorted(frames):
        b = frames[f].getbbox()
        if b:
            ims.append((f, frames[f].crop(b)))
    if not ims:
        return Image.new('RGB', (40, 40), BG)
    rows, cur, w = [], [], 0
    for f, im in ims:
        if cur and w + im.width + 6 > maxw // scale:
            rows.append(cur); cur, w = [], 0
        cur.append((f, im)); w += im.width + 6
    rows.append(cur)
    RW = max(sum(im.width + 6 for _, im in r) for r in rows)
    RH = [max(im.height for _, im in r) + 14 for r in rows]
    can = Image.new('RGBA', (RW, sum(RH)), BG + (255,))
    dr = ImageDraw.Draw(can)
    y = 0
    for r, h in zip(rows, RH):
        x = 0
        for f, im in r:
            dr.text((x + 1, y), str(f), fill=(160, 160, 160))
            can.alpha_composite(im, (x, y + 12))
            x += im.width + 6
        y += h
    return can.convert('RGB').resize((can.width * scale, can.height * scale), Image.NEAREST)


def contact(o_fr, n_fr, path):
    a, b = strip(o_fr), strip(n_fr)
    LH = 22
    can = Image.new('RGB', (max(a.width, b.width), a.height + b.height + LH * 2), BG)
    dr = ImageDraw.Draw(can)
    dr.text((4, 2), '구4 프레임', fill=(230, 230, 230), font=FONT)
    can.paste(a, (0, LH))
    dr.text((4, LH + a.height + 2), '신4 프레임', fill=(230, 230, 230), font=FONT)
    can.paste(b, (0, LH * 2 + a.height))
    can.save(path)


def pairs():
    """신4 battle_anim 짝(레이아웃, 시트) 중 구4 범위 안의 것."""
    ent = eg.read_archive(os.path.join(lib4.LIB, 'BATTLE.DAT'))
    queue, used, ps, prev = [], 0, [], False
    for i in sorted(ent):
        b = ent[i]
        if b is None:
            prev = False; continue
        if eg.is_sheet(b):
            if prev: queue.append(i)
            elif used and used < len(queue): pass
            else: queue, used = [i], 0
            prev = True; continue
        prev = False
        if ba.is_layout(b) and used < len(queue):
            ps.append((i, queue[used])); used += 1
    return ps


def run(out):
    os.makedirs(out, exist_ok=True)
    res = []
    for nl, ns in pairs():
        ol, os_ = nl - 5, ns - 5
        item = dict(old_lay=ol, old_sheet=os_, new_lay=nl, new_sheet=ns, anims=[])
        if ol >= 250:
            item['only'] = 'new'
            res.append(item); continue
        try:
            og, oseqs = old_layout(ol)
            nseqs = [normalize_new(s) for s in new_layout(nl)[1]]
            oneed = sorted({s[0] for q in oseqs for s in q if s[0] != 'cmd'})
            nneed = sorted({s[0] for q in nseqs for s in q if s[0] != 'cmd'})
            ofr = old_frames(ol, os_, oneed)
            nfr = new_frames(nl, ns, nneed)
        except Exception as e:
            item['error'] = repr(e); res.append(item); print(nl, e); continue
        tag = 'o%03d_n%03d' % (ol, nl)
        contact(ofr, nfr, os.path.join(out, tag + '_frames.png'))
        item['contact'] = tag + '_frames.png'
        for k in range(max(len(oseqs), len(nseqs))):
            o = timeline(oseqs[k], ofr) + (ofr,) if k < len(oseqs) else None
            n = timeline(nseqs[k], nfr) + (nfr,) if k < len(nseqs) else None
            o = o if o and o[0] else None
            n = n if n and n[0] else None
            if not o and not n:
                continue
            fn = '%s_a%d.gif' % (tag, k)
            if pair_gif(o, n, os.path.join(out, fn)):
                item['anims'].append(dict(k=k, gif=fn, old=bool(o), new=bool(n),
                                          ot=o[1] if o else 0, nt=n[1] if n else 0,
                                          ocmd=[s[1:] for s in oseqs[k] if s[0] == 'cmd'] if k < len(oseqs) else [],
                                          ncmd=[s[1:] for s in nseqs[k] if s[0] == 'cmd'] if k < len(nseqs) else []))
        res.append(item)
        print(tag, len(item['anims']))
    with open(os.path.join(out, 'pairs.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    run(sys.argv[1])
