-- 다리 늘 연결 (remaster option G.cave_bridges, 편의 기능): the cliff bridges before
-- 피트동굴 (J#85), 쿠쿠일동굴 (J#100) and 비샤나동굴 (J#125) are always whole, as with the
-- DOS mod 동굴다리_연결 (cave-bridge-connected 1.0.0): same scenes, offsets and bytes.
--
-- On entering the scene its init script stamps the bridge cells of map J#35 (15..18 x
-- 11..26) with op 49: 49 00 20 04 10 1e 0b = whole bridge (copied from map 0,32),
-- 49 2a 20 04 10 1e 0b = broken bridge (from 21,32). The conditional jump (01 expr 60 addr)
-- choosing between them becomes a jump (02 addr) to the whole one:
--   J#85   broken while jobs 0x23 and 0x30 are both not posted
--   J#100  broken until flag 0xb8 (job 0x4b done)
--   J#125  broken until flag 0xb6 (job 0x4c done)
-- op 49 copies the whole map words, height and passability with the picture, so the
-- stamped bridge can be walked. The examine events at both ends ((16,22) and (16,14):
-- "다리가 끊어져 있어" / Rael's teleport) get 00 (end) as their first byte. Rael's teleport
-- is used at these three bridges only (the teleport of J#191 is a ring item).
-- Left as they are: the information broker's "다리가 부서져 있어" (B#68, D#101) and the
-- job check of the keeper at the entrance of 비샤나동굴.
--
-- The patched bytes are taken at scene load (game.lua load_scene), so switching the option
-- inside one of these scenes takes effect from the next entry. A patch whose expected bytes
-- are not there (data changed by a mod) is left out and logged.

local M = {}

local PATCHES = {
  ["J#85"] = {
    { 0xc8, "01 7b 69 23 00 62 7b 69 30 00 62 67 60 e1 00", "02 e1 00" },
    { 0xfe, "01 7b 69 1d 02 62 60", "00" },          -- lower end (talk while job 0x1d is taken)
    { 0x110, "01 88 df 1d 62 60", "00" },            -- upper end
  },
  ["J#100"] = {
    { 0x181, "01 c0 b8 61 60 92 01 49 00 20 04 10 1e 0b", "02 88 01" },
    { 0x1ae, "01 c0 b8 61 66 7b 69 4b", "00" },
    { 0x1e9, "01 c0 b8 61 66 88 df 4b", "00" },
  },
  ["J#125"] = {
    { 0x12f, "01 c0 b6 61 60 40 01 49 00 20 04 10 1e 0b", "02 36 01" },
    { 0x15d, "01 c0 b6 61 66 60 7c 01", "00" },
    { 0x17d, "01 c0 b6 61 66 60 9a 01", "00" },
  },
}

local function hex(s)
  return (s:gsub("%s", ""):gsub("%x%x", function(x) return string.char(tonumber(x, 16)) end))
end

-- Scene code with the bridge patches of that scene (none for other scenes). All patches of
-- a scene are checked first: if any expected bytes differ, the scene is left unchanged.
function M.code(tag, bytes, log)
  local list = PATCHES[tag]
  if not list then return bytes end
  for _, p in ipairs(list) do
    local e = hex(p[2])
    if bytes:sub(p[1] + 1, p[1] + #e) ~= e then
      log(string.format("cave bridges: %s @%#x does not match, not applied", tag, p[1]))
      return bytes
    end
  end
  for _, p in ipairs(list) do
    local b = hex(p[3])
    bytes = bytes:sub(1, p[1]) .. b .. bytes:sub(p[1] + #b + 1)
  end
  log("cave bridges: " .. tag .. " patched")
  return bytes
end

return M
