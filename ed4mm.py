#!/usr/bin/env python3
"""구4 모드 매니저 핵심 (UI 없이도 씀).

- 모드 = 폴더 하나 + mod.toml (원본 DAT 없음, "어디를 어떻게 바꾸는지"만).
- 원본(바닐라) DAT 를 한 번 읽어 켜 둔 모드를 순서대로 모두 적용한 뒤, 바뀐 DAT 만 한 번에 쓴다.
- 같은 장면에 NPC 를 더하는 모드끼리는 함께 들어간다(표를 차례로 늘림).
- [[tile]] 은 원본에서 찾은 자리를 앞 모드가 이미 바꿨으면 "충돌"로 알린다.
- 게임 폴더에 설치할 때는 바뀌는 DAT 의 원본을 매니저 백업 폴더에 먼저 보관하고, "원래대로"로 되돌린다.

CLI:
  python ed4mm.py check   <원본 ED4 폴더> <모드 폴더> [<모드 폴더>...]
  python ed4mm.py build   <원본 ED4 폴더> <출력 폴더> [--conf <설정.json>] [--lantern] <모드 폴더>...
                     --conf: 그 설정의 text_choice(대사 충돌마다 고른 모드)로 빌드
                     --lantern: Lantern 용 묶음 — 모드 글마다 글 키를 붙이고 모드 언어 표를 lang\\ 에 (copy_langs)
  python ed4mm.py install            ed4mm_설정.json 의 게임 폴더·켜 둔 모드·순서대로 게임에 적용 (창의 "게임에 적용"과 같음)
  python ed4mm.py restore            매니저가 바꾼 DAT 를 바닐라로 되돌림
"""
import os, sys, struct, hashlib, tomllib, shutil, json, re, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ed4lib import decomp_record, mode0_chunk
from ed4pack import read_archive, build_archive, compress_mode0
from ed4scene import TRAILER, trailer, key_code, keyed_as, hook_body, body_labels, scene_signals, mem_byte, flat, enc_text_pages, norm_text_pages, text_speaker, plan_split, sub_units, SceneEdit, enc_text, enc_pages, hide_unless, talk_code, before_code, when_expr, find_texts, is_scene, text_warnings, expr_val, SpaceError

FILES = 'ABCDEFGHIJ'                      # 장면·타일셋 DAT (DATA_A~J)
ALL_FILES = list(FILES) + ['DATA10', 'DATA11', 'DATA12', 'DATA13']   # [[patch]] 로 고칠 수 있는 DAT 전부
# 구4 DOS 한국판(가장 널리 퍼진 판) 바닐라 SHA-1
VANILLA_SHA1 = {
    'DATA10': '7f521879f41269b090ab0f45802e14c845472a86', 'DATA11': '7e380f7475a3f5dd2e76f411c1b95d515e00a1fe',
    'DATA12': '30b8169f757033f3f33be45cea941e4670d9b29d', 'DATA13': 'a077d249d3f2e8661daca63be3854823178ef080',
    'A': '37341859404746495eaa21044a6c17ee6d1f66c8', 'B': '286868b6eddaa5b1594daff42be826c4b1b35a7b',
    'C': 'e76328ce2f0954acb9548efd422e7cb5f3d6db23', 'D': 'c3b294a703a57300027d96ab2007f525da371797',
    'E': 'ace22a541bc274013a90aef68ac9c50291fb0373', 'F': '31459e1647e9fb5d2c96400da158a8a42a23d89f',
    'G': 'ae14be806141ed922cd93d74b648de80c754950d', 'H': 'afc72e1f9e05ae9e2634d452648e00615b7933be',
    'I': 'c3a7bb701a2879d36fc0df1094203f34d99aa73f', 'J': '642206b3fd5fc7e32fa50db3ca4af0ed3b2070e5',
}
SUB_MAX = 5399              # 원본 보조 스크립트(op 5f 로 ds:0x93f8 에 불러 실행, 점프는 레코드 기준) 중 가장 큰 것 (D#92)
PLACE_REC = ('DATA12', 8)     # 지명표: 6바이트 칸(이름 위치, 지도 x, y) 100개 + 이름들. 압축된 채 [0xb3c]:0x1700 에 올라감
PLACE_NAME_MAX = 14            # 15바이트는 툴팁 창을 넘어감(게임 확인), 원본 최대 13(성스러운 미궁). ds:0x678 칸도 16바이트
PLACE_NAME_OK = 13             # 14바이트는 미확인 → 경고
COMP_MAX = {PLACE_REC: 0x600}  # 압축 레코드 한도: 0x1700 ~ 다음 세그먼트([0xb3e]) 0x1d00
RAW_RECS = {('DATA12', i) for i in range(326, 393)}   # 압축 안 된 레코드: 몬스터 표 64바이트씩 (이름 +46, glossary.py 도 그대로 읽음)
SCENE_MAX = 9245            # 원본 씬 중 가장 큰 것 (J#176). 씬은 ds:0xb660 에 올라가고 스택(SS=DS, 처음 SP=0xde60)이 그 위에서
                            # 아래로 자라므로 씬 + 스택 <= 0x2800(10240). 원본이 검증한 범위까지만 허용 (넘으면 오류)
TILESET_LEN = 32774
SPRITE_SLOT = 2048             # 시트 슬롯(뱅크) 하나 = 16타일 × 128바이트 (4플레인)
# 모드 영구 플래그(mod.toml flags = ["이름"]) 배정 칸. 플래그 n = ds:0x430+(n>>3) 비트 n&7 (cs:c9b9), ds:0~0xaff 가 세이브(cs:c353).
# 바닐라 스크립트가 쓰는 덩어리는 0x000·0x400·0x600·0x800·0xa00·0xc00·0xd00·0xe00(~0xe1e). ds:0x610 부터는 엔진 변수라
# 플래그는 0xeff 까지. 0xe40~0xeff(ds:0x5f8~0x60f)는 바닐라 스크립트의 플래그 검사·세우기·메모리 읽기가 없고 세이브 42개 모두 0.
# 0x100~0x3ff(ds:0x450~0x4af)도 비어 있음: 조건 검사(01 <플래그> 61 …)가 하나도 없고, 세이브 41개에서 비트가 하나도 안 섬,
# 엔진의 그 바이트 직접 참조 없음 (0x500·0x700·0x900·0xb00 덩어리도 같은 결과: Lantern 의 새 의뢰 상태가 씀, QUEST_POOL_LANTERN).
MOD_FLAG_POOL = list(range(0xe40, 0xe80)) + list(range(0x100, 0x3b8))     # 0xe80~0xeff(ds:0x600~0x60f)는 새 의뢰 상태 칸 (QUEST_EXT)
# 0x3b8~0x3f7(ds:0x4a7~0x4ae)은 Lantern 에서 장면 임시 플래그로 더 쓰는 칸 (ed4scene LOCAL_LANTERN).
# 0x3f8~0x3ff(ds:0x4af) 한 바이트는 장면 이동 표시(WARP_MARK): 옮기기 전에 번호를 넣고, 도착 장면 초기화가 그 번호면 자리를 바꾸고,
# 장면 스레드가 지운 뒤 이벤트를 부름. 장면을 불러도 지워지지 않는 칸이어야 함 (임시 플래그·신호 ds:0x430~0x435 는 cs:c3e3 이 지움).
# 알선소 의뢰. 표 = DATA12#9 (머리 8바이트 × 번호: u16 제목, u16 아이템 시작, u16 부제(뒤에 설명), u16 보수), 엔진이 의뢰 화면에서
# [0xb34] 세그먼트(타일셋 자리)에 올려 씀. 상태 = ds:0x8e0+q/2 의 4비트(cs:b82a 읽기, b846 쓰기; 0 없음 1 게시 2 진행 3 끝 5 취소),
# 받을 때 건넨 아이템 비트 = ds:0x920+q (cs:b5a3·b6f9). 0x920+q 뒤 ds:0x9a0 은 동료 번호 표(0x9a0~0x9ad), 0x9ae~0x9bf 는
# 엔진·스크립트 접근 없음·세이브 41개 모두 0 → 아이템 비트가 그 자리에 오는 0x8e~0x9f 를 씀. 0x7e·0x7f 는 바닐라 빈 번호.
# 0x80 이상의 상태는 엔진 패치(QUEST_EXT_PATCH)가 ds:0x5c0+q/2 (0x8e~0x9f → 0x607~0x60f)로 돌림.
QUEST_REC = ('DATA12', 9)
QUEST_POOL = [0x7e, 0x7f] + list(range(0x8e, 0xa0))
# Lantern 빌드에서만 더 쓰는 번호. 상태와 아이템 비트를 바닐라 스크립트가 안 쓰는 플래그 덩어리 0x500·0x700·0x900·0xb00
# (ds:0x4d0·0x510·0x550·0x590 부터 32바이트씩)에 둠 (엔진 lua/vm.lua job_addr). DOS 판에서는 못 씀.
QUEST_POOL_LANTERN = list(range(0x80, 0x8e)) + list(range(0xa0, 0xe7))
LANTERN_MADE = 'lantern-scenario-editor'   # mod.toml made_with: Lantern 에서만 쓰는 모드 (시나리오 에디터)
QUEST_MAX = TILESET_LEN         # 올라가는 자리 = 타일셋 세그먼트
QUEST_LIMITS = (16, 32, 32, 3)  # 바닐라 최대: 제목, 부제, 설명 한 줄 바이트, 설명 줄 수
QUEST_ITEMS_MAX = 8             # 아이템 비트 1바이트
# cs:b82a~b867 상태 읽기·쓰기를 같은 자리에서 다시 씀: 주소 계산(A1 b839 → A2 b85a)을 둘이 같이 쓰고 q >= 0x80 이면 -0x320.
QUEST_EXT_AT = 0xb82a
QUEST_EXT_EXPECT = bytes.fromhex('8bd133db8ad8d1eb8ac88aa7e00880e101c0e102d2ec80e40f8bcac38bd1bb0f0086d88acbd1eb80e101c0e102d3e0f6d02287e0080ac48887e0088bcac3')
QUEST_EXT_PATCH = bytes.fromhex(
    '8bd1' 'e80a00' '8a27' 'd2ec' '80e40f' '8bca' 'c3'           # b82a GET: mov dx,cx / call A1 / mov ah,[bx] / shr ah,cl / and ah,0f / mov cx,dx / ret
    '31db' '88c3' 'd1eb' '18c9' '80e104' 'eb14'                   # b839 A1: xor bx,bx / mov bl,al / shr bx,1 / sbb cl,cl / and cl,4 / jmp A2
    '8bd1' 'e8eeff' 'b00f' 'd3e0' 'f6d0' '2207' '0ac4' '8807' '8bca' 'c3'   # b846 SET: … and al,[bx] / or al,ah / mov [bx],al
    '81c3e008' '84c0' '7904' '81c3e0fc' 'c3'                      # b85a A2: add bx,0x8e0 / test al,al / jns +4 / add bx,-0x320 / ret
    'c3')
QUEST_ID_DUMMY = 0x7e
# 아이템. 기록표 = 엔진(DATA11#0) 데이터 세그먼트(파일 0xf480 = ds:0) 의 ds:0x420e, 번호마다 u16 기록 주소.
# 기록 = u16 이름 주소, u8 종류(80 무기 40 갑옷 20 방패 10 장신구 08 팔 수 있음 02 쓰는 도구), u8 쓰는 사람·무기 갈래(무기의 80 = 양손),
# u16 값, u8 쓸 때 마법, 장비만 u8 공격·방어력, u8 능력 둘(윗 4비트·아랫 4비트), s8 s8 그 보너스, 이름(00 끝).
# 바닐라가 안 쓰는 번호는 이름이 ITEMnnn 인 기록. 새 아이템의 기록은 그 기록들 자리에 놓고, 덮인 빈 번호는 ITEM_BLANK 의 기록을 가리키게 함.
ITEM_REC = ('DATA11', 0)
ITEM_DS = 0xf480
ITEM_TABLE = 0x420e
ITEM_POOL = [104, 105, 106, 111, 112, 113, 114, 118, 119, 122, 123, 124, 125, 137, 138, 139, 144, 145, 173]
ITEM_BLANK = 254
# Lantern 빌드에서만 더 쓰는 번호 (역시 이름이 ITEMnnn). 번호는 세이브의 가방·장비에 한 바이트로 남으므로 이보다 늘리려면 세이브 형식부터 바꿔야 함.
ITEM_POOL_LANTERN = list(range(220, 254))
# Lantern 빌드의 기록 자리: 데이터 세그먼트를 늘려 ds:0xb000 부터 (DOS 에서는 장면·스택 자리, Lantern 은 쓰지 않음. 0xe000 부터는 새 기술의 표 ART_AT)
ITEM_FAR = (0xb000, 0xe000)
# users: 장비를 쓸 수 있는 사람 (Lantern 전용). 기록의 +0x0b 에 u16 사람 비트, 이름은 그 뒤 +0x0d — 이름 주소가 +0x0d 인 장비면 무기 갈래 대신 이것을 봄
ITEM_USERS = ['어빈', '마일', '뮤즈', '마티', '루키어스', '엘레노아', '알쳄', '더글라스', '라엘', '콘로드', '루티스', '가웨인', '미첼']     # ds:0x2614
ITEM_KINDS = {'소드': (0x88, 0x02), '액스': (0x88, 0x04), '메이스': (0x88, 0x08), '나이프': (0x88, 0x10), '윕': (0x88, 0x20),
              '부메랑': (0x88, 0x40), '갑옷': (0x48, 0x7f), '방패': (0x28, 0x7f), '장신구': (0x18, 0x7f), '도구': (0x0a, 0x01), '중요': (0x00, 0x01)}
ITEM_STATS = ['공격력', '방어력', '기능력', '행동력', '마력', '마법방어', '정신력', '이동력']     # ds:0x2ce1
ITEM_NAME_MAX = 16              # 바닐라 최대
# 도구·중요 아이템 설명 = 보조 스크립트 DATA12#10 (번호 0xb6 까지): [0xb14] 로 갈라지는 op 03. 원래 글 자리를 그대로 두려고
# 새 갈래는 끝에 붙이고 원래 표의 기본 주소가 그리로 가게 함. 장비의 설명은 엔진이 기록에서 만듦.
ITEM_DESC_REC = ('DATA12', 10)
ITEM_DESC_HIGH = ('DATA12', 12)     # 번호 0xbd 부터의 설명 (같은 갈래표)
ITEM_DESC_MAX = 3452            # 같은 자리에 올라가는 DATA12#11 의 크기
ITEM_ID_DUMMY = ITEM_POOL[0]
FLAG_NAME = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
ITEM_REF = re.compile(r'^(?:[\w.-]+/)?[A-Za-z_][A-Za-z0-9_]*$')


