-- World map (item 世界地図: spell effect 24, cs:abbb; the screen itself cs:a5b0).
--
-- The map is a 768 x 768 picture in three bit planes, one record each (DATA12 #13..#15,
-- loaded by cs:8042); the fourth plane is all ones (cs:a78e), so it uses colours 8..15.
-- Colours 12..15 come from the 12 bytes after the third plane (cs:a5c1). The window shows
-- 512 x 256 of it in 8-pixel steps; a cursor moves over it and the name of the place under
-- the cursor is shown in a box (DATA12 #8, cs:a7de).
-- Remaster: the guides' targets are marked on it while a guide is on (lua/worldguide.lua),
-- as true-colour overlays over the shown page (M.draw_marks, main.lua draw).

local ui = require("ui")
local screen = require("screen")
local sound = require("sound")

local M = {}
local G
local shown                    -- marks and the view they are drawn for, while the map is open
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local s16 = function(v) return v >= 0x8000 and v - 0x10000 or v end

local PLANES = { "DATA12#13", "DATA12#14", "DATA12#15" }
local MARKS = "DATA12#38"      -- loaded at sheet slot 0x2F (cs:abc0): 0x2F0 / 0x2F1 party, 0x2F2 cursor
local NAME_BOX = 0x1e82        -- window descriptor of the place name (text at +4, name ptr at 0x1E89)
local NAME = 0x883a            -- copy of the name (cs:c29a)

-- Width of the name's box: the descriptor's, or wider for a longer name (one byte free on
-- each side of the text, as ui.draw_info prints it).
local function box_width(name) return math.max(r8(NAME_BOX + 2), #name + 2) end

-- cs:a6cb: al clamped to 0 .. 0x60 - ah (signed bytes).
local function clamp(al, ah)
  al = al & 0xff
  if al >= 0x80 then return 0 end
  local over = ((ah + al) & 0xff) - 0x60
  if over > 0 and over < 0x80 then return al - over end
  return al
end

-- cs:a77d: first 8-pixel column / row of the view centred on a party coordinate.
local function origin(pos, span)
  return clamp(((s16(pos) + 4) >> 3) - (span >> 1), span)
end

-- cs:a7de: place whose 2 x 2 square of 8-pixel cells holds the cursor (x >> 3 = 0: no place).
local function place_at(cx, cy)
  local t = res.get("DATA12#8") or ""
  local k = 0
  while 6 * k + 2 <= #t do
    local o = 6 * k
    if (t:byte(o + 1) | t:byte(o + 2) << 8) == 0 then return nil end
    local x = (t:byte(o + 3) | t:byte(o + 4) << 8) >> 3 & 0xff
    local y = (t:byte(o + 5) | t:byte(o + 6) << 8) >> 3 & 0xff
    if x ~= 0 and x <= cx and x + 1 >= cx and y <= cy and y + 1 >= cy then return k end
    k = k + 1
  end
end

-- cs:a6dd: map part, party marker (if the party is on the map, [0x688] != 0), cursor and
-- the place name, into the draw page.
-- With the smooth screen (remaster) the cursor and the view are drawn at st.vx / vy and
-- st.px / py, pixel positions that follow the cells (see glide); otherwise at the cells.
local function draw(st)
  local ox, oy = st.ox * 8, st.oy * 8
  local cx, cy = st.cx * 8, st.cy * 8
  if st.smooth then
    ox, oy = math.floor(st.px + 0.5), math.floor(st.py + 0.5)
    cx, cy = math.floor(st.vx + 0.5), math.floor(st.vy + 0.5)
  end
  view.planes("draw", PLANES, 768, ox, oy, 0, 0, 512, 256)
  local px = r16(0x688)
  if px ~= 0 then
    view.tile("draw", MARKS, st.mark, s16(px) - ox, s16(r16(0x68a)) - oy)
  end
  view.tile("draw", MARKS, 2, cx - ox, cy - oy)
  -- the party marker blinks every 8 passes (cs:a75a)
  st.passes = (st.passes + 1) & 7
  if st.passes == 0 then st.mark = st.mark ~ 1 end
  ui.clear()
  local k = place_at(st.cx, st.cy)
  local width
  if k then
    local name = G.place_name(k)
    width = box_width(name)
    for i = 1, #name do w8(NAME + i - 1, name:byte(i)) end
    w8(NAME + #name, 0)
    w16(0x1e89, NAME)
    ui.draw_info(NAME_BOX, width)
  end
  if shown then
    shown.ox, shown.oy, shown.box = ox, oy, width
  end
end

-- main.lua draw(): the guides' marks, under the place name's box.
function M.draw_marks()
  if not shown or not shown.on then return end
  local off = r16(NAME_BOX)
  local box = shown.box and { off % 80 * 8, off // 80, (shown.box + 2) * 8,
                              32 + 20 * r8(NAME_BOX + 3) }            -- ui.window
  require("worldguide").draw(shown.marks, shown.ox, shown.oy, 64, 8, 512, 256, box)
end

function M.active() return shown ~= nil end

-- Smooth screen: the drawn positions move towards the cells by at most `speed` pixels a
-- pass, the speed of a held direction (one 8-pixel cell every HOLD_STEP passes), so the
-- cursor glides at the same pace instead of jumping; the cells (and the name shown) are
-- those of the original's logic.
local function glide(v, target, speed)
  if v < target then return math.min(v + speed, target) end
  return math.max(v - speed, target)
end

function M.run(game)
  G = game
  -- the menus are part of the picture in the original: they go with the closing effect
  ui.clear()
  screen.close(8)                                            -- cs:abbb

  -- cs:a5c1: colours 12..15 from the bytes after the third plane (b, r, g, 4 bits each);
  -- the scene's own come back at the end (cs:80b9)
  local saved = {}
  for i = 12, 15 do saved[i] = { scene.get_rgb(i) } end
  local pal = (res.get("DATA12#15") or ""):sub(0x12001, 0x1200c)
  for i = 0, 3 do
    local b, r, g = pal:byte(3 * i + 1, 3 * i + 3)
    if g then scene.set_color(12 + i, b, r, g) end
  end

  local st = {
    ox = origin(r16(0x688), 0x40), oy = origin(r16(0x68a), 0x20),
    cx = (s16(r16(0x688)) + 4) >> 3 & 0xff, cy = (s16(r16(0x68a)) + 4) >> 3 & 0xff,
    mark = 0, passes = 0,
  }
  st.smooth = require("settings").smooth()
  st.vx, st.vy, st.px, st.py = st.cx * 8, st.cy * 8, st.ox * 8, st.oy * 8

  shown = { marks = require("worldguide").marks(G) }

  -- cs:a610: shown window black, map drawn, opening effect, flip
  screen.forget_overlay_pages()
  view.fill("draw", 0)
  view.flip()
  draw(st)
  view.fill("shown", 0)
  screen.open(8)
  view.flip()
  shown.on = true

  -- one pass of the loop per 2 timer ticks ([0x1BE6] = 2 at cs:a634, waited for at
  -- cs:a6ba / 7c48), 60 passes a second; the field's 5 come back after it
  local tick_len = engine.tick_length()
  engine.set_tick_length(2)
  -- The original moves the cursor one 8-pixel cell every pass a direction is held, which
  -- at a full 60 passes a second crosses the map in about a second; here a press moves
  -- one cell, then after HOLD_DELAY passes it goes on every HOLD_STEP passes.
  local HOLD_DELAY, HOLD_STEP = 12, 3
  local held, last = 0, 0
  while true do
    G.wait_frame()
    local al = G.keys.bits()                                 -- cs:a62a: keys as held (cs:03dd)
    if al & 0x40 ~= 0 then break end
    local dir = al & 0x0f
    if dir == 0 or dir ~= last then held = 0 else held = held + 1 end
    last = dir
    if held > 0 and (held < HOLD_DELAY or (held - HOLD_DELAY) % HOLD_STEP ~= 0) then al = al & ~0x0f end
    local cx, cy = st.cx, st.cy
    if al & 4 ~= 0 then cx = cx - 1 end
    if al & 8 ~= 0 then cx = cx + 1 end
    if al & 2 ~= 0 then cy = cy + 1 end
    if al & 1 ~= 0 then cy = cy - 1 end
    cx, cy = clamp(cx, 2), clamp(cy, 2)
    st.cx, st.cy = cx, cy
    -- cs:a669: the view follows the cursor 8 cells from its edges
    local ox, oy = st.ox, st.oy
    if cx < ox + 8 then ox = cx - 8 elseif cx > ox + 0x38 then ox = cx - 0x38 end
    if cy < oy + 8 then oy = cy - 8 elseif cy > oy + 0x18 then oy = cy - 0x18 end
    st.ox, st.oy = clamp(ox, 0x40), clamp(oy, 0x20)
    if st.smooth then
      local speed = 8 / HOLD_STEP
      st.vx, st.vy = glide(st.vx, st.cx * 8, speed), glide(st.vy, st.cy * 8, speed)
      st.px, st.py = glide(st.px, st.ox * 8, speed), glide(st.py, st.oy * 8, speed)
    end
    draw(st)
    view.flip()
  end
  shown = nil
  sound.effect(4)                                            -- cs:a6c0
  engine.set_tick_length(tick_len)

  -- cs:abd2: closing effect, window black, field graphics and colours back (cs:80ad)
  ui.clear()                                                 -- the name box goes with the map
  screen.close(8)
  view.fill("draw", 0)
  view.flip()
  for i = 12, 15 do scene.set_rgb(i, table.unpack(saved[i])) end
  screen.mark_all()
  w8(0x6114, 1)
end

return M
