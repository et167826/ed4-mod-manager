"""Lantern 문구: Lua 소스의 한국어 글자 그대로(리터럴)를 모두 뽑고, 조립 위험을 검사한다.

  python ui_extract.py <lua 폴더> [목록.tsv]

한국어 리터럴은 하나하나가 언어 표의 글(번호 "ui:<리터럴>")이다. 엔진은 K(리터럴)·F(리터럴, ...) 로
그릴 때 언어 표를 찾는다(lua/lang.lua). 첫 줄들에 "-- lang: dev" 가 있는 파일(개발용 화면)과
"lang: dev" 주석이 붙은 줄(검사 파일에만 쓰는 글), "-- lang: dev-fields ref" 로 적은 표 칸은 뺀다.

검사(경고):
  concat   한국어 리터럴 바로 앞뒤에 .. — 글을 이어 붙이면 언어마다 어순을 바꿀 수 없다: F 로
  format   % 변환이 있는 한국어 리터럴이 F( 의 첫 인자가 아님 (string.format 은 번역 전에 글을 만든다)
  kconcat  K(한국어 리터럴) 을 .. 로 이어 붙임, 또는 조사 고르기 J(…, "은", "는"): 문장이면 F 로
  (파일에 "-- lang: formats add" 처럼 적으면 그 파일의 add(...) 도 첫 인자를 F 로 넘기는 것으로 본다)
  cp949    engine.cp949 를 lang.lua 밖에서 씀 (번역을 거치지 않음): K 로. 게임의 한국어와 맞춰 보는
           열쇠라 번역하면 안 되는 곳은 그 줄에 "lang: key" 를 적는다
목록.tsv(선택): 열 value(표기), file, line — 언어팩 build.py 가 읽는다.
"""
import sys, os, re
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lang_common as C

HANGUL = re.compile(r'[가-힣]')
SPEC = re.compile(r'%[-+ #0]*\d*(?:\.\d+)?[sdifxXc]')


def unescape(body):
    out = []; i = 0
    while i < len(body):
        ch = body[i]
        if ch == '\\' and i + 1 < len(body):
            n = body[i + 1]
            if n == 'x': out.append(chr(int(body[i + 2:i + 4], 16))); i += 4; continue
            if n.isdigit():
                m = re.match(r'\d{1,3}', body[i + 1:]); out.append(chr(int(m.group(0)))); i += 1 + len(m.group(0)); continue
            if n == 'u':
                m = re.match(r'u\{([0-9a-fA-F]+)\}', body[i + 1:]); out.append(chr(int(m.group(1), 16))); i += 1 + len(m.group(0)); continue
            out.append({'n': '\n', 't': '\t', '\\': '\\', '"': '"', "'": "'", 'a': '\a', 'b': '\b', 'r': '\r'}.get(n, n)); i += 2; continue
        out.append(ch); i += 1
    return ''.join(out)


def tokens(src):
    """(kind, text, start, end): kind 'str' (값), 'code'. 주석은 버림."""
    i = 0; n = len(src); out = []; code_start = 0
    while i < n:
        if src.startswith('--', i):
            m = re.match(r'--\[(=*)\[', src[i:])
            if m:
                e = src.find(']' + m.group(1) + ']', i)
                e = n if e < 0 else e + len(m.group(1)) + 2
            else:
                e = src.find('\n', i); e = n if e < 0 else e
            out.append(('code', src[code_start:i], code_start, i)); i = e; code_start = e; continue
        ch = src[i]
        if ch in '"\'':
            j = i + 1
            while j < n and src[j] != ch:
                j += 2 if src[j] == '\\' else 1
            out.append(('code', src[code_start:i], code_start, i))
            out.append(('str', unescape(src[i + 1:j]), i, j + 1)); i = j + 1; code_start = i; continue
        m = re.match(r'\[(=*)\[', src[i:]) if ch == '[' else None
        if m:
            e = src.find(']' + m.group(1) + ']', i)
            body = src[i + len(m.group(0)):e]
            if body.startswith('\n'): body = body[1:]
            out.append(('code', src[code_start:i], code_start, i))
            out.append(('str', body, i, e + len(m.group(1)) + 2)); i = e + len(m.group(1)) + 2; code_start = i; continue
        i += 1
    out.append(('code', src[code_start:], code_start, n))
    return out