def sha1_file(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def dat_name(f):
    """'D' -> DATA_D.DAT, 'DATA11' -> DATA11.DAT"""
    return ('DATA_%s.DAT' % f) if len(f) == 1 else (f + '.DAT')


def file_key(name):
    """mod.toml 의 file 값 ('DATA11', 'DATA_D', 'D', 'DATA_D.DAT') -> 내부 키 ('DATA11', 'D')"""
    n = name.upper().removesuffix('.DAT')
    if n.startswith('DATA_') and len(n) == 6:
        n = n[5]
    if n in FILES or n in ALL_FILES:
        return n
    raise ValueError('모르는 파일 "%s"' % name)


PARTY_SHEETS = {'party1': 1, 'party2': 2, 'party3': 3}   # 타일 시트 목록 rid 1~3 = 파티 k번째 자리 캐릭터 그림 (cs:7de2 [0x660+rid], 원본 D#34 (36,4,1)(40,4,2)(44,4,3))


def sheet_rid(v):
    """[[npc]] sheet/frames 값 -> 리소스 ID (파일 순번 << 12 | 레코드). 정수 = DATA12 레코드, "C#101" = 그 파일 레코드,
    "party1"~"party3" = 파티 그 자리 캐릭터 그림 (레코드 없음, 슬롯 4칸)."""
    if isinstance(v, bool):
        raise ValueError('시트 값 %r' % v)
    if v in PARTY_SHEETS:
        return PARTY_SHEETS[v]
    if isinstance(v, int):
        f, i = 'DATA12', v
    elif isinstance(v, str) and v.count('#') == 1:
        f, i = v.split('#')
        f, i = file_key(f), int(i)
    else:
        raise ValueError('시트 값 %r — 정수(DATA12 레코드) 또는 "C#101" 꼴' % (v,))
    if not 0 <= i < 0x1000:
        raise ValueError('시트 레코드 번호 %d' % i)
    return ALL_FILES.index(f) << 12 | i


def mode0_chunks(rec):
    """mode0 레코드의 덩어리들: [(압축 시작, 끝 표시 위치, 풀린 시작, 풀린 끝)]. 끝 표시 바이트 01 = 다음 덩어리 있음, 00 = 끝."""
    out, si, pos = [], 0, 0
    while si + 4 <= len(rec):
        o, nsi = mode0_chunk(rec, si)
        out.append((si, nsi, pos, pos + len(o)))
        pos += len(o)
        if nsi >= len(rec) or rec[nsi] == 0:
            break
        si = nsi + 1
    return out


def unpack(f, i, rec):
    """레코드 → 풀린 데이터. 압축 안 된 레코드(RAW_RECS)는 그대로."""
    return bytes(rec) if (f, i) in RAW_RECS else decomp_record(rec)


def recompress(orig_rec, new):
    """고친 풀린 데이터 new 를 다시 압축. 덩어리가 하나면 통째로, 여럿이면(DATA11#0 등) 바뀐 덩어리만 다시 압축하고
    나머지는 원본 압축 바이트를 그대로 둔다(덩어리 길이는 같아야 함). 결과는 반드시 풀어서 확인."""
    if orig_rec[2] != 0:
        raise ValueError('mode1 압축 레코드는 아직 다시 압축 못 함')
    chunks = mode0_chunks(orig_rec)
    if len(chunks) == 1:
        c = compress_mode0(new)
    else:
        if len(new) < chunks[-1][3]:
            raise ValueError('여러 덩어리 레코드는 줄일 수 없음')
        old = decomp_record(orig_rec)
        c = bytearray()
        for n, (cs, ce, ps, pe) in enumerate(chunks):
            last = n == len(chunks) - 1
            if last:
                pe = len(new)       # 늘어난 만큼은 마지막 덩어리에
            if old[ps:pe] == new[ps:pe]:
                c += orig_rec[cs:ce + 1] if not last else orig_rec[cs:]
                continue
            z = compress_mode0(new[ps:pe])
            _, zend = mode0_chunk(z, 0)
            c += z[:zend] + (orig_rec[ce:ce + 1] if not last else z[zend:])
        c = bytes(c) + (bytes(-len(c) % 32) if len(orig_rec) % 32 == 0 else b'')   # 파일 끝 레코드(32 배수 아님)는 원본처럼 채우지 않음
    if decomp_record(c) != bytes(new):
        raise ValueError('다시 압축한 결과가 맞지 않음 (덩어리가 앞 덩어리를 참조하는 듯)')
    return c


# ---------------------------------------------------------------- 모드 읽기
def table_ids(tables):
    """mod.toml 표 목록의 id 들 (문자열인 것만, 차례대로)."""
    return [x['id'] for x in tables if isinstance(x, dict) and isinstance(x.get('id'), str)] if isinstance(tables, list) else []


INSERT_MARKS = ('_ikey', '_gone')      # [[insert]] 가 끼운 쪽에 남기는 표시 (Lantern 글 키용, key_texts 가 뗌)


class Mod:
    def __init__(self, folder):
        self.folder = folder
        self.path = os.path.join(folder, 'mod.toml')
        if os.path.exists(self.path):
            with open(self.path, 'rb') as f:
                self.t = tomllib.load(f)
        else:
            self.t = {}          # 고친 DAT 만 넣은 폴더 (다른 사람 모드를 그대로 가져온 것)
        self.dats = dat_files(folder)
        self.id = self.t.get('id') or os.path.basename(folder)
        self.name = self.t.get('name', self.id)
        self.version = self.t.get('version', '')
        self.author = self.t.get('author', '')
        self.requires = self.t.get('requires', [])
        self.conflicts = self.t.get('conflicts', [])
        self.npcs = self.t.get('npc', [])
        self.tiles = self.t.get('tile', [])
        self.talks = self.t.get('talk', [])
        self.patches = self.t.get('patch', [])
        self.texts = self.t.get('text', [])
        self.places = self.t.get('place', [])
        self.objnames = self.t.get('obj_name', [])
        self.npcpos = self.t.get('npc_pos', [])
        self.records = self.t.get('record', [])
        self.sprites = self.t.get('sprite', [])
        self.page = self.t.get('page', [])      # 이 장면들은 한도와 상관없이 새 대사를 대사 페이지로 (시험·미리 아끼기)
        self.npcsheets = self.t.get('npc_sheet', [])
        self.touches = self.t.get('touch', [])
        self.hooks = self.t.get('hook', [])
        self.threads = self.t.get('thread', [])     # 장면 스레드(w9) 앞에 코드 + 쓰는 신호 값
        ent = self.t.get('room_enter', [])         # 방 단위 장면의 방에 들어올 때 스크립트(w18) 앞에 코드 — threads 에 섞어 같은 규칙으로
        self.n_enter = len(ent) if isinstance(ent, list) else 0
        if isinstance(self.threads, list) and isinstance(ent, list):
            self.threads = self.threads + [dict(x, _enter=True) if isinstance(x, dict) else x for x in ent]
        self.inserts = self.t.get('insert', [])     # 다른 모드 항목의 대사 사이에 끼우기 (splice_inserts)
        self.events = self.t.get('event', [])       # 장면 이동(warp) 뒤 도착 장면에서 바로 도는 이벤트
        self.act_warps = act_warps(folder)          # 대사 사이의 장면 이동 (lang\acts.tsv 의 warp, Lantern 전용)
        self.quests = self.t.get('quest', [])       # 새 알선소 의뢰 (번호는 매니저가 배정, {quest:id} = 1바이트)
        qids = [x.get('id') for x in self.quests if isinstance(x, dict) and isinstance(x.get('id'), str)] if isinstance(self.quests, list) else []
        self.quest_map = {x: QUEST_ID_DUMMY for x in qids}     # 검사용 임시 번호 (빌드 때 assign_quests 가 실제 번호로)
        self.items = self.t.get('item', [])         # 새 아이템 (번호는 매니저가 배정, {item:id} = 1바이트)
        self.item_map = {x: ITEM_ID_DUMMY for x in table_ids(self.items)}     # 검사용 임시 번호 (빌드 때 assign_items)
        self.monsters = self.t.get('monster', [])   # 새 몬스터 (번호는 매니저가 배정, battle.enemies 의 "monster:id")
        self.monster_map = {x: NewMonster(MONSTER_N) for x in table_ids(self.monsters)}     # 검사용 임시 번호 (빌드 때 assign_monsters)
        self.members = self.t.get('member', [])     # 원래 있던 동료 고치기 (who: 처음 능력치·성장률·마법·장비), 새 동료 (id: 번호는 매니저가 배정)
        self.member_map = {x: MEMBER_N for x in table_ids(self.members)}     # 검사용 임시 번호 (빌드 때 assign_members)
        self.magics = self.t.get('magic', [])       # 원래 있던 마법·기술 고치기 (edit: 위력·MP·사거리·이펙트), 몬스터의 새 기술 (id: 번호는 매니저가 배정)
        self.magic_map = {x: ART_FIRST for x in table_ids(self.magics)}     # 검사용 임시 번호 (빌드 때 assign_magics)
        # 영구 플래그 이름: when 의 "flag 이름", code·bytes·expect 의 {이름} → 매니저가 배정한 번호 (bind_flags)
        self.flag_names = self.t.get('flags', [])
        self._raw = {a: copy.deepcopy(getattr(self, a)) for a in self.FLAG_ATTRS}
        self._own = self._raw        # 끼우기 전의 제 항목
        self.flag_map = {}
        names = [x for x in self.flag_names if isinstance(x, str)] if isinstance(self.flag_names, list) else []
        self.bind_flags({x: MOD_FLAG_POOL[0] for x in names})     # 검사용 임시 번호 (빌드 때 실제 번호로 다시)
        readme = os.path.join(folder, 'README.md')
        self.readme = open(readme, encoding='utf-8').read() if os.path.exists(readme) else ''

    FLAG_ATTRS = ('npcs', 'tiles', 'talks', 'patches', 'texts', 'places', 'objnames', 'npcpos', 'records', 'sprites', 'npcsheets', 'touches', 'hooks', 'threads', 'events')
    FLAG_REF = re.compile(r'\{(local:|npc:|npcaddr:|npcmem:|quest(?:val)?:(?:[\w.-]+/)?|item:(?:[\w.-]+/)?|member:(?:[\w.-]+/)?)?([A-Za-z_][A-Za-z0-9_]*)(?:\+(0x[0-9a-fA-F]+|\d+))?\}')
    FLAG_WHEN = re.compile(r'\bflag\s+(local:|npc:)?([A-Za-z_][A-Za-z0-9_]*)')
    LOCAL_DUMMY = 0x27

    def bind_flags(self, fmap, locals_=None, npcs_=None):
        """원래 항목(self._raw)에서 플래그 이름을 번호로 바꿔 self.talks 등을 다시 만든다.
        code·bytes·expect·when·body 문자열과 [[touch]] pages 의 16진 항목: {이름} → 식 값 바이트(16진), when 의 "flag 이름" → "flag 0x번호".
        local:이름 = 장면 임시 플래그 — 항목의 scene 별로 locals_[(scene, 이름)] (None = 검사용 임시 번호).
        npc:id = 이 모드 [[npc]] id 의 오브젝트 번호 — speaker·face_obj·npc 값 "npc:id" → 정수, 16진 {npc:id} → 1바이트. npcs_[(scene, id)] (None = 검사용 1).
        16진 {npcaddr:id+N} → 그 오브젝트 구조체(ds:0x20+16k) +N 주소를 식 수 값으로 (04 <주소> <값> 72 의 넣을 곳),
        {npcmem:id+N} → 그 바이트 읽기 식 (80|상위, 하위). N = 0~15, 생략 = 0."""
        self.flag_map = dict(fmap)
        self.flag_errors = set()
        self._binding = (dict(fmap), locals_, npcs_)
        ids = {n.get('id') for n in self._raw['npcs'] if isinstance(n, dict) and n.get('id')}

        def npc_no(nm, scene):
            if npcs_ is None:
                if nm in ids:
                    return 1
            elif (scene, nm) in npcs_:
                return npcs_[(scene, nm)]
            self.flag_errors.add('npc:%s (이 모드 그 장면 [[npc]] 에 id 없음)' % nm)
            return None

        def look(m, scene):
            if m.group(1) == 'npc:':
                return None
            if m.group(1):
                if scene is None:
                    self.flag_errors.add('local:%s (scene 없는 항목)' % m.group(2))
                    return None
                return self.LOCAL_DUMMY if locals_ is None else locals_.get((scene, m.group(2)))
            n = fmap.get(m.group(2))
            if n is None:
                self.flag_errors.add(m.group(2))
            return n

        def sub(x, key=None, scene=None):
            if isinstance(x, dict):
                if key != 'warp':       # warp.scene 은 옮겨 갈 곳 — warp.code 의 토큰은 떠나는 장면 기준
                    scene = x.get('scene', scene) if isinstance(x.get('scene', scene), str) else scene
                return {k: sub(v, k, scene) for k, v in x.items() if self.keyed or k not in INSERT_MARKS}

            def hexval(m):
                kind, off = m.group(1), m.group(3)
                if kind and kind.startswith('quest'):    # quest: = 명령 인자 1바이트 (61·6a·7b 69), questval: = 식 수 값 (비교 등). 모드 id/id = 다른 모드의 의뢰
                    kind, other = kind.split(':')
                    n = getattr(self, 'quest_map', {}).get(other + m.group(2))
                    if n is None and other and not hasattr(self, 'quest_bound'):
                        n = QUEST_ID_DUMMY      # 혼자 검사할 때는 다른 모드를 모름
                    if n is None or off:
                        self.flag_errors.add('quest:%s%s (%s [[quest]] 의 id 가 아님%s)' % (other, m.group(2), '켜 둔 모드' if other else '이 모드', ', +오프셋 못 씀' if off else ''))
                        return m.group(0)
                    return '%02x' % n if kind == 'quest' else expr_val(n).hex(' ')
                if kind and kind.startswith('item'):        # 모드 id/id = 다른 모드의 아이템
                    other = kind[5:]
                    n = getattr(self, 'item_map', {}).get(other + m.group(2))
                    if n is None and other and not hasattr(self, 'item_bound'):
                        n = ITEM_ID_DUMMY       # 혼자 검사할 때는 다른 모드를 모름
                    if n is None or off:
                        self.flag_errors.add('item:%s%s (%s [[item]] 의 id 가 아님%s)' % (other, m.group(2), '켜 둔 모드' if other else '이 모드', ', +오프셋 못 씀' if off else ''))
                        return m.group(0)
                    return '%02x' % n
                if kind and kind.startswith('member'):      # 새 동료의 번호 1바이트. 모드 id/id = 다른 모드의 동료
                    other = kind[7:]
                    n = getattr(self, 'member_map', {}).get(other + m.group(2))
                    if n is None and other and not hasattr(self, 'member_bound'):
                        n = MEMBER_N            # 혼자 검사할 때는 다른 모드를 모름
                    if n is None or off:
                        self.flag_errors.add('member:%s%s (%s [[member]] 의 id 가 아님%s)' % (other, m.group(2), '켜 둔 모드' if other else '이 모드', ', +오프셋 못 씀' if off else ''))
                        return m.group(0)
                    return '%02x' % n
                if kind in ('npc:', 'npcaddr:', 'npcmem:'):
                    n = npc_no(m.group(2), scene)
                    if n is None:
                        return m.group(0)
                    if kind == 'npc:':
                        if off:
                            self.flag_errors.add('{%s} — +오프셋은 npcaddr:·npcmem: 에만' % m.group(0)[1:-1])
                            return m.group(0)
                        return '%02x' % n
                    o = int(off, 0) if off else 0
                    if not 0 <= o < 16:
                        self.flag_errors.add('{%s} — 오브젝트 구조체 오프셋은 0~15' % m.group(0)[1:-1])
                        return m.group(0)
                    a = 0x20 + 16 * n + o
                    return (expr_val(a) if kind == 'npcaddr:' else mem_byte(a)).hex(' ')
                if off:
                    self.flag_errors.add('{%s} — +오프셋은 npcaddr:·npcmem: 에만' % m.group(0)[1:-1])
                    return m.group(0)
                n = look(m, scene)
                return m.group(0) if n is None else expr_val(n).hex(' ')

            def whenval(m):
                n = look(m, scene)
                return m.group(0) if n is None else 'flag %#x' % n
            if isinstance(x, list) and key == 'pages':     # [[touch]] pages 의 16진 항목(문자열)만 — 줄 목록은 그대로
                return [self.FLAG_REF.sub(hexval, v) if isinstance(v, str) else sub(v, None, scene) for v in x]
            if isinstance(x, list):
                return [sub(v, key, scene) for v in x]
            if isinstance(x, str) and key == 'enemies' and x.startswith('monster:'):
                n = self.monster_map.get(x[8:])
                if n is None:
                    self.flag_errors.add('%s (이 모드 [[monster]] 의 id 가 아님)' % x)
                return x if n is None else n
            if isinstance(x, str) and key in ('speaker', 'face_obj', 'npc', 'obj') and x.startswith('npc:'):
                n = npc_no(x[4:], scene)
                return x if n is None else n
            if isinstance(x, str) and key in ('code', 'bytes', 'expect', 'when', 'body', 'thread'):
                if key == 'when':
                    x = self.FLAG_WHEN.sub(whenval, x)
                return self.FLAG_REF.sub(hexval, x)
            return x
        for a in self.FLAG_ATTRS:
            setattr(self, a, sub(self._raw[a]))
        if self.keyed:
            self.key_texts()

    keyed = False       # Lantern 빌드 (Build 가 켬): bind_flags 뒤 글마다 키를 붙임
    KEY_NAME = re.compile(r'^[A-Za-z0-9_.#:-]+$')

    def key_texts(self):
        """Lantern 빌드: 항목(key = "...")의 글마다 문자열 끝(00 앞)에 0c <모드 id>.<key>.<n>.
        n = 항목 안 글의 차례 (쪽마다, 16진 코드의 글 명령마다, NPC name·책 title). 한 텍스트에 이어진 쪽들은 첫 쪽의 키
        (enc_text). key 가 없는 항목의 글은 키 없이 들어가 Lantern 이 한국어 그대로 보임.
        [[text]] 의 첫 쪽 = "=" (바꾸는 원래 글의 키, apply_texts) — 원래 글의 번역을 이음."""
        self.key_warnings = []
        for a in self.FLAG_ATTRS:
            for x in getattr(self, a):
                if not isinstance(x, dict):
                    continue
                ek = x.get('key')
                n = [0]

                def nk(ek=ek, n=n, eq=a == 'texts'):
                    n[0] += 1
                    if eq and n[0] == 1:
                        return '='
                    return '%s.%s.%d' % (self.id, ek, n[0]) if ek else None

                def page(lines, nk=nk):
                    if lines and all(isinstance(ln, str) for ln in lines):
                        k = nk()
                        if k:
                            lines[-1] += '\x0c' + k

                def code(c, nk=nk, x=x):
                    new, why = key_code(c, nk)
                    if new is None:
                        if re.search(r'(^|\s)0f\s', c, re.I) and re.search(r'\b[bc][0-9a-f]\s+[a-f][0-9a-f]\b', c, re.I):
                            self.key_warnings.append('%s: 16진 코드의 글에 키를 못 붙임 (%s): %s' % (x.get('key') or x.get('scene'), why, c[:60]))
                        return c
                    return new

                def walk(v, nk=nk, page=page, code=code, n=n):
                    if isinstance(v, dict):
                        n[0] += v.pop('_gone', 0)          # [[insert]] replace 가 치운 쪽: 뒤 글의 번호는 그대로
                        ins = v.pop('_ikey', None)
                        if ins:                            # [[insert]] 로 끼운 쪽: 끼운 모드의 키
                            v['lines'][-1] += '\x0c' + ins
                            return
                        if ek and v is not x and isinstance(v.get('key'), str) and v.get('lines'):     # 쪽에 적은 key: 차례와 상관없는 번호
                            k = v['key']                   # "=B#57@03d9" 는 게임에 있는 글의 키, "=.n1.hi" 는 여러 항목이 함께 쓰는 이 모드의 키
                            v['lines'][-1] += '\x0c' + ('%s.%s.%s.1' % (self.id, ek, k) if k[0] != '=' else self.id + k[1:] + '.1' if k[1:2] == '.' else k[1:])
                            return
                        for k2 in list(v):
                            w = v[k2]
                            if k2 == 'lines' and isinstance(w, list):
                                page(w)
                            elif k2 in ('code', 'body', 'thread') and isinstance(w, str):
                                v[k2] = code(w)
                            elif k2 in ('pages', 'pages_repeat', 'body', 'thread') and isinstance(w, list):
                                for j, it in enumerate(w):
                                    if isinstance(it, list):
                                        page(it)
                                    elif isinstance(it, str):
                                        w[j] = code(it)
                                    else:
                                        walk(it)
                            elif k2 in ('expect', 'bytes', 'note', 'key', 'scene', 'scenes', 'id'):
                                continue
                            else:
                                walk(w)
                    elif isinstance(v, list):
                        for it in v:
                            walk(it)
                for k2 in ('name', 'title'):
                    if a in ('npcs', 'touches') and isinstance(x.get(k2), str) and x[k2]:
                        k = nk()
                        if k:
                            x[k2] += '\x0c' + k
                walk(x)

    def local_names(self):
        """local:이름 을 쓰는 (장면, 이름) 목록 (나오는 순서)."""
        out = []

        def walk(x, scene=None, key=None):
            if isinstance(x, dict):
                if key != 'warp':
                    scene = x.get('scene', scene) if isinstance(x.get('scene', scene), str) else scene
                for k, v in x.items():
                    walk(v, scene, k)
            elif isinstance(x, list):
                for v in x:
                    walk(v, scene)
            elif isinstance(x, str) and scene is not None:
                for nm in re.findall(r'local:([A-Za-z_][A-Za-z0-9_]*)', x):
                    if (scene, nm) not in out:
                        out.append((scene, nm))
        for a in self.FLAG_ATTRS:
            walk(self._raw[a])
        return out

    def flow_locals(self):
        """lang\\flow.tsv 가 쓰는 local:이름 → [(고친 장면, 이름, 상자를 둔 줄의 레코드들)]. note 칸 = 고친 장면."""
        p = os.path.join(self.folder, 'lang', 'flow.tsv')
        out = {}
        if os.path.exists(p):
            for l in open(p, encoding='utf-8-sig').read().split('\n')[1:]:
                c = l.rstrip('\r').split('\t')
                if len(c) > 2:
                    at = set(re.findall(r'\b([A-J]#\d+)[:@]', c[0] + ' ' + c[1]))
                    for nm in re.findall(r'(?:\b(?:flag|set) |\{)local:([A-Za-z_]\w*)', c[1]):
                        out.setdefault((c[2], nm), set()).update(at - {c[2]})
        return [(sc, nm, sorted(at)) for (sc, nm), at in out.items()]

    SUMMARY_EN = {'고친 DAT %d개': 'Modified DATs: %d', 'NPC %d명 추가': 'NPCs added: %d', '기존 NPC 대사 %d곳 덧붙임': 'Lines added to NPCs: %d',
                  '타일 그림 %d개 교체': 'Tiles replaced: %d', '장면 스레드 코드 %d곳': 'Scene thread code: %d', '방 들어올 때 코드 %d곳': 'Room-enter code: %d', '원본 자리 걸기 %d곳': 'Hooks: %d',
                  '영구 플래그 %d개': 'Flags: %d', '대사 %d곳 고침': 'Lines edited: %d', '다른 모드 대사 사이에 %d곳 끼움': 'Lines inserted into other mods: %d', '새 조형 %d개': 'New sprites: %d',
                  'NPC 모습 %d곳 바꿈': 'NPC looks changed: %d', '조사 자리 %d곳 추가': 'Examine spots added: %d', '새 레코드 %d개': 'New records: %d',
                  'NPC 자리 %d곳 바꿈': 'NPCs moved: %d', '이름표 %d곳 고침': 'Name tags edited: %d', '지명 %d개 고침': 'Place names edited: %d',
                  '바이트 패치 %d곳': 'Byte patches: %d', '새 의뢰 %d개': 'New quests: %d', '새 아이템 %d개': 'New items: %d', '새 몬스터 %d종': 'New monsters: %d', '원래 몬스터 %d종 고침': 'Monsters edited: %d', '새 동료 %d명': 'New party members: %d', '동료 %d명 고침': 'Party members edited: %d', '마법 %d개 고침': 'Spells edited: %d', '도착 이벤트 %d개': 'Arrival events: %d', '내용 없음': 'Empty', '%s %s번': '%s #%s'}

    def summary(self, lang='ko'):
        def t(k):
            return self.SUMMARY_EN.get(k, k) if lang == 'en' else k
        out = []

        def add(k, n, detail=None):
            out.append(t(k) % n + (' (%s)' % detail if detail is not None else ''))
        if self.dats:
            add('고친 DAT %d개', len(self.dats), ', '.join(dat_name(f)[:-4] for f, _ in self.dats))
        if self.npcs:
            add('NPC %d명 추가', len(self.npcs), ', '.join(sorted({n['scene'] for n in self.npcs})))
        if self.talks:
            add('기존 NPC 대사 %d곳 덧붙임', len(self.talks), ', '.join(sorted({n['scene'] for n in self.talks if 'scene' in n})))
        if self.tiles:
            add('타일 그림 %d개 교체', len(self.tiles))
        if len(self.threads) > self.n_enter:
            add('장면 스레드 코드 %d곳', len(self.threads) - self.n_enter)
        if self.n_enter:
            add('방 들어올 때 코드 %d곳', self.n_enter)
        if self.hooks:
            add('원본 자리 걸기 %d곳', len(self.hooks), ', '.join(sorted({str(x.get('scene', '?')) for x in self.hooks if isinstance(x, dict)})))
        if isinstance(self.flag_names, list) and self.flag_names:
            add('영구 플래그 %d개', len(self.flag_names), ', '.join(map(str, self.flag_names)))
        if isinstance(self.quests, list) and self.quests:
            add('새 의뢰 %d개', len(self.quests), ', '.join(str(x.get('title', '?')) for x in self.quests if isinstance(x, dict)))
        if isinstance(self.items, list) and self.items:
            add('새 아이템 %d개', len(self.items), ', '.join(str(x.get('name', '?')) for x in self.items if isinstance(x, dict)))
        if isinstance(self.monsters, list) and self.monsters:
            new = [x for x in self.monsters if isinstance(x, dict) and 'edit' not in x]
            if new:
                add('새 몬스터 %d종', len(new), ', '.join(str(x.get('name', x.get('id', '?'))) for x in new))
            if len(new) < len(self.monsters):
                add('원래 몬스터 %d종 고침', len(self.monsters) - len(new))
        if isinstance(self.members, list) and self.members:
            new = [x for x in self.members if isinstance(x, dict) and 'id' in x]
            if new:
                add('새 동료 %d명', len(new), ', '.join(str(x.get('name', '?')) for x in new))
            if len(new) < len(self.members):
                add('동료 %d명 고침', len(self.members) - len(new), ', '.join(str(x.get('who', '?')) for x in self.members if isinstance(x, dict) and 'id' not in x))
        if isinstance(self.magics, list) and self.magics:
            new = [x for x in self.magics if isinstance(x, dict) and 'id' in x]
            if new:
                add('새 기술 %d개', len(new), ', '.join(str(x.get('name', '?')) for x in new))
            if len(new) < len(self.magics):
                add('마법 %d개 고침', len(self.magics) - len(new))
        if isinstance(self.events, list) and self.events:
            add('도착 이벤트 %d개', len(self.events), ', '.join(str(x.get('id', '?')) for x in self.events if isinstance(x, dict)))
        if self.texts:
            add('대사 %d곳 고침', len(self.texts))
        if isinstance(self.inserts, list) and self.inserts:
            add('다른 모드 대사 사이에 %d곳 끼움', len(self.inserts))
        if self.sprites:
            add('새 조형 %d개', len(self.sprites), ', '.join(str(x.get('id', '?')) for x in self.sprites))
        if self.npcsheets:
            add('NPC 모습 %d곳 바꿈', len(self.npcsheets), ', '.join(t('%s %s번') % (x.get('scene', '?'), x.get('obj', '?')) for x in self.npcsheets))
        if self.touches:
            add('조사 자리 %d곳 추가', len(self.touches), ', '.join(sorted({str(x.get('scene', '?')) for x in self.touches})))
        if self.records:
            add('새 레코드 %d개', len(self.records), ', '.join('%s#%s' % (x.get('file', '?'), x.get('index', '?')) for x in self.records))
        if self.npcpos:
            add('NPC 자리 %d곳 바꿈', len(self.npcpos), ', '.join(t('%s %s번') % (x.get('scene', '?'), x.get('obj', '?')) for x in self.npcpos))
        if self.objnames:
            add('이름표 %d곳 고침', len(self.objnames), ', '.join(str(x.get('name', '?')) for x in self.objnames))
        if self.places:
            add('지명 %d개 고침', len(self.places), ', '.join(str(x.get('name', '?')) for x in self.places))
        if self.patches:
            add('바이트 패치 %d곳', len(self.patches), ', '.join(sorted({'%s#%s' % (p.get('file', '?'), p.get('record', '?')) for p in self.patches})))
        return ' / '.join(out) or t('내용 없음')

    def _sheet_check(self, who, k, v, sprite_ok=True):
        """sheet 값: 정수(DATA12) / "C#101" / [[sprite]] id (이 모드) / "모드id/조형id" (다른 모드) / "party1"~"party3"."""
        if v in PARTY_SHEETS:
            return [] if k == 'sheet' and sprite_ok else [('오류', '%s: %s 에는 파티원 그림을 못 씀' % (who, k))]
        if isinstance(v, str) and '#' not in v:
            if not sprite_ok:
                return [('오류', '%s: %s 에는 조형 id 를 못 씀' % (who, k))]
            if '/' in v or v in [x.get('id') for x in self.sprites]:
                return []
            return [('오류', '%s: %s: 이 모드에 "%s" 조형이 없음 (다른 모드 것은 "모드id/조형id")' % (who, k, v))]
        try:
            sheet_rid(v)
        except ValueError as e:
            return [('오류', '%s: %s: %s' % (who, k, e))]
        return []

    def _thread_check(self, who, n, labels):
        """[[npc]]·[[npc_pos]] 의 thread (자동 행동) 검사."""
        try:
            if not isinstance(n['thread'], list) or not n['thread']:
                raise ValueError('thread 는 항목 목록 (hook body 꼴)')
            if any(isinstance(it, dict) and 'label' not in it for it in n['thread']):
                raise ValueError('thread 에는 대사 표를 못 씀 (16진 문자열·{ label = .. } 만)')
            hook_body(n['thread'], extern=labels.get(n.get('scene'), {}), known=labels.get(n.get('scene'), {}))
        except (ValueError, TypeError, KeyError) as e:
            return [('오류', '%s thread: %s' % (who, e))]
        return []

    @staticmethod
    def _cond_check(who, n):
        out = []
        if 'chapter' in n:
            out.append(('오류', '%s: chapter 는 없어짐 — when 플래그로 (전장 = "not flag 0x54, not flag 0x53", 중장 = "flag 0x54, not flag 0x53", 종장 = "flag 0x53")' % who))
        if n.get('when'):
            try:
                when_expr(n['when'])
            except ValueError as e:
                out.append(('오류', '%s: %s' % (who, e)))
        return out

    @staticmethod
    def _warn(pages, max_lines=3):
        try:
            return text_warnings(pages, max_lines)
        except (ValueError, UnicodeEncodeError):
            return []      # 오류는 enc_text 검사에서 보고

    def validate_quests(self):
        msgs = []
        if not isinstance(self.quests, list):
            return [('오류', '[[quest]] 는 표 목록')]
        seen = set()
        lim_t, lim_s, lim_l, lim_n = QUEST_LIMITS
        for k, x in enumerate(self.quests, 1):
            who = '[[quest]] %s' % (x.get('id') if isinstance(x, dict) else k)
            if not isinstance(x, dict):
                msgs.append(('오류', '%s: 표가 아님' % who))
                continue
            for key in x:
                if key not in ('id', 'title', 'subtitle', 'desc', 'reward', 'items', 'note'):
                    msgs.append(('경고', '%s: 알 수 없는 키 "%s" (무시됨)' % (who, key)))
            q = x.get('id')
            if not isinstance(q, str) or not FLAG_NAME.match(q):
                msgs.append(('오류', '%s: id 는 영문·숫자·_ 이름' % who))
            elif q in seen:
                msgs.append(('오류', '%s: 같은 id 가 두 번' % who))
            seen.add(q)
            try:
                t = x['title'].encode('cp949')
                st = x.get('subtitle', '').encode('cp949')
                desc = x.get('desc', [])
                if isinstance(desc, str):
                    desc = [desc]
                lines = [ln.encode('cp949') for ln in desc]
            except KeyError:
                msgs.append(('오류', '%s: title 이 없음' % who))
                continue
            except (AttributeError, TypeError):
                msgs.append(('오류', '%s: title·subtitle 은 문자열, desc 는 줄 목록' % who))
                continue
            except UnicodeEncodeError as e:
                msgs.append(('오류', '%s: 한글 코드(cp949)로 못 쓰는 글자 %s' % (who, e.object[e.start:e.end])))
                continue
            if any(c < 0x20 for b in [t, st] + lines for c in b):
                msgs.append(('오류', '%s: 제어 문자는 못 씀 (설명 줄바꿈은 desc 줄 목록으로)' % who))
            if not t:
                msgs.append(('오류', '%s: title 이 비었음' % who))
            if len(t) > lim_t:
                msgs.append(('경고', '%s: 제목 %d바이트 — 바닐라 최대 %d' % (who, len(t), lim_t)))
            if len(st) > lim_s:
                msgs.append(('경고', '%s: 부제 %d바이트 — 바닐라 최대 %d' % (who, len(st), lim_s)))
            if len(lines) > lim_n or any(len(ln) > lim_l for ln in lines):
                msgs.append(('경고', '%s: 설명은 바닐라 최대 %d줄·한 줄 %d바이트' % (who, lim_n, lim_l)))
            r = x.get('reward', 0)
            if not isinstance(r, int) or isinstance(r, bool) or not 0 <= r <= 0xffff:
                msgs.append(('오류', '%s: reward 는 0~65535' % who))
            it = x.get('items', [])
            if not isinstance(it, list) or not all(isinstance(v, str) and ITEM_REF.match(v) or isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 0xff for v in it):
                msgs.append(('오류', '%s: items 는 아이템 번호(1~255)나 [[item]] 의 id("모드 id/id" = 다른 모드의 것) 목록' % who))
            elif any(isinstance(v, str) and '/' not in v and v not in table_ids(self.items) for v in it):
                msgs.append(('오류', '%s: items 의 %s 가 이 모드 [[item]] 의 id 가 아님' % (who, ', '.join(v for v in it if isinstance(v, str) and '/' not in v and v not in table_ids(self.items)))))
            elif len(it) > QUEST_ITEMS_MAX:
                msgs.append(('오류', '%s: items 는 %d개까지' % (who, QUEST_ITEMS_MAX)))
        most = len(QUEST_POOL) + len(QUEST_POOL_LANTERN)
        if len(self.quests) > most:
            msgs.append(('오류', '[[quest]] 가 너무 많음 (%d개, 최대 %d)' % (len(self.quests), most)))
        return msgs

    def validate_items(self):
        msgs = []
        if not isinstance(self.items, list):
            return [('오류', '[[item]] 는 표 목록')]
        seen = set()

        def num(v, lo, hi):
            return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi
        for k, x in enumerate(self.items, 1):
            who = '[[item]] %s' % (x.get('id') if isinstance(x, dict) else k)
            if not isinstance(x, dict):
                msgs.append(('오류', '%s: 표가 아님' % who))
                continue
            for key in x:
                if key not in ('id', 'name', 'kind', 'two_handed', 'price', 'power', 'bonus', 'users', 'magic', 'desc', 'note'):
                    msgs.append(('경고', '%s: 알 수 없는 키 "%s" (무시됨)' % (who, key)))
            q = x.get('id')
            if not isinstance(q, str) or not FLAG_NAME.match(q):
                msgs.append(('오류', '%s: id 는 영문·숫자·_ 이름' % who))
            elif q in seen:
                msgs.append(('오류', '%s: 같은 id 가 두 번' % who))
            seen.add(q)
            desc = x.get('desc', [])
            if not isinstance(x.get('name'), str) or not x['name'] or not isinstance(desc, list) or not all(isinstance(ln, str) for ln in desc):
                msgs.append(('오류', '%s: name 은 문자열, desc 는 줄 목록' % who))
                continue
            try:
                nm = x['name'].encode('cp949')
                lines = [ln.encode('cp949') for ln in desc]
                if any(c < 0x20 for b in [nm] + lines for c in b):
                    msgs.append(('오류', '%s: 제어 문자는 못 씀 (설명 줄바꿈은 desc 줄 목록으로)' % who))
                if len(nm) > ITEM_NAME_MAX:
                    msgs.append(('경고', '%s: 이름 %d바이트 — 바닐라 최대 %d' % (who, len(nm), ITEM_NAME_MAX)))
                if len(lines) > 3 or any(len(ln) > 56 for ln in lines):
                    msgs.append(('경고', '%s: 설명은 3줄·한 줄 56바이트까지' % who))
            except UnicodeEncodeError as e:
                msgs.append(('오류', '%s: 한글 코드(cp949)로 못 쓰는 글자 %s' % (who, e.object[e.start:e.end])))
            if x.get('kind') not in ITEM_KINDS:
                msgs.append(('오류', '%s: kind 는 %s 가운데 하나' % (who, '·'.join(ITEM_KINDS))))
                continue
            bits = ITEM_KINDS[x['kind']][0]
            if not num(x.get('price', 0), 0, 0xffff) or not num(x.get('magic', 0), 0, 0xff) or not num(x.get('power', 0), 0, 0xff):
                msgs.append(('오류', '%s: price 는 0~65535, power·magic 은 0~255' % who))
            bn = x.get('bonus', {})
            if not isinstance(bn, dict) or len(bn) > 2 or not all(s in ITEM_STATS and num(v, -128, 127) for s, v in bn.items()):
                msgs.append(('오류', '%s: bonus 는 { 능력 = 값 } 둘까지, 능력은 %s, 값은 -128~127' % (who, '·'.join(ITEM_STATS))))
            if not bits & 0xf0 and (x.get('power') or bn):
                msgs.append(('오류', '%s: power·bonus 는 장비에만' % who))
            if bits & 0xf0 and desc:
                msgs.append(('경고', '%s: 장비의 설명은 엔진이 만들어 desc 는 안 보임 (무시됨)' % who))
            if x.get('two_handed') and not bits & 0x80:
                msgs.append(('오류', '%s: two_handed 는 무기에만' % who))
            us = x.get('users', [])
            if not isinstance(us, list) or 'users' in x and not us or not all(u in ITEM_USERS or u in table_ids(self.members) for u in us):
                msgs.append(('오류', '%s: users 는 쓸 수 있는 사람 이름 목록 (%s) 과 이 모드 [[member]] 의 id' % (who, '·'.join(ITEM_USERS))))
            elif us and not bits & 0xf0:
                msgs.append(('오류', '%s: users 는 장비에만' % who))
        most = len(ITEM_POOL) + len(ITEM_POOL_LANTERN)
        if len(self.items) > most:
            msgs.append(('오류', '[[item]] 이 너무 많음 (%d개, 최대 %d)' % (len(self.items), most)))
        return msgs

    def validate_members(self):
        if not isinstance(self.members, list):
            return [('오류', '[[member]] 는 표 목록')]
        msgs, seen = [], set()
        for k, x in enumerate(self.members, 1):
            new = isinstance(x, dict) and 'id' in x
            if not isinstance(x, dict) or not new and x.get('who') not in ITEM_USERS:
                msgs.append(('오류', '[[member]] %d: who 는 동료 이름 (%s), 새 동료는 id' % (k, '·'.join(ITEM_USERS))))
                continue
            q = x['id'] if new else x['who']
            who = '[[member]] %s' % q
            if q in seen:
                msgs.append(('오류', '%s: 같은 %s 두 번' % (who, 'id 가' if new else '동료를')))
            seen.add(q)
            msgs += [('경고', '%s: 알 수 없는 키 "%s" (무시됨)' % (who, key)) for key in x if key not in (('id', 'name', 'base', 'look', 'sprite', 'close', 'weapons') if new else ('who',)) + ('values', 'note')]
            if new:
                msgs += self.validate_new_member(x, who)
            vs = x.get('values', {} if new else None)
            if not isinstance(vs, dict) or not vs and not new:
                msgs.append(('오류', '%s: values = { 이름 = 값 } 이 있어야 함' % who))
                continue
            for key, v in vs.items():
                if key not in MEMBER_VALUES:
                    msgs.append(('오류', '%s: values 에 "%s" 는 없음 (%s)' % (who, key, '·'.join(MEMBER_VALUES))))
                elif key in MEMBER_GEAR and isinstance(v, str):
                    if v not in table_ids(self.items):
                        msgs.append(('오류', '%s: %s 의 %s 가 이 모드 [[item]] 의 id 가 아님' % (who, key, v)))
                elif not isinstance(v, int) or isinstance(v, bool) or not MEMBER_VALUES[key][3] <= v <= MEMBER_VALUES[key][4]:
                    msgs.append(('오류', '%s: %s 는 %d~%d' % ((who, key) + MEMBER_VALUES[key][3:])))
                elif not new and x['who'] == ITEM_USERS[0] and key in MEMBER_PROLOGUE:
                    msgs.append(('오류', '%s: %s 는 프롤로그의 답으로 정해져 고칠 수 없음' % (who, key)))
        return msgs

    def validate_new_member(self, x, who):
        msgs, q = [], x['id']
        if not isinstance(q, str) or not FLAG_NAME.match(q):
            msgs.append(('오류', '%s: id 는 영문·숫자·_ 이름' % who))
        try:
            nm = x['name'].encode('cp949') if isinstance(x.get('name'), str) else b''
            if not 1 <= len(nm) <= MEMBER_NAME_MAX or any(c < 0x20 for c in nm):
                msgs.append(('오류', '%s: name 은 1~%d바이트' % (who, MEMBER_NAME_MAX)))
        except UnicodeEncodeError as e:
            msgs.append(('오류', '%s: 한글 코드(cp949)로 못 쓰는 글자 %s' % (who, e.object[e.start:e.end])))
        for key in ('base', 'look'):
            if x.get(key) not in ITEM_USERS:
                msgs.append(('오류', '%s: %s 는 원래 동료 이름 (%s)' % (who, key, '·'.join(ITEM_USERS))))
        if 'sprite' in x and x['sprite'] not in [s.get('id') for s in self.sprites]:
            msgs.append(('오류', '%s: sprite "%s" 는 이 모드 [[sprite]] 의 id 가 아님' % (who, x['sprite'])))
        for e in ('.png', '.anim') if 'close' in x else ():
            if not os.path.isfile(os.path.join(self.folder, str(x['close']) + e)):
                msgs.append(('오류', '%s: 파일 없음 %s%s' % (who, x['close'], e)))
        ws = x.get('weapons', [])
        if not isinstance(ws, list) or not all(w in MEMBER_WEAPONS for w in ws):
            msgs.append(('오류', '%s: weapons 는 쓸 수 있는 무기 갈래 목록 (%s)' % (who, '·'.join(MEMBER_WEAPONS))))
        return msgs

    def validate_monsters(self):
        msgs = []
        if not isinstance(self.monsters, list):
            return [('오류', '[[monster]] 는 표 목록')]
        seen = set()
        for k, x in enumerate(self.monsters, 1):
            who = '[[monster]] %s' % (x.get('id', 'edit = %s' % x.get('edit')) if isinstance(x, dict) else k)
            if not isinstance(x, dict):
                msgs.append(('오류', '%s: 표가 아님' % who))
                continue
            for key in x:
                if key not in ('edit', 'look', 'values', 'magics', 'shares', 'note') + (() if 'edit' in x else ('id', 'base', 'name', 'sprite', 'close', 'elements', 'blow', 'heal', 'state')):
                    msgs.append(('경고', '%s: 알 수 없는 키 "%s" (무시됨)' % (who, key)))
            vs = x.get('values', {})
            if not isinstance(vs, dict):
                msgs.append(('오류', '%s: values 는 { 이름 = 값 }' % who))
            else:
                for key, v in vs.items():
                    if key not in MONSTER_VALUES:
                        msgs.append(('오류', '%s: values 에 "%s" 는 없음 (%s)' % (who, key, '·'.join(MONSTER_VALUES))))
                    elif not isinstance(v, int) or isinstance(v, bool) or not MONSTER_VALUES[key][2] <= v <= MONSTER_VALUES[key][3]:
                        msgs.append(('오류', '%s: %s 는 %d~%d' % ((who, key) + MONSTER_VALUES[key][2:])))
            if 'magics' in x:
                L = x['magics']
                if not isinstance(L, list) or not 1 <= len(L) <= MONSTER_MAGICS:
                    msgs.append(('오류', '%s: magics 는 쓰는 마법 1~%d개의 목록' % (who, MONSTER_MAGICS)))
                    L = []
                for v in L:
                    if isinstance(v, str) and ITEM_REF.match(v):
                        if '/' not in v and v not in self.magic_map:
                            msgs.append(('오류', '%s: magics 의 "%s" 는 이 모드 [[magic]] 의 id 가 아님' % (who, v)))
                    elif not isinstance(v, int) or isinstance(v, bool) or v not in MAGIC_ALL + [81]:
                        msgs.append(('오류', '%s: magics 는 마법 번호나 새 기술의 id (%s)' % (who, v)))
                if len(set(map(str, L))) < len(L):
                    msgs.append(('오류', '%s: magics 에 같은 마법이 두 번' % who))
                if isinstance(vs, dict) and '마법' in vs:
                    msgs.append(('오류', '%s: values 의 마법과 magics 는 하나만' % who))
            if 'shares' in x:
                W = x['shares']
                if not isinstance(W, list) or not isinstance(x.get('magics'), list) or len(W) != len(x['magics']) or not all(type(v) is int and 1 <= v <= MONSTER_SHARE for v in W):
                    msgs.append(('오류', '%s: shares 는 magics 와 같은 수의 1~%d 목록' % (who, MONSTER_SHARE)))
            if 'elements' in x and 'edit' not in x:
                P = x['elements']
                if not isinstance(P, dict) or not all(k in MONSTER_ELEMENTS and type(v) is int and 0 <= v <= MONSTER_TAKES for k, v in P.items()):
                    msgs.append(('오류', '%s: elements 는 { %s = 받는 피해(%%) 0~%d }' % (who, '·'.join(MONSTER_ELEMENTS), MONSTER_TAKES)))
            if 'heal' in x and 'edit' not in x and not (type(x['heal']) is int and 1 <= x['heal'] <= 100):
                msgs.append(('오류', '%s: heal 은 회복부터 살필 확률(%%) 1~100' % who))
            if 'state' in x and 'edit' not in x and not (type(x['state']) is int and 1 <= x['state'] <= 100):
                msgs.append(('오류', '%s: state 는 상태 기술부터 써 볼 확률(%%) 1~100' % who))
            if 'blow' in x and 'edit' not in x:
                if not any(isinstance(y, dict) and y.get('id') == x['blow'] and 'field' in y and not y.get('veil') and not y.get('stop') for y in self.magics):
                    msgs.append(('오류', '%s: blow 는 field 가 있는 이 모드 [[magic]] 의 id (%s)' % (who, x['blow'])))
            if 'edit' in x:
                q = 'edit = %s' % x['edit']
                if q in seen:
                    msgs.append(('오류', '%s: 같은 몬스터를 두 번 고침' % who))
                seen.add(q)
                for key in ('edit', 'look') if 'look' in x else ('edit',):
                    v = x[key]
                    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < MONSTER_N:
                        msgs.append(('오류', '%s: %s 는 원래 몬스터 번호 0~%#x (적_무리_목록.md)' % (who, key, MONSTER_N - 1)))
                continue
            q = x.get('id')
            if not isinstance(q, str) or not FLAG_NAME.match(q):
                msgs.append(('오류', '%s: id 는 영문·숫자·_ 이름' % who))
            elif q in seen:
                msgs.append(('오류', '%s: 같은 id 가 두 번' % who))
            elif len('%s.%s.name' % (self.id, q)) >= MONSTER_LEN:
                msgs.append(('오류', '%s: 모드 id 와 id 가 너무 긺' % who))
            seen.add(q)
            for key in ('base', 'look'):
                v = x.get(key)
                if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < MONSTER_N:
                    msgs.append(('오류', '%s: %s 는 원래 몬스터 번호 0~%#x (적_무리_목록.md)' % (who, key, MONSTER_N - 1)))
            if 'sprite' in x and x['sprite'] not in [s.get('id') for s in self.sprites]:
                msgs.append(('오류', '%s: sprite "%s" 는 이 모드 [[sprite]] 의 id 가 아님' % (who, x['sprite'])))
            for e in ('.png', '.anim') if 'close' in x else ():
                if not os.path.isfile(os.path.join(self.folder, str(x['close']) + e)):
                    msgs.append(('오류', '%s: 파일 없음 %s%s' % (who, x['close'], e)))
            if 'name' in x:
                try:
                    nm = x['name'].encode('cp949') if isinstance(x['name'], str) else b''
                    if not 1 <= len(nm) <= MONSTER_NAME_MAX or any(c < 0x20 for c in nm):
                        msgs.append(('오류', '%s: name 은 1~%d바이트' % (who, MONSTER_NAME_MAX)))
                except UnicodeEncodeError as e:
                    msgs.append(('오류', '%s: 한글 코드(cp949)로 못 쓰는 글자 %s' % (who, e.object[e.start:e.end])))
        return msgs

    def validate_magics(self):
        msgs = []
        if not isinstance(self.magics, list):
            return [('오류', '[[magic]] 은 표 목록')]
        seen = set()
        for k, x in enumerate(self.magics, 1):
            new = isinstance(x, dict) and 'id' in x
            q = x.get('id' if new else 'edit') if isinstance(x, dict) else None
            if new:
                if 'edit' in x or not isinstance(q, str) or not FLAG_NAME.match(q):
                    msgs.append(('오류', '[[magic]] %d: id 는 영문·숫자·_ 이름이고 edit 와 함께 못 씀' % k))
                    continue
                who = '[[magic]] %s' % q
                if not isinstance(x.get('base'), int) or isinstance(x['base'], bool) or x['base'] not in [*MAGIC_FX, *MAGIC_AID, *MAGIC_STATE]:
                    msgs.append(('오류', '%s: base 는 바탕이 되는 공격 마법의 번호 10~47 이나 회복 마법의 5·6, 상태 마법의 %s' % (who, '·'.join(map(str, MAGIC_STATE)))))
                try:
                    nm = x['name'].encode('cp949') if isinstance(x.get('name'), str) else b''
                    if not 1 <= len(nm) <= ART_NAME_MAX or any(c < 0x20 for c in nm):
                        msgs.append(('오류', '%s: name 은 1~%d바이트' % (who, ART_NAME_MAX)))
                except UnicodeEncodeError as e:
                    msgs.append(('오류', '%s: 한글 코드(cp949)로 못 쓰는 글자 %s' % (who, e.object[e.start:e.end])))
            elif not isinstance(q, int) or isinstance(q, bool) or q not in MAGIC_ALL:
                msgs.append(('오류', '[[magic]] %d: edit 는 원래 마법 번호 (1~6, 10~47, 50~80)' % k))
                continue
            else:
                who = '[[magic]] edit = %d' % q
            if q in seen:
                msgs.append(('오류', '%s: 같은 마법을 두 번 고침' % who))
            seen.add(q)
            aid = new and x.get('base') in (*MAGIC_AID, *MAGIC_STATE)      # 공격이 아닌 것
            low = lambda key: 0 if new and key == '사거리' and (x.get('base') == 5 or 'field' in x and not x.get('hand') and not x.get('drain')) else MAGIC_VALUES[key][1]      # 0 = 자기에게만(5), 상대 모두(공격), 불러내기(6)
            for key in x:
                if key not in ('edit', 'values', 'effect', 'close', 'note') + (('id', 'base', 'name', 'field', 'hand', 'slow', 'anyone', 'drain', 'rush', 'ills', 'line', 'mp', 'nameless', 'veil', 'stop') if new else ()):
                    msgs.append(('경고', '%s: 알 수 없는 키 "%s" (무시됨)' % (who, key)))
            vs = x.get('values', {})
            if not isinstance(vs, dict):
                msgs.append(('오류', '%s: values 는 { 이름 = 값 }' % who))
            else:
                for key, v in vs.items():
                    if key not in MAGIC_VALUES:
                        msgs.append(('오류', '%s: values 에 "%s" 는 없음 (%s)' % (who, key, '·'.join(MAGIC_VALUES))))
                    elif not isinstance(v, int) or isinstance(v, bool) or not low(key) <= v <= MAGIC_VALUES[key][2]:
                        msgs.append(('오류', '%s: %s 는 %d~%d' % (who, key, low(key), MAGIC_VALUES[key][2])))
            if 'effect' in x or 'close' in x:
                if aid or not new and q not in MAGIC_FX:
                    msgs.append(('오류', '%s: 전투 장면의 이펙트가 있는 것은 10~47' % who))
                if 'effect' in x and 'close' in x:
                    msgs.append(('오류', '%s: effect 와 close 는 하나만' % who))
            if 'effect' in x and (not isinstance(x['effect'], int) or isinstance(x['effect'], bool) or x['effect'] not in MAGIC_FX):
                msgs.append(('오류', '%s: effect 는 이펙트를 가져올 마법의 번호 10~47' % who))
            for e in ('.png', '.anim') if 'close' in x else ():
                if not os.path.isfile(os.path.join(self.folder, str(x['close']) + e)):
                    msgs.append(('오류', '%s: 파일 없음 %s%s' % (who, x['close'], e)))
            if new and 'hand' in x and (not isinstance(x['hand'], bool) or aid):
                msgs.append(('오류', '%s: hand 는 true (힘으로 때리는 기술, 바탕이 공격 마법일 때만)' % who))
            if new and 'slow' in x and (not isinstance(x['slow'], bool) or x.get('hand') or aid and x['base'] != MAGIC_SLOW):
                msgs.append(('오류', '%s: slow 는 true (맞으면 느려짐. 바탕이 공격 마법이거나 %d 일 때만)' % (who, MAGIC_SLOW)))
            if new and 'anyone' in x and (not isinstance(x['anyone'], bool) or x.get('base') not in MAGIC_STATE and not x.get('hand')):
                msgs.append(('오류', '%s: anyone 은 true (바탕이 상태 마법이면 사거리 안의 아무에게나, hand 면 상대 가운데 아무에게나)' % who))
            if new and 'drain' in x and (not isinstance(x['drain'], bool) or x.get('hand') or aid):
                msgs.append(('오류', '%s: drain 은 true (준 피해만큼 쓴 쪽의 HP 가 참. 바탕이 공격 마법일 때만)' % who))
            if new and 'rush' in x and (not isinstance(x['rush'], bool) or x['rush'] and not (x.get('hand') is True and 'field' in x)):
                msgs.append(('오류', '%s: rush 는 true (달려들며 때리는 기술. hand = true 와 field 가 있을 때만)' % who))
            if new and 'ills' in x and not (x.get('hand') is True and 'field' in x and isinstance(x['ills'], dict) and set(x['ills']) == {'확률', '상태'} and type(x['ills']['확률']) is int and 1 <= x['ills']['확률'] <= 100
                                            and isinstance(x['ills']['상태'], list) and x['ills']['상태'] and all(v in MAGIC_ILLS for v in x['ills']['상태'])):
                msgs.append(('오류', '%s: ills 는 { 확률 = 1~100, 상태 = [%s] } (hand = true 와 field 가 있을 때만)' % (who, ', '.join('"%s"' % v for v in MAGIC_ILLS))))
            if new and 'line' in x and (not isinstance(x['line'], bool) or x['line'] and (aid or x.get('hand') or 'field' not in x)):
                msgs.append(('오류', '%s: line 은 true (바라보는 쪽 한 줄의 상대 모두. 바탕이 공격 마법이고 field 가 있을 때만)' % who))
            if new and 'mp' in x and (not isinstance(x['mp'], bool) or x['mp'] and not (x.get('base') == 5 and isinstance(vs, dict) and vs.get('사거리') == 0 and vs.get('위력'))):
                msgs.append(('오류', '%s: mp 는 true (HP 대신 자기 MP 를 회복. 바탕 5, 사거리 0, 위력 = 최대 MP 의 몇 %%)' % who))
            for key in ('veil', 'stop') if new else ():
                if key in x and (not isinstance(x[key], bool) or x[key] and not (x.get('base') == MAGIC_SLOW and isinstance(vs, dict) and vs.get('위력') and not any(x.get(y) for y in ('slow', 'anyone', 'veil' if key == 'stop' else 'stop')))):
                    msgs.append(('오류', '%s: %s 는 true (%s. 바탕 %d, 위력 = 느리게 하기의 몇 %% 동안)' % (who, key, '자기 모습을 감춤' if key == 'veil' else '같은 편 하나만 빼고 모두의 시간을 멈춤', MAGIC_SLOW)))
            if new and 'nameless' in x and not isinstance(x['nameless'], bool):
                msgs.append(('오류', '%s: nameless 는 true (게임에는 이름이 나오지 않음)' % who))
            for e in MAGIC_FIELD if new and 'field' in x else ():
                if not os.path.isfile(os.path.join(self.folder, str(x['field']) + e)):
                    msgs.append(('오류', '%s: 파일 없음 %s%s' % (who, x['field'], e)))
        return msgs

    def validate_events(self):
        """[[event]] 와 모든 warp 항목 검사: then 이 같은 장면의 이 모드 이벤트인지, 이벤트가 불리는지."""
        msgs = []
        if not isinstance(self.events, list):
            return [('오류', '[[event]] 는 표 목록')]
        evs = {}
        for k, x in enumerate(self.events, 1):
            who = '[[event]] %s' % (x.get('id') if isinstance(x, dict) else k)
            if not isinstance(x, dict):
                msgs.append(('오류', '%s: 표가 아님' % who))
                continue
            for key in x:
                if key not in ('id', 'scene', 'pages', 'note', 'key'):
                    msgs.append(('경고', '%s: 알 수 없는 키 "%s" (무시됨)' % (who, key)))
            q = x.get('id')
            if not isinstance(q, str) or not FLAG_NAME.match(q):
                msgs.append(('오류', '%s: id 는 영문·숫자·_ 이름' % who))
                continue
            if q in evs:
                msgs.append(('오류', '%s: 같은 id 가 두 번' % who))
            try:
                scene_key(x.get('scene'))
            except ValueError as e:
                msgs.append(('오류', '%s: %s' % (who, e)))
                continue
            evs[q] = x['scene']
            pages = x.get('pages')
            if not isinstance(pages, list) or not pages:
                msgs.append(('오류', '%s: pages 가 없음' % who))
                continue
            pg_text = [pg for pg in pages if isinstance(pg, dict) and not set(pg) & {'label', 'walk', 'warp', 'battle'}]
            msgs += [('경고', '%s: %s' % (who, w)) for w in self._warn(pg_text)]
            try:
                pgs, wks = talk_walks(talk_warps(pages))
                for w in wks:
                    walks_parts([w])
                hook_body(pgs, extern={}, known={})
            except (ValueError, UnicodeEncodeError) as e:
                msgs.append(('오류', '%s: %s' % (who, e)))
        warps = []
        for n in self.talks if isinstance(self.talks, list) else []:
            if isinstance(n, dict):
                warps += [('대사 덧붙이기 %s %s번' % (n.get('scene'), n.get('obj')), w) for w in page_warps(n.get('pages'))]
        for n in self.touches if isinstance(self.touches, list) else []:
            if isinstance(n, dict):
                warps += [('조사 자리 %s %s' % (n.get('scene'), n.get('pos')), w) for w in page_warps(n.get('pages'))]
        for n in self.hooks if isinstance(self.hooks, list) else []:
            if isinstance(n, dict):
                warps += [('걸기 %s' % n.get('scene'), w) for w in page_warps(n.get('body'))]
        for n in self.events:
            if isinstance(n, dict):
                warps += [('[[event]] %s' % n.get('id'), w) for w in page_warps(n.get('pages'))]
        lit = {w.get('then') for _, w in self.act_warps}         # Lantern 이 첫 대사 앞에서 스스로 밝힘 (lua/acts.lua)
        warps += [('대사 사이의 장면 이동 %s' % k, w) for k, w in self.act_warps]
        used = set()
        for who, w in warps:
            try:
                _, _, _, _, _, _, then = warp_parts(w)
            except ValueError as e:
                msgs.append(('오류', '%s: %s' % (who, e)))
                continue
            if then is None:
                continue
            used.add(then)
            if then not in evs:
                msgs.append(('오류', '%s: warp.then "%s" 이 이 모드 [[event]] id 가 아님' % (who, then)))
            elif evs[then] != w.get('scene'):
                msgs.append(('오류', '%s: warp.then "%s" 은 %s 이벤트인데 옮겨 가는 곳은 %s' % (who, then, evs[then], w.get('scene'))))
        for q, sc in evs.items():
            if q not in used:
                msgs.append(('경고', '[[event]] %s: 이 이벤트로 가는 warp(then) 이 없음 — 돌지 않음' % q))
            else:
                ev = next(x for x in self.events if isinstance(x, dict) and x.get('id') == q)
                code = ' '.join(pg.lower() for pg in ev.get('pages', []) if isinstance(pg, str))
                if q not in lit and not re.search(r'(^|\s)54\s+04(\s|$)', code) and not page_warps(ev.get('pages')):
                    msgs.append(('경고', '[[event]] %s: 화면이 어두운 채로 시작하는데 54 04 19 (밝히기)가 안 보임 — 화면이 계속 어두울 수 있음' % q))
        return msgs

    def validate_inserts(self):
        msgs = []
        if not isinstance(self.inserts, list):
            return [('오류', '[[insert]] 는 표 목록')]
        for k, x in enumerate(self.inserts, 1):
            who = '끼우기 %s' % (x.get('key', k) if isinstance(x, dict) else k)
            if not isinstance(x, dict):
                msgs.append(('오류', '%s: 표가 아님' % who))
                continue
            for q in x:
                if q not in ('key', 'mod', 'item', 'after', 'before', 'replace', 'pages', 'note'):
                    msgs.append(('경고', '%s: 알 수 없는 키 "%s" (무시됨)' % (who, q)))
            if any(not isinstance(x.get(q), str) or not x[q] for q in ('key', 'mod', 'item')):
                msgs.append(('오류', '%s: key·mod·item 이 있어야 함' % who))
            how = [q for q in ('after', 'before', 'replace') if q in x]
            if len(how) != 1 or not isinstance(x[how[0]], str) or len(x[how[0]]) < 2:
                msgs.append(('오류', '%s: after·before·replace 중 하나에 대사 글귀 (2자 이상)' % who))
            pages = x.get('pages')
            if not isinstance(pages, list) or not pages or any(
                    not isinstance(pg, dict) or not isinstance(pg.get('lines'), list) or not pg['lines']
                    or not all(isinstance(ln, str) for ln in pg['lines']) for pg in pages):
                msgs.append(('오류', '%s: pages 는 {speaker, lines} 목록 (코드만 있는 항목은 못 씀)' % who))
                continue
            if 'speaker' not in pages[0]:
                msgs.append(('오류', '%s: 첫 쪽에 speaker 가 있어야 함' % who))
        return msgs

    def validate(self):
        """빌드 전에 알 수 있는 문제: (등급, 메시지) 목록. 등급 = '오류' | '경고'"""
        msgs = []
        known = {'id', 'name', 'version', 'author', 'game', 'requires', 'conflicts', 'npc', 'tile', 'talk', 'patch', 'text', 'place', 'obj_name', 'npc_pos', 'record', 'sprite', 'npc_sheet', 'page', 'touch', 'flags', 'hook', 'thread', 'quest', 'item', 'monster', 'member', 'magic', 'event', 'room_enter', 'insert'}
        for k in self.t:
            if k not in known:
                msgs.append(('경고', '알 수 없는 항목 "%s" (무시됨)' % k))
        keys = {}        # key = 글 키 이름 (Lantern 이 언어 표에서 이 항목의 글을 찾는 열쇠, DOS 빌드는 안 씀)
        msgs += self.validate_inserts()
        for xs in [getattr(self, a) for a in self.FLAG_ATTRS] + [self.inserts if isinstance(self.inserts, list) else []]:
            for x in xs:
                if isinstance(x, dict) and 'key' in x:
                    if not isinstance(x['key'], str) or not self.KEY_NAME.match(x['key']):
                        msgs.append(('오류', 'key "%s": 영문·숫자·_ . # : - 만' % x['key']))
                    elif x['key'] in keys:
                        msgs.append(('오류', 'key "%s" 가 두 항목에' % x['key']))
                    else:
                        keys[x['key']] = True
        labels = {}      # 장면 -> 이 모드 블록(hook body·npc thread·touch pages·thread body)에 정의된 라벨 (다른 블록에서 {@이름} 으로 부름)
        for x in self.hooks + self.threads:
            if isinstance(x, dict) and isinstance(x.get('body'), list):
                labels.setdefault(x.get('scene'), {}).update((k, 0) for k in body_labels(x['body']))
        for x in self.npcs + self.npcpos:
            if isinstance(x, dict) and isinstance(x.get('thread'), list):
                labels.setdefault(x.get('scene'), {}).update((k, 0) for k in body_labels(x['thread']))
        for x in self.touches:
            if isinstance(x, dict) and touch_hooky(x.get('pages', [])):
                labels.setdefault(x.get('scene'), {}).update((k, 0) for k in body_labels(x['pages']))
        for n, x in enumerate(self.threads, 1):
            kind = '방 들어올 때' if isinstance(x, dict) and x.get('_enter') else '장면 스레드'
            who = '%s %s' % (kind, x.get('scene', n) if isinstance(x, dict) else n)
            if not isinstance(x, dict):
                msgs.append(('오류', '%s: [[thread]]·[[room_enter]] 표가 아님' % who))
                continue
            for k in x:
                if k not in ('scene', 'body', 'signals', 'note', '_enter', 'key'):
                    msgs.append(('경고', '%s: 알 수 없는 항목 "%s" (무시됨)' % (who, k)))
            if 'scene' not in x:
                msgs.append(('오류', '%s: scene 없음' % who))
            if 'body' not in x and 'signals' not in x:
                msgs.append(('오류', '%s: body 나 signals 가 있어야 함' % who))
            sg = x.get('signals', [])
            if not (isinstance(sg, list) and all(isinstance(v, int) and not isinstance(v, bool) and 1 <= v < 0x60 for v in sg)):
                msgs.append(('오류', '%s: signals 는 신호 값 목록 (1~0x5f)' % who))
            if 'body' in x:
                try:
                    if not isinstance(x['body'], list) or not x['body']:
                        raise ValueError('body 는 항목 목록')
                    hook_body(x['body'], extern=labels.get(x.get('scene'), {}), known=labels.get(x.get('scene'), {}))
                except (ValueError, TypeError, KeyError, UnicodeEncodeError) as e:
                    msgs.append(('오류', '%s: %s' % (who, e)))
        for n, x in enumerate(self.hooks, 1):
            who = '걸기 %s' % (x.get('scene', n) if isinstance(x, dict) else n)
            if not isinstance(x, dict):
                msgs.append(('오류', '%s: [[hook]] 표가 아님' % who))
                continue
            for k in x:
                if k not in ('scene', 'at', 'expect', 'body', 'note', 'key'):
                    msgs.append(('경고', '%s: 알 수 없는 항목 "%s" (무시됨)' % (who, k)))
            for k in ('scene', 'at', 'expect', 'body'):
                if k not in x:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            if any(k not in x for k in ('scene', 'at', 'expect', 'body')):
                continue
            try:
                if not isinstance(x['at'], int) or x['at'] < 0:
                    raise ValueError('at 은 원본 오프셋 정수 (예 0x1d70)')
                if len(bytes.fromhex(x['expect'])) < 3:
                    raise ValueError('expect 는 3바이트 이상 (앞 3바이트를 02 <블록> 으로 덮음)')
                if not isinstance(x['body'], list) or not x['body']:
                    raise ValueError('body 는 항목 목록')
                hook_body(talk_warps(x['body']), extern=labels.get(x.get('scene'), {}), known=labels.get(x.get('scene'), {}))
            except (ValueError, TypeError, KeyError, UnicodeEncodeError) as e:
                msgs.append(('오류', '%s: %s' % (who, e)))
            talks = [pg for pg in x['body'] if isinstance(pg, dict) and 'label' not in pg]
            msgs += [('경고', '%s: %s' % (who, w)) for w in self._warn(talks, 3)]
        fl = self.flag_names
        if not isinstance(fl, list) or not all(isinstance(x, str) and FLAG_NAME.match(x) for x in fl):
            msgs.append(('오류', 'flags 는 이름 목록 (영문·숫자·_, 숫자로 시작 안 함): 예 flags = ["m46_seen"]'))
        elif len(set(fl)) != len(fl):
            msgs.append(('오류', 'flags 에 같은 이름이 두 번 있음'))
        elif len(fl) > len(MOD_FLAG_POOL):
            msgs.append(('오류', 'flags 가 너무 많음 (%d개, 최대 %d)' % (len(fl), len(MOD_FLAG_POOL))))
        msgs += self.validate_quests()
        msgs += self.validate_items()
        msgs += self.validate_monsters()
        msgs += self.validate_members()
        msgs += self.validate_magics()
        msgs += self.validate_events()
        for x in sorted(self.flag_errors):
            if x.startswith('quest:'):
                msgs.append(('오류', '{%s' % x.replace(' (', '} (', 1)))
                continue
            if x.startswith(('local:', 'npc:')):
                msgs.append(('오류', '%s — local:·npc: 는 scene 이 있는 항목에만, npc: 는 이 모드 [[npc]] 의 id' % x))
                continue
            if x.startswith(('{', 'monster:', 'member:')):
                msgs.append(('오류', x))
                continue
            msgs.append(('오류', '플래그 이름 "%s" 가 flags 에 없음 (when 의 flag %s 또는 code·bytes 의 {%s})' % (x, x, x)))
        for n in self.npcs:
            who = n.get('name', '?')
            for k in ('scene', 'pos', 'z', 'sheet', 'frame', 'name') + (() if 'thread' in n else ('pages',)):
                if k not in n:
                    msgs.append(('오류', 'NPC %s: %s 없음' % (who, k)))
            if 'flag' in n and not (isinstance(n['flag'], int) and 0 <= n['flag'] <= 0xff):
                msgs.append(('오류', 'NPC %s: flag 는 오브젝트 플래그 바이트 0~0xff (기본 1, 0x80 = 처음부터 숨김)' % who))
            if 'thread' in n:
                msgs += self._thread_check('NPC %s' % who, n, labels)
            msgs += self._cond_check('NPC %s' % who, n)
            if 'id' in n and not (isinstance(n['id'], str) and FLAG_NAME.match(n['id'])):
                msgs.append(('오류', 'NPC %s: id 는 영문·숫자·_ 이름 (다른 항목에서 "npc:id" 로 부름)' % who))
            elif 'id' in n:
                if [(m.get('scene'), m.get('id')) for m in self.npcs].count((n.get('scene'), n['id'])) > 1:
                    msgs.append(('오류', 'NPC %s: 같은 장면에 id "%s" 가 두 번' % (who, n['id'])))
            for k in ('sheet', 'frames'):
                if k in n:
                    msgs += self._sheet_check('NPC %s' % who, k, n[k])
            msgs += [('경고', 'NPC %s: %s' % (who, w)) for w in self._warn(n.get('pages', []))]
            try:
                enc_text(n.get('pages', []))
                n.get('name', '').encode('cp949')
            except (ValueError, UnicodeEncodeError) as e:
                msgs.append(('오류', 'NPC %s: %s' % (who, e)))
        for n in self.talks:
            who = '%s %s번' % (n.get('scene', '?'), n.get('obj', '?')) if 'obj' in n else '%s 장면 이벤트' % n.get('scene', '?')
            for k in ('scene', 'expect', 'pages'):
                if k not in n:
                    msgs.append(('오류', '대사 덧붙이기 %s: %s 없음' % (who, k)))
            if 'at' in n and not (isinstance(n['at'], int) and n['at'] >= 0):
                msgs.append(('오류', '대사 덧붙이기 %s: at 은 대사의 원본 자리(숫자)' % who))
            if 'obj' not in n:      # 장면 레코드 어디서든 expect 대사를 찾음: 뒤·앞에 끼우면 첫 쪽에 화자 필요, 대신 대사는 원래 화자 그대로
                pg0 = (n.get('pages') or [None])[0]
                if n.get('mode') != 'replace' and not (isinstance(pg0, dict) and 'speaker' in pg0):
                    msgs.append(('오류', '대사 덧붙이기 %s: obj 가 없으면 첫 쪽에 speaker 필요' % who))
                if n.get('mode', 'after') not in ('after', 'before', 'replace'):
                    msgs.append(('오류', '대사 덧붙이기 %s: obj 가 없으면 mode = "after"·"before"·"replace" 만' % who))
            msgs += self._cond_check('대사 덧붙이기 %s' % who, n)
            if n.get('mode', 'after') not in ('after', 'before', 'repeat', 'replace'):
                msgs.append(('오류', '대사 덧붙이기 %s: mode 는 "after"(뒤에 덧붙임), "before"(앞에 끼움), "repeat"(두 번째부터 대신), "replace"(조건이 맞으면 대신)' % who))
            if 'pages_repeat' in n and n.get('mode') != 'replace':
                msgs.append(('오류', '대사 덧붙이기 %s: pages_repeat 는 mode = "replace" 와 함께만 씀' % who))
            if n.get('mode') == 'replace' and not n.get('when') and 'pages_repeat' not in n:     # 두 번째 대사까지 정했으면 일부러 짠 것
                msgs.append(('경고', '대사 덧붙이기 %s: replace 에 조건이 없어 원래 대사가 늘 바뀜' % who))
            hooky = talk_hooky(n.get('pages', []))        # 16진·라벨·walk 가 섞인 pages (hook body 규칙, replace 만)
            if hooky and (n.get('mode') != 'replace' or 'pages_repeat' in n or 'obj' not in n):
                msgs.append(('오류', '대사 덧붙이기 %s: 16진·label 이 든 pages 는 obj 가 있는 mode = "replace" 에만 (pages_repeat 없이)' % who))
            pg_text = [pg for pg in n.get('pages', []) if isinstance(pg, dict) and not set(pg) & {'label', 'walk', 'warp', 'battle'}] if hooky else n.get('pages', [])
            msgs += [('경고', '대사 덧붙이기 %s: %s' % (who, w))
                     for w in self._warn(pg_text) + self._warn(n.get('pages_repeat', []))]
            try:
                if hooky:
                    pgs, wks = talk_walks(talk_warps(n['pages']))
                    for w in wks:
                        walks_parts([w])
                    hook_body(pgs, extern=labels.get(n.get('scene'), {}), known=labels.get(n.get('scene'), {}))
                else:
                    enc_pages(talk_obj(n), n.get('pages', []))
                enc_pages(talk_obj(n), n.get('pages_repeat', []))
                n.get('expect', '').encode('cp949')
            except (ValueError, UnicodeEncodeError) as e:
                msgs.append(('오류', '대사 덧붙이기 %s: %s' % (who, e)))
            if 'at' not in n and len(n.get('expect', '').encode('cp949', 'replace')) < 4:
                msgs.append(('오류', '대사 덧붙이기 %s: expect 가 너무 짧음 (한글 2자 이상)' % who))
        for n, x in enumerate(self.texts, 1):
            who = '대사 고침 %d' % n
            sc = x.get('scenes', [x['scene']] if 'scene' in x else [])
            if not sc or not all(isinstance(s, str) and '#' in s for s in sc):
                msgs.append(('오류', '%s: scene = "E#26" 또는 scenes = ["E#26", ...] 필요' % who))
            for k in ('expect', 'pages'):
                if k not in x:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            for k in x:
                if k == 'supersede':
                    msgs.append(('경고', '%s: supersede 는 없어짐 (무시됨) — 같은 대사를 어느 모드 것으로 쓸지는 사용자가 매니저에서 충돌마다 고름' % who))
                elif k not in ('scene', 'scenes', 'expect', 'pages', 'all', 'note', 'speaker', 'key'):
                    msgs.append(('경고', '%s: 알 수 없는 항목 "%s" (무시됨)' % (who, k)))
            # 줄 길이 경고는 빌드 때(apply_texts) — 바닐라 원래 대사에 똑같이 있는 줄은 빼고
            msgs += [('경고', '%s: %s' % (who, w)) for w in self._warn(x.get('pages', [])) if not w.startswith('줄이 ')]
            try:
                if any(isinstance(pg, dict) for pg in x.get('pages', [])):
                    for pg in x['pages']:
                        if isinstance(pg, dict) and 'code' in pg:
                            raise ValueError('[[text]] 의 pages 항목에는 code 를 못 씀 (speaker, face, face_obj, lines)')
                    enc_text_pages(x['pages'], x.get('speaker', 1))
                else:
                    if 'speaker' in x:
                        raise ValueError('speaker(원래 화자)는 pages 에 { speaker, lines } 항목이 있을 때만 씀')
                    enc_text(x.get('pages', []))
                x.get('expect', '').encode('cp949')
            except (ValueError, UnicodeEncodeError) as e:
                msgs.append(('오류', '%s: %s' % (who, e)))
            if len(x.get('expect', '').encode('cp949', 'replace')) < 4:
                msgs.append(('오류', '%s: expect 가 너무 짧음 (한글 2자 이상)' % who))
        ids = [x.get('id') for x in self.sprites]
        for n, x in enumerate(self.sprites, 1):
            who = '새 조형 %s' % x.get('id', n)
            for k in ('id', 'data'):
                if k not in x:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            sid = x.get('id', '')
            if not isinstance(sid, str) or not sid or '#' in sid or '/' in sid:
                msgs.append(('오류', '%s: id 는 # / 없는 문자열' % who))
            elif ids.count(sid) > 1:
                msgs.append(('오류', '%s: 같은 id 가 둘' % who))
            p = os.path.join(self.folder, str(x.get('data', '')))
            if not os.path.isfile(p):
                msgs.append(('오류', '%s: 파일 없음 %s' % (who, x.get('data'))))
            else:
                sz = os.path.getsize(p)
                if not 0 < sz <= SPRITE_SLOT * 8:
                    msgs.append(('오류', '%s: 크기 %d바이트 (1~%d)' % (who, sz, SPRITE_SLOT * 8)))
                elif sz % SPRITE_SLOT:
                    msgs.append(('경고', '%s: 크기 %d바이트 — %d(슬롯 하나)의 배수가 아님' % (who, sz, SPRITE_SLOT)))
            if 'model' in x and not os.path.isfile(os.path.join(self.folder, str(x['model']) + '.png')):
                msgs.append(('오류', '%s: 파일 없음 %s.png' % (who, x['model'])))
        for n, x in enumerate(self.npcsheets, 1):
            who = 'NPC 모습 %s %s번' % (x.get('scene', '?'), x.get('obj', '?'))
            for k in ('scene', 'obj', 'expect_sheet', 'sheet'):
                if k not in x:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            for k in ('expect_sheet', 'sheet'):
                if k in x:
                    msgs += self._sheet_check(who, k, x[k], sprite_ok=(k == 'sheet'))
            if not isinstance(x.get('obj', 1), int) or x.get('obj', 1) < 1:
                msgs.append(('오류', '%s: obj 는 1 이상' % who))
        for n, x in enumerate(self.touches, 1):
            who = '조사 자리 %s %s' % (x.get('scene', '?'), x.get('pos', '?'))
            for k in ('scene', 'pos', 'z', 'flags'):
                if k not in x:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            if ('pages' in x) == ('code' in x):
                msgs.append(('오류', '%s: pages 와 code 중 하나만' % who))
            for k in x:
                if k not in ('scene', 'pos', 'z', 'size', 'flags', 'title', 'pages', 'code', 'when', 'note', 'walk', 'chain', 'room', 'key'):
                    msgs.append(('경고', '%s: 알 수 없는 항목 "%s" (무시됨)' % (who, k)))
            if x.get('chain') not in (None, False, True, 'instead'):
                msgs.append(('오류', '%s: chain 은 true(대사 뒤 원본으로) 또는 "instead"(조건이 맞으면 원본 대신)' % who))
            elif x.get('chain') == 'instead' and not x.get('when'):
                msgs.append(('경고', '%s: chain = "instead" 에 when 이 없어 원본 항목이 다시는 안 돎' % who))
            ok8 = lambda v: isinstance(v, int) and 0 <= v < 256
            if not (isinstance(x.get('pos', [0, 0]), list) and len(x.get('pos', [0, 0])) == 2 and all(map(ok8, x.get('pos', [0, 0])))):
                msgs.append(('오류', '%s: pos 는 [x, y] (0~255)' % who))
            if not (isinstance(x.get('size', [1, 1]), list) and len(x.get('size', [1, 1])) == 2 and all(map(ok8, x.get('size', [1, 1])))):
                msgs.append(('오류', '%s: size 는 [너비, 높이] (0~255)' % who))
            if not ok8(x.get('z', 0)) or not ok8(x.get('flags', 0)):
                msgs.append(('오류', '%s: z·flags 는 0~255' % who))
            if 'room' in x and not (isinstance(x['room'], list) and len(x['room']) == 2 and all(map(ok8, x['room']))):
                msgs.append(('오류', '%s: room 은 [방 x, 방 y] (ds:6·ds:7, 0x80 = 아무 방)' % who))
            msgs += self._cond_check(who, x)
            talky = any(isinstance(pg, dict) for pg in x.get('pages', []))   # 화자가 있는 대사 (책이 아님) = 한 쪽 3줄
            hooky = touch_hooky(x.get('pages', []))                       # 16진·라벨이 섞인 pages (hook body 규칙, 걷기 항목도 [[talk]] replace 처럼)
            pg_text = [pg for pg in x.get('pages', []) if isinstance(pg, dict) and not set(pg) & {'label', 'walk', 'warp', 'battle'}] if hooky else x.get('pages', [])
            msgs += [('경고', '%s: %s' % (who, w)) for w in self._warn(pg_text, 3 if talky else 4)]
            if hooky and x.get('walk') is not None:
                msgs.append(('오류', '%s: 16진·label 이 든 pages 는 walk 와 같이 못 씀' % who))
            wk = x.get('walk')
            wlist = isinstance(wk, list)
            if wlist:
                if 'pages' not in x:
                    msgs.append(('오류', '%s: walk 는 pages 와 함께 (code 와는 못 씀)' % who))
                for j, w in enumerate(wk, 1):
                    if isinstance(w, dict):
                        msgs += [('경고', '%s 걷기 %d 뒤: %s' % (who, j, m)) for m in self._warn(w.get('pages', []), 3)]
            elif wk is not None:
                if not isinstance(wk, dict) or 'steps' not in wk or 'pages' not in wk:
                    msgs.append(('오류', '%s: walk 는 {steps = ["79 56", ...], pages = [...], signal = 0x3c, face = "위"}' % who))
                    wk = None
                elif 'pages' not in x:
                    msgs.append(('오류', '%s: walk 는 pages 와 함께 (code 와는 못 씀)' % who))
                else:
                    for k in wk:
                        if k not in ('steps', 'pages', 'signal', 'face'):
                            msgs.append(('경고', '%s: walk 에 알 수 없는 항목 "%s" (무시됨)' % (who, k)))
                    msgs += [('경고', '%s 걸은 뒤: %s' % (who, w)) for w in self._warn(wk['pages'], 3)]
            try:
                if hooky:
                    pgs, wks = talk_walks(talk_warps(x['pages']))
                    for w in wks:
                        walks_parts([w])
                    hook_body(pgs, extern=labels.get(x.get('scene'), {}), known=labels.get(x.get('scene'), {}))
                elif talky or wk:
                    touch_talk(x['pages'])
                else:
                    enc_text(x.get('pages', []))
                if wk and wlist:
                    walks_parts(wk)
                elif wk:
                    walk_parts(wk)
                str(x.get('title', '')).encode('cp949')
                bytes.fromhex(x.get('code', ''))
            except (ValueError, UnicodeEncodeError, KeyError, TypeError) as e:
                msgs.append(('오류', '%s: %s' % (who, e)))
            # 걸은 뒤 주인공이 이 칸 안에 서 있으면 엔진 칸 처리(op 0d)가 매 프레임 주인공을 칸 방향으로 돌림 → 뒤 방향 명령과 번갈아 도리도리
            hero_walks = [w for w in (talk_walks(talk_warps(x['pages']))[1] if hooky else (wk if isinstance(wk, list) else [wk] if isinstance(wk, dict) else []))
                          if isinstance(w, dict) and w.get('npc', 0) in (0, '주인공')]
            px, py = (x.get('pos') or [None, None])[:2]
            sx, sy = (x.get('size') or [1, 1])[:2]
            for w in hero_walks:
                end = walk_end(w.get('steps', []))
                if None not in end and isinstance(px, int) and px <= end[0] < px + sx and py <= end[1] < py + sy:
                    msgs.append(('오류', '%s: 걷기가 끝나는 자리 (%d,%d)가 이 밟기 칸 안 — 엔진이 매 프레임 주인공을 칸 방향으로 돌려 뒤 방향 명령과 다툼. 칸 밖으로 걸리거나 칸을 줄일 것' % ((who,) + end)))
        for n, x in enumerate(self.records, 1):
            who = '새 레코드 %d' % n
            for k in ('file', 'index', 'data'):
                if k not in x:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            try:
                file_key(str(x.get('file', '')))
            except ValueError as e:
                msgs.append(('오류', '%s: %s' % (who, e)))
            p = os.path.join(self.folder, str(x.get('data', '')))
            if not os.path.isfile(p):
                msgs.append(('오류', '%s: 파일 없음 %s' % (who, x.get('data'))))
            elif not 0 < os.path.getsize(p) < 0x10000:
                msgs.append(('오류', '%s: 크기 %d바이트 (1~65535)' % (who, os.path.getsize(p))))
            if not isinstance(x.get('index', 0), int):
                msgs.append(('오류', '%s: index 는 정수' % who))
        for n, x in enumerate(self.npcpos, 1):
            who = 'NPC 자리 %d' % n
            for k in ('scene', 'obj', 'expect_pos'):
                if k not in x:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            if not any(k in x for k in ('pos', 'z', 'frame', 'thread')):
                msgs.append(('오류', '%s: pos·z·frame·thread 중 하나는 있어야 함' % who))
            for k in ('expect_pos', 'pos'):
                v = x.get(k, [0, 0])
                if not (isinstance(v, list) and len(v) in (2, 3) and all(isinstance(c, int) and 0 <= c < 256 for c in v)):
                    msgs.append(('오류', '%s: %s 는 [x, y] 또는 [x, y, z] (0~255)' % (who, k)))
            if 'frame' in x and not (isinstance(x['frame'], int) and 0 <= x['frame'] <= 7):
                msgs.append(('오류', '%s: frame(방향)은 0~7 (0 왼쪽 2 위 4 오른쪽 6 아래)' % who))
            if 'thread' in x:
                msgs += self._thread_check(who, x, labels)
            msgs += self._cond_check(who, x)
        for n, x in enumerate(self.objnames, 1):
            who = '이름표 %d' % n
            for k in ('scene', 'index', 'expect', 'name'):
                if k not in x:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            try:
                nb = str(x.get('name', '')).encode('cp949')
                if not nb or any(c < 0x20 for c in nb):
                    msgs.append(('오류', '%s: 이름이 비었거나 제어 문자가 있음' % who))
                elif len(nb) > 16:
                    msgs.append(('경고', '%s: "%s" %d바이트 — 원본 이름보다 김, 화면에서 확인' % (who, x.get('name'), len(nb))))
                str(x.get('expect', '')).encode('cp949')
                file_key(str(x.get('scene', '')).split('#')[0])
            except (UnicodeEncodeError, ValueError) as e:
                msgs.append(('오류', '%s: %s' % (who, e)))
            if not isinstance(x.get('index', 0), int) or x.get('index', 0) < 1:
                msgs.append(('오류', '%s: index 는 1 이상 (0 = 장면 코드)' % who))
        for n, x in enumerate(self.places, 1):
            who = '지명 %d' % n
            for k in ('index', 'expect', 'name'):
                if k not in x:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            try:
                nb = str(x.get('name', '')).encode('cp949')
                if not nb or len(nb) > PLACE_NAME_MAX or any(c < 0x20 for c in nb):
                    msgs.append(('오류', '%s: 이름은 1~%d바이트 — "%s" %d바이트 (15바이트는 툴팁 창을 넘어감)' % (who, PLACE_NAME_MAX, x.get('name'), len(nb))))
                elif len(nb) > PLACE_NAME_OK:
                    msgs.append(('경고', '%s: "%s" %d바이트 — 원본 최대 13바이트, 툴팁 창에 들어가는지 게임에서 확인' % (who, x.get('name'), len(nb))))
            except UnicodeEncodeError as e:
                msgs.append(('오류', '%s: %s' % (who, e)))
            if not isinstance(x.get('index', 0), int) or not 0 <= x.get('index', 0) < 100:
                msgs.append(('오류', '%s: index 는 0~99' % who))
        for n, p in enumerate(self.patches, 1):
            who = '바이트 패치 %d' % n
            for k in ('file', 'record', 'offset', 'expect', 'bytes'):
                if k not in p:
                    msgs.append(('오류', '%s: %s 없음' % (who, k)))
            try:
                file_key(p.get('file', ''))
                e, b = bytes.fromhex(p.get('expect', '')), bytes.fromhex(p.get('bytes', ''))
                if not e or len(e) != len(b):
                    msgs.append(('오류', '%s: expect 와 bytes 길이가 다름 (%d / %d바이트)' % (who, len(e), len(b))))
            except ValueError as ex:
                msgs.append(('오류', '%s: %s' % (who, ex)))
        for t in self.tiles:
            px = ''.join(t.get('pixels', '').split())
            bad = sorted(set(c.upper() for c in px) & set('CDEF'))
            if bad:
                msgs.append(('경고', '타일 %s: 팔레트 %s번 사용 — 12~15번은 타일셋마다 색이 다르거나 투명' % (t.get('name', '?'), ','.join(bad))))
            try:
                grid_to_tiles(t.get('pixels', ''))
            except AssertionError as e:
                msgs.append(('오류', '타일 %s: %s' % (t.get('name', '?'), e)))
        return msgs


def diff_ranges(v, d):
    """같은 길이 구간에서 v 와 d 가 다른 바이트 범위 [(a, b)] — 3바이트 이하로 떨어진 것은 한 범위로."""
    ranges, j, n = [], 0, min(len(v), len(d))
    while j < n:
        if d[j] != v[j]:
            k = j
            while k < n and (d[k] != v[k] or d[k + 1:k + 4] != v[k + 1:k + 4]):
                k += 1
            ranges.append((j, k))
            j = k
        j += 1
    return ranges


def text_spans(d, a=0):
    """d[a:] 의 텍스트(0f … 00, cp949 로 읽히는 것) 범위 — 이 안의 바이트는 주소로 보지 않음."""
    out, i = [], a
    while True:
        i = d.find(bytes([0x0f]), i)
        if i < 0:
            return out
        j = d.find(bytes([0]), i + 1)
        if j < 0:
            return out
        body = bytes(c for c in d[i + 1:j] if c >= 0x20)
        try:
            ok = len(body) >= 2 and body.decode('cp949') is not None
        except UnicodeDecodeError:
            ok = False
        if ok:
            out.append((i + 1, j))
            i = j + 1
        else:
            i += 1


def scene_layout(m):
    """씬 레코드 m 의 (주소 칸 위치 목록, 데이터 표 범위 목록) — 헤더·표에서 읽음.
    주소 칸: 헤더 w7·w9·w10·w12·w13·w17, 자동행동표(8000 아닌 것)·대화표 항목, 입구 기록의 목록 포인터 두 개.
    데이터: 오브젝트표·자동행동표·대화표·이름표·입구 목록(4바이트씩, ff 끝) — 이 안의 바이트는 점프 주소로 보지 않음."""
    import struct
    s = SceneEdit(m)
    n = s.nobj
    slots = [7 * 2, 9 * 2, 10 * 2, 12 * 2, 13 * 2, 17 * 2]
    data = [(s.w(10), s.w(10) + 6 * n), (s.w(12), s.w(12) + 2 * n), (s.w(13), s.w(13) + 2 * n)]
    for k in range(n):
        if struct.unpack_from('<H', m, s.w(12) + 2 * k)[0] != 0x8000:
            slots.append(s.w(12) + 2 * k)
        slots.append(s.w(13) + 2 * k)
    e = s.w(17)
    for _ in range(n + 1):
        e = m.index(0, e) + 1
    data.append((s.w(17), e))
    if s.w(15):
        slots.append(14 * 2)
        data.append((s.w(14), s.w(14) + s.tsz * s.w(15)))
        slots += [s.w(14) + s.tsz * k + s.tsz - 2 for k in range(s.w(15))]
    for o in s.entrances():
        slots += [o, o + 2]
        for q in struct.unpack_from('<2H', m, o):
            a = q
            while a < len(m) and m[a] != 0xff:
                a += 4
            data.append((q, a + 1))
    return slots, data


def merge_grown(v, b, m):
    """길이가 바뀐 레코드 합치기. v = 바닐라, b = 앞 모드들을 적용한 것, m = 이 모드의 레코드.
    둘 다 바닐라 뒤에 덧붙이고 앞부분은 제자리 고침만 했다고 보고: 앞부분 고침은 겹치지 않으면 둘 다,
    꼬리는 b 꼬리 + m 꼬리로 잇고, m 에서 자기 꼬리를 가리키는 주소는 b 꼬리 길이만큼 옮김.
    옮기는 주소 = 씬 헤더·표의 주소 칸 + 점프(02 주소 / 01 … 60 주소) — 표 데이터·텍스트 안은 안 봄.
    → (결과, 옮긴 주소 수). 그렇게 볼 수 없으면 ValueError(이유)."""
    lv = len(v)
    if len(b) < lv or len(m) < lv:
        raise ValueError('바닐라보다 짧아진 레코드')
    for x in (b, m):
        if len(x) > lv and lv >= 16 and x[-16:] == v[-16:]:
            raise ValueError('중간에 끼워 넣어 뒤가 밀린 레코드')
    db, dm = diff_ranges(v, b[:lv]), diff_ranges(v, m[:lv])
    for a1, b1 in dm:
        for a2, b2 in db:
            if a1 < b2 and a2 < b1 and m[max(a1, a2):min(b1, b2)] != b[max(a1, a2):min(b1, b2)]:
                raise ValueError('앞 모드와 같은 바이트(@%#x)를 다르게 고침' % max(a1, a2))
    tb, tm = b[lv:], m[lv:]
    delta = len(tb)
    out = bytearray(b[:lv])
    for a1, b1 in dm:
        out[a1:b1] = m[a1:b1]
    out += tb + tm
    if not tm or not delta:
        return out, 0
    slots, data = scene_layout(m) if is_scene(m) else ([], [])
    skip = data + text_spans(m)
    inside = lambda q: any(s <= q < e or s <= q + 1 < e for s, e in skip)
    where = set()
    for a1, b1 in dm:
        where.update(range(max(a1 - 1, 0), b1))
    where.update(range(lv, len(m) - 1))
    tail_ptr = lambda q: lv <= (m[q] | m[q + 1] << 8) < len(m)
    cand = {q for q in slots if tail_ptr(q)}
    for q in sorted(where):
        if q in cand or q < 1 or q + 1 >= len(m) or inside(q):
            continue
        if m[q - 1] in (0x02, 0x60) and tail_ptr(q):
            cand.add(q)
    for q in cand:
        if q + 1 in cand:
            raise ValueError('주소인지 가릴 수 없는 바이트(@%#x)' % q)
    for q in cand:
        val = (m[q] | m[q + 1] << 8) + delta
        at = q if q < lv else q + delta
        out[at] = val & 0xff
        out[at + 1] = val >> 8
    return out, len(cand)


def dat_files(folder):
    """폴더 안의 DAT 파일 → [(키, 경로)]. 이름이 DATA_A~J·DATA10~13 인 것만."""
    out = []
    for name in sorted(os.listdir(folder)):
        if name.upper().endswith('.DAT') and os.path.isfile(os.path.join(folder, name)):
            try:
                out.append((file_key(name), os.path.join(folder, name)))
            except ValueError:
                pass
    return out


def find_mods(root):
    """root 아래 mod.toml 이나 DAT 파일이 있는 폴더들 → [Mod]. 읽기 실패한 것은 (폴더, 오류)로 따로."""
    mods, bad = [], []
    if not os.path.isdir(root):
        return mods, bad
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        if os.path.isdir(d) and (os.path.isfile(os.path.join(d, 'mod.toml')) or dat_files(d)):
            try:
                mods.append(Mod(d))
            except Exception as e:
                bad.append((d, str(e)))
    return mods, bad


# ---------------------------------------------------------------- 타일
def grid_to_tiles(text):
    rows = [r.strip() for r in text.strip().splitlines() if r.strip()]
    assert len(rows) == 16 and len(rows[0]) % 16 == 0 and all(len(r) == len(rows[0]) for r in rows), 'pixels 는 16줄, 가로 16의 배수'
    out = bytearray()
    for t in range(len(rows[0]) // 16):
        for p in range(4):
            for y in range(16):
                w = 0
                for x in range(16):
                    if (int(rows[y][t * 16 + x], 16) >> p) & 1:
                        w |= 0x8000 >> x
                out += bytes([w >> 8, w & 0xff])
    return bytes(out)


# ---------------------------------------------------------------- 빌드
class Build:
    """원본 폴더에서 한 번 읽고, 모드를 차례로 적용."""
    text_choice = {}        # 사용자 설정: 같은 대사를 [[text]] 로 여러 모드가 고칠 때 대사마다 쓸 모드 {"A#27@0x1a7": 모드 id} (build 가 정함)
    mods_by_id = {}

    def __init__(self, vanilla_dir, page_scenes=()):
        self.src = vanilla_dir
        self.arch = {}          # f -> (head, [압축 레코드])  (원본)
        self.work = {}          # (f, i) -> bytearray (풀어서 고친 것)
        self.scene = {}         # (f, i) -> SceneEdit
        self.touch = {}         # (f, i) -> [(모드 이름, 무엇)]
        self.orig = {}          # (f, i) -> 원본 타일셋 (풀린 것)
        self.patched = {}       # (f, i) -> [(시작, 끝, 모드 이름)]  바이트 패치 범위
        self.text_owner = {}    # ((f, i), 텍스트 시작) -> [모드 이름]  [[text]]
        self.lantern = False    # Lantern 빌드: 모드 글마다 키(0c <키>)를 붙이고 원래 글을 고친 것은 lang_rows 에
        self.lang_rows = []     # Lantern 빌드: [(모드 id, 원래 글 키 A#15@0c58 / A#30.n3, 새 한국어 바이트)] — 묶음 lang\<모드 id>\ko.tsv 에 더함
        self.replaced = {}      # (f, i) -> (모드 이름, 그 모드의 압축 레코드)  고친 DAT 에서 길이까지 바뀐 레코드 통째
        self.extra = {}         # f -> {번호: 압축 레코드}  고친 DAT 에서 새로 늘어난 레코드
        self.page_scenes = set(page_scenes)   # 새 대사를 대사 페이지(새 레코드)로 뺄 장면
        self.over = set()                     # 한도를 넘은 장면 (build 가 대사 페이지로 다시 빌드)
        self.sub_over = set()                 # 한도를 넘은 보조 스크립트 (build 가 시작점을 새 레코드로 나눠 다시 빌드)
        self.split_plan = {}                  # 보조 스크립트 key -> 새 레코드로 옮길 시작점 값들
        self.split_x = {}                     # 보조 스크립트 key -> ((f, 새 번호), 새 레코드 SceneEdit)
        self.rec_floor = {}                   # f -> 모든 모드의 [[record]] 번호 다음 (자동 번호는 그 뒤부터)
        self.report = []        # (등급, 모드 이름, 메시지)
        self._tilesets = None

    # 원본 접근
    def archive(self, f):
        if f not in self.arch:
            self.arch[f] = read_archive(os.path.join(self.src, dat_name(f)))
        return self.arch[f]

    def record(self, f, i):
        """풀린 레코드 (고치는 버퍼). 바닐라 뒤 번호는 앞서 덧붙인 새 레코드([[record]]·고친 DAT 이 늘린 것)를 풀어서."""
        if (f, i) not in self.work:
            recs = self.archive(f)[1]
            if i >= len(recs):
                x = self.extra.get(f, {}).get(i)
                if x is None or x[1] is None:
                    raise IndexError('%s#%d: 그런 레코드 없음' % (f, i))
                self.work[(f, i)] = bytearray(decomp_record(x[1]))
            else:
                self.work[(f, i)] = bytearray(unpack(f, i, recs[i]))
        return self.work[(f, i)]

    def has_record(self, f, i):
        """바닐라 레코드거나 앞서 덧붙인 새 레코드."""
        x = self.extra.get(f, {}).get(i)
        return 0 <= i < len(self.archive(f)[1]) or (x is not None and x[1] is not None)

    def tilesets(self):
        """원본의 모든 타일셋 레코드 (f, i) — 한 번만 찾음."""
        if self._tilesets is None:
            self._tilesets = []
            for f in FILES:
                for i, r in enumerate(self.archive(f)[1]):
                    if len(r) < 4 or r[2] != 0:
                        continue
                    if struct.unpack_from('<H', r)[0] > len(r):
                        continue
                    try:
                        d = decomp_record(r)
                    except Exception:
                        continue
                    if len(d) == TILESET_LEN:
                        self._tilesets.append((f, i))
                        self.orig[(f, i)] = d
                        self.work.setdefault((f, i), bytearray(d))
        return self._tilesets

    def note(self, level, mod, msg):
        self.report.append((level, mod.name if mod else '', msg))

    def mark(self, key, mod, what):
        self.touch.setdefault(key, []).append((mod.name, what))

    # 모드 적용
    def check(self, mod):
        msgs = mod.validate()
        for lv, m in msgs:
            self.note(lv, mod, m)
        if any(lv == '오류' for lv, _ in msgs):
            self.note('오류', mod, '형식 오류가 있어 이 모드는 적용하지 않음')
            return False
        return True

    def edit(self, key):
        """레코드 편집기: 씬이면 SceneEdit, 아니면 대사 제자리 고침만 되는 SceneEdit(scene=False)."""
        if key not in self.scene:
            d = self.record(*key)
            sc = is_scene(d)
            subs = self.subscripts()
            added = key[1] >= len(self.archive(key[0])[1])     # 모드가 [[record]] 로 덧붙인 장면 아닌 레코드 = 모드가 5f 로 부르는 보조 스크립트로 봄
            s = self.scene[key] = SceneEdit(d, scene=sc, movable=sc or key in subs or added)
            if self.lantern:
                s.keyed = '%s#%d' % key
                s.lantern = True
            # 장면 임시 플래그는 보조 스크립트와 그것을 부르는 장면이 같이 씀 → 서로 피함
            s.peer_keys = sorted(self._callers.get(key, set()) | self._calls.get(key, set()))
            s.peer_edit = self.edit
            if sc and key in self.page_scenes:
                s.pager = lambda body, key=key: self.new_page(key, body)
            if key in self.split_plan:
                self.split_sub(key, s)
        return self.scene[key]

    def split_sub(self, key, s):
        """보조 스크립트 s 의 시작점 몇 개를 같은 DAT 끝 새 레코드 X 로 옮김. 오프셋은 둘 다 그대로 → 점프 안 고침.
        원래 쪽: 옮긴 값의 표 자리 -> tramp, tramp 에 5f <X>. 옮긴 덩어리(tramp 빼고)와 X 에서 안 쓰는 덩어리는 빈 칸(새 대사가 들어감).
        X: 같은 표를 다시 타고(값 변수 그대로) 옮긴 시작점으로; 옮기지 않은 값의 표 자리 = 기본 자리. 끝나면 op 5f 가 버퍼(X)의
        tramp+3 에서 이어 읽으므로 X 의 그 바이트를 00 으로 남겨 바로 장면으로 돌아감."""
        f, i = key
        try:
            pl = plan_split(bytes(s.d), self.split_plan[key])
        except LookupError as e:
            self.note('오류', None, '%s#%d 보조 스크립트를 나눌 수 없음: %s' % (f, i, e))
            return
        xi = self.next_free(f)
        if xi >= 0x1000:
            self.note('오류', None, '%s 레코드 번호가 0x1000 을 넘음' % dat_name(f))
            return
        self.extra.setdefault(f, {})[xi] = ('보조 스크립트 나눔 %s#%d' % key, None)
        rid = FILES.index(f) << 12 | xi
        x = SceneEdit(bytes(s.d), scene=False, movable=True)
        x.peer_keys, x.peer_edit = s.peer_keys, s.peer_edit
        x.keyed = s.keyed           # 오프셋이 원래 레코드와 같음 → 옮긴 원래 대사의 키도 원래 레코드 자리
        tbl, ents, dflt, _ = pl['sw']
        units, mv, tramp, ret = pl['units'], pl['mv'], pl['tramp'], pl['ret']
        moved = self.split_plan[key]
        for j, (v, o) in enumerate(ents):
            if v in moved:
                struct.pack_into('<H', s.d, tbl + 4 * j + 2, tramp)
            else:
                struct.pack_into('<H', x.d, tbl + 4 * j + 2, dflt)
        for k, (a, b) in enumerate(units):
            if k not in pl['keep_d']:
                s.d[a:b] = bytes(b - a)
                if a <= tramp < b:
                    s.free(a, tramp)
                    s.free(tramp + 3, b)
                else:
                    s.free(a, b)
            if k not in pl['keep_x']:
                x.d[a:b] = bytes(b - a)
                if a <= ret < b:
                    x.free(a, ret)
                    x.free(ret + 1, b)
                else:
                    x.free(a, b)
        s.d[tramp:tramp + 3] = bytes([0x5f]) + struct.pack('<H', rid)
        if ret >= len(x.d):
            x.d.append(0)
        self.split_x[key] = ((f, xi), x)
        self.touch.setdefault(key, []).append(('모드 매니저', '보조 스크립트 나눔'))
        self.note('정보', None, '%s#%d 보조 스크립트 나눔: 시작점 %s -> 새 레코드 %s#%d (ID %#06x)' % (
            f, i, ', '.join('%#x' % v for v in sorted(moved)), dat_name(f)[:-4], xi, rid))

    def route_sub(self, key, s, found):
        """나눈 보조 스크립트: 원래 쪽에서 found(s) 가 거짓이고 새 레코드 쪽에서 참이면 그쪽 (key, s). 아니면 그대로."""
        if key in self.split_x and not found(s):
            xk, x = self.split_x[key]
            if found(x):
                return xk, x
        return key, s

    def subscripts(self):
        """op 5f <u16 레코드ID> 로 불리는 보조 스크립트 레코드들 (씬 아닌 것). ds:0x93f8 에 통째로 올라가고 [0x8872]=0x93f8 로
        실행되므로 점프가 레코드 기준 → 대사를 레코드 끝으로 옮겨도 됨. 씬 스크립트 안의 5f 바이트를 넉넉히 셈(데이터 오인 가능)."""
        if getattr(self, '_subs', None) is None:
            self._subs = set()
            self._callers, self._calls = {}, {}     # 보조 스크립트 -> 부르는 장면들 / 장면 -> 부르는 보조 스크립트들
            recs = {}
            for f in FILES:
                for i, r in enumerate(self.archive(f)[1]):
                    try:
                        recs[(f, i)] = decomp_record(r)
                    except Exception:
                        pass
            for k, d in recs.items():
                if not is_scene(d):
                    continue
                for j in range(len(d) - 2):
                    if d[j] == 0x5f:
                        v = d[j + 1] | d[j + 2] << 8
                        tk = (FILES[v >> 12], v & 0xfff) if v >> 12 < len(FILES) else None
                        if tk in recs and not is_scene(recs[tk]) and b'\x0f' in recs[tk] and len(recs[tk]) <= SUB_MAX:
                            self._subs.add(tk)
                            self._callers.setdefault(tk, set()).add(k)
                            self._calls.setdefault(k, set()).add(tk)
        return self._subs

    def apply_dats(self, mod):
        """고친 DAT 통째(다른 사람 모드)를 바닐라와 레코드별로 비교해 합침 — 모든 모드보다 먼저.
        길이가 같은 레코드 = 바뀐 바이트 범위만 패치로 (다른 모드와 범위가 안 겹치면 같이 씀).
        길이가 바뀐 레코드 = 통째로 바꿈 (다른 DAT 모드가 같은 레코드를 고쳤으면 충돌; 뒤의 mod.toml 항목은 그 위에 적용).
        새로 늘어난 레코드 = 그대로 추가."""
        ok = True
        for f, path in mod.dats:
            try:
                head, recs = read_archive(path)
            except Exception as e:
                self.note('오류', mod, '%s 를 못 읽음: %s' % (os.path.basename(path), e))
                ok = False
                continue
            vrecs = self.archive(f)[1]
            n_patch = n_whole = n_new = 0
            for i, r in enumerate(recs):
                if i >= len(vrecs):
                    prev = self.extra.setdefault(f, {}).get(i)
                    if prev is not None and prev[1] != r:
                        self.note('충돌', mod, '%s 새 레코드 #%d 를 앞 모드(%s)도 추가함' % (dat_name(f), i, prev[0]))
                        ok = False
                        continue
                    self.extra[f][i] = (mod.name, r)
                    n_new += 1
                    continue
                if r == vrecs[i]:
                    continue
                key = (f, i)
                try:
                    nd, vd = unpack(f, i, r), unpack(f, i, vrecs[i])
                except Exception:
                    nd = vd = None
                if nd is not None and nd == vd:
                    continue
                cur = self.work.get(key)
                if nd is not None and key in self.touch and cur is not None and (len(nd) != len(vd) or len(cur) != len(vd)):
                    who = ', '.join(sorted({m for m, _ in self.touch[key]}))
                    try:
                        res, nfix = merge_grown(vd, bytes(cur), nd)
                    except ValueError as e:
                        self.note('충돌', mod, '%s#%d: 앞 모드(%s)도 고친 레코드 — 못 합침: %s' % (dat_name(f)[:-4], i, who, e))
                        ok = False
                        continue
                    self.work[key] = bytearray(res)
                    self.replaced.pop(key, None)        # 합친 것은 다시 압축
                    self.mark(key, mod, '합침')
                    self.note('정보', mod, '%s#%d: 앞 모드(%s)와 합침 — 덧붙인 부분 주소 %d곳 옮김' % (dat_name(f)[:-4], i, who, nfix))
                    n_whole += 1
                    continue
                if nd is None or len(nd) != len(vd):
                    if key in self.touch:
                        who = sorted({m for m, _ in self.touch[key]})
                        self.note('충돌', mod, '%s#%d: 길이가 바뀐 레코드인데 앞 모드(%s)도 고침' % (dat_name(f)[:-4], i, ', '.join(who)))
                        ok = False
                        continue
                    self.replaced[key] = (mod.name, r)
                    if nd is not None:
                        self.work[key] = bytearray(nd)
                    self.mark(key, mod, '레코드 통째')
                    n_whole += 1
                    continue
                if key in self.replaced:
                    self.note('충돌', mod, '%s#%d: 앞 모드(%s)가 통째로 바꾼 레코드' % (dat_name(f)[:-4], i, self.replaced[key][0]))
                    ok = False
                    continue
                buf = self.scene[key].d if key in self.scene else self.record(f, i)
                ranges = diff_ranges(vd, nd)
                bad = [(a, b, m) for a, b in ranges for s, e, m in self.patched.get(key, []) if s < b and a < e]
                same = [(a, b, m) for a, b, m in bad if bytes(buf[a:b]) == bytes(nd[a:b])]     # 앞 모드가 같은 바이트로 고침 = 충돌 아님
                if same:
                    self.note('정보', mod, '%s#%d @%#x: 앞 모드(%s)와 같은 바이트로 고침 — 같이 씀'
                              % (dat_name(f)[:-4], i, same[0][0], ', '.join(sorted({m for _, _, m in same}))))
                bad = [t for t in bad if t not in same]
                if bad:
                    self.note('충돌', mod, '%s#%d @%#x: 앞 모드(%s)가 고친 바이트와 겹침'
                              % (dat_name(f)[:-4], i, bad[0][0], ', '.join(sorted({m for _, _, m in bad}))))
                    ok = False
                    continue
                for a, b in ranges:
                    buf[a:b] = nd[a:b]
                    self.patched.setdefault(key, []).append((a, b, mod.name))
                self.mark(key, mod, '바이트 %d곳' % len(ranges))
                n_patch += 1
            self.note('정보', mod, '%s: 바이트 고침 레코드 %d개, 통째 %d개, 새 레코드 %d개' % (dat_name(f), n_patch, n_whole, n_new))
        return ok

    def warn_text_width(self, mod, n, x, origs):
        """[[text]] 줄 길이(56바이트) 경고. 바꾸는 원래 대사(바닐라)에 바이트까지 같은 줄이 있으면 게임 대사라 경고하지 않음."""
        from ed4scene import enc_line, page_lines, LINE_WIDTH
        same = {ln for o in origs for ln in o.replace(b'\x02', b'\x01').split(b'\x01')}
        for pg in x['pages']:
            for line in page_lines(pg):
                try:
                    b, w = enc_line(line)
                except (ValueError, UnicodeEncodeError):
                    continue
                if w > LINE_WIDTH and b not in same:
                    self.note('경고', mod, '대사 고침 %d: 줄이 %d바이트 — 대화창 폭(%d)을 넘어 엔진이 저절로 줄을 넘김: %s' % (n, w, LINE_WIDTH, line))

    def _targets(self, mid, sc, seg):
        """모드 mid 의 [[text]] 중 장면 sc 의 이 대사(seg = 원래 텍스트 바이트)를 고치는 것이 있는지."""
        m = self.mods_by_id.get(mid)
        if m is None:
            return False
        fl = flat(bytes(seg))
        for x in m.texts:
            if sc in x.get('scenes', [x.get('scene')]):
                try:
                    if x['expect'].encode('cp949').replace(b'\n', b' ') in fl:
                        return True
                except (KeyError, UnicodeEncodeError):
                    pass
        return False

    def apply_texts(self, mod):
        """[[text]] 대사 바꾸기 — 모든 모드의 것을 다른 항목보다 먼저 적용 (build). 화자 등 대사 앞 코드는 그대로."""
        ok = True
        for n, x in enumerate(mod.texts, 1):
            scenes = x.get('scenes', [x.get('scene')])
            expect = x['expect'].encode('cp949')
            spk_pages = any(isinstance(pg, dict) for pg in x['pages'])
            new = enc_text(x['pages']) if not spk_pages else enc_text_pages(x['pages'], 1)
            for sc in scenes:
                f, i = sc.split('#')
                f, i = file_key(f), int(i)
                where = '대사 고침 %s "%s"' % (sc, x['expect'])
                if f not in ALL_FILES or not self.has_record(f, i):
                    self.note('오류', mod, '%s: 그런 레코드 없음' % where)
                    ok = False
                    continue
                key = okey = (f, i)
                s = self.edit(key)
                key, s = self.route_sub(key, s, lambda e: bool(find_texts(e.d, expect)) or any(
                    expect.replace(b'\n', b' ') in flat(tc['orig']) for tc in e.text_changes.values()))
                hits = find_texts(s.d, expect)
                if hits and sc == scenes[0]:
                    self.warn_text_width(mod, n, x, [bytes(s.d[a + 1:b - 1]) for a, b in hits])
                done = [st for st, tc in s.text_changes.items() if expect.replace(b'\n', b' ') in flat(tc['orig'])]
                if done:
                    who = sorted({m for st in done for m in self.text_owner.get((key, st), [])})
                    cid = '%s@%#x' % (sc, done[0])
                    pick = self.text_choice.get(cid)
                    if pick and pick != mod.id and any(pick == mid for st in done for mid, _, _ in self.text_by.get((key, st), [])):
                        self.note('알림', mod, '%s: 같은 대사를 고친 모드 중 사용자가 고른 것(%s)을 씀 — 이 항목은 건너뜀 [%s]' % (where, ', '.join(who), cid))
                        continue
                    self.note('충돌', mod, '%s: 앞 모드(%s)도 고친 대사 — 매니저에서 어느 쪽을 쓸지 고르세요 [%s]' % (where, ', '.join(who), cid))
                    self.text_conflicts.append(dict(cid=cid, scene=sc, expect=x['expect'],
                                                    mods=[t for st in done for t in self.text_by.get((key, st), [])]
                                                    + [(mod.id, mod.name, flat(new).decode('cp949', 'replace'))]))
                    ok = False
                    continue
                if not hits:
                    self.note('오류', mod, '%s: 못 찾음 (바닐라가 아니거나 글귀가 다름)' % where)
                    ok = False
                    continue
                if len(hits) > 1 and not x.get('all'):
                    self.note('오류', mod, '%s: 이 레코드에 %d곳 — 더 긴 글귀로 지정하거나, 전부 바꾸려면 all = true' % (where, len(hits)))
                    ok = False
                    continue
                for st, e in hits:
                    cid = '%s@%#x' % (sc, st)
                    pick = self.text_choice.get(cid)
                    if pick and pick != mod.id and self._targets(pick, sc, s.d[st:e]):     # 사용자가 이 대사는 다른(뒤) 모드 것을 쓰기로 함
                        self.note('알림', mod, '%s: 이 대사는 사용자가 고른 모드(%s) 것을 씀 — 이 항목은 건너뜀 [%s]' % (where, self.mods_by_id[pick].name, cid))
                        continue
                    if spk_pages:     # 화자 바꿔 끊기: 원래 화자 = 텍스트 바로 앞 화자 명령
                        orig = x['speaker'] if 'speaker' in x else text_speaker(s.d, st)
                        if orig is None and any(not isinstance(pg, dict) or (pg.get('lines') and 'speaker' not in pg) for pg in x['pages']):
                            self.note('오류', mod, '%s @%#x: 대사 앞에서 원래 화자 명령(12 k·13 c·15 00)을 못 찾음 (NPC 말 걸기 입구 등) — [[text]] 에 원래 화자 speaker = 오브젝트 번호 를 적어 주세요' % (where, st))
                            ok = False
                            continue
                        new = enc_text_pages(x['pages'], orig)
                    vkey = '%s#%d@%04x' % (okey[0], okey[1], st)
                    new = keyed_as(new, vkey)
                    try:
                        how = None
                        if spk_pages and orig is not None and len(new) > e - st and not s.pager:
                            how = s.splice_text(st, e, norm_text_pages(x['pages'], orig), orig)
                        if how is None:
                            how = s.replace_text(st, e, new)
                    except LookupError as err:
                        self.note('오류', mod, '%s: %s' % (where, err))
                        ok = False
                        continue
                    self.text_owner.setdefault((key, st), []).append(mod.name)
                    if self.lantern:
                        seg = new[new.index(0x0f) + 1:] if 0x0f in new else new
                        self.lang_rows.append((mod.id, vkey, TRAILER.sub(b'', seg[:seg.index(0)] if 0 in seg else seg)))
                    self.text_by.setdefault((key, st), []).append((mod.id, mod.name, flat(new).decode('cp949', 'replace')))
                    self.note('정보', mod, '%s @%#x: %s' % (where, st, how) + (' (나눈 새 레코드 %s#%d)' % key if key != okey else ''))
                self.mark(okey, mod, '대사 고침')
        return ok

    def apply_records(self, mod):
        """[[record]] 새 레코드를 정한 번호로 덧붙임 (압축 안 된 파일 → mode0 압축). 번호가 바닐라에 있거나 앞 모드가 썼으면 충돌."""
        ok = True
        for x in mod.records:
            f, i = file_key(str(x['file'])), x['index']
            where = '새 레코드 %s#%d' % (dat_name(f)[:-4], i)
            nv = len(self.archive(f)[1])
            if i < nv:
                self.note('충돌', mod, '%s: 바닐라에 이미 있는 번호 (바닐라 %d개)' % (where, nv))
                ok = False
                continue
            prev = self.extra.setdefault(f, {}).get(i)
            if prev is not None:
                self.note('충돌', mod, '%s: 앞 모드(%s)가 이미 씀' % (where, prev[0]))
                ok = False
                continue
            data = open(os.path.join(mod.folder, x['data']), 'rb').read()
            c = compress_mode0(data)
            if decomp_record(c) != data:
                self.note('오류', mod, '%s: 압축 확인 실패' % where)
                ok = False
                continue
            self.extra[f][i] = (mod.name, c)
            self.note('정보', mod, '%s: %d바이트 (압축 %d)' % (where, len(data), len(c)))
            if len(data) > SUB_MAX:
                self.note('경고', mod, '%s: %d바이트 — 보조 스크립트로 부르면 원본 최대(%d) 초과' % (where, len(data), SUB_MAX))
        return ok

    def assign_sprites(self, mods):
        """[[sprite]] 에 DATA12 번호를 차례로 배정: 바닐라 끝과 모든 모드의 [[record]] DATA12 번호 뒤부터, 모드 순서대로.
        self.sprites[(모드id, 조형id)] = (리소스 ID, 슬롯 수)."""
        self.sprites = {}
        for m in mods:
            for x in m.records:
                try:
                    g = file_key(str(x['file']))
                    self.rec_floor[g] = max(self.rec_floor.get(g, 0), x['index'] + 1)
                except (KeyError, ValueError, TypeError):
                    pass
        f = PLACE_REC[0]
        if not any(m.sprites for m in mods):
            return
        nxt = max([len(self.archive(f)[1])] + [k + 1 for k in self.extra.get(f, {})])   # 고친 DAT 이 늘린 레코드 뒤
        for m in mods:
            for x in m.records:
                try:
                    if file_key(str(x['file'])) == f:
                        nxt = max(nxt, x['index'] + 1)
                except (KeyError, ValueError, TypeError):
                    pass
        for m in mods:
            m.sprite_rec = {}        # 조형 id → 이 빌드의 DATA12 번호 (copy_sprites 가 씀)
            for x in m.sprites:
                data = open(os.path.join(m.folder, x['data']), 'rb').read()
                c = compress_mode0(data)
                if decomp_record(c) != data:
                    self.note('오류', m, '새 조형 %s: 압축 확인 실패' % x['id'])
                    continue
                if nxt >= 0x1000:
                    self.note('오류', m, '새 조형 %s: DATA12 번호가 0x1000 을 넘음' % x['id'])
                    continue
                self.extra.setdefault(f, {})[nxt] = (m.name, c)
                cnt = -(-len(data) // SPRITE_SLOT)
                self.sprites[(m.id, x['id'])] = (ALL_FILES.index(f) << 12 | nxt, cnt)
                m.sprite_rec[x['id']] = nxt
                self.note('정보', m, '새 조형 %s: DATA12#%d (리소스 %#x, 슬롯 %d개)' % (x['id'], nxt, ALL_FILES.index(f) << 12 | nxt, cnt))
                nxt += 1

    def next_free(self, f):
        """f 에 자동으로 붙일 다음 레코드 번호: 바닐라·고친 DAT·[[record]]·앞서 붙인 것 뒤."""
        return max([len(self.archive(f)[1]), self.rec_floor.get(f, 0)] + [k + 1 for k in self.extra.get(f, {})])

    def new_page(self, key, body):
        """장면 key 의 대사 페이지 하나를 같은 파일 끝에 새 레코드로 → 리소스 ID."""
        f = key[0]
        i = self.next_free(f)
        if i >= 0x1000:
            raise LookupError('%s 레코드 번호가 0x1000 을 넘음' % dat_name(f))
        if len(body) > SUB_MAX:
            raise LookupError('대사 페이지 %d바이트 — 보조 스크립트 원본 최대(%d) 초과' % (len(body), SUB_MAX))
        self.extra.setdefault(f, {})[i] = ('대사 페이지 %s#%d' % key, compress_mode0(body))
        self.pages = getattr(self, 'pages', 0) + 1
        self.page_bytes = getattr(self, 'page_bytes', 0) + len(body)
        return FILES.index(f) << 12 | i

    def rid_of(self, mod, v):
        """sheet 값 -> (리소스 ID, 기본 슬롯 수). 조형 id 면 그 조형의 슬롯 수, 파티원 그림 4, 아니면 3."""
        if v in PARTY_SHEETS:
            return PARTY_SHEETS[v], 4
        if isinstance(v, str) and '#' not in v:
            k = tuple(v.split('/', 1)) if '/' in v else (mod.id, v)
            if k not in self.sprites:
                raise LookupError('조형 "%s" 없음 (그 모드가 꺼져 있거나 순서가 뒤?)' % v)
            return self.sprites[k]
        return sheet_rid(v), 3

    def apply_npcsheets(self, mod):
        """[[npc_sheet]] 기존 NPC 모습(타일 시트) 바꾸기. obj 의 뱅크(오브젝트표 +4)가 든 목록 항목을 찾아
        그 항목 뱅크를 쓰는 오브젝트가 이 모드가 같은 시트로 바꾸는 것뿐이고 슬롯 수가 같으면 → 모든 입구 목록에서 항목 ID 만 바꿈,
        아니면 sheet_bank 로 새 항목을 더하고 obj 뱅크만 옮김. 같은 장면·obj 두 모드 = 충돌."""
        ok = True
        own = self.__dict__.setdefault('npcsheet_owner', {})
        by_scene = {}
        for x in mod.npcsheets:
            by_scene.setdefault(x['scene'], []).append(x)
        for scene, xs in by_scene.items():
            f, i = scene.split('#')
            key = (file_key(f), int(i))
            s = self.edit(key)
            if not s.scene:
                self.note('오류', mod, 'NPC 모습 %s: 장면이 아님' % scene)
                ok = False
                continue
            lists = sorted({struct.unpack_from('<H', s.d, e)[0] for e in s.entrances()})
            todo = []
            for x in xs:
                obj = x['obj']
                where = 'NPC 모습 %s %d번' % (scene, obj)
                if not 1 <= obj <= s.nobj:
                    self.note('오류', mod, '%s: 그런 오브젝트 없음' % where)
                    ok = False
                    continue
                if (key, obj) in own:
                    self.note('충돌', mod, '%s: 앞 모드(%s)도 이 NPC 모습을 바꿈' % (where, own[(key, obj)]))
                    ok = False
                    continue
                bank = s.d[s.w(10) + 6 * (obj - 1) + 4]
                ents = {next(((sl, c, r) for sl, c, r in s._read_list(p) if sl <= bank < sl + c), None) for p in lists}
                if len(ents) != 1 or None in ents:
                    self.note('오류', mod, '%s: 뱅크 %#x 의 시트가 입구마다 다르거나 없음' % (where, bank))
                    ok = False
                    continue
                ent = ents.pop()
                try:
                    exp = self.rid_of(mod, x['expect_sheet'])[0]
                    new, cnt = self.rid_of(mod, x['sheet'])
                except (LookupError, ValueError) as e:
                    self.note('오류', mod, '%s: %s' % (where, e))
                    ok = False
                    continue
                if ent[2] != exp:
                    self.note('오류', mod, '%s: 지금 시트가 %#x 가 아님 (%#x)' % (where, exp, ent[2]))
                    ok = False
                    continue
                todo.append((x, obj, bank, ent, new, cnt, where))
            swapped = set()
            for x, obj, bank, ent, new, cnt, where in todo:
                sl, c, r = ent
                users = {k for k in range(1, s.nobj + 1) if sl <= s.d[s.w(10) + 6 * (k - 1) + 4] < sl + c}
                mine = {t[1] for t in todo if t[3] == ent and t[4] == new}
                if (ent, new) in swapped:
                    how = '목록 항목 ID 만 바꿈 (위와 같은 항목)'
                elif users <= mine and cnt == c:
                    swapped.add((ent, new))
                    # 앞 항목의 sheet_bank 가 목록을 옮겼을 수 있음 → 지금 입구들이 가리키는 목록으로 (옛 자리는 죽은 바이트)
                    for p in sorted({struct.unpack_from('<H', s.d, e)[0] for e in s.entrances()}):
                        L = s._read_list(p)
                        j = L.index(ent)
                        struct.pack_into('<H', s.d, p + 4 * j + 2, new)
                    how = '목록 항목 ID 만 바꿈 (이 뱅크를 이 NPC%s만 씀)' % ('들' if len(mine) > 1 else '')
                else:
                    try:
                        nsl = s.sheet_bank(new, cnt)
                    except LookupError as e:
                        self.note('오류', mod, '%s: %s' % (where, e))
                        ok = False
                        continue
                    s.d[s.w(10) + 6 * (obj - 1) + 4] = nsl + (bank - sl)
                    how = '새 목록 항목 슬롯 %#x 로 옮김 (뱅크 %#x 를 다른 오브젝트 %d개도 씀)' % (nsl, bank, len(users - mine))
                own[(key, obj)] = mod.name
                self.mark(key, mod, 'NPC 모습 %d번' % obj)
                self.note('정보', mod, '%s: %#x → %#x, %s' % (where, ent[2], new, how))
        return ok

    def apply_npcpos(self, mod):
        """[[npc_pos]] 기존 NPC 자리·방향을 장면에 들어올 때 바꿈 (when 이 있으면 그때만).
        초기화 스크립트 앞에 [01 <조건> 60 <건너뜀>] 2f <obj> <x> <y> <z> [16 <obj> <방향>] — 2f = 오브젝트 x,y(+0,+1)·z(+2) 설정 (cs:cb28),
        초기화는 오브젝트표를 구조체에 올린 뒤에 돌므로 그대로 덮임 (숨김 1d 와 같은 자리).
        thread 가 있으면 자동 행동(w12)도 바꿈: when 이 참인 동안 그 코드, 아니면 원래 행동 (0x8000 = 제자리걸음 70 00)."""
        ok = True
        own = self.__dict__.setdefault('npcpos_owner', {})
        for x in mod.npcpos:
            f, i = x['scene'].split('#')
            key = (file_key(f), int(i))
            obj = x['obj']
            where = 'NPC 자리 %s %d번' % (x['scene'], obj)
            s = self.edit(key)
            if not s.scene or not 1 <= obj <= s.nobj:
                self.note('오류', mod, '%s: 장면이 아니거나 그런 오브젝트 없음' % where)
                ok = False
                continue
            o = s.w(10) + 6 * (obj - 1)
            cx, cy, cz = s.d[o], s.d[o + 1], s.d[o + 2]
            ex = x['expect_pos']
            if [cx, cy, cz][:len(ex)] != list(ex):
                self.note('오류', mod, '%s: 원래 자리가 %s 가 아님 (지금 [%d, %d, %d])' % (where, ex, cx, cy, cz))
                ok = False
                continue
            if (key, obj) in own:
                self.note('충돌', mod, '%s: 앞 모드(%s)도 이 NPC 자리를 바꿈' % (where, own[(key, obj)]))
                ok = False
                continue
            p = list(x.get('pos', [cx, cy]))
            nx, ny = p[0], p[1]
            nz = p[2] if len(p) > 2 else x.get('z', cz)
            body = bytes([0x2f, obj, nx, ny, nz])
            if 'frame' in x:
                body += bytes([0x16, obj, x['frame']])
            cond = when_expr(x['when']) if x.get('when') else b''

            def fn(start, body=body, cond=cond):
                if not cond:
                    return body
                head = bytes([0x01]) + cond + bytes([0x60])
                return head + struct.pack('<H', start + len(head) + 2 + len(body)) + body
            if any(k in x for k in ('pos', 'z', 'frame')):
                s.prepend_init(fn)
            if x.get('thread'):
                slot = s.w(12) + 2 * (obj - 1)
                orig = struct.unpack_from('<H', s.d, slot)[0]
                run = hook_body(x['thread'], None, self.mod_labels(mod, key))
                rest = (b'\x70\x00\x00' if orig == 0x8000 else b'\x02' + struct.pack('<H', orig)) if cond else b''

                def beh(start, run=run, cond=cond, rest=rest):
                    n = len(cond) + 4 if cond else 0
                    b = run(start + n)
                    head = b'\x01' + cond + b'\x60' + struct.pack('<H', start + n + len(b)) if cond else b''
                    return head + b + rest
                try:
                    at = s.place(beh)
                except ValueError as e:
                    self.note('오류', mod, '%s thread: %s' % (where, e))
                    ok = False
                    continue
                self.export_labels(mod, key, run.labels)
                slot = s.w(12) + 2 * (obj - 1)
                s.d[slot:slot + 2] = struct.pack('<H', at)
            own[(key, obj)] = mod.name
            self.mark(key, mod, 'NPC 자리 %d번' % obj)
            self.note('정보', mod, '%s: (%d,%d) z%d → (%d,%d) z%d%s%s' % (where, cx, cy, cz, nx, ny, nz,
                      ' 방향 %d' % x['frame'] if 'frame' in x else '', ' [%s]' % x['when'] if x.get('when') else ''))
        return ok

    def apply_objnames(self, mod):
        """[[obj_name]] 장면 이름표의 이름 바꾸기 (길이 달라도 됨). 같은 장면·번호 두 모드 = 충돌."""
        ok = True
        own = self.__dict__.setdefault('objname_owner', {})
        for x in mod.objnames:
            f, i = x['scene'].split('#')
            key = (file_key(f), int(i))
            where = '이름표 %s %d번' % (x['scene'], x['index'])
            s = self.edit(key)
            if not s.scene:
                self.note('오류', mod, '%s: 장면이 아님' % where)
                ok = False
                continue
            names = s.names()
            k = x['index']
            if (key, k) in own:
                self.note('충돌', mod, '%s: 앞 모드(%s)도 고침' % (where, own[(key, k)]))
                ok = False
                continue
            if k >= len(names) or names[k] != x['expect'].encode('cp949'):
                self.note('오류', mod, '%s: 지금 이름이 "%s" 가 아님 (%s)' % (where, x['expect'], names[k].decode('cp949', 'replace') if k < len(names) else '없음'))
                ok = False
                continue
            names[k] = x['name'].encode('cp949')
            at, moved = s.set_names(names)
            own[(key, k)] = mod.name
            if self.lantern:
                self.lang_rows.append((mod.id, '%s.n%d' % (x['scene'], k), names[k]))
            self.mark(key, mod, '이름표 %d번' % k)
            self.note('정보', mod, '%s: %s → %s (%s)' % (where, x['expect'], x['name'], '이름표를 %#x 로 옮김' % at if moved else '제자리'))
        return ok

    def apply(self, mod):
        ok = self.apply_records(mod)      # 먼저: 이 모드의 다른 항목이 새 장면 레코드에도 걸 수 있게 (record() 가 extra 를 풂)
        ok = self.bind_locals(mod) and ok
        ok = self.drop_unbound(mod, report=True) and ok
        ok = self.apply_objnames(mod) and ok
        ok = self.apply_npcs(mod) and ok
        if getattr(self, 'npc_ids', {}).get(mod.id):      # npc:id → 새 NPC 번호로 다시 묶음 (뒤 항목들이 씀)
            fm, lc, _ = mod._binding
            mod.bind_flags(fm, lc, self.npc_ids[mod.id])
            self.drop_unbound(mod)
        ok = self.prep_warps(mod) and ok
        ok = self.apply_npcpos(mod) and ok
        ok = self.apply_npcsheets(mod) and ok
        ok = self.apply_talks(mod) and ok
        ok = self.apply_touches(mod) and ok
        ok = self.apply_hooks(mod) and ok
        ok = self.apply_threads(mod) and ok
        ok = self.apply_events(mod) and ok
        ok = self.apply_tiles(mod) and ok
        ok = self.apply_places(mod) and ok
        ok = self.apply_patches(mod) and ok
        ok = self.apply_quests(mod) and ok
        ok = self.apply_items(mod) and ok
        ok = self.apply_monsters(mod) and ok
        ok = self.apply_members(mod) and ok
        ok = self.apply_magics(mod) and ok
        return ok

    def apply_quests(self, mod):
        """[[quest]] 를 모아 둠 — 표(DATA12#9)는 모든 모드의 [[patch]] 뒤에 quest_table 이 한 번에 다시 씀."""
        if not isinstance(mod.quests, list):
            return True
        for x in mod.quests:
            q = mod.quest_map.get(x.get('id'))
            if q is None or q == QUEST_ID_DUMMY and x.get('id') not in getattr(mod, 'quest_bound', ()):
                self.note('오류', mod, '새 의뢰 %s: 번호를 못 받음' % x.get('id'))
                return False
            self.__dict__.setdefault('quest_new', []).append((mod, x, q))
        return True

    def quest_table(self):
        """새 의뢰를 의뢰표에 넣고(머리를 늘리고 옛 글 위치를 밀어 줌), 0x80 이상 번호가 있으면 엔진 상태 읽기·쓰기를 고침."""
        adds = getattr(self, 'quest_new', [])
        if not adds:
            return
        f, i = QUEST_REC
        d = bytes(self.record(f, i))
        hdr = struct.unpack_from('<H', d, 0)[0]
        if hdr % 8 or hdr < 8 or hdr > len(d):
            self.note('오류', None, '의뢰표 %s#%d 머리를 못 읽음' % (f, i))
            return
        n0 = hdr // 8
        ents = [list(struct.unpack_from('<4H', d, k * 8)) for k in range(n0)]
        if any(not hdr <= v <= len(d) for e in ents for v in e[:3]):
            self.note('오류', None, '의뢰표 %s#%d 머리 위치가 범위 밖' % (f, i))
            return
        used = {q: m for m, x, q in adds}
        clash = [q for q in used if q < n0]
        if clash:
            self.note('오류', None, '의뢰표: 바닐라(또는 앞 DAT 모드)가 쓰는 번호 %s' % ', '.join('%#x' % q for q in clash))
            return
        n = max(n0, max(used) + 1)
        delta = n * 8 - hdr
        blank = [ents[0][0], ents[0][1], ents[0][2], 0]
        head = [[v + delta for v in e[:3]] + [e[3]] for e in ents] + [list(blank) for _ in range(n - n0)]
        for e in head[n0:]:
            e[:3] = [v + delta for v in e[:3]]
        body = bytearray(d[hdr:])
        for m, x, q in sorted(adds, key=lambda a: a[2]):
            desc = x.get('desc', [])
            if isinstance(desc, str):
                desc = [desc]
            a = n * 8 + len(body)
            k = (lambda part: trailer('%s.%s.%s' % (m.id, x['id'], part))) if self.lantern else (lambda part: b'')
            t = x['title'].encode('cp949') + k('t') + b'\0'
            it = bytes(m.item_map.get(v, 0) if isinstance(v, str) else v for v in x.get('items', []))
            body += t + it + x.get('subtitle', '').encode('cp949') + k('a') + b'\0' + b'\x01'.join(ln.encode('cp949') for ln in desc) + k('b') + b'\0'
            head[q] = [a, a + len(t), a + len(t) + len(it), x.get('reward', 0)]
            self.note('정보', m, '새 의뢰 %s = 번호 %#x "%s" 보수 %d%s' % (x['id'], q, x['title'], x.get('reward', 0),
                      ', 아이템 %s' % ' '.join('%#x' % v for v in it) if it else ''))
        new = b''.join(struct.pack('<4H', *e) for e in head) + bytes(body)
        most = 0xffff if self.lantern else QUEST_MAX
        if len(new) > most:
            self.note('오류', None, '의뢰표 %d바이트 — 올라갈 자리(%d) 초과' % (len(new), most))
            return
        self.work[(f, i)] = bytearray(new)
        for m in {id(m): m for m, _, _ in adds}.values():
            self.mark((f, i), m, '새 의뢰')
        if max(used) >= 0x80:
            ek = ('DATA11', 0)
            e = self.record(*ek)
            cur = bytes(e[QUEST_EXT_AT:QUEST_EXT_AT + len(QUEST_EXT_PATCH)])
            if cur == QUEST_EXT_PATCH:
                return
            if cur != QUEST_EXT_EXPECT:
                self.note('오류', None, '의뢰 번호 0x80 이상: 엔진 cs:%#x 가 바닐라가 아님 (다른 엔진 모드와 겹침)' % QUEST_EXT_AT)
                return
            e[QUEST_EXT_AT:QUEST_EXT_AT + len(QUEST_EXT_PATCH)] = QUEST_EXT_PATCH
            for m in {id(m): m for m, x, q in adds if q >= 0x80}.values():
                self.mark(ek, m, '의뢰 번호 확장(cs:%#x)' % QUEST_EXT_AT)
            self.note('정보', None, '의뢰 번호 0x80 이상 사용: 엔진 의뢰 상태 읽기·쓰기(cs:%#x~%#x)를 고침 — 상태는 ds:0x600~0x60f'
                      % (QUEST_EXT_AT, QUEST_EXT_AT + len(QUEST_EXT_PATCH) - 1))

    def apply_items(self, mod):
        """[[item]] 을 모아 둠 — 아이템표(DATA11#0)는 모든 모드의 [[patch]] 뒤에 item_table 이 한 번에 씀."""
        for x in mod.items if isinstance(mod.items, list) else []:
            if x.get('id') not in getattr(mod, 'item_bound', ()):
                self.note('오류', mod, '새 아이템 %s: 번호를 못 받음' % x.get('id'))
                return False
            self.__dict__.setdefault('item_new', []).append((mod, x, mod.item_map[x['id']]))
        return True

    def apply_monsters(self, mod):
        """[[monster]]: 마지막 원래 몬스터(DATA12 #392, 64바이트) 뒤에 128바이트씩 — 64바이트 기록 + 이름의 글 키.
        자리 = 번호 - 67. Lantern 만 읽음 (원본 엔진의 번호표 ds:0x2492 는 67칸이 끝).
        sprite = 필드 그림(이 모드의 [[sprite]]), close = 전투 접사 그림(copy_closeups 가 묶음에 넣음). 없는 쪽은 look 몬스터의 것.
        edit 가 있으면 원래 몬스터의 기록을 그 자리에서 고침 (DOS 판도 읽음)."""
        ok = True
        for x in mod.monsters if isinstance(mod.monsters, list) else []:
            if 'edit' in x:
                ok = self.edit_monster(mod, x) and ok
                continue
            if not self.lantern:
                self.note('오류', mod, '새 몬스터 %s: Lantern 빌드에서만 쓸 수 있음' % x['id'])
                return False
            if x['id'] not in getattr(mod, 'monster_bound', ()):
                self.note('오류', mod, '새 몬스터 %s: 번호를 못 받음' % x['id'])
                return False
            recs = self.archive(MONSTER_REC[0])[1]
            base, look = (recs[MONSTER_REC[1] + x[k]][:MONSTER_LEN] for k in ('base', 'look'))
            name = x['name'].encode('cp949').ljust(MONSTER_LEN - 0x2e, b'\0') if 'name' in x else look[0x2e:]
            key = '%s.%s.name' % (mod.id, x['id']) if 'name' in x else 'mon.%d' % x['look']
            n = mod.monster_map[x['id']]
            rec = bytearray(base[:0x26] + look[0x26:0x2e] + name)
            if 'sprite' in x:
                if (mod.id, x['sprite']) not in self.sprites:
                    self.note('오류', mod, '새 몬스터 %s: 조형 "%s" 없음' % (x['id'], x['sprite']))
                    return False
                rec[0x26:0x28] = self.sprites[(mod.id, x['sprite'])][0].to_bytes(2, 'little')
            if 'close' in x:
                rec[0x2a:0x2c] = close_rid(n).to_bytes(2, 'little')
            put = monster_bytes(x.get('values', {}))
            put.update(self.monster_magics(mod, x))
            more = put.pop('magics', ())
            if more:
                self.__dict__.setdefault('monster_more', {})[n] = more
            takes = [x.get('elements', {}).get(k, 100) for k in MONSTER_ELEMENTS]
            if set(takes) != {100}:
                if not self.lantern:
                    self.note('오류', mod, '새 몬스터 %s: 속성은 Lantern 빌드에서만 쓸 수 있음' % x['id'])
                    return False
                self.__dict__.setdefault('monster_takes', {})[n] = takes
            if 'heal' in x:
                if not self.lantern:
                    self.note('오류', mod, '새 몬스터 %s: 회복부터 살피기는 Lantern 빌드에서만 쓸 수 있음' % x['id'])
                    return False
                self.__dict__.setdefault('monster_heal', {})[n] = x['heal']
            if 'state' in x:
                if not self.lantern:
                    self.note('오류', mod, '새 몬스터 %s: 상태 기술부터 쓰기는 Lantern 빌드에서만 쓸 수 있음' % x['id'])
                    return False
                self.__dict__.setdefault('monster_state', {})[n] = x['state']
            if 'blow' in x:
                if not self.lantern or x['blow'] not in mod.magic_map:
                    self.note('오류', mod, '새 몬스터 %s: %s' % (x['id'], '기술 %s 가 없음' % x['blow'] if self.lantern else '보통 공격이 되거나 그 뒤에 이어지는 기술은 Lantern 빌드에서만 쓸 수 있음'))
                    return False
                self.__dict__.setdefault('monster_blow', {})[n] = mod.magic_map[x['blow']]
            for o, v in put.items():
                rec[o] = v
            self.__dict__.setdefault('monster_new', {})[n] = bytes(rec) + key.encode('ascii').ljust(MONSTER_LEN, b'\0')
            self.note('정보', mod, '새 몬스터 %s = 번호 %#x' % (x['id'], n))
        return ok

    def monster_magics(self, mod, x):
        """[[monster]] magics·shares → {0x12: 첫 마법의 번호, 'magics': (나머지의 번호들, 모두의 비율) 또는 ()}. 이것은 art_table 이 ART_AT 의 목록에 씀."""
        if 'magics' not in x:
            return {}
        who = x.get('id', x.get('edit'))
        L = [mod.magic_map.get(v) if isinstance(v, str) else v for v in x['magics']]
        for v, n in zip(x['magics'], L):
            if n is None:
                self.note('오류', mod, '몬스터 %s: 기술 %s 가 없음 (그 모드가 켜져 있지 않거나 id 가 틀림)' % (who, v))
        if None in L:
            return {}
        if not self.lantern and (len(L) > 1 or L[0] >= ART_FIRST):
            self.note('오류', mod, '몬스터 %s: 새 기술이나 여러 마법은 Lantern 빌드에서만 쓸 수 있음' % who)
            return {}
        return {MONSTER_VALUES['마법'][0][0]: L[0], 'magics': (tuple(L[1:]), tuple(x.get('shares', [1] * len(L)))) if L[1:] else ()}

    def edit_monster(self, mod, x):
        """[[monster]] edit: 적은 값과 look 의 그림만 바꿈. 두 모드가 같은 몬스터의 다른 값을 고치는 것은 됨."""
        n = x['edit']
        put = monster_bytes(x.get('values', {}))
        put.update(self.monster_magics(mod, x))
        if 'look' in x:
            look = self.archive(MONSTER_REC[0])[1][MONSTER_REC[1] + x['look']]
            put.update({o: look[o] for o in range(0x26, 0x2e)})
        done = self.__dict__.setdefault('monster_edit', {}).setdefault(n, {})
        hit = sorted({done[o][1] for o, v in put.items() if o in done and done[o][0] != v})
        if hit:
            self.note('충돌', mod, '몬스터 %#x: 앞 모드(%s)도 같은 값을 다르게 고침' % (n, ', '.join(hit)))
            return False
        for o, v in put.items():
            done.setdefault(o, (v, mod.name))
        self.note('정보', mod, '몬스터 %#x: 값 %d개 고침' % (n, len(x.get('values', {}))))
        return True

    def apply_members(self, mod):
        """[[member]] 를 모아 둠 — 표(DATA11#0)는 모든 모드의 [[patch]] 뒤에 member_table 이 한 번에 씀. 두 모드가 같은 동료의 다른 값을 고치는 것은 됨."""
        ok = True
        for x in mod.members if isinstance(mod.members, list) else []:
            if 'id' in x:
                ok = self.new_member(mod, x) and ok
                continue
            done = self.__dict__.setdefault('member_edit', {}).setdefault(x['who'], {})
            put = {k: mod.item_map[v] if isinstance(v, str) else v for k, v in x['values'].items()}
            hit = [k for k, v in put.items() if k in done and done[k][0] != v]
            if hit:
                self.note('충돌', mod, '동료 %s: 앞 모드(%s)도 같은 값을 다르게 고침 (%s)' % (x['who'], ', '.join(sorted({done[k][1] for k in hit})), ', '.join(hit)))
                ok = False
                continue
            for k, v in put.items():
                done.setdefault(k, (v, mod.name))
            self.mark(ITEM_REC, mod, '동료')
            self.note('정보', mod, '동료 %s: 값 %d개 고침' % (x['who'], len(put)))
            if x['who'] == ITEM_USERS[0] and not self.lantern and any(k in MEMBER_GROW or k.endswith('레벨') for k in put):
                self.note('경고', mod, '동료 %s: 처음 능력치는 Lantern 에서만 바뀜 (DOS 판은 프롤로그의 답으로 다시 정함)' % x['who'])
        return ok

    def member_table(self):
        """동료의 처음 값을 엔진(DATA11#0)의 데이터 세그먼트에. 새 게임은 이 값으로 시작하고, 성장률은 진행 중인 세이브에도 듦."""
        edits = getattr(self, 'member_edit', {})
        if edits:
            d = self.scene[ITEM_REC].d if ITEM_REC in self.scene else self.record(*ITEM_REC)
            for who, put in edits.items():
                member_put(d, ITEM_USERS.index(who), {k: v for k, (v, _) in put.items()}, ITEM_DS)
        self.member_blocks()

    def apply_magics(self, mod):
        """[[magic]] 을 모아 둠 — 표(DATA11#0)는 magic_table 이 씀. 두 모드가 같은 마법의 다른 값을 고치는 것은 됨.
        effect = 그 마법의 이펙트를 씀, close = 이 모드의 이펙트(copy_closeups 가 묶음에 넣음, Lantern 전용)."""
        ok = True
        for x in mod.magics if isinstance(mod.magics, list) else []:
            if 'id' in x:
                ok = self.new_magic(mod, x) and ok
                continue
            n = x['edit']
            v = unpack(*ITEM_REC, self.archive(ITEM_REC[0])[1][ITEM_REC[1]])[ITEM_DS:]
            rec = v[MAGIC_AT + 9 * n:][:9]
            put = {MAGIC_VALUES[k][0]: y for k, y in x.get('values', {}).items()}
            if MAGIC_VALUES['위력'][0] in put and rec[2] > 1:
                self.note('오류', mod, '마법 %d: 위력은 공격과 회복 마법에만 있음' % n)
                ok = False
                continue
            if MAGIC_VALUES['사거리'][0] in put and not rec[6]:
                self.note('오류', mod, '마법 %d: 사거리가 없는 마법' % n)
                ok = False
                continue
            if 'close' in x and not self.lantern:
                self.note('오류', mod, '마법 %d: 모드의 이펙트는 Lantern 빌드에서만 쓸 수 있음' % n)
                ok = False
                continue
            if 'close' in x:
                put['fx'] = 0, magic_close_rid(n)
            elif 'effect' in x:
                sheet, anim = magic_fx(v, x['effect'])
                if (n in MAGIC_FOE) != (x['effect'] in MAGIC_RIGHT):
                    if self.lantern:
                        anim |= MAGIC_TURN
                    else:
                        self.note('경고', mod, '마법 %d: 마법 %d 의 이펙트는 반대쪽으로 날아감 (Lantern 에서는 뒤집어 보임)' % (n, x['effect']))
                put['fx'] = sheet, anim
            done = self.__dict__.setdefault('magic_edit', {}).setdefault(n, {})
            hit = sorted({done[o][1] for o, y in put.items() if o in done and done[o][0] != y})
            if hit:
                self.note('충돌', mod, '마법 %d: 앞 모드(%s)도 같은 값을 다르게 고침' % (n, ', '.join(hit)))
                ok = False
                continue
            for o, y in put.items():
                done.setdefault(o, (y, mod.name))
            self.mark(ITEM_REC, mod, '마법')
            self.note('정보', mod, '마법 %d: 값 %d개 고침' % (n, len(put)))
        return ok

    def magic_table(self):
        edits = getattr(self, 'magic_edit', {})
        if not edits:
            return
        d = self.scene[ITEM_REC].d if ITEM_REC in self.scene else self.record(*ITEM_REC)
        for n, put in edits.items():
            for o, (y, _) in put.items():
                if o == 'fx':
                    for a, w in zip(MAGIC_FX_AT, y):
                        struct.pack_into('<H', d, ITEM_DS + a + 2 * (n - MAGIC_FX[0]), w)
                else:
                    d[ITEM_DS + MAGIC_AT + 9 * n + o] = y

    def new_magic(self, mod, x):
        if not self.lantern or x['id'] not in getattr(mod, 'magic_bound', ()):
            self.note('오류', mod, '새 기술 %s: %s' % (x['id'], '번호를 못 받음' if self.lantern else 'Lantern 빌드에서만 쓸 수 있음'))
            return False
        self.__dict__.setdefault('magic_new', {})[mod.magic_map[x['id']]] = (mod, x)
        if 'field' in x:        # 그림은 copy_sprites 가 묶음에 넣음. 엔진이 그림을 올리려면 DATA12 에 그 번호의 레코드가 있어야 해서 빈 타일 하나를 둠
            f = PLACE_REC[0]
            k = self.next_free(f)
            self.extra.setdefault(f, {})[k] = (mod.name, compress_mode0(bytes(128)))
            self.__dict__.setdefault('magic_field', {})[mod.magic_map[x['id']]] = k
            mod.field_rec = dict(getattr(mod, 'field_rec', {}), **{x['id']: k})
        self.mark(ITEM_REC, mod, '새 기술')
        self.note('정보', mod, '새 기술 %s = 번호 %d "%s"' % (x['id'], mod.magic_map[x['id']], x['name']))
        return True

    def art_table(self):
        """몬스터의 새 기술([[magic]] id)과, 마법을 여럿 쓰는 몬스터의 목록, 속성마다 받는 피해, 보통 공격이 되는 기술, 회복부터 살필 확률과 상태 기술부터 써 볼 확률을 데이터 세그먼트 ds:ART_AT 에 (형식은 엔진 lua/monarts.lua 머리말).
        적은 것 밖의 값과 이펙트는 base 의 것(원작의 값). 적이 쓰므로 이펙트는 오른쪽으로 감."""
        new = getattr(self, 'magic_new', {})
        more = {n: y for n, y in getattr(self, 'monster_more', {}).items()}
        more.update({n: put['magics'][0] for n, put in getattr(self, 'monster_edit', {}).items() if put.get('magics', ((),))[0]})
        takes = getattr(self, 'monster_takes', {})
        blow = getattr(self, 'monster_blow', {})
        heal = getattr(self, 'monster_heal', {})
        state = getattr(self, 'monster_state', {})
        if not new and not more and not takes and not heal and not state:
            return
        d = self.scene[ITEM_REC].d if ITEM_REC in self.scene else self.record(*ITEM_REC)
        v = unpack(*ITEM_REC, self.archive(ITEM_REC[0])[1][ITEM_REC[1]])[ITEM_DS:]
        n = max(new) + 1 - ART_FIRST if new else 0
        recs, text = bytearray(ART_SIZE * n), b''
        for q, (mod, x) in new.items():
            rec = bytearray(v[MAGIC_AT + 9 * x['base']:][:9])
            rec[0] &= ~1                                 # 01 = 플레이어가 대상을 고름
            rec[1] |= 0x40 if x.get('slow') else 0       # 0x4000 = 느리게 함 (엔진 lua/monarts.lua slows)
            rec[1] |= 0x20 if x.get('anyone') else 0     # 0x2000 = 상대를 영웅전설5처럼 고름 (같은 곳의 anyone)
            rec[1] |= 0x10 if x.get('drain') else 0      # 0x1000 = 준 피해만큼 쓴 쪽의 HP 가 참 (같은 곳의 drains)
            rec[1] |= 0x08 if x.get('rush') else 0       # 0x0800 = 달려들며 때림 (같은 곳의 rushes)
            rec[1] |= 0x04 if x.get('ills') else 0       # 0x0400 = 때리며 상태를 검 (같은 곳의 ills)
            rec[1] |= 0x02 if x.get('line') else 0       # 0x0200 = 바라보는 쪽 한 줄 (같은 곳의 in_line)
            rec[1] |= 0x01 if x.get('mp') else 0         # 0x0100 = MP 회복 (같은 곳의 of_mp)
            for k, y in x.get('values', {}).items():
                rec[MAGIC_VALUES[k][0]] = y
            struct.pack_into('<H', rec, 7, ART_AT + 0x10 + len(recs) + len(text))
            text += (b'' if x.get('nameless') else x['name'].encode('cp949') + trailer('%s.%s.name' % (mod.id, x['id']))) + b'\0'
            e = x.get('effect', 10 if x['base'] == 20 else x['base'])
            aid = x['base'] in (*MAGIC_AID, *MAGIC_STATE)     # 회복과 상태는 전투 장면의 이펙트가 없음
            sheet, anim = (0, 0) if aid else (0, magic_close_rid(q)) if 'close' in x else magic_fx(v, e)
            if not aid and 'close' not in x and e not in MAGIC_RIGHT:
                anim |= MAGIC_TURN
            if x.get('ills'):
                sheet = x['ills']['확률'] | sum(1 << MAGIC_ILLS.index(v) for v in set(x['ills']['상태'])) << 8
            if x.get('veil') or x.get('stop'):
                sheet = 1 if x.get('veil') else 2
            at = ART_SIZE * (q - ART_FIRST)
            field = ALL_FILES.index(PLACE_REC[0]) << 12 | self.magic_field[q] if 'field' in x else 0
            recs[at:at + ART_SIZE] = struct.pack('<9sBHHH', rec, 0 if x.get('hand') else x['base'], sheet, anim, field)      # 0 = 힘으로 때림: 위력은 보통 공격의 몇 %
        lists = b''.join(bytes([m, len(y), *y, *w]) for m, (y, w) in sorted(more.items())) + b'\xff'
        at = ART_AT + 0x10 + len(recs) + len(text)
        out = b'ARTS' + struct.pack('<BBHH', n, 1, at, at + len(lists) if takes else 0) + bytes(6) + bytes(recs) + text + lists
        if takes:
            out += b''.join(struct.pack('<B6H', m, *y) for m, y in sorted(takes.items())) + b'\xff'
        for p, t in ((10, blow), (12, heal), (14, state)):
            if t:
                out = out[:p] + struct.pack('<H', ART_AT + len(out)) + out[p + 2:] + b''.join(bytes(y) for y in sorted(t.items())) + b'\xff'
        a = ITEM_DS + ART_AT
        if ART_AT + len(out) > ART_END or len(d) > a:
            self.note('오류', None, '새 기술의 표를 놓을 자리가 모자라거나 다른 모드가 씀')
            return
        d += bytes(a - len(d)) + out

    def new_member(self, mod, x):
        if not self.lantern or x['id'] not in getattr(mod, 'member_bound', ()):
            self.note('오류', mod, '새 동료 %s: %s' % (x['id'], '번호를 못 받음' if self.lantern else 'Lantern 빌드에서만 쓸 수 있음'))
            return False
        if 'sprite' in x and (mod.id, x['sprite']) not in self.sprites:
            self.note('오류', mod, '새 동료 %s: 조형 "%s" 없음' % (x['id'], x['sprite']))
            return False
        self.__dict__.setdefault('member_new', {})[mod.member_map[x['id']]] = (mod, x)
        self.mark(ITEM_REC, mod, '새 동료')
        self.note('정보', mod, '새 동료 %s = 번호 %d "%s"' % (x['id'], mod.member_map[x['id']], x['name']))
        return True

    def member_blocks(self):
        """새 동료([[member]] id)의 표를 데이터 세그먼트 ds:0xa000 에 (형식은 엔진 lua/roster.lua 머리말). 원작의 표는 13명으로 꽉 참.
        base = 능력치·성장률·마법·장비를 가져올 원래 동료(원작의 값), look = sprite·close 가 없는 쪽의 그림과 무기 갈래(weapons 가 없을 때)·표시를 가져올 동료."""
        new = getattr(self, 'member_new', {})
        if not new:
            return
        d = self.scene[ITEM_REC].d if ITEM_REC in self.scene else self.record(*ITEM_REC)
        v = unpack(*ITEM_REC, self.archive(ITEM_REC[0])[1][ITEM_REC[1]])[ITEM_DS:]
        text = b''
        n = max(new) + 1 - MEMBER_N
        out = bytearray(b'CREW' + bytes([n])).ljust(0x10 + MEMBER_BLOCK * n, b'\0')
        for c, (mod, x) in sorted(new.items()):
            t, b, look = bytearray(v), ITEM_USERS.index(x['base']), ITEM_USERS.index(x['look'])
            member_put(t, b, {k: mod.item_map[y] if isinstance(y, str) else y for k, y in x.get('values', {}).items()})
            t[0x6b3 + 24 * b] = 0                                             # 상태(쓰러짐·마비·독)
            cut = lambda a, step, size, who=b: bytes(t[a + step * who:a + step * who + size])
            tools = x.get('weapons')
            cls = sum(ITEM_KINDS[w][1] for w in set(tools)) if tools else t[0x2c76 + look] & 0x7e
            wear = bytearray(32)
            for m, y, q in getattr(self, 'item_new', []):
                if m is mod and x['id'] in y.get('users', []):
                    wear[q >> 3] |= 1 << (q & 7)
            sheet = self.sprites[(mod.id, x['sprite'])][0].to_bytes(2, 'little') if 'sprite' in x else cut(0x25fa, 2, 2, look)
            close = (b'\0\0' + member_close_rid(c).to_bytes(2, 'little')) if 'close' in x else cut(0x252d, 2, 2, look) + cut(0x2547, 2, 2, look)
            grow = bytes(t[MEMBER_IRVIN:MEMBER_IRVIN + 9]) if b == 0 else cut(0x227b, 9, 9)
            name = MEMBER_AT + 0x10 + MEMBER_BLOCK * MEMBER_MOST + len(text)
            text += x['name'].encode('cp949') + trailer('%s.%s.name' % (mod.id, x['id'])) + b'\0'
            at = 0x10 + MEMBER_BLOCK * (c - MEMBER_N)
            block = cut(0x6a0, 24, 24) + cut(0x818, 4, 4) + cut(0x84c, 4, 4) + cut(0x880, 4, 4) + cut(0x8c0, 2, 2) + cut(MEMBER_BASE, 9, 9) + b'\xff\0\0' \
                + grow + bytes([cls, 0xf0 + (MEMBER_WEAPONS.index(next(w for w in MEMBER_WEAPONS if w in tools)) if tools else t[0x3be5 + look] - 0xf0), 0]) \
                + struct.pack('<H', name) + sheet + close + hashlib.sha1(('%s/%s' % (mod.id, x['id'])).encode()).digest()[:8]
            out[at:at + len(block)] = block
            out[at + 0x60:at + 0x80] = wear
        out = out.ljust(0x10 + MEMBER_BLOCK * MEMBER_MOST, b'\0') + text
        a = ITEM_DS + MEMBER_AT
        if MEMBER_AT + len(out) > ITEM_FAR[0] or any(d[a:ITEM_DS + ITEM_FAR[0]]):
            self.note('오류', None, '새 동료의 표를 놓을 자리가 모자라거나 다른 모드가 씀')
            return
        d += bytes(max(0, a + len(out) - len(d)))
        d[a:a + len(out)] = out

    def item_table(self):
        """새 아이템의 기록을 놓고 기록표를 고침. 자리는 안 쓰는 기록(ITEMnnn), Lantern 빌드는 ITEM_FAR. 도구·중요 아이템의 설명은 DATA12#10·#12 끝에."""
        adds = getattr(self, 'item_new', [])
        if not adds:
            return
        d = self.scene[ITEM_REC].d if ITEM_REC in self.scene else self.record(*ITEM_REC)
        v = unpack(*ITEM_REC, self.archive(ITEM_REC[0])[1][ITEM_REC[1]])

        def slot(n):
            return ITEM_DS + ITEM_TABLE + 2 * n
        blank = {}                  # 번호 -> (기록 처음, 끝) — 바닐라 그대로인 안 쓰는 기록
        for n in range(1, ITEM_BLANK + 1):
            a = struct.unpack_from('<H', v, slot(n))[0]
            nm = struct.unpack_from('<H', v, ITEM_DS + a)[0]
            e = v.index(0, ITEM_DS + nm) - ITEM_DS
            if re.fullmatch(rb'ITEM\d+', bytes(v[ITEM_DS + nm:ITEM_DS + e])) and d[slot(n):slot(n) + 2] == v[slot(n):slot(n) + 2] \
                    and d[ITEM_DS + a:ITEM_DS + e + 1] == v[ITEM_DS + a:ITEM_DS + e + 1]:
                blank[n] = (a, e + 1)
        if ITEM_BLANK not in blank or any(q not in blank for _, _, q in adds):
            self.note('오류', None, '아이템표: 바닐라의 빈 번호가 다른 모드에서 바뀜 (%s)' % ', '.join(str(q) for _, _, q in adds if q not in blank))
            return
        runs = []
        if self.lantern:
            runs.append(list(ITEM_FAR))
            if len(d) > ITEM_DS + ITEM_FAR[0]:
                self.note('오류', None, '아이템표: 새 기록을 놓을 자리를 다른 모드가 씀')
                return
            d += bytes(ITEM_DS + ITEM_FAR[0] - len(d))
        else:
            for n, (a, e) in sorted(blank.items(), key=lambda t: t[1]):
                if n == ITEM_BLANK:
                    continue
                if runs and runs[-1][1] == a:
                    runs[-1][1] = e
                else:
                    runs.append([a, e])
        used, desc = [], {}
        for m, x, q in sorted(adds, key=lambda t: t[2]):
            bits, cls = ITEM_KINDS[x['kind']]
            k = (lambda part: trailer('%s.%s.%s' % (m.id, x['id'], part))) if self.lantern else (lambda part: b'')
            body = bytes([bits, cls | (0x80 if x.get('two_handed') else 0)]) + struct.pack('<HB', x.get('price', 0), x.get('magic', 0))
            if bits & 0xf0:
                bn = list(x.get('bonus', {}).items())
                hi, lo = bn[0] if bn else ('기능력', 0), bn[1] if len(bn) > 1 else ('마력', 0)
                body += struct.pack('<BBbb', x.get('power', 0), ITEM_STATS.index(hi[0]) << 4 | ITEM_STATS.index(lo[0]), hi[1], lo[1])
                if x.get('users'):
                    if self.lantern:
                        body += struct.pack('<H', sum(1 << ITEM_USERS.index(u) for u in set(x['users']) if u in ITEM_USERS))      # 새 동료는 member_blocks 가 제 표에
                    else:
                        self.note('경고', m, '새 아이템 %s: users 는 Lantern 에서만 — 이 빌드에서는 무기 갈래대로' % x['id'])
            elif x.get('desc'):
                desc.setdefault(ITEM_DESC_REC if q < 0xbd else ITEM_DESC_HIGH, []).append(
                    (m, q, b'\x0f' + b'\x01'.join(ln.encode('cp949') for ln in x['desc']) + k('desc') + b'\0\0'))
            tail = x['name'].encode('cp949') + k('name') + b'\0'
            size = 2 + len(body) + len(tail)
            run = next((r for r in runs if r[1] - r[0] >= size), None)
            if run is None:
                self.note('오류', m, '새 아이템 %s: 기록을 놓을 자리가 모자람' % x['id'])
                return
            a = run[0]
            run[0] += size
            used.append((a, a + size))
            d[ITEM_DS + a:ITEM_DS + a + size] = struct.pack('<H', a + 2 + len(body)) + body + tail
            struct.pack_into('<H', d, slot(q), a)
            self.mark(ITEM_REC, m, '새 아이템')
            self.note('정보', m, '새 아이템 %s = 번호 %#x "%s"' % (x['id'], q, x['name']))
        new = {q for _, _, q in adds}
        for n, (a, e) in blank.items():
            if n not in new and any(a < ue and us < e for us, ue in used):
                struct.pack_into('<H', d, slot(n), blank[ITEM_BLANK][0])
        for rec, adds in desc.items():
            d = self.scene[rec].d if rec in self.scene else self.record(*rec)
            at = d.find(b'\x03\x8b\x14\x60')
            if at < 0:
                self.note('오류', None, '아이템 설명 %s#%d 의 갈래표를 못 찾음' % rec)
                return
            dflt = at + 6 + 4 * struct.unpack_from('<H', d, at + 4)[0]
            old, base = struct.unpack_from('<H', d, dflt)[0], len(d)
            pos = base + 6 + 4 * len(adds) + 2
            table = b'\x03\x8b\x14\x60' + struct.pack('<H', len(adds))
            for _, q, t in adds:
                table += struct.pack('<HH', q, pos)
                pos += len(t)
            d += table + struct.pack('<H', old) + b''.join(t for _, _, t in adds)
            struct.pack_into('<H', d, dflt, base)
            if len(d) > ITEM_DESC_MAX and not self.lantern:
                self.note('오류', None, '아이템 설명 %d바이트 — 올라갈 자리(%d) 초과' % (len(d), ITEM_DESC_MAX))
            for m in {id(m): m for m, _, _ in adds}.values():
                self.mark(rec, m, '새 아이템 설명')

    def apply_places(self, mod):
        """[[place]] 지명 바꾸기: 지명표를 다시 짬 (이름들을 번호 순으로 다시 쓰고 칸의 이름 위치를 고침). 같은 번호 두 모드 = 충돌."""
        if not mod.places:
            return True
        ok = True
        key = PLACE_REC
        buf = self.record(*key)
        ptrs = []
        while (len(ptrs) + 1) * 6 <= min(ptrs or [len(buf)]):
            ptrs.append(struct.unpack_from('<H', buf, len(ptrs) * 6)[0])
        names = [bytes(buf[q:buf.index(0, q)]) for q in ptrs]
        own = self.__dict__.setdefault('place_owner', {})
        for n, x in enumerate(mod.places, 1):
            k, exp, new = x['index'], x['expect'].encode('cp949'), x['name'].encode('cp949')
            if k in own:
                self.note('충돌', mod, '지명 %d번: 앞 모드(%s)도 고침' % (k, own[k]))
                ok = False
                continue
            if k >= len(names) or names[k] != exp:
                self.note('오류', mod, '지명 %d번: 지금 이름이 "%s" 가 아님 (%s)' % (k, x['expect'], names[k].decode('cp949', 'replace') if k < len(names) else '없음'))
                ok = False
                continue
            names[k] = new
            own[k] = mod.name
            self.note('정보', mod, '지명 %d번: %s → %s' % (k, x['expect'], x['name']))
        base = min(ptrs)
        out = bytearray(buf[:base])
        for k, nm in enumerate(names):
            struct.pack_into('<H', out, 6 * k, len(out))
            out += nm + b'\0'
        self.work[key] = out
        self.patched.setdefault(key, []).append((0, len(out), mod.name))   # 위치가 다 바뀜 → 뒤 모드의 바이트 패치는 충돌
        self.mark(key, mod, '지명 %d개' % len(mod.places))
        return ok

    def mod_labels(self, mod, key):
        """이 모드가 이 장면에 먼저 놓은 블록들의 라벨 {이름: 주소} (여러 블록에 같은 이름 = None, 부르면 오류)."""
        return self.__dict__.setdefault('labels_of', {}).setdefault((mod.id, key), {})

    def export_labels(self, mod, key, labels):
        ex = self.mod_labels(mod, key)
        for k, v in labels.items():
            ex[k] = None if k in ex and ex[k] != v else v

    def claim_signals(self, mod, key, sigs, who):
        """신호 값([0x435]) 쓰기 신고: 원본 장면이 쓰는 값이거나 다른 모드가 신고한 값이면 오류·충돌."""
        van = self.__dict__.setdefault('van_signals', {})
        if key not in van:
            van[key] = scene_signals(self.record(*key))
        own = self.__dict__.setdefault('signal_owner', {}).setdefault(key, {})
        ok = True
        for v in sigs:
            if v in van[key]:
                self.note('오류', mod, '%s: 신호 %#x 를 원본 장면이 이미 씀 (원본이 쓰는 값: %s)' % (who, v, ' '.join('%x' % u for u in sorted(van[key]))))
                ok = False
            elif own.get(v, mod.name) != mod.name:
                self.note('충돌', mod, '%s: 신호 %#x 를 앞 모드(%s)가 씀' % (who, v, own[v]))
                ok = False
        if ok:
            for v in sigs:
                own[v] = mod.name
        return ok

    def free_signal(self, mod, key, count, start=0x3c):
        """연속 count 개 신호 값이 원본·이미 신고된 값(같은 모드 것도)·이 모드가 이 장면의 [[thread]]·[[room_enter]] signals 에
        적은 값과 안 겹치는 첫 값 (start 부터 위로, 없으면 0x10 부터). 스레드 신고는 걷기 배정보다 나중에 처리되므로 미리 읽어 피함
        — 안 그러면 걷기가 같은 모드 스레드의 신호를 켜서 그 스레드의 장면이 조건 없이 돎."""
        van = self.__dict__.setdefault('van_signals', {})
        if key not in van:
            van[key] = scene_signals(self.record(*key))
        own = self.__dict__.get('signal_owner', {}).get(key, {})
        mine = self.thread_signals(mod, key)
        taken = lambda v: v in van[key] or v in own or v in mine
        for a in list(range(start, 0x60 - count + 1)) + list(range(0x10, start)):
            if not any(taken(v) for v in range(a, a + count)):
                return a
        return None

    @staticmethod
    def thread_signals(mod, key):
        """이 모드가 장면 key 의 [[thread]]·[[room_enter]] signals 에 적은 값."""
        out = set()
        for x in mod.threads or []:
            f, i = x['scene'].split('#')
            if (file_key(f), int(i)) == key:
                out.update(x.get('signals', []))
        return out

    def free_talk_signal(self, mod, key):
        """대사 안 걷기용 연속 신호 2개: 원본·어느 모드(같은 모드 포함)도 안 쓰고, 이 모드의 그 장면 스레드 signals 에도 없는 첫 값 (0x3c 부터)."""
        van = self.__dict__.setdefault('van_signals', {})
        if key not in van:
            van[key] = scene_signals(self.record(*key))
        own = self.__dict__.get('signal_owner', {}).get(key, {})
        mine = self.thread_signals(mod, key)
        for a in list(range(0x3c, 0x5f)) + list(range(0x10, 0x3c)):
            if not any(v in van[key] or v in own or v in mine for v in (a, a + 1)):
                return a
        return None

    def apply_npcs(self, mod):
        by_scene = {}
        for n in mod.npcs:
            by_scene.setdefault(n['scene'], []).append(n)
        # npc:id 번호를 먼저 정해 묶음 (add_npcs 는 지금 오브젝트 수 다음부터 차례로 줌) — thread 의 {npc:..}·{npcaddr:..} 가 씀
        pre = {}
        for scene, npcs in by_scene.items():
            f, i = scene.split('#')
            base = self.edit((f, int(i))).nobj
            for j, n in enumerate(npcs):
                if n.get('id'):
                    pre[(scene, n['id'])] = base + 1 + j
        if pre:
            fm, lc, _ = mod._binding
            mod.bind_flags(fm, lc, pre)
            self.drop_unbound(mod)
            by_scene = {}
            for n in mod.npcs:
                by_scene.setdefault(n['scene'], []).append(n)
        for scene, npcs in by_scene.items():
            f, i = scene.split('#')
            i = int(i)
            key = (f, i)
            s = self.edit(key)
            items = []
            bad = False
            for n in npcs:
                for k in ('sheet', 'frames'):
                    try:
                        if k in n:
                            self.rid_of(mod, n[k])
                    except (LookupError, ValueError) as e:
                        self.note('오류', mod, 'NPC %s: %s' % (n.get('name', '?'), e))
                        bad = True
            if bad:
                return False
            for n in npcs:
                x, y = n['pos']
                frame = n['frame']
                try:
                    if 'frames' in n:
                        frame += 8 * s.sheet_bank(self.rid_of(mod, n['frames'])[0], n.get('frames_count', 1), which=1)
                    rid, cnt = self.rid_of(mod, n['sheet'])
                    bank = s.sheet_bank(rid, n.get('sheet_count', cnt))
                except (LookupError, AssertionError) as e:
                    self.note('오류', mod, '%s#%d NPC %s: %s' % (dat_name(f), i, n.get('name', '?'), e))
                    return False
                it = dict(x=x, y=y, z=n['z'], frame=frame, bank=bank, flag=n.get('flag', 1),
                          name=n['name'], talk=enc_text(n['pages']) if 'pages' in n else None)
                num = {s.nobj + 1 + len(items)} | ({pre.get((scene, n['id']))} if n.get('id') else set())
                if 'pages' in n and s.pager and any(t['scene'] == scene and t.get('obj') in num for t in mod.talks):
                    it['inline'] = True     # 대사 페이지 장면: [[talk]] (obj = 번호 또는 "npc:id")가 찾아 고치도록 자리 대사는 장면에
                if n.get('thread'):
                    it['thread'] = hook_body(n['thread'], None, self.mod_labels(mod, key))
                    it['on_thread'] = lambda fn, key=key: self.export_labels(mod, key, fn.labels)
                items.append(it)
            groups = {}            # 같은 조건끼리 숨김 코드 하나로
            for j, n in enumerate(npcs):
                if n.get('when'):
                    groups.setdefault(when_expr(n['when']), []).append(j)
            if groups:
                def hide_fn(ks, groups=groups):
                    fns = [hide_unless([ks[j] for j in js], e) for e, js in groups.items()]

                    def fn(start):
                        out = b''
                        for f in fns:
                            out += f(start + len(out))
                        return out
                    return fn
            else:
                hide_fn = None
            try:
                ks = s.add_npcs(items, hide_fn)
            except ValueError as e:
                self.note('오류', mod, '%s NPC thread: %s' % (scene, e))
                return False
            for k, n in zip(ks, npcs):
                if n.get('id') and pre.get((scene, n['id'])) != k:
                    self.note('오류', mod, '%s NPC %s: 번호가 미리 정한 것(%s)과 다름 %d — 매니저 버그' % (scene, n['id'], pre.get((scene, n['id'])), k))
                if n.get('id'):
                    self.__dict__.setdefault('npc_ids', {}).setdefault(mod.id, {})[(scene, n['id'])] = k
            for k, it in zip(ks, items):
                self.note('정보', mod, '%s 오브젝트 %d: %s (%d,%d)%s' % (scene, k, it['name'], it['x'], it['y'],
                          ' 자동 행동 @%#x' % struct.unpack_from('<H', s.d, s.w(12) + 2 * (k - 1))[0] if it.get('thread') else ''))
            self.mark(key, mod, 'NPC %d명' % len(items))
            nslots = max(sl + c for sl, c, r in s.tile_list(0))
            if nslots > 0x30 and not self.lantern:
                self.note('경고', mod, '%s 타일 시트 슬롯 %#x칸 — 엔진 한계 미확인' % (scene, nslots))
        return True

    def apply_talks(self, mod):
        ok = True
        for n in mod.talks:
            f, i = n['scene'].split('#')
            i = int(i)
            key = (f, i)
            s = self.edit(key)
            obj = n.get('obj')
            if key in self.split_x:
                ex = n['expect'].encode('cp949')
                _, s = self.route_sub(key, s, lambda e: bool(e.find_text(obj if e.scene else None, ex)) if 'at' not in n else
                                      any(h[0] == n['at'] for h in e.find_text(None, ex)) or n['at'] in getattr(e, 'talk_patches', {}))
            where = '%s %d번' % (n['scene'], obj) if obj else '%s 장면 이벤트' % n['scene']
            if not s.scene and not s.movable:
                why = '읽는 방식을 모르는 레코드'
                self.note('오류', mod, '대사 덧붙이기 %s: %s' % (where, why))
                ok = False
                continue
            if s.scene and obj is not None and not 1 <= obj <= s.nobj:
                self.note('오류', mod, '대사 덧붙이기 %s: 그런 오브젝트 없음 (1~%d)' % (where, s.nobj))
                ok = False
                continue
            mode = n.get('mode', 'after')
            cond = when_expr(n['when']) if n.get('when') else b''
            try:
                if mode == 'after':
                    start, nth = s.append_talk(obj, n['expect'].encode('cp949'), talk_code(talk_obj(n), n['pages'], cond), at=n.get('at'))
                elif mode == 'before':
                    start, nth = s.append_talk(obj, n['expect'].encode('cp949'), before=before_code(talk_obj(n), n['pages'], cond), at=n.get('at'))
                elif talk_hooky(n['pages']):
                    # fn(놓일 위치) — 라벨 점프가 있어 블록은 장면에, 대사 덩어리만 대사 페이지로 (장면이 페이지를 쓸 때). 끝 처리는 모드가 (10 00 등)
                    fn = self.hooky_fn(mod, key, s, n['pages'], where, fresh=obj)
                    start, nth = s.append_talk(obj, n['expect'].encode('cp949'), instead=(fn, cond), at=n.get('at'))
                else:
                    start, nth = s.append_talk(obj, n['expect'].encode('cp949'), instead=(enc_pages(obj, n['pages']), cond),
                                               repeat=(mode == 'repeat'),
                                               again=enc_pages(obj, n['pages_repeat']) if n.get('pages_repeat') else None, at=n.get('at'))
            except LookupError as e:
                self.note('오류', mod, '대사 덧붙이기 %s: %s (바닐라가 아니거나 앞 모드가 그 대사를 바꿈)' % (where, e))
                ok = False
                continue
            if mode == 'before':
                pre = s.talk_patches[start].get('prefix', b'')
                self.note('정보', mod, '대사 덧붙이기 %s: "%s" 앞 (앞 명령 %s 를 끼운 대사 뒤에 다시)%s' % (
                    where, n['expect'], pre.hex(' ') or '없음', ' [%s]' % n['when'] if n.get('when') else ''))
                if not any(c in pre for c in (0x12, 0x13, 0x15)):
                    self.note('경고', mod, '대사 덧붙이기 %s "%s": 원래 대사 앞에 화자 지정이 안 보임 — 원래 대사가 끼운 마지막 화자로 나올 수 있음' % (where, n['expect']))
                self.mark(key, mod, '대사 앞에 끼우기')
                continue
            if obj is None:
                self.note('정보', mod, '대사 덧붙이기 %s: "%s" %s%s' % (where, n['expect'], '대신' if mode == 'replace' else '뒤', ' [%s]' % n['when'] if n.get('when') else ''))
                if nth > 1:
                    self.note('알림', mod, '%s 의 같은 대사("%s")를 여러 항목이 고침 — 덧붙임은 순서대로' % (where, n['expect']))
                if mode == 'after' and not s.speaker_reset_after(start):
                    self.note('경고', mod, '대사 덧붙이기 %s "%s": 뒤 원래 흐름이 화자를 다시 정하지 않고 다음 텍스트로 감 — 끼운 대사 마지막 화자로 나옴, 마지막 쪽에 원래 화자를 speaker 로 둘 것' % (where, n['expect']))
                self.mark(key, mod, '장면 이벤트 대사 덧붙이기')
                continue
            name = (s.names()[obj].decode('cp949', 'replace') if obj < len(s.names()) else '') if s.scene else '보조 스크립트'
            how = {'after': '뒤', 'repeat': '— 같은 장면에서 두 번째부터 대신', 'replace': '— 조건이 맞으면 대신'}[mode]
            conds = n.get('when', '')
            if n.get('pages_repeat'):
                how += ', 두 번째부터는 pages_repeat'
            self.note('정보', mod, '대사 덧붙이기 %s(%s): "%s" %s%s' % (where, name, n['expect'], how, ' [%s]' % conds if conds else ''))
            if nth > 1:
                self.note('알림', mod, '%s(%s)의 같은 대사를 여러 항목이 고침 — 대신 대사는 앞 항목 우선, 덧붙임은 순서대로' % (where, name))
            others = s.shared_talk(obj) if s.scene else []
            if others:
                self.note('경고', mod, '%s 대화 스크립트를 %s번도 같이 씀 — 그쪽에도 덧붙여짐' % (where, ','.join(map(str, others))))
            self.mark(key, mod, '대사 덧붙이기 %d번' % obj)
        return ok

    def hooky_fn(self, mod, key, s, pages, where, fresh=None):
        """[[talk]] replace 갈래·[[event]] pages (hook body 규칙 + walk·warp) -> fn(놓일 위치).
        걷기마다 신호 2개: S = 걷기 시작(대화는 10 00 으로 끝남), S+1 = 장면 스레드가 0e 로 이어 받음.
        이어 받는 블록(04 c4 35 00 72 02 <라벨>)의 라벨 주소는 블록이 다 놓인 뒤 finish 에서."""
        pages = talk_warps(pages)
        pgs, wks = talk_walks(pages)
        sigs, fix = [], []
        for w in wks:
            sig = w.get('signal') or self.free_talk_signal(mod, key)
            if sig is None or not self.claim_signals(mod, key, (sig, sig + 1), where + ' 걷기'):
                raise LookupError('걷기에 쓸 빈 신호 값이 없거나 겹침')
            conts = []
            add_walks(s, [dict(w, signal=sig, pages=[{'code': '02 00 00'}])], conts)
            sigs.append(sig)
            fix.append(conts[0])
        pgs, _ = talk_walks(pages, sigs)
        fn = hook_body(pgs, s.page_call if s.pager else None, self.mod_labels(mod, key), fresh=fresh)
        for k, at in enumerate(fix):
            self.__dict__.setdefault('walk_fix', []).append((key, at, fn, '__walk%d' % k))
        return fn

    def prep_warps(self, mod):
        """이 모드의 warp 항목마다 표시 번호(빌드 전체에서 1부터 하나씩)를 w['_k'] 에 매기고 도착 장면별로 모아 둠 (mod._arrivals)."""
        mod._arrivals = {}
        warps = [w for _, w in mod.act_warps] if self.lantern else []
        for attr in ('talks', 'touches', 'hooks', 'events'):
            for n in getattr(mod, attr, None) or []:
                if isinstance(n, dict):
                    warps += page_warps(n.get('body' if attr == 'hooks' else 'pages'))
        for w in warps:
            try:
                key, x, y, z, d, ent, then = warp_parts(w)
            except ValueError:
                continue        # 검사에서 보고
            k = self.__dict__.get('warp_next', 1)
            if k > 0xff:
                self.note('오류', mod, '장면 이동(warp)이 모든 모드 합쳐 255개를 넘음')
                return False
            self.warp_next = k + 1
            w['_k'] = k
            mod._arrivals.setdefault(key, []).append(dict(k=k, x=x, y=y, z=z, face=d, ent=ent, then=then, given='entrance' in w, room=w.get('room')))
        return True

    def apply_events(self, mod):
        """[[event]] 본문을 장면에 놓고, 이 모드 warp 의 도착 장면마다
          초기화(w7) 앞: [표시 == k] 주인공 자리·높이·방향·카메라를 바꿈 (cs:c3fb 가 입구 기록으로 넣은 값 위에, cs:80ec·820b 전)
          장면 스레드(w9) 앞: [표시 == k] 표시 지움, 방향(16 00 d 09), then 이 있으면 0e <이벤트> 00."""
        ok = True
        ev_at = {}
        for x in mod.events if isinstance(mod.events, list) else []:
            key = scene_key(x['scene'])
            where = '[[event]] %s (%s)' % (x['id'], x['scene'])
            s = self.edit(key)
            if not s.scene:
                self.note('오류', mod, '%s: 장면 레코드가 아님' % where)
                ok = False
                continue
            try:
                fn = self.hooky_fn(mod, key, s, x['pages'], where)
                at = place_fn(s, fn)
            except (LookupError, ValueError) as e:
                self.note('오류', mod, '%s: %s' % (where, e))
                ok = False
                continue
            ev_at[x['id']] = at
            self.note('정보', mod, '%s: 이벤트 @%#x' % (where, at))
            self.mark(key, mod, '이벤트 %s' % x['id'])
        for key, lst in getattr(mod, '_arrivals', {}).items():
            sc = '%s#%d' % key
            s = self.edit(key)
            if not s.scene:
                self.note('오류', mod, '장면 이동 → %s: 장면 레코드가 아님' % sc)
                ok = False
                continue
            ents = s.entrances()
            big = s.w(1) == 0          # 입구 기록 14바이트 (카메라·범위가 기록에) / 12바이트 = 방 단위 장면 (카메라는 방 번호 [6] 으로 cs:820b)
            inits, thrs = [], []
            for a in lst:
                where = '장면 이동 → %s (%d,%d)' % (sc, a['x'], a['y'])
                if a['ent'] >= len(ents):
                    self.note('오류', mod, '%s: 입구 %d 없음 (0~%d)' % (where, a['ent'], len(ents) - 1))
                    ok = False
                    continue
                at = ents[a['ent']]
                rec = bytes(s.d[at - 4:at])        # 포인터 앞 4바이트: 카메라 범위 x·x·y·y / 방 x·y, 상대 표시
                asg = mem_assign(0x2020, a['y'] << 8 | a['x']) + mem_assign(0x22, a['z'])
                if a['face'] is not None:
                    asg += mem_assign(0x24, a['face'])
                if big:
                    mnx, mxx, mny, mxy = rec[0] & 0x7f, rec[1], rec[2] & 0x7f, rec[3]
                    cx = min(max(a['x'] - 15, mnx), mxx)
                    cy = min(max(a['y'] - 11, mny), mxy)
                    asg += mem_assign(0x2000, cy << 8 | cx) + mem_assign(0x2002, mxx << 8 | mnx) + mem_assign(0x2004, mxy << 8 | mny)
                else:
                    asg += mem_assign(0x2006, a['room'][1] << 8 | a['room'][0] if a['room'] else struct.unpack_from('<H', rec, 0)[0]) + mem_assign(0x2002, 0) + mem_assign(0x2004, 0)
                    if not a['given'] and not a['room']:
                        self.note('경고', mod, '%s: 방 단위 장면이라 화면은 입구 %d 의 방을 보여 줌 — 도착 자리와 같은 방의 입구를 entrance 로 적거나 room = [방 x, 방 y] 를 적어 주세요' % (where, a['ent']))
                tail = b''
                if a['then']:
                    ev = ev_at.get(a['then'])
                    if ev is None:
                        self.note('오류', mod, '%s: 이벤트 %s 를 놓지 못함' % (where, a['then']))
                        ok = False
                        continue
                    tail = b'\x0e' + struct.pack('<H', ev) + b'\x00'
                body = (bytes([0x04]) + expr_val(WARP_MARK) + b'\x00\x72'
                        + (bytes([0x16, 0x00, a['face'], 0x09]) if a['face'] is not None else b'') + tail)
                inits.append((a['k'], asg))
                thrs.append((a['k'], body))
                self.note('정보', mod, '%s z%d 입구 %d: 표시 %d%s' % (where, a['z'], a['ent'], a['k'],
                          ', 이어서 이벤트 %s' % a['then'] if a['then'] else ''))
            if not inits:
                continue

            def chain(parts):
                def fn(start):
                    out, p = b'', start
                    for k, body in parts:
                        head = len(warp_check(k, 0))
                        out += warp_check(k, p + head + len(body)) + body
                        p = start + len(out)
                    return out
                return fn
            s.prepend_init(chain(inits))
            s.prepend_thread(chain(thrs))
            self.mark(key, mod, '장면 이동 도착 %d곳' % len(inits))
        return ok

    UNBOUND_LOCAL = re.compile(r'local:[A-Za-z_]\w*')

    def drop_unbound(self, mod, report=False):
        """장면 임시 플래그를 못 받은 local:이름 이 남은 항목은 이번 빌드에서 뺌 (그대로 두면 when_expr 등에서 예외로 빌드가 죽음)."""
        ok = True
        for attr in mod.FLAG_ATTRS:
            items = getattr(mod, attr, None)
            if not isinstance(items, list):
                continue
            keep = []
            for x in items:
                m = self.UNBOUND_LOCAL.search(repr(x))
                if m:
                    ok = False
                    if report:
                        self.note('오류', mod, '%s 항목(%s)을 건너뜀: 장면 임시 플래그 %s 를 배정하지 못함' % (
                            attr, x.get('scene', '?') if isinstance(x, dict) else '?', m.group(0)))
                    continue
                keep.append(x)
            setattr(mod, attr, keep)
        return ok

    def bind_locals(self, mod):
        """local:이름 (장면 임시 플래그 이름) → 장면마다 alloc_local_flag 로 번호를 받아 다시 묶음. 이 모드의 다른 항목보다 먼저라
        뒤에 적용되는 talk repeat 등이 그 번호를 피함."""
        flow = {(sc, nm): at for sc, nm, at in mod.flow_locals()} if self.lantern else {}
        names = mod.local_names()
        names += [x for x in flow if x not in names]
        if not names:
            return True
        locs, ok = {}, True

        def key(sc):
            f, i = sc.split('#')
            return file_key(f), int(i)
        for sc, nm in names:
            try:
                locs[(sc, nm)] = self.edit(key(sc)).alloc_local_flag([key(x) for x in flow.get((sc, nm), ())])
            except (ValueError, LookupError, IndexError) as e:
                self.note('오류', mod, '장면 임시 플래그 %s local:%s: %s' % (sc, nm, e))
                ok = False
        mod.bind_flags(mod.flag_map, locs)
        mod._locs = locs
        self.note('정보', mod, '장면 임시 플래그: %s' % ', '.join('%s local:%s=%#x' % (sc, nm, n) for (sc, nm), n in locs.items()))
        return ok

    def apply_hooks(self, mod):
        """[[hook]] 원본 스크립트 아무 자리(at)에 새 블록: at 의 바이트가 expect 이면 앞 3바이트를 02 <블록> 으로 덮고 블록은 장면 안에.
        보조 스크립트(op 5f 로 ds:0x93f8 에 불러 실행, 점프는 레코드 기준)도 같음 — 블록은 그 레코드 빈 칸·끝, 크기 한도 SUB_MAX.
        보조 스크립트 안에서 5f 를 또 부르면 같은 버퍼를 덮어 돌아갈 자리가 깨지므로 대사 페이지로 빼지 않음(pager 없음).
        같은 장면에서 다른 모드의 hook 범위와 겹치면 충돌."""
        if not mod.hooks:
            return True
        ok = True
        own = self.__dict__.setdefault('hook_owner', {})      # 장면 -> [(시작, 끝, 모드)]
        for x in mod.hooks:
            f, i = x['scene'].split('#')
            key = (file_key(f), int(i))
            sc = '%s#%d' % key
            at, exp = x['at'], bytes.fromhex(x['expect'])
            s = self.edit(key)
            if not s.scene and not s.movable:
                self.note('오류', mod, '걸기 %s: 장면도 보조 스크립트(op 5f 로 불리는 레코드)도 아님' % sc)
                ok = False
                continue
            if s.scene and at < 0x2e:
                self.note('오류', mod, '걸기 %s @%#x: 장면 헤더 자리' % (sc, at))
                ok = False
                continue
            hit = [o for o in own.get(key, []) if o[0] < at + len(exp) and at < o[1]]
            if hit:
                self.note('충돌', mod, '걸기 %s @%#x: 앞 모드(%s)가 건 자리와 겹침' % (sc, at, hit[0][2]))
                ok = False
                continue
            try:
                fn = hook_body(talk_warps(x['body']), s.page_call if s.pager else None, self.mod_labels(mod, key))
                start = s.add_hook(at, exp, fn)
                self.export_labels(mod, key, fn.labels)
            except ValueError as e:
                self.note('오류', mod, '걸기 %s: %s (앞 모드가 그 자리를 고쳤거나 오프셋이 틀림)' % (sc, e))
                ok = False
                continue
            own.setdefault(key, []).append((at, at + len(exp), mod.name))
            self.mark(key, mod, 'hook')
            self.note('정보', mod, '걸기 %s @%#x → 블록 @%#x (%d바이트)' % (sc, at, start, s.hook_blks[-1][1] - start))
        return ok

    def apply_threads(self, mod):
        """[[thread]] 장면 스레드(헤더 w9, 매 프레임 도는 신호 [0x435] 분기) 앞에 body 를 끼움 (끝은 원래 스레드로 이어짐).
        [[room_enter]] (_enter) = 방 단위 장면(헤더 w1≠0)의 방에 들어올 때 스크립트(헤더 w18) 앞에. 엔진 cs:c4c4 가 방에 들어올 때
        (방 넘어가기 cs:841f, 장면 불러오기 cs:c4bb, 전투에서 도망쳐 방 입구로 돌아올 때 cs:1a7f) 오브젝트 1번부터 모두 숨기고(+0xc |= 80)
        w18 을 돌림, 끝난 뒤 [0x5fd4](op 26 예약)면 바로 전투(cs:842b). 원본 J#55 0x14f: 방 검사 → 26 00×8(예약 지움) 1f 01 7f(보이기)
        52 01 00(주인공 보기) 04 c4 35 0a 72(신호) → 장면 스레드가 신호에서 0e 대사·전투.
        signals = 이 모드가 이 장면에서 쓰는 신호 값 — 원본 장면이 쓰거나 앞 모드가 신고한 값이면 오류·충돌."""
        if not mod.threads:
            return True
        ok = True
        for x in mod.threads:
            f, i = x['scene'].split('#')
            key = (file_key(f), int(i))
            sc = '%s#%d' % key
            s = self.edit(key)
            enter = x.get('_enter')
            kind, word = ('방 들어올 때', 18) if enter else ('장면 스레드', 9)
            if not s.scene:
                self.note('오류', mod, '%s %s: 장면 레코드가 아님' % (kind, sc))
                ok = False
                continue
            if enter and not s.w(1):
                self.note('오류', mod, '방 들어올 때 %s: 방 단위 장면이 아님 (헤더 w1 = 0, 방에 들어올 때 스크립트가 안 돎)' % sc)
                ok = False
                continue
            sigs = x.get('signals', [])
            if not self.claim_signals(mod, key, sigs, '%s %s' % (kind, sc)):
                ok = False
                continue
            if not x.get('body'):
                continue
            if enter and mod.t.get('made_with') != LANTERN_MADE and any(isinstance(it, str) and re.search(r'(?i)\b7b 53\b', it) for it in x['body']):
                # 식 함수 7b 53(일행 검사, cs:ce4d)은 di 를 ds:0x660+자리 로 바꿔 놓고 안 돌려놓음. 엔진은 방을 넘을 때(cs:840b~842e)
                # 오브젝트표 첫 사본 뒤 di 를 이어 받아 둘째 사본을 쓰므로, w18 이 di 를 바꾸면 오브젝트표가 ds:0x662~ 일행·대열 자리에 덮임.
                self.note('오류', mod, '방 들어올 때 %s: 일행 검사(7b 53)는 못 씀 — 엔진이 방을 넘을 때 di 를 이어 써서 오브젝트표가 일행 자리를 덮음. 신호만 켜고 장면 스레드에서 검사' % sc)
                ok = False
                continue
            fn = hook_body(x['body'], s.page_call if s.pager else None, self.mod_labels(mod, key))   # 대사는 0e 로 메인에서 돌므로 페이지로 빼도 됨
            try:
                s.prepend_init(fn, word)
            except ValueError as e:
                self.note('오류', mod, '%s %s: %s' % (kind, sc, e))
                ok = False
                continue
            self.export_labels(mod, key, fn.labels)
            self.mark(key, mod, kind)
            self.note('정보', mod, '%s %s 앞에 코드 @%#x (%d바이트)%s' % (kind, sc, s.w(word), len(fn(s.w(word))),
                      ', 신호 %s' % ' '.join('%#x' % v for v in sigs) if sigs else ''))
        return ok

    def apply_touches(self, mod):
        """[[touch]] 장면 조사표 항목 추가. 같은 장면에서 다른 모드가 더한 칸과 겹치면 충돌, 원본 칸과 겹치면 경고."""
        if not mod.touches:
            return True
        ok = True
        own = self.__dict__.setdefault('touch_owner', {})     # 장면 -> [(x, y, w, h, z, 모드)]
        by_scene = {}
        for x in mod.touches:
            f, i = x['scene'].split('#')
            by_scene.setdefault((file_key(f), int(i)), []).append(x)
        for key, xs in by_scene.items():
            s = self.edit(key)
            sc = '%s#%d' % key
            if not s.scene:
                self.note('오류', mod, '조사 자리 %s: 장면 레코드가 아님' % sc)
                ok = False
                continue
            rm1 = lambda a, b: a & 0x80 or b & 0x80 or a == b
            rmh = lambda a, b: rm1(a[0], b[0]) and rm1(a[1], b[1])
            hit = lambda a, b: a[4] == b[4] and rmh(a[5], b[5]) and a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
            van = SceneEdit(self.record(*key))
            vanilla = [(e[0], e[1], e[4], e[5], e[2], rm) for e, rm in zip(van.touches(), van.touch_rooms())]
            rooms = s.tsz == 10
            items, bad = [], False
            for x in xs:
                (px, py), (w, h) = x['pos'], x.get('size', [1, 1])
                room = tuple(x['room']) if rooms and 'room' in x else (0x80, 0x80)
                r = (px, py, w, h, x['z'], room)
                where = '조사 자리 %s (%d,%d)' % (sc, px, py)
                if rooms and 'room' not in x:
                    self.note('경고', mod, '%s: 방 단위 장면인데 room 이 없어 그 화면을 쓰는 모든 방에서 걸림 (room = [ds:6, ds:7])' % where)
                elif 'room' in x and not rooms:
                    self.note('경고', mod, '%s: 방 단위 장면이 아니라 room 은 무시됨' % where)
                taken = [m for *q, m in own.get(key, []) if hit(r, q)]
                if taken:
                    self.note('충돌', mod, '%s: 앞 모드(%s)가 더한 칸과 겹침' % (where, ', '.join(sorted(set(taken)))))
                    ok, bad = False, True
                    continue
                chain = None
                if x.get('chain'):
                    # 원본 칸 위에 얹기: 원본 표에서 이 칸(pos)을 먼저 잡는 항목의 스크립트로 이어 감 (엔진 cs:c782 = 표 앞에서 처음 맞는 항목만)
                    under = [e for e, rm in zip(van.touches(), van.touch_rooms()) if rmh(rm, room)
                             and (e[2] & 0x80 or e[2] == x['z'] or x['z'] & 0x80) and e[0] <= px < e[0] + e[4] and e[1] <= py < e[1] + e[5]]
                    if not under:
                        self.note('오류', mod, '%s: chain 인데 그 칸에 원본 조사 항목이 없음' % where)
                        ok, bad = False, True
                        continue
                    chain = under[0][6]
                    self.note('정보', mod, '%s: 원본 항목 (%d,%d) 플래그 %#x 스크립트 @%#x 앞에 얹음%s' % (where, under[0][0], under[0][1], under[0][3], chain,
                              ' (대신: 조건이 맞으면 원본으로 안 감)' if x['chain'] == 'instead' else ''))
                elif any(hit(r, q) for q in vanilla):
                    self.note('경고', mod, '%s: 원본 조사 칸과 겹침 — 표 앞쪽 항목이 먼저일 수 있음' % where)
                if 'walk' in x:
                    wk = x['walk']
                    nw = len(wk) if isinstance(wk, list) else 1
                    first = wk[0] if isinstance(wk, list) else wk
                    if 'signal' in first:
                        sig = first['signal']
                    else:       # 신호를 안 정했으면 원본·앞 모드가 안 쓰는 값으로 (0x3c 부터)
                        sig = self.free_signal(mod, key, 2 * nw)
                        if sig is None:
                            self.note('오류', mod, '%s: 걷기에 쓸 빈 신호 값이 없음' % where)
                            ok, bad = False, True
                            continue
                        first = dict(first, signal=sig)
                        x = dict(x, walk=[first] + list(wk[1:]) if isinstance(wk, list) else first)
                    if not self.claim_signals(mod, key, range(sig, sig + 2 * nw), where + ' 걷기'):
                        ok, bad = False, True
                        continue
                nowin = 'code' not in x and code_only(x['pages'])      # 대사 줄 없이 code 만 → 대화창(0e) 없이 바로 실행
                if 'code' in x:
                    sub = bytes.fromhex(x['code'])
                elif nowin:
                    sub = b''.join(bytes.fromhex(pg['code']) for pg in x['pages'])
                    if 'walk' in x:
                        sub += add_walks(s, x['walk']) if isinstance(x['walk'], list) else add_walk(s, x['walk'])
                elif touch_hooky(x['pages']):
                    # fn(놓일 위치) — 절대 주소 점프가 있어 블록은 장면에, 대사 덩어리만 대사 페이지로 (장면이 페이지를 쓸 때)
                    sub = self.hooky_fn(mod, key, s, x['pages'], where)
                elif 'walk' in x:
                    sub = touch_talk(x['pages']) + (add_walks(s, x['walk']) if isinstance(x['walk'], list) else add_walk(s, x['walk']))
                elif any(isinstance(pg, dict) for pg in x['pages']):
                    sub = touch_talk(x['pages'])
                else:
                    sub = bytes([0x16, 0x00, 0x02, 0x09, 0x15]) + str(x.get('title', '')).encode('cp949') + b'\0' + enc_text(x['pages'])
                items.append(dict(x=px, y=py, z=x['z'], flags=x['flags'], w=w, h=h, room=room, sub=sub, chain=chain, instead=x.get('chain') == 'instead', nowin=nowin,
                                  cond=when_expr(x['when']) if x.get('when') else b''))
                own.setdefault(key, []).append(r + (mod.name,))
            if bad or not items:
                continue
            try:
                res = s.add_touches(items)
            except ValueError as e:
                self.note('오류', mod, '조사 자리 %s: %s' % (sc, e))
                ok = False
                continue
            for it in items:
                if callable(it['sub']) and getattr(it['sub'], 'labels', None):
                    self.export_labels(mod, key, it['sub'].labels)
            for (k, at), it, x in zip(res, items, xs):
                self.note('정보', mod, '조사 자리 %s (%d,%d): 조사표 %d번, 스크립트 @%#x%s' % (sc, it['x'], it['y'], k, at,
                          ' [%s]' % x['when'] if x.get('when') else ''))
            self.mark(key, mod, '조사 자리 %d곳' % len(items))
        return ok

    def apply_patches(self, mod):
        ok = True
        for n, p in enumerate(mod.patches, 1):
            f, i, o = file_key(p['file']), p['record'], p['offset']
            e, b = bytes.fromhex(p['expect']), bytes.fromhex(p['bytes'])
            where = '%s#%d @%#x' % (dat_name(f)[:-4], i, o)
            key = (f, i)
            if not 0 <= i < len(self.archive(f)[1]):
                self.note('오류', mod, '바이트 패치 %s: 그런 레코드 없음' % where)
                ok = False
                continue
            buf = self.scene[key].d if key in self.scene else self.record(f, i)
            hit = [m for s, t2, m in self.patched.get(key, []) if s < o + len(b) and o < t2]
            if hit and bytes(buf[o:o + len(b)]) == b and unpack(f, i, self.archive(f)[1][i])[o:o + len(e)] == e:
                self.patched.setdefault(key, []).append((o, o + len(b), mod.name))     # 앞 모드가 바닐라에서 같은 결과로 고침 = 충돌 아님
                self.mark(key, mod, '바이트 패치 @%#x' % o)
                self.note('정보', mod, '바이트 패치 %s: 앞 모드(%s)와 같은 바이트로 고침 — 같이 씀' % (where, ', '.join(sorted(set(hit)))))
                continue
            if hit:
                self.note('충돌', mod, '바이트 패치 %s: 앞 모드(%s)가 고친 범위와 겹침' % (where, ', '.join(sorted(set(hit)))))
                ok = False
                continue
            if bytes(buf[o:o + len(e)]) != e:
                why = '바닐라가 아니거나 앞 모드가 이 레코드를 고침' if key in self.touch else '바닐라가 아님'
                self.note('오류', mod, '바이트 패치 %s: 원래 바이트가 다름 (%s; 지금 %s)' % (where, why, bytes(buf[o:o + len(e)]).hex(' ')))
                ok = False
                continue
            buf[o:o + len(b)] = b
            self.patched.setdefault(key, []).append((o, o + len(b), mod.name))
            self.mark(key, mod, '바이트 패치 @%#x' % o)
            self.note('정보', mod, '바이트 패치 %s: %d바이트' % (where, len(b)))
        return ok

    def apply_tiles(self, mod):
        ok = True
        for t in mod.tiles:
            new = grid_to_tiles(t['pixels'])
            n = len(new)
            hits, taken = 0, []
            for f, i in self.tilesets():
                cur, orig = self.work[(f, i)], self.orig[(f, i)]
                for k in range(0, 256 * 128 - n + 1, 128):
                    if hashlib.sha1(cur[k:k + n]).hexdigest() == t['find_sha1']:
                        cur[k:k + n] = new
                        hits += 1
                        self.mark((f, i), mod, '타일 %s' % t['name'])
                    elif cur[k:k + n] != orig[k:k + n] and hashlib.sha1(orig[k:k + n]).hexdigest() == t['find_sha1']:
                        owners = [m for m, w in self.touch.get((f, i), []) if w.startswith('타일')]
                        taken.append(owners[-1] if owners else '?')
            if taken:
                self.note('충돌', mod, '타일 %s: %d곳을 앞 모드(%s)가 이미 바꿈 — 순서가 앞인 모드 그림이 남음'
                          % (t['name'], len(taken), ', '.join(sorted(set(taken)))))
            if hits:
                self.note('정보', mod, '타일 %s: 타일셋 %d곳 교체' % (t['name'], hits))
            elif not taken:
                self.note('오류', mod, '타일 %s: 원래 그림을 못 찾음 (바닐라가 아니거나 모드 오류)' % t['name'])
                ok = False
        return ok

    def finish(self):
        """바뀐 레코드를 압축해 DAT 별로 묶음 → {f: bytes}. 같은 레코드를 여러 모드가 건드리면 알림."""
        # DOS 메모리 한도. Lantern 은 레코드를 메모리 한 자리에 올리지 않고 바로 읽음 → 레코드 안 점프(u16)만 한도
        scene_max, sub_max = (0xffff, 0xffff) if self.lantern else (SCENE_MAX, SUB_MAX)
        for key, at, fn, lab in getattr(self, 'walk_fix', []):     # [[talk]] pages 걷기: 이어 받는 블록 → 대사 블록 안 라벨
            d = self.scene[key].d
            assert bytes(d[at:at + 6]) == bytes.fromhex('04 c4 35 00 72 02'), '걷기 이어 받기 블록 자리가 어긋남'
            struct.pack_into('<H', d, at + 6, fn.labels[lab])
        for key, who in sorted(self.touch.items()):
            mods = sorted({m for m, _ in who})
            if len(mods) > 1:
                kinds = '; '.join('%s: %s' % (m, w) for m, w in who)
                self.note('알림', None, '%s#%d 를 여러 모드가 함께 고침 (%s)' % (key[0], key[1], kinds))
        out = {}
        changed = {}
        for (f, i) in self.touch:
            if i >= len(self.archive(f)[1]):        # 덧붙인 새 레코드를 고친 것 → 다시 압축해 extra 로
                d = bytes(self.scene[(f, i)].d if (f, i) in self.scene else self.work[(f, i)])
                if (f, i) in self.scene and self.scene[(f, i)].scene and len(d) > scene_max:
                    self.over.add((f, i))
                    self.note('오류', None, '%s#%d 장면 크기 %d바이트 — 원본 최대(%d) 초과: 스택과 겹칠 수 있음'
                              % (f, i, len(d), SCENE_MAX))
                    continue
                ed = self.scene.get((f, i))
                if ed is not None and not ed.scene and len(d) > sub_max and d != decomp_record(self.extra[f][i][1]):
                    self.note('오류', None, '%s#%d 보조 스크립트 크기 %d바이트 — 원본 최대(%d) 초과' % (f, i, len(d), SUB_MAX))
                    continue
                x = self.extra[f][i]
                if d != decomp_record(x[1]):
                    self.extra[f][i] = (x[0], compress_mode0(d))
                continue
            rep_ = self.replaced.get((f, i))
            if rep_ and (f, i) not in self.scene and ((f, i) not in self.work or self.work[(f, i)] == decomp_record(rep_[1])):
                changed.setdefault(f, {})[i] = rep_[1]      # 다른 모드가 안 건드림: 그 모드의 레코드 그대로 (크기 검사도 그 모드 몫)
                continue
            d = bytes(self.scene[(f, i)].d if (f, i) in self.scene else self.work[(f, i)])
            if d == unpack(f, i, self.archive(f)[1][i]):
                continue
            if (f, i) in RAW_RECS:
                if len(d) != len(self.archive(f)[1][i]):
                    self.note('오류', None, '%s#%d 압축 안 된 레코드의 크기가 바뀜' % (f, i))
                else:
                    changed.setdefault(f, {})[i] = d
                continue
            if (f, i) in self.scene and self.scene[(f, i)].scene and len(d) > scene_max:
                self.over.add((f, i))
                self.note('오류', None, '%s#%d 장면 크기 %d바이트 — 원본 최대(%d) 초과: 스택과 겹칠 수 있음'
                          % (f, i, len(d), SCENE_MAX))
                continue
            ed = self.scene.get((f, i))
            if ed is not None and not ed.scene:
                n0 = len(decomp_record(self.archive(f)[1][i]))
                if not ed.movable and len(d) != n0:
                    self.note('오류', None, '%s#%d 읽는 방식을 모르는 레코드의 크기가 바뀜' % (f, i))
                    continue
                if ed.movable and len(d) > max(sub_max, n0):
                    self.sub_over.add((f, i))
                    self.note('오류', None, '%s#%d 보조 스크립트 크기 %d바이트 — 원본 최대(%d) 초과' % (f, i, len(d), SUB_MAX))
                    continue
            try:
                c = recompress(rep_[1] if rep_ else self.archive(f)[1][i], d)
            except ValueError as e:
                self.note('오류', None, '%s#%d %s' % (dat_name(f)[:-4], i, e))
                continue
            changed.setdefault(f, {})[i] = c
        for (f, i), lim in COMP_MAX.items():
            c = changed.get(f, {}).get(i)
            if c is not None and -(-len(c) // 32) * 32 > lim:
                self.note('오류', None, '%s#%d 압축 크기 %d바이트 — 올라갈 자리(%d) 초과' % (f, i, len(c), lim))
                del changed[f][i]
        for key, ((f, xi), x) in self.split_x.items():
            xd = bytes(x.d)
            if len(xd) > sub_max:
                self.note('오류', None, '%s#%d 에서 나눈 새 레코드 #%d 크기 %d바이트 — 원본 최대(%d) 초과' % (key[0], key[1], xi, len(xd), SUB_MAX))
            self.extra[f][xi] = (self.extra[f][xi][0], compress_mode0(xd))
        for n, put in getattr(self, 'monster_edit', {}).items():
            f, i = MONSTER_REC[0], MONSTER_REC[1] + n
            rec = bytearray(changed.get(f, {}).get(i, self.archive(f)[1][i])[:MONSTER_LEN])
            for o, (v, _) in put.items():
                if o != 'magics':
                    rec[o] = v
            changed.setdefault(f, {})[i] = bytes(rec)
        new = getattr(self, 'monster_new', {})
        if new:
            f, i = MONSTER_REC[0], MONSTER_REC[1] + MONSTER_N - 1
            changed.setdefault(f, {})
            changed[f][i] = bytes(changed[f].get(i, self.archive(f)[1][i])[:MONSTER_LEN]) + b''.join(
                new.get(n, bytes(2 * MONSTER_LEN)) for n in range(MONSTER_N, max(new) + 1))
        for f in self.extra:
            changed.setdefault(f, {})
        for f, recs in changed.items():
            head, orig = self.archive(f)
            new = list(orig)
            for i, c in recs.items():
                new[i] = c
            gap = False
            for i in sorted(self.extra.get(f, {})):
                if len(new) < i:
                    self.note('오류', None, '%s 새 레코드 #%d 앞에 빈 번호 #%d~%d — 번호는 이어져야 함' % (dat_name(f), i, len(new), i - 1))
                    gap = True
                    break
                new.append(self.extra[f][i][1])
            if gap:
                continue
            for k in range(len(new) - 1):        # 마지막이 아닌 레코드는 32바이트 단위
                if len(new[k]) % 32:
                    new[k] = new[k] + bytes(-len(new[k]) % 32)
            try:
                out[f] = build_archive(head, new)
            except AssertionError:
                self.note('오류', None, '%s 가 2MB를 넘음' % dat_name(f))
        return out


def talk_obj(n):
    """[[talk]] 의 기준 화자: obj, 없으면(장면 이벤트) 첫 쪽 speaker."""
    if 'obj' in n:
        return n['obj']
    pg0 = (n.get('pages') or [{}])[0]
    return pg0.get('speaker', 1) if isinstance(pg0, dict) else 1


def needed_files(mods):
    """빌드에 바닐라 원본이 필요한 DAT: DATA_A~J(타일셋 검색·장면) + [[patch]]·[[text]] 대상."""
    need = set(FILES)
    for m in mods:
        if m.places or m.sprites:
            need.add(PLACE_REC[0])
        for x in m.records:
            try:
                need.add(file_key(str(x.get('file', ''))))
            except ValueError:
                pass
        if m.monsters:
            need.add(MONSTER_REC[0])
        if m.items:
            need |= {ITEM_REC[0], ITEM_DESC_REC[0]}
        if m.members or m.magics or any('magics' in x or 'elements' in x for x in m.monsters if isinstance(x, dict)):
            need.add(ITEM_REC[0])
        for p in m.patches:
            try:
                need.add(file_key(p.get('file', '')))
            except ValueError:
                pass
        for f, _ in m.dats:
            need.add(f)
        for x in m.texts:
            for sc in x.get('scenes', [x.get('scene', '')]):
                try:
                    need.add(file_key(str(sc).split('#')[0]))
                except ValueError:
                    pass
    return need


LAST_LANG_ROWS = []          # 마지막 Lantern build 의 [(모드 id, 원래 글 키, 새 한국어 바이트)] (Build.lang_rows)
LAST_TEXT_CONFLICTS = []     # 마지막 build 의 [[text]] 충돌 [dict(cid, scene, expect, mods=[(id, 이름, 새 대사)])] — 창이 선택을 받음


def build(vanilla_dir, mods, text_choice=None, lantern=False):
    """mods 를 순서대로 적용 → (DAT 딕셔너리, 보고 목록, 성공 여부).
    text_choice = 사용자 설정 {"A#27@0x1a7": 모드 id}: 같은 대사를 여러 모드가 [[text]] 로 고칠 때 대사마다 쓸 모드.
    고르지 않은 충돌은 [충돌]로 멈추고 LAST_TEXT_CONFLICTS 에 남김.
    장면이 한도(SCENE_MAX)를 넘으면 그 장면의 새 대사를 대사 페이지(같은 파일 끝 새 레코드, op 5f 로 부름)로 빼고 다시 빌드.
    lantern = Lantern 용 묶음: 모드 글마다 글 키(0c <키>)를 붙이고 원래 글을 고친 것은 LAST_LANG_ROWS 에 (copy_langs 가 씀)."""
    page = set()
    for m in mods:
        for sc in m.page:
            try:
                f, i = str(sc).split('#')
                page.add((file_key(f), int(i)))
            except ValueError:
                pass
    dats, report, ok, b = _build(vanilla_dir, mods, page, text_choice, lantern=lantern)
    if b is not None and b.over and not b.over <= page:
        again = page | b.over
        dats, report, ok, b = _build(vanilla_dir, mods, again, text_choice, lantern=lantern)
        report.insert(0, ('정보', '', '장면 한도를 넘어 새 대사를 대사 페이지로 뺌: %s' % ', '.join('%s#%d' % k for k in sorted(again))))
    if b is not None and b.sub_over:
        split, why = auto_split(b)
        if split:
            dats, report, ok, b = _build(vanilla_dir, mods, page | b.page_scenes, text_choice, split, lantern=lantern)
            report.insert(0, ('정보', '', '보조 스크립트 한도를 넘어 고친 시작점을 새 레코드로 나눔: %s' % ', '.join(
                '%s#%d(%s)' % (k + (', '.join('%#x' % v for v in sorted(vs)),)) for k, vs in sorted(split.items()))))
        report += [('오류', '', w) for w in why]
    if b is not None and getattr(b, 'pages', 0):
        report.append(('정보', '', '대사 페이지 %d개 (%d바이트) — 장면: %s' % (b.pages, b.page_bytes, ', '.join('%s#%d' % k for k in sorted(b.page_scenes)))))
    LAST_TEXT_CONFLICTS[:] = getattr(b, 'text_conflicts', []) if b is not None else []
    LAST_LANG_ROWS[:] = getattr(b, 'lang_rows', []) if b is not None else []
    return dats, report, ok


def flag_registry(folder):
    """설치기록.json 의 영구 플래그 배정 {모드 id: {이름: 번호}} (없으면 빈 것)."""
    p = os.path.join(folder, '설치기록.json')
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding='utf-8')).get('flags', {})
        except (ValueError, OSError):
            pass
    return {}


def walk_talk(pages):
    """걷기 뒤 이어질 대사: code 만이면 화자 명령 없이 그 바이트 그대로 (원본 대사로 점프할 때 15 00 이 원본 화자를 가리지 않게)."""
    if code_only(pages):
        return b''.join(bytes.fromhex(pg['code']) for pg in pages)
    return touch_talk(pages)


def code_only(pages):
    """pages 가 { code = .. } 만(대사 줄·화자 없음)인지."""
    return (isinstance(pages, list) and bool(pages)
            and all(isinstance(pg, dict) and set(pg) == {'code'} for pg in pages))


def talk_hooky(pages):
    """[[talk]] pages 가 hook body 규칙인가: 16진 문자열·{ label }·{ walk } 가 하나라도."""
    return touch_hooky(pages) or (isinstance(pages, list) and any(isinstance(pg, dict) and 'walk' in pg for pg in pages))


def talk_walks(pages, sigs=None):
    """[[talk]] pages 의 { walk = {...} } 항목 k 를 "04 c4 35 <S> 72 10 00"(신호 켜고 대화 끝) + { label = "__walk<k>" } 로 바꿈.
    10(창 닫기)은 그 앞(pages 처음 또는 앞 걷기의 이어 받기 라벨 뒤)에 대사 표가 있을 때만 — 없으면 10 이 빈 창을 띄우고 키를 기다림.
    → (바꾼 pages, walk 표 목록). sigs 없으면(검사용) 신호 0x3c."""
    from ed4scene import expr_val
    out, wks = [], []
    texted = False
    for pg in pages:
        if isinstance(pg, dict) and 'walk' in pg:
            if set(pg) != {'walk'} or not isinstance(pg['walk'], dict):
                raise ValueError('walk 항목은 { walk = { npc = "npc:id", steps = [...], face = .., hide = true } } 만')
            w = pg['walk']
            if 'pages' in w:
                raise ValueError('[[talk]] 안 walk 에는 pages 를 안 씀 — 걸은 뒤 대사는 다음 항목으로')
            sig = sigs[len(wks)] if sigs else 0x3c
            wks.append(w)
            out += [(bytes([0x04, 0xc4, 0x35]) + expr_val(sig) + bytes([0x72]) + (b'\x10' if texted else b'') + b'\x00').hex(' '),
                    {'label': '__walk%d' % (len(wks) - 1)}]
            texted = False
        else:
            if isinstance(pg, (dict, list)) and not (isinstance(pg, dict) and set(pg) & {'label', 'warp', 'battle'}):
                texted = True       # 대사 표 ({speaker, lines} / 줄 목록)
            out.append(pg)
    return out, wks


def touch_hooky(pages):
    """[[touch]] pages 에 hook body 항목(16진 문자열, { label = .. }, { warp = .. })이 있는지."""
    return isinstance(pages, list) and any(isinstance(pg, str) or (isinstance(pg, dict) and ('label' in pg or 'warp' in pg or 'battle' in pg)) for pg in pages)


def scene_key(sc):
    """"A#15" -> (파일 글자, 번호). 틀리면 ValueError."""
    if not isinstance(sc, str) or sc.count('#') != 1:
        raise ValueError('scene 은 "A#15" 꼴')
    f, i = sc.split('#')
    f = file_key(f)
    if f not in FILES or not i.isdigit():
        raise ValueError('scene 은 "A#15" 꼴: %s' % sc)
    return f, int(i)


def warp_parts(w):
    """{ warp = { scene, pos = [x, y], z, face, entrance, then } } 검사 -> (장면 키, x, y, z, 방향|None, 입구, then|None)."""
    if not isinstance(w, dict):
        raise ValueError('warp 은 { scene = "A#15", pos = [x, y], z = 4, face = "아래", then = "이벤트 id" }')
    for k in w:
        if k not in ('scene', 'pos', 'z', 'face', 'entrance', 'room', 'then', 'code', 'note', '_k'):
            raise ValueError('warp 에 알 수 없는 항목 "%s"' % k)
    key = scene_key(w.get('scene'))
    pos = w.get('pos')
    if not (isinstance(pos, list) and len(pos) == 2 and all(isinstance(v, int) and 0 <= v <= 0xff for v in pos)):
        raise ValueError('warp.pos 는 [x, y] (0~255)')
    z = w.get('z')
    if not isinstance(z, int) or not 0 <= z <= 0x7f:
        raise ValueError('warp.z 는 0~127 (서 있을 높이)')
    from ed4scene import FACE
    face = w.get('face')
    d = FACE.get(face, face) if face is not None else None
    if d is not None and (not isinstance(d, int) or not 0 <= d <= 7):
        raise ValueError('warp.face 는 위·아래·왼쪽·오른쪽 또는 0~7')
    ent = w.get('entrance', 0)
    if not isinstance(ent, int) or not 0 <= ent <= 0xff:
        raise ValueError('warp.entrance 는 0~255 (그 장면 입구 번호)')
    room = w.get('room')
    if room is not None and not (isinstance(room, list) and len(room) == 2 and all(isinstance(v, int) and 0 <= v <= 15 for v in room)):
        raise ValueError('warp.room 은 [방 x, 방 y] (방으로 나뉜 장면에서 도착할 방)')
    then = w.get('then')
    if then is not None and (not isinstance(then, str) or not FLAG_NAME.match(then)):
        raise ValueError('warp.then 은 이 모드 [[event]] 의 id')
    if 'code' in w:
        try:
            bytes.fromhex(w['code'])
        except (TypeError, ValueError):
            raise ValueError('warp.code 는 16진 문자열 (창을 닫은 뒤·옮기기 전에 실행)')
    return key, pos[0], pos[1], z, d, ent, then


ACT_WARP = re.compile(r'\s*\d+(?::\w+)?\+?\s+warp ([A-J]#\d+) (\d+),(\d+),(\d+) ([0-7])(?: room (\d+),(\d+))?(?: in (\d+))?(?: then (\w+))?(?: keep)?\s*')


def act_warps(folder):
    """모드의 lang\\acts.tsv 에 든 장면 이동(warp) → [(대사 키, warp 표)], 적힌 차례대로. 적는 법은 Lantern lua/acts.lua."""
    p = os.path.join(folder, 'lang', 'acts.tsv')
    out = []
    if os.path.exists(p):
        with open(p, encoding='utf-8-sig') as f:
            for ln in f.read().split('\n')[1:]:
                c = ln.rstrip('\r').split('\t')
                for part in ';'.join(c[1:]).split(';') if ' warp ' in ln else ():
                    m = ACT_WARP.fullmatch(part)
                    if m:
                        sc, x, y, z, d, rx, ry, ent, then = m.groups()
                        w = dict(scene=sc, pos=[int(x), int(y)], z=int(z), face=int(d))
                        w.update({'room': [int(rx), int(ry)]} if rx else {}, **({'entrance': int(ent)} if ent else {}), **({'then': then} if then else {}))
                        out.append((c[0], w))
    return out


def act_marks(key, text, warps):
    """acts.tsv 한 줄의 warp 마다 빌드가 매긴 표시 번호를 붙임 (warps = 빌드한 모드의 act_warps)."""
    ks = [w.get('_k') for k, w in warps if k == key]
    out = []
    for part in text.split(';'):
        if ACT_WARP.fullmatch(part) and ks:
            part = '%s mark %s' % (part.rstrip(), ks.pop(0))
        out.append(part)
    return ';'.join(out)


def act_flags(text, num):
    """acts.tsv 의 set·clear 에 적은 모드의 플래그 이름을 번호로 (num = {이름: 번호})."""
    return re.sub(r'(?<= )(set|clear) ([A-Za-z_]\w*)', lambda x: '%s %s' % (x[1], num.get(x[2], x[2])), text)


def act_looks(text, num):
    """acts.tsv 의 pose 에 적은 모드의 조형([[sprite]])을 "DATA12 번호,걷는 틀"로 (num = {조형 id: 번호})."""
    return re.sub(r'(?<= of )[\w.-]+(?=;|$)', lambda x: '%d,263' % num[x[0]] if x[0] in num else x[0], text)


WARP_MARK = 0x4af       # 장면 이동 표시 바이트 (= 플래그 0x3f8~0x3ff 자리, MOD_FLAG_POOL 에서 뺌)


def warp_code(w, after_text=True):
    """warp 항목 -> 16진. 바로 앞이 대사 표면 after_text: 대사를 띄운 채 키를 기다려 창을 닫음(10).
      then 있음: [55 04 10 18] 또는 [18 55 04] — 화면을 끈 채(55 04 = [0x14] 0x400, 매 프레임 cs:82d1 이 검게) 옮김.
                 55 04 를 10 앞에 두면 10 이 창을 닫으며 다시 그릴 때 이미 검게 칠함 (대사 → 키 → 바로 암전).
      then 없음: [10] 54 04 — 화면 끔을 풀고(앞 이벤트가 어둡게 왔을 때) op 14 가 보통 장면 이동처럼 어두워졌다가 도착 뒤 밝아짐.
      뒤: [code] 04 c4 af k 72 (표시) 14 84 <장면 u16> <입구> 00 (장면 이동, 84 = 스냅숏 없이 페이드 4) 00.
    k = w['_k'] (빌드 때 Build.prep_warps 가 매김, 검사 때는 1)."""
    from ed4scene import expr_val
    (f, i), x, y, z, d, ent, then = warp_parts(w)
    sid = FILES.index(f) << 12 | i
    if then:
        out = bytes.fromhex('55 04 10 18') if after_text else bytes.fromhex('18 55 04')
    else:
        out = (b'\x10' if after_text else b'') + b'\x54\x04'
    out += bytes.fromhex(w.get('code', ''))
    out += bytes([0x04]) + expr_val(WARP_MARK) + expr_val(w.get('_k', 1)) + b'r'
    out += bytes([0x14, 0x84]) + struct.pack('<H', sid) + bytes([ent, 0x00, 0x00])
    return out.hex(' ')


def battle_parts(b):
    """{ battle = { enemies = [[마리, 몬스터 번호], ...], npc = "npc:id", escape = false, dark = false } } 검사 -> (짝 4개, obj, escape, dark)."""
    if not isinstance(b, dict):
        raise ValueError('battle 은 { enemies = [[3, 0x24]], escape = false }')
    for k in b:
        if k not in ('enemies', 'npc', 'escape', 'dark', 'note'):
            raise ValueError('battle 에 알 수 없는 항목 "%s"' % k)
    en = b.get('enemies')
    if not (isinstance(en, list) and 1 <= len(en) <= 4 and all(isinstance(p, list) and len(p) == 2 and all(isinstance(v, int) and not isinstance(v, bool) for v in p) for p in en)):
        raise ValueError('battle.enemies 는 [마리 수, 몬스터 번호] 1~4개 (적_무리_목록.md)')
    if any(not 1 <= c <= 8 or not (isinstance(m, NewMonster) or 0 <= m < MONSTER_N) for c, m in en) or sum(c for c, _ in en) > 8:
        raise ValueError('battle.enemies: 마리 수 1~8·합 8 이하, 몬스터 번호 0~0x%x' % (MONSTER_N - 1))
    # op 30 obj: 적 하나마다 obj 부터 이어진 오브젝트 하나씩을 그 자리·플래그째 전투 유닛으로 옮기고 그 오브젝트를 숨김(cs:12f9).
    # 그래서 적 수만큼 이어진 오브젝트가 있어야 함 (원본 J#114 박쥐 8 = 오브젝트 10~17). 주인공(0)이면 주인공이 숨은 채 남고,
    # 숨은(+0xc 비트 80) 오브젝트면 전투 유닛도 숨어 전투가 안 끝남.
    obj = b.get('npc')
    if isinstance(obj, str) and obj.startswith('npc:'):
        obj = 1        # 검사 때 (빌드 땐 bind_flags 가 번호로)
    if not isinstance(obj, int) or isinstance(obj, bool) or not 1 <= obj <= 0xff:
        raise ValueError('battle.npc 필요: 적 수만큼 이어진 오브젝트(보이는 상태)의 첫 번째 "npc:id"·번호 (주인공 0 은 못 씀)')
    esc = b.get('escape', False)
    if not (isinstance(esc, bool) or isinstance(esc, str) and FLAG_NAME.match(esc)):
        raise ValueError('battle.escape 는 false(도망치면 다시 싸움)·true(도망쳐도 다음으로)·"라벨"(도망치면 그 라벨로)')
    if not isinstance(b.get('dark', False), bool):
        raise ValueError('battle.dark 는 true/false')
    pairs = [tuple(p) for p in en] + [(0, 0)] * (4 - len(en))
    return pairs, obj, esc, bool(b.get('dark'))


MONSTER_N = 67          # DATA12 레코드 326~392 (64바이트, 이름 +46)
MONSTER_REC = ('DATA12', 326)
MONSTER_LEN, MONSTER_NAME_MAX = 0x40, 17
# [[monster]] values: 이름 → (기록 안의 자리들, 바이트 수, 최소, 최대). HP·MP 는 최대와 지금 값이 따로 있음
MONSTER_VALUES = {'무술레벨': ((0,), 1, 0, 99), '마법레벨': ((1,), 1, 0, 99), 'HP': ((2, 6), 2, 1, 9999), 'MP': ((4, 8), 2, 0, 9999),
                  **{k: ((0x0a + n,), 1, 0, 255) for n, k in enumerate(ITEM_STATS)},
                  '마법': ((0x12,), 1, 0, 255), '사거리': ((0x15,), 1, 0, 30),
                  '도망': ((0x18,), 1, 0, 8), '제자리': ((0x19,), 1, 0, 255), '약한상대': ((0x1a,), 1, 0, 8), '변덕': ((0x1b,), 1, 0, 255),
                  '마법빈도': ((0x1c,), 1, 0, 8), '모이기': ((0x1d,), 1, 0, 255), '특성': ((0x1f,), 1, 0, 255),
                  '공격효과': ((0x20,), 1, 0, 255), '효과확률': ((0x21,), 1, 0, 100)}


def close_rid(n):
    """몬스터 n 의 전투 접사 그림([[monster]] close)의 리소스 번호: DATA13 에 없는 뒤쪽 번호라 원래 기록이나 [[record]] 와 겹치지 않음."""
    return ALL_FILES.index('DATA13') << 12 | 0xfff - n


def member_close_rid(c):
    """새 동료 c 의 전투 접사 그림: 몬스터 256종의 번호 바로 앞."""
    return close_rid(0x100 + c - MEMBER_N)


# [[magic]]: 마법 표 ds:0x2D50 에 9바이트씩 (+4 MP, +5 위력, +6 사거리), 전투 장면의 이펙트는 마법 10~47 만 (그림, 동작) 의 표 둘
MAGIC_AT, MAGIC_ALL = 0x2d50, [*range(1, 7), *range(10, 48), *range(50, 81)]
MAGIC_VALUES = {'위력': (5, 0, 255), 'MP': (4, 0, 255), '사거리': (6, 1, 30)}
MAGIC_FX, MAGIC_FX_AT = range(10, 48), (0x2561, 0x25ad)
MAGIC_STATE, MAGIC_SLOW = (72, 75, 79, 80), 79      # 상태만 거는 새 기술의 바탕 (컨퓨젼, 바인드, 미스트, 슬립). 미스트는 slow = true 면 미스트 대신 행동력을 절반으로
MAGIC_ILLS = '독', '마비', '혼란'          # 힘으로 때리는 새 기술이 거는 상태 (ills)
MAGIC_AID = (5, 6)               # 새 기술의 바탕이 되는 회복 마법 (프레아라, 리스토어). 위력 = 최대 HP 의 몇 %를 주는지 (0 = 원래대로), 프레아라는 사거리 0 = 자기에게만, 리스토어는 field 가 있으면 0 = 쓰러진 같은 편을 자기 머리 위로 불러냄
MAGIC_RIGHT = {*range(21, 30), *range(41, 48)}      # 오른쪽으로 날아가는 이펙트 (적의 것). 나머지는 왼쪽으로
MAGIC_FOE = MAGIC_RIGHT | {20}      # 적이 쓰는 것. 20 은 원작에서 쓰는 적이 없고 이펙트 자리에 왼쪽으로 나가는 정령의 얼음이 들어 있음
MAGIC_TURN = 0x800      # 동작 번호의 이 비트 = 좌우를 뒤집어 그림 (엔진 lua/battle_anim.lua)


# 몬스터의 새 기술 ([[magic]] id, Lantern 전용). 마법 표는 90 (89 텐트·90 세계지도)에서 끝나고 바로 뒤가 다른 글이라 따로 둠
ART_FIRST, ART_MOST, ART_SIZE, ART_AT, ART_END, ART_NAME_MAX = 100, 64, 0x10, 0xe000, 0xf800, 16       # 0xf800 부터는 메뉴 임시 자리
MAGIC_FIELD = '.png', '.frames', '.cue'       # [[magic]] field 의 파일들. 소리는 그 옆의 <field>_<이름>.wav (형식은 엔진 lua/fieldart.lua 머리말)
MONSTER_MAGICS = 8              # 한 몬스터가 쓰는 마법의 수
MONSTER_ELEMENTS, MONSTER_TAKES = ['불', '땅', '바람', '물', '빛', '어둠'], 300       # [[monster]] elements 의 이름과 받는 피해(%)의 최대
MONSTER_SHARE = 8               # 공격 기술(heal 이 있으면 회복도)이 여럿일 때 하나를 쓰는 비율의 최대


def magic_fx(ds, n):
    """마법 n(10~47)의 원래 이펙트 (그림, 동작)"""
    return tuple(struct.unpack_from('<H', ds, a + 2 * (n - MAGIC_FX[0]))[0] for a in MAGIC_FX_AT)


def magic_close_rid(n):
    """마법 n 의 이펙트([[magic]] close): 새 동료의 번호 앞."""
    return close_rid(0x200 + n)


def monster_bytes(values):
    """values → {기록 안의 자리: 바이트}"""
    return {o + k: v >> 8 * k & 0xff for key, v in values.items() for o in MONSTER_VALUES[key][0] for k in range(MONSTER_VALUES[key][1])}


# [[member]] values: 이름 → (ds 주소, 사람마다의 간격, 바이트 수, 최소, 최대). 새 게임의 상태(ds:0~0xaff)는 세이브와 같은 자리라 세이브의 동료도 같은 표로 읽고 고침.
# 사람 = ITEM_USERS 차례. 0x6a0 = 기록(레벨·능력치·마법), 0x818·0x84c = 무술·마법 경험치(u32), 0x880 = 장비 넷, 0x8c0 = 검술 길드 칭호와 익힌 마법 수, 0x9c9 = 성장 기준값 9, 0x227b = 성장률 9 (어빈의 것은 0x9c0).
MEMBER_GROW = ['HP', 'MP'] + ITEM_STATS[:7]
MEMBER_GEAR = ['무기', '갑옷', '방패', '장신구']
MEMBER_VALUES = {'무술레벨': (0x6a0, 24, 1, 1, 50), '마법레벨': (0x6a1, 24, 1, 0, 50), 'HP': (0x6a2, 24, 2, 1, 999), 'MP': (0x6a4, 24, 2, 0, 999),
                 **{k: (0x6aa + n, 24, 1, 0, 255) for n, k in enumerate(ITEM_STATS[:7])}, '이동력': (0x6b1, 24, 1, 1, 15),
                 '마법계열': (0x6b2, 24, 1, 1, 65), '익힌마법': (0x8c1, 2, 1, 0, 10), '고유마법': (0x6b4, 24, 1, 0, 80),
                 **{k: (0x880 + n, 4, 1, 0, 255) for n, k in enumerate(MEMBER_GEAR)}, **{'성장' + k: (0x227b + n, 9, 1, 0, 200) for n, k in enumerate(MEMBER_GROW)}}
MEMBER_PROLOGUE = {'마법계열', '고유마법'} | {'성장' + k for k in MEMBER_GROW}      # 어빈의 이것은 프롤로그의 답이 정함 (엔진 A#6:1927)
MEMBER_EXP, MEMBER_BASE, MEMBER_IRVIN = (0x818, 0x84c), 0x9c9, 0x9c0
# 새 동료 (Lantern 전용): 번호 13~24, 표는 ds:0xa000 (DOS 에서는 장면 자리, Lantern 은 쓰지 않음)부터 한 사람에 0x80 바이트, 이름은 그 뒤
MEMBER_N, MEMBER_MOST, MEMBER_AT, MEMBER_BLOCK, MEMBER_NAME_MAX = 13, 12, 0xa000, 0x80, 8
MEMBER_WEAPONS = ['소드', '액스', '메이스', '나이프', '윕', '부메랑']      # 상태 창의 무기 표시(타일 0x3f0~)의 차례이기도 함


def member_at(d, c, key):
    """값의 주소. 세이브(0xb00 바이트)에는 성장률이 어빈의 것만 있음 (없으면 None)"""
    a = MEMBER_VALUES[key][0] + MEMBER_VALUES[key][1] * c
    if a >= 0x227b and c == 0:
        a += MEMBER_IRVIN - 0x227b
    return a if a < len(d) else None


def member_get(d, c, o=0):
    """d 의 o 부터가 ds:0 → {이름: 값}"""
    return {k: int.from_bytes(d[o + a:o + a + v[2]], 'little') for k, v in MEMBER_VALUES.items() for a in [member_at(d, c, k)] if a is not None}


def member_put(d, c, values, o=0, rates=None):
    """동료 c 의 값을 바꿈. 레벨에 맞춰 경험치를 옮기고, 레벨이 오를 때 능력치를 제 성장률의 선으로 끌어당기는 기준값도 같이 옮겨 고친 값이 그 뒤로도 이어지게 함.
    rates = 세이브에 없는 성장률 {이름: 값}."""
    was = {**(rates or {}), **member_get(d, c, o)}
    now = {**was, **values}
    for k, v in values.items():
        a = member_at(d, c, k)
        if a is None:
            raise ValueError('세이브에는 %s 의 %s 가 없음' % (ITEM_USERS[c], k))
        d[o + a:o + a + MEMBER_VALUES[k][2]] = v.to_bytes(MEMBER_VALUES[k][2], 'little')
    for k, a in (('HP', 0x6a6), ('MP', 0x6a8)):         # 지금 값: 가득이었으면 가득, 아니면 넘치지만 않게
        a += o + 24 * c
        cur = int.from_bytes(d[a:a + 2], 'little')
        if now[k] != was[k]:
            d[a:a + 2] = (now[k] if cur == was[k] else min(cur, now[k])).to_bytes(2, 'little')
    for k, a in zip(('무술레벨', '마법레벨'), MEMBER_EXP):
        if now[k] != was[k]:                             # 레벨 L 은 (L-1)*1000 부터. 다음 레벨까지 모은 만큼은 그대로
            a += o + 4 * c
            low = lambda v: max(v - 1, 0) * 1000
            e = int.from_bytes(d[a:a + 4], 'little') - low(was[k])
            d[a:a + 4] = (low(now[k]) + min(max(e, 0), 999) * (now[k] > 0)).to_bytes(4, 'little')
    for n, k in enumerate(MEMBER_GROW):
        lv = lambda v: max(v['무술레벨'], v['마법레벨']) if k == '행동력' else v['무술레벨' if k in ('HP', '공격력', '방어력', '기능력') else '마법레벨']
        line = lambda v: (lv(v) + 9) * v['성장' + k] >> 4
        move = now[k] - was[k] - line(now) + line(was)
        a = o + MEMBER_BASE + 9 * c + n
        d[a] = min(max(d[a] + move, 0), 255)


class NewMonster(int):
    """[[monster]] 의 번호 — battle_parts 가 직접 적은 번호와 가려냄."""


def battle_items(b, k, after_text):
    """battle 항목 -> hook body 항목들. 바닐라 꼴(J#55 @0x238, J#78 @0x90e): [10] 26 <마리·번호 ×4> 01 7b 30 <obj> 01 62 60 <아니면>.
    op 26 = 적 4칸(ds:0x5fcc, 합 1~8 이면 전투 예약), 식 안 7b 30 obj = op 30 실행값: obj 자리에서 전투(cs:cb48 → 1669·16d3) 뒤
    [0x1f] (1 이김, 2 짐 = 엔진이 게임 오버, 3 도망). dark = op 5b (끝난 뒤 밝히지 않음, [0x169c]=0).
    escape: false = 도망치면 다시 같은 전투, true = 결과 상관없이 다음 항목, "라벨" = 도망치면 그 라벨로."""
    pairs, obj, esc, dark = battle_parts(b)
    op = 0x5b if dark else 0x30
    lab = '__btl%d' % k
    pre = ['10'] if after_text else []           # 대사 창 닫기 (다시 싸울 때는 건너뜀)
    head = '26 ' + ' '.join('%02x %02x' % p for p in pairs)
    if esc is True:
        return pre + [head + ' %02x %02x' % (op, obj)]
    tgt = lab if esc is False else esc
    return pre + [{'label': lab}, head + ' 01 7b %02x %02x 01 62 60 {@%s}' % (op, obj, tgt)]


def talk_warps(pages):
    """pages 의 { warp = {...} }·{ battle = {...} } 항목을 16진(·라벨)으로 바꿈. 각 항목은 그 키만."""
    out, nb = [], 0
    for k, pg in enumerate(pages):
        prev = pages[k - 1] if k else None
        after_text = isinstance(prev, dict) and 'lines' in prev
        if isinstance(pg, dict) and 'warp' in pg:
            if set(pg) != {'warp'}:
                raise ValueError('warp 항목은 { warp = { scene = .., pos = [x, y], z = .., face = .., then = .. } } 만')
            out.append(warp_code(pg['warp'], after_text))
        elif isinstance(pg, dict) and 'battle' in pg:
            if set(pg) != {'battle'}:
                raise ValueError('battle 항목은 { battle = { enemies = [[3, 0x24]], escape = false } } 만')
            out += battle_items(pg['battle'], nb, after_text)
            nb += 1
        else:
            out.append(pg)
    return out


def mem_assign(addr, val):
    """op 04 식 「[addr] = val」 (addr 0x2000 비트 = 워드, 값은 e0 u16). 부스트 모드 워프와 같은 꼴."""
    return b'\x04\xe0' + struct.pack('<H', addr) + b'\xe0' + struct.pack('<H', val) + b'\x72'


def warp_check(k, skip):
    """[표시 바이트] != k 이면 skip 으로: 01 84 af <k> 62 60 <skip>."""
    from ed4scene import expr_val
    return b'\x01' + mem_byte(WARP_MARK) + expr_val(k) + b'\x62\x60' + struct.pack('<H', skip)


def place_fn(s, fn):
    """fn(놓일 위치) -> 바이트 를 장면 빈 칸(작은 것부터) 또는 끝에 놓고 위치를 돌려줌."""
    size = len(fn(0))
    hole = next((h for h in sorted(s.holes, key=lambda h: h[1] - h[0]) if h[1] - h[0] >= size), None)
    at = hole[0] if hole else len(s.d)
    b = fn(at)
    assert len(b) == size and s.alloc(b) == at
    return at


def page_warps(pages):
    """pages 안 warp 표 목록 (검사·배정용)."""
    return [pg['warp'] for pg in pages if isinstance(pg, dict) and 'warp' in pg] if isinstance(pages, list) else []


def touch_talk(pages):
    """조사·밟기 칸 대사(화자가 있는 쪽): 첫 화자 지정 + 텍스트. 끝 10 00 은 add_touches 가 붙임."""
    first = next((pg['speaker'] for pg in pages if isinstance(pg, dict) and 'speaker' in pg), '지문')
    from ed4scene import speaker_op
    return speaker_op(first) + enc_pages(first, pages)


def walk_end(steps):
    """걸음 목록 -> 끝 자리 (x, y). 모르는 쪽은 None (79/7b = x, 7a/7c = y, 71·8b·8c = x y)."""
    x = y = None
    for t in steps:
        try:
            b = bytes.fromhex(t)
        except (ValueError, TypeError):
            continue
        if len(b) == 2 and b[0] in (0x79, 0x7b):
            x = b[1]
        elif len(b) == 2 and b[0] in (0x7a, 0x7c):
            y = b[1]
        elif len(b) == 3 and b[0] in (0x71, 0x8b, 0x8c):
            x, y = b[1], b[2]
    return x, y


def walk_parts(wk):
    """walk 검사·분해 -> (신호, 걸음 바이트 목록, 방향)."""
    sig = wk.get('signal', 0x3c)
    if not isinstance(sig, int) or not 1 <= sig < 0x5f:
        raise ValueError('walk.signal 은 1~0x5e (장면이 안 쓰는 신호 값, 다음 값도 씀)')
    steps = [bytes.fromhex(t) for t in wk['steps']]
    for t in steps:
        if not t or t[0] not in (0x71, 0x79, 0x7a, 0x7b, 0x7c, 0x8b, 0x8c) or len(t) != (3 if t[0] in (0x71, 0x8b, 0x8c) else 2):
            raise ValueError('walk.steps 는 걷기 명령만: 79 x / 7a y (천천히 x·y), 7b x / 7c y (빨리), 71 x y (천천히 대각선), 8c x y: %s' % t.hex(' '))
    from ed4scene import FACE
    face = wk.get('face')
    d = FACE.get(face, face) if face is not None else None
    if d is not None and (not isinstance(d, int) or not 0 <= d <= 7):
        raise ValueError('walk.face 는 위·아래·왼쪽·오른쪽 또는 0~7')
    touch_talk(wk['pages'])
    return sig, steps, d


def add_walk(s, wk):
    """밟기 칸 대사 뒤 주인공 자동 걷기 + 도착 뒤 대사. 반환 = 조사 스크립트 끝에 붙일 바이트(신호 켜기).
    원본 꼴(A#0 장면 스레드 05 → 21 02d8, A#16 사서관 걷기·신호 0x0a → 0e 0c 09):
      조사 스크립트 끝: 04 c4 35 S 72 (신호 S) → 10 00 으로 끝나 메인이 멈춤.
      장면 스레드 앞: [S] 21 <주인공 블록> 00 / [S+1] 0e <이어질 대사> 00 / 그 밖엔 원래 스레드.
      주인공 블록(op 21 = di 를 주인공 구조체 0x20 으로 두고 실행): 03 0a 71 60 단계 분기, 단계마다 걷기 명령(도착하면 [di+0xa]+1, cs:b1f1 등),
        마지막 단계: [16 00 방향] 05 0a 00 72 (단계 0으로) 04 c4 35 S+1 72.
      이어질 대사: 04 c4 35 00 72 (신호 0) + 대사 + 10 00. 장면에 대사 페이지가 있으면 대사는 5f 로 뺌."""
    sig, steps, face = walk_parts(wk)
    from ed4scene import expr_val
    cont_txt = walk_talk(wk['pages'])
    if s.pager:
        cont_txt = s.page_call(cont_txt)
    n = len(steps)
    sig_b = expr_val(sig)

    def blk(at):     # 주인공 블록 + 이어질 대사 (장면 빈 자리나 끝에 따로 놓음)
        tbl = at + 6 + 4 * (n + 1) + 2
        bodies, p = [], tbl
        for t in steps:
            bodies.append((p, t + b'\x02'))
            p += len(t) + 3
        last = (bytes([0x16, 0x00, face, 0x09]) if face is not None else b'') + b'\x05\x0a\x00\x72\x04\xc4\x35' + expr_val(sig + 1) + b'\x72'
        bodies.append((p, last + b'\x02'))
        p += len(last) + 3
        end = p
        hdr = b'\x03\x0a\x71\x60' + struct.pack('<H', n + 1) + b''.join(struct.pack('<HH', k, a) for k, (a, _) in enumerate(bodies)) + struct.pack('<H', end)
        body = b''.join(b + struct.pack('<H', end) for _, b in bodies)
        out = hdr + body + b'\x00'
        cont = at + len(out)
        from ed4scene import resolve_face
        out += b'\x04\xc4\x35\x00\x72' + resolve_face(cont_txt, cont + 5) + b'\x10\x00'    # face = "주인공" 자리표 펼침 (페이지면 이미 펼쳐짐)
        return out, cont
    size = len(blk(0)[0])
    hole = next((h for h in sorted(s.holes, key=lambda h: h[1] - h[0]) if h[1] - h[0] >= size), None)
    at = hole[0] if hole else len(s.d)
    data, cont = blk(at)
    assert s.alloc(data) == at
    hb = at

    def pre(start):
        p2 = start + 12                  # 01 84 35 S 62 60 <p2> (8) + 21 <hb> (3) + 00
        p3 = p2 + 12                     # 그 뒤 = prepend_init 이 붙이는 02 <원래 스레드>
        return (b'\x01\x84\x35' + sig_b + b'\x62\x60' + struct.pack('<H', p2) + b'\x21' + struct.pack('<H', hb) + b'\x00'
                + b'\x01\x84\x35' + expr_val(sig + 1) + b'\x62\x60' + struct.pack('<H', p3) + b'\x0e' + struct.pack('<H', cont) + b'\x00')
    s.prepend_thread(pre)
    return b'\x04\xc4\x35' + sig_b + b'\x72'


def walks_parts(wl):
    """walk 목록 검사·분해 -> ([(걷는 오브젝트 0=주인공, 걸음 바이트 목록, 방향, 숨김, pages)], 첫 신호)."""
    if not isinstance(wl, list) or not wl:
        raise ValueError('walk 목록이 비었음')
    sig = wl[0].get('signal', 0x3c) if isinstance(wl[0], dict) else 0x3c
    if not isinstance(sig, int) or sig < 1 or sig + 2 * len(wl) > 0x60:
        raise ValueError('walk 첫 항목 signal 은 1 이상, signal + 2×항목 수 <= 0x60 (장면이 안 쓰는 신호 값들)')
    out = []
    for n, w in enumerate(wl, 1):
        if not isinstance(w, dict) or 'steps' not in w:
            raise ValueError('walk %d번: { npc = "npc:id" | 번호 (생략 = 주인공), steps = [...], face = .., hide = true, pages = [...] }' % n)
        for k in w:
            if k not in ('npc', 'steps', 'face', 'hide', 'pages', 'signal', 'note', 'through'):
                raise ValueError('walk %d번: 알 수 없는 항목 "%s"' % (n, k))
        if 'signal' in w and n > 1:
            raise ValueError('walk %d번: signal 은 첫 항목에만 (뒤 항목은 signal+2, +4 …)' % n)
        who = w.get('npc', 0)
        if who == '주인공':
            who = 0
        if isinstance(who, str) and who.startswith('npc:'):
            who = 1        # 검사 때 (빌드 땐 bind_flags 가 번호로 바꿈)
        if not isinstance(who, int) or not 0 <= who <= 0xff:
            raise ValueError('walk %d번: npc 는 "npc:id"(이 모드 [[npc]] id), 장면 오브젝트 번호, 생략 = 주인공' % n)
        if w.get('hide') and who == 0:
            raise ValueError('walk %d번: 주인공은 hide 못 함' % n)
        _, steps, face = walk_parts({'steps': w['steps'], 'face': w.get('face'), 'pages': w.get('pages', [])})
        if not isinstance(w.get('through', False), bool):
            raise ValueError('walk %d번: through 는 true/false' % n)
        out.append((who, steps, face, bool(w.get('hide')), w.get('pages', []), bool(w.get('through'))))
    return out, sig


def add_walks(s, wl, conts=None):
    """밟기·조사 칸 대사 뒤 차례로 걷기(주인공·NPC) + 각 걷기 뒤 대사. 반환 = 조사 스크립트 끝에 붙일 바이트(첫 신호 켜기).
    항목 i 신호 Si = signal + 2i. 걷기 블록(단계 03 0a 71 분기, 걸음 명령은 도착하면 [di+0xa]+1 — add_walk 와 같음)의 마지막 단계:
      [16 obj 방향 09] 05 0a 00 72 (단계 0) 04 c4 35 <다음> 72 [1d obj 80 09 = 숨김]. 다음 = 대사가 있으면 Si+1, 없으면 S(i+1) (끝이면 0).
    주인공: 장면 스레드 앞 [Si] 21 <블록> 00.
    NPC: 그 오브젝트 자동 행동(w12) 자리를 [Si] <블록> → 00 … 다 아니면 원래 자동 행동(없으면 00) 으로 바꿈.
      (원본 D#41 오브젝트 8 자동 행동 0x12ff 꼴: 03 84 35 60 신호 분기 → 03 0a 71 60 단계 분기, 7b·7c·8c 걸음)
    대사: 장면 스레드 앞 [Si+1] 0e <이어질 대사> 00, 이어질 대사 = 04 c4 35 00 72 + 대사 + [04 c4 35 S(i+1) 72] + 10 00."""
    from ed4scene import expr_val, resolve_face
    parts, sig = walks_parts(wl)
    last_i = len(parts) - 1

    def S(i):
        return sig + 2 * i

    def setsig(v):
        return bytes([0x04, 0xc4, 0x35]) + expr_val(v) + bytes([0x72])

    def jmp(a):
        return bytes([0x02]) + struct.pack('<H', a)

    def chk(sg, a):     # [0x435] == sg 가 아니면 a 로
        return bytes([0x01, 0x84, 0x35]) + expr_val(sg) + bytes([0x62, 0x60]) + struct.pack('<H', a)

    def stage_blk(obj, steps, face, hide, nxt, through=False):
        """단계 분기 블록 fn(at) -> 바이트. 끝나면 블록 바로 뒤로 감.
        through = 걷는 동안 +0xc 비트 0x20 (cs:bea2: 다른 오브젝트와 충돌 안 함), 마지막 단계에서 끔.
        원래 0x20 이던 오브젝트는 그대로 둠: 여기서 켰을 때만 비트 0x10 을 함께 켜 표시하고, 끝에 그 표시가 있으면 둘 다 끔."""
        n = len(steps)
        pre = bytes.fromhex('050c200c712068661068697a') if through else b''      # self+0xc |= 0x20 | (!(self+0xc & 0x20) & 0x10)

        def fn(at):
            tbl = at + 6 + 4 * (n + 1) + 2
            bodies, p = [], tbl
            for t2 in steps:
                bodies.append((p, pre + t2))
                p += len(pre + t2) + 3
            last = ((bytes.fromhex('050c0c711068036e79') if through else b'')    # self+0xc ^= (self+0xc & 0x10) * 3
                    + (bytes([0x16, obj, face, 0x09]) if face is not None else b'') + bytes([0x05, 0x0a, 0x00, 0x72]) + setsig(nxt)
                    + (bytes([0x1d, obj, 0x80, 0x09]) if hide else b''))
            bodies.append((p, last))
            end = p + len(last) + 3
            hdr = bytes([0x03, 0x0a, 0x71, 0x60]) + struct.pack('<H', n + 1) + b''.join(struct.pack('<HH', k, a) for k, (a, _) in enumerate(bodies)) + struct.pack('<H', end)
            assert len(hdr) == tbl - at
            return hdr + b''.join(b + jmp(end) for _, b in bodies)
        return fn

    def put(fn):
        size = len(fn(0))
        hole = next((h for h in sorted(s.holes, key=lambda h: h[1] - h[0]) if h[1] - h[0] >= size), None)
        at = hole[0] if hole else len(s.d)
        b = fn(at)
        assert len(b) == size and s.alloc(b) == at
        return at

    thread = []          # (신호, op 21|0e, 주소)
    by_npc = {}
    for i, (who, steps, face, hide, pages, through) in enumerate(parts):
        nxt = S(i) + 1 if pages else (S(i + 1) if i < last_i else 0)
        blk = stage_blk(who, steps, face, hide, nxt, through)
        if who == 0:
            at = put(lambda a, blk=blk: blk(a) + b'\x00')
            thread.append((S(i), 0x21, at))
        else:
            by_npc.setdefault(who, []).append((S(i), blk))
        if pages:
            txt = walk_talk(pages)
            tail = (setsig(S(i + 1)) if i < last_i else b'') + b'\x10\x00'
            if s.pager and not code_only(pages):       # code 만이면 장면에 (점프가 있으면 페이지에선 틀림)
                body = s.page_call(txt)
                at = put(lambda a, body=body, tail=tail: setsig(0) + body + tail)
            else:
                at = put(lambda a, txt=txt, tail=tail: setsig(0) + resolve_face(txt, a + len(setsig(0))) + tail)
            thread.append((S(i) + 1, 0x0e, at))
            if conts is not None:
                conts.append(at)
    for obj, lst in by_npc.items():
        if not 1 <= obj <= s.nobj:
            raise ValueError('walk: 오브젝트 %d 없음 (1~%d)' % (obj, s.nobj))
        slot = s.w(12) + 2 * (obj - 1)
        orig = struct.unpack_from('<H', s.d, slot)[0]

        def fn(at, lst=lst, orig=orig):
            # [01 84 35 Si 62 60 <다음 검사>] 블록i 02 END … [02 원래] END: 00
            lens = [len(chk(sg, 0)) + len(blk(0)) + 3 for sg, blk in lst]
            end = at + sum(lens) + (3 if orig != 0x8000 else 0)
            out, p = b'', at
            for (sg, blk), ln in zip(lst, lens):
                c = chk(sg, p + ln)
                out += c + blk(p + len(c)) + jmp(end)
                p += ln
            if orig != 0x8000:
                out += jmp(orig)
            assert at + len(out) == end
            return out + b'\x00'
        at = put(fn)
        s.d[slot:slot + 2] = struct.pack('<H', at)

    def pre(start):
        out, p = b'', start
        for sg, op, at in thread:
            ln = len(chk(sg, 0)) + 4
            out += chk(sg, p + ln) + bytes([op]) + struct.pack('<H', at) + b'\x00'
            p += ln
        return out
    if thread:
        s.prepend_thread(pre)
    return setsig(sig)


def quest_registry(folder):
    """설치기록.json 의 의뢰 번호 배정 {모드 id: {id: 번호}}."""
    p = os.path.join(folder, '설치기록.json')
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding='utf-8')).get('quests', {})
        except (ValueError, OSError):
            pass
    return {}


