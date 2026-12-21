-- Ending shown after the last scene: the program DATA_I #0 (ds = cs + cs:[2056]), which the
-- driver loads over the engine from A#0:19ff / G#128:2119 (lua/native.lua). The field
-- screen fades out, the picture of the land (DATA_I #1 over #2, 640x400) fades in, the
-- epilogue (seven pages of text dissolved in and out over it) while its colours turn from
-- day (DATA_I #3) to dusk (#4), the staff credits scrolling up to music track 54 at night
-- (#5), then "Fin" (DATA_I #11) and the copyright line (#12) at dawn (#6). A key ends it
-- (cs:017e) with a fade to black; the original then exits to DOS, here the start menu
-- follows (lua/main.lua). The original cannot be skipped; here, as in the opening
-- (lua/opening.lua), Esc or Enter held until the ring is full goes from the picture, the
-- epilogue or the credits to that fade. Texts, palettes, mask and page tables are read from the program
-- and the records at run time, so a mod's changed record shows.
--
-- The program draws on two pages of the planar screen and flips them; every effect leaves
-- both pages alike before the next one starts, so one page is kept here: the picture, and
-- over it the cells (8 pixels, VRAM offset at 80 a row) whose pixels differ from it, as a
-- pixel mask and four plane bytes in one integer (plane p in bits 8p..8p+7, bit 7 of a
-- byte = left pixel).
--
-- One game tick is one 120 Hz timer tick while the ending runs (the program's own timer
-- handler, cs:07a0).

local keys = require("keys")
local sound = require("sound")
local K = require("lang").K

local M = {}

M.SEEN_MARK = "ending:epilogue"   -- seen.lua key of the epilogue, once it is shown
M.TEXT = 0x2c8                    -- ds: the epilogue text (cs:12ff)

local PROGRAM = "DATA_I#0"
local ROW = 80                    -- cells a row
local BEAT = 0x1dc                -- int 61h ah=0Ah units of one beat (cs:081d)
local MUSIC = 0x8007              -- cs:158a
local TEXT_AT = 0x258c            -- cs:12c4: epilogue text, row 120, cell 12
local TEXT_CELLS = 0x1c           -- cs:130f: two-byte cells a line of the epilogue
local PAGES = 7                   -- cs:1272
local PAGE_LINES = 5              -- cs:12ef: 0x1180 bytes of the text buffer a page
local LINE_GAP = 0x500            -- cs:1479: 16 rows after the 16 of a line
local CREDIT_CELLS = 0x12         -- cs:1543
local CREDIT_AT = 0x7d15          -- cs:15a8: row 400, cell 21
local CREDIT_LINES = 0xe          -- cs:15ae: lines drawn at a time
local CREDIT_PITCH = 15 * ROW + 0x4dc + 2 * CREDIT_CELLS   -- cs:185e: 31 rows a line
local FIRST_STEPS, STEPS = 0x1b0, 0x1f                       -- cs:15a5, 15f7
local FIN_AT, COPY_AT = 0x2599, 0x57b9                      -- cs:1a02, 1a27
local FIN_W, FIN_H, COPY_W, COPY_H = 0x1c, 0x78, 0x16, 0x20 -- cs:19fc, 1a21
local SHOWN_TICKS = 0x12c         -- cs:135d: the picture before the text starts
local STEP_TICKS = 4              -- ticks of one dissolve or scroll step (cs:12b4, 15c1)

local prog, DS
local function b8(a) return prog:byte(DS + a + 1) end
local function b16(a) return b8(a) | b8(a + 1) << 8 end

-- One byte on all four planes.
local function all(b) return b * 0x01010101 end

-- ---------------------------------------------------------------------------------------
-- The page

local G
local picture                     -- the land drawn under the cells
local mask, planes                -- VRAM offset -> pixels that differ / their plane bytes
local list                        -- the cells for M.draw, rebuilt after a change

local function clear_cells() mask, planes, list = {}, {}, nil end

-- cs:1421 (write mode 2, colour 15): the pixels of bits set to colour 15.
local function put_white(o, bits)
  if bits == 0 or o < 0 or o >= 400 * ROW then return end
  mask[o] = (mask[o] or 0) | bits
  planes[o] = (planes[o] or 0) | all(bits)
end

-- cs:14f4 / 1607: the picture's pixels of bits back.
local function put_back(o, bits)
  local m = mask[o]
  if not m then return end
  m = m & ~bits
  if m == 0 then mask[o], planes[o] = nil, nil
  else mask[o], planes[o] = m, planes[o] & ~all(bits) end
end

-- cs:0d3d: the pixels of bits from the cell v of another picture.
local function put_cell(o, v, bits)
  if bits == 0 then return end
  mask[o] = (mask[o] or 0) | bits
  planes[o] = (planes[o] or 0) & ~all(bits) | v & all(bits)
end

local function build_list()
  list = {}
  for o, m in pairs(mask) do
    local v = planes[o]
    list[#list + 1] = { o % ROW * 8, o // ROW, v & 0xff, v >> 8 & 0xff, v >> 16 & 0xff, v >> 24, m }
  end
end

-- ---------------------------------------------------------------------------------------
-- Palette: banks of 16 x (b, r, g), 4 bits each (int 65h ah=7)

local banks                       -- 1..4 = DATA_I #3..#6
local cur, level                  -- the colours set last and their brightness 0..0xFF
local bank

local function set_colours()
  local function dac(v)
    v = ((v & 15) + 1) * level >> 8
    if v == 0 then return 0 end
    v = v * 4 + 3
    return v << 2 | v >> 4
  end
  for i = 0, 15 do
    scene.set_rgb(i, dac(cur[3 * i + 2]), dac(cur[3 * i + 3]), dac(cur[3 * i + 1]))
  end
end

-- Palette script at ds:a (cs:060e, stepped by the timer at cs:061d): entries of delay word,
-- speed byte, bank byte up to FFFF; each crosses from the bank before to its own.
local script

local function script_entry(a)
  script = { at = a + 4, from = banks[bank], to = banks[b8(a + 3)], delay = b16(a), speed = b8(a + 2), t = 0 }
  bank = b8(a + 3)
end

local function script_tick()
  if script.delay > 0 then script.delay = script.delay - 1 return end
  script.t = script.t + script.speed
  level = 0xff
  if script.t > 0xff then                                    -- cs:117f
    cur = script.to
    set_colours()
    if b16(script.at) == 0xffff then script = nil else script_entry(script.at) end
    return
  end
  cur = {}                                                   -- cs:1142
  for i = 1, 48 do cur[i] = (script.from[i] * (0xff - script.t) + script.to[i] * script.t) // 0xff end
  set_colours()
end

-- ---------------------------------------------------------------------------------------
-- Time

local countdown = 0               -- int 61h ah=0Ah / 0Bh, 8 units a tick
local timer = 0                   -- ds:0x28, counted down by the timer handler

-- Black bands closing in from the top and the bottom before "Fin" (cs:1a50, timer hook
-- cs:1b00). The PC-98 original drew them on the text layer: five rows of user-defined
-- characters at the top (rows 0..4, 0x7653, 0x7655, ...) and at the bottom (rows 24..20,
-- 0x7654, 0x7656, ...), each pair's pattern redefined every other tick with one pixel row
-- more (16 patterns of 64 bytes built at cs:1a74), the top one filling downwards, the
-- bottom one upwards. The DOS release keeps the setup and the hook, but its text-layer
-- writes (cs:2054) are a bare ret and the hook only reads the pattern, so nothing shows.
local BAND_ROWS = 5 * 16          -- cs:1aa0: five text rows of 16 pixels
local bands = 0                   -- pixel rows of each band shown
local bands_on = false            -- ds:0x1032 not 0
local bands_odd = false           -- ds:0xb48, toggled each tick

-- Hold to skip, as in the opening (lua/opening.lua): its ring pictures and times.
local SKIP = {}
local HOLD_TICKS = 120            -- key held this long (timer ticks at normal speed) = full ring
local HINT_TICKS = 240            -- the line stays this long after the key is let go
local RING_FRAMES = 32            -- data/opening/hold_00.png (empty) .. hold_32.png (full)
local skippable = false
local hint = { left = 0, held = 0, holding = false }

local function skip_tick()
  local dt = 1 / engine.speed()
  -- only a press made during the ending counts, not a key still down from the last scene
  if keys.confirm() or keys.cancel() then hint.holding = true
  elseif not (keys.confirm_held() or keys.cancel_held()) then hint.holding = false end
  if hint.holding then
    hint.left = HINT_TICKS
    hint.held = hint.held + dt
    if hint.held >= HOLD_TICKS then error(SKIP, 0) end
  else
    hint.left = math.max(hint.left - dt, 0)
    hint.held = math.max(hint.held - 4 * dt, 0)
  end
end

local function draw_hint()
  if hint.left <= 0 then return end
  local ring = hint.held * RING_FRAMES // HOLD_TICKS
  gfx.overlay(string.format("%sdata/opening/hold_%02d.png", engine.exe_dir(), math.floor(ring)), 251, 359, 18, 18)
  gfx.overlay_text(275, 359, K("길게 눌러 스킵"))
end

local function tick()
  G.wait_frame()
  if skippable then skip_tick() end
  if script then script_tick() end
  countdown = math.max(countdown - 8, 0)
  timer = math.max(timer - 1, 0)
  if bands_on then                                           -- cs:1b00
    bands_odd = not bands_odd
    if not bands_odd then
      bands = bands + 1
      if bands >= BAND_ROWS then bands_on = false end
    end
  end
end
local function wait(n) for _ = 1, n do tick() end end
local function beats(n) countdown = n * BEAT end              -- cs:081d
local function wait_beats() while countdown > 0 do tick() end end   -- cs:0833

-- cs:11b5 / 118b: brightness up or down by ds:0x291 a tick.
local function fade(step)
  while true do
    local l = level + step
    level = math.max(0, math.min(l, 0xff))
    set_colours()
    if l ~= level then return end
    tick()
  end
end

-- cs:118b on the screen the engine left (bank 0, the colours it had set): the whole
-- picture there, true-colour graphics included, darkened the same way.
local function fade_field(step)
  local l = 0xff
  while true do
    l = l - step
    if l < 0 then view.brightness(0) return end
    view.brightness((l * 16 + 127) // 255)
    tick()
  end
end

-- cs:017e: until the keys are let go, then until one goes down.
local function wait_key()
  while keys.bits() ~= 0 do tick() end
  while keys.bits() == 0 do tick() end
end

-- ---------------------------------------------------------------------------------------
-- Text (cs:1daf): lines of two-byte characters and half-width spaces, a zero word ends a
-- line, FFFF the text; each line 16 rows of `cells` * 2 bytes, written one after the
-- other into a buffer as the program writes it. Returns the buffer (offset -> byte, zeros
-- left out) and the number of lines.

local function render_text(a, cells)
  local w = 2 * cells
  local buf, di, n = {}, 0, 0
  local half = false                                         -- ds:0x1040, kept across lines
  local function put(o, v) buf[o] = v ~= 0 and v or nil end
  repeat
    local left = cells
    while true do
      local hi, lo = b8(a), b8(a + 1)
      if hi == 0x20 then                                     -- cs:1e4c: 2 bytes cleared, 1 on
        for r = 0, 15 do put(di + r * w, 0); put(di + r * w + 1, 0) end
        a, di, half = a + 1, di + 1, not half
        if not half then
          left = left - 1
          if left == 0 then di = di + 15 * w + 1 break end   -- cs:1e9f
        end
      elseif hi == 0 and lo == 0 then                        -- cs:1ea5: the rest cleared
        for r = 0, 15 do
          for k = 0, 2 * left - 1 do put(di + r * w + k, 0) end
        end
        di = di + 15 * w + 2 * left
        break
      else
        local g = font.glyph(hi << 8 | lo)
        for r = 0, 15 do
          put(di + r * w, g:byte(2 * r + 1))
          put(di + r * w + 1, g:byte(2 * r + 2))
        end
        a, di, left = a + 2, di + 2, left - 1
        if left == 0 then di = di + 15 * w break end         -- cs:1e47
      end
    end
    n = n + 1
    a = a + 2                                                -- cs:1f4d
  until b16(a) == 0xffff
  return buf, n
end

-- The text `name` in the language shown (lua/lang.lua) in the program's format, else the
-- program's own at `a`.
local function lang_text(name, a, cells)
  local t = require("lang").blob(name)
  if not t then return render_text(a, cells) end
  local saved = prog
  prog = string.rep("\0", DS) .. t
  local buf, n = render_text(0, cells)
  prog = saved
  return buf, n
end

-- Lines added to the credits when shown in Korean (data/ending/credits_ko.txt): [front]
-- after the heading and its blank line, [back] before the last four lines (the two year
-- lines and two blank ones), [years] after the year lines. Characters the game font lacks
-- (Hanja, kana) come from data/ending/credit_glyphs.bin (tools/make_credit_glyphs.py):
-- u16 code, 16 rows of u16, a byte count and the character in UTF-8. With the added lines
-- the credits scroll a row every ADDED_STEP_TICKS ticks instead of STEP_TICKS.
local CREDITS_TAIL = 4
local ADDED_STEP_TICKS = 2

local function credit_glyphs()
  local s = engine.read_file(engine.exe_dir() .. "data/ending/credit_glyphs.bin")
  local code_of, add, at = {}, {}, 1
  while s and at <= #s do
    local n = s:byte(at + 34)
    code_of[s:sub(at + 35, at + 34 + n)] = s:byte(at) << 8 | s:byte(at + 1)
    add[#add + 1] = s:sub(at, at + 33)
    at = at + 35 + n
  end
  font.add_glyphs(table.concat(add))
  return code_of
end

-- A line of the text in the program's format (half-width spaces, two-byte characters).
local function encode_line(line, code_of)
  local out = {}
  for _, c in utf8.codes(line) do
    local ch = utf8.char(c)
    local code = code_of[ch]
    if code then out[#out + 1] = string.pack(">I2", code)
    elseif ch == " " then out[#out + 1] = " "
    else out[#out + 1] = engine.cp949(ch) end
  end
  return table.concat(out)
end

-- The credits buffer, its line count and the ticks of a scroll step: in another language
-- its lines, in Korean the Korean lines with the added ones.
local function credits_text(a, cells)
  local lang = require("lang")
  local text = not lang.on() and engine.read_file(engine.exe_dir() .. "data/ending/credits_ko.txt")
  local lines = lang.story_lines("credits")
  if not text or not lines then
    local buf, n = lang_text("credits", a, cells)
    return buf, n, STEP_TICKS
  end
  local code_of = credit_glyphs()
  local part, add = nil, { front = {}, back = {}, years = {} }
  text = text:gsub("\r", "")
  if text:sub(-1) ~= "\n" then text = text .. "\n" end
  for line in text:gmatch("(.-)\n") do
    local name = line:match("^%[(%a+)%]$")
    if name then part = add[name]
    elseif part and line:sub(1, 1) ~= "#" then part[#part + 1] = encode_line(line, code_of) end
  end
  local out = {}
  local function put(l) out[#out + 1] = l .. "\0\0" end
  for i, l in ipairs(lines) do
    if i == #lines - CREDITS_TAIL + 1 then for _, x in ipairs(add.back) do put(x) end end
    put(l)
    if i == 2 then for _, x in ipairs(add.front) do put(x) end end
    if i == #lines - 2 then for _, x in ipairs(add.years) do put(x) end end
  end
  local saved = prog
  prog = string.rep("\0", DS) .. table.concat(out) .. "\xff\xff"
  local buf, n = render_text(0, cells)
  prog = saved
  return buf, n, ADDED_STEP_TICKS
end

-- ---------------------------------------------------------------------------------------
-- The parts

local function mask_byte(step, k) return b8(0x50 + 4 * step + (k & 3)) end

-- cs:135d: both pages cleared, the land drawn on them, faded in with bank 1; it stays
-- SHOWN_TICKS from the start.
local function picture_part()
  timer = SHOWN_TICKS
  clear_cells()
  picture = true
  bank, cur = 1, banks[1]
  fade(b8(0x291))
  while timer > 0 do tick() end
end

-- cs:13da: `lines` lines of the text from byte `src` of the buffer dissolved in, in colour 15.
local function text_in(buf, src, lines)
  local w = 2 * TEXT_CELLS
  for step = 0, 15 do
    local o, s = TEXT_AT, src
    for _ = 1, lines do
      for r = 0, 15 do
        local m = mask_byte(step, 16 - r)
        for c = 0, w - 1 do
          local v = buf[s + c]
          if v then put_white(o + c, v & m) end
        end
        o, s = o + ROW, s + w
      end
      o = o + LINE_GAP
    end
    list = nil
    wait(STEP_TICKS)
  end
end

-- cs:148f: the page's text rows (18 of each line) dissolved back to the picture.
local function text_out()
  local w = 2 * TEXT_CELLS
  for step = 0, 15 do
    local o = TEXT_AT
    for _ = 1, PAGE_LINES do
      for r = 0, 17 do
        local m = mask_byte(step, 18 - r)
        for c = 0, w - 1 do put_back(o + c, m) end
        o = o + ROW
      end
      o = o + 0x460                                          -- cs:1532
    end
    list = nil
    wait(STEP_TICKS)
  end
end

-- cs:1272: the colours turn to dusk; seven pages, each with the beats and line count of
-- its entry in the table ds:0x2A0.
local function epilogue_part()
  local buf = lang_text("ending", 0x2c8, TEXT_CELLS)           -- cs:12ff
  if G.seen then G.seen.mark(M.SEEN_MARK) end                -- for the glossary (glossary.lua)
  beats(1)
  wait_beats()
  script_entry(0x2c2)
  beats(10)
  wait_beats()
  local entry = 0x2a0 + b16(0x2c0)
  for p = 0, PAGES - 1 do
    beats(b16(entry + 4 * p))
    text_in(buf, p * PAGE_LINES * 16 * 2 * TEXT_CELLS, b16(entry + 4 * p + 2))
    wait_beats()
    beats(4)
    text_out()
    wait_beats()
  end
end

-- cs:185e: `count` lines from byte `src` of the buffer in colour 15, the first at VRAM
-- offset `at` (16 bits: rows above the screen wrap past its end and are left out, as rows
-- below it).
local function credit_lines(buf, src, at, count)
  local w = 2 * CREDIT_CELLS
  clear_cells()
  for l = 0, count - 1 do
    for r = 0, 15 do
      local o = (at + l * CREDIT_PITCH + r * ROW) & 0xffff
      if o < 400 * ROW then
        local s = src + (l * 16 + r) * w
        for c = 0, w - 1 do
          local v = buf[s + c]
          if v then put_white(o + c, v) end
        end
      end
    end
  end
  list = nil
end

-- cs:153c: night; the music changes to track 54 and the credits scroll up a row a step.
local function credits_part()
  local buf, left, step_ticks = credits_text(0x776, CREDIT_CELLS)
  beats(5)
  sound.stop()
  script_entry(0x770)
  sound.stop()
  sound.select(MUSIC)
  wait_beats()
  beats(2)
  sound.play()
  wait_beats()
  local src, at, steps, count = 0, CREDIT_AT, FIRST_STEPS, CREDIT_LINES
  while true do
    for _ = 1, steps do
      if left <= CREDIT_LINES then count = left end
      credit_lines(buf, src, at, count)
      wait(step_ticks)
      at = (at - ROW) & 0xffff
    end
    -- the first line has left the screen: the next one is the first, a row higher
    src, steps, at = src + 16 * 2 * CREDIT_CELLS, STEPS, 0xffc5   -- cs:15f1: row -1, cell 21
    left = left - 1
    if left == 0 then break end
  end
end

-- Cells of a picture stored as four planes one after the other.
local function cells(data, n)
  local t = {}
  for i = 1, n do
    t[i] = data:byte(i) | data:byte(i + n) << 8 | data:byte(i + 2 * n) << 16 | data:byte(i + 3 * n) << 24
  end
  return t
end

-- cs:0cd0: a picture of w cells x h rows dissolved in at VRAM offset at.
local function dissolve_in(pic, at, w, h)
  for step = 0, 15 do
    for r = 0, h - 1 do
      local m = mask_byte(step, h - r)
      for c = 0, w - 1 do put_cell(at + r * ROW + c, pic[r * w + c + 1], m) end
    end
    list = nil
    wait(STEP_TICKS)
  end
end

-- cs:1972: dawn; "Fin", then the copyright line, then a key.
local function fin_part()
  local fin = cells(res.streams("DATA_I#11"), FIN_W * FIN_H)
  local copyright = cells(res.streams("DATA_I#12"), COPY_W * COPY_H)
  script_entry(0xb42)
  beats(5)
  wait_beats()
  beats(1)
  wait_beats()
  beats(5)
  bands, bands_on, bands_odd = 0, true, false                -- cs:19dc
  wait_beats()
  beats(5)
  dissolve_in(fin, FIN_AT, FIN_W, FIN_H)
  wait_beats()
  beats(3)
  dissolve_in(copyright, COPY_AT, COPY_W, COPY_H)
  wait_beats()
  beats(5)
  wait_beats()
  wait_key()
end

-- ---------------------------------------------------------------------------------------

-- The colours the palette script from ds:a ends with (its last entry's bank).
local function script_end_bank(a)
  while b16(a + 4) ~= 0xffff do a = a + 4 end
  return b8(a + 3)
end

-- from = "credits" (--ending credits, lua/main.lua): the epilogue left out, the land at dusk
-- as it ends, then the credits and "Fin".
function M.run(game, from)
  G = game
  prog = res.get(PROGRAM)
  if not prog then
    G.log("ending: " .. PROGRAM .. " missing")
    return
  end
  DS = (prog:byte(0x2056 + 1) | prog:byte(0x2057 + 1) << 8) * 16
  -- cs:0074: banks 1..4 = DATA_I #3..#6 stored as r, g, b
  banks = {}
  for k = 1, 4 do
    local p = { res.get("DATA_I#" .. k + 2):byte(1, 48) }
    for i = 1, 48, 3 do p[i], p[i + 1], p[i + 2] = p[i + 2], p[i], p[i + 1] end
    banks[k] = p
  end
  script, countdown, timer, picture = nil, 0, 0, false
  clear_cells()

  local saved = {}
  for i = 0, 15 do saved[i] = { scene.get_rgb(i) } end
  local tick_len = engine.tick_length()
  engine.set_tick_length(1)
  fade_field(b8(0x291))
  G.title = true                                             -- no field keys or windows
  cur, level = banks[1], 0
  set_colours()
  view.brightness(16)
  G.opening = M                                              -- the whole screen (main.lua draw)

  bank = 1
  hint = { left = 0, held = 0, holding = false }
  skippable = true
  local ok, err = pcall(function()
    picture_part()
    if from == "credits" then
      bank = script_end_bank(0x2c2)                          -- cs:1272: the dusk it turns to
      cur = banks[bank]
      set_colours()
    else
      epilogue_part()
    end
    credits_part()
    skippable = false
    hint.left = 0
    fin_part()
  end)
  skippable = false
  hint.left = 0
  if not ok and err ~= SKIP then error(err, 0) end
  keys.take_cancel()

  script = nil                                               -- cs:00d6
  cur = banks[bank]
  fade(-b8(0x291))
  sound.stop()
  picture = false
  bands, bands_on = 0, false
  clear_cells()
  view.fill("draw", 0); view.flip(); view.fill("draw", 0)
  engine.set_tick_length(tick_len)
  for i = 0, 15 do scene.set_rgb(i, table.unpack(saved[i])) end
  G.opening = nil
  prog, banks, cur = nil, nil, nil
end

-- The whole screen, from draw().
function M.draw()
  gfx.rect(0, 0, 640, 400, 0)
  if picture then
    gfx.image("DATA_I#1", 0, 0, 640, "base")
    gfx.image("DATA_I#2", 0, 200, 640, "base")
  end
  if not list then build_list() end
  for _, c in ipairs(list) do gfx.pattern(c[1], c[2], 8, 1, c[3], c[4], c[5], c[6], c[7]) end
  if bands > 0 then                                          -- the text layer, over the picture
    gfx.overlay_rect(0, 0, 640, bands, 0)
    gfx.overlay_rect(0, 400 - bands, 640, bands, 0)
  end
  draw_hint()
end

return M