def scan(path):
    src = open(path, encoding='utf-8').read()
    name = os.path.basename(path)
    if name == 'lang.lua' or re.search(r'^-- lang: dev(?!-)', src[:3000], re.M): return [], []
    lits, warns = [], []
    toks = tokens(src)
    # "-- lang: formats add say": in this file add(...) / say(...) pass their first argument to F
    fm = re.search(r'^-- lang: formats ([\w ]+)$', src, re.M)
    calls = ['K', 'F'] + (fm.group(1).split() if fm else [])
    # "-- lang: dev-fields ref": the field ref = "..." of this file's tables is a note for checks
    df = re.search(r'^-- lang: dev-fields ([\w ]+)$', src, re.M)
    dev_field = re.compile(r'\b(?:%s)\s*=\s*$' % '|'.join(df.group(1).split())) if df else None
    call_re = re.compile(r'\b(?:%s)\(\s*$' % '|'.join(calls))
    line_of = lambda pos: src.count('\n', 0, pos) + 1
    lines = src.split('\n')
    for k, (kind, text, a, b) in enumerate(toks):
        if (kind == 'str' and HANGUL.search(text) and 'lang: dev' not in lines[line_of(a) - 1]
                and not (dev_field and k > 0 and dev_field.search(toks[k - 1][1]))):
            ln = line_of(a)
            lits.append((text, name, ln))
            before = toks[k - 1][1] if k > 0 else ''
            after = toks[k + 1][1] if k + 1 < len(toks) else ''
            # 이어 붙인 옆이 글자 없는 글자 그대로면 문장 조립이 아님. "^조사" 로 시작하는 글은 앞 글에
            # 붙는 것으로 게임의 글 출력이 조사를 고른다
            def ctrl(j):          # 글자 없는 글자 그대로(제어 바이트, 공백, %s): 문장 조각이 아님
                return 0 <= j < len(toks) and toks[j][0] == 'str' and not re.search(r'[A-Za-z\uac00-\ud7a3]', SPEC.sub('', toks[j][1]))
            in_k = call_re.search(before)
            if re.search(r'\.\.\s*$', before) and not ctrl(k - 2) or re.match(r'\s*\.\.\s*$', after) and not ctrl(k + 2):
                warns.append(('concat', name, ln, text))
            elif text.startswith('^'): pass
            elif (re.search(r'\.\.\s*\bK\(\s*$', before) and not ctrl(k - 2)
                  or in_k and re.match(r'\s*\)\s*\.\.\s*$', after) and not ctrl(k + 2)
                  or re.search(r'\bJ\([^()]*,\s*$', before)):
                warns.append(('kconcat', name, ln, text))
            if SPEC.search(text) and not in_k:
                warns.append(('format', name, ln, text))
        elif kind == 'code' and name != 'lang.lua' and 'engine.cp949' in text:
            for m in re.finditer(r'engine\.cp949', text):
                ln = line_of(a + m.start())
                if 'lang: key' not in src.split('\n')[ln - 1]:
                    warns.append(('cp949', name, ln, ''))
    return lits, warns


def main():
    d = sys.argv[1]
    lits, warns = [], []
    for f in sorted(os.listdir(d)):
        if f.endswith('.lua'):
            l, w = scan(os.path.join(d, f)); lits += l; warns += w
    for w in warns: print('%s\t%s:%d\t%s' % (w[0], w[1], w[2], w[3].replace('\n', '\\n')))
    seen = {}
    for v, f, ln in lits: seen.setdefault(v, (f, ln))
    print('리터럴 %d (서로 다른 %d), 경고 %d' % (len(lits), len(seen), len(warns)), file=sys.stderr)
    if len(sys.argv) > 2:
        C.write_tsv(sys.argv[2], ['value', 'file', 'line'],
                    [dict(value=ui_show(v), file=f, line=ln) for v, (f, ln) in seen.items()])


def ui_show(v):
    """리터럴 값 → 표기: 줄바꿈 \\n, 제어 바이트 {xNN}, 역슬래시 \\\\."""
    out = []
    for ch in v:
        if ch == '\\': out.append('\\\\')
        elif ch == '\n': out.append('\\n')
        elif ord(ch) < 0x20: out.append('{x%02x}' % ord(ch))
        else: out.append(ch)
    return ''.join(out)


if __name__ == '__main__':
    main()
