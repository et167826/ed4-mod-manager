-- Lantern game layer.
--
-- Start: the start menu (lua/title.lua: continue / new game / exit), then the game. A new
-- game first shows the opening (lua/opening.lua; Esc / Enter held skips it, --opening 0 or --fast
-- leaves it out); it is the state in the engine image (scene ds:0x12 = A#55).
-- --scene TAG [--entrance N] starts elsewhere with the new-game state and Irvin in the
-- party; --scene, --load, --load-state and --title 0 skip the start menu.
--
-- Keys: arrows = walk / menu cursor, Enter / Space / Z = talk, examine, next page,
--       Esc / X = cancel, F12 / F11 = game speed up / down, Tab held = boost,
--       M = minimap, Q = the job taken (lua/corner.lua), V = map browser (lua/mapview.lua),
--       J = job book (lua/questbook.lua), B = monster book (lua/monbook.lua),
--       I = item book (lua/itembook.lua), K = magic book (lua/magicbook.lua),
--       L = message log (lua/msglog.lua), G = glossary (lua/glossary.lua),
--       F9 = 신4 / original graphics (lua/gfxswitch.lua),
--       F8 = walk view: cells the player cannot reach, height steps (lua/walkview.lua),
--       F7 = tile report: a cursor, one line about the map pack cell to tile_report.txt
--       (lua/tilereport.lua),
--       keypad 0 = warp, keypad . = position line (lua/coords.lua). These are the defaults;
--       all but the first line and Esc / X can be changed on the key page (lua/keypage.lua).
-- Options: --keys "..." scripted input (see keys.lua), --fast (no text or wait delays),
--          --auto-advance N (text pages turn by themselves after N frames),
--          --vm-check (compare every executed op's length with the decoder),
--          --decode-check OUT.txt (write the op boundaries of all scripts and quit),
--          --log FILE, --show-hidden 1, --save-state FILE (headless: at the last tick),
--          --load-state FILE, --warp "X Y [Z]" (move the player after the first scene loads),
--          --load FILE (a save file), --save-dir DIR, --save-anywhere 1 (save in the field menu),
--          --monbook-dump OUT.tsv (the monsters, boss or not, lua/monbook.lua, and quit),
--          --itembook-dump OUT.tsv (the items and where they are got, lua/itembook.lua, and quit),
--          --magicbook-dump OUT.txt (every page of the magic book, lua/magicbook.lua, and quit),
--          --job-guide-dump OUT.tsv (the places of every job, lua/jobguide.lua, and quit),
--          --scene-names-dump OUT.tsv (every scene for naming the map browser's rows,
--          lua/mapview.lua, and quit),
--          --scene-labels-dump OUT.tsv (the label of every scene in the map browser's rows
--          with how it was made, lua/mapview.lua, and quit),
--          --chest-dump OUT.tsv [--chest-others OUT2.tsv] (the chests of every scene,
--          lua/chests.lua, and quit),
--          --guide-cache-build 1 (cache/jobguide.dat written, lua/guidecache.lua, and quit),
--          --guide-cache 0 (that file neither read nor written),
--          --job-guide-take N (job N taken, state 2), --job-guide-anchors OUT.tsv (the
--          openings of every exit record, and quit), --job-guide-ways OUT.tsv (the exit
--          taken from each entrance toward each bordering scene, and quit),
--          --job-guide-at N (log the job guide's targets at tick N; --job-guide-verbose 1 adds
--          every place of the job taken with the terms that do not hold),
--          --ending 1 / credits (the ending program at start, from its beginning or from the
--          credits, then the start menu; lua/ending.lua),
--          --main-guide-on 1, --main-guide-flags "0x401,!0x41e,item:0xab", --main-guide-at N
--          (the main story guide on, flags / items set after loading, its steps and marks
--          logged at tick N; lua/mainguide.lua).

require("lang").init()     -- Japanese text (lang=ja): before the modules that keep gfx functions
local keys = require("keys")
local notice = require("notice")
local gfxswitch = require("gfxswitch")
local uistyle = require("uistyle")

local strings_out = engine.arg("strings-dump")
if strings_out then
  require("strings_dump")(strings_out)
  engine.quit()
  function update() end
  return
end

local check_out = engine.arg("decode-check")
if check_out then
  require("decode_check")(check_out)
  engine.quit()
  function update() end
  return
end

local G = require("game")
local vm = require("vm")
G.init()
uistyle.init(G)
-- --guide-cache-build 1: the guides' reading of the scripts written to cache/jobguide.dat
-- (lua/guidecache.lua), then quit
if engine.arg("guide-cache-build") then
  G.jobguide.build_cache()
  engine.quit()
  function update() end
  return
end
-- --job-guide-dump OUT: the places of every job (lua/jobguide.lua) as a table, then quit
if engine.arg("job-guide-dump") then
  G.jobguide.dump(engine.arg("job-guide-dump"))
  engine.quit()
  function update() end
  return
end
-- --monbook-dump OUT: the monsters with the scenes they are met in and which are bosses /
-- event monsters (lua/monbook.lua), then quit
if engine.arg("monbook-dump") then
  G.monbook.dump(engine.arg("monbook-dump"))
  engine.quit()
  function update() end
  return
end
-- --itembook-dump OUT: the items with their kinds and where they are got (lua/itembook.lua),
-- then quit
if engine.arg("itembook-dump") then
  G.itembook.dump(engine.arg("itembook-dump"))
  engine.quit()
  function update() end
  return
end
-- --magicbook-dump OUT: every page of the magic book, formulas and spells (lua/magicbook.lua),
-- then quit
if engine.arg("magicbook-dump") then
  G.magicbook.dump(engine.arg("magicbook-dump"))
  engine.quit()
  function update() end
  return
end
-- --chest-dump OUT: the chests of every scene (lua/chests.lua) as a table, then quit
if engine.arg("chest-dump") then
  G.chests.dump(engine.arg("chest-dump"), engine.arg("chest-others"))
  engine.quit()
  function update() end
  return
end
-- --scene-names-dump OUT: every scene with its place, keepers, object names and exits, for
-- naming the scenes of the map browser (lua/mapview.lua), then quit
if engine.arg("scene-names-dump") then
  G.mapview.dump(engine.arg("scene-names-dump"))
  engine.quit()
  function update() end
  return
end
-- --scene-labels-dump OUT: the label of every scene in the map browser's rows with how it
-- was made (lua/mapview.lua), then quit
if engine.arg("scene-labels-dump") then
  G.mapview.dump_labels(engine.arg("scene-labels-dump"))
  engine.quit()
  function update() end
  return
end
-- --job-guide-anchors OUT: where the guide marks each exit record (its openings), then quit
if engine.arg("job-guide-anchors") then
  G.jobguide.dump_anchors(engine.arg("job-guide-anchors"))
  engine.quit()
  function update() end
  return
end
-- --ride-records OUT: the records tools/ride_probe.py tries for rides within a scene, then quit
if engine.arg("ride-records") then
  G.jobguide.dump_ride_records(engine.arg("ride-records"))
  engine.quit()
  function update() end
  return
end
-- --job-guide-ways OUT: the exit the guide takes from each entrance toward each bordering
-- scene, then quit
if engine.arg("job-guide-ways") then
  G.jobguide.dump_ways(engine.arg("job-guide-ways"))
  engine.quit()
  function update() end
  return
end
if engine.arg("warp") then
  local t = {}
  for v in engine.arg("warp"):gmatch("%d+") do t[#t + 1] = tonumber(v) end
  G.warp = t
end
if engine.arg("log") then G.log_file = io.open(engine.arg("log"), "w") end
if engine.arg("vm-check") then vm.enable_check() end
if engine.arg("trace-ops") then vm.enable_trace() end
if engine.arg("show-hidden") then view.show_hidden(true) end
if engine.arg("keys") then keys.load_script(engine.arg("keys")) end

-- --load-state FILE: game state block ds:0..0xAFF saved by --save-state; the game
-- continues in the saved scene at the entrance it was entered by.
if engine.arg("load-state") then
  local f = assert(io.open(engine.arg("load-state"), "rb"))
  mem.write(0, f:read("a"))
  f:close()
end

-- --load FILE: a save file (name in the save folder, or a path), as the load screen.
if engine.arg("load") then
  G.save.load_file(engine.arg("load"))
  G.party.build()
end
-- --job-guide-take N: job N taken and under way (state 2), for headless checks of the guide
if engine.arg("job-guide-take") then
  local j = tonumber(engine.arg("job-guide-take"))
  mem.w8(0x8df, j)
  vm.job_set(j, 2)
end

-- --main-guide-on 1 / --job-guide-on 1 / --glossary-guide-on 1: the main story guide
-- (lua/mainguide.lua) / the job guide / the glossary guide (lua/glossguide.lua) on after
-- loading; --main-guide-flags "0x401,
-- !0x41e,item:0xab": flags set / cleared, items given / taken, for headless checks of it
if engine.arg("main-guide-on") then G.main_guide = engine.arg("main-guide-on") ~= "0" end
if engine.arg("glossary-guide-on") then G.glossary_guide = engine.arg("glossary-guide-on") ~= "0" end
if engine.arg("job-guide-on") then G.job_guide = engine.arg("job-guide-on") ~= "0" end
if engine.arg("main-guide-flags") then G.mainguide.set_terms(engine.arg("main-guide-flags")) end
if engine.arg("main-guide-check") then
  G.mainguide.check()
  engine.quit()
  function update() end
  return
end

local start_rid, start_entrance
local tag = engine.arg("scene")
if tag then
  start_rid = res.id(tag)
  if not start_rid then error("bad scene tag " .. tag) end
  start_entrance = tonumber(engine.arg("entrance") or "")
  if not start_entrance then
    -- first entrance with an absolute position (relative ones need a previous scene)
    start_entrance = 0
    if scene.load(start_rid, 0) then
      for k = 0, scene.info().entrances - 1 do
        local e = scene.entrance(k)
        if not e.rel_x and not e.rel_y then start_entrance = k break end
      end
    end
  end
  mem.w8(0x660, 0)          -- Irvin in party slot 0
  mem.w8(0x668, 0xff)
end

local show_title = not (tag or engine.arg("load") or engine.arg("load-state"))
  and engine.arg("title") ~= "0"

-- A wiped-out party (G.GAME_OVER), the end of the ending (G.ENDED, lua/ending.lua) and
-- 타이틀로 of the field menu (G.TO_TITLE, lua/field_menu.lua) go back to the start menu with
-- the engine image's state, as a new start of the program; G.TO_AUTOSAVE (battle.lua, after
-- GAME OVER) the same, then the game goes on from the autosave.
local co = coroutine.create(function()
  local ending_from = engine.arg("ending")
  if ending_from and ending_from ~= "0" then require("ending").run(G, ending_from) end
  while true do
    if show_title then
      local choice = require("title").run(G)
      if choice == "quit" then return end
      if choice == "new" then require("opening").run(G) end
    end
    local ok, err = pcall(G.main, start_rid, start_entrance)
    if ok then return end
    if err ~= G.GAME_OVER and err ~= G.ENDED and err ~= G.TO_TITLE and err ~= G.TO_AUTOSAVE then
      error(err, 0)
    end
    if err ~= G.ENDED then G.screen.close(8) end
    if err == G.TO_TITLE then require("sound").stop() end
    view.fill("draw", 0); view.flip(); view.fill("draw", 0)
    mem.reset()
    G.msglog.clear()
    require("ui").clear()
    G.strip = nil
    start_rid, start_entrance, G.warp = nil, nil, nil
    G.save.forget_auto()
    show_title = not (err == G.TO_AUTOSAVE and G.save.load_auto())
  end
end)
local ticks = 0

function update()
  ticks = ticks + 1
  keys.tick()
  notice.tick()
  gfxswitch.tick(G)
  G.walkview.tick()
  -- the message log, the glossary and the map browser hold the game while open (lua/msglog.lua,
  -- lua/glossary.lua, lua/mapview.lua); not while the tile report's cursor is up (its keys, lua/tilereport.lua)
  local report = G.tilereport and G.tilereport.active()
  if (report or not G.msglog.update()) and (report or not G.glossary.update())
     and (report or not G.mapview.update()) then
    local ok, err = coroutine.resume(co)
    if not ok then error(err, 0) end
    if coroutine.status(co) == "dead" then engine.quit() end
  end
  if engine.headless() and keys.script_done() and engine.arg("stop-after-keys") then engine.quit() end
  if engine.arg("dump-at") and ticks == tonumber(engine.arg("dump-at")) then G.dump_objects() end
  if engine.arg("job-guide-at") and ticks == tonumber(engine.arg("job-guide-at")) then G.jobguide.log_plan() end
  if engine.arg("main-guide-at") and ticks == tonumber(engine.arg("main-guide-at")) then G.mainguide.log_plan() end
  if engine.arg("save-state") and ticks == tonumber(engine.arg("ticks") or "-1") then
    local f = assert(io.open(engine.arg("save-state"), "wb"))
    f:write(mem.read(0, 0xb00))
    f:close()
  end
  if G.tag and ticks % 13 == 0 then
    engine.set_title(string.format("Lantern  %s  x%d y%d z%d", G.tag, mem.r8(0x20), mem.r8(0x21), mem.r8(0x22)))
  end
end

-- Screen frame (DATA12 #3, drawn once at start-up by cs:9c45) under the field window, and
-- the 8-row strip over its band at (48,280) on both sides of the title emblem: DATA12 #6
-- on the field (cs:9ce9), #7 in battle (cs:9ce4). The frame leaves that band black.
-- With the 신4 screen style (lua/uistyle.lua) its frame instead, the game moved over it.
function draw_back()
  if G.title then uistyle.shift = 0 return end      -- the start menu is not moved
  if uistyle.on() then uistyle.draw_back() return end
  gfx.image("DATA12#3", 0, 0, 640, "base")
  gfx.image(G.strip or "DATA12#6", 48, 280, 544, "chain")
end

function draw()
  G.corner.draw_window()                      -- the minimap's own window, if it has one
  if G.opening then                           -- the opening of a new game: the whole screen
    G.opening.draw()
  elseif G.title then                         -- start menu: black screen, one window
    local t = require("title")
    if t.showing and uistyle.on() then uistyle.draw_title(t.new4_state()) end
    G.menus.draw()
    gfx.layer("ui")                           -- the glossary of every play (도감을 본다.)
    G.glossary.draw()
    gfx.layer("game")
  else
    G.screen.draw_overlay()
    require("worldmap").draw_marks()
    G.walkview.draw()
    G.corner.draw()
    G.coords.draw()
    G.tilereport.draw()
    if G.battle_draw then G.battle_draw() end
    G.text.draw()
    G.menus.draw()
    require("menutips").draw()                -- what the remaster's menu rows do
    gfx.layer("ui")                           -- over the whole screen, in screen places
    G.mapview.draw()
    G.msglog.draw()
    G.glossary.draw()
    gfx.layer("game")
  end
  notice.draw()                               -- over everything, portraits included
end
