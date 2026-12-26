"""장면마다 한 번씩 나오는 인물의 동작(구4 시트)을 신4 그림으로 만든 Lantern 팩 모델들.

팩에는 make_pack.py 가 write() 로 넣음. 신4 의 같은 번호 시트는 구4 그림 그대로라 다른 번호의 신4 그림에서 가져온다.
  ERVIN_FALL     봉인의 땅(G#70) 명부로 떨어지며 도는 어빈      신4 CHR#233
  WARP_ERVIN     전송 때 흐려지는 어빈과 빛                     신4 CHR#109
  LUCA_BED       기아 공장 안쪽(C#32) 침대의 루카                신4 CHR#122
  BOLGADE_CART   세타 근처 길(D#78~D#80) 마차에 주문 거는 볼게이드  bolgade_cast_model 의 그림 + 구4 번개
  MICHEL_CAST_*  세타 근처 길·진실의 섬(D#22) 주문 거는 미첼    신4 COMMON#84
  BOLGADE_ORB    발크드 신전(E#28) 통신구 속 볼게이드            신4 COMMON#102 를 구4 구 안에
  BERIAS_SHATTER 봉인의 땅(G#19) 빛에 부서지는 베리어스         신4 COMMON#46 의 색과 윤곽으로 구4 단계를 다시 그림
  SERINE_GLOW    스코티아호(E#3) 눈을 감고 번쩍이는 세리느       신4 CHR#63 + 구4 와 다른 부분
  YOUNG_KICK     전망 좋은 오두막(A#6) 걷어차는 어린 어빈·마일   신4 CHR#73·74 + 구4 와 다른 부분(발)
  YOUNG_STARTLE  같은 곳에서 놀라는 둘                           신4 CHR#73·74 + 구4 와 다른 부분(눈·입·팔)

구4 동작은 구4 걷는 그림을 고친 것이고 신4 걷는 그림은 구4 와 픽셀 자리가 같다. 그래서 act() 는 구4 동작에서 걷는 그림과
다른 픽셀만 골라 신4 색으로 바꿔 신4 걷는 그림에 옮긴다.
모델의 앞 칩들은 구4 시트 그대로(인물이 아닌 프레임이 그대로 쓴다), 새 칩은 그 뒤.
"""
import struct
import numpy as np
from PIL import Image
from common import old_np, old_rec
from sick_lutis_model import save
import bolgade_cast_model

NONE = 0xffff
WALK = 'DATA12#263'
WHITE, BLACK, SKY, NAVY, BLUE, RED = \
    (239, 239, 223), (0, 0, 0), (109, 190, 239), (44, 77, 93), (28, 109, 207), (223, 77, 28)


def old_ids(table, f):
    return [v - 1 & 0xffff for v in old_rec(table)[f * 8:f * 8 + 8]]


def old_pic(sheet, table, f):
    """구4 프레임을 64x64 의 가운데 두 열에."""
    chips, im = old_np(sheet), np.zeros((64, 64, 4), np.uint8)
    for j, v in enumerate(old_ids(table, f)):
        if v < len(chips):
            y, x = (3 - j % 4) * 16, 16 + j // 4 * 16
            im[y:y + 16, x:x + 16] = chips[v]
    return im


def new_pic(chips, table, f):
    im = np.zeros((64, 64, 4), np.uint8)
    for j, v in enumerate(struct.unpack_from('<16H', table, f * 32)):
        if v < len(chips):
            y, x = (3 - j % 4) * 16, j // 4 * 16
            im[y:y + 16, x:x + 16] = chips[v]
    return im


