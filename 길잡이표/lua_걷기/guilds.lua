-- Sword guild (op 34, cs:d8bf), magic guild (op 35, cs:daeb), information broker (op 38,
-- cs:cbdd), job agency board (op 62, cs:b4c9), party member choice (op 57, cs:ce7b).

local ui = require("ui")
local field_menu = require("field_menu")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G, menus

function M.init(game, m) G, menus = game, m end

local function unit_addr(slot) return 0xb66 + 0x4a * slot end
local function s8(v) return v >= 0x80 and v - 0x100 or v end

local say, say_wait, speaker = field_menu.say, field_menu.say_wait, field_menu.speaker

-- Copy of the picture (the original saves a VRAM rectangle, cs:9d99, and puts it back,
-- cs:9dfb).
local function snapshot()
  local l = ui.swap_list({})
  local copy = { table.unpack(l) }
  ui.swap_list(l)
  return copy
end
local function restore(copy) ui.swap_list({ table.unpack(copy) }) end

-- Yes / no (cs:d0f2 / d0f4): descriptor ds:0x1FA8 placed at `off`, cursor starts at
-- `cursor`; cancel counts as no. Returns true for yes.
local function yes_no(off, cursor)
  local saved_off = r16(0x1fa8)
  w16(0x1fa8, off)
  w8(0x1fb9, cursor or 0)
  local row, cancelled = ui.run(0x1fa8)
  w16(0x1fa8, saved_off)
  if cancelled then return false end
  return row & 1 == 0
end

-- ---------------------------------------------------------------------------------------
-- Status window (cs:e028 / e0c7): name and the eight effective stats.

-- cs:e0c7: stats + equipment power and stat bonuses + modifiers, negative = 0; units that
-- are not party members attack x2.
local function effective(u)
  local v = {}
  for i = 0, 7 do v[i] = r8(u + 0xa + i) end
  if r8(u + 0x28) == 1 then
    local e = 0x880 + r8(u + 0x29) * 4
    local target = { [0] = 0, 1, 1, 4 }
    for slot = 0, 3 do
      local id = r8(e + slot)
      if id ~= 0 then
        local rec = G.items.record(id)
        local k = target[slot]
        v[k] = v[k] + r8(rec + 7)
        local n = r8(rec + 8)
        local a, b = n >> 4, n & 15
        if v[a] then v[a] = v[a] + s8(r8(rec + 9)) end
        if v[b] then v[b] = v[b] + s8(r8(rec + 0xa)) end
      end
    end
  end
  for i = 0, 7 do
    local m = r16(u + 0x2a + 2 * i)
    if m >= 0x8000 then m = m - 0x10000 end
    v[i] = (v[i] + m) & 0xffff
    if v[i] >= 0x8000 then v[i] = 0 end
  end
  if r8(u + 0x28) ~= 1 then v[0] = (v[0] * 2) & 0xffff end
  return v
end

-- cs:e028: window ds:0x21A4 at `off`, 13 bytes wide.
local function stats_window(off, u)
  w8(0x21a6, 0x0d)
  w16(0x21a4, off)
  w16(0x2211, r16(0x2614 + 2 * r8(u + 0x29)))
  local v = effective(u)
  for i = 0, 7 do w16(0x2213 + 2 * i, v[i]) end
  ui.draw_info(0x21a4)
  w8(0x21a6, 0x12)
end

-- cs:db61: one stat of the unit raised by a guild promotion. The stats are shown without
-- equipment; the player picks one of the seven (movement is not offered), sees the new
-- value and confirms. The rise = growth byte ds:0x227D + c*9 + stat, / 8; it is also added
-- to the per-character growth base ds:0x9CB + c*9 + stat.
local function stat_bonus(u)
  local saved_equipment = mem.read(0x880, 0x34)
  for a = 0x880, 0x8b3 do w8(a, 0) end
  local c = r8(u + 0x29)
  w8(0xb15, c)
  say(0x3b5c)
  while true do
    w8(0x2203, 0x1a)
    stats_window(0x78b, u)
    w8(0x2203, 0x17)
    local row = ui.loop(0x2130)
    local val = r8(u + 0xa + row)
    local inc = r8(0x227d + c * 9 + row) >> 3
    w16(0x2149, math.min(val + inc, 255))
    local at = 0x1375 + row * 0x640
    local x, y = ui.xy(at)
    ui.clear_cell(x, y, 24, 16)
    ui.print(at, 0x2143)
    say(0x3b7e)
    local before = snapshot()
    local yes = yes_no(0x373c, 0)
    restore(before)
    if yes then
      local g = 0x9cb + c * 9 + row
      w8(g, r8(g) + inc)
      w8(u + 0xa + row, math.min(val + inc, 255))
      break
    end
  end
  ui.clear()
  mem.write(0x880, saved_equipment)
