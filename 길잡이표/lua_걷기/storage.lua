-- Storage (remaster): items left with the innkeeper, opened from the inn's menu
-- (lua/shops.lua inn, 짐을 맡긴다) while the play option G.inn_storage is on (편의기능 ->
-- 여관 보관함, lua/playopts.lua). One storage for every inn of the play; turned off, it
-- keeps what it holds.
--
-- The bag stays the original's 32 slots of up to 10 (ds:0x610 ids, ds:0x630 counts,
-- game.lua items); the storage holds any number of kinds, up to LIMIT of each, listed by
-- item id (weapons by class, shields, armour, tools, accessories).
--
-- Important items cannot be left: the scripts look for them in the bag (ops 3d / 3f), so a
-- letter or a key in the storage would count as not carried. They are known by their
-- record (itembook.lua): those that cannot be sold or thrown away (+2 without bit 08), and
-- those that are neither equipment (bits F0) nor used up by use (bit 02), the ferry ticket.
--
-- Kept with the save in its .LTX file (sidecar.lua), section "STOR": u16 number of kinds,
-- then u8 id, u8 count for each.
--
-- Screen: the bag on the left, the storage on the right, each a window with a heading,
-- ROWS items and a line of help or notice. Up / down choose, left / right change windows,
-- decide moves the item (the count is asked when there is more than one), cancel closes.

local ui = require("ui")
local sidecar = require("sidecar")
local sound = require("sound")
local field_menu = require("field_menu")

local M = {}
local r8 = mem.r8
local K, F = require("lang").K, require("lang").F
local LIMIT = 99                 -- of one kind in the storage
local SLOT_MAX = 10              -- of one kind in the bag (game.lua slot_for)

local held = {}                  -- item id -> count

sidecar.register("STOR", {
  save = function()
    local t, n = {}, 0
    for id = 1, 255 do
      if held[id] then n = n + 1; t[n] = string.char(id, held[id]) end
    end
    return string.pack("<I2", n) .. table.concat(t)
  end,
  load = function(data)
    held = {}
    local n, pos = string.unpack("<I2", data)
    for _ = 1, n do
      local id, count
      id, count, pos = string.unpack("BB", data, pos)
      if id > 0 and count > 0 then held[id] = math.min(count, LIMIT) end
    end
  end,
  reset = function() held = {} end,
})

function M.count(id) return held[id] or 0 end

function M.storable(G, id)
  local kind = r8(G.items.record(id) + 2)
  return kind & 0x08 ~= 0 and kind & 0xf2 ~= 0
end

-- ---------------------------------------------------------------------------------------
-- Moving

local function bag_count(G, id)
  local i = G.items.find(id)
  return i and r8(0x630 + i) or 0
end

-- How many of `id` can go to the storage / to the bag.
local function can_leave(G, id)
  if not M.storable(G, id) then return 0 end
  return math.min(bag_count(G, id), LIMIT - M.count(id))
end
local function can_fetch(G, id)
  if not G.items.room_for(id) then return 0 end
  return math.min(M.count(id), SLOT_MAX - bag_count(G, id))
end

local function leave(G, id, n)
  for _ = 1, n do
    if G.items.take(id) then held[id] = M.count(id) + 1 end
  end
end
local function fetch(G, id, n)
  for _ = 1, n do
    if not G.items.give(id) then break end
    held[id] = held[id] > 1 and held[id] - 1 or nil
  end
end

-- ---------------------------------------------------------------------------------------
-- Screen

local TOP = 8 * 80                         -- the field window's upper edge
local WIDTH, ROWS = 26, 9                  -- text bytes and items of a window
local LINES = ROWS + 2                     -- with the heading and the help line
local BAG_X, STORE_X = 12, 40              -- left edges (byte columns)
local ICON_W, NAME_W = 3, 17               -- bytes of the icon and of the name
local ASK_W = 18                           -- the count's window

