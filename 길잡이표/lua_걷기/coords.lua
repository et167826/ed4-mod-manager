-- lang: dev (check tool: its text stays Korean)
-- Coordinates (remaster check tools, field menu -> 디버그).
--
-- 좌표 표시: the scene tag and the player's position (object 0: ds:0x20 x, 0x21 y,
-- 0x22 height z) in one line at the bottom left of the field window, read every frame,
-- as a true-colour overlay (gfx.overlay_text). Hidden while a menu, a text window or a
-- battle is on the screen (corner.blocked, as the minimap). On / off is a play option kept
-- with the save (lua/playopts.lua), also switched by a key on the field (keypad . unless
-- changed on the key page). Only while 디버그 (system menu, G.debug_mode) is on.
--
-- 좌표 이동: a window to enter x, y, z (starting at the current position), then the
-- player is put there in the current scene the way the engine moves him between rooms
-- (field.lua cross_room) and the --warp test option place him, not by entering the
-- scene again: the scene's init / after-load scripts, objects and local flags stay as
-- they are. Scrolling scenes: the camera is fitted to him within the scene's camera
-- range (field.fit_camera, cs:80ec). Room scenes: the room whose screen holds the cell
-- (room table ds:0x53A8 of the map segment, screen s = cells x (s & 3) * 32 .. +31,
-- y (s >> 2 & 7) * 16 .. +15; the current room first); if it is another room, it is
-- entered as a walk across a room edge does (G.set_room, then G.enter_room: random
-- encounter roll, every object hidden, the room-enter script shows the room's people).
-- A cell of no room cannot be chosen. The party members are not field objects in this
-- game, so only the player moves. A cell where a standing figure has no ground or no
-- free body (field.can_stand, the height model of cs:bcf1) is still allowed and the
-- window says so in its status line, with the height he could stand at in that column
-- if there is one; from there the next step falls or is blocked by the normal rules.
-- An exit or event record on the target cell runs when the game next checks it, as if
-- he had walked there.
--
-- Keys in the window: left / right = field, up / down = -1 / +1 (held: repeats as the
-- menus do), PageUp / PageDown = +10 / -10, Enter = move, Esc = back.

local ui = require("ui")
local sound = require("sound")

local M = {}
local r8, w8 = mem.r8, mem.w8
local K = engine.cp949
local G

local HERO = 0x20
local MAX = { 127, 79, 63 }               -- x, y (128 x 80 map), height
local NAMES = { "X", "Y", "Z" }

function M.init(game) G = game end

-- ---------------------------------------------------------------------------------------
-- Line on the field

-- Main-loop frame (game.lua frame): the key.
function M.frame_keys()
  if not G.debug_mode or not G.keys.pressed_key("coords") or G.corner.blocked() then return end
  G.show_coords = not G.show_coords
  require("notice").show(G.show_coords and "좌표 표시 켬" or "좌표 표시 끔")
end

function M.draw()
  if not G.debug_mode or not G.show_coords or G.corner.blocked() then return end
  -- in pieces: gfx.overlay_text keeps one picture per distinct text, so the labels and
  -- each number value are drawn separately (a bounded set) rather than every position
  local parts = { G.tag or "?", "  x ", tostring(r8(HERO)), "  y ", tostring(r8(HERO + 1)),
                  "  z ", tostring(r8(HERO + 2)) }
  local x = 64 + 6
  for _, s in ipairs(parts) do
    gfx.overlay_text(x, 264 - 4 - 16, s, 255)
    x = x + 8 * #s
  end
end

-- ---------------------------------------------------------------------------------------
-- Rooms

local function screen_origin(s) return (s & 3) * 32, (s >> 2 & 7) * 16 end

local function room_holds(rx, ry, x, y)
  local s = scene.room_screen(rx, ry)
  if s < 0 then return false end
  local cx, cy = screen_origin(s)
  return x >= cx and x < cx + 32 and y >= cy and y < cy + 16
end

-- Room (rx, ry) whose screen holds cell (x, y), the current room first; nil if none.
function M.room_of(x, y)
  if room_holds(r8(6), r8(7), x, y) then return r8(6), r8(7) end
  for ry = 0, 15 do
    for rx = 0, 15 do
      if room_holds(rx, ry, x, y) then return rx, ry end
    end
  end
end

-- Height-check rows for cell row y: room scenes the target room's screen.
local function rows_for(x, y)
  if not G.room_based then return nil end
  local rx, ry = M.room_of(x, y)
  if not rx then return nil end
  local _, cy = screen_origin(scene.room_screen(rx, ry))
  return cy, math.min(cy + 16, 80)
end

-- Status of a target: ok (can be moved to), text (CP949) for the window, warning.
local function status(x, y, z)
  if G.room_based and not M.room_of(x, y) then return false, K("방이 없는 칸 - 옮길 수 없음"), true end
  local y0, y1 = rows_for(x, y)
  if G.field.can_stand(x, y, z, y0, y1) then return true, K("설 수 있는 칸"), false end
  for h = 62, 1, -1 do
    if G.field.can_stand(x, y, h, y0, y1) then
      return true, K(string.format("설 수 없는 칸 (이 자리는 z %d)", h)), true
    end
  end
  return true, K("설 수 없는 칸 (바닥 없음)"), true
end

-- ---------------------------------------------------------------------------------------
-- Moving

function M.move(x, y, z)
  if G.room_based then
    local rx, ry = M.room_of(x, y)
    if not rx then return false end
    local new_room = rx ~= r8(6) or ry ~= r8(7)
    if new_room then G.set_room(rx, ry) end
    w8(HERO, x); w8(HERO + 1, y); w8(HERO + 2, z)
    w8(HERO + 0xa, 0); w8(HERO + 0xb, 0)
    G.field.update_ground(HERO)
    if new_room then G.enter_room() end
  else
    w8(HERO, x); w8(HERO + 1, y); w8(HERO + 2, z)
    w8(HERO + 0xa, 0); w8(HERO + 0xb, 0)
    G.field.update_ground(HERO)
    G.field.fit_camera()
  end
  G.log(string.format("coords: moved to x %d y %d z %d%s", x, y, z,
    G.room_based and string.format(" room (%d,%d)", r8(6), r8(7)) or ""))
  return true
end

-- ---------------------------------------------------------------------------------------
-- Entry window (VRAM offset `off`): row 1 the three fields, row 2 the status, row 3 the keys.

local HELP = K("←→ 고르기  ↑↓ ±1  PgUp·PgDn ±10")
local WIDTH = math.max(#HELP, 30)

local function draw_window(off, v, sel)
  ui.window(off, WIDTH, 3)
  local saved = ui.colour
  local t = off + 0x5a2
  for i = 1, 3 do
    ui.colour = i == sel and 6 or 7
    ui.print_string(t + (i - 1) * 10, (i == sel and K("▶") or "  ") .. string.format("%s %3d", NAMES[i], v[i]))
  end
  local ok, s, warn = status(v[1], v[2], v[3])
  ui.colour = warn and 2 or 7
  ui.print_string(t + 0x640, s)
  ui.colour = 7
  ui.print_string(t + 2 * 0x640, HELP)
  ui.colour = saved
  return ok
end

-- Returns x, y, z, or nil when cancelled.
function M.enter(off)
  local v = { r8(HERO), r8(HERO + 1), r8(HERO + 2) }
  local sel = 1
  local under = ui.save_area(off, WIDTH, 3)
  local ok = draw_window(off, v, sel)
  ui.wait_release()
  while G.keys.cancel_held() do G.wait_frame() end
  while true do
    G.wait_frame()
    local k = ui.key()
    local d = 0
    if G.keys.pressed_key("pgup") then d = 10 elseif G.keys.pressed_key("pgdn") then d = -10 end
    if k & 0x40 ~= 0 then
      sound.effect(4)
      ui.restore_area(under)
      return nil
    elseif k & 0x20 ~= 0 then
      if ok then
        sound.effect(3)
        ui.restore_area(under)
        return v[1], v[2], v[3]
      end
      sound.effect(4)
    elseif k & 4 ~= 0 then sel = sel == 1 and 3 or sel - 1
    elseif k & 8 ~= 0 then sel = sel % 3 + 1
    elseif k & 1 ~= 0 then d = 1
    elseif k & 2 ~= 0 then d = -1 end
    if d ~= 0 then v[sel] = math.max(0, math.min(MAX[sel], v[sel] + d)) end
    if k & 0x0f ~= 0 or d ~= 0 then
      if k & 0x0f ~= 0 then sound.effect(2) end
      ui.restore_area(under)
      under = ui.save_area(off, WIDTH, 3)
      ok = draw_window(off, v, sel)
    end
  end
end

M.WIDTH = WIDTH

return M
