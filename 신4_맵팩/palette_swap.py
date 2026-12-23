"""신4 가 다시 만든 맵을 구4 타일·배치 그대로 두고 색만 신4 쪽으로 바꾸는 팔레트(make_map_pack.py 의 PALETTE_SWAP).

엔진(src/map_pack.h)이 읽는 것:
  maps.tsv           palette <구4 장면> <이름>
  palette/<이름>.txt '타일 색번호 RRGGBB' 줄: 구4 타일셋의 원본 타일(0..255)에서 팔레트 색(0..14)을 이 색으로.
                     타일 '*' = 모든 타일의 기본, 줄이 없는 색은 장면 팔레트 그대로.

색 고르기: 구4 맵과 짝 신4 배치(같은 128×80 칸)를 각각 그려, 높이·칸 값이 같은 칸의 같은 픽셀끼리 맞춘다.
  - 기본(*): 구4 색번호마다 그 픽셀들에 신4 가 그린 색의 평균.
  - 타일마다: 그 타일이 보이는 픽셀만 모아 밝기 순위를 맞춘다(구4 픽셀을 팔레트 색 밝기 순, 신4 픽셀을 밝기 순으로
    늘어놓고 같은 순위끼리). 그래서 한 타일 안의 밝고 어두운 차이는 남고 색조는 신4 의 그 자리(바닥·벽·융단·기둥)를 따른다.
    표본이 적은 타일은 기본 색과 섞는다(SAMPLE_WEIGHT).
  - 같은 구4 타일 위에 신4 가 여러 가지를 그린 경우(필딘 왕궁 알현실의 붉은 융단은 다른 방의 갈색 바닥과 같은 구4 바닥
    타일 위): 칸마다 신4 평균색을 내어 가운데 값에서 OUTLIER 보다 먼 칸은 뺀다(남는 칸이 MAJORITY 이상일 때만).
  - 신4 가 거의 투명하게 둔 자리(물·폭포 자리표시)는 빼서 그 색은 구4 그대로 둔다.
  위 방법(배치 맞추기)은 짝 배치가 구4 와 많이 같을 때(layout_match LAYOUT_MIN 이상)만 쓴다. 색은 구4 타일셋의 타일마다
  정하므로 같은 타일셋을 쓰는 장면은 한 파일을 함께 쓰고, 그중 한 맵이라도 배치가 맞으면 그 결과를 쓴다.
배치가 맞는 맵이 없는 타일셋은 신4 가 같은 번호로 다시 그린 타일셋(합성표가 구4 와 같은 것)이 있을 때만 타일끼리 맞춘다
(derive_by_tiles): 같은 번호 타일끼리 모양 상관이 MATCH_MIN 이상이면 밝기 순위로 색을 맞추고, 아닌 타일은 구4 색 그대로.
모양으로 다른 번호·다른 타일셋의 타일을 찾아 맞추는 것은 모양이 우연히 비슷한 엉뚱한 타일(마을 돌바닥 ↔ 동굴 등)을
골라 색이 틀어져서 쓰지 않는다. 둘 다 없으면 그 장면은 뺀다(구4 색 그대로).
그늘진 타일(shaded_pairs: 다른 타일의 픽셀을 검정으로 솎아 어둡게 한 판)의 색이 어긋나면 밝은 쪽 타일의 색을 쓴다. 구4 에서는 두 타일이 한
팔레트라 늘 같은 색인데, 따로 맞추면 신4 가 그림자를 다른 자리에 둔 만큼 어긋난다(필딘 왕궁 기둥 옆 바닥 그림자가 회색).
"""
import struct

import numpy as np

W, H = 128, 80
BASEPAL = bytes.fromhex('0000000c0106010d04070b0c0503090e060b030f090d0e0e060e0a030a06000602050204') + bytes(12)
# 타일 표본 픽셀이 이만큼이면 타일 색과 기본 색을 반씩
SAMPLE_WEIGHT = 256.0
# 배치 맞추기를 쓰는 짝 배치의 높이+칸 일치 하한(report.tsv)
LAYOUT_MIN = 0.6
# 타일 맞추기: 모양을 볼 만한 타일(밝기 편차 노름), 짝으로 쓰는 상관, 타일셋으로 쓰는 상관 가운데 값, 타일 표본 가중
TILE_SPREAD, MATCH_MIN, SET_MIN, TILE_WEIGHT = 50.0, 0.5, 0.6, 32.0
# 칸 평균색이 가운데 값에서 이 거리(RGB) 넘게 떨어지면 다른 것을 그린 칸
OUTLIER, MAJORITY = 20.0, 0.3
# 그늘진 타일: 검정이 아닌 픽셀 중 밝은 타일과 같은 비율, 그 비율이 색 구성만으로 나올 값보다 높은 정도, 같거나 더 어두운
# 픽셀 비율, 더 많은 검정 픽셀 수, 볼 만한 타일의 검정 픽셀 상한(그늘진 쪽·밝은 쪽), 색이 어긋났다고 볼 밝기 배수와 색조 차이
SHADE_SAME, SHADE_OVER, SHADE_DARK, SHADE_BLACK, SHADE_FULL, SHADE_LIT = 0.6, 0.4, 0.97, 20, 246, 170
SHADE_BRIGHT, SHADE_TONE = 1.15, 0.05


