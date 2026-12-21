-- Opening shown before a new game: the program DATA_H #0 (ds = cs + 0x29D0), which the
-- original runs between the start menu and the engine. The logo, the story text of six
-- pages, the logo's trail, the title picture (TITLE.DAT) and the copyright line, to music
-- track 2 (DATA_H #8), on the whole 640x400 screen. Texts, palettes, positions and times are
-- read from the program, so a mod's changed record shows.
--
-- The original cannot be skipped; here a press of Esc or Enter shows a line at the bottom
-- with a ring that fills while the key is held, and the full ring goes to the closing fade.
-- Once the whole title stands, one press is enough.
--
-- The program draws on two pages of the planar screen, 80 bytes (cells of 8 pixels) a row.
-- A page here is a table: VRAM offset of a cell -> its four plane bytes in one integer
-- (plane p in bits 8p..8p+7, bit 7 of a byte = left pixel), cells of colour 0 left out.
local K, F = require("lang").K, require("lang").F
local keys = require("keys")
local sound = require("sound")

local M = {}

local PROGRAM = "DATA_H#0"
local DS = 0x29d0
local ROW = 80                    -- cells a row
local LOGO_W, LOGO_H = 19, 24     -- DATA_H #3 / #4 (cells, rows)
local TITLE_W, TITLE_H = 38, 128  -- TITLE.DAT
local COPY_W, COPY_H = 20, 24     -- DATA_H #2
local LOGO_AT, TITLE_AT, COPY_AT = 0x371e, 0x2817, 0x5a3b   -- cs:2095, 24d3, 24a3
local LINE_W, LINES = 60, 5       -- story text: cells a line, lines a page
local PAGES = 6                   -- cs:1f96
local MUSIC = 0x7008              -- cs:0075
local BEAT = 0x1dc                -- int 61h ah=0Ah units of one beat (cs:10bc)
local HOLD = 0x1518               -- cs:10f0: the title stays this many ticks
local SKIP = {}

local prog                        -- the program's bytes
local function b8(a) return prog:byte(DS + a + 1) end
local function b16(a) return b8(a) | b8(a + 1) << 8 end

-- ---------------------------------------------------------------------------------------
-- Pictures and pages

-- One byte on all four planes.
local function all(b) return b * 0x01010101 end

-- Cells of a picture stored as four planes one after the other.
local function cells(data, n)
  local t = {}
  for i = 1, n do
    t[i] = data:byte(i) | data:byte(i + n) << 8 | data:byte(i + 2 * n) << 16 | data:byte(i + 3 * n) << 24
  end
  return t
end

-- cs:2384 / 23cf: the bytes moved 4 pixels to the left as one run.
local function shift4(data)
  local t = {}
  for i = 1, #data do t[i] = string.char((data:byte(i) << 4 | (data:byte(i + 1) or 0) >> 4) & 0xff) end
  return table.concat(t)
end

local page                        -- [0], [1]
local shown, draw
local list                        -- runs of equal cells of the shown page, for M.draw

local function put(p, at, v, mask)
  local n = (p[at] or 0) & ~mask | v & mask
  p[at] = n ~= 0 and n or nil
end

local function clear() page[draw] = {} end
local function copy_page(p)
  local t = {}
  for k, v in pairs(p) do t[k] = v end
  return t
end
local function show(n) shown = n; list = nil end

local function build_list()
  list = {}
  for at, v in pairs(page[shown]) do
    if page[shown][at - 1] ~= v or at % ROW == 0 then
      local n = 1
      while (at + n) % ROW ~= 0 and page[shown][at + n] == v do n = n + 1 end
      list[#list + 1] = { at % ROW * 8, at // ROW, n * 8, v & 0xff, v >> 8 & 0xff, v >> 16 & 0xff, v >> 24 }
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- Palette: banks of 16 x (b, r, g), 4 bits each (int 65h ah=7)

local banks                       -- 0..4
local cur, level                  -- the colours set last and their brightness 0..0xFF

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

-- Palette script at ds:a (cs:0eaa, stepped by the timer at cs:0eb9): entries of delay word,
-- speed byte, bank byte up to FFFF; each crosses from the bank before to its own.
local script
local bank = 0

local function script_entry(a)
  script = { at = a + 4, from = banks[bank], to = banks[b8(a + 3)], delay = b16(a), speed = b8(a + 2), t = 0 }
  bank = b8(a + 3)
end

local function script_tick()
  if script.delay > 0 then script.delay = script.delay - 1 return end
  script.t = script.t + script.speed
  level = 0xff
  if script.t > 0xff then
    cur = script.to
    set_colours()
    if b16(script.at) == 0xffff then script = nil else script_entry(script.at) end
    return
  end
  cur = {}
  for i = 1, 48 do cur[i] = (script.from[i] * (0xff - script.t) + script.to[i] * script.t) // 0xff end
  set_colours()
end

-- ---------------------------------------------------------------------------------------
-- Time: one game tick is one 120 Hz timer tick while the opening runs

local G
local countdown = 0               -- int 61h ah=0Ah / 0Bh, 8 units a tick
local skippable
local title_done                  -- the title and the copyright line stand, only the wait is left

-- Hold to skip, in timer ticks at normal speed (the speed keys do not shorten it).
local HOLD_TICKS = 120            -- key held this long = the ring is full
local HINT_TICKS = 240            -- the line stays this long after the key is let go
local RING_FRAMES = 32            -- data/opening/hold_00.png (empty) .. hold_32.png (full)
local hint = { left = 0, held = 0, holding = false }

local function skip_tick()
  local dt = 1 / engine.speed()
  -- only a press made during the opening counts, not a key still down from the start menu
  if keys.confirm() or keys.cancel() then
    if title_done then error(SKIP, 0) end
    hint.holding = true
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
end
local function wait(n) for _ = 1, n do tick() end end
local function beats(n) countdown = n * BEAT end
local function wait_beats() while countdown > 0 do tick() end end
local function wait_script() while script do tick() end end

-- cs:1ec1 / 1e97: brightness up or down by [063D] a tick.
local function fade(step)
  while true do
    local l = level + step
    level = math.max(0, math.min(l, 0xff))
    set_colours()
    if l ~= level then return end
    tick()
  end
end

-- ---------------------------------------------------------------------------------------
-- Random dissolve masks (cs:0e6c: Borland C rand)

local seed
local function rand()
  seed = (seed * 0x015a4e35 + 1) & 0xffffffff
  return seed >> 16 & 0x7fff
end

-- cs:2543: 64 masks of 8 rows, each with one random pixel of the 8x8 block more.
local function text_masks()
  local out, m = {}, { [0] = 0, 0, 0, 0, 0, 0, 0, 0 }
  for k = 1, 64 do
    local row, bit
    repeat
      local r = rand()
      row, bit = (r & 0xe) >> 1, 1 << ((r >> 4 & 0xe) >> 1)
    until m[row] & bit == 0
    m[row] = m[row] | bit
    out[k] = { [0] = m[0], table.unpack(m, 1, 7) }
  end
  return out
end

-- cs:198f: the title's mask, one pixel of the 8x8 block more.
local function grow_mask(m)
  local row, bit
  repeat
    local r = rand()
    row, bit = r >> 3 & 7, 1 << (r & 7)
  until m[row] & bit == 0
  m[row] = m[row] | bit
end

-- ---------------------------------------------------------------------------------------
-- Story text (cs:272d): lines of two-byte characters and half-width spaces, a zero word
-- ends a line, FFFF the text. Returns a list of lines, each cell offset (80 a row) -> byte.

local function text_lines(a)
  local lines = {}
  while b16(a) ~= 0xffff do
    local line, col = {}, 0
    while col < LINE_W and b16(a) ~= 0 do
      if b8(a) == 0x20 then
        a, col = a + 1, col + 1
      else
        local g = font.glyph(b8(a) << 8 | b8(a + 1))
        for y = 0, 15 do
          for x = 0, 1 do
            local v = g:byte(2 * y + x + 1)
            if v ~= 0 then line[y * ROW + col + x] = v end
          end
        end
        a, col = a + 2, col + 2
      end
    end
    a = a + 2
    lines[#lines + 1] = line
  end
  return lines
end

-- cs:20e5: the text (or, with text = nil, the empty page) on plane 3 through a mask, the
-- lines 32 rows apart.
local function put_text(lines, first, at, mask, text)
  for l = 0, LINES - 1 do
    for k, v in pairs(lines[first + l] or {}) do
      local m = mask[k // ROW & 7] << 24
      put(page[draw], at + l * 32 * ROW + k, text and v << 24 or 0, m)
    end
  end
  list = nil
end

-- ---------------------------------------------------------------------------------------
-- The parts

-- cs:1444: the logo copied whole.
local function put_logo(p, logo)
  for k = 0, LOGO_W * LOGO_H - 1 do
    put(p, LOGO_AT + k // LOGO_W * ROW + k % LOGO_W, logo[k + 1], 0xffffffff)
  end
end

-- cs:2062: the logo, faded in, then through its colours and back to the background.
local function logo_part(logo)
  beats(2)
  shown, draw = 0, 1
  cur, level = banks[0], 0
  fade(b8(0x63d))
  wait_beats()
  put_logo(page[0], logo)
  put_logo(page[1], logo)
  list = nil
  beats(0x15)
  script_entry(0x678)
  wait_beats()
  page[0], page[1] = {}, {}
  list = nil
end

-- cs:1f77: the pages of text, each dissolved in and out on the shown page.
local function text_part(lines, masks)
  draw = shown
  script_entry(0x672)
  for p = 0, PAGES - 1 do
    local at = b16(0x654 + 4 * p)
    beats(b16(0x652 + 4 * p))
    for _, text in ipairs({ true, false }) do
      if not text then beats(4) end
      for k = 1, 64 do
        put_text(lines, p * LINES + 1, at, masks[k], text)
        tick()
      end
      wait_beats()
    end
  end
  script_entry(0x64c)
  wait_script()
  clear()
  list = nil
end

-- cs:2134: the logo again, moving down to the right and leaving a trail that fades out.
local function trail_part(logo, logo2, silhouette, silhouette2)
  beats(3)
  put_logo(page[0], logo)
  put_logo(page[1], logo)
  list = nil
  script_entry(0x954)
  wait_beats()

  -- cs:2248 + 22f8 (the logo over what is there) / 229c (its silhouette in one colour), at
  -- step k of the way: 8 rows down and 4 pixels right each, odd steps with the copies that
  -- are moved 4 pixels to the left
  local function stamp(k, colour)
    local odd = k % 2 == 1
    local img, sil = odd and logo2 or logo, odd and silhouette2 or silhouette
    local at = LOGO_AT + k * 8 * ROW + (k + 1) // 2
    for i = 0, LOGO_W * LOGO_H - 1 do
      local o = at + i // LOGO_W * ROW + i % LOGO_W
      put(page[draw], o, 0, all(img.mask[i + 1]))
      if colour then put(page[draw], o, colour, all(sil[i + 1]))
      else put(page[draw], o, img[i + 1], img[i + 1]) end
    end
  end

  for k = 0, 6 do                                            -- cs:2185
    draw = shown ~ 1
    stamp(k)
    show(draw)
    wait(3)
  end

  -- cs:21cd: the trail's stamps step through the colours of ds:0970, one stamp after the
  -- other starting to fade
  local age, fading = {}, b16(0x988)
  for i = 0, 10 do age[i] = b16(0x95a + 2 * i) end
  repeat
    draw = shown ~ 1
    for k = 0, 5 do
      local c, v = b8(0x971 + 2 * age[k]), 0
      for p = 0, 3 do if c >> p & 1 == 1 then v = v | 0xff << 8 * p end end
      stamp(k, v)
    end
    stamp(6)
    show(draw)
    wait(3)
    for i = 0, fading - 1 do age[i] = math.min(age[i] + 1, 0xb) end
    fading = math.min(fading + 1, 0xb)
  until age[10] == 0xb
end

-- cs:2416: the title dissolved in over the logo, then the copyright line.
local function title_part(title, copyright)
  script_entry(0x98c)
  show(0)
  draw = 1
  page[1] = copy_page(page[0])
  local back = copy_page(page[0])
  local mask = { [0] = 0, 0, 0, 0, 0, 0, 0, 0 }
  for k = 1, 64 do                                           -- cs:24b9
    if k < 64 then grow_mask(mask) else mask = { [0] = 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff } end
    draw = shown ~ 1
    for i = 0, title and TITLE_W * TITLE_H - 1 or -1 do
      local y = i // TITLE_W
      local o, m = TITLE_AT + y * ROW + i % TITLE_W, all(mask[(TITLE_H - y) // 2 & 7])
      put(page[draw], o, title[i + 1] & m | (back[o] or 0) & ~m, 0xffffffff)
    end
    show(draw)
    wait(4)
  end
  page[shown ~ 1] = copy_page(page[shown])
  script_entry(0x992)
  for k = 0, 15 do                                           -- cs:154c
    draw = shown ~ 1
    for i = 0, COPY_W * COPY_H - 1 do
      local y = i // COPY_W
      put(page[draw], COPY_AT + y * ROW + i % COPY_W, copyright[i + 1], all(b8(0x3fc + 4 * k + (COPY_H - y & 3))))
    end
    show(draw)
    wait(4)
  end
  title_done = true
  if not hint.holding then hint.left = 0 end
  wait(HOLD)                                                 -- cs:10e4
end

-- ---------------------------------------------------------------------------------------

local function logo_cells(data)
  local n = LOGO_W * LOGO_H
  local t = cells(data, n)
  t.mask = {}
  return t
end

local function play()
  local n = LOGO_W * LOGO_H
  local data = res.streams("DATA_H#3")
  local logo, logo2 = logo_cells(data), logo_cells(shift4(data:sub(1, 4 * n)))
  -- cs:23cf: the pixels of the logo not of colour 0
  local union = {}
  for i = 1, n do
    local v = logo[i]
    logo.mask[i] = (v | v >> 8 | v >> 16 | v >> 24) & 0xff
    union[i] = string.char(logo.mask[i])
  end
  logo2.mask = { shift4(table.concat(union)):byte(1, n) }
  local sil = res.streams("DATA_H#4"):sub(1, n)              -- its first plane
  local copyright = cells(res.streams("DATA_H#2"), COPY_W * COPY_H)
  local picture = res.file("TITLE.DAT")                      -- cs:2439
  local title = picture and #picture >= 4 * TITLE_W * TITLE_H and cells(picture, TITLE_W * TITLE_H)
  if not title then G.log("opening: no TITLE.DAT in the game folder") end
  local lines
  local t = require("lang").blob("opening")
  if t then                          -- the text in the language shown (lua/lang.lua) read in place of the program's
    local saved = prog
    prog = string.rep("\0", DS) .. t
    lines = text_lines(0)
    prog = saved
  else
    lines = text_lines(0x682)
  end
  local masks = text_masks()

  sound.select(MUSIC)
  sound.play()
  logo_part(logo)
  text_part(lines, masks)
  trail_part(logo, logo2, { sil:byte(1, n) }, { shift4(sil):byte(1, n) })
  title_part(title, copyright)
end

function M.run(game)
  G = game
  if engine.arg("fast") or engine.arg("opening") == "0" then return end
  prog = res.get(PROGRAM)
  if not prog then return end
  seed = b16(0xbc4) | b16(0xbc6) << 16
  -- cs:00a3: banks 0 and 1 from the program, 2..4 = DATA_H #5..#7 stored as r, g, b
  banks = { [0] = { prog:byte(DS + 0x30e + 1, DS + 0x30e + 48) }, { prog:byte(DS + 0x33e + 1, DS + 0x33e + 48) } }
  for k = 2, 4 do
    local p = { res.get("DATA_H#" .. k + 3):byte(1, 48) }
    for i = 1, 48, 3 do p[i], p[i + 1], p[i + 2] = p[i + 2], p[i], p[i + 1] end
    banks[k] = p
  end
  bank, script, countdown = 0, nil, 0
  page, shown, draw, list = { [0] = {}, {} }, 0, 1, nil
  cur, level = banks[0], 0

  local saved = {}
  for i = 0, 15 do saved[i] = { scene.get_rgb(i) } end
  local tick_len = engine.tick_length()
  engine.set_tick_length(1)
  set_colours()
  G.title = true                                             -- no field keys or windows
  G.opening = M
  hint = { left = 0, held = 0, holding = false }
  skippable, title_done = true, false
  local ok, err = pcall(play)
  if not ok and err ~= SKIP then error(err, 0) end
  skippable = false
  hint.left = 0
  script = nil                                               -- cs:0eb1
  sound.stop()
  fade(-b8(0x63d))
  G.opening = nil
  G.title = false
  engine.set_tick_length(tick_len)
  for i = 0, 15 do scene.set_rgb(i, table.unpack(saved[i])) end
  page, list, prog = nil, nil, nil
end

-- The whole screen, from draw().
function M.draw()
  gfx.rect(0, 0, 640, 400, 0)
  if not list then build_list() end
  for _, r in ipairs(list) do gfx.pattern(r[1], r[2], r[3], 1, r[4], r[5], r[6], r[7]) end
  draw_hint()
end

return M
