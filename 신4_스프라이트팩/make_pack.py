"""Lantern 신4 스프라이트 팩 만들기.

사용: python -X utf8 make_pack.py <결과 폴더(구4_대응_스프라이트)> <신4 LIB 폴더> <팩 출력 폴더>

정한 것(mapping.tsv '사용' 열, recolor_variants.tsv, 사용자_결정.tsv)을 읽어 엔진이 읽는 팩을 만든다.
팩 형식 (Lantern src/sprite_pack.h 와 같음):
  sprites.tsv   sheet <구4 시트> <모델>            그 시트를 쓰는 곳 전부
                obj   <장면> <오브젝트 번호> <모델>   그 오브젝트만 (sheet 보다 앞섬)
  <모델>.png    칩 16x16, 한 줄 16칩, 투명 = 알파 0
  <모델>.frames 한 줄에 프레임 하나 = 16진 u16 16개 (열 c 0..3 왼→오른, 칸 r 0 = 맨 아래, 순서 c*4+r, ffff 빈칸)
                뒤에 8개가 더 있으면 그 프레임이 대신할 구4 프레임의 가운데 두 열(제 칩 번호와 다를 때)
                'old k k ...' 줄 = 구4 같은 번호 타일의 그림이 아닌 칩(옛_칩.tsv): 엔진이 그 번호는 구4 타일로 그림
모델 이름 = CHR_20, 색 대응표를 입힌 것은 CHR_65@sepia·CHR_115@blue.
"""
import sys, os, csv, json, re, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, r'D:\영웅전설 관련\도구\ED4_도구')
sys.path.insert(0, r'D:\영웅전설 관련\도구\구4_도구')
import numpy as np
from PIL import Image
import ed4dec
from ed4_extract import pal_brg

RES, LIB, OUT = sys.argv[1:4]
ARC = {'COMMON': 'COMMON.DAT', 'BATTLE': 'BATTLE.DAT', 'CHR': 'CHR.DAT'}
CHIP = 832
_arch = {}


def res4(tag):
    a, n = tag.split('#')
    if a not in _arch:
        d = open(os.path.join(LIB, ARC[a]), 'rb').read()
        k = struct.unpack_from('<I', d, 8)[0]
        _arch[a] = (d, struct.unpack_from('<%dI' % (k + 1), d, 16))
    d, offs = _arch[a]
    i = int(n)
    if i + 1 >= len(offs) or offs[i + 1] <= offs[i]:
        return None
    return ed4dec.entry(d, offs[i])


def chips_np(b):
    """칩 832바이트 = 16행 x (u16 마스크, u16 행 플래그, u16 x16 RGB555) + 16x16 바이트 알파.
    알파 바이트: 마스크로 보이는 픽셀만 0 아님, 255 = 불투명, 그 밖 = 반투명(그 행의 플래그 0x8000).
    신4는 필드 오브젝트 칩을 이 알파로 섞어 그린다(ED4_WinJ.exe 436498 → 437010: 바탕 + (칩 - 바탕) x 알파 / 256,
    알파 255 는 256). 반투명 검정 = 그림 안에 그린 그림자(섀넌 CHR#99 알파 146, 어빈 COMMON#52 칩 61~63)도
    그대로 둔다. 엔진이 그 칩이 든 프레임에서는 제 그림자를 그리지 않는다."""
    n = len(b) // CHIP
    raw = np.frombuffer(b[:n * CHIP], dtype=np.uint8).reshape(n, CHIP)
    a = raw[:, :16 * 18 * 2].view('<u2').reshape(n, 16, 18)
    alpha = raw[:, 16 * 18 * 2:16 * 18 * 2 + 256].reshape(n, 16, 16)
    m = a[:, :, 0]
    px = a[:, :, 2:18].astype(np.int32)
    bits = (m[:, :, None] >> (15 - np.arange(16))) & 1
    out = np.zeros((n, 16, 16, 4), np.uint8)
    out[..., 0] = ((px >> 10) & 31) * 255 // 31
    out[..., 1] = ((px >> 5) & 31) * 255 // 31
    out[..., 2] = (px & 31) * 255 // 31
    out[..., 3] = np.where(bits == 1, 0, alpha)
    # 마젠타 RGB555 7d3f = 신4가 구4 그림을 남겨 둔 칩의 바탕(CHR#150 쓰러진 섀넌, CHR#187 루티스 공중제비).
    # 구4 투명 픽셀과 자리가 꼭 같고 마스크로는 불투명이라 신4 그대로 두면 분홍 네모가 된다 → 투명.
    out[..., 3] = np.where(px == 0x7d3f, 0, out[..., 3])
    return out


