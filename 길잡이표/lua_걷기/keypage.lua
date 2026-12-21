-- Key page (remaster): the shortcut keys of lua/keys.lua in one window, opened from the
-- field menu (그 외 -> 시스템 -> 키 설정) and from the settings screen of the start menu
-- (lua/settings.lua). Each function has two keys, the second may be empty; left / right
-- choose the column. Enter on a row waits for the new key (Esc = leave it as it is, the
-- second key itself = empty); a key another function has is exchanged with it, so that each
-- always has a key of its own. Decide and cancel have their fixed keys in the first column.
-- Written to lantern.ini at once. The last line of the window says what to press and what
-- happened.

local ui = require("ui")
local sound = require("sound")

local M = {}
local r8, w8 = mem.r8, mem.w8
local K, F = require("lang").K, require("lang").F
local DESC = 0xf800              -- menu descriptor in ds (put back after)
local DRAW, SIDE = 0xffd8, 0xffd6     -- ui.code ids (no code of the original there)
local WIDTH, LABEL, COLUMN = 54, 22, 16   -- window width, name and key columns in bytes
local VISIBLE = 16               -- rows shown at a time
local LINE = 0x640               -- VRAM step of a text line
local HELP = "Enter 바꾸기   ←→ 키 1·키 2   Esc 돌아가기"
local ON, OFF, WAIT = "\x16", "\x17", "\x16"     -- colour codes: the chosen column, the other, "..."

local function pad(s, w) return s .. (" "):rep(math.max(1, w - #s)) end

function M.run(G)
  local keys = G.keys
  local list = keys.SHORTCUTS
  local rows = #list + 2                                   -- + defaults, back
  -- the window: a line of column heads, the rows shown, the line of notes
  local h = (VISIBLE + 2) * 20 + 8
  local off = math.max(0, (400 - h) // 2) * 80 + (80 - (WIDTH + 2)) // 2
  local note, warn = K(HELP), false                        -- the last line, CP949
  local waiting                                            -- row whose new key is awaited
  local column = 1

  local saved, old, old_side = mem.read(DESC, 0x14), ui.code[DRAW], ui.code[SIDE]
  local under = ui.save_area(off, WIDTH, VISIBLE + 2)
  ui.code[DRAW] = function(desc, di)
    ui.window(off, WIDTH, VISIBLE + 2)
    local colour = ui.colour
    local function line(i, s, c)
      ui.colour = c or 7
      ui.print_string(di + i * LINE, s)
    end
    local function cells(name, one, two)
      return OFF .. pad(name, LABEL) .. (column == 1 and ON or OFF) .. pad(one, COLUMN)
        .. (column == 2 and ON or OFF) .. two
    end
    line(-1, cells(K("동작"), K("키 1"), K("키 2")))
    for k = 1, VISIBLE do
      local i = r8(desc + 0x10) + k
      local s = list[i]
      if s then
        local t = { keys.key_text(s.id, 1), keys.key_text(s.id, 2) }
        if waiting == i then t[column] = WAIT .. "..." end
        line(k - 1, cells(K(s.label), t[1], t[2]))
      else line(k - 1, i == rows and K("돌아간다.") or K("기본값으로 되돌리기")) end
    end
    line(VISIBLE, note, warn and 2 or 6)
    ui.colour = colour
    -- scroll marks on the border, left out for a menu without a frame of its own
    w8(desc + 0x12, 0); ui.scroll_marks(desc); w8(desc + 0x12, 1)
  end
  ui.code[SIDE] = function(_, al)
    if al & 0x0c == 0 then return false, 0 end
    column = al & 4 ~= 0 and 1 or 2
    sound.effect(2)
    return true
  end
  -- the menu (layout of ui.lua): no frame of its own (+12 bit 0), the window above has more
  -- lines than the menu has rows
  mem.write(DESC, string.pack("<I2BBBBI2I2I2I2I2BBBB", off + LINE, WIDTH, VISIBLE, rows - VISIBLE, 0x63, DRAW, SIDE,
    0, 0, 0, 0, 0, 1, 0))
  ui.draw_menu(DESC)

  local function say(s, w) note, warn = s, w or false end
  local function new_key(i)
    local s = list[i]
    if column == 1 and s.fixed then
      say(K("결정·취소의 키 1은 고정입니다."), true)
      return
    end
    waiting = i
    say(column == 2 and keys.key_of(s.id, 2) and K("새 키 입력   같은 키 = 비움   Esc 취소")
      or K("새 키를 누르십시오.   Esc 취소"))
    ui.draw_menu(DESC)
    keys.capture(true)
    G.wait_frame()                                         -- past the Enter of the row
    while true do
      if keys.cancel() then
        sound.effect(4)
        say(K(HELP))
        break
      end
      local k = keys.captured()
      local what, other
      if k then what, other = keys.bind(s.id, column, k) end
      if k == false or what == "only" then
        sound.effect(4)
        say(k == false and K("이미 고정된 키입니다.   Esc 취소")
          or F("%s의 하나뿐인 키입니다.   Esc 취소", K(other.label)), true)
        ui.draw_menu(DESC)
      elseif k then
        sound.effect(3)
        say(other and F("바꿈: %s = %s, %s", K(other.label), keys.key_text(other.id, 1), keys.key_text(other.id, 2))
          or K(HELP))
        while keys.key_held(k) do G.wait_frame() end       -- not the shortcut at once
        break
      end
      G.wait_frame()
    end
    keys.capture(false)
    waiting = nil
  end

  while true do
    local row, cancelled = ui.loop(DESC)
    if cancelled or row == rows - 1 then break end
    if row == #list then
      keys.bind_defaults()
      say(K("모두 기본값으로 되돌렸습니다."))
    else
      new_key(row + 1)
    end
    ui.draw_menu(DESC)
  end

  ui.code[DRAW], ui.code[SIDE] = old, old_side
  mem.write(DESC, saved)
  ui.restore_area(under)
end

return M
