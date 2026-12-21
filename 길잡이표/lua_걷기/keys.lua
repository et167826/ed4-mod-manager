-- Input: keyboard (or a scripted key sequence for headless tests) -> the engine's input
-- byte ds:0x88A2 (1 up, 2 down, 4 left, 8 right, 0x20 decide, 0x40 cancel / menu).
--
-- Decide and cancel count only on the tick the key goes down.
--
-- Shortcut keys (SHORTCUTS) can be changed on the key page (lua/keypage.lua) and are kept
-- in lantern.ini as key_<name>=<key> (SDL scancode names: "M", "F9", "Keypad 0"; mouse
-- buttons "Mouse Left", "Mouse Right", "Mouse Middle", "Mouse X1", "Mouse X2") and
-- key_<name>2=<key>, a second key for the same ("none" = empty); never the same key for two.
-- The walking keys are fixed; decide and cancel have fixed keys and a second one to choose,
-- at first the left and the right mouse button.
--
-- Key script (--keys): space separated tokens, one tick each unless a count is given:
--   w30            nothing pressed for 30 ticks
--   right*5        hold right for 5 ticks       (keys: up down left right enter esc,
--                  f12 f11 tab = the speed keys, see engine.set_speed)
--   up+left*3      several keys at once
--   m  q           minimap / job window key
--   v              map browser key
--   j              job book key
--   b              monster book key
--   i              item book key
--   k              magic book key
--   log            message log key (msglog.lua)
--   glossary       glossary key (glossary.lua)
--   warp           warp key (keypad 0)
--   coords         position line key (keypad .)
--   key:Keypad_5   a key of the keyboard by its name ('_' = space) for one tick: whatever it
--                  is bound to, or the key page's new key; the names above press the
--                  function, on whatever key it is (key:Mouse_Left = a mouse button)
--   f9             graphics switch key (gfxswitch.lua)
--   f8             walk view key (walkview.lua)
--   f7             tile report key (tilereport.lua)
--   pgup  pgdn     PageUp / PageDown (coordinate entry, coords.lua; message log; menus, ui.lua page_key)
--   enter          press decide for one tick
--   wup  wdn       one notch of the mouse wheel up / down (menus, ui.lua M.key; message log,
--                  glossary, map browser), wdn*3 = a notch each tick for 3 ticks
--   shot:a.bmp     save a screenshot of this tick's picture
--   burst:N:pre    N ticks with nothing pressed, a screenshot each tick (pre1.bmp ... preN.bmp)

local M = {}

local NAMES = {
  up = { "up", "keypad 8" }, down = { "down", "keypad 2" }, left = { "left", "keypad 4" },
  right = { "right", "keypad 6" }, enter = { "return", "space", "z", "keypad enter" },
  esc = { "escape", "x", "backspace" },
  pgup = { "pageup" }, pgdn = { "pagedown" },   -- ±10 in the coordinate entry (coords.lua), pages of lists (ui.lua)
}

