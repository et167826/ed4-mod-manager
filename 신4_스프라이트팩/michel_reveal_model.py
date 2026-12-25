"""봉인의 땅(G#9)에서 미첼이 오크툼 병사 차림을 벗어 던지는 연출(G#150·G#151)을 신4 그림으로 짠 모델.

신4 는 이 두 시트를 다시 그리지 않았다. 구4 의 연출 그림은 대부분 걷는 병사(DATA12#432)와 미첼(DATA12#28)을
한두 픽셀 옮기고 일부만 새로 그린 것이라, 두 인물의 신4 걷는 그림(COMMON#39·#64)을 같은 만큼 옮겨 쓴다.
새로 그린 자리(붉은 망토, 바람에 날리는 머리, 뻗은 팔)는 구4 그림의 점무늬를 고르고 신4 색 단계로 바꾼다.
그림은 구4 프레임 칸(2x4 타일) 그대로이고, 타일마다 한 프레임에만 쓰여 시트로 되돌려 자를 수 있다.
"""
import os
import numpy as np
from PIL import Image

SOLDIER, MICHEL = ('DATA12#432', 'COMMON#39'), ('DATA12#28', 'COMMON#64')
WALK = 'DATA12#263'
SHEETS = (('MICHEL_REVEAL', 'G#150', 'G#191', range(16)), ('MICHEL_STAFF', 'G#151', 'G#192', range(4)))
# 구4 색 → 신4 색
SLATE, BLUE, SKY, WHITE = (44, 77, 93), (28, 109, 207), (109, 190, 239), (239, 239, 223)
BLACK, BROWN, TAN, SKIN = (0, 0, 0), (109, 44, 0), (174, 109, 60), (239, 174, 109)
RED, ORANGE, GREEN = (223, 77, 28), (255, 158, 60), (60, 158, 93)
TONE = {SLATE: (32, 57, 98), BLUE: (57, 98, 205), SKY: (98, 180, 238), WHITE: (255, 230, 172), BLACK: (16, 4, 8),
        BROWN: (98, 41, 0), TAN: (164, 98, 49), SKIN: (238, 172, 98), RED: (222, 57, 24), ORANGE: (255, 106, 65),
        GREEN: (106, 156, 74)}
CLOTH_SHADE = (131, 16, 0)                                  # 붉은 천 사이의 갈색 = 천의 그늘
HAIR = {BROWN: (106, 49, 16), TAN: (172, 106, 57), BLACK: (57, 16, 0)}      # 날리는 머리 (신4 머리 색 단계)
COLLAR = {BLUE: (49, 131, 205), SLATE: (16, 74, 139)}       # 병사 옷깃의 파랑
TRIM = (255, 197, 82)                                       # 미첼 망토의 금빛 테두리
# 날리는 머리(G#150 프레임): 머리띠가 있는 열 x0, x1 과 띠를 찾기 시작할 줄, 머리의 맨 왼쪽 열, 왼쪽·오른쪽 머리의 맨 아래 줄
WIND = {3: (10, 22, 29, 5, 32, 35), 5: (6, 23, 27, 2, 27, 37), 7: (6, 22, 25, 2, 29, 35)}
# 신4 미첼 머리의 색 단계(어두운 것부터)와 구4 색이 놓일 단계
HAIR_RAMP = np.array([(32, 8, 0), (65, 16, 0), (98, 41, 0), (131, 74, 32), (164, 115, 65), (205, 156, 106), (255, 213, 148)], float)
HAIR_TONE = {BLACK: .4, BROWN: 2.6, TAN: 4.1, SKIN: 6}
EYE, IRIS = (8, 0, 16), (49, 65, 172)
FACE_SHUT = 'COMMON#84', 'COMMON#97', 15                    # 신4 미첼이 눈을 감은 그림(시트, 표, 프레임)


def is_(a, c):
    return (a[..., :3] == c).all(-1) & (a[..., 3] > 0)


def count(m, k):
    """둘레 (2k+1)칸 안의 참 개수."""
    p = np.pad(m.astype(int), ((k + 1, k), (k + 1, k))).cumsum(0).cumsum(1)
    n = 2 * k + 1
    return p[n:, n:] - p[:-n, n:] - p[n:, :-n] + p[:-n, :-n]


def shift(a, dy, dx):
    o, (h, w) = np.zeros_like(a), a.shape[:2]
    o[max(0, dy):min(h, h + dy), max(0, dx):min(w, w + dx)] = \
        a[max(0, -dy):min(h, h - dy), max(0, -dx):min(w, w - dx)]
    return o


