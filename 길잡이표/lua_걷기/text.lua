-- Dialogue window (cs:ad22 .. b0e3): 4 lines of 56 half-width cells in the panel below the
-- field, the speaker's name on line 0 (so a page holds 3 lines of speech), control codes of
-- op 0f strings, key waits, the choice menu (op 3b) and the yes/no menu (op 17).
--
-- Window state is kept where the engine keeps it: ds:0x8820 bits (1 open, 2 name line,
-- 4 clear before the next output), ds:0x881E line, ds:0x881F column.
--
-- The panel area (48,294)-(591,392) shows either the dialogue panel (DATA12 #5, drawn when
-- the window opens, cs:9cff) or the status panel (DATA12 #4 with the party, cs:def4, drawn
-- when the window closes and when a scene is loaded). What was written stays there until
-- the panel is drawn again.

local ui = require("ui")
local portraits = require("portraits")
local sound = require("sound")
local msglog = require("msglog")
local ja = require("lang")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G

local COLS = 56
-- Text area: line l starts at VRAM offset 0x5F0A + 0x640 * l (x 80, y 304 + 20 l); cleared
-- with the pattern ds:0x30A1 over 58 bytes x 78 rows (cs:b068).
local TEXT_X, TEXT_Y, LINE_H = 80, 304, 20
local AREA_W, AREA_H = 464, 78
-- Key-wait cursor (cs:afd4): system sprite tiles 0x3FC..0x3FF (DATA12 #37 tiles 12..15) at
-- byte 0x38 of the current line, next frame every 7 ticks.
local CURSOR_SHEET, CURSOR_TILE = "DATA12#37", 12
-- Closing punctuation may stand past column 56, up to the edge of the cleared area, instead
-- of wrapping to a line of its own (not in the original).
local HANG_COLS = AREA_W // 8
local HANG = {}
for c in (".,!?:;)~'\""):gmatch(".") do HANG[c:byte()] = true end
for _, c in ipairs({ 0xa1a2, 0xa1a3, 0xa1a4, 0xa1a5, 0xa1a6,          -- 、 。 · ‥ …
                     0xa1af, 0xa1b1, 0xa1b3, 0xa1b5, 0xa1b7, 0xa1b9,  -- ’ ” 〕 〉 》 」
                     0xa1bb, 0xa1bd, 0xa3a1, 0xa3a9, 0xa3ac, 0xa3ae,  -- 』 】 ！ ） ， ．
                     0xa3ba, 0xa3bb, 0xa3bf, 0xa3fe }) do             -- ： ； ？ ～
  HANG[c] = true
end

local lines = { [0] = {}, {}, {}, {} }   -- per line: { {col, code, colour}, ... }
local panel = "status"                   -- "status" | "dialogue" | "battle"
local colour = 7
local cursor                             -- { line, frame } while a key wait shows the cursor
-- Message log (msglog.lua): cells per line already taken, lines holding a speaker's name,
-- and whether the string being written is the script's.
local taken = { [0] = 0, 0, 0, 0 }
local name_line = {}
local logging = false
local function take() msglog.take(lines, taken, name_line) end

function M.init(game) G = game end

local function state() return r8(0x8820) end
local function set_state(v) w8(0x8820, v) end
local function line() return r8(0x881e) end
local function col() return r8(0x881f) end
local function set_pos(l, c) w8(0x881e, l); w8(0x881f, c) end

-- cs:b068: text area cleared from line 0, or from line 1 when there is a name line.
local function clear_area()
  take()
  for l = (state() & 2 ~= 0) and 1 or 0, 3 do lines[l] = {}; taken[l] = 0; name_line[l] = nil end
end

-- cs:ae6e: position at the first line below the name (if any).
local function home()
  set_pos((state() & 2 ~= 0) and 1 or 0, 0)
end

-- cs:b04e: window opened: state 1, line 0, dialogue panel drawn (with a page flip between
-- the two copies, cs:9cff), whole text area cleared.
local function window_open()
  portraits.set_speaker(nil)
  set_state(1)
  set_pos(0, 0)
  panel = "dialogue"
  view.flip()
  clear_area()
end

-- cs:ad30: start of an op 0f string.
local function open_for_output()
  colour = 7
  local st = state()
  if st & 4 ~= 0 then
    set_state(st & ~4)
    home()
    clear_area()
  elseif st & 1 == 0 then
    G.screen.draw_field()              -- [85F8]: field into the draw page
    window_open()
  end
end

-- Key wait with the animated cursor (cs:afd4). Each cursor frame flips the pages (the
-- panel is copied to the other page first, cs:1075, the field window is not).
local function wait_key()
  take()
  -- right of the text when it runs past column 56
  cursor = { line = line(), frame = 0, x = TEXT_X + math.max(COLS, col()) * 8 }
  view.flip()
  local auto = tonumber(engine.arg("auto-advance") or "")
  local n, ticks = 0, 0
  while true do
    G.wait_frame()
    G.screen.key_wait_frame()
    n = n + 1
    if G.keys.confirm() or G.keys.cancel() then sound.effect(2); break end
    if auto and n >= auto then break end
    ticks = ticks + 5
    while ticks >= 7 do
      ticks = ticks - 7
      cursor.frame = (cursor.frame + 1) & 7       -- 4 frames, 신4's jewel 8
      view.flip()
    end
  end
  cursor = nil
  view.flip()
  set_state(state() | 4)
end
M.wait_key = wait_key

-- cs:ae93: next line; from line 3 a key wait, then the area below the name is cleared.
local function newline()
  local l = line()
  if l >= 3 then
    wait_key()
    set_state(state() & ~4)
    home()
    clear_area()
  else
    set_pos(l + 1, 0)
  end
end

local function char_delay()
  local speed = r8(0x1a)
  if speed == 0 or colour == 8 or G.keys.cancel_held() then return end
  sound.effect(5)
  G.wait_ticks_partial(speed * 2 + 2)
end

-- cs:adaf: the line is full at column 56. Only the column is looked at, so a two-byte
-- character that starts at column 55 is still written there (up to column 57).
local function emit(code, width)
  local c = col()
  if c >= COLS and not ((HANG[code] or ja.is_hang(code)) and c + width <= HANG_COLS) then newline() end
  portraits.flush()
  local t = lines[line()]
  t[#t + 1] = { col(), code, colour }
  if logging then msglog.mark() end
  set_pos(line(), col() + width)
  if code ~= 0x20 and code ~= 0xa140 then char_delay() end
end

local function emit_string(s)
  local i = 1
  while i <= #s do
    local b = s:byte(i)
    if b >= 0x81 and i < #s then
      emit(b << 8 | s:byte(i + 1), 2)
      i = i + 2
    else
      if b >= 0x20 then emit(b, 1) end
      i = i + 1
    end
  end
end

-- Korean particle after '^': chosen by the final consonant of the previous syllable.
local PARTICLES = {
  ["\xc0\xba"] = { "\xc0\xba", "\xb4\xc2" }, ["\xb4\xc2"] = { "\xc0\xba", "\xb4\xc2" },   -- 은/는
  ["\xc0\xcc"] = { "\xc0\xcc", "\xb0\xa1" }, ["\xb0\xa1"] = { "\xc0\xcc", "\xb0\xa1" },   -- 이/가
  ["\xc0\xbb"] = { "\xc0\xbb", "\xb8\xa6" }, ["\xb8\xa6"] = { "\xc0\xbb", "\xb8\xa6" },   -- 을/를
  ["\xc0\xb8"] = { "\xc0\xb8\xb7\xce", "\xb7\xce" }, ["\xb7\xce"] = { "\xc0\xb8\xb7\xce", "\xb7\xce" },  -- 으로/로
}

local function last_code()
  local t = lines[line()]
  local e = t[#t]
  return e and e[2] or 0
end

local function cstring_at(a) return ja.ds_string(a) end

-- Output of an op 0f string. Colour codes 0x10..0x1F select palette index (code & 15)
-- (int 65h ah=9 keeps al & 0Fh): 0x14 = colour 4, 0x17 = 7, 0x18 = 8.
-- anchors (optional): byte offset in s -> portrait directives reached there. 0x0E ... 0x0E
-- holds portrait directives written into the text itself (engine extension).
-- log: the script's text (op 0f), kept in the message log (msglog.lua).
function M.put(s, anchors, log)
  if not log then ja.check(s) end                       -- script text (log) comes translated (vm.lua)
  logging = log or false
  M.since_control = true
  if G.trace then G.log("text: " .. s:gsub("[\0-\31]", function(c) return string.format("<%02x>", c:byte()) end)) end
  open_for_output()
  local i = 1
  while i <= #s do
    if anchors and anchors[i - 1] then portraits.at_text(anchors[i - 1]) end
    local b = s:byte(i)
    i = i + 1
    if b == 0x01 then newline()
    elseif b == 0x0e then
      local e = s:find("\x0e", i, true) or #s + 1
      portraits.at_text(portraits.parse(s:sub(i, e - 1)))
      i = e + 1
    elseif b == 0x02 then
      -- cs:ae5d
      wait_key(); set_state(state() & ~4); home(); clear_area()
    elseif b == 0x03 then home(); clear_area()
    elseif b == 0x04 then set_state(state() & ~2); home(); clear_area(); portraits.set_speaker(nil)
    elseif b == 0x05 then emit_string(G.place_name(r8(0xb13)))
    elseif b == 0x06 then emit_string(G.item_name(r8(0xb14)))
    elseif b == 0x07 then
      emit_string(tostring(r16(0xb18) | r16(0xb1a) << 16))
      emit_string(cstring_at(0x309c))
    elseif b == 0x08 then emit_string(G.party_name(r8(0xb15)))
    elseif b >= 0x10 and b <= 0x1f then colour = b & 15
    elseif b == 0x5e then
      local nxt = s:sub(i, i + 1)
      if nxt:sub(1, 1) == "1" or nxt:sub(1, 1) == "0" then
        i = i + 1
      else
        local pick = PARTICLES[nxt]
        if pick then
          local fin = font.final(last_code())
          local p = (fin == 0) and pick[2] or pick[1]
          if pick[1] == "\xc0\xb8\xb7\xce" and fin == 8 then p = pick[2] end   -- ㄹ + 로
          emit_string(p)
          i = i + 2
          if nxt == "\xc0\xb8" and s:sub(i, i + 1) == "\xb7\xce" then i = i + 2 end
        end
      end
    elseif b == 0x7c then
      -- half-width conversion off (left over from the Japanese version)
    elseif b >= 0x81 and i <= #s then
      emit(b << 8 | s:byte(i), 2)
      i = i + 1
    elseif b >= 0x20 and b < 0x80 then
      emit(b, 1)
    end
  end
  logging = false
  portraits.flush()
end

-- Puts a string on a line from column c directly (cs:07da), returns nothing.
local function print_line(l, s, c, x)
  x = x or 0
  local i = 1
  while i <= #s do
    local b = s:byte(i)
    if b >= 0x81 and i < #s then
      lines[l][#lines[l] + 1] = { x, b << 8 | s:byte(i + 1), c }
      x = x + 2; i = i + 2
    else
      if b >= 0x20 then lines[l][#lines[l] + 1] = { x, b, c }; x = x + 1 end
      i = i + 1
    end
  end
end

-- op 12 / 13 (cs:af4d): with a pending clear (bit 4) or a closed window the window is
-- opened afresh; the name goes on line 0 the first time, otherwise on the current line
-- (a speaker op without a page wait before it continues in the same window). Speech
-- continues on the next line.
function M.speaker(name, who)
  local st = state()
  if st & 4 ~= 0 then
    window_open()
  elseif st & 1 == 0 then
    G.screen.draw_field()
    window_open()
  end
  local l, x = line(), col()
  if state() & 2 == 0 then
    set_state(state() | 2)
    l, x = 0, 0
  end
  print_line(l, name, 8, x)
  name_line[l] = true
  set_pos(l + 1, 0)
  portraits.set_speaker(who)
end

-- op 15 (cs:af98): name on line 0 in colour 8, speech from line 1 (empty name = narration).
-- shown: the name in the language shown (vm.lua), name: the data's for the portrait.
function M.named(name, shown)
  if state() & 1 == 0 then G.screen.draw_field() end
  window_open()
  print_line(0, shown or name, 8)
  name_line[0] = true
  set_pos(1, 0)
  set_state(state() | 2)
  portraits.set_speaker(portraits.named_speaker(name))
end

-- op 11: page wait; the next output clears the window.
function M.page() wait_key() end

-- op 10 (cs:c8fb): key wait, window closed, field redrawn, status panel (unless ds:0x14
-- bit 0x200), flip, shown page copied to the draw page.
function M.finish()
  wait_key()
  w8(0x1fa7, 2)
  w8(0x8875, 1)
  set_state(0)
  G.screen.mark_all()
  G.screen.draw_field()
  if r16(0x14) & 0x200 == 0 then M.status_panel() end
  view.flip()
  G.screen.copy_shown()
end

-- Panel under the field: "status", "dialogue" or "battle".
function M.panel() return panel end

-- cs:def4: the status panel replaces the dialogue panel.
function M.status_panel()
  set_state(0)
  panel = "status"
  portraits.set_speaker(nil)
end

-- Battle (cs:2792 -> 9cff): the dialogue panel with the battle's own picture on it
-- (battle_ui.lua).
function M.battle_panel()
  set_state(0)
  panel = "battle"
  portraits.set_speaker(nil)
end

-- op 31 (cs:b04e): window cleared and open.
function M.reset() window_open() end

-- Main loop: the window counts as closed at the start of every frame (ds:0x8820 = 0);
-- what was written stays on screen until something writes again.
function M.frame_start() set_state(0) end

-- op 3b (cs:cc6a): menu descriptor ds:0x1F94 (+2 width | count << 8 from the script, +0x11
-- cursor), items printed by cs:cc9d from the script string. Returns the menu result byte:
-- the chosen row, 0xFF when cancelled.
local CHOICE_TEXT = 0xfe00
ui.code[0xcc9d] = function(desc, off)
  ui.print(off, CHOICE_TEXT)
end

-- tips: what each row does, shown while the menu is open (menutips.lua), or nil.
function M.choose(items_string, cursor_byte, width_count, tips)
  take()
  mem.write(CHOICE_TEXT, items_string .. "\0")
  w16(0x1f96, width_count)
  w8(0x1fa5, cursor_byte)
  local saved = ui.swap_list({})
  local row, cancelled = require("menutips").with(tips, 0x1f94, 0x7f, ui.run, 0x1f94)
  ui.swap_list(saved)
  return cancelled and 0xff or row
end

-- op 17 (cs:d0f2): yes / no menu ds:0x1FA8, cursor at "yes". Cancel = "no".
function M.yes_no()
  take()
  w8(0x1fb9, 0)
  local saved = ui.swap_list({})
  local row, cancelled = ui.run(0x1fa8)
  if cancelled then
    w8(0x88a4, 2)
    w8(0x1fb9, 1)
    ui.mark(r16(0x1fa8), 1, r8(0x1faa), 0x1fa8)
    G.wait_ticks_partial(10)
    row = 1
  end
  ui.swap_list(saved)
  return row == 0
end

-- ---------------------------------------------------------------------------------------

function M.draw()
  if panel == "status" then
    G.menus.draw_status_panel()
    return
  end
  if panel == "battle" then
    require("battle_ui").draw_panel()
    return
  end
  local uistyle = require("uistyle")
  local new4 = uistyle.on()                    -- 신4 style: 신4's picture, colours and mark
  if new4 then
    uistyle.dialogue_back()
  else
    gfx.image("DATA12#5", 48, 294, 544, "chain")
    gfx.pattern(TEXT_X, TEXT_Y, AREA_W, AREA_H, r8(0x30a1), r8(0x30a2), r8(0x30a3), r8(0x30a4))
  end
  for l = 0, 3 do
    for _, e in ipairs(lines[l]) do
      local code = e[2]
      local s = code >= 0x100 and string.char(code >> 8, code & 0xff) or string.char(code)
      if new4 then
        gfx.text(TEXT_X + e[1] * 8, TEXT_Y + l * LINE_H, s, e[3], uistyle.text_pattern(e[3]))
      else
        gfx.text(TEXT_X + e[1] * 8, TEXT_Y + l * LINE_H, s, e[3])
      end
    end
  end
  if cursor then
    local y = TEXT_Y + cursor.line * LINE_H
    if new4 then uistyle.next_mark(cursor.x, y, cursor.frame)
    else gfx.tile(CURSOR_SHEET, CURSOR_TILE + (cursor.frame & 3), cursor.x, y) end
  end
  portraits.draw()
end

return M
