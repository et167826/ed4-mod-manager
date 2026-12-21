-- Native x86 routines that scene records call with op 50, one handler per call site
-- (key "TAG:offset" = record and code offset in hex). Each handler reproduces what the
-- original code does to the engine state.
--
-- Op 50 (cs:ce07) far-calls into the running record: segment = DS + [8872]/16, offset =
-- the operand; on entry ds = that segment (ds-relative addresses are record offsets),
-- es = [B38] (map segment), bp = 0xB24, ss = the engine data segment. The routines below
-- address the engine variables through ss: overrides (mem.* here), the record through ds
-- (record bytes, read at run time) and the map through es (scene.map16 / set_map16).
--
-- Character data used below, per character c (0 = Irvin):
--   ds:0x668+c        where the character is (0xFF = in the party, else a place number)
--   ds:0x6A0+0x18*c   stat block (+2 HP, +4 MP, +6 max HP, +8 max MP, +0A..+10 the seven
--                     attributes, +11.. further bytes)
--   ds:0x9C0          Irvin's nine growth rates (+0 HP, +1 MP, +2..+8 the seven attributes),
--                     copied into the rate table ds:0x227B (character 0) at every scene
--                     load (cs:e2fd, game.lua load_scene)
--   ds:0x9C9+9*c      growth bases of character c (field_menu.lua growth)
--   ds:0x818+4*c, 0x84C+4*c, 0x880+4*c, 0x8C0+2*c   further per-character tables

local M = {}

local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16

-- The code object of the record a site lives in and the offset of the record start in
-- the far-call segment: scene records are loaded at ds:0xB660 (segment aligned), op 5f
-- sub-scripts at ds:0x93F8 (segment starts at ds:0x93F0, 8 bytes before the record).
local function record(G, tag)
  local rid = res.id(tag)
  if G.code and G.code.rid == rid then return G.code, 0 end
  return G.subscript(rid), 8
end

local function rec8(c, base, a) return c.b[a - base] or 0 end
local function rec16(c, base, a) return rec8(c, base, a) | rec8(c, base, a + 1) << 8 end
local function set_rec16(c, base, a, v)
  c.b[a - base] = v & 0xff
  c.b[a - base + 1] = (v >> 8) & 0xff
end

-- ---------------------------------------------------------------------------------------
-- Character locations

-- A#4 0x1138 (called at 0x19F, start of the journey): every companion not yet met is
-- placed in his home place: [66A]=2 [66B]=2 [66C]=6 [66D]=8 [66E]=5 [66F]=5 [670]=8
-- [671]=6 [673]=0A. Character 10 ([672]) is left alone.
local function place_companions_at_start()
  w8(0x66a, 2); w8(0x66b, 2); w8(0x66c, 6); w8(0x66d, 8); w8(0x66e, 5)
  w8(0x66f, 5); w8(0x670, 8); w8(0x671, 6); w8(0x673, 0x0a)
end
M["A#4:1138"] = place_companions_at_start

-- D#34 0x1D2E (called at 0x7A9): characters 2..9 are moved to new places:
-- [66A]=6 [66B]=7 [66C]=2 [66D]=7 [66E]=8 [66F]=5 [670]=6 [671]=8.
local function move_companions_d34()
  w8(0x66a, 6); w8(0x66b, 7); w8(0x66c, 2); w8(0x66d, 7); w8(0x66e, 8)
  w8(0x66f, 5); w8(0x670, 6); w8(0x671, 8)
end
M["D#34:1d2e"] = move_companions_d34

-- E#30 0x122F (called at 0xB17): for characters 2..9 and 11 that are not in the party
-- (location != 0xFF) the location becomes their home place (2 2 6 2 6 5 8 6 0A), or 0x10
-- when the matching flag 0x40..0x48 is set (byte ds:0x438 bits 0..7, ds:0x439 bit 0).
local function send_companions_home_e30(G)
  local chars = { 2, 3, 4, 5, 6, 7, 8, 9, 11 }
  local home = { 2, 2, 6, 2, 6, 5, 8, 6, 0x0a }
  for k = 1, #chars do
    local a = 0x668 + chars[k]
    if r8(a) ~= 0xff then
      w8(a, G.vm.flag(0x40 + k - 1) and 0x10 or home[k])
    end
  end
end
M["E#30:122f"] = send_companions_home_e30

-- ---------------------------------------------------------------------------------------
-- Irvin's starting stats

-- What the answers (q = ds:0x4B8, q2 = ds:0x4B9) teach him: his first spell (+12) and his
-- own art (+14). The choices of the prologue show it too (magicbook.lua choice_tips).
local function irvin_learns(q, q2)
  local first, art
  if q & 0x04 == 0 then                                   -- 0x19BB
    if q & 0x08 == 0 then first, art = 0x32, 0x47 else first, art = 0x37, 0x4d end
  else                                                    -- 0x1A34
    if q & 0x10 == 0 then first, art = 0x41, 0x50 else first, art = 0x3c, 0x4a end
  end
  if q & 0x20 ~= 0 then first = 1                         -- 0x1AC2
  elseif q & 0x40 == 0 then first = 0x0a end
  if q & 0x80 == 0 then                                   -- 0x1B58
    if q & 0x04 == 0 then art = q2 & 0x01 == 0 and 0x48 or 0x4b end
  elseif q & 0x04 ~= 0 and q2 & 0x01 ~= 0 then art = 0x4f end   -- 0x1B78
  return first, art
