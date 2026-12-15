"""신4(新英雄伝説4 Win) 화면 틀·창 테두리·상태 패널·타이틀 그림으로 Lantern UI 팩 만들기.

usage: python make_ui_pack.py <신4 LIB 폴더> <출력 폴더>

Lantern 은 640x400 화면을 그대로 두고, 이 팩이 있으면 설정(ui_style=new4)으로 화면 배치를
신4처럼 바꾼다: 필드 창(512x256)을 x=16 으로, 오른쪽 장식·아래 띠·로즈/피스카 원판은 신4 화면 틀.
입력은 사용자의 신4 LIB 폴더의 SYSTEM.DAT (일본판 원본). 팬 한글 패치 파일(SYSTEM.KAT 등)은 읽지 않는다.

결과 (출력 폴더):
  frame.png        640x400 화면 틀. 신4 SYSTEM#0(640x480)에서
                   - 오른쪽 열(x>=536)과 필드 창 옆·아래 띠: 원본 y-72
                   - 위 테두리(y 0..8, x<536): 원본 y 8..16
                   - 아래 상자 안(y 296..392): 원본 상자 368..448(80줄)을 96줄로 늘림
                   - 맨 아래 테두리(y 392..400, x<536): 원본 448..456
  status.png       512x96 상태 패널 바탕 (SYSTEM#1 갈색 띠 512x80 을 세로로 늘림)
  digits.png       SYSTEM#2 그대로 (숫자 3색, HP/MP/Lv 글자, 게이지)
  hline.png        창 가로 테두리 조각 (SYSTEM#27 의 줄 7행: 왼끝 24 | 가운데 무늬 24 | 늘일 1열 | 오른끝 24)
  vline.png        창 세로 테두리 조각 (SYSTEM#28, 같은 순서를 세로로)
  title.png        640x400 타이틀 바탕 (SYSTEM#4) - 메뉴 글자를 지우고 y 32..432
  title_rows.png   타이틀 메뉴 글자 6줄 x 3상태(보통·선택·못 고름), 줄마다 바탕째 잘라 붙인 그림.
                   열 = 상태, 행 = 줄. 한 칸 크기·자리는 ui.txt
  ui.txt           title_row <줄> <x> <y> <w> <h> (화면 자리), 칸 크기
"""
import os
import struct
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '신4_스프라이트팩'))
import ed4dec  # noqa: E402  (Falcom LZ)

SHIFT = 72          # 신4 화면 틀 y -> Lantern y (필드 창 아래·오른쪽 열)
SPLIT = 536         # 이 열부터 오른쪽 장식(원본 y-72 그대로)
TITLE_Y0 = 32       # 타이틀 바탕을 자르는 첫 줄 (480 -> 400)


