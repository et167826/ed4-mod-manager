-- Menu tooltips (remaster): while a menu of the remaster's rows is open (the system menu's
-- rows after the original four, 편의 기능, 디버그; lua/field_menu.lua), a box at the foot of
-- the screen says what the row under the cursor does. A stack: a menu opened from one of
-- them (the key page, the warp lists, the coordinate entry) pushes nil, so no tip shows
-- over it. The prologue's choices show what each answer does the same way (text.lua choose,
-- magicbook.lua choice_tips): tips.shown = the texts are in the language already (K not
-- used), tips.field = the box at the foot of the field, clear of the question under it.

local K = require("lang").K
local M = {}
local r8 = mem.r8
local stack = {}                     -- { desc, tips, mask } or false

local X, W, BOTTOM = 56, 528, 394    -- the box: left, width, bottom edge
local FIELD_X, FIELD_W, FIELD_BOTTOM = 64, 512, 264   -- the same at the foot of the field

-- Runs f(...) with tips for the menu at desc (row = desc +0x11 & mask, plus the scroll
-- desc +0x10 when mask is 0xFF: the remaster's own lists; tips[row + 1]);
-- tips = nil shows none while it runs.
function M.with(tips, desc, mask, f, ...)
  stack[#stack + 1] = tips and { desc = desc, tips = tips, mask = mask or 0xff } or false
  local r = table.pack(pcall(f, ...))
  stack[#stack] = nil
  if not r[1] then error(r[2], 0) end
  return table.unpack(r, 2, r.n)
end

-- Lines of the tip as shown (in the language) of at most `bytes` CP949 bytes (8 pixels
-- each): broken at "\n", at the last space of a line (Korean, English), else at a
-- character (Japanese has no spaces between words).
local wrapped = {}
local function wrap(s, bytes)
  local id = bytes .. ":" .. s
  if wrapped[id] then return wrapped[id] end
  local lines, at, i, space = {}, 1, 1, nil
  while i <= #s do
    local c = s:byte(i)
    local n = c >= 0x81 and 2 or 1
    if c == 0x0a then                      -- a line of its own after it
      lines[#lines + 1] = s:sub(at, i - 1)
      at, space = i + 1, nil
    elseif i + n - at > bytes then
      if space then
        lines[#lines + 1] = s:sub(at, space - 1); at = space + 1
      else
        lines[#lines + 1] = s:sub(at, i - 1); at = i
      end
      space = nil
    end
    if c == 0x20 then space = i end
    i = i + n
  end
  if at <= #s then lines[#lines + 1] = s:sub(at) end
  wrapped[id] = lines
  return lines
end

M.wrap = wrap

function M.draw()
  local top = stack[#stack]
  if not top then return end
  local row = r8(top.desc + 0x11) & top.mask
  if top.mask == 0xff then row = row + r8(top.desc + 0x10) end
  local text = top.tips[row + 1]
  if not text or text == "" then return end
  local x, w, bottom = X, W, BOTTOM
  if top.tips.field then x, w, bottom = FIELD_X, FIELD_W, FIELD_BOTTOM end
  local lines = wrap(top.tips.shown and text or K(text), (w - 16) // 8)
  local h = #lines * 18 + 8
  local y = bottom - h
  gfx.overlay_rect(x, y, w, h, 0x000000, 225)
  gfx.overlay_rect(x, y, w, 1, 0x8098c0, 255)
  for i, l in ipairs(lines) do gfx.overlay_text(x + 8, y + 4 + (i - 1) * 18, l, 255) end
end

return M