end
M.irvin_learns = irvin_learns

-- A#6 0x1927 (called at 0x1914, end of the prologue, just before Irvin joins with op 4e):
-- the answers to the prologue's questions (flags 0x440..0x448 = ds:0x4B8 bits, ds:0x4B9
-- bit 0) shape Irvin's growth bases ds:0x9C2..0x9C8 (seven attributes, each starting at
-- 0x10), set his stat block bytes +11, +12, +14 (ds:0x6B1/6B2/6B4), map every base
-- through the 33-byte table at record offset 0x1C8F, derive the HP/MP bases ds:0x9C0/9C1
-- (160 split in the ratio of attributes 0 and 4) and finally the starting stats
-- (value * 10 / 16).
local function irvin_stats_from_prologue_answers(G)
  local c, base = record(G, "A#6")
  local q, q2 = r8(0x4b8), r8(0x4b9)
  local function add(i, d) w8(0x9c2 + i, (r8(0x9c2 + i) + d) & 0xff) end
  for i = 0, 6 do w8(0x9c2 + i, 0x10) end
  w8(0x6b1, 4)

  if q & 0x01 ~= 0 then                                   -- 0x197B
    add(0, 5); add(2, -1); add(3, -1); add(4, -2); add(6, -1)
  elseif q & 0x02 ~= 0 then                               -- 0x199B
    add(0, -6); add(1, 4); add(4, 4); add(5, -2)
  else
    add(0, 1); add(3, -2); add(4, 1)
  end

  if q & 0x04 == 0 then                                   -- 0x19BB
    add(0, 6); add(4, -2); add(5, -2); add(6, -2)
    if q & 0x08 == 0 then
      add(1, 2); add(2, 3); add(3, -1); add(4, -2); add(5, -2)
    else                                                  -- 0x1A08
      add(0, 2); add(1, -2); add(2, -2); add(3, 4); add(6, -2)
    end
  else                                                    -- 0x1A34
    add(0, -3); add(1, -2); add(3, 1); add(4, 2); add(6, 2)
    if q & 0x10 == 0 then
      add(2, 1); add(4, -2); add(5, 1)
    else                                                  -- 0x1A7A
      add(1, -2); add(3, 1); add(6, 1)
    end
  end

  if q & 0x20 ~= 0 then                                   -- 0x1AC2
    add(4, 1); add(6, -1)
  elseif q & 0x40 ~= 0 then                               -- 0x1AD6
    add(1, -1); add(3, -1); add(5, 1); add(6, 1)
  else
    add(0, -2); add(2, -1); add(4, 3)
  end

  if q & 0x80 == 0 then                                   -- 0x1AF6
    add(3, 1); add(5, 1); add(6, -2)
  else                                                    -- 0x1B0A
    add(3, -1); add(6, 1)
  end

  if q2 & 0x01 == 0 then                                  -- 0x1B1E
    add(1, -2); add(2, 3); add(4, -2); add(5, 1)
  else                                                    -- 0x1B38
    add(0, -2); add(4, 1); add(5, -2); add(6, 3)
  end

  local first, art = irvin_learns(q, q2)
  w8(0x6b2, first); w8(0x6b4, art)

  for i = 0, 6 do                                         -- 0x1B8E: table at ds:0x1C8F
    w8(0x9c2 + i, rec8(c, base, 0x1c8f + r8(0x9c2 + i)))
  end

  -- 0x1BEB: byte mul/div as in the original (div r8 keeps the quotient in al)
  local a, b = r8(0x9c2), r8(0x9c6)
  local sum = (a + b) & 0xff
  if sum == 0 or (0xa0 * a) // sum > 0xff or (0xa0 * b) // sum > 0xff then
    G.log("A#6:1927: divide overflow (the original stops here)")
    return
  end
  w8(0x9c0, (0xa0 * a) // sum)
  w8(0x9c1, (0xa0 * b) // sum)

  local function scaled(addr) return (r8(addr) * 10) >> 4 end
  local hp, mp = scaled(0x9c0), scaled(0x9c1)
  w16(0x6a2, hp); w16(0x6a6, hp)
  w16(0x6a4, mp); w16(0x6a8, mp)
  for i = 0, 6 do w8(0x6aa + i, scaled(0x9c2 + i)) end
end
M["A#6:1927"] = irvin_stats_from_prologue_answers
-- What the answers can give Irvin (the values written above): his first spell (+12: the
-- spirit schools 50 / 55 / 60 / 65, white 1, black 10) and his own art (+14). The magic
-- book (magicbook.lua) names him for these, before the prologue has set them.
M.IRVIN_SCHOOLS = { 0x32, 0x37, 0x3c, 0x41, 0x01, 0x0a }
M.IRVIN_ARTS = { 0x47, 0x48, 0x4a, 0x4b, 0x4d, 0x4f, 0x50 }

-- ---------------------------------------------------------------------------------------
-- Rutis

-- E#25 0xFCF (called at 0x6DD, right before op 4e adds character 10 to the party):
-- character 10 takes over character 1's data: stat block bytes +0,+1, HP and MP both as
-- current and maximum (from character 1's current HP/MP), +0A..+10; the words of the
-- 0x818 and 0x84C tables; the 0x880 entry (+0 lowered by 0x14 unless it is 0, +1..+3
-- copied); the 0x8C0 word; the nine growth bases ds:0x9D2 -> ds:0xA23.
local function rutis_takes_character_1_data()
  w8(0x790, r8(0x6b8)); w8(0x791, r8(0x6b9))
  local hp, mp = r16(0x6ba), r16(0x6bc)
  w16(0x792, hp); w16(0x796, hp)
  w16(0x794, mp); w16(0x798, mp)
  for i = 0, 6 do w8(0x79a + i, r8(0x6c2 + i)) end
  w16(0x840, r16(0x81c)); w16(0x842, r16(0x81e))
  w16(0x874, r16(0x850)); w16(0x876, r16(0x852))
  local v = r8(0x884)
  if v ~= 0 then w8(0x8a8, (v - 0x14) & 0xff) end
  w8(0x8a9, r8(0x885)); w8(0x8aa, r8(0x886)); w8(0x8ab, r8(0x887))
  w16(0x8d4, r16(0x8c2))
  for i = 0, 8 do w8(0xa23 + i, r8(0x9d2 + i)) end
end
M["E#25:fcf"] = rutis_takes_character_1_data

-- ---------------------------------------------------------------------------------------
-- G#66

-- G#66 0xE9A (called at 0x4D8): Irvin's entry in the 0x880 table, byte +0: 0x10 -> 0x67.
local function irvin_880_entry_g66()
  if r8(0x880) == 0x10 then w8(0x880, 0x67) end
end
M["G#66:e9a"] = irvin_880_entry_g66

-- ---------------------------------------------------------------------------------------
-- G#70 falling scene

-- G#70 0xAA0 (called every frame at 0x1C0 while the hero falls along the cliff wall):
-- scrolls the top-left 32x16 cells of the map (the visible field) one row up and fills
-- row 15 with the next 32 cells of a source row elsewhere in the map, so the wall moves
-- past the falling hero. Its state lives in the record: [B71] read position in the segment list at record
-- 0xAF9, [B73] rows left of the current segment, [B75] map offset of the next source row.
-- The list holds (start offset, row count) word pairs; when [B73] is negative the scroll
-- has ended and nothing changes.
local function scroll_wall_up_one_row(G)
  local c, base = record(G, "G#70")
  local left = rec16(c, base, 0xb73)
  if left & 0x8000 ~= 0 then return end
  if left == 0 then
    local p = rec16(c, base, 0xb71)
    set_rec16(c, base, 0xb71, (p + 4) & 0xffff)
    set_rec16(c, base, 0xb75, rec16(c, base, (0xaf9 + p) & 0xffff))
    left = rec16(c, base, (0xaf9 + p + 2) & 0xffff)
  end
  set_rec16(c, base, 0xb73, (left - 1) & 0xffff)

  for row = 0, 14 do
    for col = 0, 31 do
      scene.copy_cells({ (row + 1) * 0x100 + col * 2, row * 0x100 + col * 2 })
    end
  end
  local src = rec16(c, base, 0xb75)
  for col = 0, 31 do
    scene.copy_cells({ (src + col * 2) & 0xffff, 0xf00 + col * 2 })
  end
  set_rec16(c, base, 0xb75, (src + 0x100) & 0xffff)
  G.map_version = G.map_version + 1
end
M["G#70:aa0"] = scroll_wall_up_one_row

-- ---------------------------------------------------------------------------------------
-- Leaving the engine for the ending program

-- A#0 0x19FF (called at 0x167, frame script, when local flag 7 is set) and G#128 0x2119
-- (called at 0x80C): int 65h ah=0Dh (driver call made before every program switch), then
-- int 65h ah=81h with dx = 0x8000, cx = [B26] (the engine's own code segment), di = 0,
-- bx = 0: the driver loads resource 0x8000 (DATA_I record 0) over the engine code and
-- jumps to it; `jmp $` after it is never reached. DATA_I #0 is a separate program with
-- its own data segment: the epilogue narration and the Korean staff credits (lua/ending.lua).
-- It does not read the engine's state and ends with int 21h ax=4C00h, i.e. the game exits
-- to DOS afterwards; here G.ENDED leaves G.main and main.lua shows the start menu.
local function leave_for_ending_program(G, site)
  G.log(string.format("%s: switch to the ending program %s", site, res.tag(0x8000)))
  require("ending").run(G)
  error(G.ENDED, 0)
end
M["A#0:19ff"] = function(G) leave_for_ending_program(G, "A#0:19ff") end
M["G#128:2119"] = function(G) leave_for_ending_program(G, "G#128:2119") end

return M
