-- Monster book (remaster): every monster of the game with what the play has learnt of it,
-- its values and how the battle AI (lua/battle.lua) makes it act. Opened with B on the
-- field or from the field menu (도감 -> 몬스터 도감).
--
-- Monsters. The word table ds:0x2492 holds the record of each monster (DATA12 #326 + id,
-- 0x40 bytes, cs:11b8); it ends where the table of the groups' sprite banks ds:0x2518
-- begins, so there are (0x2518 - 0x2492) / 2 = 67 monsters. The records are read from the
-- data in use, so a mod that changes a monster changes its page. Record (battle.lua):
--   +00/+01 martial / magic level  +02/+04 max HP / MP  +0A..+11 attack defence skill
--   action magic m.defence spirit move  +12 spell  +15 weapon range  +18..+1F AI
--   +20/+21 effect of its attacks / chance  +26 sprite sheet  +2E name (18 bytes)
--
-- Boss and event monsters: decided from the data when the book is first opened. A monster
-- of a random encounter is one in a group of a room table (scene header word 1, 256 rooms
-- of 10 bytes: +1 encounter rate index into ds:0x2682, +2..+9 four (count, monster) words,
-- battle.lua roll_encounter) of a room whose rate is not 0 %. A monster of a script battle
-- is one in the groups of an op 26 (8 bytes) or op 36 (value, then 8 bytes) of a scene
-- script or a sub-script it calls (op 5f), every branch. Boss / event = met only in script
-- battles: it is shown whole once beaten. The others show one more item, chosen at random
-- among those still hidden, each time one is beaten (items below). A monster in neither
-- (not used by the data) is listed only once met.
--
-- Items of a page, in the order of their bits: 0 martial level, 1 magic level, 2 HP, 3 MP,
-- 4 pisca, 5..12 attack defence skill action magic m.defence spirit move, then a bit for
-- each line of tactics, then one for the direct attack (a martial level) and one for the
-- art (or the line saying it has none).
--
-- What the play has learnt (.LTX section "MONS", sidecar.lua). Version 2: u16 0xFFFF,
-- u8 version 2, u16 count, count x (u8 id, u8 met, u16 beaten, u8 bits, (bits + 7) / 8
-- bytes of the items shown, bit i = item i, low bit first). Met = was in a battle
-- (battle.lua load_monsters), beaten = an enemy unit of its group was beaten (battle.lua
-- kill, cs:309b; not one that fled). Version 1 (no marker: u16 count, count x (u8 id, u8
-- met, u16 beaten)) showed the parts in a fixed order, one more per beating: 1 levels, HP,
-- MP, pisca, 2 the eight values, 3 tactics, 4 attack and art; it loads as the items of the
-- parts it had shown. A count of version 1 is at most the 67 monsters, never 0xFFFF.
--
-- The item shown is drawn from a generator of this file, not the game's rand() (G.random,
-- the Borland generator of the battle): a draw from it when an enemy falls would move every
-- later roll of the battle (hits, AI choices), so the battle would no longer go as in the
-- original game for the same inputs.
--
-- Every play (bookarchive.lua, the start menu's 도감): the same section in BOOKS.LTX, kept
-- apart from the play's own: met and items shown are those of any play, beaten the most of
-- any save taken in plus every beating since. An item shown in the play is shown there too;
-- when it was already, one more of those still hidden there is drawn.
--
-- Screen (as the job book, lua/questbook.lua): the list (16 rows) on the left, the counts
-- above the page of the chosen monster on the right; its figure from its sprite sheet in
-- the frames every scene loads into frame slot 0 (DATA12 #263: frame 6 facing down, 0
-- facing left, 2 columns x 3 tiles; battle.lua place_enemies uses frames 0..7 for the
-- enemies). Up / down choose, left / right turn a page of the list, cancel closes.

local ui = require("ui")
local vm = require("vm")
local sidecar = require("sidecar")
local bookarchive = require("bookarchive")

local M = {}
local r8, r16 = mem.r8, mem.r16
local K, F = require("lang").K, require("lang").F
local G

function M.init(game) G = game end

local TABLE, TABLE_END = 0x2492, 0x2518
local COUNT = (TABLE_END - TABLE) // 2
local SPELLS = 0x2d50                          -- 9 bytes a spell (battle.lua)
local FLEE_STEPS = 0x27f8                      -- flight threshold %, 9 steps (cs:2c4f)
local RATES = 0x2682                           -- encounter rate % by index (cs:15ce)

M.COUNT = COUNT

local STATS = { "공격", "방어", "기능", "행동", "마력", "마방", "정신", "이동" }
local MARK, VERSION = 0xffff, 2

local items                      -- items(s): the items of a record (below)

-- ---------------------------------------------------------------------------------------
-- Records

local function record(m)
  local rid = r16(TABLE + 2 * m)
  local s = res.raw(rid) or ""
  if #s < 0x40 then s = s .. string.rep("\0", 0x40 - #s) end
  return s
end

local function rb(s, o) return s:byte(o + 1) end
local function rw(s, o) return s:byte(o + 1) | s:byte(o + 2) << 8 end

local function name_of(s)
  local t = s:sub(0x2f, 0x40)
  return (t:match("^([^%z]*)")) or ""
end

function M.name(m) return require("lang").monster(m, name_of(record(m))) end

-- ---------------------------------------------------------------------------------------
-- What the play has learnt

local met, beaten, shown_bits = {}, {}, {}   -- shown_bits[m]: integer, bit i = item i
local all = { met = {}, beaten = {}, bits = {} }   -- every play (bookarchive.lua)

-- xorshift32, seeded from the clock (see the head of the file for why not G.random).
local rng = (os.time() ~ math.floor(os.clock() * 1e6)) & 0xffffffff
if rng == 0 then rng = 0x2545f491 end
local function draw(n)
  rng = rng ~ (rng << 13) & 0xffffffff
  rng = rng ~ (rng >> 17)
  rng = rng ~ (rng << 5) & 0xffffffff
  return rng % n
end

local function item_count(m) return #items(record(m)) end

local function is_shown(m, i) return (shown_bits[m] or 0) >> i & 1 ~= 0 end

-- One more item of m, at random among those hidden (in bits, default the play's); false
-- when all are shown.
local function show_one(m, bits)
  bits = bits or shown_bits
  local hidden = {}
  for i = 0, item_count(m) - 1 do
    if (bits[m] or 0) >> i & 1 == 0 then hidden[#hidden + 1] = i end
  end
  if #hidden == 0 then return false end
  local i = hidden[draw(#hidden) + 1]
  bits[m] = (bits[m] or 0) | 1 << i
  return i
end

function M.met(m)
  if m >= COUNT then return end
  met[m] = true
  if not all.met[m] then all.met[m] = true; bookarchive.changed() end
end
function M.killed(m)
  if m >= COUNT then return end
  met[m] = true
  beaten[m] = math.min((beaten[m] or 0) + 1, 0xffff)
  local i = show_one(m)
  all.met[m] = true
  all.beaten[m] = math.min((all.beaten[m] or 0) + 1, 0xffff)
  if i and (all.bits[m] or 0) >> i & 1 == 0 then all.bits[m] = (all.bits[m] or 0) | 1 << i
  else show_one(m, all.bits) end
  bookarchive.changed()
end
function M.beaten(m) return beaten[m] or 0 end
function M.is_met(m) return met[m] == true end
M.show_one = show_one

-- Items of the parts 1..k of version 1.
local function legacy_bits(m, k)
  local bits = 0
  for i, it in ipairs(items(record(m))) do
    if it.part <= k then bits = bits | 1 << (i - 1) end
  end
  return bits
end

local function encode(met, beaten, shown_bits)
  local ids = {}
  for m = 0, COUNT - 1 do if met[m] or beaten[m] or shown_bits[m] then ids[#ids + 1] = m end end
  local parts = { string.pack("<I2BI2", MARK, VERSION, #ids) }
  for _, m in ipairs(ids) do
    local bits, n = shown_bits[m] or 0, item_count(m)
    while n < 64 and bits >> n ~= 0 do n = n + 1 end        -- a bit past the items (a mod)
    local mask = {}
    for b = 0, (n + 7) // 8 - 1 do mask[#mask + 1] = string.char(bits >> (8 * b) & 0xff) end
    parts[#parts + 1] = string.pack("<BBI2B", m, met[m] and 1 or 0, beaten[m] or 0, n)
      .. table.concat(mask)
  end
  return table.concat(parts)
end

-- Returns met, beaten, shown_bits of a section.
local function decode(data)
  local met, beaten, shown_bits = {}, {}, {}
  local n, pos = string.unpack("<I2", data)
  if n == MARK then
    local v
    v, n, pos = string.unpack("<BI2", data, pos)
    if v ~= VERSION then return {}, {}, {} end               -- a later version: empty
    for _ = 1, n do
      local m, s, k, nb
      m, s, k, nb, pos = string.unpack("<BBI2B", data, pos)
      local bits = 0
      for b = 0, (nb + 7) // 8 - 1 do
        if b < 8 then bits = bits | data:byte(pos + b) << (8 * b) end
      end
      pos = pos + (nb + 7) // 8
      if s ~= 0 then met[m] = true end
      if k > 0 then beaten[m] = k end
      if bits ~= 0 then shown_bits[m] = bits end
    end
  else
    for _ = 1, n do
      local m, s, k
      m, s, k, pos = string.unpack("<BBI2", data, pos)
      if s ~= 0 then met[m] = true end
      if k > 0 then
        beaten[m] = k
        if m < COUNT then shown_bits[m] = legacy_bits(m, math.min(k, 4)) end
      end
    end
  end
  return met, beaten, shown_bits
end

-- A play's record taken into that of every play.
local function merge(m2, b2, s2)
  local changed = false
  for m in pairs(m2) do
    if not all.met[m] then all.met[m] = true; changed = true end
  end
  for m, k in pairs(b2) do
    if k > (all.beaten[m] or 0) then all.beaten[m] = k; changed = true end
  end
  for m, bits in pairs(s2) do
    local old = all.bits[m] or 0
    if old | bits ~= old then all.bits[m] = old | bits; changed = true end
  end
  if changed then bookarchive.changed() end
end

sidecar.register("MONS", {
  save = function() return encode(met, beaten, shown_bits) end,
  load = function(data)
    met, beaten, shown_bits = decode(data)
    merge(met, beaten, shown_bits)
  end,
  reset = function() met, beaten, shown_bits = {}, {}, {} end,
})

bookarchive.register("MONS", {
  save = function() return encode(all.met, all.beaten, all.bits) end,
  load = function(data)
    local m2, b2, s2 = decode(data)
    all = { met = m2, beaten = b2, bits = s2 }
  end,
  merge = function(_, secs)
    if secs.MONS then merge(decode(secs.MONS)) end
  end,
})

-- ---------------------------------------------------------------------------------------
-- Boss / event monsters from the data

local info                       -- { kind = { [m] = "boss" | "normal" }, random = {[m] = {tag=true}}, script = ... }

local function add_place(t, m, tag)
  t[m] = t[m] or {}
  t[m][tag] = true
end

local function analyse()
  if info then return info end
  local random, script = {}, {}
  local function groups(tag, b, at, into)       -- four (count, monster) words at b[at]
    for k = 0, 3 do
      local n, m = b[at + 2 * k], b[at + 2 * k + 1]
      if n and m and n > 0 and m < COUNT then add_place(into, m, tag) end
    end
  end
  local subs, done = {}, {}
  local function scan(tag, code, roots)
    local seen = vm.walk(code, roots)
    for a, nxt in pairs(seen) do
      if nxt then
        local op = code.b[a]
        if op == 0x26 then groups(tag, code.b, a + 1, script)
        elseif op == 0x36 then groups(tag, code.b, nxt - 8, script)
        elseif op == 0x5f then
          local id = code.b[a + 1] | code.b[a + 2] << 8
          if not done[id] then
            done[id] = true
            subs[#subs + 1] = { id = id, tag = tag }
          end
        end
      end
    end
  end
  for _, tag in ipairs(scene.list()) do
    local s = res.get(tag)
    if s and #s > 0x24 then
      local ok = pcall(scan, tag, vm.code_from_string(s, res.id(tag)), vm.scene_roots(s))
      if not ok and G then G.log("monbook: cannot follow the scripts of " .. tag) end
      local rt = rw(s, 2) ~= 0 and res.get(rw(s, 2))
      if rt and #rt >= 2560 then
        for room = 0, 255 do
          local o = room * 10
          local rate = rb(rt, o + 1)
          if rate ~= 0 and r8(RATES + rate) ~= 0 then
            local b = {}
            for k = 0, 7 do b[k] = rb(rt, o + 2 + k) end
            groups(tag, b, 0, random)
          end
        end
      end
    end
  end
  local i = 1
  while i <= #subs do                             -- sub-scripts, and those they call
    local sub = subs[i]
    local s = res.get(sub.id)
    if s then pcall(scan, sub.tag, vm.code_from_string(s, sub.id), { 0 }) end
    i = i + 1
  end
  local kind = {}
  for m = 0, COUNT - 1 do
    if random[m] then kind[m] = "normal" elseif script[m] then kind[m] = "boss" end
  end
  info = { kind = kind, random = random, script = script }
  return info
end
M.analyse = analyse

function M.is_boss(m) return analyse().kind[m] == "boss" end

-- Items shown and items of m; a boss or event monster shows all once beaten.
local function shown(m)
  local total = item_count(m)
  if (beaten[m] or 0) > 0 and M.is_boss(m) then return total, total end
  local k = 0
  for i = 0, total - 1 do if is_shown(m, i) then k = k + 1 end end
  return k, total
end
M.shown = shown

local function visible(m, i)
  return is_shown(m, i) or ((beaten[m] or 0) > 0 and M.is_boss(m))
end

-- ---------------------------------------------------------------------------------------
-- Values and tactics in words

local function spell_rec(sp) return SPELLS + 9 * sp end
local function spell_name(sp) return ui.cstr(r16(spell_rec(sp) + 7)) end

-- The spell the AI can use (battle.lua known_spells / choose_spell): +12 with the spell's
-- flag 08 (usable in battle), and a magic level (cs:23d8 asks for +01).
local function usable_spell(s)
  local sp = rb(s, 0x12)
  if sp == 0 or r16(spell_rec(sp)) & 0x08 == 0 then return nil end
  return sp
end

-- Name of a spell; the monster arts 20..29 are copies of the black magic 10..19
-- (전투_조사.md 6) and have no name of their own; 30..47 have none at all.
local function art_name(sp)
  local n = spell_name(sp)
  if n ~= "" then return n end
  if sp >= 20 and sp < 30 then
    local b = spell_name(sp - 10)
    if b ~= "" then return b end
  end
  return K("특수 공격")
end

-- Pisca for beating it (cs:3bab at the end, battle.lua rewards; +1F bit 01 once more when
-- beaten, battle.lua kill): (higher level + 9)^2 / 70.
local function pisca(s)
  local l = math.max(rb(s, 0), rb(s, 1)) + 9
  local p = l * l // 70
  if rb(s, 0x1f) & 1 ~= 0 then p = p * 2 end
  return p
end

-- Tactics: the AI fields read as battle.lua uses them (cs:3293 and what it calls).
-- lang: formats add
local function tactics(s)
  local L = {}
  local function add(t, ...) L[#L + 1] = F(t, ...) end
  local wl, ml = rb(s, 0), rb(s, 1)
  local flags = rb(s, 0x1f)
  local sp = usable_spell(s)
  local ef = sp and r8(spell_rec(sp) + 2)
  -- Flight (cs:2c4f, battle.lua wants_flight): HP under max HP x ds:0x27F8[+18] % + 1;
  -- without a martial level, when it cannot cast (silenced unless +1F bit 40, no spell,
  -- MP short); the leader beaten (+1F bit 02, the leader = the first enemy, cs:27c1).
  local pct = r8(FLEE_STEPS + math.min(rb(s, 0x18), 8))
  if pct >= 100 then add("싸우지 않고 곧장 도망친다")
  elseif pct > 0 then add("HP가 %d%% 밑으로 줄면 도망친다", pct) end
  if wl == 0 then
    if not sp then add("공격할 수단이 없어 도망친다")
    elseif flags & 0x40 ~= 0 then add("MP가 떨어지면 도망친다")
    else add("MP가 떨어지거나 침묵에 걸리면 도망친다") end
  end
  if flags & 0x02 ~= 0 then
    -- cs:312d: with +1F bit 04 too it falls with the leader (+48) before it could flee
    if flags & 0x04 ~= 0 then add("우두머리가 쓰러지면 함께 쓰러진다")
    else add("우두머리가 쓰러지면 도망친다") end
  end
  -- Spells (cs:3293 -> 23d8): a unit with a martial level tries one when rand(8) < +1C;
  -- an attack spell only on opponents within its range from where it stands. Without a
  -- martial level it walks to a place to cast from (cs:3375). Healing: the friend hurt
  -- most when it has lost 40 % (레어), 60 % (power 10 up) or 80 % (프레아라, effect 5).
  if sp and ml > 0 then
    local c = rb(s, 0x1c)
    -- a spirit school (cs:e241 class 2 and up): summoned before anything else, one at a
    -- time (cs:23ba: none while its spirit is out)
    if ef == 2 then add("정령이 없으면 먼저 정령을 부른다") end
    if ef == 2 then
    elseif wl == 0 then
      add("마법만 쓴다 - 닿는 자리로 다가가서 쓴다")
    elseif c >= 8 then
      add("턴마다 먼저 기술을 쓰려 한다")
    elseif c > 0 then
      add("턴마다 %d%% 확률로 기술을 쓰려 한다", c * 100 // 8)
    elseif ef ~= 2 then
      -- +1C 0: never tries (a summoning spell, cs:e241 class 2 and up, is cast at once)
      add("기술은 쓰지 않는다")
    end
    if wl > 0 and c > 0 then
      if ef == 1 then add("기술은 제자리에서 닿는 상대에게만 쓴다")
      elseif ef == 0 or ef == 5 then
        local need = ef == 5 and 80 or (r8(spell_rec(sp) + 5) >= 10 and 60 or 40)
        add("HP를 %d%% 넘게 잃은 동료를 회복한다", need)
      end
    end
  end
  -- Choosing whom to hit (cs:4223 / 485d, battle.lua ai_attack_cell / opp_worth): weight
  -- = worth << +1A + 4, worth 1 (unhurt) .. 8 (nearly beaten); +1A 0 = the same weight for
  -- all, then the place with most opponents in reach, nearest, wins. +1F bit 80: worth
  -- against 192 HP, not the opponent's maximum: the opponents with few HP left.
  local a = rb(s, 0x1a)
  if wl > 0 or sp then
    if a == 0 then add("상대를 가리지 않고 가까운 쪽을 노린다")
    elseif flags & 0x80 ~= 0 then add(a >= 2 and "남은 HP가 적은 상대를 집요하게 노린다" or "남은 HP가 적은 상대를 노린다")
    elseif a == 1 then add("다친 상대를 조금 더 노린다")
    else add(a >= 3 and "많이 다친 상대를 집요하게 노린다" or "많이 다친 상대를 노린다") end
  end
  -- Own cell +19 x 8 (cs:430a): against 0x20 an opponent in reach; friends within +1D
  -- cells (cs:479f)
  local stay = rb(s, 0x19)
  if stay >= 3 then add("좀처럼 자리를 뜨지 않는다")
  elseif stay > 0 then add("제자리에 머무르려는 편이다") end
  if rb(s, 0x1d) > 0 then add("동료 곁 %d칸 안에 모여 싸운다", rb(s, 0x1d)) end
  -- Randomness (cs:42a2): rand(+1B^2 x 4, as a byte; 0 -> 1) x 2 added to the place's
  -- score (an opponent in reach is worth 0x80), rand(+1B + 1) to an opponent's worth.
  local r = rb(s, 0x1b)
  local n = (r * r * 4) & 0xff
  if n == 0 then n = 1 end
  if r == 0 then add("늘 같은 식으로 움직인다")
  elseif n * 2 >= 0x80 then add("움직임을 종잡을 수 없다")
  elseif n * 2 >= 0x20 then add("움직임에 변덕이 있다")
  else add("움직임에 약간의 변덕이 있다") end
  return L
end

-- Attack and art: items { head = what the hidden item says, lines = { cp949 lines } }.
local function arts(s)
  local L = {}
  local wl = rb(s, 0)
  if wl > 0 then
    -- weapon range +15 (cs:15a8); +20 / +21 the effect of a hit that does damage and its
    -- chance % (cs:36e7: 7 poison, 8 paralysis)
    local t = F("직접 공격 사거리 %d", math.max(rb(s, 0x15), 1))
    local e, c = rb(s, 0x20), rb(s, 0x21)
    if c > 0 and (e == 7 or e == 8) then
      t = F("%s · %d%% 확률로 %s", t, c, K(e == 7 and "독" or "마비"))
    end
    L[#L + 1] = { head = "직접 공격", lines = { t } }
  end                                   -- without a martial level: tactics say 마법만 쓴다
  local sp = usable_spell(s)
  local lines = {}
  if sp and rb(s, 1) > 0 then
    local e = spell_rec(sp)
    local ef = r8(e + 2)
    local kind = ({ [0] = "회복", [1] = "공격", [2] = "정령 소환", [3] = "해독", [4] = "마비 해제",
                    [5] = "완전 회복", [6] = "부활" })[ef] or "상태 변화"
    lines[1] = F("기술: %s (%s)", art_name(sp), K(kind))
    local t = {}
    if r8(e + 4) > 0 then t[#t + 1] = F("MP %d", r8(e + 4)) end
    if ef == 1 then t[#t + 1] = F("위력 %d", r8(e + 5)) end
    if r8(e + 6) > 0 then t[#t + 1] = F("사거리 %d", r8(e + 6)) end
    if r8(e + 3) > 1 then t[#t + 1] = F("대상 %d번", r8(e + 3)) end
    if rb(s, 0x1f) & 0x40 ~= 0 then t[#t + 1] = K("침묵 무시") end
    if #t > 0 then lines[2] = "  " .. table.concat(t, "  ") end
  elseif rb(s, 0x12) ~= 0 and rb(s, 1) == 0 then
    lines[1] = K("기술은 쓰지 않는다")
  else
    lines[1] = K("기술 없음")
  end
  L[#L + 1] = { head = "기술:", lines = lines }
  return L
end

-- Items of a record in the order of their bits (head of the file); part = the part of
-- version 1 that showed it.
items = function(s)
  local t = {}
  local function add(part, it) it.part = part; t[#t + 1] = it end
  add(1, { label = "무술Lv", value = rb(s, 0) })
  add(1, { label = "마법Lv", value = rb(s, 1) })
  add(1, { label = "HP", value = rw(s, 2) })
  add(1, { label = "MP", value = rw(s, 4) })
  add(1, { label = "피스카", value = pisca(s) })
  for i, name in ipairs(STATS) do add(2, { label = name, value = rb(s, 0x0a + i - 1) }) end
  for _, line in ipairs(tactics(s)) do add(3, { tactic = line }) end
  for _, a in ipairs(arts(s)) do add(4, a) end
  return t
end
M.items = function(m) return items(record(m)) end

-- ---------------------------------------------------------------------------------------
-- Dump (--monbook-dump OUT.tsv): the decision of every monster, UTF-8 with a BOM.

function M.dump(path)
  local d = analyse()
  local function places(set)
    if not set then return "" end
    local t, names = {}, {}
    for tag in pairs(set) do t[#t + 1] = tag end
    table.sort(t, function(x, y)
      local xa, xn = x:match("^(%a+)#(%d+)$")
      local ya, yn = y:match("^(%a+)#(%d+)$")
      if xa and ya and xa ~= ya then return xa < ya end
      if xn and yn then return tonumber(xn) < tonumber(yn) end
      return x < y
    end)
    for _, tag in ipairs(t) do
      local s = res.get(tag)
      local place = s and #s > 34 and G.place_name(rw(s, 32)) or ""
      names[#names + 1] = tag .. " " .. engine.utf8(place)
    end
    return table.concat(names, ", ")
  end
  local out = { "\xEF\xBB\xBF" .. table.concat({ "번호", "이름", "무술Lv", "마법Lv", "HP", "구분",   -- lang: dev
    "무작위 조우 장면", "스크립트 전투 장면", "항목 수" }, "\t") }                                -- lang: dev
  for m = 0, COUNT - 1 do
    local s = record(m)
    local k = d.kind[m]
    out[#out + 1] = table.concat({ m, engine.utf8(name_of(s)), rb(s, 0), rb(s, 1), rw(s, 2),
      k == "boss" and "보스·이벤트" or k == "normal" and "일반" or "나오지 않음",
      places(d.random[m]), places(d.script[m]), #items(s) }, "\t")
  end
  engine.write_file(path, table.concat(out, "\r\n") .. "\r\n")
end

-- ---------------------------------------------------------------------------------------
-- Screen

local HIDDEN = "？？？？"
local HIDE = "？？"                 -- an item not shown yet
local LIST = 0xfa00                -- list menu descriptor in ds (put back after)
local LIST_DRAW, LIST_MOVED = 0xffe8, 0xffec
local LIST_OFF, LIST_W, LIST_ROWS = 4 * 80 + 1, 30, 16
local HEAD_OFF, HEAD_W = 4 * 80 + 33, 44
local INFO_OFF, INFO_W, INFO_LINES = 60 * 80 + 33, 44, 15
local NAME_W = 19                  -- bytes of a name in the list before the label
local PIC_W = 9                    -- bytes the first lines of a page leave for the figure
local FRAMES = "DATA12#263"

local view                         -- { rows = { m... } }

local function pad(s, w) return s .. string.rep(" ", math.max(1, w - #s)) end

-- Listed: monsters the data uses, and any met (a test battle, a mod).
local function build_rows()
  local d = analyse()
  local rows = {}
  for m = 0, COUNT - 1 do
    if d.kind[m] or met[m] or beaten[m] then rows[#rows + 1] = m end
  end
  return rows
end

local function counts()
  local n, seen, won, full = #view.rows, 0, 0, 0
  for _, m in ipairs(view.rows) do
    if met[m] then seen = seen + 1 end
    if (beaten[m] or 0) > 0 then won = won + 1 end
    local k, total = shown(m)
    if k == total then full = full + 1 end
  end
  return n, seen, won, full
end

local function row_text(i, m)
  local num = string.format("%2d ", i)
  if not met[m] then return string.char(0x14) .. num .. K(HIDDEN) end
  local s = record(m)
  local k, total = shown(m)
  local label, col
  if (beaten[m] or 0) == 0 and k == 0 then label, col = "미처치", 0x14
  elseif k == total then label, col = M.is_boss(m) and "보스" or "완료", M.is_boss(m) and 0x12 or 0x17
  else label, col = string.format("%d/%d", k, total), 0x16 end
  return string.char(0x17) .. num .. pad(M.name(m), NAME_W) .. string.char(col) .. K(label)
end

ui.code[LIST_DRAW] = function(desc, di)
  local t = {}
  local first = r8(desc + 0x10)
  for i = 1, r8(desc + 3) do
    local m = view.rows[first + i]
    t[i] = m and row_text(first + i, m) or ""
  end
  ui.print_string(di, table.concat(t, "\1"))
end

local function draw_head()
  local n, seen, won, full = counts()
  local s = string.char(0x15) .. K("몬스터 도감") .. "  " .. string.char(0x17)
    .. F("만남 %d/%d  처치 %d  완료 %d", seen, n, won, full)
  ui.frame(HEAD_OFF, HEAD_W, 1 * 5 + 2)
  ui.print_string(HEAD_OFF + 0x5a2, s)
end

-- Figure: frame f of the frame table, 2 columns x 4 cells bottom to top, byte = tile + 1.
local function draw_figure(s, x, y)
  local frames = res.get(FRAMES)
  local sheet = rw(s, 0x26)
  if not frames or sheet == 0 then return end
  for i, f in ipairs({ 6, 0 }) do
    local fx = x + (i - 1) * 32
    for c = 0, 1 do
      for r = 0, 3 do
        local b = frames:byte(f * 8 + c * 4 + r + 1) or 0
        if b ~= 0 then ui.tile({ sheet, b - 1 }, fx + c * 16, y + (2 - r) * 16) end
      end
    end
  end
end

-- Lines of the page: { text with its colour code (cp949), indent in bytes }; the first
-- lines leave room for the figure. Every item keeps its place; a hidden one reads ？？.
local function info_lines(m)
  local L = {}
  local function add(col, t, ind) L[#L + 1] = { string.char(col) .. t, ind or 0 } end
  if not met[m] then
    add(0x15, K(HIDDEN))
    add(0x13, K("아직 만나지 않은 몬스터"))
    return L
  end
  local s = record(m)
  local boss = M.is_boss(m)
  local n = beaten[m] or 0
  local k, total = shown(m)
  local its = items(s)
  local DIM, VAL = string.char(0x13), string.char(0x17)
  local function val(i)                      -- "HP 65" or "HP ？？"
    local it = its[i]
    if visible(m, i - 1) then return K(it.label) .. " " .. it.value end
    return K(it.label) .. " " .. DIM .. K(HIDE) .. VAL
  end
  local function row(from, to)
    local t = {}
    for i = from, to do t[#t + 1] = val(i) end
    return table.concat(t, "  ")
  end
  add(0x15, M.name(m) .. (boss and string.char(0x12) .. "  " .. K("보스·이벤트") or ""), PIC_W)
  if n == 0 and k == 0 then
    add(0x13, K(boss and "쓰러뜨리면 모두 공개된다" or "쓰러뜨릴 때마다 하나씩 공개"), PIC_W)
  elseif k == total then
    add(0x17, F("쓰러뜨린 수 %d", n), PIC_W)
  else
    add(0x17, F("쓰러뜨린 수 %d  공개 %d/%d", n, k, total), PIC_W)
  end
  add(0x17, row(1, 2), PIC_W)                -- levels
  add(0x17, row(3, 5))                       -- HP, MP, pisca
  add(0x17, row(6, 9))                       -- attack .. action
  add(0x17, row(10, 13))                     -- magic .. move
  for i = 14, #its do
    local it = its[i]
    if it.tactic then
      if visible(m, i - 1) then add(0x18, K("· ") .. it.tactic)
      else add(0x18, K("· ") .. DIM .. K(HIDE)) end
    elseif visible(m, i - 1) then
      for _, t in ipairs(it.lines) do add(0x16, t) end
    else
      add(0x16, K(it.head) .. " " .. DIM .. K(HIDE))
    end
  end
  return L, s
end

local function draw_info(m)
  ui.frame(INFO_OFF, INFO_W, INFO_LINES * 5 + 2)
  if not m then return end
  local lines, s = info_lines(m)
  if #lines > INFO_LINES then lines[INFO_LINES] = { string.char(0x13) .. K("……"), 0 } end
  local off = INFO_OFF + 0x5a2
  for i = 1, math.min(#lines, INFO_LINES) do
    -- '%' starts an argument in the game's strings (ui.print): the full-width sign
    local text = lines[i][1]:gsub("%%", K("％"))
    ui.print_string(off + (i - 1) * 0x640 + lines[i][2], text)
  end
  if s then
    local x, y = ui.xy(off)
    draw_figure(s, x, y - 2)
  end
end

M.info_lines = info_lines

ui.code[LIST_MOVED] = function(desc)
  draw_info(view.rows[r8(desc + 0x10) + r8(desc + 0x11) + 1])
end

local function setup_list()
  local n = math.max(#view.rows, 1)
  local rows = math.min(n, LIST_ROWS)
  -- keys: up / down / left / right (pages) / cancel (0x4F); no decide
  local head = string.pack("<I2BBBBI2I2I2I2I2BBB", LIST_OFF, LIST_W, rows,
    n - rows, 0x4f, LIST_DRAW, 0, LIST_MOVED, 0, 0, 0, 0, 0)
  mem.write(LIST, head .. "\0")
end

-- Shows the book (modal, as a field menu screen); returns when it is closed. every: the
-- book of every play (the start menu).
local function show(every)
  analyse()
  local own = { met, beaten, shown_bits }
  if every then met, beaten, shown_bits = all.met, all.beaten, all.bits end
  local saved = mem.read(LIST, 0x20)
  view = { rows = build_rows() }
  local old = ui.swap_list({})
  setup_list()
  draw_head()
  require("uistyle").wide(ui.run, LIST)    -- 신4 화면 틀: the windows reach column 1
  ui.clear()
  ui.swap_list(old)
  ui.wait_release()
  mem.write(LIST, saved)
  view = nil
  met, beaten, shown_bits = own[1], own[2], own[3]
end

function M.open() show(false) end
function M.open_every() show(true) end

return M
