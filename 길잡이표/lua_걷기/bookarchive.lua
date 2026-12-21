-- Books of every play (remaster): the job, monster and item books as the start menu shows
-- them (title.lua 도감을 본다.). The books of a play (questbook.lua, monbook.lua,
-- itembook.lua) keep what that play has learnt in its save's .LTX file (sidecar.lua); this
-- record keeps what any play has learnt, and only grows: loading an older save or starting
-- a new game takes nothing from it.
--
-- File: BOOKS.LTX in the save folder (save.lua dir), the format of the .LTX files of the
-- saves (sidecar.lua: "LNTX", u16 version 1, u16 n, n x (char[4] tag, u32 length, data)).
-- Sections are those of the books, registered here: save() -> data, load(data), and
-- merge(block, sections), which takes in a save found on disk (block = its state ds:0..0xAFF,
-- sections = tag -> data of its .LTX file, may be empty).
--
-- A book that learns something calls M.changed(); the file is written at the next frame
-- (G.wait_frame), so what is learnt just before the game ends (the last battle) is kept.
-- With no file yet (the first start with this record) every save on disk is taken in once;
-- so are they for a section the file does not hold yet (a book added later).

local M = {}

local MAGIC, VERSION, NAME = "LNTX", 1, "BOOKS.LTX"
local sections = {}              -- { tag, save, load, merge } in registration order
local G
local loaded, dirty = false, false

function M.register(tag, s)
  assert(#tag == 4)
  s.tag = tag
  sections[#sections + 1] = s
end

local function path() return G.save.dir() .. "/" .. NAME end

-- tag -> data of a file in the .LTX format; empty when there is none or it cannot be read.
function M.read_sections(p)
  local out = {}
  local s = engine.read_file(p)
  if not s then return out end
  local ok = pcall(function()
    local magic, version, n, pos = string.unpack("<c4I2I2", s)
    if magic ~= MAGIC or version ~= VERSION then error("not a version " .. VERSION .. " file") end
    for _ = 1, n do
      local tag, data
      tag, data, pos = string.unpack("<c4s4", s, pos)
      out[tag] = data
    end
  end)
  if not ok then return {} end
  return out
end

local function write()
  local parts = { string.pack("<c4I2I2", MAGIC, VERSION, #sections) }
  for _, s in ipairs(sections) do
    parts[#parts + 1] = string.pack("<c4s4", s.tag, s.save())
  end
  G.save.make_dir()
  if not engine.write_file(path(), table.concat(parts)) then G.log("cannot write " .. path()) end
end

-- Every save on disk taken in by the sections given (the first start with this record,
-- or sections it does not hold yet).
local function take_in_saves(which)
  G.save.each_save(function(block, save_path)
    local secs = M.read_sections(require("sidecar").path(save_path))
    for _, s in ipairs(which) do
      local ok, err = pcall(s.merge, block, secs)
      if not ok then G.log("bookarchive " .. s.tag .. ": " .. tostring(err)) end
    end
  end)
end

-- Read once: the file, or the saves when there is none.
function M.load()
  if loaded then return end
  loaded = true
  local p = path()
  if engine.read_file(p) then
    local secs = M.read_sections(p)
    local missing = {}
    for _, s in ipairs(sections) do
      if secs[s.tag] then
        local ok, err = pcall(s.load, secs[s.tag])
        if not ok then G.log(p .. " " .. s.tag .. ": " .. tostring(err)) end
      else
        missing[#missing + 1] = s
      end
    end
    if #missing > 0 then take_in_saves(missing); dirty = true end
  else
    take_in_saves(sections)
    dirty = true
  end
end

function M.changed() dirty = true end

-- Called every frame (game.lua G.wait_frame).
function M.flush()
  if not dirty or not loaded then return end
  dirty = false
  write()
end

function M.init(game)
  G = game
  M.load()
end

return M
