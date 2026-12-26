"""신4 동굴의 물웅덩이. cave_scenes.build 가 만든 장식 파일 위에 그린다(동굴 타일셋 다섯 곳은 번호가 같아 어느 동굴에서나 쓸 수 있다).

쓰는 차례:
  1. 웅덩이마다 Pond(왼쪽 위 x, y, 그림) 을 적는다. 그림의 '~' = 물, '.' = 물가 땅(막힌 칸이어야 하는 자리), ' ' = 상관없음.
     물가의 가는 선만 걸치는 양옆 땅은 갈 수 있는 칸이어도 되므로 적지 않아도 된다.
  2. cave_scenes.Plan(things=[...] + marks(ponds), open=opens(ponds)) 로 화면을 짓는다. open 은 그 자리에 벽이 들어서지 않게 하고,
     marks 는 물·물가 자리에 표시 타일을 놓아 돌·종유석이 들어가지 않게 한다.
  3. build 뒤에 draw(...) 가 장식 파일의 표시를 물과 물가 타일로 바꾸고, water(...) 가 물 흐름 줄과 원본 그림을 만든다.

타일 규칙은 신4 배치 291·401·402 가 이웃 칸에 따라 쓰는 번호 그대로다.
  북쪽 물가  36 → 26 → a1 → b1       물이 땅보다 한 단 낮아 짧은 앞면이 물에 잠긴다
  남쪽 물가  물 + 56(양 끝 45·47)      땅 칸의 윗변에 물이 걸치고, 합성 칸의 마스크가 물가 밑의 물을 지운다
  양옆       55·57, 꺾이는 곳 83·84·93·94
  벽 밑      앞면 넷째 줄 81 → 91 → a1  벽 밑동이 물에 잠긴다
  벽 테두리  물 + 10·11·12            남쪽 어둠의 테두리 뒤로 물이 이어진다. 남쪽 물가와 맞닿는 끝은 물 + 45 + 10, 물 + 47 + 12
"""
import os

import numpy as np
from PIL import Image

import cave_scenes as CS
from road_scenes import FLAT, H, KEEP_OLD, NONE, W, shift

C = 0x8000
WET, SHORE = 0xc8, 0xc9                 # 표시 타일(위 타일로는 쓰이지 않는 번호)
WATER = 0xb1
# 물에 잠긴 벽 밑동: 앞면의 열(0 왼끝, 1 가운데, 2 오른끝, 3 오른쪽이 나온 안쪽 모서리, 4 주름) → 넷째 줄과 그 밑 두 줄
FOOT = {0: (0x92, 0xa2, 0xb2), 1: (0x81, 0x91, 0xa1), 2: (0x90, 0xa0, 0xb0), 3: (0x80, 0x82, 0xa1), 4: (0xaa, 0xba, 0xb0)}
FEET = {**{C | (0x60 + i): i for i in FOOT}, C | 0x5c: 0, C | 0x5d: 1, C | 0x5e: 2}
DRY = {1, *CS.SHADE, 0x3f}        # 물을 그려도 되는 빈 바닥(그늘 포함)


class Pond:
    def __init__(s, x, y, *rows):
        s.wet = {(x + i, y + j) for j, r in enumerate(rows) for i, c in enumerate(r) if c == '~'}
        s.shore = {(x + i, y + j) for j, r in enumerate(rows) for i, c in enumerate(r) if c == '.'}


def marks(ponds):
    out = []
    for p in ponds:
        x, y = min(p.wet, key=lambda c: (c[1], c[0]))
        out.append(({(i - x, j - y): k for cells, k in ((p.wet, WET), (p.shore, SHORE)) for i, j in cells}, x, y))
    return out


def opens(ponds):
    return [c for p in ponds for c in sorted(p.wet | p.shore)]


def comp_index(comp):
    """{겹친 타일들: 합성 번호}."""
    out = {}
    for i, row in enumerate(comp):
        out.setdefault(tuple(int(v) for v in row[:14] if v), i)
    return out