def picture(tiles, table, f):
    im = np.zeros((64, 32, 4), np.uint8)
    for k, b in enumerate(table[f * 8:f * 8 + 8]):
        if b:
            y, x = (3 - k % 4) * 16, k // 4 * 16
            im[y:y + 16, x:x + 16] = tiles[b - 1]
    return im


class Painter:
    def __init__(self, chips_of, old_chips, old_rec, res4):
        walk = old_rec(WALK)
        self.old, self.new = {}, {}
        for k, (o, n) in (('S', SOLDIER), ('M', MICHEL)):
            ot, nt = old_chips(o), chips_of(n)
            for f in (0, 2, 4, 6):
                self.old[k, f], self.new[k, f] = picture(ot, walk, f), picture(nt, walk, f)
        sheet, table, f = FACE_SHUT
        chips, tab = chips_of(sheet), np.frombuffer(res4(table), '<u2')[f * 16:f * 16 + 16]
        self.shut = np.zeros((64, 64, 4), np.uint8)
        for k, c in enumerate(tab):
            if c != 0xffff:
                self.shut[(3 - k % 4) * 16:(4 - k % 4) * 16, k // 4 * 16:k // 4 * 16 + 16] = chips[c]
        self.shut = self.shut[:, 16:48]
        px = np.concatenate([v[v[..., 3] == 255][:, :3] for v in self.new.values()])
        c, n = np.unique(px, axis=0, return_counts=True)
        self.pal = c[n >= 3].astype(np.float32)

    def recolor(self, a, hair=0, collar=False, cloth=38):
        """구4 그림 → 신4 색. 점무늬는 비슷한 색의 이웃과 섞어 고름.
        hair = 이 줄 위의 갈색·검정은 머리, collar = 파랑은 병사 옷깃, cloth = 이 줄 아래 갈색은 넓게 천의 그늘로 봄."""
        op, red = a[..., 3] > 0, count(is_(a, RED), 2)
        row, blue = np.arange(64)[:, None], is_(a, BLUE) | is_(a, SLATE)
        solid = np.pad(op, 1)
        inside = solid[:-2, 1:-1] & solid[2:, 1:-1] & solid[1:-1, :-2] & solid[1:-1, 2:]
        out = np.zeros(a.shape[:2] + (3,), np.float32)
        for c, t in TONE.items():
            out[is_(a, c)] = t
        out[is_(a, BROWN) & ((red >= 3) | (count(is_(a, RED), 5) >= 5) & (row >= cloth))] = CLOTH_SHADE
        out[is_(a, ORANGE) & (count(blue, 1) > 0) & (count(is_(a, RED), 1) == 0)] = TRIM
        black = is_(a, BLACK)
        strand = np.zeros_like(black)
        if hair:
            top = (row < hair) & (red < 3) & (count(blue, 1) == 0)
            for c, t in HAIR.items():
                out[is_(a, c) & top & (inside | (c != BLACK))] = t
            strand = black & top & inside
        if collar:
            for c, t in COLLAR.items():
                out[is_(a, c) & (row < 45)] = t
        # 천의 검은 점무늬(상하좌우가 모두 검정이 아님) = 이웃보다 어두운 그늘
        b = np.pad(black, 1)
        dot = black & inside & ~strand & ~(b[:-2, 1:-1] | b[2:, 1:-1] | b[1:-1, :-2] | b[1:-1, 2:])
        q = np.pad(out, ((1, 1), (1, 1), (0, 0)))
        out[dot] = ((q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:]) / 4 * .7)[dot]
        w = op & (~black | dot)
        p, q = np.pad(out * w[..., None], ((1, 1), (1, 1), (0, 0))), np.pad(w, 1)
        tot, n = np.zeros_like(out), np.zeros(op.shape)
        for dy, dx, k in ((0, 0, 3), (0, 1, 1), (0, -1, 1), (1, 0, 1), (-1, 0, 1)):
            s = np.s_[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx]
            near = ((np.abs(p[s] - out).sum(-1) < 230) & q[s]) * k
            tot += p[s] * near[..., None]
            n += near
        mix = np.where(w[..., None], tot / np.maximum(n, 1)[..., None], out)
        d = ((mix[..., None, :] - self.pal) ** 2 * np.array([2, 4, 3])).sum(-1)
        r = np.zeros_like(a)
        r[..., :3], r[..., 3] = self.pal[d.argmin(-1)], op * 255
        return r

    def over(self, a, out, ref, box, dy, dx):
        """box(x0, y0, x1, y1) 안에서 구4 그림이 걷는 그림과 같은 픽셀을 신4 걷는 그림으로."""
        o, n = shift(self.old[ref], dy, dx), shift(self.new[ref], dy, dx)
        x0, y0, x1, y1 = box
        s = np.s_[y0:y1, x0:x1]
        empty = (a[s][..., 3] == 0) & (o[s][..., 3] == 0)
        same = (a[s] == o[s]).all(-1) | empty
        out[s][same] = n[s][same]
        lone = (count(out[..., 3] > 0, 1)[s] <= 2) & empty
        out[s][lone] = 0

    def cape(self, a, out, y0, y1, dy, dx=0):
        """미첼의 푸른 망토: 신4 왼쪽 모습의 주름을 구4 망토 모양 안에 채움."""
        n = shift(self.new['M', 0], dy, dx)
        c = n[..., :3].astype(int)
        blue = is_(a, BLUE) | is_(a, SLATE)
        m = (blue | is_(a, BLACK) & (count(blue, 1) >= 4)) & (n[..., 3] == 255) & (c[..., 2] > c[..., 0] + 10)
        m[:y0] = m[y1:] = False
        out[m] = n[m]

    def wind(self, a, out, f):
        """날리는 머리: 구4 의 모양과 결에 신4 미첼의 머리 색 단계를 입히고, 머리띠는 신4 왼쪽 모습에서 옮김."""
        x0, x1, y0, left, low_l, low_r = WIND[f]
        n = self.new['M', 0]
        red = is_(a, RED) | is_(a, ORANGE)
        top, bot = {}, {}
        for x in range(x0, x1):
            y = y0 + int(np.argmax(red[y0:y0 + 7, x]))
            top[x] = y
            while red[y, x] and y < top[x] + 4:
                y += 1
            bot[x] = y
        hair = is_(a, BLACK) | is_(a, BROWN) | is_(a, TAN) | is_(a, SKIN)
        up, down = np.zeros_like(hair), np.zeros_like(hair)
        for x in range(left, 32):
            t = top.get(x, low_l if x < x0 else top[x1 - 1] + 1)
            up[16:t, x] = hair[16:t, x]
            if x >= x1 - 4:
                b = bot.get(x, t)
                down[b:low_r, x] = hair[b:low_r, x]
        # 결: 구4 의 명암 단계를 가장 비슷한 이웃 쪽(결 방향)으로만 섞음
        m = up | down
        tone = np.zeros(m.shape)
        for c, t in HAIR_TONE.items():
            tone[is_(a, c)] = t
        solid = np.pad(a[..., 3] > 0, 1)
        edge = ~(solid[:-2, 1:-1] & solid[2:, 1:-1] & solid[1:-1, :-2] & solid[1:-1, 2:])
        for y, x in zip(*np.nonzero(m)):
            if edge[y, x]:
                v = 1.4 if y < 24 else .6
            else:
                best = None
                for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
                    ns = [tone[q] if x + dx < 32 and m[q] else tone[y, x] for q in ((y + dy, (x + dx) % 32), (y - dy, x - dx))]
                    d = sum(abs(t - tone[y, x]) for t in ns)
                    if best is None or d < best[0]:
                        best = d, (3 * tone[y, x] + sum(ns)) / 5
                v = best[1]
            i = min(int(v), len(HAIR_RAMP) - 2)
            out[y, x, :3] = np.round(HAIR_RAMP[i] + (HAIR_RAMP[i + 1] - HAIR_RAMP[i]) * (v - i))
        for x in top:
            u = (x - x0) / (x1 - x0)
            for y in range(top[x], bot[x]):
                v = (y - top[x]) / max(bot[x] - top[x], 1)
                out[y, x, :3] = n[29 + int(v * 3), 11 + int(u * 14), :3]
            if is_(a, BROWN)[bot[x], x]:
                out[bot[x], x, :3] = CLOTH_SHADE

    def head(self, out, ref, dy, dx, y1):
        """신4 미첼의 머리(망토 색을 뺀 y1 줄까지)를 얹음."""
        n = shift(self.new[ref], dy, dx)
        c = n[..., :3].astype(int)
        m = (n[..., 3] > 0) & ~((c[..., 2] > c[..., 0] + 15) & (np.arange(64)[:, None] > 38 + dy))
        m[y1:] = False
        out[m] = n[m]

    def hat(self, f, w, h):
        """신4 병사의 투구만 w x h 로."""
        n = self.new['S', f][16:33].copy()
        ys, xs = np.nonzero(n[..., 3] > 0)
        n = n[ys.min():15 + ys.min(), xs.min():xs.max() + 1]
        rim = n[13:]
        rim[(rim[..., :3].max(-1) < 70) | (rim[..., 0] > rim[..., 2])] = 0      # 테두리 밑의 얼굴과 옷
        im = Image.fromarray(n, 'RGBA')
        rgb = np.array(im.resize((w, h), Image.BILINEAR if (w, h) != im.size else Image.NEAREST))
        rgb[..., 3] = np.array(im.resize((w, h), Image.NEAREST))[..., 3]
        return rgb

    def frame(self, sheet, f, a):
        if sheet == 'G#150' and f in (3, 5, 7):
            out = self.recolor(a, hair=(35, 38, 36)[(f - 3) // 2], collar=f < 7)
            self.wind(a, out, f)
        else:
            out = self.recolor(a, collar=sheet == 'G#150' and f < 5, cloth=0 if f in (4, 6, 8) else 38)
        full = (0, 16, 32, 64)
        if sheet == 'G#151':
            if f == 0:
                self.over(a, out, ('M', 0), full, -1, 0)
            elif f == 3:
                self.over(a, out, ('M', 0), (0, 16, 32, 46), -1, -2)
                self.over(a, out, ('M', 0), (0, 46, 32, 64), -1, 0)
        elif f == 0:                                        # 투구를 잡아 내림
            self.over(a, out, ('S', 6), full, -1, 0)
            hat = self.hat(6, 32, 22)
            m = hat[..., 3] > 0
            keep = is_(a, SKIN) | is_(a, TAN) & (np.arange(64)[:, None] > 33)
            m &= ~keep[16:38]
            out[16:38][m] = hat[m]
        elif f == 1:                                        # 투구를 벗은 얼굴
            self.over(a, out, ('S', 6), (0, 32, 32, 64), -1, 0)
            self.head(out, ('M', 6), -1, 0, 41)
        elif f == 3:                                        # 병사 옷을 잡아 헤침
            face = shift(self.new['M', 6], -1, 0)
            m = is_(a, SKIN) | is_(a, TAN) | is_(a, WHITE) | is_(a, SLATE) | is_(a, BLUE) | is_(a, GREEN)
            m[:34] = m[40:] = m[:, :11] = m[:, 20:] = False
            out[m] = face[m]
        elif f in (5, 7):                                   # 옷을 끌어 벗음
            eye = is_(a, SLATE) & (count(is_(a, SKIN) | is_(a, WHITE), 1) > 0)
            eye[36:] = False
            out[eye, :3] = EYE
            iris = is_(a, BLUE) & (count(eye, 1) > 0)
            iris[36:] = False
            out[iris, :3] = IRIS
            self.cape(a, out, 46, 64, -1)
            if f == 7:
                self.cape(a, out, 36, 46, -2)
        elif f == 9:                                        # 등을 돌림
            self.over(a, out, ('M', 2), (0, 16, 29, 64), -1, 0)
            self.over(a, out, ('M', 2), (29, 47, 32, 64), -1, 0)
        elif f == 11:                                       # 오른쪽을 보고 선 자세
            self.over(a, out, ('M', 4), (0, 16, 32, 37), -1, 0)
            self.over(a, out, ('M', 4), (0, 37, 24, 64), -1, 0)
        elif f == 13:                                       # 눈을 감고 섬
            out = shift(self.new['M', 6], -1, 0)
            out[33:40, 11:21] = self.shut[40:47, 11:21]
        elif f in (14, 15):                                 # 날아가는 투구
            ys, xs = np.nonzero(a[..., 3])
            y, x, y1, x1 = ys.min(), xs.min(), ys.max() + 1, xs.max() + 1
            out[:] = 0
            out[y:y1, x:x1] = self.hat(2 if f == 14 else 6, x1 - x, y1 - y)
        return out


def write(out, chips_of, old_chips, old_rec, res4):
    """모델들을 out 에 쓰고 [(이름, [구4 시트])]."""
    p, done = Painter(chips_of, old_chips, old_rec, res4), []
    for name, sheet, table, frames in SHEETS:
        tiles, tab = old_chips(sheet), old_rec(table)
        im = np.zeros(((len(tiles) + 15) // 16 * 16, 256, 4), np.uint8)
        for f in frames:
            new = p.frame(sheet, f, picture(tiles, tab, f))
            for k, b in enumerate(tab[f * 8:f * 8 + 8]):
                if b:
                    y, x, i = (3 - k % 4) * 16, k // 4 * 16, b - 1
                    t = new[y:y + 16, x:x + 16]
                    im[i // 16 * 16:i // 16 * 16 + 16, i % 16 * 16:i % 16 * 16 + 16] = t
        Image.fromarray(im, 'RGBA').save(os.path.join(out, name + '.png'))
        open(os.path.join(out, name + '.frames'), 'w', newline='\n').close()
        done.append((name, [sheet]))
    return done
