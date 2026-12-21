-- Battle screen of DATA11#0: the panel under the field (party rows, command window,
-- target / spell / item lists), the HP gauges in the strip DATA12#7, and the effect
-- objects (markers) on the field. Tables and strings are read from ds at run time.
--
-- Panel (cs:3bea): during a battle the panel area keeps the dialogue panel DATA12#5
-- (cs:9cff at the start of the battle loop, cs:2792) and its inside is filled with the
-- pattern ds:0x2C6E (cs:9c36 -> 9e61: 512 x 96 at VRAM 0x5C88). The original prints no
-- message while fighting: the panel shows the party rows, the command window and the
-- lists; the only texts are the windows at the end (cs:1723 / 1847).

local ui = require("ui")
local sound = require("sound")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G

local UNITS, USIZE = 0xb66, 0x4a

function M.init(game) G = game end

-- ---------------------------------------------------------------------------------------
-- Panel picture: a list of its own (see ui.lua), replayed by text.lua while the panel is
-- in battle mode, with the blinking command cursor on top.

local list = {}
local cursor                          -- blinking box of the command window (cs:5545)

local function with_list(f, ...)
  local saved = ui.swap_list(list)
  local r = table.pack(f(...))
  list = ui.swap_list(saved)
  return table.unpack(r, 1, r.n)
end
M.with_list = with_list

function M.reset() list = {}; cursor = nil end

-- 신4 style close-up (신4 420c90 / 422470 / 422520): the scene in the middle of the field
-- window (신4's y 128 in its 320-line field, here 88 in 256 lines; the field stays as it is
-- under it), 신4's borders over and under it (closeup.png = BATTLE.DAT #365) and one HP bar
-- in the lower one: the target's, on the left when the party acts (the original's left
-- gauge, the enemy side) and on the right when an enemy acts (the right gauge). The panel
-- keeps the party rows meanwhile. The bar goes down 2 % of 신4's frame (1/60 s) at a
-- time: 12 of its 230 pixels a main-loop frame.
local gauges = {}                     -- HP gauges: left, right (M.gauges below)
M.closeup_party = true                -- the acting unit is on the party's side (battle.lua)
local CLOSE_Y = 88
local bar_w, bar_frame
local function closeup_new4(uistyle)
  if not require("battle_anim").draw(CLOSE_Y) then bar_w = nil return end
  local g = M.closeup_party and gauges.left or gauges.right
  local want = g and g.n * 230 // 160 or 0
  if not bar_w then bar_w, bar_frame = want, G.frame_no end
  local steps = G.frame_no - bar_frame
  bar_frame = G.frame_no
  if bar_w > want then bar_w = math.max(want, bar_w - 12 * steps) else bar_w = want end
  uistyle.closeup_frame(CLOSE_Y, M.closeup_party, bar_w)
end

function M.draw_panel()
  -- the original's battle panel is its dialogue panel (cs:2792 -> 9cff); in the 신4 style
  -- 신4's dialogue picture (uistyle.dialogue_back)
  local uistyle = require("uistyle")
  local new4 = uistyle.on()
  if new4 then
    uistyle.dialogue_back()
  else
    gfx.image("DATA12#5", 48, 294, 544, "chain")
    if require("battle_anim").draw() then return end       -- the close-up (cs:6206)
  end
  local saved = ui.swap_list(list)
  ui.draw(cursor)
  ui.swap_list(saved)
  -- boxes over the field (the Pisca window) are on the page in the original: a dissolve
  -- or fill of the field window covers them too
  gfx.veil(64, 8, 512, 256)
  if new4 then closeup_new4(uistyle) end
end

local function fill(x, y, w, h)       -- cs:9e61 with the pattern ds:0x2C6E
  if require("uistyle").on() then ui.hole(x, y, w, h) return end   -- the frame's box
  ui.pattern(x, y, w, h, r8(0x2c6e), r8(0x2c6f), r8(0x2c70), r8(0x2c71))
end

