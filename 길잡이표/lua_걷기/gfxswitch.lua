-- Graphics switch (remaster addition, as other remasters offer): the 신4 graphics and the
-- original 구4 graphics swapped at once while the game runs, without starting again.
-- One switch turns the map pack (map_pack=), the field sprite pack (sprite_pack=) and the
-- battle close-up pack (battle_pack=) on or off together; each pack is loaded from its
-- folder the first time (the lantern.ini value, else the default folder maps / sprites /
-- battle next to the exe, written to lantern.ini when it is there).
-- The choice is lantern.ini `graphics=1` (신4, the default) / `graphics=0` (original): with
-- 0 no pack is on at start; the folder lines stay, so switching on again finds them.
--
-- Key: F9 on the field, in menus, talks and battles (not on the start menu); field menu
-- `그 외` -> `그래픽` -> `그림`. Headless key scripts: token `f9`.
--
-- What it touches: pictures only. Collision, heights, cell values and the game state are
-- the original's with or without the packs (src/map_pack.h), so nothing else changes.
-- engine.graphics switches the packs and draws both field pages again from the state each
-- was drawn of (Game::repaint_pages); the map browser draws its map again; the battle
-- close-up looks its records up again from the next close-up on (the one playing goes on
-- as it started). The minimap draws walkable ground and marks in palette colours, the same
-- with either graphics.

local settings = require("settings")

local M = {}

local PACKS = {                   -- engine.graphics key, lantern.ini key, default folder
  { "sprites", "sprite_pack", "sprites" },
  { "maps", "map_pack", "maps" },
  { "battle", "battle_pack", "battle" },
}

local function abs_path(p)
  if p:match("^%a:[/\\]") or p:match("^[/\\]") then return p end
  return engine.exe_dir() .. p
end

-- Folder of a pack: the lantern.ini value, else the command-line one, else the folder it
-- had before the settings screen turned it off (<key>_last, lua/settings.lua), else the
-- default.
local function folder(ini, default)
  local v = settings.ini_get(ini)
  if v and v ~= "" then return v end
  v = engine.arg((ini:gsub("_", "-")))
  if v and v ~= "" then return v end
  return settings.pack_folder(ini, default)
end

-- Which packs are on: { sprites =, maps =, battle = }.
function M.status() return engine.graphics() end

-- Scenes the original draws in sepia through the scene palette (the opening A#55 / A#56,
-- the flashback F#11; the scenes the portrait tables give @sepia pictures): the pack
-- pictures keep their own colours, so there the map and sprite packs stay off and the
-- original graphics are drawn. held = the packs' state to go back to after such a scene.
local SEPIA = { ["A#55"] = true, ["A#56"] = true, ["F#11"] = true }
local held

-- Called on entering a scene (game.lua, before it is drawn).
function M.scene(tag)
  if SEPIA[tag] then
    if not held then
      local s = engine.graphics()
      held = { sprites = s.sprites, maps = s.maps }
      engine.graphics({ sprites = false, maps = false })
    end
  elseif held then
    engine.graphics(held)
    held = nil
  end
end

-- 신4 graphics shown (or to be shown after a sepia scene): the map pack or the field
-- sprite pack on.
function M.new4()
  if held then return held.maps or held.sprites end
  local s = engine.graphics()
  return s.maps or s.sprites
end

-- Switches all packs to `on` (default: the other way). False when nothing could be
-- turned on (no pack folder there).
function M.set(on)
  if on == nil then on = not M.new4() end
  local t, dirs = {}, {}
  for _, p in ipairs(PACKS) do
    dirs[p[1]] = folder(p[2], p[3])
    t[p[1]] = on and abs_path(dirs[p[1]]) or false
  end
  local s = engine.graphics(t)
  if on and not (s.maps or s.sprites or s.battle) then return false end
  if held then
    -- in a sepia scene: the choice applies from the next scene on
    held = { sprites = s.sprites, maps = s.maps }
    engine.graphics({ sprites = false, maps = false })
  end
  settings.ini_set("graphics", on and "1" or "0")
  for _, p in ipairs(PACKS) do
    local v = settings.ini_get(p[2])
    if on and s[p[1]] and (v or "") == "" then settings.ini_set(p[2], dirs[p[1]]) end
  end
  require("battle_anim").forget_pack()
  local G = package.loaded["game"]
  if type(G) == "table" and G.mapview then G.mapview.refresh() end
  require("notice").show(on and "그래픽 신4" or "그래픽 원본")
  return true
end

-- graphics=0: the packs loaded at start-up (main.cpp) are turned off before the game.
if engine.arg("graphics") == "0" then engine.graphics({ sprites = false, maps = false, battle = false }) end

-- main.lua update(), once per tick: the F9 key (nothing while the tile report cursor is up).
function M.tick(G)
  if not G.keys.pressed_key("f9") or G.title then return end
  if G.tilereport and G.tilereport.active() then return end
  M.set()
end

return M
