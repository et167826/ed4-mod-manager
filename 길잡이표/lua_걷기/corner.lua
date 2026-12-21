-- Corner windows on the field (remaster): M = minimap, Q = the job taken at the agency.
-- Either one is drawn at the top right of the field window over the field each frame,
-- while the game runs; nothing under it is saved or put back. One key opens its window
-- and closes the other; the same key again closes it. A window closes by itself when a
-- menu window, a text window, a battle or the world map is on the screen.
--
-- Minimap, two styles (ini minimap_style). picture (default): the scene's own picture
-- without sprites (scene.picture: tiles, map pack, cells and colours as the game has them
-- now), shrunk to fit, as true-colour overlays like the map browser (draw_picture).
-- plain: the ground model below in the scene's palette colours. Scrolling scenes (towns,
-- fields): the camera's range of the 128x80 map (plain: one pixel per cell, two when it
-- fits), with the window's 32x16 cells framed. Room scenes (dungeons): the 16x16 room grid
-- (ds:0x53A8 of the map segment, scene.room_screen), each room its 32x16 screen of the map
-- shrunk, the current room (ds:6 / ds:7) framed.
-- Ground (plain): cells where a standing figure has ground and a free body (the height model of
-- field.lua: ground on the row below at the height under the feet, no solid cell in the
-- four body rows going up one height per row), joined by steps of at most one height;
-- shown are those joined to the player (scrolling scenes) or to the room's edges at the
-- heights they are crossed at (room scenes). Roofs and wall tops are not joined to them.
-- Dots: the player (object 0) and the shown objects (+C bit 0x80 clear). The party
-- members are not field objects in this game; only the player walks the field. An object
-- whose talk script would now show a line not seen yet (seen.lua) has its own colour; a
-- keeper whose talk opens a shop, guild, agency or inn menu, or who stands at a counter
-- whose examine record opens one (seen.keeper), is drawn as the glyph of its kind instead
-- of a dot; a counter with no keeper standing at it has the glyph at its own centre.
-- A party member standing in the field as an NPC (seen.companion) has a glyph of its own,
-- its edge green instead of black while it would say a line not seen yet.
-- Treasure chests not opened yet (lua/chests.lua current) have a chest glyph, in every room
-- of a room scene; a chest drawn as an object has no dot. Like the objects, they are drawn
-- over the cells the plain style has not reached yet as well.
--
-- Exit arrows (exit_arrows): a white arrow where the player leaves the scene, pointing the
-- way out, a door glyph on a door inside the map; only exits open as the flags stand now.
--
-- Job guide (lua/jobguide.lua, 의뢰 길잡이 in the convenience window): while a job is
-- taken, a blue '!' over the place to go to in this scene (the person, the examine record,
-- the objects an event shows) or, when it is in another scene, at the exit toward it on
-- the shortest way; an exit open along a side of the map stands level with the player.
-- Marks outside the picture are drawn at its edge. The '!' has a white edge (the inn's
-- glyph is blue as well).
--
-- Main story guide (lua/mainguide.lua, 메인 길잡이 in the convenience window): a red '!'
-- the same way over the targets of the story's step under way or on the exit toward them
-- (one for each way of a group of steps taken in any order), moved right of a blue '!' it
-- would cover; under the minimap the step's line, right-aligned to it after a red '!'.
--
-- Minimap window (ini minimap_window=1, 미니맵 별도 창 of the graphics menu): the minimap in a
-- window of its own beside the game's (side.*), as big as the window allows, the main guide's
-- line at its foot. It is up from the start of play until the minimap key or its close button
-- takes it away, also beside the job window. Under text, menus and battles it keeps its last
-- picture (the marks read the scripts, which are then running); a scene entered with text on
-- the screen shows the map and the player alone until then. A battle met on entering a scene
-- or a room is set up before the first frame there (game.lua load_scene, enter_room): the
-- first frame of the battle draws the new place, without the battle's objects, and that
-- picture is kept. Where the user puts it is kept in
-- lantern.ini (minimap_window_place=x,y,w,h). With the game full screen on the only display
-- there is no place for it: the minimap is in the corner then.
--
-- Job window: the job in ds:0x8DF (0 = none) with its title, description and reward as
-- the agency's details window draws them (guilds.lua, cs:b7c1), and a line when the job
-- is done (state 3) and waits to be reported at the agency. The mining job names the gem
-- asked for once the overseer has told it (gem_text).

local ui = require("ui")
local guilds = require("guilds")
local hidden_scenes = require("hidden_scenes")

local M = {}
local r8 = mem.r8
local K = require("lang").K
local G

local open                       -- nil, "map" or "job"
local win = true                 -- the minimap's window is wanted (the key, its close button)
local win_on                     -- the option minimap_window

-- The minimap being drawn: the largest picture (w, h), the most pixels per cell of the two
-- styles, side = in the window of its own (sw x sh), bare = the map and the player alone.
local MAX_W, MAX_H = 192, 112    -- largest picture inside the field window's corner
local CORNER = { w = MAX_W, h = MAX_H, pic = 4, plain = 2 }
local T = CORNER

function M.init(game) G = game end

-- ---------------------------------------------------------------------------------------
-- When it may show

local function blocked()
  if G.title or not G.code then return true end
  if not ui.empty() then return true end                     -- menus, shops, saves
  -- text window state ds:0x8820 (text.lua), the battle's panel
  if r8(0x8820) ~= 0 or G.text.panel() == "battle" then return true end
  local b = package.loaded["battle"]
  if b and b.active() then return true end
  if require("worldmap").active() then return true end       -- the world map takes the window
  return false
end

M.blocked = blocked

function M.window_on()
  if win_on == nil then
    win_on = (engine.arg("minimap-window") or "0") ~= "0"
  end
  return win_on
end

-- The option switched: the minimap shown goes over to its new place.
function M.set_window(on)
  if on then
    win = true
    if open == "map" then open = nil end
  elseif M.window_on() and win and not open then open = "map" end
  win_on = on
end

local function separate() return M.window_on() and side.room() end

-- Main-loop frame (game.lua frame): the keys.
function M.frame_keys()
  -- the job guide reads the scripts a little each frame once it is on (jobguide.ready)
  -- (and while the minimap is open, for its exit arrows)
  local sep = separate()
  if sep and open == "map" then open, win = nil, true end
  if G.job_guide or G.main_guide or G.glossary_guide or open == "map" or sep and win then G.jobguide.ready(0.006) end
  local want
  if G.keys.pressed_key("m") then want = "map" elseif G.keys.pressed_key("q") then want = "job" end
  if not want then return end
  if want == "map" and sep then win = not win return end
  if open == want then open = nil else open = want end
