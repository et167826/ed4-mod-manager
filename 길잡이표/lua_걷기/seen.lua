-- Dialogue lines seen (remaster), for the minimap (corner.lua): an NPC whose line it would
-- say now has not been shown yet gets its own dot colour.
--
-- A line is the string of an op 0f (vm.lua), keyed by a 64-bit FNV-1a hash of its bytes as
-- the script holds them, with the engine's 0x0E ... 0x0E portrait directives taken out.
-- Lines added or changed by mods have other bytes and so count as new. A string with no
-- byte from 0x20 up (only window codes) is not a line.
--
-- The set belongs to the play: a save keeps it in its .LTX file (sidecar.lua, section
-- "SEEN"), loading a save replaces it, a new game starts it empty. The lines of every play
-- (the start menu's glossary, glossary.lua) are kept besides in BOOKS.LTX (bookarchive.lua,
-- the same section), which only grows.
--
-- Prediction: an NPC's talk script (scene header w13, as field.lua talk_check runs it)
-- is run dry (vm.first_text) up to its first line. Scripts that reach anything but
-- memory work before that line (waits, sound, screen, choices, random numbers, scene
-- changes, battles, items, party) give no prediction.
--
-- Keepers (minimap glyphs): an NPC whose talk script opens a shop, guild, agency or inn
-- menu (predict), and the NPC standing behind a counter whose examine record opens one
-- (counters, place_counters).
--
-- Counter keepers: an NPC that an examine record at a counter speaks as (talk_counters) is
-- predicted from that record instead of its talk script, which may only be reached from
-- behind the counter.

local sidecar = require("sidecar")
local bookarchive = require("bookarchive")

local M = {}
local G

local set = {}                   -- hash -> true
local every = {}                 -- hash -> true, of every play (bookarchive.lua)
local count = 0
local LIMIT = 4000               -- ops per dry run

function M.init(game) G = game end

local function key(s)
  local t = s:gsub("\x0e[^\x0e]*\x0e?", "")
  if not t:find("[\x20-\xff]") then return nil end
  local h = 0xcbf29ce484222325
  for i = 1, #t do h = (h ~ t:byte(i)) * 0x100000001b3 end
  return h
end
M.key = key

local function note_every(k)
  if not every[k] then every[k] = true; bookarchive.changed() end
end

-- A line's text key (lang.lua: its place in the original data, "A#16@0488", or the key a
-- mod gives it), kept besides the hash of its bytes: the glossary (glossary.lua) still
-- knows a line seen before a mod changed its text or moved it, and in any language. The
-- hash of "key:" and the key, in the same set as the text hashes.
local function text_key(name) return key("key:" .. name) end
M.text_key = text_key

-- The text key (lang.lua) of the op 0f at offset at of record rid.
function M.place_name(rid, at, scene)
  return require("lang").text_key(rid, at)
end

local function add(k)
  if not set[k] then
    set[k] = true
    count = count + 1
  end
  note_every(k)
end

-- op 0f (vm.lua): the string is shown, from record rid at offset at in scene (when given).
function M.mark(s, rid, at, scene)
  local k = key(s)
  if not k then return end
  add(k)
  if rid and at then add(text_key(M.place_name(rid, at, scene))) end
end

function M.has(k) return set[k] == true end
function M.has_every(k) return every[k] == true end
-- A predicted line ({ b = hash of its bytes, t = its text key }) not seen yet: neither key
-- is in the set (a line heard before text keys were kept has only the first; one a mod
-- changed since, only the second).
local function line_unheard(l) return not set[l.b] and not (l.t and set[l.t]) end

-- A prediction (one line, or a list of lines for BOTH_LINES) with a line not seen yet.
function M.unheard(p)
  if p.b then return line_unheard(p) end
  for _, l in ipairs(p) do if line_unheard(l) then return true end end
  return false
end
function M.count() return count end

local function reset() set, count = {}, 0 end
M.reset = reset

