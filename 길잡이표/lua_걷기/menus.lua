-- Menu screens: field menu (cs:5848), the status panel below the field (cs:def4), and the
-- shop / guild / inn / information broker / job agency screens called by script ops.

local ui = require("ui")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G

local field_menu = require("field_menu")
local shops = require("shops")
local guilds = require("guilds")

M.ui = ui

function M.init(game)
  G = game
  ui.init(game)
  field_menu.init(game, M)
  shops.init(game, M)
  guilds.init(game, M)
end

-- Units ds:0xB66 are not part of the saved block: rebuilt when they do not match the
-- party slots (new game started at a scene, state loaded).
function M.ensure_units()
  for slot = 0, 3 do
    local c, u = r8(0x660 + slot), G.party.unit(slot)
    if (c == 0x80) ~= (r8(u + 0x28) == 0) or (c ~= 0x80 and r8(u + 0x29) ~= c) then
      G.party.build()
      return
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- Status panel (cs:def4): DATA12 #4 at (48,294), then for every party unit the weapon
-- class icon, the magic icon, name / HP line, levels / MP line; the two money counts.

local SLOT_OFF = 0x3f04          -- VRAM offsets of the four unit blocks

local function unit_lines(slot)
  local u = G.party.unit(slot)
  if r8(u + 0x28) == 0 then return end
  local c = r8(u + 0x29)
  -- cs:df5f: arguments of the strings at ds:0x214E / 0x2177 / 0x2183
  w16(0x216d, r16(0x2614 + 2 * c))
  w16(0x88a0, u)
  w16(0x216f, 0x3bcc)
  local colour = 0x17
  if r16(u + 2) >> 2 >= r16(u + 6) then
    colour = 0x16
    if r8(u + 0x13) & 0x80 ~= 0 then colour = 0x12 end
  end
  w8(0x215a, colour)
  if r8(u + 0x13) & 0x40 ~= 0 then w16(0x216f, 0x3bd3) end
  if r8(u + 0x13) & 0x20 ~= 0 then w16(0x216f, 0x3bcf) end
  local bx = r16(SLOT_OFF + 2 * slot)
  local dx, si = bx + 0x644, bx + 0x64b
  ui.clear_line(bx, 0x1c)
  ui.clear_line(dx, 2)
  ui.clear_line(si, 0x11)
  ui.print(bx, 0x214e)
  ui.print(dx, 0x2177)
  ui.print(si, 0x2183)
end

local function money_lines()
  ui.clear_line(0x5de5, 6)
  ui.print(0x5de5, 0x3bd9)
  ui.clear_line(0x6e25, 6)
  ui.print(0x6e25, 0x3bdf)
end

-- cs:df3b: values only.
function M.status_values()
  for slot = 0, 3 do unit_lines(slot) end
  money_lines()
end

-- The panel picture, kept apart from the menu windows: drawn by M.draw_status_panel().
local panel = { list = nil }

-- The original prints the panel values only when told to (cs:def4 / df3b); here they are
-- read every frame. hold_status(true) keeps the values of this moment on the panel until
-- hold_status(false), for code that changes the units before the original redraws them.
local UNITS, UNITS_SIZE = 0xb66, 4 * 0x4a
local held

function M.hold_status(on)
  held = on and mem.read(UNITS, UNITS_SIZE) or nil
end

function M.draw_status_panel()
  if held then
    M.ensure_units()
    local now = mem.read(UNITS, UNITS_SIZE)
    mem.write(UNITS, held)
    M.draw_status_panel_now()
    mem.write(UNITS, now)
    return
  end
  M.draw_status_panel_now()
end

function M.draw_status_panel_now()
  M.ensure_units()
  local uistyle = require("uistyle")
  if uistyle.on() then uistyle.status_panel() return end   -- the 신4 form
  gfx.image("DATA12#4", 48, 294, 544, "chain")
  -- the panel is drawn into its own list so the menu windows above stay untouched
  local saved = ui.swap_list({})
  for slot = 0, 3 do
    local u = G.party.unit(slot)
    if r8(u + 0x28) ~= 0 then
      local di = r16(SLOT_OFF + 2 * slot) + 0x641
      ui.tile(0x300 | r8(0x3be5 + r8(u + 0x29)), di)
      ui.tile(0x3fb, di + 7)
    end
  end
  ui.print(0x6427, 0x3f0c)
  ui.print(0x7467, 0x3f11)
  M.status_values()
  ui.draw()
  ui.swap_list(saved)
end

-- ---------------------------------------------------------------------------------------

function M.draw()
  ui.draw(ui.active_cursor)
end

function M.field_menu() return field_menu.run() end

function M.pick_member() return guilds.pick_member() end
function M.sword_guild() guilds.sword_guild() end
function M.magic_guild() guilds.magic_guild() end
function M.info_broker() guilds.info_broker() end
function M.job_board() return guilds.job_board() end
function M.item_shop(list) shops.item_shop(list) end
function M.weapon_shop() shops.weapon_shop() end
function M.inn(arg) return shops.inn(arg) end

return M
