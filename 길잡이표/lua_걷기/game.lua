-- Game flow: scene loading (cs:f2e0), the main loop (cs:f3e4), and the services the
-- script VM calls (waiting, fades, scene change, names, items, party).
--
-- The main loop runs inside one coroutine; anything that waits yields once per field
-- frame (G.wait_frame) and the host resumes it once per tick.

local vm = require("vm")
local field = require("field")
local text = require("text")
local keys = require("keys")
local menus = require("menus")
local screen = require("screen")
local native = require("native")
local portraits = require("portraits")
local fixes = require("fixes")
local bridges = require("bridges")
local sound = require("sound")

local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16

local G = { vm = vm, field = field, text = text, keys = keys, menus = menus, screen = screen,
            portraits = portraits }
local SCENE_CHANGE = setmetatable({}, { __tostring = function() return "scene change" end })

G.code = nil              -- code object of the current scene record
G.room_based = false
G.map_version = 0         -- raised when script ops change the scene's map cells or colours (minimap picture)
G.log_file = nil

-- ---------------------------------------------------------------------------------------
-- Logging

local logged = {}
function G.log(msg)
  engine.log(msg)
  if G.log_file then G.log_file:write(msg, "\n"); G.log_file:flush() end
end
function G.log_once(msg)
  if logged[msg] then return end
  logged[msg] = true
  G.log(msg)
end

-- ---------------------------------------------------------------------------------------
-- Time

G.frame_no = 0
function G.wait_frame()
  G.frame_no = G.frame_no + 1
  if G.bookarchive then G.bookarchive.flush() end    -- books of every play (bookarchive.lua)
  coroutine.yield()
end

