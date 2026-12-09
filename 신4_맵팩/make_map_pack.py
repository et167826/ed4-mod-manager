"""Lantern 신4 맵 팩 만들기.

사용: python -X utf8 make_map_pack.py <구4 게임 폴더(DATA_A.DAT …)> <신4 LIB 폴더> <팩 출력 폴더>

구4 장면마다 신4 타일셋·합성표 짝을 정하고, 칸 배치가 같은 맵은 신4 칸의 바닥을 칸마다 뽑는다.
충돌·높이·칸 값은 구4 그대로(엔진이 구4 맵을 쓰고 그림만 바꾼다).
신4 마을을 통째로 옮기지 않는다: 칸 그림은 구4 칸 번호대로 그리고(신4 가 그 자리에 다른 물건을 놓았거나
위 레이어로 더한 것은 쓰지 않음), 같은 번호의 신4 타일이 다른 것을 그린 칸(간판·건물 정면 등)은 구4 타일로 둔다
(TileMeaning, keep_cells). 구4 간판이 빠지거나 구4 에 없는 시설의 신4 간판이 나오지 않게 하려는 것.

신4 MAP.DAT (아카이브 3, 시나리오 머리말 w1 = 배치, w2 = 타일셋, w3 = 합성표):
  타일셋  타일 n개 × 772바이트 = u16 0, u16 플래그(0x8000 불투명, 0x4000 투명 있음, 0 반투명),
          RGB555 16×16(512바이트), 알파 16×16 바이트(0..255). 1024·512·256 타일, 끝에 16바이트가 붙은 것도 있음.
  합성표  1024(또는 512) × 15 u16 = 레이어 타일 14개 + 막힘 마스크. 구4 합성표(512 × 14바이트 + u16)를 u16 으로 넓힌 것.
  배치    'MAP3' + 128×100 칸 × 10바이트:
          [0] 높이  [1] 속성  [2] 비트1 = 합성(아니면 원본 타일)  [3]
          [4] u16 칸 번호(구4 칸 (v>>6) 과 같은 번호 체계)  [6] u16 위 레이어 타일(ffff 없음)  [8] u16 바닥 타일
          그리는 순서: 바닥 → 칸(합성이면 번호 < 256 일 때 그 원본 타일, 다음 레이어 0..13) → 위 레이어.
구4 맵 칸 u16: 낮은 6비트 높이, 0x8000 이상 = 합성 (v>>6)&0x1ff, 0x4000 미만 = 원본 타일 (v>>6)&0xff.

출력(엔진 src/map_pack.h 가 읽는 형식):
  maps.tsv          scene <구4 장면> <신4 타일셋 번호> <신4 합성표 번호> <장식 파일 이름 또는 -> <남김 파일 이름>
  tiles/tNNN.png    타일셋, 16타일씩 한 줄, RGBA
  comp/cNNN.txt     합성표 1024줄, 줄마다 레이어 14개(16진 u16)
  floor/tNNN_cNNN.txt  칸 값 → 기본 바닥 타일(신4 배치 통계): 줄마다 '키 바닥'(16진, 키 = 합성이면 0x8000|번호,
                    원본이면 번호), 바닥 fffd = 그 값은 구4 타일로 그림
  deco/<맵>_<배치>.bin  128×80 칸 × u16 4개(구4 원래 칸 값, 바닥, 칸, 위): 칸 = 0x8000|합성 번호 / 원본 타일 번호,
                    ffff = 없음, 칸 fffe = 이 칸은 장식 안 씀(높이가 다름), fffd = 구4 타일로 그림(신4 가 거의 투명:
                    물·폭포는 신4 exe 가 따로 그린다). 신4 바닥 0 은 없음으로 바꿈.
                    (위 레이어는 쓰지 않아 늘 ffff, 칸이 구4 칸 번호와 다르면 fffe)
  keep/<장면>.txt   구4 타일로 둘 칸: 줄마다 'x y 이유'(sign 간판 / facade 간판에 붙은 정면 / other 그 밖)
  report.tsv        구4 맵마다 짝 지은 배치와 일치율
  keep.tsv          장면마다 구4 로 둔 칸 수(이유별)와 신4 가 다르게 그린 간판
"""
import hashlib
import os
import struct
import sys
from collections import Counter, defaultdict

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), '신4_스프라이트팩'))
import ed4lib  # noqa: E402
import ed4dec  # noqa: E402

FILES = ['DATA_%s' % c for c in 'ABCDEFGHIJ'] + ['DATA10', 'DATA11', 'DATA12', 'DATA13']
# 엔진 기본 팔레트 16색 (B,R,G 4비트), 12~15 는 장면마다
BASEPAL = bytes.fromhex('0000000c0106010d04070b0c0503090e060b030f090d0e0e060e0a030a06000602050204') + bytes(12)
W, H = 128, 80

