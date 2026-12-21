-- Save files (cs:bfa2 .. c399): the game state block ds:0..0xAFF, checksummed and
-- scrambled, one file per slot: SAVE\ED4_Spps.DAT (page pp 00..04, slot s 0..7; the name
-- template is ds:0x1F58). Files are byte-compatible with the DOS release.
--
--   save screen  cs:c06c   (inn, tent; "save" of the field menu with save_anywhere)
--   load screen  cs:c0e0   delete screen  cs:c10a   page list cs:bfa2
--   suspend      cs:614b   (ED4_S99_.DAT, then quit)
--   continue     cs:0065   (start menu: ED4_S99_.DAT, else ED4_S00_.DAT)
--
-- A saved block has ds:0x1C = 1, so loading it keeps the player and the objects where they
-- were (cs:c39a / c4a7), wherever the save was made.
--
-- Remaster option save_anywhere (ini / --save-anywhere 1, system menu): the field menu
-- gets a save entry that opens the save screen.
--
-- Autosave (remaster): ED4_S98_.DAT, written once in every scene entered, when the player
-- first has control there (where the field menu could open, field.lua hero_control); not
-- after loading a save. The load screens show it as a row under the page's eight; the
-- save and delete screens do not.
--
-- Engine-only data of the play (sidecar.lua) goes to a .LTX file beside each save file:
-- written with it, read when it is loaded (none = empty), deleted with it.

local ui = require("ui")
local sidecar = require("sidecar")
local K = require("lang").K

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G

local SIZE = 0xb00
local BUF = 0x88a6            -- file buffer (read: decrypted in place)
local STATES = 0x93a6         -- per row of the shown page: 0 data, 1 read error, 2 none
local DATE = 0x93b0           -- file date of the last read: year-1900, month, day, hour, minute
local PAGE = 0x1e             -- shown page (0..4 in the original)
local LAST = 0x18             -- last slot chosen
local MODE = 0x1f57           -- 1 save screen, 0 load / delete
local PAGE_WINDOW = 0x1f26    -- "page %3d" window, page + 1 at ds:0x1F43
local SLOTS = 0x1f44          -- slot menu: 8 rows, draw cs:c01d, keys cs:c021
local ROW0, ROW_STEP = 0x137d, 0x640
local NAME = 0x1f58           -- "SAVE\ED4_S000.DAT"
local LEVELS = " F%i*2d M%i*2d "   -- start of a row's format ds:0x33B2, four argument words
local AUTO_PAGE, AUTO_ROW = 98, 8   -- autosave: ED4_S98_.DAT, the row under the page's eight
local auto_mine = false             -- the autosave on disk is of the play going on (M.has_auto)
local auto_shown = false            -- the load screen is up: its window has the autosave row

function M.init(game) G = game end

local function dir()
  local d = engine.arg("save-dir") or (engine.exe_dir() .. "SAVE")
  return (d:gsub("[/\\]$", ""))
end