PAL = np.array(list(pal_brg()[:36]), np.float32).reshape(12, 3)
MAPS = {k: np.array([m[str(i)][0] for i in range(12)])
        for k, m in json.load(open(os.path.join(RES, '..', '구4_대응_스프라이트', 'recolor_maps.json')
                                   if not os.path.exists(os.path.join(RES, 'recolor_maps.json'))
                                   else os.path.join(RES, 'recolor_maps.json'))).items()}


# 오두막(신4 타일셋 1)의 색 → 푸른 오두막(타일셋 362, 진실의 섬 영상 D#59)의 색: 두 타일셋의 같은 픽셀로 맞춘 일차식
# (평균 오차 채널마다 3~6). 행 = 결과 R G B, 열 = 원래 R G B, 상수
HUT_BLUE = np.array([[0.129, 0.008, 0.019, -8.56],
                     [0.021, 0.368, 0.103, 1.28],
                     [0.063, -0.139, 0.865, 34.49]], np.float32)


def recolor(a, kind):
    """신4 색 → 가장 가까운 구4 색 → 회상판 색 (decisions.py 와 같은 식). hut = 푸른 오두막 색(HUT_BLUE)."""
    out = a.copy()
    if kind == 'hut':
        c = a[..., :3].astype(np.float32) @ HUT_BLUE[:, :3].T + HUT_BLUE[:, 3]
        out[..., :3] = np.clip(np.round(c), 0, 255).astype(np.uint8)
        return out
    d = ((a[..., :3].astype(np.float32)[..., None, :] - PAL) ** 2 * np.array([2, 4, 3])).sum(-1)
    out[..., :3] = PAL[MAPS[kind][d.argmin(-1)]].astype(np.uint8)
    return out


def parse_use(s):
    """'CHR#65 + 세피아 색 대응표 (사용자 결정)' -> ('CHR#65', 'sepia'); 구4 그림 -> None"""
    m = re.match(r'((?:CHR|COMMON|BATTLE)#\d+)', s.strip())
    if not m:
        return None
    v = 'sepia' if '세피아' in s else 'blue' if '파랑' in s else 'hut' if '푸른 오두막' in s else ''
    return m.group(1), v


def model_name(tag, v):
    if tag == '직접':                 # 스크립트가 만든 모델: v = 모델 이름
        return v
    return tag.replace('#', '_') + ('@' + v if v else '')


# ---- 시트 규칙
sheet = {}
for r in csv.DictReader(open(os.path.join(RES, 'mapping.tsv'), encoding='utf-8-sig'), delimiter='\t'):
    u = parse_use(r['사용'])
    if u:
        sheet[r['구4 시트']] = u
# 회상판: 신4 같은 회상판 모델이 있으면 그것, 없으면 일반 모델 + 색 대응표
for r in csv.DictReader(open(os.path.join(RES, 'recolor_variants.tsv'), encoding='utf-8-sig'), delimiter='\t'):
    k = r['구4 변형 시트']
    if not re.match(r'^[A-J]#\d+$|^DATA1\d#\d+$', k or ''):
        continue
    kind = 'sepia' if r['색'] == '세피아' else 'blue'
    if r['신4 같은 회상판 모델']:
        sheet[k] = (r['신4 같은 회상판 모델'], '')
    elif r['신4 일반 모델(원본의 대응)']:
        sheet[k] = (r['신4 일반 모델(원본의 대응)'], kind)