-- Shortcuts in the order of the key page: id (pressed_key name, key script token),
-- lantern.ini key, default key, label; fixed = the keys of NAMES are its first, shown as this.
local SHORTCUTS = {
  { id = "enter", ini = "key_confirm", fixed = "Enter", second = "Mouse Left", label = "결정" },
  { id = "esc", ini = "key_cancel", fixed = "Esc", second = "Mouse Right", label = "취소" },
  { id = "m", ini = "key_minimap", default = "M", label = "미니맵" },                   -- corner.lua
  { id = "q", ini = "key_job", default = "Q", label = "받은 의뢰" },                    -- corner.lua
  { id = "v", ini = "key_map", default = "V", label = "전체 지도" },                    -- mapview.lua
  { id = "j", ini = "key_job_book", default = "J", label = "의뢰 도감" },               -- questbook.lua
  { id = "b", ini = "key_monster_book", default = "B", label = "몬스터 도감" },         -- monbook.lua
  { id = "i", ini = "key_item_book", default = "I", label = "아이템 도감" },            -- itembook.lua
  { id = "k", ini = "key_magic_book", default = "K", label = "마법 및 육성 도감" },     -- magicbook.lua
  { id = "log", ini = "key_message_log", default = "L", label = "메시지 로그" },        -- msglog.lua
  { id = "glossary", ini = "key_glossary", default = "G", label = "용어 사전" },        -- glossary.lua
  { id = "warp", ini = "key_warp", default = "Keypad 0", label = "워프" },              -- field_menu.lua
  { id = "coords", ini = "key_coords", default = "Keypad .", label = "좌표 표시" },     -- coords.lua
  { id = "f9", ini = "key_graphics", default = "F9", label = "그래픽 바꾸기" },         -- gfxswitch.lua
  { id = "f8", ini = "key_walk_view", default = "F8", label = "걷기 표시" },            -- walkview.lua
  { id = "f7", ini = "key_tile_report", default = "F7", label = "타일 조사" },          -- tilereport.lua
  { id = "f12", ini = "key_speed_up", default = "F12", label = "게임 속도 올리기" },    -- M.tick
  { id = "f11", ini = "key_speed_down", default = "F11", label = "게임 속도 내리기" },  -- M.tick
  { id = "tab", ini = "key_boost", default = "Tab", label = "부스트(누르는 동안)" },    -- M.tick
}
M.SHORTCUTS = SHORTCUTS
local FIXED, SHORTCUT = {}, {}                -- by id
for _, s in ipairs(SHORTCUTS) do (s.fixed and FIXED or SHORTCUT)[s.id] = s end

-- Keys a shortcut can be put on, by lower-case name: every key here that no fixed
-- function above has.
local BINDABLE, RESERVED = {}, {}
do
  for _, names in pairs(NAMES) do for _, k in ipairs(names) do RESERVED[k] = true end end
  local function add(k) if not RESERVED[k:lower()] then BINDABLE[k:lower()] = k end end
  for c in ("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-=[]\\;'`,./"):gmatch(".") do add(c) end
  for n = 1, 12 do add("F" .. n) end
  for n = 0, 9 do add("Keypad " .. n) end
  for c in (".+-*/"):gmatch(".") do add("Keypad " .. c) end
  for _, k in ipairs({ "Tab", "Insert", "Delete", "Home", "End", "Left Shift", "Right Shift",
                       "Left Ctrl", "Right Ctrl", "Mouse Left", "Mouse Right", "Mouse Middle",
                       "Mouse X1", "Mouse X2" }) do add(k) end
end

-- key[1][id], key[2][id] = the two keys of a function now; the first of a fixed function is
-- nil (its keys are NAMES), the second of any may be.
local key = { {}, {} }

local function second_ini(s) return s.ini .. "2" end
local function ini_key(name)                  -- a key, false for "none", nil
  local v = (engine.arg((name:gsub("_", "-"))) or ""):lower()
  if v == "none" then return false end
  return BINDABLE[v]
end

-- The keys of lantern.ini. A line that names no usable key, or one taken by a line before
-- it, is passed over: a first key gets its default, or when that is taken too a default
-- nobody has; a second key its default (decide and cancel have one) when nobody has it.
local function load_keys()
  local taken = {}
  local function take(slot, s, k)
    if k and not taken[k] and not key[slot][s.id] then key[slot][s.id] = k; taken[k] = true end
  end
  for _, s in ipairs(SHORTCUTS) do if not s.fixed then take(1, s, ini_key(s.ini)) end end
  for _, s in ipairs(SHORTCUTS) do take(2, s, ini_key(second_ini(s))) end
  for _, s in ipairs(SHORTCUTS) do if not s.fixed then take(1, s, s.default) end end
  for _, s in ipairs(SHORTCUTS) do
    for _, d in ipairs(SHORTCUTS) do if not s.fixed then take(1, s, d.default) end end
  end
  for _, s in ipairs(SHORTCUTS) do
    if ini_key(second_ini(s)) ~= false then take(2, s, s.second) end
  end
