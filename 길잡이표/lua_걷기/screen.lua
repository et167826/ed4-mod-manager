-- Field window presentation: drawing the field into the two pages, the place-name box
-- (overlay callback [85FA] = cs:996d), and the open/close effects of the field window
-- (cs:e4ba close, cs:e671 open, op 18 / op 19).
--
-- The original draws into the hidden VRAM page and flips; effects paint the shown page
-- directly. See Game::draw_field for the per-cell redraw model.

local ui = require("ui")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G

local W, H = 512, 256            -- field window in pixels

function M.init(game) G = game end

-- Effect masks: 5 levels x 16 row bytes in the engine code at cs:e44c. Each level's
-- pixels include the previous level's; level 4 covers everything.
local masks
local function mask(level)
  if not masks then
    local img = res.get("DATA11#0")
    masks = {}
    for k = 0, 4 do masks[k] = img:sub(0xe44c + 16 * k + 1, 0xe44c + 16 * k + 16) end
  end
  return masks[level]
end

-- Waits n ticks of the 120 Hz timer ([1BE6] countdown, cs:7c48).
local function wait_ticks(n) G.wait_ticks_partial(n) end

-- ---------------------------------------------------------------------------------------
-- Place-name box (op 66 / op 58, cs:cee7 / ce93; drawn by cs:996d)

local overlay                    -- { off, bytes, rows, text } while [85FA] = cs:996d
local page_overlay = {}          -- per page: the box drawn with that page's last field draw

-- off = VRAM offset of the box, bytes = inner width in bytes, text = string at off + 0x5A2.
-- place: the place number of op 66's name (신4 화면 틀: shown as 신4's place-name sign).
function M.show_overlay(off, bytes, text, place)
  overlay = { off = off, bytes = bytes, rows = 1, text = text }
  -- cs:031d: frame of `bytes` x 1 row (cs:0d30), text two bytes in and 18 rows down
  local old = ui.swap_list({})
  local uistyle = require("uistyle")
  if place and uistyle.on() then
    ui.add({ k = "fn", x = -1, y = -1, w = 0, h = 0, f = function() uistyle.sign(text, place) end })
  else
    ui.window(off, bytes, 1)
    ui.print_string(off + 0x5a2, text)
  end
  overlay.list = ui.swap_list(old)
  w16(0x1cb6, off); w8(0x1cb8, bytes); w8(0x1cb9, 1)
  w16(0x85fa, 0x996d)
  w16(0x85fc, 0x14)
  w8(0x8807, 0)
end

function M.clear_overlay()
  overlay = nil
  w16(0x85fa, 0)
end

-- The box dropped by the next field draw (bit 1 of [8807]): set where the original does,
-- on a talk, op 0e, the field menu opening (cs:5869), the hero walking out of a room
-- (cs:835f / 83a6) and the party walking out for a battle (cs:1964).
function M.drop_overlay()
  if r16(0x85fa) ~= 0 then w8(0x8807, 1) end
end

-- cs:996d, run after each field draw into the draw page: [8807] bit 1 = the field was
-- redrawn for a talk / op 0e / room change -> the box is dropped without being drawn;
-- bit 2 = a main-loop frame -> the box counts down [85FC] frames.
local function overlay_after_draw(page)
  page_overlay[page] = nil
  if overlay and r16(0x85fa) ~= 0 then
    if r8(0x8807) & 1 ~= 0 then
      M.clear_overlay()
    else
      page_overlay[page] = overlay
      if r8(0x8807) & 2 ~= 0 then
        local t = (r16(0x85fc) - 1) & 0xffff
        w16(0x85fc, t)
        if t == 0 then M.clear_overlay() end
      end
    end
  elseif overlay then
    overlay = nil
  end
  w8(0x8807, 0)
end

-- Both pages painted over with another picture (the world map): neither shows the box
-- until the field is drawn into it again.
function M.forget_overlay_pages() page_overlay = {} end

-- A frame of the text's key wait (text.lua wait_key), where no field is drawn: the box
-- counts down there too, so one put up as an event starts does not stay over its dialogue.
function M.key_wait_frame()
  if not overlay or r16(0x85fa) == 0 then return end
  local t = (r16(0x85fc) - 1) & 0xffff
  w16(0x85fc, t)
  if t == 0 then
    M.clear_overlay()
    page_overlay = {}
  end
end

-- Draws the box on the shown page's picture (inside draw()). The key wait flips the pages
-- without drawing the field, so a box on one page alone would blink: with a text window
-- open (ds:0x8820) a box still up is shown on both pages once one of them has it, and one
-- dropped or run out on neither.
function M.draw_overlay()
  local s = view.shown_page()
  local o = page_overlay[s]
  if r8(0x8820) ~= 0 then
    o = overlay and (o == overlay or page_overlay[s ~ 1] == overlay) and overlay or nil
  end
  if not o then return end
  local old = ui.swap_list(o.list)
  ui.draw()
  ui.swap_list(old)
  gfx.veil(64, 8, W, H)          -- a dissolve or fill after the field drawing covers it
end

-- ---------------------------------------------------------------------------------------
-- Field drawing (cs:82d1)

-- Per page (0 / 1): the page's record of the cells it holds (ds:0x6976, +0x400 for page 1)
-- is void, so its next field draw redraws every cell.
local dirty = { [0] = false, [1] = false }

