#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
영웅전설 IV (한국어판 DOS, 1996) DATA*.DAT 텍스트 추출기
사용법: python3 extract_ed4_text.py DATA_A.DAT DATA_B.DAT ... > output.txt

포맷 요약 (ED4.EXE → DATA10.DAT 블록0 엔진 코드 역분석 결과):
- 컨테이너: "AFLB DAT\x1a" 매직, +0x0A에 블록 수(u32),
  +0x10부터 (블록수+1)개의 u16 오프셋 테이블(32바이트 단위).
- 각 블록(레코드)의 3번째 바이트가 압축 모드:
  0  → 비트스트림 LZ (엔진 0x00D0 루틴)
  ≥1 → 바이트 단위 LZ (엔진 0x001E 루틴)
- 해제된 데이터 안의 대사는 EUC-KR(CP949).
"""
import struct, sys, re

def parse_archive(path):
    f = open(path, 'rb').read()
    assert f[:8] == b'AFLB DAT', 'not an AFLB archive'
    count = struct.unpack('<I', f[0x0a:0x0e])[0]
    offs = struct.unpack('<%dH' % (count+1), f[0x10:0x10+2*(count+1)])
    return [f[offs[i]*32:offs[i+1]*32] for i in range(count)]

def decomp_mode1(rec):
    out = bytearray(); si = 0
    while True:
        if si+2 > len(rec): break
        chunklen = struct.unpack('<H', rec[si:si+2])[0]; si += 2
        end = si + chunklen; last_src = None
        while si < end and si < len(rec):
            al = rec[si]; si += 1
            if al & 0x80:                       # backref, len 4-7, 13-bit dist
                ln = ((al >> 5) & 3) + 4
                off = ((al & 0x1f) << 8) | rec[si]; si += 1
                src = len(out) - off
                for k in range(ln): out.append(out[src+k])
                last_src = src + ln
                while si < end and (rec[si] & 0xe0) == 0x60:   # continuation
                    c = rec[si]; si += 1
                    for k in range(c & 0x1f): out.append(out[last_src+k])
                    last_src += c & 0x1f
            elif al & 0x40:                     # RLE
                if al & 0x10:
                    ln = (((al & 0x0f) << 8) | rec[si]) + 4; si += 1
                else:
                    ln = (al & 0x0f) + 4
                out.extend(bytes([rec[si]])*ln); si += 1
            elif al & 0x20:                     # long literal
                ln = ((al & 0x1f) << 8) | rec[si]; si += 1
                out.extend(rec[si:si+ln]); si += ln
            else:                               # short literal
                out.extend(rec[si:si+al]); si += al
        if si >= len(rec): break
        flag = rec[si]; si += 1
        if flag == 0: break
    return bytes(out)

class Bits:
    def __init__(self, rec, si, bp, dx): self.rec, self.si, self.bp, self.dx = rec, si, bp, dx
    def bit(self):
        if self.dx == 0:
            if self.si+2 > len(self.rec): raise EOFError
            self.bp = struct.unpack('<H', self.rec[self.si:self.si+2])[0]
            self.si += 2; self.dx = 16
        b = self.bp & 1; self.bp >>= 1; self.dx -= 1
        return b
    def byte(self):
        v = self.rec[self.si]; self.si += 1; return v

def _matchlen(B):
    cx = 2
    for _ in range(4):
        if B.bit(): return cx
        cx += 1
    if B.bit() == 0: return B.byte() + 0x0e
    v = 0
    for _ in range(3): v = (v << 1) | B.bit()
    return v + 6

def decomp_mode0(rec):
    out = bytearray(); si = 0
    while True:
        si += 2                                  # unused LE word
        if si+2 > len(rec): break
        first = rec[si+1]; si += 2               # low 8 bits of BE word seed the stream
        B = Bits(rec, si, first, 8)
        try:
            while True:
                if B.bit() == 0:
                    out.append(B.byte()); continue
                if B.bit() == 0:                 # short-dist match
                    off = B.byte(); ln = _matchlen(B)
                    src = len(out) - off
                    for k in range(ln): out.append(out[src+k])
                    continue
                ch = 0
                for _ in range(5): ch = (ch << 1) | B.bit()
                cx = (ch << 8) | B.byte()
                if cx > 1:                       # long-dist match
                    ln = _matchlen(B); src = len(out) - cx
                    for k in range(ln): out.append(out[src+k])
                elif cx == 1:                    # RLE
                    ah = B.bit(); v4 = 0
                    for _ in range(4): v4 = (v4 << 1) | B.bit()
                    ln = (v4 + 0x0e) if ah == 0 else (((v4 << 8) | B.byte()) + 0x0e)
                    out.extend(bytes([B.byte()])*ln)
                else:
                    break                        # end of 64K chunk
        except (EOFError, IndexError):
            break
        si = B.si
        if si >= len(rec) or rec[si] == 0: break
        si += 1
    return bytes(out)

def decomp_record(rec):
    return decomp_mode0(rec) if rec[2] == 0 else decomp_mode1(rec)

PAT = re.compile(rb'(?:[\xa1-\xfe][\xa1-\xfe]|[\x20-\x7e]){4,}')
def korean_lines(data):
    for m in PAT.finditer(data):
        t = m.group().decode('cp949', 'replace').strip()
        han = len(re.findall(r'[가-힣]', t))
        wide = len(re.findall(r'[^\x00-\x7f]', t))
        if han >= 2 and han / max(wide, 1) >= 0.7:
            yield t

if __name__ == '__main__':
    for path in sys.argv[1:]:
        print(f"\n{'='*60}\n### {path}\n{'='*60}")
        for i, rec in enumerate(parse_archive(path)):
            try: dec = decomp_record(rec)
            except Exception: continue
            lines = list(korean_lines(dec))
            if lines:
                print(f"\n--- 블록 {i} ---")
                print('\n'.join(lines))

def mode0_chunk(rec, si):
    """Decode one mode-0 chunk starting at si; return (bytes, next_si)."""
    out = bytearray()
    si += 2
    first = rec[si+1]; si += 2
    B = Bits(rec, si, first, 8)
    try:
        while True:
            if B.bit() == 0:
                out.append(B.byte()); continue
            if B.bit() == 0:
                off = B.byte(); ln = _matchlen(B)
                src = len(out) - off
                for k in range(ln): out.append(out[src+k])
                continue
            ch = 0
            for _ in range(5): ch = (ch << 1) | B.bit()
            cx = (ch << 8) | B.byte()
            if cx > 1:
                ln = _matchlen(B); src = len(out) - cx
                for k in range(ln): out.append(out[src+k])
            elif cx == 1:
                ah = B.bit(); v4 = 0
                for _ in range(4): v4 = (v4 << 1) | B.bit()
                ln = (v4 + 0x0e) if ah == 0 else (((v4 << 8) | B.byte()) + 0x0e)
                out.extend(bytes([B.byte()])*ln)
            else:
                break
    except (EOFError, IndexError):
        pass
    return bytes(out), B.si

def mode0_all_chunks(rec):
    res=[]; si=0
    while si+4 <= len(rec):
        try: o, nsi = mode0_chunk(rec, si)
        except Exception: break
        if not o: break
        res.append(o)
        # skip continuation flag byte(s)
        si = nsi
        if si < len(rec) and rec[si] in (0,1): si += 1
    return res

def _byte_chunk(rec, si, end):
    out = bytearray()
    while si < end and si < len(rec):
        al = rec[si]; si += 1
        if al & 0x80:
            ln = ((al >> 5) & 3) + 4
            off = ((al & 0x1f) << 8) | rec[si]; si += 1
            src = len(out) - off
            for k in range(ln): out.append(out[src+k])
            last_src = src + ln
            while si < end and (rec[si] & 0xe0) == 0x60:
                c = rec[si]; si += 1
                for k in range(c & 0x1f): out.append(out[last_src+k])
                last_src += c & 0x1f
        elif al & 0x40:
            if al & 0x10:
                ln = (((al & 0x0f) << 8) | rec[si]) + 4; si += 1
            else:
                ln = (al & 0x0f) + 4
            out.extend(bytes([rec[si]])*ln); si += 1
        elif al & 0x20:
            ln = ((al & 0x1f) << 8) | rec[si]; si += 1
            out.extend(rec[si:si+ln]); si += ln
        else:
            out.extend(rec[si:si+al]); si += al
    return bytes(out)

def any_chunk(rec, si):
    """One chunk: u16 length, then bit-LZ (if 3rd byte is 0) or byte-LZ body. Returns (data, si_after_body)."""
    L = rec[si] | rec[si+1] << 8
    end = si + L
    if rec[si+2] == 0:
        o, _ = mode0_chunk(rec, si)
    else:
        o = _byte_chunk(rec, si+2, end)
    return o, end

def decode_streams(rec):
    """Decode a sequence of streams; each stream is chunks joined while the flag byte after a chunk is nonzero.
    Returns list of stream outputs (what consecutive int65/ah=0 calls would produce)."""
    streams=[]; si=0
    while si + 3 <= len(rec):
        cur = bytearray()
        while True:
            o, si = any_chunk(rec, si)
            cur += o
            if si >= len(rec): break
            flag = rec[si]; si += 1
            if flag == 0: break
        streams.append(bytes(cur))
    return streams

# ---- shared-window decoder: consecutive chunks/streams write into one output buffer,
# so back-references may reach into data produced by earlier chunks.
def _bit_chunk_into(out, rec, si):
    first = rec[si+3]
    B = Bits(rec, si+4, first, 8)
    while True:
        if B.bit() == 0:
            out.append(B.byte()); continue
        if B.bit() == 0:
            off = B.byte(); ln = _matchlen(B)
            src = len(out) - off
            for k in range(ln): out.append(out[src+k])
            continue
        ch = 0
        for _ in range(5): ch = (ch << 1) | B.bit()
        cx = (ch << 8) | B.byte()
        if cx > 1:
            ln = _matchlen(B); src = len(out) - cx
            for k in range(ln): out.append(out[src+k])
        elif cx == 1:
            ah = B.bit(); v4 = 0
            for _ in range(4): v4 = (v4 << 1) | B.bit()
            ln = (v4 + 0x0e) if ah == 0 else (((v4 << 8) | B.byte()) + 0x0e)
            out.extend(bytes([B.byte()])*ln)
        else:
            return

def _byte_chunk_into(out, rec, si, end):
    while si < end:
        al = rec[si]; si += 1
        if al & 0x80:
            ln = ((al >> 5) & 3) + 4
            off = ((al & 0x1f) << 8) | rec[si]; si += 1
            src = len(out) - off
            for k in range(ln): out.append(out[src+k])
            last_src = src + ln
            while si < end and (rec[si] & 0xe0) == 0x60:
                c = rec[si]; si += 1
                for k in range(c & 0x1f): out.append(out[last_src+k])
                last_src += c & 0x1f
        elif al & 0x40:
            if al & 0x10:
                ln = (((al & 0x0f) << 8) | rec[si]) + 4; si += 1
            else:
                ln = (al & 0x0f) + 4
            out.extend(bytes([rec[si]])*ln); si += 1
        elif al & 0x20:
            ln = ((al & 0x1f) << 8) | rec[si]; si += 1
            out.extend(rec[si:si+ln]); si += ln
        else:
            out.extend(rec[si:si+al]); si += al

def decode_all(rec):
    """Decode every chunk in rec into one shared buffer. Returns (data, list of stream start offsets)."""
    out = bytearray(); starts = []; si = 0
    while si + 3 <= len(rec):
        starts.append(len(out))
        while True:
            L = rec[si] | rec[si+1] << 8
            if L == 0: return bytes(out), starts
            end = si + L
            if rec[si+2] == 0: _bit_chunk_into(out, rec, si)
            else: _byte_chunk_into(out, rec, si+2, end)
            si = end
            if si >= len(rec): return bytes(out), starts
            flag = rec[si]; si += 1
            if flag == 0: break
    return bytes(out), starts

def first_stream(rec, si=0):
    """Decode one stream (what int65 ah=0 does). Returns (data, si_after)."""
    out = bytearray()
    while True:
        L = rec[si] | rec[si+1] << 8
        end = si + L
        if rec[si+2] == 0: _bit_chunk_into(out, rec, si)
        else: _byte_chunk_into(out, rec, si+2, end)
        si = end
        if si >= len(rec): return bytes(out), si
        flag = rec[si]; si += 1
        if flag == 0: return bytes(out), si

def apply_delta(base, rec, si):
    """int65 ah=2: u16 length, then ops: b&0x80 -> copy (b&0x7f) literal bytes, else skip b bytes."""
    out = bytearray(base); di = 0
    end = si + (rec[si] | rec[si+1] << 8); si += 2
    while si < end:
        b = rec[si]; si += 1
        if b & 0x80:
            n = b & 0x7f; out[di:di+n] = rec[si:si+n]; si += n; di += n
        else:
            di += b
    return bytes(out), end

def plane_delta_image(rec, nplanes=4):
    """Plane 0 via ah=0, planes 1.. as ah=2 deltas over a copy of plane 0."""
    p0, si = first_stream(rec, 0)
    planes = [p0]
    for _ in range(nplanes-1):
        p, si = apply_delta(p0, rec, si)
        planes.append(p)
    return planes, si
