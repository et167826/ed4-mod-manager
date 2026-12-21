-- 전위문 자동 열기 (remaster option G.gate_key, 편의 기능): walking up against the locked
-- door of a warp gate uses the key, when the party has it, as picking it in the item menu
-- in front of the door does.
--
-- The three doors: A#16 (106,37), D#14 (71,29), E#35 (79,7). The item script of each scene
-- (header w5, run by 사용 with the item in ds:0xB14) looks for item 0xD2, the cell, the hero
-- facing up and the local flag "unlocked" (3, 3, 0x0A) still clear; then it sets the flag,
-- ds:0xB14 = 0 and state 0x14, which shows "... 사용했다" and the opened lock on the next
-- frame. The key is not used up. The flag is local to the visit, so the original asks for
-- the key again each time the scene is entered.
--
-- try() is called where an examine entry of the scene is about to run, the hero already
-- turned. It runs that item script and returns true when the script took the key; the
-- entry's own script ("열쇠가 걸려있다") is then left out.

local M = {}

local KEY = 0xd2
local GATES = { ["A#16"] = true, ["D#14"] = true, ["E#35"] = true }
local CLOSE = 0x610e       -- op 6e: closes the field menu, which is not open here

function M.try(G)
  if not GATES[G.tag] or G.header(5) == 0 or not G.items.has(KEY) then return false end
  local item, close = mem.r8(0xb14), mem.r8(CLOSE)
  mem.w8(0xb14, KEY)
  G.vm.run(G.code, G.header(5), 0x20)
  mem.w8(CLOSE, close)
  if mem.r8(0xb14) == 0 then return true end
  mem.w8(0xb14, item)
  return false
end

return M
