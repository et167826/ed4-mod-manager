-- lang: dev (check tool: its text stays Korean)
-- 걷기 표시 (remaster check view, F8; field menu -> 디버그): over the field, the cells the
-- player cannot get to from where he stands now are tinted red, and the edges between two
-- reachable cells he stands at different heights on are drawn in cyan. It shows the walk
-- rules themselves (lua/field.lua: try_step, the height model of Scene::solid), so a place
-- where the picture and the walking disagree (a 신4 map pack picture over the original's
-- heights, src/map_pack.h) shows at a glance.
--
-- Reachable: every position field.reach finds from the player's (x, y, z) with his frame
-- mask, single steps in the 8 directions with climbs and falls, within the movement range
-- and height-check rows in force (the room of a room scene). Other objects (people) are
-- left out, as they move. A position covers the two cells of the figure's feet (x, x + 1
-- on row y); the height shown for a cell is the lowest it is reached at. Empty cells (no
-- map there) are not tinted. Reached again when the player stands where the last search
-- did not reach, the scene or room changes, or every RECHECK ticks (scripts change cells).
--
-- Drawn as true-colour overlays (gfx.overlay_rect) at the map position the field window
-- shows now (view.origin: the shown page's camera, between two cells on the smooth
-- screen); hidden while a menu, a text window or a battle is on the screen
-- (corner.blocked) and while the window shows no plain field drawing (a room scroll, an
-- effect), and with 디버그 (system menu, G.debug_mode) off, when F8 does nothing either. It reads the game state only and changes nothing. Off at start, not saved.
-- Headless key scripts: token `f8`.

local M = {}
local r8 = mem.r8
local G

local HERO = 0x20
local RECHECK = 60
local RED, CYAN = 0xff2020, 0x00e6ff

local cache                       -- { key =, ticks =, cover = {[y*128+x] = lowest z} }

function M.init(game) G = game end

function M.on() return G.walk_view end

function M.set(on)
  if on == nil then on = not G.walk_view end
  G.walk_view = on
  cache = nil
  require("notice").show(on and "걷기 표시 켬" or "걷기 표시 끔")
end

-- main.lua update(), once per tick: the F8 key.
function M.tick()
  if G.title then return end
  if G.debug_mode and G.keys.pressed_key("f8") then M.set() end
  if cache then cache.ticks = cache.ticks + 1 end
end

local function search()
  local x, y, z = r8(HERO), r8(HERO + 1), r8(HERO + 2)
  local key = string.format("%s %d %d", G.tag or "?", r8(6), r8(7))
  if cache and cache.key == key and cache.ticks < RECHECK then
    local s = cache.seen[y * 128 + x]
    if s and s[z] then return cache end
  end
  local seen = G.field.reach(x, y, z, scene.frame_mask(r8(HERO + 4)))
  local cover = {}
  for k, zs in pairs(seen) do
    for h in pairs(zs) do
      for c = 0, 1 do
        local kk = k + c
        if not cover[kk] or h < cover[kk] then cover[kk] = h end
      end
    end
  end
  cache = { key = key, ticks = 0, seen = seen, cover = cover }
  return cache
end

local FX, FY, FW, FH = 64, 8, 512, 256        -- field window (src/render.h)

local function rect(x, y, w, h, c, a)
  local x0, y0 = math.max(x, FX), math.max(y, FY)
  local x1, y1 = math.min(x + w, FX + FW), math.min(y + h, FY + FH)
  if x1 > x0 and y1 > y0 then gfx.overlay_rect(x0, y0, x1 - x0, y1 - y0, c, a) end
end

function M.draw()
  if not G.debug_mode or not G.walk_view or not G.tag or G.corner.blocked() then return end
  local px, py = view.origin()
  if not px then return end
  local cover = search().cover
  local cx0, cy0 = px // 16, py // 16
  for cy = cy0, cy0 + 16 do
    for cx = cx0, cx0 + 32 do
      if cx >= 0 and cx < 128 and cy >= 0 and cy < 80 then
        local sx, sy = FX + cx * 16 - px, FY + cy * 16 - py
        local v = scene.cell(cx, cy)
        local z = cover[cy * 128 + cx]
        if not z then
          if not (v >= 0x4000 and v < 0x8000) then rect(sx, sy, 16, 16, RED, 110) end
        else
          local zr = cx < 127 and cover[cy * 128 + cx + 1]
          if zr and zr ~= z then rect(sx + 15, sy, 2, 16, CYAN, 230) end
          local zd = cy < 79 and cover[(cy + 1) * 128 + cx]
          if zd and zd ~= z then rect(sx, sy + 15, 16, 2, CYAN, 230) end
        end
      end
    end
  end
end

return M
