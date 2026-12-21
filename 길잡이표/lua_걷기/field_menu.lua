-- Field menu (menu key, cs:5848): magic, items, equipment, formation, battle settings,
-- others. Also the shared pickers: party member (cs:598c) and item list (cs:a2c7).
local K, F = require("lang").K, require("lang").F
local ui = require("ui")
local sound = require("sound")
local screen = require("screen")
local uistyle = require("uistyle")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G, menus

local MAIN = 0xfda0        -- main menu descriptor (made from the original's ds:0x17E4, main_menu)
local CLOSE = 0x610e       -- set by a sub-screen: the whole menu closes

function M.init(game, m) G, menus = game, m end

local function unit_addr(slot) return 0xb66 + 0x4a * slot end

-- ---------------------------------------------------------------------------------------
-- Messages in the dialogue window (cs:ad22) with the codes menu strings use besides op 0f's:
--   09 sword guild title of rank [881A] (cs:aefc -> e1ea, table ds:0x3C52)
--   0A magic guild title: count [881A], school [881B] (cs:af0a -> e1f7, ds:0x3E1C)
--   0B number [B1C] (cs:af18)
--   0C spell learned with that count (cs:af2f: spell table ds:0x2D50, school bases ds:0x3E34)

local function sword_title(rank) return ui.cstr(r16(0x3c52 + 2 * ((rank - 1) & 0xff))) end

local function magic_title(count, school)
  return ui.cstr(r16(r16(0x3e1c + 2 * school) + 2 * ((count - 1) & 0xff)))
end

local function spell_name(count, school)
  local idx = r8(0x3e34 + school) - 1 + count
  return ui.cstr(r16(0x2d50 + 9 * idx + 7))
end

function M.expand(s)
  return (s:gsub("[\t\n\x0b\x0c]", function(c)
    local b = c:byte()
    if b == 0x09 then return sword_title(r8(0x881a))
    elseif b == 0x0a then return magic_title(r8(0x881a), r8(0x881b))
    elseif b == 0x0b then return tostring(r16(0xb1c))
    else return spell_name(r8(0x881a), r8(0x881b)) end
  end))
end

function M.say(addr) G.text.put(M.expand(ui.cstr(addr))) end
function M.say_wait(addr) M.say(addr); G.text.finish() end
-- cs:af4d: speaker line; the original writes the name on the window's first line when no
-- name is shown yet. A closed window is left to G.text.speaker, which draws the field
-- into the draw page before opening it ([85F8], cs:af5b) as the original does: a keeper
-- turned toward the player (cs:c6ec) is then on both pages, which the key wait's cursor
-- flips between (cs:afd4).
function M.speaker(addr)
  if r8(0x8820) & 3 == 1 then G.text.reset() end
  G.text.speaker(ui.cstr(addr))
end

-- cs:61e8: title window ds:0x19CE ("\x16 %s\x17" at 0x78A) with the item name text.
local title_ptr                         -- the name in the title window now
local function title(name_ptr)
  title_ptr = name_ptr
  w16(0x19d8, name_ptr)
  ui.draw_info(0x19ce)
end
M.title = title

-- ---------------------------------------------------------------------------------------
-- Party member picker (cs:5993 / 598c): descriptor ds:0x1870, one row per unit.
-- for_magic: rows of members who cannot cast (magic level 0, dead or paralysed) grey and
-- not selectable. `usable` (optional, unit -> boolean): rows of the other units grey and
-- not selectable the same way. Returns slot index (0..3) and the cursor row, or nil when
-- cancelled.

local pick_for_magic = false
local pick_usable = nil

-- cs:5a3f: row -> unit slot (skipping empty slots)
local function row_to_slot(row)
  local slot = 0
  while true do
    if r8(unit_addr(slot) + 0x28) ~= 0 then
      if row == 0 then return slot end
      row = row - 1
    end
    slot = slot + 1
    if slot > 3 then return 3 end
  end
end
M.row_to_slot = row_to_slot

local function unusable(u)
  if pick_usable and not pick_usable(u) then return true end
  return pick_for_magic and (r8(u + 1) == 0 or r8(u + 0x13) & 0xc0 ~= 0)
end

-- cs:59f0: names
ui.code[0x59f0] = function(desc, di)
  local n = r8(desc + 3)
  for slot = 0, 3 do
    if n == 0 then break end
    local u = unit_addr(slot)
    if r8(u + 0x28) ~= 0 then
      w16(0x1888, r16(0x2614 + 2 * r8(u + 0x29)))
      w8(0x1883, 0x17)
      if unusable(u) then w8(0x1883, 0x1a) end
      di = ui.print(di, 0x1883)
      n = n - 1
    end
  end
end

-- cs:59bc: decide on a grey row is refused
ui.code[0x59bc] = function(desc, al)
  if al & 0x20 ~= 0 and (pick_for_magic or pick_usable) then
    local u = unit_addr(row_to_slot(r8(desc + 0x11)))
    if unusable(u) then return false, 0 end
  end
  return false, al
end

-- cs:2fad: number of party units
local function party_count()
  local n = 0
  for slot = 0, 3 do if r8(unit_addr(slot) + 0x28) == 1 then n = n + 1 end end
  return n
end
M.party_count = party_count

function M.pick_member(off, cursor, for_magic, usable)
  menus.ensure_units()
  pick_for_magic = for_magic and true or false
  pick_usable = usable
  w16(0x1870, off)
  w8(0x1881, cursor or 0)
  w8(0x1873, party_count())
  local row, cancelled = ui.run(0x1870)
  pick_usable = nil
  if cancelled then return nil, r8(0x1881) end
  return row_to_slot(row), row
end

-- ---------------------------------------------------------------------------------------
-- Item list (cs:a2c7): descriptor ds:0x1E3F, 8 rows of the 32 item slots; colours per slot
-- at ds:0x93B6 (0x17 selectable, 0x12 not: the excluded slot, kinds outside the mask, empty).

local COLOURS = 0x93b6

-- cs:a384: icon of an item kind
function M.item_icon(id)
  local rec = G.items.record(id)
  local kind = r8(rec + 2)
  local t
  if kind & 0x80 ~= 0 then
    -- weapon: lowest class bit set; bits 0 and 1 both give 0xF0, bit k >= 1 gives
    -- 0xF0 + k - 1 (cs:a3a4 shifts twice before the first increment)
    local cls = r8(rec + 3) & 0x7f
    t = 0xf0
    if cls & 1 == 0 then
      cls = cls >> 1
      while cls & 1 == 0 and t < 0xf6 do cls = cls >> 1; t = t + 1 end
    end
  elseif kind & 0x40 ~= 0 then t = 0xf6
  elseif kind & 0x20 ~= 0 then t = 0xf7
  elseif kind & 0x10 ~= 0 then t = 0xf8
  elseif kind & 0x08 ~= 0 then t = 0xf9
  else t = 0xfa end
  return 0x300 | t
end

-- cs:a328
ui.code[0xa328] = function(desc, di)
  local bx = r8(desc + 0x10)
  for _ = 1, r8(desc + 3) do
    if bx > 31 or r8(0x610 + bx) == 0 then break end
    w16(0x1e7c, bx)
    w8(0x1e72, r8(COLOURS + bx))
    local s = r8(0x630 + bx) > 1 and 0x1e52 or 0x1e68
    local id = r8(0x610 + bx)
    di = ui.print(di, s)
    ui.tile(M.item_icon(id), di - 0x640)
    bx = bx + 1
  end
end

-- cs:a36b
ui.code[0xa36b] = function(desc, al)
  local bx = r8(desc + 0x10) + r8(desc + 0x11)
  if r8(COLOURS + bx) == 0x17 then return false, al end
  return true
end

-- Remaster: a one-row window under the right end of the list menu `desc` with the bag
-- slots in use, n/32 (the 도구 window, the shops' buy and sell lists). Drawn again with
-- the count of now; M.hide_slots puts back the picture under it.
local slots_bg
function M.show_slots(desc)
  local n = 0
  for i = 0, 31 do if r8(0x610 + i) ~= 0 then n = n + 1 end end
  local text = string.format("%d/32", n)
  local fill = 7                                    -- "32/32" and a byte each side
  local off = r16(desc)
  local x = off % 80 + r8(desc + 2) - fill
  local y = off // 80 + r8(desc + 3) * 20 + 32
  local at = y * 80 + x
  if not slots_bg then slots_bg = ui.save_area(at, fill, 1) end
  ui.frame(at, fill, 1 * 5 + 2)
  ui.print_string(at + 0x5a2 + (fill - 2 - #text), string.char(0x17) .. text)
end
function M.hide_slots()
  if slots_bg then ui.restore_area(slots_bg) end
  slots_bg = nil
end

-- Returns the chosen slot (0..31) or nil. slots: the slots in use shown under the list
-- (the 도구 window, the shops' sell list), taken away when it is cancelled.
function M.item_list(off, exclude_slot, mask, slots)
  w16(0x1e3f, off)
  local n = 0
  for i = 0, 31 do
    local id = r8(0x610 + i)
    if id == 0 then break end
    local c = 0x17
    if i == exclude_slot then c = 0x12
    elseif mask ~= 0 and r8(G.items.record(id) + 2) & mask == 0 then c = 0x12 end
    w8(COLOURS + i, c)
    n = n + 1
  end
  for i = n, 31 do w8(COLOURS + i, 0x12) end
  w8(0x1e3f + 4, math.max(n - 8, 0))
  if slots then M.show_slots(0x1e3f) end
  local row, cancelled = ui.run(0x1e3f)
  if cancelled then
    if slots then M.hide_slots() end
    return nil
  end
  return row
end

-- ---------------------------------------------------------------------------------------
-- Item description (cs:a4cf): equipment from its record in the dialogue window, other
-- items by sub-script 0xC00A..0xC00C (entry 0, [B14] = the item).

local function append(t, addr) t[#t + 1] = ui.cstr(addr) end

function M.describe(id)
  local rec = G.items.record(id)
  local kind = r8(rec + 2)
  if kind & 0xf0 == 0 then
    local rid = id >= 0xbd and 0xc00c or id >= 0xb7 and 0xc00b or 0xc00a
    w16(0xb16, rid)
    local sub = G.subscript(rid)
    if sub then G.vm.run(sub, 0, 0x20, true) end
    return
  end
  local t = {}
  append(t, 0x2c83)
  if kind & 0x80 ~= 0 then append(t, r8(rec + 3) & 0x80 ~= 0 and 0x2c95 or 0x2c8c) end
  -- cs:a565: label, sign, decimal, full-width blank
  local function signed(label, v)
    if v >= 0x80 then v = v - 0x100 end
    append(t, label)
    t[#t + 1] = (v < 0 and "-" or "+") .. tostring(math.abs(v))
    append(t, 0x2cde)
  end
  local power = r8(rec + 7)
  if power ~= 0 then
    local label = 0x2cbe
    if kind & 0x80 ~= 0 then label = 0x2c9e elseif kind & 0x60 ~= 0 then label = 0x2ca6 end
    signed(label, power)
  end
  if r8(rec + 9) ~= 0 then signed(r16(0x2ce1 + 2 * (r8(rec + 8) >> 4)), r8(rec + 9)) end
  if r8(rec + 0xa) ~= 0 then signed(r16(0x2ce1 + 2 * (r8(rec + 8) & 15)), r8(rec + 0xa)) end
  G.text.put(table.concat(t))
end

-- ---------------------------------------------------------------------------------------
-- Effective values (cs:e0c4 / e0c7): attack, defence, skill, action, magic power, magic
-- defence, spirit, move. Base bytes unit +0A..+11; party members add the equipment
-- ds:0x880 + c * 4 (slot 0 power to attack, 1 and 2 to defence, 3 to magic power, and
-- each item's two signed bonuses +9 / +0A to the stats named by the nibbles of +8), then
-- the modifier words +2A..+38; negatives become 0; non-party units attack x2.

function M.effective(u)
  local v = {}
  for i = 0, 7 do v[i] = r8(u + 0xa + i) end
  if r8(u + 0x28) == 1 then
    local eq = 0x880 + 4 * r8(u + 0x29)
    local into = { [0] = 0, 1, 1, 4 }
    for s = 0, 3 do
      local id = r8(eq + s)
      if id ~= 0 then
        local rec = G.items.record(id)
        v[into[s]] = v[into[s]] + r8(rec + 7)
        local function bonus(stat, b)
          if b >= 0x80 then b = b - 0x100 end
          v[stat] = v[stat] + b
        end
        bonus(r8(rec + 8) >> 4, r8(rec + 9))
        bonus(r8(rec + 8) & 15, r8(rec + 0xa))
      end
    end
  end
  for i = 0, 7 do
    local m = r16(u + 0x2a + 2 * i)
    if m >= 0x8000 then m = m - 0x10000 end
    v[i] = (v[i] + m) & 0xffff
    if v[i] >= 0x8000 then v[i] = 0 end
  end
  if r8(u + 0x28) ~= 1 then v[0] = (v[0] * 2) & 0xffff end
  return v
end

M.unit_addr = unit_addr

local function store_effective(u, a)
  local v = M.effective(u)
  for i = 0, 7 do w16(a + 2 * i, v[i]) end
end

-- ---------------------------------------------------------------------------------------
-- Levels: thresholds ds:0x3E3B + level * 4 (cs:e418), growth on a level (cs:e30f / e3e7),
-- experience: martial ds:0x818 + c * 4, magic ds:0x84C + c * 4.

local function dword(a) return r16(a) | r16(a + 2) << 16 end

-- cs:e418: true when the experience reaches the next level; else the amount left.
local function next_level(level, exp_addr)
  if level > 0x31 then return false, 0 end
  local thr = dword(0x3e3b + level * 4)
  local e = dword(exp_addr)
  if e >= thr then return true, (e - thr) & 0xffff end
  return false, (thr - e) & 0xffff
end
M.next_level = next_level

-- cs:e3e7: increase of a value at the new level (growth bytes ds:0x227B + c * 9 + k,
-- base ds:0x9C9 + c * 9 + k).
local function growth(cur, level, k)
  local m = r8(0x227b + k)
  local d = cur - r8(0x9c9 + k)
  local a = ((((level + 8) * m) & 0xffff) >> 4) - d
  a = a * 2 + m
  if a < 0 or a >= 0x8000 then return 0 end
  local r = G.random(a & 0xff)
  return ((r + 4) & 0xff) >> 3
end

local function grow_byte(u, o, level, k)
  local v = r8(u + o) + growth(r8(u + o), level, k)
  w8(u + o, v > 255 and 255 or v)
end

-- cs:e30f: martial (magic = false) or magic level up. u = a unit, or the record of
-- character c (ds:0x6A0 + c * 0x18: the unit's first 0x18 bytes) of one not in the party.
local function level_up(u, magic, c)
  local k0 = (c or r8(u + 0x29)) * 9
  if not magic then
    w8(u, r8(u) + 1)
    local lv = r8(u)
    w16(u + 2, r16(u + 2) + growth(r16(u + 2), lv, k0))
    grow_byte(u, 0xa, lv, k0 + 2)
    grow_byte(u, 0xb, lv, k0 + 3)
    grow_byte(u, 0xc, lv, k0 + 4)
    if lv > r8(u + 1) then grow_byte(u, 0xd, lv, k0 + 5) end
  else
    w8(u + 1, r8(u + 1) + 1)
    local lv = r8(u + 1)
    w16(u + 4, r16(u + 4) + growth(r16(u + 4), lv, k0 + 1))
    grow_byte(u, 0xe, lv, k0 + 6)
    grow_byte(u, 0xf, lv, k0 + 7)
    grow_byte(u, 0x10, lv, k0 + 8)
    if lv > r8(u) then grow_byte(u, 0xd, lv, k0 + 5) end
  end
end

-- cs:e2c6: one level gained if the experience allows (martial first).
local function check_level(u, c)
  local c4 = (c or r8(u + 0x29)) * 4
  if next_level(r8(u), 0x818 + c4) then level_up(u, false, c); return true end
  if next_level(r8(u + 1), 0x84c + c4) then level_up(u, true, c); return true end
  return false
end

-- cs:e28d: magic experience of a party member, at most 99999.
local function add_magic_exp(u, v)
  if r8(u + 0x28) ~= 1 or r8(u + 0x3a) & 0x80 ~= 0 then return end
  local a = 0x84c + r8(u + 0x29) * 4
  local e = math.min(dword(a) + v, 99999)
  w16(a, e & 0xffff); w16(a + 2, e >> 16)
end

-- cs:e287: martial experience, the same way.
local function add_martial_exp(u, v)
  if r8(u + 0x28) ~= 1 or r8(u + 0x3a) & 0x80 ~= 0 then return end
  local a = 0x818 + r8(u + 0x29) * 4
  local e = math.min(dword(a) + v, 99999)
  w16(a, e & 0xffff); w16(a + 2, e >> 16)
end
M.check_level, M.add_magic_exp, M.add_martial_exp = check_level, add_magic_exp, add_martial_exp

-- Characters not in the party (the 13 of the party name table ds:0x2614), for the shared
-- experience of those too (G.share_absent).
local CHARS = 13
local function absent_chars()
  local inp, r = {}, {}
  for s = 0, 3 do inp[r8(0x660 + s)] = true end
  for c = 0, CHARS - 1 do if not inp[c] then r[#r + 1] = c end end
  return r
end

-- Shared experience (remaster option, lua/playopts.lua): what unit u did counts as if each
-- other party member (slots 0..3) had done G.exp_share percent of it (경험치 공유), and
-- each character not in the party G.share_absent percent, met or not, into its record and
-- experience (파티 밖 경험치: an option of its own); 0 = off (lua/playopts.lua PERCENTS). exp_at(level) = the
-- experience of the whole deed at a martial (magic = false) or magic level, before the
-- experience multiplier and not rounded: each member gets his share of it at his own level, of
-- the same kind; magic experience not to members of magic level 0 (Douglas and the others
-- who cast nothing). Returns the units that got some.
local function share_exp(u, exp_at, magic)
  local got = {}
  local party, absent = (G.exp_share or 0) / 100, (G.share_absent or 0) / 100
  for slot = 0, 3 do
    if party == 0 then break end
    local o = unit_addr(slot)
    if o ~= u and r8(o + 0x28) == 1 and not (magic and r8(o + 1) == 0) then
      local s = math.floor(exp_at(magic and r8(o + 1) or r8(o)) * party * G.battle().exp_rate)
      if s > 0 then
        if magic then add_magic_exp(o, s) else add_martial_exp(o, s) end
        got[#got + 1] = o
      end
    end
  end
  if absent > 0 then
    for _, c in ipairs(absent_chars()) do
      local rec = 0x6a0 + c * 0x18
      local lv = magic and r8(rec + 1) or r8(rec)
      if not (magic and lv == 0) then
        local s = math.floor(exp_at(lv) * absent * G.battle().exp_rate)
        if s > 0 then
          local a = (magic and 0x84c or 0x818) + c * 4
          local e = math.min(dword(a) + s, 99999)
          w16(a, e & 0xffff); w16(a + 2, e >> 16)
        end
      end
    end
  end
  return got
end
M.share_exp = share_exp

-- Level ups of the characters not in the party (G.share_absent), in their records, shown
-- nowhere (a character not met yet would be named).
function M.level_absent()
  if (G.share_absent or 0) == 0 then return end
  for _, c in ipairs(absent_chars()) do
    local rec = 0x6a0 + c * 0x18
    while check_level(rec, c) do end
  end
end

-- exp_at for experience v worked out at level lv by a formula that divides by
-- (level + 9) ^ power.
function M.exp_scaled(v, lv, power)
  return function(l) return v * ((lv + 9) / (l + 9)) ^ power end
end
-- That power for spell effect ef (the effects below): the healings 2, the cures and back
-- to life 1.
function M.effect_power(ef) return (ef == 0 or ef == 5) and 2 or 1 end

-- ---------------------------------------------------------------------------------------
-- Spell effects outside battle (table ds:0x2CF4, cs:a892): di = target unit, base =
-- caster's magic power x power (items: 40 x power), level = caster's magic level for the
-- experience. Returns the experience; [8818] = sound.

local SPELLS = 0x2d50     -- 9-byte records: +0 flags, +2 effect, +3 count, +4 MP, +5 power, +7 name

local effects = {}
-- cs:a89f: healing
effects[0] = function(t, base, lv)
  if r8(t + 0x13) & 0x80 ~= 0 then return 0 end
  w8(0x8818, 0xb)
  local heal = (base + 9) // 10
  local miss = (r16(t + 2) - r16(t + 6)) & 0xffff
  local exp = (math.min(heal & 0xffff, miss) * 0x183) // ((lv + 9) * (lv + 9))
  local hp = r16(t + 6) + (heal & 0xffff)
  if hp > 0xffff then hp = 0xffff end
  if hp > r16(t + 2) then hp = r16(t + 2) end
  w16(t + 6, hp)
  return exp & 0xffff
end
-- cs:a9be / a9df: poison / paralysis cured
local function cure(bit, k)
  return function(t, base, lv)
    if r8(t + 0x13) & bit == 0 then return 0 end
    w8(0x8818, 0xb)
    w8(t + 0x13, r8(t + 0x13) & ~bit & 0xff)
    return k // (lv + 9)
  end
end
effects[3] = cure(0x20, 0x1a7)
effects[4] = cure(0x40, 0x25d)
-- cs:aa00: full healing
effects[5] = function(t, base, lv)
  if r8(t + 0x13) & 0x80 ~= 0 then return 0 end
  w8(0x8818, 0xb)
  local exp = ((r16(t + 2) - r16(t + 6)) & 0xffff) * 0x183 // ((lv + 9) * (lv + 9))
  w16(t + 6, r16(t + 2))
  return exp & 0xffff
end
-- cs:aa2b: back to life with 1 HP
effects[6] = function(t, base, lv)
  if r8(t + 0x13) & 0x80 == 0 then return 0 end
  w8(0x8818, 0xc)
  w8(t + 0x13, 0)
  w16(t + 6, 1)
  return 0x441 // (lv + 9)
end
-- cs:abec: tent: everyone healed (dc53), then the save screen (cs:bfa2 / c06c), then the
-- night (cs:abf5): closing effect 8 (cs:e4ba) over the field and the menus, the music
-- stopped (int 64h ah=4; its dl 96 / FF is not looked at in this release), 0x1E timer
-- ticks (cs:7c48), effect 29h (cs:ded5 does not wait: ah=0Ah never plays here), the
-- window black on both pages with the status panel (cs:9be7 / 0ea0 / def4), [6114] = 1
-- so that the item menu opens the field again (cs:5bc2), 0x64 timer ticks.
-- The panel shows the healed values only from that redraw on (cs:ac2a def4).
-- The nights at the inns are the same steps in the scene scripts (47 96, 08 1E, 42 29, 6B,
-- 47 FF), where the FF starts the music again; the tent's FF only stops it and leaves the
-- scene silent. Here it starts the music that was playing again, as at the inns.
effects[25] = function()
  G.menus.hold_status(true)
  G.party.heal_all()
  local bg = ui.save_area(0x79c, 0x25, 9)
  G.save.save_screen()
  ui.restore_area(bg)
  ui.clear()
  screen.close(8)
  local had_music = sound.playing()
  sound.stop()
  G.wait_ticks_partial(0x1e)
  sound.effect(0x29)
  if had_music then sound.play() end
  view.fill("draw", 0)
  view.flip()
  view.fill("draw", 0)
  G.menus.hold_status(false)
  G.text.status_panel()
  view.flip()
  screen.mark_all()
  w8(0x6114, 1)
  G.wait_ticks_partial(0x64)
  return 0
end
-- cs:abbb: the world map (item 世界地図)
effects[24] = function()
  require("worldmap").run(G)
  return 0
end
-- effects 18..23: no code (cs:00e1)
for e = 18, 23 do effects[e] = function() return 0 end end

M.SPELL_EFFECTS = effects

-- Whether a healing or curing effect would do anything to unit t (the same tests the
-- effects above make). The original lets such a spell be cast for nothing (MP spent,
-- no experience); here spells and targets it would not help are grey instead.
local HELPS = {
  [0] = function(t) return r8(t + 0x13) & 0x80 == 0 and r16(t + 6) < r16(t + 2) end,
  [3] = function(t) return r8(t + 0x13) & 0x20 ~= 0 end,
  [4] = function(t) return r8(t + 0x13) & 0x40 ~= 0 end,
  [5] = function(t) return r8(t + 0x13) & 0x80 == 0 and r16(t + 6) < r16(t + 2) end,
  [6] = function(t) return r8(t + 0x13) & 0x80 ~= 0 end,
}

local function anyone_helped(e)
  local f = HELPS[e]
  if not f then return true end
  for slot = 0, 3 do
    local u = unit_addr(slot)
    if r8(u + 0x28) ~= 0 and f(u) then return true end
  end
  return false
end

local function apply_effect(e, target, base, lv)
  w8(0x8818, 0xff)
  local f = effects[e]
  if not f then
    G.log_once(string.format("spell effect %d outside battle not ported (cs:%04x)", e, r16(0x2cf4 + 2 * e)))
    return 0
  end
  return f(target, base, lv)
end

-- ---------------------------------------------------------------------------------------
-- Sub-screens (table ds:0x2912)

local actions = {}

-- Main menu, its decided box and the title again (cs:5b9f..5bbf).
local function main_again(title_ptr)
  ui.clear()
  ui.draw_menu(MAIN)
  ui.mark(r16(MAIN), r8(MAIN + 0x11), r8(MAIN + 2))
  title(title_ptr)
end

-- ---------------------------------------------------------------------------------------
-- Magic (cs:58b9)

-- cs:58fb..5953: unit u casts spell sp on unit t: the MP spent, the effect, the
-- experience (the multiplier and sharing options cover spells outside battle as well),
-- then one message per level gained.
local function cast(u, sp, t)
  local e = SPELLS + 9 * sp
  w16(u + 8, r16(u + 8) - r8(e + 4))
  local base = (M.effective(u)[4] * r8(e + 5)) & 0xffff
  local lv = r8(u + 1)
  local exp = apply_effect(r8(e + 2), t, base, lv)
  add_magic_exp(u, math.floor(exp * G.battle().exp_rate))
  local others = share_exp(u, M.exp_scaled(exp, lv, M.effect_power(r8(e + 2))), true)
  table.insert(others, 1, u)
  for _, o in ipairs(others) do
    while check_level(o) do
      w16(0xb1c, r8(o + 1))
      w8(0xb15, r8(o + 0x29))
      M.say_wait(0x184e)
    end
  end
  M.level_absent()
end

-- 자동 회복 (remaster, the last row of a caster's spell list in the magic menu): that
-- member's healing spells cast one after another, as the magic menu would, until no
-- living member is missing HP or the caster cannot pay for one any more. Each cast goes
-- to the living member with the lowest share of HP left; of the caster's healing spells
-- (field use, target chosen) it can pay for, the one that would fill that member with
-- the least MP if cast again and again (full healing: once), then the one that heals more.
local function hurt(t)
  return r8(t + 0x28) ~= 0 and r8(t + 0x13) & 0x80 == 0 and r16(t + 6) < r16(t + 2)
end

local function anyone_hurt()
  for slot = 0, 3 do if hurt(unit_addr(slot)) then return true end end
  return false
end

-- The caster's healing spells: all of them, or (affordable) those it has the MP for.
-- 전투설정 bans (ai_rules_window) are for auto battle only and do not apply here.
local function heal_spells(u, affordable)
  local out = {}
  for k = 1, r8(0x8c1 + 2 * r8(u + 0x29)) do
    local sp = (r8(u + 0x12) + k - 1) & 0xff
    local e = SPELLS + 9 * sp
    local ef = r8(e + 2)
    if (ef == 0 or ef == 5) and r16(e) & 5 == 5 and not (affordable and r16(u + 8) < r8(e + 4)) then
      local base = (M.effective(u)[4] * r8(e + 5)) & 0xffff
      out[#out + 1] = { sp = sp, cost = r8(e + 4),
                        amount = ef == 5 and math.huge or (base + 9) // 10 }
    end
  end
  return out
end

local function auto_heal(u)
  local done, order = {}, {}
  for _ = 1, 999 do
    local target, share
    for slot = 0, 3 do
      local t = unit_addr(slot)
      if hurt(t) then
        local f = r16(t + 6) / math.max(r16(t + 2), 1)
        if not share or f < share then target, share = t, f end
      end
    end
    if not target then break end
    local miss = r16(target + 2) - r16(target + 6)
    local best
    for _, o in ipairs(heal_spells(u, true)) do
      o.need = o.amount == math.huge and o.cost or -(-miss // o.amount) * o.cost
      if not best or o.need < best.need or (o.need == best.need and o.amount > best.amount) then
        best = o
      end
    end
    if not best then break end
    cast(u, best.sp, target)
    if not done[best.sp] then
      done[best.sp] = { sp = best.sp, n = 0, mp = 0 }
      order[#order + 1] = done[best.sp]
    end
    done[best.sp].n = done[best.sp].n + 1
    done[best.sp].mp = done[best.sp].mp + best.cost
  end
  return order
end

-- The menu windows are set aside while it runs: the messages open the dialogue panel, and
-- the panel values printed over the status panel (menus.status_values) would lie on it.
function M.auto_heal(u)
  local windows = ui.swap_list({})
  local order = auto_heal(u)
  local lines = {}
  local name = ui.cstr(r16(0x2614 + 2 * r8(u + 0x29)))
  for _, d in ipairs(order) do
    lines[#lines + 1] = F("%s %s %d번 (MP %d)", name, ui.cstr(r16(SPELLS + 9 * d.sp + 7)), d.n, d.mp)
  end
  if anyone_hurt() then lines[#lines + 1] = K("MP가 모자라 다 회복하지 못했다.") end
  if #order > 0 then sound.effect(0x0b) end
  for i = 1, #lines, 3 do
    G.text.put(table.concat(lines, "\1", i, math.min(i + 2, #lines)))
    G.text.finish()
  end
  ui.swap_list(windows)
  menus.status_values()
end

-- cs:5ad3: rows of the spell list: row 0 the character's own skill (unit +14, never
-- usable here), then the school's spells from unit +12, as many as learned; after them
-- the row 자동 회복 (remaster) when the caster has a healing spell (auto_row).
local auto_row
ui.code[0x5ad3] = function(desc, di)
  local n = r16(0x6112)
  local bx = r8(desc + 0x10)
  for _ = 1, r8(desc + 3) do
    if bx >= n then break end
    if bx == auto_row then
      ui.print_string(di, (r8(0x88a6 + bx) == 1 and "\x17" or "\x1a") .. K("자동 회복"))
      break
    end
    w8(0x189d, r8(0x88a6 + bx) == 1 and 0x17 or 0x1a)
    local sp = bx == 0 and r8(0x6110) or bx - 1 + r8(0x6111)
    w16(0x18a9, r16(SPELLS + 9 * sp + 7))
    w16(0x18ab, r8(SPELLS + 9 * sp + 4))
    di = ui.print(di, 0x189d)
    bx = bx + 1
  end
end

-- cs:5b27
ui.code[0x5b27] = function(desc, al)
  local bx = r8(desc + 0x10) + r8(desc + 0x11)
  if bx < r16(0x6112) and r8(0x88a6 + bx) == 1 then return false, al end
  return true
end

-- cs:5a6b: spell list of unit u (descriptor ds:0x188A). Returns the spell or nil.
local function spell_list(u)
  local count = r8(0x8c1 + 2 * r8(u + 0x29))
  local rows = count + 1
  auto_row = nil
  if #heal_spells(u) > 0 then
    auto_row = rows
    rows = rows + 1
    w8(0x88a6 + auto_row, (#heal_spells(u, true) > 0 and anyone_hurt()) and 1 or 0)
  end
  w16(0x6112, rows)
  w8(0x188e, math.max(rows - 8, 0))
  w8(0x6110, r8(u + 0x14))
  w8(0x6111, r8(u + 0x12))
  w8(0x88a6, 0)
  for k = 1, count do
    local e = SPELLS + 9 * (r8(0x6111) + k - 1)
    local ok = r16(e) & 4 ~= 0 and r16(u + 8) >= r8(e + 4) and anyone_helped(r8(e + 2))
    w8(0x88a6 + k, ok and 1 or 0)
  end
  local row, cancelled = ui.run(0x188a)
  if cancelled then return nil end
  if row == auto_row then return "auto" end
  return (row - 1 + r8(0x6111)) & 0xff
end

actions[0] = function()
  while true do
    local slot, cur = M.pick_member(0x79c, r8(0x184c), true)
    w8(0x184c, cur)
    if not slot then return end
    local u = unit_addr(slot)
    local sp, target
    while true do
      sp = spell_list(u)
      if not sp then break end
      if sp == "auto" then M.auto_heal(u); return end
      local e = SPELLS + 9 * sp
      target = 0
      if r16(e) & 1 == 0 then break end
      local bg = ui.save_area(0x7b9, 0x0c, 4)
      local t, tcur = M.pick_member(0x7b9, r8(0x184d), false, HELPS[r8(e + 2)])
      w8(0x184d, tcur)
      ui.restore_area(bg)
      if t then target = t; break end
    end
    if sp then
      cast(u, sp, unit_addr(target))
      return
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- Items (cs:5b46): list, then look / use / move / throw away (descriptor ds:0x18AD,
-- actions ds:0x2962).

-- cs:5be9: throwing away is refused for items without kind bit 8
ui.code[0x5be9] = function(desc, al)
  if al & 0x20 == 0 then return false, 0 end
  if r8(desc + 0x11) == 3 and r8(0x18da) ~= 0x17 then return true end
  return false, al
end

local item_actions = {}

-- cs:5c06
item_actions[0] = function()
  M.describe(r8(0xb14))
  G.text.finish()
end

-- cs:5c0d
item_actions[1] = function()
  -- scene's item script (header w5)
  if G.header(5) ~= 0 then G.vm.run(G.code, G.header(5), 0x20) end
  local id = r8(0xb14)
  if id == 0 then return end
  local rec = G.items.record(id)
  local kind = r8(rec + 2)
  local sp = r8(rec + 6)
  if sp == 0 then M.say_wait(0x296a) return end
  local e = SPELLS + 9 * sp
  if r16(e) & 4 == 0 then M.say_wait(0x2987) return end
  local target = 0x296a
  if r16(e) & 1 ~= 0 then
    local slot, cur = M.pick_member(0x2d39, r8(0x18e3), false)
    w8(0x18e3, cur)
    if not slot then return end
    target = unit_addr(slot)
  end
  if kind & 2 ~= 0 then G.items.take(id) end
  local lv = target ~= 0x296a and r8(target + 1) or 0
  apply_effect(r8(e + 2), target, (40 * r8(e + 5)) & 0xffff, lv)
end

-- cs:5ca3: moved to the chosen slot, the items between shift by one.
item_actions[2] = function(src)
  local dst = M.item_list(0x79c, src, 0)
  if not dst then return end
  local id, n = r8(0x610 + src), r8(0x630 + src)
  if dst > src then
    for i = src, dst - 1 do w8(0x610 + i, r8(0x611 + i)); w8(0x630 + i, r8(0x631 + i)) end
  else
    for i = src, dst + 1, -1 do w8(0x610 + i, r8(0x60f + i)); w8(0x630 + i, r8(0x62f + i)) end
  end
  w8(0x610 + dst, id); w8(0x630 + dst, n)
end

-- cs:5cf5: the whole slot is thrown away.
item_actions[3] = function(src)
  M.say_wait(0x29a2)
  G.items.remove_slot(src)
end

actions[1] = function()
  while true do
    local slot = M.item_list(0x79c, nil, 0, true)
    if not slot then return end
    local id = r8(0x610 + slot)
    w8(0x18da, 0x17)
    w8(0xb14, id)
    if r8(G.items.record(id) + 2) & 8 == 0 then w8(0x18da, 0x1a) end
    local _, cancelled = ui.run(0x18ad)
    w8(0x6114, 0)
    if not cancelled then
      item_actions[r8(0x18ad + 0x11) & 15](slot)
      if r8(CLOSE) ~= 0 then M.hide_slots(); return end
    end
    main_again(0x181f)
    ui.draw_menu(0x1e3f)
    -- cs:5bc2: after the world map ([6114]) the window is opened again on the field
    if r8(0x6114) ~= 0 then screen.op19_reveal() end
  end
end

-- ---------------------------------------------------------------------------------------
-- Equipment (cs:5d05): status window of one member (left / right change member), the four
-- equipment rows, then the items that fit the chosen row with the values they would give.

local EQ_UNIT = 0x1e19      -- member shown

local function eq_unit()
  return unit_addr(r8(EQ_UNIT))
end

-- cs:e028 / e02d: left window ds:0x21A4 (name and the eight values), `width` text bytes.
local function stats_window(u, off, width)
  w8(0x21a6, width)
  w16(0x21a4, off)
  w16(0x2211, r16(0x2614 + 2 * r8(u + 0x29)))
  store_effective(u, 0x2213)
  ui.draw_info(0x21a4)
  w8(0x21a6, 0x12)
end
M.stats_window = stats_window

-- cs:9fb2: right window ds:0x1D84: equipment names, experience to the next levels, guild
-- titles; class icon and the armour icons in front of the rows.
ui.code[0x9fb2] = function()
  local u = eq_unit()
  local c = r8(u + 0x29)
  w16(0x1dd2, 0x880 + 4 * c)
  local _, m = next_level(r8(u), 0x818 + 4 * c)
  w16(0x1de4, m)
  local _, g = next_level(r8(u + 1), 0x84c + 4 * c)
  w16(0x1e02, g)
  w16(0x1de6, r16(0x3c52 + 2 * ((r8(0x8c0 + 2 * c) - 1) & 0xff)))
  w16(0x1de8, 0x1e01)
  local count = r8(0x8c1 + 2 * c)
  if count ~= 0 then
    w16(0x1de8, 0x1dea)
    -- cs:e241: school of the unit's first spell (table ds:0x3E34)
    local school = 0
    repeat school = school + 1 until r8(u + 0x12) < r8(0x3e34 + school)
    school = school - 1
    w16(0x1e04, r16(r16(0x3e1c + 2 * school) + 2 * ((count - 1) & 0xff)))
  end
  ui.draw_info(0x1d84)
  ui.tile(0x300 | r8(0x3be5 + c), 0xd50)
  for k = 0, 2 do ui.tile(0x3f6 + k, 0x1390 + k * 0x640) end
end

-- cs:a02f: left / right: previous / next member
ui.code[0xa02f] = function(desc, al)
  repeat
    local k = r8(EQ_UNIT)
    if al & 4 ~= 0 then k = (k - 1) & 0xff; if k >= 0x80 then k = 3 end
    else k = k + 1; if k == 4 then k = 0 end end
    w8(EQ_UNIT, k)
  until r8(eq_unit() + 0x28) ~= 0
  stats_window(eq_unit(), 0x79c, 0x0d)
  return true
end

-- cs:9f74: returns the equipment row or nil.
local function equip_rows()
  if r8(eq_unit() + 0x28) == 0 then w8(EQ_UNIT, 0) end
  stats_window(eq_unit(), 0x79c, 0x0d)
  ui.code[0x9fb2]()
  local row, cancelled = ui.loop(0x1e06)
  if cancelled then return nil end
  return row
end

-- cs:a269: item id put on unit u (id 0: row `row` emptied). Returns the item taken off
-- and a second one (two-handed weapon <-> shield).
local function put_on(u, id, row)
  local eq = 0x880 + 4 * r8(u + 0x29)
  if id == 0 then
    local old = r8(eq + row)
    w8(eq + row, 0)
    return old, 0
  end
  local rec = G.items.record(id)
  local kind, cls = r8(rec + 2), r8(rec + 3)
  local other = 0
  if cls & 0x80 ~= 0 then other = r8(eq + 2); w8(eq + 2, 0) end
  local slot
  if kind & 0x80 ~= 0 then slot = 0
  elseif kind & 0x40 ~= 0 then slot = 1
  elseif kind & 0x20 ~= 0 then
    slot = 2
    local w = r8(eq)
    if w ~= 0 and r8(G.items.record(w) + 3) & 0x80 ~= 0 then other = w; w8(eq, 0) end
  else slot = 3 end
  local old = r8(eq + slot)
  w8(eq + slot, id)
  return old, other
end
M.put_on = put_on

-- cs:a1c4: 0 = can be put on, 1 = fits but the item taken off has no room, 2 = does not
-- fit this row or this character (row kinds ds:0x2C72, character classes ds:0x2C76).
local function fits(u, id, row)
  local rec = G.items.record(id)
  local kind, cls = r8(rec + 2), r8(rec + 3)
  if r8(0x2c72 + row) & kind == 0 then return 2 end
  local c = r8(u + 0x29)
  if r8(0x2c76 + c) & cls == 0 then return 2 end
  local eq = 0x880 + 4 * c
  local items = G.items
  -- room for `old` once `id` has left the inventory
  local function room(old)
    if items.room_for(old) then return 0 end
    local i = items.find(id)
    if not i or r8(0x630 + i) > 1 then return 1 end
    return 0
  end
  local function normal()
    local old = r8(eq + row)
    if old == 0 then return 0 end
    return room(old)
  end
  if row == 2 then
    local w = r8(eq)
    if w ~= 0 and r8(G.items.record(w) + 3) & 0x80 ~= 0 then return room(w) end
    return normal()
  end
  if cls & 0x80 == 0 then return normal() end
  -- two-handed weapon: the shield comes off too
  local sh = r8(eq + 2)
  if sh == 0 then return normal() end
  if r8(eq) == 0 then return room(sh) end
  if not items.give(sh) then return 1 end
  local res
  if items.room_for(r8(eq)) then res = 0
  else
    local i = items.find(id)
    res = (not i or r8(0x630 + i) > 1) and 1 or 0
  end
  items.take(sh)
  return res
end
M.fits = fits

local EQ_LIST = 0x93b6     -- ids (0xFF = take off), grey flags at +0x21

-- cs:a158
ui.code[0xa158] = function(desc, di)
  local bx = r8(desc + 0x10)
  for _ = 1, r8(desc + 3) do
    if r8(EQ_LIST + bx) == 0 then break end
    w16(0x1e39, bx)
    w8(0x1e2d, r8(EQ_LIST + 0x21 + bx) ~= 0 and 0x1a or 0x17)
    di = ui.print(di, 0x1e2d)
    bx = bx + 1
  end
end

-- cs:a18d
ui.code[0xa18d] = function(desc, al)
  local bx = r8(desc + 0x10) + r8(desc + 0x11)
  if r8(EQ_LIST + 0x21 + bx) ~= 0 then return true end
  return false, al
end

local eq_row = 0

-- cs:a1a6 / e054: the values with the item under the cursor (comparison column ds:0x2223
-- at 0x1389: same 0x17, higher 0x16, lower 0x11; colour bytes found by table ds:0x3BF2).
ui.code[0xa1a6] = function(desc)
  local u = r16(0x8814)
  local id = r8(EQ_LIST + r8(desc + 0x10) + r8(desc + 0x11))
  if id == 0xff then id = 0 end
  stats_window(u, 0x79c, 0x12)
  local eq = 0x880 + 4 * r8(u + 0x29)
  local saved = mem.read(eq, 4)
  put_on(u, id, eq_row)
  store_effective(u, 0x226b)
  for i = 0, 7 do
    local new, cur = r16(0x226b + 2 * i), r16(0x2213 + 2 * i)
    w8(r16(0x3bf2 + 2 * i), new == cur and 0x17 or new > cur and 0x16 or 0x11)
  end
  ui.print(0x1389, 0x2223)
  mem.write(eq, saved)
end

-- cs:a075: item for row `row` of unit u.
local function choose_item(u, row)
  w16(0x8814, u)
  eq_row = row
  local c = r8(u + 0x29)
  local eq = 0x880 + 4 * c
  w8(EQ_LIST, 0xff)
  w8(EQ_LIST + 0x21, 1)
  local cur = r8(eq + row)
  if cur ~= 0 and G.items.room_for(cur) then w8(EQ_LIST + 0x21, 0) end
  local n = 1
  for i = 0, 31 do
    local id = r8(0x610 + i)
    if id == 0 then break end
    if id ~= cur then
      local f = fits(u, id, row)
      if f ~= 2 then
        w8(EQ_LIST + 0x21 + n, f)
        w8(EQ_LIST + n, id)
        n = n + 1
      end
    end
  end
  w8(EQ_LIST + n, 0)
  local d = 0x1e1a
  w8(d + 3, math.min(n, 8))
  w8(d + 4, math.max(n - 8, 0))
  w8(d + 0x10, 0); w8(d + 0x11, 0)
  ui.code[0xa1a6](d)
  ui.draw_menu(d)
  local k, cancelled = ui.loop(d)
  if cancelled then return end
  if k == 0 then
    local old = r8(eq + row)
    w8(eq + row, 0)
    G.items.give(old)
  else
    local id = r8(EQ_LIST + k)
    local old, other = put_on(u, id, row)
    G.items.take(id)
    G.items.give(old)
    G.items.give(other)
  end
end

actions[2] = function()
  local bg = ui.save_area(0x79c, 0x2e, 9)
  while true do
    local row = equip_rows()
    if not row then break end
    ui.restore_area(bg)
    choose_item(eq_unit(), row)
    ui.restore_area(bg)
  end
  ui.restore_area(bg)
end

-- ---------------------------------------------------------------------------------------
-- Formation (cs:5d3a): the four places of ds:0x664 (byte per unit slot = its place) shown
-- as a diamond of field sprites; pick a member, then the place to swap with.

local PLACE_OFF = 0x29bc     -- VRAM offset of each place's sprite (words)
local PICKED = 0x6115        -- place picked first, 0x80 = none
local PLACE_CUR = 0x18e4     -- cursor place

-- Global sprite tile (slot << 4 | k) -> { resource, tile } through the scene's sprite list
-- (cs:7de2: record offset at record +0x2E + entrance * 14, or * 12 when header word 1 is
-- set; entries bank, slot count, resource; resources 0..3 = party member of that unit slot,
-- field sprite ds:0x25FA + 2 * character).
local function scene_tile(tile)
  local slot, k = tile >> 4, tile & 15
  local b = G.code.b
  local step = G.header(1) ~= 0 and 12 or 14
  local o = 0x2e + r8(0x19) * step
  local p = b[o] | b[o + 1] << 8
  while b[p] and b[p] ~= 0xff do
    local bank, count, rid = b[p], b[p + 1], b[p + 2] | b[p + 3] << 8
    p = p + 4
    if rid <= 3 then
      local c = r8(0x660 + rid)
      rid = c < 0x80 and r16(0x25fa + 2 * c) or nil
    end
    if rid and slot >= bank and slot < bank + count then
      return { rid, (slot - bank) * 16 + k }
    end
  end
  return nil
end

-- Slots of the formation screen: unit slot i's field sprite in 4 slots from bank
-- ds:0x29B8[i] (cs:5d4a), over the scene's sprites.
local function sprite_tile(tile)
  local slot = tile >> 4
  for i = 0, 3 do
    local u = unit_addr(i)
    local bank = r8(0x29b8 + i)
    if r8(u + 0x28) ~= 0 and slot >= bank and slot < bank + 4 then
      return { r16(0x25fa + 2 * r8(u + 0x29)), (slot - bank) * 16 + (tile & 15) }
    end
  end
  return scene_tile(tile)
end

local function unit_at_place(place)
  for i = 0, 3 do if r8(0x664 + i) == place then return i end end
  return 4
end

-- cs:5e6f: window, sprites (3 rows of 2 tiles, frame 0x0C, the picked one walking with
-- frame `walk`) over the shadow tiles 0x3E / 0x3F, cursor brackets ds:0x29C4.. at the
-- cursor place unless blinked off.
local function draw_formation(walk, hidden)
  ui.frame(0x79c, 0x0e, 0x16)
  for place = 3, 0, -1 do
    local i = unit_at_place(place)
    local di = r16(PLACE_OFF + 2 * place)
    local u = unit_addr(i)
    if i < 4 and r8(u + 0x28) ~= 0 then
      local sh1, sh2 = sprite_tile(0x3e), sprite_tile(0x3f)
      if sh1 then ui.tile(sh1, di + 0xa00) end
      if sh2 then ui.tile(sh2, di + 0xa02) end
      local rid = r16(0x25fa + 2 * r8(u + 0x29))
      local frame = place == r8(PICKED) and walk or 0x0c
      for row = 0, 2 do
        for col = 0, 1 do
          ui.tile({ rid, frame + row * 16 + col }, di + row * 0x500 + col * 2)
        end
      end
    end
    if place == r8(PLACE_CUR) and not hidden then
      ui.print(di, 0x29c4)
      ui.print(di + 0x500, 0x29ca)
      ui.print(di + 0xa00, 0x29d0)
    end
  end
end

-- Timers of the original (ds:0x1BE5 walk 10 ticks, ds:0x1BE6 blink 20 ticks) in frames
-- of 5 ticks.
actions[3] = function()
  w8(PICKED, 0x80)
  local walk, hidden = 0x0c, false
  local blink, step
  local function redraw()
    blink = 4
    draw_formation(walk, hidden)
  end
  redraw()
  step = 2
  while true do
    G.wait_frame()
    local al = ui.key()
    if al ~= 0 then
      hidden = false
      -- direction -> place: down 0, up 2, left 1, right 3 (sounds int 64h ah=5 not played)
      if al & 2 ~= 0 then w8(PLACE_CUR, 0); redraw()
      elseif al & 4 ~= 0 then w8(PLACE_CUR, 1); redraw()
      elseif al & 8 ~= 0 then w8(PLACE_CUR, 3); redraw()
      elseif al & 1 ~= 0 then w8(PLACE_CUR, 2); redraw()
      elseif al & 0x20 ~= 0 then
        local place = r8(PLACE_CUR)
        local i = unit_at_place(place)
        if r8(PICKED) & 0x80 ~= 0 then
          if i < 4 and r8(unit_addr(i) + 0x28) ~= 0 then
            w8(PICKED, place)
            walk = 0x0c
            step = 2
          end
        else
          local j = unit_at_place(r8(PICKED))
          w8(0x664 + i, r8(PICKED))
          if j < 4 then w8(0x664 + j, place) end
          w8(PICKED, 0x80)
        end
        redraw()
      elseif al & 0x40 ~= 0 then
        return
      end
    else
      blink = blink - 1
      step = step - 1
      if r8(PICKED) & 0x80 == 0 and step <= 0 then
        walk = walk ~ 2
        if blink > 0 then draw_formation(walk, hidden) end
        step = 2
      end
      if blink <= 0 then hidden = not hidden; redraw() end
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- Battle settings (cs:5f2d): rows "전체" and the members (descriptor ds:0x18E5), then the
-- five tactics (ds:0x18F8, names ds:0x28D0). Tactic per character at ds:0x9A0 + c; unit
-- +3C high nibble = flag of ds:0x290C[tactic] (cs:582f).

-- cs:5fa6
ui.code[0x5fa6] = function(desc, di)
  w16(0x1911, 0x28cb)
  di = ui.print(di, 0x190c)
  for slot = 0, 3 do
    local u = unit_addr(slot)
    if r8(u + 0x28) ~= 0 then
      w16(0x1911, r16(0x2614 + 2 * r8(u + 0x29)))
      di = ui.print(di, 0x190c)
    end
  end
end

-- cs:580b: tactics used by anyone (bits ds:0x2907)
local function tactics_in_use()
  local m = 0
  for slot = 0, 3 do
    local u = unit_addr(slot)
    if r8(u + 0x28) ~= 0 then m = m | r8(0x2907 + r8(0x9a0 + r8(u + 0x29))) end
  end
  return m
end

-- Remaster rows after the five tactics: 마법분산 / 마법집중, how a member on AI aims an
-- attack spell (G.magic_focus by character, lua/playopts.lua; lua/battle.lua
-- split_targets): 분산 = the original's, each opponent in range once; 집중 = one of them
-- designated as many times as the player may. By character as the tactic is. The
-- window ds:0x18F8 is made 7 rows high (+3) when the settings open.
local FOCUS_ROWS = { [0] = "마법분산", "마법집중" }
local FOCUS_TEXT = 0xff00            -- the row's name in CP949 for the format of ds:0x190B

-- focus settings in use: bit 0 분산, bit 1 집중 (of the row's member, or anyone for "전체")
local function focus_in_use(sel)
  local m = 0
  for slot = 0, 3 do
    local u = unit_addr(slot)
    if r8(u + 0x28) ~= 0 and (sel == 0 or row_to_slot(sel - 1) == slot) then
      m = m | (G.magic_focus[r8(u + 0x29)] and 2 or 1)
    end
  end
  return m
end

-- cs:5fec: the member's tactic (or all used ones for "전체") white, the others grey.
ui.code[0x5fec] = function(desc, di)
  local sel = r8(0x1913)
  local mask = 0x7f
  if sel < 0x80 then
    if sel == 0 then mask = tactics_in_use()
    else
      local u = unit_addr(row_to_slot(sel - 1))
      mask = 1 << r8(0x9a0 + r8(u + 0x29))
    end
    mask = mask | focus_in_use(sel) << 5
  end
  for k = 0, 6 do
    w8(0x190b, mask & 1 ~= 0 and 0x17 or 0x1a)
    mask = mask >> 1
    if k < 5 then w16(0x1911, r16(0x28d0 + 2 * k))
    else
      mem.write(FOCUS_TEXT, K(FOCUS_ROWS[k - 5]) .. "\0")
      w16(0x1911, FOCUS_TEXT)
    end
    di = ui.print(di, 0x190b)
  end
end

-- cs:5fdd
ui.code[0x5fdd] = function(desc)
  w8(0x1913, r8(desc + 0x11))
  ui.draw_menu(0x18f8)
end

-- cs:582f
local function set_tactic(u, t)
  w8(0x9a0 + r8(u + 0x29), t)
  w8(u + 0x3c, (r8(u + 0x3c) & 0x0f) | r8(0x290c + t))
end

local function set_focus(u, on)
  G.magic_focus[r8(u + 0x29)] = on or nil
end

-- Rules of a member on AI (remaster): when a member (not "전체") is set to a tactic on AI
-- (flag 80 of ds:0x290C), a window over the member list: 모두 허용 / 모두 금지, then the
-- member's spells and its own art when the AI can use it (playopts AI_OPTIONAL), each
-- 허용, 자주 (score x 2) or 금지 on AI (decide: 허용 -> 자주 -> 금지 -> 허용; 리스토어 and the
-- arts start 금지, playopts ai_spell_state), then the AI bytes
-- that make the monster book's rules (lua/monbook.lua), each 기본 (the member's own, its
-- meaning in brackets) or one of the steps below, decide for the next. Flight (+18) is
-- not offered. Kept in G.ai_rules (lua/playopts.lua), used by lua/battle.lua.
local AI_LIST, AI_DRAW = 0xfa00, 0xfffa              -- descriptor (put back after), draw id
local AI_RULE_ROWS = {
  { off = 0x1a, label = "약한 적 노리기",
    steps = { { 0, "안 가림" }, { 1, "조금" }, { 2, "노림" }, { 4, "집요하게" } } },
  { off = 0x19, label = "제자리 지키기", steps = { { 0, "안 함" }, { 1, "조금" }, { 3, "강하게" } } },
  { off = 0x1d, label = "동료 곁에 모이기",
    steps = { { 0, "안 함" }, { 1, "1칸 안" }, { 2, "2칸 안" }, { 3, "3칸 안" } } },
  { off = 0x1c, label = "마법 쓰는 빈도",
    steps = { { 0, "안 씀" }, { 2, "25%" }, { 4, "50%" }, { 6, "75%" }, { 8, "늘" } } },
  { off = 0x1b, label = "움직임 변덕", steps = { { 0, "없음" }, { 1, "약간" }, { 2, "조금" }, { 4, "큼" } } },
}
local AI_LABEL_W, AI_VALUE_W, AI_ROWS = 16, 13, 11
local ai_view                                        -- { rows = {...} } while the window is open

local function step_text(rule, v)
  local t = rule.steps[1][2]
  for _, st in ipairs(rule.steps) do if v >= st[1] then t = st[2] end end
  return t
end

local AI_STATE_COLOUR = { on = 0x17, often = 0x16, ban = 0x12 }
local AI_STATE_NEXT = { on = "often", often = "ban", ban = "on" }

-- The spells of the window: the school as far as learned, then the own art (+14) if the
-- AI can be let use it.
local function ai_spells(u)
  local c = r8(u + 0x29)
  local t = {}
  for k = 1, r8(0x8c1 + 2 * c) do t[#t + 1] = (r8(u + 0x12) + k - 1) & 0xff end
  if G.playopts.AI_OPTIONAL[r8(u + 0x14)] then t[#t + 1] = r8(u + 0x14) end
  return t
end

local function ai_rows(u)
  local c = r8(u + 0x29)
  local r = G.ai_rules[c] or { ban = {} }
  local function line(label, v, col)            -- v: CP949
    local l = K(label)
    return "\x17" .. l .. (" "):rep(math.max(1, AI_LABEL_W - #l)) .. string.char(col)
      .. (" "):rep(math.max(0, AI_VALUE_W - #v)) .. v
  end
  local rows = {
    { kind = "all", on = true, text = "\x17" .. K("모두 허용") },
    { kind = "all", on = false, text = "\x17" .. K("모두 금지") },
  }
  for _, sp in ipairs(ai_spells(u)) do
    local name = ui.cstr(r16(SPELLS + 9 * sp + 7))
    local state = G.playopts.ai_spell_state(r, sp)
    local v = state == "often" and K("자주") or state == "ban" and K("금지") or K("허용")
    rows[#rows + 1] = { kind = "spell", sp = sp,
      text = "\x17" .. name .. (" "):rep(math.max(1, AI_LABEL_W - #name)) .. string.char(AI_STATE_COLOUR[state])
        .. (" "):rep(math.max(0, AI_VALUE_W - #v)) .. v }
  end
  for _, rule in ipairs(AI_RULE_ROWS) do
    local v = r[rule.off]
    local value = v and K(step_text(rule, v)) or F("기본(%s)", K(step_text(rule, r8(u + rule.off))))
    rows[#rows + 1] = { kind = "rule", rule = rule, text = line(rule.label, value, v and 0x16 or 0x17) }
  end
  return rows
end

ui.code[AI_DRAW] = function(desc, di)
  local t = {}
  local first = r8(desc + 0x10)
  for i = 1, r8(desc + 3) do
    local row = ai_view.rows[first + i]
    t[i] = row and row.text or ""
  end
  ui.print_string(di, table.concat(t, "\1"))
end

local function ai_pick(u, row)
  local c = r8(u + 0x29)
  local r = G.ai_rules[c] or { ban = {} }
  local P = G.playopts
  if row.kind == "all" then
    for _, sp in ipairs(ai_spells(u)) do P.set_ai_spell_state(r, sp, row.on and "on" or "ban") end
  elseif row.kind == "spell" then
    P.set_ai_spell_state(r, row.sp, AI_STATE_NEXT[P.ai_spell_state(r, row.sp)])
  else
    local rule, v = row.rule, r[row.rule.off]
    local nxt
    if v == nil then nxt = rule.steps[1][1]
    else
      for i, st in ipairs(rule.steps) do
        if st[1] == v then nxt = rule.steps[i + 1] and rule.steps[i + 1][1] end
      end
    end
    r[rule.off] = nxt
  end
  G.ai_rules[c] = not P.ai_rules_empty(r) and r or nil
end

local function ai_rules_window(u)
  local saved = mem.read(AI_LIST, 0x20)
  ai_view = { rows = ai_rows(u) }
  local n = #ai_view.rows
  local rows = math.min(n, AI_ROWS)
  local off, width = r16(0x18e5), AI_LABEL_W + AI_VALUE_W + 2   -- over the member list
  -- keys: up / down / decide / cancel
  mem.write(AI_LIST, string.pack("<I2BBBBI2I2I2I2I2BBB", off, width, rows, n - rows, 0x63,
    AI_DRAW, 0, 0, 0, 0, 0, 0, 0) .. "\0")
  local under = ui.save_area(off, width, rows)
  ui.draw_menu(AI_LIST)
  while true do
    local k, cancelled = ui.loop(AI_LIST)
    if cancelled then break end
    ai_pick(u, ai_view.rows[k + 1])
    ai_view.rows = ai_rows(u)
    ui.draw_menu(AI_LIST)
  end
  ui.restore_area(under)
  mem.write(AI_LIST, saved)
  ai_view = nil
end

actions[4] = function()
  w8(0x18f8 + 3, 7)
  w8(0x18e8, party_count() + 1)
  ui.draw_menu(0x18e5)
  ui.call(0x18e5, 0x0a)
  while true do
    local row, cancelled = ui.loop(0x18e5)
    if cancelled then return end
    w8(0x1913, 0xff)
    local t, c2 = ui.run(0x18f8)
    if not c2 then
      local set = set_tactic
      local on_ai = t < 5 and r8(0x290c + t) & 0x80 ~= 0
      if t >= 5 then set, t = set_focus, t == 6 end
      if row > 0 then
        set(unit_addr(row_to_slot(row - 1)), t)
        if on_ai then ai_rules_window(unit_addr(row_to_slot(row - 1))) end
      else
        for slot = 0, 3 do
          local u = unit_addr(slot)
          if r8(u + 0x28) ~= 0 then set(u, t) end
        end
      end
    end
    ui.draw_menu(0x18e5)
    ui.call(0x18e5, 0x0a)
  end
end

M.battle_settings = actions[4]

-- ---------------------------------------------------------------------------------------
-- Others (cs:6042): load, delete, system, quit (descriptor ds:0x1914, handlers ds:0x29D6,
-- titles ds:0x1933).

-- cs:60bd: values of the system menu ds:0x195F (options word ds:0x14: bit 0 auto move,
-- bit 1 BGM, bits 2 / 3 battle animation off / normal / fast; ds:0x1A message speed).
local function system_values()
  local o = r16(0x14)
  w16(0x19c6, o & 1 ~= 0 and 0x29e6 or 0x29e9)
  w16(0x19c8, o & 2 ~= 0 and 0x29e6 or 0x29e9)
  local anim = 0x29e9
  if o & 4 ~= 0 then anim = o & 8 ~= 0 and 0x29ed or 0x29f2 end
  w16(0x19ca, anim)
  w16(0x19cc, 0x29ed + 5 * r8(0x1a))
end

local system_handlers = {
  -- cs:6101: toggle bit (cursor) of ds:0x14 (cs:6113), then the music of ds:0x10 again
  -- (cs:de3e = de43 + de69): turning BGM off stops it, turning it on starts it.
  [0] = function()
    w16(0x14, r16(0x14) ~ 1)
    sound.bgm(r16(0x10))
  end,
  [1] = function()
    w16(0x14, r16(0x14) ~ 2)
    sound.bgm(r16(0x10))
  end,
  -- cs:6120: battle animation off -> normal -> fast -> off
  [2] = function()
    local o = r16(0x14)
    if o & 4 ~= 0 then
      o = o ~ 8
      if o & 8 == 0 then o = o ~ 4 end
    else
      o = o ~ 4
    end
    w16(0x14, o)
  end,
  -- cs:613b: message speed 0..2
  [3] = function()
    local v = r8(0x1a) + 1
    if v > 2 then v = 0 end
    w8(0x1a, v)
  end,
}

-- cs:d0f2 / d0f4: yes / no window ds:0x1FA8 at `off`, cursor `cursor`; cancel = no.
local function yes_no(off, cursor)
  local saved = r16(0x1fa8)
  w16(0x1fa8, off)
  w8(0x1fb9, cursor)
  local row, cancelled = ui.run(0x1fa8)
  w16(0x1fa8, saved)
  return not cancelled and row & 1 == 0
end

local others = {}

-- cs:606a / 6070: save files (cs:bfa2 page list, c0e0 load, c10a delete)
others[0] = function() G.save.load_screen() end
others[1] = function() G.save.delete_screen(yes_no) end

-- System menu: a copy of ds:0x195F.
-- SYSTEM_X shares 0xf800 with the key page's descriptor, which puts it back when it closes.
local SYSTEM, SYSTEM_X = 0x195f, 0xf800
local function system_text(a) return ui.cstr(a + 0x13) end   -- the original rows, in the language
-- The original's rows (AUTO이동, BGM, 전투애니메이션, 메시지) split; 전투애니메이션 (the
-- third) is shown in 그 외 → 그래픽 instead (anim_row below).
local function system_rows()
  local rows = {}
  for r in (system_text(SYSTEM) .. "\1"):gmatch("(.-)\1") do rows[#rows + 1] = r end
  return rows
end
-- Remaster rows after it: the party leader drawn for the
-- hero (lua/leader.lua: party slot 0 = off, then the members in slot order, written to
-- lantern.ini as leader=), 지명 표시 (game.lua place_sign), 전위문 자동 열기 (lua/gatekey.lua),
-- 메뉴 커서 순환 (ui.menu_wrap, the start menu's settings row, lua/settings.lua),
-- Language (lua/ja.lua: Korean or Japanese, written to lantern.ini as lang=; the row's text
-- is an argument, 32 bytes at SYSTEM_V, so the row's text can be long),
-- play options kept with the save (lua/playopts.lua), 키 설정, the key page
-- (lua/keypage.lua), and 디버그 (G.debug_mode,
-- written to lantern.ini as debug=: the main menu's 디버그 row and the check tools' keys).
-- Value strings at SYSTEM_V.
local SYSTEM_V, SYSTEM_V_END = 0xfe80, 0xfef0          -- GFX_WORD after them
local SYSTEM_END = 0xfa00                            -- DEBUG_X / AI_LIST, the next descriptors
local RATES = { 0.5, 1, 2, 4, 8 }
local function rate_text(v) return v == 0.5 and K("0.5배") or F("%d배", v) end   -- CP949
local function next_rate(v)
  for i, r in ipairs(RATES) do if r == v then return RATES[i % #RATES + 1] end end
  return 1
end
local function system_menu()
  local b = G.battle()
  local orig = system_rows()
  local text = "%s"                                  -- Language: the whole row at SYSTEM_V + 80
    .. "\1" .. table.concat(orig, "\1", 1, 2) .. "\1" .. orig[4] .. "\1" .. K("리더             %s")
    .. "\1" .. K("지명 표시        %s")
    .. "\1" .. K("전위문 자동 열기 %s")
    .. "\1" .. K("메뉴 커서 순환   %s")
    .. "\1" .. K("키 설정")
    .. "\1" .. K("디버그           %s")
  local vals = {
    G.party_name(G.leader.char):sub(1, 15),          -- name of ds:0x2614, CP949
    K(G.place_names and "켬" or "끔"),
    K(G.gate_key and "켬" or "끔"),
    "Language         " .. require("lang").name(),   -- the language's name in itself (not K)
    K(ui.menu_wrap and "켬" or "끔"),
    K(G.debug_mode and "켬" or "끔"),
  }
  local at = {}
  local a = SYSTEM_V
  for i, v in ipairs(vals) do
    at[i] = a
    mem.write(a, v .. "\0")
    a = a + (i == 4 and 32 or 16)
  end
  assert(a <= SYSTEM_V_END, "system menu values too long")
  local args = string.pack("<I2", at[4]) .. mem.read(0x19c6, 4) .. mem.read(0x19cc, 2)
  for i = 1, 3 do args = args .. string.pack("<I2", at[i]) end
  args = args .. string.pack("<I2I2", at[5], at[6])
  local cursor = r8(SYSTEM_X + 0x11)
  mem.write(SYSTEM_X, mem.read(SYSTEM, 0x13) .. text .. "\0" .. args)
  assert(SYSTEM_X + 0x13 + #text + 1 + #args <= SYSTEM_END, "system menu text too long")
  w8(SYSTEM_X + 3, 10)
  w8(SYSTEM_X + 0x11, cursor)
  local top = r16(SYSTEM) // 80                     -- moved up to stay above y 264, as list_menu
  local lift = math.max(0, math.min(top + 12 * 20 + 32 - 264, top - 8))
  w16(SYSTEM_X, r16(SYSTEM) - lift * 80)
  return SYSTEM_X
end

-- cs:6076
-- Tooltips of the menu rows (lua/menutips.lua), by row; the system menu's first four are the
-- original's: AUTO이동 (ds:0x14 bit 0: the hero's side step around what blocks him,
-- field.lua cs:bc08), BGM (bit 1), 전투애니메이션 (bits 2 / 3, battle.lua anim_frames),
-- 메시지 (ds:0x1A, text.lua char_delay).
local tips = require("menutips")
local SYSTEM_TIPS = {
  "글을 한국어와 일본어 사이에서 바꿉니다. 일본어는 일본어 팩(ja 폴더)이 있을 때만 됩니다. Switches the text between Korean and Japanese.",
  "켜면 걷는 방향이 막혔을 때 옆으로 비켜 서며 장애물을 돌아 계속 걷습니다. 끄면 막힌 자리에서 멈춥니다.",
  "배경 음악을 켜고 끕니다.",
  "대사 글자가 한 글자씩 나오는 속도를 정합니다. 가장 빠른 설정이면 한 번에 나옵니다.",
  "필드에서 주인공 대신 고른 파티원의 모습으로 걷습니다. 걷는 방식과 이벤트는 그대로입니다.",
  "마을·길·동굴 같은 다른 지명의 장소로 들어설 때 그 지명을 잠깐 보여 줍니다. 원작은 일부 장소에서만 보여 줍니다.",
  "전위문의 잠긴 문 앞에서 문 쪽으로 걸으면, 열쇠가 있을 때 아이템 메뉴를 열지 않아도 열쇠를 씁니다.",
  "켜면 메뉴의 맨 아래에서 아래로 누를 때 맨 위로, 맨 위에서 위로 누를 때 맨 아래로 커서가 넘어갑니다.",
  "미니맵, 도감, 워프 같은 단축키를 원하는 키로 바꿉니다.",
  "켜면 메인 메뉴에 디버그 항목이 생기고, 좌표 이동이나 타일 조사 같은 확인 도구와 그 키를 쓸 수 있습니다." }
local CONV_TIPS = {
  "10000 로제를 받습니다.",
  "파티원 전원의 MP를 최대로 채웁니다.",
  "장소 목록에서 골라 그곳으로 바로 이동합니다.",
  "여관에서 자거나 텐트를 사용하지 않아도 메뉴에서 언제든 저장할 수 있습니다.",
  "전투와 마법으로 얻는 경험치에 이 배율을 곱합니다.",
  "파티원이 경험치를 얻을 때마다 다른 파티원도 고른 비율(1·5·10·15·20%)만큼 받습니다. 받는 양은 각자 자기 레벨로 다시 계산합니다.",
  "파티원이 경험치를 얻을 때 파티에 없는 동료 전원도 고른 비율(1·5·10·15·20%)만큼 자기 레벨로 계산해 받습니다.",
  "소환한 정령이 입힌 피해만큼 소환한 사람이 마법 경험치를 받습니다. 원작은 정령 피해로 경험치를 주지 않습니다.",
  "전투에서 얻는 피스카에 이 배율을 곱합니다.",
  "끄면 무작위 전투가 일어나지 않습니다. 이벤트 전투와 보스 전투는 그대로입니다.",
  "적의 레벨이 파티원 가운데 가장 낮은 레벨보다 10 이상 낮은 무작위 전투는 싸우지 않고 바로 이깁니다. 경험치와 피스카는 싸운 것처럼 받습니다.",
  "전투에서 같은 편이 길을 막지 않아, 아군이 서 있는 칸을 지나쳐 움직일 수 있습니다. 원작은 막힙니다.",
  "받은 알선소 의뢰에서 다음에 가야 할 곳을 미니맵과 전체 지도에 표시합니다.",
  "메인 이야기에서 다음에 가야 할 곳을 미니맵과 전체 지도에 표시합니다.",
  "이야기 진행을 위해 해야 할 일을 미니맵 아래와 전체 지도에 한 줄로 보여 줍니다.",
  "용어 사전에 아직 없는 대사 가운데 말을 걸거나 조사해야 들을 수 있는 대사를, 지금 들을 수 있는 곳에 초록 !로 미니맵과 전체 지도, 세계지도에 표시합니다.",
  "동굴 앞 낭떠러지에서 끊어져 있는 다리 세 곳이 처음부터 이어져 있습니다.",
  "여관 메뉴에서 짐을 맡기고 찾을 수 있습니다. 모든 여관이 보관함 하나를 같이 쓰고, 중요한 물건은 맡길 수 없습니다.",
  "무기점 물건 목록에서 커서가 놓인 물건이 파티원마다 능력치를 어떻게 바꾸는지 보여 줍니다.",
  "무기점에서 장비를 산 뒤 바로 입을지 묻습니다. 입을 수 있는 파티원이 있을 때만 묻습니다." }
local DEBUG_TIPS = {
  "좌표를 입력해 지금 장면 안의 그 자리로 이동합니다.",
  "화면에 지금 장면 번호와 좌표를 한 줄로 보여 줍니다. 세이브에 함께 저장됩니다.",
  "지금 자리에서 갈 수 없는 칸을 붉게, 높이가 다른 칸 사이 경계를 하늘색으로 필드에 겹쳐 보여 줍니다.",
  "메뉴를 닫고 타일 조사 커서를 띄웁니다. 칸마다 맵팩 그림 정보를 보고, 스포이드로 그림을 옮겨 넣을 수 있습니다.",
  "전체 지도에 평소 숨겨진 장면까지 모두 나오고, 출구 화살표도 전부 보입니다." }

local SOUND_TIPS = {
  "배경 음악의 음량입니다. 고를 때마다 10씩 커지고, 100 다음은 0입니다.",
  "효과음의 음량입니다. 고를 때마다 10씩 커지고, 100 다음은 0입니다.",
  "배경 음악을 원본, 신4, PS판, PSP판 가운데 하나로 바꿉니다. 파일이 없는 판본은 건너뜁니다. 시작 메뉴의 환경 설정과 같은 설정입니다." }
local GFX_TIPS = {
  "필드와 전투 그림을 신4 그림과 원본 그림 사이에서 바꿉니다. 그래픽 바꾸기 키와 같습니다.",
  "창의 크기를 1배, 2배, 3배, 전체 화면 가운데 하나로 바꿉니다.",
  "켜면 인물 이동과 화면 스크롤을 모니터 주사율로 부드럽게 그립니다. 게임의 진행 속도는 그대로입니다. 끄면 원작처럼 칸 단위로 움직입니다.",
  "전투에서 공격과 마법의 연출을 보여 줄지 정합니다. 빠름은 연출을 절반 길이로 보여 줍니다. 신4 그래픽에서 끄면 연출 대신 필드에서 캐릭터가 공격하는 동작이 나옵니다.",
  "대화할 때 말하는 사람의 일러스트를 보여 줍니다. 일러스트 파일이 있을 때만 켜집니다.",
  "켜면 미니맵이 게임 화면을 가리지 않도록 게임 옆에 따로 창을 띄웁니다. 창은 끌어서 옮기고 크기를 바꿀 수 있으며, 미니맵 키로 닫고 엽니다." }
local relang_parents                    -- the menus under the system menu drawn again (below)
others[2] = function(bg)
  system_values()
  local desc = system_menu()
  ui.restore_area(bg)
  ui.draw_menu(desc)
  while true do
    local _, cancelled = ui.loop(desc)
    if cancelled then return end
    local k = r8(desc + 0x11) & 15
    local b = G.battle()
    if k == 0 then
      local ja = require("lang")
      if ja.set(not ja.on()) then
        require("settings").ini_set("lang", ja.on() and "ja" or "")
        relang_parents()
      end
    elseif k <= 2 then system_handlers[k - 1]()
    elseif k == 3 then system_handlers[3]()
    elseif k == 4 then
      G.leader.char = G.leader.next_choice()
      require("settings").ini_set("leader", tostring(G.leader.char))
    elseif k == 5 then G.place_names = not G.place_names
    elseif k == 6 then G.gate_key = not G.gate_key
    elseif k == 7 then require("settings").game_rows(G, { "메뉴 커서 순환" })[1][3](1)
    elseif k == 8 then tips.with(nil, nil, nil, require("keypage").run, G)
    elseif k == 9 then M.set_debug(not G.debug_mode)
    end
    system_values()
    desc = system_menu()
    ui.draw_menu(desc)
  end
end
local system_menu_run = others[2]
others[2] = function(bg) return tips.with(SYSTEM_TIPS, SYSTEM_X, 15, system_menu_run, bg) end

-- 타이틀로 (remaster): asked as the quit question of cs:614b (window ds:0x2A19, yes / no at
-- 0x398B, cursor on no), then back to the start menu (main.lua, G.TO_TITLE); what was not
-- saved is lost, as with quitting.
local TITLE_ASK = 0xfe00                 -- info window: ds:0x2A19's place and size, own text
others.title = function()
  local text = K("타이틀 화면으로 돌아갑니까?")
  mem.write(TITLE_ASK, mem.read(0x2a19, 4) .. text .. "\0")
  mem.w8(TITLE_ASK + 2, math.max(r8(0x2a19 + 2), #text + 2))
  ui.draw_info(TITLE_ASK)
  if yes_no(0x398b, 1) then error(G.TO_TITLE, 0) end
end

-- cs:614b: suspend (cs:c171 free space not checked).
others[3] = function()
  ui.draw_info(0x29fc)
  if yes_no(0x398b, 0) then
    G.save.suspend()
    engine.quit()
    return
  end
  ui.draw_info(0x2a19)
  if yes_no(0x398b, 1) then engine.quit() end
end

-- save_anywhere: the save screen of cs:c06c.
others.save = function() G.save.save_screen() end

-- 편의 기능 (convenience, a remaster row of the main menu): a one-window list in the place
-- of the system menu (header of ds:0x195F) at CONV_X. 만 로제 얻기 adds 10000 Rose
-- (as op 41); 모두 MP 채우기 sets every party member's MP to its maximum (unit +8 = +4,
-- as op 45 does for MP); the window stays open for more. 워프 opens the list below.
-- Then the play options of lua/playopts.lua (kept with the save in its .LTX file): save
-- anywhere, experience multiplier (lua/battle.lua), 경험치 공유 and 파티 밖 경험치 (the shares
-- of experience for the party and for those not in it, field_menu share_exp), 정령 경험치
-- (lua/battle.lua), Pisca multiplier, random encounters, 약한 적 즉시 처리 (lua/battle.lua),
-- 아군 통과 (walking through one's own side in battle; written to lantern.ini, not kept with
-- the save), 의뢰 길잡이 (the job guide's marks on the minimap and the map
-- browser, jobguide.lua) and 메인 길잡이 (the main story guide's marks and line,
-- mainguide.lua), 사전 대사 마커 (the glossary's lines not heard yet, lua/glossguide.lua),
-- 다리 늘 연결 (lua/bridges.lua), 여관 보관함 (lua/storage.lua), and the
-- weapon shop's comparison window and putting on after a purchase (lua/shops.lua; written
-- to lantern.ini as the start menu's settings rows, lua/settings.lua game_rows).
-- More rows than fit (CONV_SHOWN): the window scrolls, its rows drawn by CONV_DRAW.
--
-- 디버그 (a remaster row of the main menu, after 그 외, there only while the system menu's
-- 디버그 is on): a window of the same kind at DEBUG_X with the check tools: 좌표 이동 (the
-- coordinate entry of lua/coords.lua to its right; the player moves within the scene),
-- 좌표 표시 (the position line of coords.lua, a play option kept with the save), 걷기 표시
-- (lua/walkview.lua; not saved), 타일 조사 (lua/tilereport.lua: the menu closes and its
-- cursor comes up) and 숨은 장면 보기 (lua/hidden_scenes.lua: the map browser lists every
-- scene and the arrows show every exit; not saved). Rows with a key show it when its name
-- fits in the label. With 디버그 off none of these is shown and their keys do nothing.
local CONV_X, DEBUG_X = 0xfb00, 0xfa00
local function on_off(v) return v and K("켬") or K("끔") end      -- CP949
-- A row: the label padded to 16 bytes, the value right-aligned (both CP949).
local function opt_row(label, v)
  label = label .. (" "):rep(16 - #label)
  return label .. string.format("%5s", v):gsub("%%", "%%%%")
end                                                -- (a % of the value kept from the menu's format)
local function with_key(label, id)                 -- CP949, 16 bytes, the label column
  local s = K(label) .. "(" .. G.keys.key_short(id) .. ")"
  if #s > 16 then s = K(label) end
  return s .. (" "):rep(16 - #s)
end

local function conv_rows()                         -- CP949 rows, values right-aligned
  local b = G.battle()
  local function row(label, v) return opt_row(K(label), v) end
  return { K("만 로제 얻기"), K("모두 MP 채우기"), K("워프"),
    row("어디서나 세이브", on_off(G.save_anywhere)),
    row("경험치", rate_text(b.exp_rate)),
    row("경험치 공유", K(G.playopts.percent_text(G.exp_share))),
    row("파티 밖 경험치", K(G.playopts.percent_text(G.share_absent))),
    row("정령 경험치", on_off(G.spirit_exp)),
    row("피스카", rate_text(b.pisca_rate)),
    row("인카운터", on_off(b.encounters)),
    row("약한 적 즉시처리", on_off(G.weak_skip)),
    row("아군 통과", on_off(b.pass_allies)),
    row("의뢰 길잡이", on_off(G.job_guide)),
    row("메인 길잡이", on_off(G.main_guide)),
    row("메인 목표 문구", on_off(G.main_guide_text)),
    row("사전 대사 마커", on_off(G.glossary_guide)),
    row("다리 늘 연결", on_off(G.cave_bridges)),
    row("여관 보관함", on_off(G.inn_storage)),
    row("무기점 비교 표시", on_off(require("shops").preview)),
    row("구입 후 장비", on_off(require("shops").equip)) }
end

local function debug_rows()
  return { K("좌표 이동"),
    opt_row(with_key("좌표 표시", "coords"), on_off(G.show_coords)),
    opt_row(with_key("걷기 표시", "f8"), on_off(G.walk_view)),
    with_key("타일 조사", "f7"),
    opt_row(K("숨은 장면 보기"), on_off(require("hidden_scenes").debug)) }
end

-- 디버그 of the system menu: on, or off with the views of the check tools.
function M.set_debug(on)
  G.debug_mode = on
  require("settings").ini_set("debug", on and "1" or "0")
  if not on then require("hidden_scenes").debug = false end
end

-- 워프: the regions of lua/warp.lua in one window (descriptor at WARP_G, header of
-- ds:0x195F, at its place), then the kinds of place of the region picked in a second window
-- to its right (WARP_S), then the places of that kind in a third to the right of that
-- (WARP_P); the last two have their rows drawn by WARP_DRAW, at most 8 that scroll. The
-- place picked is entered with its op 14 (G.goto_scene, as cs:c70e runs it) from its base
-- position; cancel in a window goes back to the one before it, in the region window to the
-- convenience window. The cursor of each window is kept while the game runs.
local WARP_G, WARP_S, WARP_P, WARP_DRAW = 0xfb80, 0xfbe0, 0xfbc0, 0xfff0
local warp_group = 0
local warp_rows = {}                     -- [descriptor] = the rows (lists of { name, ... })
local warp_pos = {}                      -- [region .. "/" .. kind] = { scroll, cursor }
ui.code[WARP_DRAW] = function(desc, di)
  local list, rows = warp_rows[desc], {}
  local first = r8(desc + 0x10)
  for i = 1, math.min(r8(desc + 3), #list - first) do
    rows[i] = K(list[first + i][1])
  end
  ui.print_string(di, table.concat(rows, "\1"))
end

-- The window at `desc` (x offset `gx`) with the entries of `list` ({ name, ... } each),
-- its cursor the one kept under `key`; returns its width in bytes.
local function warp_list_set(desc, list, gx, key)
  warp_rows[desc] = list
  local width = 0
  for _, p in ipairs(list) do width = math.max(width, #K(p[1])) end
  width = math.min(width + 4, 78 - gx % 80)          -- frame and all, up to the screen's edge
  local rows = math.min(#list, 8)
  local pos = warp_pos[key] or { 0, 0 }
  mem.write(desc, mem.read(SYSTEM, 0x13))
  for o = 6, 0xf do w8(desc + o, 0) end
  w16(desc, gx)
  w8(desc + 2, width)
  w16(desc + 6, WARP_DRAW)
  w8(desc + 3, rows)
  w8(desc + 4, #list - rows)
  w8(desc + 0x10, pos[1])
  w8(desc + 0x11, pos[2])
  w8(desc + 0x12, 0)
  return width
end

-- The places window: the place picked, or nil when cancelled.
local function warp_places_menu(list, gx, key)
  local width = warp_list_set(WARP_P, list, gx, key)
  local under = ui.save_area(gx, width, r8(WARP_P + 3))
  local k, cancelled = ui.run(WARP_P)
  warp_pos[key] = { r8(WARP_P + 0x10), r8(WARP_P + 0x11) }
  ui.restore_area(under)
  if not cancelled then return list[k + 1] end
end

-- The kinds of place of region `g` (left up while its places are chosen), then the places
-- of the kind picked; nil when the kind window is cancelled.
local function warp_kinds_menu(g, gx)
  local width = warp_list_set(WARP_S, g[2], gx, g[1])
  local under = ui.save_area(gx, width, r8(WARP_S + 3))
  ui.draw_menu(WARP_S)
  while true do
    local k, cancelled = ui.loop(WARP_S)
    warp_pos[g[1]] = { r8(WARP_S + 0x10), r8(WARP_S + 0x11) }
    if cancelled then
      ui.restore_area(under)
      return nil
    end
    local kind = g[2][k + 1]
    local place = warp_places_menu(kind[2], gx + width + 3, g[1] .. "/" .. kind[1])
    if place then
      ui.restore_area(under)
      return place
    end
    warp_list_set(WARP_S, g[2], gx, g[1])
    ui.draw_menu(WARP_S)
  end
end

-- Warning before the first warp (디버그 off, lantern.ini warp_warned not yet 1): an info
-- window in the place of the quit question's (ds:0x2A19, own text at WARP_ASK) with yes /
-- no (0x398B, cursor on no). 예 writes warp_warned=1 and goes on; 아니오 or cancel goes back
-- and the warning comes again the next time.
local WARP_ASK = 0xfe00                  -- as TITLE_ASK; the two are never up together
local WARP_WARNING = { "워프를 사용하면 메인 이야기가 꼬이거나,",
                       "일부 의뢰가 원래와 다르게 진행될 수 있습니다.",
                       "계속 진행하시겠습니까?" }
local function warp_confirmed()
  local settings = require("settings")
  if G.debug_mode or settings.ini_get("warp_warned") == "1" then return true end
  local lines, width = {}, 0
  for i, l in ipairs(WARP_WARNING) do
    lines[i] = K(l)
    width = math.max(width, #lines[i])
  end
  mem.write(WARP_ASK, mem.read(0x2a19, 4) .. table.concat(lines, "\1") .. "\0")
  w8(WARP_ASK + 2, math.max(r8(0x2a19 + 2), width + 2))
  w8(WARP_ASK + 3, r8(0x2a19 + 3) + #lines - 1)      -- one more row a line,
  w16(WARP_ASK, r16(0x2a19) - (#lines - 1) * 20 * 80) -- the window that much higher
  local under = ui.save_area(r16(WARP_ASK), r8(WARP_ASK + 2), #lines + 1)
  -- the yes / no window too, with room for the wider frame of the 신4 화면 틀 on its left
  local under_yn = ui.save_area(0x398b - 2, r8(0x1faa) + 4, 2)
  ui.draw_info(WARP_ASK)
  local yes = yes_no(0x398b, 1)
  ui.restore_area(under_yn)
  ui.restore_area(under)
  if yes then settings.ini_set("warp_warned", "1") end
  return yes
end

local function warp_menu(bg)
  if not warp_confirmed() then return end
  local warp = require("warp")
  local groups = warp.GROUPS
  local text, width = {}, 0
  for i, g in ipairs(groups) do
    text[i] = K(g[1])
    width = math.max(width, #text[i])
  end
  mem.write(WARP_G, mem.read(SYSTEM, 0x13) .. table.concat(text, "\1") .. "\0")
  for o = 6, 0xf do w8(WARP_G + o, 0) end
  w8(WARP_G + 4, 0)
  w8(WARP_G + 2, width + 4)
  w8(WARP_G + 3, #groups)
  w8(WARP_G + 0x10, 0)
  w8(WARP_G + 0x11, warp_group)
  w8(WARP_G + 0x12, 0)
  ui.restore_area(bg)
  local under = ui.save_area(r16(WARP_G), width + 4, #groups)
  ui.draw_menu(WARP_G)
  local place
  while not place do
    local _, cancelled = ui.loop(WARP_G)
    warp_group = r8(WARP_G + 0x11)
    if cancelled then
      ui.restore_area(under)
      return
    end
    place = warp_kinds_menu(groups[warp_group + 1], r16(WARP_G) + width + 4 + 3)
    ui.draw_menu(WARP_G)
  end
  ui.restore_area(under)
  if r8(0x5fd4) ~= 0 then return end                 -- a battle is waiting
  local d = warp.arrival(place)
  ui.clear()
  ui.wait_release()
  G.goto_scene(d.kind, d.rid, d.entrance, 0, d.from)
end

-- Keypad 0 on the field (field.lua hero_control): the warp windows alone, at the same place.
function M.warp_key()
  menus.ensure_units()
  ui.clear()
  warp_menu(ui.save_area(0, 0, 0))
  ui.clear()
  ui.wait_release()
end

-- 좌표 이동: the entry window of lua/coords.lua under the row 좌표 이동 (row `row` of the
-- window at `desc`), its right edge at the field window's (x 576 = byte 72).
-- On Enter every menu window closes (CLOSE) and the player is moved; true then.
local function coords_move(desc, row)
  local top = r16(desc) // 80 + 18 + 20 * (row + 1)
  local x, y, z = G.coords.enter(top * 80 + 72 - (G.coords.WIDTH + 2))
  if not x or r8(0x5fd4) ~= 0 then return false end   -- cancelled / a battle is waiting
  ui.clear()
  G.coords.move(x, y, z)
  w8(CLOSE, 1)
  return true
end

-- The window at `desc` with `rows` is the system menu's, moved up while its frame (rows *
-- 20 + 32 pixels) would reach below the field window (y 264), but not above the field
-- window's top (y 8).
local function list_menu(desc, rows, cursor)
  mem.write(desc, mem.read(SYSTEM, 0x13) .. table.concat(rows, "\1") .. "\0")
  local top = r16(SYSTEM) // 80
  local lift = math.max(0, math.min(top + #rows * 20 + 32 - 264, top - 8))
  w16(desc, r16(SYSTEM) - lift * 80)
  w8(desc + 3, #rows)
  w8(desc + 4, 0)
  w8(desc + 0x10, 0)
  w8(desc + 0x11, cursor < #rows and cursor or 0)
end

local CONV_SHOWN, CONV_DRAW = 14, 0xffd0  -- rows shown (the tooltip box below free), ui.code id
local conv_text = {}
ui.code[CONV_DRAW] = function(desc, di)
  local first = r8(desc + 0x10)
  ui.print_string(di, table.concat(conv_text, "\1", first + 1, first + r8(desc + 3)))
end
local function conv_menu()
  local scroll, cursor = r8(CONV_X + 0x10), r8(CONV_X + 0x11)
  conv_text = conv_rows()
  list_menu(CONV_X, { table.unpack(conv_text, 1, CONV_SHOWN) }, cursor)
  w16(CONV_X + 6, CONV_DRAW)
  w8(CONV_X + 4, #conv_text - CONV_SHOWN)
  w8(CONV_X + 0x10, math.min(scroll, #conv_text - CONV_SHOWN))
end

local function convenience()
  conv_menu()
  local area = ui.save_area(r16(CONV_X), r8(CONV_X + 2), r8(CONV_X + 3))
  ui.draw_menu(CONV_X)
  while true do
    local k, cancelled = ui.loop(CONV_X)              -- cursor + scroll
    if cancelled then return end
    if k == 0 then G.items.earn(10000)
    elseif k == 1 then
      for slot = 0, 3 do
        local u = unit_addr(slot)
        if r8(u + 0x28) ~= 0 then w16(u + 8, r16(u + 4)) end
      end
      menus.status_values()
    elseif k == 2 then
      ui.restore_area(area)
      tips.with(nil, nil, nil, warp_menu, area)
      ui.restore_area(area)
      conv_menu()                          -- the warp menus lie over its text
    else
      local b = G.battle()
      if k == 3 then G.save_anywhere = not G.save_anywhere
      elseif k == 4 then b.exp_rate = next_rate(b.exp_rate)
      elseif k == 5 then G.exp_share = G.playopts.next_percent(G.exp_share)
      elseif k == 6 then G.share_absent = G.playopts.next_percent(G.share_absent)
      elseif k == 7 then G.spirit_exp = not G.spirit_exp
      elseif k == 8 then b.pisca_rate = next_rate(b.pisca_rate)
      elseif k == 9 then b.encounters = not b.encounters
      elseif k == 10 then G.weak_skip = not G.weak_skip
      elseif k == 11 then
        b.pass_allies = not b.pass_allies
        require("settings").ini_set("pass_allies", b.pass_allies and "1" or "0")
      elseif k == 12 then G.job_guide = not G.job_guide
      elseif k == 13 then G.main_guide = not G.main_guide
      elseif k == 14 then G.main_guide_text = not G.main_guide_text
      elseif k == 15 then G.glossary_guide = not G.glossary_guide
      elseif k == 16 then G.cave_bridges = not G.cave_bridges
      elseif k == 17 then G.inn_storage = not G.inn_storage
      elseif k == 18 then require("settings").game_rows(G, { "무기점 비교 표시" })[1][3](1)
      elseif k == 19 then require("settings").game_rows(G, { "구입 후 바로 장비" })[1][3](1) end
      conv_menu()
    end
    ui.draw_menu(CONV_X)
  end
end

-- 사운드 / 그래픽 of 그 외: rows of the start menu's settings screen (lua/settings.lua
-- game_rows: label, value, change) in a window of the list_menu kind at SET_X (DEBUG_X, not
-- open with them); a row picked changes its value as Enter does there (the volumes go up by
-- 10, after 100 to 0). 그래픽's first row is the switch of lua/gfxswitch.lua (F9: field
-- and battle pictures together) instead of the settings screen's three pack rows.
local SET_X = DEBUG_X
local SOUND_ROWS = { "배경음악 음량", "효과음 음량", "배경음악" }
local GFX_ROWS = { "창 크기", "부드러운 화면", "대화 일러스트", "미니맵 별도 창" }
local set_cursor = {}
local function settings_window(key, labels, first, extra)
  local list = require("settings").game_rows(G, labels)
  if first then table.insert(list, 1, first) end
  if extra then table.insert(list, extra.at, extra.row) end
  local function build()
    local texts = {}
    for i, r in ipairs(list) do texts[i] = opt_row(r[1], r[2]()) end
    list_menu(SET_X, texts, set_cursor[key] or 0)
    local w = math.max(r8(SET_X + 2), 16 + #K("전체 화면") + 4)   -- the widest value
    for _, t in ipairs(texts) do w = math.max(w, #t + 4) end
    w8(SET_X + 2, w)
  end
  build()
  local area = ui.save_area(r16(SET_X), r8(SET_X + 2), r8(SET_X + 3))
  ui.draw_menu(SET_X)
  while true do
    local _, cancelled = ui.loop(SET_X)
    local row = r8(SET_X + 0x11)
    set_cursor[key] = row
    if cancelled then break end
    local r = list[row + 1]
    if r[2]() == "100" then r[3](-10) else r[3](1) end   -- only the volumes reach 100
    build()
    ui.restore_area(area)
    ui.draw_menu(SET_X)
  end
  ui.restore_area(area)
end
others.sound = function()
  tips.with(SOUND_TIPS, SET_X, 0xff, settings_window, "sound", SOUND_ROWS)
end
others.gfx = function()
  local gfx = require("gfxswitch")
  local first = { K("그림"), function() return K(gfx.new4() and "신4" or "원본") end,
    function() gfx.set() end }
  -- 전투애니메이션: the original's system menu row (its label and value texts, cs:6120)
  local label = system_rows()[3]:gsub("%%s.*", ""):gsub(" +$", "")
  local anim = { label, function()
    system_values()
    return ui.cstr(r16(0x19ca))
  end, function() system_handlers[2]() end }
  tips.with(GFX_TIPS, SET_X, 0xff, settings_window, "gfx", GFX_ROWS, first, { at = 4, row = anim })
end

-- 디버그: its cursor is kept here, as DEBUG_X is shared with other windows.
local debug_cursor = 0
local function debug_menu()
  list_menu(DEBUG_X, debug_rows(), debug_cursor)
  ui.draw_menu(DEBUG_X)
  while true do
    local _, cancelled = ui.loop(DEBUG_X)
    debug_cursor = r8(DEBUG_X + 0x11)
    if cancelled then return end
    if debug_cursor == 0 then
      if tips.with(nil, nil, nil, coords_move, DEBUG_X, 0) then return end
    elseif debug_cursor == 3 then
      if r8(0x5fd4) == 0 then                       -- not with a battle waiting
        G.tilereport.request()
        w8(CLOSE, 1)
        return
      end
    else
      if debug_cursor == 1 then G.show_coords = not G.show_coords
      elseif debug_cursor == 2 then G.walkview.set()
      elseif debug_cursor == 4 then
        local hs = require("hidden_scenes")
        hs.debug = not hs.debug
      end
      list_menu(DEBUG_X, debug_rows(), debug_cursor)
    end
    ui.draw_menu(DEBUG_X)
  end
end

-- A menu at `desc` with the header of the original's menu `from` and the rows `words` (ds
-- addresses of their texts), its cursor kept.
local function word_menu(desc, from, words)
  local cursor = r8(desc + 0x11)
  mem.write(desc, mem.read(from, 0x13) .. ("%s\1"):rep(#words - 1) .. "%s\0"
    .. string.pack("<" .. ("I2"):rep(#words), table.unpack(words)))
  w8(desc + 3, #words)
  w8(desc + 0x11, cursor < #words and cursor or 0)
end

-- Runs such a menu beside the main menu; the row picked has its title shown and its
-- function called with the picture under the window.
local function sub_menu(desc, words, funcs)
  local bg = ui.save_area(r16(desc), r8(desc + 2), #words)
  local _, cancelled = ui.run(desc)
  if cancelled then return end
  local k = r8(desc + 0x11) + 1
  -- a name longer than the title window (마법 및 육성 도감, 몬스터 도감) leaves the main menu's row there
  if #ui.cstr(words[k]) <= r8(0x19d0) - 2 then title(words[k]) end
  funcs[k](bg)
end

local OTHERS = 0x1914
-- menus; 그 외 has up to eight rows (0x13 + 24 + 16 = 59 bytes: its last three over the
-- first ones of BOOKS_X, which word_menu writes again before that menu is used)
local OTHERS_X, BOOKS_X = 0xfd00, 0xfd38
local TITLE_WORD, QUIT_WORD = 0xfe40, 0xfe50         -- 그 외 rows of the remaster
local SOUND_WORD, GFX_WORD = 0xfe70, 0xfef0
local MON_WORD, ITEM_WORD, SAVE_WORD, BOOKS_WORD, CONV_WORD, DEBUG_WORD =
  0xfd70, 0xfd80, 0xfd90, 0xfde0, 0xfdf0, 0xfe60   -- row texts

-- 도감 (remaster): the job book of questbook.lua, the monster book of monbook.lua, the
-- item book of itembook.lua, the magic book of magicbook.lua and the glossary of
-- glossary.lua. Five rows of BOOKS_X end at 0xFD63, past 0xFD5F, so
-- the row texts of the job book, the magic book and the glossary are put where 그 외 has
-- 세 이 브, 타이틀로 with 종    료 after it (the magic book's, 18 bytes, takes both) and
-- 사 운 드 (SAVE_WORD, TITLE_WORD, SOUND_WORD): 그 외 writes those again whenever it opens,
-- and the two menus are never up together.
actions[5] = function()
  local texts = { K("의뢰 도감"), K("몬스터 도감"), K("아이템 도감"), K("마법 및 육성 도감"), K("용어 사전") }
  local words = { SAVE_WORD, MON_WORD, ITEM_WORD, TITLE_WORD, SOUND_WORD }
  local width = 0
  for i, a in ipairs(words) do
    mem.write(a, texts[i] .. "\0")
    width = math.max(width, #texts[i])
  end
  word_menu(BOOKS_X, OTHERS, words)
  -- as wide as the longest row plus two: with the text length alone the last character
  -- lies on the right frame
  w8(BOOKS_X + 2, width + 2)
  sub_menu(BOOKS_X, words, { G.questbook.open, G.monbook.open, G.itembook.open, G.magicbook.open,
    G.glossary.open })
end

-- 편의기능 (remaster)
actions[6] = function() tips.with(CONV_TIPS, CONV_X, 0xff, convenience) end

-- 그 외: the four rows of ds:0x1914, after 세 이 브 with save_anywhere; 사운드 and 그래픽
-- (the settings windows above) after 시스템; the last, 중단 (quit, ds:0x1956), reads 종료,
-- and 타이틀로 comes before it.
actions[7] = function()
  mem.write(QUIT_WORD, K("종    료") .. "\0")
  mem.write(TITLE_WORD, K("타이틀로") .. "\0")
  mem.write(SOUND_WORD, K("사 운 드") .. "\0")
  mem.write(GFX_WORD, K("그 래 픽") .. "\0")
  local words = { 0x193b, 0x1944, 0x194d, SOUND_WORD, GFX_WORD, TITLE_WORD, QUIT_WORD }
  local funcs = { others[0], others[1], others[2], others.sound, others.gfx, others.title,
    others[3] }
  if G.save_anywhere then
    mem.write(SAVE_WORD, K("세 이 브") .. "\0")
    table.insert(words, 1, SAVE_WORD)
    table.insert(funcs, 1, others.save)
  end
  word_menu(OTHERS_X, OTHERS, words)
  sub_menu(OTHERS_X, words, funcs)
end

-- 디버그 (remaster, last, while G.debug_mode)
actions[8] = function() tips.with(DEBUG_TIPS, DEBUG_X, 0xff, debug_menu) end

-- The main menu: the original's ds:0x17E4 with 도감 and 편의기능 before its last row (그 외)
-- and 디버그 after it while G.debug_mode is on. Made again after each row's screen (디버그
-- may have been switched in the system menu).
-- (MAIN, 0x13 + 9 * 3 + 9 * 2 = 64 bytes, ends where BOOKS_WORD starts.)
local main_words
local function main_menu()
  mem.write(BOOKS_WORD, K("도    감") .. "\0")
  mem.write(CONV_WORD, K("편의기능") .. "\0")
  mem.write(DEBUG_WORD, K("디 버 그") .. "\0")
  main_words = {}
  for k = 0, 5 do main_words[k + 1] = r16(0x180a + 2 * k) end
  table.insert(main_words, 6, BOOKS_WORD)
  table.insert(main_words, 7, CONV_WORD)
  if G.debug_mode then main_words[#main_words + 1] = DEBUG_WORD end
  word_menu(MAIN, 0x17e4, main_words)
end

-- After the language was changed in the system menu: the main menu and the title window
-- drawn again in the language, 그 외's row texts made again.
relang_parents = function()
  main_menu()
  if not uistyle.on() then ui.draw_menu(MAIN) end
  mem.write(QUIT_WORD, K("종    료") .. "\0")        -- 그 외 (not on the screen now)
  mem.write(TITLE_WORD, K("타이틀로") .. "\0")
  if G.save_anywhere then mem.write(SAVE_WORD, K("세 이 브") .. "\0") end
  if title_ptr then title(title_ptr) end
end

-- Main loop (cs:5848)
function M.run()
  G.screen.drop_overlay()                             -- cs:5869: the field drawn again
  G.present()
  menus.ensure_units()
  w8(CLOSE, 0)
  main_menu()
  while true do
    ui.clear()
    if uistyle.on() then
      -- 신4 화면 틀: the 신4 menu in place of the window (menu_words.png rows 0..8 are
      -- these rows in order: the original's five, 도감, 편의기능, 그 외, 디버그)
      local cells = {}
      for i = 1, #main_words do cells[i] = i - 1 end
      ui.styled[MAIN] = true
      ui.add({ k = "fn", x = -1, y = -1, w = 0, h = 0, f = function() uistyle.main_menu(MAIN, cells) end })
    else
      ui.styled[MAIN] = nil
      ui.draw_menu(MAIN)
    end
    local idx, cancelled = ui.loop(MAIN)
    if cancelled then break end
    local k = idx & 15
    title(main_words[k + 1])
    local f = actions[k]
    if f then f() else G.log_once("field menu entry " .. k .. " not ported") end
    if r8(CLOSE) ~= 0 then break end
    main_menu()
  end
  ui.clear()
  ui.wait_release()
  return true
end

M.actions = actions
return M
