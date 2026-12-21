-- lang: dev (check tool: its text stays Korean)
-- Tile report and tile editor (map pack check, F7 unless changed on the key page): a cursor
-- over the field marks one map cell; Enter writes one line about it to tile_report.txt next
-- to lantern.exe, with a screenshot (tile_report/NNNN.png, the cursor on the cell).
--
-- The line says how the 신4 map pack (src/map_pack.h) draws the cell, following the choices of
-- Scene::pack_cell (scene.pack_info): the cell value (composite or raw tile, height), the
-- maps.tsv scene line (its line number, tileset, composite table, deco and keep names), where
-- the decoration comes from (the deco cell at this place, one copied here, the deco of another
-- place with the same value, the floor table), and the floor, cell (with its 신4 layer tiles),
-- top layer and the extras (water, keep tiles, oldanim, uncover). Cells drawn with the
-- original's tiles say why (keep, fffd).
--
-- Editing: the eyedropper (C, right click) takes the picture the pack draws at the cursor
-- (floor, cell, top layer and its depth: a deco cell, Scene::pack_picture); putting (V, left
-- click, or dragging with the left button held) draws that picture at the cursor cell
-- instead of the pack's, while the cell holds the value it has now (scene.pack_edit). Delete
-- gives the cell the pack's own picture again; Ctrl+Z takes back the last change (a drag is
-- one change), Ctrl+Y does it again. Only the picture is taken, not its height: every layer
-- lies at the height of the cell it is put in (AT_CELL), and what covers figures there stays
-- what the original cell covers.
-- The eyedropper takes pictures of the current scene and of others with the same tileset and
-- composite table. Edits are kept in tile_edit.txt next to lantern.exe (written at once, put
-- back when a scene is loaded) with the cell they were taken from, for the map pack
-- (make_map_pack.py COPY_PICTURE). Left click records (as Enter) while nothing is picked.
-- A second window beside the game's (side.*) lists the pictures to pick from (below).
--
-- While the cursor is up the game waits: arrows move it a cell (held: repeats), the mouse
-- moves it over the field window, Esc or the key again leaves. Started from a main-loop frame
-- (game.lua frame) when no menu, text window or battle is on the screen and the map pack is
-- on (the key does nothing with the 구4 graphics; F9 does nothing while the cursor is up).
-- Headless key scripts: token `f7`, then key:C key:V key:Delete key:Ctrl+Z key:Ctrl+Y.

local ui = require("ui")

local M = {}
local r8 = mem.r8
local K = engine.cp949
local G

local HERO = 0x20
local FX, FY, FW, FH = 64, 8, 512, 256        -- field window (src/render.h)
local FILE, DIR = "tile_report.txt", "tile_report"
local EDIT_FILE = "tile_edit.txt"
local AT_CELL = 0xfffe                        -- top layer depth: the whole picture at the cell height (src/map_pack.h)
local YELLOW, BLACK, CYAN, MAGENTA = 0xffe040, 0x000000, 0x40e0ff, 0xff60ff

local st                                      -- { x, y } while the cursor is up
local pick                                    -- the eyedropper's picture: scene.pack_picture + tag, x, y, src
local edits = {}                              -- edits[tag]["x,y"] = { x, y, value, floor, main, top, depth, tiles, comp, src }
local undo, redo = {}, {}                     -- { tag, cells = { { x, y, before, after }, ... } }
local loaded = false

function M.init(game) G = game end

-- Is the cursor up (lua/gfxswitch.lua: no F9 then)?
function M.active() return st ~= nil end

-- tile_edit.txt -------------------------------------------------------------------------

local HEADER = [[
# Lantern 타일 수정 (F7 타일 조사 창의 스포이드·넣기). 엔진이 장면을 불러올 때 다시 그린다.
# 칸 그림은 맵팩 deco 칸과 같은 값(16진): floor, cell(8000|합성 또는 타일), top, top 깊이(ffff = 없음,
# fffe = 그림 전체를 이 칸의 높이에 둠: 합성의 층 높이를 안 씀, 맵팩에 옮길 때는 CELL_HEIGHT).
# 그 칸이 '칸값'을 지니는 동안만 이 그림. tiles·comp = 장면의 maps.tsv 타일셋·합성표 번호.
# 가져온 칸 = 스포이드로 찍은 칸(맵팩 COPY_PICTURE 의 원래 칸).
# 장면	x	y	칸값	floor	cell	top	top깊이	tiles	comp	가져온 칸
]]

