-- Built-in fixes of bugs and typos of the original game, written in the mod format of the
-- DOS mod manager (mod.toml) so the same file serves both. Only the entry kinds below are
-- read; any other kind in a fix file is an error.
--
--   [[hook]]  scene = "F#51", at = 0x199, expect = "hex", body = ["hex", ...]
--             the 3 bytes at `at` become a jump (op 02) to the body, appended to the
--             scene's code; the body jumps back itself. `expect` must match first.
--   [[tile]]  find_sha1 = "...", pixels = """16 rows of hex colour digits"""
--             tile pictures replaced in every tileset that holds them (scene.add_tile_fix).
--
-- Which fixes: ini / command line `fixes` = ids separated by spaces or commas (default:
-- all of DEFAULT); each is the folder data/fixes/ID with mod.toml. `fixes=` (empty) = none.

local M = {}

local DEFAULT = "deck-blackout-fix sword-guild-sign crossroads-farewell-fix"

local sources = {}      -- the mod.toml texts in use
local hooks = {}        -- scene tag -> { {at, expect, body}, ... }

-- ---------------------------------------------------------------------------------------
-- TOML subset: [[array tables]], key = "string" | """multi-line""" | integer (0x..) |
-- [ "string", ... ] (may span lines), # comments.

local function parse_toml(text, where)
  local root, cur = {}, nil
  cur = root
  local i, n = 1, #text
  local line_no = 1
  local function fail(msg) error(string.format("%s:%d: %s", where, line_no, msg), 0) end
  local function skip_ws()
    while i <= n do
      local c = text:sub(i, i)
      if c == " " or c == "\t" or c == "\r" then i = i + 1
      elseif c == "\n" then i = i + 1; line_no = line_no + 1
      elseif c == "#" then
        local e = text:find("\n", i, true) or n + 1
        i = e
      else return end
    end
  end
  local function value()
    skip_ws()
    if text:sub(i, i + 2) == '"""' then
      local e = text:find('"""', i + 3, true) or fail("unterminated string")
      local s = text:sub(i + 3, e - 1)
      for _ in s:gmatch("\n") do line_no = line_no + 1 end
      i = e + 3
      return (s:gsub("^\r?\n", ""))
    elseif text:sub(i, i) == '"' then
      local e = text:find('"', i + 1, true) or fail("unterminated string")
      local s = text:sub(i + 1, e - 1)
      i = e + 1
      return s
    elseif text:sub(i, i) == "[" then
      i = i + 1
      local t = {}
      while true do
        skip_ws()
        if text:sub(i, i) == "]" then i = i + 1 return t end
        t[#t + 1] = value()
        skip_ws()
        if text:sub(i, i) == "," then i = i + 1 end
      end
    else
      local tok = text:match("^[%w_%.%-]+", i) or fail("bad value")
      i = i + #tok
      if tok == "true" then return true elseif tok == "false" then return false end
      return math.tointeger(tonumber(tok)) or fail("bad value " .. tok)
    end
  end
  while true do
    skip_ws()
    if i > n then break end
    local arr = text:match("^%[%[%s*([%w_]+)%s*%]%]", i)
    if arr then
      i = i + #text:match("^%[%[[^%]]*%]%]", i)
      root[arr] = root[arr] or {}
      root.__arrays = root.__arrays or {}
      root.__arrays[arr] = true
      cur = {}
      table.insert(root[arr], cur)
    else
      local key = text:match("^[%w_]+", i) or fail("expected a key")
      i = i + #key
      skip_ws()
      if text:sub(i, i) ~= "=" then fail("expected =") end
      i = i + 1
      cur[key] = value()
    end
  end
  return root
end

local function hex(s, where)
  local h = s:gsub("%s", "")
  if #h % 2 ~= 0 or h:find("[^%x]") then error(where .. ": bad hex " .. s, 0) end
  return (h:gsub("%x%x", function(x) return string.char(tonumber(x, 16)) end))
end

-- Same encoding as decode_tile (src/scene.cpp): per tile 4 planes x 16 rows, big-endian
-- words, leftmost pixel = bit 15.
local function tiles_from_pixels(text, where)
  local rows = {}
  for line in text:gmatch("[^\r\n]+") do
    local r = line:gsub("%s", "")
    if #r > 0 then rows[#rows + 1] = r end
  end
  if #rows ~= 16 or #rows[1] % 16 ~= 0 then error(where .. ": pixels must be 16 rows, width a multiple of 16", 0) end
  local out = {}
  for t = 0, #rows[1] // 16 - 1 do
    for p = 0, 3 do
      for y = 1, 16 do
        local w = 0
        for x = 0, 15 do
          local v = tonumber(rows[y]:sub(t * 16 + x + 1, t * 16 + x + 1), 16)
          if (v >> p) & 1 ~= 0 then w = w | (0x8000 >> x) end
        end
        out[#out + 1] = string.char(w >> 8, w & 0xff)
      end
    end
  end
  return table.concat(out)
end

local KINDS = { hook = true, tile = true }

local function load_fix(id, log)
  local path = engine.exe_dir() .. "data/fixes/" .. id .. "/mod.toml"
  local text = engine.read_file(path)
  if not text then error("fix " .. id .. ": " .. path .. " not found", 0) end
  sources[#sources + 1] = id .. "\n" .. text:gsub("\r", "")
  local t = parse_toml(text, id)
  for k in pairs(t.__arrays or {}) do
    if not KINDS[k] then error("fix " .. id .. ": [[" .. k .. "]] is not supported", 0) end
  end
  for _, h in ipairs(t.hook or {}) do
    local list = hooks[h.scene] or {}
    hooks[h.scene] = list
    local body = {}
    for _, b in ipairs(h.body) do body[#body + 1] = hex(b, id) end
    list[#list + 1] = { at = h.at, expect = hex(h.expect, id), body = table.concat(body), id = id }
  end
  for _, tl in ipairs(t.tile or {}) do
    scene.add_tile_fix(tl.find_sha1, tiles_from_pixels(tl.pixels, id))
  end
  log(string.format("fix %s: %d hook(s), %d tile(s)", id, #(t.hook or {}), #(t.tile or {})))
end

function M.init(log)
  local list = engine.arg("fixes") or DEFAULT
  for id in list:gmatch("[^%s,]+") do load_fix(id, log) end
end

-- The fixes in use as one text (lua/guidecache.lua: a change makes other scene code).
function M.source() return table.concat(sources, "\0") end

-- Scene code with the hooks of that scene applied. A hook whose expected bytes are not
-- there (data not vanilla) is left out and logged.
function M.code(tag, bytes, log)
  local list = hooks[tag]
  if not list then return bytes end
  for _, h in ipairs(list) do
    if bytes:sub(h.at + 1, h.at + #h.expect) ~= h.expect then
      log(string.format("fix %s: %s @%#x does not match, not applied", h.id, tag, h.at))
    else
      local target = #bytes
      bytes = bytes:sub(1, h.at) .. string.char(0x02, target & 0xff, target >> 8)
        .. bytes:sub(h.at + 4) .. h.body
    end
  end
  return bytes
end

return M
