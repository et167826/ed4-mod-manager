"""봉인의 땅 동굴 구역(J#202)을 신4 봉인의 땅 하층(CV12000~CV12700, 타일셋 67·합성표 165) 타일로 만든다.

구4 는 지지키 동굴과 같은 맵이다. 타일셋 67 은 벽·테두리·바닥 무늬의 합성표 번호가 신4 동굴들(합성표 158)과 같아 cave_scenes 의
규칙을 그대로 쓴다. 다른 것:
  - 턱: 낮은 쪽의 첫 두 줄에 테두리와 짧은 벽, 높은 쪽의 옆 칸에 가는 줄(배치 325~334 의 이웃 규칙)
  - 막힌 칸을 메우는 것: 바위 대신 수정
"""
import os

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import cave_scenes as CS
import tolkas_scenes
from road_scenes import FLAT, H, NONE, W, opened, shift

C = 0x8000
TILES, SHEET = 67, 925
LOOK = CS.Look(True, SHEET, 165, (325, 326, 327, 328, 329, 332, 333, 334) * 2, 4, 0xc4, 0xc4, 0xc0, 0x1c0, 0x1a0, (1,))
CRYSTAL = CS.block(0x104, 2, 3)
SHARDS = ((0x300, 0x301), (0x302, 0x303), (0x304, 0x305))       # (윗줄, 밑줄)


class Plan(CS.Plan):
    """seed = 같은 화면을 쓰는 방끼리 벽 굴곡과 바닥 무늬를 다르게 하는 수."""
    def __init__(self, things=(), seed=0, **k):
        super().__init__(things, **k)
        self.seed = seed


SCENES = {
    'J#202': (LOOK, None, {
        (0, 0): Plan(), (32, 0): Plan(), (0, 16): Plan(), (32, 16): Plan(), (64, 16): Plan(), (96, 16): Plan(),
        (0, 32): Plan(), (32, 32): Plan(), (64, 32): Plan(),
    }, {
        (6, 5): ((64, 16), Plan(seed=1)),
        (9, 5): ((64, 16), Plan(seed=2)),
        (6, 6): ((32, 32), Plan(seed=1)),
    }),
}
FACE_FLAT = (0xc, 0xe, 0xf)