end

function M.close() open = nil end
function M.is_open() return open end

-- ---------------------------------------------------------------------------------------
-- Colours: palette entries nearest to the wanted ones, looked up once per scene (the
-- scene's palette is the field's).

local WANT = {
  back = { 0, 0, 0 }, wall = { 48, 48, 64 }, other = { 96, 96, 112 }, floor = { 176, 176, 176 },
  frame = { 255, 255, 255 }, hero = { 255, 64, 32 }, npc = { 64, 224, 255 },
  unseen = { 48, 192, 64 },        -- green: the yellows of the town palettes are near the hero's orange
  -- keeper glyphs (GLYPHS)
  item = { 255, 96, 208 }, weapon = { 224, 224, 232 }, job = { 224, 176, 112 },
  magic = { 176, 96, 255 }, sword = { 255, 224, 48 }, inn = { 64, 112, 255 },
  info = { 255, 136, 64 }, shop = { 255, 200, 96 },
  party = { 255, 240, 176 },       -- companions (seen.companion)
  chest = { 232, 160, 32 },        -- unopened treasure chests (lua/chests.lua)
  guide = { 48, 112, 255 },        -- the job guide's '!' (jobguide.lua)
  mainguide = { 232, 24, 24 },     -- the main story guide's '!' (mainguide.lua)
  glossary = { 48, 192, 64 },      -- the glossary guide's '!' (glossguide.lua): the unseen dots' green
  exit = { 255, 255, 255 },        -- exit arrows (exit_arrows)
}

-- Keeper glyphs: rows of '#' (glyph colour), drawn centred on the object with a back
-- coloured edge around them, one per keeper kind (seen.lua KEEPER), each in its own colour
-- (WANT, same name). "shop" is for a kind with no glyph of its own.
local GLYPHS = {
  item   = { ".###.", "..#..", ".###.", "#####", ".###." },   -- a potion
  weapon = { "..#..", "..#..", "..#..", ".###.", "..#.." },   -- a sword
  job    = { "###..", "#.##.", "#...#", "#...#", "#####" },   -- a sheet of paper
  magic  = { "..#..", "#####", ".###.", ".#.#.", "#...#" },   -- a star
  sword  = { "#...#", ".#.#.", "..#..", ".#.#.", "#...#" },   -- crossed swords
  inn    = { "#....", "#.###", "#####", "#...#", "#...#" },   -- a bed
  info   = { ".....", ".###.", "#.#.#", ".###.", "....." },   -- an eye
  shop   = { "..#..", ".###.", "#####", ".#.#.", ".#.#." },   -- a house with a door
  party  = { "..#..", ".###.", "#.#.#", "..#..", ".#.#." },   -- a figure (companion)
  chest  = { ".###.", "#...#", "#####", "#.#.#", "#####" },   -- a chest with its lock
  guide  = { "###", "###", "###", "###", ".#.", "...", "###", "###" },   -- '!' (job guide)
}
GLYPHS.mainguide = GLYPHS.guide                                         -- '!' (main story guide)
GLYPHS.glossary = GLYPHS.guide                                          -- '!' (glossary guide)
-- exit arrows (exit_arrows): the way out, and a door (an exit entered without a direction)
GLYPHS.exit_up    = { "...#...", "..###..", ".#####.", "#######", "..###..", "..###.." }
GLYPHS.exit_down  = { "..###..", "..###..", "#######", ".#####.", "..###..", "...#..." }
GLYPHS.exit_left  = { "...#..", "..##..", ".#####", "######", ".#####", "..##..", "...#.." }
GLYPHS.exit_right = { "..#...", "..##..", "#####.", "######", "#####.", "..##..", "..#..." }
GLYPHS.exit_door  = { "..#..", ".###.", "##.##", ".###.", "..#.." }
M.GLYPHS = GLYPHS
M.WANT = WANT
local GLYPH_KINDS = { "item", "weapon", "job", "magic", "sword", "inn", "info", "shop", "party", "guide", "chest",
                      "mainguide", "glossary", "exit" }
-- glyph -> colour (WANT name) where it is not the glyph's own name
local GLYPH_COLOUR = { exit_up = "exit", exit_down = "exit", exit_left = "exit", exit_right = "exit",
                       exit_door = "exit" }
M.GLYPH_COLOUR = GLYPH_COLOUR

local function palette_colours()
  local pal = {}
  for i = 0, 15 do pal[i] = { scene.get_rgb(i) } end
  local out, used = {}, {}
  local function near(rgb, avoid)
    local best, bd
    for i = 0, 15 do
      if not avoid[i] then
        local c = pal[i]
        local d = (c[1] - rgb[1]) ^ 2 * 3 + (c[2] - rgb[2]) ^ 2 * 4 + (c[3] - rgb[3]) ^ 2 * 2
        if not bd or d < bd then best, bd = i, d end
      end
    end
    return best
  end
  -- black, the frame and the dots first, then the ground shades, each a different entry
  for _, k in ipairs({ "back", "frame", "hero", "npc", "unseen", "floor", "other", "wall" }) do
    out[k] = near(WANT[k], used)
    used[out[k]] = true
  end
  -- glyphs: never black or a dot's colour, and each its own entry while the palette has
  -- one not much farther off than the nearest (glyphs have a black edge, so the ground
  -- shades may be used)
  local dots = { [out.back] = true, [out.hero] = true, [out.npc] = true, [out.unseen] = true }
  local taken = {}
  local function dist(rgb, i)
    local c = pal[i]
    return (c[1] - rgb[1]) ^ 2 * 3 + (c[2] - rgb[2]) ^ 2 * 4 + (c[3] - rgb[3]) ^ 2 * 2
  end
  for _, k in ipairs(GLYPH_KINDS) do
    if k == "glossary" then
      out[k] = out.unseen            -- green whatever the palette: its '!' is no dot
      goto next
    end
    local any = near(WANT[k], dots)
    local avoid = {}
    for i in pairs(dots) do avoid[i] = true end
    for i in pairs(taken) do avoid[i] = true end
    local own = near(WANT[k], avoid)
    if own and dist(WANT[k], own) <= dist(WANT[k], any) * 2 + 3 * 48 * 48 then out[k] = own
    else out[k] = any end
    taken[out[k]] = true
    ::next::
  end
  return out
end

-- ---------------------------------------------------------------------------------------
-- Ground model

local function top(x, r)
  local v = scene.cell(x, r)
  local L = v & 0x3f
  if v < 0x8000 then
    if L == 0 then return nil end
    return L
  end
  for d = 13, 1, -1 do
    if scene.solid(x, r, L + d) then return L + d end
  end
  return L
