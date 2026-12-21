-- Guides on the world map (remaster): where the targets of the job taken (lua/jobguide.lua,
-- 의뢰 길잡이), of the main story's step (lua/mainguide.lua, 메인 길잡이) and the places of
-- glossary lines not heard yet (lua/glossguide.lua, 사전 대사 마커) are on the picture of
-- lua/worldmap.lua, marked with the blue, red and green '!' of the minimap. Only the
-- targets themselves, not the way there; each guide is shown while its switch is on.
--
-- A scene's place on the map is the one the player's marker would get there (ds:0x688 /
-- 0x68A): the place table's entry of the scene (DATA12 #8, header w16), changed by an op 64
-- of its set-up scripts (roads and caves: the room-enter script, a point for each group of
-- rooms). The scripts are run on a copy of the state. A scene that is not on the map (x = 0)
-- takes the place of the nearest scene its exits lead to that is.

local vm = require("vm")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local LIMIT = 20000              -- ops per set-up run (mapview.lua)

local function signed(v) return v >= 0x8000 and v - 0x10000 or v end

-- Map place of scene rid (in room ry * 16 + rx, nil: any), or nil when it has none.
local function own_place(G, rid, room)
  if G.code and G.code.rid == rid
     and (not room or not G.room_based or room == r8(7) * 16 + r8(6)) then
    local x = signed(r16(0x688))
    if x ~= 0 then return x, signed(r16(0x68a)) end
  end
  local s, code = G.jobguide.scene_code(rid)
  if not s then return nil end
  local x, y = 0, 0
  local all = mem.read(0, 0x10000)
  local ok, err = pcall(function()
    local b = code.b
    local function hdr(k) return b[2 * k] | b[2 * k + 1] << 8 end
    local t, o = res.get("DATA12#8") or "", 6 * hdr(16)
    local px, py = 0, 0
    if o + 6 <= #t then
      px, py = t:byte(o + 3) | t:byte(o + 4) << 8, t:byte(o + 5) | t:byte(o + 6) << 8
    end
    w16(0x688, px); w16(0x68a, py)
    for a = 0x430, 0x435 do w8(a, 0) end
    w8(0x2a, 0); w8(0x19, 0)
    w16(0x12, rid)
    w8(0x1f6a, 1)
    vm.setup_run(code, hdr(7), 0x20, LIMIT)
    w8(0x1f6a, 0)
    vm.setup_run(code, hdr(8), 0x20, LIMIT)
    if hdr(1) ~= 0 then
      -- the room asked for, else the rooms around it, nearest first
      local rt, rooms = res.get(hdr(1)), {}
      local rx, ry = room and room % 16 or 0, room and room // 16 or 0
      for i = 0, 255 do
        local sc = rt and #rt >= 2560 and rt:byte(i * 10 + 1)
        if i == room or sc and sc & 0x80 == 0 then
          rooms[#rooms + 1] = { i, room and math.abs(i % 16 - rx) + math.abs(i // 16 - ry) or 0 }
        end
      end
      table.sort(rooms, function(a, c) if a[2] ~= c[2] then return a[2] < c[2] end return a[1] < c[1] end)
      local before = mem.read(0, 0x2002)
      for _, r in ipairs(rooms) do
        mem.write(0, before)
        w8(6, r[1] % 16); w8(7, r[1] // 16)
        vm.setup_run(code, hdr(18), 0x20, LIMIT)
        if r16(0x688) ~= 0 then break end
      end
    end
    x, y = signed(r16(0x688)), signed(r16(0x68a))
  end)
  mem.write(0, all)
  if not ok then G.log("world guide: " .. res.tag(rid) .. ": " .. tostring(err)) end
  if x ~= 0 then return x, y end
end

-- The same, or the place of the nearest scene on the map its exits lead to. The third
-- result is that scene when it is another one.
function M.place(G, rid, room)
  local x, y = own_place(G, rid, room)
  if x then return x, y end
  local _, graph = G.jobguide.analysis()
  local queue, head, seen = { rid }, 1, { [rid] = true }
  while head <= #queue do
    for _, e in ipairs(graph[queue[head]] or {}) do
      if not seen[e.to] then
        seen[e.to] = true
        x, y = own_place(G, e.to)
        if x then return x, y, e.to end
        queue[#queue + 1] = e.to
      end
    end
    head = head + 1
  end
end

-- Marks now: list of { x, y, kind = "guide" | "mainguide" | "glossary" } in map pixels, the
-- corner the player's marker would have there; one for each place and kind.
function M.marks(G)
  local out, said = {}, {}
  if not (G.job_guide or G.main_guide or G.glossary_guide) then return out end
  local trace = engine.arg("guide-trace")
  G.jobguide.analysis()
  local function put(rid, room, kind)
    local x, y, by = M.place(G, rid, room)
    if trace then
      G.log(string.format("world guide: %s %s room %s at %s,%s%s", kind, res.tag(rid), tostring(room),
        tostring(x), tostring(y), by and " by " .. res.tag(by) or ""))
    end
    if not x then return end
    local k = kind .. x .. "," .. y
    if not said[k] then said[k] = true; out[#out + 1] = { x = x, y = y, kind = kind } end
  end
  if G.job_guide then
    local targets, why = G.jobguide.targets()
    -- a job done may be reported at any agency: the nearest, as on the minimap
    if why == "report" and G.code then
      local jg, spots = G.jobguide, {}
      for _, t in ipairs(targets) do spots[#spots + 1] = { rid = t.rid } end
      local dist = jg.ways_to(G.code.rid, jg.make_goal(spots, jg.event_hold, false))
      local list, best = {}, nil
      for _, t in ipairs(targets) do
        local d = dist[t.rid]
        if d and (not best or d < best) then list, best = {}, d end
        if d and d == best then list[#list + 1] = t end
      end
      if best then targets = list end
    end
    for _, t in ipairs(targets) do
      local room = t.rx and t.ry and t.rx < 0x80 and t.ry < 0x80 and t.ry * 16 + t.rx or nil
      put(t.rid, room, "guide")
    end
  end
  if G.main_guide then
    for _, t in ipairs(G.mainguide.targets()) do put(t.rid, t.room, "mainguide") end
  end
  if G.glossary_guide then
    for _, t in ipairs(G.glossguide.targets()) do put(t.rid, t.room, "glossary") end
  end
  return out
end

-- ---------------------------------------------------------------------------------------
-- Drawing: a '!' of the minimap at twice its size with a white edge, its foot on the middle
-- of the place (the player's marker, 16 x 16, stays in sight under it); one of another kind
-- (red main guide, green glossary guide) moves right of one it would cover. ox, oy: map pixel at the window's corner (x0, y0),
-- w x h: the window. avoid: { x, y, w, h } on the screen not drawn over (the name box).

local SCALE = 2

function M.draw(marks, ox, oy, x0, y0, w, h, avoid)
  local corner = require("corner")
  local g = corner.GLYPHS.guide
  local gw, gh = #g[1] * SCALE, #g * SCALE
  local placed = {}
  for _, m in ipairs(marks) do
    local x, y = m.x + 8 - gw // 2, m.y + 8 - gh
    for _, q in ipairs(placed) do
      if q[3] ~= m.kind and math.abs(q[1] - x) < gw + 2 and math.abs(q[2] - y) < gh then x = q[1] + gw + 4 end
    end
    placed[#placed + 1] = { x, y, m.kind }
    local sx, sy = x0 + x - ox, y0 + y - oy
    local function rect(rx, ry, rw, rh, c)
      local ax, ay = math.max(rx, x0), math.max(ry, y0)
      local bx, by = math.min(rx + rw, x0 + w), math.min(ry + rh, y0 + h)
      if bx > ax and by > ay then
        gfx.overlay_rect(ax, ay, bx - ax, by - ay, c[1] << 16 | c[2] << 8 | c[3])
      end
    end
    local hidden = avoid and sx - 2 < avoid[1] + avoid[3] and sx + gw + 2 > avoid[1]
      and sy - 2 < avoid[2] + avoid[4] and sy + gh + 2 > avoid[2]
    for pass = 1, hidden and 0 or 2 do
      for gy = 1, #g do
        for gx = 1, #g[gy] do
          if g[gy]:byte(gx) == 35 then
            local px, py = sx + (gx - 1) * SCALE, sy + (gy - 1) * SCALE
            if pass == 1 then rect(px - 1, py - 1, SCALE + 2, SCALE + 2, corner.WANT.frame)
            else rect(px, py, SCALE, SCALE, corner.WANT[m.kind]) end
          end
        end
      end
    end
  end
end

return M
