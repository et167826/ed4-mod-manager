-- Scenes the player is never shown as a place to go to: the opening, the endings and the
-- scenes of events of the story (an exit record of a town that takes him into an event
-- scene: 세타's D#77..D#80). Left out of the map browser's list (lua/mapview.lua) and of the
-- exit arrows of the minimap and the map browser (lua/corner.lua exit_arrows): an arrow
-- whose scenes are all here is not drawn. The temple of 발크드 has its rooms twice, for the
-- first part of the story and after it (flag 0x54; E#21's door asks it): only those of the
-- part played are shown. 숨은 장면 보기 of the field menu's 디버그 (M.debug,
-- off at start, not saved) shows them all.

local vm = require("vm")

local M = {}

local TAGS = {
  ["A#5"] = true, ["A#6"] = true, ["A#55"] = true, ["A#56"] = true,
  ["E#14"] = true, ["E#28"] = true, ["E#29"] = true,
  ["C#13"] = true, ["D#30"] = true, ["D#59"] = true, ["D#63"] = true,
  ["D#77"] = true, ["D#78"] = true, ["D#79"] = true, ["D#80"] = true,
  ["F#11"] = true, ["G#10"] = true, ["G#11"] = true, ["G#70"] = true, ["G#75"] = true,
  ["G#79"] = true, ["G#83"] = true, ["G#87"] = true, ["G#91"] = true, ["G#92"] = true,
  ["G#96"] = true, ["G#100"] = true, ["G#104"] = true, ["G#108"] = true, ["G#112"] = true,
  ["G#116"] = true, ["G#120"] = true, ["G#124"] = true, ["G#128"] = true, ["G#132"] = true,
}

local LATER = 0x54                -- set at the end of the first part
local PART = { ["E#26"] = false, ["E#27"] = false, ["E#25"] = true, ["E#30"] = true }

M.debug = false

-- Is scene rid left out?
function M.hidden(rid)
  if M.debug then return false end
  local tag = res.tag(rid)
  return TAGS[tag] == true or PART[tag] ~= nil and PART[tag] ~= vm.flag(LATER)
end

return M