local function rows_of(G, store)
  local t = {}
  if store then
    for id = 1, 255 do if held[id] then t[#t + 1] = { id = id, n = held[id], ok = true } end end
  else
    for i = 0, 31 do
      local id = r8(0x610 + i)
      if id == 0 then break end
      t[#t + 1] = { id = id, n = r8(0x630 + i), ok = M.storable(G, id) }
    end
  end
  return t
end

local function window(p, G, active, note)
  ui.window(p.off, WIDTH, LINES)
  local at = p.off + 0x5a2
  local function line(i, s) ui.print_string(at + i * 0x640, s .. "\x17") end
  local head = p.store and F("보관함  %d종류", #p.rows) or F("가방  %d/32칸", #p.rows)
  line(0, (active and "\x15" or "\x17") .. head)
  for i = 1, ROWS do
    local e = p.rows[p.scroll + i]
    if not e then break end
    local name = G.item_name(e.id)
    ui.tile(field_menu.item_icon(e.id), at + i * 0x640)
    ui.print_string(at + i * 0x640 + ICON_W, (e.ok and "\x17" or "\x12") .. name
      .. (" "):rep(math.max(1, NAME_W - #name)) .. F("%2d개", e.n) .. "\x17")
  end
  if #p.rows == 0 then line(1, "\x13" .. K("비어 있습니다.")) end
  if active then
    line(ROWS + 1, note and "\x12" .. K(note)
      or "\x16" .. K(p.store and "← 가방  Enter 찾기" or "Enter 맡기기  → 보관함"))
  end
  -- the triangles of ui.scroll_marks belong to the item rows
  local more = #p.rows - ROWS
  if more > 0 then
    local x = p.off + WIDTH - 1
    if p.scroll > 0 then ui.print_string(x + 0x5a0, "\x16" .. K("▲") .. "\x17") end
    if p.scroll < more then ui.print_string(x + 0x5a0 + (ROWS + 1) * 0x640, "\x16" .. K("▼") .. "\x17") end
  end
end

local function clamp(p)
  p.at = math.max(1, math.min(p.at, #p.rows))
  if p.at <= p.scroll then p.scroll = p.at - 1 end
  if p.at > p.scroll + ROWS then p.scroll = p.at - ROWS end
  p.scroll = math.max(0, math.min(p.scroll, #p.rows - ROWS))
end

-- A held key repeats (ui.key); decide and cancel count once for each press.
local function released(G)
  while G.keys.confirm_held() or G.keys.cancel_held() do G.wait_frame() end
end

-- Next key with the cursor box `box` blinking.
local function next_key(G, box)
  local ticks = 0
  while true do
    ui.active_cursor = ticks % 8 < 4 and box or nil
    G.wait_frame()
    ticks = ticks + 1
    local k = ui.key()
    if k ~= 0 then
      ui.active_cursor = nil
      return k
    end
  end
end

-- How many, from 1 to `max` (all at first): up / down by 1, left / right by 10.
local function ask(G, p, max)
  -- under the item's row, over it for the last one
  local row = p.at - p.scroll
  local y = row * 20 + (row < ROWS and 36 or -36)
  local off = p.off + (WIDTH - ASK_W) // 2 + y * 80
  local bg = ui.save_area(off, ASK_W, 1)
  local n = max
  while true do
    ui.window(off, ASK_W, 1)
    ui.print_string(off + 0x5a2, "\x17" .. K(p.store and "찾을 개수 " or "맡길 개수 ")
      .. "\x16" .. string.format("%2d", n) .. "\x17" .. string.format("/%2d", max))
    local k = next_key(G, nil)
    if k & 0x40 ~= 0 then
      sound.effect(4)
      n = nil
      break
    elseif k & 0x20 ~= 0 then
      sound.effect(3)
      break
    end
    local d = (k & 1 ~= 0 and 1 or 0) - (k & 2 ~= 0 and 1 or 0)
      + (k & 8 ~= 0 and 10 or 0) - (k & 4 ~= 0 and 10 or 0)
    if d ~= 0 then
      sound.effect(2)
      n = math.max(1, math.min(n + d, max))
    end
  end
  released(G)
  ui.restore_area(bg)
  return n
end

function M.open(G)
  local bag = { store = false, off = TOP + BAG_X, at = 1, scroll = 0 }
  local store = { store = true, off = TOP + STORE_X, at = 1, scroll = 0 }
  local cur = bag
  local note
  local under = ui.save_area(TOP + BAG_X, STORE_X - BAG_X + WIDTH, LINES)
  released(G)
  while true do
    for _, p in ipairs({ bag, store }) do
      p.rows = rows_of(G, p.store)
      clamp(p)
      window(p, G, p == cur, note)
    end
    local box = #cur.rows > 0 and ui.cursor_box(cur.off, cur.at - cur.scroll, WIDTH) or nil
    local k = next_key(G, box)
    note = nil
    if k & 0x40 ~= 0 then
      sound.effect(4)
      break
    elseif k & 0x20 ~= 0 then
      local e = cur.rows[cur.at]
      if e then
        local max = (cur.store and can_fetch or can_leave)(G, e.id)
        if max == 0 then
          sound.effect(4)
          note = cur.store and "가방이 가득 찼습니다."
            or e.ok and "더 맡길 수 없습니다." or "맡길 수 없습니다."
          released(G)
        else
          sound.effect(3)
          released(G)
          local n = e.n > 1 and ask(G, cur, max) or 1
          if n then (cur.store and fetch or leave)(G, e.id, n) end
        end
      end
    elseif k & 0x0c ~= 0 then
      local to = k & 4 ~= 0 and bag or store
      if to ~= cur then
        sound.effect(2)
        cur = to
      end
    elseif k & 3 ~= 0 and #cur.rows > 0 then
      sound.effect(2)
      local at = cur.at + (k & 1 ~= 0 and -1 or 1)
      if at < 1 then at = ui.menu_wrap and #cur.rows or 1
      elseif at > #cur.rows then at = ui.menu_wrap and 1 or #cur.rows end
      cur.at = at
    end
  end
  ui.active_cursor = nil
  released(G)
  ui.restore_area(under)
end

return M