-- cs:c2d8: page digits at ds:0x1F62, slot character at ds:0x1F64 (slot 0x2F gives '_').
local function file_name(page, slot)
  w8(0x1f64, (slot + 0x30) & 0xff)
  w8(0x1f62, 0x30 + page // 10)
  w8(0x1f63, 0x30 + page % 10)
  local s = mem.read(NAME, 0x11)
  return dir() .. "/" .. s:match("\\(.*)$")
end

-- cs:c353 / c377: byte k is shifted by the high byte of 4 * d_k, d_0 = 0x39,
-- d_k+1 = d_k * 0x13 + 0x1D (16 bits).
local function scramble(s, sign)
  local out, dx = {}, 0x39
  for i = 1, #s do
    dx = (dx * 0x13 + 0x1d) & 0xffff
    local ah = ((dx << 2) >> 8) & 0xff
    out[i] = string.char((s:byte(i) + sign * ah) & 0xff)
  end
  return table.concat(out)
end

-- cs:c2ea: ds:0x1C = 1 (saved), check word at 0xAFE: low byte sum, high byte xor of 0..0xAFD.
local function checksum()
  w8(0x1c, 1)
  local dl, dh = 0, 0
  local s = mem.read(0, 0xafe)
  for i = 1, #s do
    local b = s:byte(i)
    dl = (dl + b) & 0xff
    dh = dh ~ b
  end
  w16(0xafe, dl | dh << 8)
end

-- cs:c305: version byte +0x17 = ds:0xB01, "ED4-98" at +0xAF8, check word cancels out.
local function valid(a)
  if r8(a + 0x17) ~= r8(0xb01) then return false end
  if r16(a + 0xaf8) ~= 0x4445 or r16(a + 0xafa) ~= 0x2d34 or r16(a + 0xafc) ~= 0x3839 then return false end
  local dl, dh = r8(a + 0xafe), r8(a + 0xaff)
  for i = 0, 0xafd do
    local b = r8(a + i)
    dl = (dl - b) & 0xff
    dh = dh ~ b
  end
  return dl == 0 and dh == 0
end

-- cs:c236: block written (through the buffer, scrambled), ds:0x1C back to 0.
local function write(page, slot)
  local path = file_name(page, slot)
  checksum()
  mem.write(BUF, scramble(mem.read(0, SIZE), 1))
  engine.make_dir(dir())
  if not engine.write_file(path, mem.read(BUF, SIZE)) then G.log("cannot write " .. path) end
  sidecar.write(path, G.log)
  w8(0x1c, 0)
end

-- cs:c1de: reads a slot into the buffer. 0 = valid data (decrypted, file date at
-- ds:0x93B0), 1 = read error, 2 = no file or not a save.
local function read(page, slot)
  local path = file_name(page, slot)
  local s = engine.read_file(path)
  if not s then return 2 end
  if #s < SIZE then s = s .. string.rep("\0", SIZE - #s) end
  local t = engine.file_time(path)
  local d = t and os.date("*t", t) or { year = 1980, month = 1, day = 1, hour = 0, min = 0 }
  w8(DATE, d.year - 1900); w8(DATE + 1, d.month); w8(DATE + 2, d.day)
  w8(DATE + 3, d.hour); w8(DATE + 4, d.min)
  mem.write(BUF, scramble(s:sub(1, SIZE), -1))
  return valid(BUF) and 0 or 2
end

-- Page and slot of a row of the shown page.
local function row_file(slot)
  if slot == AUTO_ROW then return AUTO_PAGE, 0x2f end
  return r8(PAGE), slot
end

-- cs:bfef: state of a row and the string that shows it.
local function row_text(slot)
  local st = read(row_file(slot))
  w8(STATES + slot, st)
  return st == 0 and 0x33b2 or st == 1 and 0x3399 or 0x3380
end

local function row_off(slot) return ROW0 + ROW_STEP * slot end

-- The autosave's row: "자동" where the others have the levels.
local ROW_COPY = 0xff00                 -- put back after
local function print_auto_row()
  local off, a = row_off(AUTO_ROW), row_text(AUTO_ROW)
  local label = " " .. K("자동")
  ui.print_string(off, label)
  if a ~= 0x33b2 then ui.print(off + 4, a) return end
  local fmt = ui.cstr(a)
  assert(fmt:sub(1, #LEVELS) == LEVELS, "save row format")
  local args = mem.read(a + #fmt + 1 + 8, 0x40)
  local saved = mem.read(ROW_COPY, 0x100)
  mem.write(ROW_COPY, fmt:sub(#LEVELS + 1) .. "\0" .. args)
  ui.print(off + 9, ROW_COPY)
  mem.write(ROW_COPY, saved)
end

-- Number of pages: 5 in the original (cs:c021); remaster option save_pages (ini /
-- --save-pages, default 30, 1..98: 98 and 99 hold the autosave ED4_S98_.DAT and the suspend
-- file ED4_S99_.DAT). Pages 5 and up are ordinary files of the same name pattern; the DOS release lists only 0..4.
local function pages()
  local n = math.tointeger(tonumber(engine.arg("save-pages") or "")) or 30
  return math.max(1, math.min(n, 98))
end

-- cs:bfa2: page window and the eight rows (the load screen: and the autosave's).
function M.page_list()
  if r8(PAGE) >= pages() then w8(PAGE, 0) end
  w8(0x1f43, r8(PAGE) + 1)
  ui.draw_info(PAGE_WINDOW)
  for slot = 0, 7 do ui.print(row_off(slot), row_text(slot)) end
  if auto_shown then print_auto_row() end
end

-- fn() with the autosave's row in the page window and the slot menu.
local function with_auto_row(fn)
  local window_rows, menu_rows = r8(PAGE_WINDOW + 3), r8(SLOTS + 3)
  w8(PAGE_WINDOW + 3, window_rows + 1)
  w8(SLOTS + 3, menu_rows + 1)
  auto_shown = true
  local result = fn()
  auto_shown = false
  w8(PAGE_WINDOW + 3, window_rows)
  w8(SLOTS + 3, menu_rows)
  return result
end

-- cs:c01d: slot menu draw = page list.
ui.code[0xc01d] = function() M.page_list() end

-- cs:c021: decide only on a row with data (any row on the save screen); left / right
-- change the page (0..pages-1, wrapping) and redraw.
ui.code[0xc021] = function(desc, al)
  if al & 0x20 ~= 0 then
    if r8(STATES + r8(desc + 0x11)) ~= 0 and r8(MODE) ~= 1 then return false, 0 end
    return false, al
  end
  if al & 0x0c == 0 then return false, 0 end
  local p = r8(PAGE)
  if al & 8 ~= 0 then
    p = p + 1
    if p >= pages() then p = 0 end
  else
    p = p - 1
    if p < 0 then p = pages() - 1 end
  end
  w8(PAGE, p)
  return true
end

-- cs:c016
local function choose(mode)
  w8(MODE, mode)
  return ui.loop(SLOTS)
end

local function redraw_row(slot)
  ui.clear_line(row_off(slot), 0x25)
  ui.print(row_off(slot), row_text(slot))
end

-- cs:c2c2: place name of the scene (DATA12 #8 entry of header word 16) to ds:0x678. The
-- save list has room for 13 bytes of it: of a longer name only the last word.
local function store_place_name()
  local name = G.place_name(G.header(16))
  if #name > 13 then name = name:match("[^ ]+$") end
  mem.write(0x678, name .. "\0")
end

-- cs:c06c: save screen.
function M.save_screen()
  M.page_list()
  w8(SLOTS + 0x11, r8(LAST))
  local _, cancelled = choose(1)
  if cancelled then return false end
  local slot = r8(SLOTS + 0x11)
  w8(LAST, slot)
  store_place_name()
  G.party.sync()
  write(0, 0x2f)
  write(r8(PAGE), slot)
  redraw_row(slot)
  return true
end

-- Block in the buffer becomes the game state; the scene is loaded again (cs:c1cc, 10fe,
-- then cs:f2e0).
local function resume()
  mem.write(0, mem.read(BUF, SIZE))
  G.party.build()
  G.restart_scene()
end

-- cs:c0e0: load screen.
function M.load_screen()
  local chosen = with_auto_row(function()
    M.page_list()
    w8(SLOTS + 0x11, r8(LAST))
    local _, cancelled = choose(0)
    return not cancelled
  end)
  if not chosen then return end
  local page, slot = row_file(r8(SLOTS + 0x11))
  if read(page, slot) ~= 0 then return end
  sidecar.read(file_name(page, slot), G.log)
  auto_mine = page == AUTO_PAGE
  resume()
end

-- Is there something for continue (valid suspend data or copy of the last save)?
function M.can_continue()
  return read(99, 0x2f) == 0 or read(0, 0x2f) == 0
end

-- Start menu "load" (Lantern): the load screen. True when a state was loaded (the game
-- then starts from it as from continue), false when cancelled.
function M.title_load()
  -- the cursor on the newest save, on the autosave when there is no other
  local newest
  for page = 0, pages() - 1 do
    for slot = 0, 7 do
      local t = engine.file_time(file_name(page, slot))
      if t and (not newest or t > newest[1]) then newest = { t, page, slot } end
    end
  end
  if newest then w8(PAGE, newest[2]); w8(LAST, newest[3]) end
  return with_auto_row(function()
    M.page_list()
    local only_auto = not newest and r8(STATES + AUTO_ROW) == 0
    w8(SLOTS + 0x11, only_auto and AUTO_ROW or r8(LAST))
    while true do
      local _, cancelled = choose(0)
      if cancelled then return false end
      local page, slot = row_file(r8(SLOTS + 0x11))
      if read(page, slot) == 0 then
        sidecar.read(file_name(page, slot), G.log)
        mem.write(0, mem.read(BUF, SIZE))
        auto_mine = page == AUTO_PAGE
        return true
      end
    end
  end)
end

-- cs:c10a: delete screen; repeats until cancelled.
function M.delete_screen(yes_no)
  M.page_list()
  w8(SLOTS + 0x11, r8(LAST))
  while true do
    local _, cancelled = choose(0)
    if cancelled then return end
    local slot = r8(SLOTS + 0x11)
    if yes_no(0x398b, 0) then
      engine.remove_file(file_name(r8(PAGE), slot))   -- cs:c25b
      sidecar.remove(file_name(r8(PAGE), slot))
    end
    redraw_row(slot)
  end
end

-- cs:6199: suspend data ED4_S99_.DAT.
function M.suspend()
  store_place_name()
  G.party.sync()
  write(99, 0x2f)
end

-- Autosave. scene_entered: a scene has been loaded (loaded = from a save); player_control:
-- the player can act. A headless run writes it only to a folder given with --save-dir, so
-- that tests run with the play folder's program leave the player's autosave alone.
local auto_due = false
function M.scene_entered(loaded)
  auto_due = not loaded and (not engine.headless() or engine.arg("save-dir") ~= nil)
end
function M.player_control()
  if not auto_due then return end
  auto_due = false
  store_place_name()
  G.party.sync()
  write(AUTO_PAGE, 0x2f)
  auto_mine = true
end

-- The window after GAME OVER (battle.lua) offers the autosave only when it is of the play
-- going on: written since it began or was loaded, or loaded itself. Another save loaded
-- and no scene entered since: the file may be of any play.
function M.has_auto()
  return auto_mine and read(AUTO_PAGE, 0x2f) == 0
end

-- The play is over (main.lua, on the way to the start menu).
function M.forget_auto() auto_mine = false end

-- The autosave put into ds as from the start menu's load screen; false when it cannot be read.
function M.load_auto()
  if read(AUTO_PAGE, 0x2f) ~= 0 then return false end
  sidecar.read(file_name(AUTO_PAGE, 0x2f), G.log)
  mem.write(0, mem.read(BUF, SIZE))
  auto_mine = true
  G.party.build()
  return true
end

-- Every save on disk (pages 0 .. pages() - 1, the copy of the last save, the suspend
-- data, the autosave) that holds a valid state: fn(state ds:0..0xAFF as a string, path of the file).
-- For the books of every play (bookarchive.lua); the file buffer is used, ds:0 is not.
function M.each_save(fn)
  local list = { { 0, 0x2f }, { 99, 0x2f }, { AUTO_PAGE, 0x2f } }
  for page = 0, pages() - 1 do
    for slot = 0, 7 do list[#list + 1] = { page, slot } end
  end
  for _, ps in ipairs(list) do
    if read(ps[1], ps[2]) == 0 then fn(mem.read(BUF, SIZE), file_name(ps[1], ps[2])) end
  end
end

M.dir = dir
function M.make_dir() engine.make_dir(dir()) end

-- Path of a save file; slot 0x2F is the '_' file (ED4_S00_ = copy of the last save,
-- ED4_S99_ = suspend data, ED4_S98_ = autosave).
M.path = file_name

-- Engine start with the "continue" choice of the start menu (cs:0065 .. 009d): the suspend
-- data if valid (then deleted, cs:c25b), else the copy of the last save; with neither the
-- state stays the new-game one.
function M.continue()
  if read(99, 0x2f) == 0 then
    mem.write(0, mem.read(BUF, SIZE))
    sidecar.read(file_name(99, 0x2f), G.log)
    engine.remove_file(file_name(99, 0x2f))
    sidecar.remove(file_name(99, 0x2f))
  elseif read(0, 0x2f) == 0 then
    mem.write(0, mem.read(BUF, SIZE))
    sidecar.read(file_name(0, 0x2f), G.log)
  else
    sidecar.reset()
  end
end

-- Start-up load (--load FILE: a save file name in the save folder, or a path).
function M.load_file(name)
  local path = name:find("[/\\]") and name or dir() .. "/" .. name
  local s = engine.read_file(path)
  if not s then error("cannot read " .. path) end
  if #s < SIZE then s = s .. string.rep("\0", SIZE - #s) end
  mem.write(BUF, scramble(s:sub(1, SIZE), -1))
  if not valid(BUF) then error(path .. " is not a save file") end
  mem.write(0, mem.read(BUF, SIZE))
  sidecar.read(path, G.log)
end

return M
