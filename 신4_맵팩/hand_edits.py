"""F7 타일 편집 창에서 손으로 고친 칸과 놓은 물건(hand_edits.tsv)을 새로 짠 장면의 완성된 그림 위에 옮긴다.

hand_edits.tsv 의 줄은 엔진의 tile_edit.txt 와 같다(설명은 그 파일 머리말). 칸 줄은 그 칸의 그림을 통째로 바꾸고, '물건' 줄은 그 위에 물건을 세운다.
물건은 다른 타일셋의 것(tiles 번호가 장면과 다름)도 되고, 그 그림은 장면 타일셋의 빈 번호에 넣는다.
같은 칸의 줄이 여럿이면 뒤의 것을 쓴다. 물건은 엔진 lua/mapobjects.lua 와 같은 깊이로 인물을 가린다.
"""
import os
import re
import struct
from collections import defaultdict

import numpy as np
from PIL import Image

import front_land
import road_scenes as R
from front_land import C, over, picture

TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hand_edits.tsv')
FLAT, NONE = R.FLAT, R.NONE
REACH = 5               # 인물은 네 줄 높이


def read():
    """({장면: {(x, y, 방): (칸값, 바닥, 칸, 위, 위 깊이, 타일셋, 합성표, 가림없음)}}, {장면: [물건]})."""
    cells, things = defaultdict(dict), defaultdict(list)
    with open(TABLE, encoding='utf-8') as f:
        for l in f:
            if l.startswith('#') or not l.strip():
                continue
            w = l.rstrip('\n').split('\t')
            x, y = int(w[1]), int(w[2])
            if w[3] == '물건':
                foot = [tuple(map(int, p.split(','))) for p in w[7].split()] if w[7] != '-' else []
                parts = []
                for p in w[8].split():
                    m = re.fullmatch(r'(-?\d+),(-?\d+):([0-9a-f]+)(?:-([0-9a-f]+))?(?:~(\d))?', p)
                    assert m, '옮길 줄 모르는 타일: ' + p
                    parts.append((int(m[1]), int(m[2]), (int(w[6]), int(m[3], 16), int(m[4] or '0', 16), int(m[5] or 0))))
                things[w[0]].append(dict(x=x, y=y, g=int(w[4]), ts=int(w[6]), foot=foot, parts=parts, room=room_of(w[9])))
            else:
                room = room_of(w[11]) if len(w) > 11 else None
                cells[w[0]][x, y, room] = (*(int(v, 16) for v in w[3:8]), int(w[8]), int(w[9]), len(w) > 12 and w[12] == '가림없음')
    return cells, things


def room_of(s):
    return tuple(map(int, s.split(','))) if s not in ('', '-') else None


def stand(o, dx, dy):
    """물건의 (dx, dy) 칸을 받치는 밑동의 줄."""
    own = [b for a, b in o['foot'] if a == dx]
    if own:
        return max(own)
    if not o['foot']:
        return max(b for _, b, *_ in o['parts']) - 1
    base, top = max(b for _, b in o['foot']), min(b for _, b in o['foot'])
    return base if dy < top else dy - 1


def turned(t, turn):
    """turn = 시계 방향 90도 번 수, +4 = 먼저 좌우 뒤집기."""
    return np.rot90(t[:, ::-1] if turn & 4 else t, -(turn & 3))


