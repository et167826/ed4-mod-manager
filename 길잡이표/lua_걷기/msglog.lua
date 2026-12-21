-- Message log (remaster): the script's dialogue (op 0f strings with the speaker of op 12 /
-- 13 / 15) as the window showed it, and the answers of the choice (op 3b) and yes / no
-- (op 17) menus. Opened with L (lantern.ini key_message_log) in the field and while a
-- page waits for its key, not in battle; the game is held while it is open (as the map
-- browser, main.lua update). Drawn as a true-colour overlay over everything.
--
-- What is kept: text.lua writes the window cells; a string of the script marks the
-- window (M.mark). When the window is about to be cleared or waits for a key, the cells
-- written since the last time are taken as one page (M.take). Text of the field menu,
-- shops, inns and battles is not script text and is not kept. The last MAX_PAGES pages are
-- kept, in memory only: loading a save or going back to the start menu empties the log.

local M = {}
local K, F = require("lang").K, require("lang").F
local MAX_PAGES = 200
local pages = {}                 -- { name = bytes|nil, lines = { bytes, ... } } | { choice = bytes }
local marked = false
local G

function M.init(game) G = game end

function M.clear() pages = {}; marked = false end

-- text.lua: script text has been written into the window.
function M.mark() marked = true end

local function push(p)
  pages[#pages + 1] = p
  if #pages > MAX_PAGES then table.remove(pages, 1) end
end

-- One window line's cells (from column `from` on) as bytes; gaps become spaces.
local function cells_text(cells, from)
  local t, x = {}, nil
  for i = from, #cells do
    local e = cells[i]
    local code = e[2]
    if x and e[1] > x then t[#t + 1] = (" "):rep(e[1] - x) end
    t[#t + 1] = code >= 0x100 and string.char(code >> 8, code & 0xff) or string.char(code)
    x = e[1] + (code >= 0x100 and 2 or 1)
  end
  return (table.concat(t):gsub("%s+$", ""))
end

-- text.lua: lines[0..3] the window cells, done[l] the cells already taken, names[l] the
-- line holds the speaker's name (from its first cell). The new cells become one page when
-- script text is among them; done is brought up to date either way.
function M.take(lines, done, names)
  if marked then
    local name, body = nil, {}
    for l = 0, 3 do
      local cells = lines[l]
      if names[l] then
        local s = cells_text(cells, 1)
        if s ~= "" then name = s end
      elseif #cells > done[l] then
        body[#body + 1] = cells_text(cells, done[l] + 1)
      end
    end
    while body[#body] == "" do body[#body] = nil end
    if #body > 0 then push({ name = name, lines = body }) end
  end
  marked = false
  for l = 0, 3 do done[l] = #lines[l] end
end

-- vm.lua: the row picked in a choice menu, the items string of op 3b (rows split by 0x01).
function M.choice(items, row)
  local i = 0
  for item in (items .. "\1"):gmatch("([^\1]*)\1") do
    if i == row then
      local s = item:gsub("[\0\2-\31|]", ""):gsub("%^[01]", ""):gsub("^%s+", ""):gsub("%s+$", "")
      if s ~= "" then push({ choice = s }) end
      return
    end
    i = i + 1
  end
end

function M.yes_no(yes) push({ choice = K(yes and "예" or "아니오") }) end

-- ---------------------------------------------------------------------------------------
-- Viewer

local TOP, ROW_H = 30, 19
local ROWS = 18
local NAME_X, TEXT_X = 16, 156
local COL = { back = 0x000000, bar = 0x203050, rule = 0x404858, dim = 0x282c34, choice = 0x806020 }
local REPEAT_DELAY, REPEAT_EVERY = 12, 2

local st                         -- nil, or { rows, top, held, held_for }

-- Rows of the view: { text, first, name | narration | choice }.
local function build_rows()
  local rows, last_name = {}, nil   -- name, false = narration, nil = none yet
  for _, p in ipairs(pages) do
    if p.choice then
      rows[#rows + 1] = { text = K("▶ ") .. p.choice, first = true, choice = true }
    else
      -- the name where the speaker changes; narration (no name) gets an empty bar there
      local who = p.name or false
      local changed = who ~= last_name
      for i, s in ipairs(p.lines) do
        local r = { text = s, first = i == 1 }
        if i == 1 and changed then
          if who then r.name = who else r.narration = true end
        end
        rows[#rows + 1] = r
      end
      last_name = who
    end
  end
  return rows
end

local function last_top() return math.max(1, #st.rows - ROWS + 1) end

local function scroll(d)
  local t = math.min(math.max(1, st.top + d), last_top())
  if t ~= st.top then st.top = t end
end

function M.is_open() return st ~= nil end

local function close()
  st = nil
  G.keys.take_cancel()
end

local function may_open()
  if G.title or not G.code then return false end
  if G.text.panel() == "battle" then return false end
  local b = package.loaded["battle"]
  if b and b.active() then return false end
  return true
end

-- main.lua update(): true while the log has the tick (the game is not run).
function M.update()
  local keys = G.keys
  if not st then
    if not keys.pressed_key("log") or not may_open() then return false end
    st = { rows = build_rows() }
    st.top = last_top()
    require("sound").effect(2)
    return true
  end
  if keys.pressed_key("log") or keys.cancel() or keys.confirm() then close(); return true end
  local d = 0
  if keys.pressed_key("pgup") then d = -ROWS + 1 elseif keys.pressed_key("pgdn") then d = ROWS - 1 end
  -- up / down: a row, repeating while held
  local dir = keys.held("up") and -1 or keys.held("down") and 1 or 0
  if dir ~= 0 then
    if dir ~= st.held then st.held, st.held_for = dir, 0; d = dir
    else
      st.held_for = st.held_for + 1
      if st.held_for >= REPEAT_DELAY and (st.held_for - REPEAT_DELAY) % REPEAT_EVERY == 0 then d = dir end
    end
  else
    st.held = nil
  end
  if d == 0 then d = keys.take_wheel() end
  if d ~= 0 then scroll(d) end
  return true
end

local function rect(x, y, w, h, c, a) gfx.overlay_rect(x, y, w, h, c, a) end

function M.draw()
  if not st then return end
  rect(0, 0, 640, 400, COL.back, 230)
  gfx.overlay_text(NAME_X, 6, K("메시지 로그"))
  local n = #st.rows
  if n == 0 then
    gfx.overlay_text(TEXT_X, TOP + ROW_H, K("아직 남은 대사가 없습니다."), 160)
  else
    gfx.overlay_text(632, 6, string.format("%d-%d/%d", st.top, math.min(n, st.top + ROWS - 1), n), 160, "right")
  end
  for i = 0, ROWS - 1 do
    local r = st.rows[st.top + i]
    if not r then break end
    local y = TOP + i * ROW_H
    if r.first and st.top + i > 1 then rect(NAME_X, y - 2, 640 - 2 * NAME_X, 1, COL.rule) end
    if r.name then
      rect(NAME_X - 4, y, TEXT_X - NAME_X - 4, ROW_H - 2, COL.bar)
      gfx.overlay_text(NAME_X, y, r.name)
    end
    if r.narration then rect(NAME_X - 4, y, TEXT_X - NAME_X - 4, ROW_H - 2, COL.dim) end
    if r.choice then rect(TEXT_X - 4, y, 4, ROW_H - 2, COL.choice) end
    gfx.overlay_text(TEXT_X, y, r.text)
  end
  -- scroll bar
  if n > ROWS then
    local h = ROWS * ROW_H
    local bh = math.max(8, h * ROWS // n)
    local by = TOP + (h - bh) * (st.top - 1) // (n - ROWS)
    rect(630, TOP, 3, h, COL.rule)
    rect(629, by, 5, bh, 0xc0c0c0)
  end
  gfx.overlay_text(NAME_X, 400 - 22,
    F("↑↓ 한 줄   PgUp/PgDn 한 쪽   %s·Esc 닫기", G.keys.key_text("log")), 180)
end

return M
