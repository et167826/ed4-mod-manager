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
  menu_panel.png   필드 메인 메뉴 바탕 160x320: SYSTEM#11 왼쪽 칸(검정 알파 200, 가는 테두리 선)의
                   x 0..152 에 오른쪽 끝 8열은 왼쪽 8열을 뒤집어 붙임. 위·아래 8줄은 테두리,
                   가운데 줄은 늘여 씀.
  shop.png         신4 상점 창 그림 한 장 (자리는 SHOP_SHEET 표, uistyle.lua 와 같음):
                   틀 칩 8개(SYSTEM#51 모양 0: 왼위·위·오른위·왼·오른·왼아래·아래·오른아래),
                   명령 글자 #29(보통)·#30(고른 모드) Buy/Sell/Equip/Cash, 구분선 #27·#28·#31 조각,
                   얼굴 14개(#47 칩 + #48 표, 번호 = 인물 번호) 와 UP·DOWN 각 3프레임,
                   목록 화살표·막대 칩(#7 0x30..0x39), 흰 점·검은 점(커서 상자·어둡게 깔기용),
                   지명 표지 틀 #51 모양 14가지(줄마다 칩 8개)
  dialogue.png     대화 창 512x112: 줄 0..79 = SYSTEM#39 대화 바탕(512x80), 줄 80..95 = 다음 표시
                   보석 8프레임(#7 칩 0x20..0x27), 줄 96..111 = 글자 색 무늬 9개(#7 칩 0x40..0x48:
                   흰, 초록, 금, 분홍, 빨강, 주황, 하늘, 노랑, 회색)
  battle_hp.png    전투 유닛 HP 막대 32x48 (BATTLE.DAT #495 의 위 3칸, 칸마다 16줄 중 위 4줄이 그림):
                   줄 0 남은 HP(하늘색), 줄 16 방금 깎인 몫(남색), 줄 32 빈 몫(회색). 신4 47a680
  closeup.png      전투 연출 창 테두리 512x80 (BATTLE.DAT #365 그대로): 줄 0..16 위 테두리,
                   17..32 아래(막대 홈 왼쪽), 33..48 아래(막대 홈 오른쪽), 49..64 찬 막대. 신4 422470
  menu_words.png   필드 메인 메뉴 글자 (MENU_WORDS 순서의 줄 x 2열: 보통 | 선택), 칸 144x32.
                   신4 SYSTEM#12(보통, 불투명)·#13(선택, 반투명 빛 띠)의 모양을 본떠
                   fonts/BerkshireSwash-Regular.ttf (SIL OFL, fonts/OFL.txt) 로 새로 그린다.
                   메뉴 줄이 신4와 달라(대열·도감·편의기능 등) 원본 글자 그림을 섞지 않는다.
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


def load_raw(lib, idx, name='SYSTEM.DAT'):
    """LIB 의 .DAT(기본 SYSTEM.DAT) 항목 idx 의 풀린 바이트 (그림 형식이 아닌 칩셋·표)."""
    d = open(os.path.join(lib, name), 'rb').read()
    n = struct.unpack_from('<I', d, 8)[0]
    offs = struct.unpack_from('<%dI' % (n + 1), d, 16)
    return ed4dec.entry(d, offs[idx])


def chipset(b):
    """칩셋: 칩마다 0x340 바이트 = 16줄 x (머리 4 + RGB555 16픽셀) + 알파 256(0..255)."""
    out = []
    for k in range(len(b) // 0x340):
        c = b[k * 0x340:(k + 1) * 0x340]
        px = np.frombuffer(b''.join(c[y * 36 + 4:y * 36 + 36] for y in range(16)), '<u2').astype(np.uint32)
        rgba = np.stack([((px >> 10) & 31) * 255 // 31, ((px >> 5) & 31) * 255 // 31, (px & 31) * 255 // 31,
                         np.frombuffer(c[0x240:0x340], np.uint8)], 1)
        out.append(rgba.astype(np.uint8).reshape(16, 16, 4))
    return out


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


MENU_WORDS = ['Magic', 'Item', 'Equipment', 'Formation', 'Battle', 'Codex', 'Assist', 'Others', 'Debug']
WORD_CELL = (144, 32)
WORD_BASE = 23      # 신4 글자 칸의 밑줄 (SYSTEM#12 'Item' 아래 끝)
WORD_SIZE = 23      # 글꼴 크기(px): 'Item' 이 #12 처럼 너비 48쯤
FONT = os.path.join(HERE, 'fonts', 'BerkshireSwash-Regular.ttf')


def word_mask(text, ss=4, bold=0.35):
    """글자 칸(144x32) 안 덮임 0..1. 크기 WORD_SIZE, 밑줄 WORD_BASE, 가운데 맞춤."""
    from PIL import ImageDraw, ImageFont
    px = WORD_SIZE
    f = ImageFont.truetype(FONT, int(round(px * ss)))
    W, H = WORD_CELL
    base = f.getbbox('x')[3]                   # 글꼴 원점에서 밑줄까지
    bb = f.getbbox(text, stroke_width=int(bold * ss))
    tw = bb[2] - bb[0]
    if tw > (W - 6) * ss:                      # 칸보다 넓으면 줄임
        f = ImageFont.truetype(FONT, int(round(px * ss * (W - 6) * ss / tw)))
        base = f.getbbox('x')[3]
        bb = f.getbbox(text, stroke_width=int(bold * ss))
        tw = bb[2] - bb[0]
    im = Image.new('L', (W * ss, H * ss))
    x = (W * ss - tw) // 2 - bb[0]
    y = WORD_BASE * ss - base
    ImageDraw.Draw(im).text((x, y), text, font=f, fill=255, stroke_width=int(bold * ss), stroke_fill=255)
    return np.array(im.resize((W, H), Image.LANCZOS)).astype(float) / 255


FIRE = np.array([[200, 8, 8], [245, 24, 8], [255, 70, 0], [255, 125, 0], [255, 180, 0], [255, 215, 10.0]])


def word_normal(a, seed):
    """#12 모양: 불투명, 빨강~주황~노랑이 불꽃처럼 얼룩진 획(부드러운 잡음, 획 가운데일수록
    밝게), 획 가장자리 한 줄은 어둡게, 바깥 1px 짙은 테두리."""
    H, W = a.shape
    inside = a > 0.45
    d = nd.distance_transform_edt(inside)
    n = nd.gaussian_filter(np.random.default_rng(seed).random((H, W)), 1.8)
    n = (n - n.mean()) / n.std()
    v = np.clip(0.42 + 0.2 * n + 0.15 * np.clip(d - 1.2, 0, 2), 0, 0.999) * (len(FIRE) - 1)
    i = v.astype(int)
    f = (v - i)[..., None]
    col = FIRE[i] * (1 - f) + FIRE[np.minimum(i + 1, len(FIRE) - 1)] * f
    ring = (d > 0) & (d < 1.5)
    col[ring] = col[ring] * np.array([0.85, 0.45, 0.3])
    edge = nd.binary_dilation(inside) & ~inside
    out = np.zeros((H, W, 4))
    out[inside, :3] = col[inside]
    out[edge, :3] = np.array([70, 14, 0.0])
    out[..., 3] = (inside | edge) * 255
    return out


def word_bar():
    """#13 의 빛 띠 (ffffa4): 가로 사다리꼴 x 세로 종 모양, 가장 짙은 곳 알파 96."""
    W, H = WORD_CELL
    x = np.arange(W)
    fx = np.clip(np.minimum(x - 9, W - 9 - x) / 38.0, 0, 1)
    fy = np.array([0, 8, 24, 48, 56, 48, 24, 8, 0]) / 56.0
    col = np.zeros(H)
    yy = np.arange(H)
    col = np.interp(yy, 6 + 2 * np.arange(9) + 32 - 32, fy, left=0, right=0)  # 6..22, 가운데 14
    return np.outer(col, fx) * 96


def word_high(a):
    """#13 모양: 하양 속, 연어색 반투명 가장자리, 뒤에 노란 빛 띠."""
    H, W = a.shape
    d = nd.distance_transform_edt(a > 0.5)
    t = np.clip((d - 0.6) / 1.0, 0, 1)[..., None]
    col = np.array([255, 172, 148.0]) * (1 - t) + np.array([255, 255, 246.0]) * t
    ga = np.clip(a * 1.15, 0, 1) * (0.55 + 0.45 * t[..., 0])
    ga = np.where(t[..., 0] > 0.5, 1.0, ga) * (a > 0.08)
    bar = word_bar() / 255
    # 글자를 빛 띠 위에 (알파 합성)
    oa = ga + bar * (1 - ga)
    rgb = (col * ga[..., None] + np.array([255, 255, 164.0]) * (bar * (1 - ga))[..., None]) / np.maximum(oa, 1e-6)[..., None]
    out = np.zeros((H, W, 4))
    out[..., :3] = rgb
    out[..., 3] = oa * 255
    return out


def make_menu_panel(src):
    a = arr(src)
    W = 160
    out = np.zeros((320, W, 4), np.uint8)
    out[:, :W - 8] = a[:, :W - 8]
    out[:, W - 8:] = a[:, 7::-1]
    return Image.fromarray(out, 'RGBA')


# shop.png 안 자리: 이름 -> (x, y, w, h). uistyle.lua 의 SHOP 표와 같게.
SHOP_SHEET = {
    'frame': (0, 0, 128, 16),        # 칩 8개 가로
    'cmd0': (0, 16, 64, 128),        # #29
    'cmd1': (64, 16, 64, 128),       # #30
    'hline': (128, 16, 256, 16),     # #27
    'piece': (128, 32, 64, 16),      # #31 (0,0)-(64,16)
    'vline': (384, 0, 16, 256),      # #28
    'faces': (0, 256, 448, 32),      # 얼굴 32x32 x 14
    'labels': (0, 288, 192, 16),     # UP 3, DOWN 3 (32x16)
    'bar': (192, 288, 160, 16),      # #7 칩 0x30..0x39
    'dots': (352, 288, 2, 1),        # 검정, 하양
    'frames': (0, 304, 128, 224),    # #51 모양 0..13, 줄마다 칩 8개 (지명 표지)
}


def make_shop(imgs, lib):
    sheet = np.zeros((528, 448, 4), np.uint8)

    def put(name, a):
        x, y, w, h = SHOP_SHEET[name]
        sheet[y:y + h, x:x + w] = a[:h, :w]
    frame = chipset(load_raw(lib, 51))
    put('frame', np.concatenate(frame[0:8], 1))
    put('frames', np.concatenate([np.concatenate(frame[8 * k:8 * k + 8], 1) for k in range(14)], 0))
    put('cmd0', arr(imgs[29]))
    put('cmd1', arr(imgs[30]))
    put('hline', arr(imgs[27]))
    put('piece', arr(imgs[31])[:16, :64])
    put('vline', arr(imgs[28]))
    chips = chipset(load_raw(lib, 47))
    table = np.frombuffer(load_raw(lib, 48), '<u2')

    def sprite(r, rows):
        # 표 한 칸 = 4x4 칩 번호, 열마다 아래에서 위로 (기준점이 아래). 가운데 두 열을 씀.
        rec = table[r * 16:(r + 1) * 16]
        out = np.zeros((16 * rows, 32, 4), np.uint8)
        for cx in range(2):
            for up in range(rows):
                k = int(rec[(cx + 1) * 4 + up])
                if k != 0xffff:
                    out[(rows - 1 - up) * 16:(rows - up) * 16, cx * 16:cx * 16 + 16] = chips[k]
        return out
    put('faces', np.concatenate([sprite(r, 2) for r in range(14)], 1))
    put('labels', np.concatenate([sprite(r, 1) for r in range(16, 22)], 1))
    c7 = chipset(load_raw(lib, 7))
    put('bar', np.concatenate(c7[0x30:0x3a], 1))
    put('dots', np.array([[[0, 0, 0, 255], [255, 255, 255, 255]]], np.uint8))
    return Image.fromarray(sheet, 'RGBA')


def make_dialogue(imgs, lib):
    sheet = np.zeros((112, 512, 4), np.uint8)
    sheet[:80] = arr(imgs[39])[:80, :512]
    c7 = chipset(load_raw(lib, 7))
    sheet[80:96, :128] = np.concatenate(c7[0x20:0x28], 1)
    sheet[96:112, :144] = np.concatenate(c7[0x40:0x49], 1)
    return Image.fromarray(sheet, 'RGBA')


def make_battle_hp(lib):
    im = as_image(load_raw(lib, 495, 'BATTLE.DAT'))
    return im.crop((0, 0, 32, 48))


def make_menu_words():
    W, H = WORD_CELL
    sheet = np.zeros((H * len(MENU_WORDS), W * 2, 4))
    for i, w in enumerate(MENU_WORDS):
        a = word_mask(w)
        sheet[i * H:(i + 1) * H, :W] = word_normal(a, i + 1)
        sheet[i * H:(i + 1) * H, W:] = word_high(a)
    return Image.fromarray(np.clip(sheet, 0, 255).astype(np.uint8), 'RGBA')


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 1
    lib, out = argv
    imgs = load_system(lib)
    need = [0, 1, 2, 4, 11, 27, 28, 29, 30, 31, 39, 52, 53]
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
    make_menu_panel(imgs[11]).save(os.path.join(out, 'menu_panel.png'))
    make_shop(imgs, lib).save(os.path.join(out, 'shop.png'))
    make_dialogue(imgs, lib).save(os.path.join(out, 'dialogue.png'))
    make_battle_hp(lib).save(os.path.join(out, 'battle_hp.png'))
    as_image(load_raw(lib, 365, 'BATTLE.DAT')).save(os.path.join(out, 'closeup.png'))
    make_menu_words().save(os.path.join(out, 'menu_words.png'))
    with open(os.path.join(out, 'ui.txt'), 'w', encoding='utf-8') as f:
        f.write('# Lantern UI pack (make_ui_pack.py)\n')
        f.write('title_cell %d %d\n' % (rw, rh))
        for i, p in enumerate(places):
            f.write('title_row %d %d %d %d %d\n' % ((i,) + p))
    print('UI 팩:', out)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