def flood(main, top, depth, comp):
    """화면 하나(갈 수 있는 칸 판정이 끝난 배열)의 표시를 물로 바꾼다. 배열을 제자리에서 고친다."""
    find = comp_index(comp)
    layers = [tuple(int(v) for v in row[:14] if v) for row in comp]
    wet, shore = top == WET, top == SHORE
    if not wet.any():
        return
    mark = wet | shore
    assert (depth[mark] == FLAT).all(), ('갈 수 있는 칸에 물', [(int(x), int(y)) for y, x in zip(*np.nonzero(mark & (depth != FLAT)))])
    odd = mark & ~np.isin(main, list(DRY))
    assert not odd.any(), ('벽이나 턱과 겹침', [(int(x), int(y), hex(int(main[y, x]))) for y, x in zip(*np.nonzero(odd))])
    top[mark] = NONE
    wall = main >= C
    land = ~wet
    n, e, s, w = (shift(land, *d) for d in ((0, -1), (1, 0), (0, 1), (-1, 0)))
    nw, ne, se, sw = (shift(land, *d) for d in ((-1, -1), (1, -1), (1, 1), (-1, 1)))

    def below(x, y, *ks):
        """(x, y) 부터 아래로 물 칸이 이어지는 동안 놓는다."""
        for k in ks:
            if y >= H or not water[y, x]:
                return
            pic[y, x] = k
            y += 1
    # 남쪽 물가의 칸에도 물이 비치므로 함께 채운다
    edge = land & ~wall & ~n
    water = wet | edge
    pic = np.where(water, WATER, 0)
    for y, x in zip(*np.nonzero(land & ~s)):
        if wall[y, x]:
            i = FEET.get(int(main[y, x]))
            if i is not None:
                main[y, x] = FOOT[i][0]
                below(x, y + 1, *FOOT[i][1:])
        elif not w[y, x]:
            below(x, y + 1, 0x37, 0xb2)
        elif not e[y, x]:
            below(x, y + 1, 0x35, 0xb0)
        else:
            below(x, y + 1, 0x26, 0xa1)
    main[wet] = pic[wet]

    def line(y, x, k):
        """땅 위에 얹히는 선."""
        if main[y, x] in (1, NONE):
            main[y, x] = k
        elif top[y, x] == NONE:
            top[y, x] = k
        else:
            assert top[y, x] == k, ('물가 선이 물건과 겹침', x, y)
    right = shift(wall, 1, 0)
    for y, x in zip(*np.nonzero(land & ~wall)):
        if not s[y, x]:
            assert shore[y, x] and n[y, x], ('북쪽 물가가 막힌 칸이 아니거나 한 줄', x, y)
            main[y, x] = 0x27 if not w[y, x] else 0x25 if not e[y, x] else 0x36
        elif not n[y, x]:
            assert shore[y, x], ('남쪽 물가가 막힌 칸이 아님', x, y)
            lip = (0x59 if right[y, x] else 0x47) if not w[y, x] else 0x45 if not e[y, x] else 0x56
            main[y, x] = C | find.get((int(pic[y, x]), lip), find.get((WATER, lip), 0))
            assert main[y, x] != C, ('합성 칸이 없음', hex(int(pic[y, x])), hex(lip))
            foot = int(main[y, x + 1]) & 0x7fff
            if lip == 0x59 and (0x94,) + layers[foot][1:] in find:
                main[y, x + 1] = C | find[(0x94,) + layers[foot][1:]]
        else:
            for k, no in ((0x57, ~w), (0x55, ~e)):
                if no[y, x]:
                    line(y, x, k)
        for k, on in ((0x84, s & w & ~sw), (0x83, s & e & ~se), (0x94, n & w & ~nw), (0x93, n & e & ~ne)):
            if on[y, x]:
                line(y, x, k)
    # 물 옆의 테두리 귀퉁이에도 옆선을 끝까지 잇는다
    for y, x in zip(*np.nonzero(wall & n)):
        ks = layers[int(main[y, x]) & 0x7fff]
        for k, no, lip in ((0x57, ~w, (1, 0x10)), (0x55, ~e, (1, 0x12))):
            if no[y, x] and ks == lip and depth[y, x] == FLAT:
                line(y, x, k)
    # 어둠의 테두리 뒤로 이어지는 물
    for y, x in zip(*np.nonzero(wall & ~n)):
        ks = layers[int(main[y, x]) & 0x7fff]
        if ks[:1] == (1,):
            main[y, x] = C | find[(WATER,) + ks[1:]]
    # 테두리 끝이 남쪽 물가와 맞닿는 귀퉁이: 물가 선이 테두리로 내려앉는 합성 칸
    dry = land & ~wall
    for y, x in zip(*np.nonzero(wall)):
        ks = layers[int(main[y, x]) & 0x7fff]
        if ks == (WATER, 0x12) and x + 1 < main.shape[1] and dry[y, x + 1]:
            main[y, x] = C | find[(WATER, 0x47, 0x12)]
        elif ks == (WATER, 0x10) and x and dry[y, x - 1]:
            main[y, x] = C | find[(WATER, 0x45, 0x10)]


def draw(N, look, out, deco):
    """장식 파일 deco(cave_J_82 처럼 확장자 없는 이름)의 표시를 물로."""
    path = os.path.join(out, 'deco', deco + '.bin')
    a = np.fromfile(path, '<u2').reshape(H, W, 5).astype(int)
    seen = a[..., 2] != KEEP_OLD
    comp = N.comp(look.comp)
    for y in range(0, H, 16):               # 방 장면은 화면마다 따로 이어지므로 화면 안에서만 이웃을 본다
        for x in range(0, W, 32):
            if (a[y:y + 16, x:x + 32, 3] == WET).any():
                assert seen[y:y + 16, x:x + 32].any()
                flood(*(a[y:y + 16, x:x + 32, k] for k in (2, 3, 4)), comp)
    a.astype('<u2').tofile(path)


def water(M, N, look, out, scene, lay):
    """배치 lay 의 물 흐름을 장면에 넣는 maps.tsv 줄. 물 원본 그림도 팩에 쓴다."""
    lines = []
    for k, e in M.water_effects(N, lay):
        name = '%d_%d' % (lay, k)
        os.makedirs(os.path.join(out, 'water'), exist_ok=True)
        Image.fromarray(M.water_source(N, lay, N.tiles(look.tiles), N.comp(look.comp), e[9]), 'RGB').save(os.path.join(out, 'water', name + '.png'))
        lines.append('water\t%s\t%s\t%s%s' % (scene, '\t'.join(str(v) for v in e[:9]), name, '\t%d' % e[10] if e[10] else ''))
    return lines
