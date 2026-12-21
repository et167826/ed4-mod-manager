-- Glossary (remaster): words of the world (둘가, 신보, 가가브 ...), each told only by lines of
-- the game itself, never by text of ours. Opened with G (lantern.ini key_glossary) in the
-- field and while a page waits for its key, not in battle; the game is held while it is
-- open, as the message log (lua/msglog.lua), and it is drawn the same way.
--
-- Entries and their lines: lua/glossary_data.lua (구4_도구\사전\glossary_build.py). A line
-- shows once it has been seen in this play (lua/seen.lua, by the bytes of its op 0f); an
-- entry shows once one of its lines has. The text shown is that of the place's language
-- table (lang.lua script), as the dialogue window shows it.
--
-- A line is found by its key (lang.lua place_of): a mod's line has that of the mod's language
-- table (q.key), a line of the original data its place there (rec, at), which it keeps as its
-- key where a mod moved it. A mod's line is left out when the mod is not installed.
--
-- A part of a long line: its pages q.pages[1] .. q.pages[2], the same in every language.
--
-- A quote marked cont goes on from the one before it in the entry (the same talk): when that
-- one is shown just above it, the two are drawn as one, without the rule between them and
-- with a bar down their left side.
--
-- A quote's note (data: note = n of lua/glossary_notes.lua): a remark under the line, in grey (a mod's line moved from the
-- draft and why); the one text of the book that is not the game's, kept for what the player
-- should know. An entry's own note (item.note): at its end, once all its lines are seen.
--
-- A link (data.links): a line that joins two entries; once it is seen it is shown at the
-- end of both, with the other entry's name.
--
-- lantern.ini glossary_all=1: every entry and line shown, the unseen ones dimmed (to look
-- the book over).

local LANG = require("lang")
local K, F = LANG.K, LANG.F

local M = {}
local G
local data
local found = {}                 -- quote -> { s = bytes, rid, at } | false

function M.init(game) G = game end

local function load_data()
  if not data then data = require("glossary_data") end
  return data
end

-- The op 0f string at offset `at` of record s (without the key a mod wrote after it), its end.
local function str_at(s, at)
  local e = s:find("\0", at + 2, true)
  if not e then return nil end
  return (LANG.split(s:sub(at + 2, e - 1))), e
end

-- The key of a quote's line.
local function key_of(q) return q.key or string.format("%s@%04x", q.rec, q.at) end

-- The quote's op 0f: its bytes, record id and offset; false when it is not in the data.
local function locate(q)
  local f = found[q]
  if f ~= nil then return f end
  f = false
  if q.ending then
    f = {}
  elseif not q.mod or LANG.has_mod(q.mod) then
    local tag, off = (LANG.place_of(key_of(q), q.rec:match("^%a+")) or ""):match("^(.-)@(%x+)$")
    local d = tag and res.get(tag)
    local at = d and tonumber(off, 16)
    if d and d:byte(at + 1) == 0x0f then f = { s = str_at(d, at), rid = res.id(tag), at = at } end
  end
  found[q] = f
  return f
end

