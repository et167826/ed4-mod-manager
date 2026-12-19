"""일본어 글꼴 (한 번): 東雲 16도트(글꼴\\shnmk16.bdf, JIS X 0208)를 Lantern 이 읽는 꼴로 → ja\\font.bin.

  python make_font.py

글자마다: u8 UTF-8 길이, UTF-8 글자, 16줄 u16(큰 끝, 왼쪽이 높은 비트). Lantern(lua/lang.lua)은 일본어 표를 읽을 때
나오는 글자마다 전용 코드를 주고 그림을 여기서 꺼낸다.
"""
import os, struct
HERE = os.path.dirname(os.path.abspath(__file__))
BDF = os.path.join(HERE, '글꼴', 'shnmk16.bdf')
OUT = os.path.join(HERE, 'ja', 'font.bin')


def read_bdf(path):
    out, enc, bbx, rows = {}, None, None, None
    for line in open(path, encoding='latin-1'):
        w = line.split()
        if not w: continue
        if w[0] == 'ENCODING': enc = int(w[1])
        elif w[0] == 'BBX': bbx = [int(v) for v in w[1:5]]
        elif w[0] == 'BITMAP': rows = []
        elif w[0] == 'ENDCHAR':
            bw, bh, bx, by = bbx
            img = [0] * 16
            top = 14 - (bh + by)
            for k, r in enumerate(rows):
                y = top + k
                if 0 <= y < 16: img[y] = ((int(r, 16) << (16 - 4 * len(r))) >> bx) & 0xffff
            out[enc] = img
            rows = None
        elif rows is not None: rows.append(w[0])
    return out


def chars_of(jis):
    """JIS X 0208 코드 → 글자들 (EUC-JP 로, 또 CP932 로 읽은 것: 〜/～, −/－ 처럼 둘이 다른 글자)."""
    out = []
    try: out.append(bytes(((jis >> 8) + 0x80, (jis & 0xff) + 0x80)).decode('euc_jp'))
    except UnicodeDecodeError: pass
    c1, c2 = jis >> 8, jis & 0xff
    s1 = (c1 + 1) // 2 + (0x70 if c1 <= 0x5e else 0xb0)
    s2 = c2 + (0x1f if c1 % 2 else 0x7d)
    if c1 % 2 and c2 >= 0x60: s2 += 1
    try: out.append(bytes((s1, s2)).decode('cp932'))
    except UnicodeDecodeError: pass
    return out


# JIS X 0208 에 없는 글자 (마법 도감 계산식의 ², ³; 엔진 magicbook.lua 의 그림과 같음)
def _rows(*rows): return [int(r.replace('.', '0').replace('X', '1'), 2) for r in rows] + [0] * (16 - len(rows))
EXTRA = {
    '²': _rows('................', '..XXXX..........', '.X....X.........', '......X.........',
               '.....X..........', '...XX...........', '..X.............', '.XXXXXX.........'),
    '³': _rows('................', '.XXXXX..........', '.....X..........', '....XX..........',
               '......X.........', '......X.........', '.X....X.........', '..XXXX..........'),
}
SAME = {'·': '・'}                      # 표에 쓰이는 다른 꼴의 글자 → JIS 에 있는 글자


def main():
    glyphs = {}
    for jis, img in read_bdf(BDF).items():
        for ch in chars_of(jis):
            glyphs.setdefault(ch, img)
    for a, b in SAME.items():
        if b in glyphs and a not in glyphs: glyphs[a] = glyphs[b]
    glyphs.update(EXTRA)
    glyphs['　'] = [0] * 16
    out = bytearray()
    for ch, img in sorted(glyphs.items()):
        u = ch.encode('utf-8')
        out += bytes([len(u)]) + u + b''.join(struct.pack('>H', v) for v in img)
    open(OUT, 'wb').write(out)
    print('%d 글자 -> %s' % (len(glyphs), OUT))


if __name__ == '__main__':
    main()