end
load_keys()

local MOUSE_TEXT = { ["Mouse Left"] = "마우스 왼쪽", ["Mouse Right"] = "마우스 오른쪽",
  ["Mouse Middle"] = "마우스 가운데", ["Mouse X1"] = "마우스 옆 1", ["Mouse X2"] = "마우스 옆 2" }

-- The key of function id (slot 1 or 2, default 1) as game text (CP949), "-" for none.
function M.key_text(id, slot)
  local k = key[slot or 1][id]
  if not k then return (slot or 1) == 1 and FIXED[id] and FIXED[id].fixed or "-" end
  if MOUSE_TEXT[k] then return require("lang").K(MOUSE_TEXT[k]) end
  local n = k:match("^Keypad (.*)$")
  return n and require("lang").F("숫자패드 %s", n) or k
end
-- The first key of shortcut id as game text (CP949), short: "Keypad 1" -> 숫자1.
function M.key_short(id)
  local n = key[1][id]:match("^Keypad (.*)$")
  return n and require("lang").K("숫자") .. n or M.key_text(id)
end

function M.key_of(id, slot) return key[slot or 1][id] end

local function set_key(s, slot, k)
  if key[slot][s.id] == k then return end
  key[slot][s.id] = k
  require("settings").ini_set(slot == 1 and s.ini or second_ini(s), k or "none")
end

-- Puts function `id` on key `k` (a name captured() gave) as its first or second key. Its
-- second key pressed again takes that key away. When another place has the key the two
-- change keys; with nothing to give for it (an empty second key) a first key taken is
-- followed by the second of the same function, and the only key of a function is not taken.
-- Returns what happened ("cleared", "only", or nil) and the other function, if any.
function M.bind(id, slot, k)
  local mine, other, from
  for _, s in ipairs(SHORTCUTS) do
    if s.id == id then mine = s end
    for n = 1, 2 do
      if key[n][s.id] == k and not (s.id == id and n == slot) then other, from = s, n end
    end
  end
  local had = key[slot][id]
  if had == k then
    if slot == 1 then return nil end
    set_key(mine, 2, nil)
    return "cleared"
  end
  if other then
    if had or from == 2 then set_key(other, from, had)
    elseif key[2][other.id] then
      set_key(other, 1, key[2][other.id])
      set_key(other, 2, nil)
    else return "only", other end
  end
  set_key(mine, slot, k)
  return nil, other
end

function M.bind_defaults()
  for _, s in ipairs(SHORTCUTS) do
    if not s.fixed then set_key(s, 1, s.default) end
    set_key(s, 2, s.second)
  end
end

local script                    -- list of { keys = {name=true}, ticks = n } / { shot = path }
local pos, left, first = 1, 0, false
local cur = {}                  -- keys held this tick from the script
local raw                       -- key:NAME of the script this tick, lower case

