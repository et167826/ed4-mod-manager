-- Engine-only data of a save (remaster): a file next to each save file, same name with
-- the extension .LTX (SAVE\ED4_S013.DAT -> SAVE\ED4_S013.LTX). The save file itself stays
-- the DOS release's 2816 bytes; the original game never reads or writes .LTX files.
--
-- Format (little-endian):
--   "LNTX"            magic
--   u16 version       1
--   u16 n             number of sections
--   n times:          char[4] tag, u32 length, length bytes of data
-- Sections are read by tag; unknown tags are skipped. Tags in use:
--   "SEEN"            dialogue lines seen (seen.lua): u32 count, count x u64 line hashes
--   "JOBS"            notes of the job book (questbook.lua)
--   "OPTS"            play options (playopts.lua)
--   "MONS"            monsters met and beaten, items of their pages shown (monbook.lua)
--   "ITEM"            items the play has had (itembook.lua)
--   "MAGI"            spells the party has known (magicbook.lua)
--   "STOR"            items left with the innkeepers (storage.lua)
--   "TACT"            마법집중 by character (playopts.lua)
--   "AIRU", "AIR2"    전투설정 AI rules by character (playopts.lua)
--
-- A module with engine-only data registers a section: save() -> data string,
-- load(data), reset(). A save with no .LTX file (made by the DOS game) loads as reset.

local M = {}

local MAGIC, VERSION = "LNTX", 1
local sections = {}              -- { tag, save, load, reset } in registration order

function M.register(tag, s)
  assert(#tag == 4)
  s.tag = tag
  sections[#sections + 1] = s
end

-- Path of the file that goes with a save file.
function M.path(save_path)
  return (save_path:gsub("%.[^./\\]*$", "")) .. ".LTX"
end

function M.reset()
  for _, s in ipairs(sections) do s.reset() end
  local log = package.loaded["msglog"]          -- the message log is not saved: emptied
  if log then log.clear() end
end

function M.write(save_path, log)
  local parts = { string.pack("<c4I2I2", MAGIC, VERSION, #sections) }
  for _, s in ipairs(sections) do
    local data = s.save()
    parts[#parts + 1] = string.pack("<c4s4", s.tag, data)
  end
  local path = M.path(save_path)
  if not engine.write_file(path, table.concat(parts)) and log then log("cannot write " .. path) end
end

-- The sections named, as they are now: returns a function that puts them back.
function M.keep(tags)
  local kept = {}
  for _, s in ipairs(sections) do
    if tags[s.tag] then kept[#kept + 1] = { s, s.save() } end
  end
  return function()
    for _, k in ipairs(kept) do
      k[1].reset()
      k[1].load(k[2])
    end
  end
end

-- Every section reset, then those in the file loaded.
function M.read(save_path, log)
  M.reset()
  local path = M.path(save_path)
  local s = engine.read_file(path)
  if not s then return end
  local ok, err = pcall(function()
    local magic, version, n, pos = string.unpack("<c4I2I2", s)
    if magic ~= MAGIC or version ~= VERSION then error("not a version " .. VERSION .. " file") end
    local by_tag = {}
    for _, sec in ipairs(sections) do by_tag[sec.tag] = sec end
    for _ = 1, n do
      local tag, data
      tag, data, pos = string.unpack("<c4s4", s, pos)
      if by_tag[tag] then by_tag[tag].load(data) end
    end
  end)
  if not ok then
    M.reset()
    if log then log(path .. ": " .. tostring(err)) end
  end
end

function M.remove(save_path)
  engine.remove_file(M.path(save_path))
end

return M
