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
"""
import struct

import numpy as np

W, H = 128, 80
BASEPAL = bytes.fromhex('0000000c0106010d04070b0c0503090e060b030f090d0e0e060e0a030a06000602050204') + bytes(12)
# 타일 표본 픽셀이 이만큼이면 타일 색과 기본 색을 반씩
SAMPLE_WEIGHT = 256.0
# 칸 평균색이 가운데 값에서 이 거리(RGB) 넘게 떨어지면 다른 것을 그린 칸
OUTLIER, MAJORITY = 20.0, 0.3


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
    """신4 배치를 그린 RGB(바닥 → 칸(합성이면 번호 < 256 의 원본 타일은 바닥이 없을 때만, 레이어 0..13) → 위 레이어)."""
    T = N.tiles(ts).astype(np.float32)
    C = N.comp(cp)
    a = N.layout(lay)
    img = np.zeros((H * 16, W * 16, 3), np.float32)

    def put(y, x, t):
        if 0 <= t < len(T):
            s = T[t]
            al = s[..., 3:4] / 255
            v = img[y * 16:y * 16 + 16, x * 16:x * 16 + 16]
            v[:] = v * (1 - al) + s[..., :3] * al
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
    return img, a


def lum(c):
    return c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114


def rank_colours(ix, rgb, pal):
    """구4 색번호마다 밝기 순위가 같은 신4 픽셀들의 평균색과 픽셀 수."""
    order = np.lexsort((ix, lum(pal[ix])))
    s = rgb[np.argsort(lum(rgb), kind='stable')]
    ixs = ix[order]
    return {int(i): (s[ixs == i].mean(0), int((ixs == i).sum())) for i in np.unique(ixs)}


def derive(m, ts, cp, N, lay, nts, ncp):
    """({색번호: RGB} 기본, {(타일, 색번호): RGB}, 짝 칸 비율)."""
    pal = old_palette(ts)
    idx, tid, o = old_picture(m, ts, cp)
    new, a = new_picture(N, lay, nts, ncp)
    nh, nv, nc = a[..., 0], a[..., 4] | a[..., 5] << 8, (a[..., 2] & 2) > 0
    oc, oe = o >= 0x8000, (o >= 0x4000) & (o < 0x8000)
    ov = np.where(oc, (o >> 6) & 0x1ff, (o >> 6) & 0xff)
    same = ((o & 63) == nh) & (ov == nv) & (oc == nc) & ~oe
    mask = np.kron(same, np.ones((16, 16), bool)) & (idx < 16)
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


def new_pair(N, lay):
    """신4 배치를 쓰는 시나리오들의 (타일셋, 합성표) 중 가장 흔한 것."""
    from collections import Counter
    c = Counter((ts, cp) for _, _, l, ts, cp in N.scenarios() if l == lay)
    return c.most_common(1)[0][0]


def write(path, base, per):
    def hx(c):
        return '%02x%02x%02x' % tuple(int(round(min(255, max(0, v)))) for v in c)
    with open(path, 'w', encoding='ascii') as f:
        for i in sorted(base):
            f.write('* %d %s\n' % (i, hx(base[i])))
        for (t, i) in sorted(per):
            f.write('%d %d %s\n' % (t, i, hx(per[t, i])))
