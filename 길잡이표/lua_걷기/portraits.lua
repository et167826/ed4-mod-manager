-- Dialogue portraits: a picture of the speaking character next to the dialogue window.
--
-- Who speaks: op 13 gives the character code directly (party members c00..c12, the order
-- of the name table ds:0x2614); op 12 (scene object name) and op 15 (name string) are
-- matched against the speaker names of the character table. Narration, an empty name or
-- an unknown name shows no portrait.
--
-- Which picture: each character has a default portrait. A directive "CODE=PORTRAIT"
-- makes the character use another picture from that point on, "CODE=" restores the
-- default, "*=" restores everyone, "speaker=CODE" makes CODE the speaker of the current
-- text (a name that does not identify the character by itself, e.g. Shannon as 'woman'
-- before she gives her name). Several directives are separated by ';'. All overrides
-- are dropped when a scene is entered, except those written with " keep"
-- ("c00=p01_e03 keep").
--
-- Directives come from two places:
--   * an expression pack (text file, see data/portraits/expressions_psp.tsv) that puts
--     directives at a page of a text, without changing the game's scripts. A text is named
--     by its key in the language tables (lua/lang.lua), so the directives stay with it
--     when a mod moves it. The pack is parsed once at start-up.
--   * scripts written for this engine: op 90 "DIRECTIVES" (engine-only op, string
--     operand), or inside an op 0f text, 0x0E DIRECTIVES 0x0E at the point where the
--     change should happen.
--
-- Options (command line --name value, or name=value in lantern.ini):
--   portrait-dir DIR        folder with the pictures, PORTRAIT.png (no folder = no portraits)
--   portrait-mode M         expressions (default) = character defaults + expression pack,
--                           defaults = character defaults only, off
--   portrait-pack-psp FILE  expression pack, drawn up from the PSP pictures themselves
--                           (default data/portraits/expressions_psp.tsv; for the data of
--                           the scenario-restore + mistranslation mod:
--                           data/portraits/expressions_psp_restore.tsv). A pack line
--                           "default CODE PORTRAIT" gives the character another default.
--   portrait-characters F   character table (default data/portraits/characters.tsv)
--   portrait-rect X,Y,W,H   where the picture is drawn on the 640x400 screen

local M = {}

local enabled = false
local dir                      -- portrait folder, ending in '/'
local chars = {}               -- code -> default portrait id
local by_name = {}             -- speaker name (game code page) -> code
local party_code = {}          -- op 13 character number -> code
local pack = {}                -- text key -> list of { page =, line =, acts = }
local override = {}            -- code -> { id = portrait, keep = bool }
local speaker                  -- code of the current speaker, nil = none
local pending                  -- acts waiting for the next character of a text
local rect = { 402, 110, 174, 154 }