def assign_quests(vanilla_dir, mods, b=None):
    """새 의뢰 번호 배정: 설치기록에 있으면 그대로(세이브 호환), 새 id 는 아무도(꺼진 모드 포함) 안 쓴 앞 번호.
    Lantern 빌드는 QUEST_POOL_LANTERN 도 씀: Lantern 에서만 쓰는 모드는 그 번호부터, 다른 모드는 QUEST_POOL 이 다 찬 뒤에."""
    reg = quest_registry(vanilla_dir)
    taken = {n for mp in reg.values() for n in mp.values()}
    for m in mods:
        ids = [x.get('id') for x in m.quests if isinstance(x, dict) and isinstance(x.get('id'), str)] if isinstance(m.quests, list) else []
        old = reg.get(m.id, {})
        qmap = {}
        pool = QUEST_POOL
        if b and b.lantern:
            pool = QUEST_POOL_LANTERN + QUEST_POOL if m.t.get('made_with') == LANTERN_MADE else QUEST_POOL + QUEST_POOL_LANTERN
        for x in ids:
            if x in old:
                qmap[x] = old[x]
                if b and not b.lantern and old[x] in QUEST_POOL_LANTERN:
                    b.note('오류', m, '새 의뢰 %s: 번호 %#x 는 Lantern 에서만 쓸 수 있음' % (x, old[x]))
                continue
            n = next((n for n in pool if n not in taken), None)
            if n is None:
                if b:
                    b.note('오류', m, '새 의뢰 번호가 모자람 (%d개까지)' % len(pool))
                break
            qmap[x] = n
            taken.add(n)
        m.quest_map = qmap
        m.quest_bound = set(qmap)
        if b and qmap:
            b.note('정보', m, '의뢰 번호: %s' % ', '.join('%s=%#x' % (x, qmap[x]) for x in ids if x in qmap))
    other = {'%s/%s' % (m.id, x): n for m in mods for x, n in m.quest_map.items()}      # 다른 모드의 의뢰는 "모드 id/id"
    for m in mods:
        m.quest_map = dict(other, **{x: m.quest_map[x] for x in m.quest_bound})
        check_lang_names(QUEST_NAME, '의뢰', m, m.quest_map, b)