def c4to8(v):
    if v == 0:
        return 0
    x = v * 4 + 3
    return (x << 2) | (x >> 4)


def old_palette(ts):
    """구4 장면 팔레트 16색 RGB(기본 팔레트 + 타일셋 끝의 색 12·13, B,R,G 4비트)."""
    pal = bytearray(BASEPAL)
    extra = ts[0x8000:0x8006] if len(ts) >= 0x8006 else b''
    if extra and all(v <= 15 for v in extra):
        pal[36:42] = extra
    return np.array([[c4to8(pal[i * 3 + 1]), c4to8(pal[i * 3 + 2]), c4to8(pal[i * 3])] for i in range(16)], np.float32)


def old_indices(ts):
    """(256,16,16) 색번호."""
    b = np.frombuffer(ts[:0x8000], np.uint8).reshape(256, 4, 16, 2)
    bits = np.unpackbits(b, axis=3).reshape(256, 4, 16, 16)
    return (bits * (1 << np.arange(4))[None, :, None, None]).sum(1).astype(np.uint8)


def old_picture(m, ts, cp):
    """구4 맵을 엔진처럼 그린 픽셀마다 (색번호, 그 픽셀을 그린 원본 타일). 색번호 16 = 원본 타일의 색 15(검정으로
    보임)나 빈 칸, 타일 -1 = 없음."""
    T = old_indices(ts)
    C = np.frombuffer(cp[:512 * 16], np.uint8).reshape(512, 16)
    o = np.frombuffer(m[:W * H * 2], '<u2').reshape(H, W).astype(np.int32)
    idx = np.full((H * 16, W * 16), 16, np.uint8)
    tid = np.full((H * 16, W * 16), -1, np.int16)
    for y in range(H):
        for x in range(W):
            v = o[y, x]
            I, D = idx[y * 16:y * 16 + 16, x * 16:x * 16 + 16], tid[y * 16:y * 16 + 16, x * 16:x * 16 + 16]

            def lay(t, background):
                s = T[t]
                sel = np.ones_like(s, bool) if background else s != 15
                I[sel] = np.where(s[sel] == 15, 16, s[sel])
                D[sel] = t
            if v >= 0x8000:
                k = (v >> 6) & 0x1ff
                if k < 256:
                    lay(k, True)
                for t in C[k][:14]:
                    if t:
                        lay(int(t), False)
            elif v < 0x4000:
                lay((v >> 6) & 0xff, True)
    return idx, tid, o


def new_picture(N, lay, ts, cp):
    """신4 배치를 그린 RGB 와 덮인 정도 0..1(바닥 → 칸(합성이면 번호 < 256 의 원본 타일은 바닥이 없을 때만, 레이어 0..13) → 위 레이어)."""
    T = N.tiles(ts).astype(np.float32)
    C = N.comp(cp)
    a = N.layout(lay)
    img = np.zeros((H * 16, W * 16, 3), np.float32)
    cover = np.zeros((H * 16, W * 16), np.float32)

    def put(y, x, t):
        if 0 <= t < len(T):
            s = T[t]
            al = s[..., 3:4] / 255
            v = img[y * 16:y * 16 + 16, x * 16:x * 16 + 16]
            v[:] = v * (1 - al) + s[..., :3] * al
            c = cover[y * 16:y * 16 + 16, x * 16:x * 16 + 16]
            c[:] = c + (1 - c) * al[..., 0]
    for y in range(H):
        for x in range(W):
            c = a[y, x]
            fl, main, top = c[8] | c[9] << 8, c[4] | c[5] << 8, c[6] | c[7] << 8
            if fl not in (0, 0xffff):
                put(y, x, fl)
            if c[2] & 2:
                if main < 256 and fl in (0, 0xffff):
                    put(y, x, main)
                if main < len(C):
                    for t in C[main][:14]:
                        if t:
                            put(y, x, int(t))
            elif main != 0xffff:
                put(y, x, main)
            if top != 0xffff:
                put(y, x, top)
    return img, a, cover