-- cs:9935: both pages' records filled with 0x3F, so the next field draw into each page
-- redraws every cell. After a battle (cs:17cf) the field is drawn into one page and opened
-- (or, after op 5b, only flipped); the other page still holds the battle's last picture
-- or the closing effect's black, and its own next draw (op 19 fading in, cs:c9d7) must
-- redraw it whole too.
function M.mark_all() dirty[0] = true; dirty[1] = true end

-- cs:82d1 into the draw page: with ds:0x14 bit 0x400 the window is filled black
-- (cs:82f4) and all cells marked (jmp cs:9935); otherwise the changed cells are redrawn.
function M.draw_field()
  local p = view.shown_page() ~ 1
  if r16(0x14) & 0x400 ~= 0 then
    view.fill("draw", 0)
    M.mark_all()
  else
    view.draw_field(dirty[p])
    dirty[p] = false
  end
  overlay_after_draw(view.shown_page() ~ 1)
end

-- Field drawn and shown (page flip, cs:0ea0).
function M.show()
  M.draw_field()
  view.flip()
end

-- What is kept here of the pages, put aside while another scene is shown for a while
-- (battle.lua show_spell); returns the function that puts it back.
function M.stash()
  local o, p, d0, d1 = overlay, page_overlay, dirty[0], dirty[1]
  overlay, page_overlay = nil, {}
  return function()
    overlay, page_overlay = o, p
    dirty[0], dirty[1] = d0, d1
  end
end

-- cs:0f6e: the shown page copied to the draw page; cs:9945 copies its record of the cells
-- along (ds:0x6176 / 0x6576 and the records +0x800), so a void record goes with it.
function M.copy_shown()
  view.copy_shown()
  local s = view.shown_page()
  dirty[s ~ 1] = dirty[s]
end

-- ---------------------------------------------------------------------------------------
-- Effects on the shown page

-- Dissolve (cs:e50c / e6bd): 5 steps of the masks over the whole window, 6 ticks each.
local function dissolve(mode)
  for k = 0, 4 do
    view.mask(mask(k), 0, 0, W, H, mode)
    wait_ticks(6)
  end
end

-- Wipes (cs:e7c1, eda1, eab1, f048): a 5-level patterned edge crossing the window in 16
-- strips (32-pixel columns or 16-row bands), 2 ticks per step. At step t strip c gets
-- level t - c; the last two strips move together (the routines fill both at once).
local WIPES = {
  [0] = { across = true, reverse = true },    -- from the right (cs:e7c1)
  [1] = { across = false, reverse = true },   -- from the bottom (cs:eda1)
  [2] = { across = true, reverse = false },   -- from the left (cs:eab1)
  [3] = { across = false, reverse = false },  -- from the top (cs:f048)
}

local function wipe(kind, mode)
  local w = WIPES[kind]
  for t = 0, 18 do
    for c = 0, 15 do
      local level = t - math.min(c, 14)
      if level >= 0 and level <= 4 then
        local i = w.reverse and 15 - c or c
        if w.across then view.mask(mask(level), i * 32, 0, 32, H, mode)
        else view.mask(mask(level), 0, i * 16, W, 16, mode) end
      end
    end
    if t < 18 then wait_ticks(2) end
  end
end

-- cs:e4ba: closing effect; al = kind * 2 (op 14 doubles its byte, op 18 passes 8).
-- al >> 1: 0..3 = wipes, anything else = dissolve. Nothing with ds:0x14 bit 0x800.
function M.close(al)
  if r16(0x14) & 0x800 ~= 0 then return end
  local k = (al & 0xff) >> 1
  if WIPES[k] then wipe(k, "black") else dissolve("black") end
end

-- cs:e671: opening effect, the draw page revealed on the shown page.
function M.open(al)
  if r16(0x14) & 0x800 ~= 0 then return end
  local k = (al & 0xff) >> 1
  if WIPES[k] then wipe(k, "reveal") else dissolve("reveal") end
end

-- op 18 (cs:c9cf): dissolve to black on the shown page only. The draw page keeps the
-- field, so if the script lets main-loop frames pass afterwards without ds:0x14 bit 0x400
-- (`55 04`), the pages alternate between black and the field (cells that do not change
-- are not redrawn into the blacked page). This is the original's behaviour; a fix can
-- replace this function.
function M.op18_blackout()
  M.close(8)
end

-- op 19 (cs:c9d7): shown window cleared black (cs:e758), field drawn into the draw page,
-- dissolve in, flip.
function M.op19_reveal()
  view.fill("shown", 0)
  M.draw_field()
  M.open(8)
  view.flip()
end

-- Scene change (op 14, cs:c955): closing effect unless the kind is 5.
function M.scene_close(kind)
  local al = (kind * 2) & 0xff
  if al ~= 0x0a then M.close(al) end
end

-- Start of scene loading (cs:f2f2): both pages' windows black.
function M.scene_blank()
  if r16(0x14) & 0x800 ~= 0 then return end
  view.fill("draw", 0)
  view.flip()
  view.fill("draw", 0)
end

-- End of scene loading (cs:f380..f3c6): all cells drawn into the draw page; unless ds:0x14
-- bit 0x800, the shown window is cleared and opened with the entrance's effect ([B00]).
function M.scene_open()
  M.mark_all()                   -- cs:f380
  M.draw_field()
  if r16(0x14) & 0x800 == 0 then
    view.fill("shown", 0)
    M.open(r8(0xb00))
  end
  view.flip()
  M.copy_shown()
end

return M
