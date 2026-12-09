"""신4 LIB 아카이브 읽기 (ED4_도구/ed4dec.py 로 항목 풀기)."""
import os, struct, sys
sys.path.insert(0, r'D:/영웅전설 관련/도구/ED4_도구')
import ed4dec
LIB = r'D:/두기런처/Games/ED4_XP/LIB'
_c = {}
def arc(name):
    if name not in _c:
        d = open(os.path.join(LIB, name), 'rb').read()
        n = struct.unpack_from('<I', d, 8)[0]
        _c[name] = (d, struct.unpack_from('<%dI' % (n + 1), d, 16))
    return _c[name]
def entry(name, i):
    d, offs = arc(name)
    if i + 1 >= len(offs) or offs[i + 1] <= offs[i]:
        return None
    return ed4dec.entry(d, offs[i])
def count(name):
    return len(arc(name)[1]) - 1
