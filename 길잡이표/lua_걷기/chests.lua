-- lang: dev (its Korean is only written to check files)
-- Treasure chests not opened yet (remaster), for the minimap (lua/corner.lua) and the map
-- browser (lua/mapview.lua).
--
-- A chest is an examine record (scene header w14 / w15, the table field.lua examine_check
-- reads) with a fixed cell whose script, on some path (every branch, calls followed):
--   * gives an item (op 3c, also inside an expression such as {item_give 86}),
--   * sets a flag (op 0b, also inside an expression), the record's "opened" mark,
--   * changes the chest's picture: a cell copy (op 49 / 25) onto a rectangle next to the
--     record's cells (the closed / open lid, e.g. A#0 x 16..17 y 42..44 over the record at
--     x 16 y 45), or a frame or sheet change (op 2e / 65) of an object without a talk
--     script (the chests drawn as objects of the room scenes, e.g. J#49 obj 1 / 2).
-- Examine records that give an item without the picture change (a scarecrow, a desk, a
-- rock face, herbs) or without a flag (quest chests that give their item while it is not
-- carried) are not chests here; M.others lists them for the table (--chest-dump).
--
-- Opened or not: the record's script run dry (vm.dry_give) with the player on the record's
-- cell, on the memory as it is (flags, jobs, items: the play's state, so a save loaded
-- shows its own chests). A chest is shown while the run reaches the item given; an opened
-- chest's script goes to "nothing inside" instead.
--
-- Mark place: the middle of the copied rectangle (a 2-cell wide chest: its left cell, as an
-- object's place), or the chest object where it stands (at the record: beside it or up to
-- 4 rows above), otherwise the record's cell.

local vm = require("vm")

local M = {}
local G

local LIMIT = 4000               -- ops per dry run

function M.init(game) G = game end

local cache = setmetatable({}, { __mode = "k" })

local function literal(b, p)
  local v = b[p] or 0
  if v < 0x60 then return v end
  if v >= 0xc0 and v < 0xe0 then return (v & 0x1f) << 8 | (b[p + 1] or 0) end
  if v >= 0xe0 then return (b[p + 1] or 0) | (b[p + 2] or 0) << 8 end
  return nil
end

-- Ops whose operands hold a string: their bytes are not searched for {item_give}.
local STRING_OPS = { [0x0f] = true, [0x15] = true, [0x58] = true, [0x3b] = true, [0x90] = true }

-- An object standing at (ox, oy) is at record r: beside its cells or up to 4 rows above
-- (a chest object stands on the row above the cell it is opened from).
local function near(r, ox, oy)
  return ox >= r.x - 2 and ox <= r.x + r.w + 1 and oy >= r.y - 4 and oy <= r.y + r.h
end

-- The copied rectangle (dx, dy, dw, dh) lies next to the record's cells (x, y, w, h) on the
-- side its direction bits face (0x01 up, 0x02 down, 0x04 left, 0x08 right: the key that
-- opens it), or on any side when it has none.
local function faces(dir, x, y, w, h, dx, dy, dw, dh)
  local across_x = dx <= x + w - 1 and x <= dx + dw - 1
  local across_y = dy <= y + h - 1 and y <= dy + dh - 1
  if dir == 0 then
    return dx - 1 <= x + w - 1 and x <= dx + dw and dy - 1 <= y + h - 1 and y <= dy + dh
  end
  return (dir & 1 ~= 0 and across_x and dy + dh == y)
      or (dir & 2 ~= 0 and across_x and dy == y + h)
      or (dir & 4 ~= 0 and across_y and dx + dw == x)
      or (dir & 8 ~= 0 and across_y and dx == x + w)
end

-- Static records of a scene (code object): { chests = {...}, others = {...},
-- objects = { [k] = true } (chest objects) }. Each record: { rec, script, x, y, z, w, h,
-- rx, ry (room scenes, 0x80 bit = any), items = {..}, flags = {..}, copy = { x, y, w, h }
-- or nil, obj = k or nil, why = reason it is not a chest (others) }.
function M.scan(code)
  local t = cache[code]
  if t then return t end
  t = { chests = {}, others = {}, objects = {} }
  cache[code] = t
  local b = code.b
  local function hdr(k) return (b[2 * k] or 0) | (b[2 * k + 1] or 0) << 8 end
  local room = hdr(1) ~= 0
  local size = room and 10 or 8
  local talk, nobj, ot = hdr(13), hdr(11) - 1, hdr(10)
  local w14, n = hdr(14), hdr(15)
  for i = 0, n - 1 do
    local p = w14 + size * i
    local q = room and p + 2 or p
    local script = (b[p + size - 2] or 0) | (b[p + size - 1] or 0) << 8
    local x, y = b[q] or 0x80, b[q + 1] or 0x80
    if script ~= 0 and x & 0x80 == 0 and y & 0x80 == 0 then
      local ok, seen = pcall(vm.walk, code, { script })
      if ok then
        local dir = (b[q + 3] or 0) & 15
        local r = { rec = i, script = script, x = x, y = y, z = b[q + 2] or 0x80,
                    w = math.max(b[q + 4] or 1, 1), h = math.max(b[q + 5] or 1, 1),
                    rx = room and b[p] or nil, ry = room and b[p + 1] or nil,
                    items = {}, flags = {} }
        local have_item, have_flag, objs = {}, {}, {}
        local best, copies = nil, {}
        for a, nxt in pairs(seen) do
          if nxt then
            local op = b[a]
            if op == 0x3c and not have_item[b[a + 1]] then
              have_item[b[a + 1]] = true
            elseif not STRING_OPS[op] then
              for j = a + 1, nxt - 2 do
                if b[j] == 0x7b and b[j + 1] == 0x3c then have_item[b[j + 2]] = true end
                if b[j] == 0x7b and b[j + 1] == 0x0b then
                  local f = literal(b, j + 2)
                  if f then have_flag[f] = true end
                end
              end
            end
            if op == 0x0b then
              local f = literal(b, a + 1)
              if f then have_flag[f] = true end
            elseif op == 0x49 or op == 0x25 then
              local dst = (b[a + 5] or 0) | (b[a + 6] or 0) << 8
              local dw, dh = b[a + 3] or 0, b[a + 4] or 0
              local dx, dy = (dst & 0xff) // 2, dst >> 8
              if dw > 0 and dh > 0 and faces(dir, x, y, r.w, r.h, dx, dy, dw, dh) then
                local d = math.abs(dx * 2 + dw - x * 2 - r.w) + math.abs(dy * 2 + dh - y * 2 - r.h)
                if not best or d < best.d then best = { x = dx, y = dy, w = dw, h = dh, d = d, srcs = {} } end
                if op == 0x49 then copies[#copies + 1] = { dst = dst, src = (b[a + 1] or 0) | (b[a + 2] or 0) << 8 } end
              end
            elseif op == 0x2e or op == 0x65 then
              local k = b[a + 1]
              if k >= 1 and k <= nobj then
                local ts = (b[talk + 2 * (k - 1)] or 0) | (b[talk + 2 * (k - 1) + 1] or 0) << 8
                if ts == 0 then objs[k] = true end
              end
            end
          end
        end
        for v in pairs(have_item) do r.items[#r.items + 1] = v end
        for v in pairs(have_flag) do r.flags[#r.flags + 1] = v end
        table.sort(r.items)
        table.sort(r.flags)
        if #r.items > 0 then
          r.copy = best
          if best then
            for _, cp in ipairs(copies) do
              if cp.dst == best.y * 256 + best.x * 2 then best.srcs[#best.srcs + 1] = cp.src end
            end
          end
          if not best then
            local ks = {}
            for k in pairs(objs) do ks[#ks + 1] = k end
            table.sort(ks)
            if #ks > 0 then r.objs = ks end
            -- the one standing at the record in the object table (rooms place theirs later)
            local bd
            for _, k in ipairs(ks) do
              local o = ot + 6 * (k - 1)
              local ox, oy = b[o] or 0, b[o + 1] or 0
              if near(r, ox, oy) then
                local d = math.abs(ox - x) + math.abs(oy - y)
                if not bd or d < bd then r.obj, bd = k, d end
              end
            end
          end
          if not (r.copy or r.objs) then r.why = "picture"
          elseif #r.flags == 0 then r.why = "flag" end
          if r.why then
            t.others[#t.others + 1] = r
          else
            t.chests[#t.chests + 1] = r
            for _, k in ipairs(r.objs or {}) do t.objects[k] = true end
          end
        end
      end
    end
  end
  return t
end

-- Object k of the scene, standing at (x, y), is a chest drawn as an object (its dot is
-- left out): one whose picture a chest record changes, standing at such a record.
function M.is_object(code, k, x, y)
  local t = M.scan(code)
  if not t.objects[k] then return false end
  for _, r in ipairs(t.chests) do
    if r.objs and near(r, x, y) then
      for _, j in ipairs(r.objs) do if j == k then return true end end
    end
  end
  return false
end

-- The record belongs to room `room` (ry * 16 + rx; nil in a scrolling scene).
local function in_room(r, room)
  if not r.rx then return true end
  if not room then return false end
  return (r.rx & 0x80 ~= 0 or r.rx == room % 16) and (r.ry & 0x80 ~= 0 or r.ry == room // 16)
end

-- Where the mark of chest r goes now: the copied rectangle, the chest object as it stands
-- (when it stands next to the record), or the record's cell.
local function place(r)
  if r.copy then return r.copy.x + r.copy.w // 2 - 1, r.copy.y + r.copy.h // 2 end
  local best, bd
  for _, k in ipairs(r.objs or {}) do
    local a = 0x20 + 16 * k
    local ox, oy = mem.r8(a), mem.r8(a + 1)
    if near(r, ox, oy) then
      local d = math.abs(ox - r.x) + math.abs(oy - r.y)
      if not bd or d < bd then best, bd = { ox, oy }, d end
    end
  end
  if best then return best[1], best[2] end
  return r.x, r.y
end

-- Unopened chests of scene `code` in room `room` (nil: a scrolling scene) on the memory as
-- it is now (the caller has set up the scene or room): list of { x, y, room, item, rec }.
function M.room_marks(code, room)
  local list = {}
  for _, r in ipairs(M.scan(code).chests) do
    if in_room(r, room) then
      local hx, hy, hz = mem.r8(0x20), mem.r8(0x21), mem.r8(0x22)
      mem.w8(0x20, r.x); mem.w8(0x21, r.y)
      if r.z & 0x80 == 0 then mem.w8(0x22, r.z) end
      local item = vm.dry_give(code, r.script, 0x20, LIMIT)
      mem.w8(0x20, hx); mem.w8(0x21, hy); mem.w8(0x22, hz)
      if item then
        local x, y = place(r)
        list[#list + 1] = { x = x, y = y, room = room, item = item, rec = r.rec }
      end
    end
  end
  return list
end

-- Unopened chests of the current scene for the minimap: { x, y, room, item, rec }. A
-- scrolling scene and the current room of a room scene on the memory as it is; the other
-- rooms as entering them would set them up (the map browser's set-up run,
-- mapview.chest_rooms), on the play's flags. Worked out again when the scene, the room or
-- the state after the object table (ds:0x420..0xAFF) has changed; the other rooms only
-- when the global flags and the rest of that state (ds:0x436..0xAFF) have.
local cur_key, cur_list, rest_key, rest_list

function M.current()
  if not G.code then return {} end
  local room = G.room_based and mem.r8(7) * 16 + mem.r8(6) or nil
  local state = mem.read(0x420, 0xb00 - 0x420)
  local key = state .. tostring(room)
  if not (cur_list and cur_key == key and cur_list.code == G.code) then
    cur_list = M.room_marks(G.code, room)
    cur_list.code, cur_key = G.code, key
  end
  if not room or #M.scan(G.code).chests == 0 then return cur_list end
  local rkey = state:sub(0x436 - 0x420 + 1) .. tostring(room)
  if not (rest_list and rest_key == rkey and rest_list.code == G.code) then
    rest_list = G.mapview.chest_rooms(G.code.rid, room)
    rest_list.code, rest_key = G.code, rkey
  end
  local all = {}
  for _, m in ipairs(cur_list) do all[#all + 1] = m end
  for _, m in ipairs(rest_list) do all[#all + 1] = m end
  return all
end

-- ---------------------------------------------------------------------------------------
-- Table of every scene (--chest-dump OUT): the chests and, apart, the other examine
-- records that give an item. UTF-8 with a BOM, tab separated.

local function u16(s, o) return s:byte(o + 1) | s:byte(o + 2) << 8 end
local function ot_of(code) return code.b[20] | code.b[21] << 8 end

-- The copied rectangle in the scene's map as loaded holds the picture of one of the
-- copies onto it (op 49 sources: the closed and the open chest).
local loaded_rid
local function picture_check(rid, cp)
  if loaded_rid ~= rid then
    if not preview.load(rid) then return "맵 못 읽음" end
    loaded_rid = rid
  end
  for _, src in ipairs(cp.srcs) do
    local sx, sy = (src & 0xff) // 2, src >> 8
    local same = true
    for dy = 0, cp.h - 1 do
      for dx = 0, cp.w - 1 do
        if preview.cell(cp.x + dx, cp.y + dy) ~= preview.cell(sx + dx, sy + dy) then same = false end
      end
    end
    if same then return string.format("맵의 그 칸 = %d,%d 그림", sx, sy) end
  end
  return "맵의 그 칸이 복사 원본과 다름"
end

function M.dump(path, others_path)
  local fixes = require("fixes")
  local U = engine.utf8
  local function item_name(i)
    local ok, s = pcall(G.item_name, i)
    return ok and s and U(s):gsub("[\t\r\n]", " ") or ""
  end
  local function hex(v) return string.format("0x%X", v) end
  local function list(t, f)
    local out = {}
    for _, v in ipairs(t) do out[#out + 1] = f(v) end
    return table.concat(out, ", ")
  end
  local function names(t) return list(t, item_name) end
  local head = { "장면", "장소", "방", "X", "Y", "조사 자리", "조사 칸", "아이템 번호", "아이템", "플래그", "상자 그림" }
  local rows, other_rows = { table.concat(head, "\t") }, {}
  other_rows[1] = table.concat({ "장면", "장소", "방", "조사 자리", "조사 칸", "아이템 번호", "아이템", "플래그",
                                 "상자로 안 본 까닭" }, "\t")
  local nch, noth = 0, 0
  for _, tag in ipairs(scene.list()) do
    local s = res.get(tag)
    if s and #s > 0x24 then
      local rid = res.id(tag)
      s = fixes.code(tag, s, G.log)
      local code = vm.code_from_string(s, rid)
      local ok, t = pcall(M.scan, code)
      if ok then
        local place = U(G.place_name(u16(s, 32))):gsub("[\t\r\n]", " ")
        local function room_of(r)
          if not r.rx then return "" end
          local function one(v) return v & 0x80 ~= 0 and "*" or tostring(v) end
          return one(r.rx) .. "," .. one(r.ry)
        end
        local function cells(r)
          if r.w == 1 and r.h == 1 then return string.format("%d,%d", r.x, r.y) end
          return string.format("%d,%d~%d,%d", r.x, r.y, r.x + r.w - 1, r.y + r.h - 1)
        end
        for _, r in ipairs(t.chests) do
          nch = nch + 1
          local x, y, pic
          if r.copy then
            x, y = r.copy.x + r.copy.w // 2 - 1, r.copy.y + r.copy.h // 2
            pic = string.format("칸 복사 %d,%d~%d,%d", r.copy.x, r.copy.y, r.copy.x + r.copy.w - 1,
                                r.copy.y + r.copy.h - 1)
            pic = pic .. ", " .. picture_check(rid, r.copy)
          elseif r.obj then
            local o = ot_of(code) + 6 * (r.obj - 1)
            x, y = code.b[o], code.b[o + 1]
            pic = "오브젝트 " .. r.obj .. " 그림"
          else
            x, y = r.x, r.y
            pic = "오브젝트 " .. table.concat(r.objs, ", ") .. " 그림"
          end
          rows[#rows + 1] = table.concat({ tag, place, room_of(r), tostring(x), tostring(y), tostring(r.rec),
            cells(r), list(r.items, hex), names(r.items), list(r.flags, hex), pic }, "\t")
        end
        for _, r in ipairs(t.others) do
          noth = noth + 1
          other_rows[#other_rows + 1] = table.concat({ tag, place, room_of(r), tostring(r.rec), cells(r),
            list(r.items, hex), names(r.items), list(r.flags, hex),
            r.why == "flag" and "상자 그림은 바뀌나 플래그를 세우지 않음" or "상자 그림 바꾸기 없음" }, "\t")
        end
      end
    end
  end
  engine.write_file(path, "\239\187\191" .. table.concat(rows, "\r\n") .. "\r\n")
  if others_path then
    engine.write_file(others_path, "\239\187\191" .. table.concat(other_rows, "\r\n") .. "\r\n")
  end
  G.log(string.format("chests: %d chests, %d other item records", nch, noth))
end

return M
