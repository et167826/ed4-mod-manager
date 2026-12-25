"""도쿠스 가시나무 광장(J#156)의 와크라: 신4 나무꾼(CHR#20) 몸에 구4 와크라의 팔·빗자루·머리의 잎을 얹은 모델.

신4 는 와크라를 다시 그리지 않고 구4 그림(CHR#193)을 그대로 두었다. 머리·두건·옷이 같은 나무꾼은 다시 그렸고
그림 자리도 같으므로 머리·다리·셔츠는 CHR#20 을 쓰고, 빗자루를 든 팔과 빗자루만 구4 시트에서 가져온다.
팔과 빗자루의 점무늬 음영은 CHR#20 살색 단계로 고른다. 잎은 구4 픽셀 그대로.
J#281 = 머리에 잎이 있는 시트, J#282 = 잎을 건넨 뒤의 시트. 둘 다 타일 48, 프레임마다 32x48 로 이어져 있다.
"""
import os
import numpy as np
from PIL import Image

CHR = 20
SHEETS = (('WAKURA', 'J#281'), ('WAKURA_NO_LEAF', 'J#282'))
# 방향(왼쪽·뒤·오른쪽·앞)마다 구4 그림을 가져올 칸 x0, y0, x1, y1 (짝수 프레임 기준, 홀수 프레임은 1픽셀 위)
BODY = {0: ((5, 22, 22, 37),), 2: ((0, 13, 5, 18), (2, 18, 9, 29), (24, 19, 32, 40)),
        4: ((7, 21, 22, 37), (17, 20, 30, 32)), 6: ((3, 17, 9, 31), (3, 25, 21, 37), (20, 17, 30, 31))}
BROOM = {0: (0, 31, 10, 44), 4: (23, 30, 30, 48), 6: (0, 34, 9, 48)}      # 신4 다리 위에 얹음
ARMS_OFF = (2, 6)                                                     # 신4 의 늘어뜨린 팔이 몸 밖으로 나오는 방향
SKIN = np.array([(98, 32, 0), (139, 65, 16), (172, 98, 49), (205, 139, 65), (238, 172, 98), (255, 205, 131),
                 (255, 230, 172)], np.float32)
OUTLINE = (32, 0, 0)
SCARF = (0, 65, 180)                    # 목 스카프: 구4 는 주황, 신4 나무꾼은 파랑


def strip(chips):
    im = np.zeros((48, 256, 4), np.uint8)
    for i in range(48):
        y, x = i // 16 * 16, i % 16 * 16
        im[y:y + 16, x:x + 16] = chips[i]
    return im


def is_shirt(a):
    r, g, b = (a[..., i].astype(int) for i in range(3))
    return (a[..., 3] > 0) & (g >= r - 10) & (g > b) & (b < 150)


def is_skin(a):
    """살과 빗자루: 갈색보다 밝은 주황·크림색."""
    r, g, b = (a[..., i].astype(int) for i in range(3))
    warm = (a[..., 3] > 0) & (r >= 160) & (g >= 90) & (r >= g) & (g > b)
    white = warm & (b > 200)                                          # 살의 빛나는 점. 옷깃의 흰 줄은 살과 덜 붙어 있음
    p = np.pad(warm & ~white, 1).astype(int)
    near = p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]
    return warm & (~white | (near >= 2))


def smooth(a):
    """점무늬 음영을 이웃한 살색 픽셀과 고르게 섞어 SKIN 단계로."""
    m = is_skin(a)
    c = np.pad(a[..., :3].astype(np.float32) * m[..., None], ((1, 1), (1, 1), (0, 0)))
    w = np.pad(m.astype(np.float32), 1)
    tot, n = np.zeros(m.shape + (3,), np.float32), np.zeros(m.shape, np.float32)
    for dy, dx, k in ((0, 0, 3), (-1, 0, 1), (1, 0, 1), (0, -1, 1), (0, 1, 1)):
        s = np.s_[1 + dy:c.shape[0] - 1 + dy, 1 + dx:c.shape[1] - 1 + dx]
        tot += c[s] * k
        n += w[s] * k
    avg = tot / np.maximum(n, 1)[..., None]
    near = SKIN[((avg[..., None, :] - SKIN) ** 2).sum(-1).argmin(-1)]
    out = a.copy()
    out[m, :3] = near[m].astype(np.uint8)
    return out


def frame(new, old, f):
    d, dy = f // 2 * 2, -(f % 2)
    im = new.copy()
    if d in ARMS_OFF:
        im[17:35, :8] = 0
        im[17:35, 25:] = 0
    src = smooth(old)
    src[(old[..., :3] == 0).all(-1) & (old[..., 3] > 0), :3] = OUTLINE
    r, g = old[..., 0].astype(int), old[..., 1].astype(int)
    src[(old[..., 3] > 0) & (r > 200) & (g < 100), :3] = SCARF
    for x0, y0, x1, y1 in BODY[d]:
        s = np.s_[y0 + dy:y1 + dy, x0:x1]
        shirt = is_shirt(old[s]) & is_shirt(new[s])
        im[s] = np.where(shirt[..., None], new[s], src[s])
    if d in BROOM:
        x0, y0, x1, y1 = BROOM[d]
        s = np.s_[y0 + dy:y1 if y1 == 48 else y1 + dy, x0:x1]
        m = src[s][..., 3] > 0
        im[s][m] = src[s][m]
    return im


def write(out, chips_of, old_chips):
    """모델을 out 에 쓰고 [(이름, [구4 시트])]. chips_of(번호) = CHR 칩, old_chips(시트) = 구4 타일 (n,16,16,4)."""
    new = strip(chips_of(CHR))
    leaf, bare = (strip(old_chips(s)) for _, s in SHEETS)
    done = []
    for (name, sheet), old in zip(SHEETS, (leaf, bare)):
        im = np.concatenate([frame(new[:, f * 32:f * 32 + 32], bare[:, f * 32:f * 32 + 32], f) for f in range(8)], 1)
        m = (old != bare).any(-1)
        im[m] = old[m]
        Image.fromarray(im, 'RGBA').save(os.path.join(out, name + '.png'))
        open(os.path.join(out, name + '.frames'), 'w', newline='\n').close()
        done.append((name, [sheet]))
    return done
