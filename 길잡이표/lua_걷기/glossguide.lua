-- Glossary guide (remaster): where a line of the glossary (lua/glossary.lua) not heard yet
-- can be heard now, shown on the minimap (lua/corner.lua) and the map browser
-- (lua/mapview.lua) as a green '!'. Off by default; 사전 대사 마커 in the field menu's
-- convenience window turns it on, kept with the save (lua/playopts.lua).
--
-- Only the lines the data marks side (lua/glossary_data.lua: heard by talking to someone,
-- looking at something, a job or a choice, not in a scene every play goes through), with
-- their places in lua/glossary_spots.lua (구4_도구\사전\glossary_spots.py): the person
-- (object n, its talk or animation) or the examine record n of the line's scene that
-- reaches the line (or of another scene: the way into a scene whose line plays by itself
-- on entering, the spirits' cave C#45, or the castle gate that leads to the talk of a
-- mod's job), and the ways there, lists of terms one of which
-- must hold now.
-- Terms: flag f / !f (flags 0..0x2F are the scene's own: known in the scene played only,
-- elsewhere they hold), item:i, job:j=s (job j in state s), taken:j (job j taken),
-- party:c (c in the party).
--
-- A place is marked in its own scene (the world map, lua/worldguide.lua: on the scene's
-- place, M.targets), while the line is not heard in this play
-- (glossary.quote_seen) and a way to it holds: a person where he stands (jobguide
-- present_in, in the scene played where he is now; one not standing there is not marked),
-- a record in the middle of its rectangle (mainguide.spot_of).

local vm = require("vm")

local M = {}
local G
local r8 = mem.r8
local LOCAL_FLAGS = 0x30

local DATA

function M.init(game) G = game end

local function parse(list)
  local out = {}
  for _, s in ipairs(list or {}) do
    local t = { pos = true }
    if s:sub(1, 1) == "!" then t.pos = false; s = s:sub(2) end
    local j, st = s:match("^job:(%d+)=(%d+)$")
    if j then t.job, t.state = tonumber(j), tonumber(st)
    elseif s:sub(1, 6) == "taken:" then t.taken = tonumber(s:sub(7))
    elseif s:sub(1, 5) == "item:" then t.item = tonumber(s:sub(6))
    elseif s:sub(1, 6) == "party:" then t.party = tonumber(s:sub(7))
    else t.flag = tonumber(s) end
    out[#out + 1] = t
  end
  return out
end

local function data()
  if DATA then return DATA end
  DATA = {}
  local ok, list = pcall(require, "glossary_spots")
  for _, e in ipairs(ok and list or {}) do
    local d = { key = e.key, rid = res.id(e.scene), spots = {} }
    for _, sp in ipairs(e.spots) do
      local ways = {}
      for _, w in ipairs(sp.ways) do ways[#ways + 1] = parse(w) end
      d.spots[#d.spots + 1] = { kind = sp.kind, n = sp.n, ways = ways,
                                rid = sp.scene and res.id(sp.scene) or d.rid }
    end
    DATA[#DATA + 1] = d
  end
  return DATA
end

local function holds(t, rid)
  if t.flag then
    if t.flag < LOCAL_FLAGS and not (G.code and G.code.rid == rid) then return true end
    return vm.flag(t.flag) == t.pos
  end
  if t.item then return G.items.has(t.item) == t.pos end
  if t.job then return (vm.job_get(t.job) == t.state) == t.pos end
  if t.taken then return (r8(0x8df) == t.taken) == t.pos end
  if t.party then
    local here = false
    for k = 0, 3 do if r8(0x660 + k) == t.party then here = true end end
    return here == t.pos
  end
  return true
end

local function open_now(sp, rid)
  for _, w in ipairs(sp.ways) do
    local all = true
    for _, t in ipairs(w) do
      if not holds(t, rid) then all = false; break end
    end
    if all then return true end
  end
  return false
end

-- Marks of scene rid in map cells: { x, y, room = ry * 16 + rx or nil }. live: rid is the
-- scene played.
function M.marks(rid, live)
  local out, said = {}, {}
  local function put(x, y, room)
    local k = x .. "," .. y .. "," .. tostring(room)
    if not said[k] then said[k] = true; out[#out + 1] = { x = x, y = y, room = room } end
  end
  local hx, hy = r8(0x20), r8(0x21)
  for _, e in ipairs(data()) do
    local here = false
    for _, sp in ipairs(e.spots) do here = here or sp.rid == rid end
    if here and G.glossary.quote_seen(e.key) == false then
      for _, sp in ipairs(e.spots) do
        if sp.rid == rid and open_now(sp, rid) then
          if sp.kind == "obj" and live then
            -- where he stands now (in a room scene, in the room played); not standing: none
            local a = 0x20 + 16 * sp.n
            if sp.n < G.field.count() and r8(a + 0xc) & 0x80 == 0 then
              put(r8(a), r8(a + 1), G.room_based and r8(7) * 16 + r8(6) or nil)
            end
          elseif sp.kind == "obj" then
            for _, p in ipairs(G.jobguide.present_in(rid)[sp.n] or {}) do put(p.x, p.y, p.room) end
          else
            local p = G.mainguide.spot_of({ kind = "rec", rid = rid, n = sp.n })
            if p and p.x then
              put(p.open_x and live and hx or p.x, p.open_y and live and hy or p.y, p.room)
            end
          end
        end
      end
    end
  end
  return out
end

-- Scenes with a mark now, for the world map (lua/worldguide.lua): { rid, room }.
function M.targets()
  local out, said = {}, {}
  for _, e in ipairs(data()) do
    for _, sp in ipairs(e.spots) do
      if not said[sp.rid] then
        said[sp.rid] = true
        local ms = M.marks(sp.rid, G.code ~= nil and G.code.rid == sp.rid)
        if #ms > 0 then out[#out + 1] = { rid = sp.rid, room = ms[1].room } end
      end
    end
  end
  return out
end

return M
