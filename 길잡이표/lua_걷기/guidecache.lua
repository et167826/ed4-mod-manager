-- The job guide's reading of the scripts (lua/jobguide.lua analyse) kept in a file, so that
-- it is done once for a set of game data and not in every run: cache/jobguide.dat next to
-- lantern.exe. What it holds follows from the game data (mods too) and the engine's scripts
-- only, not from the play, so it belongs to no save.
--
-- File: a line "LNGC 1 KEY SUM", then Lua source text that builds the tables (run with no
-- globals). KEY = SHA-1 over the digest of the data archives in use, the built-in fixes in
-- use and the engine scripts that do the reading; SUM = SHA-1 of the text. A file of
-- another key (other data, another mod, another engine version) or a damaged one is not
-- used: the scripts are read again and the file is replaced.
--
-- Options: --guide-cache 0 (neither read nor written), --guide-cache-build 1 (write the
-- file and quit, lua/main.lua). A headless run reads the file but does not write it.

local fixes = require("fixes")

local M = {}

local CODE = { "jobguide", "guidecache", "vm", "warp", "questbook", "fixes" }

local function dir() return engine.exe_dir() .. "cache" end
local function path() return dir() .. "/jobguide.dat" end

local function off() return engine.arg("guide-cache") == "0" end

local key
local function key_now()
  if key then return key end
  local parts = { res.digest(), fixes.source() }
  local lua = engine.arg("lua") or (engine.exe_dir() .. "lua")
  for _, name in ipairs(CODE) do
    parts[#parts + 1] = name .. "\n" .. (engine.read_file(lua .. "/" .. name .. ".lua") or ""):gsub("\r", "")
  end
  key = engine.sha1(table.concat(parts, "\0"))
  return key
end

-- The tables of the file, or nil when there is none to use.
function M.load()
  if off() then return nil end
  local s = engine.read_file(path())
  if not s then return nil end
  local k, sum, at = s:match("^LNGC 1 (%x+) (%x+)\n()")
  if not k or k ~= key_now() then return nil end
  local body = s:sub(at)
  if engine.sha1(body) ~= sum then return nil end
  local fn = load(body, "=jobguide.dat", "t", {})
  if not fn then return nil end
  local ok, t = pcall(fn)
  return ok and type(t) == "table" and t or nil
end

-- Source text of table `root`: a table met once is written in place, one met more often
-- (the terms shared by steps) once as T[n] and by that name after. pause() is called
-- through the work (jobguide.lua: it lets the frame go on).
local RESERVED = {}
for w in ("and break do else elseif end false for function global goto if in local nil not or repeat return then true until while"):gmatch("%a+") do
  RESERVED[w] = true
end
local DEEP = 30                  -- tables in place inside each other at most

local function text_of(root, pause)
  local met = {}
  local function count(t)
    pause()
    if met[t] then met[t] = met[t] + 1; return end
    met[t] = 1
    for _, v in pairs(t) do if type(v) == "table" then count(v) end end
  end
  count(root)
  local out, names, open, n = { "local T={}" }, {}, {}, 0
  local value
  local function fields(t, depth)
    pause()
    if open[t] then error("a table inside itself") end
    open[t] = true
    local p, len = {}, 0
    while t[len + 1] ~= nil do             -- (#t may pass over a gap: tables by scene id)
      len = len + 1
      p[len] = value(t[len], depth)
    end
    for k, v in pairs(t) do
      if not (math.type(k) == "integer" and k >= 1 and k <= len) then
        if type(k) == "table" then error("a table as a key") end
        local name = type(k) == "string" and k:match("^[%a][%w_]*$")
        p[#p + 1] = (name and not RESERVED[name] and name or "[" .. value(k, depth) .. "]") .. "=" .. value(v, depth)
      end
    end
    open[t] = nil
    return "{" .. table.concat(p, ",") .. "}"
  end
  function value(v, depth)
    local ty = type(v)
    if ty == "table" then
      if names[v] then return names[v] end
      if met[v] == 1 and depth < DEEP then return fields(v, depth + 1) end
      local s = fields(v, 0)
      n = n + 1
      names[v] = "T[" .. n .. "]"
      out[#out + 1] = names[v] .. "=" .. s
      return names[v]
    elseif ty == "string" or ty == "number" then return string.format("%q", v)
    elseif ty == "boolean" then return tostring(v) end
    error("a " .. ty .. " in the tables")
  end
  local r = value(root, 0)
  out[#out + 1] = "return " .. r
  return table.concat(out, "\n")
end

-- Is the file to be written in this run?
function M.writes()
  return not off() and (not engine.headless() or engine.arg("guide-cache-build") ~= nil)
end

-- Writes the file; false and the reason when it cannot be (the game goes on without it).
function M.save(root, pause)
  local ok, body = pcall(text_of, root, pause)
  if not ok then return false, body end
  pause(true)
  local head = "LNGC 1 " .. key_now()
  pause(true)
  head = head .. " " .. engine.sha1(body) .. "\n"
  pause(true)
  engine.make_dir(dir())
  if not engine.write_file(path(), head .. body) then
    return false, "cannot write " .. path()
  end
  return true
end

return M