-- Seen in this play, or with `every` in any play (the start menu's 도감을 본다., seen.lua).
local function seen(q, every)
  local f = locate(q)
  if not f then return false end
  local has = every and G.seen.has_every or G.seen.has
  if q.ending then return has(G.seen.key(require("ending").SEEN_MARK)) end
  -- by its key (seen.lua), whatever a mod changed or moved since; or by its bytes
  if has(G.seen.text_key(key_of(q))) then return true end
  for _, k in ipairs(q.same or {}) do          -- the same line at another place
    if has(G.seen.text_key(k)) then return true end
  end
  if has(G.seen.text_key(G.seen.place_name(f.rid, f.at, q.scene))) then return true end
  return has(G.seen.key(f.s))
end

-- The quote of the data named by its line's key: seen in this play, or nil when the data has
-- no such quote or it is not in the data in use (a mod not installed). lua/glossguide.lua.
local by_place
function M.quote_seen(key)
  if not by_place then
    by_place = {}
    for _, it in ipairs(load_data().items) do
      for _, q in ipairs(it.quotes) do
        if not q.ending then by_place[key_of(q)] = q end
      end
    end
  end
  local q = by_place[key]
  if not q or not locate(q) then return nil end
  return seen(q)
end

-- The ending's epilogue (ending.lua, DATA_I #0): its text "ending" in the language shown
-- (lang.lua blob), else the program's lines, the full-width spaces of the layout left out;
-- the empty lines between its pages too.
local function epilogue()
  local prog = res.get("DATA_I#0")
  if not prog then return "" end
  local at = (prog:byte(0x2056 + 1) | prog:byte(0x2057 + 1) << 8) * 16 + require("ending").TEXT
  local t = LANG.blob("ending")
  if t then prog, at = t, 0 end
  local lines, cur = {}, {}
  while at + 1 < #prog do
    local hi, lo = prog:byte(at + 1), prog:byte(at + 2)
    if hi == 0xff and lo == 0xff then break end
    if hi == 0 and lo == 0 then
      lines[#lines + 1] = table.concat(cur); cur = {}; at = at + 2
    elseif hi == 0x20 then
      cur[#cur + 1] = " "; at = at + 1
    elseif hi == 0x81 and lo == 0x40 then                 -- full-width space
      cur[#cur + 1] = " "; at = at + 2
    elseif not LANG.on() and hi == 0xa3 and (lo == 0xae or lo == 0xac or (lo >= 0xb0 and lo <= 0xb9)) then
      -- ． ， and full-width digits as the glossary's other lines have them
      cur[#cur + 1] = lo == 0xae and "." or lo == 0xac and ", " or string.char(lo - 0x80)
      at = at + 2
    else
      cur[#cur + 1] = string.char(hi, lo); at = at + 2
    end
  end
  if #cur > 0 then lines[#lines + 1] = table.concat(cur) end
  local out = {}
  for _, l in ipairs(lines) do
    l = l:gsub("  +", " "):gsub("^ ", ""):gsub(" $", "")
    if l ~= "" then out[#out + 1] = l end
  end
  return table.concat(out, "\n")
end

-- The text as the window shows it, for one line of the view. Narration (no speaker: books,
-- inscriptions, the story of 질풍의 라빈) keeps the script's line and page breaks as "\n":
-- there they part verses and the spoken lines from the narration, which have no quotation
-- marks in the Korean text; a speaker's lines are run together.
local function shown_text(q, lines)
  if q.ending then return epilogue() end
  local f = locate(q)
  local t = LANG.text(LANG.text_key(f.rid, f.at), f.s):gsub("\x0e[^\x0e]*\x0e?", "")
  if q.pages then
    local ps = {}
    for p in (t .. "\2"):gmatch("([^\2\x11]*)[\2\x11]") do ps[#ps + 1] = p end
    t = table.concat(ps, "\1", q.pages[1], math.min(q.pages[2], #ps))
  end
  if lines then t = t:gsub("[\1\2\x11]", "\n") end
  t = t:gsub("[%z\1-\9\11-\31]", " "):gsub("|", "")
  if t:find("^", 1, true) and not LANG.on() then t = K(engine.utf8(t)) end
  t = t:gsub("  +", " "):gsub(" *\n *", "\n"):gsub("\n\n+", "\n")
  return (t:gsub("^[ \n]+", ""):gsub("[ \n]+$", ""))
end

-- ---------------------------------------------------------------------------------------
-- Viewer

local TOP, ROW_H = 30, 19
local ROWS = 18
local LIST_X, LIST_W = 16, 248           -- the longest name (24 bytes) and "10/14" beside it
local TEXT_X = 280
local WRAP = (632 - TEXT_X) // 8        -- bytes on a line (8 pixels each)
local COL = { back = 0x000000, bar = 0x203050, rule = 0x404858, pick = 0x305080, note = 0xa0a8b8 }
local REPEAT_DELAY, REPEAT_EVERY = 12, 2

local st                         -- nil, or { items, sel, rows, top, held, held_for, all }

local function show_all() local v = engine.arg("glossary-all"); return v ~= nil and v ~= "0" and v ~= "" end

local function same(a, b) return not a.ending and key_of(a) == key_of(b) end

-- Entries to list: { name, quotes = { { q, seen } }, links = { name } }.
local function build_items(all, every)
  local d = load_data()
  local by = {}
  local out = {}
  for _, it in ipairs(d.items) do
    -- got / total: the entry's lines seen and all its lines (those in this data), the one
    -- that joins it to another entry included
    local e = { name = it.name, note = it.note, quotes = {}, links = {}, got = 0, total = 0, own = it.quotes }
    local any = false
    local prev
    for _, q in ipairs(it.quotes) do
      local s = seen(q, every)
      if not locate(q) then G.log(string.format("glossary: %s %s not found", it.name, q.rec))
      else
        e.total = e.total + 1
        if s then e.got = e.got + 1 end
        if s or all then e.quotes[#e.quotes + 1] = { q = q, seen = s, prev = prev } end
      end
      prev = q
      any = any or s
    end
    by[it.name] = e
    if any or all then out[#out + 1] = e end
  end
  for _, l in ipairs(d.links or {}) do
    local s = seen(l.quote, every)
    for _, n in ipairs({ l.a, l.b }) do
      local e = by[n]
      local own = false
      for _, q in ipairs(e and e.own or {}) do
        if same(q, l.quote) then own = true end
      end
      if e and not own and locate(l.quote) then
        e.total = e.total + 1
        if s then e.got = e.got + 1 end
      end
    end
    if s or all then
      for _, pair in ipairs({ { l.a, l.b }, { l.b, l.a } }) do
        local e = by[pair[1]]
        if e then
          local has = false
          for _, x in ipairs(e.quotes) do
            if same(x.q, l.quote) then has = true end
          end
          if not has then e.quotes[#e.quotes + 1] = { q = l.quote, seen = s } end
          e.links[#e.links + 1] = pair[2]
        end
      end
    end
  end
  return out
end

-- Bytes s cut into lines of at most `width` bytes, at a space where one is near the end.
local function wrap_line(s, width, out)
  while #s > width do
    local cut, i, last_space = 0, 1, nil
    while i <= #s do
      local n = s:byte(i) >= 0x81 and 2 or 1
      if i + n - 1 > width then break end
      if s:byte(i) == 0x20 then last_space = i end
      cut = i + n - 1
      i = i + n
    end
    if last_space and last_space > width - 14 then cut = last_space end
    out[#out + 1] = s:sub(1, cut):gsub(" $", "")
    s = s:sub(cut + 1):gsub("^ ", "")
  end
  if #s > 0 then out[#out + 1] = s end
end

local function wrap(s, width)
  local out = {}
  for l in (s .. "\n"):gmatch("([^\n]*)\n") do wrap_line(l, width, out) end
  return out
end

-- The speaker's name (or the book's title) in the language shown, by its key (q.wkey).
local function who_text(q)
  if q.who == "" then return nil end
  local s = engine.cp949(q.who)            -- lang: key
  if q.wkey then s = LANG.unpad((LANG.text(q.wkey, s):gsub("[%z\1-\31]", ""))) end
  return s
end

-- Rows of the right pane for the picked entry: { text, name, dim, rule }.
local function build_rows(e)
  local rows = {}
  if not e then return rows end
  local function add_note(n, dim, group)
    for _, l in ipairs(wrap(K(require("glossary_notes")[n]), WRAP)) do
      rows[#rows + 1] = { text = l, note = true, dim = dim, group = group }
    end
  end
  local group = 0
  for i, x in ipairs(e.quotes) do
    local joined = i > 1 and x.q.cont and x.prev == e.quotes[i - 1].q
    if i > 1 and not joined then rows[#rows + 1] = { rule = true } end
    if not joined then group = group + 1 end
    local who = who_text(x.q)
    -- the same speaker going on (a mod's pages added to the game's line): no name again
    if not (joined and x.q.who == e.quotes[i - 1].q.who) then
      rows[#rows + 1] = { name = who or "", narration = not who, dim = not x.seen, group = group }
    end
    -- no speaker, or the title of a book or inscription (<...>, 「...」): its own lines
    local title = x.q.who:find("^<") or x.q.who:find("^「")
    for _, l in ipairs(wrap(shown_text(x.q, not who or title), WRAP)) do
      rows[#rows + 1] = { text = l, dim = not x.seen, group = group }
    end
    -- a remark of the data on the line (q.note): under it, in grey
    if x.q.note then add_note(x.q.note, not x.seen, group) end
  end
  -- the entry's own note: once all its lines are seen
  local done = e.got == e.total
  if e.note and (done or st.all) then
    rows[#rows + 1] = { rule = true }
    add_note(e.note, not done)
  end
  -- the groups of more than one quote: a bar down their rows
  local names = {}
  for _, r in ipairs(rows) do
    if r.name and r.group then names[r.group] = (names[r.group] or 0) + 1 end
  end
  for _, r in ipairs(rows) do r.bar = r.group and names[r.group] > 1 end
  for _, n in ipairs(e.links) do
    rows[#rows + 1] = { rule = true }
    rows[#rows + 1] = { text = K("→ ") .. K(n), link = true }
  end
  return rows
end

local function pick(i)
  st.sel = i
  st.rows = build_rows(st.items[i])
  st.top = 1
  st.reading = false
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

local function start(every)
  local all = show_all()
  st = { items = build_items(all, every), all = all }
  pick(1)
  require("sound").effect(2)
end

-- 도감 > 용어 사전 of the field menu (lua/field_menu.lua): from the menu's coroutine, held
-- there until the glossary closes (update() has the ticks meanwhile).
function M.open()
  if st or not may_open() then return end
  start()
  while st do G.wait_frame() end
end

-- The start menu's 도감을 본다. (title.lua): the lines of every play (bookarchive.lua).
function M.open_every()
  if st then return end
  start(true)
  while st do G.wait_frame() end
end

local function last_top() return math.max(1, #st.rows - ROWS + 1) end

-- main.lua update(): true while the glossary has the tick (the game is not run).
function M.update()
  local keys = G.keys
  if not st then
    if not keys.pressed_key("glossary") or not may_open() then return false end
    start()
    return true
  end
  if keys.pressed_key("glossary") then close(); return true end
  -- Two places: the list of entries, and with Enter the entry's lines (st.reading), Esc
  -- back to the list. Up / down (repeating while held, or the wheel): the entry, or a line
  -- of the entry; left / right, PgUp / PgDn: a page of the lines in both.
  if keys.cancel() then
    if st.reading then st.reading = false; G.keys.take_cancel() else close() end
    return true
  end
  if not st.reading and keys.confirm() and #st.items > 0 then
    st.reading = true
    require("sound").effect(2)
    return true
  end
  local dir = keys.held("up") and -1 or keys.held("down") and 1 or 0
  local step = 0
  if dir ~= 0 then
    if dir ~= st.held then st.held, st.held_for = dir, 0; step = dir
    else
      st.held_for = st.held_for + 1
      if st.held_for >= REPEAT_DELAY and (st.held_for - REPEAT_DELAY) % REPEAT_EVERY == 0 then step = dir end
    end
  else
    st.held = nil
  end
  if step == 0 then step = keys.take_wheel() end
  local d = 0
  if st.reading then
    d = step
  elseif step ~= 0 and #st.items > 0 then
    local i = math.min(math.max(1, st.sel + step), #st.items)
    if i ~= st.sel then pick(i) end
  end
  if keys.pressed_key("pgup") or keys.pressed_key("left") then d = -(ROWS - 1)
  elseif keys.pressed_key("pgdn") or keys.pressed_key("right") or (st.reading and keys.confirm()) then
    d = ROWS - 1
  end
  if d ~= 0 then st.top = math.min(math.max(1, st.top + d), last_top()) end
  return true
end

local function rect(x, y, w, h, c, a) gfx.overlay_rect(x, y, w, h, c, a) end

function M.draw()
  if not st then return end
  rect(0, 0, 640, 400, COL.back, 230)
  gfx.overlay_text(LIST_X, 6, K("용어 사전"))
  local total = #load_data().items
  gfx.overlay_text(632, 6, string.format("%d/%d", #st.items, total), 160, "right")
  if #st.items == 0 then
    gfx.overlay_text(LIST_X, TOP + ROW_H, K("아직 알게 된 용어가 없습니다."), 160)
  end
  -- entries
  local first = math.max(1, math.min(st.sel - ROWS // 2, #st.items - ROWS + 1))
  for i = 0, ROWS - 1 do
    local e = st.items[first + i]
    if not e then break end
    local y = TOP + i * ROW_H
    if first + i == st.sel then rect(LIST_X - 4, y, LIST_W, ROW_H - 2, COL.pick, st.reading and 110 or nil) end
    gfx.overlay_text(LIST_X, y, K(e.name), st.reading and first + i ~= st.sel and 140 or nil)
    -- lines seen of the entry's lines; brighter when all are seen
    gfx.overlay_text(LIST_X + LIST_W - 12, y, string.format("%d/%d", e.got, e.total),
      e.got == e.total and 220 or 130, "right")
  end
  rect(TEXT_X - 12, TOP, st.reading and 2 or 1, ROWS * ROW_H, st.reading and COL.pick or COL.rule)
  -- the entry's lines
  for i = 0, ROWS - 1 do
    local r = st.rows[st.top + i]
    if not r then break end
    local y = TOP + i * ROW_H
    local a = r.dim and 110 or nil
    if r.bar then rect(TEXT_X - 9, y, 2, ROW_H, COL.pick, r.dim and 120 or nil) end
    if r.rule then
      rect(TEXT_X, y + ROW_H // 2 - 1, 632 - TEXT_X, 1, COL.rule)
    elseif r.name then
      rect(TEXT_X - 4, y, 632 - TEXT_X + 4, ROW_H - 2, COL.bar, r.dim and 120 or nil)
      if r.name ~= "" then gfx.overlay_text(TEXT_X, y, r.name, a) end
    elseif r.note then
      gfx.overlay_text(TEXT_X, y, r.text, a, nil, COL.note)
    else
      gfx.overlay_text(TEXT_X, y, r.text, a)
    end
  end
  local n = #st.rows
  if n > ROWS then
    local h = ROWS * ROW_H
    local bh = math.max(8, h * ROWS // n)
    local by = TOP + (h - bh) * (st.top - 1) // (n - ROWS)
    rect(634, TOP, 3, h, COL.rule)
    rect(633, by, 5, bh, 0xc0c0c0)
  end
  if st.reading then
    gfx.overlay_text(LIST_X, 400 - 22,
      F("↑↓ 줄   ←→ 쪽   Esc 목록   %s 닫기", G.keys.key_text("glossary")), 180)
  else
    gfx.overlay_text(LIST_X, 400 - 22,
      F("↑↓ 항목   Enter 읽기   ←→ 쪽   %s·Esc 닫기", G.keys.key_text("glossary")), 180)
  end
end

return M