end

-- ---------------------------------------------------------------------------------------
-- Sword guild (cs:d8bf). Rank ds:0x8C0 + c*2 (title table ds:0x3C52, max 10): one rank up
-- per visit when (min(sword level, 30) + 2) / 3 is above it, with a stat rise and a medal
-- (word ds:0x658). Medals buy the items of the list ds:0x3A7E at (price + 99) / 100.

local EXCHANGE = 0x3a7e
local list_count, list_check, list_addr = 0, false, 0

-- cs:dac6: medals left after paying for item `id` (negative = not enough)
local function medals_after(id)
  local cost = (r16(G.items.record(id) + 4) + 99) // 100
  return r16(0x658) - cost, cost
end

-- cs:da2b
ui.code[0xda2b] = function(desc, di)
  local n = list_count - r8(desc + 0x10)
  if n <= 0 then return end
  n = math.min(n, r8(desc + 3))
  local p = list_addr + r8(desc + 0x10)
  for _ = 1, n do
    local id = r8(p)
    w16(0x2127, id)
    local _, cost = medals_after(id)
    w16(0x212d, cost)
    w8(0x211a, 0x17)
    if list_check and medals_after(id) < 0 then w8(0x211a, 0x12) end
    di = ui.print(di, 0x2113)
    p = p + 1
  end
end

-- cs:da85
ui.code[0xda85] = function(desc, al)
  local i = r8(desc + 0x10) + r8(desc + 0x11)
  if list_count - i <= 0 then return true end
  if list_check and medals_after(r8(list_addr + i)) < 0 then return true end
  return false, al
end

local list_saved   -- picture under the list (ds:0x212F set while saved)

-- cs:d9cd: list menu ds:0x2100. Returns the index or nil (picture restored).
local function exchange_list(count, check, off, addr)
  list_count, list_check, list_addr = count, check, addr
  w16(0x2100, off)
  if not list_saved then list_saved = snapshot() end
  w8(0x2104, math.max(count - 8, 0))
  local row, cancelled = ui.run(0x2100)
  if cancelled then
    restore(list_saved)
    list_saved = nil
    return nil
  end
  return row
end

function M.sword_guild()
  menus.ensure_units()
  speaker(0x3946)
  for slot = 0, 3 do
    local u = unit_addr(slot)
    if r8(u + 0x28) ~= 0 then
      local c = r8(u + 0x29)
      w8(0xb15, c)
      local rank = r8(0x8c0 + 2 * c)
      if rank > 9 then
        w8(0x881a, rank)
        say(0x39cd)
      else
        local lv = math.min(r8(u), 30)
        if (lv + 2) // 3 == rank then
          say(0x3997)
        else
          rank = rank + 1
          w8(0x8c0 + 2 * c, rank)
          w8(0x881a, rank)
          say(0x3951)
          stat_bonus(u)
          w16(0x658, r16(0x658) + 1)
          speaker(0x3946)
        end
      end
    end
  end
  list_saved = nil
  while true do
    local medals = r16(0x658)
    if medals == 0 then break end
    w16(0xb1c, medals)
    say(0x39f1)
    local i = exchange_list(13, true, 0x78b, EXCHANGE)
    if not i then break end
    local id = r8(EXCHANGE + i)
    if not G.items.room_for(id) then
      say(0x3a34)
      speaker(0x3946)
    else
      say(0x3a70)
      local before = snapshot()
      local yes = yes_no(0x398b, 0)
      restore(before)
      if yes then
        local left = medals_after(id)
        if left >= 0 then
          w16(0x658, left)
          G.items.give(id)
        end
      end
    end
  end
  list_saved = nil
  say_wait(0x3a51)
  ui.clear()
  G.party.sync()
end

-- ---------------------------------------------------------------------------------------
-- Magic guild (cs:daeb). Learned count ds:0x8C1 + c*2 (0 = no magic): one more per visit
-- while ceil(magic level / interval) (ds:0x3E28 per school) is above it, up to the
-- school's spell count (ds:0x3E2E); each brings a stat rise.

-- cs:e241: school of the unit's first spell (bases ds:0x3E34)
local function school_of(u)
  local sp = r8(u + 0x12)
  local bx = 0
  repeat bx = bx + 1 until sp < r8(0x3e34 + bx)
  return bx - 1
end

