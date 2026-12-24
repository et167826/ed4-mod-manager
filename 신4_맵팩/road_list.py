"""신4 길 목록 페이지(길_목록.html)와 필드 그림을 만든다.

    python -X utf8 road_list.py <구4 폴더> <신4 LIB> <맵팩 폴더> <출력 폴더> [--new]

길마다 신4 배치 그림, 구4 필드(방 장면은 방을 이어 붙인 전체 길), 맵팩에 들어간 새 그림을 한 페이지에서 본다.
만들었는지는 맵팩의 made 줄로 안다(지하수로는 배치가 구4 그대로라 made 줄이 없어 scene 줄로). 맵팩에 없는 장면이라도 그림/plan_<장면>.webp 가 있으면 시안으로 보인다. --new = 이미 있는 신4·구4 그림은 그대로 두고 새로 만든 그림과 페이지만 고친다.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

import make_map_pack as M
import sewer_scenes

W, H = 128, 80
C58, C98, C68, C08 = (58, 154), (398, 399), (268, 155), (308, 309)
# (이름, 원문, 종류, {배치: (타일셋, 합성표)}, [구4 장면], 덧붙임)
ROADS = [
    ('울트 마을 밖', 'ウルトの外れ', '산길', {225: (59, 156)}, ['J#43'], ''),
    ('노토스숲', 'ノトスの森', '숲', {274: (60, 157), 418: (60, 157)}, ['J#48'], ''),
    ('시프가도', 'シープ街道', '큰길', {229: C98, 230: C98, 458: C98}, ['J#44'], ''),
    ('쥬얼로드', 'ジュエルロード', '산길', {288: (395, 156), 417: (395, 156)}, ['J#51', 'J#57'], '구4 이름은 리토스도로'),
    ('치브리가도', 'チブリ街道', '큰길', {315: C08, 316: C08, 421: C08}, ['J#45'], '구4 이름은 치브리산길'),
    ('지지키산길', 'ジジキ山道', '산길', {286: (488, 156), 407: (488, 156)}, ['J#50', 'J#58', 'J#59'], 'J#59 는 동굴 입구'),
    ('프레아우드', 'フレアウッド', '숲', {275: (498, 157), 419: (498, 157)}, ['J#46'], ''),
    ('왕도가도 필딘–보른', '王都街道', '큰길', {231: C98, 236: C98, 237: C98}, ['J#47'], ''),
    ('왕도가도 보른–보레아스다리', '王都街道', '큰길', {238: C98, 241: C98}, ['J#62'], ''),
    ('왕도가도 보레아스다리–뉴보른', '王都街道', '큰길', {245: C98}, ['J#65'], ''),
    ('성녀의 길', '聖女の道', '큰길', {269: C58}, ['J#67'], '구4 이름은 베네키아도로'),
    ('알테가도', 'アルテ街道', '큰길', {276: C68, 277: C68, 278: C68, 279: C68}, ['J#66'], '구4 의 뉴보른–기아'),
    ('나무 정령의 숲', '木霊の森', '숲', {270: (499, 157), 271: (499, 157), 272: (499, 157), 273: (499, 157)}, ['J#69', 'J#96'],
     '구4 이름은 산포도숲, J#96 은 왕도도로에서 숲으로 가는 앞길'),
    ('골다산길', 'ゴルダ山道', '산길', {293: (487, 156)}, ['J#71', 'J#94', 'J#95'], 'J#95 는 동굴 입구'),
    ('대계곡', '大峡谷', '산길', {299: (59, 156), 298: (495, 156)}, ['J#72', 'J#93'], '본길 J#72 = 배치 299, 굴 앞 J#93 = 배치 298'),
    ('수행자의 길', '行者の道', '산길', {300: (493, 494), 411: (493, 494)}, ['J#76'], '구4 이름은 가든힐산길'),
    ('소피아스가도', 'ソフィアス街道', '큰길', {303: C58}, ['J#117', 'J#121'], '구4 의 마법대학교 쪽 왕도도로'),
    ('아놀가도 앞쪽', 'アノール街道', '큰길', {280: C68, 281: C68}, ['J#113'], '구4 의 기아–코르나–티아다리'),
    ('아놀가도 뒤쪽', 'アノール街道', '큰길', {282: C58, 283: C58}, ['J#131'], '구4 의 티아다리–바로아'),
    ('성도가도', '聖都街道', '큰길', {284: C58, 285: C58}, ['J#144'], '구4 의 신도의 길(세타–발크드)'),
    ('이코느가도', 'イコーヌ街道', '큰길', {318: C08, 420: C08}, ['J#143'], ''),
    ('프레곤산길', 'プレゴン山道', '산길', {311: (473, 156)}, ['J#172', 'J#184', 'J#183'], '구4 이름은 프레오프산길, J#183 은 동굴 입구'),
    ('키트 샛길', 'キト間道', '산길', {310: (472, 156), 416: (472, 156)}, ['J#168', 'J#171', 'J#187'], 'J#168 텔초중간로, J#171·J#187 키트산길'),
    ('타루가가도', 'タルーガ街道', '큰길', {294: C68, 295: C68, 296: C68, 297: C68}, ['J#169'], ''),
    ('디오스 참배길', 'ディオス参道', '산길', {392: (505, 156), 424: (393, 394), 425: (393, 394)}, ['J#175'],
     '구4 이름은 성자의 길. 배치 424·425 는 땅이 갈라진 사건 뒤의 모습'),
    ('석별의 길', '惜別の道', '큰길', {312: (330, 331), 313: (330, 331)}, ['J#196'], ''),
    ('톨카스 폐도', 'トルカス廃道', '산길', {292: (486, 156), 410: (486, 156)}, ['J#64', 'J#87', 'J#88'], '구4 이름은 톨카스숲, J#88 은 동굴 입구'),
    ('아이톤산길', 'アイトン山道', '산길', {314: (465, 156)}, ['J#170', 'J#186', 'J#185'], 'J#185 는 동굴 입구'),
    ('코르나산길', 'コルナ山道', '산길', {301: (489, 156), 302: (489, 156)}, ['J#113'], '구4 의 왕도도로 가운데 티아다리 갈림길 북쪽'),
    ('설원길', '雪原道', '산길', {492: (490, 491)}, ['J#113'], '구4 의 왕도도로 가운데 코르나 앞'),
    ('부호의 길', '富豪の道', '산길', {304: (461, 156)}, ['J#116', 'J#123'], '구4 이름은 실버산길. 바로아 왕도도로에서 은광산으로 가는 길, J#123 은 앞길'),
    ('성도가도 (다른 그림)', '聖都街道', '큰길', {172: (53, 148)}, [], '구4 J#144 의 일부인지, 평소의 길인지 확인 필요'),
    ('지하수로', '下水道', '지하', {319: (63, 160)}, ['J#61', 'J#55', 'J#195', 'J#180'], 'J#61·J#55 필딘, J#195·J#180 발크드'),
]
# 방 장면이 아닌 곳의 구역(맵 칸 x, y, 너비, 높이. 너비·높이를 안 적으면 32칸)
AREA = {'J#57': (32, 32), 'J#58': (0, 0), 'J#59': (96, 0), 'J#87': (96, 0), 'J#88': (96, 0), 'J#93': (32, 0), 'J#94': (32, 32), 'J#95': (96, 0),
        'J#96': (32, 32), 'J#121': (32, 32), 'J#123': (96, 0), 'J#183': (64, 0), 'J#184': (32, 32), 'J#185': (96, 0), 'J#186': (32, 0), 'J#187': (0, 32),
        'J#61': (0, 0, 64, 16), 'J#195': (0, 0, 64, 16)}


def over(d, t):
    a = t[..., 3:4] / 255.
    d[:] = d * (1 - a) + t[..., :3] * a


def merge(q, tiles, ts, clear):
    """합성 칸: 밑 층부터 겹치되, clear 에 있는 타일은 제 표시 픽셀에서 밑 층(물가선 밑의 물 따위)을 지워 바닥이 보이게 한다."""
    tiles = [i for i in tiles if 0 < i < len(ts)]
    gone = np.zeros((16, 16), bool)
    shown = []
    for i in reversed(tiles):
        if i in clear:
            gone |= clear[i]
        t = ts[i].copy()
        t[..., 3][gone] = 0
        shown.append(t)
    for t in reversed(shown):
        over(q, t)


def canvas():
    return np.zeros((H * 16, W * 16, 3))


def cells(im):
    for y in range(H):
        for x in range(W):
            yield y, x, im[y * 16:y * 16 + 16, x * 16:x * 16 + 16]


def new_layout(N, lay, tiles, comp):
    b, ts, cp = N.layout(lay), N.tiles(tiles), N.comp(comp)
    cl = M.tile_clear(N, tiles)
    clear = {k: cl[k] for k in np.nonzero(cl.any((1, 2)))[0].tolist()}
    _, v, c = M.new_cells(b)
    top, floor = b[..., 6] | b[..., 7] << 8, b[..., 8] | b[..., 9] << 8

    def draw(q, k, many):
        if k == 0xffff:
            return
        merge(q, cp[k, :14] if many and k < len(cp) else [] if many else [k], ts, clear if many else {})
    im = canvas()
    for y, x, q in cells(im):
        draw(q, int(floor[y, x]), False)
        draw(q, int(v[y, x]), bool(c[y, x]))
        draw(q, int(top[y, x]), bool(b[y, x, 2] & 4))
    return im


def old_map(O, wd):
    cp, ts = np.frombuffer(O.rec(wd[3])[:8192], np.uint8).reshape(512, 16), M.old_tiles_rgba(O.rec(wd[2]))
    _, _, v, c, e = M.old_cells(O.rec(wd[0]))
    im = canvas()
    for y, x, q in cells(im):
        if not e[y, x]:
            for i in ([k for k in cp[v[y, x], :14] if k] if c[y, x] else [v[y, x]]):
                over(q, ts[i])
    return im


def flowing(pack, deco):
    """장식 deco 를 쓰는 장면의 물 텍스처(64×64). 물이 흐르지 않는 장면은 None."""
    with open(os.path.join(pack, 'maps.tsv'), encoding='utf-8') as f:
        rows = [line.rstrip('\r\n').split('\t') for line in f]
    names = {w[1] for w in rows if w[0] == 'scene' and w[4] == deco or w[0] == 'room' and w[4] == deco}
    for w in rows:
        if w[0] == 'water' and w[1] in names and w[2] == '0':
            return np.asarray(Image.open(os.path.join(pack, 'water', w[11] + '.png')).convert('RGB')).astype(float)
    return None


def pack_map(pack, tiles, comp, deco, old):
    """맵팩 장식 파일로 그린 맵(구4 그림을 두는 칸은 old)."""
    p = np.asarray(Image.open(os.path.join(pack, 'tiles', 't%03d.png' % tiles)).convert('RGBA')).astype(float)
    ts = p.reshape(p.shape[0] // 16, 16, p.shape[1] // 16, 16, 4).swapaxes(1, 2).reshape(-1, 16, 16, 4)
    with open(os.path.join(pack, 'comp', 'c%03d.txt' % comp), encoding='ascii') as f:
        cp = [[int(k, 16) for k in line.split()] for line in f]
    clear = {}
    mask = os.path.join(pack, 'tiles', 't%03d.mask' % tiles)
    if os.path.exists(mask):
        with open(mask, encoding='ascii') as f:
            for line in f:
                i, bits = line.split()
                clear[int(i, 16)] = np.unpackbits(np.frombuffer(bytes.fromhex(bits), np.uint8)).reshape(16, 16) > 0
    # 지하수로의 물: 타일의 불투명도만큼 어둡게 한 물 텍스처
    water = None
    if tiles == sewer_scenes.SHEET:
        water = np.asarray(Image.open(os.path.join(pack, 'water', '%d_0.png' % sewer_scenes.LAYOUT)).convert('RGB')).astype(float)
    # 흐르는 물: 엔진처럼 본 그림이 물 타일인 칸의 반투명한 픽셀 밑에 바닥 대신 물 텍스처를 둔다. 합성이 비워 둔 픽셀(물가선 밑)은 바닥
    flow, wet = flowing(pack, deco) if water is None else None, set()
    if flow is not None:
        with open(os.path.join(pack, 'tiles', 't%03d.flags' % tiles), encoding='ascii') as f:
            wet = {int(i, 16) for i, bits in (line.split() for line in f) if int(bits, 16) & 6}
    d = np.fromfile(os.path.join(pack, 'deco', deco + '.bin'), '<u2').reshape(H, W, 5).astype(int)
    im = canvas()
    for y, x, q in cells(im):
        _, floor, main, top, _ = d[y, x]
        if main == 0xfffd:
            q[:] = old[y * 16:y * 16 + 16, x * 16:x * 16 + 16]
            continue
        if water is not None and main < 0xfffd:
            q[:] = water[y % 4 * 16:y % 4 * 16 + 16, x % 4 * 16:x % 4 * 16 + 16]
            floor = 0xffff
        for k in (floor, main, top):
            if k == main and k < 0xfffd and wet:
                own = [i for i in cp[k & 0x7fff] if i] if k & 0x8000 and k & 0x7fff < len(cp) else [] if k & 0x8000 else [k]
                if wet & set(own):
                    seen = np.zeros((16, 16, 3))
                    merge(seen, own, np.where(np.arange(4) == 3, ts, 255.), clear if k & 0x8000 else {})
                    at = seen[..., 0] > 0
                    q[at] = flow[y % 4 * 16:y % 4 * 16 + 16, x % 4 * 16:x % 4 * 16 + 16][at]
            if k < 0xfffd:
                merge(q, cp[k & 0x7fff] if k & 0x8000 and k & 0x7fff < len(cp) else [] if k & 0x8000 else [k], ts, clear if k & 0x8000 else {})
    return im


def field(O, name, wd, screen):
    """장면 전체: 방 장면은 방을 지도 자리대로 이어 붙인다. screen(방) = 그 방이 쓰는 맵 그림."""
    if name in AREA:
        x, y, w, h = (AREA[name] + (32, 32))[:4]
        return screen(None)[y * 16:(y + h) * 16, x * 16:(x + w) * 16]
    t = O.rec(wd[1])
    rooms = {(i % 16, i // 16): t[i * 10] & 31 for i in range(256) if not t[i * 10] & 0x80}
    x0, y0 = min(x for x, _ in rooms), min(y for _, y in rooms)
    im = np.zeros(((max(y for _, y in rooms) - y0 + 1) * 256, (max(x for x, _ in rooms) - x0 + 1) * 512, 3))
    for (rx, ry), q in rooms.items():
        sx, sy = (q & 3) * 512, (q >> 2) * 256
        im[(ry - y0) * 256:(ry - y0 + 1) * 256, (rx - x0) * 512:(rx - x0 + 1) * 512] = screen((rx, ry))[sy:sy + 256, sx:sx + 512]
    return im


def words(O, name):
    return np.frombuffer(O.rec('ABCDEFGHIJ'.index(name[0]) << 12 | int(name[2:]))[:8], '<u2').tolist()


def save(im, path):
    Image.fromarray(im.clip(0, 255).astype(np.uint8)).save(path, lossless=True, method=2)


def pack_lines(pack):
    """{장면: (타일셋, 합성표, 장식, {방: 장식})} (made 줄이 있는 장면과, 구4 배치에 신4 타일을 입힌 지하수로)."""
    scene, room, made = {}, {}, set()
    with open(os.path.join(pack, 'maps.tsv'), encoding='utf-8') as f:
        for line in f:
            w = line.rstrip('\r\n').split('\t')
            if w[0] == 'scene':
                scene[w[1]] = (int(w[2]), int(w[3]), w[4])
            elif w[0] == 'room':
                room.setdefault(w[1], {})[int(w[2]), int(w[3])] = w[4]
            elif w[0] == 'made':
                made.add(w[1])
    return {s: scene[s] + (room.get(s, {}),) for s in made | set(sewer_scenes.SCENES) if s in scene}


def job(a):
    kind, old, new, pack, out, what, arg = a
    if kind == 'new4':
        save(new_layout(M.New(new), what, *arg), os.path.join(out, 'new4_%d.webp' % what))
        return
    O = M.Old(old)
    wd = words(O, what)
    base = old_map(O, wd)
    if kind == 'old4':
        save(field(O, what, wd, lambda r: base), os.path.join(out, 'old4_%s.webp' % what.replace('#', '_')))
        return
    tiles, comp, deco, rooms = arg
    done = {}

    def screen(r):
        d = rooms.get(r, deco)
        if d not in done:
            done[d] = pack_map(pack, tiles, comp, d, base)
        return done[d]
    save(field(O, what, wd, screen), os.path.join(out, 'made_%s.webp' % what.replace('#', '_')))


def main(old, new, pack, out, *opt):
    pics = os.path.join(out, '그림')
    os.makedirs(pics, exist_ok=True)
    made = pack_lines(pack)
    jobs = []
    for _, _, _, lays, scenes, _ in ROADS:
        jobs += [('new4', old, new, pack, pics, k, v) for k, v in lays.items()]
        jobs += [('old4', old, new, pack, pics, s, None) for s in scenes]
        jobs += [('made', old, new, pack, pics, s, made[s]) for s in scenes if s in made]
    jobs = list({(j[0], j[5]): j for j in jobs}.values())       # 한 장면이 여러 길에 걸쳐도 한 번만 그린다
    if '--new' in opt:
        jobs = [j for j in jobs if j[0] == 'made' or not os.path.exists(os.path.join(pics, '%s_%s.webp' % (j[0], str(j[5]).replace('#', '_'))))]
    with ProcessPoolExecutor(6) as p:
        list(p.map(job, jobs))
    data = []
    for name, ja, kind, lays, scenes, note in ROADS:
        n = sum(s in made for s in scenes)
        plan = [s for s in scenes if s not in made and os.path.exists(os.path.join(pics, 'plan_%s.webp' % s.replace('#', '_')))]
        state = '시안' if plan and not n else '짝 불확실' if not scenes else '완료' if n == len(scenes) else '일부' if n else '남음'
        views = [['신4 배치 %d' % k, 'new4_%d' % k, 'new4'] for k in lays]
        for s in scenes:
            views.append(['구4 ' + s, 'old4_' + s.replace('#', '_'), 'old4'])
            if s in made:
                views.append([('신4 스킨 ' if s in sewer_scenes.SCENES else '새 그림 ') + s, 'made_' + s.replace('#', '_'), 'made'])
            elif s in plan:
                views.append(['시안 ' + s, 'plan_' + s.replace('#', '_'), 'made'])
        data.append(dict(name=name, ja=ja, kind=kind, state=state, note=note, scenes=scenes, tiles=sorted({v[0] for v in lays.values()}), views=views))
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'road_list.html'), encoding='utf-8') as f:
        page = f.read()
    with open(os.path.join(out, '길_목록.html'), 'w', encoding='utf-8') as f:
        f.write(page.replace('/*DATA*/[]', json.dumps(data, ensure_ascii=False).replace('</', '<\\/')))
    print('길 %d, 그림 %d' % (len(data), len(jobs)), {s: sum(d['state'] == s for d in data) for s in ('완료', '일부', '시안', '남음', '짝 불확실')})


if __name__ == '__main__':
    main(*sys.argv[1:])