def ledges(t):
    """높은 바닥 t 의 턱: [(y, x, 타일)]. 테두리는 낮은 쪽 첫 줄, 짧은 벽은 둘째 줄에 있다."""
    t = t & (shift(t, 0, 1) | ~shift(t, 0, -1))
    low = ~t
    n, e, s, w = (shift(low, *d) for d in ((0, -1), (1, 0), (0, 1), (-1, 0)))
    nw, ne, se, sw = (shift(low, *d) for d in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
    out, col = [], {}
    for y, x in zip(*np.nonzero(low & ~n)):
        if y == 0:
            continue
        i = 0xe if nw[y, x] and ne[y, x] else 0xd if ne[y, x] else 0xb if nw[y, x] else FACE_FLAT[(3 * x + y) % 3]
        out += [(y, x, C | i)] + ([(y + 1, x, C | 0x10 | i)] if s[y, x] else [])
    for y, x in zip(*np.nonzero(low & ~s)):
        if y < t.shape[0] - 1:
            out.append((y, x, 0x45 if not w[y, x] else 0x47 if not e[y, x] else 0x56))
    for y, x in zip(*np.nonzero(t)):
        for side, up, down, a, b, c in ((e, ne, se, 0x83, 0x55, 0x93), (w, nw, sw, 0x84, 0x57, 0x94)):
            if side[y, x]:
                out.append((y, x, a if not up[y, x] else b if down[y, x] else c))
            elif down[y, x] and not s[y, x]:
                out.append((y, x, a))
            elif up[y, x] and not n[y, x]:
                out.append((y, x, c))
    return out


class Sheet:
    """N 과 같되 SHEET 를 타일셋 67 로 내준다. 한 칸짜리 막힌 자리에 놓을 작은 수정(SHARD, 두 줄)을 빈 번호에 더한다."""
    def __init__(self, N):
        self.N = N

    def tiles(self, s):
        if s != SHEET:
            return self.N.tiles(s)
        t = self.N.tiles(TILES).copy()
        pic = np.concatenate([np.concatenate(list(t[k:k + 2]), 1) for k in (0x104, 0x114, 0x124)], 0)
        ys, xs = np.nonzero(pic[..., 3] > 200)
        im = Image.fromarray(pic[ys.min():ys.max() + 1, xs.min():xs.max() + 1], 'RGBA')
        for (up, foot), (w, h), flip in zip(SHARDS, ((12, 20), (10, 15), (13, 17)), (0, 1, 1)):
            p = np.asarray(im.resize((w, h), Image.BOX)).copy()
            p[..., 3] = np.where(p[..., 3] > 110, 255, 0)
            if flip:
                p = p[:, ::-1]
            box = np.zeros((32, 16, 4), np.uint8)
            box[31 - h:31, 8 - w // 2:8 - w // 2 + w] = p
            t[up], t[foot] = box[:16], box[16:]
        return t

    def map(self, s):
        return self.N.map(TILES if s == SHEET else s)

    def __getattr__(self, name):
        return getattr(self.N, name)


def shards(d):
    """한 칸짜리 막힌 자리: 이웃한 자리 가운데 하나씩 걸러 작은 수정을 세운다(두 칸 너비의 인물은 한 칸 틈에 못 들어간다)."""
    main, top, depth = (d[..., i] for i in (2, 3, 4))
    done, n = np.zeros((H, W), bool), 0
    for y, x in zip(*np.nonzero(top == LOOK.stone)):
        base, top[y, x] = depth[y, x], NONE
        if done[max(0, y - 1):y + 2, max(0, x - 1):x + 2].any():
            continue
        up, foot = SHARDS[(x * 5 + y * 3) % 3]
        done[y, x], n = True, n + 1
        top[y, x], depth[y, x] = foot, FLAT
        if y and main[y - 1, x] < C and top[y - 1, x] == NONE:
            top[y - 1, x], depth[y - 1, x] = up, 8
    return n


def dress(d):
    """바위 자리를 수정으로."""
    main, top, depth = (d[..., i] for i in (2, 3, 4))
    main[main == 0x3f] = 1
    n = [0, 0]
    for y, x in zip(*np.nonzero(top == 0x1a0)):
        base = depth[y, x]
        tip = [(y - 1, x), (y - 1, x + 1)]
        if y < 1 or any(top[at] != NONE and top[at] >= 0x100 for at in tip):       # 뒤의 수정과 겹치면 작은 수정으로
            top[y:y + 2, x:x + 2], depth[y:y + 2, x:x + 2] = NONE, FLAT
            top[y + 1, x + 1] = LOOK.stone
            continue
        for (dx, dy), k in CRYSTAL.items():
            at = y + 1 + dy, x + dx
            if dy == -2 and top[at] != NONE and main[at] == 1:      # 턱의 가는 줄은 칸 층으로 내린다
                main[at] = top[at]
            top[at] = k
            if dy == -2:
                depth[at] = base + 1 if base != FLAT and main[at] < C else FLAT
        n[0] += 1
    big = np.isin(top, list(CRYSTAL.values()))
    near = nd.binary_dilation(big, np.ones((3, 3), bool))
    top[(top == LOOK.stone) & near] = NONE       # 큰 수정 바로 옆 칸은 수정이 막는다
    n[1] = shards(d)
    return n


def build(M, O, N, out, recs):
    keep = {k: getattr(CS, k) for k in ('ledges', 'CRACK', 'SPILL', 'ragged', 'terrace', 'paint')}
    seat = {}

    def closed_sides(t, solid, look, rng, fixed):
        """길이 없는 옆변과 아랫변은 바깥 어둠이 끝까지 닫는다."""
        go = ~solid[8:-8, 8:-8]
        fixed = fixed.copy()
        for band, on, n in ((fixed[:9], go[0], 3), (fixed[-9:], go[-1], 3), (fixed.T[:9], go[:, 0], 5), (fixed.T[-9:], go[:, -1], 5)):
            band[:, nd.binary_dilation(np.pad(on, 8), iterations=n)] = True
        fixed[:, :9] = fixed[:, -9:] = True
        fixed[-9:, 8:-8] |= ~go[-2]
        return keep['ragged'](t, solid, look, rng, fixed)

    def deck(go, low, high, wall):
        must = np.zeros(go.shape, bool)
        must[8:-8, 8:-8] = (go & ~low)[8:-8, 8:-8]
        return tolkas_scenes.raise_deck(keep['terrace'](go, low, high, wall), must, seat['still'])

    def draw(look, go, low, high, plan, x0, y0, rng, pool):
        still = seat['still'] = np.zeros([n + 16 for n in go.shape], bool)
        for cells, x, y in plan.things:
            for dx in {dx for dx, dy in cells if dy == 0}:
                still[y - y0 + 7:y - y0 + 10, x - x0 + 8 + dx] = True
        rng = np.random.default_rng([202, x0, y0, plan.seed])
        return keep['paint'](look, go, low, high, plan, x0, y0, rng, pool)
    CS.ledges, CS.ragged, CS.terrace, CS.paint = ledges, closed_sides, deck, draw
    CS.CRACK, CS.SPILL = {3: C | 0x51, 4: C | 0x61, 5: 1}, {0: C | 0x60, 2: C | 0x62}
    try:
        lines, report = CS.build(M, O, Sheet(N), out, recs, SCENES, '봉인의 땅 동굴(seal_cave.py)')
    finally:
        for k, v in keep.items():
            setattr(CS, k, v)
    for name, _ in recs:
        for tail in [''] + ['_%d_%d' % r for r in SCENES[name][3]]:
            path = os.path.join(out, 'deco', 'cave_%s%s.bin' % (name.replace('#', '_'), tail))
            d = np.fromfile(path, '<u2').reshape(H, W, 5).astype(int)
            dress(d)
            d.astype('<u2').tofile(path)
    return lines, report