def cut_ground(t, ground):
    """타일 t 에서 바닥 타일과 같은 점을 뺀 것(엔진 Scene::pack_made_tile 과 같다)."""
    def near(m):
        p = np.pad(m.astype(int), 1)
        return sum(p[1 + dy:17 + dy, 1 + dx:17 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    every = near(np.ones((16, 16), bool))
    same = (t == ground).all(-1) | (t[..., 3] == 0) & (ground[..., 3] == 0)
    gone = same & (near(same) * 9 >= every * 5)
    gone |= near(gone) >= every - 1
    return np.where(gone[..., None], 0, t).astype(np.uint8)


def apply(M, O, out):
    """팩 out 을 고친다. 돌려주는 것: {장면: (고친 칸 수, 물건 수)}."""
    edits, things = read()
    path = os.path.join(out, 'maps.tsv')
    with open(path, encoding='utf-8') as f:
        raw = f.read().split('\n')
    lines = [l.split('\t') for l in raw if l and not l.startswith('#')]
    pair, decos = {}, defaultdict(dict)
    for l in lines:
        if l[0] == 'scene':
            pair[l[1]], decos[l[1]][None] = (int(l[2]), int(l[3])), l[4]
        elif l[0] == 'room':
            decos[l[1]][int(l[2]), int(l[3])] = l[4]
    made = {l[1] for l in lines if l[0] == 'made'}
    scenes = sorted(set(edits) | set(things))
    sets, comps, rows, dirty, bare_lines, report, sheets = {}, {}, {}, set(), [], {}, {}

    def tile(S, ts, part):
        """물건의 타일(타일셋, 번호, 뺄 바닥, 돌림)의 그림."""
        n, k, ground, turn = part
        if n == ts:
            tiles = S.tiles
        else:
            if n not in sheets:
                sheets[n] = np.asarray(Image.open(os.path.join(out, 'tiles', 't%03d.png' % n)).convert('RGBA')).reshape(-1, 16, 16, 16, 4).swapaxes(1, 2).reshape(-1, 16, 16, 4)
            tiles = sheets[n]
        return turned(cut_ground(tiles[k], tiles[ground]) if ground else tiles[k], turn)

    def deco(name):
        return np.fromfile(os.path.join(out, 'deco', name + '.bin'), '<u2').reshape(R.H, R.W, 5)

    def tables(ts, cp):
        """타일셋과 합성표를 읽고, 다른 장면도 안 쓰는 번호와 줄을 찾는다."""
        if cp not in comps:
            with open(os.path.join(out, 'comp', 'c%03d.txt' % cp), encoding='ascii') as f:
                comps[cp] = [[int(i, 16) for i in l.split()] for l in f if l.strip()]
            taken = set()
            for s, (_, c) in pair.items():
                for name in set(decos[s].values()) - {'-'} if c == cp else ():
                    taken |= {int(i) & 0x7fff for i in np.unique(deco(name)[..., 2]) if C <= i < 0xfffd}
            for l in lines:
                if l[0] == 'anim' and pair[l[1]][1] == cp:
                    a = int(l[2]) & 0x7fff
                    taken |= set(range(a, a + int(l[3]) * int(l[4]) + 1))
            rows[cp] = [i for i in range(len(comps[cp]) - 1, 511, -1) if i not in taken and not any(comps[cp][i])]
        if ts not in sets:
            used = set()
            for s, (t, c) in pair.items():
                if t != ts:
                    continue
                for name in set(decos[s].values()) - {'-'}:
                    used |= set(np.unique(deco(name)[..., 1:4]).tolist())
                with open(os.path.join(out, 'comp', 'c%03d.txt' % c), encoding='ascii') as f:
                    used |= {int(i, 16) for l in f for i in l.split()}
                p = os.path.join(out, 'floor', 't%03d_c%03d.txt' % (t, c))
                if os.path.exists(p):
                    with open(p, encoding='ascii') as f:
                        used |= {int(l.split()[1], 16) for l in f if l.strip()}
            sets[ts] = front_land.Set(M, out, ts, used)
        return sets[ts], comps[cp], rows[cp]

    for s in scenes:
        assert s in made, s + ': 새로 짠 장면이 아니면 make_map_pack.py 의 표에 적는다'
        ts, cp = pair[s]
        S, comp, spare = tables(ts, cp)
        wd = struct.unpack_from('<4H', O.rec('ABCDEFGHIJ'.index(s[0]) << 12 | int(s[2:])), 0)
        table = O.rec(wd[1])
        old = np.frombuffer(O.rec(wd[3])[:8192], np.uint8).reshape(512, 16)[:, :14]
        books = {}

        def book(room, x, y):
            name = decos[s].get(room, decos[s][None])
            if room is not None and room not in decos[s]:       # 방의 그림이 따로 없으면 그 화면을 쓰는 방이 하나여야 한다
                same = [i for i in range(256) if not table[i * 10] & 0x80 and table[i * 10] & 31 == y // 16 * 4 + x // 32]
                assert same == [room[1] * 16 + room[0]], '%s %s: 화면을 같이 쓰는 방이 있다' % (s, room)
            return books.setdefault(name, deco(name))
        overs = defaultdict(list)
        for o in sorted(things[s], key=lambda o: o['y'] + max((b for _, b in o['foot']), default=max(p[1] for p in o['parts']))):
            for dx, dy, part in o['parts']:
                x, y = o['x'] + dx, o['y'] + dy
                if 0 <= x < R.W and 0 <= y < R.H and (o['room'] is None or (x // 32, y // 16) == (o['x'] // 32, o['y'] // 16)):
                    overs[x, y, o['room']].append((o['g'] + max(0, min(1 + stand(o, dx, dy) - dy, REACH)), part))
        for (x, y, room), (v, floor, main, top, deep, t, c, bare) in edits[s].items():
            assert (t, c) == (ts, cp), s
            cell = book(room, x, y)[y, x]
            assert cell[0] == v, (s, x, y)
            cell[1:] = floor, main, top, deep
            if bare:
                bare_lines += ['uncover\t%s\t%d\t%d\t%d' % (s, x, y, i) for i in (np.nonzero(old[(v >> 6) & 511])[0] if v & C else (0,))]
        for (x, y, room), put in overs.items():
            cell = book(room, x, y)[y, x]
            v, floor, main, top, deep = cell.tolist()
            ground = v & 63
            level = defaultdict(list)               # 칸 높이에서 잰 깊이 → 겹칠 그림(아래에서 위로)
            for i, k in enumerate(comp[main & 0x7fff][:14]) if C <= main < 0xfffd else ((0, main),) if main not in (1, NONE) else ():
                if k:
                    level[0 if deep == FLAT else i].append((ts, k, 0, 0))
            if top != NONE:
                level[0 if deep == FLAT else max([deep - ground, 0, *level]) if deep != NONE else max([0, *level])].append((ts, top, 0, 0))
            for z, part in put:
                level[max(z - ground, 0)].append(part)
            one = {}
            for z, pics in level.items():
                one[z] = pics[0][1] if len(pics) == 1 and pics[0] == (ts, pics[0][1], 0, 0) else S.add(np.round(over([tile(S, ts, p) for p in pics])).astype(np.uint8))
            zs = sorted(one)
            if len(zs) == 1 or len(zs) == 2 and zs[0] == 0:
                if zs[0] == 0:
                    cell[2:] = one[0], one[zs[1]] if len(zs) > 1 else NONE, ground + zs[1] if len(zs) > 1 else FLAT
                else:
                    cell[2:] = 1, one[zs[0]], ground + zs[0]
                continue
            i = spare.pop(0)
            comp[i] = [one.get(z, 0) for z in range(14)] + comp[i][14:]
            cell[2:] = C | i, NONE, NONE
            dirty.add(cp)
        for name, cells in books.items():
            cells.tofile(os.path.join(out, 'deco', name + '.bin'))
        report[s] = len(edits[s]), len(things[s])
    for S in sets.values():
        if S.made:
            S.write()
    for cp in dirty:
        with open(os.path.join(out, 'comp', 'c%03d.txt' % cp), 'w', encoding='ascii', newline='\n') as f:
            f.write(''.join(' '.join('%x' % i for i in r) + '\n' for r in comps[cp]))
    with open(path, 'w', encoding='utf-8') as f:
        have = set(raw)
        f.write('\n'.join(raw).rstrip('\n') + '\n' + ''.join(l + '\n' for l in dict.fromkeys(bare_lines) if l not in have))
    return report
