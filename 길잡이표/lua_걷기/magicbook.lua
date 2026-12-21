-- Magic and growth book (remaster): the spells of the party with what each does in numbers,
-- and pages of the battle's formulas (hit, damage, states, healing, spirits, turn order,
-- experience, rewards) and of the hero's growth by the prologue's answers, which the game
-- itself never shows. Opened with K on the field, from the field menu (도감 -> 마법 및 육성
-- 도감) or from the start menu (도감을 본다.). Screen and code follow the item book
-- (lua/itembook.lua). Decide on a spell shows it cast by Alchem on Alchem, a spirit
-- attacking Alchem (battle.lua show_spell). The prologue's choices show their part of it as tips (choice_tips).
--
-- Spells: the records ds:0x2D50 (9 bytes: +0 flags 01 target chosen, 02 attack, 04 field,
-- 08 battle, 10 hostile state; +2 effect, +3 designations, +4 MP, +5 power, +6 range, +7
-- name), read from memory, so a mod's values show as they are. Listed: the named records
-- of 1..80 with flags (white 1..6, black 10..19, spirits 50..70, the members' own arts
-- 71..80); the unnamed 20..47 are the monsters' arts (monbook.lua). Schools by ds:0x3E34
-- (battle.lua spell_class); who learns one: a character whose first spell (record ds:0x6A0
-- + c * 0x18, +12) begins its school, k-th of it at magic level (k - 1) * interval + 1
-- (magic guild, guilds.lua: interval ds:0x3E28, count ds:0x3E2E per school); own art +14.
--
-- The formulas are those Lantern's battle (battle.lua, field_menu.lua effects) carries
-- out, ported from the original (구4_도구\전투AI\전투_조사.md). Spirits: the summoned unit
-- is the monster record ds:0x1006 + power * 0x40, its values +0A..+10 times the caster's
-- magic / 32 (battle.lua spirit_power), power 0x18 (Dami) unscaled and with no turn.
--
-- What the play has learnt (.LTX section "MAGI", sidecar.lua): u16 count, count x u8 spell.
-- A spell is noted when a member in the party knows it (the school's spells as far as
-- learned, ds:0x8C1 + c * 2, and the own art), whenever the book is opened and the play is
-- saved. Every play (bookarchive.lua): the same section in BOOKS.LTX; a save on disk taken
-- in adds its party's spells too. The formula pages are always open.
--
-- Screen: the list (16 rows: number, name, kind) on the left, the count above the page of
-- the chosen row on the right. Up / down choose, left / right turn a page of the list, or
-- the pages of a row whose text is longer than the window; cancel closes.

local ui = require("ui")
local sidecar = require("sidecar")
local bookarchive = require("bookarchive")

local M = {}
local r8, r16 = mem.r8, mem.r16
local LANG = require("lang")
local K, F = LANG.K, LANG.F
local G

local FIRST, LAST = 1, 80
local SPELLS = 0x2d50
local SCHOOL_BASES, SCHOOL_STEP, SCHOOL_MAX = 0x3e34, 0x3e28, 0x3e2e
local CHARS, CHAR_REC = 13, 0x6a0
local MREC = 0x1006                       -- monster records, 0x40 bytes (spirits by power)
local DAMI = 0x18                         -- the spirit power with no scaling and no turn

-- Glyphs the game font lacks or draws badly, for the formulas: ² (A9F7) and ³ (A9F8) are
-- outside the KS symbol rows 1..4 that HANGUL.FNT holds, and its √ (A1EE) is a bare hook.
-- Added to the font as the language tables add theirs (font.add_glyphs: u16 code, 16 rows).
local GLYPHS = {
  [0xa9f7] = {                     -- ²
    "................",
    "..XXXX..........",
    ".X....X.........",
    "......X.........",
    ".....X..........",
    "...XX...........",
    "..X.............",
    ".XXXXXX.........",
  },
  [0xa9f8] = {                     -- ³
    "................",
    ".XXXXX..........",
    ".....X..........",
    "....XX..........",
    "......X.........",
    "......X.........",
    ".X....X.........",
    "..XXXX..........",
  },
  [0xa1ee] = {                     -- √
    "................",
    "........XXXXXXXX",
    "........X.......",
    ".......X........",
    ".......X........",
    "......X.........",
    "......X.........",
    ".....X..........",
    "XX...X..........",
    "..X.X...........",
    "..X.X...........",
    "...X............",
    "...X............",
  },
}

