#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lantern 일본어 팩: 화면 문구(엔진 이미지 ds 문자열 + Lantern Lua 문자열)를 조각으로 모은다.

화면에 찍힐 때 ja.lua 는 문자열을 제어 바이트(0x00~0x1F)에서 잘라 조각마다 사전을 찾는다.
그래서 번역 단위도 그 조각이다.

출력: ui_todo.tsv  (출처, 조각(한국어), 문맥(조각이 들어 있던 문자열 전체))
"""
import sys, os, re, glob, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ed4lib
sys.stdout.reconfigure(encoding='utf-8')

DEMO = r'D:\영웅전설 관련\게임\Lantern 시연'
HANGUL = re.compile(rb'[\xb0-\xc8][\xa1-\xfe]')
SKIP_LUA = {'tilereport.lua', 'decode_check.lua'}


def show(b):
    """조각/문맥 표기: 제어 바이트는 {xNN}, 0x01 은 \\n"""
    out = []; i = 0
    while i < len(b):
        c = b[i]
        if c >= 0xa1 and i + 1 < len(b):
            out.append(b[i:i + 2].decode('cp949', 'replace')); i += 2; continue
        if c == 1: out.append('\\n')
        elif c < 0x20 or c >= 0x7f: out.append('{x%02X}' % c)
        elif c == 0x5c: out.append('\\\\')
        else: out.append(chr(c))
        i += 1
    return ''.join(out)


def segments(b):
    return [s for s in re.split(rb'[\x00-\x1f]', b) if HANGUL.search(s)]


def lua_unescape(s):
    out = bytearray(); i = 0
    while i < len(s):
        ch = s[i]
        if ch == '\\' and i + 1 < len(s):
            n = s[i + 1]
            if n == 'x': out.append(int(s[i + 2:i + 4], 16)); i += 4; continue
            if n.isdigit():
                m = re.match(r'\d{1,3}', s[i + 1:]); out.append(int(m.group(0))); i += 1 + len(m.group(0)); continue
            out += {'n': b'\n', 't': b'\t', '\\': b'\\', '"': b'"', "'": b"'"}.get(n, n.encode()); i += 2; continue
        out += ch.encode('cp949', 'replace'); i += 1
    return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lua', default=os.path.join(DEMO, 'lua'))
    ap.add_argument('--data11', default=os.path.join(DEMO, 'mods', 'scenario-restore+mistranslation', 'DATA11.DAT'))
    ap.add_argument('--out', default=r'D:\영웅전설 관련\임시\lantern\ja\work\ui_todo.tsv')
    a = ap.parse_args()
    rows = []; seen = set()

    def add(src, seg, ctx):
        k = show(seg)
        # ds 문자열은 시작점을 모르고 앞 표의 바이트가 붙어 나오므로, 읽을 수 없는 바이트 뒤부터만 쓴다
        if '\ufffd' in k: k = k.rsplit('\ufffd', 1)[1]
        k = k.strip(' ')
        if src.startswith('ds:'): k = re.sub(r'^[^가-힣%(<\[A-Za-z0-9]+(?=[가-힣])', '', k)
        if not re.search('[가-힣]', k) or re.search('[\u4e00-\u9fff\u3040-\u30ff]', k): return
        if k in seen: return
        seen.add(k); rows.append((src, k, show(ctx)))

    d = ed4lib.decomp_record(ed4lib.parse_archive(a.data11)[0])
    ds = d[0xF480:]
    for m in re.finditer(rb'[^\x00]+', ds):
        b = m.group(0)
        if not HANGUL.search(b): continue
        for s in segments(b): add('ds:%04X' % m.start(), s, b)
    for f in sorted(glob.glob(os.path.join(a.lua, '*.lua'))):
        name = os.path.basename(f)
        if name in SKIP_LUA: continue
        for ln, line in enumerate(open(f, encoding='utf-8'), 1):
            code = line.split('--', 1)[0] if not re.search(r'"[^"]*--', line) else line
            for lit in re.findall(r'"((?:[^"\\\n]|\\.)*)"', code):
                if not re.search('[가-힣]', lit): continue
                b = lua_unescape(lit)
                for s in segments(b): add('lua:%s:%d' % (name, ln), s, b)
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write('출처\tkr\t문맥\n')
        for r in rows: f.write('\t'.join(r) + '\n')
    print(len(rows), '조각 →', a.out)


if __name__ == '__main__':
    main()