local function edit_path() return engine.exe_dir() .. EDIT_FILE end

local function load_edits()
  loaded = true
  local s = engine.read_file(edit_path())
  if not s then return end
  for line in s:gmatch("[^\r\n]+") do
    if not line:match("^%s*#") then
      local f = {}
      for v in (line .. "\t"):gmatch("([^\t]*)\t") do f[#f + 1] = v end
      local x, y = tonumber(f[2]), tonumber(f[3])
      if #f >= 10 and x and y then
        local h = function(k) return tonumber(f[k], 16) end
        local e = { x = x, y = y, value = h(4), floor = h(5), main = h(6), top = h(7), depth = h(8),
                    tiles = tonumber(f[9]), comp = tonumber(f[10]), src = f[11] or "" }
        if e.value and e.floor and e.main and e.top and e.depth then
          edits[f[1]] = edits[f[1]] or {}
          edits[f[1]][x .. "," .. y] = e
        end
      end
    end
  end
end

local function tag_key(t)
  local a, n = t:match("^(%a)#(%d+)$")
  return a and string.format("%s%05d", a, tonumber(n)) or t
end

local function save_edits()
  local tags = {}
  for t, cells in pairs(edits) do if next(cells) then tags[#tags + 1] = t end end
  table.sort(tags, function(a, b) return tag_key(a) < tag_key(b) end)
  local out = { HEADER }
  for _, t in ipairs(tags) do
    local list = {}
    for _, e in pairs(edits[t]) do list[#list + 1] = e end
    table.sort(list, function(a, b) return a.y < b.y or (a.y == b.y and a.x < b.x) end)
    for _, e in ipairs(list) do
      out[#out + 1] = string.format("%s\t%d\t%d\t%04x\t%04x\t%04x\t%04x\t%04x\t%d\t%d\t%s\n", t, e.x, e.y,
        e.value, e.floor, e.main, e.top, e.depth, e.tiles or -1, e.comp or -1, e.src or "")
    end
  end
  if not engine.write_file(edit_path(), table.concat(out)) then
    require("notice").show(EDIT_FILE .. " 를 쓸 수 없습니다")
  end
end

local function apply(x, y, e)
  scene.pack_edit(x, y, e and { value = e.value, floor = e.floor, main = e.main, top = e.top, depth = e.depth } or nil)
end

-- game.lua load_scene: the edits of the scene just loaded (its tileset and composite table
-- as they were when the edit was made).
function M.scene_loaded()
  if not loaded then load_edits() end
  undo, redo = {}, {}
  local cells = G.tag and edits[G.tag]
  if not cells then return end
  local ts, cp = scene.pack_ids()
  for _, e in pairs(cells) do
    if not ts or ((e.tiles or ts) == ts and (e.comp or cp) == cp) then apply(e.x, e.y, e) end
  end
end

-- Report ---------------------------------------------------------------------------------

local function info_text(x, y)
  local parts = {}
  for _, kv in ipairs(scene.pack_info(x, y)) do parts[#parts + 1] = kv[1] .. "=" .. kv[2] end
  return table.concat(parts, " | ")
end

local function place()
  local ok, s = pcall(function() return engine.utf8(G.place_name(G.header(16))) end)
  return ok and s or ""
end

-- the cells the field window shows now
local function shown_cells()
  local px, py = view.origin()
  if not px then return nil end
  return px, py, px // 16, py // 16
end

-- engine.read_file / write_file: SDL's file calls take the UTF-8 path of the game folder
local function record()
  local path = engine.exe_dir() .. FILE
  local old = engine.read_file(path) or ""
  local n = 0
  for k in old:gmatch(DIR .. "/(%d+)%.png") do n = math.max(n, tonumber(k)) end
  n = n + 1
  local shot = string.format("%s/%04d.png", DIR, n)
  engine.make_dir(engine.exe_dir() .. DIR)
  engine.screenshot(engine.exe_dir() .. shot)
  local line = string.format("[%s] %s %s x=%d y=%d | %s | 화면=%s\n", os.date("%Y-%m-%d %H:%M"),
    G.tag or "?", place(), st.x, st.y, info_text(st.x, st.y), shot)
  if engine.write_file(path, old .. line) then
    require("notice").show(string.format("타일 기록 %d: x %d y %d", n, st.x, st.y))
  else
    require("notice").show("tile_report.txt 를 쓸 수 없습니다")
  end
end

-- Editing --------------------------------------------------------------------------------

local function notice(s) require("notice").show(s) end

local function copy(e)
  if not e then return nil end
  local c = {}
  for k, v in pairs(e) do c[k] = v end
  return c
end

local function same(a, b)
  return a.floor == b.floor and a.main == b.main and a.top == b.top
end

local function take(x, y)
  local p = scene.pack_picture(x, y)
  if not p then notice("이 칸은 구4 타일로 그려져 스포이드로 찍을 수 없습니다"); return end
  local own = p.edited and edits[G.tag] and edits[G.tag][x .. "," .. y]
  p.tag, p.x, p.y = G.tag, x, y
  p.src = own and own.src ~= "" and own.src or string.format("%s %d,%d", G.tag, x, y)
  pick = p
  notice(string.format("스포이드: %s x %d y %d", G.tag, x, y))
end

-- the edit at (x, y) set to e (nil = none) in this scene's table and on the screen
local function set_edit(x, y, e)
  edits[G.tag] = edits[G.tag] or {}
  edits[G.tag][x .. "," .. y] = e
  apply(x, y, e)
  G.present()                                 -- the field drawn again with it (the game waits)
end

local stroke                                  -- the change a drag adds its cells to

-- Puts the picked picture at (x, y); false when nothing changed.
local function put(x, y, quiet)
  if not pick then
    if not quiet then notice("먼저 스포이드(C·오른쪽 클릭)로 그림을 찍으세요") end
    return false
  end
  local ts, cp = scene.pack_ids()
  if not ts then return false end
  if pick.tiles ~= ts or pick.comp ~= cp then
    if not quiet then notice("타일셋이 다른 장면의 그림이라 넣을 수 없습니다") end
    return false
  end
  local v = scene.cell(x, y)
  if v >= 0x4000 and v < 0x8000 then
    if not quiet then notice("빈 칸에는 넣을 수 없습니다") end
    return false
  end
  local now = scene.pack_picture(x, y)
  local floor = pick.floor
  if pick.keep_floor then floor = now and now.floor or 0xffff end   -- a composite of the table
  local e = { x = x, y = y, value = v, floor = floor, main = pick.main, top = pick.top, depth = AT_CELL,
              tiles = ts, comp = cp, src = pick.src }
  if now and same(now, e) then return false end
  local key = x .. "," .. y
  local before = copy(edits[G.tag] and edits[G.tag][key])
  set_edit(x, y, e)
  local change = stroke or { tag = G.tag, cells = {} }
  change.cells[#change.cells + 1] = { x = x, y = y, before = before, after = copy(e) }
  if not stroke then undo[#undo + 1] = change end
  redo = {}
  save_edits()
  return true
end

local function clear(x, y)
  local key = x .. "," .. y
  local before = edits[G.tag] and edits[G.tag][key]
  if not before then notice("이 칸은 고친 그림이 아닙니다"); return end
  set_edit(x, y, nil)
  undo[#undo + 1] = { tag = G.tag, cells = { { x = x, y = y, before = copy(before), after = nil } } }
  redo = {}
  save_edits()
  notice(string.format("원래 그림으로: x %d y %d", x, y))
end

-- Takes back (from = undo, to = redo) or does again (the other way) the last change.
local function step(from, to, back, what)
  local c = from[#from]
  if not c then notice(what .. "할 것이 없습니다"); return end
  if c.tag ~= G.tag then notice(c.tag .. " 장면의 수정입니다"); return end
  from[#from] = nil
  local first, last = back and #c.cells or 1, back and 1 or #c.cells
  for i = first, last, back and -1 or 1 do
    local p = c.cells[i]
    local e
    if back then e = p.before else e = p.after end
    set_edit(p.x, p.y, copy(e))
  end
  to[#to + 1] = c
  save_edits()
  local p = c.cells[1]
  notice(string.format("%s: x %d y %d%s", what, p.x, p.y, #c.cells > 1 and string.format(" 외 %d칸", #c.cells - 1) or ""))
end

-- Keys of the editor: the key's name for the keyboard, its key script token (key:NAME).
local function hit(name)
  if G.keys.scripted() then return G.keys.key_held(name) end
  local ctrl = input.down("left ctrl") or input.down("right ctrl")
  local base, with_ctrl = name:match("^ctrl%+(.+)$"), false
  if base then name, with_ctrl = base, true end
  return input.pressed(name) and ctrl == with_ctrl
end

-- The sheet window (side.*, a window of its own beside the game's, sized at will): every
-- picture the pack draws in this map (tab 1, the first cell showing it) and every composite of
-- the scene's table (tab 2: put as the cell over the floor the cell has). Up while the cursor
-- is, unless closed (P opens and closes it).
local PITCH, PY, SW, SH = 33, 20, 240, 400    -- item pitch (32 x 32 pictures), top of the grid, size at first
local panel = { show = true, tab = 1, top = { 0, 0 } }

-- columns and rows of items that fit the window now
local function grid()
  local _, w, h = side.info()
  return math.max(1, (w - 3) // PITCH), math.max(1, (h - PY - 40) // PITCH), w, h
end
local sheets = {}                             -- sheets[tag] = { { list, key }, { list, key } }

local function sheet(tab)
  local tag = G.tag
  sheets[tag] = sheets[tag] or {}
  local sh = sheets[tag][tab]
  if sh then return sh end
  local ts, cp = scene.pack_ids()
  local list, seen = {}, {}
  if not ts then
  elseif tab == 1 then
    for y = 0, 79 do
      for x = 0, 127 do
        local p = scene.pack_picture(x, y)
        if p then
          local k = p.floor .. ":" .. p.main .. ":" .. p.top
          if not seen[k] then
            seen[k] = true
            p.tag, p.x, p.y = tag, x, y
            p.src = string.format("%s %d,%d", tag, x, y)
            list[#list + 1] = p
          end
        end
      end
    end
  else
    for _, k in ipairs(scene.pack_composites()) do
      list[#list + 1] = { floor = 0xffff, main = 0x8000 | k, top = 0xffff, depth = 0xffff, value = 0,
                          tiles = ts, comp = cp, keep_floor = true, comp_no = k,
                          src = string.format("합성 %03x", k) }
    end
  end
  local key = tag .. ":" .. tab
  gfx.pack_sheet_make(key, list, 16)
  sh = { list = list, key = key }
  sheets[tag][tab] = sh
  return sh
end

-- the sheet item at window point (mx, my) and its index, or nil
local function panel_hit(mx, my)
  if not panel.show or not mx then return nil end
  local cols, rows = grid()
  local c, r = (mx - 3) // PITCH, (my - PY) // PITCH
  if my < PY or c < 0 or c >= cols or r < 0 or r >= rows then return nil end
  local i = panel.top[panel.tab] + r * cols + c + 1
  return sheet(panel.tab).list[i], i
end

-- panel.top counts items (the first one shown), so the window can change width
local function scroll_panel(rows_by)
  local cols, rows = grid()
  local n = #sheet(panel.tab).list
  local first = (panel.top[panel.tab] // cols + rows_by) * cols
  local last = math.max(0, ((n + cols - 1) // cols - rows) * cols)
  panel.top[panel.tab] = math.max(0, math.min(last, first))
end

local function show_panel(on)
  panel.show = on
  if on then side.open("Lantern 타일 목록", SW, SH) else side.close() end
end

local function take_item(p)
  pick = copy(p)
  notice(p.comp_no and string.format("스포이드: 합성 %03x", p.comp_no)
         or string.format("스포이드: %s x %d y %d 의 그림", p.tag, p.x, p.y))
end

-- 타일 조사 of the field menu's 디버그: the cursor comes up at the next main-loop frame with
-- no menu on the screen.
local requested = false
function M.request() requested = true end

-- Main-loop frame: the key (or a request); only while 디버그 (system menu, G.debug_mode) is on.
function M.frame_keys()
  if not G.debug_mode then requested = false; return end
  local go = requested or G.keys.pressed_key("f7")
  if not go or G.corner.blocked() or not G.tag then return end
  if not engine.graphics().maps then                 -- 구4 graphics: no map pack to look at
    if requested then notice("타일 조사는 신4 그래픽에서만 됩니다") end
    requested = false
    return
  end
  requested = false
  local px, py, cx0, cy0 = shown_cells()
  if not px then return end
  local x, y = r8(HERO), r8(HERO + 1)
  if x < cx0 or x > cx0 + 31 or y < cy0 or y > cy0 + 15 then x, y = cx0 + 16, cy0 + 8 end
  st = { x = x, y = y }
  notice("타일 조사: Enter 기록, C 스포이드, V 넣기, Ctrl+Z 취소, Esc 끝")
  G.corner.close_window()                              -- the sheet window takes its place
  if panel.show then show_panel(true) end
  ui.wait_release()
  G.keys.mouse_keys(false)                             -- the buttons pick and put here
  local mx0, my0
  local last_put
  while true do
    G.wait_frame()
    local k = ui.key()
    local ctrl_z, ctrl_y = hit("ctrl+z"), hit("ctrl+y")
    if ctrl_z or (not G.keys.scripted() and (input.down("left ctrl") or input.down("right ctrl"))) then
      k = k & ~0x20                                  -- Z is also the decide key
    end
    if k & 0x40 ~= 0 or G.keys.pressed_key("f7") then break end
    local _, _, c0, r0 = shown_cells()
    c0, r0 = c0 or cx0, r0 or cy0
    if k & 1 ~= 0 then st.y = st.y - 1 end
    if k & 2 ~= 0 then st.y = st.y + 1 end
    if k & 4 ~= 0 then st.x = st.x - 1 end
    if k & 8 ~= 0 then st.x = st.x + 1 end
    local mx, my, click, rclick, held = input.mouse()
    local over = mx and mx >= FX and mx < FX + FW and my >= FY and my < FY + FH
    local up, _, _, closed = side.info()
    if closed then panel.show = false end
    if hit("p") then show_panel(not panel.show) end
    if hit("t") then panel.tab = 3 - panel.tab end
    if panel.show and up then
      local _, rows = grid()
      local smx, smy, sclick, _, _, swheel = side.mouse()
      if hit("pageup") then scroll_panel(-rows) end
      if hit("pagedown") then scroll_panel(rows) end
      if swheel ~= 0 then scroll_panel(-swheel) end
      if sclick and smy and smy < PY then panel.tab = 3 - panel.tab
      elseif sclick then
        local item = panel_hit(smx, smy)
        if item then take_item(item) end
      end
    end
    if over and (mx ~= mx0 or my ~= my0 or click or rclick) then
      local opx, opy = view.origin()
      st.x, st.y = (mx - FX + opx) // 16, (my - FY + opy) // 16
    end
    mx0, my0 = mx, my
    st.x = math.max(c0, math.min(c0 + 31, math.max(0, math.min(127, st.x))))
    st.y = math.max(r0, math.min(r0 + 15, math.max(0, math.min(79, st.y))))
    if k & 0x20 ~= 0 then record() end
    if ctrl_z then step(undo, redo, true, "취소")
    elseif ctrl_y then step(redo, undo, false, "다시")
    elseif hit("c") or (rclick and over) then take(st.x, st.y)
    elseif hit("v") then put(st.x, st.y)
    elseif hit("delete") then clear(st.x, st.y)
    elseif click and over then
      if pick then
        stroke = { tag = G.tag, cells = {} }
        put(st.x, st.y)
        last_put = st.x .. "," .. st.y
      else
        record()
      end
    elseif stroke and held and over then          -- dragging: every cell the pointer enters
      local here = st.x .. "," .. st.y
      if here ~= last_put then put(st.x, st.y, true); last_put = here end
    end
    if stroke and not held then
      if #stroke.cells > 0 then undo[#undo + 1] = stroke end
      stroke, last_put = nil, nil
    end
  end
  if stroke and #stroke.cells > 0 then undo[#undo + 1] = stroke end
  stroke = nil
  st = nil
  side.close()
  G.keys.mouse_keys(true)
  ui.wait_release()
end

local function rect(x, y, w, h, c, a)
  local x0, y0 = math.max(x, FX), math.max(y, FY)
  local x1, y1 = math.min(x + w, FX + FW), math.min(y + h, FY + FH)
  if x1 > x0 and y1 > y0 then gfx.overlay_rect(x0, y0, x1 - x0, y1 - y0, c, a) end
end

local function frame(sx, sy, c, t)
  for _, e in ipairs({ { -t, -t, 16 + 2 * t, t }, { -t, 16, 16 + 2 * t, t }, { -t, 0, t, 16 }, { 16, 0, t, 16 } }) do
    rect(sx + e[1], sy + e[2], e[3], e[4], c, 255)
  end
end

function M.draw()
  if not st then return end
  local px, py = view.origin()
  if not px then return end
  -- the edited cells in view (corners), the cell the eyedropper took (magenta)
  for _, e in pairs(G.tag and edits[G.tag] or {}) do
    local ex, ey = FX + e.x * 16 - px, FY + e.y * 16 - py
    if ex > FX - 16 and ex < FX + FW and ey > FY - 16 and ey < FY + FH then
      rect(ex, ey, 4, 1, CYAN, 255); rect(ex, ey, 1, 4, CYAN, 255)
      rect(ex + 12, ey + 15, 4, 1, CYAN, 255); rect(ex + 15, ey + 12, 1, 4, CYAN, 255)
    end
  end
  if pick and pick.tag == G.tag then frame(FX + pick.x * 16 - px, FY + pick.y * 16 - py, MAGENTA, 1) end
  local sx, sy = FX + st.x * 16 - px, FY + st.y * 16 - py
  frame(sx, sy, YELLOW, 2)
  -- the cell and what the pack draws there, on the screen frame under the field window
  local s = string.format("%s x %d y %d", G.tag or "?", st.x, st.y)
  local src
  for _, kv in ipairs(scene.pack_info(st.x, st.y)) do
    if kv[1] == "출처" or kv[1] == "그림" then src = kv[2] end
  end
  if src then s = s .. "  " .. src end
  local s2 = pick and string.format("스포이드 %s %d,%d", pick.tag, pick.x, pick.y) or "스포이드 없음"
  s2 = s2 .. "  C찍기 V넣기 Del원래 ^Z취소 ^Y다시"
  local ty = sy - FY < FH // 2 and FY + FH - 36 or FY    -- the half the cursor is not in
  gfx.overlay_rect(FX, ty, FW, 36, BLACK, 170)
  gfx.overlay_text(FX + 4, ty, K(s), 255)
  gfx.overlay_text(FX + 4, ty + 18, K(s2), 255)
  -- the sheet window
  if panel.show and G.tag and side.info() then
    local sh = sheet(panel.tab)
    local cols, rows, w, h = grid()
    gfx.target("side")
    local n1 = sheets[G.tag][1] and #sheets[G.tag][1].list or 0
    local n2 = sheets[G.tag][2] and #sheets[G.tag][2].list or 0
    gfx.overlay_text(4, 1, K(panel.tab == 1 and string.format("[맵 그림 %d]  합성표", n1)
                                            or string.format("맵 그림  [합성표 %d]", n2)), 255)
    local _, hover = panel_hit(side.mouse())
    for r = 0, rows - 1 do
      for c = 0, cols - 1 do
        local i = panel.top[panel.tab] + r * cols + c + 1
        local p = sh.list[i]
        if p then
          local ix, iy = 3 + c * PITCH, PY + r * PITCH
          gfx.pack_sheet(sh.key, ix, iy, 32, 32, ((i - 1) % 16) * 16, ((i - 1) // 16) * 16, 16, 16)
          local col
          if pick and pick.main == p.main and pick.top == p.top and (p.keep_floor or pick.floor == p.floor)
             and (pick.keep_floor or false) == (p.keep_floor or false) then col = MAGENTA
          elseif i == hover then col = YELLOW end
          if col then
            gfx.overlay_rect(ix, iy, 32, 2, col, 255); gfx.overlay_rect(ix, iy + 30, 32, 2, col, 255)
            gfx.overlay_rect(ix, iy, 2, 32, col, 255); gfx.overlay_rect(ix + 30, iy, 2, 32, col, 255)
          end
        end
      end
    end
    local all = (#sh.list + cols - 1) // cols
    local foot = string.format("%d/%d줄  휠  T 탭  P 닫기", math.min(all, panel.top[panel.tab] // cols + 1), all)
    gfx.overlay_text(4, h - 38, K(foot), 255)
    if hover and sh.list[hover] then
      local p = sh.list[hover]
      local d = p.comp_no and string.format("합성 %03x", p.comp_no)
                or string.format("%d,%d  %04x/%04x/%04x", p.x, p.y, p.floor, p.main, p.top)
      gfx.overlay_text(4, h - 19, K(d), 255)
    end
    gfx.target("screen")
  end
end

return M