local function add_glyphs()
  local out = {}
  for code, rows in pairs(GLYPHS) do
    local t = { string.pack(">I2", code) }
    for r = 1, 16 do
      local line, v = rows[r] or "", 0
      for k = 1, 16 do if line:sub(k, k) == "X" then v = v | (0x8000 >> (k - 1)) end end
      t[#t + 1] = string.pack(">I2", v)
    end
    out[#out + 1] = table.concat(t)
  end
  font.add_glyphs(table.concat(out))
end

function M.init(game)
  G = game
  add_glyphs()
end

-- ---------------------------------------------------------------------------------------
-- Records

local function spell(sp) return SPELLS + 9 * sp end
local function name(sp) return ui.cstr(r16(spell(sp) + 7)) end
local function flags(sp) return r16(spell(sp)) end
local function effect(sp) return r8(spell(sp) + 2) end
local function trim(s) return (s:gsub("^[ %z\1-\31]+", ""):gsub("[ %z\1-\31]+$", "")) end

local function listed(sp)
  return sp >= FIRST and sp <= LAST and flags(sp) ~= 0 and trim(name(sp)) ~= ""
end

-- battle.lua spell_class: 0 white, 1 black (and monster arts), 2..5 the spirit schools.
local function school(sp)
  local k = 1
  while sp >= r8(SCHOOL_BASES + k) do k = k + 1 end
  return k - 1
end

local function char_rec(c) return CHAR_REC + c * 0x18 end

-- Who has it: { { c = character, k = index in the school (0 = first) } }, { { c, art = true } };
-- prologue = true for Irvin (character 0), whose school and art the answers of the prologue
-- choose (native.lua A#6:1927, IRVIN_SCHOOLS / IRVIN_ARTS): he is named for every choice,
-- whatever his record holds (the child's before the prologue ends).
local native = require("native")
local function holders(sp)
  local t = {}
  for _, a in ipairs(native.IRVIN_ARTS) do
    if a == sp then t[#t + 1] = { c = 0, art = true, prologue = true } end
  end
  for _, first in ipairs(native.IRVIN_SCHOOLS) do
    local k = sp - first
    if school(first) == school(sp) and k >= 0 and k < r8(SCHOOL_MAX + school(sp)) then
      t[#t + 1] = { c = 0, k = k, prologue = true }
    end
  end
  for c = 1, CHARS - 1 do
    local rec = char_rec(c)
    if r8(rec + 0x14) == sp then
      t[#t + 1] = { c = c, art = true }
    else
      local first = r8(rec + 0x12)
      if first ~= 0 and school(first) == school(sp) then
        local k = sp - first
        if k >= 0 and k < r8(SCHOOL_MAX + school(sp)) then t[#t + 1] = { c = c, k = k } end
      end
    end
  end
  return t
end

local function is_art(sp)
  for _, h in ipairs(holders(sp)) do if h.art then return true end end
  return false
end

local KIND_WORDS = { [0] = "백마법", "흑마법", "정령", "정령", "정령", "정령" }
local function kind_label(sp)
  if is_art(sp) or sp > 70 then return K("기술") end
  return K(KIND_WORDS[school(sp)])
end

-- ---------------------------------------------------------------------------------------
-- What the play knows

local known = {}
local all_known = {}                      -- every play (bookarchive.lua)

local function note(sp)
  if sp < FIRST or sp > LAST then return end
  known[sp] = true
  if not all_known[sp] then all_known[sp] = true; bookarchive.changed() end
end

-- The spells of the members in a party, read through `b` (an address -> byte reader).
local function party_spells(b, fn)
  for k = 0, 3 do
    local c = b(0x660 + k)
    if c < CHARS then
      local rec = char_rec(c)
      local first = b(rec + 0x12)
      for i = 0, b(0x8c1 + 2 * c) - 1 do fn(first + i) end
      local art = b(rec + 0x14)
      if art ~= 0 then fn(art) end
    end
  end
end

function M.sweep() party_spells(r8, note) end

local function encode(t)
  local ids = {}
  for sp = FIRST, LAST do if t[sp] then ids[#ids + 1] = sp end end
  return string.pack("<I2", #ids) .. string.char(table.unpack(ids))
end

local function each_id(data, fn)
  local n, pos = string.unpack("<I2", data)
  for i = 0, n - 1 do fn(data:byte(pos + i)) end
end

sidecar.register("MAGI", {
  save = function()
    M.sweep()
    return encode(known)
  end,
  load = function(data)
    known = {}
    each_id(data, note)
  end,
  reset = function() known = {} end,
})

local function note_every(sp)
  if sp >= FIRST and sp <= LAST and not all_known[sp] then all_known[sp] = true; bookarchive.changed() end
end

bookarchive.register("MAGI", {
  save = function() return encode(all_known) end,
  load = function(data)
    all_known = {}
    each_id(data, function(sp) if sp >= FIRST and sp <= LAST then all_known[sp] = true end end)
  end,
  merge = function(block, secs)
    if secs.MAGI then each_id(secs.MAGI, note_every) end
    party_spells(function(a) return block:byte(a + 1) end, note_every)
  end,
})

-- ---------------------------------------------------------------------------------------
-- Text

-- Characters of a CP949 string (a lead byte 0x81.. takes the next byte).
local function chars(s)
  local t, i = {}, 1
  while i <= #s do
    local n = s:byte(i) >= 0x81 and i < #s and 2 or 1
    t[#t + 1] = s:sub(i, i + n - 1)
    i = i + n
  end
  return t
end

-- Lines of at most w bytes, broken after a blank where there is one; later lines start
-- with `indent` blanks.
local function wrap(s, w, indent)
  local out, line, last_blank = {}, "", nil
  local pre = string.rep(" ", indent or 0)
  for _, c in ipairs(chars(s)) do
    local ch = c
    if #line + #ch > w then
      if last_blank and last_blank > #pre then
        out[#out + 1] = line:sub(1, last_blank - 1)
        line = pre .. line:sub(last_blank + 1)
      else
        out[#out + 1] = line
        line = pre
      end
      last_blank = nil
      if ch == " " and #line == #pre then ch = "" end
    end
    line = line .. ch
    if ch == " " then last_blank = #line end
  end
  if line ~= "" and line ~= pre then out[#out + 1] = line end
  return out
end

local W = 40                    -- bytes of a page line (INFO_W less the frame and a blank each side)
local HIDDEN = "？？？？"

-- A page under construction: head (a heading), text (body), note (dim), each wrapped.
local function page()
  local L = {}
  local p = { lines = L }
  local function add(col, t, ind)
    for _, l in ipairs(wrap(t, W, ind or 2)) do L[#L + 1] = string.char(col) .. l end
  end
  function p.head(t) add(0x15, t, 0) end
  function p.text(t) add(0x17, t) end
  function p.note(t) add(0x13, t) end
  function p.kind(t) add(0x16, t) end
  return p
end

-- ---------------------------------------------------------------------------------------
-- Formula pages (lines in the language: each through K / F)

local STATE_LAST = {            -- battle.lua STATUS: rounds = constant / magic defence (max 255)
  { "바인드", 160, "차례를 건너뜀" },
  { "슬립", 320, "차례를 건너뜀, 맞으면 깸" },
  { "컨퓨젼", 320, "AI가 움직임, 자기 말고 누구든 노림" },
  { "미스트", 480, "기능 -1/2" },
}

-- What each answer of the prologue changes (native.lua A#6:1927), row by row of its choice:
-- the 프롤로그 육성 page and the tips of the choices (choice_tips).
local function answer_texts()
  local function sp(n) return trim(name(n)) end
  return {
    food = {
      K("고기요리: 공격+5 기능-1 행동-1 마력-2 정신-1"),
      K("야채요리: 공격-6 방어+4 마력+4 마방-2"),
      K("둘다: 공격+1 행동-2 마력+1"),
    },
    chore = {
      K("장작패기: 공격+6 마력-2 마방-2 정신-2"),
      K("서재의 청소: 공격-3 방어-2 행동+1 마력+2 정신+2"),
    },
    wood = {
      F("  크기를 맞춘다: 방어+2 기능+3 행동-1 마력-2 마방-2, 정령 %s 계열, 기술 %s", sp(0x32), sp(0x47)),
      F("  많이 팬다: 공격+2 방어-2 기능-2 행동+4 정신-2, 정령 %s 계열, 기술 %s", sp(0x37), sp(0x4d)),
    },
    books = {
      F("  역사책을 본다: 기능+1 마력-2 마방+1, 정령 %s 계열, 기술 %s", sp(0x41), sp(0x50)),
      F("  모험책을 본다: 방어-2 행동+1 정신+1, 정령 %s 계열, 기술 %s", sp(0x3c), sp(0x4a)),
    },
    magic = {
      K("흑마법: 공격-2 기능-1 마력+3, 흑마법"),
      K("백마법: 마력+1 정신-1, 백마법"),
      K("정령마법: 방어-1 행동-1 마방+1 정신+1, 위에서 정한 정령"),
    },
    out = {
      K("창문: 행동+1 마방+1 정신-2"),
      K("현관: 행동-1 정신+1"),
    },
    play = {
      K("돌차기: 방어-2 기능+3 마력-2 마방+1"),
      K("숨바꼭질: 공격-2 마력+1 마방-2 정신+3"),
    },
  }
end

local FORMULAS = {
  { title = "물리 공격", fill = function(p)
    p.head(K("■ 명중"))
    p.text(K("명중률 = 기능(공)×80÷기능(대) %"))
    p.note(K("0~99 난수가 명중률보다 작으면 맞음"))
    p.text(K("크리티컬: 난수 < 명중률÷16 → 피해 ×2"))
    p.text(K("마비·수면·속박 대상은 반드시 맞고 크리티컬"))
    p.head(K("■ 피해"))
    p.text(K("피해 = 공격(공)×R÷(방어(대)×32)"))
    p.note(K("R = 0~511 난수 8개의 합÷4 (0~1022, 평균 511)"))
    p.text(K("평균 ≒ 공격÷방어×16, 최소 0"))
    p.text(K("적(몬스터와 적의 소환수)은 공격이 2배"))
    p.note(K("높이·방향·등 뒤 보정 없음"))
    p.text(K("부가 상태: 피해가 있으면 몬스터마다 정해진 확률로 독·마비"))
    p.head(K("■ 반격"))
    p.text(K("조건: 맞은 쪽이 움직일 수 있고 무술 Lv 1 이상, 공격자가 무기 사거리 안"))
    p.text(K("확률 = 10×기능(반격자)÷기능(공격자) %"))
    p.note(K("공격 마법을 맞아도 판정, 반격의 반격은 없음"))
    p.text(K("무기 사거리: 단검·부메랑 3, 그 밖 1"))
    p.head(K("■ 경험치 (무술)"))
    p.text(K("피해×11×(대상Lv+9)²÷(무술Lv+9)³"))
    p.note(K("대상Lv = 대상의 무술·마법 Lv 중 큰 값, 피해는 남은 HP까지만 셈"))
  end },
  { title = "공격 마법", fill = function(p)
    p.head(K("■ 명중"))
    p.text(K("명중률 = 정신(시)×95÷정신(대) %"))
    p.text(K("안티매직 대상은 무효, 마비·수면·속박 대상은 반드시 맞음"))
    p.note(K("크리티컬 없음"))
    p.head(K("■ 피해"))
    p.text(K("피해 = 마력×위력×√n×R"))
    p.text(K("       ÷(128×마방(대))"))
    p.note(K("R = 0~127 난수 8개의 합÷4 (0~254, 평균 127)"))
    p.text(K("평균 ≒ 마력×위력÷마방(대)"))
    p.text(K("n = 한 대상을 고른 횟수 (주문의 최대 지정 수까지), MP도 n배"))
    p.note(K("√n은 표로 셈: 1, 1.41, 1.72, 2, 2.23, 2.44, 2.64 (n = 1~7)"))
    p.text(K("여러 대상을 고르면 대상마다 따로 판정, MP는 고른 횟수만큼"))
    p.text(K("맞은 대상은 물리 반격을 판정함"))
    p.head(K("■ 경험치 (마법)"))
    p.text(K("피해×11×(대상Lv+9)²÷(마법Lv+9)³"))
  end },
  { title = "상태 마법", fill = function(p)
    p.head(K("■ 성공 (바인드·슬립·컨퓨젼·미스트)"))
    p.text(K("성공률 = 정신(시)×50÷정신(대) %"))
    p.text(K("정신이 같으면 50%, 2배 이상이면 반드시"))
    p.text(K("마비·수면·속박 대상은 반드시 걸림"))
    p.text(K("안티매직 대상은 걸리지 않음"))
    p.head(K("■ 지속 (라운드, 최대 255)"))
    for _, s in ipairs(STATE_LAST) do
      p.text(F("%s %d÷마방(대), %s", K(s[1]), s[2], K(s[3])))
    end
    p.text(K("안티매직 3, 헤이즈 12, 매직실드 6"))
    p.text(K("대쉬·사일러스는 전투 끝까지"))
    p.note(K("다시 걸면 남은 시간을 새로 매김"))
    p.head(K("■ 라운드"))
    p.text(K("누군가 차례를 얻을 때마다 100÷T 라운드가 지남 (T: 행동 순서 쪽)"))
    p.head(K("■ 독·마비"))
    p.text(K("독: 아군만 라운드마다 HP 2 (HP 2 아래로는 안 떨어짐)"))
    p.text(K("마비: 저절로 풀리지 않음, 큐어파라라이즈로"))
    p.text(K("상태·보조 마법은 경험치가 없음"))
  end },
  { title = "회복·치료", fill = function(p)
    p.head(K("■ 회복"))
    p.text(K("회복량 = 마력×위력÷10 (올림), 최대 HP까지"))
    p.text(K("회복 아이템은 마력 대신 40으로 계산 (40×위력÷10)"))
    p.text(K("프레아라: HP 전부, 리스토어: 전투 불능을 HP 1로"))
    p.text(K("전투 불능에는 리스토어 말고는 듣지 않음"))
    p.text(K("전투에서 안티매직 대상은 받지 못함 (아이템은 받음)"))
    p.head(K("■ 경험치 (마법)"))
    p.text(K("회복: 실제로 오른 HP×387÷(마법Lv+9)²"))
    p.text(K("독 치료 423, 마비 치료 605, 부활 1089 ÷(마법Lv+9)"))
    p.note(K("고칠 것이 없으면 경험치 없음"))
  end },
  { title = "정령 소환", fill = function(p)
    p.text(K("소환수의 공격·방어·기능·행동·마력·마방·정신 = 정령의 기본값×마력(시)÷32"))
    p.text(K("HP·이동은 기본값 그대로"))
    p.text(K("한 사람에 한 마리, 시전자 곁 빈 칸에 놓음"))
    p.text(K("시간 제한 없음: HP 0, 시전자 쓰러짐·퇴각 때 사라짐"))
    p.head(K("■ 경험치 (마법)"))
    p.text(K("소환할 때 (등급×7+10)×72÷(마법Lv+9)"))
    p.note(K("등급 0~4 = 계열 안 순서 (1번째 0 … 5번째 4)"))
    p.text(K("소환수가 준 피해는 Lantern의 정령 경험치 옵션을 켰을 때만 시전자 경험치"))
  end },
  { title = "행동 순서", fill = function(p)
    p.text(K("속도 = 행동 (전투를 시작할 때 한 번 정함)"))
    p.text(K("T = 가장 빠른 속도 + 1"))
    p.text(K("처음 누적 = 0 ~ T÷2 난수"))
    p.text(K("틱마다 누적 += 속도, T 이상이면 차례 (누적 -T)"))
    p.text(K("같은 틱에 여럿이면 넘친 양이 큰 순, 같으면 아군 → 소환수 → 적 순"))
    p.text(K("수면·속박·마비·전투 불능이면 차례를 건너뜀 (누적은 계속 쌓임)"))
    p.text(K("한 차례 = 이동 1번 + 공격·마법·도구·대기·퇴각 중 하나"))
    p.note(K("이동은 행동 전에만, 취소할 수 있음. 설정·확인은 차례를 쓰지 않음"))
    p.text(K("헤이즈·미스트는 기능을 바꿀 뿐 속도는 그대로"))
  end },
  { title = "능력치", fill = function(p)
    p.text(K("실효값 = 기본 + 장비 + 상태 보정 (0 아래는 0)"))
    p.text(K("장비 위력: 무기 → 공격, 갑옷·방패 → 방어, 장신구 → 마력"))
    p.text(K("장비의 보너스는 적힌 능력치에 더함"))
    p.text(K("적(몬스터와 적의 소환수)은 공격 2배"))
    p.head(K("■ 쓰이는 곳"))
    p.text(K("공격: 물리 피해  방어: 물리 피해를 나눔"))
    p.text(K("기능: 물리 명중·회피·크리티컬·반격"))
    p.text(K("행동: 차례 속도  이동: 걸음 수"))
    p.text(K("마력: 마법 피해·회복량·소환수 능력치"))
    p.text(K("마방: 마법 피해를 나눔, 상태 지속을 줄임"))
    p.text(K("정신: 마법 명중, 상태 마법 성공"))
  end },
  { title = "경험치·레벨", fill = function(p)
    p.text(K("물리: 피해×11×(대상Lv+9)²÷(무술Lv+9)³"))
    p.text(K("공격 마법: 같은 식, 무술Lv 대신 마법Lv"))
    p.text(K("회복: 오른 HP×387÷(마법Lv+9)²"))
    p.text(K("독 치료 423, 마비 치료 605, 부활 1089 ÷(마법Lv+9)"))
    p.text(K("정령 소환: (등급×7+10)×72÷(마법Lv+9)"))
    p.text(K("상태·보조 마법: 없음"))
    p.note(K("대상Lv = 대상의 무술·마법 Lv 중 큰 값"))
    p.text(K("행동한 사람만 그 자리에서 받음, 무술·마법 따로 최대 99999"))
    p.text(K("Lv는 50까지"))
    p.text(K("Lantern의 경험치 배율·공유 옵션은 이 값에 곱함"))
    -- cs:e30f / e3e7 (field_menu.lua level_up, growth): rate M = ds:0x227B + c * 9 + k,
    -- base = ds:0x9C9 + c * 9 + k (k: 0 HP, 1 MP, 2..8 the seven values)
    p.head(K("■ 레벨업 때 오르는 값"))
    p.text(K("무술 Lv: HP·공격·방어·기능, 새 무술Lv가 마법Lv보다 높으면 행동도"))
    p.text(K("마법 Lv: MP·마력·마방·정신, 새 마법Lv가 무술Lv보다 높으면 행동도"))
    p.text(K("오름 = (0 ~ a-1 난수 + 4)÷8"))
    p.text(K("a = ((새 Lv+8)×M÷16 - (지금 값 - 기준값))×2 + M"))
    p.note(K("M = 인물·능력치마다 정해진 성장률, 기준값 = 인물·능력치마다 세이브에 있는 값. a가 0 아래면 오르지 않음, 난수 범위는 a를 256으로 나눈 나머지"))
    p.text(K("지금 값이 기준값 + (Lv+8)×M÷16보다 낮을수록 많이 오르고, 높으면 덜 오름"))
    p.text(F("%s의 M은 프롤로그 대답으로 정해짐 (프롤로그 육성 쪽)", G.party_name(0)))
  end },
  { title = "보상·조우", fill = function(p)
    p.head(K("■ 피스카"))
    p.text(K("쓰러뜨린 적마다 (Lv+9)²÷70, Lv = 무술·마법 Lv 중 큰 값"))
    p.text(K("도망친 적은 없음, 아이템을 떨어뜨리는 적은 없음"))
    p.note(K("Lantern의 피스카 배율 옵션은 이 값에 곱함"))
    p.head(K("■ 무작위 조우"))
    p.text(K("화면을 넘어갈 때만 판정, 곳마다 0·4·7·10·14·18·22·30·40·60% 중 하나"))
    p.text(K("위·아래로 넘어가면 확률 절반"))
    p.text(K("도망친 화면에 다시 들어가면 반드시 전투"))
    p.head(K("■ 퇴각·전멸"))
    p.text(K("퇴각은 전장 가장자리 칸에서만"))
    p.text(K("전멸하면 게임 오버"))
  end },
  -- Irvin's growth (native.lua A#6:1927): the answers are flags 0x440..0x448 (ds:0x4B8 bits,
  -- ds:0x4B9 bit 0), set by A#5 (food 0x440 / 0x441, the chores 0x442 library, wood 0x443
  -- split a lot, books 0x444 adventure) and A#6 (magic 0x445 white / 0x446 spirits, way out
  -- 0x447 front door, play 0x448 hide-and-seek).
  { title = "프롤로그 육성", fill = function(p)
    local function sp(n) return trim(name(n)) end
    p.text(F("%s의 일곱 능력치는 바탕값 16에서 시작해 프롤로그의 대답마다 더하고 뺌", G.party_name(0)))
    local a = answer_texts()
    local function rows(t) for _, l in ipairs(t) do p.text(l) end end
    p.head(K("■ 먹고 싶은 것"))
    rows(a.food)
    p.head(K("■ 장작패기 / 서재의 청소"))
    p.text(a.chore[1])
    rows(a.wood)
    p.text(a.chore[2])
    rows(a.books)
    p.head(K("■ 배우고 싶은 마법"))
    rows(a.magic)
    p.head(K("■ 창문 / 현관으로 나간다"))
    rows(a.out)
    p.head(K("■ 돌차기 / 숨바꼭질"))
    rows(a.play)
    p.head(K("■ 고유 기술이 바뀌는 대답"))
    p.text(F("장작패기·창문: 돌차기면 %s, 숨바꼭질이면 %s", sp(0x48), sp(0x4b)))
    p.text(F("서재의 청소·현관·숨바꼭질: %s", sp(0x4f)))
    p.note(K("그 밖은 장작패기 / 서재의 청소에서 정한 기술"))
    p.head(K("■ 처음 능력치"))
    p.text(K("바탕값을 게임의 표(A#6 0x1C8F)로 바꾼 값 b"))
    p.text(K("HP 바탕 = 160×b공격÷(b공격+b마력)"))
    p.text(K("MP 바탕 = 160×b마력÷(b공격+b마력)"))
    p.text(K("처음 HP·MP·능력치 = 각 바탕×10÷16"))
    p.head(K("■ 레벨업"))
    p.text(K("b와 HP·MP 바탕이 그대로 레벨업 성장률 M이 됨 (경험치·레벨 쪽 식)"))
    p.note(K("세이브에 남아, 장면에 들어갈 때마다 성장률 표에 다시 넣음"))
  end },
}

-- ---------------------------------------------------------------------------------------
-- Spell pages

local function stat_words()
  return { K("공격"), K("방어"), K("기능"), K("행동"), K("마력"), K("마방"), K("정신") }
end

local function fill_spell(p, sp)
  local e = spell(sp)
  local ef, pow, mp, rng, n = r8(e + 2), r8(e + 5), r8(e + 4), r8(e + 6), r8(e + 3)
  local fl = flags(sp)
  -- line of values
  local v = { F("MP %d", mp) }
  if rng > 0 then v[#v + 1] = F("사거리 %d", rng) end
  if n > 1 then v[#v + 1] = F("최대 %d번 지정", n) end
  if ef == 1 or ef == 0 then v[#v + 1] = F("위력 %d", pow) end
  p.text(table.concat(v, "  "))
  local where = {}
  if fl & 0x04 ~= 0 then where[#where + 1] = K("필드") end
  if fl & 0x08 ~= 0 then where[#where + 1] = K("전투") end
  if #where > 0 then p.text(F("사용: %s", table.concat(where, K("·")))) end
  -- who has it
  local who = {}
  for _, h in ipairs(holders(sp)) do
    local nm = G.party_name(h.c)
    if h.prologue then nm = nm .. "*" end      -- the 프롤로그 육성 page tells how
    if h.art then who[#who + 1] = F("%s (고유 기술)", nm)
    elseif h.k == 0 then who[#who + 1] = F("%s (처음부터)", nm)
    else who[#who + 1] = F("%s (마법 Lv %d)", nm, h.k * r8(SCHOOL_STEP + school(sp)) + 1) end
  end
  if #who > 0 then p.text(F("익히는 사람: %s", table.concat(who, K(", ")))) end
  if #who > 0 and not is_art(sp) then p.note(K("마법 Lv는 매직 길드에서 배울 수 있게 되는 때")) end
  -- the effect
  if ef == 1 then
    p.head(K("■ 공격"))
    p.text(K("명중률 = 정신(시)×95÷정신(대) %"))
    p.text(F("피해 = 마력×%d×√n×R", pow))
    p.text(K("       ÷(128×마방(대))"))
    p.text(F("평균 ≒ 마력×%d÷마방(대)", pow))
    p.note(K("R = 0~254 (평균 127), n = 한 대상을 고른 횟수"))
    if n > 1 then
      p.text(F("한 대상에 n번: MP %d×n, 피해 ×√n", mp))
    end
    p.text(K("경험치: 피해×11×(대상Lv+9)²÷(마법Lv+9)³"))
  elseif ef == 0 then
    p.head(K("■ 회복"))
    p.text(F("회복량 = 마력×%d÷10 (올림)", pow))
    p.text(K("경험치: 오른 HP×387÷(마법Lv+9)²"))
  elseif ef == 5 then
    p.head(K("■ 회복"))
    p.text(K("HP를 최대까지"))
    p.text(K("경험치: 오른 HP×387÷(마법Lv+9)²"))
  elseif ef == 3 or ef == 4 or ef == 6 then
    p.head(K("■ 치료"))
    p.text(ef == 3 and K("독을 없앰") or ef == 4 and K("마비를 풀어 줌") or K("전투 불능을 HP 1로 되살림"))
    p.text(F("경험치: %d÷(마법Lv+9)", ef == 3 and 423 or ef == 4 and 605 or 1089))
  elseif ef == 2 then
    local rec = MREC + 0x40 * pow
    p.head(K("■ 소환"))
    if pow == DAMI then
      p.text(F("HP %d, 능력치는 그대로", r16(rec + 2)))
      p.text(K("차례가 오지 않음: 서 있기만 하는 미끼"))
      p.text(K("경험치 없음"))
    else
      p.text(F("HP %d  이동 %d", r16(rec + 2), r8(rec + 0x11)))
      local sw, t = stat_words(), {}
      for k = 0, 6 do t[#t + 1] = F("%s %d", sw[k + 1], r8(rec + 0xa + k)) end
      p.text(table.concat(t, "  "))
      p.note(K("위 일곱 값 ×마력(시)÷32"))
      local rank = (pow - 4) % 5
      p.text(F("경험치: %d÷(마법Lv+9) (등급 %d)", (rank * 7 + 10) * 72, rank))
    end
    p.text(K("한 사람에 한 마리, HP 0·시전자 쓰러짐·퇴각까지"))
  elseif ef == 9 then
    p.head(K("■ 안티매직"))
    p.text(K("3라운드 동안 모든 마법이 듣지 않음"))
    p.note(K("공격·상태·회복 모두, 회복·보조 아이템은 들음"))
  elseif ef == 10 or ef == 11 or ef == 13 or ef == 17 then
    local s = ef == 10 and STATE_LAST[1] or ef == 11 and STATE_LAST[2]
      or ef == 13 and STATE_LAST[3] or STATE_LAST[4]
    p.head(K("■ 상태"))
    p.text(K("성공률 = 정신(시)×50÷정신(대) %"))
    p.note(K("마비·수면·속박 대상은 반드시, 안티매직 대상은 실패"))
    p.text(F("지속 = %d÷마방(대) 라운드 (최대 255)", s[2]))
    p.text(K(s[3]))
    if ef == 13 then
      p.note(K("아군이 걸려도 AI가 움직임, 약한 대상을 골라 노리지 않음"))
    elseif ef == 17 then
      p.note(K("기능이 줄면 물리 명중·회피·반격이 떨어짐"))
    end
    p.text(K("경험치 없음"))
  elseif ef == 14 then
    p.head(K("■ 헤이즈"))
    p.text(K("12라운드 동안 기능 +1/2"))
    p.note(K("행동(속도)은 그대로"))
  elseif ef == 15 then
    p.head(K("■ 매직실드"))
    p.text(K("6라운드 동안 마방 ×2"))
  elseif ef == 12 then
    p.head(K("■ 대쉬"))
    p.text(K("시전자의 이동 ×2, 전투 끝까지"))
  elseif ef == 16 then
    p.head(K("■ 사일러스"))
    p.text(K("시전자를 포함한 전장의 모두가 전투 끝까지 마법을 못 씀"))
    p.note(K("듣지 않는 몬스터가 있음, 음악도 멈춤"))
  elseif ef == 18 then
    p.head(K("■ 텔레포트"))
    p.text(K("이동력에 120을 더한 걸음 안의 빈 칸 어디로든"))
    p.text(K("칸을 고르다 취소하면 MP를 쓰지 않음"))
    p.text(K("안티매직 중이면 MP만 잃음"))
  end
end

-- ---------------------------------------------------------------------------------------
-- Tips of the prologue's choices: what the answer under the cursor changes, shown once any
-- play has a spell on record (BOOKS.LTX "MAGI"; nobody has one before the prologue ends), so
-- a first play meets the questions as the original asks them; always with 디버그 on.

-- Key of the choice (lang.lua) -> its texts (answer_texts) and, by row, the bit its answer
-- sets in ds:0x4B8 (play: ds:0x4B9).
local CHOICES = {
  ["A#5@0dde"] = { "food", 0x01, 0x02, 0 },
  ["A#5@0f6e"] = { "chore", 0, 0x04 },
  ["A#5@103f"] = { "wood", 0, 0x08 },
  ["A#5@113a"] = { "books", 0, 0x10 },
  ["A#6@1260"] = { "magic", 0, 0x20, 0x40 },
  ["A#6@1452"] = { "out", 0, 0x80 },
  ["A#6@15ee"] = { "play", 0, 0x01 },
}

-- Tips (menutips.lua) of the choice with this key, nil for any other choice.
function M.choice_tips(key)
  local ch = CHOICES[key]
  if not ch or not (next(all_known) or G.debug_mode) then return nil end
  local learns = require("native").irvin_learns
  local function sp(n) return trim(name(n)) end
  local kind, q = ch[1], r8(0x4b8)
  local tips = { shown = true, field = true }
  for i, text in ipairs(answer_texts()[kind]) do
    local bit = ch[i + 1]
    local t = trim(text)
    if kind == "wood" or kind == "books" then
      t = t .. "\n" .. K("정령은 정령마법을 골라야 얻음. 기술은 뒤에서 바뀔 수 있음")
    elseif kind == "magic" and bit == 0x40 then
      t = F("정령마법: 방어-1 행동-1 마방+1 정신+1, 정령 %s 계열", sp((learns(q | bit, 0))))
    elseif kind == "out" then
      local _, kick = learns(q | bit, 0)
      local _, hide = learns(q | bit, 1)
      t = t .. "\n" .. (kick == hide and F("고유 기술: %s", sp(kick))
        or F("고유 기술: 다음에 돌차기면 %s, 숨바꼭질이면 %s", sp(kick), sp(hide)))
    elseif kind == "play" then
      local _, art = learns(q, bit)
      t = t .. "\n" .. F("고유 기술: %s", sp(art))
    end
    tips[i] = t
  end
  return tips
end

-- ---------------------------------------------------------------------------------------
-- Rows: the formula pages, then the spells (white, black, spirits, arts)

local function build_rows()
  local rows = {}
  for i = 1, #FORMULAS do rows[#rows + 1] = { formula = i } end
  local spells = {}
  for sp = FIRST, LAST do
    if listed(sp) or known[sp] then
      local g = (is_art(sp) or sp > 70) and 9 or school(sp) >= 2 and 2 or school(sp)
      spells[#spells + 1] = { sp = sp, key = g * 0x100 + sp }
    end
  end
  table.sort(spells, function(a, b) return a.key < b.key end)
  for _, s in ipairs(spells) do rows[#rows + 1] = { sp = s.sp } end
  return rows
end

-- Lines of a row's page (all of them; the screen splits them into pages).
local function info_lines(row)
  local p = page()
  if row.formula then
    local f = FORMULAS[row.formula]
    p.lines[#p.lines + 1] = string.char(0x15) .. K(f.title) .. "  " .. string.char(0x16) .. K("계산식")
    f.fill(p)
    return p.lines
  end
  local sp = row.sp
  if not known[sp] then
    p.lines[#p.lines + 1] = string.char(0x15) .. K(HIDDEN)
    p.note(K("아직 파티의 누구도 익히지 않은 마법"))
    return p.lines
  end
  p.lines[#p.lines + 1] = string.char(0x15) .. trim(name(sp)) .. "  " .. string.char(0x16) .. kind_label(sp)
  p.note(K("결정 키: 마법 이펙트 보기"))
  fill_spell(p, sp)
  return p.lines
end
M.info_lines = info_lines

-- ---------------------------------------------------------------------------------------
-- Dump (--magicbook-dump OUT.txt): every row's page, UTF-8 with a BOM, for checking the text.

function M.dump(path)
  local U = engine.utf8
  local saved = known
  known = {}
  for sp = FIRST, LAST do known[sp] = true end
  local out = { "\xEF\xBB\xBF" }
  for _, row in ipairs(build_rows()) do
    if row.formula or listed(row.sp) then
      for _, l in ipairs(info_lines(row)) do out[#out + 1] = U((l:gsub("[%z\1-\31]", ""))) end
      out[#out + 1] = ""
    end
  end
  known = saved
  engine.write_file(path, table.concat(out, "\r\n") .. "\r\n")
end

-- ---------------------------------------------------------------------------------------
-- Screen

local LIST = 0xfa00                -- list menu descriptor in ds (put back after)
local LIST_DRAW, LIST_KEYS, LIST_MOVED = 0xffe6, 0xffea, 0xfffc   -- ui.code ids (no code of the original there)
local LIST_OFF, LIST_W, LIST_ROWS = 4 * 80 + 1, 30, 16
local HEAD_OFF, HEAD_W = 4 * 80 + 33, 44
local INFO_OFF, INFO_W, INFO_LINES = 60 * 80 + 33, 44, 15
local NAME_W = 18                  -- bytes of a name in the list before the label

local view                         -- { rows = {...}, page = { [row index] = page } }

local function pad(s, w) return s .. string.rep(" ", math.max(1, w - #s)) end

local function counts()
  local n, got = 0, 0
  for _, row in ipairs(view.rows) do
    if row.sp then
      n = n + 1
      if known[row.sp] then got = got + 1 end
    end
  end
  return n, got
end

local function row_text(i, row)
  local num = string.format("%2d ", i)
  if row.formula then
    return string.char(0x18) .. num .. pad(K(FORMULAS[row.formula].title), NAME_W)
      .. string.char(0x16) .. K("계산식")
  end
  if not known[row.sp] then
    return string.char(0x14) .. num .. pad(K(HIDDEN), NAME_W) .. kind_label(row.sp)
  end
  return string.char(0x17) .. num .. pad(trim(name(row.sp)), NAME_W) .. string.char(0x16)
    .. kind_label(row.sp)
end

ui.code[LIST_DRAW] = function(desc, di)
  local t = {}
  local first = r8(desc + 0x10)
  for i = 1, r8(desc + 3) do
    local row = view.rows[first + i]
    t[i] = row and row_text(first + i, row) or ""
  end
  ui.print_string(di, table.concat(t, "\1"))
end

local function draw_head()
  local n, got = counts()
  local s = string.char(0x15) .. K("마법 및 육성 도감") .. "  " .. string.char(0x17)
    .. F("익힌 마법 %d/%d", got, n)
  ui.frame(HEAD_OFF, HEAD_W, 1 * 5 + 2)
  ui.print_string(HEAD_OFF + 0x5a2, s)
end

-- Pages of a row: lines split INFO_LINES - 1 a page (the last line says the page) when
-- they do not fit.
local function pages(idx)
  local lines = info_lines(view.rows[idx])
  if #lines <= INFO_LINES then return { lines } end
  local per, out = INFO_LINES - 1, {}
  for i = 1, #lines, per do
    out[#out + 1] = { table.unpack(lines, i, math.min(i + per - 1, #lines)) }
  end
  for k, pg in ipairs(out) do
    while #pg < per do pg[#pg + 1] = "" end
    pg[#pg + 1] = string.char(0x13) .. F("%d/%d쪽  ←→ 넘김", k, #out)
  end
  return out
end

local function current(desc) return r8(desc + 0x10) + r8(desc + 0x11) + 1 end

local function draw_info(idx)
  ui.frame(INFO_OFF, INFO_W, INFO_LINES * 5 + 2)
  if not idx or not view.rows[idx] then return end
  local pg = pages(idx)
  local k = math.min(view.page[idx] or 1, #pg)
  local off = INFO_OFF + 0x5a2
  for i, l in ipairs(pg[k]) do
    -- '%' starts an argument in the game's strings (ui.print): the full-width sign
    ui.print_string(off + (i - 1) * 0x640, (l:gsub("%%", K("％"))))
  end
end

local function paged(idx) return idx and view.rows[idx] and #pages(idx) > 1 end

ui.code[LIST_MOVED] = function(desc)
  local idx = current(desc)
  -- a row with pages: left / right turn them (LIST_KEYS), not the list's pages; decide on a
  -- known spell ends the list's loop (show)
  local row = view.rows[idx]
  mem.w8(desc + 5, (paged(idx) and 0x43 or 0x4f) | (row and row.sp and known[row.sp] and 0x20 or 0))
  draw_info(idx)
end

ui.code[LIST_KEYS] = function(desc, al)
  if al & 0x0c ~= 0 then
    local idx = current(desc)
    if paged(idx) then
      local n = #pages(idx)
      local k = math.min(view.page[idx] or 1, n) + (al & 4 ~= 0 and -1 or 1)
      view.page[idx] = (k - 1) % n + 1
      require("sound").effect(2)
      draw_info(idx)
    end
  end
  return false, 0
end

local function setup_list()
  local n = math.max(#view.rows, 1)
  local rows = math.min(n, LIST_ROWS)
  -- keys: up / down / left / right (pages) / cancel (0x4F); on a row with pages left /
  -- right go to LIST_KEYS (LIST_MOVED sets the mask 0x43)
  local head = string.pack("<I2BBBBI2I2I2I2I2BBB", LIST_OFF, LIST_W, rows,
    n - rows, 0x4f, LIST_DRAW, LIST_KEYS, LIST_MOVED, 0, 0, 0, 0, 0)
  mem.write(LIST, head .. "\0")
end

-- Shows the book (modal, as a field menu screen); returns when it is closed. every: the
-- book of every play (the start menu, where ds:0 holds no play to sweep).
local function show(every)
  local own = known
  if every then known = all_known else M.sweep() end
  local saved = mem.read(LIST, 0x20)
  view = { rows = build_rows(), page = {} }
  local old = ui.swap_list({})
  setup_list()
  while true do
    draw_head()
    local i, cancelled = require("uistyle").wide(ui.run, LIST)    -- 신4 화면 틀: the windows reach column 1
    ui.clear()
    if cancelled then break end
    G.battle().show_spell(view.rows[i + 1].sp)
  end
  ui.swap_list(old)
  ui.wait_release()
  mem.write(LIST, saved)
  view = nil
  known = own
end

function M.open() show(false) end
function M.open_every() show(true) end

return M