end

-- Height a standing figure has at (x, y), or nil.
local function stand_z(x, y)
  if y + 1 >= 80 then return nil end
  local t = top(x, y + 1)
  if not t then return nil end
  local z = t + 1
  for k = 0, 3 do
    if y - k >= 0 and scene.solid(x, y - k, z + k) then return nil end
  end
  return z
end

-- z[y * 128 + x] for the cells of the rectangle.
local function heights(x0, y0, w, h)
  local z = {}
  for y = y0, y0 + h - 1 do
    for x = x0, x0 + w - 1 do z[y * 128 + x] = stand_z(x, y) or false end
  end
  return z
end

-- Cells reached from the seed cells (indices y * 128 + x) by steps to a neighbour (or two
-- rows up / down) within one height.
local function reach(z, x0, y0, w, h, seeds)
  local seen, stack = {}, {}
  for _, i in ipairs(seeds) do
    if z[i] and not seen[i] then seen[i] = true; stack[#stack + 1] = i end
  end
  while #stack > 0 do
    local i = table.remove(stack)
    local x, y = i % 128, i // 128
    local zi = z[i]
    for _, d in ipairs({ { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 }, { 0, 2 }, { 0, -2 } }) do
      local nx, ny = x + d[1], y + d[2]
      if nx >= x0 and nx < x0 + w and ny >= y0 and ny < y0 + h then
        local j = ny * 128 + nx
        local zj = z[j]
        if zj and not seen[j] and math.abs(zj - zi) <= 1 then
          seen[j] = true
          stack[#stack + 1] = j
        end
      end
    end
  end
  return seen
end

-- Rows of a picture (pixel colour keys) as runs { x, y, w, key }.
local function runs_of(pix, w, h)
  local out = {}
  for y = 0, h - 1 do
    local x = 0
    while x < w do
      local k = pix[y * w + x]
      local e = x + 1
      while e < w and pix[y * w + e] == k do e = e + 1 end
      if k ~= "back" then out[#out + 1] = { x, y, e - x, k } end
      x = e
    end
  end
  return out
end

-- ---------------------------------------------------------------------------------------
-- Minimap pictures

local cache                      -- the current scene's picture

-- Scrolling scene: the camera's range (ds:2..5) plus the window, s pixels per cell.
local function build_free()
  local x0, x1, y0, y1 = r8(2), r8(3), r8(4), r8(5)
  local w, h = math.min(x1 + 32, 128) - x0, math.min(y1 + 16, 80) - y0
  local s = math.max(1, math.min(T.w // w, T.h // h, T.plain))
  local z = heights(x0, y0, w, h)
  local c = { kind = "free", x0 = x0, y0 = y0, cw = w, ch = h, s = s, w = w * s, h = h * s, z = z }
  return c
end

-- The ground reached from the player, added to what was drawn before: a cell the player
-- passes over that the drawn ground does not reach (a door, a step at another height)
-- adds its own ground without taking the rest away.
local function paint_free(c, hx, hy)
  local seen = reach(c.z, c.x0, c.y0, c.cw, c.ch, { hy * 128 + hx })
  for i in pairs(c.seen or {}) do seen[i] = true end
  local pix = {}
  for y = 0, c.ch - 1 do
    for x = 0, c.cw - 1 do
      local i = (c.y0 + y) * 128 + c.x0 + x
      pix[y * c.cw + x] = seen[i] and "floor" or "back"
    end
  end
  c.runs = runs_of(pix, c.cw, c.ch)
  c.seen = seen
end

-- Ground of a room screen: what is reached from the room's edges at the heights the
-- edges are crossed at (the edge table ds:0x2B82, field.edge_z; sides 0 left, 1 top,
-- 2 right, 3 bottom, where the player stands at x 0 / 30, y 0 / 15 of the screen), and
-- from the player in his room. Without any of them, every cell a figure can stand on.
local function screen_ground(sc, sx, sy)
  local z = heights(sx, sy, 32, 16)
  local seeds = {}
  local function seed(x, y, ez)
    local i = y * 128 + x
    if z[i] and math.abs(z[i] - ez) <= 1 then seeds[#seeds + 1] = i end
  end
  for side = 0, 3 do
    local ez = G.field.edge_z(sc, side)
    if ez then
      for k = 0, 31 do
        if side == 1 then seed(sx + k, sy, ez); seed(sx + k, sy + 1, ez)
        elseif side == 3 then seed(sx + k, sy + 15, ez); seed(sx + k, sy + 14, ez) end
      end
      for k = 0, 15 do
        if side == 0 then seed(sx, sy + k, ez); seed(sx + 1, sy + k, ez)
        elseif side == 2 then seed(sx + 30, sy + k, ez); seed(sx + 31, sy + k, ez) end
      end
    end
  end
  if scene.room_screen(r8(6), r8(7)) == sc then seeds[#seeds + 1] = r8(0x21) * 128 + r8(0x20) end
  if #seeds == 0 then
    local all = {}
    for i, v in pairs(z) do if v then all[i] = true end end
    return all
  end
  return reach(z, sx, sy, 32, 16, seeds)
end

-- Room scene: rooms in the bounding box of the grid's rooms, cells shrunk by f (1, 2, 4)
-- per pixel, 1 pixel between rooms.
local function build_rooms()
  local rx0, ry0, rx1, ry1 = 16, 16, -1, -1
  for ry = 0, 15 do
    for rx = 0, 15 do
      if scene.room_screen(rx, ry) >= 0 then
        rx0, ry0 = math.min(rx0, rx), math.min(ry0, ry)
        rx1, ry1 = math.max(rx1, rx), math.max(ry1, ry)
      end
    end
  end
  if rx1 < 0 then return nil end
  local nx, ny = rx1 - rx0 + 1, ry1 - ry0 + 1
  local f = 1
  while f < 8 and (nx * (32 // f + 1) - 1 > T.w or ny * (16 // f + 1) - 1 > T.h) do f = f * 2 end
  local pw, ph = 32 // f, 16 // f
  local c = { kind = "rooms", rx0 = rx0, ry0 = ry0, nx = nx, ny = ny, f = f, pw = pw, ph = ph,
              w = nx * (pw + 1) - 1, h = ny * (ph + 1) - 1 }
  c.rooms = {}
  for ry = ry0, ry1 do
    for rx = rx0, rx1 do
      if scene.room_screen(rx, ry) >= 0 then c.rooms[#c.rooms + 1] = { rx - rx0, ry - ry0 } end
    end
  end
  -- 4 or more cells per pixel: plain blocks. Otherwise the screens' pictures (several
  -- rooms may show one screen).
  c.runs = {}
  if f >= 4 then return c end
  local screens = {}
  for ry = ry0, ry1 do
    for rx = rx0, rx1 do
      local sc = scene.room_screen(rx, ry)
      if sc >= 0 and not screens[sc] then
        local sx, sy = (sc & 3) * 32, ((sc >> 2) & 7) * 16
        local seen = screen_ground(sc, sx, sy)
        local pix = {}
        for py = 0, ph - 1 do
          for px = 0, pw - 1 do
            local k = "wall"
            for dy = 0, f - 1 do
              for dx = 0, f - 1 do
                if seen[(sy + py * f + dy) * 128 + sx + px * f + dx] then k = "floor" end
              end
            end
            pix[py * pw + px] = k
          end
        end
        screens[sc] = runs_of(pix, pw, ph)
      end
    end
  end
  for ry = ry0, ry1 do
    for rx = rx0, rx1 do
      local sc = scene.room_screen(rx, ry)
      if sc >= 0 then
        local ox, oy = (rx - rx0) * (pw + 1), (ry - ry0) * (ph + 1)
        for _, r in ipairs(screens[sc]) do
          c.runs[#c.runs + 1] = { ox + r[1], oy + r[2], r[3], r[4] }
        end
      end
    end
  end
  return c
end

local function current_map()
  local old = cache and cache.code == G.code and cache or nil
  if old and old.for_w == T.w and old.for_h == T.h then return old end
  cache = G.room_based and build_rooms() or build_free()
  if cache then
    cache.code, cache.for_w, cache.for_h = G.code, T.w, T.h
    cache.seen = old and old.seen                -- the window sized: the ground found stays
    cache.col = palette_colours()
    cache.rgb = {}
    for k, i in pairs(cache.col) do
      local r, g, b = scene.get_rgb(i)
      cache.rgb[k] = r << 16 | g << 8 | b
    end
  end
  return cache
end

-- Marks over the map, drawn by put(x, y, w, h, key) (key = a WANT name): a keeper's glyph
-- with a black edge (or the edge colour given), a dot, an outline.
local function painter(put, edged)
  local P = {}
  function P.dot(x, y, key, size)
    if edged then put(x - size // 2 - 1, y - size // 2 - 1, size + 2, size + 2, "back") end
    put(x - size // 2, y - size // 2, size, size, key)
  end
  function P.glyph(x, y, kind, edge)
    kind = GLYPHS[kind] and kind or "shop"
    local g = GLYPHS[kind]
    local h, w = #g, #g[1]
    local x0, y0 = x - w // 2, y - h // 2
    for pass = 1, 2 do
      for gy = 1, h do
        for gx = 1, w do
          if g[gy]:byte(gx) == 35 then
            if pass == 1 then put(x0 + gx - 2, y0 + gy - 2, 3, 3, edge or "back")
            else put(x0 + gx - 1, y0 + gy - 1, 1, 1, GLYPH_COLOUR[kind] or kind) end
          end
        end
      end
    end
  end
  -- outline of (x, y, w, h) clipped to the box (bx, by, bw, bh)
  function P.outline(x, y, w, h, key, bx, by, bw, bh)
    local x0, y0 = math.max(x, bx or x), math.max(y, by or y)
    local x1 = math.min(x + w, bx and bx + bw or x + w)
    local y1 = math.min(y + h, by and by + bh or y + h)
    if x1 <= x0 or y1 <= y0 then return end
    if y >= y0 then put(x0, y, x1 - x0, 1, key) end
    if y + h <= y1 then put(x0, y + h - 1, x1 - x0, 1, key) end
    if x >= x0 then put(x, y0, 1, y1 - y0, key) end
    if x + w <= x1 then put(x + w - 1, y0, 1, y1 - y0, key) end
  end
  return P
end

-- Object k's mark: a keeper glyph, a companion glyph (edge green: a line not seen yet), or
-- a dot in the seen / unseen colour.
local function object_mark(P, k, x, y, size)
  local kind = G.seen.keeper(k)
  if kind then P.glyph(x, y, kind)
  elseif G.seen.companion(k) then P.glyph(x, y, "party", G.seen.unseen(k) and "unseen" or nil)
  else P.dot(x, y, G.seen.unseen(k) and "unseen" or "npc", size) end
end

-- A chest drawn as an object (lua/chests.lua): no dot, the chest glyph stands for it.
-- A bare map has no objects' marks at all.
local function chest_object(k, x, y) return T.bare or G.chests.is_object(G.code, k, x, y) end
local function counter_marks() return T.bare and {} or G.seen.counter_marks() end

-- Unopened chests (chests.current) as picture points by at(x, y, room) -> px, py or nil.
local function chest_marks(P, at)
  if T.bare then return end
  for _, m in ipairs(G.chests.current()) do
    local px, py = at(m.x, m.y, m.room)
    if px then P.glyph(px, py, "chest") end
  end
end

-- ---------------------------------------------------------------------------------------
-- Exit arrows
--
-- Where the player leaves the scene, and into which scenes (jobguide.exit_records: the exit
-- records with an op 14 that holds as the flags stand now; an exit opened only later by a
-- flag, an item or a job has no arrow until then). The arrow points the way out: the
-- direction key the record asks for (its flags), else the side of the map (of the room's
-- screen in a room scene) the record lies along, at most 2 cells from it. A record inside
-- the map entered by any step or by the action key (a door, stairs, a lift's panel) has a
-- door glyph. An arrow stands on each opening of the record (where the way meets it,
-- lua/exit_spots.lua), else on its middle; arrows of the same direction and scenes at
-- most 3 cells apart make one. In a room scene those of one record make one, on the biggest
-- opening: rocks on the room's edge part the way there (J#144), but it is one way out.
-- Scenes of lua/hidden_scenes.lua (endings, events of the story: 세타's D#77..D#80) are
-- left out of an arrow's scenes; an arrow with none left is not drawn.

local OFF_AREA = 3                -- cells an exit may lie off the cells shown (B#10's way up: 3)
local KEY_DIR = { [1] = "up", [2] = "down", [4] = "left", [8] = "right" }

-- Arrows of scene rid: { x, y, room, dir = up / down / left / right / door, to = { rid } },
-- or nil while the scripts are being read. area = { x0, y0, x1, y1 }: the cells shown of a
-- scrolling scene (its sides are the map's sides).
function M.exit_arrows(rid, area)
  local recs = G.jobguide.exit_records(rid)
  if not recs then return nil end
  local list = {}
  for _, r in ipairs(recs) do
    local q = r.rect
    local x0, y0, x1, y1
    if q.cx then x0, y0, x1, y1 = q.cx, q.cy, q.cx + 31, q.cy + 15
    else x0, y0, x1, y1 = area.x0, area.y0, area.x1, area.y1 end
    local dir = r.fl & 0x20 == 0 and KEY_DIR[r.fl & 0x0f] or nil
    if not dir and r.fl & 0x20 == 0 then
      -- the side it lies along: a wide record the top or bottom one, a tall one a side
      local wide = q.x1 - q.x0 >= q.y1 - q.y0
      local best, bd
      for _, c in ipairs({ { "up", q.y0 - y0, not wide }, { "down", y1 - q.y1, not wide },
                           { "left", q.x0 - x0, wide }, { "right", x1 - q.x1, wide } }) do
        local d = c[2] + (c[3] and 0.5 or 0)
        if not bd or d < bd then best, bd = c[1], d end
      end
      if bd <= 2.5 then dir = best end
    end
    dir = dir or "door"
    local to = {}
    for _, t in ipairs(r.to) do
      if not hidden_scenes.hidden(t) then to[#to + 1] = t end
    end
    table.sort(to)
    if #to == 0 then goto next_record end
    local key = dir .. "|" .. table.concat(to, ",") .. "|" .. tostring(q.room)
    local spots = r.spots or { { (q.x0 + q.x1) // 2, (q.y0 + q.y1) // 2 } }
    for _, sp in ipairs(spots) do
      local x = math.max(x0, math.min(x1, sp[1]))
      local y = math.max(y0, math.min(y1, sp[2]))
      -- an exit of another part of the map, off the cells shown (E#26: the chapel's side
      -- doors while the rooms east of it are shown), has no arrow at the edge
      local off = r.spots and 0 or OFF_AREA
      if math.abs(x - sp[1]) <= off and math.abs(y - sp[2]) <= off then
        local joined
        for _, a in ipairs(list) do
          if a.key == key and (q.cx and a.rec == r or math.abs(a.x - x) <= 3 and math.abs(a.y - y) <= 3) then joined = true; break end
        end
        if not joined then
          list[#list + 1] = { key = key, rec = r, dir = sp[3] or dir, to = to, room = q.room, x = x, y = y }
        end
      end
    end
    ::next_record::
  end
  return list
end

-- The arrows as picture points by at(x, y, room) -> px, py or nil, kept inside the box.
local function exit_marks(P, area, at, bx, by, bw, bh)
  if T.bare then return end
  for _, a in ipairs(M.exit_arrows(G.code.rid, area) or {}) do
    local px, py = at(a.x, a.y, a.room)
    if px then
      local kind = "exit_" .. a.dir
      local g = GLYPHS[kind]
      local w, h = #g[1], #g
      px = math.max(bx + w // 2 + 1, math.min(bx + bw - w // 2 - 2, px))
      py = math.max(by + h // 2 + 1, math.min(by + bh - h // 2 - 2, py))
      P.glyph(px, py, kind)
    end
  end
end

-- The guides' marks (jobguide.marks, mainguide.marks: map cells, room or nil = the
-- current room) as picture points by at(x, y, room) -> px, py or nil; each '!' stands above
-- a person (its foot on the point) and on an exit, kept inside the box (bx, by, bw, bh).
-- A red '!' (main guide) or a green one (glossary guide, glossguide.lua) on one placed
-- before it moves right of it. A green one is left out when its place is off the part of a
-- scrolling scene shown, as the people's dots are: that part is come to through other
-- scenes (E#30's two halves). Under the box: the main guide's line (in the minimap's own
-- window it is at the foot, draw_window).
local function guide_marks(P, at, bx, by, bw, bh)
  if T.bare then return end
  local g = GLYPHS.guide
  local w, h = #g[1], #g
  local placed = {}
  local function put(m, kind)
    local px, py = at(m.x, m.y, m.room)
    if not px then return end
    if not m.exit then py = py - h // 2 - 2 end
    px = math.max(bx + w // 2 + 1, math.min(bx + bw - w // 2 - 2, px))
    py = math.max(by + h // 2 + 1, math.min(by + bh - h // 2 - 2, py))
    if kind ~= "guide" then
      for _, q in ipairs(placed) do
        if math.abs(q[1] - px) <= w + 1 and math.abs(q[2] - py) < h then
          px = q[1] + w + 3
          if px > bx + bw - w // 2 - 2 then px = q[1] - w - 3 end
        end
      end
    end
    placed[#placed + 1] = { px, py }
    P.glyph(px, py, kind, "frame")        -- white edge: the inn's bed is blue too
  end
  local trace = engine.arg("guide-trace") and {}
  local t0 = os.clock()
  if G.job_guide and G.jobguide.done() then
    for _, m in ipairs(G.jobguide.marks(G.code.rid, true)) do
      put(m, "guide")
      if trace then trace[#trace + 1] = string.format("J%d,%d,%s", m.x, m.y, tostring(m.room)) end
    end
  end
  if G.main_guide and G.jobguide.done() then
    for _, m in ipairs(G.mainguide.marks(G.code.rid, true)) do
      put(m, "mainguide")
      if trace then trace[#trace + 1] = string.format("M%d,%d,%s", m.x, m.y, tostring(m.room)) end
    end
  end
  if G.glossary_guide and G.jobguide.done() then
    for _, m in ipairs(G.glossguide.marks(G.code.rid, true)) do
      if G.room_based or m.x >= r8(2) and m.x < r8(3) + 32 and m.y >= r8(4) and m.y < r8(5) + 16 then
        put(m, "glossary")
        if trace then trace[#trace + 1] = string.format("G%d,%d,%s", m.x, m.y, tostring(m.room)) end
      end
    end
  end
  if trace then
    -- --guide-trace 1: the player's place, the marks, this frame's time for them and the
    -- time of working them out once more (the mean of 20, os.clock counts milliseconds)
    local n, t1 = 20, os.clock()
    for _ = 1, G.jobguide.done() and n or 0 do
      if G.job_guide then G.jobguide.marks(G.code.rid, true) end
      if G.main_guide then G.mainguide.marks(G.code.rid, true) end
    end
    G.log(string.format("guide-trace hero %d,%d,%d room %d,%d marks %s frame %.0fms again %.3fms", r8(0x20), r8(0x21),
      r8(0x22), r8(6), r8(7), table.concat(trace, " "), (t1 - t0) * 1000, (os.clock() - t1) * 1000 / n))
  end
  if not G.main_guide or T.side then return end
  local text = G.mainguide.text()
  if text then
    local tw = gfx.overlay_text(bx + bw + 2, by + bh + 4, text, 255, "right")
    P.glyph(bx + bw + 2 - tw - 4, by + bh + 4 + 9, "mainguide", "frame")
  end
end

-- Place of a picture bw x bh: the field window's top right corner, or the middle of the
-- minimap's own window.
local function place_box(bw, bh)
  if T.side then return (T.sw - bw) // 2, 2 + math.max(0, (T.h - bh) // 2) end
  return 576 - 8 - bw, 8 + 8
end

-- Plain style: the ground reached, in the scene's palette colours.
local function draw_plain()
  local c = current_map()
  if not c then return end
  local col = c.col
  local hx, hy = r8(0x20), r8(0x21)
  if c.kind == "free" then
    local i = hy * 128 + hx
    if not c.runs or (c.z[i] and not c.seen[i]) then paint_free(c, hx, hy) end
  end
  local function rect(x, y, w, h, key)
    if T.side then gfx.overlay_rect(x, y, w, h, c.rgb[key]) else gfx.rect(x, y, w, h, col[key]) end
  end
  local P = painter(rect, false)
  local bx, by = place_box(c.w, c.h)
  rect(bx - 2, by - 2, c.w + 4, c.h + 4, "frame")
  rect(bx - 1, by - 1, c.w + 2, c.h + 2, "back")
  if c.kind == "rooms" then
    local blocks = c.f >= 4
    local cur_x, cur_y = r8(6) - c.rx0, r8(7) - c.ry0
    for _, r in ipairs(c.rooms) do
      local k = not blocks and "wall" or (r[1] == cur_x and r[2] == cur_y) and "floor" or "other"
      rect(bx + r[1] * (c.pw + 1), by + r[2] * (c.ph + 1), c.pw, c.ph, k)
    end
  end
  local s = c.s or 1
  for _, r in ipairs(c.runs) do
    rect(bx + r[1] * s, by + r[2] * s, r[3] * s, s, r[4])
  end

  if c.kind == "free" then
    local cx, cy = r8(0) - c.x0, r8(1) - c.y0
    P.outline(bx + cx * s, by + cy * s, 32 * s, 16 * s, "frame")
    local function at(x, y) return bx + (x - c.x0) * s + s, by + (y - c.y0) * s + s // 2 end
    for k = 1, G.field.count() - 1 do
      local a = G.field.obj(k)
      if r8(a + 0xc) & 0x80 == 0 and not chest_object(k, r8(a), r8(a + 1)) then
        local x, y = at(r8(a), r8(a + 1))
        object_mark(P, k, x, y, 2 * s)
      end
    end
    for _, m in ipairs(counter_marks()) do
      local x, y = at(m.x, m.y)
      P.glyph(x, y, m.kind)
    end
    chest_marks(P, function(mx, my) return at(mx, my) end)
    exit_marks(P, { x0 = c.x0, y0 = c.y0, x1 = c.x0 + c.cw - 1, y1 = c.y0 + c.ch - 1 },
               function(mx, my) return at(mx, my) end, bx, by, c.w, c.h)
    local x, y = at(hx, hy)
    P.dot(x, y, "hero", 2 * s + 1)
    guide_marks(P, function(mx, my) return at(mx, my) end, bx, by, c.w, c.h)
  else
    local rx, ry = r8(6) - c.rx0, r8(7) - c.ry0
    local ox, oy = bx + rx * (c.pw + 1), by + ry * (c.ph + 1)
    P.outline(ox - 1, oy - 1, c.pw + 2, c.ph + 2, "frame")
    local sx, sy = r8(0), r8(1)            -- the current room's screen origin
    local size = c.f >= 4 and 2 or 3
    local function at(x, y)
      return ox + ((x - sx + 1) // c.f), oy + ((y - sy) // c.f)
    end
    for k = 1, G.field.count() - 1 do
      local a = G.field.obj(k)
      local x, y = r8(a), r8(a + 1)
      if r8(a + 0xc) & 0x80 == 0 and x >= sx and x < sx + 32 and y >= sy and y < sy + 16
         and not chest_object(k, x, y) then
        local px, py = at(x, y)
        object_mark(P, k, px, py, size - 1)
      end
    end
    local room = r8(7) * 16 + r8(6)
    for _, m in ipairs(counter_marks()) do
      if m.room == room then
        local px, py = at(m.x, m.y)
        P.glyph(px, py, m.kind)
      end
    end
    -- marks of other rooms: their place in the room grid
    local function room_at(mx, my, room)
      if not room or room == r8(7) * 16 + r8(6) then return at(mx, my) end
      local rx, ry = room % 16 - c.rx0, room // 16 - c.ry0
      if rx < 0 or ry < 0 or rx >= c.nx or ry >= c.ny then return nil end
      local sc = scene.room_screen(room % 16, room // 16)
      if sc < 0 then return nil end
      local sx, sy = (sc & 3) * 32, (sc >> 2 & 7) * 16
      return bx + rx * (c.pw + 1) + (mx - sx + 1) // c.f, by + ry * (c.ph + 1) + (my - sy) // c.f
    end
    chest_marks(P, room_at)
    exit_marks(P, nil, room_at, bx, by, c.w, c.h)
    local px, py = at(hx, hy)
    P.dot(px, py, "hero", size)
    guide_marks(P, room_at, bx, by, c.w, c.h)
  end
end

-- Picture style: the scene drawn without sprites (scene.picture: its tiles, the map pack
-- when on, the cells and colours as the game has them now) shrunk into the corner, drawn
-- as true-colour overlays like the map browser (lua/mapview.lua), the marks in WANT
-- colours with a black edge.
-- Scrolling scene: the camera's range (ds:2..5) plus the window, scaled to fit (at most 4
-- pixels per cell; the whole 128x80 map fits at 1.4). In the minimap's own window at most 16.
-- Room scene: every room of the room table at its place in the grid (1 pixel between
-- rooms), each its 32x16 screen of the map, scaled to fit (at most 4 pixels per cell).
-- The picture is made again when the scene changes, and at most every 12 frames while
-- script ops change cells or colours (G.map_version: doors opened, op 63, G#70's wall).
local PIC_PPC = 4                -- picture pixels per cell (8 in the minimap's own window)
local pic                        -- { code, version, x0, y0, w, h, frame, ppc }
local frame_no = 0

local RGB = {}
for k, v in pairs(WANT) do RGB[k] = v[1] << 16 | v[2] << 8 | v[3] end

local function picture()
  frame_no = frame_no + 1
  local ppc = T.side and 8 or PIC_PPC
  local x0, y0, w, h
  if G.room_based then
    x0, y0, w, h = 0, 0, 128, 80
  else
    x0, y0 = r8(2), r8(4)
    w, h = math.min(r8(3) + 32, 128) - x0, math.min(r8(5) + 16, 80) - y0
  end
  local same = pic and pic.code == G.code and pic.x0 == x0 and pic.y0 == y0 and pic.w == w and pic.h == h
               and pic.ppc == ppc
  if same and (pic.version == G.map_version or frame_no - pic.frame < 12) then return pic end
  scene.picture(ppc, x0, y0, w, h)
  pic = { code = G.code, version = G.map_version, x0 = x0, y0 = y0, w = w, h = h, frame = frame_no, ppc = ppc }
  return pic
end

local function draw_picture()
  local p = picture()
  local ppc = p.ppc
  local P = painter(function(x, y, w, h, key) gfx.overlay_rect(x, y, w, h, RGB[key]) end, true)
  local hx, hy = r8(0x20), r8(0x21)
  local function box(bw, bh)
    local bx, by = place_box(bw, bh)
    gfx.overlay_rect(bx - 2, by - 2, bw + 4, bh + 4, RGB.frame)
    gfx.overlay_rect(bx - 1, by - 1, bw + 2, bh + 2, RGB.back)
    return bx, by
  end
  if not G.room_based then
    local s = math.min(T.w / p.w, T.h / p.h, T.pic)
    local vx, vy, vw, vh = p.x0, p.y0, p.w, p.h
    local bw, bh = math.floor(vw * s), math.floor(vh * s)
    local bx, by = box(bw, bh)
    gfx.minimap(bx, by, bw, bh, (vx - p.x0) * ppc, (vy - p.y0) * ppc, vw * ppc, vh * ppc)
    local function at(x, y)
      return bx + math.floor((x - vx + 1) * s), by + math.floor((y - vy + 0.5) * s)
    end
    local function inside(x, y) return x >= vx and x < vx + vw and y >= vy and y < vy + vh end
    P.outline(bx + math.floor((r8(0) - vx) * s), by + math.floor((r8(1) - vy) * s),
              math.floor(32 * s), math.floor(16 * s), "frame", bx, by, bw, bh)
    local size = math.max(2, math.min(4, math.floor(s)))
    for k = 1, G.field.count() - 1 do
      local a = G.field.obj(k)
      local x, y = r8(a), r8(a + 1)
      if r8(a + 0xc) & 0x80 == 0 and inside(x, y) and not chest_object(k, x, y) then
        local px, py = at(x, y)
        object_mark(P, k, px, py, size)
      end
    end
    for _, m in ipairs(counter_marks()) do
      if inside(m.x, m.y) then
        local px, py = at(m.x, m.y)
        P.glyph(px, py, m.kind)
      end
    end
    chest_marks(P, function(mx, my) if inside(mx, my) then return at(mx, my) end end)
    exit_marks(P, { x0 = vx, y0 = vy, x1 = vx + vw - 1, y1 = vy + vh - 1 },
               function(mx, my) return at(mx, my) end, bx, by, bw, bh)
    local px, py = at(hx, hy)
    P.dot(px, py, "hero", size + 1)
    guide_marks(P, function(mx, my) return at(mx, my) end, bx, by, bw, bh)
    return
  end
  -- rooms
  local rx0, ry0, rx1, ry1 = 16, 16, -1, -1
  local rooms = {}
  for ry = 0, 15 do
    for rx = 0, 15 do
      local sc = scene.room_screen(rx, ry)
      if sc >= 0 then
        rooms[#rooms + 1] = { rx, ry, sc }
        rx0, ry0 = math.min(rx0, rx), math.min(ry0, ry)
        rx1, ry1 = math.max(rx1, rx), math.max(ry1, ry)
      end
    end
  end
  if rx1 < 0 then return end
  local nx, ny = rx1 - rx0 + 1, ry1 - ry0 + 1
  local s = math.min((T.w - (nx - 1)) / (nx * 32), (T.h - (ny - 1)) / (ny * 16), T.pic)
  local rw, rh = math.max(1, math.floor(32 * s)), math.max(1, math.floor(16 * s))
  local bx, by = box(nx * (rw + 1) - 1, ny * (rh + 1) - 1)
  for _, r in ipairs(rooms) do
    local sc = r[3]
    gfx.minimap(bx + (r[1] - rx0) * (rw + 1), by + (r[2] - ry0) * (rh + 1), rw, rh,
                (sc & 3) * 32 * ppc, (sc >> 2 & 7) * 16 * ppc, 32 * ppc, 16 * ppc)
  end
  local ox, oy = bx + (r8(6) - rx0) * (rw + 1), by + (r8(7) - ry0) * (rh + 1)
  P.outline(ox - 1, oy - 1, rw + 2, rh + 2, "frame")
  local sx, sy = r8(0), r8(1)              -- the current room's screen origin
  local function at(x, y)
    return ox + math.floor((x - sx + 1) * rw / 32), oy + math.floor((y - sy + 0.5) * rh / 16)
  end
  local size = math.max(2, math.min(4, math.floor(s)))
  for k = 1, G.field.count() - 1 do
    local a = G.field.obj(k)
    local x, y = r8(a), r8(a + 1)
    if r8(a + 0xc) & 0x80 == 0 and x >= sx and x < sx + 32 and y >= sy and y < sy + 16
       and not chest_object(k, x, y) then
      local px, py = at(x, y)
      object_mark(P, k, px, py, size)
    end
  end
  local room = r8(7) * 16 + r8(6)
  for _, m in ipairs(counter_marks()) do
    if m.room == room then
      local px, py = at(m.x, m.y)
      P.glyph(px, py, m.kind)
    end
  end
  local function room_at(mx, my, room)
    if not room or room == r8(7) * 16 + r8(6) then return at(mx, my) end
    local sc = scene.room_screen(room % 16, room // 16)
    if sc < 0 or room % 16 < rx0 or room % 16 > rx1 or room // 16 < ry0 or room // 16 > ry1 then return nil end
    local sx, sy = (sc & 3) * 32, (sc >> 2 & 7) * 16
    local qx, qy = bx + (room % 16 - rx0) * (rw + 1), by + (room // 16 - ry0) * (rh + 1)
    return qx + math.floor((mx - sx + 1) * rw / 32), qy + math.floor((my - sy + 0.5) * rh / 16)
  end
  chest_marks(P, room_at)
  exit_marks(P, nil, room_at, bx, by, nx * (rw + 1) - 1, ny * (rh + 1) - 1)
  local px, py = at(hx, hy)
  P.dot(px, py, "hero", size + 1)
  guide_marks(P, room_at, bx, by, nx * (rw + 1) - 1, ny * (rh + 1) - 1)
end

-- ini minimap_style: picture (default) or plain
function M.draw_map()
  local style = engine.arg("minimap_style") or engine.arg("minimap-style") or "picture"
  if style == "plain" then draw_plain() else draw_picture() end
end

-- ---------------------------------------------------------------------------------------
-- The minimap's own window

local WIN_W, WIN_H = 300, 200    -- its size at first, in its units (beside the game's at its scale)
local mine = false               -- side.* is the minimap's now
local drawn, drawn_room          -- the scene (G.code) and the room of the picture in it
local place, place_age           -- { x, y, w, h } kept in lantern.ini; draws since it changed

local function win_title()
  return require("lang").on() and "Lantern ミニマップ" or "Lantern 미니맵"      -- lang: dev (UTF-8, the system's)
end

local function saved_place()
  if not place then
    local v = {}
    for n in (engine.arg("minimap-window-place") or ""):gmatch("-?%d+") do
      v[#v + 1] = math.tointeger(tonumber(n))
    end
    place = #v == 4 and v or {}
  end
  return place
end

local function write_place()
  place_age = nil
  if not engine.headless() then
    require("settings").ini_set("minimap_window_place", table.concat(place, ","))
  end
end

-- The window's place once the user has moved it, written when it has stood still a while.
local function follow_place()
  local now = { side.place() }
  if #now == 4 and table.concat(now, ",") ~= table.concat(saved_place(), ",") then
    place, place_age = now, 0
  elseif place_age then
    place_age = place_age + 1
    if place_age >= 60 then write_place() end
  end
end

function M.close_window()
  if not mine then return end
  if place_age then write_place() end
  side.close()
  mine, drawn = false, nil
end

-- main.lua draw(), every frame whatever is on the screen.
function M.draw_window()
  if not (win and separate()) or G.title or G.opening or not G.code then M.close_window() return end
  if G.tilereport.active() then return end             -- its sheet has the window
  if mine then
    local _, _, _, closed = side.info()
    if closed then                                     -- its close button
      win = false
      M.close_window()
      return
    end
  else
    side.info()                                        -- (a close of the sheet's window is none of this one)
    side.open(win_title(), WIN_W, WIN_H, table.unpack(saved_place()))
    mine = true
  end
  local up, sw, sh = side.info()
  if not up then return end
  follow_place()
  local hidden = blocked()
  local room = G.room_based and r8(7) * 16 + r8(6) or nil
  local count                                          -- the scene's objects in a battle
  if hidden then
    if drawn == G.code and drawn_room == room then side.keep() return end
    if require("worldmap").active() then return end
    local b = package.loaded["battle"]
    count = b and b.scene_count()
    if count and ui.empty() and r8(0x8820) == 0 then hidden = false end
  end
  local lines = {}
  if G.main_guide and not hidden then
    local text = G.mainguide.text()
    if text then lines = require("menutips").wrap(text, math.max(8, (sw - 18) // 8)) end
  end
  gfx.target("side")
  T = { side = true, bare = hidden, sw = sw, sh = sh, w = math.max(32, sw - 4),
        h = math.max(20, sh - 4 - #lines * 18), pic = 16, plain = 4 }
  local all = r8(0x420)
  if count then mem.w8(0x420, count) end               -- no marks for the battle's objects
  M.draw_map()
  mem.w8(0x420, all)
  for i, l in ipairs(lines) do
    gfx.overlay_text(14, sh - (#lines - i + 1) * 18, l, 255)
  end
  if #lines > 0 then
    painter(function(x, y, w, h, key) gfx.overlay_rect(x, y, w, h, RGB[key]) end, true)
      .glyph(7, sh - #lines * 18 + 9, "mainguide", "frame")
  end
  T = CORNER
  gfx.target("screen")
  drawn, drawn_room = not hidden and G.code or nil, room
end

-- ---------------------------------------------------------------------------------------
-- Job window

local job_list, job_key          -- the window's picture (ui list) and what it shows

-- VRAM offset (y * 80 + x / 8) of a window `bytes` + 2 wide whose right edge is 8 pixels
-- inside the field window's (x 576), 8 rows below its top (y 8).
local function corner_off(bytes) return 16 * 80 + 72 - 1 - (bytes + 2) end

-- Job 6 (보석 채굴) is posted three times, each time for the next gem, but its record has one
-- description. The overseer of the mine (J#56) names the gem: flag 0x42A is set when he has
-- (the board clears it as it posts the job again, A#10), 0x42B / 0x42C / 0x42D when the
-- sapphire / ruby / amethyst is handed in (the job goes to state 3 with it). nil before he
-- has named it: the record's own text.
local function gem_text(j, st)
  local flag = G.vm.flag
  if j ~= 6 or not flag(0x42a) then return nil end
  local n = (flag(0x42b) and 1 or 0) + (flag(0x42c) and 1 or 0) + (flag(0x42d) and 1 or 0)
  if st == 2 then n = n + 1 elseif st ~= 3 then return nil end
  if n == 1 then return K("사파이어 채굴") end
  if n == 2 then return K("루비 채굴") end
  if n == 3 then return K("아메지스트 채굴") end
end

local function build_job()
  local j = r8(0x8df)
  local st = j ~= 0 and G.vm.job_get(j) or 0
  local gem = gem_text(j, st)
  local key = j .. "/" .. st .. "/" .. (gem or "")
  if job_list and job_key == key then return job_list end
  local old = ui.swap_list({})
  local saved_colour = ui.colour
  if j == 0 then
    local s = K("받은 의뢰 없음")
    local off = corner_off(#s + 2)
    ui.window(off, #s + 2, 1)
    ui.colour = 7
    ui.print_string(off + 20 * 80 + 2, s)
  else
    -- the agency's details window (0x22 bytes, guilds.job_text) one line lower, the title
    -- on that line, and under the reward the report line of a job done
    local off = corner_off(0x22)
    local done = st == 3
    ui.frame(off, 0x22, done and 0x29 or 0x24)
    ui.colour = 5
    ui.print_string(off + 20 * 80 + 2, guilds.job_title(j))
    guilds.job_text(j, off + 20 * 80, gem)
    if done then
      ui.colour = 6
      ui.print_string(off + 152 * 80 + 2, K("완료 - 알선소에 보고"))
    end
  end
  ui.colour = saved_colour
  job_list, job_key = ui.swap_list(old), key
  return job_list
end

local function draw_job()
  local l = build_job()
  local old = ui.swap_list(l)
  ui.draw()
  ui.swap_list(old)
end

-- ---------------------------------------------------------------------------------------

-- main.lua draw(): over the field, under the speed notice.
function M.draw()
  if not open then return end
  if blocked() then return end           -- hidden under text, menus and battles, back after
  if open == "map" then M.draw_map() else draw_job() end
end

return M
