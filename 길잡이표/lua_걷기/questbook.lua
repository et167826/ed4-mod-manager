-- Job book (remaster): every job of the job agencies (알선소) by the part of the story it
-- is posted in, 전장 / 중장 / 종장, with what became of it in this play and the jobs it
-- depends on. Opened from the field menu (도감 -> 의뢰 도감) or with J on the field.
--
-- Everything is read from the scripts and the job records of the data in use (mods too):
--
-- Agencies. The list of a board is built by the agency keeper's talk script: op 60
-- (clear the list), then op 61 for each job posted, under if_not blocks (op 01), then the
-- board (op 62 inside an expression). Scripts of all scenes and the sub-scripts they call
-- (op 5f) are followed from their roots; every op 60 found that reaches an op 62 starts
-- one agency. Its place is the scene's header word 16 (name from DATA12 #8).
--
-- Conditions. From op 60 the script is followed through its jumps up to the board (mods
-- move parts of the list elsewhere in the record and jump there and back). The terms known
-- at an op are those that hold on every way to it: an if_not (op 01) adds the terms of its
-- expression on the way that goes on and the one term turned round on the way that jumps
-- (an expression a && b && ... gives one term per operand; turned round, several give
-- none). Terms:
--   flag f / !flag f          f = 0x53, 0x54: the part of the story (below), others story
--   job_get(x) == 3           x is done (or closed): x is a job this one follows (선행)
--   [0x8DF] != x              x is not the job taken now
--   !flag f, f in JOB_FLAGS    a story flag set by doing another job: posted only while
--                             that job has not been done (shown as such, not as a story
--                             condition)
-- The part of the story is decided by flags 0x54 and 0x53 as in every agency script:
-- 전장 = !0x53 && !0x54, 중장 = !0x53 && 0x54, 종장 = 0x53 (0x54 stays set). A job's
-- parts are those for which the terms on 0x53 / 0x54 at an op 61 of it hold.
-- Closing: op 6a x = 3 under [0x8DF] != x, and an op 61 y under the same terms: the board
-- sets the old job x to 3 (no longer posted, as if done) when it posts y in its place.
-- Other branch (다른 갈래): the flag of a JOB_FLAGS term of it is set, so this play took the
-- way without it; not counted in the part's jobs.
-- Given (GIVEN): a job no board posts, a script gives it in the course of another one; it is
-- listed after that job, its title hidden till that job is over.
-- Missed (놓침): not done, not taken, and no part of the story left in which a board posts
-- it; or closed; or it follows a job that cannot reach 3 any more (not taken, its parts
-- passed and no board left that closes it).
--
-- States (ds:0x8E0 nibbles, vm.job_get; job taken ds:0x8DF; guilds.lua): 0 never posted,
-- 1 posted, 2 taken, 3 done / closed, 5 given up. A 3 does not tell a job done from one
-- closed, so the engine notes which it was when it happens (sidecar section "JOBS"):
-- done = the reward paid at the board (guilds.lua), closed = set to 3 by a script while
-- it is not the job taken (vm.lua op 6a). With no note (a save of the DOS game) a 3 is
-- done unless a job a board posts in its place has been posted; then it is shown as ended
-- (끝남: done or closed).
-- Posted now: the agency's list script is run dry (vm.dry_board) in the present state.
--
-- Screen: the list (16 rows, the jobs of one part under their agencies' places) on the
-- left, the part and its counts above the details on the right. Up / down choose a job,
-- left / right change the part, cancel closes. Titles of jobs of a later part not posted
-- yet are hidden.
--
-- Every play (bookarchive.lua, the start menu's 도감): the jobs any play has seen on a
-- board (op 61 outside dry runs) or had in another state than 0, with what they ask (the
-- board's description, reward) and their conditions (jobs before and after, jobs that keep
-- it off the board); no state or branch, those belong to one play. BOOKS.LTX section "JOBS":
-- u16 count, count x u8 job.

local ui = require("ui")
local vm = require("vm")
local sidecar = require("sidecar")
local bookarchive = require("bookarchive")
local guilds = require("guilds")

local M = {}
local r8, w8 = mem.r8, mem.w8
local K, F = require("lang").K, require("lang").F
local G

function M.init(game) G = game end

local CHAPTERS = { "전장", "중장", "종장" }

-- Story flags set by doing a job: flag -> job. 0xBB: beating the thieves' leader in J#53
-- (0C18, after the battle of 0C06), the hideout of 고문서 되찾기 (job 8); the boards of
-- 세타 (부적 배달, job 99) and 발크드 (모험자구출, job 115) post their jobs only while it is
-- clear.
local JOB_FLAGS = { [0xbb] = 8 }

-- Story flags set by doing a job: flag -> job. A board that posts only while the flag is
-- set follows that job (선행). Set when the job is done: 0xBC 고문서 되찾기 (8), 0xBD
-- 기술자체포 (52), 0xBE 광산조사 (62), 0xBF 상품 되찾기 (72), 0xC0 상품 반환 (36), 0x856
-- 진주 왕관 찾기 (92), 0xA36 황금조각상 찾기 (97), 0xE57 아이드의 의뢰 (143, A#27 at
-- 1C3C). Set on the way of the job: 0xC2 세이지 got in 약초찾기 (75), 0xC3 the report got
-- in 보고서 수취 (39), 0x67 the thieves beaten in 릭 소년 찾기 (11), 0xC4 those of
-- 도적단 괴멸 (82).
local DONE_FLAGS = { [0xbc] = 8, [0xbd] = 52, [0xbe] = 62, [0xbf] = 72, [0xc0] = 36,
                     [0x856] = 92, [0xa36] = 97, [0xe57] = 143,
                     [0xc2] = 75, [0xc3] = 39, [0x67] = 11, [0xc4] = 82 }

-- Other story terms of a board, in words: "flag:set" -> { text, job named in it (%s), own =
-- the words when the job is this one, merge = one line for several flags (their jobs
-- joined) }.
local STORY = {
  ["56:false"] = { "현자의 관에서 디너켄을 만나기 전에만 수행 가능" },        -- A#35
  ["40:false"] = { "뮤즈를 동료로 맞기 전에만 수행 가능" },                   -- first hiring
  ["7d:true"] = { "스코티아굴에서 정령 스코티아를 만난 뒤에 게시" },          -- E#47
  ["456:true"] = { "뮤즈와 함께 필딘 성에 들어간 뒤에 게시" },                -- secret passage
  -- 보석 채굴 (6): the boards of 중장 / 종장 set it back to posted (job_set 1) while the
  -- gem of that part (0x42C ruby, 0x42D amethyst) is not mined yet: once in each part.
  ["42c:false"] = { "%s에서 루비를 캐 오기 전까지 게시", 6, merge = "gem",
                    own = "중장·종장에 한 번씩 다시 게시" },
  ["42d:false"] = { "%s에서 아메지스트를 캐 오기 전까지 게시", 6, merge = "gem",
                    own = "중장·종장에 한 번씩 다시 게시" },
  ["42d:true"] = { "%s에서 아메지스트를 캐 온 뒤에 게시", 6 },
}
-- A job whose board holds an expression of several flags (not one term): its words.
-- 147: job_get(147) == 2 || (0xA0 && !0xB0 && !0xE65), before leaving 브리작 by ship.
local STORY_JOB = { [147] = "브리작에서 프라네토스호를 타고 떠나기 전에만 수행 가능" }

-- Jobs no board posts: job -> { from = the job in the course of which a script gives it,
-- flag = set when it is taken, words = how it is got, refused = the way without it }.
-- 지작 체포 (58): the official of 기아 asks for it in 배달 (57), C#61 at 06A5; yes sets 57
-- to 3 and 58 to 2, no sets 57 to 3 only. Left at the board it is not posted again.
local GIVEN = {
  [58] = { from = 57, flag = 0x81d,
           words = "알선소에 게시되지 않고, 배달 도중 관리의 부탁을 받아들이면 시작",
           refused = "관리의 부탁을 거절한 회차에서는 나오지 않음" },
}

-- ---------------------------------------------------------------------------------------
-- Notes kept with the save (.LTX section "JOBS"): u16 count, count x (u8 job, u8 what),
-- what 1 = done (reward paid), 2 = closed (set to 3 by a script while not taken).

local DONE, CLOSED = 1, 2
local notes = {}
local known = {}                 -- every play (bookarchive.lua): job -> true

-- A job seen in some play.
local function know(j)
  if not known[j] then known[j] = true; bookarchive.changed() end
end
M.know = know

function M.note(j, what) notes[j] = what; know(j) end
-- Job j set to 3 by a script while it was not the job taken (never taken in this play).
function M.closed(j) return notes[j] == CLOSED end
function M.note_set(j, s, old)
  -- vm.lua op 6a (not in dry runs): 3 written over another state while j is not taken
  if s == 3 and old ~= 3 and r8(0x8df) ~= j and not notes[j] then notes[j] = CLOSED end
  if s ~= 0 then know(j) end
end

-- Jobs in another state than 0 in a state block (read(a) = its byte at ds address a).
local function know_states(read)
  for j = 0, 255 do
    local v = read(0x8e0 + (j >> 1) - (j >= 0x80 and 0x320 or 0))
    if ((j & 1 == 0) and (v & 15) or (v >> 4)) ~= 0 then know(j) end
  end
end

-- The play's states (game.lua party.build: a save loaded, a member joins).
function M.sweep() know_states(r8) end

sidecar.register("JOBS", {
  save = function()
    local ids = {}
    for j in pairs(notes) do ids[#ids + 1] = j end
    table.sort(ids)
    local parts = { string.pack("<I2", #ids) }
    for _, j in ipairs(ids) do parts[#parts + 1] = string.pack("<BB", j, notes[j]) end
    return table.concat(parts)
  end,
  load = function(data)
    notes = {}
    local n, pos = string.unpack("<I2", data)
    for _ = 1, n do
      local j, what
      j, what, pos = string.unpack("<BB", data, pos)
      notes[j] = what
      know(j)
    end
  end,
  reset = function() notes = {} end,
})

bookarchive.register("JOBS", {
  save = function()
    local ids = {}
    for j in pairs(known) do ids[#ids + 1] = j end
    table.sort(ids)
    return string.pack("<I2", #ids) .. string.char(table.unpack(ids))
  end,
  load = function(data)
    known = {}
    local n, pos = string.unpack("<I2", data)
    for i = 0, n - 1 do known[data:byte(pos + i)] = true end
  end,
  -- a save on disk: its job states and the jobs of its notes
  merge = function(block, secs)
    know_states(function(a) return block:byte(a + 1) end)
    if secs.JOBS then
      local n, pos = string.unpack("<I2", secs.JOBS)
      for _ = 1, n do
        local j, what
        j, what, pos = string.unpack("<BB", secs.JOBS, pos)
        know(j)
      end
    end
  end,
})

-- ---------------------------------------------------------------------------------------
-- Expressions (vm.lua expr, read without running): RPN to a tree.

local function u16(c, pc) return (c.b[pc] or 0) | (c.b[pc + 1] or 0) << 8 end

-- Returns the tree and the offset after the closing 60.
local function parse_expr(c, pc)
  local s = {}
  while true do
    local b = c.b[pc]
    if b == nil then error("expression past end") end
    if b == 0x7b then
      s[#s + 1] = { k = "op", op = c.b[pc + 1], arg = c.b[pc + 2] }
      pc = vm.skip_op(c, pc + 1)
    elseif b >= 0x60 and b <= 0x7f then
      pc = pc + 1
      if b == 0x60 then return s[#s], pc end
      if b == 0x61 or b == 0x66 or b == 0x71 or b == 0x6c then
        s[#s] = { k = "un", op = b, x = s[#s] }
      else
        local rhs = table.remove(s)
        s[#s] = { k = "bin", op = b, a = s[#s], b = rhs }
        if b >= 0x72 and b ~= 0x7b then return s[#s], pc end   -- assignments end it
      end
    elseif b < 0x60 then
      s[#s + 1] = { k = "const", v = b }; pc = pc + 1
    elseif b < 0xa0 then
      s[#s + 1] = { k = "mem", addr = (b & 0x1f) << 8 | c.b[pc + 1] }; pc = pc + 2
    elseif b < 0xc0 then
      s[#s + 1] = { k = "mem16", addr = (b & 0x1f) << 8 | c.b[pc + 1] }; pc = pc + 2
    elseif b < 0xe0 then
      s[#s + 1] = { k = "const", v = (b & 0x1f) << 8 | c.b[pc + 1] }; pc = pc + 2
    else
      s[#s + 1] = { k = "const", v = c.b[pc + 1] | c.b[pc + 2] << 8 }; pc = pc + 3
    end
  end
end

local function has_board(n)
  if not n then return false end
  if n.k == "op" then return n.op == 0x62 end
  return has_board(n.x) or has_board(n.a) or has_board(n.b)
end

local function const(n) return n and n.k == "const" and n.v end

-- One term of a condition: { kind = "flag" | "done" | "taken" | "true" | "other", ... ,
-- pos = whether it must hold (false: must not) }.
local function term(n)
  if const(n) then return { kind = n.v ~= 0 and "true" or "other", pos = true } end
  if n.k == "un" and n.op == 0x66 then
    local t = term(n.x)
    if t.kind == "flag" or t.kind == "done" or t.kind == "taken" then t.pos = not t.pos; return t end
    return { kind = "other", pos = true }
  end
  if n.k == "un" and n.op == 0x61 and const(n.x) then
    return { kind = "flag", flag = n.x.v, pos = true }
  end
  if n.k == "bin" and (n.op == 0x62 or n.op == 0x63) then
    local a, b = n.a, n.b
    if a.k == "op" and a.op == 0x69 and const(b) == 3 then
      return { kind = "done", job = a.arg, pos = n.op == 0x62 }
    end
    if a.k == "mem" and a.addr == 0x8df and const(b) then
      return { kind = "taken", job = b.v, pos = n.op == 0x62 }
    end
  end
  return { kind = "other", pos = true }
end

local function terms(n, out)
  out = out or {}
  if n.k == "bin" and n.op == 0x67 then
    terms(n.a, out); terms(n.b, out)
  else
    out[#out + 1] = term(n)
  end
  return out
end

-- The jump side of an if_not: one term turned round; of several nothing is known.
local function negate(ts)
  if #ts == 1 and ts[1].kind ~= "other" and ts[1].kind ~= "true" then
    local t = {}
    for k, v in pairs(ts[1]) do t[k] = v end
    t.pos = not t.pos
    return { t }
  end
  return {}
end

local function term_key(t, at)
  if t.kind == "other" then return "other:" .. at end
  return t.kind .. ":" .. (t.flag or t.job) .. ":" .. tostring(t.pos)
end

-- Parts of the story (1..3) a set of terms (key -> term) allows.
local function chapter_flags(ch) return { [0x53] = ch == 3, [0x54] = ch >= 2 } end
local function chapters_of(ts)
  local out = {}
  for ch = 1, 3 do
    local f, ok = chapter_flags(ch), true
    for _, t in pairs(ts) do
      if t.kind == "flag" and f[t.flag] ~= nil and f[t.flag] ~= t.pos then ok = false end
    end
    out[ch] = ok
  end
  return out
end

-- ---------------------------------------------------------------------------------------
-- Agencies

-- The list script from op 60 at `start` to the op holding the board call, followed through
-- its jumps (mods move parts of it elsewhere in the record). The terms known at an op are
-- those that hold on every way to it from `start` (the edges of an if_not add the terms of
-- its expression, the jump edge the one term turned round). Returns
-- { adds = { {job, terms} }, sets = { {job, state, terms} } } (terms: key -> term), or nil
-- when no board is reached.
local function read_list(c, start)
  local succ, seen, board = {}, {}, false
  local todo, count = { start }, 0
  while #todo > 0 do
    local a = table.remove(todo)
    if not seen[a] then
      seen[a] = true
      count = count + 1
      if count > 4000 then return nil end
      local op = c.b[a]
      if op == nil then return nil end
      local nxt = vm.skip_op(c, a)
      local out = {}
      if op == 0x00 or op == 0x28 or op == 0x14 then
        -- end of the way
      elseif op == 0x01 then
        local e, after = parse_expr(c, a + 1)
        if has_board(e) then board = true
        else
          local ts = terms(e)
          out = { { to = nxt, terms = ts }, { to = u16(c, after), terms = negate(ts) } }
        end
      elseif op == 0x04 and has_board(parse_expr(c, a + 1)) then
        board = true
      elseif op == 0x02 then
        out = { { to = u16(c, a + 1), terms = {} } }
      elseif op == 0x03 then
        local targets = {}
        vm.skip_op(c, a, targets)
        for _, t in ipairs(targets) do out[#out + 1] = { to = t, terms = {} } end
      else
        out = { { to = nxt, terms = {} } }
      end
      succ[a] = out
      for _, e in ipairs(out) do todo[#todo + 1] = e.to end
    end
  end
  if not board then return nil end
  -- terms holding at each op: intersection over the ways in
  local at = { [start] = {} }
  local work = { start }
  while #work > 0 do
    local a = table.remove(work)
    for _, e in ipairs(succ[a] or {}) do
      local ts = {}
      for k, t in pairs(at[a]) do ts[k] = t end
      for _, t in ipairs(e.terms) do
        if t.kind ~= "true" then ts[term_key(t, a)] = t end
      end
      local old = at[e.to]
      local changed = false
      if not old then
        at[e.to] = ts; changed = true
      else
        for k in pairs(old) do
          if not ts[k] then old[k] = nil; changed = true end
        end
      end
      if changed then work[#work + 1] = e.to end
    end
  end
  local list = { adds = {}, sets = {} }
  local offs = {}
  for a in pairs(seen) do offs[#offs + 1] = a end
  table.sort(offs)
  for _, a in ipairs(offs) do
    local op = c.b[a]
    if at[a] and op == 0x61 then
      list.adds[#list.adds + 1] = { job = c.b[a + 1], terms = at[a] }
    elseif at[a] and op == 0x6a then
      list.sets[#list.sets + 1] = { job = c.b[a + 1], state = c.b[a + 2], terms = at[a] }
    end
  end
  return list
end

local function same_terms(x, y)
  for k in pairs(x) do if not y[k] then return false end end
  for k in pairs(y) do if not x[k] then return false end end
  return true
end

local function record_place(s) return s:byte(33) | s:byte(34) << 8 end

local agencies               -- array of { tag, code, start, place, list }
local count                  -- number of job records
local jobs                   -- job id -> info (below)
local order                  -- job ids in book order

-- pause: called between the scenes (jobguide.lua: it lets the frame go on).
local function find_agencies(pause)
  local out, subs_seen = {}, {}
  local function scan(tag, s, rid, roots, place)
    if not s:find("\x7b\x62", 1, true) and not s:find("\x5f", 1, true) then return end
    local c = vm.code_from_string(s, rid)
    local ok, seen = pcall(vm.walk, c, roots)
    if not ok then return end
    local offs = {}
    for a, nxt in pairs(seen) do
      if nxt and c.b[a] == 0x60 then offs[#offs + 1] = a end
      if nxt and c.b[a] == 0x5f then
        local id = u16(c, a + 1)
        subs_seen[id] = subs_seen[id] or place
      end
    end
    table.sort(offs)
    for _, a in ipairs(offs) do
      local ok2, list = pcall(read_list, c, a)
      if ok2 and list and #list.adds > 0 then
        out[#out + 1] = { tag = tag, code = c, start = a, place = place, list = list }
      end
    end
  end
  for _, tag in ipairs(scene.list()) do
    if pause then pause(true) end
    local s = res.get(tag)
    if s and #s > 0x24 then
      scan(tag, s, res.id(tag), vm.scene_roots(s), record_place(s))
    end
  end
  local ids = {}
  for id in pairs(subs_seen) do ids[#ids + 1] = id end
  table.sort(ids)
  for _, id in ipairs(ids) do
    local s = res.get(id)
    if s then scan(res.tag(id), s, id, { 0 }, subs_seen[id]) end
  end
  return out
end

-- Number of job records (DATA12 #9: the first title offset / 8).
local function job_count()
  local s = res.get("DATA12#9") or ""
  if #s < 2 then return 0 end
  return (s:byte(1) | s:byte(2) << 8) // 8
end

-- jobs[j] = { id, agency (first), chapters = {bool x3}, first, last, after = {x -> true}
--   (posted only when x is 3), closes = {x} (posted in x's place), closed_by = {y},
--   close_ch = {bool x3} (parts in which a board can close it), not_with = {x} (not
--   posted while x is taken), unless = {x -> flag} (posted only while the flag that
--   doing x sets is clear, JOB_FLAGS), before = {x} (posted only while x is not done),
--   words = { key..., [key] = { w = STORY entry, jobs = {x} } } (story terms in words),
--   story = true (other conditions not in words), given = GIVEN entry }
local function analyse(pause)
  agencies = find_agencies(pause)
  jobs, order = {}, {}
  count = job_count()
  local n = count
  local function info(j)
    if not jobs[j] then
      jobs[j] = { id = j, chapters = {}, after = {}, closes = {}, closed_by = {}, close_ch = {},
                  not_with = {}, unless = {}, before = {}, words = {} }
    end
    return jobs[j]
  end
  for ai, ag in ipairs(agencies) do
    -- closing: op 6a x = 3 under [0x8DF] != x, with an op 61 y under the same terms
    local closing = {}
    for _, st in ipairs(ag.list.sets) do
      if st.state == 3 and st.terms["taken:" .. st.job .. ":false"] then
        for _, ad in ipairs(ag.list.adds) do
          if ad.job ~= st.job and same_terms(ad.terms, st.terms) then
            closing[#closing + 1] = { old = st.job, new = ad.job, terms = st.terms }
          end
        end
      end
    end
    for _, ad in ipairs(ag.list.adds) do
      local j = ad.job
      if j > 0 and j < n then
        -- (a job another agency's board closes may have its entry before it is posted here)
        local x = info(j)
        if not x.agency then x.agency = ai; order[#order + 1] = j end
        local chs = chapters_of(ad.terms)
        for ch = 1, 3 do if chs[ch] then x.chapters[ch] = true end end
        for _, t in pairs(ad.terms) do
          if t.kind == "done" and t.pos then x.after[t.job] = true
          elseif t.kind == "taken" and not t.pos then
            local closes = false
            for _, cl in ipairs(closing) do
              if cl.new == j and cl.old == t.job then closes = true end
            end
            if not closes and t.job ~= j then x.not_with[t.job] = true end
          elseif t.kind == "flag" and not t.pos and JOB_FLAGS[t.flag] then
            x.unless[JOB_FLAGS[t.flag]] = t.flag
          elseif t.kind == "done" then x.before[t.job] = true
          elseif t.kind == "flag" and t.pos and DONE_FLAGS[t.flag] then
            x.after[DONE_FLAGS[t.flag]] = true
          elseif t.kind == "flag" and t.flag ~= 0x53 and t.flag ~= 0x54 then
            local w = STORY[string.format("%x:%s", t.flag, t.pos)]
            if w then
              local key = w.merge or w[1]
              if not x.words[key] then
                x.words[key] = { w = w, jobs = {} }
                x.words[#x.words + 1] = key
              end
              if w[2] then x.words[key].jobs[w[2]] = true end
            elseif not STORY_JOB[j] then x.story = true end
          elseif t.kind ~= "flag" and not STORY_JOB[j] then x.story = true end
        end
      end
    end
    for _, cl in ipairs(closing) do
      local x, y = info(cl.old), info(cl.new)
      x.closed_by[cl.new] = true
      y.closes[cl.old] = true
      local chs = chapters_of(cl.terms)
      for ch = 1, 3 do if chs[ch] then x.close_ch[ch] = true end end
    end
  end
  for j, g in pairs(GIVEN) do
    local from = jobs[g.from]
    if j < n and not jobs[j] and from and from.agency then
      local x = info(j)
      x.given, x.agency, x.after[g.from] = g, from.agency, true
      for ch = 1, 3 do x.chapters[ch] = from.chapters[ch] end
      for i, o in ipairs(order) do
        if o == g.from then table.insert(order, i + 1, j) break end
      end
    end
  end
  for _, j in ipairs(order) do
    local x = jobs[j]
    for ch = 3, 1, -1 do if x.chapters[ch] then x.first = ch end end
    for ch = 1, 3 do if x.chapters[ch] then x.last = ch end end
  end
  -- book order: part of the story, then agency, then the order of the board's script
  local pos = {}
  for i, j in ipairs(order) do pos[j] = i end
  table.sort(order, function(a, b)
    local x, y = jobs[a], jobs[b]
    if x.first ~= y.first then return x.first < y.first end
    if x.agency ~= y.agency then return x.agency < y.agency end
    return pos[a] < pos[b]
  end)
end

function M.jobs(pause)
  if not jobs then analyse(pause) end
  return jobs, order, agencies
end

-- ---------------------------------------------------------------------------------------
-- State in this play

local function chapter_now()
  if vm.flag(0x53) then return 3 end
  if vm.flag(0x54) then return 2 end
  return 1
end
M.chapter_now = chapter_now

-- Jobs the boards would post now: each agency's list script run dry.
local function posted_now()
  local out = {}
  for _, ag in ipairs(agencies) do
    local list = vm.dry_board(ag.code, ag.start, 0x20, 4000)
    for _, j in ipairs(list or {}) do out[j] = true end
  end
  return out
end

-- Can x still reach state 3 (so that a job posted after x may still come)?
local function may_end(x, now)
  local info = jobs[x]
  if vm.job_get(x) == 3 or r8(0x8df) == x then return true end
  if not info then return true end
  if info.given and vm.job_get(info.given.from) == 3 then return false end
  if info.last and info.last >= now then return true end
  for ch = now, 3 do if info.close_ch[ch] then return true end end
  return false
end

-- Status of job j: key, and for some a reason.
--   done, report (done, not reported), taken, given_up (may be taken again), posted,
--   ended (3 with no note: done or closed), closed, missed, branch, waiting (this part, not
--   posted now), later (a later part)
local function status(j, now, posted)
  local x = jobs[j]
  local st = vm.job_get(j)
  if r8(0x8df) == j then return st == 3 and "report" or "taken" end
  if x.given and (notes[j] == CLOSED or st ~= 3) then
    if vm.flag(x.given.flag) then return "missed", "left" end
    if vm.job_get(x.given.from) == 3 then return "branch" end
    if r8(0x8df) == x.given.from then return "waiting" end
  end
  if st == 3 then
    if notes[j] == DONE then return "done" end
    if notes[j] == CLOSED then return "closed" end
    -- no note: a board closing j posts its new job at the same time, so while every such
    -- job is still unposted (0) the 3 is j's own end
    local closed_maybe = false
    for y in pairs(x.closed_by) do
      if vm.job_get(y) ~= 0 then closed_maybe = true end
    end
    return closed_maybe and "ended" or "done"
  end
  if posted[j] then return st == 5 and "given_up" or "posted" end
  if x.first and x.first > now then return "later" end
  for _, f in pairs(x.unless) do
    if vm.flag(f) then return "branch" end
  end
  if not x.last or x.last < now then return "missed", "part" end
  for a in pairs(x.after) do
    if not may_end(a, now) then return "missed", "after" end
  end
  return "waiting"
end
M.status = status

-- ---------------------------------------------------------------------------------------
-- Screen

local LABEL = {
  done = "완료", report = "보고 전", taken = "진행 중", given_up = "포기",
  posted = "게시 중", ended = "끝남", closed = "놓침", missed = "놓침", branch = "다른 갈래",
  waiting = "대기", later = "",
}
-- colour codes (0x10 + palette entry of the menu windows)
local COLOUR = {
  done = 0x17, report = 0x16, taken = 0x16, given_up = 0x18, posted = 0x15,
  ended = 0x17, closed = 0x12, missed = 0x12, branch = 0x18, waiting = 0x14, later = 0x1c,
}
local HIDDEN = "？？？？"

local LIST = 0xfa00                -- list menu descriptor in ds (put back after)
local LIST_DRAW, LIST_KEYS, LIST_MOVED = 0xfff4, 0xfff6, 0xfff8
local LIST_OFF, LIST_W, LIST_ROWS = 4 * 80 + 1, 30, 16
local HEAD_OFF, HEAD_W = 4 * 80 + 33, 44
local INFO_OFF, INFO_W, INFO_LINES = 60 * 80 + 33, 44, 14
local NAME_W = 17                -- bytes of a title (up to 16) in the list before the state

local view                       -- { ch, rows = { {kind, job | agency}... }, now, posted }

local function title_of(j) return guilds.job_title(j) end

local function hidden(j, now)
  if view and view.every then return not known[j] end
  local x = jobs[j]
  if vm.job_get(j) ~= 0 then return false end
  if x.given then return vm.job_get(x.given.from) ~= 3 end
  return x.first and x.first > now
end

local function pad(s, w)
  return s .. string.rep(" ", math.max(1, w - #s))
end

local function build_rows(ch)
  local rows = {}
  local last_agency
  for _, j in ipairs(order) do
    local x = jobs[j]
    if x.first == ch then
      if x.agency ~= last_agency then
        rows[#rows + 1] = { kind = "agency", agency = x.agency }
        last_agency = x.agency
      end
      rows[#rows + 1] = { kind = "job", job = j }
    end
  end
  return rows
end

-- Book of every play: jobs of a part (of an agency when ai), and how many are known.
local function known_counts(ch, ai)
  local n, k = 0, 0
  for _, j in ipairs(order) do
    if jobs[j].first == ch and (not ai or jobs[j].agency == ai) then
      n = n + 1
      if known[j] then k = k + 1 end
    end
  end
  return n, k
end

local function counts(ch)
  local n, done, missed = 0, 0, 0
  for _, j in ipairs(order) do
    if jobs[j].first == ch then
      local s = status(j, view.now, view.posted)
      if s ~= "branch" then n = n + 1 end
      if s == "done" or s == "ended" or s == "report" then done = done + 1 end
      if s == "missed" or s == "closed" then missed = missed + 1 end
    end
  end
  return n, done, missed
end

local function agency_name(ai)
  return G.place_name(agencies[ai].place)
end

local function row_text(r)
  if r.kind == "agency" then
    return string.char(0x16) .. K("【") .. agency_name(r.agency) .. K("】")
  end
  local j = r.job
  if view.every then
    return string.char(known[j] and 0x17 or 0x14) .. " " .. (known[j] and title_of(j) or K(HIDDEN))
  end
  local s = status(j, view.now, view.posted)
  local name = hidden(j, view.now) and K(HIDDEN) or title_of(j)
  return string.char(0x17) .. " " .. pad(name, NAME_W) .. string.char(COLOUR[s]) .. K(LABEL[s])
end

ui.code[LIST_DRAW] = function(desc, di)
  local t = {}
  local first = r8(desc + 0x10)
  for i = 1, r8(desc + 3) do
    local r = view.rows[first + i]
    t[i] = r and row_text(r) or ""
  end
  ui.print_string(di, table.concat(t, "\1"))
end

local function draw_head()
  if view.every then
    local n, k = known_counts(view.ch)
    local s = string.char(0x17) .. K("◀ ") .. string.char(0x15) .. K(CHAPTERS[view.ch])
      .. string.char(0x17) .. K(" ▶  ") .. F("알게 된 의뢰 %d/%d", k, n)
    ui.frame(HEAD_OFF, HEAD_W, 1 * 5 + 2)
    ui.print_string(HEAD_OFF + 0x5a2, s)
    return
  end
  local n, done, missed = counts(view.ch)
  local s = string.char(0x17) .. K("◀ ") .. string.char(0x15) .. K(CHAPTERS[view.ch])
    .. string.char(0x17) .. K(" ▶  ")
    .. F("완료 %d/%d  놓침 %d", done, n, missed)
  if view.ch == view.now then s = s .. string.char(0x16) .. "  " .. K("지금") end
  ui.frame(HEAD_OFF, HEAD_W, 1 * 5 + 2)
  ui.print_string(HEAD_OFF + 0x5a2, s)
end

local function names(set, now)
  local t = {}
  local ids = {}
  for j in pairs(set) do ids[#ids + 1] = j end
  table.sort(ids)
  for _, j in ipairs(ids) do
    if jobs[j] and j < count then t[#t + 1] = hidden(j, now) and K(HIDDEN) or title_of(j) end
  end
  return t
end

local function chapter_span(x)                      -- CP949
  if not x.first then return "" end
  if x.first == x.last then return K(CHAPTERS[x.first]) end
  return K(CHAPTERS[x.first]) .. "~" .. K(CHAPTERS[x.last])
end

-- The job's description and reward (the details window's two strings, guilds.job_text).
local function describe(j, add)
  local rec = guilds.job_rec(j)
  local a, nxt = guilds.job_str(rec.items_end, j, "a")
  local b = guilds.job_str(nxt - 1, j, "b")
  add(0x18, a)
  for part in (b .. "\1"):gmatch("(.-)\1") do if part ~= "" then add(0x18, part) end end
  add(0x17, F("보수 %d 로제", rec.reward))
end

-- Text wrapped at the window's width (bytes) on spaces.
local function wrapped(add, col, s)
  local line = ""
  for word in s:gmatch("%S+") do
    if #line > 0 and #line + 1 + #word > INFO_W - 2 then
      add(col, line)
      line = "  " .. word
    else
      line = #line > 0 and line .. " " .. word or word
    end
  end
  if #line > 0 then add(col, line) end
end

-- The story terms of job j in words.
local function story_lines(add, j, now)
  local x = jobs[j]
  local function named(set)
    local t = {}
    for _, n in ipairs(names(set, now)) do t[#t + 1] = n end
    return table.concat(t, K("·"))
  end
  if next(x.before) then
    wrapped(add, 0x13, table.concat(names(x.before, now), K(", ")) .. K("^을 완료하기 전에만 진행 가능"))
  end
  for _, key in ipairs(x.words) do
    local e = x.words[key]
    local w = e.w
    if w.own and e.jobs[j] then wrapped(add, 0x13, K(w.own))
    elseif w[2] then wrapped(add, 0x13, F(w[1], named(e.jobs)))
    else wrapped(add, 0x13, K(w[1])) end
  end
  if x.given then wrapped(add, 0x13, K(x.given.words)) end
  if STORY_JOB[j] then wrapped(add, 0x13, K(STORY_JOB[j])) end
  if x.story then add(0x13, K("이야기 진행 조건 있음")) end
end

-- Label and names, wrapped at the window's width (bytes).
local function relation(add, label, list)
  if #list == 0 then return end
  local line = K(label)
  for i, name in ipairs(list) do
    local piece = name .. (i < #list and K(", ") or "")
    if #line + #piece > INFO_W - 2 and #line > 0 then
      add(0x16, line)
      line = "  "
    end
    line = line .. piece
  end
  add(0x16, line)
end

-- Details in the book of every play: what the job asks, nothing of a play.
local function every_lines(r)
  local L = {}
  local function add(col, s) L[#L + 1] = { col, s } end
  if r.kind == "agency" then
    local n, k = known_counts(view.ch, r.agency)
    add(0x15, F("%s 알선소", agency_name(r.agency)))
    add(0x17, F("%s 의뢰 %d건", K(CHAPTERS[view.ch]), n))
    add(0x17, F("알게 된 의뢰 %d", k))
    return L
  end
  local j = r.job
  local x = jobs[j]
  if not known[j] then
    add(0x15, K(HIDDEN))
    add(0x17, F("%s 알선소 · %s", agency_name(x.agency), chapter_span(x)))
    add(0x13, K("아직 본 적 없는 의뢰"))
    return L
  end
  add(0x15, title_of(j))
  add(0x17, F("%s 알선소 · %s", agency_name(x.agency), chapter_span(x)))
  describe(j, add)
  local function rel(label, set) relation(add, label, names(set, 1)) end
  rel("선행: ", x.after)
  local follow, blocks = {}, {}
  for _, k in ipairs(order) do
    if jobs[k].after[j] then follow[k] = true end
    if jobs[k].unless[j] then blocks[k] = true end
  end
  rel("후행: ", follow)
  rel("진행 중이면 게시 안 됨: ", x.not_with)
  if next(x.unless) then
    add(0x16, table.concat(names(x.unless, 1), K(", ")) .. K("^을 하면 나오지 않음"))
  end
  rel("이 의뢰를 하면 나오지 않음: ", blocks)
  story_lines(add, j, 1)
  return L
end

-- Lines of the details window: { colour code, cp949 text } each.
local function info_lines(r)
  if view.every then return every_lines(r) end
  local L = {}
  local function add(col, s) L[#L + 1] = { col, s } end
  if r.kind == "agency" then
    add(0x15, F("%s 알선소", agency_name(r.agency)))
    local n, done, missed, open = 0, 0, 0, 0
    for _, j in ipairs(order) do
      if jobs[j].agency == r.agency and jobs[j].first == view.ch then
        local s = status(j, view.now, view.posted)
        if s ~= "branch" then n = n + 1 end
        if s == "done" or s == "ended" or s == "report" then done = done + 1 end
        if s == "missed" or s == "closed" then missed = missed + 1 end
        if s == "posted" or s == "given_up" then open = open + 1 end
      end
    end
    add(0x17, F("%s 의뢰 %d건", K(CHAPTERS[view.ch]), n))
    add(0x17, F("완료 %d  놓침 %d  게시 중 %d", done, missed, open))
    return L
  end
  local j = r.job
  local x = jobs[j]
  local now = view.now
  local s, why = status(j, now, view.posted)
  if hidden(j, now) then
    add(0x15, K(HIDDEN))
    add(0x17, F("%s 알선소 · %s", agency_name(x.agency), chapter_span(x)))
    add(0x13, K(x.given and "다른 의뢰를 하는 도중에 받게 된다." or "이야기가 더 나아가면 게시된다."))
    return L
  end
  add(0x15, title_of(j))
  add(0x17, F("%s 알선소 · %s", agency_name(x.agency), chapter_span(x)))
  local text = {
    done = "완료", report = "완료 - 알선소에 보고", taken = "진행 중", given_up = "포기 - 다시 받을 수 있음",
    posted = "게시 중 - 받을 수 있음", ended = "끝남 - 완료 또는 마감(기록 없는 세이브)",
    closed = "놓침 - 다른 의뢰로 바뀌어 마감", waiting = "아직 게시 안 됨 - 조건 미충족",
    later = "다음 장에 게시",
  }
  local line = text[s]
  if s == "missed" then
    line = why == "after" and "놓침 - 선행 의뢰를 놓침"
      or why == "left" and "놓침 - 포기해서 다시 받을 수 없음"
      or "놓침 - 게시되던 장이 지남"
  end
  if s == "branch" then line = "다른 갈래" end
  add(COLOUR[s], F("상태: %s", K(line)))
  if s == "branch" and x.given then wrapped(add, 0x13, K(x.given.refused))
  elseif s == "branch" then
    local t = names(x.unless, now)
    add(0x13, table.concat(t, K(", ")) .. K("^을 한 회차에서는 나오지 않음"))
  end
  if notes[j] == DONE and s ~= "done" then add(0x13, K("이전에 완료한 적 있음")) end
  describe(j, add)
  local function rel(label, set) relation(add, label, names(set, now)) end
  rel("선행: ", x.after)
  local follow = {}
  for _, k in ipairs(order) do if jobs[k].after[j] then follow[k] = true end end
  rel("후행: ", follow)
  rel("진행 중이면 게시 안 됨: ", x.not_with)
  if next(x.unless) and s ~= "branch" then
    add(0x16, table.concat(names(x.unless, now), K(", ")) .. K("^을 하면 나오지 않음"))
  end
  local blocks = {}
  for _, k in ipairs(order) do if jobs[k].unless[j] then blocks[k] = true end end
  rel("이 의뢰를 하면 나오지 않음: ", blocks)
  story_lines(add, j, now)
  return L
end

local function draw_info(r)
  ui.frame(INFO_OFF, INFO_W, INFO_LINES * 5 + 2)
  if not r then return end
  local lines = info_lines(r)
  if #lines > INFO_LINES then
    lines[INFO_LINES] = { 0x13, K("……") }
  end
  local off = INFO_OFF + 0x5a2
  for i = 1, math.min(#lines, INFO_LINES) do
    local l = lines[i]
    ui.print_string(off + (i - 1) * 0x640, string.char(l[1]) .. l[2])
  end
end

ui.code[LIST_MOVED] = function(desc)
  draw_info(view.rows[r8(desc + 0x10) + r8(desc + 0x11) + 1])
end

local function set_chapter(ch)
  view.ch = ch
  view.rows = build_rows(ch)
  local n = math.max(#view.rows, 1)
  local rows = math.min(n, LIST_ROWS)
  local head = string.pack("<I2BBBBI2I2I2I2I2BBB", LIST_OFF, LIST_W, rows,
    n - rows, 0x43, LIST_DRAW, LIST_KEYS, LIST_MOVED, 0, 0, 0, 0, 0)
  mem.write(LIST, head .. "\0")
  -- first row of a job, not the agency heading
  if view.rows[2] and view.rows[1].kind == "agency" then w8(LIST + 0x11, 1) end
end

ui.code[LIST_KEYS] = function(desc, al)
  if al & 0x0c ~= 0 then
    local ch = view.ch + (al & 4 ~= 0 and -1 or 1)
    if ch < 1 then ch = 3 elseif ch > 3 then ch = 1 end
    require("sound").effect(2)
    ui.clear()                    -- the list window may be shorter
    set_chapter(ch)
    draw_head()
    return true
  end
  return false, 0
end

-- Shows the book (modal, as a field menu screen); returns when it is closed. every: the
-- book of every play (the start menu: ds:0 holds no play), from 전장.
local function show(every)
  M.jobs()
  local saved = mem.read(LIST, 0x20)
  local now = every and 1 or chapter_now()
  view = every and { now = now, every = true } or { now = now, posted = posted_now() }
  local old = ui.swap_list({})
  set_chapter(now)
  draw_head()
  require("uistyle").wide(ui.run, LIST)    -- 신4 화면 틀: the windows reach column 1
  ui.clear()
  ui.swap_list(old)
  ui.wait_release()
  mem.write(LIST, saved)
  view = nil
end

function M.open() show(false) end
function M.open_every() show(true) end

return M