function M.load_script(s)
  script = {}
  for tok in s:gmatch("%S+") do
    local shot = tok:match("^shot:(.+)$")
    local bn, bpre = tok:match("^burst:(%d+):(.+)$")
    if bn then
      for k = 1, tonumber(bn) do
        script[#script + 1] = { shot = bpre .. k .. ".bmp" }
        script[#script + 1] = { keys = {}, ticks = 1 }
      end
    elseif shot then
      script[#script + 1] = { shot = shot }
    elseif tok:match("^key:.") then
      script[#script + 1] = { keys = {}, ticks = 1, raw = tok:sub(5):gsub("_", " "):lower() }
    else
      local wait = tok:match("^w(%d+)$")
      if wait then
        script[#script + 1] = { keys = {}, ticks = tonumber(wait) }
      else
        local names, n = tok:match("^([%a+]+)%*(%d+)$")
        names = names or tok
        local k = {}
        for name in names:gmatch("[^+]+") do k[name] = true end
        script[#script + 1] = { keys = k, ticks = tonumber(n or 1) }
      end
    end
  end
end

function M.scripted() return script ~= nil end
function M.script_done() return script ~= nil and pos > #script end

-- Cancel pressed at any time since the last take_cancel() (remaster: the battle loop's
-- settings check also sees a short tap made during an animation, not only a held key).
local cancel_latch = false
function M.take_cancel() local v = cancel_latch; cancel_latch = false; return v end

local down, pressed

-- The speed keys: up / down double / halve the speed (1..4) when pressed, boost while held.
local function speed_keys()
  local _, base = engine.speed()
  if pressed("f12") and base < 4 then base = base * 2 end
  if pressed("f11") and base > 1 then base = base // 2 end
  engine.set_speed(base, down("tab"))
end

-- The mouse wheel this tick: -1 up, 1 down (the way the list moves), 0 none. Several
-- notches in one tick count as one. M.take_wheel() gives it once a tick, so two readers in
-- one tick do not both move.
local wheel = 0
function M.take_wheel() local v = wheel; wheel = 0; return v end

-- Called once per tick before the game runs.
function M.tick()
  if not script then
    local w = select(6, input.mouse())
    wheel = w > 0 and -1 or w < 0 and 1 or 0
    speed_keys()
    if M.cancel() then cancel_latch = true end
    return
  end
  cur, raw = {}, nil
  first = false
  wheel = 0
  while pos <= #script do
    local e = script[pos]
    if e.shot then
      engine.screenshot(e.shot)
      pos = pos + 1
    else
      if left == 0 then left = e.ticks; first = true end
      cur, raw = e.keys, e.raw
      left = left - 1
      wheel = cur.wup and -1 or cur.wdn and 1 or 0
      if left == 0 then pos = pos + 1 end
      break
    end
  end
  speed_keys()
  if M.cancel() then cancel_latch = true end
end

-- While the key page waits for a new key (M.capture) no shortcut or second key works.
local capturing = false

-- The mouse buttons as keys; off while they have their own use (tilereport.lua).
local mouse_keys = true
function M.mouse_keys(on) mouse_keys = on end

local function raw_is(k) return raw ~= nil and raw == k:lower() end

-- test(key name) for the keys of a function
local function any_key(name, test)
  for _, k in ipairs(NAMES[name] or {}) do if test(k) then return true end end
  if capturing then return false end
  for slot = 1, 2 do
    local k = key[slot][name]
    if k and (mouse_keys or not MOUSE_TEXT[k]) and test(k) then return true end
  end
  return false
end

down = function(name)
  if script then return cur[name] == true and not (capturing and SHORTCUT[name]) or any_key(name, raw_is) end
  return any_key(name, input.down)
end

pressed = function(name)
  if script then
    return first and (cur[name] == true and not (capturing and SHORTCUT[name]) or any_key(name, raw_is))
  end
  return any_key(name, input.pressed)
end

function M.capture(on) capturing = on end

-- The key pressed this tick: its name when a shortcut can be put on it, false for a key
-- with a fixed function, nil for none.
function M.captured()
  local test = script and raw_is or input.pressed
  for low, k in pairs(BINDABLE) do if test(low) then return k end end
  for low in pairs(RESERVED) do if test(low) then return false end end
end

function M.key_held(k)
  if script then return raw_is(k) end
  return input.down(k)
end

function M.confirm() return pressed("enter") end
function M.cancel() return pressed("esc") end
function M.confirm_held() return down("enter") end
function M.cancel_held() return down("esc") end
function M.pressed_key(name) return pressed(name) end
function M.held(name) return down(name) end

-- Menu cursor: 1 up, 2 down (pressed this tick).
function M.pressed_dir(bit)
  return pressed(bit == 1 and "up" or bit == 2 and "down" or bit == 4 and "left" or "right")
end

function M.bits()
  local b = 0
  if down("up") then b = b | 1 end
  if down("down") then b = b | 2 end
  if down("left") then b = b | 4 end
  if down("right") then b = b | 8 end
  if pressed("enter") then b = b | 0x20 end
  if pressed("esc") then b = b | 0x40 end
  return b
end

return M
