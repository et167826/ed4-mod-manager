-- Text shown on the screen: every text has a key, and the language being shown has a table
-- key -> text. Korean is a language like the others: its table holds the Korean of the
-- original data, so the game's Korean bytes are only a fallback for a key no table has.
--
-- Keys
--   a text of the original data: its place there (구4_도구\언어팩\lang_common.text_id)
--     "<record>@<offset>"   string of a script op (0f, 15, 58, 3b), item descriptions too
--     "<scene>.n<k>"        name k of the scene's name table (op 12)
--     "place.<k>", "mon.<m>", "job.<j>.t" / ".a" / ".b", "ds.<address>" (the program's strings)
--     "opening.<n>", "ending.<n>", "credits.<n>"   lines of the opening / ending programs
--     "ui:<literal>"        Lantern's own text: a Korean literal of the Lua sources (K, F)
--   a text a mod puts in the data: the key the mod gives it, written after the text itself as
--     0C <key> (ed4mm builds it so for Lantern): a string of the data that holds 0C <key> has
--     that key wherever it lies; the 0C and the key are not shown.
--
-- Tables (UTF-8, tab separated, a header line with the columns id and text; an empty text or
-- "=" is no text). Read once, in this order, a later one over an earlier one:
--   lang/<code>/*.tsv          the original data's texts (next to lantern.exe, or --lang-dir DIR
--                              holding <code>/), files FILES below
--   lang/<mod id>/<code>.tsv   of each mod of the mod folder in use, in the order of its
--                              lang/mods.txt (ed4mm build writes it)
-- Notation of the texts: line break \n, page break {p}\n, {clear} {erase} {location} {item}
-- {rose} {name} {c4} {c7} {c8}, other bytes {xNN}, backslash \\. Lantern's own texts ("ui:"):
-- \n is a line break of the text drawn.
-- Korean is converted to CP949. Another language's characters get two-byte codes of their own
-- (lead 0x81..0x9F, trail 0x80..0xFE, not KS X 1001) when the table is read, their glyphs
-- from lang/<code>/font.bin (구4_도구\언어팩\make_font.py) added to the game font.
-- lang/<code>/lang.tsv: "name" (the language's name in itself), "hang" (closing punctuation
-- that may stand past the line end).
-- A text no table has is shown as the data has it and noted with --lang-missing FILE.

local M = {}
local on = false
M.OTHER = "ja"

local FILES = { "script", "item_desc", "fill_script", "names", "place", "monster", "job", "ds",
                "story", "ui", "lang" }

local KO = {}                          -- key -> Korean (CP949)
local OTHER = {}                       -- key -> the other language's text (game bytes)
local DS_LEN = {}                      -- ds address -> length of the original string there
local STORY = { ko = {}, other = {} }  -- name -> list of lines (program format, no end words)
local INFO = {}                        -- the other language's "name", "hang"
local missing                          -- --lang-missing FILE: what was shown in Korean
local missing_seen = {}
local base_dir                         -- folder of the original data's tables (holding <code>/)

function M.on() return on end

-- A Korean syllable (KS X 1001 rows 0x30..0x48) somewhere in s (CP949 or the codes of the
-- other language), read character by character.
local KOREAN = "[\176-\200][\161-\254]"
local function korean(s)
  if not s:find(KOREAN) then return false end
  local i, n = 1, #s
  while i <= n do                      -- character by character: "？？" (A3 BF A3 BF) holds BF A3
    local b = s:byte(i)
    if b >= 0x81 then
      if b >= 0xb0 and b <= 0xc8 and (s:byte(i + 1) or 0) >= 0xa1 then return true end
      i = i + 2
    else
      i = i + 1
    end
  end
  return false
end
M.korean = korean

local function note_missing(s, is_utf8)
  if not missing or missing_seen[s] then return end
  missing_seen[s] = true
  local ok, u = true, s
  if not is_utf8 then ok, u = pcall(engine.utf8, s) end
  missing[#missing + 1] = ok and u or s
  engine.write_file(missing.path, table.concat(missing, "\n") .. "\n")
end
M.note_missing = note_missing

-- Text that reaches the screen while the other language is on should hold no Korean: what
-- does is noted (--lang-missing), a check that nothing was left out of the tables.
function M.check(s)
  if on and missing and korean(s) then note_missing("draw: " .. s) end
  return s
end

-- ---------------------------------------------------------------------------------------
-- Reading the tables

-- Rows of a table: f(id, text) for each row (text "" when it has none, "=" left out).
local function each_row(data, f)
  if not data then return end
  data = data:gsub("^\239\187\191", "")
  local ci, ct
  for l in data:gmatch("[^\n]+") do
    local line = l:gsub("\r$", "")
    local cols = {}
    for c in (line .. "\t"):gmatch("([^\t]*)\t") do cols[#cols + 1] = c end
    if not ci then
      for i, h in ipairs(cols) do
        if h == "id" then ci = i elseif h == "text" then ct = i end
      end
      if not ci or not ct then return end
    else
      local id, t = cols[ci], cols[ct]
      if id and id ~= "" and t ~= "=" then f(id, t or "") end
    end
  end
end

local CTRL = { { "{p}\\n", "\2" }, { "{p}", "\2" }, { "\\n", "\1" }, { "{clear}", "\3" }, { "{erase}", "\4" },
               { "{location}", "\5" }, { "{item}", "\6" }, { "{rose}", "\7" }, { "{name}", "\8" },
               { "{c4}", "\20" }, { "{c7}", "\23" }, { "{c8}", "\24" } }
local UI_CTRL = { { "\\n", "\n" } }

-- Notation -> bytes: the control notation (ctrl), {xNN}, \\; chars(s) for the rest.
local function decode(t, chars, ctrl)
  local out, i = {}, 1
  while i <= #t do
    local j = t:find("[{\\]", i)
    if not j then out[#out + 1] = chars(t:sub(i)); break end
    if j > i then out[#out + 1] = chars(t:sub(i, j - 1)) end
    local from, to
    for _, c in ipairs(ctrl) do
      if t:sub(j, j + #c[1] - 1) == c[1] then from, to = c[1], c[2]; break end
    end
    if not from then
      local x = t:match("^{x(%x%x)}", j)
      if x then from, to = "{x" .. x .. "}", string.char(tonumber(x, 16))
      elseif t:sub(j, j + 1) == "\\\\" then from, to = "\\\\", "\\" end
    end
    if from then
      out[#out + 1] = to; i = j + #from
    else
      out[#out + 1] = chars(t:sub(j, j)); i = j + 1
    end
  end
  return table.concat(out)
end

-- Korean: CP949 as it is (the file is converted at once, see read_table)
local function same(s) return s end

-- The other language's characters: two-byte codes of its own, glyphs from its font.bin.
local CODE = {}                        -- character (UTF-8) -> code bytes
local next_code = 0x8180
local FONT                             -- character -> 32 bytes of glyph rows
local new_glyphs = {}
local function load_font(code)
  FONT = {}
  local f = engine.read_file(base_dir .. code .. "/font.bin")
  local at = 1
  while f and at <= #f do
    local n = f:byte(at)
    FONT[f:sub(at + 1, at + n)] = f:sub(at + 1 + n, at + 32 + n)
    at = at + 33 + n
  end
end
local function code_of(ch)
  local c = CODE[ch]
  if c then return c end
  assert(next_code <= 0x9ffe, "lang: no codes left for the characters")
  c = string.char(next_code >> 8, next_code & 0xff)
  CODE[ch] = c
  local g = FONT[ch]
  if not g then
    g = string.rep("\0", 32)
    note_missing("glyph: " .. ch, true)
  end
  new_glyphs[#new_glyphs + 1] = c .. g
  next_code = next_code + 1
  if next_code & 0xff == 0xff then next_code = next_code + 0x81 end   -- trail 0x80..0xFE
  return c
end
local function other_chars(s)
  local out = {}
  for _, c in utf8.codes(s) do
    if c >= 0x20 and c < 0x7f then out[#out + 1] = string.char(c)
    else out[#out + 1] = code_of(utf8.char(c)) end
  end
  return table.concat(out)
end

-- A line of the opening / ending programs: half-width space 20, every other character two bytes.
local function story_line(t, korean_line)
  local out = {}
  local i = 1
  while i <= #t do
    local x1, x2 = t:match("^{x(%x%x)}{x(%x%x)}", i)
    if x1 then
      out[#out + 1] = string.char(tonumber(x1, 16), tonumber(x2, 16)); i = i + 12
    else
      local c = utf8.codepoint(t, i)
      local ch = utf8.char(c)
      if c == 0x20 then out[#out + 1] = " "
      elseif not korean_line then out[#out + 1] = code_of(ch)
      elseif c == 0x3000 then out[#out + 1] = "\x81\x40"     -- the programs' full-width space
      else out[#out + 1] = engine.cp949(ch) end
      i = i + #ch
    end
  end
  return table.concat(out)
end

-- Reads one table into the language's tables. korean_t: Korean (the data's CP949).
local function read_table(data, korean_t, base)
  if not data then return end
  if korean_t then
    local ok, d = pcall(engine.cp949, (data:gsub("^\239\187\191", "")))
    if not ok then
      engine.log("lang: a Korean table has text that is not CP949")
      return
    end
    data = d
  end
  local val = korean_t and KO or OTHER
  local story = korean_t and STORY.ko or STORY.other
  local chars = korean_t and same or other_chars
  each_row(data, function(id, t)
    local head = id:match("^(%a+)%.")
    if t == "" and head ~= "opening" and head ~= "ending" and head ~= "credits" then
      return                           -- no text (an empty line of the opening, ending: one)
    elseif id:sub(1, 3) == "ui:" then
      if not korean_t then
        local lit = decode(id:sub(4), function(s) return s end, UI_CTRL)
        val["ui:" .. lit] = decode(t, chars, UI_CTRL)
      end
    elseif head == "opening" or head == "ending" or head == "credits" then
      local n = tonumber(id:match("%.(%d+)$"))
      if n then
        if korean_t then t = engine.utf8(t) end
        story[head] = story[head] or {}
        story[head][n + 1] = story_line(t, korean_t)
      end
    elseif not korean_t and (id == "name" or id == "hang") then
      INFO[id] = other_chars(t)
    else
      local v = decode(t, chars, CTRL)
      val[id] = v
      if base and korean_t and head == "ds" then
        local a = tonumber(id:sub(4), 16)
        if a then DS_LEN[a] = #v end
      end
    end
  end)
end

-- The mods of the mod folder in use whose tables are read, in order.
local function mod_ids()
  local ids = {}
  for line in (res.file("lang/mods.txt") or ""):gmatch("[^\r\n]+") do
    local id = line:gsub("^\239\187\191", ""):match("^%s*(.-)%s*$")
    if id ~= "" then ids[#ids + 1] = id end
  end
  return ids
end

-- Is mod `id` in the mod folder in use?
function M.has_mod(id)
  for _, m in ipairs(mod_ids()) do if m == id then return true end end
  return false
end

local function read_language(code, korean_t)
  for _, f in ipairs(FILES) do
    read_table(engine.read_file(base_dir .. code .. "/" .. f .. ".tsv"), korean_t, true)
  end
  for _, id in ipairs(mod_ids()) do
    read_table(res.file("lang/" .. id .. "/" .. code .. ".tsv"), korean_t, false)
  end
  if #new_glyphs > 0 then
    font.add_glyphs(table.concat(new_glyphs))
    new_glyphs = {}
  end
end

local loaded                           -- nil: the other language not read yet, else whether it is there
local function ensure_other()
  if loaded == nil then
    load_font(M.OTHER)
    read_language(M.OTHER, false)
    loaded = next(OTHER) ~= nil
    if not loaded then engine.log("lang: no tables in " .. base_dir .. M.OTHER .. "/") end
    if loaded and missing then
      -- the check of what is drawn (M.check)
      local text, overlay_text = gfx.text, gfx.overlay_text
      gfx.text = function(x, y, s, ...) return text(x, y, M.check(s), ...) end
      gfx.overlay_text = function(x, y, s, ...) return overlay_text(x, y, M.check(s), ...) end
    end
  end
  return loaded
end

-- ---------------------------------------------------------------------------------------
-- Texts by key

-- The text of the key in the language shown (the other language, else Korean), else nil.
local function value(key)
  if on then
    local v = OTHER[key]
    if v then return v end
  end
  return KO[key]
end

-- The text of key as shown; s = the data's bytes for it (shown when no table has the key).
function M.text(key, s)
  local v = value(key)
  if not v then
    if on and s and korean(s) then note_missing(key .. " " .. s) end
    return s
  end
  if on and not OTHER[key] and korean(v) then note_missing(key) end
  return v
end

-- A string of the data without the key a mod wrote after it (0C <key>), and that key.
local KEYED = "\12[!-~]*"
function M.split(s)
  if not s:find("\12", 1, true) then return s, nil end
  return (s:gsub(KEYED, "")), s:match("\12([!-~]*)")
end

-- s without the full-width spaces before it: the Japanese names are padded with them to stand
-- at the right of the dialogue window.
function M.unpad(s)
  local pad = CODE["\u{3000}"]
  while pad and s:sub(1, 2) == pad do s = s:sub(3) end
  return s
end

local function place(rid, off) return string.format("%s@%04x", res.tag(rid or 0), off) end

-- String s of the script op at offset off of record rid (op 0f, 15, 58, 3b): the text shown,
-- its key, and s without the key.
function M.script(rid, off, s)
  local t, key = M.split(s)
  key = key or place(rid, off)
  return M.text(key, t), key, t
end

-- Key of the string of the script op at offset off of record rid, whether or not it is shown
-- (seen.lua records lines by it, so a line stays seen when a mod changes its Korean).
local STR_AT = { [0x0f] = 1, [0x15] = 1, [0x58] = 2, [0x3b] = 5 }
function M.text_key(rid, off)
  local d = res.get(rid)
  local skip = d and STR_AT[d:byte(off + 1) or 0]
  if skip then
    local e = d:find("\0", off + skip + 1, true)
    local _, key = M.split(d:sub(off + skip + 1, (e or #d + 1) - 1))
    if key then return key end
  end
  return place(rid, off)
end

-- The place ("E#70@0740") of the op 0f whose string has the key `key` written after it, in the
-- records of data file `letter` (A..J): a mod's line, or a line of the original data a mod
-- moved. Else, for a key that is a place, that place; nil when the data has no such text.
local keyed = {}                 -- letter -> { key = place }, read once
local function keyed_places(letter)
  local t = keyed[letter]
  if t then return t end
  t = {}
  keyed[letter] = t
  local misses = 0
  for n = 0, 0xfff do
    local tag = letter .. "#" .. n
    local d = res.get(tag)
    if d then
      misses = 0
      for i, key in d:gmatch("()\12([!-~]+)") do
        if not t[key] then
          local j = i - 1                         -- back to the op 0f that begins the string
          while j > 0 and d:byte(j) ~= 0x0f and d:byte(j) ~= 0 do j = j - 1 end
          if j > 0 and d:byte(j) == 0x0f then t[key] = string.format("%s@%04x", tag, j - 1) end
        end
      end
    else
      misses = misses + 1
      if misses > 16 then break end
    end
  end
  return t
end
function M.place_of(key, letter)
  return keyed_places(letter)[key] or key:match("^%u#%d+@%x+$")
end

-- Name k of the scene's name table (op 12), s its string in the data.
function M.npc_name(scene, k, s)
  local t, key = M.split(s)
  return M.text(key or (scene .. ".n" .. k), t)
end

-- Place name k (DATA12 #8).
function M.place(k, s) return M.text("place." .. k, s) end
-- Name of monster m (its record from the word table ds:0x2492, +0x2E).
function M.monster(m, s) return M.text("mon." .. m, s) end
-- String of job j (DATA12 #9): part "t" title, "a" / "b" the two strings of its description.
function M.job(j, part, s)
  local t, key = M.split(s)
  return M.text(key or string.format("job.%d.%s", j, part), t)
end

-- The zero-terminated string at data segment address a as it is shown: each string of the
-- program's own (the original's) that starts in it is its key's text ("ds.<address>"). A string a mod
-- wrote (an item's name) has its key after it.
local r8 = mem.r8
function M.ds_string(a)
  local t, p = {}, a
  while true do
    local b = r8(p)
    if b == 0 then break end
    local n = DS_LEN[p]
    local v = n and M.text(string.format("ds.%04x", p))
    if v then
      t[#t + 1] = v; p = p + n
    else
      t[#t + 1] = string.char(b); p = p + 1
    end
  end
  local s, key = M.split(table.concat(t))
  return key and M.text(key, s) or s
end

-- Lines of the opening / ending programs (name opening, ending, credits) in the language
-- shown, in the programs' format: half-width spaces, two-byte characters, no end words.
function M.story_lines(name)
  return on and STORY.other[name] or STORY.ko[name]
end
-- The same as the programs hold it: each line ends with 00 00, the text with FF FF.
function M.blob(name)
  local lines = M.story_lines(name)
  if not lines then return nil end
  local t = {}
  for i, l in ipairs(lines) do t[i] = l .. "\0\0" end
  return table.concat(t) .. "\xff\xff"
end

-- ---------------------------------------------------------------------------------------
-- Lantern's own text: every Korean literal of the Lua sources is a text of the other
-- language's table under "ui:<the literal>" (구4_도구\언어팩\ui_extract.py lists them, ja/ui.tsv).
-- Only K / F turn a literal into game bytes, at the time it is drawn (a value kept from the
-- time the module was loaded would not follow a change of language: noted as "load:").
--   K(s)        the literal s (UTF-8) in the language, else in Korean (CP949)
--   F(fmt, ...) string.format of the literal fmt in the language; the arguments are game
--               bytes or numbers. In Korean, "^" before a particle picks its form after the
--               formatted text before it (as the game's text: "%s^은 쓰러졌다.").
local cp949 = engine.cp949
-- called while a module is being loaded (a main chunk on the stack)?
local function in_load()
  for lv = 3, 40 do
    local info = debug.getinfo(lv, "S")
    if not info then return false end
    if info.what == "main" then return true end
  end
  return false
end

local PARTS = {}                       -- CP949 particle -> { after a final consonant, after a vowel }
for _, p in ipairs({ { "으로", "로" }, { "은", "는" }, { "이", "가" }, { "을", "를" }, { "과", "와" },
                     { "아", "야" }, { "이나", "나" }, { "이라", "라" } }) do
  local a, b = cp949(p[1]), cp949(p[2])
  PARTS[a] = { a, b }; PARTS[b] = { a, b }
end
local DIGIT_FINAL = { ["0"] = true, ["1"] = true, ["3"] = true, ["6"] = true, ["7"] = true, ["8"] = true }
local RO = cp949("으로")
local function particles(s)
  if not s:find("^", 1, true) then return s end
  local out, i = {}, 1
  while i <= #s do
    local b = s:byte(i)
    if b == 0x5e then
      local hit
      for n = 4, 2, -2 do
        local w = s:sub(i + 1, i + n)
        if PARTS[w] then hit = w; break end
      end
      if hit and #out == 0 then         -- nothing before it here: the game's printer picks it
        out[#out + 1] = "^" .. hit
        i = i + 1 + #hit
      elseif hit then
        local prev = table.concat(out)
        local fin
        local c = prev:byte(#prev)
        if c and c >= 0xa1 and #prev >= 2 and prev:byte(#prev - 1) >= 0xb0 then
          fin = font.final(prev:byte(#prev - 1) << 8 | c)
        elseif c and c >= 0x30 and c <= 0x39 then
          fin = DIGIT_FINAL[string.char(c)] and 1 or 0
        else
          fin = 0
        end
        local p = PARTS[hit]
        local pick = fin ~= 0 and p[1] or p[2]
        if p[1] == RO and fin == 8 then pick = p[2] end      -- ㄹ + 로
        out[#out + 1] = pick
        i = i + 1 + #hit
      else
        out[#out + 1] = "^"; i = i + 1
      end
    else
      local n = (b >= 0x81 and i < #s) and 2 or 1
      out[#out + 1] = s:sub(i, i + n - 1); i = i + n
    end
  end
  return table.concat(out)
end

local function ui_text(s)
  if missing and s:find("[\234-\237]") and in_load() then
    local info = debug.getinfo(3, "Sl")
    note_missing(string.format("load: %s:%d %s", info.short_src, info.currentline, s), true)
  end
  if on then
    local v = OTHER["ui:" .. s]
    if v then return v, true end
    if s:find("[\234-\237]") then note_missing("ui: " .. s, true) end
  end
  return cp949(s), false
end
function M.K(s)
  local t, own = ui_text(s)
  return own and t or particles(t)
end
function M.F(fmt, ...)
  local t, own = ui_text(fmt)
  t = string.format(t, ...)
  return own and t or particles(t)
end

-- Closing punctuation of the other language's codes (may stand past the line end, text.lua).
local hang_set
function M.is_hang(code)
  if not on then return false end
  if not hang_set then
    hang_set = {}
    local h = INFO.hang or ""
    for i = 1, #h - 1, 2 do hang_set[h:byte(i) << 8 | h:byte(i + 1)] = true end
  end
  return hang_set[code] == true
end

-- Name of the language being shown, in that language whatever is on (the Language rows):
-- 한국어, or the other language's own name (its lang.tsv "name", 日本語).
function M.name()
  if on then return INFO.name or M.OTHER end
  return engine.cp949("한국어")
end

function M.code() return on and M.OTHER or "ko" end

-- The other language on / off during the game (the settings screen and the system menu);
-- false when it has no tables. Text already on the screen stays as it is until drawn again.
function M.set(v)
  if v and not ensure_other() then return false end
  on = v and true or false
  return true
end

function M.init()
  local code = engine.arg("lang")
  if code and code ~= "" and code ~= "ko" then M.OTHER = code end
  base_dir = engine.arg("lang-dir")
  if base_dir then
    if not base_dir:match("^%a:") and not base_dir:match("^[/\\]") then base_dir = engine.exe_dir() .. base_dir end
    if not base_dir:match("[/\\]$") then base_dir = base_dir .. "/" end
  else
    base_dir = engine.exe_dir() .. "lang/"
  end
  local m = engine.arg("lang-missing")
  if m then missing = { path = m } end
  read_language("ko", true)
  if code == M.OTHER then M.set(true) end
end

return M