QUEST_NAME = {'acts.tsv': re.compile(r'(?<= job )([A-Za-z][\w./-]*)(?=,\d)'), 'flow.tsv': re.compile(r'\{quest:([\w./-]+)\}')}
ITEM_NAME = {'acts.tsv': re.compile(r'(?:(?<= give )|(?<= take ))([A-Za-z][\w./-]*)(?=,\d)'), 'flow.tsv': re.compile(r'\{item:([\w./-]+)\}')}
MONSTER_NAME = {'acts.tsv': re.compile(r'(?<=,)monster:([A-Za-z_]\w*)')}
MEMBER_NAME = {'acts.tsv': re.compile(r'(?:(?<= join )|(?<= leave )|(?<= follow )|(?<= with )|(?<= heal )|(?<= hurt ))(?!all\b)([A-Za-z][\w./-]*)'), 'flow.tsv': re.compile(r'\{member:([\w./-]+)\}')}


def check_lang_names(names, what, m, num, b):
    """lang 표에 적힌 의뢰(acts.tsv 의 "job 이름,상태", flow.tsv 의 {quest:이름})·아이템("give 이름,개수", {item:이름})·몬스터("fight 마리 수,monster:이름")·동료("join 이름", {member:이름})가 있는 것인지."""
    for f in names if b else ():
        p = os.path.join(m.folder, 'lang', f)
        for x in sorted(set(names[f].findall(open(p, encoding='utf-8-sig').read()))) if os.path.exists(p) else ():
            if x not in num:
                b.note('오류', m, 'lang\\%s: %s %s 가 없음 (그 모드가 켜져 있지 않거나 id 가 틀림)' % (f, what, x))