-- cs:4ec4: n designation blocks of 7 x 16 pixels (planes 3E 3E 41 00) from VRAM `off`.
local function blocks(n, off)
  local x, y = ui.xy(off)
  for k = 0, n - 1 do ui.pattern(x + 8 * k, y, 8, 16, 0x3e, 0x3e, 0x41, 0x00) end
end

-- ---------------------------------------------------------------------------------------
-- cs:3bea: party rows, template ds:0x16C4 "%10s  HP%4D MP%4D <state>" at VRAM 0x5FAA +
-- slot * 0x640. Name colour 17 for the unit `cur`, 16 the others, 12 dead; HP colour 17,
-- 16 at a quarter or less, 12 at 0; state: the first of paralysed / poisoned / confused /
-- silenced / bound / asleep / mist, with its colour.

local STATES = {
  { 0x13, 0x40, 0xbaf1, 0x13 }, { 0x13, 0x20, 0xb5b6, 0x14 }, { 0x3b, 0x10, 0xb6f5, 0x16 },
  { 0x3a, 0x04, 0xb9ac, 0x12 }, { 0x3a, 0x02, 0xbcd3, 0x11 }, { 0x3a, 0x01, 0xc0e1, 0x18 },
  { 0x3b, 0x20, 0xbec8, 0x15 },
}

local function status_rows(cur)
  fill(64, 296, 512, 96)
  for k = 0, 3 do
    local u = UNITS + USIZE * k
    if r8(u + 0x28) ~= 0 then
      local c = 0x17
      if u ~= cur then c = r8(u + 0x13) & 0x80 ~= 0 and 0x12 or 0x16 end
      w8(0x16c4, c)
      w16(0x16df, r16(0x2614 + 2 * r8(u + 0x29)))
      local hp = r16(u + 6)
      w8(0x16cb, hp > r16(u + 2) >> 2 and 0x17 or (hp == 0 and 0x12 or 0x16))
      w16(0x16e1, hp)
      w16(0x16e3, r16(u + 8))
      local ch, col = 0x2020, 0x17
      for _, s in ipairs(STATES) do
        if r8(u + s[1]) & s[2] ~= 0 then ch, col = s[3], s[4] break end
      end
      w8(0x16da, ch >> 8); w8(0x16db, ch & 0xff)
      w8(0x16d9, col)
      ui.print(0x5faa + k * 0x640, 0x16c4)
    end
  end
end

function M.status(cur)
  cursor = nil
  with_list(status_rows, cur)
end

-- ---------------------------------------------------------------------------------------
-- HP gauges in the strip (cs:75bb): 160 x 5 pixels, colour 1 (2 at a quarter or less)
-- over colour 0. cs:759d = right gauge at VRAM 0x5804, filled from the right; cs:75ac =
-- left gauge at 0x57D8, filled from the left. cs:393a puts the enemy on the left.


local function gauge(u)
  if not u then return { n = 0, c = 1 } end
  local hp, mx = r16(u + 6), r16(u + 2)
  local n
  if hp == mx then n = 160
  else
    n = mx > 0 and hp * 160 // mx or 0
    if n == 0 and mx > 0 and hp * 160 % mx ~= 0 then n = 1 end
  end
  return { n = n, c = hp > mx >> 2 and 1 or 2 }
end

-- cs:393a: a = the acting unit, b = the other one (nil = empty gauge, ds:0xA8A6).
function M.gauges(a, b)
  if a and r8(a + 0x28) == 4 then a, b = b, a end
  gauges.right = gauge(a)
  gauges.left = gauge(b)
end
-- cs:4e63: the unit under the target cursor, on its side's gauge.
function M.gauge_of(u)
  if r8(u + 0x28) == 4 then gauges.left = gauge(u) else gauges.right = gauge(u) end
end

function M.clear_gauges() gauges = {} end