function M.magic_guild()
  menus.ensure_units()
  speaker(0x3a8b)
  for slot = 0, 3 do
    local u = unit_addr(slot)
    if r8(u + 0x28) ~= 0 then
      local c = r8(u + 0x29)
      w8(0xb15, c)
      local school = school_of(u)
      local count = r8(u + 0x28) == 1 and r8(0x8c1 + 2 * c) or 1
      local max = r8(0x3e2e + school)
      if count >= max then
        w8(0x881a, count); w8(0x881b, school)
        say(0x3b1b)
      elseif count ~= 0 then
        local step = r8(0x3e28 + school)
        local can = (r8(u + 1) + step - 1) // step
        if can > max then can = max end
        if can > count then
          count = count + 1
          w8(0x8c1 + 2 * c, count)
          w8(0x881a, count); w8(0x881b, school)
          say(0x3a96)
          stat_bonus(u)
          speaker(0x3a8b)
        else
          say(0x3ae3)
        end
      end
    end
  end
  say_wait(0x3b44)
  ui.clear()
  G.party.sync()
end

-- ---------------------------------------------------------------------------------------
-- Information broker (cs:cbdd): companions 2..9 (menu ds:0x291E, cs:5a5a); tells where the
-- chosen one is ([668+c], or the current place when in the party: scene header w16) and
-- his sword / magic levels from the character record.

function M.info_broker()
  menus.ensure_units()
  G.party.sync()
  while true do
    say(0x3459)
    local row, cancelled = ui.run(0x291e)
    if cancelled then break end
    local c = row + 2
    w8(0xb15, c)
    local place = r8(0x668 + c)
    if place == 0xff then place = G.header(16) end
    w8(0xb13, place)
    w16(0xb1c, r8(0x6a0 + c * 0x18))
    G.text.reset()
    say(0x1f6c)
    local mlv = r8(0x6a1 + c * 0x18)
    if mlv ~= 0 then
      w16(0xb1c, mlv)
      say(0x1f88)
    end
    G.text.wait_key()
    speaker(0x3452)
  end
  ui.clear()
end

-- ---------------------------------------------------------------------------------------
-- Job agency board (cs:b4c9). Board list: count word ds:0x1EE4, job ids ds:0x1ED4 + i
-- (ops 60 / 61). Current job ds:0x8DF; job states nibbles ds:0x8E0 (1 posted, 2 taken,
-- 3 done, 5 given up). Job records DATA12 #9, 8 bytes per job: title, items given with the
-- job (start, end), description (two strings), reward. Items handed back when a job ends
-- are remembered as a bit mask in ds:0x920 + job.
--
-- The board is called twice by the scripts: the first call shows the list and returns the
-- chosen job (kept in ds:0x1EE7); the script talks about it and calls again, which asks
-- for the decision.

local jobs
local function job_rec(j)
  jobs = jobs or res.get("DATA12#9") or ""
  local o = j * 8 + 1
  local function w(k) return jobs:byte(o + k) | jobs:byte(o + k + 1) << 8 end
  return { title = w(0), items = w(2), items_end = w(4), reward = w(6) }