# 장식을 쓰는 맵: 배치 전체 칸 값 일치율·높이 일치율 하한
DECO_CELL, DECO_HEIGHT = 0.7, 0.97
# 신4 합성표가 구4 합성표와 이 비율 이상 같아야 번호대로 그린다(장식 맵은 바뀐 칸에만 번호를 쓰므로 낮게)
COMP_MIN, COMP_MIN_DECO = 0.75, 0.5
# 신4 칸 그림이 이 비율보다 덜 덮으면 구4 타일로 그린다(물·폭포 자리표시)
KEEP_BELOW = 0.5

# 뜻 비교(TileMeaning): 같은 번호의 구4·신4 타일이 같은 것을 그렸는지.
#   모양 = 4×4 칸 평균 밝기의 상관(색은 보지 않음), 덮임 = 불투명 부분 IoU.
#   간판 타일은 거의 같아야(SIGN_*) 신4 로, 다른 타일은 크게 다르면(DIFF_*) 구4 로 둔다.
#   크게 다른 타일 중 맵에서 많이 쓰는 것(RARE 칸 초과: 바닥·벽 무늬)과 둘 다 풀·나무인 것은 다시 그린 것으로 본다.
SIGN_SHAPE, SIGN_COVER = 0.85, 0.7
DIFF_SHAPE, DIFF_COVER = 0.8, 0.5
RARE = 12
# 칸 그림의 풀(초록)·물(파랑) 픽셀 비율이 한쪽은 LOOK_PLANT·LOOK_WATER 이상, 다른 쪽은 그 1/3 미만이면
# 다른 것으로 본다(looks). 구4 길·벽 무늬에도 어두운 청록 점이 섞여 있어 사이 값은 보지 않는다.
LOOK_PLANT, LOOK_WATER = 0.25, 0.3

# 구4 간판 타일(128바이트 sha1). 같은 그림이 여러 마을 타일셋에 들어 있어 sha1 로 찾는다.
# 기준 타일셋 번호는 그림을 확인한 곳.
SIGNS = {
    # 소드 길드 'SORD' 간판(파랑 글자, 2타일) A#19 238·239 — lua/fixes.lua sword-guild-sign 이 고치는 그림
    'f917c3e0702bbc1df817a0b10bba56f0b6047e00': '소드 길드',
    'c82a31f83365fcb6339e4938fe2e8edf8a0d8d59': '소드 길드',
    # 마법 길드 'MAGIC' 간판(주황 글자) A#19 254·255
    '1542847ed3ef68e2e41aaf9f10ab1bb5894176ea': '마법 길드',
    '3469a4609de2a99c3167b25260b22d8cb546914f': '마법 길드',
    # 문장 간판 A#19 252·253
    'a742ce865c158d57238a817a2c18b3d9abc7c459': '문장 간판',
    '891ab84f69e4c354863ab8d4204bddab6646f987': '문장 간판',
    # 방패·엇갈린 칼 간판(무기·방어구 가게) A#12 236·237 / 252·253
    '3dcee20f0a18608578daa311ffbdf748e4873fe7': '무기 가게',
    'ac3ab21f9ecf401f75b80c0015e121e62be1a9bc': '무기 가게',
    '08b197f6f4b51970a706fc43f056d61f00a3da55': '무기 가게',
    'cd9e7ee5563c656a9b66a07a09f9505569d6a14e': '무기 가게',
    # 옷걸이·약병·방패 간판(도구 가게) A#12 238·239 / 254·255
    'c98240005f0bb7b65e858eb2fa52dae95a6a383c': '도구 가게',
    'dc6f681f032bf9e0c2f4a51bfa969228917db622': '도구 가게',
    '270253a64a27322c856a7a4d416e0fb0629814d7': '도구 가게',
    '747355b060cc721f2a661b38eb58b705ab8982a4': '도구 가게',
    # 깃펜·종이 간판 A#12 206·207 / 222·223
    '55b45d1f567141edd8e77377570c5c1042dd0932': '깃펜 간판',
    '8cd93bd143ac198039916d4f54acfa5e2f55509e': '깃펜 간판',
    '255a1f88128b2167d4df4a7dc26e818f5219fb9f': '깃펜 간판',
    '2f92cfc852de5f83e74b4441094d072daf84cef0': '깃펜 간판',
    # 약병 간판 A#12 205 / 221, 책 간판 A#12 226
    'fac9e2cc8310d487ce8346d311f391d543a5a9b0': '약병 간판',
    'acdeee32bdc46ae29a921803e83d9eeb539ef804': '약병 간판',
    '2fb9099df45dd515ea0c675c8e22c837a27340b2': '책 간판',
}


def c4to8(v):
    if v == 0:
        return 0
    x = v * 4 + 3
    return (x << 2) | (x >> 4)


