-- 신4 screen style (remaster option): the screen frame, the panel under the field, the window
-- borders and the start menu drawn with 신4 pictures, the field window moved to the 신4
-- place. Chosen on the start menu's settings screen only (lantern.ini ui_style=new4 /
-- original); the screen stays 640 x 400 and the field window 512 x 256, so what the field
-- shows is the original's.
--
-- Pictures: a UI pack folder (lantern.ini ui_pack=, default ui next to the exe), made from
-- the user's 신4 LIB by 구4_도구/신4_UI팩/make_ui_pack.py (frame.png, status.png,
-- digits.png, hline.png, vline.png, title.png, title_rows.png, menu_panel.png,
-- menu_words.png, shop.png, dialogue.png, battle_hp.png, ui.txt). Without the pack the
-- option stays off.
--
-- Layout (gfx.layout): the game is drawn in the original's places as before and shown 48
-- pixels to the left (field window x 64 -> 16); the rest of that picture is left open
-- (gfx.hole) over the ui layer, which holds the frame (field window 16..528 x 8..264, the
-- 신4 band 264..296, the box 16..528 x 296..392 under it, the ornament and the Rose / Pisca
-- disc on the right). The box takes what the original's panel shows (48..592 x 294..392):
-- the dialogue lines and the battle rows land in it as they are; the status panel is drawn
-- in the 신4 form (status_panel below), the money on the disc.

local M = {}
local r8, r16 = mem.r8, mem.r16
local G

M.DX = -48                     -- field window x 64 -> 16

function M.init(game) G = game end

local function abs_path(p)
  if p:match("^%a:[/\\]") or p:match("^[/\\]") then return p end
  return engine.exe_dir() .. p
end

local dir                       -- pack folder with a trailing slash, false = none
local wanted                    -- ui_style=new4

local function pack_dir()
  if dir == nil then
    local s = require("settings")
    local v = s.ini_get("ui_pack")
    if not v or v == "" then v = engine.arg("ui-pack") end
    if not v or v == "" then v = "ui" end
    local d = abs_path(v):gsub("[/\\]?$", "/")
    dir = engine.file_time(d .. "frame.png") and d or false
  end
  return dir
end

local function want()
  if wanted == nil then
    local v = require("settings").ini_get("ui_style") or engine.arg("ui-style")
    wanted = v == "new4"
  end
  return wanted
end

-- The pack is there (the option can be turned on).
function M.available() return pack_dir() ~= false end

-- 신4 style in use.
function M.on() return want() and pack_dir() ~= false end

-- Turns it on / off (written to lantern.ini). False when there is no pack.
function M.set(on)
  if on and not pack_dir() then return false end
  wanted = on
  require("settings").ini_set("ui_style", on and "new4" or "original")
  return true
end

function M.path(name) return pack_dir() .. name end

-- ---------------------------------------------------------------------------------------
-- Field screen

