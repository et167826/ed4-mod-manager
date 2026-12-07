#!/usr/bin/env python3
"""구4 DOS DATA*.DAT 다시 싸기: mode0(비트스트림 LZ) 압축기 + AFLB 아카이브 재조립.

mode0 레코드 형식 (ed4lib.decomp_mode0의 역):
  u16 LE  = 청크 끝 위치(레코드 시작 기준, 종료 바이트 0의 위치)
  u8 0, u8 첫 비트 8개
  비트스트림(LSB부터, 16비트 워드를 필요할 때 그 자리에서 읽음)과 바이트가 섞인 스트림
  종료 표시(1,1,00000,byte 0) 뒤에 0 한 바이트, 32바이트 단위로 0 패딩
토큰: 0+byte 리터럴 / 1,0,off8,len 짧은 거리 / 1,1,hi5,lo8(cx>1),len 긴 거리 /
      1,1,00000,01 + ah,v4(,hi8),byte RLE / 길이: 2..5 = 1을 k번째에, 6..13 = 0000 1 vvv, 14..269 = 0000 0 byte
"""
import struct

MAXLEN = 269


class _BitWriter:
    def __init__(self):
        self.out = bytearray(b'\0\0\0\0')   # [end word][0][first 8 bits]
        self.slot, self.nbits, self.cap = 3, 0, 8

    def bit(self, b):
        if self.nbits == self.cap:
            self.slot, self.nbits, self.cap = len(self.out), 0, 16
            self.out += b'\0\0'
        if b:
            self.out[self.slot + (self.nbits >> 3)] |= 1 << (self.nbits & 7)
        self.nbits += 1

    def bits(self, v, n):            # MSB first
        for k in range(n - 1, -1, -1):
            self.bit((v >> k) & 1)

    def byte(self, v):
        self.out.append(v)

    def length(self, ln):
        if 2 <= ln <= 5:
            for _ in range(ln - 2):
                self.bit(0)
            self.bit(1)
            return
        for _ in range(4):
            self.bit(0)
        if ln <= 13:
            self.bit(1); self.bits(ln - 6, 3)
        else:
            self.bit(0); self.byte(ln - 14)


def compress_mode0(data):
    data = bytes(data)
    assert len(data) < 0x10000
    w = _BitWriter()
    heads = {}
    i, n = 0, len(data)

    def add(p):
        if p + 3 <= n:
            heads.setdefault(data[p:p + 3], []).append(p)

    while i < n:
        # RLE
        r = 1
        while i + r < n and data[i + r] == data[i] and r < 4095 + 14:
            r += 1
        best_len, best_off = 0, 0
        if i + 3 <= n:
            for p in reversed(heads.get(data[i:i + 3], [])[-96:]):
                off = i - p
                if off > 0x1fff:
                    break
                ln = 3
                while i + ln < n and ln < MAXLEN and data[p + ln] == data[i + ln]:
                    ln += 1
                if ln > best_len or (ln == best_len and off < best_off):
                    best_len, best_off = ln, off
                    if ln == MAXLEN:
                        break
        if r >= 14 and r > best_len:
            w.bit(1); w.bit(1); w.bits(0, 5); w.byte(1)
            if r - 14 < 16:
                w.bit(0); w.bits(r - 14, 4)
            else:
                v = r - 14
                w.bit(1); w.bits(v >> 8, 4); w.byte(v & 0xff)
            w.byte(data[i])
            step = r
        elif best_len >= 3 or (best_len == 2 and best_off < 256):
            if best_off < 256:
                w.bit(1); w.bit(0); w.byte(best_off)
            else:
                w.bit(1); w.bit(1); w.bits(best_off >> 8, 5); w.byte(best_off & 0xff)
            w.length(best_len)
            step = best_len
        else:
            w.bit(0); w.byte(data[i])
            step = 1
        for p in range(i, i + step):
            add(p)
        i += step
    w.bit(1); w.bit(1); w.bits(0, 5); w.byte(0)      # end of chunk
    out = w.out
    struct.pack_into('<H', out, 0, len(out))
    out.append(0)
    out += bytes(-len(out) % 32)
    return bytes(out)


def read_archive(path):
    f = open(path, 'rb').read()
    assert f[:8] == b'AFLB DAT'
    count = struct.unpack_from('<I', f, 0x0a)[0]
    offs = struct.unpack_from('<%dH' % (count + 1), f, 0x10)
    return f[:0x10], [f[offs[i] * 32:offs[i + 1] * 32] for i in range(count)]


def build_archive(head, records):
    count = len(records)
    head = bytearray(head)
    struct.pack_into('<I', head, 0x0a, count)
    table_end = 0x10 + 2 * (count + 1)
    pos = (table_end + 31) // 32
    offs, body = [], bytearray()
    for n, r in enumerate(records):
        if n < count - 1:
            assert len(r) % 32 == 0
        offs.append(pos)
        body += r
        pos += (len(r) + 31) // 32   # 마지막 레코드는 파일 끝까지라 32 배수가 아닐 수 있음 (원본 그대로 둠)
    offs.append(pos)
    assert pos < 0x10000, 'archive over 2MB'
    out = bytearray(head) + struct.pack('<%dH' % (count + 1), *offs)
    out += bytes(-len(out) % 32)
    return bytes(out + body)


if __name__ == '__main__':
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ed4lib import decomp_record
    path = sys.argv[1]
    head, recs = read_archive(path)
    assert build_archive(head, recs) == open(path, 'rb').read(), 'archive rebuild differs'
    bad = 0; tot_o = tot_n = 0
    for i, r in enumerate(recs):
        if r[2] != 0:
            continue
        d = decomp_record(r)
        c = compress_mode0(d)
        if decomp_record(c) != d:
            bad += 1; print('roundtrip FAIL', i)
        tot_o += len(r); tot_n += len(c)
    print('archive rebuild identical; mode0 roundtrip fails:', bad, 'size orig %d new %d' % (tot_o, tot_n))