def lang_numbers(f, text, m):
    """그 이름들을 번호로 (acts 는 십진수, flow 는 16진 한 바이트, 말하는 사람 p{member:이름} 은 십진수)."""
    if f == 'flow.tsv':
        text = re.sub(r'(?<= p)\{member:([\w./-]+)\}', lambda x: str(m.member_map.get(x[1], x[0])), text)
    for names, num in ((QUEST_NAME, m.quest_map), (ITEM_NAME, m.item_map), (MONSTER_NAME, m.monster_map), (MEMBER_NAME, m.member_map)):
        text = text if f not in names else names[f].sub(lambda x: x[0] if x[1] not in num else str(num[x[1]]) if f == 'acts.tsv' else '%02x' % num[x[1]], text)
    return text


def flow_values(text, flags, npcs):
    """flow.tsv 의 raw 식 안: {기록 이름}·{local:이름} → 식 값, {npc:id} → 인물 번호 한 바이트 (mod.toml 의 when 과 같은 꼴)."""
    def one(x):
        if x[1] in npcs:
            return '%02x' % npcs[x[1]]
        return expr_val(flags[x[1]]).hex(' ') if x[1] in flags else x[0]
    return re.sub(r'\{((?:local:|npc:)?[A-Za-z_]\w*)\}', one, text)