def shift(im, dy, dx=0):
    out = np.zeros_like(im)
    h, w = im.shape[:2]
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = im[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def model(out, name, sheet, table, pictures):
    """pictures: 구4 프레임 → 64x64 그림."""
    chips, lines, at = list(old_np(sheet)), [], {}
    for f, im in pictures.items():
        new = []
        for i in range(16):
            y, x = (3 - i % 4) * 16, i // 4 * 16
            c = im[y:y + 16, x:x + 16]
            if not c[..., 3].any():
                new.append(NONE)
                continue
            k = c.tobytes()
            if k not in at:
                at[k] = len(chips)
                chips.append(c)
            new.append(at[k])
        lines.append(' '.join('%04x' % v for v in new + old_ids(table, f)) + '\n')
    save(out, name, chips, lines)
    return name, (sheet,)


def halves(im):
    """64 폭 그림을 나란히 선 두 오브젝트의 그림 둘로."""
    out = []
    for x in (0, 32):
        p = np.zeros_like(im)
        p[:, 16:48] = im[:, x:x + 32]
        out.append(p)
    return out


def is_(im, rgb):
    return (im[..., 3] > 0) & (im[..., :3] == rgb).all(-1)


def act(old, walks):
    """old = 구4 동작, walks = [(구4 걷기, 신4 걷기)]. 가장 가까운 걷기를 찾아 다른 픽셀을 옮긴다.
    몸을 낮춘 동작은 줄마다 내려간 만큼이 달라 줄마다 자리를 맞춘다."""
    best = None
    for a, b in walks:
        tries = [(shift(a, dy), shift(b, dy)) for dy in (0, 1, 2, -1)]
        miss = np.stack([(t[0] != old).any(-1).sum(1) for t in tries])
        pick = miss.argmin(0)
        n = miss.min(0).sum()
        if best is None or n < best[0]:
            best = (n, np.stack([tries[k][0][y] for y, k in enumerate(pick)]),
                    np.stack([tries[k][1][y] for y, k in enumerate(pick)]))
    _, base, new = best
    diff, out = (base != old).any(-1), new.copy()
    white = np.pad(is_(old, WHITE), 1).astype(int)          # 크게 뜬 눈: 흰 덩어리는 걷는 그림의 흰자와 겹친 곳까지 통째로
    count = sum(white[1 + a:65 + a, 1 + b:65 + b] for a in (-1, 0, 1) for b in (-1, 0, 1))
    core = np.pad(is_(old, WHITE) & (count >= 6) & (np.arange(64)[:, None] >= 27), 1)
    diff |= is_(old, WHITE) & (sum(core[1 + a:65 + a, 1 + b:65 + b].astype(int) for a in (-1, 0, 1) for b in (-1, 0, 1)) > 0)
    diff |= is_(old, BLACK) & (count >= 7) & (np.arange(64)[:, None] >= 27)
    ys, xs = np.nonzero((base[..., 3] > 0) & (new[..., 3] > 0) & ~diff)
    was, now = base[ys, xs, :3], new[ys, xs]
    for y, x in zip(*np.nonzero(diff)):
        p = old[y, x]
        around = is_(old[max(y - 1, 0):y + 2, x - 1:x + 2], WHITE).sum()
        same = np.nonzero((was == p[:3]).all(-1))[0]        # 같은 구4 색이 가까이서 어떤 신4 색이 되었나
        if not p[3]:
            out[y, x] = 0
        elif tuple(p[:3]) == WHITE or tuple(p[:3]) == BLACK and around >= 4 or not len(same):     # 눈과 눈동자
            out[y, x] = p
        elif tuple(p[:3]) == RED and 29 <= x <= 34 and 33 <= y <= 43:          # 벌린 입
            out[y, x] = p
        else:
            c = now[same[np.argsort((ys[same] - y) ** 2 + (xs[same] - x) ** 2, kind='stable')[:9]]]
            out[y, x] = c[np.argsort(c[:, :3].sum(1), kind='stable')[len(c) // 2]]
    return out


def toward(im, rgb, t):
    out = im.copy()
    out[..., :3] = np.rint(im[..., :3] * (1 - t) + np.array(rgb) * t)
    return out


def glow_outline(im):
    """어두운 윤곽을 남색으로 띄우고 나머지를 조금 밝힘 (구4 번쩍이는 프레임)."""
    light = im[..., :3] @ np.array((.299, .587, .114))
    t = np.clip((52 - light) / 36, 0, 1)[..., None]
    out = toward(im, WHITE, .2)
    out[..., :3] = np.rint(out[..., :3] * (1 - t) + np.array((49, 90, 115)) * t)
    return out


def shatter(new, old):
    """구4 의 단계 그림(윤곽만 남은 몸)을 신4 윤곽에 맞춰 줄마다 폭을 바꿔 옮긴다. old: 단계 → 그림."""
    on = new[..., 3] > 0
    shape = old[4][..., 3] > 0                     # 구4 몸의 자리
    rows_new, rows_old = np.nonzero(on.any(1))[0], np.nonzero(shape.any(1))[0]
    edge = on & ~(shift(new, 1)[..., 3].astype(bool) & shift(new, -1)[..., 3].astype(bool)
                  & shift(new, 0, 1)[..., 3].astype(bool) & shift(new, 0, -1)[..., 3].astype(bool))
    light = new[..., :3] @ np.array((.299, .587, .114))
    out = {0: new, 2: toward(new, WHITE, .5)}
    line = new.copy()
    line[..., :3] = np.where((edge | (light < 26))[..., None], SKY, WHITE)
    out[3] = line
    for f in (4, 5, 8, 9):
        p = np.zeros_like(new)
        if f != 4:
            p[old[f][..., 3] > 0] = WHITE + (255,)
        fill = {4: WHITE, 5: BLUE, 8: NAVY, 9: NAVY}[f]
        for y in rows_new:
            v = int(round((y - rows_new[0]) * (rows_old[-1] - rows_old[0]) / (rows_new[-1] - rows_new[0]))) + rows_old[0]
            xs, xo = np.nonzero(on[y])[0], np.nonzero(shape[v])[0]
            for x in xs:
                u = int(round((x - xs[0]) * (xo[-1] - xo[0]) / max(xs[-1] - xs[0], 1))) + xo[0]
                q = old[f][v, u]
                deep = shape[max(v - 2, 0):v + 3, u - 2:u + 3].all()
                p[y, x] = q if deep and q[3] else fill + (255,)
                if edge[y, x]:
                    p[y, x] = SKY + (255,)
        if f == 4:                                  # 윤곽만 남는 단계는 구4 처럼 두 겹
            inner = np.pad(edge, 1)
            inner = on & ~edge & (inner[:-2, 1:-1] | inner[2:, 1:-1] | inner[1:-1, :-2] | inner[1:-1, 2:])
            p[edge], p[inner] = BLUE + (255,), SKY + (255,)
        out[f] = p
    return out


def orb(left, right, man):
    """통신구 그림(64 폭) 속 구4 몸을 지우고 신4 몸을 같은 폭으로 줄여 넣는다."""
    im = np.concatenate([left[:, 16:48], right[:, 16:48]], 1)
    on = im[..., 3] > 0
    ink = on & ~is_(im, WHITE)
    left_to, blobs = ink.copy(), []                 # 붙은 덩어리로 나눔
    while left_to.any():
        todo, blob = [tuple(np.argwhere(left_to)[0])], []
        left_to[todo[0]] = False
        while todo:
            y, x = todo.pop()
            blob.append((y, x))
            for q in ((y + a, x + b) for a in (-1, 0, 1) for b in (-1, 0, 1)):
                if 0 <= q[0] < 64 and 0 <= q[1] < 64 and left_to[q]:
                    left_to[q] = False
                    todo.append(q)
        blobs.append(np.array(blob))
    out = im.copy()
    edge = on & ~(np.pad(on, 1)[2:, 1:-1] & np.pad(on, 1)[:-2, 1:-1] & np.pad(on, 1)[1:-1, 2:] & np.pad(on, 1)[1:-1, :-2])
    bodies = [b for b in blobs if not edge[b[:, 0], b[:, 1]].any() and len(b) > 60]
    if not bodies:
        return None
    b = np.concatenate(bodies)
    out[b[:, 0], b[:, 1]] = WHITE + (255,)
    y0, x0, y1, x1 = b[:, 0].min(), b[:, 1].min(), b[:, 0].max() + 1, b[:, 1].max() + 1
    ys, xs = np.nonzero(man[..., 3])
    src = Image.fromarray(man[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
    h = src.height
    w = src.width if x1 - x0 >= 32 else max(1, round(src.width * (x1 - x0) / 32))
    a = np.array(src.resize((w, h), Image.NEAREST))
    at = (x0 + x1 - w) // 2
    for y in range(h):
        for x in range(w):
            if a[y, x, 3] and on[y1 - h + y, at + x] and not edge[y1 - h + y, at + x]:
                out[y1 - h + y, at + x] = a[y, x]
    return out


def write(out, chips_of, res4):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌."""
    walk4 = res4('COMMON#70')
    done = []

    def add(*a):
        done.append(model(out, *a))

    c, t = chips_of('CHR#233'), res4('CHR#408')
    p = {}
    for k in range(10):
        p[2 * k], p[2 * k + 1] = halves(new_pic(c, t, k))
    add('ERVIN_FALL', 'G#160', 'G#201', p)

    c, t = chips_of('CHR#109'), res4('CHR#261')
    add('WARP_ERVIN', 'DATA12#317', 'DATA12#305', {k: new_pic(c, t, k) for k in range(8)})

    c, t = chips_of('CHR#122'), res4('CHR#282')
    add('LUCA_BED', 'C#85', 'C#108', {k: new_pic(c, t, k) for k in range(2)})

    m = bolgade_cast_model
    man = m.body(chips_of(m.BODY), res4(m.BODY_TABLE))
    plain, p = old_pic('D#120', 'D#175', 8), {8: man}
    for f, ramps in ((9, m.GLOW[10]), (10, m.GLOW[11])):
        old, im = old_pic('D#120', 'D#175', f), m.glow(man, ramps)
        spark = (old[..., 3] > 0) & (plain[..., 3] == 0) & (im[..., 3] == 0)
        im[spark] = old[spark]
        p[f] = im
    add('BOLGADE_CART', 'D#120', 'D#175', p)

    im = new_pic(chips_of('COMMON#84'), res4('COMMON#97'), 18)
    empty = np.zeros_like(im)
    add('MICHEL_CAST_ROAD', 'D#118', 'D#176', {22: im, 23: empty})
    add('MICHEL_CAST_ISLE', 'D#143', 'D#193', {22: im, 23: empty})

    man, p = new_pic(chips_of('COMMON#102'), res4('COMMON#107'), 6), {}
    for k in range(0, 24, 2):
        dark = {2: .45, 4: .75}.get(k, 0)
        im = orb(old_pic('E#95', 'E#139', k), old_pic('E#95', 'E#139', k + 1), toward(man, (98, 32, 0), dark))
        if im is not None:
            p[k], p[k + 1] = halves(im)
    add('BOLGADE_ORB', 'E#95', 'E#139', p)

    p = shatter(new_pic(chips_of('COMMON#46'), walk4, 6), {f: old_pic('G#152', 'G#193', f) for f in (4, 5, 8, 9)})
    p[1] = new_pic(chips_of('COMMON#46'), walk4, 7)
    add('BERIAS_SHATTER', 'G#152', 'G#193', p)

    def pairs(old, new):
        return [(old_pic(old, WALK, f), new_pic(chips_of(new), walk4, f)) for f in range(8)]

    serine = pairs('E#104', 'CHR#63')
    shut = act(old_pic('E#80', 'E#118', 0), serine)
    add('SERINE_GLOW', 'E#80', 'E#118', {0: shut, 1: glow_outline(shut), 2: act(old_pic('E#80', 'E#118', 2), serine)})

    boy, friend = pairs('A#104', 'CHR#73'), pairs('A#105', 'CHR#74')
    add('YOUNG_KICK', 'A#82', 'A#117', {f: act(old_pic('A#82', 'A#117', f), boy if f < 2 else friend) for f in (0, 1, 8, 9)})
    add('YOUNG_STARTLE', 'A#83', 'A#118', {f: act(old_pic('A#83', 'A#118', f), boy if f < 4 or 8 <= f < 16 else friend)
                                           for f in (*range(1, 7), *range(8, 24))})
    return done