-- Field redrawn into the draw page and shown (the original's redraw + page flip).
function G.present() screen.show() end

-- One frame = 5 timer ticks (cs:f424).
local tick_debt = 0
function G.wait_ticks_partial(n)
  if G.fast then return end
  tick_debt = tick_debt + n
  while tick_debt >= 5 do
    tick_debt = tick_debt - 5
    G.wait_frame()
  end
end

function G.wait_ticks(n)
  for _ = 1, (n + 4) // 5 do G.wait_frame() end
end

function G.wait_timer(a)
  local v = r8(a)
  w8(a, 0)
  G.wait_ticks(v)
end

function G.wait_key()
  local auto = tonumber(engine.arg("auto-advance") or "")
  local n = 0
  while true do
    G.wait_frame()
    n = n + 1
    if keys.confirm() or keys.cancel() then return end
    if auto and n >= auto then return end
  end
end

-- Borland C rand(): seed = seed * 0x015A4E35 + 1, result = (seed >> 16) & 0x7FFF.
local seed = 1
function G.random(n)
  seed = (seed * 0x015a4e35 + 1) & 0xffffffff
  local v = (seed >> 16) & 0x7fff
  return n > 0 and v % n or 0
end

-- ---------------------------------------------------------------------------------------
-- Screen effects

-- op 18 / op 19 (lua/screen.lua).
function G.fade_out() screen.op18_blackout() end
function G.fade_in() screen.op19_reveal() end

-- op 23: camera moves one cell per step (both axes at once), 8 ticks per cell.
function G.camera_scroll(x, y)
  while r8(0) ~= x or r8(1) ~= y do
    local cx, cy = r8(0), r8(1)
    if cx < x then cx = cx + 1 elseif cx > x then cx = cx - 1 end
    if cy < y then cy = cy + 1 elseif cy > y then cy = cy - 1 end
    w8(0, cx); w8(1, cy)
    G.present()
    G.wait_ticks_partial(8)
    if G.fast then G.wait_frame() end
  end
end

-- op 66 (cs:cee7): place name k centred over the field (box at 0x25A6 - length / 2,
-- inner width length + 2 bytes). op 58 (cs:ce93): text with a given half width B.
-- The box is sized for the text as shown (the place name in the language, lua/lang.lua).
function G.overlay_place(k)
  local s = G.place_name(k)
  mem.write(0x8856, s .. "\0")
  w16(0x1cbd, 0x8856)
  screen.show_overlay(0x25a6 - #s // 2, #s + 2, s, k)
end
function G.overlay_text_at(b, s)                 -- s in the language shown (vm.lua)
  if require("lang").on() then b = math.max(b, (#s + 1) // 2) end
  screen.show_overlay(0x25a6 - b, (b * 2 + 2) & 0xff, s)
end
function G.overlay_clear() screen.clear_overlay() end

-- ---------------------------------------------------------------------------------------
-- Names

local function cstring(s, o)
  local e = s:find("\0", o + 1, true)
  return s:sub(o + 1, (e or #s + 1) - 1)
end

local function mem_cstring(a) return require("lang").ds_string(a) end

function G.header(k) return G.code.b[2 * k] | G.code.b[2 * k + 1] << 8 end

-- Scene name table (header w17): 0 = map code, then object names.
function G.scene_name(k)
  local o = G.header(17)
  for _ = 1, k do
    while G.code.b[o] ~= 0 do o = o + 1 end
    o = o + 1
  end
  local t = {}
  while G.code.b[o] and G.code.b[o] ~= 0 do t[#t + 1] = string.char(G.code.b[o]); o = o + 1 end
  return table.concat(t)
end

-- Portrait character of scene name k (op 12), looked up once per scene.
local speaker_cache = {}
function G.scene_speaker(k)
  local v = speaker_cache[k]
  if v == nil then
    v = portraits.named_speaker((require("lang").split(G.scene_name(k)))) or false
    speaker_cache[k] = v
  end
  return v or nil
end

-- Party character names: word table ds:0x2614.
function G.party_name(k) return mem_cstring(r16(0x2614 + 2 * k)) end

-- Place names: DATA12 #8, 6-byte entries (name offset, map x, map y).
local places
function G.place_name(k)
  places = places or res.get("DATA12#8") or ""
  local o = 6 * k
  if o + 2 > #places then return "" end
  return require("lang").place(k, cstring(places, places:byte(o + 1) | places:byte(o + 2) << 8))
end

-- Item names: ds:0x420E word table -> record whose first word points to the name.
function G.item_name(k) return mem_cstring(r16(r16(0x420e + 2 * k))) end

function G.talk_script(k)
  local t = G.header(13)
  return G.code.b[t + 2 * (k - 1)] | G.code.b[t + 2 * (k - 1) + 1] << 8
end

-- ---------------------------------------------------------------------------------------
-- Items, money, party

local items = {}
G.items = items
local function money() return r16(0x650) | r16(0x652) << 16 end
local function set_money(v) w16(0x650, v & 0xffff); w16(0x652, v >> 16) end
items.money, items.set_money = money, set_money
-- Item slots: ids ds:0x610 (0 = empty), counts ds:0x630 (cs:a3e4 .. a443).
local function find(id)
  for i = 0, 31 do if r8(0x610 + i) == id then return i end end
end
items.find = find
-- A slot for one more of `id` (cs:a3c8): the first slot holding it if it has fewer
-- than 10, else none; a new id goes to the first empty slot.
local function slot_for(id)
  local i = find(id)
  if i then return r8(0x630 + i) < 10 and i or nil end
  return find(0)
end
function items.has(id) return find(id) ~= nil end
function items.room_for(id) return slot_for(id) ~= nil end
function items.give(id)
  if id == 0 then return false end
  local i = slot_for(id)
  if not i then return false end
  w8(0x610 + i, id); w8(0x630 + i, r8(0x630 + i) + 1)
  if G.itembook then G.itembook.got(id) end            -- item book (itembook.lua)
  return true
end
-- cs:a41c: slot removed, the later slots move up.
function items.remove_slot(i)
  for j = i, 30 do w8(0x610 + j, r8(0x611 + j)); w8(0x630 + j, r8(0x631 + j)) end
  w8(0x610 + 31, 0); w8(0x630 + 31, 0)
end
function items.take(id)
  local i = find(id)
  if not i then return false end
  if r8(0x630 + i) > 1 then w8(0x630 + i, r8(0x630 + i) - 1) else items.remove_slot(i) end
  return true
end
-- Item record (table ds:0x420E): +0 name, +2 kind bits, +3 class bits, +4 price,
-- +6 spell used, +7 power, +8 stat nibbles for +9 / +0A.
function items.record(id) return r16(0x420e + 2 * id) end
local function price(id) return r16(items.record(id) + 4) end
items.price = price
-- cs:a4af: pays when the money is enough; [B18] = the amount.
function items.pay(v)
  if money() < v then return false end
  set_money(money() - v)
  w16(0xb18, v); w16(0xb1a, 0)
  return true
end
-- cs:a484: [B18] = amount, money up to 999999.
function items.earn(v)
  w16(0xb18, v & 0xffff); w16(0xb1a, v >> 16)
  set_money(math.min(money() + v, 999999))
end
-- cs:a45e: price paid first, then the item (the money stays paid when there is no room).
function items.buy(id)
  if money() < price(id) then return false end
  set_money(money() - price(id))
  return items.give(id)
end
-- cs:a470
function items.sell(id)
  if id ~= 0 and items.take(id) then items.earn(price(id) >> 1) end
end

-- Party: slots ds:0x660 (0x80 empty), formation order ds:0x664, place of each character
-- ds:0x668 (0xFF = in the party), character records ds:0x6A0 + c * 0x18 (the first 0x18
-- bytes of a unit), equipment ds:0x880 + c * 4. Units of the four slots ds:0xB66 +
-- slot * 0x4A are rebuilt from the records whenever the party changes.
local party = {}
G.party = party
function party.unit(slot) return 0xb66 + 0x4a * slot end

-- cs:10fe
function party.build()
  for slot = 0, 3 do
    local u = party.unit(slot)
    local c = r8(0x660 + slot)
    if c == 0x80 then
      w8(u + 0x28, 0)
    else
      mem.write(u, mem.read(0x6a0 + c * 0x18, 0x18))
      mem.write(u + 0x18, string.char(0, 0, 1, 1, 8, 0, 0, 0))
      w8(u + 0x20, 0); w8(u + 0x21, 0)
      w16(u + 0x26, 0)
      w8(u + 0x28, 1)
      w8(u + 0x29, c)
      for o = 0x2a, 0x49, 2 do w16(u + o, 0) end
    end
  end
  -- item book (itembook.lua): the bag and the members' equipment count as had
  if G.itembook then G.itembook.sweep() end
  if G.questbook then G.questbook.sweep() end         -- job book of every play
end

-- cs:1187: units back to the records, then rebuilt.
function party.sync()
  for slot = 0, 3 do
    local u = party.unit(slot)
    if r8(u + 0x28) ~= 0 then mem.write(0x6a0 + r8(u + 0x29) * 0x18, mem.read(u, 0x18)) end
  end
  party.build()
end

-- The scene's sheets stay as they were loaded on entering (the tile list's resources 0..3
-- = the party slots at that time): ops 4e / 3a and the inn's parting (cs:d23f) only
-- rebuild the units (cs:1187). A member who leaves is shown walking out with the sheet
-- of the slot it was in (C#21 objects 16 / 17 = banks 0x28 / 0x2C = party slots 2 / 3).

-- op 4e (cs:cdd0)
function party.join(c)
  for k = 0, 3 do
    if r8(0x660 + k) == 0x80 then
      w8(0x660 + k, c)
      break
    end
  end
  w8(0x668 + c, 0xff)
  party.sync()
end
-- op 3a (cs:cc4e)
function party.leave(slot, place)
  local c = r8(0x660 + slot)
  if c == 0x80 then return end
  w8(0x660 + slot, 0x80)
  w8(0x668 + c, place)
  party.sync()
end
-- Unit of character c when in the party (cs:cd13).
function party.unit_of(c)
  for k = 0, 3 do if r8(0x660 + k) == c then return party.unit(k) end end
end
-- op 43: character in the party with at least n at unit +8.
function party.hp_at_least(c, n)
  local u = party.unit_of(c)
  return u ~= nil and n <= r16(u + 8)
end
-- op 44
function party.hurt(c, n)
  local u = party.unit_of(c)
  if u then w16(u + 8, r16(u + 8) - n) end
end
-- op 45 (cs:dc53): every unit slot to full, dead / paralysed / poisoned cleared.
function party.heal_all()
  for slot = 0, 3 do
    local u = party.unit(slot)
    w8(u + 0x13, r8(u + 0x13) & 0x1f)
    w16(u + 6, r16(u + 2))
    w16(u + 8, r16(u + 4))
  end
end

-- Menus and screens that are not implemented yet: logged, the script carries on.
function G.menu(name, value)
  G.log_once("menu not implemented: " .. name)
  return value or 0
end

-- op 50: native code of the original, ported as one handler per call site.
function G.native(c, off)
  local key = string.format("%s:%x", res.tag(c.rid or 0), off)
  local h = native[key]
  if h then h(G) else G.log_once("op 50: no port for native code " .. key) end
end

-- Battles (lua/battle.lua). G.GAME_OVER is raised when the party is wiped out; it leaves
-- G.main and main.lua returns to the start menu (the original ends the program).
G.GAME_OVER = setmetatable({}, { __tostring = function() return "game over" end })
-- G.ENDED: the ending program has run (lua/ending.lua); main.lua goes to the start menu.
G.ENDED = setmetatable({}, { __tostring = function() return "ended" end })
-- G.TO_TITLE: 타이틀로 of the field menu's 그 외 (field_menu.lua); main.lua goes to the start
-- menu as after the ending.
G.TO_TITLE = setmetatable({}, { __tostring = function() return "to title" end })
-- G.TO_AUTOSAVE: 자동 저장에서 계속한다 after GAME OVER (battle.lua); main.lua starts the game
-- from the autosave as if it was picked in the start menu.
G.TO_AUTOSAVE = setmetatable({}, { __tostring = function() return "to autosave" end })

local battle
local function B()
  if not battle then
    battle = require("battle")
    battle.init(G)
  end
  return battle
end
G.battle = B

-- op 30 / 5b: battle with the reserved groups, the enemies standing on the scene's
-- objects from o on.
function G.battle_with(o)
  return B().run(o)
end

local function pending_battle()
  if r8(0x5fd4) == 0 then return end
  B().run(nil)
end

-- op 56 / op 14: the "a moment ago" copy of ds:0..0xAFF (F10 is not implemented).
function G.snapshot()
  G.saved_state = mem.read(0, 0xb00)
end

-- ---------------------------------------------------------------------------------------
-- Sub-scripts (op 5f): one record buffer, reloaded only when the id changes, so a choice
-- cursor written into it survives until another sub-script is read.

local sub_cache
function G.subscript(rid)
  if sub_cache and sub_cache.rid == rid then return sub_cache end
  local s = res.get(rid)
  if not s then
    G.log(string.format("op 5f: no record %04x", rid))
    return nil
  end
  sub_cache = vm.code_from_string(s, rid)
  return sub_cache
end

-- The same record for a dry run (vm.first_text): the buffer if it holds rid, otherwise a
-- copy kept apart, so the buffer and its choice cursors stay as they are.
local peek_cache = {}
function G.subscript_peek(rid)
  if sub_cache and sub_cache.rid == rid then return sub_cache end
  local c = peek_cache[rid]
  if c == nil then
    local s = res.get(rid)
    c = s and vm.code_from_string(s, rid) or false
    peek_cache[rid] = c
  end
  return c or nil
end

-- ---------------------------------------------------------------------------------------
-- Objects, rooms

local function objects_count() return r8(0x420) end

-- Auto behaviour of objects 1..n (cs:b10a): table w12, >= 0x8000 = built-in 0. `n` =
-- the number of the scene's objects when more follow them (a battle's, G.battle_autos).
local function run_autos(n)
  local t = G.header(12)
  for k = 1, (n or objects_count()) - 1 do
    local a = 0x20 + 16 * k
    if r8(a + 0xc) & 0x80 == 0 then
      local e = G.code.b[t + 2 * (k - 1)] | G.code.b[t + 2 * (k - 1) + 1] << 8
      if e >= 0x8000 then field.builtin(a, e & 0x7fff)
      elseif e ~= 0 then vm.run(G.code, e, a) end
    end
  end
end

-- cs:51fb, the battle's frame, runs cs:b10a too: the scene's objects 1..n-1 (the battle's
-- own objects follow them here) go on with their behaviour while the battle is fought.
-- Their steps test only those objects (cs:bea2 goes over ds:0x20, the battle's table
-- ds:0x5C00 is apart); the leader's field object is hidden then (cs:16bd).
function G.battle_autos(n)
  field.object_range(1, n - 1)
  local ok, err = pcall(run_autos, n)
  field.object_range(nil)
  if not ok then error(err, 0) end
end

-- A frame inside a blocking engine routine that still moves the field (room crossing).
function G.side_frame()
  run_autos()
  scene.anim_tick()
  G.present()
  G.wait_frame()
end

-- Room of a room-based scene: camera fixed at the room's screen.
function G.set_room(rx, ry)
  w8(6, rx); w8(7, ry)
  local s = scene.room_screen(rx, ry)
  if s < 0 then s = 0 end
  local cx, cy = (s & 3) * 32, ((s >> 2) & 7) * 16
  w8(0, cx); w8(1, cy)
  w8(2, cx); w8(3, cx); w8(4, cy); w8(5, cy)
  field.set_range(cx, cx, cy, cy)
end

-- cs:c4c4: the random encounter roll, every object hidden, then the room-enter script
-- shows the room's people.
function G.enter_room()
  B().roll_encounter()                                        -- cs:15ce
  for k = 1, objects_count() - 1 do
    local a = 0x20 + 16 * k
    w8(a + 0xc, r8(a + 0xc) | 0x80)
  end
  vm.run(G.code, G.header(18), 0x20)
  if r8(0x5fd4) ~= 0 then B().prepare(nil) end
end

-- ---------------------------------------------------------------------------------------
-- Scene change (op 14) and loading (cs:f2e0)

-- from (warp, lua/warp.lua): the previous position to use instead of the player's
-- (x, y, z, camera cx, cy); from.rel_y makes the entrance's y relative as well.
function G.goto_scene(kind, rid, entrance, delay, from)
  if kind & 0x80 == 0 and r8(0x1f) == 0 then G.snapshot() end
  -- previous position for relative entrances (cs:8186)
  w8(0x880a, r8(0x20)); w8(0x880b, r8(0x21)); w8(0x880c, r8(0x22))
  w8(0x880d, r8(0)); w8(0x880e, r8(1))
  G.warp_entry = from
  if from then
    w8(0x880a, from.x); w8(0x880b, from.y); w8(0x880c, from.z or 0)
    w8(0x880d, from.cx); w8(0x880e, from.cy)
  end
  G.scene_move = { kind = kind, from = r16(0x12) }      -- 지명 표시 (place_sign)
  w16(0x12, rid)
  w8(0x19, entrance)
  w8(0x1be9, delay)
  screen.scene_close(kind)
  error(SCENE_CHANGE, 0)
end

local function s8(v) return v >= 0x80 and v - 0x100 or v end

-- 지명 표시 (play option G.place_names, not in the original): on entering a scene whose
-- place name (DATA12 #8 entry of header word 16) differs from the last scene's, the name
-- as op 66 shows it, for about 3 seconds (신4's place sign, 487f60: 0xb400 / 256 / 60),
-- unless the scene's own scripts already show a box, or the move is an event's: op 14 with
-- kind 4 (dissolve) or bit 0x80 (no snapshot), which in the original's scenes only scripts
-- other than the exits' touch scripts use (the exits all have kinds 0..3), or text shown
-- since the player last had control (text.since_control, e.g. a mod's exit that talks).
-- Gia's lift (kinds 0x81 / 0x83 from C#28, C#29, J#133) is walked into, so it counts as an
-- exit. The last name is kept with the option off too, so turning it on does not show the
-- place one is in.
local PLACE_FRAMES = 72                 -- main-loop frames of 5 timer ticks (120 Hz)
local LIFT = {}
for _, tag in ipairs({ "C#28", "C#29", "J#133" }) do
  local rid = res.id(tag)
  if rid then LIFT[rid] = true end
end
local last_place
local function event_move()
  local mv = G.scene_move
  G.scene_move = nil
  if text.since_control then return true end
  return mv ~= nil and mv.kind >= 4 and not LIFT[mv.from]
end
local function place_sign()
  local k = G.header(16)
  local name = G.place_name(k)
  local event = event_move()
  if G.place_names and name ~= "" and name ~= last_place and r16(0x85fa) == 0
     and not event then
    G.overlay_place(k)
    w16(0x85fc, PLACE_FRAMES)
  end
  last_place = name
end

local function load_scene(rid, entrance, first)
  -- cs:f2e0: overlay callback cleared, both pages' field windows black
  screen.clear_overlay()
  screen.scene_blank()
  -- cs:e2fd: Irvin's nine growth bytes (set from the prologue answers, kept in the save
  -- at ds:0x9C0) into the growth table ds:0x227B (character 0's row).
  mem.write(0x227b, mem.read(0x9c0, 9))
  w8(0x1b, 0)
  local warp_entry = G.warp_entry
  G.warp_entry = nil
  local ok, err = scene.load(rid, entrance)
  if not ok then
    G.log("cannot load scene " .. res.tag(rid) .. ": " .. tostring(err))
    ok, err = scene.load(rid, 0)
    if not ok then error(err) end
    entrance = 0
  end
  local info = scene.info()
  local bytes = scene.bytes()
  if G.cave_bridges then bytes = bridges.code(info.tag, bytes, G.log) end   -- 다리 늘 연결
  G.code = vm.code_from_string(fixes.code(info.tag, bytes, G.log), rid)
  speaker_cache = {}
  portraits.scene_changed()
  G.room_based = info.room_based
  G.tag = info.tag
  if G.tilereport then G.tilereport.scene_loaded() end   -- tile_edit.txt pictures of this scene
  require("gfxswitch").scene(info.tag)
  local e = scene.entrance(entrance)
  if not e then e = scene.entrance(0); entrance = 0 end
  if warp_entry and warp_entry.rel_y then e.rel_y = true end
  view.scroll()

  -- entrance record (cs:c39a). A state just loaded from a save (ds:0x1C = 1, set in the
  -- file by cs:c2ea) keeps its player, objects and flags: only ds:0xB00 = 8.
  local hero = 0x20
  local loaded = r8(0x1c) == 1
  G.save.scene_entered(loaded)                        -- autosave
  local rel = e.rel_x or e.rel_y
  if loaded then
    w8(0xb00, 8)
  else
    local ox, oy, oz = r8(0x880a), r8(0x880b), r8(0x880c)
    local ocx, ocy = r8(0x880d), r8(0x880e)
    if first then ox, oy, oz, ocx, ocy = 0, 0, 0, 0, 0 end
    w8(hero, (e.x + (e.rel_x and ox or 0)) & 0xff)
    w8(hero + 1, (e.y + (e.rel_y and oy or 0)) & 0xff)
    w8(hero + 2, (e.z + (rel and oz or 0)) & 0xff)
    w8(hero + 4, e.frame)
    w8(hero + 3, e.frame & 6)
    w8(hero + 0xa, 0); w8(hero + 0xb, 0)
    w8(0xb00, e.frame & 0x0e)
    if G.room_based then
      w8(6, (e.a + (e.rel_x and 0 or 0)) & 0xff); w8(7, e.b)
    else
      w8(0, (e.a + (e.rel_x and ocx or 0)) & 0xff)
      w8(1, (e.b + (e.rel_y and ocy or 0)) & 0xff)
      w8(2, e.x_min); w8(3, e.x_max); w8(4, e.y_min); w8(5, e.y_max)
    end
    w8(0x19, entrance)
    -- local flags 0..0x2F and ds:0x2A, 0x2E
    for a = 0x430, 0x435 do w8(a, 0) end
    w8(0x2a, 0)
    -- the player's script counter (cs:c471): scripts count it up from 0 without clearing it
    w16(0x2e, 0)
    for k = 0, 4 do w16(8 + 2 * k, G.header(k)) end
    w16(0x12, rid)
    -- objects
    local n = G.header(11)
    w8(0x420, n)
    local ot = G.header(10)
    for k = 1, n - 1 do
      local a, p = 0x20 + 16 * k, ot + 6 * (k - 1)
      local b = G.code.b
      for i = 0, 15 do w8(a + i, 0) end
      w8(a, b[p]); w8(a + 1, b[p + 1]); w8(a + 2, b[p + 2])
      w8(a + 4, b[p + 3]); w8(a + 5, b[p + 4])
      w8(a + 3, b[p + 3] & 6)
      w8(a + 6, b[p + 2]); w8(a + 7, b[p + 2])
      w8(a + 8, b[p + 3]); w8(a + 9, b[p + 4])
      w8(a + 0xc, b[p + 5])
    end
    -- place on the world map
    local places_rec = res.get("DATA12#8") or ""
    local pl = 6 * G.header(16)
    if pl + 6 <= #places_rec then
      w16(0x688, places_rec:byte(pl + 3) | places_rec:byte(pl + 4) << 8)
      w16(0x68a, places_rec:byte(pl + 5) | places_rec:byte(pl + 6) << 8)
    end

    -- init script
    w8(0x1f6a, 1)
    vm.run(G.code, G.header(7), 0x20)
    w8(0x1f6a, 0)
  end
  sound.prepare(r16(0x10))                            -- cs:f326
  scene.anim_clear()

  -- camera, movement range
  if G.room_based then
    G.set_room(r8(6), r8(7))
  else
    field.set_range(r8(2), r8(3), r8(4), r8(5))
    if rel and not loaded then field.fit_camera() end
  end

  sound.start()                                       -- cs:f348
  vm.run(G.code, G.header(8), 0x20)                 -- cs:c48d
  if not loaded then
    field.update_ground(0x20)
    if G.room_based then G.enter_room() end
  end
  w8(0x1c, 0)
  -- cs:f367: a battle met on entering has only its enemies placed (cs:1669) before the
  -- scene is drawn and opened; the fight (cs:16d3) starts after the opening (cs:f3da),
  -- and its end reveals the field itself.
  if r8(0x5fd4) ~= 0 then B().prepare(nil) end
  text.status_panel()                      -- cs:f373
  vm.run(G.code, G.header(6), 0x20)

  G.log(string.format("scene %s (%s) entrance %d%s", info.tag, info.map_code, entrance,
    G.room_based and string.format(" room (%d,%d)", r8(6), r8(7)) or ""))
  G.wait_ticks(r8(0x1be9))
  screen.scene_open()
  place_sign()
  if r8(0x5fd4) ~= 0 then pending_battle() end      -- cs:f3da
  if first and engine.arg("close-up-test") then   -- test: close-ups without a battle
    local BA = require("battle_anim")
    BA.init(G)
    BA.test(engine.arg("close-up-test"), engine.arg("close-up-shots") or "closeup_")
    engine.quit()
    while true do G.wait_frame() end
  end
  if first and engine.arg("battle") then          -- test: --battle "count:monster ..."
    local k = 0
    for n, m in engine.arg("battle"):gmatch("(%d+):(%d+)") do
      w16(0x5fcc + 2 * k, tonumber(n) | tonumber(m) << 8)
      k = k + 1
    end
    w8(0x5fd4, 1)
  end
end

-- ---------------------------------------------------------------------------------------
-- Main loop (cs:f3e4)

local last_state
local function frame()
  if G.trace and r8(0x435) ~= last_state then
    last_state = r8(0x435)
    G.log(string.format("frame %d: state [435] = %d", r8(0x1b), last_state))
  end
  w8(0x1be5, 5)
  w8(0x1b, (r8(0x1b) + 1) & 0xff)
  w8(0x88a2, keys.bits())
  G.corner.frame_keys()
  G.coords.frame_keys()
  G.tilereport.frame_keys()
  field.preview()
  text.frame_start()
  w8(0x8875, 0); w8(0x8870, 0); w8(0x1f, 0)
  vm.run(G.code, G.header(9), 0x20)
  if r8(0x5fd4) ~= 0 then pending_battle() end
  if r8(0x8875) == 0 then run_autos() end
  scene.anim_tick()
  vm.run(G.code, G.header(6), 0x20)
  field.follow_camera()
  w8(0x8807, 2)
  G.present()
  G.wait_frame()
end

local function trace(e)
  if e == SCENE_CHANGE or e == vm.ABORT or e == G.GAME_OVER or e == G.ENDED or e == G.TO_TITLE
     or e == G.TO_AUTOSAVE then
    return e
  end
  return debug.traceback(tostring(e), 2)
end

function G.main(start_rid, start_entrance)
  local first = true
  if start_rid then
    w16(0x12, start_rid)
    w8(0x19, start_entrance or 0)
  end
  while true do
    local ok, err = xpcall(function()
      load_scene(r16(0x12), r8(0x19), first)
      if first and G.warp then
        local x, y = G.warp[1], G.warp[2]
        -- a room scene: the room given after the height ("X Y Z RX RY")
        local room = G.room_based and G.warp[5] and (G.warp[4] ~= r8(6) or G.warp[5] ~= r8(7))
        if room then G.set_room(G.warp[4], G.warp[5]) end
        w8(0x20, x); w8(0x21, y); w8(0x22, G.warp[3] or field.stand_height(x, y))
        field.update_ground(0x20)
        if room then G.enter_room() end
        if not G.room_based then field.fit_camera() end
        G.present()
      end
      first = false
      while true do frame() end
    end, trace)
    first = false
    if not ok and err ~= SCENE_CHANGE then error(err, 0) end
  end
end

-- cs:c0e0 -> f2e0: the game state was replaced by a save; the scene is loaded again.
function G.restart_scene()
  require("ui").clear()
  error(SCENE_CHANGE, 0)
end

function G.dump_objects()
  G.log(string.format("camera (%d,%d) range x %d-%d y %d-%d move x %d-%d y %d-%d state %d",
    r8(0), r8(1), r8(2), r8(3), r8(4), r8(5), r8(0x8868), r8(0x8869), r8(0x886a), r8(0x886b), r8(0x435)))
  for k = 0, r8(0x420) - 1 do
    local a = 0x20 + 16 * k
    G.log(string.format("obj %2d: x %3d y %3d z %2d dir %d frame %02x bank %02x foot %d,%d A %d B %d C %02x E %02x mask %02x",
      k, r8(a), r8(a + 1), r8(a + 2), r8(a + 3), r8(a + 4), r8(a + 5), r8(a + 6), r8(a + 7), r8(a + 0xa),
      r8(a + 0xb), r8(a + 0xc), r8(a + 0xe), scene.frame_mask(r8(a + 4))))
  end
end

function G.init()
  fixes.init(G.log)
  vm.init(G)
  field.init(G)
  text.init(G)
  menus.init(G)
  screen.init(G)
  portraits.init()
  G.save = require("save")
  G.save.init(G)
  G.leader = require("leader")
  G.leader.init(G, vm)
  G.corner = require("corner")
  G.corner.init(G)
  do                                                  -- system menu 디버그 (field_menu.set_debug)
    local v = require("settings").ini_get("debug")
    if v == nil or v == "" then v = engine.arg("debug") end
    G.debug_mode = v == "1"
  end
  G.coords = require("coords")
  G.coords.init(G)
  G.tilereport = require("tilereport")
  G.tilereport.init(G)
  G.walkview = require("walkview")
  G.walkview.init(G)
  G.seen = require("seen")
  G.seen.init(G)
  G.chests = require("chests")
  G.chests.init(G)
  G.mapview = require("mapview")
  G.mapview.init(G)
  G.msglog = require("msglog")
  G.msglog.init(G)
  G.glossary = require("glossary")
  G.glossary.init(G)
  G.questbook = require("questbook")
  G.questbook.init(G)
  G.monbook = require("monbook")
  G.monbook.init(G)
  G.itembook = require("itembook")
  G.itembook.init(G)
  G.magicbook = require("magicbook")
  G.magicbook.init(G)
  G.bookarchive = require("bookarchive")              -- after the books: their sections
  G.bookarchive.init(G)
  G.jobguide = require("jobguide")
  G.jobguide.init(G)
  G.jobguide.load_cache()
  G.mainguide = require("mainguide")
  G.mainguide.init(G)
  G.glossguide = require("glossguide")
  G.glossguide.init(G)
  G.save_anywhere = (engine.arg("save-anywhere") or "0") ~= "0"
  G.playopts = require("playopts")
  G.playopts.init(G)
  G.fast = engine.arg("fast") ~= nil
  G.trace = engine.arg("trace") ~= nil
end

return G
