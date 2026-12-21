-- Item shop (op 48, cs:d4ac), weapon shop (op 4d, cs:d30f), inn (op 4b, cs:d135).
--
-- The shopkeepers talk in the dialogue window (speaker cs:af4d, text cs:ad22, key wait
-- cs:afd4, closing wait cs:c8fb); the windows are the engine's menu descriptors in ds.
-- Money is "Rose" (dword ds:0x650); the battle currency "Pisca" (dword ds:0x654) is
-- exchanged at 5 Rose each (cs:d68c / a58a).
local K, F = require("lang").K, require("lang").F
local ui = require("ui")
local field_menu = require("field_menu")
local uistyle = require("uistyle")
local storage = require("storage")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G, menus

function M.init(game, m) G, menus = game, m end

local new4_shop             -- 신4 shop window (below), when uistyle.on()

local LIST = 0xfe00          -- goods list in ds (the script operand bytes / [0x88A6] of the original)

local save_area, restore_area = ui.save_area, ui.restore_area

-- ---------------------------------------------------------------------------------------
-- Dialogue

local speaker = field_menu.speaker
local say = field_menu.say
local function wait_key() G.text.wait_key() end
local function close() G.text.finish() end

-- Remaster options (ini shop_preview / shop_equip, default 1): the weapon shop's goods
-- list shows what the goods under the cursor would change for each member, and after a
-- purchase the item can be put on at once.
local function arg_on(name)
  local v = engine.arg(name)
  return v == nil or (v ~= "0" and v ~= "")
end
M.preview = arg_on("shop-preview")
M.equip = arg_on("shop-equip")

-- cs:d126: money window ds:0x3590 ("%6l\x01  Rose" of ds:0x650 at 0x398B)
local function money_window() ui.draw_info(0x3590) end

-- cs:d0f2 / d0f4: yes / no window ds:0x1FA8 (offset in its first word). True = yes.
local function yes_no()
  ui.colour = 7          -- its text has no colour code: not the grey of a row printed before
  w8(0x1fb9, 0)
  local row, cancelled = ui.run(0x1fa8)
  if cancelled then return false end
  return row & 1 == 0
end
M.yes_no = yes_no

-- cs:a445: money minus the price of item id is not negative
local function affordable(id)
  return G.items.money() >= G.items.price(id)
end