def item_registry(folder):
    """설치기록.json 의 아이템 번호 배정 {모드 id: {id: 번호}}."""
    p = os.path.join(folder, '설치기록.json')
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding='utf-8')).get('items', {})
        except (ValueError, OSError):
            pass
    return {}


def assign_items(vanilla_dir, mods, b=None):
    """새 아이템 번호 배정: 설치기록에 있으면 그대로(세이브 호환), 새 id 는 아무도(꺼진 모드 포함) 안 쓴 앞 번호.
    Lantern 빌드는 의뢰처럼 ITEM_POOL_LANTERN 도 씀: Lantern 에서만 쓰는 모드는 그 번호부터, 다른 모드는 ITEM_POOL 이 다 찬 뒤에."""
    reg = item_registry(vanilla_dir)
    taken = {n for mp in reg.values() for n in mp.values()}
    for m in mods:
        imap = {}
        pool = ITEM_POOL
        if b and b.lantern:
            pool = ITEM_POOL_LANTERN + ITEM_POOL if m.t.get('made_with') == LANTERN_MADE else ITEM_POOL + ITEM_POOL_LANTERN
        for x in table_ids(m.items):
            n = reg.get(m.id, {}).get(x)
            if n in ITEM_POOL_LANTERN and b and not b.lantern:
                b.note('오류', m, '새 아이템 %s: 번호 %#x 는 Lantern 에서만 쓸 수 있음' % (x, n))
            if n is None:
                n = next((n for n in pool if n not in taken), None)
            if n is None:
                if b:
                    b.note('오류', m, '새 아이템 번호가 모자람 (모든 모드 합쳐 %d개까지)' % len(pool))
                break
            imap[x] = n
            taken.add(n)
        m.item_map = imap
        m.item_bound = set(imap)
        if b and imap:
            b.note('정보', m, '아이템 번호: %s' % ', '.join('%s=%#x' % kv for kv in imap.items()))
    other = {'%s/%s' % (m.id, x): n for m in mods for x, n in m.item_map.items()}      # 다른 모드의 아이템은 "모드 id/id"
    for m in mods:
        m.item_map = dict(other, **{x: m.item_map[x] for x in m.item_bound})
        check_lang_names(ITEM_NAME, '아이템', m, m.item_map, b)
        for q in m.quests if b and isinstance(m.quests, list) else ():
            for v in q.get('items', []) if isinstance(q, dict) and isinstance(q.get('items', []), list) else ():
                if isinstance(v, str) and v not in m.item_map:
                    b.note('오류', m, '[[quest]] %s: 아이템 %s 가 없음 (그 모드가 켜져 있지 않거나 id 가 틀림)' % (q.get('id'), v))