def lum(c):
    return c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114


def rank_colours(ix, rgb, pal):
    """구4 색번호마다 밝기 순위가 같은 신4 픽셀들의 평균색과 픽셀 수(픽셀 수가 다르면 순위를 비율로)."""
    order = np.lexsort((ix, lum(pal[ix])))
    s = rgb[np.argsort(lum(rgb), kind='stable')]
    ixs = ix[order]
    at = ((np.arange(len(ixs)) + 0.5) * len(s) / len(ixs)).astype(int)
    return {int(i): (s[at[ixs == i]].mean(0), int((ixs == i).sum())) for i in np.unique(ixs)}


def derive(m, ts, cp, N, lay, nts, ncp):
    """({색번호: RGB} 기본, {(타일, 색번호): RGB}, 짝 칸 비율)."""
    pal = old_palette(ts)
    idx, tid, o = old_picture(m, ts, cp)
    new, a, cover = new_picture(N, lay, nts, ncp)
    nh, nv, nc = a[..., 0], a[..., 4] | a[..., 5] << 8, (a[..., 2] & 2) > 0
    oc, oe = o >= 0x8000, (o >= 0x4000) & (o < 0x8000)
    ov = np.where(oc, (o >> 6) & 0x1ff, (o >> 6) & 0xff)
    same = ((o & 63) == nh) & (ov == nv) & (oc == nc) & ~oe
    # 신4 가 거의 투명하게 둔 자리(물·폭포: 신4 exe 가 따로 그림)는 빼서 그 색은 구4 그대로 남긴다
    mask = np.kron(same, np.ones((16, 16), bool)) & (idx < 16) & (cover > 0.5)
    base = {}
    for i in range(1, 15):
        sel = mask & (idx == i)
        if sel.sum() >= 64:
            base[i] = new[sel].mean(0)
    fallback = {i: base.get(i, pal[i]) for i in range(16)}
    cell = (np.arange(H * 16)[:, None] // 16) * W + np.arange(W * 16)[None, :] // 16
    per = {}
    for t in np.unique(tid[mask]):
        sel = mask & (tid == t)
        ids, cols = cell[sel], new[sel]
        u, inv = np.unique(ids, return_inverse=True)
        means = np.zeros((len(u), 3))
        np.add.at(means, inv, cols)
        means /= np.bincount(inv)[:, None]
        near = np.linalg.norm(means - np.median(means, 0), axis=1) < OUTLIER
        if near.sum() >= MAJORITY * len(u):
            sel = sel.copy()
            sel[sel] = near[inv]
        for i, (c, n) in rank_colours(idx[sel], new[sel], pal).items():
            if i < 15:
                w = n / (n + SAMPLE_WEIGHT)
                per[(int(t), i)] = w * c + (1 - w) * fallback[i]
    return base, per, float(same.mean())


def shape(lumi):
    """(n,16,16) 밝기 → 평균을 뺀 단위 벡터와 편차 노름."""
    x = lumi.reshape(len(lumi), -1).astype(np.float32)
    x = x - x.mean(1, keepdims=True)
    n = np.linalg.norm(x, axis=1)
    return x / np.maximum(n, 1e-6)[:, None], n


def tile_pairs(ts, new_sets):
    """구4 타일셋과 같은 번호로 다시 그린 신4 타일셋(합성표가 구4 와 같은 것, new_sets = {번호: 타일}) 중 타일마다 같은
    번호끼리 모양(밝기 16×16, 투명은 0) 상관의 가운데 값이 가장 큰 것: (가운데 값, 신4 타일셋, 타일마다 상관)."""
    pal, oi = old_palette(ts), old_indices(ts)
    l = lum(pal[oi])
    l[oi == 15] = 0
    fo, so = shape(l)
    ok = so > TILE_SPREAD
    best = (-1.0, None, None)
    for nts, t in new_sets.items():
        t = t[:256]
        fn, sn = shape(lum(t[..., :3].astype(np.float32)) * (t[..., 3] / 255.0))
        c = np.full(256, -1.0)
        c[:len(fn)] = (fo[:len(fn)] * fn).sum(1)
        c[:len(fn)][sn <= TILE_SPREAD] = -1
        c[~ok] = -1
        score = float(np.median(c[ok])) if ok.any() else -1.0
        if score > best[0]:
            best = (score, nts, c)
    return best


def derive_by_tiles(ts, new_tiles, corr):
    """({색번호: RGB} 기본, {(타일, 색번호): RGB}, 짝 지은 타일 수). 같은 번호의 신4 타일이 거의 투명한(물 자리표시) 타일과
    모양이 다른 타일은 줄을 쓰지 않아 구4 색 그대로 남는다(기본 줄도 쓰지 않음)."""
    pal, oi = old_palette(ts), old_indices(ts)
    got = {}
    for k in range(256):
        if corr[k] < MATCH_MIN:
            continue
        o, t = oi[k], new_tiles[k]
        m, a = o != 15, t[..., 3] > 128
        if m.sum() >= 8 and a.sum() >= 8:
            got[k] = rank_colours(o[m], t[a][:, :3].astype(np.float32), pal)
    base = {}
    for i in range(15):
        cs = [g[i] for g in got.values() if i in g]
        if cs:
            base[i] = sum(c * n for c, n in cs) / sum(n for _, n in cs)
    fallback = {i: base.get(i, pal[i]) for i in range(16)}
    per = {}
    for k, g in got.items():
        for i, (c, n) in g.items():
            if i < 15:
                w = n / (n + TILE_WEIGHT)
                per[(k, i)] = w * c + (1 - w) * fallback[i]
    return {}, per, len(got)


def shaded_pairs(ts):
    """{그늘진 타일: 밝은 타일}. 색 15(투명)가 있는 타일은 보지 않는다."""
    T, L = old_indices(ts), lum(old_palette(ts))
    black = (T == 0).sum((1, 2))
    whole = ~(T == 15).any((1, 2))
    share = np.stack([(T == i).mean((1, 2)) for i in range(1, 15)], 1)
    out = {}
    for t in np.nonzero(whole & (black <= SHADE_FULL))[0]:
        a, lit, best = T[t], T[t] != 0, None
        for u in np.nonzero(whole & (black <= SHADE_LIT) & (black + SHADE_BLACK <= black[t]))[0]:
            same = a == T[u]
            s = float(same[lit].mean())
            chance = float((share[u] * share[t]).sum() / max(share[t].sum(), 1e-6))
            if s >= SHADE_SAME and s - chance >= SHADE_OVER and (same | (L[a] <= L[T[u]] + 1)).mean() >= SHADE_DARK \
                    and (best is None or s > best[0]):
                best = (s, int(u))
        if best:
            out[int(t)] = best[1]
    return out


def shade_colours(ts, base, per):
    """per 에서 색이 어긋난 그늘진 타일의 색을 밝은 쪽 타일의 색으로 바꾼다: 같은 픽셀을 두 색으로 칠했을 때 그늘진 쪽이
    SHADE_BRIGHT 배 넘게 밝고 색조도 SHADE_TONE 넘게 다른 것만. 나머지는 신4 가 제대로 그늘지게 그린 색이라 그대로 둔다."""
    pairs, T, pal = shaded_pairs(ts), old_indices(ts), old_palette(ts)
    for i, c in base.items():
        pal[i] = c
    src = dict(per)

    def painted(t, at):
        return np.stack([src.get((t, i), pal[i]) for i in range(16)])[T[at]][T[at] != 0].mean(0)
    for t, u in pairs.items():
        while u in pairs:    # 검정이 더 적은 쪽으로만 이어지므로 끝난다
            u = pairs[u]
        if not any((u, i) in src for i in range(1, 15)):
            continue
        a, b = painted(t, t), painted(u, t)
        if lum(a) <= SHADE_BRIGHT * lum(b) or np.abs(a / max(a.sum(), 1) - b / max(b.sum(), 1)).max() <= SHADE_TONE:
            continue
        for i in range(15):
            if (u, i) in src:
                old = src.get((t, i), pal[i])
                per[t, i] = old if i == 0 and lum(np.asarray(old)) < lum(np.asarray(src[u, i])) else src[u, i]


def water_colours(ts, base, per, lit, tiles, water, shade, dim):
    """물 타일들(tiles)의 색을 물이 비치는 신4 그림에서 한 벌로 뽑아 per 에 넣는다. 신4 의 물 타일은 반투명이고 물은 엔진이 따로
    그리므로 배치 맞추기로는 검정과 섞인 색이 되거나, 표본이 없어 돌·흙까지 평균 낸 기본 색이 된다.
    lit = 볕 드는 물을 이루는 구4 타일(아래에서 위로), water = 같은 자리의 신4 그림 (n,16,16,3), shade = 신4 의 그늘진 물 색.
    구4 는 물의 그늘을 검정과 어두운 두 색(11·12)으로 그리므로 검정은 shade 로, 그늘 타일(dim)의 두 색은 shade 와의 가운데로 둔다."""
    T, pal = old_indices(ts), old_palette(ts)
    s = T[lit[0]].copy()
    for t in lit[1:]:
        s = np.where(T[t] != 15, T[t], s)
    got = {i: c for i, (c, _) in rank_colours(np.tile(s.ravel(), len(water)), water.reshape(-1, 3).astype(np.float32), pal).items()}
    got[0] = np.asarray(shade, np.float32)
    for t in tiles:
        for i in np.unique(T[t]):
            if i < 15:
                c = got.get(int(i), per.get((int(t), int(i)), base.get(int(i), pal[i])))
                per[(int(t), int(i))] = (c + got[0]) / 2 if t in dim and i in (11, 12) else c


def layout_match(m, N, lay):
    """구4 맵과 신4 배치 lay 에서 높이·칸 값이 같은 칸의 비율. 빈 칸과 맵의 1/5 넘게 깔린 칸 값(맵 바깥을 채운 칸)은
    세지 않는다."""
    o = np.frombuffer(m[:W * H * 2], '<u2').reshape(H, W).astype(np.int32)
    a = N.layout(lay)
    oc, oe = o >= 0x8000, (o >= 0x4000) & (o < 0x8000)
    ov = np.where(oc, (o >> 6) & 0x1ff, (o >> 6) & 0xff)
    hit = ((o & 63) == a[..., 0]) & (ov == (a[..., 4] | a[..., 5] << 8)) & (oc == ((a[..., 2] & 2) > 0))
    vals, cnt = np.unique(o, return_counts=True)
    look = ~oe & ~np.isin(o, vals[cnt > W * H // 5])
    return float(hit[look].sum() / max(1, look.sum()))


def choose(items, ts, N, by_layout, closest, numbered):
    """구4 타일셋 하나의 색: (기본, 타일별, 설명) 또는 (None, None, 뺀 까닭).
    items = 그 타일셋을 쓰는 장면들의 (맵, 합성표, 짝 신4 배치 또는 None). by_layout[배치] = 그 배치를 쓰는 (신4 타일셋,
    합성표)들, closest(후보들) = 구4 타일과 색이 가장 가까운 것(밤·낮 판 고르기), numbered = 구4 와 같은
    번호로 다시 그린 신4 타일셋들 {번호: 타일}.
    짝 배치가 맞는(layout_match LAYOUT_MIN 이상) 맵이 있으면 그 맵들로 배치 맞추기(앞 맵의 색이 먼저), 없으면 같은 번호
    타일 맞추기, 둘 다 없으면 뺀다."""
    base, per, notes = None, {}, []
    seen = set()
    for m, cp, lay in items:
        if lay is None or (id(m), lay) in seen:
            continue
        seen.add((id(m), lay))
        same = layout_match(m, N, lay)
        if same < LAYOUT_MIN:
            continue
        nts, ncp = closest(by_layout[lay])
        b, p, _ = derive(m, ts, cp, N, lay, nts, ncp)
        if base is None:
            base = b
        for k, v in p.items():
            per.setdefault(k, v)
        notes.append('배치 %d(신4 타일셋 %d, 칸 일치 %.2f)' % (lay, nts, same))
    if base is not None:
        shade_colours(ts, base, per)
        return base, per, '배치 맞추기: ' + ', '.join(notes)
    score, nts, corr = tile_pairs(ts, numbered)
    if nts is None:
        return None, None, '짝 신4 배치가 구4 와 다르고(칸 일치 %.2f 미만) 같은 번호로 다시 그린 신4 타일셋도 없음' % LAYOUT_MIN
    if score < SET_MIN:
        return None, None, '같은 번호의 신4 타일셋 %d 의 모양이 구4 와 다름(상관 %.2f)' % (nts, score)
    base, per, n = derive_by_tiles(ts, numbered[nts], corr)
    shade_colours(ts, base, per)
    return base, per, '같은 번호 타일 맞추기(신4 타일셋 %d, 상관 %.2f, 타일 %d)' % (nts, score, n)


def write(path, base, per):
    def hx(c):
        return '%02x%02x%02x' % tuple(int(round(min(255, max(0, v)))) for v in c)
    with open(path, 'w', encoding='ascii') as f:
        for i in sorted(base):
            f.write('* %d %s\n' % (i, hx(base[i])))
        for (t, i) in sorted(per):
            f.write('%d %d %s\n' % (t, i, hx(per[t, i])))