-- 신4 style: no strip (the band holds the title); each unit has its HP bar instead
-- (battle.lua draw_hp_bars).
function M.draw_gauges()
  local l, r = gauges.left, gauges.right
  if require("uistyle").on() then return end
  if l then
    gfx.rect(64, 281, 160, 5, 0)
    if l.n > 0 then gfx.rect(64, 281, l.n, 5, l.c) end
  end
  if r then
    gfx.rect(416, 281, 160, 5, 0)
    if r.n > 0 then gfx.rect(576 - r.n, 281, r.n, 5, r.c) end
  end
end

-- ---------------------------------------------------------------------------------------
-- Effect objects (cs:53b6): copy of the owner object with frame ds:0x28AD[type], bank
-- 0x30 (DATA12 #36, loaded at slot 0x30 for 15 slots by cs:16b1), flags 0 and the
-- animation ds:0x28BC[type]. The original keeps them in its battle object list ds:0x5C00;
-- here they are extra objects of the field list ds:0x20, hidden when removed.
--   anim 4 / 8 / 0A / 0C / 0D (cs:5277): cycle of ds:0x286E[anim-4] + 1 frames, a frame
--   every ds:0x2878[anim-4] ticks; 0B (cs:52a4): once (when flag 10 is set), then removed;
--   the others stay (cs:52ce).
-- An effect goes where its owner goes (cs:31a4 after each step of a unit).

local effects = {}                    -- object -> { owner, type, anim, step, once }
local free = {}
local ticks = 0                       -- ds:0x1B

local CYCLE = { [4] = true, [8] = true, [0xa] = true, [0xc] = true, [0xd] = true }

-- once = the effect plays through and goes (+C bit 10, cs:1c0c).
function M.effect(t, owner, once)
  local o = table.remove(free)
  if not o then
    local n = r8(0x420)
    if n >= 64 then return nil end
    o = 0x20 + 16 * n
    w8(0x420, n + 1)
  end
  mem.write(o, mem.read(owner, 16))
  w8(o + 4, r8(0x28ad + t))
  w8(o + 5, 0x30)
  -- +C bit 20: nothing walks into it. The original's battle list is not looked at by the
  -- step test (cs:bc6b goes over ds:0x20 only), so a beaten unit's mark never blocks.
  w8(o + 0xc, 0x20)
  w8(o + 0xf, 0)
  w8(o + 0xd, r8(0x28bc + t))                                        -- kind: drawn over the unit
  effects[o] = { owner = owner, type = t, anim = r8(0x28bc + t), step = 0, once = once }
  return o
end

-- An effect object of the 신4 graphics (battle_fx4.lua): follows `owner` and goes with it like
-- the others, but neither animated here nor drawn by its frame (a sprite pack pose is set on
-- it). `front`: drawn over the unit on equal depth (+D 04) or under it (+D 00, after the units).
function M.effect4(owner, kind)
  local o = M.effect(4, owner)
  if not o then return nil end
  effects[o].type, effects[o].anim = kind, 0
  w8(o + 0xc, 0x22)                                                  -- not drawn until posed
  return o
end
-- The effect record of object o (nil when it is no effect now) and its type.
function M.record(o) return effects[o] end
function M.type_of(o) return effects[o] and effects[o].type end
function M.front(o, on) w8(o + 0xd, on and 4 or 0) end

local function unpose(o)
  local k = (o - 0x20) // 16
  view.pose(k, -1)
  view.tint(k, -1)
end

-- A still copy of the object `src` (cs:20c8 .. 20d8), walked through; nil when none is
-- free. `drop_copy` puts it away.
function M.copy(src)
  local o = table.remove(free)
  if not o then
    local n = r8(0x420)
    if n >= 64 then return nil end
    o = 0x20 + 16 * n
    w8(0x420, n + 1)
  end
  mem.write(o, mem.read(src, 16))
  w8(o + 0xc, r8(o + 0xc) | 0x20)
  return o
end
function M.drop_copy(o)
  if not o then return end
  w8(o + 0xc, 0x82)
  free[#free + 1] = o
end

-- cs:2f86: removes the effect `o`, or every effect owned by the object `o`.
function M.remove(o)
  if not o then return end
  for e, d in pairs(effects) do
    if e == o or d.owner == o then
      w8(e + 0xc, 0x82)
      unpose(e)
      effects[e] = nil
      free[#free + 1] = e
    end
  end
end

-- cs:3b3e: removes the effects of type `t` of the object `owner`.
function M.remove_type(t, owner)
  for e, d in pairs(effects) do
    if d.type == t and d.owner == owner then M.remove(e) end
  end
end

-- Shows or hides (+C bit 02) the effects of type `t` of the object `owner`.
function M.show_type(t, owner, on)
  for e, d in pairs(effects) do
    if d.type == t and d.owner == owner then w8(e + 0xc, on and 0x20 or 0x22) end
  end
end

-- cs:31a4: place, direction, +6 / +7 and +B of the owner.
local function follow()
  for e, d in pairs(effects) do
    mem.write(e, mem.read(d.owner, 4))
    mem.write(e + 6, mem.read(d.owner + 6, 2))
    w8(e + 0xb, r8(d.owner + 0xb))
  end
end

function M.clear_effects()
  for e in pairs(effects) do unpose(e) end
  for _, e in ipairs(free) do unpose(e) end
  effects, free, ticks = {}, {}, 0
end

-- cs:5219, once a frame from the battle's wait (cs:51fb): effects animated; `units` =
-- function called for the unit objects (cs:523d).
function M.animate(units)
  ticks = (ticks + 1) & 0xff
  for o, d in pairs(effects) do
    local a = d.anim
    if CYCLE[a] then                                                  -- cs:5277
      local k = a - 4
      if ticks % math.max(r8(0x2878 + k), 1) == 0 then
        if d.step >= r8(0x286e + k) then
          w8(o + 4, (r8(o + 4) - d.step) & 0xff); d.step = 0
        else
          w8(o + 4, (r8(o + 4) + 1) & 0xff); d.step = d.step + 1
        end
      end
    elseif a == 0xb and d.once and ticks & 1 == 1 then                 -- cs:52a4
      if d.step > 0 and d.step > r8(0x286e + 7) then M.remove(o)
      else
        if d.step > 0 then w8(o + 4, (r8(o + 4) + 1) & 0xff) end
        d.step = d.step + 1
      end
    end
  end
  if units then units(ticks) end
  follow()
end

function M.ticks() return ticks end

-- cs:3adc: effect object `t` on `owner` with the sound effect `se` (FF = none); its frame
-- advances every second frame, ds:0x280E[t] - 1 times, then it stays `hold` * 2 frames
-- and is removed (item use: type 5 / effect 19; level up: type 0C / effect 0).
function M.play(t, se, hold, owner, frame)
  local o = M.effect(t, owner)
  if se ~= 0xff then sound.effect(se) end
  for i = (math.max(r8(0x280e + t), 1) - 1) * 2, 1, -1 do
    frame()
    if o and i & 1 == 1 then w8(o + 4, (r8(o + 4) + 1) & 0xff) end
  end
  for _ = 1, hold * 2 do frame() end
  M.remove(o)
end

-- ---------------------------------------------------------------------------------------
-- Command window (cs:4bbc / 50db): descriptor ds:0x16F6 (VRAM 0x5F2F, 2 columns x 4
-- rows, columns 10 bytes apart, rows 20 lines), texts ds:0x1701 (이동 공격 마법 설정) and
-- ds:0x1719 (도구 대기 퇴각 확인) printed at 0x5FD0 / 0x5FDA; the colour byte of entry k
-- (ds:0x1701 + 6k) is 17 when bit k of the mask is set, 1A when not. Result = column * 4
-- + row; nil = cancelled. `wait` = the battle's frame wait.

local function command_box(col, row, solid)
  local c = ui.cursor_box(0x5a2e + 10 * col, row, 10, solid)
  return c
end

-- Remaster option menu_wrap (ini, default 1; ui.menu_wrap when ui.lua has it): up on the
-- first row goes to the last, down on the last to the first.
local function menu_wrap()
  if ui.menu_wrap ~= nil then return ui.menu_wrap end
  return (engine.arg("menu-wrap") or engine.arg("menu_wrap") or "1") ~= "0"
end

function M.command(mask, cur, wait)
  for k = 0, 7 do w8(0x1701 + 6 * k, (mask >> k) & 1 ~= 0 and 0x17 or 0x1a) end
  local col, row = 0, mask & 1 ~= 0 and 0 or 1
  with_list(function()
    status_rows(cur)
    ui.print(0x5fd0, 0x1701)
    ui.print(0x5fda, 0x1719)
  end)
  ui.wait_release()
  local shown, blink = true, 4                                -- cs:51e1, 0x14 ticks
  cursor = command_box(col, row)
  local auto, waited = tonumber(engine.arg("auto-advance") or ""), 0
  while true do
    wait()
    waited = waited + 1
    local al = ui.key()
    if auto and waited >= auto then al = 0x20 end
    if al ~= 0 and G.trace then G.log(string.format("battle: command key %02x", al)) end
    if al == 0 then
      blink = blink - 1
      if blink <= 0 then shown = not shown; blink = 4; cursor = shown and command_box(col, row) or nil end
    else
      local ah = al & 0x0f
      if ah == 0 or ah ~= al then                             -- cs:4c3e
        if al & 0x40 ~= 0 and mask & 1 ~= 0 then al = al & 0xbf end
        if al & 0x20 ~= 0 and (mask >> (col * 4 + row)) & 1 == 0 then
          sound.effect(1)
          al = al & 0xdf
        end
      end
      if al & 0x20 ~= 0 then                                  -- cs:5152
        cursor = nil
        with_list(ui.add, command_box(col, row, true))
        sound.effect(3)
        return col * 4 + row
      elseif al & 0x40 ~= 0 then                              -- cs:516b
        cursor = nil
        sound.effect(4)
        return nil
      elseif al ~= 0 then
        sound.effect(2)                                       -- cs:5138
        local nc, nr = col, row
        local rows = r8(0x16f9)
        if al & 1 ~= 0 then if row > 0 then nr = row - 1 elseif menu_wrap() then nr = rows - 1 end
        elseif al & 2 ~= 0 then if row + 1 < rows then nr = row + 1 elseif menu_wrap() then nr = 0 end
        elseif al & 8 ~= 0 then if col + 1 < r8(0x16f8) then nc = col + 1 end
        elseif al & 4 ~= 0 then if col > 0 then nc = col - 1 end end
        if nc ~= col or nr ~= row then
          col, row = nc, nr
          shown, blink = true, 4
          cursor = command_box(col, row)
        end
      end
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- Target list (cs:4c72): entries of 8 bytes at ds:0x607E (unit, marker object, name,
-- designations), menu ds:0x1731 at VRAM 0x5A27 without frame, up to 4 rows, drawn by
-- cs:4dde (row template ds:0x1744 "%16s HP %4D", the designations as blocks from byte
-- 0x19); the cursor moves the marker (type 9) onto the unit (cs:4e63) and shows its HP
-- gauge. Each choice designates the unit once more (a target marker, type 0B, on the
-- first); with more than one designation possible the list repeats until `max_n` or a
-- cancel, then the confirm menu ds:0x1758 (실행 / 취소, cs:4f33).
-- Returns { {unit, count}, ... } and the marker objects, or nil.

local ENTRY = 0x607e
local target_marker

local function name_ptr(u)
  if r8(u + 0x3a) & 0x10 ~= 0 then return r16(0x2614 + 2 * r8(u + 0x29)) end   -- party member
  return 0x1034 + 0x40 * r8(u + 0x29)
end

ui.code[0x4dde] = function(desc, di)
  fill(320, 304, 248, 80)
  local scroll = r8(0x1741)
  for k = 0, r8(0x1734) - 1 do
    local e = ENTRY + 8 * (scroll + k)
    local u = r16(e)
    blocks(r16(e + 6), di + 0x19)
    w16(0x1754, r16(e + 4))
    local hp = r16(u + 6)
    w16(0x1756, hp)
    w8(0x1744, r8(u + 0x13) & 0x80 ~= 0 and 0x12 or 0x17)
    w8(0x174a, hp > r16(u + 2) >> 2 and 0x17 or (hp == 0 and 0x12 or 0x16))
    di = ui.print(di, 0x1744)
  end
end

ui.code[0x4e63] = function(desc)
  local e = ENTRY + 8 * (r8(0x1741) + r8(0x1742))
  local u = r16(e)
  if target_marker then
    local o = r16(u + 0x26)
    mem.write(target_marker, mem.read(o, 4) .. mem.read(target_marker + 4, 12))
    -- the marker now goes with this unit (follow() puts effects back on their owner)
    if effects[target_marker] then effects[target_marker].owner = o end
  end
  M.gauge_of(u)
end

ui.code[0x51fb] = function() if M.idle then M.idle() end end
ui.code[0x1075] = function() end

local function blocks_shown()                                 -- cs:4e9d
  local scroll = r8(0x1741)
  for k = 0, r8(0x1734) - 1 do blocks(r16(ENTRY + 8 * (scroll + k) + 6), 0x5fe2 + k * 0x640) end
end

local function confirm()                                      -- cs:4f33
  w8(0x1769, 0)
  local row, cancelled = ui.run(0x1758)
  if cancelled then
    w8(0x88a4, 2)
    w8(0x1769, 1)
    ui.mark(r16(0x1758), 1, r8(0x175a), 0x1758)
    G.wait_ticks_partial(10)
    row = 1
  end
  return row == 0
end

function M.targets(units, max_n)
  if #units == 0 then return nil end
  for i, u in ipairs(units) do
    local e = ENTRY + 8 * (i - 1)
    w16(e, u); w16(e + 2, 0); w16(e + 4, name_ptr(u)); w16(e + 6, 0)
  end
  target_marker = M.effect(9, r16(units[1] + 0x26))
  local n = #units
  local rows = math.min(n, 4)
  w8(0x1734, rows); w8(0x1735, n - rows)
  local picked, cancelled = 0, false
  local saved = ui.swap_list(list)
  -- the cursor stays on the row just designated for the next one
  w8(0x1741, 0); w8(0x1742, 0)
  repeat
    local idx, c = ui.run(0x1731)
    if c then cancelled = true break end
    local e = ENTRY + 8 * idx
    w16(e + 6, r16(e + 6) + 1)
    if r16(e + 6) == 1 then w16(e + 2, M.effect(0xb, r16(r16(e) + 0x26)) or 0) end
    picked = picked + 1
  until picked >= max_n
  M.remove(target_marker)
  target_marker = nil
  local ok = picked >= 1
  if ok and max_n ~= 1 then
    blocks_shown()
    ok = confirm()
  end
  list = ui.swap_list(saved)
  local out, markers = {}, {}
  for i = 1, n do
    local e = ENTRY + 8 * (i - 1)
    if r16(e + 6) > 0 then
      out[#out + 1] = { r16(e), r16(e + 6) }
      if r16(e + 2) ~= 0 then markers[#markers + 1] = r16(e + 2) end
    end
  end
  if not ok then
    for _, o in ipairs(markers) do M.remove(o) end
    return nil
  end
  return out, markers
end

-- ---------------------------------------------------------------------------------------
-- Spell list (cs:4f8a): entries of 5 bytes at ds:0x60C6 (usable, MP, designations,
-- name), menu ds:0x1780 (4 rows, scrolling), rows by cs:501e with ds:0x1793 / 0x179A
-- "%I20s  %I2d" (colour 17 usable / 1A not) and the designations as blocks at 0x6032;
-- a row that cannot be used is refused with effect 1 (cs:50a6).
-- spells = { {sp, usable}, ... }. Returns the index (1-based) or nil.

local SPELL_ENTRY = 0x60c6

ui.code[0x501e] = function(desc, di)
  fill(320, 304, 248, 80)
  local scroll = r8(desc + 0x10)
  for k = 0, r8(desc + 3) - 1 do
    local e = SPELL_ENTRY + 5 * (scroll + k)
    w8(0x179a, r8(e) ~= 0 and 0x17 or 0x1a)
    w16(0x17aa, e)
    di = ui.print(di, 0x1793)
  end
  for k = 0, r8(desc + 3) - 1 do
    blocks(r8(SPELL_ENTRY + 5 * (scroll + k) + 2), 0x6032 + k * 0x640)
  end
end

ui.code[0x50a6] = function(desc, al)
  local k = r8(desc + 0x10) + r8(desc + 0x11)
  if r8(SPELL_ENTRY + 5 * k) == 0 then
    sound.effect(1)
    al = al & 0xdf
    if al == 0 then return false, 0 end
  end
  return false, al
end

function M.spells(entries)
  for i, s in ipairs(entries) do
    local e = SPELL_ENTRY + 5 * (i - 1)
    local rec = 0x2d50 + 9 * s.sp
    w8(e, s.usable and 1 or 0)
    w8(e + 1, r8(rec + 4))
    w8(e + 2, r8(rec + 3))
    w16(e + 3, r16(rec + 7))
  end
  local n = #entries
  local rows = math.min(n, 4)
  w8(0x1783, rows); w8(0x1784, n - rows)
  w8(0x1790, 0); w8(0x1791, 0)
  local idx, cancelled = with_list(ui.run, 0x1780)
  if cancelled then return nil end
  return idx + 1
end

-- ---------------------------------------------------------------------------------------
-- Item list (cs:37c6): menu ds:0x169E over the 32 item slots (4 rows, scrolling), rows by
-- cs:3852: the kind icon (cs:a384), ds:0x16B1 "%16sX%2D" (colour 17 usable in battle,
-- 1A not), refused with effect 1 (cs:3906). usable(id) -> bool. Returns the slot or nil.

local item_ok = {}

ui.code[0x3852] = function(desc, di)
  fill(320, 304, 248, 80)
  local scroll = r8(0x16ae)
  for k = 0, 3 do
    local s = scroll + k
    if s >= 32 or r8(0x610 + s) == 0 then break end
    local id = r8(0x610 + s)
    ui.tile(require("field_menu").item_icon(id), di)
    w16(0x16c0, r16(G.items.record(id)))
    local ok = item_ok[s] or false
    w8(0x16b1, ok and 0x17 or 0x1a)
    w16(0x16c2, r8(0x630 + s))
    di = ui.print(di, 0x16b1)
  end
end

ui.code[0x3906] = function(desc, al)
  if not item_ok[r8(0x16ae) + r8(0x16af)] then
    sound.effect(1)
    al = al & 0xdf
    if al == 0 then return false, 0 end
  end
  return false, al
end

function M.items(usable)
  local n = 0
  item_ok = {}
  while n < 32 and r8(0x610 + n) ~= 0 do
    item_ok[n] = usable(r8(0x610 + n))
    n = n + 1
  end
  if n == 0 then return nil end
  local rows = math.min(n, 4)
  w8(0x16a1, rows); w8(0x16a2, n - rows)
  w8(0x16ae, 0); w8(0x16af, 0)
  local idx, cancelled = with_list(ui.run, 0x169e)
  if cancelled then return nil end
  return idx
end

-- ---------------------------------------------------------------------------------------
-- Window over the field (descriptor ds:0x1CB6, cs:031d): one row, text "%s" with the
-- string ds:0x1CBD; at the end of a battle (cs:1723 Pisca, cs:1847 game over).

function M.banner(off, width, text)
  w16(0x1cb6, off); w8(0x1cb8, width); w8(0x1cb9, 1); w16(0x1cbd, text)
  with_list(ui.draw_info, 0x1cb6)
end

return M