class Old:
    """구4 데이터."""
    def __init__(self, root):
        self.root, self.arch, self.cache = root, {}, {}

    def rec(self, rid):
        if rid in self.cache:
            return self.cache[rid]
        f = FILES[rid >> 12]
        if f not in self.arch:
            self.arch[f] = ed4lib.parse_archive(os.path.join(self.root, f + '.DAT'))
        a = self.arch[f]
        i = rid & 0xfff
        d = None
        if i < len(a):
            try:
                d = ed4lib.decomp_record(a[i])
            except Exception:
                d = a[i]
        self.cache[rid] = d
        return d

    def scenes(self):
        for f in range(10):
            self.rec(f << 12)
            for i in range(len(self.arch[FILES[f]])):
                d = self.rec(f << 12 | i)
                if d and is_scene(d):
                    yield f << 12 | i, d


def tag(rid):
    f = rid >> 12
    return ('%s#%d' % ('ABCDEFGHIJ'[f], rid & 0xfff)) if f < 10 else 'DATA%d#%d' % (f, rid & 0xfff)


def is_scene(d):
    if len(d) < 0x30:
        return False
    n = struct.unpack_from('<H', d, 22)[0] - 1
    o = struct.unpack_from('<H', d, 34)[0]
    if n < 0 or n > 120 or o + 8 > len(d):
        return False
    s = d[o:o + 7]
    return all(65 <= c <= 90 for c in s[:2]) and all(48 <= c <= 57 for c in s[2:7])


def old_tiles_rgba(ts):
    """구4 타일셋(256 × 128바이트 + 색 12·13) → (256,16,16,4). 색 15 = 투명."""
    pal = bytearray(BASEPAL)
    extra = ts[0x8000:0x8006] if len(ts) >= 0x8006 else b''
    if extra and all(v <= 15 for v in extra):
        pal[36:42] = extra
    P = np.array([[c4to8(pal[i * 3 + 1]), c4to8(pal[i * 3 + 2]), c4to8(pal[i * 3])] for i in range(16)], np.uint8)
    b = np.frombuffer(ts[:0x8000], np.uint8).reshape(256, 4, 16, 2)
    bits = np.unpackbits(b, axis=3).reshape(256, 4, 16, 16)
    idx = (bits * (1 << np.arange(4))[None, :, None, None]).sum(1)
    out = np.zeros((256, 16, 16, 4), np.uint8)
    out[..., :3] = P[idx]
    out[..., 3] = np.where(idx == 15, 0, 255)
    return out