-- cs:a4cf: description of an item in the dialogue window: equipment from its record,
-- other items by sub-script 0xC00A..0xC00C (entry 0, [B14] = item).
local SIGNED_LABELS = 0x2ce1
local function append(t, addr) t[#t + 1] = ui.cstr(addr) end
local function describe(id)
  if field_menu.describe then return field_menu.describe(id) end
  local rec = G.items.record(id)
  local kind = r8(rec + 2)
  if kind & 0xf0 == 0 then
    local rid = id >= 0xbd and 0xc00c or id >= 0xb7 and 0xc00b or 0xc00a
    w16(0xb16, rid)
    local sub = G.subscript(rid)
    if sub then G.vm.run(sub, 0, 0x20, true) end
    return
  end
  local t = {}
  append(t, 0x2c83)
  if kind & 0x80 ~= 0 then append(t, r8(rec + 3) & 0x80 ~= 0 and 0x2c95 or 0x2c8c) end
  local function signed(label, v)
    if v >= 0x80 then v = v - 0x100 end
    append(t, label)
    t[#t + 1] = (v < 0 and "-" or "+") .. tostring(math.abs(v))
    append(t, 0x2cde)
  end
  local power = r8(rec + 7)
  if power ~= 0 then
    local label = 0x2cbe
    if kind & 0x80 ~= 0 then label = 0x2c9e elseif kind & 0x60 ~= 0 then label = 0x2ca6 end
    signed(label, power)
  end
  if r8(rec + 9) ~= 0 then signed(r16(SIGNED_LABELS + 2 * (r8(rec + 8) >> 4)), r8(rec + 9)) end
  if r8(rec + 0xa) ~= 0 then signed(r16(SIGNED_LABELS + 2 * (r8(rec + 8) & 15)), r8(rec + 0xa)) end
  G.text.put(table.concat(t))
end

-- ---------------------------------------------------------------------------------------
-- Goods list (cs:d6b0): descriptor ds:0x2049, 8 rows of "name price"; with the price
-- check, goods the money cannot pay are red and refused.

local goods = { n = 0, check = false, list = LIST, bg = nil }

-- ---------------------------------------------------------------------------------------
-- Comparison window (remaster addition, not in the original): a window left of the goods
-- list, one row per party member under a row of stat labels, with the values the member
-- has now and would have wearing the item ("35▶ 40", the arrow and colours of the
-- equipment screen's comparison column ds:0x2223 / cs:a1a6: same 0x17, higher 0x16, lower
-- 0x11). Members whose class cannot use it are grey (0x1A, as the member picker cs:59f0)
-- with "장비 불가"; a member already wearing it shows "장비 중".

local PREVIEW_CODE = 0xfff2      -- ui.code id of the goods list's cursor-moved hook
local PREVIEW_TOP = 0x780        -- VRAM offset of text row 24 (the goods list's top)
local PREVIEW_RIGHT = 42         -- byte column where the goods list window begins
local PREVIEW_LEFT = 8           -- the field window's left edge
local PREVIEW_EDGE = 1           -- farthest left, over the screen frame (as the books' windows)
local PREVIEW_CLASS = 23         -- left edge of the class window ds:0x207B (0x797)
local PREVIEW_TEXT = PREVIEW_RIGHT - PREVIEW_EDGE - 3   -- widest text (bytes)
local CELL = 8                   -- "%3d▶%3d"
local MAX_COLS = 3

-- stat labels of the status window (ds:0x21A4, cs:e028)
local STAT_LABELS = { [0] = "공격력", "방어력", "기능력", "행동력", "마  력", "마방어", "정신력", "이동력" }
local ARROW = "|\x80\x81"        -- half-width glyphs 80 81 of the comparison column

local preview_bg
local preview_shown   -- { id, off, width, units } of the comparison window on screen

-- Equipment row of an item kind (row kinds ds:0x2C72: weapon, armour, shield, accessory).
local function equip_row(kind)
  for row = 0, 3 do if r8(0x2c72 + row) & kind ~= 0 then return row end end
end

-- Class check of cs:a1c4 (character classes ds:0x2C76).
local function class_fits(u, id)
  local rec = G.items.record(id)
  return r8(0x2c76 + r8(u + 0x29)) & r8(rec + 3) ~= 0
end

local function party_units()
  local t = {}
  for slot = 0, 3 do
    local u = field_menu.unit_addr(slot)
    if r8(u + 0x28) == 1 then t[#t + 1] = u end
  end
  return t
end

-- Values of unit u now and wearing id in `row` (equipment put back after).
local function compare(u, id, row)
  local eq = 0x880 + 4 * r8(u + 0x29)
  local now = field_menu.effective(u)
  local saved = mem.read(eq, 4)
  field_menu.put_on(u, id, row)
  local after = field_menu.effective(u)
  mem.write(eq, saved)
  return now, after
end

local function clear_preview()
  if preview_bg then ui.restore_area(preview_bg) end
  preview_shown = nil
end

local function draw_preview(id)
  clear_preview()
  if not id or id == 0 then return end
  local rec = G.items.record(id)
  local kind = r8(rec + 2)
  if kind & 0xf0 == 0 then return end
  local row = equip_row(kind)
  if not row then return end
  -- columns: the stats the item gives, then those that change for a member
  local own, changed, rows = {}, {}, {}
  if r8(rec + 7) ~= 0 then own[({ [0] = 0, 1, 1, 4 })[row]] = true end
  if r8(rec + 9) ~= 0 and r8(rec + 8) >> 4 < 8 then own[r8(rec + 8) >> 4] = true end
  if r8(rec + 0xa) ~= 0 and r8(rec + 8) & 15 < 8 then own[r8(rec + 8) & 15] = true end
  local namew = 0
  local units = party_units()
  for _, u in ipairs(units) do
    local c = r8(u + 0x29)
    local e = { name = ui.cstr(r16(0x2614 + 2 * c)) }   -- as shown (widths)
    namew = math.max(namew, #e.name)
    if not class_fits(u, id) then e.state = "no"
    elseif r8(0x880 + 4 * c + row) == id then e.state = "worn"
    else
      e.now, e.after = compare(u, id, row)
      for i = 0, 7 do if e.now[i] ~= e.after[i] then changed[i] = true end end
    end
    rows[#rows + 1] = e
  end
  if #rows == 0 then return end
  local cols = {}
  for i = 0, 7 do if changed[i] then cols[#cols + 1] = i end end
  for i = 0, 7 do if own[i] and not changed[i] and #cols < MAX_COLS then cols[#cols + 1] = i end end
  if #cols == 0 then cols[1] = ({ [0] = 0, 1, 1, 4 })[row] end
  table.sort(cols)
  while #cols > MAX_COLS do table.remove(cols) end
  namew = math.min(namew + 1, PREVIEW_TEXT - CELL * #cols)
  local textw = namew + CELL * #cols
  -- over the class window, or when wider, over it and the command window from the field
  -- window's left edge, farther left over the screen frame for a long name (엘레노아, 더글라스)
  local left = PREVIEW_CLASS
  if textw + 3 > PREVIEW_RIGHT - left then left = math.min(PREVIEW_LEFT, PREVIEW_RIGHT - textw - 3) end
  local width = PREVIEW_RIGHT - left - 2
  local off = PREVIEW_TOP + left
  if not preview_bg then
    preview_bg = ui.save_area(PREVIEW_TOP + PREVIEW_EDGE, PREVIEW_TEXT + 1, 5)
  end
  -- the rows of the windows below that the frame's bottom edge cuts through go too
  local x, y = ui.xy(off)
  ui.forget(x, y, (width + 2) * 8, (#rows + 1) * 20 + 36)
  ui.window(off, width, #rows + 1)
  local function pad(t, n) return t .. string.rep(" ", n - #t) end
  local function cut(t, n)
    if #t <= n - 1 then return t end
    local k = 0
    while k + 2 <= n - 1 do k = k + 2 end
    return t:sub(1, k)
  end
  -- weapons: one- or two-handed (record +3 bit 7) in the name column of the label row
  local hands = ""
  if kind & 0x80 ~= 0 then
    hands = K(r8(rec + 3) & 0x80 ~= 0 and "양손" or "한손")
    if #hands > namew then hands = "" end
  end
  local head = { "\x17", hands, string.rep(" ", namew - #hands) }
  for _, i in ipairs(cols) do
    local l = K(STAT_LABELS[i])
    head[#head + 1] = string.rep(" ", CELL - #l) .. l
  end
  local text = off + 0x5a2
  ui.print_string(text, table.concat(head))
  for k, e in ipairs(rows) do
    local t = { e.state == "no" and "\x1a" or "\x17", pad(cut(e.name, namew), namew) }
    if e.state == "no" then t[#t + 1] = K("장비 불가")
    elseif e.state == "worn" then t[#t + 1] = K("장비 중")
    else
      for _, i in ipairs(cols) do
        local a, b = e.now[i], e.after[i]
        t[#t + 1] = string.format("\x17%3d%s%s%3d", a, ARROW,
          b == a and "\x17" or b > a and "\x16" or "\x11", b)
      end
    end
    t[#t + 1] = ""             -- the colour stays for the next string (ui.colour)
    ui.print_string(text + k * 0x640, table.concat(t))
  end
  preview_shown = { id = id, off = off, width = width, units = units }
end

ui.code[PREVIEW_CODE] = function(desc)
  local k = r8(desc + 0x10) + r8(desc + 0x11)
  if k < goods.n then draw_preview(r8(goods.list + k)) else clear_preview() end
end

-- cs:d70e
ui.code[0xd70e] = function(desc, di)
  local scroll = r8(desc + 0x10)
  local n = goods.n - scroll
  if n <= 0 then return end
  n = math.min(n, r8(desc + 3))
  for k = 0, n - 1 do
    local id = r8(goods.list + scroll + k)
    w16(0x2072, id)
    w8(0x2063, 0x17)
    if goods.check and not affordable(id) then w8(0x2063, 0x12) end
    di = ui.print(di, 0x205c)
  end
end

-- cs:d759
ui.code[0xd759] = function(desc, al)
  local k = r8(desc + 0x10) + r8(desc + 0x11)
  if goods.n - k <= 0 then return true end
  if goods.check and not affordable(r8(goods.list + k)) then return true end
  return false, al
end

-- Returns the chosen index or nil (the list area is put back on cancel). `preview`: the
-- comparison window follows the cursor (put back with the list on cancel). `check` (buying):
-- the bag slots in use under the list (field_menu.show_slots).
local function goods_list(off, list, n, check, preview)
  goods.n, goods.list, goods.check = n, list, check
  w16(0x2049, off)
  if not goods.bg then goods.bg = save_area(off, 0x1a, 8) end
  w8(0x2049 + 4, math.max(n - 8, 0))
  preview = preview and M.preview
  if preview then w16(0x2049 + 0xa, PREVIEW_CODE) end
  if check then field_menu.show_slots(0x2049) end
  local row, cancelled = ui.run(0x2049)
  if preview then w16(0x2049 + 0xa, 0) end
  if cancelled then
    if check then field_menu.hide_slots() end
    restore_area(goods.bg)
    goods.bg = nil
    clear_preview()
    preview_bg = nil
    return nil
  end
  return row
end

-- cs:d837: quantity window ds:0x20E6 ("%2d개 %6lRose"): up / down 1, left / right 10,
-- from 1 to `max`. Returns the count or nil.
local function quantity(off, max, unit_price)
  w16(0x20f8, 1)
  w16(0x20e6, off)
  while true do
    local n = r16(0x20f8)
    local total = n * unit_price
    w16(0x20fc, total & 0xffff); w16(0x20fe, total >> 16)
    ui.draw_info(0x20e6)
    local al
    repeat
      G.wait_frame()
      al = ui.key()
    until al ~= 0
    if al & 0x40 ~= 0 then return nil end
    if al & 0x20 ~= 0 then return r8(0x20f8) end
    local d = n
    if al & 2 ~= 0 then d = d - 1 end
    if al & 4 ~= 0 then d = d - 10 end
    if al & 8 ~= 0 then d = d + 10 end
    if al & 1 ~= 0 then d = d + 1 end
    if d < 1 then d = 1 end
    if (d & 0xff) > max then d = max end
    w16(0x20f8, d)
  end
end

-- Buy `count` of id one at a time (cs:a45e: price paid, then the item).
local function buy_many(id, count)
  if count == 0 then count = 256 end
  for _ = 1, count do G.items.buy(id) end
end

-- Sell `count` from item slot `slot` (cs:a470 on the id now in that slot).
local function sell_many(slot, count)
  if count == 0 then count = 256 end
  for _ = 1, count do G.items.sell(r8(0x610 + slot)) end
end

-- cs:d68c: Pisca exchanged at 5 Rose each.
local function exchange(table_addr)
  local p = r16(0x654) | r16(0x656) << 16
  if p == 0 then
    say(r16(table_addr + 2))
  else
    w16(0x654, 0); w16(0x656, 0)
    G.items.earn(p * 5)
    money_window()
    say(r16(table_addr))
  end
  wait_key()
end

-- Selling (cs:d5e6 / d406): item list of kind 8, then the count.
local function sell(ask, ask_count, thanks, ask_more)
  local bg = save_area(0x797, 0x19, 8)
  local msg = ask
  while true do
    say(msg)
    local slot = field_menu.item_list(0x797, nil, 8, true)
    if not slot then
      restore_area(bg)
      return
    end
    local qbg = save_area(0x7b4, 0x11, 1)
    say(ask_count)
    local id = r8(0x610 + slot)
    local n = quantity(0x7b4, r8(0x630 + slot), G.items.price(id) >> 1)
    msg = ask
    if n then
      sell_many(slot, n)
      money_window()
      say(thanks)
      wait_key()
      msg = ask_more
    end
    restore_area(qbg)
  end
end


-- ---------------------------------------------------------------------------------------
-- Item shop (cs:d4ac)

function M.item_shop(list)
  menus.ensure_units()
  if uistyle.on() then return new4_shop("item", list) end
  for i, id in ipairs(list) do w8(LIST + i - 1, id) end
  local n = #list
  w8(0x8878, n); w16(0x8876, LIST)
  goods.bg = nil
  speaker(0x3803)
  money_window()
  while true do
    say(0x380f)
    local k, cancelled = ui.run(0x2022)
    if cancelled then break end
    if k == 0 then
      -- cs:d4f3: look
      local msg = 0x3823
      while true do
        say(msg)
        local i = goods_list(0x797, LIST, n, false)
        if not i then break end
        G.text.reset()
        w8(0xb14, r8(LIST + i))
        describe(r8(LIST + i))
        wait_key()
        G.text.reset()
        speaker(0x3803)
        msg = 0x383b
      end
    elseif k == 1 then
      -- cs:d524: buy
      local msg = 0x3854
      while true do
        say(msg)
        msg = 0x3854
        local i = goods_list(0x797, LIST, n, true)
        if not i then break end
        local id = r8(LIST + i)
        if not G.items.room_for(id) then
          say(0x3882)
          wait_key()
        else
          local price = G.items.price(id)
          local max = 10
          if price > 0 and (G.items.money() >> 16) < price then
            max = math.min(G.items.money() // price, 10)
          end
          local s = G.items.find(id)
          local room = s and 10 - r8(0x630 + s) or 10
          if max > room then max = room end
          local qbg = save_area(0x7b4, 0x11, 1)
          say(0x389b)
          local c = quantity(0x7b4, max, price)
          if c then
            buy_many(id, c)
            money_window()
            say(0x38df)
            wait_key()
            msg = 0x3864
          end
          restore_area(qbg)
        end
      end
    elseif k == 2 then
      sell(0x38af, 0x38ec, 0x38df, 0x38c3)
    else
      exchange(0x3942)
    end
  end
  ui.clear()
  say(0x3916)
  close()
end

-- ---------------------------------------------------------------------------------------
-- Weapon shop (cs:d30f): goods by class, ds:0x3696 = (first item, count) per class of
-- the class window ds:0x207B (sword, axe, mace, knife, whip, boomerang, armour, shield,
-- accessories); the same goods in every town.

local class_bg

-- cs:d7c7: class window with the class icons (tiles 0x3F0..0x3F8). Returns the class.
local function class_window()
  w16(0x207b, 0x797)
  if not class_bg then class_bg = save_area(0x797, 0x0f, 9) end
  ui.draw_menu(0x207b)
  local di = 0x797 + 0x5a2
  for t = 0x3f0, 0x3f8 do
    ui.tile(t, di)
    di = di + 0x640
  end
  local row, cancelled = ui.loop(0x207b)
  if cancelled then
    restore_area(class_bg)
    class_bg = nil
    return nil
  end
  return row
end

-- cs:d3e2: goods of a class in ds:0x88A6, shown at 0x7AA.
local function class_goods(class, check)
  local e = r16(0x3696 + 2 * class)
  local first, n = e & 0xff, e >> 8
  for i = 0, n - 1 do w8(0x88a6 + i, (first + i) & 0xff) end
  return goods_list(0x7aa, 0x88a6, n, check, true)
end

-- Member choice on the rows of the comparison window itself (the goods list's preview):
-- a frameless menu over its member rows, the cursor box around a row; rows of members who
-- cannot wear it are refused as in the member picker. Returns the party slot, nil when
-- cancelled, false when no row can take it.
local PICK_DESC = 0xf800         -- menu descriptor in ds (put back after)
local PICK_DRAW = 0xffdc         -- ui.code ids (no code of the original there)
local PICK_KEYS = 0xffd4

local function pick_in_preview(usable)
  local p = preview_shown
  local first
  for k, u in ipairs(p.units) do
    if usable(u) then first = first or k end
  end
  if not first then return false end                       -- none on its rows: the picker
  local saved = mem.read(PICK_DESC, 0x14)
  local old_draw, old_keys = ui.code[PICK_DRAW], ui.code[PICK_KEYS]
  ui.code[PICK_DRAW] = function() end                     -- the window is already there
  ui.code[PICK_KEYS] = function(desc, al)
    if al & 0x20 ~= 0 then
      if not usable(p.units[r8(desc + 0x11) + 1]) then return false, 0 end
      return false, al
    end
    return false, 0
  end
  -- layout of ui.lua: +12 bit 0 = no frame; decide goes through the key handler (mask
  -- up / down / cancel), as the member picker's cs:59bc
  mem.write(PICK_DESC, string.pack("<I2BBBBI2I2I2I2I2BBBB",
    p.off + 0x640, p.width, #p.units, 0, 0x43, PICK_DRAW, PICK_KEYS, 0, 0, 0, 0, first - 1, 1, 0))
  local row, cancelled = ui.run(PICK_DESC)
  mem.write(PICK_DESC, saved)
  ui.code[PICK_DRAW], ui.code[PICK_KEYS] = old_draw, old_keys
  if cancelled then return nil end
  local u = p.units[row + 1]
  for slot = 0, 3 do
    if field_menu.unit_addr(slot) == u then return slot end
  end
end

-- After a purchase (remaster addition): "put it on now?" in the yes / no window, then the
-- member picker (members who cannot wear it grey; with the comparison window on screen the
-- cursor goes onto its rows instead), then as the equipment screen's choice
-- (cs:a075): the item taken off goes into the inventory. Both windows open over the goods
-- list, which is drawn again after. Asked only when a member can wear it. `pick` (the 신4
-- shop window): chooses the member instead, pick(usable, first slot) -> slot or nil, with
-- the yes / no window already taken away.
local function equip_now(id, pick)
  if not M.equip then return end
  local kind = r8(G.items.record(id) + 2)
  if kind & 0xf0 == 0 then return end
  local row = equip_row(kind)
  if not row then return end
  local function usable(u)
    return r8(u + 0x28) == 1 and field_menu.fits(u, id, row) == 0
  end
  local first
  for slot = 0, 3 do
    local u = field_menu.unit_addr(slot)
    if r8(u + 0x28) ~= 0 then
      if usable(u) then first = first or slot end
    end
  end
  if not first then return end
  local cursor = 0
  for slot = 0, first - 1 do
    if r8(field_menu.unit_addr(slot) + 0x28) ~= 0 then cursor = cursor + 1 end
  end
  w8(0xb14, id)
  G.text.put("\x03\x06" .. K("^을 바로 장비하시겠습니까?"))
  local yn_off = r16(0x1fa8)
  w16(0x1fa8, 0x7aa)
  local bg = pick and save_area(0, 78, 18)
  local yes = yes_no()
  if bg then restore_area(bg) end
  w16(0x1fa8, yn_off)
  if not yes then return end
  G.text.put("\x03" .. K("누가 장비하시겠습니까?"))
  local slot = false
  if pick then slot = pick(usable, first)
  elseif preview_shown and preview_shown.id == id then slot = pick_in_preview(usable) end
  if slot == false then
    slot = field_menu.pick_member(0x7aa, cursor, false, usable)
  end
  if not slot then return end
  local u = field_menu.unit_addr(slot)
  local old, other = field_menu.put_on(u, id, row)
  G.items.take(id)
  G.items.give(old)
  G.items.give(other)
end

-- ---------------------------------------------------------------------------------------
-- 신4 shop window (신4 화면 틀, uistyle.on(); picture in uistyle.shop). As 신4's shop
-- (ED4_XP.exe 474df0, 475710): commands Buy / Sell / Equip / Cash beside one list; the
-- goods are all in one list (the weapon shop without its class window), the description
-- of the row under the cursor and the party faces with UP / DOWN follow the cursor, Equip
-- opens the equipment screen inside the shop, Cash is the Pisca exchange. 신4 has no
-- "look" row: browsing Buy shows what look showed. The shopkeeper talks in the dialogue
-- box under the window with the original's lines; the description goes there too (the
-- original's text is written for its 56 columns), the list takes the window's height.

-- Description of id as text lines (describe's output caught instead of shown).
local function desc_lines(id)
  local got = {}
  local text = G.text
  local put, page, finish = text.put, text.page, text.finish
  text.put = function(s) got[#got + 1] = s end
  text.page = function() got[#got + 1] = "\1" end
  text.finish = function() end
  w8(0xb14, id)
  local ok, err = pcall(describe, id)
  text.put, text.page, text.finish = put, page, finish
  if not ok then G.log("shop description: " .. tostring(err)) end
  local lines, cur = {}, {}
  local function flush() lines[#lines + 1] = table.concat(cur); cur = {} end
  local s = table.concat(got)
  local i = 1
  while i <= #s do
    local b = s:byte(i)
    i = i + 1
    if b == 0x01 or b == 0x02 then flush()
    elseif b == 0x03 or b == 0x04 then lines, cur = {}, {}
    elseif b == 0x06 then cur[#cur + 1] = G.item_name(r8(0xb14))
    elseif b == 0x08 then cur[#cur + 1] = G.party_name(r8(0xb15))
    elseif b == 0x0e then i = (s:find("\x0e", i, true) or #s) + 1
    elseif b >= 0x81 and i <= #s then cur[#cur + 1] = s:sub(i - 1, i); i = i + 1
    elseif b >= 0x20 and b < 0x7f and b ~= 0x5e and b ~= 0x7c then cur[#cur + 1] = string.char(b) end
  end
  if #cur > 0 then flush() end
  while #lines > 0 and lines[#lines]:match("^%s*$") do table.remove(lines) end
  -- lines past the dialogue box's 56 columns wrapped (two-byte characters kept whole),
  -- at most its four lines
  local out = {}
  for _, l in ipairs(lines) do
    while #l > 56 do
      local k = 1
      while k <= 56 do
        local step = l:byte(k) >= 0x81 and 2 or 1
        if k + step - 1 > 56 then break end
        k = k + step
      end
      out[#out + 1] = l:sub(1, k - 1)
      l = l:sub(k)
    end
    out[#out + 1] = l
  end
  while #out > 4 do table.remove(out) end
  return out
end

-- The description in the dialogue box under the window (4 lines of 56 columns: 신4's
-- three lines of the window are too narrow for the original's text), at once.
local function show_desc(id)
  G.text.reset()
  if not id then return end
  local speed = r8(0x1a)
  w8(0x1a, 0)
  G.text.put("\x17" .. table.concat(desc_lines(id), "\1"))
  w8(0x1a, speed)
end

-- Faces of the party slots for the goods id (4760c0): no face when the member cannot wear
-- it (or it is no equipment); UP / DOWN when the attack (weapon) or the defence (armour,
-- shield) it gives is higher / lower than what is worn; the face alone otherwise.
local function shop_faces(id)
  local faces = {}
  local rec = id and id ~= 0 and G.items.record(id)
  local row = rec and r8(rec + 2) & 0xf0 ~= 0 and equip_row(r8(rec + 2))
  for slot = 0, 3 do
    local u = field_menu.unit_addr(slot)
    if r8(u + 0x28) == 1 then
      local c = r8(u + 0x29)
      local s = 0
      if row and class_fits(u, id) then
        s = 1
        local k = row == 0 and 0 or (row == 1 or row == 2) and 1
        if k and r8(0x880 + 4 * c + row) ~= id then
          local now, after = compare(u, id, row)
          if after[k] > now[k] then s = 2 elseif after[k] < now[k] then s = 3 end
        end
      end
      if c <= 13 then faces[slot] = { char = c, s = s } end
    end
  end
  return faces
end

local function icon_of(id)
  return { ui.SYSTEM_SHEET, field_menu.item_icon(id) - 0x3f0 }
end

local function goods_rows(ids)
  local rows = {}
  for _, id in ipairs(ids) do
    rows[#rows + 1] = { id = id, tile = icon_of(id), name = G.item_name(id), price = G.items.price(id),
                        dim = not affordable(id) or not G.items.room_for(id) }
  end
  return rows
end

local function sell_rows()
  local rows = {}
  for i = 0, 31 do
    local id = r8(0x610 + i)
    if id == 0 then break end
    rows[#rows + 1] = { id = id, slot = i, tile = icon_of(id), name = G.item_name(id),
                        price = G.items.price(id) >> 1, count = r8(0x630 + i),
                        dim = r8(G.items.record(id) + 2) & 8 == 0 }
  end
  return rows
end

-- Cursor in the list: up / down (wrapping as the menus), left / right a page; returns
-- the row or nil on cancel. on_move after every move.
local function list_loop(st, on_move)
  local n = #st.rows
  if n == 0 then return nil end
  st.focus = "list"
  st.cur = math.min(st.cur or 0, n - 1)
  local function fix()
    if st.cur < st.scroll then st.scroll = st.cur end
    if st.cur >= st.scroll + uistyle.SHOP_ROWS then st.scroll = st.cur - uistyle.SHOP_ROWS + 1 end
    st.scroll = math.max(0, math.min(st.scroll, math.max(0, n - uistyle.SHOP_ROWS)))
  end
  fix(); on_move()
  while G.keys.cancel_held() do G.wait_frame() end
  while true do
    G.wait_frame()
    local al = ui.key()
    if al ~= 0 then
      if al & 0x20 ~= 0 then
        local r = st.rows[st.cur + 1]
        if r and not r.dim then require("sound").effect(3); return st.cur end
        require("sound").effect(4)
      elseif al & 0x40 ~= 0 then
        require("sound").effect(4)
        st.focus = "cmd"
        return nil
      else
        local c = st.cur
        if al & 1 ~= 0 then c = c > 0 and c - 1 or (ui.menu_wrap and n - 1 or 0)
        elseif al & 2 ~= 0 then c = c < n - 1 and c + 1 or (ui.menu_wrap and 0 or n - 1)
        elseif al & 4 ~= 0 then c = math.max(0, c - uistyle.SHOP_ROWS)
        elseif al & 8 ~= 0 then c = math.min(n - 1, c + uistyle.SHOP_ROWS) end
        require("sound").effect(2)
        if c ~= st.cur then st.cur = c; fix(); on_move() end
      end
    end
  end
end

-- Member choice on the party faces (2 x 2, slots 0 1 / 2 3) after a purchase: the cursor
-- goes only to members who can wear it. Returns the slot, nil on cancel.
local function face_loop(st, usable, slot)
  local function ok(s) return usable(field_menu.unit_addr(s)) end
  st.focus, st.face = "face", slot
  while G.keys.cancel_held() do G.wait_frame() end
  while true do
    G.wait_frame()
    local al = ui.key()
    if al & 0x20 ~= 0 then require("sound").effect(3); return st.face end
    if al & 0x40 ~= 0 then require("sound").effect(4); return nil end
    if al & 0x0f ~= 0 then
      require("sound").effect(2)
      local s = st.face
      -- the face beside / below; when that one cannot, the other one of that column / row
      local a, b
      if al & 0x0c ~= 0 then
        if (al & 8 ~= 0) == (s & 1 == 0) then a, b = s ~ 1, s ~ 3 end
      elseif (al & 2 ~= 0) == (s & 2 == 0) then a, b = s ~ 2, s ~ 3 end
      if a and ok(a) then st.face = a elseif b and ok(b) then st.face = b end
    end
  end
end

local function cmd_loop(st)
  st.focus = "cmd"
  while G.keys.cancel_held() do G.wait_frame() end
  while true do
    G.wait_frame()
    local al = ui.key()
    if al & 0x20 ~= 0 then require("sound").effect(3); return st.cmd end
    if al & 0x40 ~= 0 then require("sound").effect(4); return nil end
    if al & 3 ~= 0 then
      require("sound").effect(2)
      if al & 1 ~= 0 then st.cmd = (st.cmd + 3) % 4 else st.cmd = (st.cmd + 1) % 4 end
    end
  end
end

-- kind "item" (list = goods ids) or "weapon" (all classes of ds:0x3696).
local SHOP_TEXT = {
  item = { speaker = 0x3803, ask = 0x380f, buy = 0x3854, buy_more = 0x3864, full = 0x3882,
           count = 0x389b, thanks = 0x38df, sell = { 0x38af, 0x38ec, 0x38df, 0x38c3 },
           cash = 0x3942, bye = 0x3916 },
  weapon = { speaker = 0x36a8, ask = 0x36b4, buy = 0x3724, buy_more = 0x3734, full = 0x3753,
             thanks = 0x379c, sell = { 0x376c, 0x37a9, 0x379c, 0x3782 }, cash = 0x37ff, bye = 0x37d3 },
}

-- Runs f with the windows it opens taken away after (the shop window stays).
local function windows(f, ...)
  local bg = save_area(0, 78, 18)
  local a, b = f(...)
  restore_area(bg)
  return a, b
end

function new4_shop(kind, ids)
  local T = SHOP_TEXT[kind]
  local st = { mode = 0, focus = "cmd", cmd = 0, rows = {}, cur = 0, scroll = 0 }
  local function show_goods()
    st.rows = goods_rows(ids)
  end
  local function moved()
    local r = st.rows[st.cur + 1]
    show_desc(r and r.id)
    st.faces = r and shop_faces(r.id) or nil
  end
  show_goods()
  ui.clear()
  ui.add({ k = "fn", x = -1, y = -1, w = 0, h = 0, f = function() uistyle.shop(st) end })
  speaker(T.speaker)
  local ask = T.ask
  while true do
    st.focus, st.faces = "cmd", nil
    say(ask)
    local k = cmd_loop(st)
    if not k then break end
    st.mode = k
    if k == 0 then
      st.cur, st.scroll = 0, 0
      local msg = T.buy
      while true do
        show_goods()
        say(msg)
        local i = list_loop(st, moved)
        if not i then break end
        local id = st.rows[i + 1].id
        if not G.items.room_for(id) then
          say(T.full); wait_key()
        elseif kind == "item" then
          local price = G.items.price(id)
          local max = 10
          if price > 0 then max = math.min(G.items.money() // price, 10) end
          local s = G.items.find(id)
          local room = s and 10 - r8(0x630 + s) or 10
          if max > room then max = room end
          say(T.count)
          local c = windows(quantity, 0x7b4, max, price)
          if c then
            buy_many(id, c)
            say(T.thanks); wait_key()
            msg = T.buy_more
          end
        else
          G.items.buy(id)
          say(T.thanks); wait_key()
          windows(equip_now, id, function(usable, first) return face_loop(st, usable, first) end)
          msg = T.buy_more
        end
        moved()
      end
    elseif k == 1 then
      st.cur, st.scroll = 0, 0
      local msg = T.sell[1]
      while true do
        st.rows = sell_rows()
        if #st.rows == 0 then break end
        say(msg)
        local i = list_loop(st, moved)
        if not i then break end
        local r = st.rows[i + 1]
        say(T.sell[2])
        local n = windows(quantity, 0x7b4, r8(0x630 + r.slot), r.price)
        msg = T.sell[1]
        if n then
          sell_many(r.slot, n)
          say(T.sell[3]); wait_key()
          msg = T.sell[4]
        end
      end
    elseif k == 2 then
      st.equip = true
      windows(field_menu.actions[2])
      st.equip = nil
    else
      windows(exchange, T.cash)
    end
    st.mode = 0
    show_goods()
  end
  ui.clear()
  say(T.bye)
  close()
end

function M.weapon_shop()
  menus.ensure_units()
  if uistyle.on() then
    local ids = {}
    for class = 0, 8 do
      local e = r16(0x3696 + 2 * class)
      for i = 0, (e >> 8) - 1 do ids[#ids + 1] = ((e & 0xff) + i) & 0xff end
    end
    return new4_shop("weapon", ids)
  end
  goods.bg, class_bg, preview_bg = nil, nil, nil
  speaker(0x36a8)
  money_window()
  while true do
    say(0x36b4)
    local k, cancelled = ui.run(0x2022)
    if cancelled then break end
    if k == 0 then
      -- cs:d358: look
      while true do
        say(0x36c8)
        local class = class_window()
        if not class then break end
        local msg = 0x36e3
        while true do
          say(msg)
          local i = class_goods(class, false)
          if not i then break end
          G.text.reset()
          w8(0xb14, r8(0x88a6 + i))
          describe(r8(0x88a6 + i))
          wait_key()
          G.text.reset()
          speaker(0x36a8)
          msg = 0x36f7
        end
      end
    elseif k == 1 then
      -- cs:d38f: buy, one at a time
      while true do
        say(0x3714)
        local class = class_window()
        if not class then break end
        local msg = 0x3724
        while true do
          say(msg)
          local i = class_goods(class, true)
          if not i then break end
          local id = r8(0x88a6 + i)
          if G.items.room_for(id) then
            G.items.buy(id)
            money_window()
            say(0x379c)
            wait_key()
            equip_now(id)
          else
            say(0x3753)
            wait_key()
          end
          msg = 0x3734
        end
      end
    elseif k == 2 then
      sell(0x376c, 0x37a9, 0x379c, 0x3782)
    else
      exchange(0x37ff)
    end
  end
  ui.clear()
  say(0x37d3)
  close()
end

-- ---------------------------------------------------------------------------------------
-- Inn (cs:d135). arg = price per party member. Returns 0 (left / not paid), 1 (stayed:
-- everyone healed), or the party slot of the member who parted (then at the place of
-- the scene, header word 16).

-- cs:d1e3: "part" is refused with one member
ui.code[0xd1e3] = function(desc, al)
  if al & 0x20 ~= 0 and r8(desc + 0x11) == 1 and r8(0x1fef) ~= 0x17 then return true end
  return false, al
end

-- cs:d2a0: members of slots 1..3 (slot 1 grey: the first row cannot be chosen)
ui.code[0xd2a0] = function(desc, di)
  di = ui.print(di, 0x200c)
  for slot = 2, 3 do
    if r8(0x660 + slot) == 0x80 then break end
    w16(0x201e, 0x660 + slot)
    di = ui.print(di, 0x2017)
  end
end

-- cs:d2d0
ui.code[0xd2d0] = function(desc, al)
  if al & 0x20 ~= 0 and r8(desc + 0x11) == 0 then return true end
  return false, al
end

-- The inn's menu: the original's ds:0x1FD2 (stay, part); with the option G.inn_storage
-- (편의기능) a copy of it with a third row, the storage (remaster, lua/storage.lua).
local INN, INN_X = 0x1fd2, 0xf800          -- INN_X is put back when the menu closes
local function inn_menu(cursor)
  if not G.inn_storage then return ui.run(INN) end
  local word = K("짐을 맡긴다")
  local saved = mem.read(INN_X, 0x40)
  mem.write(INN_X, mem.read(INN, 0x13) .. ui.cstr(INN + 0x13) .. "\x01\x17" .. word .. "\0")
  w8(INN_X + 2, #word + 2)
  w8(INN_X + 3, 3)
  w8(INN_X + 0x11, cursor)
  local k, cancelled = ui.run(INN_X)
  mem.write(INN_X, saved)
  return k, cancelled
end

local function inn_goodbye()
  ui.clear()
  say(0x35ee)
  close()
  return 0
end

function M.inn(arg)
  menus.ensure_units()
  local members = 0
  for slot = 0, 3 do if r8(0x660 + slot) ~= 0x80 then members = members + 1 end end
  speaker(0x35a1)
  local cursor = 0
  while true do
    say(0x35af)
    w8(0x1fef, members == 1 and 0x1a or 0x17)
    local k, cancelled = inn_menu(cursor)
    if cancelled then return inn_goodbye() end
    cursor = k
    if k == 2 then
      ui.clear()
      G.text.put("\x03" .. K("맡기실 짐을 골라 주세요."))
      storage.open(G)
      ui.clear()
    elseif k == 0 then
      -- stay
      local cost = members * arg
      w16(0xb18, cost & 0xffff); w16(0xb1a, cost >> 16)
      say(r16(0x3633 + 2 * members))
      say(0x3619)
      if not yes_no() then return inn_goodbye() end
      if not G.items.pay(r16(0xb18)) then
        say(0x35c5)
        wait_key()
        return inn_goodbye()
      end
      say(0x3659)
      close()
      G.party.heal_all()                 -- cs:d1cb
      ui.clear()
      G.save.save_screen()          -- cs:d1ce / d1d1
      ui.clear()
      return 1
    end
    -- part with a member
    ui.clear()
    while k == 1 do
      say(0x3667)
      w8(0x1ff9 + 3, members - 1)
      local row, back = ui.run(0x1ff9)
      if back then ui.clear(); break end
      local slot = row + 1
      say(0x3680)
      local bg = save_area(0x294a, 6, 2)
      if yes_no() then
        local c = r8(0x660 + slot)
        w8(0xb15, c)
        w8(0x668 + c, G.header(16) & 0xff)
        for s = slot, 2 do w8(0x660 + s, r8(0x661 + s)) end
        w8(0x663, 0x80)
        G.party.sync()                   -- cs:d264; the scene's sheets stay (game.lua, party)
        ui.clear()
        return slot
      end
      restore_area(bg)
    end
  end
end

return M