def monster_registry(folder):
    """설치기록.json 의 새 몬스터 번호 배정 {모드 id: {id: 번호}}."""
    p = os.path.join(folder, '설치기록.json')
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding='utf-8')).get('monsters', {})
        except (ValueError, OSError):
            pass
    return {}


def assign_monsters(vanilla_dir, mods, b=None):
    """새 몬스터 번호 배정: 아이템처럼 설치기록에 있으면 그대로(몬스터 도감에 번호가 남음), 새 id 는 67 부터 안 쓴 앞 번호."""
    reg = monster_registry(vanilla_dir)
    taken = {n for mp in reg.values() for n in mp.values()}
    for m in mods:
        mmap = {}
        for x in table_ids(m.monsters):
            n = reg.get(m.id, {}).get(x)
            if n is None:
                n = next((n for n in range(MONSTER_N, 0x100) if n not in taken), None)
            if n is None:
                if b:
                    b.note('오류', m, '새 몬스터 번호가 모자람')
                break
            mmap[x] = NewMonster(n)
            taken.add(n)
        m.monster_map = mmap
        m.monster_bound = set(mmap)
        check_lang_names(MONSTER_NAME, '몬스터', m, mmap, b)


def assign_magics(mods, b=None):
    """몬스터의 새 기술 번호 배정: 쌓는 모드들의 차례대로. 세이브에 남지 않는 번호라 설치기록에 적지 않고 빌드마다 새로 정함."""
    q = ART_FIRST
    for m in mods:
        m.magic_map = {}
        for x in table_ids(m.magics):
            if q >= ART_FIRST + ART_MOST:
                if b:
                    b.note('오류', m, '새 기술이 너무 많음 (모든 모드 합쳐 %d개까지)' % ART_MOST)
                break
            m.magic_map[x] = q
            q += 1
        m.magic_bound = set(m.magic_map)
    other = {'%s/%s' % (m.id, x): n for m in mods for x, n in m.magic_map.items()}      # 다른 모드의 기술은 "모드 id/id"
    for m in mods:
        m.magic_map = dict(other, **m.magic_map)