-- Rose / Pisca on the disc (신4 digits, white, right edge under each word's right end).
local DIGIT_W, DIGIT_H = 6, 10
local function number(v, right, y, colour)
  local s = tostring(v)
  local x = right - #s * DIGIT_W
  for i = 1, #s do
    local d = s:byte(i) - 48
    gfx.picture(M.path("digits.png"), x + (i - 1) * DIGIT_W, y, 64 * (colour or 0) + DIGIT_W * d, 0,
      DIGIT_W, DIGIT_H)
  end
end
M.number = number

local function dword(a) return r16(a) | r16(a + 2) << 16 end

-- Screens wider than the moved picture shows (the books' windows from column 1 to 79,
-- questbook / monbook / itembook): while one is open the game picture is not moved.
local wide = 0
function M.wide(fn, ...)
  wide = wide + 1
  local r = table.pack(fn(...))
  wide = wide - 1
  return table.unpack(r, 1, r.n)
end

-- Called instead of the original frame (main.lua draw_back).
function M.draw_back()
  local dx = wide > 0 and 0 or M.DX
  M.shift = -dx
  gfx.layout(dx, 0)
  gfx.hole(0, 0, 640, 400)
  gfx.layer("ui")
  gfx.picture(M.path("frame.png"), 0, 0)
  number(dword(0x650), 609, 313)
  number(dword(0x654), 609, 343)
  gfx.layer("game")
end

-- A battle unit's HP bar as 신4's (47a680, battle_hp.png = BATTLE.DAT #495 rows 0 / 16 /
-- 32): 32 x 4 at (x, y) on the game picture, 28 pixels of fill from x + 2, one colour
-- whatever the share; the damage just taken (pend) dark blue after the rest, then grey.
-- Kept inside the field window (64..576 x 8..264). Widths as 신4 works them out:
-- ceil(hp%) * 0.28 rounded up for the rest, (hp + pend)% * 28 // 100 for the damage.
local FIELD_X0, FIELD_X1, FIELD_Y0, FIELD_Y1 = 64, 576, 8, 264
-- 신4 close-up borders (battle_ui.closeup_new4, closeup.png = BATTLE.DAT #365 512 x 80):
-- rows 0..16 over the scene at y0, under it rows 17..32 (bar on the left, party acting) or
-- 33..48 (bar on the right), the bar's w of 230 pixels from rows 49..64 drawn shifted as
-- 신4 places it (422520): picture x 13.. at screen x 125.. on the left, picture x ..499 at
-- screen x ..515 on the right (the bar's grooves at 신4's 77..307 and 237..467).
function M.closeup_frame(y0, left, w)
  local P = M.path("closeup.png")
  gfx.picture(P, 64, y0 - 17, 0, 0, 512, 17, 512, 17, "alpha")
  gfx.picture(P, 64, y0 + 96, 0, left and 17 or 33, 512, 16, 512, 16, "alpha")
  w = math.max(0, math.min(230, w))
  if w == 0 then return end
  if left then gfx.picture(P, 125, y0 + 96, 13, 49, w, 16, w, 16, "alpha")
  else gfx.picture(P, 515 - w, y0 + 96, 499 - w, 49, w, 16, w, 16, "alpha") end
end

function M.battle_hp(x, y, hp, max, pend)
  if max <= 0 or y < FIELD_Y0 or y + 4 > FIELD_Y1 then return end
  local P = M.path("battle_hp.png")
  local function part(x0, x1, row)
    x0, x1 = math.max(x0, FIELD_X0), math.min(x1, FIELD_X1)
    if x1 > x0 then gfx.picture(P, x0, y, x0 - x, row, x1 - x0, 4, x1 - x0, 4, "alpha") end
  end
  local p1 = (hp * 100 + max - 1) // max
  local p2 = math.min(100, ((hp + pend) * 100 + max - 1) // max)
  local a = x + 2 + (p1 * 28 + 99) // 100
  local b = math.max(a, x + 2 + p2 * 28 // 100)
  part(x, a, 0)
  part(a, b, 16)
  part(b, x + 32, 32)
end

-- Status panel in the 신4 form: one column of 128 pixels per party slot on the brown band,
-- name, the martial / magic levels with their icons (as the original's panel), HP and MP
-- with gauges. Colours of the name as the original's (cs:df5f): 7, 6 at a quarter of the HP
-- or less, 2 dead; the state word of the original (paralysed / poisoned) after the levels.
local BOX_X, BOX_Y = 16, 296
local SYSTEM_SHEET = "DATA12#37"

local function bar(x, y, v, max, row_y, src_x)
  local D = M.path("digits.png")
  gfx.picture(D, x, y, 0, 32, 48, 6)                       -- empty gauge
  local n = max > 0 and math.min(48, v * 48 // max) or 0
  if v > 0 and n == 0 then n = 1 end
  if n > 0 then gfx.picture(D, x, y, src_x, row_y, n, 6) end
end

local function label(x, y, k)                                 -- 0 HP, 3 MP (16 x 11 each)
  gfx.picture(M.path("digits.png"), x, y, 16 * k, 16, 16, 11)
end

function M.status_panel()
  gfx.layer("ui")
  gfx.picture(M.path("status.png"), BOX_X, BOX_Y)
  for slot = 0, 3 do
    local u = G.party.unit(slot)
    if r8(u + 0x28) ~= 0 then
      local c = r8(u + 0x29)
      local x0 = BOX_X + 128 * slot
      local hp, mhp, mp, mmp = r16(u + 6), r16(u + 2), r16(u + 8), r16(u + 4)
      local dead = r8(u + 0x13) & 0x80 ~= 0
      local low = mhp >> 2 >= hp
      local colour = dead and 2 or low and 6 or 7
      local name = G.party_name(c)
      gfx.text(x0 + (128 - #name * 8) // 2, BOX_Y + 8, name, colour)
      -- levels: weapon class icon (system tiles, cs:df3b) and the magic icon
      local wt = (0x300 | r8(0x3be5 + c)) - 0x3f0
      gfx.tile(SYSTEM_SHEET, wt, x0 + 10, BOX_Y + 30)
      gfx.text(x0 + 28, BOX_Y + 30, tostring(r8(u)), 7)
      gfx.tile(SYSTEM_SHEET, 0x3fb - 0x3f0, x0 + 52, BOX_Y + 30)
      gfx.text(x0 + 70, BOX_Y + 30, tostring(r8(u + 1)), 7)
      local state
      if r8(u + 0x13) & 0x40 ~= 0 then state = 0x3bd3
      elseif r8(u + 0x13) & 0x20 ~= 0 then state = 0x3bcf end
      if state then
        -- the string begins with its colour code (10 + colour)
        local code, word = G.menus.ui.cstr(state):match("^([\x10-\x1f]?)(.*)$")
        gfx.text(x0 + 88, BOX_Y + 30, word, code ~= "" and code:byte() - 0x10 or 7)
      end
      -- HP / MP: label, gauge, value / max in the 신4 digits (yellow low, red dead)
      local dc = dead and 2 or low and 1 or 0
      label(x0 + 6, BOX_Y + 54, 0)
      bar(x0 + 24, BOX_Y + 57, hp, mhp, 16, 144)               -- blue
      number(hp, x0 + 24 + 48 + 4 + 3 * DIGIT_W, BOX_Y + 55, dc)
      gfx.picture(M.path("digits.png"), x0 + 24 + 48 + 4 + 3 * DIGIT_W, BOX_Y + 55, 96, 16, 8, 11)
      number(mhp, x0 + 24 + 48 + 4 + 7 * DIGIT_W + 2, BOX_Y + 55)
      label(x0 + 6, BOX_Y + 72, 3)
      bar(x0 + 24, BOX_Y + 75, mp, mmp, 32, 96)                -- green
      number(mp, x0 + 24 + 48 + 4 + 3 * DIGIT_W, BOX_Y + 73)
      gfx.picture(M.path("digits.png"), x0 + 24 + 48 + 4 + 3 * DIGIT_W, BOX_Y + 73, 96, 16, 8, 11)
      number(mmp, x0 + 24 + 48 + 4 + 7 * DIGIT_W + 2, BOX_Y + 73)
    end
  end
  gfx.layer("game")
end

-- ---------------------------------------------------------------------------------------
-- Start menu: the 신4 title picture, the six rows as 신4 menu words (ui.txt places,
-- title_rows.png cells: column 0 normal, 1 chosen, 2 cannot be chosen).

local rows_cache
-- Dialogue window in the 신4 form (신4 479c00 / 47a0d0, dialogue.png): the 신4 dialogue
-- picture (SYSTEM #39, 512 x 80) stretched to the box's 96 rows, as status.png; the lines
-- stay where the original writes them (4 rows of 20 from y 304, the name on the first).
-- Text colours are 신4's patterns (SYSTEM #7 chips 0x40..0x48), each palette colour the
-- pattern nearest to it; the key-wait mark is 신4's turning jewel (chips 0x20..0x27).
function M.dialogue_back()
  gfx.layer("ui")
  gfx.picture(M.path("dialogue.png"), BOX_X, BOX_Y, 0, 0, 512, 80, 512, 96)
  gfx.layer("game")
end

local PATTERNS = {               -- middle row of each pattern
  { 210, 210, 210 }, { 98, 148, 115 }, { 197, 172, 82 }, { 189, 49, 90 }, { 222, 32, 0 },
  { 255, 148, 16 }, { 90, 230, 213 }, { 255, 255, 98 }, { 98, 98, 98 },
}

-- gfx.text arguments 5..7 for palette colour c.
function M.text_pattern(c)
  local r, g, b = scene.get_rgb(c & 15)
  local best, bd
  for k, p in ipairs(PATTERNS) do
    local d = (p[1] - r) ^ 2 * 3 + (p[2] - g) ^ 2 * 4 + (p[3] - b) ^ 2 * 2
    if not bd or d < bd then best, bd = k - 1, d end
  end
  return M.path("dialogue.png"), 16 * best, 96
end

function M.next_mark(x, y, frame)
  gfx.picture(M.path("dialogue.png"), x, y, 16 * (frame & 7), 80, 16, 16, 16, 16, "alpha")
end

function M.title_rows()
  if rows_cache then return rows_cache end
  rows_cache = { cell = { 160, 32 } }
  local t = engine.read_file(M.path("ui.txt")) or ""
  for line in t:gmatch("[^\r\n]+") do
    local w, h = line:match("^title_cell (%d+) (%d+)")
    if w then rows_cache.cell = { tonumber(w), tonumber(h) } end
    local i, x, y = line:match("^title_row (%d+) (%d+) (%d+)")
    if i then rows_cache[tonumber(i)] = { tonumber(x), tonumber(y) } end
  end
  return rows_cache
end

-- state: { words = bool, cursor = row, enabled = { [row] = bool } }
function M.draw_title(state)
  gfx.picture(M.path("title.png"), 0, 0)
  if not (state and state.words) then return end
  local rows = M.title_rows()
  local cw, ch = rows.cell[1], rows.cell[2]
  for i = 0, 5 do
    local p = rows[i]
    if p then
      local col = not state.enabled[i] and 2 or i == state.cursor and 1 or 0
      gfx.picture(M.path("title_rows.png"), p[1], p[2], col * cw, i * ch, cw, ch)
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- Field main menu: in place of its window, the 신4 menu (ED4_XP.exe 415fe0): the black veil
-- of SYSTEM#11 (alpha 200, thin border lines) and one word per row, the chosen row in the
-- chosen look (#13: white with a light band) instead of the normal one (#12). The words are
-- menu_words.png (make_ui_pack.py MENU_WORDS: Magic, Item, Equipment, Formation, Battle,
-- Codex, Assist, Others (그 외), Debug; cells 144 x 32, column 0 normal, 1 chosen). 신4 has six rows
-- 32 apart; with up to nine rows in the 256-high field window they are 28 apart here, and
-- the veil is taken from below #11's emblem (no room for it).

local WORD_W, WORD_H, PITCH, PANEL_W = 144, 32, 28, 160

-- desc: the menu descriptor (window place, cursor at +0x11); cells: menu_words.png row of
-- each menu row.
function M.main_menu(desc, cells)
  local x, y = require("ui").xy(r16(desc))
  local h = #cells * PITCH + 20
  y = math.max(8, math.min(y, 264 - h))
  local panel, words = M.path("menu_panel.png"), M.path("menu_words.png")
  gfx.picture(panel, x, y, 0, 0, PANEL_W, 8, PANEL_W, 8, "alpha")
  gfx.picture(panel, x, y + 8, 0, 120, PANEL_W, 190, PANEL_W, h - 16, "alpha")   -- below the emblem
  gfx.picture(panel, x, y + h - 8, 0, 312, PANEL_W, 8, PANEL_W, 8, "alpha")
  local cur = r8(desc + 0x11)
  for i, cell in ipairs(cells) do
    local col = (i - 1 == cur) and 1 or 0
    gfx.picture(words, x + (PANEL_W - WORD_W) // 2, y + 6 + (i - 1) * PITCH,
                col * WORD_W, cell * WORD_H, WORD_W, WORD_H, WORD_W, WORD_H, "alpha")
  end
end

-- ---------------------------------------------------------------------------------------
-- Shop window (ED4_XP.exe 474df0 / 475440): the 신4 place moved up 28 pixels so that the
-- dialogue box under it stays free for the shopkeeper (신4 screen y - 28; x as 신4, the
-- field windows of both sit at x 16). Body 336 x 256 darkened to 1/4 (DarkenBitmap 2),
-- the frame (SYSTEM#51 shape 0) 16 pixels outside the body grown by 4; the command words
-- Buy / Sell / Equip / Cash (#29, the mode being in #30), the dividers #28 / #27 / #31, the
-- party faces 2 x 2 with UP / DOWN under them, the goods list with its scroll bar. 신4's
-- list has 9 rows of 20 over #27 and three description lines; the original's descriptions
-- are written for the dialogue box's 56 columns, so they go there (shops.lua) and the
-- list has the window's height instead (12 rows, no #27). Cursor box: 5 nested white rectangles of alpha
-- 64, 128, 255, 128, 64 (4a36d0, blinking: cursor_box).
-- shop.png places (make_ui_pack.py SHOP_SHEET):

local SHOP = {
  frame = { 0, 0 }, cmd0 = { 0, 16 }, cmd1 = { 64, 16 }, hline = { 128, 16 }, piece = { 128, 32 },
  vline = { 384, 0 }, faces = { 0, 256 }, labels = { 0, 288 }, bar = { 192, 288 }, dots = { 352, 288 },
  frames = { 0, 304 },
}
-- game picture x = screen x + shift: 48 while the game is moved (gfx.layout), 0 on the
-- start menu (main.lua draw_back)
M.shift = 48
local SL, ST, SR, SB = 104, 20, 440, 276       -- body (screen)
M.SHOP_ROWS = 12

local function sp(name, x, y, sx, sy, w, h, dw, dh, mode, strength)
  local o = SHOP[name]
  gfx.picture(M.path("shop.png"), M.shift + x, y, o[1] + sx, o[2] + sy, w, h, dw or w, dh or h, mode or "alpha", strength)
end

local function dot(white, x, y, w, h, alpha)
  sp("dots", x, y, white and 1 or 0, 0, 1, 1, w, h, "alpha", alpha)
end

-- Its blink (4a36d0): p = (clock * 4 >> 8) & 255 on 신4's clock of 256 a 1/60 s (a round
-- of 64/60 s); w = 255 - p * 255 / 16 while p < 16 (brightening at once), else
-- (p - 16) * 255 / 240 (fading); each line a + (b - a) * w / 255 (table 4dcc30). On the
-- 1/24 s frames here p goes up 10 a frame.
local BOX_A = { 64, 128, 255, 128, 64 }
local BOX_B = { 0, 32, 96, 32, 0 }
local function cursor_box(x, y, w, h)
  local p = (G.frame_no * 10) & 255
  local k = p < 16 and 255 - p * 255 // 16 or (p - 16) * 255 // 240
  for i = 0, 4 do
    local x0, y0, x1, y1 = x - 2 + i, y - 2 + i, x + w + 1 - i, y + h + 1 - i
    local a, b = BOX_A[i + 1], BOX_B[i + 1]
    local s = a + (b - a) * k // 255
    dot(true, x0, y0, x1 - x0 + 1, 1, s)
    dot(true, x0, y1, x1 - x0 + 1, 1, s)
    dot(true, x0, y0 + 1, 1, y1 - y0 - 1, s)
    dot(true, x1, y0 + 1, 1, y1 - y0 - 1, s)
  end
end

local function shop_frame()
  local x0, y0, x1, y1 = SL - 4 - 16, ST - 4 - 16, SR + 4 + 16, SB + 4 + 16   -- outer edge
  local function chip(k, x, y, w, h) sp("frame", x, y, 16 * k, 0, 16, 16, w or 16, h or 16) end
  for x = x0 + 16, x1 - 32, 16 do
    chip(1, x, y0); chip(6, x, y1 - 16)
  end
  for y = y0 + 16, y1 - 32, 16 do
    chip(3, x0, y); chip(4, x1 - 16, y)
  end
  chip(0, x0, y0); chip(2, x1 - 16, y0); chip(5, x0, y1 - 16); chip(7, x1 - 16, y1 - 16)
end

-- UP / DOWN frame (475f20): ([game+0x658] >> 10) % 3, the clock counting 256 a 1/60 s,
-- so a frame every 4/60 s; on the 1/24 s frames here frame_no * 5 // 8.
local function label_frame() return (G.frame_no * 5 // 8) % 3 end

-- st: { mode = 0..3, focus = "cmd" | "list" | "face", face = slot, cmd = row, rows = { { tile, name, price, dim,
-- count } }, cur, scroll, faces = { [slot] = { char, s } } (s 1 face, 2 UP, 3 DOWN),
-- equip = true while the equipment screen is open }
function M.shop(st)
  dot(false, SL - 4, ST - 4, SR - SL + 8, SB - ST + 8, 192)        -- 1/4 brightness
  shop_frame()
  for i = 0, 3 do
    sp(i == st.mode and "cmd1" or "cmd0", SL, ST + 32 * i, 0, 32 * i, 64, 32)
  end
  sp("vline", SL + 0x46, ST, 0, 0, 16, 256)
  sp("piece", SL + 2, SB - 0x6a, 0, 0, 64, 16)
  local fx = { [0] = 0, 36, 0, 36 }
  local fy = { [0] = 0, 0, 48, 48 }
  for slot = 0, 3 do
    local f = st.faces and st.faces[slot]
    if f and f.s > 0 then
      local x, y = SL + fx[slot], ST + 0xa0 + fy[slot]
      sp("faces", x, y, 32 * f.char, 0, 32, 32)
      if f.s >= 2 then sp("labels", x, y + 32, 32 * ((f.s - 2) * 3 + label_frame()), 0, 32, 16) end
      if st.focus == "face" and st.face == slot then cursor_box(x, y, 32, 32) end
    end
  end
  if st.equip then
    if st.focus == "cmd" then cursor_box(SL, ST + 32 * st.cmd, 64, 32) end
    return
  end
  local LX, LY = SR - 256, ST + 4
  local LH = 20 * M.SHOP_ROWS
  local n = #st.rows
  local bar = n > M.SHOP_ROWS
  local width = bar and 242 or 256
  for k = 0, M.SHOP_ROWS - 1 do
    local r = st.rows[st.scroll + k + 1]
    if not r then break end
    local x, y = LX + 4, LY + 20 * k + 2
    if r.tile then gfx.tile(r.tile[1], r.tile[2], M.shift + x, y) end
    local col = r.dim and 10 or 7
    gfx.text(M.shift + x + 24, y, r.name, col)
    if r.count then gfx.text(M.shift + x + 24 + 128, y, string.format("x%2d", r.count), col) end
    local p = string.format("%6d", r.price)
    gfx.text(M.shift + x + (bar and 232 or 248) - 8 * #p, y, p, col)
  end
  if bar then
    local bx = SR - 12
    sp("bar", bx - 2, LY, 0, 0, 16, 16)                              -- up (0x30)
    sp("bar", bx - 2, LY + LH - 16, 16 * 5, 0, 16, 16)               -- down (0x35)
    local top, h = LY + 16, LH - 32
    sp("bar", bx - 2, top, 16 * 3, 0, 16, 16, 16, h)                 -- track (0x33)
    local kh = math.max(8, h * M.SHOP_ROWS // n)
    local ky = top + (h - kh) * st.scroll // math.max(1, n - M.SHOP_ROWS)
    sp("bar", bx - 2, ky, 16 * 8, 0, 16, 16, 16, kh)                 -- knob (0x38)
  end
  if st.focus == "cmd" then cursor_box(SL, ST + 32 * st.cmd, 64, 32)
  elseif st.focus == "list" and st.cur then cursor_box(LX, LY + 20 * (st.cur - st.scroll), width, 20) end
end

-- ---------------------------------------------------------------------------------------
-- Every window (ui.lua's frame, cs:0d30) in the 신4 way of its windows (48f100 / 48f180):
-- the picture under it darkened to 1/4 inside the frame's inner line (9 pixels in; clear
-- outside it) and the frame of SYSTEM#51 shape 0 (16 x 16 chips with alpha: corners,
-- edges repeated). 신4 puts its frame 16 pixels outside the window;
-- here it lies on the original window's own edge (8 border pixels and 8 of its inside;
-- the text starts 16 in), so windows that touch do not cover each other.

function M.window(x, y, w, h)
  local X = x - M.shift                              -- sp() takes screen x
  dot(false, X + 9, y + 9, w - 18, h - 18, 192)      -- from the frame's inner line; clear outside it
  local function chip(k, cx, cy, cw, ch) sp("frame", cx, cy, 16 * k, 0, cw or 16, ch or 16) end
  for cx = X + 16, X + w - 17, 16 do
    local cw = math.min(16, X + w - 16 - cx)
    chip(1, cx, y, cw, 16); chip(6, cx, y + h - 16, cw, 16)
  end
  for cy = y + 16, y + h - 17, 16 do
    local ch = math.min(16, y + h - 16 - cy)
    chip(3, X, cy, 16, ch); chip(4, X + w - 16, cy, 16, ch)
  end
  chip(0, X, y); chip(2, X + w - 16, y); chip(5, X, y + h - 16); chip(7, X + w - 16, y + h - 16)
end

-- The menu cursor (ui.lua's box) as 신4's (4a36d0), on the game picture.
function M.cursor(x, y, w, h) cursor_box(x - M.shift, y, w, h) end

-- ---------------------------------------------------------------------------------------
-- Place-name sign (신4 487d90 / 487ee0): the name over the field, centred on the field
-- window, text 82 rows below its top, the inside (text width + 12 each side, rows 76..104)
-- darkened to 1/4, the frame of SYSTEM#51 in the shape of the place's area 16 pixels
-- around it (신4 SYSTEM#34 +4 per area). Shown and dropped when the original's box is
-- (op 66, screen.lua), not on 신4's own timing.
--
-- Shape of each place of DATA12#8 (0..99): the 신4 area of the same place, else the shape
-- 신4 gives that kind of place: 0 gold (labyrinths), 1 marble (towns), 2 gold pillars
-- (shrines, monastery, sages), 3 roped logs (울트, 치브리), 4 brass pipes (기아), 5 grey
-- stone (코르나, ice temple), 6 white stone (가든힐), 7 red rock (mountain paths, bridges),
-- 8 stone blocks (roads), 9 planks (ships), 10 leafy logs (forests), 11 leaves (forest
-- house), 12 brown rock (caves, mines), 13 ice spikes (봉인의 땅).
local PLACE_SHAPE = {
  [0] = 8, 3, 1, 3, 2, 1, 1, 1, 4, 1, 1, 5, 1, 8, 1, 2, 1, 6, 7, 2,       -- 0..19
  12, 7, 5, 2, 2, 2, 2, 1, 13, 12, 12, 10, 12, 12, 12, 12, 12, 12, 12, 12, -- 20..39
  12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 10, 12, 0, 12, 10, 0, 9, 7, 8, -- 40..59
  8, 8, 7, 10, 7, 7, 10, 7, 8, 7, 7, 7, 7, 7, 7, 7, 10, 7, 8, 7,            -- 60..79
  7, 10, 7, 8, 7, 7, 8, 7, 7, 10, 7, 7, 0, 11, 12, 12, 0, 9, 12, 2,         -- 80..99
}

function M.sign(text, place)
  local shape = PLACE_SHAPE[place] or 0
  local w = #text * 8
  local tx, ty = 16 + (512 - w) // 2, 8 + 82                  -- screen
  local x0, y0, x1, y1 = tx - 12, 8 + 76, tx + w + 12, 8 + 104 -- inside
  dot(false, x0, y0, x1 - x0, y1 - y0, 192)
  local fy = SHOP.frames[2] + 16 * shape
  local function chip(k, cx, cy, cw, ch)
    gfx.picture(M.path("shop.png"), M.shift + cx, cy, 16 * k, fy, cw, ch, cw, ch, "alpha")
  end
  for cx = x0, x1 - 1, 16 do
    local cw = math.min(16, x1 - cx)
    chip(1, cx, y0 - 16, cw, 16); chip(6, cx, y1, cw, 16)
  end
  for cy = y0, y1 - 1, 16 do
    local ch = math.min(16, y1 - cy)
    chip(3, x0 - 16, cy, 16, ch); chip(4, x1, cy, 16, ch)
  end
  chip(0, x0 - 16, y0 - 16, 16, 16); chip(2, x1, y0 - 16, 16, 16)
  chip(5, x0 - 16, y1, 16, 16); chip(7, x1, y1, 16, 16)
  gfx.text(M.shift + tx, ty, text, 7)
end

return M
