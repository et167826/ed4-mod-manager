-- Speed notice (remaster addition, ini speed_notice=1, default on): when F12 / F11 change
-- the game speed or Tab (boost) is pressed or let go, the menu cursor sound (effect 2, as
-- cs:01bb) plays and the new speed shows at the top right of the screen for about 1.5 s,
-- then fades. Drawn as a true-colour overlay (gfx.overlay_text), so it is not part of the
-- game's pages and screen fades, dissolves and wipes leave it alone.
local K, F = require("lang").K, require("lang").F
local M = {}

local HOLD, FADE = 1.1, 0.4      -- seconds fully shown, then fading out
local enabled = (engine.arg("speed-notice") or "1") ~= "0"
local last                       -- label of the speed seen on the previous tick
local text, age

local function label()                            -- CP949
  local mul, base, boosting = engine.speed()
  if boosting and mul > base then return F("부스트 ×%d", mul) end
  return F("게임 속도 ×%d", mul)
end

-- Once per tick (update): notices a change of the speed keys' state. The time shown runs
-- in real seconds, so it is as long at 2x / 4x as at 1x.
function M.tick()
  local l = enabled and engine.speed and label()
  if l and last and l ~= last then
    text = l
    age = 0
    require("sound").effect(2)
  elseif text then
    age = age + engine.tick_length() / 120 / math.max(1, (engine.speed()))
    if age >= HOLD + FADE then text = nil end
  end
  last = l
end

-- Another notice in the same place, with the same sound (the graphics switch,
-- lua/gfxswitch.lua); shown whether or not the speed notice is on.
function M.show(label_text)
  text = K(label_text)
  age = 0
  require("sound").effect(2)
end

function M.draw()
  if not text then return end
  local a = age <= HOLD and 1 or 1 - (age - HOLD) / FADE
  gfx.overlay_text(640 - 6, 6, text, math.floor(255 * math.max(0, a) + 0.5), "right")
end

return M