def member_registry(folder):
    """설치기록.json 의 새 동료 번호 배정 {모드 id: {id: 번호}}."""
    p = os.path.join(folder, '설치기록.json')
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding='utf-8')).get('members', {})
        except (ValueError, OSError):
            pass
    return {}


def assign_members(vanilla_dir, mods, b=None):
    """새 동료 번호 배정: 설치기록에 있으면 그대로, 새 id 는 안 쓴 앞 번호, 그것도 없으면 지금 안 켠 모드의 번호
    (세이브는 번호가 아니라 모드 id/id 로 사람을 찾으므로 다른 번호가 되어도 됨)."""
    reg = member_registry(vanilla_dir)
    use = {(m.id, x) for m in mods for x in table_ids(m.members)}
    used, kept = set(), {}
    for i, mp in reg.items():
        for x, n in mp.items():
            if (i, x) in use and n not in used:
                used.add(n)
                kept[i, x] = n
    old = {n for mp in reg.values() for n in mp.values()}
    pool = range(MEMBER_N, MEMBER_N + MEMBER_MOST)
    for m in mods:
        nmap = {}
        for x in table_ids(m.members):
            n = kept.get((m.id, x))
            if n is None:
                n = next((n for n in pool if n not in old | used), next((n for n in pool if n not in used), None))
            if n is None:
                if b:
                    b.note('오류', m, '새 동료가 너무 많음 (모든 모드 합쳐 %d명까지)' % MEMBER_MOST)
                break
            nmap[x] = n
            used.add(n)
        m.member_map = nmap
        m.member_bound = set(nmap)
    other = {'%s/%s' % (m.id, x): n for m in mods for x, n in m.member_map.items()}      # 다른 모드의 동료는 "모드 id/id"
    for m in mods:
        m.member_map = dict(other, **{x: m.member_map[x] for x in m.member_bound})
        check_lang_names(MEMBER_NAME, '동료', m, m.member_map, b)


def page_text(pg):
    """대사 쪽(줄 목록·대사 표)의 글을 한 줄로. 대사가 아니면 None."""
    lines = pg.get('lines') if isinstance(pg, dict) else pg
    return ' '.join(lines) if isinstance(lines, list) and lines and all(isinstance(v, str) for v in lines) else None


def splice_inserts(mods, b):
    """[[insert]]: 다른 모드 항목(mod 의 key = item)의 대사 목록에 쪽을 끼움. 그 모드의 mod.toml 은 그대로 두고 읽어 둔 항목의 사본에만.
    끼운 쪽의 화자 npc:id·{이름} 은 그 항목이 든 모드 기준. 원래 글의 키 번호는 밀리지 않음 (_ikey·_gone)."""
    by = {m.id: m for m in mods}
    for m in mods:
        m._raw = m._own
    for m in mods:
        for x in m.inserts if not any(lv == '오류' for lv, _ in m.validate_inserts()) else []:
            who = '끼우기 %s' % x['key']
            t = by.get(x['mod'])
            if t is None:
                b.note('알림', m, '%s: 모드 "%s" 가 켜져 있지 않아 건너뜀' % (who, x['mod']))
                continue
            if t._raw is t._own:
                t._raw = copy.deepcopy(t._own)
            hit = [(a, it) for a in t.FLAG_ATTRS for it in t._raw[a] if isinstance(it, dict) and it.get('key') == x['item']]
            if not hit:
                b.note('오류', m, '%s: %s 에 key "%s" 항목이 없음' % (who, t.name, x['item']))
                continue
            a, it = hit[0]
            how = next(q for q in ('after', 'before', 'replace') if q in x)
            at = [(ps, i) for ps in (it.get(q) for q in ('pages', 'pages_repeat', 'body', 'thread')) if isinstance(ps, list)
                  for i, pg in enumerate(ps) if '_ikey' not in pg and x[how] in (page_text(pg) or '')]
            if len(at) != 1:
                b.note('오류', m, '%s: %s 의 "%s" 에서 "%s" 대사를 %s' % (who, t.name, x['item'], x[how], '여러 곳에서 찾음' if at else '못 찾음'))
                continue
            ps, i = at[0]
            cur = it.get('obj')                  # 끼운 자리 뒤에 화자 없이 이어지는 쪽의 화자
            for pg in ps[:i + (how != 'before')]:
                if isinstance(pg, dict) and 'speaker' in pg:
                    cur = pg['speaker']
            new = [dict(copy.deepcopy(pg), _ikey='%s.%s.%d' % (m.id, x['key'], n)) for n, pg in enumerate(x['pages'], 1)]
            if how == 'replace':
                new[0]['_gone'] = 1 + (ps[i].get('_gone', 0) if isinstance(ps[i], dict) else 0)
            j = i + (how != 'before')
            last = [pg['speaker'] for pg in new if 'speaker' in pg][-1]
            if j < len(ps) and a != 'texts' and page_text(ps[j]) and last != cur and not (isinstance(ps[j], dict) and 'speaker' in ps[j]):
                if cur is None:
                    b.note('오류', m, '%s: 뒤에 이어지는 대사의 화자를 알 수 없음' % who)
                    continue
                ps[j] = dict(ps[j] if isinstance(ps[j], dict) else {'lines': ps[j]}, speaker=cur)
            ps[i if how == 'replace' else j:j] = new
            b.note('정보', m, '%s: %s 의 "%s" 에 %d쪽' % (who, t.name, x['item'], len(new)))


def assign_flags(vanilla_dir, mods, b=None):
    """모드 영구 플래그 배정. 설치기록에 있는 번호는 그대로(세이브 호환), 새 이름은 MOD_FLAG_POOL 에서 아무도(꺼진 모드 포함)
    안 쓴 가장 작은 번호. 설치기록은 설치할 때만 갱신(Installer.install)."""
    reg = flag_registry(vanilla_dir)
    taken = {n for mp in reg.values() for n in mp.values()}
    for m in mods:
        names = [x for x in m.flag_names if isinstance(x, str)] if isinstance(m.flag_names, list) else []
        if not names:
            m.bind_flags({})
            continue
        old = reg.get(m.id, {})
        fmap = {}
        for x in names:
            if x in old:
                fmap[x] = old[x]
            else:
                n = next((n for n in MOD_FLAG_POOL if n not in taken), None)
                if n is None:
                    if b:
                        b.note('오류', m, '영구 플래그 칸(%d개)이 모자람' % len(MOD_FLAG_POOL))
                    break
                fmap[x] = n
                taken.add(n)
        m.bind_flags(fmap)
        if b:
            b.note('정보', m, '영구 플래그: %s' % ', '.join('%s=%#x' % (x, fmap[x]) for x in names if x in fmap))


def auto_split(b):
    """한도를 넘은 보조 스크립트마다 모드가 고친 시작점(바닐라와 바이트가 달라진 덩어리)을 골라 {key: {값}} — 나눌 수 없으면 이유."""
    from ed4scene import sub_switch
    split, why = {}, []
    for key in sorted(b.sub_over):
        f, i = key
        d0 = unpack(f, i, b.archive(f)[1][i])
        d1 = bytes(b.scene[key].d)
        sw = sub_switch(d0)
        if sw is None:
            why.append('%s#%d: 시작점 표가 없는 보조 스크립트라 나눌 수 없음 — 대사를 줄여 주세요' % key)
            continue
        units = sub_units(d0, sw)
        hot = {a for a, e in units if d1[a:e] != d0[a:e]}
        vals = {v for v, o in sw[1] if o in hot}
        if not vals:
            why.append('%s#%d: 고친 시작점을 못 찾아 나눌 수 없음' % key)
        elif len(vals) == len(sw[1]):
            why.append('%s#%d: 모든 시작점을 고쳐서 나눠도 줄지 않음' % key)
        else:
            split[key] = vals
    return split, why


def _build(vanilla_dir, mods, page_scenes, text_choice=None, split=None, lantern=False):
    for f in sorted(needed_files(mods)):
        p = os.path.join(vanilla_dir, dat_name(f))
        if not os.path.exists(p):
            return {}, [('오류', '', '원본 폴더에 %s 없음' % dat_name(f))], False, None
    b = Build(vanilla_dir, page_scenes)
    b.lantern = lantern
    b.split_plan = dict(split or {})
    b.text_choice = dict(text_choice or {})
    b.mods_by_id = {m.id: m for m in mods}
    b.text_by, b.text_conflicts = {}, []
    splice_inserts(mods, b)
    assign_quests(vanilla_dir, mods, b)
    assign_items(vanilla_dir, mods, b)
    assign_monsters(vanilla_dir, mods, b)
    assign_members(vanilla_dir, mods, b)
    assign_magics(mods, b)
    assign_flags(vanilla_dir, mods, b)
    ids = {m.id for m in mods}
    for m in mods:
        for r in m.requires:
            if r not in ids:
                b.note('오류', m, '필요한 모드 "%s"가 켜져 있지 않음' % r)
        for c in m.conflicts:
            if c in ids:
                b.note('충돌', m, '"%s"와 같이 쓰면 안 된다고 적혀 있음' % c)
    good = [m for m in mods if b.check(m)]
    for m in mods:
        was, m.keyed = m.keyed, lantern and m in good
        if m.keyed or was:
            m.bind_flags(*m._binding)        # Lantern 빌드: 글 키를 붙여 다시 (앞 빌드에서 붙였으면 떼고)
        for w in getattr(m, 'key_warnings', []) if m.keyed else []:
            b.note('경고', m, w)
    for m in good:              # 고친 DAT 통째(다른 사람 모드)를 가장 먼저: 그 위에 mod.toml 항목이 글귀로 찾아 붙음
        b.apply_dats(m)
    b.assign_sprites(good)
    for step in (b.apply_texts, b.apply):   # 대사 바꾸기를 먼저: 덧붙이기는 바뀐 대사 위에 (expect 는 원래·바뀐 글귀 어느 쪽이든)
        for m in good:
            try:
                step(m)
            except SpaceError as e:
                b.note('오류', m, '%s — 매니저 문제라 설치하지 않음, 매니저 쪽에 알려 주세요' % e)
    b.quest_table()
    b.item_table()
    b.member_table()
    b.magic_table()
    b.art_table()
    dats = b.finish()
    ok = not any(lv in ('오류', '충돌') for lv, _, _ in b.report)
    return dats, b.report, ok, b


# ---------------------------------------------------------------- 설치·복원
class Installer:
    """게임 폴더에 설치. 처음 설치 전에 바닐라 DAT 를 backup 폴더에 보관하고, 그것을 원본으로 빌드한다."""

    def __init__(self, game_dir, backup_dir):
        self.game = game_dir
        self.backup = backup_dir
        self.state_path = os.path.join(backup_dir, '설치기록.json')

    def state(self):
        if os.path.exists(self.state_path):
            return json.load(open(self.state_path, encoding='utf-8'))
        return {'installed': {}, 'mods': []}

    def save_state(self, st):
        os.makedirs(self.backup, exist_ok=True)
        json.dump(st, open(self.state_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    def vanilla_status(self):
        """각 DAT: 'ok'(게임 폴더가 바닐라) / 'backup'(백업에 바닐라 있음) / 'modded'(게임만 바뀜, 백업 없음) / 'missing'"""
        out = {}
        for f in ALL_FILES:
            g = os.path.join(self.game, dat_name(f))
            b = os.path.join(self.backup, dat_name(f))
            if os.path.exists(b) and sha1_file(b) == VANILLA_SHA1[f]:
                out[f] = 'backup'
            elif not os.path.exists(g):
                out[f] = 'missing'
            elif sha1_file(g) == VANILLA_SHA1[f]:
                out[f] = 'ok'
            else:
                out[f] = 'modded'
        return out

    def prepare_vanilla(self, files=None):
        """바닐라 원본 폴더(빌드용)를 만든다: 백업에 없는 것은 게임 폴더에서 복사(바닐라일 때만).
        files = 필요한 DAT (기본 DATA_A~J). 반환: (원본 폴더, 문제 목록)"""
        os.makedirs(self.backup, exist_ok=True)
        problems = []
        need = set(files or FILES)
        for f, st in self.vanilla_status().items():
            if f not in need:
                continue
            if st == 'ok':
                shutil.copy2(os.path.join(self.game, dat_name(f)), os.path.join(self.backup, dat_name(f)))
            elif st == 'modded':
                problems.append('%s: 게임 폴더 파일이 바닐라가 아니고 백업도 없음' % dat_name(f))
            elif st == 'missing':
                problems.append('%s: 게임 폴더에 없음' % dat_name(f))
        return self.backup, problems

    def install(self, dats, mods):
        st = self.state()
        # 이번에 안 바뀌는데 전에 바꿔 둔 DAT 는 원본으로 되돌림
        for f in list(st['installed']):
            if f not in dats:
                shutil.copy2(os.path.join(self.backup, dat_name(f)), os.path.join(self.game, dat_name(f)))
                del st['installed'][f]
        for f, data in dats.items():
            tmp = os.path.join(self.game, dat_name(f) + '.mmtmp')
            open(tmp, 'wb').write(data)
            os.replace(tmp, os.path.join(self.game, dat_name(f)))
            st['installed'][f] = hashlib.sha1(data).hexdigest()
        st['mods'] = ['%s %s' % (m.name, m.version) for m in mods]
        flags = st.setdefault('flags', {})      # 영구 플래그 배정은 지우지 않음 (모드를 껐다 켜도 같은 번호 — 세이브 호환)
        for m in mods:
            if getattr(m, 'flag_map', None):
                flags.setdefault(m.id, {}).update(m.flag_map)
        quests = st.setdefault('quests', {})    # 의뢰 번호도 지우지 않음 (세이브 호환)
        for m in mods:
            if getattr(m, 'quest_bound', None):
                quests.setdefault(m.id, {}).update({x: m.quest_map[x] for x in m.quest_bound})
        items = st.setdefault('items', {})      # 아이템 번호도 (세이브의 가방·장비에 번호가 남음)
        for m in mods:
            if getattr(m, 'item_bound', None):
                items.setdefault(m.id, {}).update({x: m.item_map[x] for x in m.item_bound})
            if getattr(m, 'monster_bound', None):
                st.setdefault('monsters', {}).setdefault(m.id, {}).update({x: int(m.monster_map[x]) for x in m.monster_bound})
            if getattr(m, 'member_bound', None):
                st.setdefault('members', {}).setdefault(m.id, {}).update({x: m.member_map[x] for x in m.member_bound})
        self.save_state(st)

    def restore(self):
        st = self.state()
        done = []
        for f in list(st['installed']):
            shutil.copy2(os.path.join(self.backup, dat_name(f)), os.path.join(self.game, dat_name(f)))
            done.append(dat_name(f))
            del st['installed'][f]
        st['mods'] = []
        self.save_state(st)
        return done

    def drift(self):
        """설치한 뒤 게임 폴더 파일이 바뀌었는지 (다른 도구가 덮었는지)."""
        st = self.state()
        return [dat_name(f) for f, h in st['installed'].items()
                if not os.path.exists(os.path.join(self.game, dat_name(f)))
                or sha1_file(os.path.join(self.game, dat_name(f))) != h]


def copy_sprites(mods, out):
    """Lantern 묶음의 제 색 그림: [[sprite]] model 의 <model>.png·.frames → sprites\\DATA12_<번호>.png·.frames 와 짝 표 sprites.tsv (엔진 src/sprite_pack.h).
    새 기술의 필드 이펙트([[magic]] field)도 같은 자리에, 움직임(.cue)과 소리(_<이름>.wav)까지 (엔진 lua/fieldart.lua)."""
    d = os.path.join(out, 'sprites')
    rows = []
    for m in mods:
        for x in m.sprites:
            k = getattr(m, 'sprite_rec', {}).get(x['id'])
            if 'model' not in x or k is None:
                continue
            os.makedirs(d, exist_ok=True)
            to = os.path.join(d, 'DATA12_%d' % k)
            for e in ('.png', '.frames'):
                src = os.path.join(m.folder, x['model'] + e)
                if os.path.exists(src):
                    shutil.copyfile(src, to + e)
                elif os.path.exists(to + e):
                    os.remove(to + e)
            rows.append('sheet\tDATA12#%d\tDATA12_%d\n' % (k, k))
        for x in m.magics if isinstance(m.magics, list) else ():
            k = getattr(m, 'field_rec', {}).get(x.get('id'))
            if 'field' not in x or k is None:
                continue
            os.makedirs(d, exist_ok=True)
            src = os.path.join(m.folder, x['field'])
            top, own = os.path.split(src)
            for e in [*MAGIC_FIELD, *(f[len(own):] for f in os.listdir(top) if f.startswith(own + '_') and f.endswith('.wav'))]:
                shutil.copyfile(src + e, os.path.join(d, 'DATA12_%d%s' % (k, e)))
            rows.append('sheet\tDATA12#%d\tDATA12_%d\n' % (k, k))
    t = os.path.join(d, 'sprites.tsv')
    if rows:
        open(t, 'w', encoding='utf-8', newline='\n').write(''.join(rows))
    elif os.path.exists(t):
        os.remove(t)


def copy_closeups(mods, out):
    """Lantern 묶음의 전투 접사 그림: [[monster]]·[[member]]·[[magic]] close 의 <close>.png·.anim → battle\\DATA13_<번호>.png·.anim 과 짝 표 battle.tsv (엔진 src/battle_pack.h)."""
    d = os.path.join(out, 'battle')
    rows = []
    for m in mods:
        own = [(x, close_rid(m.monster_map[x['id']])) for x in (m.monsters if isinstance(m.monsters, list) else ()) if 'close' in x and x.get('id') in getattr(m, 'monster_bound', ())]
        own += [(x, member_close_rid(m.member_map[x['id']])) for x in (m.members if isinstance(m.members, list) else ()) if 'close' in x and x.get('id') in getattr(m, 'member_bound', ())]
        own += [(x, magic_close_rid(m.magic_map[x['id']] if 'id' in x else x['edit'])) for x in (m.magics if isinstance(m.magics, list) else ()) if 'close' in x]
        for x, rid in own:
            os.makedirs(d, exist_ok=True)
            k = rid & 0xfff
            for e in ('.png', '.anim'):
                shutil.copyfile(os.path.join(m.folder, x['close'] + e), os.path.join(d, 'DATA13_%d%s' % (k, e)))
            rows.append('anim\tDATA13#%d\tmod\tDATA13_%d.anim\tDATA13_%d\n' % (k, k, k))
    t = os.path.join(d, 'battle.tsv')
    if rows:
        open(t, 'w', encoding='utf-8', newline='\n').write(''.join(rows))
    elif os.path.exists(t):
        os.remove(t)


def portraits_of(folder):
    """모드 폴더 portraits\\ 의 일러스트 {그림 이름: 파일}."""
    d = os.path.join(folder, 'portraits')
    return {f[:-4]: os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith('.png')} if os.path.isdir(d) else {}


def copy_portraits(folder, mid, out):
    """모드의 일러스트 → 묶음 portraits\\<모드 id>\\ → 그림 이름들 (없어진 것은 치움)."""
    own = portraits_of(folder)
    d = os.path.join(out, 'portraits', mid)
    for f in os.listdir(d) if os.path.isdir(d) else ():
        if f.endswith('.png') and f[:-4] not in own:
            os.remove(os.path.join(d, f))
    for n, p in own.items():
        os.makedirs(d, exist_ok=True)
        shutil.copyfile(p, os.path.join(d, n + '.png'))
    return set(own)


def lang_portraits(f, text, mid, own):
    """acts.tsv 의 pic 과 faces.tsv 에 적힌 이 모드의 그림 이름을 <모드 id>/<이름> 으로 (own = 모드에 든 그림 이름들)."""
    if f == 'faces.tsv':
        return '%s/%s' % (mid, text) if text in own else text
    return re.sub(r'(?<= pic )[^;\s]+', lambda x: '%s/%s' % (mid, x[0]) if x[0] in own else x[0], text)


def copy_langs(mods, out):
    """Lantern 묶음의 언어 표: 모드마다 lang\\<모드 id>\\<언어>.tsv (id, text), 순서는 lang\\mods.txt (뒤가 우선).
    ko.tsv = Lantern 빌드가 원래 글을 고친 것([[text]]·[[obj_name]]: 원래 글 키 → 새 한국어) 다음에 모드 폴더 lang\\ko.tsv.
    다른 언어 = 모드 폴더 lang\\<언어>.tsv 그대로. 모드가 넣은 그림도 함께: 일러스트 portraits\\<모드 id>\\, 사람 모습 sprites\\, 몬스터의 전투 그림 battle\\."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '언어팩'))
    import lang_common as LC
    d = os.path.join(out, 'lang')
    rows = {}
    for mid, key, raw in LAST_LANG_ROWS:
        rows.setdefault(mid, []).append(dict(id=key, text=LC.ko_text(raw)))
    ids = []
    copy_sprites(mods, out)
    copy_closeups(mods, out)
    for m in mods:
        own = copy_portraits(m.folder, m.id, out)
        src = os.path.join(m.folder, 'lang')
        files = sorted(f for f in os.listdir(src) if f.endswith('.tsv')) if os.path.isdir(src) else []
        if not files and m.id not in rows:
            continue
        dst = os.path.join(d, m.id)
        os.makedirs(dst, exist_ok=True)
        if 'ko.tsv' not in files and m.id in rows:
            files.append('ko.tsv')
        for f in files:
            have = LC.read_tsv(os.path.join(src, f))
            got = (rows.get(m.id, []) if f == 'ko.tsv' else []) + [dict(id=r.get('id', ''), text=r.get('text', '')) for r in have]
            if f == 'flow.tsv':                      # 원래 대본에 거는 조건 (Lantern lua/flow.lua): 모드의 플래그 이름을 번호로
                num = m._binding[0]
                home = {r.get('id'): r.get('note', '') for r in have}
                for r in got:
                    locs = {'local:' + nm: n for (sc, nm), n in getattr(m, '_locs', {}).items() if sc == home[r['id']]}
                    who = {'npc:' + nm: n for (sc, nm), n in (m._binding[2] or {}).items() if sc == home[r['id']]}
                    r['text'] = flow_values(r['text'], {**num, **locs}, who)
                    r['text'] = lang_numbers(f, re.sub(r'\b(flag|set) ((?:local:)?[A-Za-z_]\w*)', lambda x: '%s %s' % (x[1], {**num, **locs}.get(x[2], x[2])), r['text']), m)
            if f == 'acts.tsv':
                for r in got:
                    r['text'] = lang_numbers(f, act_looks(act_flags(act_marks(r['id'], r['text'], m.act_warps), m._binding[0]), getattr(m, 'sprite_rec', {})), m)
            if f in ('acts.tsv', 'faces.tsv') and own:
                for r in got:
                    r['text'] = lang_portraits(f, r['text'], m.id, own)
            LC.write_tsv(os.path.join(dst, f), ['id', 'text'], got)
        ids.append(m.id)
    if ids:
        open(os.path.join(d, 'mods.txt'), 'w', encoding='utf-8').write('\n'.join(ids) + '\n')
        print('출력', d, '(' + ', '.join(ids) + ')')


# ---------------------------------------------------------------- CLI
def print_report(report):
    try:
        sys.stdout.reconfigure(errors='replace')     # cp949 콘솔에서 — 같은 글자 때문에 설치 보고가 멈추지 않게
    except AttributeError:
        pass
    for lv, m, msg in report:
        print('[%s] %s%s' % (lv, (m + ': ') if m else '', msg))


def from_conf(cmd):
    conf = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ed4mm_설정.json'), encoding='utf-8'))
    ins = Installer(conf['game'], conf['backup'])
    if cmd == 'restore':
        print('되돌림:', ', '.join(ins.restore()) or '없음')
        return 0
    found = {m.id: m for m in find_mods(conf['mods'])[0]}
    mods = [found[i] for i in conf.get('order', []) if i in conf.get('enabled', []) and i in found]
    mods += [m for i, m in found.items() if i in conf.get('enabled', []) and m not in mods]
    src, problems = ins.prepare_vanilla(needed_files(mods))
    if problems:
        print('\n'.join(problems))
        return 1
    dats, report, ok = build(src, mods, conf.get('text_choice', {}))
    print_report([r for r in report if r[0] != '정보'])
    if not ok:
        print('결과: 실패 (적용 안 함)')
        return 1
    ins.install(dats, mods)
    print('적용:', ', '.join('%s %s' % (m.name, m.version) for m in mods) or '모드 없음',
          '/ 바뀐 파일:', ', '.join(dat_name(f) for f in sorted(dats)) or '없음')
    return 0


def main(argv):
    if argv[:1] in (['install'], ['restore']):
        return from_conf(argv[0])
    if len(argv) < 3 or argv[0] not in ('check', 'build'):
        print(__doc__)
        return 2
    cmd, src = argv[0], argv[1]
    def opt(k):
        nonlocal argv
        if k not in argv: return None
        i = argv.index(k); v = argv[i + 1]; argv = argv[:i] + argv[i + 2:]
        return v
    lantern = '--lantern' in argv
    argv = [a for a in argv if a != '--lantern']
    conf = opt('--conf')
    choice = json.load(open(conf, encoding='utf-8')).get('text_choice', {}) if conf else None
    if cmd == 'build':
        out, folders = argv[2], argv[3:]
    else:
        out, folders = None, argv[2:]
    mods = [Mod(d) for d in folders]
    dats, report, ok = build(src, mods, choice, lantern=lantern)
    print_report(report)
    if cmd == 'build' and ok:
        os.makedirs(out, exist_ok=True)
        for f, data in dats.items():
            open(os.path.join(out, dat_name(f)), 'wb').write(data)
            print('출력', os.path.join(out, dat_name(f)))
        if lantern:
            copy_langs(mods, out)
    print('결과:', '성공' if ok else '실패', '/ 바뀌는 파일:', ', '.join(dat_name(f) for f in sorted(dats)) or '없음')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