def as_image(b):
    """u32 width, u32 height, RGB555 pixels [, one alpha byte 0..32 per pixel]."""
    if not b or len(b) < 8:
        return None
    w, h = struct.unpack_from('<II', b)
    n = w * h
    if not (0 < w <= 4096 and 0 < h <= 4096) or len(b) not in (8 + 2 * n, 8 + 3 * n):
        return None
    px = np.frombuffer(b, '<u2', n, 8).astype(np.uint32)
    a = np.full(n, 255, np.uint32)
    if len(b) == 8 + 3 * n:
        a = np.minimum(255, np.frombuffer(b, np.uint8, n, 8 + 2 * n).astype(np.uint32) * 8)
    rgba = np.stack([((px >> 10) & 31) * 255 // 31, ((px >> 5) & 31) * 255 // 31, (px & 31) * 255 // 31, a], 1)
    return Image.fromarray(rgba.astype(np.uint8).reshape(h, w, 4), 'RGBA')


def load_system(lib):
    """SYSTEM.DAT pictures by entry number (the Japanese release; no fan patch file)."""
    imgs = {}
    for name in ('SYSTEM.DAT',):
        p = os.path.join(lib, name)
        if not os.path.exists(p):
            continue
        d = open(p, 'rb').read()
        n = struct.unpack_from('<I', d, 8)[0]
        offs = struct.unpack_from('<%dI' % (n + 1), d, 16)
        for i in range(n):
            if offs[i + 1] <= offs[i]:
                continue
            try:
                im = as_image(ed4dec.entry(d, offs[i]))
            except Exception:
                im = None
            if im is not None:
                imgs[i] = im
    return imgs


def arr(im):
    return np.array(im.convert('RGBA'))


def make_frame(src):
    a = arr(src)                                  # 480 x 640
    out = np.zeros((400, 640, 4), np.uint8)
    out[:, :] = a[SHIFT:SHIFT + 400]              # everything: y - 72
    out[0:8, :SPLIT] = a[8:16, :SPLIT]            # top border
    # box: 368..448 (80 rows) -> 296..392 (96 rows), rows of the middle repeated
    box = a[368:448, :SPLIT]
    idx = np.round(np.linspace(0, 79, 96)).astype(int)
    out[296:392, :SPLIT] = box[idx]
    out[392:400, :SPLIT] = a[448:456, :SPLIT]
    return Image.fromarray(out)


def make_status(src):
    strip = src.crop((0, 0, 512, 80))
    return strip.resize((512, 96), Image.LANCZOS)


def strip_pieces(line, vertical):
    """Border line (224 long, 7 wide in 16x256 / 256x16): left end 24, centre 24, one middle
    column, right end 24, put side by side (vertical: one above the other)."""
    a = arr(line)
    if vertical:
        a = a.transpose(1, 0, 2)
    a = a[0:8, 16:240]                             # 8 x 224
    left, right = a[:, 0:24], a[:, 200:224]
    centre = a[:, 100:124]
    mid = a[:, 60:61]
    out = np.concatenate([left, centre, mid, right], 1)
    if vertical:
        out = out.transpose(1, 0, 2)
    return Image.fromarray(np.ascontiguousarray(out))


def harmonic_fill(img, mask, iters=600):
    """Masked pixels replaced by the average of their neighbours, repeated (smooth fill)."""
    f = img.astype(float).copy()
    f[mask] = 0
    for _ in range(iters):
        p = np.pad(f, ((1, 1), (1, 1), (0, 0)), mode='edge')
        avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4
        f[mask] = avg[mask]
    return f


def runs(v):
    r, s = [], None
    for i, x in enumerate(list(v) + [False]):
        if x and s is None:
            s = i
        if not x and s is not None:
            r.append((s, i))
            s = None
    return r


def make_title(bg, normal, high):
    """bg = SYSTEM#4 (640x480, words baked in at (256,208)), normal / high = SYSTEM#52 / 53
    (the 128x176 block of the words, normal and chosen). Returns the clean picture cut to
    640x400, the row strip picture and the row places."""
    BX, BY = 256, 208
    b = arr(bg)[..., :3].astype(float)
    n = arr(normal)[..., :3].astype(float)
    h = arr(high)[..., :3].astype(float)
    diff = np.abs(h - n).max(2)
    mask = diff > 6
    # grow the mask by 2 pixels (the outer glow)
    for _ in range(2):
        m = mask.copy()
        m[1:] |= mask[:-1]; m[:-1] |= mask[1:]; m[:, 1:] |= mask[:, :-1]; m[:, :-1] |= mask[:, 1:]
        mask = m
    full_mask = np.zeros(b.shape[:2], bool)
    full_mask[BY:BY + 176, BX:BX + 128] = mask
    clean = harmonic_fill(b, full_mask)
    cblock = clean[BY:BY + 176, BX:BX + 128]
    # a word = its own pixels with a coverage from how far they stand from the clean
    # background (0 there, 1 from 48 levels on), so it can be put over another background
    def layer(w):
        a = np.clip(np.abs(w - cblock).max(2) / 48.0, 0, 1) * mask
        return np.concatenate([w, a[..., None]], 2)
    add_n, add_h = layer(n), layer(h)

    # glyph bodies (bright orange of the normal words): where a word is centred and stands
    core = n[..., 1] > 150

    def measure(c):
        """Centre column and baseline row of a glyph mask: the baseline is the last row as
        full as a third of the fullest (swashes and descenders below it left out)."""
        cols = np.where(c.any(0))[0]
        cnt = c.sum(1)
        rows = np.where(cnt >= cnt.max() / 3)[0]
        return (cols[0] + cols[-1] + 1) / 2, rows[-1]

    # word bands (rows of the block) and their extents (layers: r, g, b, coverage)
    bands = runs((diff > 20).any(1))
    assert len(bands) == 5, bands
    words = []
    for a0, a1 in bands:
        cols = runs(mask[a0:a1].any(0))
        x0, x1 = cols[0][0], cols[-1][1]
        cx, base = measure(core[a0:a1, x0:x1])
        words.append(dict(n=add_n[a0:a1, x0:x1], h=add_h[a0:a1, x0:x1], cx=cx, base=base))

    # "Codex" (the books row): C o of Continue, d of Load, e of Continue, x of Exit; letters
    # cut at columns of the block, each on its own baseline, one pixel between their bodies
    def cut(k, c0, c1, l0, l1, bottom):
        """Letter of word k: block columns c0..c1, its body columns l0..l1; only what lies
        within 3 pixels of that body (its glow and outline, not the neighbours')."""
        a0, a1 = bands[k]
        body = np.zeros(core.shape, bool)
        body[a0:a1, l0:l1] = core[a0:a1, l0:l1]
        near = nd.binary_dilation(body, iterations=3)
        soft = nd.gaussian_filter(near.astype(float), 1.0)[a0:a1, c0:c1]
        lay = []
        for src in (add_n, add_h):
            p = src[a0:a1, c0:c1].copy()
            p[..., 3] *= soft
            lay.append(p)
        c = body[a0:a1, c0:c1]
        cols = np.where(c.any(0))[0]
        return lay[0], lay[1], c, cols[0], cols[-1] + 1, bottom - a0
    # bottoms (block rows) of the bodies of o (Continue), the bowl of d (Load), x (Exit):
    # C o e stay as Continue has them, d and x put level with them
    parts = [cut(0, 20, 54, 22, 51, 31), cut(1, 72, 92, 76, 89, 61), cut(0, 90, 108, 94, 105, 31),
             cut(4, 56, 78, 60, 74, 159)]
    hgt, BASE = 34, 26
    width = sum(p[0].shape[1] for p in parts) + 8
    cn = np.zeros((hgt, width, 4))
    ch = np.zeros((hgt, width, 4))
    cc = np.zeros((hgt, width), bool)
    right = None
    for pn, ph, pc, l0, l1, base in parts:
        x = 2 if right is None else right - l0      # body starts right after the last
        y = BASE - base
        ys0, ys1 = max(0, -y), min(pn.shape[0], hgt - y)
        sl = (slice(y + ys0, y + ys1), slice(x, x + pn.shape[1]))
        for dst, src in ((cn, pn[ys0:ys1]), (ch, ph[ys0:ys1])):
            take = src[..., 3] > dst[sl][..., 3]   # the more covering letter wins
            dst[sl][take] = src[take]
        cc[sl] |= pc[ys0:ys1]
        right = x + l1
    cx, base = measure(cc)
    codex = dict(n=cn, h=ch, cx=cx, base=base)
    order = [words[0], words[1], words[2], codex, words[3], words[4]]

    # rows: 6 words, 32 apart, centred on the block's centre line; in a cell each word's body
    # centred and its baseline on row 23
    cut_y0 = TITLE_Y0
    clean_crop = clean[cut_y0:cut_y0 + 400]
    pitch, rh, rw = 32, 32, 160
    top = BY - cut_y0 + 88 - pitch * 3             # block centre (y 88 of 176) at the middle
    cx = BX + 64
    places = []
    sheet = np.zeros((rh * 6, rw * 3, 3))
    for i, w in enumerate(order):
        ry = top + i * pitch
        rx = cx - rw // 2
        places.append((rx, ry, rw, rh))
        under = clean_crop[ry:ry + rh, rx:rx + rw]
        for s, lay in enumerate((w['n'], w['h'], None)):
            if lay is None:                         # cannot be chosen: grey, dim
                lay = w['n'].copy()
                lay[..., :3] = np.repeat(lay[..., :3].mean(2, keepdims=True), 3, 2) * 0.5
            cell = under.copy()
            ah, aw = lay.shape[:2]
            oy, ox = 23 - int(w['base']), int(round(rw / 2 - w['cx']))
            ys0, xs0 = max(0, -oy), max(0, -ox)
            ys1, xs1 = min(ah, rh - oy), min(aw, rw - ox)
            src = lay[ys0:ys1, xs0:xs1]
            dst = cell[oy + ys0:oy + ys1, ox + xs0:ox + xs1]
            a = src[..., 3:4]
            dst[:] = dst * (1 - a) + src[..., :3] * a
            sheet[i * rh:(i + 1) * rh, s * rw:(s + 1) * rw] = cell
    to_img = lambda f: Image.fromarray(np.clip(f, 0, 255).astype(np.uint8), 'RGB')
    return to_img(clean_crop), to_img(sheet), places, (rw, rh)


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 1
    lib, out = argv
    imgs = load_system(lib)
    need = [0, 1, 2, 4, 27, 28, 52, 53]
    miss = [i for i in need if i not in imgs]
    if miss:
        print('SYSTEM 그림이 없음:', miss)
        return 1
    os.makedirs(out, exist_ok=True)
    make_frame(imgs[0]).convert('RGB').save(os.path.join(out, 'frame.png'))
    make_status(imgs[1]).convert('RGB').save(os.path.join(out, 'status.png'))
    imgs[2].save(os.path.join(out, 'digits.png'))
    strip_pieces(imgs[27], False).save(os.path.join(out, 'hline.png'))
    strip_pieces(imgs[28], True).save(os.path.join(out, 'vline.png'))
    title, rows, places, (rw, rh) = make_title(imgs[4], imgs[52], imgs[53])
    title.save(os.path.join(out, 'title.png'))
    rows.save(os.path.join(out, 'title_rows.png'))
    with open(os.path.join(out, 'ui.txt'), 'w', encoding='utf-8') as f:
        f.write('# Lantern UI pack (make_ui_pack.py)\n')
        f.write('title_cell %d %d\n' % (rw, rh))
        for i, p in enumerate(places):
            f.write('title_row %d %d %d %d %d\n' % ((i,) + p))
    print('UI 팩:', out)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
