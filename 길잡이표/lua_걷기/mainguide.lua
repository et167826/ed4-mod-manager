-- Main story guide (remaster): where the main story goes on, shown on the minimap
-- (lua/corner.lua) and the map browser (lua/mapview.lua) as a red '!', with the step's
-- line of text under the minimap and over the map browser's legend. Off by default;
-- 메인 길잡이 in the field menu's convenience window turns it on, kept with the save
-- (lua/playopts.lua).
--
-- The steps are those of lua/mainguide_data.lua, in story order: a step is under way while
-- every term of its `on` holds and not every term of its `done` holds. Flags 0..0x2F are
-- the scene's own (cleared on entering it): in another scene a term on one holds for `on`
-- and not for `done`. The step shown is the first one under way that no later step of
-- another way has passed (a later step done); when it belongs to a group (ways taken in
-- any order) every step of the group under way is shown. Optional steps are not shown. A
-- step leading into the scene of the step named by its way_to is left out while the player
-- is in that scene; an auto step (the play goes on by itself) has its text only.
--
-- A step's targets are those whose own `on` hold and `done` do not (seq: the first such
-- one only): a person (object n: where he stands now in the scene played, else his place
-- in the object table), an examine / exit record (the middle of its rectangle; a side left
-- open: level with the player), a cell, or a scene as a whole (the way into it only).
-- Targets in the scene shown are marked where they are; otherwise the way there is the
-- shortest way in scene changes over the exits of lua/jobguide.lua (exit records' op 14)
-- and the op 14 of the scenes' other scripts (a ferryman's talk, a scene's own script
-- moving the player: a transfer gate, the time-space maze G#30), each taken as the flags
-- stand now. The '!' stands on the exit of its first step, or over the person who takes
-- the player there; a scene's own script needs no mark (the text only). One way for each
-- step shown; no way found: the text only.

local vm = require("vm")

local M = {}
local G
local r8 = mem.r8
local K, F = require("lang").K, require("lang").F
local LOCAL_FLAGS = 0x30

local STEPS                     -- the data, terms parsed, scene ids
local by_id = {}

function M.init(game)
  G = game
end

local function parse(list)
  local out = {}
  for _, s in ipairs(list or {}) do
    local t = { pos = true }
    if s:sub(1, 1) == "!" then t.pos = false; s = s:sub(2) end
    if s:sub(1, 5) == "item:" then t.item = tonumber(s:sub(6))
    elseif s:sub(1, 5) == "here:" then t.here = res.id(s:sub(6))
    else t.flag = tonumber(s) end
    out[#out + 1] = t
  end
  return out
end

local function steps()
  if STEPS then return STEPS end
  STEPS = {}
  for i, d in ipairs(require("mainguide_data")) do
    local st = { i = i, id = d.id, text = d.text, place = d.place, rid = res.id(d.scene),
                 on = parse(d.on), done = parse(d.done), group = d.group, way_to = d.way_to,
                 optional = d.optional, auto = d.auto, seq = d.seq, targets = {} }
    for _, t in ipairs(d.targets or {}) do
      st.targets[#st.targets + 1] = { kind = t.kind, rid = res.id(t.scene or d.scene), n = t.n,
        x = t.x, y = t.y, room = t.room, name = t.name, on = parse(t.on), done = parse(t.done) }
    end
    STEPS[i] = st
    by_id[st.id] = st
  end
  return STEPS
end

-- Does term t hold now? Scene flags of a scene not played: `unknown`.
local function holds(t, rid, unknown)
  if t.item then return G.items.has(t.item) == t.pos end
  if t.here then return (G.code ~= nil and G.code.rid == t.here) == t.pos end
  if t.flag < LOCAL_FLAGS and not (G.code and G.code.rid == rid) then return unknown end
  return vm.flag(t.flag) == t.pos
end

local function all(ts, rid, unknown)
  for _, t in ipairs(ts) do
    if not holds(t, rid, unknown) then return false end
  end
  return true
end

local function is_done(st) return #st.done > 0 and all(st.done, st.rid, false) end
local function under_way(st) return all(st.on, st.rid, true) and not is_done(st) end

-- ---------------------------------------------------------------------------------------
-- The steps shown now

local function room_of(rx, ry)
  if rx and ry and rx & 0x80 == 0 and ry & 0x80 == 0 then return ry * 16 + rx end
  return nil
end

-- Record of scene rid for target t: number n when its bytes match the target's place (a
-- mod may put records before it), else the first one whose do.
local function find_record(t)
  local recs = G.jobguide.records(t.rid)
  local rx, ry
  if t.room then rx, ry = t.room:match("^(%d+)%.(%d+)$"); rx, ry = tonumber(rx), tonumber(ry) end
  local function same(r)
    if not r or not t.x then return false end
    local function eq(b, v) return v >= 0x80 and b >= 0x80 or b == v end
    return eq(r.x, t.x) and eq(r.y, t.y) and (not rx or (r.rx == rx and r.ry == ry))
  end
  if not t.x then return recs[t.n + 1] end
  if same(recs[t.n + 1]) then return recs[t.n + 1] end
  for _, r in ipairs(recs) do
    if same(r) then return r end
  end
  return nil
end

-- Object of scene rid for target t: number n when its place in the object table is the
-- target's, else the first one placed there.
local function find_object(t)
  local objs = G.jobguide.objects(t.rid)
  local function same(o) return o and o.x == t.x and o.y == t.y end
  if not t.x or same(objs[t.n]) then return t.n end
  for k, o in ipairs(objs) do
    if same(o) then return k end
  end
  return t.n
end

-- The place of target t: { rid, kind, x, y, room, obj, open_x, open_y }.
local function spot_of(t)
  local sp = { rid = t.rid, kind = t.kind, name = t.name }
  if t.kind == "scene" then return sp end
  local jg = G.jobguide
  if t.kind == "obj" then sp.obj = find_object(t) end
  if t.kind == "rec" then
    local r = find_record(t)
    local pos = r and r.pos
    if pos then
      sp.x, sp.y, sp.open_x, sp.open_y = pos.x, pos.y, pos.open_x, pos.open_y
      sp.room = room_of(r.rx, r.ry)
      return sp
    end
  end
  if not t.x or t.x >= 0x80 or t.y >= 0x80 then return nil end
  sp.x, sp.y = t.x, t.y
  local s = jg.scene_code(t.rid)
  if s and (s:byte(3) | s:byte(4) << 8) ~= 0 then sp.room = jg.rooms_at(s, t.x, t.y)[1] end
  return sp
end

M.spot_of = spot_of

local function live_targets(st)
  local out = {}
  if st.auto then return out end
  for _, t in ipairs(st.targets) do
    if all(t.on, t.rid, true) and not (#t.done > 0 and all(t.done, t.rid, false)) then
      local sp = spot_of(t)
      if sp then out[#out + 1] = sp end
      if st.seq then break end
    end
  end
  return out
end

-- Steps shown now, each { st, spots }, worked out again when the scene or the state changes.
local function current()
  local c = G.jobguide.cached()
  if c.main then return c.main end
  local list = steps()
  local cur = G.code and G.code.rid
  local open = {}
  for i, st in ipairs(list) do
    if not st.optional and under_way(st) then
      -- passed: a later step of another way is done
      local passed = false
      for j = i + 1, #list do
        local o = list[j]
        if not o.optional and (not st.group or o.group ~= st.group) and is_done(o) then passed = true; break end
      end
      if not passed then open[#open + 1] = st end
    end
  end
  local shown = {}
  local function keep(st)
    if st.way_to then
      local to = by_id[st.way_to]
      for _, o in ipairs(open) do
        if o == to and cur == to.rid then return false end
      end
    end
    return true
  end
  local first
  for _, st in ipairs(open) do
    if keep(st) then first = st; break end
  end
  if first then
    for _, st in ipairs(open) do
      if st == first or (first.group and st.group == first.group and keep(st)) then
        shown[#shown + 1] = { st = st, spots = live_targets(st) }
      end
    end
  end
  c.main = shown
  return shown
end

-- ---------------------------------------------------------------------------------------
-- Marks

-- The goal of step e (jobguide make_goal): its places, else its scene.
local function goal_of(e)
  if not e.goal then
    local spots = {}
    for _, sp in ipairs(e.spots) do spots[#spots + 1] = sp end
    if #spots == 0 then spots[1] = { rid = e.st.rid } end
    e.goal = G.jobguide.make_goal(spots, G.jobguide.event_hold, true)
  end
  return e.goal
end

-- Shortest ways (in scene changes) from scene rid to step e's goal over the exits
-- (jobguide's graph) and the op 14 of the scenes' other scripts (jobguide.links: a talk, a
-- scene's own script), each taken as the flags stand now: dist[rid], first[rid] = the first
-- step on the way, { to } (an exit) or { to, link } (a person to talk to, or the scene
-- moving the player), prev[rid] (jobguide ways_to).
local function ways_from(e, rid)
  G.jobguide.analysis()
  return G.jobguide.ways_to(rid, goal_of(e))
end

-- Shortest way from scene rid to step e's targets: distance and the first steps of the
-- ways of that length (key -> hop), nil when no target can be reached; 0 when a target is
-- in rid.
local function way_of(e, rid)
  local dist, first = ways_from(e, rid)
  local scenes = {}
  for _, sp in ipairs(e.spots) do scenes[#scenes + 1] = sp.rid end
  if #e.spots == 0 then scenes[1] = e.st.rid end
  local best
  for _, r in ipairs(scenes) do
    if r == rid then return 0, nil end
    local d = dist[r]
    if d and (not best or d < best) then best = d end
  end
  if not best then return nil end
  local want = {}
  for _, r in ipairs(scenes) do
    if dist[r] == best then
      local hop = first[r]
      want[hop.link and "l" .. tostring(hop.link) or "x" .. hop.to] = hop
    end
  end
  return best, want
end

-- Marks of scene rid in map cells: { x, y, room = ry * 16 + rx or nil, exit = bool }.
-- live: rid is the scene played. map: the walk's map for exits of another scene (the map
-- browser's preview).
function M.marks(rid, live, map)
  if not G.jobguide.ready() then return {} end
  local out, said = {}, {}
  local function put(m)
    local k = m.x .. "," .. m.y .. "," .. tostring(m.room)
    if not said[k] then said[k] = true; out[#out + 1] = m end
  end
  local hx, hy = r8(0x20), r8(0x21)
  local cur_room = live and G.room_based and r8(7) * 16 + r8(6) or nil
  for _, e in ipairs(current()) do
    local here = false
    for _, sp in ipairs(e.spots) do
      if sp.rid == rid and sp.kind ~= "scene" then
        here = true
        local x, y, room = sp.x, sp.y, sp.room
        if sp.obj and live and sp.obj < G.field.count() then
          -- a person standing: where he is now (in a room scene, in the room played)
          local a = 0x20 + 16 * sp.obj
          if r8(a + 0xc) & 0x80 == 0 and (not cur_room or room == nil or room == cur_room) then
            x, y = r8(a), r8(a + 1)
            room = cur_room
          end
        end
        if sp.open_x and live then x = hx end
        if sp.open_y and live then y = hy end
        -- in another part of the map: the exit into the scene itself the way takes
        local hop = live and G.jobguide.toward(rid, x, y)
        if hop then put({ x = hop.x, y = hop.y, room = hop.room, exit = true })
        else put({ x = x, y = y, room = room }) end
      elseif sp.rid == rid then
        here = true
      end
    end
    if not here and not e.st.auto then
      local _, want = way_of(e, rid)
      local exits, any = {}, false
      for _, hop in pairs(want or {}) do
        local l = hop.link
        if not l then
          exits[hop.to] = true; any = true
        elseif l.kind == "talk" or l.kind == "anim" then
          -- a person who takes the player there: where he stands
          local o = G.jobguide.objects(rid)[l.obj]
          local x, y, room = o and o.x, o and o.y, o and o.room
          if live and l.obj < G.field.count() then
            local a = 0x20 + 16 * l.obj
            if r8(a + 0xc) & 0x80 == 0 and (not cur_room or room == nil or room == cur_room) then
              x, y, room = r8(a), r8(a + 1), cur_room
            end
          end
          if x then put({ x = x, y = y, room = room }) end
        end
        -- a scene's own script moves the player by itself: no mark
      end
      if any then
        for _, m in ipairs(G.jobguide.exit_marks(rid, exits, live, map, goal_of(e))) do put(m) end
      end
    end
  end
  return out
end

-- Targets of the steps shown now, for the world map (lua/worldguide.lua): { rid, room }; a
-- step with no target of its own: its scene. None for a step that goes on by itself.
function M.targets()
  local out = {}
  for _, e in ipairs(current()) do
    if not e.st.auto then
      for _, sp in ipairs(e.spots) do out[#out + 1] = { rid = sp.rid, room = sp.room } end
      if #e.spots == 0 then out[#out + 1] = { rid = e.st.rid } end
    end
  end
  return out
end

-- Scenes the way from scene rid goes into first and the scenes holding targets (the map
-- browser's rows): set rid -> true.
function M.rows(rid)
  local set = {}
  if not G.jobguide.ready() then return set end
  for _, e in ipairs(current()) do
    for _, sp in ipairs(e.spots) do set[sp.rid] = true end
    if not e.st.auto then
      local _, want = way_of(e, rid)
      for _, hop in pairs(want or {}) do set[hop.to] = true end
    end
  end
  return set
end

-- ---------------------------------------------------------------------------------------
-- Text: the step nearest to the player (a target in this scene, then the fewest scene
-- changes), and the number of other steps shown. CP949, nil when no step is shown.

local text_cache = {}

function M.text()
  if not G.main_guide_text then return nil end
  local shown = current()
  if #shown == 0 then return nil end
  local pick = shown[1]
  if #shown > 1 and G.code and G.jobguide.ready() then
    local bd
    for _, e in ipairs(shown) do
      local d = way_of(e, G.code.rid)
      if d and (not bd or d < bd) then pick, bd = e, d end
    end
  end
  local t = K(pick.st.text)
  if #shown > 1 then t = F("%s 외 %d곳", t, #shown - 1) end
  return t, pick.st
end

-- ---------------------------------------------------------------------------------------
-- Log line of the guide now (headless checks: --main-guide-at N).

function M.log_plan()
  G.jobguide.analysis()
  local U = engine.utf8
  local shown = current()
  local rid = G.code and G.code.rid
  G.log(string.format("main guide: scene %s, %d step(s)", rid and res.tag(rid) or "?", #shown))
  for _, e in ipairs(shown) do
    local d, want
    if rid then d, want = way_of(e, rid) end
    local hops = {}
    for _, hop in pairs(want or {}) do
      hops[#hops + 1] = res.tag(hop.to) .. (hop.link and string.format("(%s %s)", hop.link.kind,
        tostring(hop.link.obj or hop.link.word)) or "")
    end
    d = tostring(d) .. " " .. table.concat(hops, " ")
    G.log(string.format("  step %s %s, dist %s", e.st.id, e.st.text, tostring(d)))
    -- the way to the first target: scene, how it is left (record / talk / scene script)
    local dist, _, prev = ways_from(e, rid)
    local goal
    for _, sp in ipairs(e.spots) do
      if dist[sp.rid] and (not goal or dist[sp.rid] < dist[goal]) then goal = sp.rid end
    end
    if goal and goal ~= rid then
      local path, r = {}, goal
      while prev[r] do
        local p = prev[r]
        table.insert(path, 1, res.tag(type(r) == "table" and r.rid or r) .. (p[2].link and "(" .. p[2].link.kind .. " " .. tostring(p[2].link.obj or p[2].link.word) .. ")" or ""))
        r = p[1]
      end
      G.log("    way " .. res.tag(rid) .. " > " .. table.concat(path, " > "))
    end
    for _, sp in ipairs(e.spots) do
      G.log(string.format("    target %s %s %s (%s,%s) room %s", res.tag(sp.rid), sp.kind,
        tostring(sp.obj or ""), tostring(sp.x), tostring(sp.y), tostring(sp.room)))
    end
  end
  local t = M.text()
  G.log("  text " .. (t and U(t) or "-"))
  if rid then
    for _, m in ipairs(M.marks(rid, true)) do
      G.log(string.format("  mark x %d y %d room %s%s", m.x, m.y, tostring(m.room), m.exit and " exit" or ""))
    end
  end
end

-- Check of the data (--main-guide-check): for each step, from the scene of the step before
-- it, the scene changes to its targets over the exits and the other scripts' op 14 whatever
-- the flags (nil: no way).
function M.check()
  local _, graph = G.jobguide.analysis()
  local links = G.jobguide.links()
  local function dist_from(from)
    local dist = { [from] = 0 }
    local q, h = { from }, 1
    while h <= #q do
      local a = q[h]; h = h + 1
      for _, list in ipairs({ graph[a] or {}, links[a] or {} }) do
        for _, e in ipairs(list) do
          if dist[e.to] == nil then dist[e.to] = dist[a] + 1; q[#q + 1] = e.to end
        end
      end
    end
    return dist
  end
  local prev
  for _, st in ipairs(steps()) do
    if prev then
      local dist = dist_from(prev.rid)
      local parts = {}
      for _, t in ipairs(st.targets) do
        parts[#parts + 1] = res.tag(t.rid) .. "=" .. tostring(dist[t.rid])
      end
      if #parts == 0 then parts[1] = res.tag(st.rid) .. "=" .. tostring(dist[st.rid]) end
      G.log(string.format("main guide check: %s from %s: %s", st.id, res.tag(prev.rid), table.concat(parts, " ")))
    end
    prev = st
  end
end

-- --main-guide-flags "0x401,!0x41e,item:0xab,!item:0xab": flags set / cleared and items
-- given / taken after loading (headless checks).
function M.set_terms(spec)
  for s in spec:gmatch("[^,%s]+") do
    local t = parse({ s })[1]
    if t.flag then vm.set_flag(t.flag, t.pos)
    elseif t.pos then if not G.items.has(t.item) then G.items.give(t.item) end
    elseif G.items.has(t.item) then G.items.take(t.item) end
  end
end

return M
