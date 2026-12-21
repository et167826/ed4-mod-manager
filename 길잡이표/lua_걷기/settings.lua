-- Settings screen of the start menu (row 3, in the original the sound / display hardware
-- setup cs:1345). Remaster addition: Lantern's own options, drawn with the engine's window
-- and menu routines (ui.draw_menu / ui.loop). Up / down choose a row, left / right or
-- Enter change its value; the values are written back into lantern.ini (other lines and
-- comments kept) and applied at once where the engine can: volumes, the music set (원본 /
-- 신4 / PS / PSP, lua/sound.lua; a set whose files are not there is skipped; also in the game's
-- field menu's 사운드 window), window size, smooth
-- screen, menu wrap, field sprite pack, map pack, battle pack, portraits, experience /
-- Pisca rates, encounters, the weapon shop's comparison window and putting on after a
-- purchase, 지명 표시 (the default of a new play; a save keeps its own, lua/playopts.lua);
-- the last row but one opens the key page (lua/keypage.lua). 화면 틀 (the 신4
-- screen style, lua/uistyle.lua) is chosen here only, not during the game; the volumes, music
-- set, window size, smooth screen, portraits, menu wrap and the two weapon shop rows are also
-- in the game's field menu (M.game_rows). The three packs are
-- also switched together by lua/gfxswitch.lua (F9).
local K, F = require("lang").K, require("lang").F
local ui = require("ui")
local ja = require("lang")

local M = {}
local r8, w8, w16 = mem.r8, mem.w8, mem.w16

local DESC = 0xf800          -- descriptor + text (free memory at the start menu, put back after)
local SAVED = 0x400          -- bytes from DESC put back
local KEYS = 0xfff0          -- ui.code key handler id (no code of the original there)
local DRAW = 0xffee          -- ui.code draw handler id: the rows in view
local MAX_ROWS = 17          -- rows in view; more scroll (the window fits the 400 lines)
local WIDTH, LABEL = 41, 18  -- window width and label column in bytes
local ENABLED = 0x17         -- colour byte of a row (colour 7), as the start menu

local INI = engine.exe_dir() .. "lantern.ini"

-- ---------------------------------------------------------------------------------------
-- lantern.ini: one key replaced in place ('_' and '-' alike), appended when missing.

local function ini_lines()
  local s = engine.read_file(INI) or ""
  local nl = s:find("\r\n", 1, true) and "\r\n" or "\n"
  local lines = {}
  for line in (s:gsub("\r\n", "\n") .. "\n"):gmatch("(.-)\n") do lines[#lines + 1] = line end
  if lines[#lines] == "" then lines[#lines] = nil end
  return lines, nl
end

local function key_of(line)
  local k = line:match("^%s*([%w_%-]+)%s*=")
  return k and k:gsub("-", "_")
end

local function ini_get(key)
  local lines = ini_lines()
  for _, line in ipairs(lines) do
    if key_of(line) == key then return line:match("=%s*(.-)%s*$") end
  end
end

local function ini_set(key, value)
  local lines, nl = ini_lines()
  local done = false
  for i, line in ipairs(lines) do
    if key_of(line) == key then lines[i] = key .. "=" .. value; done = true; break end
  end
  if not done then lines[#lines + 1] = key .. "=" .. value end
  if not engine.write_file(INI, table.concat(lines, nl) .. nl) then
    engine.log("settings: cannot write " .. INI)
  end
end

M.ini_set = ini_set
M.ini_get = ini_get

local function abs_path(p)
  if p:match("^%a:[/\\]") or p:match("^[/\\]") then return p end
  return engine.exe_dir() .. p
end

local function on_off(v) return v and "켬" or "끔" end
local function arg_on(name, default)
  local v = engine.arg(name)
  if v == nil then return default end
  return v ~= "0" and v ~= ""
end

-- ---------------------------------------------------------------------------------------
-- Values

local RATES = { 0.5, 1, 2, 4, 8 }
local RATE_TEXT = { [0.5] = "0.5배", [1] = "1배", [2] = "2배", [4] = "4배", [8] = "8배" }
local function rate_text(v) return RATE_TEXT[v] or tostring(v) end
local function rate_ini(v) return v == 0.5 and "0.5" or string.format("%d", v) end
local function step_rate(v, d)
  local k = 2
  for i, r in ipairs(RATES) do if r == v then k = i end end
  return RATES[(k - 1 + d) % #RATES + 1]
end
local WINDOW = { "1배", "2배", "3배", "전체 화면" }
local WINDOW_INI = { "1", "2", "3", "full" }

local state                  -- current values, filled on first use

-- Smooth screen on (the setting as changed on the settings screen, else lantern.ini).
function M.smooth()
  if state then return state.smooth end
  return arg_on("smooth", true)
end

local function load_state(G)
  if state then return end
  local b = G.battle()
  local w = engine.arg("window") or "2"
  state = {
    bgm = tonumber(engine.arg("bgm-volume") or "") or 100,
    se = tonumber(engine.arg("se-volume") or "") or 100,
    window = (w == "full" or w == "fullscreen") and 4 or math.max(1, math.min(4, tonumber(w) or 2)),
    smooth = arg_on("smooth", true),
    wrap = ui.menu_wrap,
    portraits = require("portraits").enabled(),
    b = b,
  }
end

-- The packs as they are now (F9 switches them during the game, lua/gfxswitch.lua).
local function pack_state()
  local g = engine.graphics()
  state.sprites, state.maps, state.battle = g.sprites, g.maps, g.battle
end

-- One pack on / off (engine.graphics key, lantern.ini key, default folder); stays off
-- when there is no pack in the folder. A pack is on at start when its line names a folder
-- and graphics= (the F9 switch, lua/gfxswitch.lua) is not 0: turning one on while that is
-- 0 sets it to 1 and empties the lines of the packs that are off.
local PACK_INI = { sprites = "sprite_pack", maps = "map_pack", battle = "battle_pack" }
-- A line emptied this way keeps its folder in <key>_last (map_pack_last=...), which
-- turning the pack on again uses before the default folder (a play folder whose pack is not
-- in the default one, as maps4, would else get the default folder's pack).
local function pack_off(ini)
  local v = ini_get(ini)
  if v and v ~= "" then ini_set(ini .. "_last", v) end
  ini_set(ini, "")
end
function M.pack_folder(ini, default)
  local v = ini_get(ini)
  if v and v ~= "" then return v end
  v = ini_get(ini .. "_last")
  if v and v ~= "" then return v end
  return default
end
local function switch_pack(key, ini, folder)
  local want = not state[key]
  local dir = M.pack_folder(ini, folder)
  local active = engine.graphics({ [key] = want and abs_path(dir) or false })[key]
  if want and not active then return end
  state[key] = want
  if want then ini_set(ini, dir) else pack_off(ini) end
  if want and ini_get("graphics") == "0" then
    ini_set("graphics", "1")
    for k, other in pairs(PACK_INI) do
      if k ~= key and not state[k] then pack_off(other) end
    end
  end
  if key == "battle" then require("battle_anim").forget_pack() end
end

-- rows: label, value text, change(d)
local function rows(G)
  local s, b = state, state.b
  local shops = require("shops")
  local function vol(key, ini, get)
    return function(d)
      s[key] = math.max(0, math.min(100, s[key] + 10 * d))
      engine.set_volume(s.bgm, s.se)
      ini_set(ini, tostring(s[key]))
    end
  end
  local function default_dir(key, folder)
    local v = ini_get(key)
    if v and v ~= "" then return v end
    return folder
  end
  return {
    { "Language", ja.name, function()                -- the value in its own language (not K)
      if ja.set(not ja.on()) then ini_set("lang", ja.on() and "ja" or "") end
    end, own = true },
    { "배경음악 음량", function() return tostring(s.bgm) end, vol("bgm", "bgm_volume") },
    { "효과음 음량", function() return tostring(s.se) end, vol("se", "se_volume") },
    { "배경음악", function() return require("sound").music_set_label() end, function()
      local snd = require("sound")
      local want = snd.next_music_set()
      snd.set_music_set(want)
      ini_set("music_set", want)
    end },
    { "창 크기", function() return WINDOW[s.window] end, function(d)
      s.window = (s.window - 1 + d) % 4 + 1
      engine.set_window(s.window)
      ini_set("window", WINDOW_INI[s.window])
    end },
    { "미니맵 별도 창", function() return on_off(G.corner.window_on()) end, function()
      G.corner.set_window(not G.corner.window_on())
      ini_set("minimap_window", G.corner.window_on() and "1" or "0")
    end },
    { "부드러운 화면", function() return on_off(s.smooth) end, function()
      s.smooth = not s.smooth
      engine.set_smooth(s.smooth)
      ini_set("smooth", s.smooth and "1" or "0")
    end },
    { "메뉴 커서 순환", function() return on_off(s.wrap) end, function()
      s.wrap = not s.wrap
      ui.menu_wrap = s.wrap
      ini_set("menu_wrap", s.wrap and "1" or "0")
    end },
    { "필드 그림", function() return s.sprites and "신4" or "원본" end, function()
      switch_pack("sprites", "sprite_pack", "sprites")
    end },
    { "맵 그림", function() return s.maps and "신4" or "원본" end, function()
      switch_pack("maps", "map_pack", "maps")
    end },
    { "전투 그림", function() return s.battle and "신4" or "원본" end, function()
      switch_pack("battle", "battle_pack", "battle")
    end },
    { "화면 틀", function() return require("uistyle").on() and "신4" or "원본" end, function()
      local u = require("uistyle")
      u.set(not u.on())
    end },
    { "지명 표시", function() return on_off(G.place_names) end, function()
      G.place_names = not G.place_names
      ini_set("place_names", G.place_names and "1" or "0")
    end },
    { "대화 일러스트", function() return on_off(s.portraits) end, function()
      local want = not s.portraits
      local dir = engine.arg("portrait-dir")
      if not dir or dir == "" then dir = abs_path(default_dir("portrait_dir", "portraits")) end
      local active = require("portraits").set(want, dir)
      if want and not active then return end
      s.portraits = want
      ini_set("portrait_mode", want and "expressions" or "off")
      if want and (ini_get("portrait_dir") or "") == "" then ini_set("portrait_dir", "portraits") end
    end },
    { "경험치 배율", function() return rate_text(b.exp_rate) end, function(d)
      b.exp_rate = step_rate(b.exp_rate, d)
      ini_set("exp_rate", rate_ini(b.exp_rate))
    end },
    { "피스카 배율", function() return rate_text(b.pisca_rate) end, function(d)
      b.pisca_rate = step_rate(b.pisca_rate, d)
      ini_set("pisca_rate", rate_ini(b.pisca_rate))
    end },
    { "인카운터", function() return on_off(b.encounters) end, function()
      b.encounters = not b.encounters
      ini_set("encounters", b.encounters and "1" or "0")
    end },
    { "아군 통과", function() return on_off(b.pass_allies) end, function()
      b.pass_allies = not b.pass_allies
      ini_set("pass_allies", b.pass_allies and "1" or "0")
    end },
    { "무기점 비교 표시", function() return on_off(shops.preview) end, function()
      shops.preview = not shops.preview
      ini_set("shop_preview", shops.preview and "1" or "0")
    end },
    { "구입 후 바로 장비", function() return on_off(shops.equip) end, function()
      shops.equip = not shops.equip
      ini_set("shop_equip", shops.equip and "1" or "0")
    end },
    { "키 설정", open = function() require("keypage").run(G) end },
    { "돌아간다." },
  }
end

-- Descriptor (layout of ui.lua: +0 VRAM offset, +2 width, +3 rows, +4 last scroll,
-- +5 key mask, +6 draw, +8 key handler, +0A / +0C / +0E, +10 scroll, +11 cursor,
-- +12 flags, +13 text). The rows' text is kept here and drawn by DRAW from the scroll
-- position, MAX_ROWS of them; index = scroll + cursor.
local texts = {}
local function build(list, index, scroll)
  local n = #list
  local rows = math.min(n, MAX_ROWS)
  scroll = math.max(0, math.min(scroll or 0, n - rows))
  if index < scroll then scroll = index elseif index >= scroll + rows then scroll = index - rows + 1 end
  local h = rows * 20 + 32
  local off = ((400 - h) // 2) * 80 + (80 - (WIDTH + 2)) // 2
  texts = {}
  for i, row in ipairs(list) do
    local label = K(row[1])
    if row[2] then
      label = label .. string.rep(" ", math.max(1, LABEL - #label)) .. (row.own and row[2]() or K(row[2]()))
    end
    texts[i] = string.char(ENABLED) .. label
  end
  local head = string.pack("<I2BBBBI2I2I2I2I2BBB", off, WIDTH, rows, n - rows, 0x63, DRAW, KEYS, 0, 0, 0,
    scroll, index - scroll, 0)
  mem.write(DESC, head .. "\0")
end
ui.code[DRAW] = function(desc, off)
  local scroll = r8(desc + 0x10)
  ui.print_string(off, table.concat(texts, "\1", scroll + 1, math.min(#texts, scroll + r8(desc + 3))))
end

-- Runs the screen over the start menu; the caller draws its menu again after it.
function M.run(G)
  load_state(G)
  pack_state()
  local saved = mem.read(DESC, SAVED)
  local list = rows(G)
  local cursor = 0
  local old = ui.code[KEYS]
  -- left / right (not in the key mask) change the row's value and redraw
  ui.code[KEYS] = function(d, al)
    local index = r8(d + 0x10) + r8(d + 0x11)
    local row = list[index + 1]
    if row and row[3] and al & 0x0c ~= 0 then
      row[3](al & 4 ~= 0 and -1 or 1)
      build(list, index, r8(d + 0x10))
      return true
    end
    return false, 0
  end
  ui.clear()
  build(list, cursor)
  ui.draw_menu(DESC)
  while true do
    local row, cancelled = ui.loop(DESC)
    local r = list[row + 1]
    if cancelled or not (r[3] or r.open) then break end
    if r.open then r.open() else r[3](1) end
    build(list, row, r8(DESC + 0x10))
    ui.draw_menu(DESC)
  end
  ui.code[KEYS] = old
  ui.clear()
  mem.write(DESC, saved)
end

-- Rows of this screen for the game's field menu (lua/field_menu.lua: 그 외 → 사운드 /
-- 그래픽, the system menu's 메뉴 커서 순환, the 편의 기능 shop rows), by label, in the order
-- given: label (CP949), value text (CP949), change(d).
function M.game_rows(G, labels)
  load_state(G)
  pack_state()
  local by = {}
  for _, r in ipairs(rows(G)) do by[r[1]] = r end
  local out = {}
  for i, label in ipairs(labels) do
    local r = by[label]
    out[i] = { K(label), function() return r.own and r[2]() or K(r[2]()) end, r[3] }
  end
  return out
end

return M