# 사용자 결정이 앞섬
obj = {}
for r in csv.DictReader(open(os.path.join(RES, '사용자_결정.tsv'), encoding='utf-8-sig'), delimiter='\t'):
    unit, where, old, use = r['단위'], r['장면·오브젝트'], r['구4 시트'], r['쓸 그림']
    u = parse_use(use)
    if unit == '시트':
        if u:
            sheet[old] = u
        else:
            sheet.pop(old, None)
    elif unit == '오브젝트':
        hits = re.findall(r'([A-J]#\d+) obj([\d·]+)', where)
        if hits:
            for sc, ns in hits:
                for n in ns.split('·'):
                    obj[(sc, int(n))] = u
        else:                                       # 'D#158·F#80 쓰는 선원 전부' = 시트 규칙
            for sh in re.split(r'\s*/\s*', old):
                sheet[sh] = u

# ---- 구4 같은 번호 타일의 그림이 아닌 칩 (모델 -> 칩 번호들)
OLD_CHIPS = {}
_oc = os.path.join(HERE, '옛_칩.tsv')
if os.path.exists(_oc):
    for r in csv.DictReader(open(_oc, encoding='utf-8-sig'), delimiter='\t'):
        ks = OLD_CHIPS.setdefault(r['신4 모델'].strip(), set())
        for part in r['칩'].split():
            a, _, b = part.partition('-')
            ks.update(range(int(a, 16), int(b or a, 16) + 1))

# ---- 모델 만들기
os.makedirs(OUT, exist_ok=True)
made = {}


