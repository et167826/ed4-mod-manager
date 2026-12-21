-- Item book (remaster): every item of the game, shown in full once the play has had it in
-- the bag or on a member. Opened with I on the field or from the field menu (도감 ->
-- 아이템 도감). Screen and code follow the monster book (lua/monbook.lua).
--
-- Items. The word table ds:0x420E (game.lua items.record) holds a record for each item id
-- 0..255: +0 name, +2 kind bits, +3 class bits, +4 price, +6 spell used, +7 power, +8 stat
-- nibbles for the signed bonuses +9 / +0A. Read from memory, so a mod's names and values
-- show as they are. Listed: ids 1..254 (0 is the empty slot, 255 the 장비를 벗는다 row of
-- the equipment list) except the unused records named ITEMnnn and the items no way below
-- gives (none in the data in use: 생명의 구슬, 아라크네의 실 ..), unless the play has had one.
-- Kinds (+2): 80 weapon, 40 armour, 20 shield, 10 accessory (rows of ds:0x2C72); the rest
-- are tools when used up by use (bit 02, field_menu.lua item_actions[1] / battle.lua
-- item_command), otherwise important items. Bit 08: can be sold (shops.lua sell, half the
-- price) and thrown away (cs:5be9). Weapon class (+3): 02 sword .. 40 boomerang as the
-- weapon shop's class window ds:0x207B, 80 two-handed; who can equip it: the members whose
-- class mask ds:0x2C76 + character has a bit of it (cs:a1c4). Range 3 for +3 & 0x50
-- (cs:15a8). Values: +7 to attack (weapon), defence (armour, shield) or magic power,
-- +9 / +0A to the stats named by the nibbles of +8 (labels ds:0x2CE1, cs:a4cf).
-- Tools: the spell +6 (records ds:0x2D50: +0 flags 04 field / 08 battle, +2 effect,
-- +3 targets, +5 power, +6 range, +7 name) and the game's own text: sub-script 0xC00A ..
-- 0xC00C entry 0 with [B14] = the item (cs:a4cf), run dry for its strings.
--
-- Where it is got (decided once, from the data in use): the scripts of every scene and the
-- sub-scripts they call (op 5f, credited to every scene that calls them), every branch:
--   op 48 (item shop goods)             상점 at the scene's place (header word 16)
--   op 4d (weapon shop)                 무기점: its goods are the classes of ds:0x3696,
--                                       the same in every town (shops.lua class_goods)
--   op 34 (sword guild)                 훈장 교환: ds:0x3A7E, 13 items, price / 100 medals
--                                       rounded up (guilds.lua medals_after)
--   op 3c / 37 (give / buy, also inside an expression), in the script of a chest record
--   (chests.lua scan) 보물상자, elsewhere 이벤트
--   op 50 native code that gives one (native.lua: G#66 0xE9A puts 0x67 on Irvin)
-- and the items handed over with a job (DATA12 #9, guilds.lua), the members' equipment and
-- the bag of the new-game state (ds:0x880 + c * 4, ds:0x610, read at start-up).
--
-- What the play has had (.LTX section "ITEM", sidecar.lua): u16 count, count x u8 id. An
-- item is noted when it enters the bag (game.lua items.give) and, for the bag and the
-- equipment of the members in the party, whenever the party is built (a save loaded, a
-- member joins), the book is opened and the play is saved; a save without the section
-- (older or the DOS game's) so notes what it holds when it is loaded.
-- Every play (bookarchive.lua, the start menu's 도감): the same section in BOOKS.LTX, the
-- items any play has had; a save on disk taken in adds its bag and equipment too.
--
-- Screen: the list (16 rows: icon, number, name, kind) on the left, the count above the
-- page of the chosen item on the right. Up / down choose, left / right turn a page of the
-- list, cancel closes.

local ui = require("ui")
local vm = require("vm")
local sidecar = require("sidecar")
local bookarchive = require("bookarchive")
local field_menu = require("field_menu")

local M = {}
local r8, r16 = mem.r8, mem.r16
local LANG = require("lang")
local K, F = LANG.K, LANG.F
local G

local FIRST, LAST = 1, 254
local SPELLS = 0x2d50
local CLASS_MASKS, CHARACTERS = 0x2c76, 13
local WEAPON_GOODS = 0x3696               -- (first item, count) per class of that window
local EXCHANGE, EXCHANGE_N = 0x3a7e, 13   -- sword guild medal exchange
local POWER_LABELS = { weapon = 0x2c9e, guard = 0x2ca6, other = 0x2cbe }
local STAT_LABELS = 0x2ce1
local ONE_HAND, TWO_HANDS = 0x2c8c, 0x2c95
local MONEY = 0x3590 + 4                  -- "%6l\x01  Rose"

-- Native code that gives an item (native.lua): tag:offset -> item.
local NATIVE_GIVES = { ["G#66:e9a"] = 0x67 }

local start = {}                          -- new-game state: { bag = {..}, eq = { [c] = {..} } }

function M.init(game)
  G = game
  start.bag, start.eq = {}, {}
  for i = 0, 31 do
    local id = r8(0x610 + i)
    if id ~= 0 then start.bag[#start.bag + 1] = id end
  end
  for c = 0, CHARACTERS - 1 do
    start.eq[c] = {}
    for s = 0, 3 do start.eq[c][s + 1] = r8(0x880 + 4 * c + s) end
  end
end

-- ---------------------------------------------------------------------------------------
-- What the play has had

local had = {}
local all_had = {}                        -- every play (bookarchive.lua)

function M.got(id)
  if id >= FIRST and id <= LAST then
    had[id] = true
    if not all_had[id] then all_had[id] = true; bookarchive.changed() end
  end
end
function M.has_had(id) return had[id] == true end

-- The bag and the equipment of the members in the party.
function M.sweep()
  for i = 0, 31 do
    local id = r8(0x610 + i)
    if id ~= 0 then M.got(id) end
  end
  for k = 0, 3 do
    local c = r8(0x660 + k)
    if c < CHARACTERS then
      for s = 0, 3 do
        local id = r8(0x880 + 4 * c + s)
        if id ~= 0 then M.got(id) end
      end
    end
  end
end

-- 책·편지·짐 of a delivery job: every job's text has its entry in the book (left / right),
-- filled once the job is done: 3 and not closed by a script while it was not taken.
local all_done_job = {}                   -- every play: job -> true (a play's: from its job states)
local function job_done(read, j, closed)
  local v = read(0x8e0 + (j >> 1) - (j >= 0x80 and 0x320 or 0))
  local st = (j & 1 == 0) and (v & 15) or (v >> 4)
  return st == 3 and not (closed and closed(j))
end

local function encode(t)
  local ids = {}
  for id = FIRST, LAST do if t[id] then ids[#ids + 1] = id end end
  return string.pack("<I2", #ids) .. string.char(table.unpack(ids))
end

local function each_id(data, fn)
  local n, pos = string.unpack("<I2", data)
  for i = 0, n - 1 do fn(data:byte(pos + i)) end
end

local function encode_jobs(t)
  local js = {}
  for j = 0, 255 do if t[j] then js[#js + 1] = j end end
  return string.pack("<I2", #js) .. string.char(table.unpack(js))
end

bookarchive.register("ITJB", {
  save = function() return encode_jobs(all_done_job) end,
  load = function(data)
    all_done_job = {}
    local n, pos = string.unpack("<I2", data)
    for i = 0, n - 1 do all_done_job[data:byte(pos + i)] = true end
  end,
  merge = function(block, secs)
    if secs.ITJB then
      local n, pos = string.unpack("<I2", secs.ITJB)
      for i = 0, n - 1 do all_done_job[secs.ITJB:byte(pos + i)] = true end
    end
    local function b(a) return block:byte(a + 1) end
    for j = 1, 255 do
      if not all_done_job[j] and job_done(b, j) then all_done_job[j] = true; bookarchive.changed() end
    end
  end,
})

sidecar.register("ITEM", {
  save = function()
    M.sweep()
    return encode(had)
  end,
  load = function(data)
    had = {}
    each_id(data, M.got)
  end,
  reset = function() had = {} end,
})

local function got_every(id)
  if id >= FIRST and id <= LAST and not all_had[id] then all_had[id] = true; bookarchive.changed() end
end

bookarchive.register("ITEM", {
  save = function() return encode(all_had) end,
  load = function(data)
    all_had = {}
    each_id(data, function(id) if id >= FIRST and id <= LAST then all_had[id] = true end end)
  end,
  -- a save on disk: its section, its bag and the equipment of the members in its party
  merge = function(block, secs)
    if secs.ITEM then each_id(secs.ITEM, got_every) end
    local function b(a) return block:byte(a + 1) end
    for i = 0, 31 do got_every(b(0x610 + i)) end
    for k = 0, 3 do
      local c = b(0x660 + k)
      if c < CHARACTERS then
        for slot = 0, 3 do got_every(b(0x880 + 4 * c + slot)) end
      end
    end
  end,
})

-- ---------------------------------------------------------------------------------------
-- Records

local function rec(id) return G.items.record(id) end
local function kind_bits(id) return r8(rec(id) + 2) end
local function class_bits(id) return r8(rec(id) + 3) end
local function price(id) return r16(rec(id) + 4) end
local function name(id) return G.item_name(id) end
local function s8(v) return v >= 0x80 and v - 0x100 or v end
local function trim(s) return (s:gsub("^[ %z\1-\31]+", ""):gsub("[ %z\1-\31]+$", "")) end

local function placeholder(id)
  local n = name(id)
  return n == "" or n:match("^ITEM%d+$") ~= nil
end

-- Labels of the classes, as the weapon shop's class window (ds:0x207B) has them; their own
-- texts, as the list has 6 bytes for them and the window's words are longer in some languages.
local CLASS_LABELS = { "소드", "액스", "메이스", "나이프", "윕", "부메랑", "아머", "실드" }
local function class_label(k) return K(CLASS_LABELS[k + 1]) end

-- Kind of an item: group (list order), label for the list, words for the page.
local GROUPS = { "weapon", "armour", "shield", "accessory", "tool", "important" }
local function kind_of(id)
  local k, cls = kind_bits(id), class_bits(id)
  if k & 0x80 ~= 0 then
    local c = cls & 0x7f
    for i = 1, 6 do
      if c & (1 << i) ~= 0 then return 1, i, class_label(i - 1) end
    end
    return 1, 7, K("전용")                  -- class 01 (Irvin's own sword)
  elseif k & 0x40 ~= 0 then return 2, 0, class_label(6)
  elseif k & 0x20 ~= 0 then return 3, 0, class_label(7)
  elseif k & 0x10 ~= 0 then return 4, 0, K("장신구")
  elseif k & 0x02 ~= 0 then return 5, 0, K("도구")
  end
  return 6, 0, K("중요")
end

local GROUP_WORDS = { "무기", "방어구", "방어구", "장신구", "도구", "중요 아이템" }

-- ---------------------------------------------------------------------------------------
-- Where items are got

local sources            -- sources[id] = list of { what, places = { {name, n} ... } } (built once)

local function place_of(s)
  local p = #s > 34 and G.place_name(s:byte(33) | s:byte(34) << 8) or ""
  return p
end

-- Ops found in a script record: list of { what, id } ("shop", "weapon", "guild", "chest",
-- "event"), and the sub-scripts it calls.
local function scan(code, roots, chest_ops, tag)
  local found, subs = {}, {}
  local b = code.b
  local seen = vm.walk(code, roots)
  local function one(a, at)
    local op = b[a]
    if op == 0x3c or op == 0x37 then
      found[#found + 1] = { chest_ops and chest_ops[at] and "chest" or "event", b[a + 1], at }
    elseif op == 0x48 then
      for i = 1, b[a + 1] or 0 do found[#found + 1] = { "shop", b[a + 1 + i] } end
    elseif op == 0x4d then found[#found + 1] = { "weapon" }
    elseif op == 0x34 then found[#found + 1] = { "guild" }
    elseif op == 0x50 then
      local id = NATIVE_GIVES[string.format("%s:%x", tag, b[a + 1] | b[a + 2] << 8)]
      if id then found[#found + 1] = { "event", id, at } end
    elseif op == 0x5f then subs[#subs + 1] = b[a + 1] | b[a + 2] << 8 end
  end
  for a, nxt in pairs(seen) do
    if nxt then
      one(a, a)
      for _, ia in ipairs(vm.inline_ops(code, a)) do one(ia, a) end
    end
  end
  return found, subs
end

local WHAT_ORDER = { "shop", "weapon", "guild", "chest", "event", "job", "start" }

local function analyse()
  if sources then return sources end
  local fixes = require("fixes")
  local chests = require("chests")
  local places = {}           -- places[id][what] = { order = {name..}, n = {name -> count} }
  local function add(id, what, where)
    if not id or id < FIRST or id > LAST then return end
    places[id] = places[id] or {}
    local p = places[id][what]
    if not p then p = { order = {}, n = {} }; places[id][what] = p end
    if not p.n[where] then p.order[#p.order + 1] = where; p.n[where] = 0 end
    p.n[where] = p.n[where] + 1
  end
  local weapon_goods = {}
  for k = 0, 8 do
    local e = r16(WEAPON_GOODS + 2 * k)
    for i = 0, (e >> 8) - 1 do weapon_goods[#weapon_goods + 1] = ((e & 0xff) + i) & 0xff end
  end
  local sub_found, sub_subs = {}, {}
  local function sub(id)
    if sub_found[id] == nil then
      sub_found[id] = false
      local s = res.get(id)
      if s then
        local ok, f, ss = pcall(function()
          return scan(vm.code_from_string(s, id), { 0 }, nil, res.tag(id))
        end)
        if ok then sub_found[id], sub_subs[id] = f, ss end
      end
    end
    return sub_found[id] or {}, sub_subs[id] or {}
  end
  local function credit(list, where, tag, chest_seen)
    for _, f in ipairs(list) do
      local what = f[1]
      if what == "weapon" then
        for _, id in ipairs(weapon_goods) do add(id, "weapon", where) end
      elseif what == "guild" then
        for i = 0, EXCHANGE_N - 1 do add(r8(EXCHANGE + i), "guild", where) end
      elseif what == "chest" then
        -- one chest counted once however many gives its script has
        local key = tag .. ":" .. f[3] .. ":" .. f[2]
        if not chest_seen[key] then chest_seen[key] = true; add(f[2], "chest", where) end
      else
        add(f[2], what, where)
      end
    end
  end
  for _, tag in ipairs(scene.list()) do
    local s = res.get(tag)
    if s and #s > 0x24 then
      local rid = res.id(tag)
      s = fixes.code(tag, s, function() end)
      local where = place_of(s)
      if where == "" then where = tag end
      local ok, err = pcall(function()
        local code = vm.code_from_string(s, rid)
        local chest_ops = {}
        for _, r in ipairs(chests.scan(code).chests) do
          for a, nxt in pairs(vm.walk(code, { r.script })) do
            if nxt then chest_ops[a] = true end
          end
        end
        local found, subs = scan(code, vm.scene_roots(s), chest_ops, tag)
        local chest_seen = {}
        credit(found, where, tag, chest_seen)
        local done, i = {}, 1
        while i <= #subs do                      -- sub-scripts, and those they call
          local id = subs[i]
          if not done[id] then
            done[id] = true
            local f, ss = sub(id)
            credit(f, where, tag, chest_seen)
            for _, x in ipairs(ss) do subs[#subs + 1] = x end
          end
          i = i + 1
        end
      end)
      if not ok and G then G.log("itembook: cannot follow the scripts of " .. tag .. ": " .. tostring(err)) end
    end
  end
  -- items handed over with a job (DATA12 #9)
  local guilds = require("guilds")
  local jobs = res.get("DATA12#9") or ""
  local njobs = #jobs >= 2 and (jobs:byte(1) | jobs:byte(2) << 8) // 8 or 0
  for j = 0, njobs - 1 do
    for _, id in ipairs(guilds.job_items(j)) do add(id, "job", guilds.job_title(j)) end
  end
  -- the new-game state
  for _, id in ipairs(start.bag) do add(id, "start", K("처음 가방")) end
  for c = 0, CHARACTERS - 1 do
    for _, id in ipairs(start.eq[c]) do
      if id ~= 0 then add(id, "start", G.party_name(c)) end
    end
  end
  sources = {}
  for id, t in pairs(places) do
    local list = {}
    for _, what in ipairs(WHAT_ORDER) do
      if t[what] then
        local p = {}
        for _, where in ipairs(t[what].order) do p[#p + 1] = { where, t[what].n[where] } end
        list[#list + 1] = { what = what, places = p }
      end
    end
    sources[id] = list
  end
  return sources
end
M.analyse = analyse

-- ---------------------------------------------------------------------------------------
-- Rows

-- Listed items in list order: by group, weapons by class, then by id.
local function build_rows()
  local src = analyse()
  local t = {}
  for id = FIRST, LAST do
    if had[id] or (not placeholder(id) and src[id]) then
      local g, sub = kind_of(id)
      t[#t + 1] = { id = id, key = g * 0x10000 + sub * 0x100 + id }
    end
  end
  table.sort(t, function(a, b) return a.key < b.key end)
  local rows = {}
  for i, e in ipairs(t) do rows[i] = e.id end
  return rows
end

-- ---------------------------------------------------------------------------------------
-- Text of a page

-- Characters of a CP949 string (a lead byte 0x81.. takes the next byte, ui.lua draw_plain).
local function chars(s)
  local t, i = {}, 1
  while i <= #s do
    local n = s:byte(i) >= 0x81 and i < #s and 2 or 1
    t[#t + 1] = s:sub(i, i + n - 1)
    i = i + n
  end
  return t
end

-- Lines of at most w bytes, broken after a blank where there is one; later lines start
-- with `indent` blanks.
local function wrap(s, w, indent)
  local out, line, last_blank = {}, "", nil
  local pre = string.rep(" ", indent or 0)
  for _, c in ipairs(chars(s)) do
    local ch = c
    if #line + #ch > w then
      if last_blank and last_blank > #pre then
        out[#out + 1] = line:sub(1, last_blank - 1)
        line = pre .. line:sub(last_blank + 1)
      else
        out[#out + 1] = line
        line = pre
      end
      last_blank = nil
      if ch == " " and #line == #pre then ch = "" end
    end
    line = line .. ch
    if ch == " " then last_blank = #line end
  end
  if line ~= "" and line ~= pre then out[#out + 1] = line end
  return out
end

-- The game's text of a tool / important item: the strings sub-script 0xC00A..C prints for
-- it after the name line (its own string carries the item's name, code 06), as the item
-- window shows it: the language's text, or the Korean pack's fix (lang.lua).
local function shown(s, rid, at) return LANG.text(LANG.text_key(rid, at), s) end

-- 01 new line, 02 / 04 next page: lines; other codes left out
local function to_lines(got)
  local lines = {}
  for _, str in ipairs(got) do
    for seg in (str:gsub("[\2\4]+", "\1") .. "\1"):gmatch("([^\1]*)\1") do
      local line = trim(seg:gsub("[%z\3\5-\31]", ""))
      if line ~= "" then lines[#lines + 1] = line end
    end
  end
  return lines
end

local function sub_rid(id) return id >= 0xbd and 0xc00c or id >= 0xb7 and 0xc00b or 0xc00a end

local texts = {}
local PASS = { [0x09] = true, [0x10] = true, [0x11] = true, [0x12] = true, [0x13] = true,
               [0x15] = true, [0x17] = true, [0x31] = true, [0x42] = true }
local function game_text(id)
  local ck = LANG.code() .. id
  if texts[ck] ~= nil then return texts[ck] end
  local rid = sub_rid(id)
  local got = {}
  local sub = G.subscript_peek(rid)
  if sub then
    local b14, b16 = r8(0xb14), r16(0xb16)
    mem.w8(0xb14, id); mem.w16(0xb16, rid)
    vm.first_text(sub, 0, 0x20, function(s, at_rid, at)
      if not s:find("\6", 1, true) then got[#got + 1] = shown(s, at_rid, at) end
      return false
    end, 4000, true, PASS, true)
    mem.w8(0xb14, b14); mem.w16(0xb16, b16)
  end
  texts[ck] = to_lines(got)
  return texts[ck]
end

-- 책·편지·짐 of the delivery jobs: the sub-script goes to the item's case of its switch on [B14],
-- where a switch on the job held picks the text, so a run with no job prints nothing. Every
-- job's text, in the order of the cases: { { job = j, lines = {...} }, ... } (empty for other items).
local job_texts_of = {}
local function job_texts(id)
  local ck = LANG.code() .. id
  if job_texts_of[ck] then return job_texts_of[ck] end
  local out = {}
  job_texts_of[ck] = out
  local rid = sub_rid(id)
  local sub = G.subscript_peek(rid)
  if not sub then return out end
  local function sorted(seen)
    local t = {}
    for a, nxt in pairs(seen) do if nxt then t[#t + 1] = a end end
    table.sort(t)
    return t
  end
  local start
  for _, a in ipairs(sorted(vm.walk(sub, { 0 }))) do
    local cases = vm.switch_cases(sub, a)
    if cases then
      for _, cs in ipairs(cases) do if cs[1] == id then start = cs[2] end end
      break
    end
  end
  local cases = start and vm.switch_cases(sub, start)
  if not cases then return out end
  for _, cs in ipairs(cases) do
    local got = {}
    for _, a in ipairs(sorted(vm.walk(sub, { cs[2] }))) do
      if sub.b[a] == 0x0f then
        local s = vm.str(sub, a + 1)
        if not s:find("\6", 1, true) then got[#got + 1] = shown(s, rid, a) end
      end
    end
    local lines = to_lines(got)
    if #lines > 0 then out[#out + 1] = { job = cs[1], lines = lines } end
  end
  return out
end

local job_pick = {}                  -- item -> its job entry shown (left / right turn it)

-- The job entries of item id: { { lines = {...}, done = true / false }, ... } in the order of
-- the cases (empty for items whose text needs no job).
local function job_entries(id)
  local t = {}
  if #game_text(id) > 0 then return t end
  local every = had == all_had
  local closed = require("questbook").closed
  for _, v in ipairs(job_texts(id)) do
    local j = v.job
    local done = all_done_job[j] or not every and job_done(r8, j, closed) or false
    if done and not all_done_job[j] then all_done_job[j] = true; bookarchive.changed() end
    t[#t + 1] = { lines = v.lines, done = done }
  end
  return t
end

local EFFECTS = { [0] = "회복", [1] = "공격", [2] = "정령 소환", [3] = "해독", [4] = "마비 해제",
                  [5] = "완전 회복", [6] = "부활" }

local WHAT_WORDS = { shop = "상점", weapon = "무기점", guild = "검술 길드 훈장 교환", chest = "보물상자",
                     event = "이벤트", job = "의뢰", start = "처음부터" }

local W = 38                    -- bytes of a page line (INFO_W less the frame and a blank each side)
local HIDDEN = "？？？？"

-- Lines of `head` and the names, at most `max` of them: the names that do not fit are
-- counted (외 n).
local SOURCE_LINES = 2
local function capped(head, names, max)
  for n = #names, 1, -1 do
    local t = head .. table.concat(names, K(", "), 1, n)
    if n < #names then t = F("%s 외 %d", t, #names - n) end
    local lines = wrap(t, W, 2)
    if #lines <= max then return lines end
  end
  return wrap(head .. F("%d", #names), W, 2)
end

local function money_word() return trim(ui.cstr(MONEY):gsub("^.*\1", "")) end

-- Lines of the page: { text with its colour code (cp949), indent in bytes }.
local function info_lines(id)
  local L = {}
  local function add(col, t, ind) L[#L + 1] = { string.char(col) .. t, ind or 0 } end
  local function add_wrapped(col, t, ind)
    for _, l in ipairs(wrap(t, W, ind or 2)) do add(col, l) end
  end
  if not had[id] then
    add(0x15, K(HIDDEN))
    add(0x13, K("아직 손에 넣지 않은 아이템"))
    return L
  end
  local g, _, label = kind_of(id)
  local k, cls = kind_bits(id), class_bits(id)
  local r = rec(id)
  local kind = K(GROUP_WORDS[g]) .. (g <= 3 and K(" · ") .. label or "")
  add(0x15, name(id) .. "  " .. string.char(0x16) .. kind, 3)
  -- price: sold (bit 08) for half
  local money = money_word()
  local t = {}
  local sold = false
  for _, x in ipairs(analyse()[id] or {}) do
    if x.what == "shop" or x.what == "weapon" then sold = true end
  end
  if k & 0x08 ~= 0 or sold then
    t[#t + 1] = F("값 %d %s", price(id), money)
  end
  if k & 0x08 ~= 0 then
    t[#t + 1] = F("팔 때 %d %s", price(id) >> 1, money)
  else
    t[#t + 1] = K("팔 수 없음")
  end
  add(0x17, table.concat(t, "  "))
  if g <= 4 then
    -- values
    local v = {}
    local power = s8(r8(r + 7))
    if power ~= 0 then
      local lab = g == 1 and POWER_LABELS.weapon or (g == 2 or g == 3) and POWER_LABELS.guard
                  or POWER_LABELS.other
      v[#v + 1] = trim(ui.cstr(lab)) .. string.format(" %+d", power)
    end
    local function bonus(nib, b)
      b = s8(b)
      if b ~= 0 then v[#v + 1] = trim(ui.cstr(r16(STAT_LABELS + 2 * nib))) .. string.format(" %+d", b) end
    end
    bonus(r8(r + 8) >> 4, r8(r + 9))
    bonus(r8(r + 8) & 15, r8(r + 0xa))
    if g == 1 then
      v[#v + 1] = trim(ui.cstr(cls & 0x80 ~= 0 and TWO_HANDS or ONE_HAND))
      if cls & 0x50 ~= 0 then v[#v + 1] = K("사거리 3") end
    end
    if #v > 0 then add_wrapped(0x17, table.concat(v, "  ")) end
    -- Who can equip it (cs:a1c4, class masks ds:0x2C76) follows the weapon class alone, and
    -- armour, shields and accessories fit everyone; only a class that one member alone
    -- carries (에류시온, class 01: 어빈) is named.
    local who = {}
    for c = 0, CHARACTERS - 1 do
      if r8(CLASS_MASKS + c) & cls ~= 0 then who[#who + 1] = c end
    end
    if #who == 1 then add(0x18, F("%s 전용", G.party_name(who[1]))) end
  else
    -- use (field_menu.lua item_actions[1], battle.lua item_command)
    local sp = r8(r + 6)
    if sp ~= 0 then
      local e = SPELLS + 9 * sp
      local flags = r16(e)
      local where = {}
      if flags & 0x04 ~= 0 then where[#where + 1] = K("필드") end
      if flags & 0x08 ~= 0 then where[#where + 1] = K("전투") end
      local u = #where > 0 and F("사용: %s", table.concat(where, K("·"))) or K("사용할 수 없음")
      if #where > 0 and k & 0x02 ~= 0 then u = F("%s  쓰면 없어짐", u) end
      add(0x18, u)
      local ef = r8(e + 2)
      local p = {}
      if EFFECTS[ef] then p[#p + 1] = K(EFFECTS[ef]) end
      if (ef == 0 or ef == 1) and r8(e + 5) > 0 then p[#p + 1] = F("위력 %d", r8(e + 5)) end
      if r8(e + 6) > 0 then p[#p + 1] = F("사거리 %d", r8(e + 6)) end
      if r8(e + 3) > 1 then p[#p + 1] = F("대상 %d", r8(e + 3)) end
      if #p > 0 then add(0x18, F("효과: %s", table.concat(p, "  "))) end
    end
    local jobs = job_entries(id)
    if #jobs > 0 then
      local done = 0
      for _, e in ipairs(jobs) do if e.done then done = done + 1 end end
      local k = math.min(job_pick[id] or 1, #jobs)
      add(0x13, F("의뢰별 설명 %d/%d  완수 %d  ←→", k, #jobs, done))
      if jobs[k].done then
        for _, l in ipairs(jobs[k].lines) do add_wrapped(0x16, l, 0) end
      else
        add(0x15, K(HIDDEN))
        add(0x13, K("아직 완수하지 않은 의뢰"))
      end
    else
      for _, l in ipairs(game_text(id)) do add_wrapped(0x16, l, 0) end
    end
  end
  -- where it is got
  local src = analyse()[id]
  if not src or #src == 0 then
    add(0x13, K("얻는 곳: 확인되지 않음"))
  else
    for _, s in ipairs(src) do
      local names = {}
      for _, p in ipairs(s.places) do
        names[#names + 1] = p[2] > 1 and s.what == "chest" and F("%s %d곳", p[1], p[2]) or p[1]
      end
      local head = K(WHAT_WORDS[s.what])
      if s.what == "guild" then
        head = F("%s (훈장 %d개)", head, (price(id) + 99) // 100)
      elseif s.what == "weapon" then
        head = F("%s: 모든 무기점 (%d곳)", head, #names)
        names = nil
      end
      if names then
        for _, l in ipairs(capped(head .. K(": "), names, SOURCE_LINES)) do add(0x17, l) end
      else
        add(0x17, head)
      end
    end
  end
  return L
end
M.info_lines = info_lines

-- ---------------------------------------------------------------------------------------
-- Dump (--itembook-dump OUT.tsv): every item listed with its kind and where it is got,
-- UTF-8 with a BOM.

function M.dump(path)
  local src = analyse()
  local U = engine.utf8
  local out = { "\xEF\xBB\xBF" .. table.concat({ "번호", "이름", "종류", "값", "얻는 곳" }, "\t") }
  for _, id in ipairs(build_rows()) do
    local g, _, label = kind_of(id)
    local w = {}
    for _, s in ipairs(src[id] or {}) do
      local names = {}
      for _, p in ipairs(s.places) do names[#names + 1] = U(p[1]) .. (p[2] > 1 and " x" .. p[2] or "") end
      w[#w + 1] = WHAT_WORDS[s.what] .. ": " .. table.concat(names, ", ")
    end
    out[#out + 1] = table.concat({ string.format("0x%02X", id), U(name(id)),
      GROUP_WORDS[g] .. " " .. U(label), price(id), table.concat(w, " / ") }, "\t")
  end
  engine.write_file(path, table.concat(out, "\r\n") .. "\r\n")
end

-- ---------------------------------------------------------------------------------------
-- Screen

local LIST = 0xfa00                -- list menu descriptor in ds (put back after)
local LIST_DRAW, LIST_KEYS, LIST_MOVED = 0xffe0, 0xffe2, 0xffe4   -- ui.code ids (no code of the original there)
local LIST_OFF, LIST_W, LIST_ROWS = 4 * 80 + 1, 33, 16
local HEAD_OFF, HEAD_W = 4 * 80 + 35, 42
local INFO_OFF, INFO_W, INFO_LINES = 60 * 80 + 35, 42, 15
local ICON_W = 3                   -- bytes left for the icon before a row's text
local NAME_W = 17                  -- bytes of a name in the list before the label

local view                         -- { rows = { id... } }

local function pad(s, w) return s .. string.rep(" ", math.max(1, w - #s)) end

local function counts()
  local n, got = #view.rows, 0
  for _, id in ipairs(view.rows) do if had[id] then got = got + 1 end end
  return n, got
end

local function row_text(i, id)
  local num = string.format("%3d ", i)
  local _, _, label = kind_of(id)
  if not had[id] then
    return string.char(0x14) .. num .. pad(K(HIDDEN), NAME_W) .. label
  end
  return string.char(0x17) .. num .. pad(name(id), NAME_W) .. string.char(0x16) .. label
end

ui.code[LIST_DRAW] = function(desc, di)
  local first = r8(desc + 0x10)
  for i = 1, r8(desc + 3) do
    local id = view.rows[first + i]
    if id then
      local off = di + (i - 1) * 0x640
      if had[id] then ui.tile(field_menu.item_icon(id), off) end
      ui.print_string(off + ICON_W, row_text(first + i, id))
    end
  end
end

local function draw_head()
  local n, got = counts()
  local s = string.char(0x15) .. K("아이템 도감") .. "  " .. string.char(0x17)
    .. F("손에 넣은 아이템 %d/%d", got, n)
  ui.frame(HEAD_OFF, HEAD_W, 1 * 5 + 2)
  ui.print_string(HEAD_OFF + 0x5a2, s)
end

local function draw_info(id)
  ui.frame(INFO_OFF, INFO_W, INFO_LINES * 5 + 2)
  if not id then return end
  local lines = info_lines(id)
  if #lines > INFO_LINES then lines[INFO_LINES] = { string.char(0x13) .. K("……"), 0 } end
  local off = INFO_OFF + 0x5a2
  for i = 1, math.min(#lines, INFO_LINES) do
    -- '%' starts an argument in the game's strings (ui.print): the full-width sign
    local text = lines[i][1]:gsub("%%", K("％"))
    ui.print_string(off + (i - 1) * 0x640 + lines[i][2], text)
  end
  if had[id] then ui.tile(field_menu.item_icon(id), off) end
end

-- 책·편지·짐 (had): left / right turn its job entries instead of the list's pages.
local function job_item(id) return id and had[id] and #job_entries(id) > 1 end

ui.code[LIST_MOVED] = function(desc)
  local id = view.rows[r8(desc + 0x10) + r8(desc + 0x11) + 1]
  mem.w8(desc + 5, job_item(id) and 0x43 or 0x4f)
  draw_info(id)
end

ui.code[LIST_KEYS] = function(desc, al)
  if al & 0x0c ~= 0 then
    local id = view.rows[r8(desc + 0x10) + r8(desc + 0x11) + 1]
    if job_item(id) then
      local n = #job_entries(id)
      local k = math.min(job_pick[id] or 1, n) + (al & 4 ~= 0 and -1 or 1)
      job_pick[id] = (k - 1) % n + 1
      require("sound").effect(2)
      draw_info(id)
    end
  end
  return false, 0
end

local function setup_list()
  local n = math.max(#view.rows, 1)
  local rows = math.min(n, LIST_ROWS)
  -- keys: up / down / left / right (pages) / cancel (0x4F); on 책·편지·짐 left / right go to
  -- LIST_KEYS (LIST_MOVED sets the mask 0x43)
  local head = string.pack("<I2BBBBI2I2I2I2I2BBB", LIST_OFF, LIST_W, rows,
    n - rows, 0x4f, LIST_DRAW, LIST_KEYS, LIST_MOVED, 0, 0, 0, 0, 0)
  mem.write(LIST, head .. "\0")
end

-- Shows the book (modal, as a field menu screen); returns when it is closed. every: the
-- book of every play (the start menu, where ds:0 holds no play to sweep).
local function show(every)
  analyse()
  local own = had
  if every then had = all_had else M.sweep() end
  local saved = mem.read(LIST, 0x20)
  view = { rows = build_rows() }
  job_pick = {}
  local old = ui.swap_list({})
  setup_list()
  draw_head()
  require("uistyle").wide(ui.run, LIST)    -- 신4 화면 틀: the windows reach column 1
  ui.clear()
  ui.swap_list(old)
  ui.wait_release()
  mem.write(LIST, saved)
  view = nil
  had = own
end

function M.open() show(false) end
function M.open_every() show(true) end

return M
