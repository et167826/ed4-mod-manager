-- Start menu: the program ED4.EXE runs first (DATA10 #1, ds = cs). It clears the screen
-- to black, sets its own palette (ds:0x2C46, faded in by cs:1e37) and shows one menu
-- window (descriptor ds:0x2894) drawn with the same frame, formatter and menu loop as the
-- engine's (cs:0290 / 00cd), so the engine's ui module draws it from the program's bytes.
--
--   row 0  continue       engine started with the choice 0 (cs:1267 -> DATA11 #0); here
--                         "이어서 시작한다.": the suspend data, else the copy of the last
--                         save (lua/save.lua continue), enabled when one of them is there
--   row 1  new game       engine started with the choice 1; here "게임을 불러온다.": the
--                         load screen to pick a save (lua/save.lua title_load)
--   row 2  (blank)        disk utility of floppy installs (cs:18a4), enabled only there;
--                         here "처음부터 시작한다.", the original's row 1: the opening
--                         (DATA_H #0, lua/opening.lua), then the game in A#55
--   row 3  (Lantern)      "도감을 본다.": the job, monster and item books of every play
--                         (lua/bookarchive.lua); a row put in, the window one row taller
--   row 4  settings       sound / display hardware settings in the original (cs:1345);
--                         here Lantern's settings screen (lua/settings.lua)
--   row 5  exit           quit
--
-- A row can be chosen only while its colour byte is 0x17 (key handler cs:1323; the
-- pointers to the five colour bytes are the word table ds:0x1F5A).
--
-- 신4 screen style (lua/uistyle.lua): the 신4 title picture with the rows as its menu words;
-- the window is still run by the menu loop, put below the screen (its rows not drawn).
local K, F = require("lang").K, require("lang").F
local ui = require("ui")
local uistyle = require("uistyle")
local sound = require("sound")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local HIDDEN = 440 * 80 + 30 -- VRAM offset under the screen

local PROGRAM = "DATA10#1"
local DESC = 0x2894          -- menu descriptor in the program
local ROW_COLOURS = 0x1f5a   -- word table: address of each row's colour byte
local PALETTE = 0x2c46       -- 16 x (B, R, G)
local KEYS = 0x1323          -- descriptor +8
local AFTER_DRAW = 0x1788    -- descriptor +0E (window copy between the VRAM pages)
local AT = 0xfe00            -- where the descriptor is put in the engine's ds
local ENABLED, DISABLED = 0x17, 0x1a
local MUSIC = 0xa004         -- cs:0088: track 1, looped; the original plays it whatever the
                             -- system menu's BGM switch, as here
local BOOKS_ROW = 3
local BOOKS = 0xfd00         -- the books' menu (descriptor, then the texts of its rows)

local function u16(s, a) return s:byte(a + 1) | s:byte(a + 2) << 8 end

-- int 65h ah=7 brightness 0..0xFF; cs:1e37 steps it up by ds:0x2C45 every timer tick,
-- cs:1e0e down.
local function set_level(level) view.brightness((level * 16 + 127) // 255) end

local function fade(G, step)
  local level = step > 0 and 0 or 0xff
  while true do
    local nxt = level + step
    if nxt < 0 or nxt > 0xff then break end
    level = nxt
    set_level(level)
    G.wait_ticks_partial(1)
  end
  set_level(step > 0 and 0xff or 0)
end

-- cs:1539: the cursor starts on "continue" when SAVE\ED4_S00_.DAT has a nonzero file date
-- or SAVE\ED4_S99_.DAT does, otherwise on "new game". Here "continue" (row 0) is enabled
-- and the cursor put on it when one of them holds a valid save.
local function can_continue(G) return G.save.can_continue() end

-- 도감을 본다.: a menu of the five books beside the row, each opened as the book of every
-- play; back to it when a book is closed, to the start menu when it is cancelled.
local function books(G)
  local words = { "의뢰 도감", "몬스터 도감", "아이템 도감", "마법 및 육성 도감", "용어 사전" }
  local open = { G.questbook.open_every, G.monbook.open_every, G.itembook.open_every,
                 G.magicbook.open_every, G.glossary.open_every }
  local text = BOOKS + 0x40
  local args = {}
  for i, w in ipairs(words) do
    mem.write(text + 0x18 * (i - 1), K(w) .. "\0")
    args[i] = text + 0x18 * (i - 1)
  end
  -- beside the title window, its first row level with the books' row; as wide as the
  -- longest row plus two (the last character clear of the right frame)
  local off = r16(AT) + BOOKS_ROW * 0x640 + r8(AT + 2) + 3
  if uistyle.on() then                     -- beside the books' word, its rows level with it
    local p = uistyle.title_rows()[BOOKS_ROW]
    off = (p[2] - 8) * 80 + (p[1] + uistyle.title_rows().cell[1] - 16) // 8
  end
  local width = 0
  for _, w in ipairs(words) do width = math.max(width, #K(w)) end
  width = width + 2
  -- keys: up / down / decide / cancel (0x63)
  mem.write(BOOKS, string.pack("<I2BBBBI2I2I2I2I2BBB", off, width, #words, 0, 0x63,
    0, 0, 0, 0, 0, 0, 0, 0) .. ("%s\1"):rep(#words - 1) .. "%s\0"
    .. string.pack("<" .. ("I2"):rep(#words), table.unpack(args)))
  while true do
    ui.clear()
    ui.draw_menu(AT)
    ui.mark(AT, BOOKS_ROW, r8(AT + 2))
    local k, cancelled = ui.run(BOOKS)
    if cancelled then return end
    G.bookarchive.load()
    ui.clear()
    M.words = false
    open[k + 1]()
    M.words = true
  end
end

-- Returns "continue", "new" or "quit".
function M.run(G)
  local prog = res.get(PROGRAM)
  if not prog then error(PROGRAM .. " missing") end
  local step = prog:byte(0x2c45 + 1)

  -- The menu's descriptor and the places of its rows' colour bytes, in the language shown
  -- (made again when the settings screen changed it)
  local function make_desc()
    local stop = prog:find("\0", DESC + 0x13 + 1, true)
    local desc = prog:sub(DESC + 1, stop)
    -- row 4 "DOS로 나간다." -> "게임을 종료한다." (the program leaves the game, not to DOS);
    -- after the last row's colour byte, so the colour byte table stays valid
    desc = desc:gsub("DOS\xb7\xce \xb3\xaa\xb0\xa3\xb4\xd9%.",
      K("게임을 종료한다."), 1)
    -- row 3 "동작환경의 설정" -> "환경을 설정한다." (Lantern's settings screen, lua/settings.lua);
    -- one byte longer, so the colour bytes after it move: their places are found again
    -- below instead of taken from the table ds:0x1F5A
    desc = desc:gsub("\xb5\xbf\xc0\xdb\xc8\xaf\xb0\xe6\xc0\xc7 \xbc\xb3\xc1\xa4",
      K("환경을 설정한다."), 1)
    -- rows 0..2: 이어서 시작한다. / 게임을 불러온다. / 처음부터 시작한다.; the colour bytes
    -- after row 0 move (found again below)
    -- row 1 "처음부터 시작한다." -> "게임을 불러온다." (the load screen)
    desc = desc:gsub("\xc3\xb3\xc0\xbd\xba\xce\xc5\xcd \xbd\xc3\xc0\xdb\xc7\xd1\xb4\xd9%.",
      K("게임을 불러온다."), 1)
    -- row 0 "로드하여 계속한다." -> "이어서 시작한다." (the suspend data or the last save)
    desc = desc:gsub("\xb7\xce\xb5\xe5\xc7\xcf\xbf\xa9 \xb0\xe8\xbc\xd3\xc7\xd1\xb4\xd9%.",
      K("이어서 시작한다."), 1)
    -- row 2 (blank) -> "처음부터 시작한다." (a new game)
    desc = desc:gsub("\t\t\t\t   ", K("처음부터 시작한다."), 1)
    local function find_colours()
      local c = { u16(prog, ROW_COLOURS) - DESC }       -- row 0 at the start of the text
      for i = c[1] + 1, #desc do
        if desc:byte(i) == 1 then c[#c + 1] = i end     -- byte after a row break
      end
      return c
    end
    local colours = find_colours()
    -- the books' row before the settings row (its row break at 1-based index colours[4]);
    -- one row more (+3), the window half a row (10 lines) higher
    local at = colours[BOOKS_ROW + 1]
    desc = desc:sub(1, at - 1) .. "\1" .. string.char(ENABLED) .. K("도감을 본다.")
      .. desc:sub(at)
    desc = string.pack("<I2", u16(desc, 0) - 0x320) .. desc:sub(3, 3)
      .. string.char(desc:byte(4) + 1) .. desc:sub(5)
    colours = find_colours()
    return desc, colours
  end
  local desc, colours = make_desc()
  local SAVED = 0x100                       -- the descriptor in either language
  local saved = mem.read(AT, SAVED)
  mem.write(AT, desc)
  local function colour_at(row) return AT + colours[row + 1] end
  local place = r16(AT)
  -- the window where the menu words are not drawn instead (신4 style), else in its place
  local function put_window() w16(AT, uistyle.on() and HIDDEN or place) end
  put_window()
  M.new4_state = function()
    local enabled = {}
    for i = 0, 5 do enabled[i] = r8(colour_at(i)) == ENABLED end
    return { words = M.words, cursor = r8(AT + 0x11), enabled = enabled }
  end
  M.showing, M.words = true, true
  local cont = can_continue(G)
  w8(colour_at(0), cont and ENABLED or DISABLED)
  w8(colour_at(2), ENABLED)
  w8(AT + 0x11, cont and 0 or 2)

  local old_keys, old_after = ui.code[KEYS], ui.code[AFTER_DRAW]
  ui.code[KEYS] = function(d, al)
    if al & 0x20 == 0 then return false, 0 end
    if r8(colour_at(r8(d + 0x11))) ~= ENABLED then return false, 0 end
    return false, 0x20
  end
  ui.code[AFTER_DRAW] = function() end

  for i = 0, 15 do
    local a = PALETTE + 3 * i + 1
    scene.set_color(i, prog:byte(a), prog:byte(a + 1), prog:byte(a + 2))
  end
  G.title = true
  set_level(0)
  sound.select(MUSIC)                       -- cs:0088
  ui.clear()
  ui.draw_menu(AT)
  fade(G, step)
  sound.play()                              -- cs:1237: once the menu has faded in
  local row
  local loaded = false
  while true do
    row = ui.loop(AT)
    if row == 1 then
      ui.clear()
      M.words = false
      loaded = G.save.title_load()
      M.words = true
      ui.clear()
      if loaded then break end
      ui.draw_menu(AT)
    elseif row == 0 then
      loaded = true
      G.save.continue()
      break
    elseif row == BOOKS_ROW then
      books(G)
      ui.clear()
      ui.draw_menu(AT)
    elseif row ~= BOOKS_ROW + 1 then break
    else
      M.words = false
      require("settings").run(G)
      M.words = true
      -- the language may have been changed: the rows again, with their states and the cursor
      local cursor, states = r8(AT + 0x11), {}
      for i = 0, 5 do states[i] = r8(colour_at(i)) end
      desc, colours = make_desc()
      assert(#desc <= SAVED, "start menu text too long")
      mem.write(AT, desc)
      for i = 0, 5 do w8(colour_at(i), states[i]) end
      w8(AT + 0x11, cursor)
      put_window()                          -- the screen style may have been changed
      ui.clear()
      ui.draw_menu(AT)
    end
  end
  sound.stop()                              -- cs:0098: before the fade out
  fade(G, -step)
  M.showing = false

  ui.clear()
  ui.code[KEYS], ui.code[AFTER_DRAW] = old_keys, old_after
  mem.write(AT, saved)
  G.title = false
  view.brightness(16)

  if row == 0 or row == 1 then
    G.party.build()
    return "continue"
  elseif row == 2 then
    require("sidecar").reset()                -- a new play: no engine-only data
    return "new"
  end
  return "quit"
end

return M
