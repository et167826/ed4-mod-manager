-- Menu-screen drawing shared by the field menu, shops and guilds: the engine's window
-- frame (cs:0d30), area clear (cs:0cc2), string formatter (cs:07da), selection cursor
-- (cs:0bb2) and the menu loop (cs:010c / 0121) driven by menu descriptors in ds.
--
-- The original draws straight into VRAM and what it drew stays until something covers
-- it; here every drawing call appends to a list that M.draw replays each frame on top of
-- the field (a call that paints a solid area drops the older entries it covers).
-- Positions are VRAM offsets like the original's (offset = y * 80 + x / 8).

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G

M.SYSTEM_SHEET = "DATA12#37"     -- sprite slot 0x3F (cs:9f5b): global tiles 0x3F0..0x3FF

local ja = require("lang")

function M.init(game) G = game end

local function xy(off) return (off % 80) * 8, off // 80 end
M.xy = xy

-- ---------------------------------------------------------------------------------------
-- Retained picture

local list = {}

local function inside(c, x, y, w, h)
  return c.x >= x and c.y >= y and c.x + c.w <= x + w and c.y + c.h <= y + h
end

local function add(c, opaque)
  if opaque then
    local keep = {}
    for _, o in ipairs(list) do
      if not inside(o, c.x, c.y, c.w, c.h) then keep[#keep + 1] = o end
    end
    list = keep
  end
  list[#list + 1] = c
  return c
end

M.add = add
function M.clear() list = {} end
function M.current_list() return list end

-- Screen area saved and put back (cs:9d99 / 9dfb: `rows` text rows of a window `bytes`
-- wide at a VRAM offset, (bytes + 2) * 8 by rows * 20 + 32 pixels). Inside the area the
-- picture returns to the saved one; outside it what was drawn since stays.
local function overlaps(c, a)
  return c.x < a.x + a.w and a.x < c.x + c.w and c.y < a.y + a.h and a.y < c.y + c.h
end

function M.save_area(off, bytes, rows)
  local x, y = xy(off)
  local saved = { x = x, y = y, w = (bytes + 2) * 8, h = rows * 20 + 32, list = {}, set = {} }
  for i, c in ipairs(list) do saved.list[i] = c; saved.set[c] = true end
  return saved
end

function M.restore_area(a)
  local present = {}
  for _, c in ipairs(list) do present[c] = true end
  local out = {}
  for _, c in ipairs(a.list) do
    if present[c] or overlaps(c, a) then out[#out + 1] = c end
  end
  for _, c in ipairs(list) do
    if not a.set[c] and not overlaps(c, a) then out[#out + 1] = c end
  end
  list = out
end
-- Replaces the picture list (drawing into another list), returns the previous one.
function M.swap_list(l)
  local old = list
  list = l
  return old
end
function M.empty() return #list == 0 end

-- Removes the entries inside a rectangle (the field drawn over a window again).
function M.forget(x, y, w, h)
  local keep = {}
  for _, o in ipairs(list) do if not inside(o, x, y, w, h) then keep[#keep + 1] = o end end
  list = keep
end

-- ---------------------------------------------------------------------------------------
-- Window frame (cs:0d30): pattern table ds:0x40BE, plane-major (4 x 0x54 bytes), 28 rows
-- of (left byte, fill byte, right byte): 12 top rows, 4 middle rows repeated `mids`
-- times, 12 bottom rows. Width = fill bytes + 2.

local FRAME = 0x40be

local function frame_row(x, y, fill, row)
  local b = {}
  for p = 0, 3 do
    local o = FRAME + p * 0x54 + row * 3
    b[p * 3 + 1], b[p * 3 + 2], b[p * 3 + 3] = r8(o), r8(o + 1), r8(o + 2)
  end
  gfx.pattern(x, y, 8, 1, b[1], b[4], b[7], b[10])
  gfx.pattern(x + 8, y, fill * 8, 1, b[2], b[5], b[8], b[11])
  gfx.pattern(x + 8 + fill * 8, y, 8, 1, b[3], b[6], b[9], b[12])
end

local function draw_frame(c)
  local uistyle = require("uistyle")
  if uistyle.on() then uistyle.window(c.x, c.y, c.w, c.h) return end   -- 신4 window
  local y = c.y
  for row = 0, 11 do frame_row(c.x, y, c.fill, row); y = y + 1 end
  for _ = 1, c.mids do
    for row = 12, 15 do frame_row(c.x, y, c.fill, row); y = y + 1 end
  end
  for row = 16, 27 do frame_row(c.x, y, c.fill, row); y = y + 1 end
end

-- cs:0d30: bx = VRAM offset, dx = fill bytes, ax = middle repeats.
function M.frame(off, fill, mids)
  local x, y = xy(off)
  add({ k = "frame", x = x, y = y, w = (fill + 2) * 8, h = 24 + mids * 4, fill = fill, mids = mids }, true)
end

-- Frame of a menu descriptor (cs:02e4 / 031d): height from the row count.
function M.window(off, width, rows) M.frame(off, width, rows * 5 + 2) end

-- cs:0cc2: text-area background (pattern ds:0x40BA) for one text line: 20 rows from two
-- rows above the offset, `bytes` wide.
function M.clear_line(off, bytes)
  local x, y = xy(off)
  -- 신4 screen style: the window's darkened picture stays; only what was written goes
  if require("uistyle").on() then add({ k = "clear", x = x, y = y - 2, w = bytes * 8, h = 20 }, true) return end
  add({ k = "pattern", x = x, y = y - 2, w = bytes * 8, h = 20,
        b = { r8(0x40ba), r8(0x40bb), r8(0x40bc), r8(0x40bd) } }, true)
end

-- A value of a window taken away for a new one (pattern ds:0x2C6E, the window's inside).
-- 신4 screen style: the window's darkened picture stays; only what was written goes.
function M.clear_cell(x, y, w, h)
  if require("uistyle").on() then add({ k = "clear", x = x, y = y, w = w, h = h }, true) return end
  M.pattern(x, y, w, h, r8(0x2c6e), r8(0x2c6f), r8(0x2c70), r8(0x2c71))
end

function M.fill(x, y, w, h, colour)
  add({ k = "rect", x = x, y = y, w = w, h = h, col = colour }, true)
end

function M.pattern(x, y, w, h, b0, b1, b2, b3)
  add({ k = "pattern", x = x, y = y, w = w, h = h, b = { b0, b1, b2, b3 } }, true)
end

-- An area left open for the picture under the game's (gfx.hole, lua/uistyle.lua).
function M.hole(x, y, w, h)
  add({ k = "hole", x = x, y = y, w = w, h = h }, true)
end

-- cs:99fc: 16x16 masked sprite tile; tile = global index (slot << 4 | k) of the system
-- sheet or { rid, k } for another sheet.
function M.tile(tile, off_or_x, y)
  local x
  if y then x = off_or_x else x, y = xy(off_or_x) end
  local rid, k
  if type(tile) == "table" then rid, k = tile[1], tile[2]
  else rid, k = M.SYSTEM_SHEET, tile - 0x3f0 end
  add({ k = "tile", x = x, y = y, w = 16, h = 16, rid = rid, n = k })
end

function M.image(rid, x, y, width, mode, sx, sy, sw, sh)
  add({ k = "image", x = x, y = y, w = sw or width, h = sh or 99, rid = rid, width = width,
        mode = mode, sx = sx, sy = sy, sw = sw, sh = sh }, true)
end

-- Selection cursor (cs:0bb2): a 2-pixel box around menu row `row` of a window at `off`,
-- `bytes` wide and 20 rows high from offset + 0x501. Colour 0xFD toggles plane 1 (drawn
-- over the window's 00 55 00 55 background that gives 2 / 8 stripes); 5 = solid colour 5
-- (the box left after a choice is decided).
local function box_rects(x, y, w)
  return { { x, y, w, 2 }, { x, y + 2, 2, 16 }, { x + w - 2, y + 2, 2, 16 }, { x, y + 18, w, 2 } }
end

local moved = {}                 -- 신4 화면 틀: menus given room (new4_room, below)

function M.cursor_box(off, row, bytes, solid, desc)
  local x, y = xy(off + row * 0x640 + 0x501)
  -- a menu that places its text itself (yes / no): the 신4 cursor (drawn 8 pixels in from
  -- the box, 16 narrower) over the text's own ends
  local a = desc and moved[desc]
  if a and a.off == off then
    return { k = "box", x = xy(off) + a.text_x - 8, y = y, w = a.text_w + 16, h = 20, solid = solid }
  end
  return { k = "box", x = x, y = y, w = bytes * 8, h = 20, solid = solid }
end

local function draw_box(c)
  local uistyle = require("uistyle")
  if uistyle.on() then uistyle.cursor(c.x + 8, c.y + 1, c.w - 16, 18) return end   -- 신4 cursor
  for _, r in ipairs(box_rects(c.x, c.y, c.w)) do
    if c.solid then gfx.rect(r[1], r[2], r[3], r[4], 5)
    else gfx.pattern(r[1], r[2], r[3], r[4], 0, 0xaa, 0, 0x55) end
  end
end

-- Leaves the decided-cursor box (colour 5) in the picture.
function M.mark(off, row, bytes, desc)
  add(M.cursor_box(off, row, bytes, true, desc))
end

-- ---------------------------------------------------------------------------------------
-- Text (cs:07da)

-- Two-byte codes of the Japanese version kept in the strings (Shift-JIS symbols); shown
-- with the KS symbol of the same shape.
local SJIS = {
  [0x8140] = false, [0x817e] = 0xa1bf, [0x8173] = 0xa1b6, [0x8174] = 0xa1b7,
  [0x8175] = 0xa1b8, [0x8176] = 0xa1b9, [0x8145] = 0xa1a4, [0x815b] = 0xa1aa,
}

M.colour = 7          -- int 65h ah=9 text colour: global, kept between strings
local last_code = 0   -- last glyph (Korean particle choice)

local function glyph(x, y, code)
  local w = code >= 0x100 and 16 or 8
  local shown = SJIS[code]
  if shown == false then last_code = code; return end     -- full-width blank
  shown = shown or code
  local s = shown >= 0x100 and string.char(shown >> 8, shown & 0xff) or string.char(shown)
  -- merge with the previous glyph of the same line and colour (a half-width glyph of a
  -- byte >= 0x81 stays alone: in a longer string it would be read as a lead byte)
  local alone = shown >= 0x81 and shown < 0x100
  local p = list[#list]
  if not alone and p and p.k == "text" and not p.alone and p.col == M.colour and p.y == y
      and p.x + p.w == x then
    p.s = p.s .. s
    p.w = p.w + w
  else
    add({ k = "text", x = x, y = y, w = w, h = 16, s = s, col = M.colour, alone = alone })
  end
  last_code = code
end

local function cstr(a)
  local t = {}
  while true do
    local b = r8(a)
    if b == 0 then break end
    t[#t + 1] = string.char(b)
    a = a + 1
  end
  return table.concat(t)
end
-- The string at a as shown (the language's text for the program's strings).
M.cstr = function(a) return ja.ds_string(a) end

-- Korean particle tables of '^' (ds:0x4064): first form after a final consonant.
local PARTICLES = {
  [0xc0ba] = { 0xc0ba, 0xb4c2 }, [0xb4c2] = { 0xc0ba, 0xb4c2 },
  [0xc0cc] = { 0xc0cc, 0xb0a1 }, [0xb0a1] = { 0xc0cc, 0xb0a1 },
  [0xc0bb] = { 0xc0bb, 0xb8a6 }, [0xb8a6] = { 0xc0bb, 0xb8a6 },
}

local FORMAT = "csdDlbBVxX%*IitMm&-.0123456789"

-- Decimal / hex text of the number conversions (cs:0b2a / 0b04): the last `width`
-- characters of a 10-character field padded with `pad`.
local function number_text(v, width, pad, hex, left)
  local digits = hex and string.format("%X", v) or tostring(v)
  local field = string.rep(pad, 10 - #digits) .. digits
  field = field:sub(-10)
  if left then
    local s = field:gsub("^ +", "")
    return s, true
  end
  return field:sub(-width), false
end

-- Draws the NUL-terminated string at ds address `a` with its arguments (the words after
-- the NUL) at VRAM offset `off`. Returns the offset after the last character.
local print_at

local function draw_plain(off, s)
  local x, y = xy(off)
  local i = 1
  while i <= #s do
    local b = s:byte(i)
    if b >= 0x81 and i < #s then
      glyph(x, y, b << 8 | s:byte(i + 1)); x = x + 16; i = i + 2
    else
      glyph(x, y, b); x = x + 8; i = i + 1
    end
  end
  return y * 80 + x // 8
end

print_at = function(off, a)
  -- The characters come from the language's text for the program's strings (lua/lang.lua),
  -- the arguments still from the words after the original string's NUL.
  local rd = r8
  do
    local s = cstr(a)
    local t = ja.ds_string(a)
    if ja.on() and ja.korean(t) then ja.note_missing(string.format("ds.%04x %s", a, t)) end
    if t ~= s then
      local base = a
      rd = function(i)
        local k = i - base
        if k < #t then return t:byte(k + 1) end
        return 0
      end
    end
  end
  local line = off
  local di = off
  local si = a
  local argp = a
  while r8(argp) ~= 0 do argp = argp + 1 end
  argp = argp + 1
  local half_only = false
  local base = 0
  local function next_arg()
    local v = r16(argp)
    argp = argp + 2
    return v
  end
  while true do
    local b = rd(si)
    si = si + 1
    if b == 0 then break end
    if b == 0x25 then
      local arg = next_arg()
      local width, pad, left = 0, " ", false
      while true do
        local ch = rd(si)
        si = si + 1
        local k = FORMAT:find(string.char(ch), 1, true)
        if k then
          k = k - 1
          if k >= 20 then
            -- width digits
            width = ch - 0x30
            while true do
              local d = rd(si)
              if d < 0x30 or d > 0x39 then break end
              width = (width * 10 + d - 0x30) & 0xff
              si = si + 1
            end
          elseif k == 10 then                                                 -- %%
            local x, y = xy(di)
            glyph(x, y, 0x25); di = di + 1
            break
          elseif k == 11 then arg = r16(arg)                                  -- *
          elseif k == 12 then arg = r16((base + arg) & 0xffff)                 -- I
          elseif k == 13 then arg = (arg + next_arg()) & 0xffff                -- i
          elseif k == 14 then arg = r16((next_arg() + 2 * (arg & 0xff)) & 0xffff)   -- t
          elseif k == 15 then arg = (arg * next_arg()) & 0xffff                -- M
          elseif k == 16 then arg = ((next_arg() & 0xff) * (arg & 0xff)) & 0xffff   -- m
          elseif k == 17 then -- '&': flag never read
          elseif k == 18 then left = true
          elseif k == 19 then pad = "0"
          elseif k == 0 then                                                  -- c
            local lo, hi = arg & 0xff, arg >> 8
            local x, y = xy(di)
            if lo >= 0x80 and not (lo >= 0xa0 and lo < 0xe0) then
              glyph(x, y, lo << 8 | hi); di = di + 2
            else
              glyph(x, y, lo); di = di + 1
            end
            break
          elseif k == 1 then                                                  -- s
            local start = di
            di = print_at(di, arg)
            if di < start + width then di = start + width end
            break
          elseif k == 2 or k == 3 or k == 4 or k == 8 or k == 9 then         -- d D l x X
            local v
            if k == 2 then v = arg & 0xff; if width == 0 then width = 3 end
            elseif k == 3 then v = arg; if width == 0 then width = 5 end
            elseif k == 4 then v = r16(arg) | r16(arg + 2) << 16; if width == 0 then width = 10 end
            elseif k == 8 then v = arg & 0xff; if width == 0 then width = 2 end
            else v = arg; if width == 0 then width = 4 end end
            local s, lft = number_text(v, width, pad, k >= 8, left and k ~= 8 and k ~= 9)
            local start = di
            di = draw_plain(di, s)
            if lft and di < start + width then di = start + width end
            break
          elseif k == 5 then base = arg & 0xff; break                         -- b
          elseif k == 6 then base = arg; break                                -- B
          elseif k == 7 then line = arg; di = arg; break                      -- V
          end
        end
      end
    elseif b < 0x20 then
      if b == 0x01 then
        local l = line
        repeat l = l + 0x640 until l >= di
        line = l
        di = l
      elseif b >= 0x10 then
        M.colour = b - 0x10
      end
    elseif b == 0x7c then
      half_only = true
    elseif half_only then
      local x, y = xy(di)
      glyph(x, y, b); di = di + 1
    elseif b == 0x5e then
      local n = rd(si)
      si = si + 1
      if n == 0x31 or n == 0x30 then
        -- particle mode switch (ds:0x40B8); nothing drawn
      elseif n >= 0x80 then
        local code = n << 8 | rd(si)
        local p = PARTICLES[code]
        if p then
          si = si + 1
          local has_final = font.final(last_code) ~= 0
          local x, y = xy(di)
          glyph(x, y, has_final and p[1] or p[2]); di = di + 2
        elseif code == 0xc0b8 or code == 0xb7ce then
          si = si + 1
          if code == 0xc0b8 and rd(si) == 0xb7 and rd(si + 1) == 0xce then si = si + 2 end
          local fin = font.final(last_code)
          local x, y = xy(di)
          if fin ~= 0 and fin ~= 8 then
            glyph(x, y, 0xc0b8); glyph(x + 16, y, 0xb7ce); di = di + 4
          else
            glyph(x, y, 0xb7ce); di = di + 2
          end
        else
          si = si - 1
        end
      else
        si = si - 1
      end
    elseif b >= 0x81 then
      local code = b << 8 | rd(si)
      si = si + 1
      local x, y = xy(di)
      glyph(x, y, code)
      di = di + 2
    else
      local x, y = xy(di)
      glyph(x, y, b)
      di = di + 1
    end
  end
  return di
end

M.print = print_at

-- Prints a Lua string (bytes, no arguments) through a scratch buffer in ds. The bytes it
-- covers are put back after: a string longer than the 0x100 bytes to the end of ds runs
-- on at ds:0 (camera, scene number, the player's object), which must keep its values.
local SCRATCH = 0xff00
function M.print_string(off, s)
  s = s .. "\0\0\0"
  local saved = mem.read(SCRATCH, #s)
  mem.write(SCRATCH, s)
  local di = print_at(off, SCRATCH)
  mem.write(SCRATCH, saved)
  return di
end

-- ---------------------------------------------------------------------------------------
-- Replay

function M.draw(extra)
  local uistyle_mod = require("uistyle")
  local styled_text = uistyle_mod.on()
  for _, c in ipairs(list) do
    local k = c.k
    if k == "frame" then draw_frame(c)
    elseif k == "text" then
      if styled_text then gfx.text(c.x, c.y, c.s, c.col, uistyle_mod.text_pattern(c.col))   -- 신4 colours
      else gfx.text(c.x, c.y, c.s, c.col) end
    elseif k == "pattern" then gfx.pattern(c.x, c.y, c.w, c.h, c.b[1], c.b[2], c.b[3], c.b[4])
    elseif k == "rect" then gfx.rect(c.x, c.y, c.w, c.h, c.col)
    elseif k == "hole" then gfx.hole(c.x, c.y, c.w, c.h)
    elseif k == "tile" then gfx.tile(c.rid, c.n, c.x, c.y)
    elseif k == "image" then
      if c.sx then gfx.image(c.rid, c.x, c.y, c.width, c.mode, c.sx, c.sy, c.sw, c.sh)
      else gfx.image(c.rid, c.x, c.y, c.width, c.mode) end
    elseif k == "box" then draw_box(c)
    elseif k == "fn" then c.f()
    end
  end
  if extra then draw_box(extra) end
end

-- ---------------------------------------------------------------------------------------
-- Input (cs:039a): newly pressed keys at once; a held key repeats after 20 timer ticks,
-- then every 8 (one frame = 5 ticks).

local prev = 0
local repeat_ticks = 0

local function raw_keys()
  return G.keys.bits() & 0x6f
end

-- The repeat delay ([0x1BE4], counted down by the 120 Hz timer) is real time: with the
-- game sped up (F12, Tab) a frame is shorter, so a normal key press would otherwise
-- already repeat and move the cursor twice.
-- Remaster: with no key down a notch of the mouse wheel is a press of up / down (not
-- with no_wheel: the waits for any key, which the wheel should not end).
function M.key(no_wheel)
  local cur = raw_keys()
  local ch = prev
  prev = cur
  if repeat_ticks > 0 then repeat_ticks = repeat_ticks - engine.tick_length() / (engine.speed and engine.speed() or 1) end
  if cur == 0 then
    repeat_ticks = 20
    local w = no_wheel and 0 or G.keys.take_wheel()
    return w < 0 and 1 or w > 0 and 2 or 0
  end
  local new = (ch ~ cur) & cur
  if new ~= 0 then repeat_ticks = 20; return new end
  if repeat_ticks <= 0 then repeat_ticks = 8; return cur end
  return 0
end

-- cs:03d5: waits until no key is down.
function M.wait_release()
  while raw_keys() & 0x0f ~= 0 or G.keys.cancel_held() do G.wait_frame() end
  prev = 0
end

-- ---------------------------------------------------------------------------------------
-- Menus (descriptor in ds, cs:010c / 0121):
--   +0 VRAM offset   +2 width (bytes)   +3 rows   +4 last scroll position   +5 key mask
--   +6 draw   +8 key handler   +0A cursor moved   +0C idle   +0E after drawing
--   (code addresses of the original; looked up in M.code)   +10 scroll   +11 cursor
--   +12 bit 0: no frame   +13 text (format string, arguments after its NUL).

M.code = {}            -- cs address -> Lua function(desc, ...)
local noop = function() end
M.code[0x0fd9] = noop  -- copy of the window between the two VRAM pages
M.code[0x00e1] = noop

local function call(desc, field, ...)
  local a = r16(desc + field)
  if a == 0 then return nil end
  local f = M.code[a]
  if not f then
    G.log_once(string.format("menu code cs:%04x not ported", a))
    return nil
  end
  return f(desc, ...)
end
M.call = call

-- Japanese text (lua/ja.lua) can be longer than the Korean the window was made for: the
-- rows are printed once to measure them, and the window is widened (and moved left if it
-- would leave the screen) before it is drawn.
-- Left and right pixel ends of the text of `desc` (its rows printed and taken back), or
-- nil when it prints nothing.
local function text_extent(desc)
  local off = r16(desc)
  local n, colour, last = #list, M.colour, last_code
  print_at(off + 0x5a2, desc + 0x13)
  M.colour, last_code = colour, last
  local left, right
  for i = n + 1, #list do
    local c = list[i]
    if c.k == "text" then
      left = math.min(left or c.x, c.x)
      right = math.max(right or 0, c.x + c.w)
    end
    list[i] = nil
  end
  return left, right
end

-- Bytes of window width the text of `desc` needs: from the text's start (2 bytes in) to its
-- right end, plus two.
local function text_need(desc)
  local _, right = text_extent(desc)
  local x0 = xy(r16(desc) + 0x5a2)
  return ((right or x0) - x0) // 8 + 2
end

local function fit_width(desc)
  local off = r16(desc)
  local need = text_need(desc)
  if need > r8(desc + 2) then
    w8(desc + 2, math.min(need, 76))
    local x = off % 80
    local over = x + r8(desc + 2) + 2 - 80
    if over > 0 then w16(desc, off - math.min(over, x)) end
  end
end

-- 신4 화면 틀: its window border (uistyle.window) is 16 pixels thick, so a menu whose text
-- comes nearer than that to its frame gets a larger frame. The yes / no window ds:0x1FA8
-- places its text itself (%*iV, one byte in) and 아니오 fills it to the right border. Room
-- on the right: the text is drawn that many bytes further left, the frame's right edge kept
-- (the window beside it); room on the left: the frame is drawn that many bytes further left
-- again. Returns those bytes (left, right). The descriptor's place is not kept moved: some
-- callers put back the place they found, and the window would go further left every time.
-- moved[desc]: the place and the text's ends from it, for the cursor.
local function new4_room(desc)
  local off = r16(desc)
  local tl, tr = text_extent(desc)
  if not tl then return 0, 0 end
  local fx = xy(off)
  local fr = fx + (r8(desc + 2) + 2) * 8
  local r = math.max(0, -((fr - tr - 16) // 8))     -- bytes short on the right, rounded up
  local l = math.max(0, -((tl - fx - 16) // 8))      -- and on the left
  r = math.min(r, off % 80)
  l = math.min(l, off % 80 - r)
  if l == 0 and r == 0 then return 0, 0 end
  moved[desc] = { off = off, text_x = tl - fx - r * 8, text_w = tr - tl }
  return l, r
end

-- cs:02e4
function M.draw_menu(desc)
  moved[desc] = nil                      -- also one left from before the screen style was changed
  if ja.on() and r16(desc + 6) == 0 then fit_width(desc) end
  local l, r = 0, 0
  if r16(desc + 6) == 0 and r8(desc + 0x12) & 1 == 0 and require("uistyle").on() then
    l, r = new4_room(desc)
  end
  local off = r16(desc) - r
  if r8(desc + 0x12) & 1 == 0 then M.window(off - l, r8(desc + 2) + l + r, r8(desc + 3)) end
  local text_off = off + 0x5a2
  if r16(desc + 6) == 0 then
    w16(desc, off)                       -- the yes / no text reads its place from here (%*iV)
    print_at(text_off, desc + 0x13)
    w16(desc, off + r)
  else call(desc, 6, text_off) end
  M.scroll_marks(desc)
end

-- Remaster addition (not in the original): small triangles on the window's right border,
-- at the first row when rows are hidden above and at the last row when rows are hidden
-- below (scroll +10 between 0 and the last position +4).
M.show_scroll_marks = true
function M.scroll_marks(desc)
  local maxs = r8(desc + 4)
  if not M.show_scroll_marks or maxs == 0 or r8(desc + 0x12) & 1 ~= 0 then return end
  local x, y = xy(r16(desc))
  -- a filled triangle 15 x 8 (white, colour 7) with a black outline (colour 15) on the
  -- top / bottom border over the last text columns; the frame is rows * 20 + 32 high
  local cx = x + r8(desc + 2) * 8
  local scroll, rows = r8(desc + 0x10), r8(desc + 3)
  local function tri(top, up)
    for i = -1, 8 do                                   -- outline: one pixel larger
      local w = up and i + 1 or 8 - i
      if w >= 0 then add({ k = "rect", x = cx - w, y = top + i, w = 2 * w + 1, h = 1, col = 15 }) end
    end
    for i = 0, 7 do
      local w = up and i or 7 - i
      add({ k = "rect", x = cx - w, y = top + i, w = 2 * w + 1, h = 1, col = 7 })
    end
  end
  if scroll > 0 then tri(y + 3, true) end
  if scroll < maxs then tri(y + rows * 20 + 21, false) end
end

-- cs:031d: a window whose text starts at +4.
function M.draw_info(desc, width)          -- width: instead of the descriptor's
  local off = r16(desc)
  M.window(off, width or r8(desc + 2), r8(desc + 3))
  print_at(off + 0x5a2, desc + 4)
end

-- cs:02bf
local function clamp(desc)
  local maxs = r8(desc + 4)
  if r8(desc + 0x10) > maxs then
    local over = r8(desc + 0x10) + r8(desc + 0x11) - maxs
    w8(desc + 0x10, maxs)
    if over > 0 then w8(desc + 0x11, over & 0xff) end
  end
  local rows = r8(desc + 3)
  if r8(desc + 0x11) >= rows then w8(desc + 0x11, rows - 1) end
end

local function redraw(desc)
  M.draw_menu(desc)
  call(desc, 0xa)
end

M.active_cursor = nil

-- Menus drawn by their own picture (신4 화면 틀의 필드 메인 메뉴, uistyle.lua): no cursor box,
-- the picture shows the row at desc + 0x11 itself.
M.styled = {}

-- Remaster option menu_wrap (ini / --menu-wrap, default 1): Up on the first entry goes to
-- the last (a scrolled list to its end), Down on the last to the first. 0 = the original,
-- where the cursor stops at the ends.
M.menu_wrap = (engine.arg("menu-wrap") or "1") ~= "0"

-- Remaster: PageUp / PageDown in a menu with up / down (mask bits 01 / 02) turn a scrolled
-- list a window of rows at a time with the cursor on its row; where there is nothing more
-- to turn (or the menu has no scroll) they put the cursor on the first / last row. Fixed
-- keys (keys.lua NAMES): the coordinate entry and the message log read them in loops of
-- their own. Returns -1, 1 or nil.
function M.page_key(desc, al)
  if al ~= 0 or r8(desc + 5) & 3 == 0 or r8(desc + 3) == 0 then return nil end
  if G.keys.pressed_key("pgup") then return -1 end
  if G.keys.pressed_key("pgdn") then return 1 end
  return nil
end

-- cs:0121: returns (index, cancelled). index = cursor + scroll.
function M.loop(desc)
  while G.keys.cancel_held() do G.wait_frame() end
  repeat_ticks = 20
  prev = raw_keys()
  local visible = false
  local blink = 0
  local function show(on)
    visible = on
    M.active_cursor = on and not M.styled[desc] and M.cursor_box(r16(desc), r8(desc + 0x11), r8(desc + 2), false, desc) or nil
  end
  show(true)
  blink = 4
  local auto, waited = tonumber(engine.arg("auto-advance") or ""), 0
  while true do
    G.wait_frame()
    waited = waited + 1
    if auto and waited >= auto then
      M.active_cursor = nil
      return r8(desc + 0x11) + r8(desc + 0x10), false
    end
    local al = M.key()
    local page = M.page_key(desc, al)
    if page then
      local rows, maxs = r8(desc + 3), r8(desc + 4)
      local cur, scroll = r8(desc + 0x11), r8(desc + 0x10)
      local new_scroll, new_cur = scroll, cur
      if page < 0 then
        if scroll > 0 then new_scroll = math.max(scroll - rows, 0) else new_cur = 0 end
      else
        if scroll < maxs then new_scroll = math.min(scroll + rows, maxs) else new_cur = rows - 1 end
      end
      if new_scroll ~= scroll or new_cur ~= cur then
        require("sound").effect(2)
        w8(desc + 0x10, new_scroll)
        w8(desc + 0x11, new_cur)
        if new_scroll ~= scroll then
          redraw(desc)
          call(desc, 0xe)
        else
          call(desc, 0xa)
        end
        show(true); blink = 4
      end
    elseif al == 0 then
      call(desc, 0xc)
      blink = blink - 1
      if blink <= 0 then show(not visible); blink = 4 end
    else
      local mask = r8(desc + 5)
      local ah = al & mask
      local handled = true
      if ah == 0 or ah ~= al then
        if r16(desc + 8) ~= 0 then
          local redraw_all, key = call(desc, 8, al)
          if redraw_all then
            redraw(desc)
            call(desc, 0xe)
            show(true); blink = 4
            handled = false
          elseif key and key ~= 0 then
            ah = key
          else
            handled = false
          end
        elseif ah == 0 then
          handled = false
        end
      end
      if handled then
        local cur, scroll = r8(desc + 0x11), r8(desc + 0x10)
        if ah & 0x20 ~= 0 then
          M.active_cursor = nil
          if not M.styled[desc] then M.mark(r16(desc), cur, r8(desc + 2), desc) end
          require("sound").effect(3)          -- cs:027e
          return cur + scroll, false
        elseif ah & 0x40 ~= 0 then
          M.active_cursor = nil
          require("sound").effect(4)          -- cs:029a
          return cur + scroll, true
        end
        require("sound").effect(2)            -- cs:01bb: any other key, moved or not
        local rows, maxs = r8(desc + 3), r8(desc + 4)
        local new_scroll = scroll
        local new_cur = cur
        if ah & 1 ~= 0 then
          if cur > 0 then new_cur = cur - 1
          elseif maxs ~= 0 and scroll > 0 then new_scroll = scroll - 1
          elseif M.menu_wrap then new_cur, new_scroll = rows - 1, maxs end
        elseif ah & 2 ~= 0 then
          if cur + 1 < rows then new_cur = cur + 1
          elseif maxs ~= 0 and scroll + 1 <= maxs then new_scroll = scroll + 1
          elseif M.menu_wrap then new_cur, new_scroll = 0, 0 end
        elseif maxs ~= 0 and ah & 4 ~= 0 then
          new_scroll = scroll >= rows and scroll - rows or 0
        elseif maxs ~= 0 and ah & 8 ~= 0 then
          new_scroll = math.min(scroll + rows, maxs)
        end
        if new_scroll ~= scroll then
          w8(desc + 0x10, new_scroll)
          w8(desc + 0x11, new_cur)
          redraw(desc)
          call(desc, 0xe)
          show(true); blink = 4
        elseif new_cur ~= cur then
          w8(desc + 0x11, new_cur)
          show(true); blink = 4
          call(desc, 0xa)
        end
      end
    end
  end
end

-- cs:010c: draw, then loop.
function M.run(desc)
  clamp(desc)
  M.draw_menu(desc)
  call(desc, 0xa)
  call(desc, 0xe)
  return M.loop(desc)
end

return M