end
-- The string of job j at offset off of the records, part "t" (title), "a" / "b" (the two
-- strings of its description) as shown; the offset after its NUL.
local function job_str(off, j, part)
  local e = jobs:find("\0", off + 1, true)
  return require("lang").job(j, part, jobs:sub(off + 1, (e or #jobs + 1) - 1)), (e or #jobs) + 1
end
local function job_items(j)
  local r = job_rec(j)
  local t = {}
  for o = r.items, r.items_end - 1 do t[#t + 1] = jobs:byte(o + 1) end
  return t
end

local function job_state(j) return G.vm.job_get(j) end
local function job_set(j, s) G.vm.job_set(j, s) end

local function board_count() return r16(0x1ee4) end
local function board_id(i) return r8(0x1ed4 + i) end

-- cs:b575: the job's items taken back; bit (n-1-i) set for each item i that was there.
local function take_back(j)
  local items = job_items(j)
  local mask = 0
  for _, id in ipairs(items) do
    mask = ((mask << 1) | (G.items.take(id) and 1 or 0)) & 0xff
  end
  w8(0x920 + j, mask)
end

-- cs:b72e: items of the mask given (last item = bit 0); on a full inventory the ones given
-- are taken again. Returns false then.
local function hand_over(j, mask)
  local items = job_items(j)
  local n = #items
  local given = {}
  for k = 0, 7 do
    if mask >> k == 0 then break end
    local i = n - k
    if mask & (1 << k) ~= 0 and items[i] then
      if not G.items.give(items[i]) then
        for _, id in ipairs(given) do G.items.take(id) end
        return false
      end
      given[#given + 1] = items[i]
    end
  end
  return true
end

-- cs:b7c1: job details window at `off`: frame 0x22 bytes x 31 rows, description (colour
-- 8, then 7) and the reward ("%5D ROSE", ds:0x1EE9).
-- job_text: the strings and the reward of that window, at the same places from `off`;
-- first = another text for the first string (the job window's, corner.lua).
local function job_text(j, off, first)
  local r = job_rec(j)
  local a, nxt = job_str(r.items_end, j, "a")
  local b = job_str(nxt - 1, j, "b")
  w16(0x1ef2, r.reward)
  ui.colour = 8
  ui.print_string(off + 0x642, first or a)
  ui.colour = 7
  ui.print_string(off + 0x642 + 0xa00, b)
  ui.colour = 7
  ui.print(off + 0x642 + 0xa00 + 0x12d6, 0x1ee9)
end

local function job_details(j, off)
  ui.frame(off, 0x22, 0x1f)
  job_text(j, off)
end

M.job_rec, M.job_str, M.job_text, M.job_details = job_rec, job_str, job_text, job_details
function M.job_title(j) return (job_str(job_rec(j).title, j, "t")) end
M.job_items = job_items

-- cs:b770: titles of the board list
ui.code[0xb770] = function(desc, di)
  local bx = r8(desc + 0x10)
  for _ = 1, r8(desc + 3) do
    if bx >= board_count() then break end
    local id = board_id(bx)
    local title = job_str(job_rec(id).title, id, "t")
    mem.write(0x88a6, title .. "\0")
    di = ui.print(di, 0x1ecc)
    bx = bx + 1
  end
end

-- cs:b7b0: details of the job under the cursor
ui.code[0xb7b0] = function(desc)
  job_details(board_id(r8(desc + 0x10) + r8(desc + 0x11)), 0x7a1)
end

-- cs:b627: windows gone, closing message with key wait.
local function board_end(msg)
  ui.clear()
  say_wait(msg)
  w16(0x1ee7, 0)
  return 0
end

-- cs:b5de: list of posted jobs. Returns the chosen job (kept in ds:0x1EE7) or 0.
local function board_list()
  say(0x30b9)
  local n = board_count()
  w8(0x1e94 + 3, math.min(n, 8))
  w8(0x1e94 + 4, math.max(n - 8, 0))
  local row, cancelled = ui.run(0x1e94)
  if cancelled then return board_end(0x32bf) end
  local j = board_id(row)
  w16(0x1ee7, j)
  w8(0xb14, 0)
  say(0x30b7)
  return j
end

function M.job_board()
  if r16(0x1ee7) ~= 0 then
    -- cs:b655: second call, the decision
    G.text.wait_key()
    say(0x30dc)
    local before = snapshot()
    local yes = yes_no(0x373c, 1)
    restore(before)
    if not yes then return board_list() end
    local j = r8(0x1ee7)
    w8(0x8df, j)
    if job_state(j) == 5 then
      job_set(j, 2)
      local mask = r8(0x920 + j)
      if mask == 0 then return board_end(0x3140) end
      say(0x3140)
      G.text.wait_key()
      if hand_over(j, mask) then return board_end(0x3165) end
      job_set(j, 5)
      w8(0x8df, 0)
      say(0x3165)
      G.text.wait_key()
      return board_end(0x31a9)
    end
    local count = r8(0xb14)
    if count == 0 then
      job_set(j, 2)
      return board_end(0x30f1)
    end
    say(0x3118)
    local mask = ((0xff00 << (count & 15)) | (0xff00 >> (16 - (count & 15)))) & 0xff
    if hand_over(j, mask) then return board_end(0x3283) end
    w8(0x8df, 0)
    w16(0xb1c, count)
    return board_end(0x31eb)
  end

  speaker(0x30ac)
  if r8(0x8df) == 0 and board_count() == 0 then return board_end(0x330a) end
  local j = r8(0x8df)
  if j == 0 then return board_list() end
  if job_state(j) == 3 then
    -- cs:b5a8: done: items back, reward paid
    take_back(j)
    G.items.earn(job_rec(j).reward)
    if G.questbook then G.questbook.note(j, 1) end      -- done (questbook.lua)
    w8(0x8df, 0)
    ui.clear()
    say_wait(0x32da)
    w16(0x1ee7, 0)
    return 0
  end
  say(0x3243)
  job_details(j, 0x796)
  G.text.wait_key()
  say(0x3267)
  w8(0x1ea7 + 0x11, 0)
  local row = ui.run(0x1ea7)
  if row ~= 1 then return board_end(0x3283) end
  job_set(j, 5)
  take_back(j)
  w8(0x8df, 0)
  return board_end(0x3290)
end

-- ---------------------------------------------------------------------------------------
-- op 57 (cs:ce7b): party member picker at 0x78B; the character, 0x80 when cancelled.

function M.pick_member()
  local slot = field_menu.pick_member(0x78b, 0, false)
  ui.clear()
  if not slot then return 0x80 end
  return r8(0x660 + slot)
end

return M