-- The section's data: u32 n, n x i64 hash (sorted as unsigned).
local function pack(t)
  local list = {}
  for k in pairs(t) do list[#list + 1] = k end
  table.sort(list, math.ult)
  local parts = { string.pack("<I4", #list) }
  for i, k in ipairs(list) do parts[i + 1] = string.pack("<i8", k) end
  return table.concat(parts)
end

local function each_key(data, f)
  local n, pos = string.unpack("<I4", data)
  for _ = 1, n do
    local k
    k, pos = string.unpack("<i8", data, pos)
    f(k)
  end
end

sidecar.register("SEEN", {
  save = function() return pack(set) end,
  load = function(data)
    reset()
    each_key(data, function(k)
      if not set[k] then set[k] = true; count = count + 1 end
      note_every(k)
    end)
  end,
  reset = reset,
})

bookarchive.register("SEEN", {
  save = function() return pack(every) end,
  load = function(data) each_key(data, function(k) every[k] = true end) end,
  merge = function(_, secs)
    if secs.SEEN then each_key(secs.SEEN, note_every) end
  end,
})

-- ---------------------------------------------------------------------------------------
-- Prediction

-- The dry runs' line: accept keeps its place (record, offset of the op 0f), line() makes
-- the prediction of it. scene: the scene of the code being run (predict).
local last_rid, last_at, scene_tag
local function accept(s, rid, at)
  if key(s) == nil then return false end
  last_rid, last_at = rid, at
  return true
end
local function line(s)
  local t = last_rid and last_at and text_key(M.place_name(last_rid, last_at, scene_tag))
  return { b = key(s), t = t }
end

-- Keepers: a talk script that reaches one of these menu ops before any line (vm.lua,
-- menus.lua). The weapon shop (4d) sells armour too; there is no other shop op.
local KEEPER = {
  [0x48] = "item",     -- 도구점
  [0x4d] = "weapon",   -- 무기점
  [0x62] = "job",      -- 알선소 board
  [0x35] = "magic",    -- 매직 길드
  [0x34] = "sword",    -- 소드 길드
  [0x4b] = "inn",      -- 여관
  [0x38] = "info",     -- 정보상
}

-- Counter keepers who can also be talked to directly (BOTH_LINES, "scene obj"): the line of
-- the talk script and the counter's both count, unseen while either is.
--   B#14 obj1 누브, A#21 obj1 미리건, D#14 obj8 페이: talked to at the counter and directly.
local BOTH_LINES = { ["B#14 1"] = true, ["A#21 1"] = true, ["D#14 8"] = true }

-- NPCs who also speak when the hero steps on a record away from them (STEP_LINES,
-- "scene obj"): the line of the talk script and the record's both count, unseen while
-- either is. x, y: the record (absent from the scene = only the talk line). line: the
-- block that says the line when it is not the record's own script; while_not: the flag
-- that ends the record (its script's first test), for a line reached through another block.
--   D#34 obj5 폴트: the north gate x 12..19 y 6 (script 0x3ca) sends him to the gate,
--                   where the frame script says 0x18cf; the record stops at flag 0xa06.
--   D#34 obj6 엔리오: the boat x 52..58 y 5 (초기 시나리오 복원, 「내 배에 멋대로 타지 마라」).
local STEP_LINES = {
  ["D#34 5"] = { x = 12, y = 6, line = 0x18cf, while_not = 0xa06 },
  ["D#34 6"] = { x = 52, y = 5 },
}

-- First line of object k's talk script now: line() of it (or nil and the reason), and the
-- keeper kind (KEEPER) when the script opens a shop or guild menu before anything else
-- than lines and memory work (a greeting may come first: a second run passes the lines
-- and answers yes / the first row to a question, as at an information broker).
-- code: the scene's code object (default the current scene's); its talk table is header
-- word 13, one word per object from object 1 on.
local function no_line() return false end
-- Waits a talk script may pass through before its line (E#25 obj3 looks up at the window).
local TALK_PASS = { [0x08] = true, [0x2d] = true, [0x27] = true }
local counter_line, step_line
function M.predict(k, code)
  code = code or G.code
  local t = code.b[26] | code.b[27] << 8
  local script = (code.b[t + 2 * (k - 1)] or 0) | (code.b[t + 2 * (k - 1) + 1] or 0) << 8
  local recs = M.talk_counters(code)[k]
  if script == 0 and not recs then return nil, "no script" end
  scene_tag = code.rid and res.tag(code.rid) or G.tag
  local s, why, op, kind, first
  if script ~= 0 then
    local draws
    s, why, op, draws = G.vm.first_text(code, script, 0x20, accept, LIMIT, nil, TALK_PASS)
    first = s and line(s)
    if op == 0x32 then
      -- the line is drawn by a random number (A#10 obj1): each it can be, unseen while any is
      local all, had = {}, {}
      for roll = 0, draws - 1 do
        local t = G.vm.first_text(code, script, 0x20, accept, LIMIT, nil, TALK_PASS, nil, roll)
        local l = t and line(t)
        if l and not had[l.b] then had[l.b] = true; all[#all + 1] = l end
      end
      if #all > 0 then first = all end
    end
    kind = op and KEEPER[op]
    if not kind then
      local _, op2
      _, _, op2 = G.vm.first_text(code, script, 0x20, no_line, LIMIT, true)
      kind = op2 and KEEPER[op2]
    end
  end
  if recs then
    local kk
    local tag = code.rid and res.tag(code.rid) or ""
    if BOTH_LINES[tag .. " " .. k] then
      kk, why = counter_line(code, k, recs, { first })
      return kk, why, kind
    end
    kk, why = counter_line(code, k, recs)
    return kk, why, kind
  end
  local step = STEP_LINES[(code.rid and res.tag(code.rid) or "") .. " " .. k]
  if step then
    local all = { first }
    step_line(code, step, all)
    if #all > 0 then return all, nil, kind end
  end
  if first then return first, nil, kind end
  return nil, why, kind
end

-- The line of a STEP_LINES record now, added to all.
function step_line(code, spec, all)
  local b = code.b
  local function hdr(k) return (b[2 * k] or 0) | (b[2 * k + 1] or 0) << 8 end
  local room = hdr(1) ~= 0
  local size = room and 10 or 8
  local w14, n = hdr(14), hdr(15)
  for i = 0, n - 1 do
    local p = w14 + size * i
    local q = room and p + 2 or p
    if b[q] == spec.x and b[q + 1] == spec.y then
      local f = spec.while_not
      if f and (mem.r8(0x430 + (f >> 3)) >> (f & 7)) & 1 == 1 then return end
      local script = spec.line or ((b[p + size - 2] or 0) | (b[p + size - 1] or 0) << 8)
      local s = G.vm.first_text(code, script, 0x20, accept, LIMIT)
      if s then all[#all + 1] = line(s) end
      return
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- Counters: shops, guilds, agencies and inns that open from an examine record at the
-- counter (scene header w14 / w15, the table field.lua examine_check reads) rather than
-- from the keeper's talk script; e.g. 필딘 A#14, the sword guild counter x 17..21 y 39
-- (its script open_calls an op 34), the agency counter of A#10 x 13..15 y 42 (op 60).
-- A record is a counter when any path of its script (every branch, calls followed) reaches
-- a menu op (KEEPER, also inside an expression such as an inn's {op 4b}) or op 60 (the
-- agency's job list). The record's direction bits (0x01 up, 0x02 down, 0x04 left, 0x08
-- right: the key that faces the counter) point at where the keeper stands.

local COUNTER_KIND = { [0x60] = "job" }
for op, kind in pairs(KEEPER) do COUNTER_KIND[op] = kind end
-- one kind per record, the menus before the agency's job list
local COUNTER_ORDER = { 0x48, 0x4d, 0x62, 0x35, 0x34, 0x4b, 0x38, 0x60 }

local counter_cache = setmetatable({}, { __mode = "k" })

-- Counters of a scene (code object): { kind, x, y, w, h, dir, rx, ry } (rx / ry only in
-- room scenes, 0x80 bit = any room), from the records whose area is a fixed rectangle.
function M.counters(code)
  local list = counter_cache[code]
  if list then return list end
  list = {}
  local b = code.b
  local function hdr(k) return (b[2 * k] or 0) | (b[2 * k + 1] or 0) << 8 end
  local room = hdr(1) ~= 0
  local size = room and 10 or 8
  local w14, n = hdr(14), hdr(15)
  for i = 0, n - 1 do
    local p = w14 + size * i
    local q = room and p + 2 or p
    local script = (b[p + size - 2] or 0) | (b[p + size - 1] or 0) << 8
    local x, y = b[q] or 0x80, b[q + 1] or 0x80
    if script ~= 0 and x & 0x80 == 0 and y & 0x80 == 0 then
      local ok, ops = pcall(G.vm.ops_reached, code, { script })
      local kind
      if ok then
        for _, op in ipairs(COUNTER_ORDER) do
          if ops[op] then kind = COUNTER_KIND[op]; break end
        end
      end
      if kind then
        list[#list + 1] = { kind = kind, x = x, y = y, w = math.max(b[q + 4] or 1, 1),
                            h = math.max(b[q + 5] or 1, 1), dir = (b[q + 3] or 0) & 15,
                            rx = room and b[p] or nil, ry = room and b[p + 1] or nil }
      end
    end
  end
  counter_cache[code] = list
  return list
end

-- How far the cell (x, y) lies beyond counter c in its direction (up to 7 cells, across
-- its width give or take 2), or nil.
local function beyond(c, x, y)
  local dir = c.dir ~= 0 and c.dir or 15
  local d
  local across_x = x >= c.x - 2 and x < c.x + c.w + 2
  local across_y = y >= c.y - 2 and y < c.y + c.h + 2
  if dir & 1 ~= 0 and across_x and y < c.y and y >= c.y - 7 then d = c.y - y end
  if dir & 2 ~= 0 and across_x and y >= c.y + c.h and y < c.y + c.h + 7 then d = y - c.y - c.h + 1 end
  if dir & 4 ~= 0 and across_y and x < c.x and x >= c.x - 7 then d = c.x - x end
  if dir & 8 ~= 0 and across_y and x >= c.x + c.w and x < c.x + c.w + 7 then d = x - c.x - c.w + 1 end
  return d
end

-- The keeper of each counter among the shown objects objs (list of { x, y, kind }); in a
-- room scene objs are those of room `room` (ry * 16 + rx) and only its counters count.
-- A counter that has a keeper of its kind within 6 cells adds nothing; otherwise the
-- nearest object without a kind standing up to 7 cells beyond the counter in its
-- direction (and across the counter's width, give or take 2 cells) gets the counter's
-- kind (o.kind, o.counter = true). With no such object, a mark of its own at the
-- counter's centre: returned as a list of { x, y, kind, room }.
local function keeper_at(c, objs)
  for _, o in ipairs(objs) do
    if o.kind == c.kind and o.x >= c.x - 6 and o.x < c.x + c.w + 6
       and o.y >= c.y - 6 and o.y < c.y + c.h + 6 then
      return o
    end
  end
  local best, bd
  for _, o in ipairs(objs) do
    if not o.kind then
      local d = beyond(c, o.x, o.y)
      if d and (not bd or d < bd) then best, bd = o, d end
    end
  end
  if best then best.kind, best.counter = c.kind, true end
  return best
end

function M.place_counters(code, objs, room)
  local extra = {}
  for _, c in ipairs(M.counters(code)) do
    local here = not c.rx or (room and (c.rx & 0x80 ~= 0 or c.rx == room % 16)
                              and (c.ry & 0x80 ~= 0 or c.ry == room // 16))
    if here and not keeper_at(c, objs) then
      extra[#extra + 1] = { x = c.x + (c.w - 1) // 2, y = c.y + (c.h - 1) // 2, kind = c.kind, room = room }
    end
  end
  return extra
end

-- ---------------------------------------------------------------------------------------
-- Talk counters: examine records that need the examine key (flag bit 0x20) and whose
-- script, on any path (calls followed), speaks as an object (op 12 k) that stands in the
-- scene's object table beyond the record in its direction (beyond). Such a keeper is
-- talked to over the counter, so its line is the record's: e.g. 뉴보른 B#2, the bar
-- counter x 61..70 y 46 speaks as obj 34, whose own talk script is only reached from
-- behind the counter. A record that speaks as an object standing elsewhere (a chest whose
-- opening the owner remarks on) is not a counter.
--
-- Not counter keepers although a record speaks as them (NOT_COUNTER, "scene obj"): they
-- keep their talk script's lines.
--   D#3 obj5  카라무스 선생: the desk record at x 105..107 y 22 is not a counter.
--   A#16 obj2 사서관: the hero can walk round behind the desk (x 81..85 y 19) and talk
--             to him there.
local NOT_COUNTER = { ["D#3 5"] = true, ["A#16 2"] = true }

-- Keepers only reached through a step-on record (flag 0x10) that speaks as them
-- (STEP_TALK, "scene obj"): the record stops the hero before he can stand next to the
-- keeper, so its line counts as the keeper's, like a counter's.
--   C#28 obj7 나콜: x 108 y 15..18 (script 0x500, 「이 앞은 관계자 이외에는 출입금지야」),
--   C#29 obj10 나콜: x 108 y 15..18 (script 0x5cd).
local STEP_TALK = { ["C#28 7"] = true, ["C#29 10"] = true }

local talk_cache = setmetatable({}, { __mode = "k" })

-- Object index -> list of { script, x, y, w, h } of the records it is talked to by.
function M.talk_counters(code)
  local map = talk_cache[code]
  if map then return map end
  map = {}
  local b = code.b
  local function hdr(k) return (b[2 * k] or 0) | (b[2 * k + 1] or 0) << 8 end
  local room = hdr(1) ~= 0
  local size = room and 10 or 8
  local ot, nobj = hdr(10), hdr(11) - 1
  local w14, n = hdr(14), hdr(15)
  for i = 0, n - 1 do
    local p = w14 + size * i
    local q = room and p + 2 or p
    local script = (b[p + size - 2] or 0) | (b[p + size - 1] or 0) << 8
    local x, y, fl = b[q] or 0x80, b[q + 1] or 0x80, b[q + 3] or 0
    if script ~= 0 and fl & 0x30 ~= 0 and x & 0x80 == 0 and y & 0x80 == 0 then
      local c = { script = script, x = x, y = y, w = math.max(b[q + 4] or 1, 1),
                  h = math.max(b[q + 5] or 1, 1), dir = fl & 15 }
      local ok, seen = pcall(G.vm.walk, code, { script })
      if ok then
        local done = {}
        for a, nxt in pairs(seen) do
          local k = b[a + 1]
          if nxt and b[a] == 0x12 and not done[k] and k >= 1 and k <= nobj then
            done[k] = true
            local o = ot + 6 * (k - 1)
            local tag = code.rid and res.tag(code.rid) or ""
            local sk = tag .. " " .. k
            if (fl & 0x20 ~= 0 and beyond(c, b[o] or 0, b[o + 1] or 0) and not NOT_COUNTER[sk])
               or (fl & 0x10 ~= 0 and STEP_TALK[sk]) then
              map[k] = map[k] or {}
              table.insert(map[k], c)
            end
          end
        end
      end
    end
  end
  talk_cache[code] = map
  return map
end

-- Waits, redraws and sound a counter record may pass through before its line (the
-- camera scroll of 보른 B#0 / 뉴보른 B#2: op 2c, eval, op 4f in a loop).
local COUNTER_PASS = { [0x4f] = true, [0x2d] = true, [0x27] = true, [0x08] = true,
                       [0x1a] = true, [0x42] = true }

-- First line of object k's counter records now: the hero put on the record's cell nearest
-- to k (a record may check that the hero stands in front of the keeper, as 누브 B#14).
-- all: the first line of every record, a list (BOTH_LINES).
function counter_line(code, k, recs, all)
  local a = 0x20 + 16 * k
  local ox, oy = mem.r8(a), mem.r8(a + 1)
  local hero = mem.read(0x20, 2)
  local why = "end"
  for _, c in ipairs(recs) do
    mem.w8(0x20, math.min(math.max(ox, c.x), c.x + c.w - 1))
    mem.w8(0x21, math.min(math.max(oy, c.y), c.y + c.h - 1))
    local s, w = G.vm.first_text(code, c.script, 0x20, accept, LIMIT, nil, COUNTER_PASS)
    mem.write(0x20, hero)
    if s and not all then return line(s) end
    if s then all[#all + 1] = line(s) end
    why = w or why
  end
  if all and #all > 0 then return all end
  return nil, why
end

-- Object k of the scene (default the current one) is talked to over a counter.
function M.counter_keeper(k, code)
  return M.talk_counters(code or G.code)[k] ~= nil
end

-- ---------------------------------------------------------------------------------------
-- Companions: an object drawn with a party member's field sheet (DATA12 #16..#28, word
-- table ds:0x25FA by character number) is that member standing in the field as an NPC
-- (before joining, or while away from the party). The object's bank (+5) falls in an
-- entry of the scene's tile lists (entrance records: 0x24 / 14 bytes, room scenes 0x26 /
-- 12 bytes, the list offset in the 4th word from the end; entries slot, count, resource
-- up to 0xFF) whose resource is such a sheet. Entries of resources 0..3 (the party's
-- slots: the player and the members in the party) do not count.

local party_cache = setmetatable({}, { __mode = "k" })

-- Bank -> character number of the party field sheets in the scene's tile lists.
local function party_banks(code)
  local map = party_cache[code]
  if map then return map end
  map = {}
  local sheet = {}
  for c = 0, 12 do sheet[mem.r16(0x25fa + 2 * c)] = c end
  local b, n = code.b, code.n
  local function u16(o) return (b[o] or 0) | (b[o + 1] or 0) << 8 end
  local room = u16(2) ~= 0
  local size, base = room and 12 or 14, room and 0x26 or 0x24
  local lim, k = n, 0
  while base + (k + 1) * size <= lim do
    local e = base + k * size
    local tl, fl = u16(e + size - 4), u16(e + size - 2)
    if not (tl > 0x24 and tl < n and fl > 0x24 and fl < n) then break end
    lim = math.min(lim, tl, fl)
    local o = tl
    while o + 4 <= n and b[o] ~= 0xff do
      local slot, cnt, rid = b[o], b[o + 1], u16(o + 2)
      local c = rid >= 4 and sheet[rid]
      if c then
        for bank = slot, slot + cnt - 1 do
          if map[bank] == nil then map[bank] = c end
        end
      end
      o = o + 4
    end
    k = k + 1
  end
  party_cache[code] = map
  return map
end

-- Companions waiting to be hired (a town's tavern or inn): drawn from a sheet of the scene
-- (e.g. 필딘 A#10 objects 1..3, bank 4 = DATA12 #325), not the party sheets, shown by the
-- init script while the character's place ([668+c], op 4c) is this town. Their talk script
-- reaches op 4e (join) of that character, in the scene or an op 5f sub-script shared by the
-- tavern's objects; when it reaches the joins of several characters the one it stores in
-- ds:0xB15 (op 04 "cb 15 c 72") before calling the sub-script is the one.

local hire_cache = setmetatable({}, { __mode = "k" })
local sub_joins = {}             -- sub-script rid -> { [character] = true }

local function joins_of(c, roots, set, b15, depth)
  local ok, seen = pcall(G.vm.walk, c, roots)
  if not ok then return end
  local b = c.b
  for a, nxt in pairs(seen) do
    if nxt then
      local op = b[a]
      if op == 0x4e then set[b[a + 1]] = true
      elseif op == 0x5f and depth < 4 then
        local rid = b[a + 1] | b[a + 2] << 8
        local sj = sub_joins[rid]
        if not sj then
          sj = {}
          sub_joins[rid] = sj
          local sub = G.subscript_peek(rid)
          if sub then joins_of(sub, { 0 }, sj, nil, depth + 1) end
        end
        for ch in pairs(sj) do set[ch] = true end
      elseif op == 0x04 and b15 and b[a + 1] == 0xcb and b[a + 2] == 0x15 and b[a + 4] == 0x72
             and b[a + 3] < 0x60 then
        b15[b[a + 3]] = true
      end
    end
  end
end

-- Object -> character of the hire objects of a scene.
local function hire_objects(code)
  local map = hire_cache[code]
  if map then return map end
  map = {}
  local b = code.b
  local function u16(o) return (b[o] or 0) | (b[o + 1] or 0) << 8 end
  local t, n = u16(26), u16(22) - 1
  for k = 1, n do
    local script = u16(t + 2 * (k - 1))
    if script ~= 0 and script < code.n then
      local set, b15 = {}, {}
      joins_of(code, { script }, set, b15, 0)
      local only, count = nil, 0
      for ch in pairs(set) do only, count = ch, count + 1 end
      if count > 1 then
        only, count = nil, 0
        for ch in pairs(b15) do
          if set[ch] then only, count = ch, count + 1 end
        end
      end
      if count == 1 then map[k] = only end
    end
  end
  hire_cache[code] = map
  return map
end

-- A character who can be asked to join only from a point of the story on: the flag set
-- then. Until it is set he is marked as any other person. 가웨인 (0xB): his talk at F#10
-- offers the join under flag 0xD2F, set by the talk there on coming back to 브리작.
local JOINS_FROM = { [0xb] = 0xd2f }

-- Party members drawn in a scene only for its event, never to be talked into joining:
-- marked as any other person. 봉인의 땅 G#9: 마일 (1) of the event there. 루티스 (10) and
-- 미첼 (12) join only through the story, so they are never marked.
local EVENT_ONLY = { ["G#9"] = { [1] = true } }
local NEVER_HIRED = { [10] = true, [12] = true }

-- Character number of the party member object k of the scene (default the current one)
-- stands for (drawn with a party sheet, or waiting to be hired), or nil.
function M.companion(k, code)
  code = code or G.code
  local c = party_banks(code)[mem.r8(0x20 + 16 * k + 5)] or hire_objects(code)[k]
  local from = c and JOINS_FROM[c]
  if from and not G.vm.flag(from) then return nil end
  local only = c and EVENT_ONLY[res.tag(code.rid or 0)]
  if only and only[c] or c and NEVER_HIRED[c] then return nil end
  return c
end

-- Keys of all objects (index -> key or false), worked out again when the scene or the
-- state after the object table (ds:0x420..0xAFF: flags, variables, items, party, jobs)
-- has changed.
local cache_code, cache_state, cache
M.why = {}                       -- index -> reason of the last run without a key
M.kinds = {}                     -- index -> keeper kind of the last run (talk script)

function M.predictions()
  local state = mem.read(0x420, 0xb00 - 0x420)
  if cache and cache_code == G.code and cache_state == state then return cache end
  cache, M.why, M.kinds = {}, {}, {}
  local all = mem.read(0, 0x10000)          -- the whole of ds back after all the runs
  for k = 1, G.field.count() - 1 do
    local kk, why, kind = M.predict(k)
    cache[k] = kk or false
    M.why[k], M.kinds[k] = why, kind
  end
  mem.write(0, all)
  cache_code, cache_state = G.code, state
  return cache
end

-- Keeper kinds of the current scene's shown objects, the counters' keepers included, and
-- the counters' own marks (place_counters), worked out again when the predictions or the
-- objects' places and shown bits have changed. In a room scene only the current room's
-- objects take part.
local place_pred, place_objs, place_kinds, place_extra

local function placed()
  local pred = M.predictions()
  local n = G.field.count() - 1
  local parts = {}
  for k = 1, n do
    local a = G.field.obj(k)
    parts[k] = string.char(mem.r8(a), mem.r8(a + 1), mem.r8(a + 0xc) & 0x80)
  end
  if G.room_based then parts[n + 1] = string.char(mem.r8(6), mem.r8(7)) end
  local key = table.concat(parts)
  if place_kinds and place_pred == pred and place_objs == key then return place_kinds, place_extra end
  local objs, by = {}, {}
  local room = G.room_based and mem.r8(7) * 16 + mem.r8(6) or nil
  local sx, sy = mem.r8(0), mem.r8(1)
  for k = 1, n do
    local a = G.field.obj(k)
    local x, y = mem.r8(a), mem.r8(a + 1)
    local inside = not room or (x >= sx and x < sx + 32 and y >= sy and y < sy + 16)
    if mem.r8(a + 0xc) & 0x80 == 0 and inside then
      local o = { x = x, y = y, kind = M.kinds[k] }
      objs[#objs + 1] = o
      by[k] = o
    end
  end
  local extra = M.place_counters(G.code, objs, room)
  place_kinds = {}
  for k = 1, n do place_kinds[k] = by[k] and by[k].kind or M.kinds[k] end
  place_pred, place_objs, place_extra = pred, key, extra
  return place_kinds, place_extra
end

-- Keeper kind of object k ("item", "weapon", ...), or nil.
function M.keeper(k)
  local kinds = placed()
  return kinds[k]
end

-- Marks of counters with no keeper standing at them: { x, y, kind, room }.
function M.counter_marks()
  local _, extra = placed()
  return extra
end

-- Object k would say a line not seen yet if talked to now (it can be talked to: +C bit
-- 0x20 clear, or it is talked to over a counter).
function M.unseen(k)
  local p = M.predictions()[k]
  if not p then return false end
  if mem.r8(G.field.obj(k) + 0xc) & 0x20 ~= 0 and not M.counter_keeper(k) then return false end
  return M.unheard(p)
end

return M
