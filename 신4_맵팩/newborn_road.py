"""왕도도로 보레아스다리–뉴보른(J#65)을 신4 왕도가도(배치 245, 타일셋 398·합성표 399) 그림으로 짠다.

다리 건너 보른 쪽 왕도도로(J#62)와 구4 화면도 신4 타일셋도 같으므로 boreas_road.py 의 규칙을 따로 읽어 이 길의 값으로 바꿔 쓴다.
같은 화면의 방이 J#62 와 달라 보이도록 길 가운데의 물건은 다른 자리에 다른 종류로 세운다.
  - 갈 수 있는 칸: 풀밭과 노란 돌길, 짙은 키 큰 풀 덩이, 잔돌
  - 막힌 칸: 두 층으로 솟은 흰 바위 고원과 나무, 바위. 바위기둥은 고원 위에 선다
타일셋 398 은 다른 왕도도로와 시프가도도 쓰므로 반 칸 옮긴 물건과 겹친 물건은 번호를 따로 매긴 시트(SHEET)에 담는다. 합성표는 고치지 않는다.
걷는 판정은 구4 그대로다.
"""
import importlib.util
import os

import road_scenes as R

SCENE, SHEET, SEED = 'J#65', 919, 13

_spec = importlib.util.spec_from_file_location('newborn_base', os.path.join(os.path.dirname(os.path.abspath(R.__file__)), 'boreas_road.py'))
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)

P, G, TILES, COMP = F.P, F.G, F.TILES, F.COMP
A = G.A
G.SCENE, G.SHEET, G.SEED = SCENE, SHEET, SEED
A.SCENE, A.TILES, A.SEED = SCENE, SHEET, SEED
A.SIGNS = {}
G.WOODS = {(8, 10): (5, 3, 28, 12), (6, 13): (5, 3, 28, 12)}        # 낮은 고원 대신 나무가 설 칸: 방 → (왼쪽, 위, 오른쪽, 아래)
# 박쥐퇴치 의뢰의 사냥꾼과 거대박쥐가 서는 자리: 화면 번호 → (열, 줄)
G.FOLK = {8: ((13, 1), (13, 4)), 1: ((14, 7),)}
# 위쪽 절벽이 화면 끝까지 물러나는 자리: 방 → (첫 칸, 끝 칸). 막힌 줄이 셋뿐이라 두지 않으면 밑선이 일자로 보인다
F.BAYS = BAYS = {(5, 15): ((13, 16), (20, 23)), (6, 11): ((19, 24),), (6, 15): ((22, 27),), (7, 13): ((7, 13), (20, 25)), (9, 10): ((20, 25),)}
# 옆 절벽의 가장자리: (방, 옆) → 화면 끝에서 잰 절벽 너비를 줄마다 적은 것. '.' 은 그대로 둔다. 두지 않으면 두 칸 너비로 곧게 내려간다
F.SIDES = SIDES = {((6, 11), 'L'): '....34221', ((6, 12), 'L'): '.........34421', ((6, 13), 'L'): '.....23432',
         ((7, 14), 'L'): '234........23123', ((7, 15), 'L'): '3432', ((8, 10), 'L'): '....43213'}
# 길가의 정해진 물건: 저절로는 아무것도 서지 않아 지나갈 수 있어 보이는 자리
STAND = {(8, 10): (('crag', 25, 4),), (8, 11): (('crag', 10, 7),)}
# 길 가운데의 막힌 자리에 서는 물건: 화면 번호 → 자리마다 고를 수 있는 묶음들
A.MIDDLE.update({
    0: [[[('crag', 17, 9)]]],
    1: [[[('crag_h', 8, 6)]], [[('crag', 11, 6), ('tree_h', 13, 5)]], [[('crag_h', 22, 7)]]],
    3: [[[('crag', 5, 5), ('tree', 7, 5)], [('tree', 6, 5), ('crag_h', 10, 5)]], [[('tree', 20, 4)], [('crag', 21, 4)]], [[('crag_h', 18, 5)], [('tree_h', 17, 5)]],
        [[('tree', 5, 8)], [('crag', 6, 8)]], [[('crag', 15, 10)], [('tree', 14, 10)]]],
    7: [[[('crag', 4, 4)]], [[('tree', 11, 6), ('crag', 8, 5)], [('tree', 7, 6), ('crag', 11, 5)]], [[('tree', 18, 6), ('crag', 22, 6)], [('tree', 21, 6), ('crag', 19, 5)]],
        [[('crag', 17, 7)], [('tree', 16, 7)]], [[('tree', 9, 10), ('crag', 13, 9)], [('tree', 12, 10), ('crag', 10, 9)]], [[('crag_h', 12, 12)], [('tree_h', 11, 12)]]],
    8: [[[('crag_h', 6, 4)]], [[('crag', 18, 4)]], [[('tree', 9, 7), ('crag', 7, 6)], [('tree', 6, 6), ('crag', 10, 7)]],
        [[('crag', 5, 9)], [('tree', 4, 9)]], [[('crag_h', 9, 9)], [('tree_h', 8, 9)]]],
    9: [[[('crag', 7, 4)]], [[('crag', 24, 5)]], A.MIDDLE[9][2]],
    10: [[[('tree', 4, 4)]]],
    11: [[[('crag', 22, 10)], [('tree', 21, 10)]], [[('crag_h', 19, 12)], [('tree_h', 18, 12)]]]})
for q in (3, 8):        # 이 화면들의 자리는 모두 물건으로 정했으므로 낮은 고원은 두지 않는다
    A.KNOLL.pop(q, None)


class Painter(F.Painter):
    def things(self):
        super().things()
        for r, spots in STAND.items():
            x, y = self.at(r)
            for name, a, b in spots:
                self.put(name, x + a, y + b)


G.Painter = A.Painter = Painter


def make(M, O, N, out, wd, seed=SEED):
    return G.make(M, O, N, out, wd, seed)


def build(M, O, N, out, wd):
    """(maps.tsv 줄, report 줄). wd = 장면 머리말 4개."""
    lines, _ = make(M, O, N, out, wd)
    return lines, [(SCENE, M.tag(wd[0]), '245', '-', '-', '-', '왕도도로 보레아스다리–뉴보른(newborn_road.py): t%d(%d) c%d 방마다 따로' % (SHEET, TILES, COMP))]