def frames_of(tag):
    meta = os.path.join(RES, 'models', tag.replace('#', '_'), 'meta.json')
    tabs = [('COMMON#70', 0)]
    if os.path.exists(meta):
        tabs = [(t['table'], t['chip_base']) for t in json.load(open(meta, encoding='utf-8'))['tables']] or tabs
    seen, out = set(), []
    for t, base in tabs:
        if '#' not in t:            # old_X_N = 구4 표를 가운데 두 열에 넣은 것: 엔진이 구4 표로 바로 그림
            continue
        b = res4(t)
        if not b:
            continue
        v = struct.unpack('<%dH' % (len(b) // 2), b)
        for f in range(len(v) // 16):
            fr = tuple(x if x == 0xffff else x + base for x in v[f * 16:(f + 1) * 16])
            if fr not in seen and any(x != 0xffff for x in fr):
                seen.add(fr)
                out.append(fr)
    return out


# 파티 걷기 시트 COMMON#52+k(구4 전투 파티 DATA12#16+k 의 짝)에 신4 전투 시트 COMMON#72+k 의 칩을 뒤에 붙이고
# 그 표 COMMON#85+k 의 공격 프레임 16~23(방향 d = 왼·위·오른·아래 마다 16+2d 치켜듦, 17+2d 휘두름)을
# 'pose n' 줄로 쓴다. 엔진은 전투 애니를 끈 일반 공격에서만 이 자세를 그린다(battle.lua swing_poses).
POSE_SHEETS = {'COMMON#%d' % (52 + k): (72 + k, 85 + k) for k in range(13)}
POSES = range(16, 24)
# 걷기 시트에 더 붙이는 자세: 시트 -> 모듈. 엔진은 leader.lua 가 정한 때에만 그린다.
import douglas_grapple_model
import elysion_give_model
import lutis_shy_model
MORE_POSES = {'COMMON#59': douglas_grapple_model, 'COMMON#52': elysion_give_model.ERVIN, 'COMMON#64': elysion_give_model.MICHEL,
              'COMMON#62': lutis_shy_model}


def pose_lines(tag, n_base):
    """(덧붙일 칩, 'pose' 줄들). n_base = 원래 칩 수(16 단위로 올림한 자리부터 붙임)."""
    if tag not in POSE_SHEETS:
        return None, []
    sh, tb = POSE_SHEETS[tag]
    extra = chips_np(res4('COMMON#%d' % sh))
    base = (n_base + 15) // 16 * 16
    b = res4('COMMON#%d' % tb)
    v = struct.unpack('<%dH' % (len(b) // 2), b)
    lines = []
    for f in POSES:
        fr = v[f * 16:(f + 1) * 16]
        if any(x != 0xffff for x in fr):
            lines.append('pose %d ' % f + ' '.join('ffff' if x == 0xffff else '%04x' % (x + base) for x in fr))
    if tag in MORE_POSES:
        m = MORE_POSES[tag]
        extra = list(extra)
        for n, im in m.poses(chips_np(res4(m.SHEET)), res4(m.TABLE)).items():
            chips, fr = m.cut(im)
            lines.append('pose %d ' % n + ' '.join('ffff' if x is None else '%04x' % (x + base + len(extra)) for x in fr))
            extra += chips
        extra = np.array(extra)
    return (base, extra), lines


def make(u):
    tag, v = u
    name = model_name(tag, v)
    if name in made:
        return name
    b = res4(tag)
    if not b:
        print('없음', tag)
        made[name] = None
        return None
    a = chips_np(b)
    add, poses = pose_lines(tag, len(a))
    if add:
        base, extra = add
        a = np.concatenate([a, np.zeros((base - len(a), 16, 16, 4), np.uint8), extra])
    if v:
        a = recolor(a, v)
    n = len(a)
    im = np.zeros((16 * ((n + 15) // 16), 256, 4), np.uint8)
    for i in range(n):
        im[(i // 16) * 16:(i // 16) * 16 + 16, (i % 16) * 16:(i % 16) * 16 + 16] = a[i]
    Image.fromarray(im, 'RGBA').save(os.path.join(OUT, name + '.png'))
    with open(os.path.join(OUT, name + '.frames'), 'w', newline='\n') as f:
        if OLD_CHIPS.get(tag):
            f.write('old ' + ' '.join('%04x' % k for k in sorted(OLD_CHIPS[tag])) + '\n')
        for fr in frames_of(tag):
            f.write(' '.join('%04x' % x for x in fr) + '\n')
        for line in poses:
            f.write(line + '\n')
    made[name] = n
    return name


# ---- 신4 가 다시 그리지 않은 시트를 신4 그림으로 짜 맞춘 모델 (만드는 스크립트의 write(OUT) → 이름, 시트들)
import sick_lutis_model
for _name, _sheets in sick_lutis_model.write(OUT):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)
import bowsprit_model
for _name, _sheets in bowsprit_model.write(LIB, OUT, lambda i: chips_np(res4('CHR#%d' % i))):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)
import boat_ervin_model
for _name, _sheets in boat_ervin_model.write(OUT, lambda t: chips_np(res4(t))):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)
import lift_ervin_model
for _name, _sheets in lift_ervin_model.write(OUT, lambda i: chips_np(res4('CHR#%d' % i))):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)
import taoje_model
_name, _objs = taoje_model.write(OUT, lambda i: chips_np(res4('CHR#%d' % i)))
made[_name] = 1
for _o in _objs:
    obj[_o] = ('직접', _name)
import young_miner_model
_name, _objs = young_miner_model.write(OUT, lambda i: chips_np(res4('CHR#%d' % i)))
made[_name] = 1
for _o in _objs:
    obj[_o] = ('직접', _name)
import maze_beam_model
_name, _objs = maze_beam_model.write(OUT, lambda t: chips_np(res4(t)), res4)
made[_name] = 1
for _o in _objs:
    obj[_o] = ('직접', _name)
import yuyami_stone_model
_name, _objs = yuyami_stone_model.write(LIB, OUT)
made[_name] = 1
for _o in _objs:
    obj[_o] = ('직접', _name)
import cave_acts_model
from common import old_rec
_name, _objs = cave_acts_model.write(OUT, lambda t: chips_np(res4(t)), res4, old_rec)
made[_name] = 1
for _o in _objs:
    obj[_o] = ('직접', _name)
import oscar_helm_model
for _name, _sheets in oscar_helm_model.write(OUT, lambda i: chips_np(res4('CHR#%d' % i))):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)
import raytol_sleep_model
for _name, _sheets in raytol_sleep_model.write(OUT, lambda t: chips_np(res4(t)), res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)
import kneel_ervin_model
for _name, _sheets in kneel_ervin_model.write(OUT, lambda i: chips_np(res4('CHR#%d' % i))):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import bed_lutis_model
for _name, _sheets in bed_lutis_model.write(LIB, OUT, lambda t: chips_np(res4(t)), res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import fallen_shannon_model
for _name, _sheets in fallen_shannon_model.write(OUT, lambda t: chips_np(res4(t)), frames_of):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import fallen_ervin_model
for _name, _sheets in fallen_ervin_model.write(OUT, lambda t: chips_np(res4(t)), res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import hut_wake_model
for _name, _sheets in hut_wake_model.write(OUT, lambda t: chips_np(res4(t)), res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import shannon_bow_model
for _name, _sheets in shannon_bow_model.write(OUT, lambda i: chips_np(res4('CHR#%d' % i))):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import madram_stab_model
for _name, _sheets in madram_stab_model.write(OUT, lambda t: chips_np(res4(t)), res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import cart_riders_model
for _name, _sheets in cart_riders_model.write(OUT):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import waiting_party_model
for _name, _sheets in waiting_party_model.write(OUT):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import wakura_model
from common import old_np
for _name, _sheets in wakura_model.write(OUT, lambda i: chips_np(res4('CHR#%d' % i)), old_np):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import mile_soulless_model
for _name, _sheets in mile_soulless_model.write(OUT, lambda t: chips_np(res4(t)), old_np):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import michel_reveal_model
for _name, _sheets in michel_reveal_model.write(OUT, lambda t: chips_np(res4(t)), old_np, old_rec, res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import elysion_model
for _name, _sheets in elysion_model.write(OUT, lambda t: chips_np(res4(t)), old_np, old_rec, res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import sinbo_model
for _name, _sheets in sinbo_model.write(OUT, lambda t: chips_np(res4(t)), old_np, res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import bolgade_cast_model
for _name, _sheets in bolgade_cast_model.write(OUT, lambda t: chips_np(res4(t)), old_np, old_rec, res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import scene_acts_model
for _name, _sheets in scene_acts_model.write(OUT, lambda t: chips_np(res4(t)), res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

import elysion_forge_model
elysion_forge_model.write(LIB, OUT, lambda t: chips_np(res4(t)), res4)
elysion_give_model.write_sound(LIB, OUT)

import battle_fx_model
for _name, _sheets in battle_fx_model.write(OUT, lambda t: chips_np(res4(t)), res4):
    made[_name] = 1
    for _sh in _sheets:
        sheet[_sh] = ('직접', _name)

lines = ['# Lantern sprite pack: 구4 sheets drawn with 신4 models (made by make_pack.py)']
for (sc, n), u in sorted(obj.items()):
    if u and make(u):
        lines.append('obj\t%s\t%d\t%s' % (sc, n, model_name(*u)))
for sh, u in sorted(sheet.items()):
    if u and make(u):
        lines.append('sheet\t%s\t%s' % (sh, model_name(*u)))
open(os.path.join(OUT, 'sprites.tsv'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
print('시트 %d, 오브젝트 %d, 모델 %d' % (sum(1 for l in lines if l.startswith('sheet')),
                                    sum(1 for l in lines if l.startswith('obj')), sum(1 for x in made.values() if x)))
