"""에류시온(봉인의 땅 G#66 의 구4 시트 G#153, 카테드랄 제단 F#0 의 F#76)을 신4 그림으로 바꾼 Lantern 팩 모델 둘.

팩에는 make_pack.py 가 write() 로 넣음.

ELYSION: 공중에서 돌다가 빛나고 돌아오는 칼. 구4 G#153(208칸, 프레임표 G#195) 의 프레임 0~3 은 비스듬한 칼 네 방향, 4~6 은 0 과 같은 방향의 칼이 파랑 → 하늘색 → 흰색으로 밝아지는
그림이다. 신4 의 같은 배치 CHR#229 는 구4 그림 그대로이고, 신4 가 그 장면(EV05101)에 쓰는 칼은 CHR#629(표 CHR#639)의 여덟 방향이다.
  0~3  CHR#629 의 같은 방향 프레임
  4~6  프레임 0 의 신4 칼에 구4 가 밝아지며 바꾼 색을 입힘: 신4 픽셀마다 구4 프레임 0 의 가까운 색들이 바뀐 색을 가까운 만큼 섞음
나머지 칸(알, 빛)은 구4 그림.
모델 파일: <이름>.png(칩 번호 = 구4 타일 번호 그대로) + 빈 <이름>.frames(구4 프레임표대로 그림).

ELYSION_ALTAR: 제단에 누운 칼. 구4 F#76(프레임표 F#106)은 칼을 왼쪽(날)·오른쪽(손잡이) 오브젝트 둘로 나누고, 반짝임이 훑는 프레임을
따로 둔다. 신4 짝 CHR#244 도 구4 그림 그대로라 CHR#629 의 칼끝이 왼쪽인 프레임을 둘로 나눠 쓰고, 구4 의 반짝임을 얹는다.
신4 칼이 구4 의 칩 한 줄보다 높아 <이름>.frames 에 프레임을 새로 적는다(뒤의 8칩 = 대신할 구4 프레임).
"""
import os
import struct
import numpy as np
from PIL import Image

NAME, SHEET = 'ELYSION', 'G#153'
SWORD, TABLE = 'CHR#629', 'CHR#639'
TURNS = (3, 1, 7, 5)             # 구4 프레임 0~3 과 같은 방향의 신4 프레임
GLOW = (4, 5, 6)
SPOT = (slice(16, 48), slice(16, 48))     # 64x64 프레임 안에서 구4 칼 그림의 32x32 자리
ALTAR, ALTAR_SHEET, ALTAR_TABLE = 'ELYSION_ALTAR', 'F#76', 'F#106'
LYING, DOWN = 6, 10              # CHR#639 의 프레임, 구4 칼의 날밑 보석에 맞춰 내리는 픽셀
HALF = (0, 1, 0, 0, 0, 1, 1, 1)  # 구4 프레임 0~7 이 칼의 왼쪽(0)인지 오른쪽(1)인지. 0·1 은 반짝임 없는 칼


def cells(f):
    """구4 프레임 f 의 칼 32x32 → 타일 번호 [[위 왼쪽, 위 오른쪽], [아래 왼쪽, 아래 오른쪽]]."""
    return (2 * f, 2 * f + 1), (16 + 2 * f, 17 + 2 * f)


def new_frame(chips, table, f):
    im = np.zeros((64, 64, 4), np.uint8)
    for k, v in enumerate(struct.unpack_from('<16H', table, f * 32)):
        if v < len(chips):
            y, x = (3 - k % 4) * 16, k // 4 * 16
            im[y:y + 16, x:x + 16] = chips[v]
    return im


def old_sword(old, f):
    return np.vstack([np.hstack([old[t] for t in row]) for row in cells(f)])


def glow(sword, dark, lit):
    """sword 의 색을 dark → lit 의 색 변화대로."""
    both = (dark[..., 3] > 0) & (lit[..., 3] > 0)
    src = dark[both][:, :3].astype(float)
    dst = lit[both][:, :3].astype(float)
    keys = np.unique(src, axis=0)
    turned = np.array([dst[(src == k).all(1)].mean(0) for k in keys])
    out, on = sword.copy(), sword[..., 3] > 0
    far = ((sword[on][:, None, :3].astype(float) - keys[None]) ** 2).sum(-1)
    w = 1 / (far + 60) ** 2
    out[on, :3] = np.rint((w[..., None] * turned[None]).sum(1) / w.sum(1, keepdims=True))
    return out


def altar(out, chips, table, old, old_table):
    sword = np.zeros((64, 64, 4), np.uint8)
    sword[DOWN:] = new_frame(chips, table, LYING)[:-DOWN]
    tabs = [old_table[k * 8:k * 8 + 8] for k in range(len(HALF))]
    was = []
    for tab in tabs:
        im = np.zeros((64, 32, 4), np.uint8)
        for i, v in enumerate(tab):
            if v:
                y, x = (3 - i % 4) * 16, i // 4 * 16
                im[y:y + 16, x:x + 16] = old[v - 1]
        was.append(im)
    tiles, lines = [], []
    for k, half in enumerate(HALF):
        im = sword[:, half * 32:half * 32 + 32].copy()
        shine = (was[k] != was[half]).any(-1) & (was[k][..., 3] > 0)
        if shine.any():                  # 구4 날의 흰 픽셀과 겹쳐 안 바뀐 반짝임 가운데도
            y, x = np.where(shine)
            box = np.zeros_like(shine)
            box[y.min():y.max() + 1, x.min():x.max() + 1] = True
            shine |= box & (was[k][..., :3].min(-1) > 200) & (was[k][..., 3] > 0)
        im[shine] = was[k][shine]
        cols = [0xffff] * 16
        for i in range(8):
            y, x = (3 - i % 4) * 16, i // 4 * 16
            chip = im[y:y + 16, x:x + 16]
            if chip[..., 3].any():
                cols[4 + i] = len(tiles)
                tiles.append(chip)
        lines.append(' '.join('%04x' % v for v in cols + [v - 1 & 0xffff for v in tabs[k]]))
    save_chips(os.path.join(out, ALTAR + '.png'), tiles)
    with open(os.path.join(out, ALTAR + '.frames'), 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def save_chips(path, chips):
    sheet = Image.new('RGBA', (256, 16 * ((len(chips) + 15) // 16)))
    for t, chip in enumerate(chips):
        sheet.paste(Image.fromarray(chip, 'RGBA'), (t % 16 * 16, t // 16 * 16))
    sheet.save(path)


def write(out, chips_of, old_np, old_rec, res4):
    """모델을 out 에 쓰고 [(이름, 시트들)]를 돌려줌. chips_of(태그) = 신4 칩, old_np(태그) = 구4 칩 (n,16,16,4)."""
    old = old_np(SHEET)
    chips, table = chips_of(SWORD), res4(TABLE)
    swords = {f: new_frame(chips, table, n)[SPOT] for f, n in enumerate(TURNS)}
    for f in GLOW:
        swords[f] = glow(swords[0], old_sword(old, 0), old_sword(old, f))
    new = old.copy()
    for f, im in swords.items():
        for r, row in enumerate(cells(f)):
            for c, t in enumerate(row):
                new[t] = im[r * 16:r * 16 + 16, c * 16:c * 16 + 16]
    save_chips(os.path.join(out, NAME + '.png'), new)
    open(os.path.join(out, NAME + '.frames'), 'w').close()
    altar(out, chips, table, old_np(ALTAR_SHEET), old_rec(ALTAR_TABLE))
    return [(NAME, (SHEET,)), (ALTAR, (ALTAR_SHEET,))]
