-- Party leader (remaster option, not in the original): on the field the hero (object 0,
-- party slot 0, normally Irvin) is drawn with the field sheet of another party member.
--
-- Field sheets of the characters: DATA12 #16..#28, word table ds:0x25FA by character
-- number, 64 tiles each (4 banks), all with the same layout: frames 0..7 of DATA12 #263
-- (frame slot 0 of every scene) are the four directions x two steps on tiles 1..48 (banks
-- 0..2), the 4-cell frames of DATA12 #264 add tiles 49..64. Party slot 0's sheet is the
-- tile list entry with resource 0 (slot 0, 4 banks in every scene that has it), object 0
-- uses bank 0. The leader's sheet is loaded over the first 3 of those banks
-- (scene.load_sheet, cs:7e16), so the frames of object 0 stay as the scripts set them; the
-- 4th bank stays: the shadow tiles of all objects (ds:0x2B02, tiles 0x3B..0x40) are in
-- Irvin's DATA12 #16 there, the other sheets have nothing in them. The sprite pack maps
-- the leader's sheet like any other (sprite_pack.h, sheet rules).
--
-- The leader is shown only when
--   - the character is in the party (ds:0x660..0x663) and is not party slot 0;
--   - the player has the hero: op 1a (hero control, cs:c876) has run in the scene thread
--     (w9, normally `0d 0c 1a`, field doc 4.1 / 6.2) and no op has moved, turned or
--     re-framed object 0 since the 1a before (lua/vm.lua watch_hero). An event runs in
--     place of 1a (the thread's state branch, or a talk / examine script inside 0c / 0d)
--     and the first op that changes object 0 brings the original sheet back until 1a runs
--     again on a frame with no such op. The state carries over scene changes;
--   - no other drawn object shows the leader's sheet or the hero's banks (the member or
--     the hero standing as an NPC in an event);
--   - no battle is running (the battle loads the members' sheets itself, cs:143b).
--
-- Setting: lantern.ini `leader=N` (character number in the order of ds:0x2614, 0 = Irvin
-- = off), field menu -> others -> system -> 리더.

local M = {}
local r8, r16 = mem.r8, mem.r16

local G
M.char = tonumber(engine.arg("leader") or "") or 0

local raw = {}               -- the engine's scene functions
local entries = {}           -- tile list of the loaded entrance: { slot, cnt, rid }
local sheet_party = {}       -- party slots 0..3 when the sheets were loaded (resources 0..3)
local hero                   -- entry of party slot 0 (resource 0)
local applied                -- sheet this module loaded over the hero's banks, nil = original
local free = true            -- the player has the hero (see above)
local moved = false          -- an op changed object 0 since the last op 1a

local function in_party(c)
  for k = 1, 3 do if r8(0x660 + k) == c then return true end end
  return false
end

local function sheet_of(c) return r16(0x25fa + 2 * c) end

-- Character drawn by a tile list entry: resources 0..3 = the party slots when the sheets
-- were loaded (a member who left since is still drawn with them), else a field sheet.
local function char_of(e)
  if e.rid < 4 then
    local c = sheet_party[e.rid] or 0x80
    return c < 0x80 and c or nil
  end
  for c = 0, 12 do if sheet_of(c) == e.rid then return c end end
end

-- Tile list of entrance k (scene record: entrances at 0x24 / 14 bytes, room-based 0x26 /
-- 12 bytes, the list offset in the 4th word from the end; Scene::parse_entrances).
local function read_entries(k)
  entries, hero = {}, nil
  local d = scene.bytes()
  local info = scene.info()
  if not d or not info then return end
  local size, base = info.room_based and 12 or 14, info.room_based and 0x26 or 0x24
  local e = base + k * size
  if e + size > #d then return end
  local o = string.unpack("<I2", d, e + size - 4 + 1)
  while o + 4 <= #d and d:byte(o + 1) ~= 0xff do
    local slot, cnt, rid = string.unpack("<BBI2", d, o + 1)
    local en = { slot = slot, cnt = cnt, rid = rid }
    entries[#entries + 1] = en
    if rid == 0 then hero = en end
    o = o + 4
  end
end

local function note_party()
  for k = 0, 3 do sheet_party[k] = r8(0x660 + k) end
end

local function in_entry(b, e) return b >= e.slot and b < e.slot + e.cnt end
local function walk_banks() return math.min(hero.cnt, 3) end

local function battle_running()
  local b = package.loaded["battle"]
  return type(b) == "table" and b.active and b.active()
end

-- Sheet wanted over the hero's banks, nil = the original.
local function wanted()
  local c, p0 = M.char, r8(0x660)
  if not hero or c == p0 or c < 0 or c > 12 or p0 >= 0x80 or not in_party(c) then return nil end
  if not free or battle_running() then return nil end
  if r8(0x25) ~= hero.slot then return nil end
  for k = 1, r8(0x420) - 1 do
    local a = 0x20 + 16 * k
    if r8(a + 0xc) & 0x82 == 0 then
      local b = r8(a + 5)
      if in_entry(b, hero) then return nil end
      for _, e in ipairs(entries) do
        if in_entry(b, e) and char_of(e) == c then return nil end
      end
    end
  end
  return sheet_of(c)
end

-- Before every field drawing (view.draw_field takes the snapshot it draws).
function M.update()
  local want = wanted()
  if want == applied then return end
  if want then
    raw.load_sheet(want, hero.slot, walk_banks())
  elseif hero then
    raw.load_sheet(sheet_of(r8(0x660)), hero.slot, walk_banks())
  end
  if G and G.trace then
    G.log(string.format("leader: %s", want and res.tag(want) or "original"))
  end
  applied = want
end

-- Op watch (lua/vm.lua watch_hero).
local function on_op(op)
  if op == 0x1a then
    if not moved then free = true end
    moved = false
  else
    if G and G.trace and free then G.log(string.format("leader: op %02x moves the hero", op)) end
    free, moved = false, true
  end
end

-- Choices for the system menu: party slot 0 (off), then the members in slot order.
function M.choices()
  local t = {}
  for k = 0, 3 do
    local c = r8(0x660 + k)
    if c < 0x80 then t[#t + 1] = c end
  end
  return t
end

function M.next_choice()
  local t = M.choices()
  if #t == 0 then return M.char end
  for i, c in ipairs(t) do
    if c == M.char then return t[i % #t + 1] end
  end
  return t[2] or t[1]
end

function M.init(game, vm)
  G = game
  raw.load, raw.reload_sprites, raw.load_sheet = scene.load, scene.reload_sprites, scene.load_sheet
  raw.draw_field = view.draw_field
  scene.load = function(rid, entrance, ...)
    local ok, err = raw.load(rid, entrance, ...)
    applied = nil
    if ok then read_entries(entrance or 0); note_party() else entries, hero = {}, nil end
    return ok, err
  end
  scene.reload_sprites = function(...)
    applied = nil
    note_party()
    return raw.reload_sprites(...)
  end
  scene.load_sheet = function(rid, slot, count)
    if hero and slot < hero.slot + hero.cnt and slot + count > hero.slot then applied = nil end
    return raw.load_sheet(rid, slot, count)
  end
  -- the scene put aside for a while (battle.lua show_spell): what is known of it here too
  local kept
  raw.stash, raw.unstash = scene.stash, scene.unstash
  scene.stash = function()
    kept = { entries, hero, applied, { [0] = sheet_party[0], table.unpack(sheet_party, 1, 3) } }
    raw.stash()
  end
  scene.unstash = function()
    raw.unstash()
    entries, hero, applied, sheet_party = kept[1], kept[2], kept[3], kept[4]
  end
  view.draw_field = function(...)
    M.update()
    return raw.draw_field(...)
  end
  vm.watch_hero(on_op)
end

return M