local function split_tabs(line)
  local t = {}
  for f in (line .. "\t"):gmatch("([^\t]*)\t") do t[#t + 1] = f end
  return t
end

local function lines(text)
  text = text:gsub("^\xef\xbb\xbf", "")
  return text:gmatch("([^\r\n]*)\r?\n?")
end

-- "c00=p01_e03; p03= ; *= ; c01=p05_e01 keep" -> list of { code, id | false, keep }
local function parse(s)
  local acts = {}
  for part in s:gmatch("[^;]+") do
    local code, rest = part:match("^%s*([%w*]+)%s*=%s*(.-)%s*$")
    if code then
      local id, flag = rest:match("^(%S*)%s*(%a*)$")
      acts[#acts + 1] = { code, (id ~= "" and id) or false, flag == "keep" }
    end
  end
  return acts
end
M.parse = parse

local trace = engine.arg("trace") ~= nil

local function apply(acts)
  for _, a in ipairs(acts) do
    local code, id, keep = a[1], a[2], a[3]
    if trace then engine.log("portrait: " .. code .. "=" .. (id or "") .. (keep and " keep" or "")) end
    if code == "speaker" then
      speaker = id or nil
    elseif code == "*" then
      override = {}
    elseif id then
      override[code] = { id = id, keep = keep }
    else
      override[code] = nil
    end
  end
end
M.apply = apply

local function load_characters(path)
  local text = engine.read_file(path)
  if not text then return false end
  for line in lines(text) do
    if line ~= "" and line:sub(1, 1) ~= "#" then
      local f = split_tabs(line)
      local code, default, speakers = f[1], f[2], f[3] or ""
      chars[code] = default
      for item in (speakers .. " / "):gmatch("(.-)%s+/%s+") do
        local name = item:match("^%s*(.-)%s*$")
        if name ~= "" then by_name[engine.cp949(name)] = code end   -- lang: key (the game's Korean names)
      end
      local n = code:match("^c(%d%d)$")
      if n then party_code[tonumber(n)] = code end
    end
  end
  return true
end

local function load_pack(path)
  local text = engine.read_file(path)
  if not text then return false end
  local n = 0
  for line in lines(text) do
    if line ~= "" and line:sub(1, 1) ~= "#" then
      local f = split_tabs(line)
      if f[1] == "default" and f[2] and f[3] then
        chars[f[2]] = f[3]
      elseif f[3] then
        local page, line_no = f[2]:match("^(%d+)%.?(%d*)$")
        if page then
          local at = pack[f[1]] or {}
          pack[f[1]] = at
          at[#at + 1] = { page = tonumber(page), line = tonumber(line_no) or 1, acts = parse(f[3]) }
          n = n + 1
        end
      end
    end
  end
  return true, n
end

local inited = false

-- opts (settings screen): dir / mode instead of the command line ones.
function M.init(opts)
  opts = opts or {}
  local mode = opts.mode or engine.arg("portrait-mode") or "expressions"
  local d = opts.dir or engine.arg("portrait-dir")
  if not d or d == "" or mode == "off" then return end
  dir = d:gsub("[/\\]$", "") .. "/"
  local data = engine.exe_dir() .. "data/portraits/"
  local cpath = engine.arg("portrait-characters") or (data .. "characters.tsv")
  if not load_characters(cpath) then
    engine.log("portraits: cannot read " .. cpath .. ", portraits off")
    return
  end
  if mode == "expressions" then
    local ppath = engine.arg("portrait-pack-psp") or (data .. "expressions_psp.tsv")
    if not ppath:match("^%a:") and not ppath:match("^[/\\]") then ppath = engine.exe_dir() .. ppath end
    local ok, n = load_pack(ppath)
    if not ok then engine.log("portraits: cannot read " .. ppath .. ", defaults only") end
  end
  local r = engine.arg("portrait-rect")
  if r then
    local t = {}
    for v in r:gmatch("-?%d+") do t[#t + 1] = tonumber(v) end
    if #t == 4 then rect = t end
  end
  inited = true
  enabled = true
end

-- Settings screen: portraits on / off; the first time on loads them from `dir`.
function M.set(on, dir)
  if not on then enabled = false
  elseif inited then enabled = true
  else M.init({ dir = dir, mode = "expressions" }) end
  return enabled
end
function M.enabled() return enabled end

-- The pack's directives for the text of key `key`, shown as s: byte offset in s -> acts, or
-- nil. A page or line s does not have counts as its last one.
function M.anchors(key, s)
  local list = enabled and pack[key]
  if not list then return nil end
  local pages = { { 0 } }                -- page -> line -> byte offset it begins at
  local i = 1
  while i <= #s do
    local b = s:byte(i)
    if b == 1 then
      local p = pages[#pages]
      p[#p + 1] = i
    elseif b == 2 then
      pages[#pages + 1] = { i }
    end
    i = i + ((b >= 0x81 and i < #s) and 2 or 1)
  end
  local out = {}
  for _, e in ipairs(list) do
    local p = pages[math.min(e.page, #pages)]
    local at = p[math.min(e.line, #p)]
    local acts = out[at] or {}
    out[at] = acts
    for _, a in ipairs(e.acts) do acts[#acts + 1] = a end
  end
  return out
end

-- Scene entered: overrides without "keep" are dropped.
function M.scene_changed()
  for code, o in pairs(override) do
    if not o.keep then override[code] = nil end
  end
  speaker = nil
  pending = nil
end

function M.party_speaker(k) return party_code[k] end
function M.named_speaker(name) return by_name[name] end
function M.set_speaker(code) speaker = code end

-- Directives reached at a byte of a text; they take effect at the next character put on
-- the window, so a page break triggered by that character comes first.
function M.at_text(acts)
  if not pending then pending = {} end
  for _, a in ipairs(acts) do pending[#pending + 1] = a end
end

function M.flush()
  if pending then
    apply(pending)
    pending = nil
  end
end

function M.current()
  if not enabled or not speaker then return nil end
  local o = override[speaker]
  return (o and o.id) or chars[speaker]
end

-- Draws the current speaker's portrait (inside draw()). A flashback variant id
-- (PORTRAIT@sepia) falls back to the plain picture if its file is missing.
function M.draw()
  local id = M.current()
  if not id then return end
  local x, y, w, h = rect[1], rect[2], rect[3], rect[4]
  if not gfx.overlay(dir .. id .. ".png", x, y, w, h) then
    local base = id:match("^(.-)@")
    if base then gfx.overlay(dir .. base .. ".png", x, y, w, h) end
  end
end

return M
