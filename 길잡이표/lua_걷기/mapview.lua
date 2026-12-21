-- Map browser (remaster): V on the field shows the whole map of the current scene over the
-- screen and pages through the scenes joined to it; V again (or Esc at the first scene)
-- closes it. While it is open the game does not run (main.lua update() does not resume the
-- game), and nothing of the game is changed, so closing it goes on exactly where it was.
--
-- Scenes joined to a scene:
--   * the targets of the op 14 in its exit scripts (header words 14 / 15, the exit records
--     as warp.lua reads them, every branch of the script), ordered by the side of the
--     map the exit is on (북 남 서 동, 안 = an exit inside the map such as a door);
--   * the other scenes of the same place (header word 16), e.g. the sewers and houses of a
--     town, which are scenes of their own.
-- Up / down choose a row and show that scene; Enter makes it the scene whose joined scenes
-- are listed; Esc goes back to the scene listed before.
--
-- Map: the browsed scene loaded apart from the game's scene (preview.load: map, tiles,
-- map pack) and drawn whole without sprites (preview.render). Scrolling scenes show the
-- cells the camera can reach from any entrance (the camera ranges of the entrance records
-- plus the 32x16 window); room scenes show every room of the room table at its place in
-- the 16x16 grid, each its 32x16 screen of the map.
--
-- Objects: the current scene shows the objects as they are (as the minimap). Other scenes
-- are set up in memory as entering them would (game.lua load_scene: the object table,
-- local flags cleared, then the init script and the script after loading, and in room
-- scenes the room-enter script for each room) with vm.setup_run, which runs only the
-- memory ops; the whole of ds is copied before and put back after. Their talk scripts
-- are then run dry like the minimap's (seen.predict; a keeper talked to over a counter by
-- the counter's examine record). Marks: green = the line it would say now has not been seen, light blue = seen or not known, a glyph of its kind = a keeper
-- (shop, guild, agency, inn, information broker; also the keeper at a counter whose
-- examine record opens the menu, or the counter itself, seen.place_counters), red = the
-- player, a figure = a party member standing as an NPC (seen.companion; green edge = a line
-- not seen), a chest = a treasure chest not opened yet (lua/chests.lua: its script run dry
-- on the play's flags after the set-up; a chest drawn as an object has no dot of its own).
-- The rows give the number of green marks of each scene, companions included.
--
-- Exits (corner.exit_arrows): a white arrow on each exit open as the flags stand now,
-- pointing the way out (a door glyph on a door inside the map), with the names of the
-- scenes it leads into beside it.
--
-- Job guide (lua/jobguide.lua, when 의뢰 길잡이 is on and a job is taken): the blue '!'
-- of the minimap over the browsed scene too: on the place to go to when it is in that
-- scene, otherwise on its exits toward the next scene of the shortest way from it; the
-- rows of the scenes that way leads into (or that hold a place to go to) have a '!' too.
-- Main story guide (lua/mainguide.lua, when 메인 길잡이 is on): its red '!' the same way
-- (right of a blue one it would cover), and the line of its step under the map, which is
-- drawn 20 pixels shorter for it. Glossary guide (lua/glossguide.lua, 사전 대사 마커): a
-- green '!' on the places in the browsed scene where a glossary line not heard yet is
-- heard now.

local vm = require("vm")
local corner = require("corner")
local warp = require("warp")
local fixes = require("fixes")
local NAMES = require("scene_names")

local M = {}
local G
local K = require("lang").K
local r8, w8, w16 = mem.r8, mem.w8, mem.w16

local LIMIT = 20000              -- ops per set-up run
local PPC = 8                    -- picture pixels per map cell (preview.render)

local COL = {
  back = 0x000000, frame = 0xffffff, hero = 0xff4020, npc = 0x40e0ff, unseen = 0x30c040,
  panel = 0x101828, cursor = 0x4060a0, dim = 0x303848, edge = 0x000000,
}
-- keepers: the minimap's glyphs in the colours it asks the palette for
local GLYPHS = corner.GLYPHS
for kind in pairs(GLYPHS) do
  local c = corner.WANT[corner.GLYPH_COLOUR[kind] or kind]
  COL[kind] = c[1] << 16 | c[2] << 8 | c[3]
end

function M.init(game) G = game end

local function u16(s, o) return s:byte(o + 1) | s:byte(o + 2) << 8 end

-- Name of scene rid from lua/scene_names.lua (cp949), or nil.
local function scene_name(rid)
  local n = NAMES[res.tag(rid)]
  return n and K(n) or nil
end

-- ---------------------------------------------------------------------------------------
-- Scenes

local index                      -- { order = {rid...}, place = {rid -> place}, by_place = {place -> {rid...}} }

local function scene_index()
  if index then return index end
  index = { order = {}, place = {}, by_place = {} }
  for _, tag in ipairs(scene.list()) do
    local s = res.get(tag)
    if s and #s > 0x24 then
      local rid = res.id(tag)
      local place = u16(s, 32)
      index.order[#index.order + 1] = rid
      index.place[rid] = place
      local l = index.by_place[place] or {}
      l[#l + 1] = rid
      index.by_place[place] = l
    end
  end
  return index
end

-- Entrance records (scene.cpp parse_entrances): camera ranges of a scrolling scene. The
-- records end at their first list; where a mod put the lists at the end of the scene (C#28)
-- at the first one whose range is none (a side of the map is at most 128 cells).
local function entrances(s, room)
  local sz, base = room and 12 or 14, room and 0x26 or 0x24
  local list, lim = {}, #s
  local k = 0
  while base + (k + 1) * sz <= lim do
    local e = base + k * sz
    local tl, fl = u16(s, e + sz - 4), u16(s, e + sz - 2)
    if not (tl > 0x24 and tl < #s and fl > 0x24 and fl < #s) then break end
    lim = math.min(lim, tl, fl)
    if not room then
      local r = { x_min = s:byte(e + 7) & 0x7f, x_max = s:byte(e + 8),
                  y_min = s:byte(e + 9) & 0x7f, y_max = s:byte(e + 10) }
      if r.x_min > r.x_max or r.x_max > 127 or r.y_min > r.y_max or r.y_max > 127 then break end
      list[#list + 1] = r
    end
    k = k + 1
  end
  return list
end

-- Room table (header word 1): screen of room (rx, ry) or nil.
local function room_screens(s)
  local rt = res.get(u16(s, 2))
  if not rt or #rt < 2560 then return {} end
  local t = {}
  for ry = 0, 15 do
    for rx = 0, 15 do
      local b = rt:byte((ry * 16 + rx) * 10 + 1)
      if b & 0x80 == 0 then t[ry * 16 + rx] = b & 0x1f end
    end
  end
  return t
end

local data_cache = {}

-- Scene record rid: code, kind, area shown, rooms, exits { rid, side }.
local function scene_data(rid)
  local d = data_cache[rid]
  if d then return d end
  local tag = res.tag(rid)
  local s = res.get(rid)
  if not s then return nil end
  s = fixes.code(tag, s, G.log)
  local room = u16(s, 2) ~= 0
  d = { rid = rid, tag = tag, place = u16(s, 32), room = room, code = vm.code_from_string(s, rid) }
  if room then
    d.rooms = room_screens(s)
    local rx0, ry0, rx1, ry1 = 16, 16, -1, -1
    for i in pairs(d.rooms) do
      local rx, ry = i % 16, i // 16
      rx0, ry0, rx1, ry1 = math.min(rx0, rx), math.min(ry0, ry), math.max(rx1, rx), math.max(ry1, ry)
    end
    d.grid = rx1 >= 0 and { rx0 = rx0, ry0 = ry0, nx = rx1 - rx0 + 1, ny = ry1 - ry0 + 1 } or nil
  else
    local x0, y0, x1, y1 = 128, 80, -1, -1
    for _, e in ipairs(entrances(s, false)) do
      x0, y0 = math.min(x0, e.x_min), math.min(y0, e.y_min)
      x1, y1 = math.max(x1, e.x_max + 31), math.max(y1, e.y_max + 15)
    end
    if x1 < 0 then x0, y0, x1, y1 = 0, 0, 127, 79 end
    x1, y1 = math.min(x1, 127), math.min(y1, 79)
    d.area = { x0 = x0, y0 = y0, w = x1 - x0 + 1, h = y1 - y0 + 1 }
  end
  -- exits: every op 14 reached from an exit record's script
  d.exits = {}
  local w14, n = u16(s, 28), u16(s, 30)
  local size = room and 10 or 8
  local c = d.code
  for k = 0, n - 1 do
    local p = w14 + size * k
    if p + size <= #s then
      local ok, seen = pcall(vm.walk, c, { u16(s, p + size - 2) })
      if ok then
        local pos = warp.exit_position(s, p, room)
        local offs = {}
        for a, nxt in pairs(seen) do
          if nxt and c.b[a] == 0x14 then offs[#offs + 1] = a end
        end
        table.sort(offs)
        for _, a in ipairs(offs) do
          d.exits[#d.exits + 1] = { rid = c.b[a + 2] | c.b[a + 3] << 8, pos = pos,
                                    rx = room and s:byte(p + 1) or nil, ry = room and s:byte(p + 2) or nil }
        end
      end
    end
  end
  data_cache[rid] = d
  return d
end

-- Side of the map an exit is on.
local function side_of(d, e)
  if d.room then
    local g = d.grid
    if not g or not e.rx or e.rx & 0x80 ~= 0 or e.ry & 0x80 ~= 0 then return "" end
    local rx, ry = e.rx - g.rx0, e.ry - g.ry0
    if g.ny > 1 and ry == 0 then return "북" end
    if g.ny > 1 and ry == g.ny - 1 then return "남" end
    if g.nx > 1 and rx == 0 then return "서" end
    if g.nx > 1 and rx == g.nx - 1 then return "동" end
    return "안"
  end
  local p, a = e.pos, d.area
  if not p then return "" end
  local near = 2
  if p.open_y or p.y - a.y0 <= near then
    if not p.open_y then return "북" end
  end
  if not p.open_y and a.y0 + a.h - 1 - p.y <= near then return "남" end
  if not p.open_x and p.x - a.x0 <= near then return "서" end
  if not p.open_x and a.x0 + a.w - 1 - p.x <= near then return "동" end
  return "안"
end

-- ---------------------------------------------------------------------------------------
-- Names of the rows
--
-- The base of a scene's name is its place name (header w16), the name the save screen
-- shows there (save.lua store_place_name). The maps of a place that lie side by side, each
-- joined to the next by exits on facing sides of both maps (A's exit on its north side
-- leads into B and B's on its south side back into A: B is north of A; a door or stairs
-- inside a map, 안, does not count), are laid out on a grid, and each is named by its own
-- place in that layout: the direction before the place name (북필딘 = the north map of
-- 필딘). The direction is the shortest that tells it from the others: the row (북 / 남,
-- 중앙 between) or the column (서 / 동) when that alone is its own, else both (북서), 중앙
-- for the middle. The versions of a map (map codes differing in the last digit) take the
-- place of the map. A place whose maps do not make one layout (two maps in one cell, links
-- that disagree, or several groups not joined by sides) gets no directions.
-- A scene with a name in lua/scene_names.lua (a palace, library, harbour, temple ... that
-- fills a map of its own) keeps it and only gives its place in the layout; the others
-- (buildings, rooms, event and ending scenes) show the place name.

-- Scenes keeping their name in lua/scene_names.lua though they lie beside other maps of
-- their place, and left out of its layout: the hut 전망 좋은 오두막, and the shop street,
-- mansion and factory of 기아, which are named as buildings of their own.
local KEEP_NAME = { ["A#4"] = true, ["A#5"] = true, ["A#6"] = true,
                    ["C#21"] = true, ["C#22"] = true, ["C#28"] = true, ["C#29"] = true }

-- Towns whose streets span several maps (place numbers, header w16): 필딘, 바로아, 세타,
-- 기아, 브리작, 키트, 수도원, 발크드, 가든힐.
local TOWNS = { [2] = true, [6] = true, [7] = true, [8] = true, [10] = true, [12] = true,
                [15] = true, [16] = true, [17] = true }

local OPPOSITE = { ["북"] = "남", ["남"] = "북", ["서"] = "동", ["동"] = "서" }
local STEP = { ["북"] = { 0, -1 }, ["남"] = { 0, 1 }, ["서"] = { -1, 0 }, ["동"] = { 1, 0 } }

-- Map code of scene d (header w17: the first name of the name table).
local function map_code(d)
  local b = d.code.b
  local o = b[34] | b[35] << 8
  local t = {}
  while b[o] and b[o] ~= 0 do t[#t + 1] = string.char(b[o]); o = o + 1 end
  return table.concat(t)
end

local layouts = {}               -- place -> { prefix = {rid -> dir}, why = {rid -> text}, odd = text }

local function place_layout(place)
  local L = layouts[place]
  if L then return L end
  L = { prefix = {}, why = {}, map = {}, links = {} }
  layouts[place] = L
  -- maps: the place's scenes by map code without its last digit
  local group, members, keys, data = {}, {}, {}, {}
  for _, rid in ipairs(scene_index().by_place[place] or {}) do
    local ok, d = pcall(scene_data, rid)
    if ok and d and not KEEP_NAME[d.tag] then
      local code = map_code(d)
      local k = #code > 1 and code:sub(1, -2) or d.tag
      if not members[k] then members[k] = {}; keys[#keys + 1] = k end
      table.insert(members[k], rid)
      group[rid], data[rid], L.map[rid] = k, d, k
    end
  end
  -- sides[a][b]: the sides of the exits of map a into map b
  local sides = {}
  for _, k in ipairs(keys) do
    for _, rid in ipairs(members[k]) do
      local d = data[rid]
      for _, e in ipairs(d.exits) do
        local k2 = group[e.rid]
        if k2 and k2 ~= k then
          sides[k] = sides[k] or {}
          sides[k][k2] = sides[k][k2] or {}
          sides[k][k2][side_of(d, e)] = true
        end
      end
    end
  end
  local function only(set)
    local one
    for s in pairs(set or {}) do
      if one then return nil end
      one = s
    end
    return one
  end
  local adj = {}
  for _, a in ipairs(keys) do
    adj[a] = {}
    for _, b in ipairs(keys) do
      local s = only(sides[a] and sides[a][b])
      if s and OPPOSITE[s] and only(sides[b] and sides[b][a]) == OPPOSITE[s] then
        adj[a][#adj[a] + 1] = { b, s }
      end
    end
  end
  -- components of the side links, each laid out from its first map
  local comps, done = {}, {}
  for _, k in ipairs(keys) do
    if not done[k] and #adj[k] > 0 then
      local pos, queue, bad = { [k] = { 0, 0 } }, { k }, nil
      done[k] = true
      local comp = { pos = pos, list = { k } }
      while #queue > 0 do
        local a = table.remove(queue, 1)
        for _, l in ipairs(adj[a]) do
          local b, s = l[1], l[2]
          local x, y = pos[a][1] + STEP[s][1], pos[a][2] + STEP[s][2]
          if pos[b] then
            if pos[b][1] ~= x or pos[b][2] ~= y then bad = bad or (a .. " " .. b) end
          else
            pos[b] = { x, y }
            done[b] = true
            comp.list[#comp.list + 1] = b
            queue[#queue + 1] = b
          end
        end
      end
      local cell = {}
      for _, m in ipairs(comp.list) do
        local c = pos[m][1] .. "," .. pos[m][2]
        if cell[c] then bad = bad or (cell[c] .. " " .. m) end
        cell[c] = m
      end
      comp.bad = bad
      comps[#comps + 1] = comp
    end
  end
  local function tags(k)
    local t = {}
    for _, rid in ipairs(members[k]) do t[#t + 1] = res.tag(rid) end
    return table.concat(t, " ")
  end
  for _, k in ipairs(keys) do
    for _, l in ipairs(adj[k]) do
      L.links[k] = (L.links[k] and L.links[k] .. " " or "") .. l[2] .. " " .. tags(l[1])
    end
  end
  -- Only towns get directions; caves, paths, roads, ships and the like are named by the
  -- place alone, as are 코르나, 대계곡, 봉인의땅 and 기아광산.
  if not TOWNS[place] then
    if #comps > 0 then L.odd = "마을이 아님" end   -- lang: dev
    return L
  end
  if #comps == 0 then return L end
  if #comps > 1 then
    local t = {}
    for _, c in ipairs(comps) do
      local m = {}
      for _, k in ipairs(c.list) do m[#m + 1] = tags(k) end
      t[#t + 1] = table.concat(m, " ")
    end
    L.odd = "방향으로 이어진 묶음이 " .. #comps .. "개로 떨어짐: " .. table.concat(t, " / ")   -- lang: dev
    return L
  end
  local c = comps[1]
  if c.bad then
    local a, b = c.bad:match("^(%S+) (%S+)$")
    L.odd = "한 칸에 두 지도이거나 출구 방향이 서로 안 맞음: " .. tags(a) .. " / " .. tags(b)   -- lang: dev
    return L
  end
  local x0, y0, x1, y1 = math.huge, math.huge, -math.huge, -math.huge
  for _, k in ipairs(c.list) do
    local p = c.pos[k]
    x0, y0, x1, y1 = math.min(x0, p[1]), math.min(y0, p[2]), math.max(x1, p[1]), math.max(y1, p[2])
  end
  local function row(y)
    if y0 == y1 then return "" end
    return y == y0 and "북" or y == y1 and "남" or "중앙"
  end
  local function col(x)
    if x0 == x1 then return "" end
    return x == x0 and "서" or x == x1 and "동" or "중앙"
  end
  local nrow, ncol = {}, {}
  for _, k in ipairs(c.list) do
    local r, q = row(c.pos[k][2]), col(c.pos[k][1])
    nrow[r] = (nrow[r] or 0) + 1
    ncol[q] = (ncol[q] or 0) + 1
  end
  for _, k in ipairs(c.list) do
    local r, q = row(c.pos[k][2]), col(c.pos[k][1])
    local pre
    if r ~= "" and nrow[r] == 1 then pre = r
    elseif q ~= "" and ncol[q] == 1 then pre = q
    else
      pre = (r == "중앙" and "" or r) .. (q == "중앙" and "" or q)
      if pre == "" then pre = "중앙" end
    end
    for _, rid in ipairs(members[k]) do L.prefix[rid] = pre end
  end
  L.count = #c.list
  -- A direction tells the town's maps apart: with one map left without a name of its own
  -- (lua/scene_names.lua), that one is the town itself (브리작 beside 브리작 선착장).
  local bare = {}
  for _, k in ipairs(c.list) do
    for _, rid in ipairs(members[k]) do
      if not scene_name(rid) then bare[k] = true end
    end
  end
  local n = 0
  for _ in pairs(bare) do n = n + 1 end
  if n < 2 then
    L.prefix = {}
    L.odd = "이름 없는 지도가 하나뿐"   -- lang: dev
  end
  return L
end

-- A side prefix ("북", "북서", "중앙") as game text: each direction a word of its own.
local function dir_text(pre)
  if pre == "중앙" or pre == "안" then return K(pre) end
  local t = {}
  for _, c in utf8.codes(pre) do t[#t + 1] = K(utf8.char(c)) end
  return table.concat(t)
end

-- Name of the row of scene rid (cp949), without the tag.
local function scene_label(rid)
  local own = scene_name(rid)
  if own then return own end
  local place = scene_index().place[rid] or 0
  local pre = place_layout(place).prefix[rid]
  if pre then return dir_text(pre) .. G.place_name(place) end
  return G.place_name(place)
end

-- ---------------------------------------------------------------------------------------
-- Objects of a scene: { x, y, unseen, keeper, party, room = ry * 16 + rx or nil }

local mark_cache = {}

local function predict(k, code)
  local a = 0x20 + 16 * k
  local kk, _, kind = G.seen.predict(k, code)
  local talk = r8(a + 0xc) & 0x20 == 0 or G.seen.counter_keeper(k, code)
  local unseen = kk and talk and G.seen.unheard(kk) or false
  return unseen, kind
end

local function shown_objects(list, code, room)
  for k = 1, r8(0x420) - 1 do
    local a = 0x20 + 16 * k
    if r8(a + 0xc) & 0x80 == 0 and not G.chests.is_object(code, k, r8(a), r8(a + 1)) then
      local unseen, kind = predict(k, code)
      list[#list + 1] = { x = r8(a), y = r8(a + 1), unseen = unseen, keeper = kind,
                          party = G.seen.companion(k, code), room = room }
    end
  end
end

-- Counters (seen.place_counters) of the marks of one scene or room: the keeper standing at
-- a counter takes its kind, a counter with none gets a mark of its own.
local function add_counters(list, code, room)
  for _, o in ipairs(list) do o.kind = o.keeper end
  local extra = G.seen.place_counters(code, list, room)
  for _, o in ipairs(list) do o.keeper = o.kind end
  for _, m in ipairs(extra) do
    list[#list + 1] = { x = m.x, y = m.y, unseen = false, keeper = m.kind, room = room }
  end
end

-- Unopened chests (lua/chests.lua) of the scene or room as memory is set up now.
local function add_chests(list, code, room)
  for _, m in ipairs(G.chests.room_marks(code, room)) do
    list[#list + 1] = { x = m.x, y = m.y, chest = m.item, room = room }
  end
end

-- The current scene: the objects as they are (the current room of a room scene).
local function live_marks()
  local list = {}
  local room = G.room_based and r8(7) * 16 + r8(6) or nil
  for k = 1, G.field.count() - 1 do
    local a = G.field.obj(k)
    if r8(a + 0xc) & 0x80 == 0 then
      local x, y = r8(a), r8(a + 1)
      local inside = not G.chests.is_object(G.code, k, x, y)
      if room and inside then inside = x >= r8(0) and x < r8(0) + 32 and y >= r8(1) and y < r8(1) + 16 end
      if inside then
        list[#list + 1] = { x = x, y = y, unseen = G.seen.unseen(k), keeper = G.seen.keeper(k),
                            party = G.seen.companion(k), room = room }
      end
    end
  end
  for _, m in ipairs(G.seen.counter_marks()) do
    list[#list + 1] = { x = m.x, y = m.y, unseen = false, keeper = m.kind, room = room }
  end
  add_chests(list, G.code, room)
  return list
end

-- Another scene set up in memory as entering it would (game.lua load_scene), all of ds
-- put back afterwards. copy: map cell moves of its scripts (the browsed map), or nil.
-- chests_only: only the unopened chests (the minimap's other rooms, M.chest_rooms).
local function setup_marks(d, copy, skip_room, chests_only)
  local all = mem.read(0, 0x10000)
  local list = {}
  local ok, err = pcall(function()
    local b = d.code.b
    local function hdr(k) return b[2 * k] | b[2 * k + 1] << 8 end
    local n = hdr(11)
    w8(0x420, n)
    local ot = hdr(10)
    for k = 1, n - 1 do
      local a, p = 0x20 + 16 * k, ot + 6 * (k - 1)
      for i = 0, 15 do w8(a + i, 0) end
      w8(a, b[p]); w8(a + 1, b[p + 1]); w8(a + 2, b[p + 2])
      w8(a + 4, b[p + 3]); w8(a + 5, b[p + 4])
      w8(a + 3, b[p + 3] & 6)
      w8(a + 6, b[p + 2]); w8(a + 7, b[p + 2])
      w8(a + 8, b[p + 3]); w8(a + 9, b[p + 4])
      w8(a + 0xc, b[p + 5])
    end
    for a = 0x430, 0x435 do w8(a, 0) end
    w8(0x2a, 0)
    for k = 0, 4 do w16(8 + 2 * k, hdr(k)) end
    w16(0x12, d.rid)
    w8(0x19, 0)
    w8(0x1f6a, 1)
    vm.setup_run(d.code, hdr(7), 0x20, LIMIT, copy)
    w8(0x1f6a, 0)
    vm.setup_run(d.code, hdr(8), 0x20, LIMIT, copy)
    if not d.room then
      if not chests_only then
        shown_objects(list, d.code, nil)
        add_counters(list, d.code, nil)
      end
      add_chests(list, d.code, nil)
      return
    end
    -- each room as cs:c4c4 enters it: every object hidden, the room-enter script
    local after = mem.read(0, 0x2002)
    for i, sc in pairs(d.rooms) do
      if i ~= skip_room then
        mem.write(0, after)
        local rx, ry = i % 16, i // 16
        local sx, sy = (sc & 3) * 32, (sc >> 2 & 7) * 16
        w8(6, rx); w8(7, ry)
        w8(0, sx); w8(1, sy); w8(2, sx); w8(3, sx); w8(4, sy); w8(5, sy)
        for k = 1, n - 1 do
          local a = 0x20 + 16 * k
          w8(a + 0xc, r8(a + 0xc) | 0x80)
        end
        vm.setup_run(d.code, hdr(18), 0x20, LIMIT, nil)
        add_chests(list, d.code, i)
        if not chests_only then
          local here = {}
          shown_objects(here, d.code, i)
          local inside = {}
          for _, o in ipairs(here) do
            if o.x >= sx and o.x < sx + 32 and o.y >= sy and o.y < sy + 16 then inside[#inside + 1] = o end
          end
          add_counters(inside, d.code, i)
          for _, o in ipairs(inside) do list[#list + 1] = o end
        end
      end
    end
  end)
  mem.write(0, all)
  if not ok then G.log("map browser: " .. d.tag .. ": " .. tostring(err)) end
  return list
end

-- Unopened chests of the rooms of scene rid but `skip` (the minimap's other rooms, lua/
-- chests.lua current), each set up as entering it would.
function M.chest_rooms(rid, skip)
  local d = scene_data(rid)
  if not d or not d.room then return {} end
  return setup_marks(d, nil, skip, true)
end

local function marks_of(rid)
  local m = mark_cache[rid]
  if m then return m end
  local d = scene_data(rid)
  if not d then return {} end
  if rid == G.code.rid then
    m = live_marks()
    if d.room then
      for _, o in ipairs(setup_marks(d, nil, r8(7) * 16 + r8(6))) do m[#m + 1] = o end
    end
  else
    m = setup_marks(d, nil)
  end
  mark_cache[rid] = m
  return m
end

local function unseen_count(rid)
  local n = 0
  for _, o in ipairs(marks_of(rid)) do if o.unseen and not o.keeper then n = n + 1 end end
  return n
end

-- --scene-names-dump OUT (main.lua): every scene as a table for naming the scenes (구4_도구/
-- 장면이름_도구): tag, place, kind of map, map code, the scene's name (lua/scene_names.lua),
-- the keepers set up as entering it would (kind:count), the names of its objects (scene name
-- table, header w17), its exits with their sides (tag:side) and the cells shown (x y w h; a
-- room scene: the rooms' screens).
function M.dump(path)
  local U = engine.utf8
  local function clean(v) return (U(v):gsub("[\t\r\n]", " ")) end
  local rows = { table.concat({ "장면", "지명 번호", "지명", "방 장면", "맵", "이름", "주인", "오브젝트", "출구", "칸" }, "\t") }   -- lang: dev
  for _, rid in ipairs(scene_index().order) do
    local ok, d = pcall(scene_data, rid)
    if ok and d then
      local b = d.code.b
      local names, o = {}, b[34] | b[35] << 8          -- header w17: map code, then objects 1..n-1
      for _ = 0, (b[22] | b[23] << 8) - 1 do            -- header w11: n
        local t = {}
        while b[o] and b[o] ~= 0 do t[#t + 1] = string.char(b[o]); o = o + 1 end
        o = o + 1
        names[#names + 1] = table.concat(t)
      end
      local map = names[1] or ""
      local objs = {}
      for k = 2, #names do objs[#objs + 1] = (k - 1) .. ":" .. clean(names[k]) end
      local kinds, order = {}, {}
      for _, m in ipairs(setup_marks(d, nil)) do
        if m.keeper then
          if not kinds[m.keeper] then order[#order + 1] = m.keeper; kinds[m.keeper] = 0 end
          kinds[m.keeper] = kinds[m.keeper] + 1
        end
      end
      local keep = {}
      for _, k in ipairs(order) do keep[#keep + 1] = k .. ":" .. kinds[k] end
      local ex, have = {}, {}
      for _, e in ipairs(d.exits) do
        local key = e.rid .. side_of(d, e)
        if not have[key] then
          have[key] = true
          ex[#ex + 1] = res.tag(e.rid) .. ":" .. side_of(d, e)
        end
      end
      local cells = ""
      if d.area then
        cells = string.format("%d %d %d %d", d.area.x0, d.area.y0, d.area.w, d.area.h)
      else
        local t = {}
        for i, sc in pairs(d.rooms) do t[#t + 1] = string.format("%d,%d", (sc & 3) * 32, (sc >> 2 & 7) * 16) end
        table.sort(t)
        cells = table.concat(t, " ")
      end
      rows[#rows + 1] = table.concat({ d.tag, tostring(d.place), clean(G.place_name(d.place)),
        d.room and "1" or "0", clean(map), NAMES[d.tag] or "", table.concat(keep, " "),
        table.concat(objs, ", "), table.concat(ex, " "), cells }, "\t")
    end
  end
  local f = assert(io.open(path, "wb"))
  f:write("\239\187\191" .. table.concat(rows, "\n") .. "\n")
  f:close()
end

-- --scene-labels-dump OUT (main.lua): the row label of every scene (scene_label and the
-- tag) with the place name and how the name was made.
function M.dump_labels(path)
  local U = engine.utf8
  local rows = { table.concat({ "장면", "저장 화면 지명", "새 이름", "근거" }, "\t") }   -- lang: dev
  for _, rid in ipairs(scene_index().order) do
    local tag = res.tag(rid)
    local place = scene_index().place[rid] or 0
    local L = place_layout(place)
    local own = NAMES[tag]
    local why
    if L.prefix[rid] then
      why = "지도 " .. L.count .. "곳이 옆으로 이어진 " .. U(G.place_name(place)) .. "에서 " .. L.prefix[rid]   -- lang: dev
        .. " 자리; 이웃 " .. (L.links[L.map[rid]] or "")   -- lang: dev
      if own then why = "장면 이름 표; " .. why end   -- lang: dev
    else
      local how
      if KEEP_NAME[tag] then how = "확정 이름 유지, 배치에서 뺌"   -- lang: dev
      elseif L.odd and L.links[L.map[rid]] then how = "방향 안 붙임, " .. L.odd   -- lang: dev
      elseif own then how = "장면 이름 표"   -- lang: dev
      else how = "저장 화면 지명" end   -- lang: dev
      if not KEEP_NAME[tag] and not L.links[L.map[rid] or ""] then
        how = how .. "; 같은 지명의 다른 지도와 옆으로 이어지지 않음"   -- lang: dev
      end
      why = how
    end
    rows[#rows + 1] = table.concat({ tag, U(G.place_name(place)), U(scene_label(rid)) .. " " .. tag, why }, "\t")
  end
  local f = assert(io.open(path, "wb"))
  f:write("\239\187\191" .. table.concat(rows, "\n") .. "\n")
  f:close()
end

-- ---------------------------------------------------------------------------------------
-- Browser state

local st                          -- nil when closed
local arrow_cache = {}            -- rid -> corner.exit_arrows, while the browser is open

-- Scenes left out of the list: those of lua/hidden_scenes.lua (the opening, the endings,
-- events of the story), and the scenes the player cannot come to now from where he is
-- (jobguide.reachable: the versions of a map for another part of the story, 코르나).
-- 숨은 장면 보기 (field menu 디버그, hidden_scenes.debug) shows them all.
local hidden_scenes = require("hidden_scenes")

-- Is scene rid a row of the list (the base scene always is)?
local function listed(rid)
  if hidden_scenes.debug then return true end
  if hidden_scenes.hidden(rid) then return false end
  return not st.reach or st.reach[rid] == true
end

local function build_rows(rid)
  local d = scene_data(rid)
  local rows, have = {}, { [rid] = true }
  rows[1] = { rid = rid, side = "" }
  if d then
    local ex = {}
    for _, e in ipairs(d.exits) do
      if not have[e.rid] and scene_index().place[e.rid] and listed(e.rid) then
        have[e.rid] = true
        ex[#ex + 1] = { rid = e.rid, side = side_of(d, e) }
      end
    end
    local ORDER = { ["북"] = 1, ["남"] = 2, ["서"] = 3, ["동"] = 4, ["안"] = 5, [""] = 6 }
    table.sort(ex, function(a, b)
      if ORDER[a.side] ~= ORDER[b.side] then return ORDER[a.side] < ORDER[b.side] end
      return a.rid < b.rid
    end)
    for _, r in ipairs(ex) do rows[#rows + 1] = r end
    for _, other in ipairs(scene_index().by_place[d.place] or {}) do
      if not have[other] and listed(other) then
        have[other] = true
        rows[#rows + 1] = { rid = other, side = "·" }
      end
    end
  end
  for _, r in ipairs(rows) do r.unseen = unseen_count(r.rid) end
  return rows
end

-- The browsed scene into the preview: map, picture, and its marks with the cells its
-- scripts change (doors) applied to the browsed map.
local function show(rid)
  st.shown, st.error = rid, nil
  local d = scene_data(rid)
  if rid == G.code.rid then
    preview.from_game()                    -- the map as the game has it now (doors, colours)
  else
    local ok, err = preview.load(rid)
    if not ok then st.error = err; return end
    if d then setup_marks(d, function(moves) preview.copy_cells(moves) end) end
  end
  preview.render(PPC)
end

local function set_base(rid)
  st.base = rid
  st.rows = build_rows(rid)
  st.cursor, st.top = 1, 1
  show(rid)
end

function M.is_open() return st ~= nil end

-- The graphics switched (lua/gfxswitch.lua): the scene shown drawn again.
function M.refresh()
  if st and st.shown then show(st.shown) end
end

local function open()
  G.jobguide.analysis()          -- the exits and guides; the game waits while the browser is open
  data_cache, mark_cache, arrow_cache = {}, {}, {}
  st = { history = {} }
  local ok, reach = pcall(G.jobguide.reachable, G.code.rid)
  st.reach = ok and reach or nil
  set_base(G.code.rid)
end

local function close()
  st = nil
  G.keys.take_cancel()
end

local ROWS = 16

-- main.lua update(): true while the browser has the tick (the game is not run).
function M.update()
  local keys = G.keys
  if not st then
    if not keys.pressed_key("v") then return false end
    if G.title or not G.code or G.corner.blocked() then return false end
    open()
    return true
  end
  if keys.pressed_key("v") then close(); return true end
  local n = #st.rows
  local w = keys.take_wheel()
  if keys.pressed_dir(1) or keys.pressed_dir(2) or w ~= 0 then
    local c = st.cursor + ((keys.pressed_dir(1) or w < 0 and not keys.pressed_dir(2)) and -1 or 1)
    if c < 1 then c = n elseif c > n then c = 1 end
    st.cursor = c
    if st.cursor < st.top then st.top = st.cursor end
    if st.cursor >= st.top + ROWS then st.top = st.cursor - ROWS + 1 end
    show(st.rows[st.cursor].rid)
  elseif keys.confirm() then
    local rid = st.rows[st.cursor].rid
    if rid ~= st.base then
      st.history[#st.history + 1] = { base = st.base, cursor = st.cursor, top = st.top }
      set_base(rid)
    end
  elseif keys.cancel() then
    local h = table.remove(st.history)
    if not h then close(); return true end
    set_base(h.base)
    st.cursor, st.top = h.cursor, h.top
    show(st.rows[st.cursor].rid)
  end
  return true
end

-- ---------------------------------------------------------------------------------------
-- Drawing

local MX, MY, MW, MH0 = 8, 26, 432, 328    -- map area
local MH = MH0                             -- less the main guide's line while it is on
local LX, LY, LW = 448, 26, 184            -- rows

local function rect(x, y, w, h, c, a) gfx.overlay_rect(x, y, w, h, c, a) end
local function outline(x, y, w, h, c)
  rect(x, y, w, 1, c); rect(x, y + h - 1, w, 1, c); rect(x, y, 1, h, c); rect(x + w - 1, y, 1, h, c)
end
local function dot(x, y, c, size)
  rect(x - size // 2 - 1, y - size // 2 - 1, size + 2, size + 2, COL.edge)
  rect(x - size // 2, y - size // 2, size, size, c)
end
-- keeper glyph, p pixels per glyph pixel, edge colour (default black)
local function glyph(x, y, kind, p, edge)
  kind = GLYPHS[kind] and kind or "shop"
  local g = GLYPHS[kind]
  p = p or 1
  local h, w = #g, #g[1]
  local x0, y0 = x - (w * p) // 2, y - (h * p) // 2
  for pass = 1, 2 do
    for gy = 1, h do
      for gx = 1, w do
        if g[gy]:byte(gx) == 35 then
          local px, py = x0 + (gx - 1) * p, y0 + (gy - 1) * p
          if pass == 1 then rect(px - 1, py - 1, p + 2, p + 2, edge or COL.edge)
          else rect(px, py, p, p, COL[kind]) end
        end
      end
    end
  end
end
local function mark(o, x, y, size)
  if o.chest then glyph(x, y, "chest", size >= 8 and 2 or 1)
  elseif o.keeper then glyph(x, y, o.keeper, size >= 8 and 2 or 1)
  elseif o.party then glyph(x, y, "party", size >= 8 and 2 or 1, o.unseen and COL.unseen or nil)
  else dot(x, y, o.unseen and COL.unseen or COL.npc, size) end
end

-- The guides' marks of scene rid (jobguide.marks, mainguide.marks), placed by
-- at(x, y, room) -> px, py or nil; a person's '!' stands above it, a red '!' on a blue one
-- moves right of it.
local function guide_marks(rid, live, at, p)
  if not G.code then return end
  local h, w = #GLYPHS.guide * p, #GLYPHS.guide[1] * p
  local placed = {}
  local function put(m, kind)
    local x, y = at(m.x, m.y, m.room)
    if not x then return end
    if not m.exit then y = y - h // 2 - 3 end
    if kind ~= "guide" then
      for _, q in ipairs(placed) do
        if math.abs(q[1] - x) <= w + 2 and math.abs(q[2] - y) < h then x = q[1] + w + 4 end
      end
    end
    placed[#placed + 1] = { x, y }
    glyph(x, y, kind, p, COL.frame)
  end
  if G.job_guide then
    for _, m in ipairs(G.jobguide.marks(rid, live, nil, G.jobguide.PREVIEW)) do put(m, "guide") end
  end
  if G.main_guide then
    for _, m in ipairs(G.mainguide.marks(rid, live, G.jobguide.PREVIEW)) do put(m, "mainguide") end
  end
  if G.glossary_guide then
    for _, m in ipairs(G.glossguide.marks(rid, live)) do put(m, "glossary") end
  end
end

-- Exit arrows (corner.exit_arrows: only the exits open as the flags stand now) of scene d,
-- placed by at(x, y, room) -> px, py or nil, p pixels per glyph pixel, each with the names of
-- the scenes it leads into (scene_label, the scene's place name left off the front: 여관 for
-- 필딘 여관 in 필딘) on a dark band beside it; a name that would cover an arrow or a name
-- drawn before moves a row down or up, or is left out.
local function exit_marks(d, area, at, p)
  local arrows = arrow_cache[d.rid]
  if not arrows then
    arrows = corner.exit_arrows(d.rid, area)
    if not arrows then return end
    arrow_cache[d.rid] = arrows
  end
  local own = G.place_name(d.place) .. " "
  local placed, labels = {}, {}
  local function free(x, y, w, h)
    for _, r in ipairs(placed) do
      if x < r[1] + r[3] and r[1] < x + w and y < r[2] + r[4] and r[2] < y + h then return false end
    end
    return true
  end
  for _, a in ipairs(arrows) do
    local x, y = at(a.x, a.y, a.room)
    if x then
      local kind = "exit_" .. a.dir
      local g = GLYPHS[kind]
      local w, h = #g[1] * p, #g * p
      x = math.max(MX + w // 2 + 2, math.min(MX + MW - w // 2 - 2, x))
      y = math.max(MY + h // 2 + 2, math.min(MY + MH - h // 2 - 2, y))
      glyph(x, y, kind, p)
      placed[#placed + 1] = { x - w // 2 - 1, y - h // 2 - 1, w + 2, h + 2 }
      local names, have = {}, {}
      for _, t in ipairs(a.to) do
        local n = t == d.rid and "" or scene_label(t)   -- another part of this scene: no name
        if #n > #own and n:sub(1, #own) == own then n = n:sub(#own + 1) end
        if n ~= "" and not have[n] then have[n] = true; names[#names + 1] = n end
      end
      if #names > 0 then labels[#labels + 1] = { x = x, y = y, w = w, dir = a.dir, text = table.concat(names, "/") } end
    end
  end
  local TH = 18
  for _, l in ipairs(labels) do
    local tw = #l.text * 8 + 4
    local left, right = l.x - l.w // 2 - 3 - tw, l.x + l.w // 2 + 3
    local lx = l.dir == "right" and left or right
    if lx + tw > MX + MW then lx = left end
    if lx < MX then lx = right end
    for _, dy in ipairs({ 0, TH, -TH, 2 * TH, -2 * TH }) do
      local ly = math.max(MY, math.min(MY + MH - TH, l.y - TH // 2 + dy))
      if free(lx, ly, tw, TH) then
        rect(lx, ly, tw, TH, COL.back, 160)
        gfx.overlay_text(lx + 2, ly, l.text)
        placed[#placed + 1] = { lx, ly, tw, TH }
        break
      end
    end
  end
end

-- Rows the guide's way goes through from the base scene: the scenes entered next and the
-- scenes holding a place to go to.
local function guide_rows()
  local set, main = {}, {}
  if not G.code then return set, main end
  if G.job_guide then
    local p = G.jobguide.plan(st.base)
    for _, n in ipairs(p.next) do set[n] = true end
    for _, t in ipairs(G.jobguide.targets()) do set[t.rid] = true end
  end
  if G.main_guide then main = G.mainguide.rows(st.base) end
  return set, main
end

-- The name (scene_label) and the tag, the name cut by whole characters when the two are
-- wider than `width` pixels (8 per byte). The side of the exit only orders the rows:
-- written before the name it reads as part of it (남 울트 마을).
local function row_label(r, width)
  local name, tag = scene_label(r.rid), " " .. res.tag(r.rid)
  local room = (width or LW) // 8 - #tag
  if #name > room then
    local i, cut = 1, 0
    while i <= #name do
      local n = name:byte(i) >= 0x81 and 2 or 1
      if i + n - 1 > room then break end
      cut, i = i + n - 1, i + n
    end
    name = name:sub(1, cut)
  end
  return name .. tag
end

local function draw_free(d, marks, live)
  local a = d.area
  local s = math.min(MW / a.w, MH / a.h, PPC)
  local w, h = math.floor(a.w * s), math.floor(a.h * s)
  local bx, by = MX + (MW - w) // 2, MY + (MH - h) // 2
  outline(bx - 1, by - 1, w + 2, h + 2, COL.dim)
  gfx.preview(bx, by, w, h, a.x0 * PPC, a.y0 * PPC, a.w * PPC, a.h * PPC)
  local function at(x, y)
    return bx + math.floor((x - a.x0 + 1) * s), by + math.floor((y - a.y0 + 0.5) * s)
  end
  local size = math.max(3, math.floor(s * 1.2))
  for _, o in ipairs(marks) do
    if o.x >= a.x0 and o.x < a.x0 + a.w and o.y >= a.y0 and o.y < a.y0 + a.h then
      local x, y = at(o.x, o.y)
      mark(o, x, y, size)
    end
  end
  exit_marks(d, { x0 = a.x0, y0 = a.y0, x1 = a.x0 + a.w - 1, y1 = a.y0 + a.h - 1 }, at, 2)
  if live then
    local cx, cy = math.floor((r8(0) - a.x0) * s), math.floor((r8(1) - a.y0) * s)
    outline(bx + cx, by + cy, math.floor(32 * s), math.floor(16 * s), COL.frame)
    local x, y = at(r8(0x20), r8(0x21))
    dot(x, y, COL.hero, size + 1)
  end
  guide_marks(d.rid, live, function(x, y)
    x = math.max(a.x0, math.min(a.x0 + a.w - 1, x))
    y = math.max(a.y0, math.min(a.y0 + a.h - 1, y))
    return at(x, y)
  end, 2)
end

local function draw_rooms(d, marks, live)
  local g = d.grid
  if not g then return end
  local gap = 2
  local s = math.min((MW - (g.nx - 1) * gap) / (g.nx * 32), (MH - (g.ny - 1) * gap) / (g.ny * 16), PPC)
  local rw, rh = math.max(1, math.floor(32 * s)), math.max(1, math.floor(16 * s))
  local tw, th = g.nx * (rw + gap) - gap, g.ny * (rh + gap) - gap
  local bx, by = MX + (MW - tw) // 2, MY + (MH - th) // 2
  local function room_xy(i)
    return bx + (i % 16 - g.rx0) * (rw + gap), by + (i // 16 - g.ry0) * (rh + gap)
  end
  for i, sc in pairs(d.rooms) do
    local ox, oy = room_xy(i)
    gfx.preview(ox, oy, rw, rh, (sc & 3) * 32 * PPC, (sc >> 2 & 7) * 16 * PPC, 32 * PPC, 16 * PPC)
  end
  local size = math.max(3, math.floor(s * 1.5))
  for _, o in ipairs(marks) do
    local sc = o.room and d.rooms[o.room]
    if sc then
      local ox, oy = room_xy(o.room)
      local sx, sy = (sc & 3) * 32, (sc >> 2 & 7) * 16
      mark(o, ox + math.floor((o.x - sx + 1) * rw / 32), oy + math.floor((o.y - sy + 0.5) * rh / 16), size)
    end
  end
  exit_marks(d, nil, function(x, y, room)
    local sc = room and d.rooms[room]
    if not sc then return nil end
    local ox, oy = room_xy(room)
    local sx, sy = (sc & 3) * 32, (sc >> 2 & 7) * 16
    return ox + math.floor((x - sx + 1) * rw / 32), oy + math.floor((y - sy + 0.5) * rh / 16)
  end, 2)
  if live then
    local i = r8(7) * 16 + r8(6)
    if d.rooms[i] then
      local ox, oy = room_xy(i)
      outline(ox - 1, oy - 1, rw + 2, rh + 2, COL.frame)
      local sx, sy = r8(0), r8(1)
      dot(ox + math.floor((r8(0x20) - sx + 1) * rw / 32), oy + math.floor((r8(0x21) - sy + 0.5) * rh / 16),
          COL.hero, size + 1)
    end
  end
  guide_marks(d.rid, live, function(x, y, room)
    if not room then
      if live then room = r8(7) * 16 + r8(6) else return nil end
    end
    local sc = d.rooms[room]
    if not sc then return nil end
    local ox, oy = room_xy(room)
    local sx, sy = (sc & 3) * 32, (sc >> 2 & 7) * 16
    return ox + math.floor((x - sx + 1) * rw / 32), oy + math.floor((y - sy + 0.5) * rh / 16)
  end, 2)
end

-- main.lua draw(): over everything but the speed notice.
function M.draw()
  if not st then return end
  rect(0, 0, 640, 400, COL.back)
  local rid = st.shown
  local d = scene_data(rid)
  local live = rid == G.code.rid
  -- title: place, record, map code
  local info = preview.info()
  local title = K("전체 지도  ") .. scene_label(rid) .. "  " .. res.tag(rid)
    .. (info and info.id == rid and "  " .. info.map_code or "") .. (live and K("  (지금 장면)") or "")
  gfx.overlay_text(MX, 4, title)
  MH = (G.main_guide and G.main_guide_text) and MH0 - 20 or MH0
  if G.main_guide and G.main_guide_text then
    local text = G.mainguide.text()
    if text then
      glyph(MX + 4, MY + MH + 2 + 9, "mainguide", 1, COL.frame)
      gfx.overlay_text(MX + 10, MY + MH + 2, text)
    end
  end
  if st.error or not d then
    gfx.overlay_text(MX, MY + 8, st.error or "?")
  else
    local marks = marks_of(rid)
    if d.room then draw_rooms(d, marks, live) else draw_free(d, marks, live) end
  end
  -- rows
  rect(LX - 4, LY - 2, LW + 8, ROWS * 18 + 4, COL.panel)
  local way, main_way = guide_rows()
  for i = st.top, math.min(#st.rows, st.top + ROWS - 1) do
    local r = st.rows[i]
    local y = LY + (i - st.top) * 18
    if i == st.cursor then rect(LX - 2, y, LW + 4, 18, COL.cursor) end
    local right = LX + LW
    if r.unseen > 0 then
      local t = tostring(r.unseen)
      gfx.overlay_text(LX + LW, y, t, 255, "right")
      rect(LX + LW - 8 * #t - 10, y + 6, 6, 6, COL.unseen)
      right = LX + LW - 8 * #t - 14
    end
    if way[r.rid] and i > 1 then glyph(right - 4, y + 9, "guide", 1, COL.frame); right = right - 8 end
    if main_way[r.rid] and i > 1 then glyph(right - 4, y + 9, "mainguide", 1, COL.frame); right = right - 8 end
    gfx.overlay_text(LX, y, row_label(r, right - LX))
  end
  if #st.rows > ROWS then
    gfx.overlay_text(632, 4, string.format("%d/%d", st.cursor, #st.rows), 160, "right")
  end
  -- legend, keys
  local y = 358
  dot(MX + 4, y + 9, COL.unseen, 5); gfx.overlay_text(MX + 10, y, K("안 본 대사"))
  dot(MX + 100, y + 9, COL.npc, 5); gfx.overlay_text(MX + 106, y, K("본 대사"))
  dot(MX + 180, y + 9, COL.hero, 5); gfx.overlay_text(MX + 186, y, K("주인공"))
  if G.job_guide then
    glyph(MX + 260, y + 9, "guide", 1, COL.frame); gfx.overlay_text(MX + 268, y, K("의뢰 길잡이"))
  end
  glyph(MX + 364, y + 9, "chest"); gfx.overlay_text(MX + 370, y, K("상자"))
  local LEGEND = { { "item", "도구" }, { "weapon", "무기" }, { "job", "알선" }, { "magic", "매직" },
                   { "sword", "소드" }, { "inn", "여관" }, { "info", "정보" }, { "party", "동료" },
                   { "exit_up", "출구" } }
  for i, l in ipairs(LEGEND) do
    local x = MX + 4 + (i - 1) * 48
    glyph(x, y + 22 + 9, l[1]); gfx.overlay_text(x + 6, y + 22, K(l[2]))
  end
  local help = { "위아래  고르기", "Enter  그 장면에서", "Esc  뒤로", "V  닫기" }
  for i, t in ipairs(help) do gfx.overlay_text(LX, 400 - 4 - 18 * (#help - i + 1), K(t), 200) end
end

return M