class New:
    """신4 데이터."""
    def __init__(self, lib):
        self.lib, self.arch, self.cache = lib, {}, {}

    def entry(self, name, i):
        key = (name, i)
        if key in self.cache:
            return self.cache[key]
        if name not in self.arch:
            d = open(os.path.join(self.lib, name), 'rb').read()
            n = struct.unpack_from('<I', d, 8)[0]
            self.arch[name] = (d, struct.unpack_from('<%dI' % (n + 1), d, 16))
        d, offs = self.arch[name]
        r = None
        if i + 1 < len(offs) and offs[i + 1] > offs[i]:
            try:
                r = ed4dec.entry(d, offs[i])
            except Exception:
                r = None
        self.cache[key] = r
        return r

    def count(self, name):
        self.entry(name, 0)
        return len(self.arch[name][1]) - 1

    def map(self, i):
        return self.entry('MAP.DAT', i)

    def scenarios(self):
        """[(번호, 코드, 배치, 타일셋, 합성표)] (SCENARIO.KAT, 없으면 .DAT)."""
        out = []
        for name in ('SCENARIO.KAT', 'SCENARIO.DAT'):
            for i in range(self.count(name)):
                if any(s[0] == i for s in out):
                    continue
                b = self.entry(name, i)
                if not b or len(b) < 0x30:
                    continue
                w = struct.unpack_from('<24H', b, 0)
                if (w[1] >> 12, w[2] >> 12, w[3] >> 12) != (3, 3, 3):
                    continue
                code = b[w[11]:w[11] + 8].split(b'\0')[0].decode('ascii', 'replace')
                out.append((i, code, w[1] & 0xfff, w[2] & 0xfff, w[3] & 0xfff))
        return out

    def tiles(self, i):
        """(n,16,16,4) RGBA."""
        b = self.map(i)
        n = len(b) // 772
        a = np.frombuffer(b[:n * 772], np.uint8).reshape(n, 772)
        px = a[:, 4:516].copy().view('<u2').reshape(n, 16, 16).astype(np.int32)
        out = np.zeros((n, 16, 16, 4), np.uint8)
        out[..., 0] = ((px >> 10) & 31) * 255 // 31
        out[..., 1] = ((px >> 5) & 31) * 255 // 31
        out[..., 2] = (px & 31) * 255 // 31
        out[..., 3] = a[:, 516:772].reshape(n, 16, 16)
        return out

    def comp(self, i):
        b = self.map(i)
        return np.frombuffer(b[:len(b) // 30 * 30], '<u2').reshape(-1, 15)

    def layout(self, i):
        """(80,128,10) 칸 바이트."""
        b = self.map(i)
        return np.frombuffer(b[4:4 + 128000], np.uint8).reshape(100, 128, 10)[:H].astype(np.int32)


def old_cells(m):
    o = np.frombuffer(m[:W * H * 2], '<u2').reshape(H, W).astype(np.int32)
    comp = o >= 0x8000
    empty = (o >= 0x4000) & ~comp
    idx = np.where(comp, (o >> 6) & 0x1ff, (o >> 6) & 0xff)
    return o, o & 63, idx, comp, empty


def new_cells(a):
    return a[..., 0], a[..., 4] | a[..., 5] << 8, (a[..., 2] & 2) > 0


def comp_agree(old_cp, new_cp):
    """구4 합성표 항목 중 쓰는 것(레이어가 하나라도 있는 것)이 신4 와 레이어까지 같은 비율."""
    o = np.frombuffer(old_cp[:512 * 16], np.uint8).reshape(512, 16)[:, :14].astype(np.int32)
    n = new_cp[:512, :14]
    if len(n) < 512:
        return 0.0
    used = (o != 0).any(1)
    return float((o == n).all(1)[used].mean()) if used.any() else 0.0


def colour_dist(old_t, new_t):
    """타일 0..255 평균색 차이(둘 다 반 이상 덮인 타일)."""
    def mean(t):
        a = t[..., 3:4].astype(np.float32) / 255
        cov = a.mean((1, 2, 3))
        m = (t[..., :3] * a).sum((1, 2)) / np.maximum(a.sum((1, 2)), 1e-3)
        return m, cov
    mo, co = mean(old_t)
    mn, cn = mean(new_t[:256])
    ok = (co > 0.5) & (cn > 0.5)
    if not ok.any():
        return 1e9
    return float(np.median(np.abs(mo - mn)[ok].sum(1)))


def is_plant(t):
    """불투명 부분의 40% 넘게 초록(풀·나무)."""
    a = t[..., 3] > 128
    if a.sum() < 20:
        return False
    p = t[a].astype(np.int32)
    return float(((p[:, 1] > p[:, 0] + 8) & (p[:, 1] >= p[:, 2])).mean()) > 0.4


def marker_tiles(t):
    """신4 자리표시 타일: 보이는 픽셀 5% 넘게 자홍색(빛·불 등을 exe 가 따로 그리는 자리 표시)이거나 물."""
    a = t[..., 3] > 0
    r, g, b = (t[..., i].astype(np.int32) for i in range(3))
    m = a & (r > 150) & (g < 70) & (b > 120) & (np.abs(r - b) < 60)
    marker = m.sum((1, 2)) > 0.05 * np.maximum(a.sum((1, 2)), 1)
    # 반투명한 푸른 타일 = 물 자리표시(신4 exe 가 물결을 그 밑에 그림). 덮는 비율로 거르면(Coverage) 칸마다
    # 갈려 구4 물과 섞이므로 타일로 거른다.
    semi = ((t[..., 3] > 0) & (t[..., 3] < 255)).mean((1, 2))
    blue = ((b - r) * a).sum((1, 2)) / np.maximum(a.sum((1, 2)), 1)
    return marker | ((semi > 0.25) & (blue > 30))


class TileMeaning:
    """구4 타일셋 ↔ 신4 타일셋, 같은 번호 타일이 같은 것을 그렸는지(위 SIGN_*, DIFF_*)."""
    def __init__(self, ts_old, old_t, new_t):
        self.sign = {}
        self.old_t, self.new_t = old_t, new_t
        self.opaque = old_t[..., 3] > 128
        self.diff = np.zeros(256, bool)
        self.loose = np.zeros(256, bool)
        self.marker_all = marker_tiles(new_t)
        self.marker = self.marker_all[:256].copy()
        # 구4 가 물(푸른 기 도는 픽셀이 반 넘음)인데 신4 가 반투명 타일만 둔 번호: 신4 는 그 밑에 물을 따로 그린다
        ob = old_t[..., 2].astype(np.int32) - old_t[..., 0] > 20
        semi = ((new_t[:256, ..., 3] > 0) & (new_t[:256, ..., 3] < 255)).mean((1, 2))
        self.marker[:len(semi)] |= (ob.mean((1, 2))[:len(semi)] > 0.5) & (semi > 0.25)
        for k in range(256):
            o, n = old_t[k], new_t[k] if k < len(new_t) else np.zeros((16, 16, 4), np.uint8)
            mo, mn = o[..., 3] > 128, n[..., 3] > 128
            cover = (mo & mn).sum() / max(1, (mo | mn).sum())
            lo = (o[..., :3].astype(np.float32) @ [0.3, 0.59, 0.11]) * (o[..., 3] / 255)
            ln = (n[..., :3].astype(np.float32) @ [0.3, 0.59, 0.11]) * (n[..., 3] / 255)
            bo, bn = lo.reshape(4, 4, 4, 4).mean((1, 3)).ravel(), ln.reshape(4, 4, 4, 4).mean((1, 3)).ravel()
            if bo.std() < 1e-3 or bn.std() < 1e-3:
                shape = 1.0 if abs(bo.std() - bn.std()) < 5 else 0.0
            else:
                shape = float(np.corrcoef(bo, bn)[0, 1])
            name = SIGNS.get(hashlib.sha1(ts_old[k * 128:k * 128 + 128]).hexdigest())
            if name:
                self.sign[k] = (name, shape < SIGN_SHAPE or cover < SIGN_COVER)
            big = shape < DIFF_SHAPE or cover < DIFF_COVER
            self.loose[k] = big
            self.diff[k] = big and not (is_plant(o) and is_plant(n))


def cell_tiles(v, cp_old, opaque):
    """구4 칸 값이 그리는 타일 중 보이는 것(위 레이어에 다 가려지지 않은 것) 번호들."""
    if v >= 0x8000:
        k = (v >> 6) & 0x1ff
        stack = ([k] if k < 256 else []) + [int(t) for t in cp_old[k, :14] if t]
    elif v < 0x4000:
        stack = [(v >> 6) & 0xff]
    else:
        return []
    out, cover = [], np.zeros((16, 16), bool)
    for t in reversed(stack):
        if (opaque[t] & ~cover).any():
            out.append(t)
        cover |= opaque[t]
    return out


def drawn_floor(o, rec, table):
    """엔진(Scene::pack_cell)이 칸마다 까는 신4 바닥: 그 자리 장식(칸 값이 같고 쓸 수 있을 때), 아니면 같은 값을
    가진 첫 자리의 장식, 아니면 바닥 표. fffd = 구4 타일로 그림."""
    key = np.where(o >= 0x8000, 0x8000 | ((o >> 6) & 0x1ff), (o >> 6) & 0xff)
    out = np.vectorize(lambda k: table.get(int(k), 0xffff), otypes=[np.int64])(key)
    if rec is None:
        return out
    rec = rec.astype(np.int64)
    first = {}
    for d in rec.reshape(-1, 4):
        if d[2] != 0xfffe and int(d[0]) not in first:
            first[int(d[0])] = d
    for y in range(H):
        for x in range(W):
            d = rec[y, x]
            if not (d[0] == o[y, x] and d[2] != 0xfffe):
                d = first.get(int(o[y, x]))
            if d is not None:
                out[y, x] = 0xfffd if d[2] == 0xfffd else d[1]
    return out


def looks(c):
    """칸 그림(16×16 RGB, 검정 바탕)의 풀(초록)·물(파랑) 픽셀 비율."""
    r, g, b = (c[..., i].astype(np.int32) for i in range(3))
    lit = (r + g + b) > 60
    green = lit & (g > r + 20) & (g > b + 20)
    blue = lit & (b > r + 40) & (b > g + 12) & ((b - r) * 100 > 45 * b)
    return float(green.mean()), float(blue.mean())


KEEP_WHY = {'간판': 'sign', '정면': 'facade', '기타': 'other'}


def keep_cells(o, cp_old, tm, cp_new, floor_at):
    """구4 로 둘 칸: {(x, y): 이유}. 이유 = 간판(신4 에 없거나 다르게 그린 간판 타일) /
    정면(간판 칸에 붙은, 신4 가 다르게 그린 칸) / 기타(맵에서 드물게 쓰는 타일을 신4 가 다른 것으로 그림,
    또는 신4 가 자홍색 자리표시만 둔 타일, 또는 엔진이 그릴 신4 칸 그림(바닥 포함)이 풀·물인데 구4 는 아니거나
    그 반대: 다리 바닥을 신4 화단·풀로 그리는 경우 등. 신4 타일이 투명해져 밑의 원본 타일·바닥이 보이는 것도 이걸로 잡는다)."""
    cnt = Counter()
    vals, counts = np.unique(o, return_counts=True)
    tiles_of = {int(v): cell_tiles(int(v), cp_old, tm.opaque) for v in vals}
    # 신4 합성표가 그 번호에 다른 레이어를 둔 칸(다른 물건)
    other_comp = {int(v) for v in vals if v >= 0x8000 and
                  ((v >> 6) & 0x1ff) < len(cp_new) and
                  (cp_new[(v >> 6) & 0x1ff, :14] != cp_old[(v >> 6) & 0x1ff, :14]).any()}
    for v, n in zip(vals.tolist(), counts.tolist()):
        for t in set(tiles_of[v]):
            cnt[t] += n
    # 신4 가 그리는 타일(합성 번호 < 256 이면 그 원본 타일부터) 중 자리표시가 있는 값
    def new_marker(v):
        if v >= 0x8000:
            k = (v >> 6) & 0x1ff
            st = ([k] if k < 256 else []) + ([int(t) for t in cp_new[k, :14] if t] if k < len(cp_new) else [])
        elif v < 0x4000:
            st = [(v >> 6) & 0xff]
        else:
            return False
        return any(t < len(tm.marker_all) and tm.marker_all[t] for t in st)
    marked = {int(v) for v in vals if new_marker(int(v))}
    look_cache = {}

    def look_differs(v, fl):
        if (v, fl) in look_cache:
            return look_cache[v, fl]
        old = np.zeros((16, 16, 3), np.float32)
        new = np.zeros((16, 16, 3), np.float32)
        if v >= 0x8000:
            k = (v >> 6) & 0x1ff
            so = ([k] if k < 256 else []) + [int(t) for t in cp_old[k, :14] if t]
            sn = ([k] if k < 256 else []) + ([int(t) for t in cp_new[k, :14] if t] if k < len(cp_new) else [])
        else:
            so = sn = [(v >> 6) & 0xff]
        if fl not in (0xffff, 0xfffd):
            sn = [fl] + sn
        for c, st, ts in ((old, so, tm.old_t), (new, sn, tm.new_t)):
            for t in st:
                if t < len(ts):
                    a = ts[t][..., 3:4].astype(np.float32) / 255
                    c[:] = c * (1 - a) + ts[t][..., :3] * a
        go, bo = looks(old)
        gn, bn = looks(new)
        def apart(a, b, t):
            return (a >= t and b < t / 3) or (b >= t and a < t / 3)
        r = apart(go, gn, LOOK_PLANT) or apart(bo, bn, LOOK_WATER)
        look_cache[v, fl] = r
        return r
    out = {}
    for y in range(H):
        for x in range(W):
            ts = tiles_of[int(o[y, x])]
            v = int(o[y, x])
            if 0x4000 <= v < 0x8000 or floor_at[y, x] == 0xfffd:
                continue
            if any(tm.sign.get(t, ('', False))[1] for t in ts):
                out[(x, y)] = '간판'
            elif v in other_comp or v in marked or look_differs(v, int(floor_at[y, x])) or \
                    any(tm.marker[t] or (tm.diff[t] and cnt[t] <= RARE and t not in tm.sign) for t in ts):
                out[(x, y)] = '기타'
    for (x, y), why in list(out.items()):
        if why != '간판':
            continue
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                xx, yy = x + dx, y + dy
                if 0 <= xx < W and 0 <= yy < H and out.get((xx, yy)) != '간판':
                    if any(tm.loose[t] for t in tiles_of[int(o[yy, xx])]):
                        out[(xx, yy)] = '정면'
    return out


class Coverage:
    """신4 칸 그림이 덮는 비율(바닥·칸·위 레이어를 겹친 불투명도 95% 이상인 픽셀). 신4 의 물·폭포 칸은
    거의 투명한 자리표시 타일이고 그림은 exe 가 따로 그리므로, 덮는 비율이 낮은 칸은 구4 타일로 둔다.
    반투명한 그림자 타일만 있고 밑에 바닥이 없는 칸(물 위 다리 그림자 등)도 덮지 못한 것으로 센다."""
    def __init__(self, tiles, comp):
        self.a = tiles[..., 3].astype(np.float32) / 255
        self.comp, self.cache = comp, {}

    def __call__(self, floor, main, top):
        key = (int(floor), int(main), int(top))
        if key in self.cache:
            return self.cache[key]
        ts = []
        if floor != 0xffff:
            ts.append(floor)
        if main != 0xffff and main & 0x8000:
            k = main & 0x7fff
            if k < 256:
                ts.append(k)
            if k < len(self.comp):
                ts += [int(t) for t in self.comp[k][:14] if t]
        elif main != 0xffff:
            ts.append(main)
        if top != 0xffff:
            ts.append(top)
        clear = np.ones((16, 16), np.float32)
        for t in ts:
            if t < len(self.a):
                clear *= 1 - self.a[t]
        r = float(((1 - clear) >= 0.95).mean())
        self.cache[key] = r
        return r


def main(argv):
    old_root, lib, out = argv[:3]
    for d in ('tiles', 'comp', 'floor', 'deco', 'keep'):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    O, N = Old(old_root), New(lib)
    scen = N.scenarios()
    by_layout = defaultdict(set)
    by_comp = defaultdict(set)
    for _, code, lay, ts, cp in scen:
        by_layout[lay].add((ts, cp))
        by_comp[cp].add(ts)
    layouts = {}
    for lay in sorted(by_layout):
        b = N.map(lay)
        if b and b[:4] == b'MAP3' and len(b) >= 4 + 128000:
            layouts[lay] = N.layout(lay)
    comps = {cp: N.comp(cp) for cp in sorted(by_comp) if N.map(cp)}
    print('신4: 시나리오 %d, 배치 %d, 합성표 %d' % (len(scen), len(layouts), len(comps)), flush=True)

    # 구4 맵마다 가장 같은 신4 배치
    best_layout = {}
    report = []
    scenes = list(O.scenes())
    for rid, d in scenes:
        w = struct.unpack_from('<4H', d, 0)
        mt = tag(w[0])
        if mt in best_layout:
            continue
        m = O.rec(w[0])
        if not m or len(m) < W * H * 2:
            best_layout[mt] = None
            continue
        _, oh, ov, oc, oe = old_cells(m)
        best = None
        for lay, a in layouts.items():
            nh, nv, nc = new_cells(a)
            hm = oh == nh
            cm = (ov == nv) & (oc == nc)
            sc = float((hm & cm).mean())
            # 같은 점수면 시나리오가 많이 쓰는 배치(이벤트 전용 사본보다 본 맵)
            if best is None or (round(sc, 3), len(by_layout[lay])) > (round(best[0], 3), len(by_layout[best[1]])):
                best = (sc, lay, float(hm.mean()), float(cm.mean()))
        best_layout[mt] = best
    print('구4 맵 %d 대조' % len(best_layout), flush=True)

    # 기본 바닥: 같은 합성표를 쓰는 신4 배치들에서 칸 값별로 가장 흔한 바닥(0 = 없음은 빼고).
    # 구4 칸 값(원본 256 + 합성 512)마다. 바닥 fffd = 이 값은 구4 타일로 그림.
    stats, floors = {}, {}

    def floor_table(ts, cp):
        if (ts, cp) in floors:
            return floors[ts, cp]
        if cp not in stats:
            cnt = defaultdict(Counter)
            for lay, a in layouts.items():
                if not any(c == cp for _, c in by_layout[lay]):
                    continue
                nh, nv, nc = new_cells(a)
                key = np.where(nc, 0x8000 | nv, nv).ravel()
                fl = (a[..., 8] | a[..., 9] << 8).ravel()
                for k, f in zip(key.tolist(), fl.tolist()):
                    if f not in (0, 0xffff):
                        cnt[k][f] += 1
            stats[cp] = cnt
        cnt = stats[cp]
        cov = Coverage(N.tiles(ts), comps[cp])
        mk = marker_tiles(N.tiles(ts))
        t = {}
        for k in list(range(256)) + [0x8000 | i for i in range(512)]:
            fl = cnt[k].most_common(1)[0][0] if cnt.get(k) else 0xffff
            if fl < len(mk) and mk[fl]:
                fl = 0xffff
            if cov(fl, k, 0xffff) < KEEP_BELOW:
                fl = 0xfffd
            t[k] = fl
        floors[ts, cp] = t
        return t

    tiles_done, comp_done = set(), set()
    deco_recs = {}
    deco_done = {}
    lines = []
    floor_need = set()
    agree_cache = {}
    meaning_cache = {}
    keep_report = []
    for rid, d in scenes:
        w = struct.unpack_from('<4H', d, 0)
        mt, tt, ct = tag(w[0]), tag(w[2]), tag(w[3])
        ts_old, cp_old = O.rec(w[2]), O.rec(w[3])
        if not ts_old or len(ts_old) < 0x8000 or not cp_old or len(cp_old) < 512 * 16:
            continue
        bl = best_layout.get(mt)
        cands = set()
        use_deco = False
        if bl and bl[3] >= 0.6:
            cands |= by_layout[bl[1]]
            use_deco = bl[3] >= DECO_CELL and bl[2] >= DECO_HEIGHT
        if ct not in agree_cache:
            agree_cache[ct] = {cp: comp_agree(cp_old, comps[cp]) for cp in comps}
        agree = agree_cache[ct]
        lim = COMP_MIN_DECO if use_deco else COMP_MIN
        cands = {(ts, cp) for ts, cp in cands if agree.get(cp, 0) >= lim}
        if not cands:
            use_deco = False
            for cp, a in agree.items():
                if a >= 0.9:
                    cands |= {(ts, cp) for ts in by_comp[cp]}
        if not cands:
            report.append((tag(rid), mt, '-', '-', '-', '-', '짝 없음'))
            continue
        old_t = old_tiles_rgba(ts_old)
        ts, cp = min(cands, key=lambda c: (colour_dist(old_t, N.tiles(c[0])), c))
        if ts not in tiles_done:
            t = N.tiles(ts)
            n = len(t)
            img = np.zeros((((n + 15) // 16) * 16, 256, 4), np.uint8)
            for k in range(n):
                img[(k // 16) * 16:(k // 16) * 16 + 16, (k % 16) * 16:(k % 16) * 16 + 16] = t[k]
            Image.fromarray(img, 'RGBA').save(os.path.join(out, 'tiles', 't%03d.png' % ts))
            tiles_done.add(ts)
        if cp not in comp_done:
            with open(os.path.join(out, 'comp', 'c%03d.txt' % cp), 'w', encoding='ascii') as f:
                for row in comps[cp]:
                    f.write(' '.join('%x' % v for v in row[:14]) + '\n')
            comp_done.add(cp)
        floor_need.add((ts, cp))
        deco = '-'
        if use_deco:
            lay = bl[1]
            deco = '%s_%d' % (mt.replace('#', '_'), lay)
            if deco not in deco_done:
                o, oh, ov, oc, oe = old_cells(O.rec(w[0]))
                a = layouts[lay]
                nh, nv, nc = new_cells(a)
                top = a[..., 6] | a[..., 7] << 8
                floor = a[..., 8] | a[..., 9] << 8
                main = np.where(nc, 0x8000 | nv, nv)
                main = np.where(nv == 0xffff, 0xffff, main)
                # 신4 가 다른 칸(다른 물건·간판)을 놓았거나 높이가 다르면 장식을 쓰지 않는다.
                # 위 레이어는 구4 칸에 없는 것을 더하므로 쓰지 않는다.
                key = np.where(oc, 0x8000 | ov, ov)
                ok = (oh == nh) & ~oe & (main == key)
                main = np.where(ok, main, 0xfffe)
                top = np.full_like(top, 0xffff)
                floor = np.where(floor == 0, 0xffff, floor)
                mk = marker_tiles(N.tiles(ts))
                floor = np.where((floor < len(mk)) & mk[np.minimum(floor, len(mk) - 1)], 0xffff, floor)
                cov = Coverage(N.tiles(ts), comps[cp])
                for y in range(H):
                    for x in range(W):
                        if main[y, x] != 0xfffe and cov(floor[y, x], main[y, x], top[y, x]) < KEEP_BELOW:
                            main[y, x] = 0xfffd
                rec = np.stack([o, floor, main, top], -1).astype('<u2')
                rec.tofile(os.path.join(out, 'deco', deco + '.bin'))
                deco_recs[deco] = rec
                deco_done[deco] = int(ok.sum())
        mkey = (tt, ts)
        if mkey not in meaning_cache:
            meaning_cache[mkey] = TileMeaning(ts_old, old_t, N.tiles(ts))
        o = old_cells(O.rec(w[0]))[0]
        cp_arr = np.frombuffer(cp_old[:512 * 16], np.uint8).reshape(512, 16).astype(np.int32)
        floor_at = drawn_floor(o, deco_recs.get(deco), floor_table(ts, cp))
        kc = keep_cells(o, cp_arr, meaning_cache[mkey], comps[cp], floor_at)
        keep = tag(rid).replace('#', '_')
        with open(os.path.join(out, 'keep', keep + '.txt'), 'w', encoding='ascii') as f:
            for (x, y), why in sorted(kc.items(), key=lambda e: (e[0][1], e[0][0])):
                f.write('%d %d %s\n' % (x, y, KEEP_WHY[why]))
        why = Counter(kc.values())
        keep_report.append((tag(rid), mt, tt, ts, why['간판'], why['정면'], why['기타'],
                            ' '.join(sorted({n for n, d in meaning_cache[mkey].sign.values() if d}))))
        lines.append('scene\t%s\t%d\t%d\t%s\t%s' % (tag(rid), ts, cp, deco, keep))
        report.append((tag(rid), mt, bl[1] if bl else '-', '%.4f' % bl[0] if bl else '-',
                       '%.4f' % bl[2] if bl else '-', '%.4f' % bl[3] if bl else '-',
                       't%d c%d %s 합성표 일치 %.3f' % (ts, cp, deco, agree[cp])))

    for ts, cp in sorted(floor_need):
        with open(os.path.join(out, 'floor', 't%03d_c%03d.txt' % (ts, cp)), 'w', encoding='ascii') as f:
            for k, fl in sorted(floor_table(ts, cp).items()):
                if fl != 0xffff:
                    f.write('%x %x\n' % (k, fl))

    with open(os.path.join(out, 'maps.tsv'), 'w', encoding='utf-8') as f:
        f.write('# Lantern 신4 맵 팩 (make_map_pack.py): scene <구4 장면> <신4 타일셋> <신4 합성표> <장식> <남김>\n')
        f.write('\n'.join(lines) + '\n')
    with open(os.path.join(out, 'report.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t맵\t신4 배치\t높이+칸 일치\t높이 일치\t칸 일치\t짝\n')
        for r in report:
            f.write('\t'.join(map(str, r)) + '\n')
    with open(os.path.join(out, 'keep.tsv'), 'w', encoding='utf-8-sig') as f:
        f.write('장면\t맵\t구4 타일셋\t신4 타일셋\t간판\t정면\t기타\t신4 가 다르게 그린 간판\n')
        for r in keep_report:
            f.write('\t'.join(map(str, r)) + '\n')
    print('장면 %d 짝, 타일셋 %d, 장식 맵 %d' % (len(lines), len(tiles_done), len(deco_done)))


if __name__ == '__main__':
    main(sys.argv[1:])
