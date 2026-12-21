-- lang: dev (its Korean is only written to check files)
-- Job guide (remaster): where to go next for the job taken at the agency (ds:0x8DF), shown
-- on the minimap (lua/corner.lua) and the map browser (lua/mapview.lua) as a blue '!'.
-- Off by default; 의뢰 길잡이 in the field menu's convenience window turns it on, kept with
-- the save (lua/playopts.lua).
--
-- Places of a job, read from the scripts of the data in use (mods too):
--
-- Every script of every scene (header words 6..9 and 18, the talk table w13 by object, the
-- examine / exit table w14 by record, the animation table w12 by object) is followed from
-- its root through its jumps, calls and switches, and the op 5f sub-scripts it calls. As
-- in the job book (lua/questbook.lua) the terms known at an op are those that hold on a
-- way to it from the root, kept apart for up to 3 ways that join there (past that, those
-- holding on every way): an if_not (op 01) adds the terms of its expression on the
-- way that goes on, the one term turned round on the way that jumps; a switch (op 03) on
-- ds:0x8DF or on {job_get x} adds the case's value on the way to it. Terms:
--   [0x8DF] == x / != x       the job taken
--   {job_get x} == s / != s   a job's state (op 69)
--   flag f / !flag f          (flags 0..0x2F are the scene's own, cleared on entering it)
--   {item_has i}              an item held (op 3f); {item_take i} also holds where it took one
--   {flag_set f}              on the way that goes on f was clear (it is set on both ways)
-- An op that changes the play is a step: flag set / cleared (op 0b / 0a, also inside an
-- expression), job state set (6a), item given / taken (3c / 3d), battle (30 / 5b), a member
-- joining / leaving (4e / 3a), an object shown (op 1f with bit 0x80 cleared), a value
-- stored in the flag area (expression assignment to ds:0x436..0x8FF).
-- A step belongs to job x when the terms at it include [0x8DF] == x or {job_get x} == 2, or
-- it sets x's state, or when the terms name no job and include a scene flag set only by
-- the scene's enter script, each time under terms naming x (J#107: the herb's record asks
-- for flag 2, set on entering while job 43 is under way). Steps of one script root under the same terms make one place of the
-- job: the object (talk / animation root, its place in the object table or where it stands
-- now in the current scene), the examine record (its rectangle's centre, as the map browser
-- places exits) or the scene as a whole (enter / every-frame scripts; objects it shows are
-- its places in it).
--
-- A place is the one to go to now when every term at it holds (scene flags are only known
-- in the current scene, other terms unknown count as holding) and one of its steps would
-- still change something: a flag not set yet (cleared: still set), a job not in that state,
-- an object still hidden in the current scene; items, battles and members always.
-- A job done (state 3) is reported at an agency: the nearest one whose board the keeper's
-- script reaches now (any board pays a job done, guilds.lua job_board).
--
-- Way there: the scenes joined by the op 14 of their exit records (header w14 / w15, the
-- map browser's exits), the op 14 taken as the flags stand now (terms as above), and the
-- op 14 a scene's own script runs under an event number a record stores (lifts). The
-- shortest way in scene changes from the current scene; on the minimap the '!' stands at
-- the opening of the exit record of its first step the player walks to in the fewest
-- steps (walk_exit; the map browser's other scenes: exit_anchors).
-- An informer (a talk with op 38, the hint seller's window) is never a place to go to: what
-- he tells of a job for money (jobs 13, 21, 71) is a hint, no job asks for it.
-- A person to talk to counts only where entering his scene now would leave him standing
-- (present_in). Steps under {job_get x} != 0 && != 3 belong to job x as well; a step of a
-- room scene under [6] / [7] == a room is placed in that room; a battle fought once per
-- room (op 36) is a place until its flag is set; an event the every-frame script runs by
-- an event number (ds:0x430..0x435) is placed where the number is stored (triggers), and
-- is not a place to go now while none of those stores can happen now.

local vm = require("vm")
local fixes = require("fixes")
local warp = require("warp")
local guidecache = require("guidecache")
local rides_ok, rides_data = pcall(require, "rides_data")
if not rides_ok then rides_data = {} end
local exit_spots = require("exit_spots")

local M = {}
local G
local r8 = mem.r8
local K = require("lang").K
local LOCAL_FLAGS = 0x30         -- flags 0..0x2F are the scene's own (cleared on entering it)

-- The reading of the scripts is shared out over frames (M.ready): pause() is called through
-- it and gives the frame back when its time is used up. now: look at the clock at once
-- (else on every 32nd call).
local deadline                   -- os.clock() to stop at, nil = read on to the end
local pauses = 0
local function pause(now)
  if not deadline then return end
  pauses = pauses + 1
  if (now or pauses & 31 == 0) and os.clock() >= deadline then coroutine.yield() end
end

function M.init(game) G = game end

local function u16s(s, o) return s:byte(o + 1) | s:byte(o + 2) << 8 end
local function u16(c, pc) return (c.b[pc] or 0) | (c.b[pc + 1] or 0) << 8 end

-- ---------------------------------------------------------------------------------------
-- Expressions read without running them (vm.lua expr): RPN to a tree; an op called inside
-- (7b) keeps where its operands start.

local function value_at(c, pc)
  local b = c.b[pc]
  if b == nil then return nil, pc end
  if b < 0x60 then return { k = "const", v = b }, pc + 1 end
  if b < 0x80 then return nil, pc + 1 end
  if b < 0xa0 then return { k = "mem", addr = (b & 0x1f) << 8 | c.b[pc + 1] }, pc + 2 end
  if b < 0xc0 then return { k = "mem16", addr = (b & 0x1f) << 8 | c.b[pc + 1] }, pc + 2 end
  if b < 0xe0 then return { k = "const", v = (b & 0x1f) << 8 | c.b[pc + 1] }, pc + 2 end
  return { k = "const", v = c.b[pc + 1] | c.b[pc + 2] << 8 }, pc + 3
end

local function parse_expr(c, pc)
  local s = {}
  while true do
    local b = c.b[pc]
    if b == nil then error("expression past end") end
    if b == 0x7b then
      s[#s + 1] = { k = "op", op = c.b[pc + 1], at = pc + 2 }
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
    else
      local v
      v, pc = value_at(c, pc)
      s[#s + 1] = v or { k = "const", v = 0 }
    end
  end
end

local function const(n) return n and n.k == "const" and n.v end

-- operand of an op inside an expression: its value token (flag numbers) or byte
local function op_value(c, n)
  local v = value_at(c, n.at)
  return v and v.k == "const" and v.v or nil
end

-- One term: { kind = "flag" | "taken" | "state" | "item" | "other", ..., pos }.
local function term(c, n)
  if not n then return { kind = "other", pos = true } end
  if const(n) then return { kind = n.v ~= 0 and "true" or "other", pos = true } end
  if n.k == "un" and n.op == 0x66 then
    local t = term(c, n.x)
    if t.kind ~= "other" and t.kind ~= "true" then t.pos = not t.pos; return t end
    return { kind = "other", pos = true }
  end
  if n.k == "un" and n.op == 0x61 and const(n.x) then
    return { kind = "flag", flag = n.x.v & 0x1fff, pos = true }
  end
  if n.k == "op" then
    if n.op == 0x3f or n.op == 0x3d then return { kind = "item", item = c.b[n.at], pos = true } end
    if n.op == 0x0b then
      local f = op_value(c, n)
      if f then return { kind = "flag", flag = f & 0x1fff, pos = false } end   -- it was clear
    end
    if n.op == 0x0a then
      local f = op_value(c, n)
      if f then return { kind = "flag", flag = f & 0x1fff, pos = true } end    -- it was set
    end
  end
  if n.k == "bin" and (n.op == 0x62 or n.op == 0x63) then
    local a, b = n.a, n.b
    if a and a.k == "op" and a.op == 0x69 and const(b) then
      return { kind = "state", job = c.b[a.at], state = b.v, pos = n.op == 0x62 }
    end
    if a and a.k == "mem" and a.addr == 0x8df and const(b) then
      return { kind = "taken", job = b.v, pos = n.op == 0x62 }
    end
    if a and a.k == "mem" and const(b) then
      return { kind = "mem", addr = a.addr, value = b.v, pos = n.op == 0x62 }
    end
  end
  return { kind = "other", pos = true }
end

local function terms_of(c, n, out)
  out = out or {}
  if n and n.k == "bin" and n.op == 0x67 then
    terms_of(c, n.a, out); terms_of(c, n.b, out)
  else
    out[#out + 1] = term(c, n)
  end
  return out
end

local function negate(ts)
  if #ts == 1 and ts[1].kind ~= "other" and ts[1].kind ~= "true" then
    local t = {}
    for k, v in pairs(ts[1]) do t[k] = v end
    t.pos = not t.pos
    return { t }
  end
  return {}
end

local function term_key(t)
  if t.kind == "flag" then return "f" .. t.flag .. (t.pos and "+" or "-") end
  if t.kind == "taken" then return "t" .. t.job .. (t.pos and "+" or "-") end
  if t.kind == "state" then return "s" .. t.job .. ":" .. t.state .. (t.pos and "+" or "-") end
  if t.kind == "item" then return "i" .. t.item .. (t.pos and "+" or "-") end
  if t.kind == "mem" then return "m" .. t.addr .. "=" .. t.value .. (t.pos and "+" or "-") end
  return nil
end

-- Ops called inside an expression (tree), in order.
local function inline_ops(n, out)
  out = out or {}
  if not n then return out end
  if n.k == "op" then out[#out + 1] = n; return out end
  inline_ops(n.x, out); inline_ops(n.a, out); inline_ops(n.b, out)
  if n.k == "bin" and n.op >= 0x72 and n.op ~= 0x7b and n.a and n.a.k == "const" then
    out[#out + 1] = { k = "store", addr = n.a.v, value = const(n.b) }
  end
  return out
end

-- ---------------------------------------------------------------------------------------
-- Steps of one script root: { op = name, ..., terms = { key -> term } }, sub-script calls.

local STEP_OPS = { [0x0b] = "flag_set", [0x0a] = "flag_clear", [0x3c] = "give", [0x3d] = "take",
                   [0x30] = "battle", [0x5b] = "battle", [0x4e] = "join", [0x3a] = "leave",
                   [0x6a] = "job_set" }

local function step_of(c, op, at)
  if op == 0x36 then
    -- a battle fought once (the room's set-up battle while flag v is clear; the win sets it)
    local v = value_at(c, at)
    if not v or v.k ~= "const" then return nil end
    return { op = "battle_once", flag = v.v & 0x1fff }
  end
  local name = STEP_OPS[op]
  if not name then return nil end
  local st = { op = name }
  if name == "flag_set" or name == "flag_clear" then
    local v = value_at(c, at)
    if not v or v.k ~= "const" then return nil end
    st.flag = v.v & 0x1fff
  elseif name == "job_set" then st.job, st.state = c.b[at], c.b[at + 1]
  elseif name == "battle" then st.arg = c.b[at]
  else st.arg = c.b[at] end
  return st
end

-- Does term t contradict the terms ts already holding?
local function contradicts(ts, t)
  for _, u in pairs(ts) do
    if u.kind == t.kind then
      if t.kind == "flag" and u.flag == t.flag and u.pos ~= t.pos then return true end
      if t.kind == "item" and u.item == t.item and u.pos ~= t.pos then return true end
      if t.kind == "taken" then
        if u.job == t.job and u.pos ~= t.pos then return true end
        if u.job ~= t.job and u.pos and t.pos then return true end
      end
      if t.kind == "mem" and u.addr == t.addr then
        if u.value == t.value and u.pos ~= t.pos then return true end
        if u.value ~= t.value and u.pos and t.pos then return true end
      end
      if t.kind == "state" and u.job == t.job then
        if u.state == t.state and u.pos ~= t.pos then return true end
        if u.state ~= t.state and u.pos and t.pos then return true end
      end
    end
  end
  return false
end

local function copy(t) local o = {}; for k, v in pairs(t) do o[k] = v end; return o end

-- Follows root `root` of code c. Returns steps (each with .terms) and calls (op 5f: rid,
-- terms), and the op 14 met (rid, entrance, terms).
local function flow(c, root, init)
  local succ, seen = {}, {}
  local todo, count = { root }, 0
  local at_steps = {}                 -- op address -> list of steps
  local subs, gotos = {}, {}
  while #todo > 0 do
    pause()
    local a = table.remove(todo)
    if not seen[a] and a < c.n then
      seen[a] = true
      count = count + 1
      if count > 6000 then break end
      local op = c.b[a]
      local ok, nxt = pcall(vm.skip_op, c, a)
      if not ok then break end
      local out = {}
      local steps = {}
      local function add_inline(e)
        for _, n in ipairs(inline_ops(e)) do
          if n.k == "store" then
            if n.addr >= 0x436 and n.addr < 0x900 then
              steps[#steps + 1] = { op = "store", addr = n.addr, value = n.value }
            end
          else
            local st = step_of(c, n.op, n.at)
            if st then steps[#steps + 1] = st end
          end
        end
      end
      if op == 0x00 or op == 0x28 then
        -- end of the way
      elseif op == 0x14 then
        gotos[#gotos + 1] = { at = a, rid = u16(c, a + 2), entrance = c.b[a + 4] }
      elseif op == 0x01 then
        local okp, e, after = pcall(parse_expr, c, a + 1)
        if okp then
          add_inline(e)
          local ts = terms_of(c, e)
          out = { { to = nxt, terms = ts }, { to = u16(c, after), terms = negate(ts) } }
        else
          out = { { to = nxt, terms = {} } }
        end
      elseif op == 0x02 then
        out = { { to = u16(c, a + 1), terms = {} } }
      elseif op == 0x03 then
        local okp, e, after = pcall(parse_expr, c, a + 1)
        local n = u16(c, after)
        local kind
        if okp and e then
          add_inline(e)
          if e.k == "mem" and e.addr == 0x8df then kind = "taken"
          elseif e.k == "mem" then kind = "mem"
          elseif e.k == "op" and e.op == 0x69 then kind = "state" end
        end
        for i = 0, n - 1 do
          local v, to = u16(c, after + 2 + 4 * i), u16(c, after + 4 + 4 * i)
          local ts = {}
          if kind == "taken" then ts = { { kind = "taken", job = v, pos = true } }
          elseif kind == "state" then ts = { { kind = "state", job = c.b[e.at], state = v, pos = true } }
          elseif kind == "mem" then ts = { { kind = "mem", addr = e.addr, value = v, pos = true } } end
          out[#out + 1] = { to = to, terms = ts }
        end
        out[#out + 1] = { to = u16(c, after + 2 + 4 * n), terms = {} }
      elseif op == 0x07 or op == 0x0e or op == 0x21 then
        out = { { to = u16(c, a + 1), terms = {} }, { to = nxt, terms = {} } }
      elseif op == 0x04 or op == 0x05 or op == 0x06 then
        local start = a + 1
        if op == 0x05 then start = a + 2
        elseif op == 0x06 then local _; _, start = value_at(c, a + 1) end
        local okp, e = pcall(parse_expr, c, start)
        out = { { to = nxt, terms = {} } }
        if okp then
          add_inline(e)
          -- a value stored at a fixed address (the parameter of a shared sub-script)
          if op == 0x04 and e and e.k == "bin" and e.op >= 0x72 and e.op ~= 0x7b and const(e.a) then
            out[1].kill = e.a.v
            if e.op == 0x72 and const(e.b) and e.a.v < 0x2000 then
              out[1].terms = { { kind = "mem", addr = e.a.v, value = e.b.v, pos = true } }
              -- the scene's own event number (ds:0x430..0x435), run by its every-frame script
              if e.a.v >= 0x430 and e.a.v < 0x436 then
                steps[#steps + 1] = { op = "trigger", addr = e.a.v, value = e.b.v }
              end
            end
          end
        end
      elseif op == 0x5f then
        subs[#subs + 1] = { at = a, rid = u16(c, a + 1) }
        out = { { to = nxt, terms = {} } }
      else
        if op == 0x38 then
          steps[#steps + 1] = { op = "broker" }
        elseif op == 0x1f and c.b[a + 2] & 0x80 == 0 then
          steps[#steps + 1] = { op = "show", obj = c.b[a + 1] }
        else
          local st = step_of(c, op, a + 1)
          if st then steps[#steps + 1] = st end
        end
        out = { { to = nxt, terms = {} } }
      end
      if #steps > 0 then at_steps[a] = steps end
      succ[a] = out
      for _, e in ipairs(out) do todo[#todo + 1] = e.to end
    end
  end
  -- terms holding at each op, one set for each way in (a join keeps the ways apart: an op
  -- reached under job 76 state 3, or under state 2 with flag 0xA2 set, runs only under one
  -- of them, not under neither as their intersection would say). A set holding wherever
  -- another of the op's sets holds (it has no terms the other lacks) takes its place; past
  -- WAYS sets an op keeps their intersection only (more sets read the scripts slower).
  local WAYS = 3
  local function within(x, y)
    for k in pairs(x) do if not y[k] then return false end end
    return true
  end
  local at, work, dead = {}, {}, {}
  local function arrive(b, ts)
    local list = at[b]
    if not list then
      at[b] = { ts }
      work[#work + 1] = { b, ts }
      return
    end
    for _, v in ipairs(list) do
      if within(v, ts) then return end
    end
    local kept = {}
    for _, v in ipairs(list) do
      if within(ts, v) then dead[v] = true else kept[#kept + 1] = v end
    end
    if #kept >= WAYS then
      local m = copy(ts)
      for _, v in ipairs(kept) do
        dead[v] = true
        for k in pairs(m) do if not v[k] then m[k] = nil end end
      end
      kept = { m }
      ts = m
    else
      kept[#kept + 1] = ts
    end
    at[b] = kept
    work[#work + 1] = { b, ts }
  end
  arrive(root, copy(init or {}))
  local guard = 0
  while #work > 0 do
    guard = guard + 1
    if guard > 200000 then break end
    pause()
    local item = table.remove(work)
    local a, cur = item[1], item[2]
    if not dead[cur] then
      for _, e in ipairs(succ[a] or {}) do
        local ts = copy(cur)
        local killed
        if e.kill then
          for k, t in pairs(ts) do
            if t.kind == "mem" and t.addr == e.kill then
              if t.pos then killed = t.from or t end
              ts[k] = nil
            end
          end
        end
        local feasible = true
        for _, t in ipairs(e.terms) do
          -- an event number stored over another: the one the script ran under is kept with
          -- it (lua starts_of: the store that started this event)
          if e.kill and t.kind == "mem" and t.addr == e.kill and t.addr >= 0x430 and t.addr < 0x436 then
            t = { kind = t.kind, addr = t.addr, value = t.value, pos = t.pos, stored = true, from = killed }
          end
          local k = term_key(t)
          if k then
            if contradicts(ts, t) then feasible = false end
            ts[k] = t
          end
        end
        -- (an infeasible way: no play takes it, the job taken another one, a flag both set
        -- and clear)
        if feasible then arrive(e.to, ts) end
      end
    end
  end
  local function each(a, fn)
    for _, v in ipairs(at[a] or {}) do
      if not dead[v] then fn(v) end
    end
  end
  local steps = {}
  for a, list in pairs(at_steps) do
    each(a, function(v)
      for _, st in ipairs(list) do
        local one = copy(st)
        one.terms = v; one.at = a
        steps[#steps + 1] = one
      end
    end)
  end
  local calls = {}
  for _, s in ipairs(subs) do
    each(s.at, function(v) calls[#calls + 1] = { rid = s.rid, terms = v } end)
  end
  local gos = {}
  for _, g in ipairs(gotos) do
    each(g.at, function(v)
      gos[#gos + 1] = { at = g.at, rid = g.rid, entrance = g.entrance, terms = v }
    end)
  end
  table.sort(steps, function(x, y) return x.at < y.at end)
  return steps, calls, gos
end

-- Steps of a root with those of the sub-scripts it calls, followed with the terms known
-- at the call (so a shared sub-script takes the branch of the value its caller stored).
local sub_cache = {}

local function terms_sig(ts)
  local keys = {}
  for k in pairs(ts) do keys[#keys + 1] = k end
  table.sort(keys)
  return table.concat(keys, ",")
end

local function with_subs(c, root, init, depth)
  local steps, calls, gos = flow(c, root, init)
  if depth < 5 then
    for _, call in ipairs(calls) do
      local key = call.rid .. "|" .. terms_sig(call.terms)
      local list = sub_cache[key]
      if not list then
        sub_cache[key] = {}
        local s = res.get(call.rid)
        list = s and with_subs(vm.code_from_string(s, call.rid), 0, call.terms, depth + 1) or {}
        sub_cache[key] = list
      end
      for _, st in ipairs(list) do steps[#steps + 1] = st end
    end
  end
  return steps, gos
end

local function root_steps(c, root) return with_subs(c, root, {}, 0) end

-- ---------------------------------------------------------------------------------------
-- Scenes: code, roots with where they are, exits.

local function scene_code(rid)
  local s = res.get(rid)
  if not s or #s <= 0x24 then return nil end
  s = fixes.code(res.tag(rid), s, G and G.log or print)
  return s, vm.code_from_string(s, rid)
end

-- Roots of scene record s: { off, kind = "talk" | "anim" | "record" | "scene", obj, rec,
-- p (record offset) }.
local function roots_of(s)
  local function wk(k) return u16s(s, 2 * k) end
  local roots = {}
  local function add(off, r)
    if off and off > 0 and off < #s then r.off = off; roots[#roots + 1] = r end
  end
  for _, k in ipairs({ 6, 7, 8, 9 }) do add(wk(k), { kind = "scene", word = k }) end
  -- the item script (w5, run when an item is used in the field): only the events it starts
  add(wk(5), { kind = "item", word = 5 })
  local room = wk(1) ~= 0
  if room then add(wk(18), { kind = "scene", word = 18 }) end
  local n = wk(11) - 1
  for k = 0, n - 1 do
    local a = u16s(s, wk(12) + 2 * k)
    if a ~= 0 and a < 0x8000 then add(a, { kind = "anim", obj = k + 1 }) end
    local t = u16s(s, wk(13) + 2 * k)
    if t ~= 0 and t < 0x7000 then add(t, { kind = "talk", obj = k + 1 }) end
  end
  local size = room and 10 or 8
  for k = 0, wk(15) - 1 do
    local p = wk(14) + size * k
    if p + size <= #s then add(u16s(s, p + size - 2), { kind = "record", rec = k, p = p }) end
  end
  return roots, room
end

-- Object k's place in the scene's object table.
local function object_place(s, k)
  local ot = u16s(s, 20)
  local p = ot + 6 * (k - 1)
  return s:byte(p + 1), s:byte(p + 2)
end

local function object_name(s, k)
  local o = u16s(s, 34) + 1
  for _ = 1, k do
    local e = s:find("\0", o, true)
    if not e then return "" end
    o = e + 1
  end
  local e = s:find("\0", o, true) or #s + 1
  return (require("lang").split(s:sub(o, e - 1)))
end
M.object_name = object_name

-- Rooms (ry * 16 + rx) whose screen holds map cell (x, y).
local function rooms_at(s, x, y)
  local rt = res.get(u16s(s, 2))
  local out = {}
  if not rt or #rt < 2560 then return out end
  for i = 0, 255 do
    local b = rt:byte(i * 10 + 1)
    if b & 0x80 == 0 then
      local sc = b & 0x1f
      local sx, sy = (sc & 3) * 32, (sc >> 2 & 7) * 16
      if x >= sx and x < sx + 32 and y >= sy and y < sy + 16 then out[#out + 1] = i end
    end
  end
  return out
end

-- ---------------------------------------------------------------------------------------
-- Analysis of all scenes: places of each job, the scene graph, the agencies.

local places          -- job -> list of place
local setters         -- term key -> list of place (steps making the term hold: an item
                      -- given, a flag set or cleared; any job or none)
local takers          -- item -> list of { rid, terms, kind }: the scripts taking it
local graph           -- rid -> list of { to, terms, rec, pos, rx, ry }
local scene_place     -- rid -> place name number (header w16)
local scene_room      -- rid -> room scene
local links           -- rid -> list of { to, entrance, terms, kind, obj, word }: the op 14 of
                      -- the scene's other scripts (talk, animation, enter / every frame)

-- Jobs a step belongs to: those the terms at it ask to be taken; a job state set (2 and
-- up) with no such term belongs to its job. Steps on the scene's own flags (0..0x2F,
-- cleared on entering) and posting / closing (a state set below 2, or under
-- [0x8DF] != x) are no steps of a job.
-- The jobs terms ts name as under way: job -> true, and whether there is one.
local function jobs_named(ts)
  local jobs, any = {}, false
  local not0, not3 = {}, {}
  for _, t in pairs(ts) do
    if t.kind == "taken" and t.pos then jobs[t.job] = true; any = true end
    if t.kind == "state" and t.pos and t.state == 2 then jobs[t.job] = true; any = true end
    if t.kind == "state" and not t.pos and t.state == 0 then not0[t.job] = true end
    if t.kind == "state" and not t.pos and t.state == 3 then not3[t.job] = true end
  end
  -- a job taken and not done: its state neither 0 nor 3
  for j in pairs(not0) do
    if not3[j] then jobs[j] = true; any = true end
  end
  return jobs, any
end

-- Scene flags that stand for a job under way in scene: flag -> jobs, for a flag set only
-- by the scene's enter script (w7), every time under terms naming those jobs (J#107: flag 2
-- set on entering while job 43 is under way, asked for by the herb's record). results: the
-- root_steps of the scene's roots ({ ok, steps }).
local function local_job_flags(roots, results)
  local by = {}
  for i, r in ipairs(roots) do
    local res_i = results[i]
    if res_i[1] then
      for _, st in ipairs(res_i[2]) do
        if st.op == "flag_set" and st.flag < LOCAL_FLAGS then
          local jobs, any = jobs_named(st.terms)
          if r.kind ~= "scene" or r.word ~= 7 then any = false end
          local f = by[st.flag]
          if f == nil then
            by[st.flag] = any and jobs or false
          elseif f then
            for j in pairs(f) do if not jobs[j] then f[j] = nil end end
            if not next(f) then by[st.flag] = false end
          end
        end
      end
    end
  end
  local out = {}
  for f, jobs in pairs(by) do if jobs then out[f] = jobs end end
  return out
end

-- Battles whose flags a job counts by their byte, all eight set (ds:0x430 + n == 0xFF: job 53
-- ends once J#81's flags 0x688..0x68F are set, while its battles are put there under "job 53
-- or not flag 0x54", which names no job): flag -> jobs.
local function byte_jobs(results)
  local out = {}
  for _, r in ipairs(results) do
    for _, st in ipairs(r[1] and r[2] or {}) do
      for _, t in pairs(st.terms) do
        if t.kind == "mem" and t.pos and t.value == 0xff and t.addr >= 0x436 and t.addr < 0x900 then
          for j in pairs(jobs_named(st.terms)) do
            for f = (t.addr - 0x430) * 8, (t.addr - 0x430) * 8 + 7 do
              out[f] = out[f] or {}
              out[f][j] = true
            end
          end
        end
      end
    end
  end
  return out
end

local function job_of(st, local_jobs, counted)
  if (st.op == "flag_set" or st.op == "flag_clear") and st.flag < 0x30 then return {} end
  local jobs, any = jobs_named(st.terms)
  -- a scene flag of a job only when the terms name no job (one job is under way at a time)
  local named = any
  for _, t in pairs(st.terms) do
    if not named and t.kind == "flag" and t.pos and t.flag < LOCAL_FLAGS and local_jobs and local_jobs[t.flag] then
      for j in pairs(local_jobs[t.flag]) do jobs[j] = true; any = true end
    end
  end
  if st.op == "battle_once" and not any then
    for j in pairs(counted and counted[st.flag] or {}) do jobs[j] = true end
  end
  if st.op == "job_set" then
    if st.state < 2 or st.terms["t" .. st.job .. "-"] then return {} end
    if not any then jobs[st.job] = true end
  end
  return jobs
end

-- Agencies (questbook.lua) and where they are: { ai, rid, kind, obj, rec, x, y, rx, ry }
-- for each root of a scene whose flow reaches the agency's op 60 (or the op 5f of the
-- sub-script holding it).
local agency_spots
local function find_agency_spots()
  agency_spots = {}
  local _, _, agencies = G.questbook.jobs(pause)
  local by_rid = {}
  for ai, ag in ipairs(agencies) do
    by_rid[ag.code.rid] = by_rid[ag.code.rid] or {}
    table.insert(by_rid[ag.code.rid], ai)
  end
  for _, tag in ipairs(scene.list()) do
    pause(true)
    local rid = res.id(tag)
    local s, c = scene_code(rid)
    if s then
      local roots, room = roots_of(s)
      for _, r in ipairs(roots) do
        if r.kind == "talk" or r.kind == "record" then
          local ok, seen = pcall(vm.walk, c, { r.off })
          if ok then
            local hit = {}
            for _, ai in ipairs(by_rid[rid] or {}) do
              if seen[agencies[ai].start] then hit[#hit + 1] = ai end
            end
            for a, nxt in pairs(seen) do
              if nxt and c.b[a] == 0x5f then
                for _, ai in ipairs(by_rid[u16(c, a + 1)] or {}) do hit[#hit + 1] = ai end
              end
            end
            for _, ai in ipairs(hit) do
              local sp = { ai = ai, rid = rid, tag = tag, kind = r.kind, obj = r.obj, rec = r.rec, room = room }
              if r.kind == "talk" then
                sp.x, sp.y = object_place(s, r.obj)
                sp.name = object_name(s, r.obj)
                if room then
                  local rr = rooms_at(s, sp.x, sp.y)
                  if rr[1] then sp.rx, sp.ry = rr[1] % 16, rr[1] // 16 end
                end
              else
                local pos = warp.exit_position(s, r.p, room)
                if pos then sp.x, sp.y = pos.x, pos.y end
                if room then sp.rx, sp.ry = s:byte(r.p + 1), s:byte(r.p + 2) end
              end
              agency_spots[#agency_spots + 1] = sp
            end
          end
        end
      end
    end
  end
end

-- Terms a holds all hold in b too.
local function subset(a, b)
  for k in pairs(a) do if not b[k] then return false end end
  return true
end

-- An event the scene's every-frame script (w9) runs when ds:0x430..0x435 holds a value is
-- started where a script stores that value: the room the terms there ask for ([6] / [7] ==
-- the room's column / row), the objects shown before it under the same terms, or the
-- talker / record of that script. triggers[rid]["m<addr>=<value>+"] = list of
-- { terms, kind, obj, rec, x, y, rx, ry, shown }.
local triggers
local add_trigger

function add_trigger(s, rid, room, r, st, steps)
  local key = term_key({ kind = "mem", addr = st.addr, value = st.value, pos = true })
  local t = { rid = rid, tag = res.tag(rid), terms = st.terms, kind = r.kind, obj = r.obj, rec = r.rec, word = r.word, room = room }
  -- the event numbers the same script stores (a warp tile of G#30: its own ds:0x434)
  t.addr, t.stores = st.addr, {}
  for _, o in ipairs(steps) do
    if o.op == "trigger" then t.stores[o.addr] = o.value end
  end
  for _, u in pairs(st.terms) do
    if u.kind == "mem" and u.pos and u.addr == 6 then t.rx = u.value end
    if u.kind == "mem" and u.pos and u.addr == 7 then t.ry = u.value end
  end
  for _, o in ipairs(steps) do
    if o.op == "show" and o.at and st.at and o.at < st.at and subset(o.terms, st.terms) then
      local x, y = object_place(s, o.obj)
      if x then
        local e = { obj = o.obj, name = object_name(s, o.obj), x = x, y = y }
        if room then
          local rr = rooms_at(s, x, y)
          if t.rx and t.ry and t.rx & 0x80 == 0 and t.ry & 0x80 == 0 then
            local want = t.ry * 16 + t.rx
            for _, q in ipairs(rr) do
              if q == want then e.room = q end
            end
            if not e.room then
              -- placed by the script somewhere in that room: the middle of its screen
              local rt = res.get(u16s(s, 2))
              local sc = rt and #rt >= 2560 and rt:byte(want * 10 + 1)
              if sc and sc & 0x80 == 0 then
                e.x, e.y, e.room = (sc & 3) * 32 + 15, (sc >> 2 & 7) * 16 + 8, want
              end
            end
          else
            e.room = rr[1]
          end
        end
        t.shown = t.shown or {}
        table.insert(t.shown, e)
      end
    end
  end
  if r.kind == "talk" or r.kind == "anim" then
    t.x, t.y = object_place(s, r.obj)
    t.name = object_name(s, r.obj)
  elseif r.kind == "record" then
    local pos = warp.exit_position(s, r.p, room)
    if pos then t.x, t.y = pos.x, pos.y end
    t.p, t.pos = r.p, pos
    if room then t.rx, t.ry = s:byte(r.p + 1), s:byte(r.p + 2) end
  elseif r.kind == "item" then
    -- an item used where the player stands (ds:0x20 / 0x21 asked for)
    for _, u in pairs(st.terms) do
      if u.kind == "mem" and u.pos and u.addr == 0x20 then t.x = u.value end
      if u.kind == "mem" and u.pos and u.addr == 0x21 then t.y = u.value end
    end
    if not (t.x and t.y) then t.x, t.y = nil, nil end
  elseif room and t.rx and t.ry then
    -- the room as a whole: the middle of its screen
    local rt = res.get(u16s(s, 2))
    local sc = rt and #rt >= 2560 and rt:byte((t.ry * 16 + t.rx) * 10 + 1)
    if sc and sc & 0x80 == 0 then t.x, t.y = (sc & 3) * 32 + 15, (sc >> 2 & 7) * 16 + 8 end
  end
  if t.rx and t.ry and (t.rx & 0x80 ~= 0 or t.ry & 0x80 ~= 0) then t.rx, t.ry = nil, nil end
  t.trigger = true
  triggers[rid] = triggers[rid] or {}
  triggers[rid][key] = triggers[rid][key] or {}
  table.insert(triggers[rid][key], t)
end

-- Scene changes of a scene's own scripts run by an event number (a lift: an examine record
-- stores ds:0x435, the every-frame script moves the player and changes the scene under
-- that number, maybe through further numbers it stores itself) are ways out from the
-- records that start them: graph edges at those records, with the terms of every store on
-- the way. The event numbers and the room are left out: they change while the player is in
-- the scene. A scene flag the way asks for is asked of the scripts of the scene that set
-- it: one edge for each such script, with its terms (B#26's lift: flag 0 set on entering;
-- J#127's way to C#20 after the rescue: flag 5 set only while job 0x42 is under way).
local local_sets          -- rid -> scene flag -> list of terms of a flag_set of it
local warp_maze           -- rid -> true: its records store each a value of their own of the
                          -- event number that picks where the scene's script takes the player
local local_setters       -- rid -> scene flag -> list of place (steps setting it, as setters)

local function event_exits()
  local function event_term(t)
    return t.kind == "mem" and t.pos and t.addr >= 0x430 and t.addr < 0x436
  end
  -- terms kept: not the event numbers, the room or the scene flags; positive scene flags
  -- go to `flags`
  local function lasting(ts, into, flags)
    for k, t in pairs(ts) do
      if t.kind == "flag" and t.flag < LOCAL_FLAGS then
        if t.pos and flags then flags[t.flag] = true end
      elseif not (t.kind == "mem" and (t.addr >= 0x430 and t.addr < 0x436 or t.addr == 6 or t.addr == 7)) then
        into[k] = t
      end
    end
    return into
  end
  for rid, ls in pairs(links) do
    pause(true)
    local had = {}
    for _, e in ipairs(graph[rid] or {}) do
      if e.rec then had[e.to .. "/" .. tostring(e.entrance) .. "/" .. e.rec] = true end
    end
    -- event numbers a script of the scene running by itself stores; values a record stores
    local by_scene, by_record = {}, {}
    for _, list in pairs(triggers[rid] or {}) do
      for _, g in ipairs(list) do
        if g.kind == "scene" and g.addr then by_scene[g.addr] = true end
        if g.kind == "record" then
          for a, v in pairs(g.stores or {}) do by_record[a .. "=" .. v] = true end
        end
      end
    end
    local s = scene_code(rid)
    local room = scene_room[rid]
    -- a step-on record next to record g (the tiles around a warp tile that make it work)
    local function next_to(q, g)
      if q.kind ~= "record" or not q.p or not g.pos or not s then return false end
      local a = warp.exit_position(s, q.p, room)
      return a and math.abs(a.x - g.pos.x) <= 2 and math.abs(a.y - g.pos.y) <= 2
    end
    for _, l in ipairs(ls) do
      if l.kind == "scene" and l.to ~= rid then
        local sites, seen = {}, {}
        -- a record storing another value of a number the way asks for, a value another
        -- record stores and no script of the scene running by itself, starts another way
        -- (G#30: each warp tile its own ds:0x434)
        local function fits(g)
          for _, u in pairs(l.terms) do
            if event_term(u) and not by_scene[u.addr] and by_record[u.addr .. "=" .. u.value]
               and g.stores and g.stores[u.addr] ~= nil and g.stores[u.addr] ~= u.value then
              return false
            end
          end
          return true
        end
        -- acc: the terms of the stores on the way so far, flags: the scene flags they ask for
        local function from(ts, acc, flags)
          for k, t in pairs(ts) do
            if event_term(t) then
              for _, g in ipairs(triggers[rid] and triggers[rid][k] or {}) do
                if not seen[g] then
                  seen[g] = true
                  local acc2, flags2 = lasting(acc, {}), {}
                  for f in pairs(flags) do flags2[f] = true end
                  lasting(g.terms, acc2, flags2)
                  if g.kind == "record" and g.p then
                    if fits(g) then sites[#sites + 1] = { g = g, terms = acc2, flags = flags2 }
                    else warp_maze[rid] = true end
                  else from(g.terms, acc2, flags2) end
                end
              end
            end
          end
        end
        local flags0 = {}
        from(l.terms, lasting(l.terms, {}, flags0), flags0)
        -- the way is taken at the records that start it (ways(): in a warp maze, not from
        -- anywhere in the scene)
        if #sites > 0 then l.sited = true end
        for _, site in ipairs(sites) do
          local g = site.g
          local key = l.to .. "/" .. tostring(l.entrance) .. "/" .. g.rec
          if not had[key] then
            had[key] = true
            -- each scene flag asked for: the terms of one of its setters (none known: left out)
            local variants = { site.terms }
            for f in pairs(site.flags) do
              local sets = local_sets[rid] and local_sets[rid][f]
              -- the setters' terms, once each; a setter asking nothing: the flag asks nothing
              local alts, sigs, free = {}, {}, false
              for _, st in ipairs(sets or {}) do
                local a = lasting(st, {})
                local sig = terms_sig(a)
                if next(a) == nil then free = true end
                if not sigs[sig] then sigs[sig] = true; alts[#alts + 1] = a end
              end
              if #alts > 0 and not free then
                local nv, seen_v = {}, {}
                for _, v in ipairs(variants) do
                  for _, a in ipairs(alts) do
                    local m = lasting(a, lasting(v, {}))
                    local sig = terms_sig(m)
                    if not seen_v[sig] then seen_v[sig] = true; nv[#nv + 1] = m end
                  end
                end
                variants = nv
              end
              -- set only by something the player does (talking to someone, stepping on or
              -- examining a spot), not by a script that runs by itself: the flag stays a term,
              -- off in the scene until it is done (J#161: Taoze's teleport, after talking to him)
              local by_itself = false
              for _, q in ipairs(local_setters[rid] and local_setters[rid][f] or {}) do
                if q.kind == "scene" or next_to(q, g) then by_itself = true end
              end
              if not by_itself and #(local_setters[rid] and local_setters[rid][f] or {}) > 0 then
                local term = { kind = "flag", flag = f, pos = true }
                for _, v in ipairs(variants) do v[term_key(term)] = term end
              end
            end
            graph[rid] = graph[rid] or {}
            for _, v in ipairs(variants) do
              table.insert(graph[rid], { to = l.to, entrance = l.entrance, terms = v,
                rec = g.rec, pos = g.pos, p = g.p, rx = g.rx, ry = g.ry, event = true })
            end
          end
        end
      end
    end
  end
end

local function analyse()
  places, graph, scene_place, scene_room, setters = {}, {}, {}, {}, {}
  takers = {}
  local_sets, local_setters = {}, {}
  warp_maze = {}
  links = {}
  triggers = {}
  sub_cache = {}
  for _, tag in ipairs(scene.list()) do
    pause(true)
    local rid = res.id(tag)
    local s, c = scene_code(rid)
    if s then
      scene_place[rid] = u16s(s, 32)
      local roots, room = roots_of(s)
      scene_room[rid] = room
      graph[rid] = graph[rid] or {}
      local results = {}
      for i, r in ipairs(roots) do results[i] = { pcall(root_steps, c, r.off) } end
      local local_jobs = local_job_flags(roots, results)
      local counted = byte_jobs(results)
      for i, r in ipairs(roots) do
        do
          local ok, steps, gos = table.unpack(results[i])
          if ok and r.kind == "item" then
            for _, st in ipairs(steps) do
              if st.op == "trigger" then add_trigger(s, rid, room, r, st, steps) end
            end
          elseif ok then
            if r.kind == "record" then
              local pos = warp.exit_position(s, r.p, room)
              for _, g in ipairs(gos) do
                table.insert(graph[rid], { to = g.rid, entrance = g.entrance, terms = g.terms, rec = r.rec, pos = pos, p = r.p,
                  rx = room and s:byte(r.p + 1) or nil, ry = room and s:byte(r.p + 2) or nil })
              end
            else
              for _, g in ipairs(gos) do
                links[rid] = links[rid] or {}
                table.insert(links[rid], { to = g.rid, entrance = g.entrance, terms = g.terms, kind = r.kind,
                  obj = r.obj, word = r.word })
              end
            end
            -- events started here for the every-frame script (ds:0x430..0x435 = value)
            for _, st in ipairs(steps) do
              if st.op == "trigger" then add_trigger(s, rid, room, r, st, steps) end
              if st.op == "flag_set" and st.flag < LOCAL_FLAGS then
                local_sets[rid] = local_sets[rid] or {}
                local_sets[rid][st.flag] = local_sets[rid][st.flag] or {}
                table.insert(local_sets[rid][st.flag], st.terms)
              end
            end
            -- places: steps grouped by job and terms
            local groups, broker = {}, nil
            for _, st in ipairs(steps) do
              if st.op == "broker" then broker = true end
              for j in pairs((st.op == "trigger" or st.op == "broker") and {} or job_of(st, local_jobs, counted)) do
                local key = j .. "|" .. terms_sig(st.terms)
                local g = groups[key]
                if not g then
                  g = { job = j, rid = rid, tag = tag, kind = r.kind, obj = r.obj, rec = r.rec,
                        word = r.word, terms = st.terms, steps = {}, room = room }
                  groups[key] = g
                  places[j] = places[j] or {}
                  table.insert(places[j], g)
                end
                table.insert(g.steps, st)
              end
              local makes = st.op == "give" and "i" .. st.arg .. "+"
                or st.op == "flag_set" and st.flag >= LOCAL_FLAGS and "f" .. st.flag .. "+"
                or st.op == "flag_clear" and st.flag >= LOCAL_FLAGS and "f" .. st.flag .. "-"
              if makes then
                local key = makes .. "|" .. terms_sig(st.terms)
                local g = groups[key]
                if not g then
                  g = { makes = makes, rid = rid, tag = tag, kind = r.kind, obj = r.obj, rec = r.rec,
                        word = r.word, terms = st.terms, steps = {}, room = room }
                  groups[key] = g
                  setters[makes] = setters[makes] or {}
                  table.insert(setters[makes], g)
                end
                table.insert(g.steps, st)
              end
              if st.op == "take" then
                takers[st.arg] = takers[st.arg] or {}
                table.insert(takers[st.arg], { rid = rid, terms = st.terms, kind = r.kind })
              end
              if st.op == "flag_set" and st.flag < LOCAL_FLAGS then
                local key = "l" .. st.flag .. "|" .. terms_sig(st.terms)
                local g = groups[key]
                if not g then
                  g = { makes = "l" .. st.flag, rid = rid, tag = tag, kind = r.kind, obj = r.obj, rec = r.rec,
                        word = r.word, terms = st.terms, steps = {}, room = room, p = r.p }
                  groups[key] = g
                  local_setters[rid] = local_setters[rid] or {}
                  local_setters[rid][st.flag] = local_setters[rid][st.flag] or {}
                  table.insert(local_setters[rid][st.flag], g)
                end
                table.insert(g.steps, st)
              end
            end
            for _, g in pairs(groups) do
              g.broker = broker
              -- objects the place's steps show: where they stand in the object table
              local shown = {}
              for _, st in ipairs(g.steps) do
                if st.op == "show" and not shown[st.obj] then
                  shown[st.obj] = true
                  local x, y = object_place(s, st.obj)
                  local o = { obj = st.obj, name = object_name(s, st.obj), x = x, y = y }
                  if room and x then
                    local rr = rooms_at(s, x, y)
                    if rr[1] then o.room = rr[1] end
                  end
                  g.shown = g.shown or {}
                  table.insert(g.shown, o)
                end
              end
              if g.kind == "talk" or g.kind == "anim" then
                g.x, g.y = object_place(s, g.obj)
                g.name = object_name(s, g.obj)
              elseif g.kind == "record" then
                local pos = warp.exit_position(s, r.p, room)
                if pos then g.x, g.y, g.open_x, g.open_y = pos.x, pos.y, pos.open_x, pos.open_y end
                -- a record spoken over by an object (a counter): that object's name
                local q = room and r.p + 2 or r.p
                g.rx = room and s:byte(r.p + 1) or nil
                g.ry = room and s:byte(r.p + 2) or nil
                g.w, g.h = math.max(s:byte(q + 5), 1), math.max(s:byte(q + 6), 1)
              end
              if g.kind == "scene" and room then
                -- a room-enter step for one room ([6] / [7] == its column / row): that room
                local rx, ry
                for _, t in pairs(g.terms) do
                  if t.kind == "mem" and t.pos and t.addr == 6 then rx = t.value end
                  if t.kind == "mem" and t.pos and t.addr == 7 then ry = t.value end
                end
                if rx and ry and rx < 16 and ry < 16 then
                  local rt = res.get(u16s(s, 2))
                  local sc = rt and #rt >= 2560 and rt:byte((ry * 16 + rx) * 10 + 1)
                  if sc and sc & 0x80 == 0 then
                    g.rx, g.ry = rx, ry
                    g.x, g.y = (sc & 3) * 32 + 15, (sc >> 2 & 7) * 16 + 8
                    for _, o in ipairs(g.shown or {}) do o.room = ry * 16 + rx end
                  end
                end
              end
              if room and g.x and not g.rx then
                local rr = rooms_at(s, g.x, g.y)
                if rr[1] then g.rx, g.ry = rr[1] % 16, rr[1] // 16 end
              end
            end
          end
        end
      end
    end
  end
  -- sort places of each job: scene order, then root
  for _, list in pairs(places) do
    table.sort(list, function(a, b)
      if a.rid ~= b.rid then return a.rid < b.rid end
      if a.kind ~= b.kind then return a.kind < b.kind end
      return (a.obj or a.rec or a.word or 0) < (b.obj or b.rec or b.word or 0)
    end)
  end
  event_exits()
  find_agency_spots()
end

-- What the reading finds, kept in a file between runs (lua/guidecache.lua).
local function results()
  return { places = places, graph = graph, links = links, setters = setters, triggers = triggers,
           local_setters = local_setters, takers = takers, warp_maze = warp_maze, scene_place = scene_place, scene_room = scene_room, agency_spots = agency_spots }
end

-- The scripts are read a little each frame (pause) so that the first minimap with the
-- guide on does not hold the game: M.ready(budget) reads for at most about `budget`
-- seconds and tells whether all is read; M.analysis() reads to the end. With the file of
-- an earlier run (M.load_cache, at the start) nothing is left to read. After a reading the
-- file is written in the same way, by the calls with a budget that follow.
local reader, read_done, writer

local function go_on(co, budget)
  deadline = budget and os.clock() + budget
  local ok, err = coroutine.resume(co)
  deadline = nil
  if not ok then error(err, 0) end
  return coroutine.status(co) == "dead"
end

local function write_cache()
  local ok, why = guidecache.save(results(), pause)
  if not ok then G.log("job guide: file not written: " .. tostring(why)) end
end

function M.ready(budget)
  if read_done then
    if writer and budget and go_on(writer, budget) then writer = nil end
    return true
  end
  if not reader then reader = coroutine.create(analyse) end
  if not go_on(reader, budget) then return false end
  read_done, reader = true, nil
  if guidecache.writes() then writer = coroutine.create(write_cache) end
  return true
end

-- At the start of the engine: the file of an earlier run taken. The rest the guides need
-- once is done here too, not at the first minimap: the job book's list of the agencies, or
-- with no file the list of the scenes (the first step of the reading, not shared out).
function M.load_cache()
  local t = guidecache.load()
  if not t then scene.list() return false end
  G.questbook.jobs()
  places, graph, links, setters, triggers = t.places, t.graph, t.links, t.setters, t.triggers
  local_setters = t.local_setters or {}
  takers = t.takers or {}
  warp_maze = t.warp_maze or {}
  scene_place, scene_room, agency_spots = t.scene_place, t.scene_room, t.agency_spots
  read_done = true
  return true
end

-- --guide-cache-build 1: the file written now.
function M.build_cache()
  M.ready()
  write_cache()
end

-- All read (without reading more): for drawing, which leaves the reading to the frame.
function M.done() return read_done == true end

function M.analysis()
  M.ready()
  return places, graph, scene_place
end

function M.agency_spots()
  M.analysis()
  return agency_spots
end

-- ---------------------------------------------------------------------------------------
-- Now: which places hold, the way there

local function obj_addr(k) return 0x20 + 16 * k end

-- Does term t hold now (in scene `rid`)? Terms not known outside the scene hold.
local function holds(t, rid)
  local here = G.code and G.code.rid == rid
  if t.kind == "flag" then
    if t.flag < LOCAL_FLAGS and not here then return true end
    return vm.flag(t.flag) == t.pos
  elseif t.kind == "taken" then return (r8(0x8df) == t.job) == t.pos
  elseif t.kind == "state" then return (vm.job_get(t.job) == t.state) == t.pos
  elseif t.kind == "item" then return G.items.has(t.item) == t.pos
  elseif t.kind == "mem" then
    if t.addr >= 0x436 and t.addr < 0x900 then return (r8(t.addr) == t.value) == t.pos end
    if t.addr >= 0x430 and t.addr < 0x436 and here then return (r8(t.addr) == t.value) == t.pos end
  end
  return true
end

local function all_hold(ts, rid)
  for _, t in pairs(ts) do
    if not holds(t, rid) then return false end
  end
  return true
end

local function in_party(c)
  for k = 0, 3 do if r8(0x660 + k) == c then return true end end
  return false
end

-- Flags asked for only as clear (never as set) by the places, the ways and the events read,
-- set only by records stepped on or examined, more than one, no person: the mark that one
-- of them has had its say (J#56's queue: "no pushing in", flag 0xE44); setting it is no
-- step on. flag -> true, worked out once for the reading of the scripts.
local guard_only, guard_of
local function guard_flags()
  if guard_of == places and guard_only then return guard_only end
  local pos, neg = {}, {}
  local function scan(ts)
    for _, t in pairs(ts or {}) do
      if t.kind == "flag" and t.flag >= LOCAL_FLAGS then
        if t.pos then pos[t.flag] = true else neg[t.flag] = true end
      end
    end
  end
  for _, list in pairs(places) do for _, p in ipairs(list) do scan(p.terms) end end
  for _, list in pairs(setters) do for _, g in ipairs(list) do scan(g.terms) end end
  for _, list in pairs(graph) do for _, e in ipairs(list) do scan(e.terms) end end
  for _, list in pairs(links) do for _, l in ipairs(list) do scan(l.terms) end end
  for _, by in pairs(triggers) do
    for _, list in pairs(by) do for _, g in ipairs(list) do scan(g.terms) end end
  end
  local at, other = {}, {}
  for _, list in pairs(places) do
    for _, p in ipairs(list) do
      for _, st in ipairs(p.steps) do
        if st.op == "flag_set" and neg[st.flag] and not pos[st.flag] then
          if p.kind == "record" then
            at[st.flag] = at[st.flag] or {}
            at[st.flag][p.rid .. "/" .. p.rec] = true
          else
            other[st.flag] = true
          end
        end
      end
    end
  end
  guard_only = {}
  for f, by in pairs(at) do
    local n = 0
    for _ in pairs(by) do n = n + 1 end
    if n > 1 and not other[f] then guard_only[f] = true end
  end
  guard_of = places
  return guard_only
end

-- Would the step still change something?
local function live(st, rid)
  local here = G.code and G.code.rid == rid
  if st.op == "flag_set" then return not vm.flag(st.flag) and not guard_flags()[st.flag] end
  if st.op == "flag_clear" then return vm.flag(st.flag) end
  if st.op == "job_set" then return vm.job_get(st.job) ~= st.state end
  if st.op == "battle_once" then return not vm.flag(st.flag) end
  if st.op == "store" then return st.value == nil or r8(st.addr) ~= st.value end
  if st.op == "give" then return not G.items.has(st.arg) end
  if st.op == "take" then return G.items.has(st.arg) end
  if st.op == "join" then return not in_party(st.arg) end
  if st.op == "leave" then return in_party(st.arg) end
  if st.op == "show" then
    return st.obj > 0 and (not here or st.obj < G.field.count())      -- (0: the player)
  end
  return true                       -- battles
end

-- The scene's own event numbers (ds:0x430..0x435) and its room ([6] / [7]) change while
-- the player walks about in it: they do not keep a place from being the one to go to.
local function passing(t)
  return t.kind == "mem" and (t.addr >= 0x430 and t.addr < 0x436 or t.addr == 6 or t.addr == 7)
end

local function hold_lasting(ts, rid)
  for _, t in pairs(ts) do
    if not passing(t) and not (t.kind == "flag" and t.flag < LOCAL_FLAGS) and not holds(t, rid) then
      return false
    end
  end
  return true
end

local function place_active(p)
  for _, t in pairs(p.terms) do
    if not passing(t) and not holds(t, p.rid) then return false end
  end
  for _, st in ipairs(p.steps) do
    if live(st, p.rid) then return true end
  end
  return false
end

-- Worked out again when the scene, its room or the state (ds:0x420..0xAFF) has changed:
-- targets and the plans of scenes.
local state_key, state_cache = nil, {}
local function cached()
  local key = mem.read(0x420, 0xb00 - 0x420) .. (G.code and G.code.rid or 0)
  if G.room_based then key = key .. "/" .. r8(7) * 16 + r8(6) end
  if state_key ~= key then state_key, state_cache = key, { plans = {} } end
  return state_cache
end

local find_targets

-- The entrance by which the scene of place t is entered for it to be met (its script asks
-- for ds:0x19, the entrance last used), or nil: any.
local function entrance_of(t)
  for _, u in pairs(t.terms or {}) do
    if u.kind == "mem" and u.addr == 0x19 and u.pos then return u.value end
  end
  return nil
end

-- Place t is met only on arriving by an entrance no exit is walked to: a script of another
-- scene takes the player there (an event an exit record starts too), so it is not a place to
-- go to (job 35: B#3 by entrance 3, where the talk with the doctor in J#78 ends). A script
-- taking him on within one place (the ring's teleport in the cave J#176 / J#191, job 124) is
-- a way through it.
local function carried_to(t)
  local en = entrance_of(t)
  if not en then return false end
  for _, list in pairs(graph) do
    for _, e in ipairs(list) do
      if e.to == t.rid and e.entrance == en and not e.event then return false end
    end
  end
  for rid, list in pairs(links) do
    for _, l in ipairs(list) do
      if l.to == t.rid and l.entrance == en and scene_place[rid] == scene_place[t.rid] then return false end
    end
  end
  return true
end

local entered_now

-- Targets of the job taken now: list of places / agency spots (each with rid), and why
-- (report, taken, needs = places that make a place of the job possible, unknown, none).
function M.targets()
  local c = cached()
  if not c.targets then
    local all, why = find_targets()
    -- nothing found in the scene played: its own flags and event numbers, which change while
    -- the player is in it, taken as in any other scene (job 121: the bust still to be got
    -- when the keeper of its stand in J#183 has been talked to first)
    if why == "unknown" then all, why = find_targets(true) end
    local go = {}
    for _, t in ipairs(all) do
      if not carried_to(t) then go[#go + 1] = t end
    end
    -- those a script takes the player to only when there is no other
    c.targets, c.why = #go > 0 and go or all, why
  end
  return c.targets, c.why
end

-- Objects standing in scene rid as entering it now would leave them (its init and after-
-- load scripts run on a copy of the state, as the map browser sets a scene up; in a room
-- scene the room-enter script of each room the object is placed in): obj -> list of its
-- places { x, y, room }. The current scene: the objects as they are; in a room scene those
-- are the people of the room played only, so the other rooms are entered on the copy.
local function present_in(rid)
  local c = cached()
  c.present = c.present or {}
  if c.present[rid] then return c.present[rid] end
  local set = {}
  local function stands(k, room)
    set[k] = set[k] or {}
    table.insert(set[k], { x = r8(obj_addr(k)), y = r8(obj_addr(k) + 1), room = room })
  end
  local here = G.code and G.code.rid == rid
  local cur_room = here and G.room_based and r8(7) * 16 + r8(6) or nil
  if here then
    for k = 1, G.field.count() - 1 do
      if r8(obj_addr(k) + 0xc) & 0x80 == 0 then stands(k, cur_room) end
    end
    if not cur_room then
      c.present[rid] = set
      return set
    end
  end
  local s, code = scene_code(rid)
  if not s then c.present[rid] = set; return set end
  local all = mem.read(0, 0x10000)
  pcall(function()
    local b = code.b
    local function hdr(k) return b[2 * k] | b[2 * k + 1] << 8 end
    local n = hdr(11)
    if not here then
      mem.w8(0x420, n)
      local ot = hdr(10)
      for k = 1, n - 1 do
        local a, p = obj_addr(k), ot + 6 * (k - 1)
        for i = 0, 15 do mem.w8(a + i, 0) end
        mem.w8(a, b[p]); mem.w8(a + 1, b[p + 1]); mem.w8(a + 2, b[p + 2])
        mem.w8(a + 4, b[p + 3]); mem.w8(a + 5, b[p + 4]); mem.w8(a + 3, b[p + 3] & 6)
        mem.w8(a + 0xc, b[p + 5])
      end
      for a = 0x430, 0x435 do mem.w8(a, 0) end
      mem.w8(0x2a, 0)
      for k = 0, 4 do mem.w16(8 + 2 * k, hdr(k)) end
      mem.w16(0x12, rid)
      mem.w8(0x19, 0)
      mem.w8(0x1f6a, 1)
      vm.setup_run(code, hdr(7), 0x20, 20000)
      mem.w8(0x1f6a, 0)
      vm.setup_run(code, hdr(8), 0x20, 20000)
    end
    if hdr(1) == 0 then
      for k = 1, n - 1 do
        if r8(obj_addr(k) + 0xc) & 0x80 == 0 then stands(k) end
      end
      return
    end
    local after = mem.read(0, 0x2002)
    local rt = res.get(hdr(1))
    for i = 0, 255 do
      local sc = rt and #rt >= 2560 and rt:byte(i * 10 + 1)
      if sc and sc & 0x80 == 0 and i ~= cur_room then
        mem.write(0, after)
        local sx, sy = (sc & 3) * 32, (sc >> 2 & 7) * 16
        mem.w8(6, i % 16); mem.w8(7, i // 16)
        mem.w8(0, sx); mem.w8(1, sy); mem.w8(2, sx); mem.w8(3, sx); mem.w8(4, sy); mem.w8(5, sy)
        for k = 1, n - 1 do mem.w8(obj_addr(k) + 0xc, r8(obj_addr(k) + 0xc) | 0x80) end
        vm.setup_run(code, hdr(18), 0x20, 20000)
        for k = 1, n - 1 do
          local a = obj_addr(k)
          local x, y = r8(a), r8(a + 1)
          if r8(a + 0xc) & 0x80 == 0 and x >= sx and x < sx + 32 and y >= sy and y < sy + 16 then
            stands(k, i)
          end
        end
      end
    end
  end)
  mem.write(0, all)
  c.present[rid] = set
  return set
end

-- A person to talk to (or an object acting) is a place only where he stands now.
local function person_there(p)
  if p.kind ~= "talk" and p.kind ~= "anim" then return true end
  return present_in(p.rid)[p.obj] ~= nil
end

-- Setter g of a flag in the scene played, held back by a flag of the scene's own not set
-- (set again on each entering): the places of the scene that set it now, in turn (job 142:
-- C#41's spot where the load is put down sets flag 0xE54 only after a talk to the one
-- handing it over has set scene flag 0x25), else g.
local function through_local(g, depth)
  depth = depth or 0
  if depth >= 3 or not (G.code and G.code.rid == g.rid) then return { g } end
  local out, held = {}, false
  for _, t in pairs(g.terms) do
    if t.kind == "flag" and t.flag < LOCAL_FLAGS and t.pos and not holds(t, g.rid) then
      held = true
      for _, q in ipairs(local_setters[g.rid] and local_setters[g.rid][t.flag] or {}) do
        if hold_lasting(q.terms, q.rid) then
          for _, r in ipairs(through_local(q, depth + 1)) do out[#out + 1] = r end
        end
      end
    end
  end
  if not held or #out == 0 then return { g } end
  return out
end

-- A record waiting only for flags of the scene's own that its script sets on entering a room
-- (job 56: J#84's chest with the necklace asks for scene flag 4, set on entering its room).
local function room_opens(p)
  if p.kind ~= "record" or not hold_lasting(p.terms, p.rid) then return false end
  for _, t in pairs(p.terms) do
    if t.kind == "flag" and t.flag < LOCAL_FLAGS and not holds(t, p.rid) then
      local by_room = false
      for _, g in ipairs(t.pos and local_setters[p.rid] and local_setters[p.rid][t.flag] or {}) do
        if g.kind == "scene" and g.word == 18 and hold_lasting(g.terms, g.rid) then by_room = true end
      end
      if not by_room then return false end
    end
  end
  for _, st in ipairs(p.steps) do
    if live(st, p.rid) then return true end
  end
  return false
end

-- job -> scene of its chest and the flag set by taking the thing out: 39 the report (then
-- J#110), 75 the herb (then the woman in J#100)
local EMPTIED = { [39] = { scene = "J#82", flag = 0xc3 }, [75] = { scene = "J#83", flag = 0xc2 } }

function find_targets(loose)
  local j = r8(0x8df)
  if j == 0 then return {}, "none" end
  M.analysis()
  local st = vm.job_get(j)
  if st == 3 then
    -- reported at an agency whose board its keeper's script reaches now
    local _, _, agencies = G.questbook.jobs()
    local open = {}
    local out = {}
    for _, sp in ipairs(M.agency_spots()) do
      if open[sp.ai] == nil then
        local ag = agencies[sp.ai]
        open[sp.ai] = vm.dry_board(ag.code, ag.start, 0x20, 4000) ~= nil
      end
      if open[sp.ai] then out[#out + 1] = sp end
    end
    return out, "report"
  end
  if st ~= 2 then return {}, "none" end
  local list = places[j] or {}
  local spots, scenes = {}, {}
  -- people of scene-wide places who are talked to for the job as well: the talk says whether
  -- there is something left with them (job 124: the keeper in J#181), while there are other
  -- places
  local talked, aside = {}, {}
  for _, p in ipairs(list) do
    if p.kind == "talk" then talked[p.rid .. "/" .. p.obj] = true end
  end
  local function only_talked(p)
    if p.kind ~= "scene" then return false end
    for _, st in ipairs(p.steps) do
      if live(st, p.rid) and not (st.op == "show" and talked[p.rid .. "/" .. st.obj]) then return false end
    end
    return true
  end
  for _, p in ipairs(list) do
    if not p.broker and (place_active(p) or j == 56 and room_opens(p)) and person_there(p) then
      if only_talked(p) then aside[#aside + 1] = p
      elseif p.kind == "scene" then scenes[#scenes + 1] = p else spots[#spots + 1] = p end
    end
  end
  -- a cave whose chest is shown opened too is done with once what the job asks for is taken
  -- out of it: on to the scene that ends the job
  local emptied = EMPTIED[j]
  if emptied and vm.flag(emptied.flag) then
    local kept, cave = {}, res.id(emptied.scene)
    for _, p in ipairs(scenes) do
      if p.rid ~= cave then kept[#kept + 1] = p end
    end
    scenes = kept
  end
  -- job 29: of J#105's three chests only the one with the harp, whose record ends the job
  if j == 29 then
    local ends = {}
    for _, p in ipairs(spots) do
      for _, st in ipairs(p.steps) do
        if st.op == "job_set" and st.job == j and st.state == 3 then ends[p.rid] = p end
      end
    end
    local kept = {}
    for _, p in ipairs(spots) do
      if not ends[p.rid] or ends[p.rid] == p then kept[#kept + 1] = p end
    end
    spots = kept
    -- J#105 and J#78 are each two parts with no way between them on foot; J#104 has an exit
    -- to both. In the part without the harp (J#105 come into by entrance 1, J#78 by 2 or 3)
    -- the way is back to J#104
    local at, en = G.code and res.tag(G.code.rid), r8(0x19)
    if at == "J#105" and en == 1 or at == "J#78" and (en == 2 or en == 3) then
      for i, p in ipairs(spots) do
        if ends[p.rid] == p then
          spots[i] = { rid = res.id("J#104"), tag = "J#104", kind = "scene", terms = {}, steps = {} }
        end
      end
    end
  end
  -- a spot that only shows people talked to for the job (their talk says whether something
  -- is left with them) only while no spot does more (job 0x93 of the restored scenario:
  -- E#12's board shows Gim again after he has told his part, while the bridge is the way on)
  local doing = {}
  for _, p in ipairs(spots) do
    for _, st in ipairs(p.steps) do
      if live(st, p.rid) and not (st.op == "show" and talked[p.rid .. "/" .. st.obj]) then
        doing[#doing + 1] = p
        break
      end
    end
  end
  if #doing > 0 then spots = doing end
  -- one of several spots doing the same, which one decided by a flag set out of sight (job
  -- 125: the stone found at whichever of J#54's three dig spots flags 0x42E..0x430 name):
  -- every one of them not done yet, the deciding flags (asked for as set, by one spot only)
  -- left out
  local function step_sig(p)
    local t = {}
    for _, st in ipairs(p.steps) do t[#t + 1] = st.op .. ":" .. tostring(st.flag or st.arg or st.job) end
    table.sort(t)
    return table.concat(t, ",")
  end
  local put_spot = {}
  for _, p in ipairs(spots) do put_spot[p.rid .. "/" .. p.kind .. "/" .. tostring(p.rec or p.obj or p.word)] = true end
  for i = 1, #spots do
    local p = spots[i]
    if p.kind == "record" then
      local sig = step_sig(p)
      for _, q in ipairs(list) do
        if not put_spot[q.rid .. "/record/" .. tostring(q.rec)] and q.kind == "record" and q.rid == p.rid
          and q.rec ~= p.rec and step_sig(q) == sig then
          local ok, decided = true, false
          for k, t in pairs(q.terms) do
            if not holds(t, q.rid) then
              if t.kind == "flag" and t.pos and t.flag >= LOCAL_FLAGS and not p.terms[k] then decided = true
              else ok = false end
            end
          end
          if ok and decided then
            local lv = false
            for _, st in ipairs(q.steps) do if live(st, q.rid) then lv = true end end
            if lv then put_spot[q.rid .. "/record/" .. tostring(q.rec)] = true; spots[#spots + 1] = q end
          end
        end
      end
    end
  end
  -- an item the spots ask to be held, taken by a scene's own script in another scene where
  -- an event run only while the job is under way starts on entering: that event first (job 41: Garcia's goods taken by the
  -- scorpion princess in J#93 on the way to Garden Hill)
  local first, put_first = {}, {}
  for _, p in ipairs(spots) do
    for _, t in pairs(p.terms) do
      if t.kind == "item" and t.pos then
        for _, g in ipairs(takers[t.item] or {}) do
          if g.rid ~= p.rid and (g.kind == "scene" or g.kind == "anim") and hold_lasting(g.terms, g.rid) then
            for _, q in ipairs(scenes) do
              local mine = false
              for _, u in pairs(q.terms) do
                if (u.kind == "state" or u.kind == "taken") and u.job == j then mine = true end
              end
              if q.rid == g.rid and mine and (q.word == 7 or q.word == 18) and not put_first[q] then
                put_first[q] = true
                first[#first + 1] = q
              end
            end
          end
        end
      end
    end
  end
  if #first > 0 then spots = first end
  -- a scene's own scripts (an event on entering, a battle's end) only while no person or
  -- record is left to go to
  if #spots > 0 then return spots, "taken" end
  -- places of the job held back only by items not held or flags (not the scene's own)
  -- that some other script gives or sets: those of them with the fewest such terms, and
  -- the places where those terms are made to hold now
  -- the terms of place p not holding now, each one some script makes hold: nil when one
  -- is not such a term (loose: the scene's own flags, event numbers and room left out)
  local function needs_of(p)
    local need = {}
    for k, t in pairs(p.terms) do
      if not holds(t, p.rid)
        and not (loose and (passing(t) or t.kind == "flag" and t.flag < LOCAL_FLAGS)) then
        if (t.kind == "item" and t.pos or t.kind == "flag" and t.flag >= LOCAL_FLAGS) and setters[k] then
          need[#need + 1] = k
        else
          return nil
        end
      end
    end
    table.sort(need)
    return need
  end
  -- the script making up an agency's board (it looks at the job taken to post others or not)
  -- is nothing to do for the job (job 77: D#0's board in the last chapter)
  local function at_board(p)
    for _, sp in ipairs(M.agency_spots()) do
      if sp.rid == p.rid and sp.kind == p.kind and (sp.rec or sp.obj) == (p.rec or p.obj) then return true end
    end
    return false
  end
  local blocked = {}
  for _, p in ipairs(list) do
    local lv = false
    for _, st in ipairs(p.steps) do if live(st, p.rid) then lv = true end end
    if lv and not at_board(p) then
      local need = needs_of(p)
      if need and #need > 0 then blocked[#blocked + 1] = need end
    end
  end
  table.sort(blocked, function(a, b) return #a < #b end)
  local seen = {}
  -- the setters of term k that can set it now; a setter held back itself by such terms:
  -- theirs in turn (job 6: the flag of the stone accepted is set by the mine office's
  -- record once a stone is brought, given at any of J#54's three spots not dug yet)
  local function setters_now(k, depth, out, met)
    met = met or {}
    if met[k] then return out end
    met[k] = true
    local n0, held = #out, {}
    for _, g in ipairs(setters[k] or {}) do
      if not g.broker then
        local lv = false
        for _, st in ipairs(g.steps) do if live(st, g.rid) then lv = true end end
        if lv then
          if hold_lasting(g.terms, g.rid) then out[#out + 1] = g else held[#held + 1] = g end
        end
      end
    end
    -- none can set it now: what holds those back, when depth allows
    if #out == n0 and depth < 3 then
      for _, g in ipairs(held) do
        local need = needs_of(g)
        if need then
          for _, k2 in ipairs(need) do setters_now(k2, depth + 1, out, met) end
        end
      end
    end
    return out
  end
  local level
  for _, need in ipairs(blocked) do
    if level and #need > level and #spots > 0 then break end
    level = #need
    for _, k in ipairs(need) do
      for _, g in ipairs(setters_now(k, 0, {})) do
        if not seen[g] then
          do
            seen[g] = true
            if g.kind ~= "scene" then
              -- a place setting a flag of the scene asked for: the people setting it there
              -- now, else the place itself
              local by = {}
              for _, q in ipairs(through_local(g)) do
                if q ~= g and not seen[q] and q.kind ~= "scene" and person_there(q) then
                  seen[q] = true
                  by[#by + 1] = q
                end
              end
              if #by == 0 and person_there(g) then by[1] = g end
              for _, q in ipairs(by) do
                -- one place (record, talker) once, whichever of its scripts' ways it is
                local key = q.rid .. "/" .. q.kind .. "/" .. tostring(q.rec or q.obj or q.word)
                if not seen[key] then seen[key] = true; spots[#spots + 1] = q end
              end
            else
              -- made by an event of the scene's every-frame script: where it is started; no
              -- start known (nor one held back), the scene itself (job 88: Belwood's script
              -- that has the young man found, J#114)
              local starts, held_back = M.starts_of(g, j, true)
              for _, t in ipairs(starts) do
                local key = t.rid .. "/" .. t.kind .. "/" .. tostring(t.rec or t.obj or t.word)
                  .. "/" .. tostring(t.x) .. "," .. tostring(t.y)
                if not seen[t] and not seen[key] and hold_lasting(t.terms, t.rid) then
                  seen[t] = true
                  seen[key] = true
                  spots[#spots + 1] = t
                end
              end
              if #starts == 0 and not held_back and not seen[g.rid] then
                seen[g.rid] = true
                spots[#spots + 1] = g
              end
            end
          end
        end
      end
    end
  end
  if #spots > 0 then return spots, "needs" end
  -- an event of the scene's every-frame script: where it is started; the scene itself only
  -- when no start of it is known. An event whose starts are all known not to hold now does
  -- not run now (job 74: D#14's frame script ends the job under event 0x3A, started from
  -- Anita's talk only once flag 0x76 is set by the battle in J#113)
  local out, put = {}, {}
  local acting, waiting = false, {}
  local idle, hand_over = {}, false      -- index in out -> only shows people or fights
  for _, p in ipairs(#scenes > 0 and scenes or aside) do
    local starts, held_back = M.starts_of(p, nil, true)
    local shows_only, does_more, ends = true, false, false
    for _, st in ipairs(p.steps) do
      if live(st, p.rid) and st.op ~= "show" then
        shows_only = false
        if st.op ~= "battle_once" then does_more = true end
        if st.op == "job_set" and st.job == j and st.state == 3 then ends = true end
      end
    end
    local n = #out
    for _, g in ipairs(starts) do
      if hold_lasting(g.terms, g.rid) and not put[g] and entered_now(g) then
        put[g] = true
        out[#out + 1] = g
      end
    end
    if #starts == 0 and not held_back then out[#out + 1] = p end
    for i = n + 1, #out do
      if not does_more then idle[i] = true
      elseif ends and out[i].kind ~= "scene" then
        for _, t in pairs(out[i].terms) do
          if t.kind == "item" and t.pos and holds(t, out[i].rid) then hand_over = true end
        end
      end
    end
    if not shows_only then
      if #out > n then acting = true else waiting[#waiting + 1] = p end
    end
  end
  -- only people shown while the event that ends the job waits for a flag: where that flag
  -- is set, when it can be now (job 98: J#162 ends the job on entering the first room once
  -- the battle with Garcia's guards beyond the couple at the entrance has set flag 0xA2C)
  if not acting and #waiting > 0 then
    local need = {}
    for _, p in ipairs(waiting) do
      local starts, _, blocked = M.starts_of(p, j, false, true)
      for _, list in ipairs({ starts, blocked or {} }) do
        for _, g in ipairs(list) do
          for k, t in pairs(g.terms) do
            if t.kind == "flag" and t.flag >= LOCAL_FLAGS and not holds(t, g.rid) and setters[k] then need[k] = true end
          end
        end
      end
    end
    -- where a flag asked for is set: the starts of its scene's event that hold now; starts
    -- held back in turn by flags not set yet, where those are set (job 124: the scene with
    -- Dolk in J#176 only after the battle there that sets flag 0xC28)
    local found, seen = {}, {}
    local function set_where(need, depth)
      local more = {}
      for k in pairs(need) do
        for _, g in ipairs(setters[k]) do
          if not seen[g] and not g.broker and g.kind == "scene" and hold_lasting(g.terms, g.rid) then
            seen[g] = true
            for _, t in ipairs(M.starts_of(g, j, true, true)) do
              if not seen[t] then
                seen[t] = true
                if hold_lasting(t.terms, t.rid) then
                  found[#found + 1] = t
                else
                  for k2, u in pairs(t.terms) do
                    if u.kind == "flag" and u.flag >= LOCAL_FLAGS and not holds(u, t.rid) and setters[k2]
                      and not need[k2] then
                      more[k2] = true
                    end
                  end
                end
              end
            end
          end
        end
      end
      if #found == 0 and next(more) and depth < 3 then set_where(more, depth + 1) end
    end
    set_where(need, 0)
    if #found > 0 then return found, "needs" end
  end
  -- rooms that only show something or have a battle of their own are left out once the item
  -- asked for is held and a person or record takes it to end the job (job 56: J#84's chests
  -- and monsters, the necklace got)
  if hand_over then
    local kept = {}
    for i, t in ipairs(out) do if not idle[i] then kept[#kept + 1] = t end end
    out = kept
  end
  return out, #out > 0 and "taken" or "unknown"
end

-- Where the event of scene-wide place p is started (triggers with a place: a room, people
-- shown, a talker or record), back through the every-frame script's own chains of events
-- (a store made under another event number). Starts whose terms name the job (its state or
-- its being taken) come first; others only when there is none such.
-- now: an event number a script stored over the one it ran under (the steps after it see
-- the new number) is followed only when the one it ran under can be started now: some store
-- of it holds (hold_lasting), and so on back through the numbers that store ran under
-- (job 75: J#100's frame script ends the job under event 26, reached from event 24 only
-- once flag 0xC2 is set in J#83). The second result is true when a start was left out so.
local function event_term(t)
  return t and t.kind == "mem" and t.pos and t.addr >= 0x430 and t.addr < 0x436
end

local function can_start(rid, t, seen)
  local k = term_key(t)
  if seen[k] ~= nil then return seen[k] end
  seen[k] = false
  for _, g in ipairs(triggers[rid] and triggers[rid][k] or {}) do
    if hold_lasting(g.terms, rid) then
      local ok = true
      for _, u in pairs(g.terms) do
        local e = u.stored and u.from or not u.stored and u
        if e and e ~= t and event_term(e) and not can_start(rid, e, seen) then ok = false break end
      end
      if ok then seen[k] = true return true end
    end
  end
  return false
end

-- Place t met only on coming in by one entrance: some exit or script leads in by it now (or
-- the player came in by it). Job 88: Barroa's entering script ends the job only for the
-- party coming by entrance 3, J#114's way down taken once the young man is found.
function entered_now(t)
  local en = entrance_of(t)
  if not en then return true end
  if G.code and G.code.rid == t.rid and r8(0x19) == en then return true end
  for from, list in pairs(graph) do
    for _, e in ipairs(list) do
      if e.to == t.rid and e.entrance == en and from ~= t.rid and hold_lasting(e.terms, from) then return true end
    end
  end
  for from, list in pairs(links) do
    for _, l in ipairs(list) do
      if l.to == t.rid and l.entrance == en and from ~= t.rid and hold_lasting(l.terms, from) then
        -- a script run under an event number: when that event can start now
        local ok = true
        for _, u in pairs(l.terms) do
          if event_term(u) and not can_start(from, u, {}) then ok = false; break end
        end
        if ok then return true end
      end
    end
  end
  return false
end

function M.starts_of(p, job, now, cleared)
  job = job or p.job
  local mine, others, seen, deeper, blocked = {}, {}, {}, {}, {}
  -- starts with no place of their own (a script on entering the scene): those not holding
  -- now, and whether one does
  local shut, open = false, false
  local held_back = false
  local runs = {}
  local function names_job(ts)
    for _, t in pairs(ts) do
      if (t.kind == "state" or t.kind == "taken") and t.job == job then return true end
    end
    return false
  end
  local function chained(ts)
    for _, t in pairs(ts) do
      if event_term(t) then return true end
    end
    return false
  end
  local loose = false
  local function from(ts)
    for k, t in pairs(ts) do
      if cleared and event_term(t) and t.stored and t.value == 0 and t.from then
        -- the number cleared (no event) by a script run under another: where that one starts
        from({ [term_key(t.from)] = t.from })
      elseif event_term(t) then
        if now and t.stored and t.from and not can_start(p.rid, t.from, runs) then
          -- (no script starting it read at all, as the scene's item script (header w5) is
          -- not: not known, rather than held back; job 92, the key used in J#128)
          local fk = term_key(t.from)
          if triggers[p.rid] and triggers[p.rid][fk] and #triggers[p.rid][fk] > 0 then held_back = true end
        else
          -- cleared by a script run under another number: where that one starts, and the
          -- scripts clearing the number (J#179: the thieves met under the room-enter events);
          -- an item use only through those clearing it under that number (job 92: the crown
          -- given after the key used in J#128 has cleared event 30, not the package of event 50)
          local under = t.stored and t.value == 0 and t.from and term_key(t.from)
          if under and triggers[p.rid] and #(triggers[p.rid][under] or {}) > 0 then
            from({ [under] = t.from })
          end
          do
            for _, g in ipairs(triggers[p.rid] and triggers[p.rid][k] or {}) do
              -- an item used, reached only through a script clearing the number under
              -- another one: not a start
              local ok = not (loose and g.kind == "item")
              if ok and not seen[g] and chained(g.terms) and not (g.x or g.shown)
                and not hold_lasting(g.terms, g.rid) then
                -- a script on the way that does not run now (a flag not set yet): no further
                seen[g] = true
                blocked[#blocked + 1] = g
              elseif ok and not seen[g] then
                seen[g] = true
                if names_job(g.terms) then
                  if g.x or g.shown then mine[#mine + 1] = g
                  elseif chained(g.terms) then deeper[#deeper + 1] = g end
                elseif chained(g.terms) then
                  local was = loose
                  if under and g.terms[under] == nil then loose = true end
                  from(g.terms)
                  loose = was
                elseif g.x or g.shown then
                  others[#others + 1] = g
                end
                if not chained(g.terms) and not (g.x or g.shown) then
                  if hold_lasting(g.terms, g.rid) then open = true else shut = true end
                end
              end
            end
          end
        end
      end
    end
  end
  from(p.terms)
  -- none found: on from the scripts of the job with no place of their own that other
  -- event numbers run (job 88: Belwood's young man shown after the room-enter event's chain)
  if #mine == 0 and #others == 0 then
    local list = deeper
    deeper = {}
    for _, g in ipairs(list) do from(g.terms) end
  end
  -- none found, a script on the way held back by its own terms: the event does not run now
  -- (job 124: J#191's frame script ends the job only after flag 0xC2B, set by Dolk's talk in
  -- J#176); the third result, those scripts
  -- or started only on entering the scene under terms not met yet (job 100: J#151 ends it on
  -- coming in once the child has been won over in J#158, flag 0xA23); those are not in the
  -- third result: what comes first there is still shown (job 39: the informant in J#82, not
  -- the chest he gives the key of)
  if #mine == 0 and #others == 0 and (#blocked > 0 or shut and not open) then held_back = true end
  return #mine > 0 and mine or others, held_back, blocked
end

-- People met only during a job who take the player to another scene by their talk: no way
-- on. C#41: the two children of job 70; E#12, F#5: the teacher of jobs 67 and 123.
local JOB_PEOPLE = { ["C#41"] = { 14, 15 }, ["E#12"] = { 8 }, ["F#5"] = { 16 } }
local job_people_of
local function job_people()
  if not job_people_of then
    job_people_of = {}
    for tag, list in pairs(JOB_PEOPLE) do
      local set = {}
      for _, k in ipairs(list) do set[k] = true end
      job_people_of[res.id(tag)] = set
    end
  end
  return job_people_of
end

-- Shortest ways (in scene changes) from scene `from`: dist[rid], first[rid] = the first
-- step on the way, { to } (an exit) or { to, link } (with use_links: an op 14 of another
-- script), prev[rid] = { node before, its step, the exit or link }. hold(terms, rid): the
-- terms test. part[e] = arrival area (arrival_area): the exit or link e comes into that part
-- of its scene only, a node of its own (the area) left by the exits met there; dist of the
-- scene is that of the other ways in. A step into a warp maze comes into its arrival area
-- (split_area), but not into a scene of whole[].
local area_touch
local split_area, player_area
local function ways(from, hold, use_links, part, whole)
  local out_of_count = job_people()
  local dist, first, prev = { [from] = 0 }, {}, {}
  local queue, head = { from }, 1
  while head <= #queue do
    local a = queue[head]; head = head + 1
    local rid = type(a) == "table" and a.rid or a
    local function go(e, link)
      local node = part[e] or not whole[e.to] and split_area(e, rid) or e.to
      if dist[node] == nil and hold(e.terms, rid) then
        local hop = { to = e.to, link = link and e or nil }
        dist[node] = dist[a] + 1
        first[node] = a == from and hop or first[a]
        prev[node] = { a, hop, e }
        queue[#queue + 1] = node
      end
    end
    if a == rid and not (a == from and type(from) == "table") then
      for _, e in ipairs(graph[a] or {}) do go(e) end
    else
      local items = {}
      for item in pairs(area_touch(a)) do items[#items + 1] = item end
      table.sort(items, function(x, y) return x.p < y.p end)
      for _, item in ipairs(items) do
        for _, e in ipairs(item.edges) do go(e) end
      end
    end
    for _, l in ipairs(use_links and links[rid] or {}) do
      if l.to ~= rid and not (l.sited and warp_maze[rid])
        and not (out_of_count[rid] and (l.kind == "talk" or l.kind == "anim") and out_of_count[rid][l.obj]) then
        go(l, true)
      end
    end
  end
  return dist, first, prev
end

-- Do the conditions of an exit of lua/exit_spots.lua hold (a lid opened, the key of a seal)?
local function spot_open(spots)
  return not (spots and (spots.flag and not vm.flag(spots.flag) or spots.item and not G.items.has(spots.item)))
end

-- The scenes the player can come to now from scene `from`, by the exits and the op 14 of
-- other scripts as the flags stand: rid -> true. The map browser's list (lua/mapview.lua)
-- leaves the others out: the scenes of an event that is over or not due, the versions of a
-- map for another part of the story (코르나), what lies behind a lid or a seal still shut
-- (the conditions of lua/exit_spots.lua). What changes on the way counts once something in
-- the scenes come to can bring it about: a scene flag some script there sets, an event
-- number (ds:0x430..0x435) some script there stores (one no script stores is a count, and
-- holds), the entrance come in by, an item a script there gives or, given by none, a shop
-- sells (the ticket of the ferry, 0xAB).
function M.reachable(from)
  M.ready()
  local c = cached()
  c.reachable = c.reachable or {}
  local set = c.reachable[from]
  if set then return set end
  set = { [from] = true }
  local out_of_count = job_people()
  local entered, on, order = { [from] = { [r8(0x19)] = true } }, { [from] = {} }, { from }
  local got, asking, again = {}, {}, nil
  local met
  local function to_get(item)
    local list = setters["i" .. item .. "+"]
    if not list or got[item] then return true end
    for _, g in ipairs(list) do
      if on[g.rid] and not asking[item] then
        asking[item] = true
        local ok = met(g.terms, g.rid)
        asking[item] = nil
        if ok then got[item] = true; again = true; return true end
      end
    end
    return false
  end
  function met(ts, rid)
    local here = G.code and G.code.rid == rid
    for _, t in pairs(ts) do
      local u = t.stored and t.from or not t.stored and t
      if t.kind == "item" and t.pos then
        if not G.items.has(t.item) and not to_get(t.item) then return false end
      elseif not passing(t) and not (t.kind == "flag" and t.flag < LOCAL_FLAGS) and not holds(t, rid) then
        return false
      end
      if event_term(u) and u.value ~= 0 then
        local k = term_key(u)
        if triggers[rid] and triggers[rid][k] and not on[rid][k] and not (here and r8(u.addr) == u.value) then
          return false
        end
      elseif t.kind == "flag" and t.pos and t.flag < LOCAL_FLAGS then
        if local_setters[rid] and local_setters[rid][t.flag] and not on[rid][t.flag]
          and not (here and vm.flag(t.flag)) then
          return false
        end
      elseif t.kind == "mem" and t.addr == 0x19 and t.pos and not entered[rid][t.value] then
        return false
      end
    end
    return true
  end
  local function go(e)
    local by = entered[e.to]
    if not by then
      by = {}
      entered[e.to], on[e.to], set[e.to] = by, {}, true
      order[#order + 1] = e.to
    end
    if e.entrance and not by[e.entrance] then by[e.entrance] = true; again = true end
  end
  local function start(rid, lists)
    for k, list in pairs(lists or {}) do
      for _, g in ipairs(not on[rid][k] and list or {}) do
        if met(g.terms, rid) then on[rid][k] = true; again = true; break end
      end
    end
  end
  repeat
    again = false
    local i = 1
    while i <= #order do
      local rid = order[i]
      i = i + 1
      start(rid, triggers[rid])
      start(rid, local_setters[rid])
      local spots = exit_spots[res.tag(rid)] or {}
      for _, e in ipairs(graph[rid] or {}) do
        if spot_open(spots[e.rec]) and met(e.terms, rid) then go(e) end
      end
      for _, l in ipairs(links[rid] or {}) do
        if l.to ~= rid and not (l.sited and warp_maze[rid])
          and not (out_of_count[rid] and (l.kind == "talk" or l.kind == "anim") and out_of_count[rid][l.obj])
          and met(l.terms, rid) then
          go(l)
        end
      end
    end
  until not again
  c.reachable[from] = set
  return set
end

-- The ways from scene `from` to the goal of a guide (make_goal): those of ways(), but a way
-- whose last step comes into a part of the goal's scene that has no place of the goal in it
-- (missed: E#13 holds the inn, entered from E#12, and two houses, entered from E#11) gives
-- way to one coming in elsewhere, through that part or not (D#14 from D#0: out to D#18 and
-- in again). A scene no other way comes into keeps its way.
local missed
local function ways_to(from, goal)
  local c = cached()
  c.ways_to = c.ways_to or {}
  local key = from .. "|" .. goal.key
  local w = c.ways_to[key]
  if w then return w.dist, w.first, w.prev end
  local part = {}
  local into, trusted = {}, {}     -- scene -> the steps into a part of it; scenes keeping theirs
  local dist, first, prev
  -- the goal's scenes are left whole (their parts: missed); the scene played, parted by
  -- warp tiles: from the part the player is in
  local whole = {}
  for _, sp in ipairs(goal.spots) do whole[sp.rid] = true end
  local start = not whole[from] and player_area(from) or from
  while true do
    dist, first, prev = ways(start, goal.hold, goal.links, part, whole)
    local again = false
    for rid, list in pairs(into) do
      if not dist[rid] and not trusted[rid] then
        trusted[rid] = true
        for _, e in ipairs(list) do part[e] = nil end
        again = true
      end
    end
    if not again then
      local best
      for _, sp in ipairs(goal.spots) do
        local d = dist[sp.rid]
        if d and (not best or d < best) then best = d end
      end
      local seen = {}
      for _, sp in ipairs(best and best > 0 and goal.spots or {}) do
        local rid = sp.rid
        if dist[rid] == best and not seen[rid] and not trusted[rid] then
          seen[rid] = true
          local before, e = prev[rid][1], prev[rid][3]
          local a = missed(e, goal, type(before) == "table" and before.rid or before)
          if a then
            part[e] = a
            into[rid] = into[rid] or {}
            table.insert(into[rid], e)
            again = true
          end
        end
      end
    end
    if not again then break end
  end
  c.ways_to[key] = { dist = dist, first = first, prev = prev }
  return dist, first, prev
end
M.ways_to = ways_to

-- The goal of the job taken now (make_goal): the places of its targets.
local function job_goal()
  local c = cached()
  if c.job_goal then return c.job_goal end
  local spots = {}
  for _, t in ipairs(M.targets()) do
    -- a person placed by the scene's scripts: where they have him stand (job 90: Tim in
    -- J#126's left cave, not reached from its right one)
    local at = (t.kind == "talk" or t.kind == "anim") and t.obj and not entrance_of(t)
      and present_in(t.rid)[t.obj]
    if at and #at > 0 then
      for _, o in ipairs(at) do
        spots[#spots + 1] = { rid = t.rid, x = o.x, y = o.y, room = o.room }
      end
      goto next_target
    end
    do
    local sp = { rid = t.rid, whole = t.kind == "scene", entrance = entrance_of(t) }
    -- met by one entrance only, his place is the one that entrance gives him
    if not sp.entrance and t.x and t.x < 0x80 and t.y and t.y < 0x80 then
      sp.x, sp.y, sp.open_x, sp.open_y = t.x, t.y, t.open_x, t.open_y
      if t.rx and t.ry and t.rx < 0x80 and t.ry < 0x80 then sp.room = t.ry * 16 + t.rx end
    end
    spots[#spots + 1] = sp
    end
    ::next_target::
  end
  c.job_goal = M.make_goal(spots, all_hold, false)
  return c.job_goal
end

-- The plan for scene `rid`: { here = { places in it }, next = { scenes entered first on
-- the shortest ways to the nearest targets } }, worked out again when the scene or the
-- state (ds:0x420..0xAFF) has changed.
function M.plan(rid)
  local plan_cache = cached().plans
  local p = plan_cache[rid]
  if p then return p end
  M.analysis()
  local targets, why = M.targets()
  p = { here = {}, next = {}, why = why }
  local dist, first = ways_to(rid, job_goal())
  local best
  local again = {}
  for _, t in ipairs(targets) do
    if t.rid == rid then
      local en = entrance_of(t)
      if en and G.code and G.code.rid == rid and r8(0x19) ~= en then again[en] = true
      else p.here[#p.here + 1] = t end
    end
    local d = dist[t.rid]
    if d and d > 0 and (not best or d < best) then best = d end
  end
  if #p.here == 0 and best then
    local seen = {}
    for _, t in ipairs(targets) do
      local to = dist[t.rid] == best and first[t.rid].to
      if to and not seen[to] then
        seen[to] = true
        p.next[#p.next + 1] = to
      end
    end
  end
  if #p.here == 0 and next(again) then
    -- in the scene, but come in by another entrance: out to the scenes leading to that one
    p.next = {}
    local seen = {}
    for _, e in ipairs(graph[rid] or {}) do
      if e.to ~= rid and not seen[e.to] and all_hold(e.terms, rid) then
        for _, back in ipairs(graph[e.to] or {}) do
          if back.to == rid and again[back.entrance] and all_hold(back.terms, e.to) then
            seen[e.to] = true
            p.next[#p.next + 1] = e.to
            break
          end
        end
      end
    end
  end
  p.dist = best
  plan_cache[rid] = p
  return p
end

-- Where an exit record is entered: the cells of its rectangle (an open coordinate: the whole
-- map, or the room's screen, along it) a walker can reach. The walk is the height model of
-- field.lua (probe / can_stand, mask 0x77): a figure two columns wide stands at (x, y, z)
-- when rows y-0..2 are free from z up and there is ground under row y+1 at z-1; a step
-- (8 ways) keeps its height, climbs one or falls. It starts where the player stands (the
-- scene played; in a room scene only within his room) or at the scene's entrances (the map
-- browser); with no start (another room) any cell that can be stood on counts. At the map's
-- edge the rows above are cut off, so a roof or a cliff top there can be stood on as well:
-- only the walk tells the opening the player can come to. Joined cells (8 ways) make one
-- opening, marked at its cell nearest its middle, the biggest first. solid(x, row, h) is the
-- map's (scene.solid for the scene played, preview.solid for the map browser's). nil when
-- no cell is found or the rectangle is a whole map.
local STEPS = { { 0, -1 }, { 1, -1 }, { 1, 0 }, { 1, 1 }, { 0, 1 }, { -1, 1 }, { -1, 0 }, { -1, -1 } }

-- The walk itself is the engine's (src/script.cpp Walk: field.lua probe cs:bcf1, try_step
-- cs:b9ee / bab2, land cs:bdc0) on map `map` = { probe, steps, reach } (the functions of
-- `scene` or `preview`), for a standing figure (mask 0x77, both columns): a cell is a place
-- (x, y, z) whose ground is at row y + 1, height z - 1; climbing one height goes a row up
-- (y - 1, z + 1) and a fall lands along the same depth (y + z).
local MASK = 0x77

-- Can a figure stand at (x, y, z) of the map, rows ymin .. ymax - 1?
local function stands_on(map, ymin, ymax)
  local probe = map.probe
  return function(x, y, z)
    local wall, floor = probe(x, y, z, ymin, ymax)
    return wall & MASK == 0 and floor & MASK ~= 0
  end
end

local reach_cache = {}
local PREVIEW, PLAYED = preview, scene
M.PREVIEW = PREVIEW

-- The rectangle of exit record p of scene s: x0, x1, y0, y1, z (nil: any), the room
-- (ry * 16 + rx) and its screen's corner, or nil (a record of every room, a room not in the
-- room table).
local function record_rect(s, p)
  local room = u16s(s, 2) ~= 0
  local q, cx, cy, rkey = p, nil, nil, nil
  if room then
    local rx, ry = s:byte(p + 1), s:byte(p + 2)
    if rx & 0x80 ~= 0 or ry & 0x80 ~= 0 then return nil end
    local rt = res.get(u16s(s, 2))
    local sc = rt and #rt >= 2560 and rt:byte((ry * 16 + rx) * 10 + 1)
    if not sc or sc & 0x80 ~= 0 then return nil end
    cx, cy = (sc & 3) * 32, (sc >> 2 & 7) * 16
    q = p + 2
    rkey = ry * 16 + rx
  end
  local x, y, z, w, h = s:byte(q + 1), s:byte(q + 2), s:byte(q + 3), s:byte(q + 5), s:byte(q + 6)
  w, h = math.max(w, 1), math.max(h, 1)
  local r = { room = rkey, cx = cx, cy = cy, z = z & 0x80 == 0 and z or nil }
  if x & 0x80 ~= 0 then r.x0, r.x1 = cx or 0, cx and cx + 31 or 0x7e else r.x0, r.x1 = x, x + w - 1 end
  if y & 0x80 ~= 0 then r.y0, r.y1 = cy or 0, cy and cy + 15 or 0x4f else r.y0, r.y1 = y, y + h - 1 end
  r.open = x & 0x80 ~= 0 and y & 0x80 ~= 0
  return r
end

local story_event, scene_rides

-- The seeds of a walk, one on an exit record (just come in: J#142's east side) taken on to
-- the places off the records it steps to without the keys that take the player out there:
-- the way out goes off the map and over the wall tops. A seed no such step leaves is kept.
-- Returns the seeds and the places on the records passed.
-- BACK: the keys that lead straight in again, by those that take him out.
local BACK = setmetatable({ [1] = 2, [2] = 1, [4] = 8, [8] = 4 }, { __index = function() return 15 end })
local function seeds_inside(use, stops, map, ...)
  local out, passed = {}, {}
  local function keys_at(x, y, z)
    local on, keys = false, 0
    for _, r in ipairs(stops) do
      if x >= r.x0 and x <= r.x1 and y >= r.y0 and y <= r.y1 and (not r.z or r.z == z) then
        on = true
        keys = keys | (r.fl & 0x2f == 0 and 15 or r.fl & 0x20 == 0 and r.fl & 0x0f or 0)
      end
    end
    return on, keys
  end
  for _, sd in ipairs(use) do
    if not keys_at(sd.x, sd.y, sd.z) then
      out[#out + 1] = sd
    else
      -- the nearest such places only: along the record he might climb the wall tops as well;
      -- straight in first (a step aslant may climb the wall beside the way)
      local got = 0
      for _, straight in ipairs({ true, false }) do
        local ring, seen, n = { sd }, {}, 0
        while #ring > 0 and got == 0 and (n < 4 or not straight) do
          n = n + 1
          local on_record = {}
          for _, c in ipairs(ring) do
            passed[#passed + 1] = c
            local _, keys = keys_at(c.x, c.y, c.z)
            for _, t in ipairs(map.steps((c.z * 128 + c.y) * 128 + c.x, keys, ...)) do
              local k = t // 16
              local d = { x = k % 128, y = k // 128 % 128, z = k // 16384 % 64 }
              if keys_at(d.x, d.y, d.z) then
                if not seen[k] then seen[k] = true; on_record[#on_record + 1] = d end
              elseif not straight or t % 16 & BACK[keys] == t % 16 then
                out[#out + 1] = d
                got = got + 1
              end
            end
          end
          ring = on_record
        end
      end
      if got == 0 then out[#out + 1] = sd end
    end
  end
  return out, passed
end

-- The walk of the player on the played map, taken on through the scene's rides and exits
-- into itself (over a broken bridge, J#125; into another part of the map): the cells reached
-- there are added to got. stops, bounds: as given to map.reach.
local function reach_on(rid, s, got, map, stops, ...)
  local links = {}
  for _, rd in ipairs(scene_rides(rid, s)) do
    if not rd.gap or not rd.gap(map) then links[#links + 1] = { rect = rd.rect, x = rd.x, y = rd.y, z = rd.z } end
  end
  for _, e in ipairs(graph[rid] or {}) do
    local r = e.to == rid and e.p and e.entrance and M.event_hold(e.terms, rid) and record_rect(s, e.p)
    local en = r and not r.open and scene.entrance(e.entrance)
    if en then links[#links + 1] = { rect = r, x = en.x, y = en.y, z = en.z, rel_x = en.rel_x, rel_y = en.rel_y,
                                    part = { en.x_min, math.min(en.x_max + 31, 0x7e), en.y_min, math.min(en.y_max + 15, 0x4f) } } end
  end
  local again = #links > 0
  local stands = stands_on(map, 0, 80)
  while again do
    again = false
    for _, l in ipairs(links) do
      local r = l.rect
      for y = r.y0, r.y1 do
        for x = r.x0, r.x1 do
          for z = r.z or 1, r.z or 63 do
            if got[-((y * 256 + x) * 64 + z) - 1] then
              local tx = (l.x + (l.rel_x and x or 0)) & 0xff
              local ty = (l.y + (l.rel_y and y or 0)) & 0xff
              local tz = (l.z + ((l.rel_x or l.rel_y) and z or 0)) & 0xff
              if tx < 0x7f and ty < 0x50 and tz < 64 and not got[-((ty * 256 + tx) * 64 + tz) - 1]
                and stands(tx, ty, tz) then
                got[-((ty * 256 + tx) * 64 + tz) - 1] = true
                -- in the part of the map come to only (its wall tops may lead on to the next)
                local bx0, bx1, by0, by1, ymin, ymax = ...
                if l.part then
                  bx0, bx1, by0, by1 = table.unpack(l.part)
                end
                local starts = seeds_inside({ { x = tx, y = ty, z = tz } }, stops, map, bx0, bx1, by0, by1, ymin, ymax)
                for k in pairs(map.reach(starts, stops, bx0, bx1, by0, by1, ymin, ymax)) do got[k] = true end
                again = true
              end
            end
          end
        end
      end
    end
  end
end

local function exit_anchors(rid, p, map, seeds, seed_key)
  local s = scene_code(rid)
  if not s then return nil end
  local rr = record_rect(s, p)
  if not rr or rr.open then return nil end
  local cx, cy, rkey = rr.cx, rr.cy, rr.room
  local x0, x1, y0, y1 = rr.x0, rr.x1, rr.y0, rr.y1
  local z = rr.z or 0x80
  -- the exit records of the scene (of this room) that take the player out as the flags
  -- stand now end the walk; one whose terms do not hold, or an event of the story (J#121:
  -- job 70's line across the way to the bridge), is walked over
  local stops, stop_key, stopped = {}, {}, {}
  for _, e in ipairs(graph[rid] or {}) do
    local r = e.p and not stopped[e.p] and record_rect(s, e.p)
    if r and not r.open and r.room == rkey and not story_event(rid, e) and M.event_hold(e.terms, rid) then
      r.fl = s:byte((rkey and e.p + 2 or e.p) + 4)
      stops[#stops + 1] = r
      stopped[e.p] = true
      stop_key[#stop_key + 1] = e.p
    end
  end
  local ymin, ymax = cy or 0, cy and math.min(cy + 16, 80) or 80
  -- the walk's region: the whole map, or the record's room
  local bx0, bx1, by0, by1 = cx or 0, cx and cx + 31 or 0x7e, cy or 0, cy and cy + 15 or 0x4f
  local use = {}
  for _, sd in ipairs(seeds or {}) do
    if sd.x >= bx0 and sd.x <= bx1 and sd.y >= by0 and sd.y <= by1 then use[#use + 1] = sd end
  end
  local got
  if #use > 0 then
    local key = rid .. ":" .. (rkey or "") .. ":" .. table.concat(stop_key, ",") .. ":" .. seed_key
    if seed_key == "hero" and reach_cache.hero_rid ~= rid then
      -- the player's walks: of the scene he is in only
      for k in pairs(reach_cache) do
        if type(k) == "string" and k:sub(-5) == ":hero" then reach_cache[k] = nil end
      end
      reach_cache.hero_rid = rid
    end
    got = reach_cache[key]
    if not got or (seed_key == "hero" and not got[-((use[1].y * 256 + use[1].x) * 64 + use[1].z) - 1]) then
      local starts, passed = seeds_inside(use, stops, map, bx0, bx1, by0, by1, ymin, ymax)
      got = map.reach(starts, stops, bx0, bx1, by0, by1, ymin, ymax)
      for _, c in ipairs(passed) do
        got[c.y * 256 + c.x] = true
        got[-((c.y * 256 + c.x) * 64 + c.z) - 1] = true
      end
      if seed_key == "hero" and not rkey then reach_on(rid, s, got, map, stops, bx0, bx1, by0, by1, ymin, ymax) end
      reach_cache[key] = got
    end
  end
  local stands = stands_on(map, ymin, ymax)
  -- cells of the rectangle the walk reached (at the record's height; else at any height;
  -- else within two cells of it, a record the walk only comes next to), or with no walk
  -- those a figure stands on
  local ok, found = {}, false
  local function look(gx0, gx1, gy0, gy1, test)
    for yy = math.max(gy0, by0), math.min(gy1, by1) do
      for xx = math.max(gx0, bx0), math.min(gx1, bx1) do
        local k = yy * 256 + xx
        if test(k, xx, yy) then ok[k] = true; found = true end
      end
    end
    return found
  end
  if got then
    local _ = z & 0x80 == 0 and look(x0, x1, y0, y1, function(k) return got[-(k * 64 + z) - 1] end)
      or look(x0, x1, y0, y1, function(k) return got[k] end)
      or look(x0 - 2, x1 + 2, y0 - 2, y1 + 2, function(k) return got[k] end)
  end
  local reached = found
  -- is cell k next to the rectangle (or in it)?
  local function beside(k)
    local x, y = k % 256, k // 256
    return x >= x0 - 1 and x <= x1 + 1 and y >= y0 - 1 and y <= y1 + 1
  end
  local some_beside = false
  if not found then
    look(x0, x1, y0, y1, function(_, xx, yy)
      if z & 0x80 == 0 then return stands(xx, yy, z) end
      for cz = 62, 1, -1 do
        if stands(xx, yy, cz) then return true end
      end
      return false
    end)
  end
  local done, list = {}, {}
  for yy = y0 - 2, y1 + 2 do
    for xx = x0 - 2, x1 + 2 do
      local k0 = yy * 256 + xx
      if ok[k0] and not done[k0] then
        local cells, todo = {}, { k0 }
        done[k0] = true
        while #todo > 0 do
          local k = table.remove(todo)
          cells[#cells + 1] = k
          for _, d in ipairs(STEPS) do
            local nk = k + d[2] * 256 + d[1]
            if ok[nk] and not done[nk] then done[nk] = true; todo[#todo + 1] = nk end
          end
        end
        local sx, sy, near = 0, 0, false
        for _, k in ipairs(cells) do
          sx = sx + k % 256; sy = sy + k // 256
          near = near or beside(k)
        end
        some_beside = some_beside or near
        local mx, my = sx / #cells, sy / #cells
        local best, bd
        for _, k in ipairs(cells) do
          local d = (k % 256 - mx) ^ 2 + (k // 256 - my) ^ 2
          if not bd or d < bd then best, bd = k, d end
        end
        local bz
        if got then
          for hz = 1, 63 do
            if got[-(best * 64 + hz) - 1] then bz = hz; break end
          end
        end
        list[#list + 1] = { x = best % 256, y = best // 256, z = bz, size = #cells, near = near }
      end
    end
  end
  -- a ledge that only comes within two cells is no opening when another comes next to the
  -- record (J#121's lower side)
  if some_beside then
    for i = #list, 1, -1 do
      if not list[i].near then table.remove(list, i) end
    end
  end
  table.sort(list, function(a, b) return a.size > b.size end)
  return #list > 0 and list or nil, reached
end

-- The exit of the scene played to take toward scene `want` (set of rids): the openings the
-- player can walk to from where he stands, and through the scene's exits into itself (a
-- map of parts: a bridge, a mountain road) those reachable from the entrance they lead to.
-- Returns the opening on the player's part of the first exit on the way with the fewest
-- such inner steps (the biggest opening, so the mark stays put while he walks; then the
-- nearest), or nil when no exit to `want` is reached.
local function inner_way(rid, want, map, entrance, start, start_key)
  map, entrance = map or PLAYED, entrance or scene.entrance
  local hx, hy, hz = r8(0x20), r8(0x21), r8(0x22)
  if start then hx, hy, hz = start.x, start.y, start.z end
  local queue, head = { { seeds = { { x = hx, y = hy, z = hz } }, key = start_key or "hero" } }, 1
  local tried = {}
  while head <= #queue and head <= 16 do
    local item = queue[head]; head = head + 1
    local best, bd, best_e
    local hops = {}
    for _, e in ipairs(graph[rid] or {}) do
      if e.p and all_hold(e.terms, rid) then
        local spots, reached = exit_anchors(rid, e.p, map, item.seeds, item.key)
        if spots and reached then
          for _, sp in ipairs(spots) do
            local from = item.first or sp
            -- the biggest opening (it does not change as the player walks), then the nearest
            local d = -(item.first and item.first.size or sp.size or 0) * 1000
              + math.abs(from.x - hx) + math.abs(from.y - hy)
            if want[e.to] then
              if not bd or d < bd then best, bd = from, d; best_e = e end
            elseif e.to == rid and e.entrance and not tried[e.rec .. ":" .. e.entrance] then
              hops[#hops + 1] = { e = e, sp = sp, from = from }
            end
          end
        end
      end
    end
    if best then return best, best_e, item.hops or 0 end
    for _, h in ipairs(hops) do
      local en = entrance(h.e.entrance)
      if en then
        tried[h.e.rec .. ":" .. h.e.entrance] = true
        local x = (en.x + (en.rel_x and h.sp.x or 0)) & 0xff
        local y = (en.y + (en.rel_y and h.sp.y or 0)) & 0xff
        local z = (en.z + ((en.rel_x or en.rel_y) and (h.sp.z or hz) or 0)) & 0xff
        if x < 0x7f and y < 0x50 and z < 64 then
          queue[#queue + 1] = { seeds = { { x = x, y = y, z = z } }, hops = (item.hops or 0) + 1,
                                key = string.format("in:%d,%d,%d", x, y, z), first = h.from }
        end
      end
    end
  end
  return nil
end

-- ---------------------------------------------------------------------------------------
-- The exit to take from where the player stands (the scene played)
--
-- The walk graph of the scene: the places (room, x, y, z) the player reaches from where he
-- stands by the steps of the walk (stands_on), in a room scene within the room's screen and over a
-- room edge into the next room as field.lua cross_room moves him (from x 30 / 0 of the
-- screen to x 0 / 30, from y 15 / 0 to y 2 / 15, the height by the edges' heights
-- ds:0x2B82), and through an exit record into the scene itself to the entrance it leads
-- to. It is built once for the scene (the walls do not depend on the flags) and again when
-- the player stands where it does not reach. Each exit record toward the next scene is
-- entered at its openings (the reached cells of its rectangle, joined 8 ways); the steps
-- from every place to each opening are counted backward from it once for the state, so
-- that a frame only looks up the player's place. The mark is the opening the fewest steps
-- away; another opening takes its place only when it is nearer by more than SWITCH steps,
-- so the mark does not go to and fro where two ways are about as long.
local SWITCH = 8
local WALK_BUDGET = 60000

-- The direction keys held for a step (dx, dy): KEYS_OF[dx + 2][dy + 2] (1 up, 2 down,
-- 4 left, 8 right, as ds:0x88A2). A walk edge is stored as key * 16 + these bits.
local KEYS_OF = { { 5, 4, 6 }, { 1, 0, 2 }, { 9, 8, 10 } }

local function node_key(room, x, y, z) return ((room * 64 + z) * 128 + y) * 128 + x end
local function node_of(k) return k % 128, k // 128 % 128, k // 16384 % 64, k // 1048576 end

local walk_graph                 -- { code, nodes = key -> true, walk = key -> { key * 16 + keys },
                                 --   hops = key -> { { to, e } }, contact = key -> records }
local walk_choice = {}           -- want key -> the opening shown last
local walk_mark = {}             -- want key -> the mark shown last (the opening, or the first
                                 --   exit into the scene itself on the way to it)
local fallback_choice = {}       -- want key -> the record opening shown last (exit_marks)

-- Key of a set of scenes.
local function want_key(want)
  local names = {}
  for to in pairs(want) do names[#names + 1] = to end
  table.sort(names)
  return table.concat(names, ",")
end

-- The scene a walk is made on: the scene played, or another one loaded into the preview
-- (arrival_area): its map, whether it is a room scene, its room screens, the heights at
-- its room edges and its entrances.
local function played_env()
  return { map = PLAYED, room_based = G.room_based, room_screen = scene.room_screen,
           edge_z = G.field.edge_z, entrance = scene.entrance }
end

-- The room's bounds: x0, x1, y0, y1, ymin, ymax; nil when the room has no screen.
local function room_bounds(room, env)
  env = env or played_env()
  if not env.room_based then
    -- another scrolling scene: "room" k > 0 is the part of the map the camera shows from
    -- entrance k - 1 (its range, as game.lua load_scene sets ds:2..5)
    local en = env.parts and room > 0 and env.entrance(room - 1)
    if en then
      return en.x_min, math.min(en.x_max + 31, 0x7e), en.y_min, math.min(en.y_max + 15, 0x4f), 0, 80
    end
    return 0, 0x7e, 0, 0x4f, 0, 80
  end
  local sc = env.room_screen(room % 16, room // 16)
  if sc < 0 then return nil end
  local cx, cy = (sc & 3) * 32, (sc >> 2 & 7) * 16
  return cx, cx + 31, cy, cy + 15, cy, math.min(cy + 16, 80), sc
end

-- Records of each room (of the scene, room 0 in a scrolling scene) with a rectangle:
-- room -> list of { rect, p, edges = graph entries of the record }.
local function room_records(rid, s)
  local out, by_p = {}, {}
  for _, e in ipairs(graph[rid] or {}) do
    if e.p then
      local item = by_p[e.p]
      if not item then
        local r = record_rect(s, e.p)
        if r and not r.open then
          -- flags (field.lua examine_check): 0x10 = on another object than the player;
          -- the direction keys 1 up, 2 down, 4 left, 8 right and 0x20 (the action key) it
          -- asks for, none = any step onto it
          local fl = s:byte((u16s(s, 2) ~= 0 and e.p + 2 or e.p) + 4)
          item = { rect = r, p = e.p, edges = {}, fl = fl }
          by_p[e.p] = item
          local room = r.room or 0
          out[room] = out[room] or {}
          table.insert(out[room], item)
        end
      end
      if item then table.insert(item.edges, e) end
    end
  end
  return out
end

-- Rides of scene rid (lua/rides_data.lua, found by tools/ride_probe.py: a record stepped on
-- whose script carries the player elsewhere in the scene, as a mine cart): list of
-- { rect, x, y, z, e, gap }, e a step of the scene's graph into the scene itself that always
-- holds; gap (or nil): gap(map) tells whether the way on foot is there, the ride not taken.
local rides_cache = {}
function scene_rides(rid, s)
  local list = rides_cache[rid]
  if list then return list end
  list = {}
  local room = u16s(s, 2) ~= 0
  for _, rd in ipairs(rides_data[res.tag(rid)] or {}) do
    local p = u16s(s, 28) + (room and 10 or 8) * rd.rec
    local r = p + (room and 10 or 8) <= #s and record_rect(s, p)
    if r and not r.open then
      list[#list + 1] = { rect = r, x = rd.x, y = rd.y, z = rd.z, e = { to = rid, terms = {}, ride = true },
                          gap = rd.gap and function(map)
                            local x, y, z = table.unpack(rd.gap)
                            return stands_on(map, 0, 80)(x, y, z)
                          end }
    end
  end
  rides_cache[rid] = list
  return list
end

-- The walk graph from the places `starts` (node keys), added to g (a new one when g is
-- nil), on scene env (the scene played when nil). A light graph (another scene's: only
-- where the walk comes) keeps no steps, and its walk does not go on by a step that an exit
-- record takes the player out with (leave_keys, as the flags stand), but from a start.
local function walk_graph_from(g, rid, starts, env, light, stop)
  local s = scene_code(rid)
  if not s then return g end
  env = env or played_env()
  if not g then
    g = { code = G.code, rid = rid, nodes = {}, walk = {}, hops = {}, contact = {},
          records = room_records(rid, s), rides = scene_rides(rid, s), light = light }
  end
  local nodes, walk, hops, contact = g.nodes, g.walk, g.hops, g.contact
  local queue, head = {}, 1
  local function add(k)
    if nodes[k] then return end
    nodes[k] = true
    queue[#queue + 1] = k
  end
  local started = {}
  for _, k in ipairs(starts) do add(k); started[k] = true end
  local budget = WALK_BUDGET
  while head <= #queue and budget > 0 do
    budget = budget - 1
    local k = queue[head]; head = head + 1
    local nx0, ny0, nz0, nroom = node_of(k)
    if stop and stop(nx0, ny0, nroom) then g.stopped = true; break end
    local x0, x1, y0, y1, ymin, ymax, sc = room_bounds(nroom, env)
    if x0 then
      -- keys that take the player out here (light graphs; field.lua examine_check)
      local leave = 0
      if light and not started[k] then
        for _, item in ipairs(g.records[env.room_based and nroom or 0] or {}) do
          local r = item.rect
          if item.fl & 0x10 == 0 and nx0 >= r.x0 and nx0 <= r.x1 and ny0 >= r.y0 and ny0 <= r.y1
            and (not r.z or r.z == nz0) then
            for _, e in ipairs(item.edges) do
              if all_hold(e.terms, rid) then
                leave = leave | (item.fl & 0x2f == 0 and 15 or item.fl & 0x0f)
                break
              end
            end
          end
        end
      end
      local out = env.map.steps(k, leave, x0, x1, y0, y1, ymin, ymax)
      for _, t in ipairs(out) do add(t // 16) end
      -- over a room edge (field.lua EDGES / cross_room)
      if env.room_based then
        local rx, ry = nroom % 16, nroom // 16
        local sx, sy = nx0 - x0, ny0 - y0
        local function cross(dx, dy, lx, ly, enter_side)
          local nrx, nry = rx + dx, ry + dy
          if leave & KEYS_OF[dx + 2][dy + 2] ~= 0 then return end
          local nsc = env.room_screen(nrx, nry)
          if nsc < 0 then return end
          local zn, zo = env.edge_z(nsc, enter_side), env.edge_z(sc, (enter_side + 2) % 4)
          local tz = nz0
          if zn and zo then tz = tz + zn - zo end
          if tz < 0 or tz > 63 then return end
          local cx, cy = (nsc & 3) * 32, (nsc >> 2 & 7) * 16
          local t = node_key(nry * 16 + nrx, cx + (lx or sx), cy + (ly or sy), tz)
          out[#out + 1] = t * 16 + KEYS_OF[dx + 2][dy + 2]
          add(t)
        end
        if sy == 15 and ry ~= 15 then cross(0, 1, nil, 2, 1) end
        if sx == 30 and rx ~= 15 then cross(1, 0, 0, nil, 0) end
        if sy == 0 and ry ~= 0 then cross(0, -1, nil, 15, 3) end
        if sx == 0 and rx ~= 0 then cross(-1, 0, 30, nil, 2) end
      end
      if not light then walk[k] = out end
      -- on an exit record: what it does is looked at with the state (way_dist); an exit
      -- into the scene itself goes on at the entrance it leads to
      for _, item in ipairs(g.records[env.room_based and nroom or 0] or {}) do
        local r = item.rect
        if nx0 >= r.x0 and nx0 <= r.x1 and ny0 >= r.y0 and ny0 <= r.y1 and (not r.z or r.z == nz0) then
          contact[k] = contact[k] or {}
          table.insert(contact[k], item)
          for _, e in ipairs(item.edges) do
            local en = not DUMP_PARTS and e.to == rid and e.entrance and env.entrance(e.entrance)
            if en then
              local hx = (en.x + (en.rel_x and nx0 or 0)) & 0xff
              local hy = (en.y + (en.rel_y and ny0 or 0)) & 0xff
              local hz = (en.z + ((en.rel_x or en.rel_y) and nz0 or 0)) & 0xff
              local hroom = env.room_based and (en.b * 16 + en.a) or env.parts and e.entrance + 1 or 0
              if hx < 0x7f and hy < 0x50 and hz < 64 and hroom < 256 then
                local t = node_key(hroom, hx, hy, hz)
                hops[k] = hops[k] or {}
                table.insert(hops[k], { to = t, e = e })
                add(t)
              end
            end
          end
        end
      end
      -- on a ride: where it puts the player down
      for _, rd in ipairs(g.rides) do
        local r = rd.rect
        if nx0 >= r.x0 and nx0 <= r.x1 and ny0 >= r.y0 and ny0 <= r.y1 and (not r.z or r.z == nz0)
          and (not r.room or r.room == nroom) and not (rd.gap and rd.gap(env.map)) then
          local troom = env.room_based and rooms_at(s, rd.x, rd.y)[1] or nroom
          if troom then
            local t = node_key(troom, rd.x, rd.y, rd.z)
            hops[k] = hops[k] or {}
            table.insert(hops[k], { to = t, e = rd.e })
            add(t)
          end
        end
      end
    end
  end
  g.pred = nil
  return g
end

local function walk_from(g, rid, room, x, y, z)
  return walk_graph_from(g, rid, { node_key(room, x, y, z) })
end

-- The player's place in the walk graph (building it when it does not reach him): its key,
-- or nil (he is where no walk starts, as in a fall).
local function player_node(rid)
  local room = G.room_based and r8(7) * 16 + r8(6) or 0
  local x, y, z = r8(0x20), r8(0x21), r8(0x22)
  if x > 0x7f or y > 0x4f or z > 63 then return nil end
  local g = walk_graph
  if not g or g.code ~= G.code then g = nil end
  local k = node_key(room, x, y, z)
  if g and g.nodes[k] then walk_graph = g; return k end
  -- the same cell a height up or down (a step being climbed)
  if g then
    for dz = 1, 2 do
      for _, h in ipairs({ z - dz, z + dz }) do
        if h >= 0 and h < 64 and g.nodes[node_key(room, x, y, h)] then return node_key(room, x, y, h) end
      end
    end
    if g.failed and g.failed[k] then return nil end
  end
  g = walk_from(g, rid, room, x, y, z)
  walk_graph = g
  if not g then return nil end
  if not g.walk[k] or #g.walk[k] == 0 and not g.hops[k] then
    -- nowhere to go from there: not a place to start from (tried once)
    g.failed = g.failed or {}
    g.failed[k] = true
  end
  return k
end

-- Keys (KEYS_OF bits) that take the player out by exit record item when held on it now:
-- 0 none (it is not on the player, asks for the action key only, or no op 14 of it holds),
-- 15 any step onto it.
local function leave_keys(item, rid)
  local fl = item.fl
  if fl & 0x10 ~= 0 then return 0 end
  local held = false
  for _, e in ipairs(item.edges) do
    if all_hold(e.terms, rid) then held = true; break end
  end
  if not held then return 0 end
  if fl & 0x2f == 0 then return 15 end
  return fl & 0x0f
end

-- Steps to the cells `from` (set of keys) from every place of the graph, counted backward.
-- A step taken on an exit record with the keys that make it take the player out does not
-- go on on foot; an exit into the scene itself goes on at its entrance when it holds.
local function steps_to(g, from, rid)
  if not g.pred then g.pred = scene.way_index(g.walk) end
  -- what the state says of the graph: the keys that take him out, the exits into the scene
  local c = cached()
  local w = c.ways
  if not w or w.pred ~= g.pred then
    w = { pred = g.pred, leave = {}, hops = {} }
    c.ways = w
    local item_keys = {}
    for k, items in pairs(g.contact) do
      local v = 0
      for _, item in ipairs(items) do
        local b = item_keys[item]
        if not b then b = leave_keys(item, rid); item_keys[item] = b end
        v = v | b
      end
      if v ~= 0 then w.leave[k] = v end
    end
    for k, list in pairs(g.hops) do
      for _, h in ipairs(list) do
        if all_hold(h.e.terms, rid) then
          w.hops[#w.hops + 1] = h.to
          w.hops[#w.hops + 1] = k
        end
      end
    end
  end
  return g.pred:dist(from, w.leave, w.hops)
end

-- ---------------------------------------------------------------------------------------
-- Where an exit leads: the part of the next scene walked from where it is entered
--
-- An exit record leads to an entrance of another scene; the player arrives at the
-- entrance's place, or (an entrance keeping a coordinate) along it at the cells of the
-- record he stepped on. The arrival area is the walk graph of that scene (walk_graph_from,
-- light) from those places, on the scene's map loaded into the second preview
-- (preview.slot 1: the map browser's is not touched), as the walls stand when it is
-- entered; in a scrolling scene within the part of the map the camera shows from that
-- entrance (exits into the scene itself go on in their entrance's part), and in any scene
-- not on by a step that takes the player out by an exit record. An exit is no way toward the guide's goal when its arrival area holds no place
-- of the goal and none of its exits leads on to a scene nearer the goal (by the scene graph,
-- as the flags stand now) through an arrival area that does, looked at AREA_DEPTH scenes
-- deep (deeper counts as a way). A room scene's side cut off by walls (a room with a chest
-- only, the rest of the cave reached by another exit) is such a dead end.
local AREA_DEPTH = 3
local probe_rid                  -- scene loaded into preview slot 1
local areas = {}                 -- rid -> list of arrival areas (kept for the session)

-- Heights at a room edge of the scene in the preview (field.lua edge_spot_z).
local function probe_edge_z(screen, side)
  local block = r8(0x2b82 + (screen & 0x1f) * 4 + side)
  if block == 0xff then return nil end
  local w = preview.map16(0x5000 + block * 18)
  if w == 0x8000 then return nil end
  return w >> 9
end

-- f(env) on scene rid loaded into preview slot 1; nil when it cannot be loaded (or the
-- engine has no second preview).
local function with_probe(rid, f)
  if DUMP_PARTS and G.code and rid == G.code.rid then
    local ok, out = pcall(f, { map = PLAYED, room_based = G.room_based, room_screen = scene.room_screen,
      edge_z = G.field.edge_z, entrance = scene.entrance, parts = not G.room_based })
    if not ok then error(out, 0) end
    return out
  end
  if not preview.slot or not preview.probe then return nil end
  local prev = preview.slot(1)
  local ok, out = pcall(function()
    if probe_rid ~= rid then
      probe_rid = nil
      if not preview.load(rid) then return nil end
      probe_rid = rid
    end
    local info = preview.info()
    return f({ map = PREVIEW, room_based = info.room_based, room_screen = preview.room_screen,
               edge_z = probe_edge_z, entrance = preview.entrance, parts = not info.room_based })
  end)
  preview.slot(prev)
  if not ok then G.log("guide: arrival in " .. res.tag(rid) .. ": " .. tostring(out)); return nil end
  return out
end

local found_areas = {}           -- starts and goal -> an arrival area walked until a goal place

-- Within two cells of goal spot sp (along it, a spot open along a side).
local function near_spot(sp, x, y, room)
  if sp.open_x and sp.open_y then return true end
  if sp.open_x then return y == sp.y end
  if sp.open_y then return x == sp.x end
  return math.abs(x - sp.x) <= 2 and math.abs(y - sp.y) <= 2 and (not sp.room or sp.room == room)
end

-- The arrival area in scene `to` by entrance `entrance` from the cells { x, y, z } of the
-- record left (scene coordinates of the scene left): { rid, g, nodes, found }, or nil when
-- it is not known (no scene, no entrance, no place to stand on). With places of the goal
-- in `to` the walk ends at the first of them it comes to (found).
local function arrival_area(to, entrance, cells, goal)
  if not entrance or not scene_code(to) then return nil end
  return with_probe(to, function(env)
    local en = env.entrance(entrance)
    if not en then return nil end
    local starts, seen = {}, {}
    local stands_of = {}
    for _, c in ipairs(cells) do
      local x = (en.x + (en.rel_x and c.x or 0)) & 0xff
      local y = (en.y + (en.rel_y and c.y or 0)) & 0xff
      local z = (en.z + ((en.rel_x or en.rel_y) and (c.z or 0) or 0)) & 0xff
      if cells.at then x, y, z = table.unpack(cells.at) end
      local room = env.room_based and en.b * 16 + en.a or entrance + 1
      local x0, x1, y0, y1, ymin, ymax = room_bounds(room, env)
      if x0 and x >= x0 and x <= x1 and y >= y0 and y <= y1 and z < 64 then
        local stands = stands_of[ymin]
        if not stands then
          local st = stands_on(env.map, ymin, ymax)
          stands, stands_of[ymin] = st, st
        end
        -- where a figure stands there: the height given, else the nearest
        for _, dz in ipairs({ 0, 1, -1, 2, -2, 3, -3 }) do
          local h = z + dz
          if h >= 0 and h < 64 and stands(x, y, h) then
            local k = node_key(room, x, y, h)
            if not seen[k] then seen[k] = true; starts[#starts + 1] = k end
            break
          end
        end
      end
      if not en.rel_x and not en.rel_y and #starts > 0 then break end
    end
    if #starts == 0 and env.room_based then
      -- a room scene whose kept coordinate does not give a cell of the room (J#140's cave
      -- rows into J#126): any cell of the entrance's room to stand on, the walk on from it
      local room = en.b * 16 + en.a
      local x0, x1, y0, y1, ymin, ymax = room_bounds(room, env)
      if x0 then
        local stands = stands_on(env.map, ymin, ymax)
        local cx, cy = (en.x >= x0 and en.x <= x1) and en.x or (x0 + x1) // 2, (y0 + y1) // 2
        local best, bd
        for y = y0, y1 do
          for x = x0, x1 do
            for h = 0, 63 do
              if stands(x, y, h) then
                local d = math.abs(x - cx) + math.abs(y - cy)
                if not bd or d < bd then best, bd = node_key(room, x, y, h), d end
                break
              end
            end
          end
        end
        if best then starts[1] = best end
      end
    end
    if #starts == 0 then return nil end
    local spots = {}
    for _, sp in ipairs(goal and goal.spots or {}) do
      if sp.rid == to and sp.x then spots[#spots + 1] = sp end
    end
    local fkey
    if #spots > 0 then
      fkey = to .. ":" .. entrance .. ":" .. table.concat(starts, ",") .. "|" .. goal.key
      if found_areas[fkey] then return found_areas[fkey] end
    end
    -- a walk already made that the starts are in covers theirs
    local list = areas[to] or {}
    areas[to] = list
    for _, a in ipairs(list) do
      local all = true
      for _, k in ipairs(starts) do
        if not a.nodes[k] then all = false; break end
      end
      if all then return a end
    end
    local stop = #spots > 0 and function(x, y, room)
      for _, sp in ipairs(spots) do
        if near_spot(sp, x, y, room) then return true end
      end
      return false
    end or nil
    local g = walk_graph_from(nil, to, starts, env, true, stop)
    if not g then return nil end
    local a = { rid = to, g = g, nodes = g.nodes, found = g.stopped }
    if g.stopped then found_areas[fkey] = a else list[#list + 1] = a end
    return a
  end)
end

-- Cells { x, y, z } of node keys.
local function cells_of(keys)
  local out = {}
  for _, k in ipairs(keys) do
    local x, y, z = node_of(k)
    out[#out + 1] = { x = x, y = y, z = z }
  end
  return out
end

-- The exit records the area comes onto: item -> node keys on it.
function area_touch(a)
  if a.touch then return a.touch end
  local t = {}
  local ks = {}
  for k in pairs(a.g.contact) do ks[#ks + 1] = k end
  table.sort(ks)
  for _, k in ipairs(ks) do
    for _, item in ipairs(a.g.contact[k]) do
      t[item] = t[item] or {}
      table.insert(t[item], k)
    end
  end
  a.touch = t
  return t
end

-- Spot sp ({ x, y, room, open_x, open_y }; no x: anywhere in its scene) in area a: a walked
-- cell within two of it (in its room).
local function area_has(a, sp)
  if not sp.x then return true end
  if not a.cells then
    local cells = {}
    for k in pairs(a.nodes) do
      local x, y, _, room = node_of(k)
      cells[(room * 128 + y) * 128 + x] = true
      cells["x" .. x] = true
      cells["y" .. y] = true
      cells["r" .. room] = true
    end
    a.cells = cells
  end
  local c = a.cells
  if sp.open_x and sp.open_y then return true end
  if sp.open_x then return c["y" .. sp.y] == true end
  if sp.open_y then return c["x" .. sp.x] == true end
  local rooms = {}
  if sp.room then rooms[1] = sp.room
  else
    for r = 0, 255 do if c["r" .. r] then rooms[#rooms + 1] = r end end
  end
  for _, room in ipairs(rooms) do
    for dy = -2, 2 do
      for dx = -2, 2 do
        local x, y = sp.x + dx, sp.y + dy
        if x >= 0 and x < 128 and y >= 0 and y < 128 and c[(room * 128 + y) * 128 + x] then return true end
      end
    end
  end
  return false
end

-- The goal of a guide: { spots = { { rid, x, y, room, open_x, open_y } }, hold = terms test
-- (rid), links = the op 14 of other scripts count as ways }, with its key and the scenes'
-- distances to it (rdist[rid], by the exits and links as the flags stand), worked out
-- again when the state changes. without: a scene the ways do not go through.
local reverse                    -- rid -> list of { from, e } (the graph backward)
local function goal_dist(goal, without)
  if goal.rdist and not without then return goal.rdist end
  local c = cached()
  c.goal_dist = c.goal_dist or {}
  local key = without and goal.key .. "-" .. without or goal.key
  local d = c.goal_dist[key]
  if d then
    if not without then goal.rdist = d end
    return d
  end
  if not reverse then
    reverse = {}
    for a, list in pairs(graph) do
      for _, e in ipairs(list) do
        reverse[e.to] = reverse[e.to] or {}
        table.insert(reverse[e.to], { a, e })
      end
    end
    for a, list in pairs(links) do
      for _, l in ipairs(list) do
        if l.to ~= a then
          reverse[l.to] = reverse[l.to] or {}
          table.insert(reverse[l.to], { a, l, link = true })
        end
      end
    end
  end
  d = {}
  local queue, head = {}, 1
  for _, sp in ipairs(goal.spots) do
    if d[sp.rid] == nil then d[sp.rid] = 0; queue[#queue + 1] = sp.rid end
  end
  while head <= #queue do
    local b = queue[head]; head = head + 1
    for _, r in ipairs(reverse[b] or {}) do
      local a = r[1]
      if d[a] == nil and a ~= without and (not r.link or goal.links) and goal.hold(r[2].terms, a) then
        d[a] = d[b] + 1
        queue[#queue + 1] = a
      end
    end
  end
  c.goal_dist[key] = d
  if not without then goal.rdist = d end
  return d
end

-- Arrival area a leads to the goal (see above).
local function area_useful(a, goal, depth, memo)
  if memo[a] ~= nil then return memo[a] end
  memo[a] = true                 -- (a way back into an area being looked at)
  local S = a.rid
  local ok = a.found == true
  for _, sp in ipairs(ok and {} or goal.spots) do
    if sp.rid == S and area_has(a, sp) then ok = true; break end
  end
  if not ok and depth >= AREA_DEPTH then ok = true end
  if not ok then
    local rdist = goal_dist(goal)
    local dS = rdist[S]
    if dS then
      local touch = area_touch(a)
      local items = {}
      for item in pairs(touch) do items[#items + 1] = item end
      table.sort(items, function(p, q) return p.p < q.p end)
      for _, item in ipairs(items) do
        for _, e in ipairs(item.edges) do
          if e.to ~= S and rdist[e.to] and rdist[e.to] < dS and goal.hold(e.terms, S) then
            local a2 = arrival_area(e.to, e.entrance, cells_of(touch[item]), goal)
            if not a2 or area_useful(a2, goal, depth + 1, memo) then ok = true; break end
          end
        end
        if ok then break end
      end
      if not ok and goal.links then
        -- a person or a scene's own script taking the player on: where it is is not
        -- walked, so it counts
        for _, l in ipairs(links[S] or {}) do
          if l.to ~= S and rdist[l.to] and rdist[l.to] < dS and goal.hold(l.terms, S) then ok = true; break end
        end
      end
    end
  end
  memo[a] = ok
  return ok
end

-- Exit e comes into a scene of the goal by an entrance none of its places there is met by.
local function wrong_entrance(e, goal)
  local by = goal and goal.entrances[e.to]
  return by ~= nil and e.entrance ~= nil and not by[e.entrance]
end

-- Exit e of the scene played (or browsed), left from cells { x, y, z }: false when where
-- it leads is a dead end for the goal, true otherwise (or not known).
local function exit_leads(e, cells, goal)
  if wrong_entrance(e, goal) then return false end
  if not goal or not e.entrance or #cells == 0 then return true end
  local a = arrival_area(e.to, e.entrance, cells, goal)
  if not a then return true end
  local c = cached()
  c.area_memo = c.area_memo or {}
  local memo = c.area_memo[goal.key]
  if not memo then memo = {}; c.area_memo[goal.key] = memo end
  return area_useful(a, goal, 1, memo)
end

-- The arrival area of the step e (an exit or a link) from scene `from` into a scene of the
-- goal when it has none of the goal's places, else false. Not known, so false: no place to
-- stand on there, an entrance keeping a coordinate of a record whose cells are not known, or
-- a few cells only (under SMALL_AREA: before a door still shut, A#16 from the sewer).
local SMALL_AREA = 24
local miss_memo = {}             -- step -> goal key -> the answer (kept for the session)
function missed(e, goal, from)
  if not e.entrance then return false end
  local memo = miss_memo[e]
  if not memo then memo = {}; miss_memo[e] = memo end
  if memo[goal.key] ~= nil then return memo[goal.key] end
  memo[goal.key] = false
  for _, sp in ipairs(goal.spots) do
    if sp.rid == e.to and not sp.x then return false end
  end
  local cells = {}
  local fixed = with_probe(e.to, function(env)
    local en = env.entrance(e.entrance)
    return en and not en.rel_x and not en.rel_y
  end)
  if fixed then
    cells[1] = { x = 0, y = 0, z = 0 }
  else
    -- the cells of the record: the arrival from any of them
    local r = e.p and record_rect(scene_code(from), e.p)
    if not r or r.open or not r.z then return false end
    for y = r.y0, r.y1 do
      for x = r.x0, r.x1 do cells[#cells + 1] = { x = x, y = y, z = r.z } end
    end
  end
  local a = arrival_area(e.to, e.entrance, cells, goal)
  if not a or a.found then return false end
  for _, sp in ipairs(goal.spots) do
    if sp.rid == e.to then
      if area_has(a, sp) then return false end
      if sp.whole and (not sp.room or a.cells["r" .. sp.room]) then return false end
    end
  end
  local n = 0
  for _ in pairs(a.nodes) do
    n = n + 1
    if n >= SMALL_AREA then break end
  end
  if n < SMALL_AREA then return false end
  memo[goal.key] = a
  return a
end

-- A warp maze (warp_maze) is parted by the walk into areas joined only through its tiles
-- (G#30, the time-space maze: the way out to G#23 is in the part G#32's tile comes into
-- only). The arrival area of step e into one, a node of the search of its own; nil when not
-- known or a few cells.
local function warp_scene(rid)
  return warp_maze[rid] == true
end

local split_memo = {}            -- step -> its area, or false (kept for the session)
function split_area(e, from)
  if not e.entrance or not warp_scene(e.to) then return nil end
  local m = split_memo[e]
  if m ~= nil then return m or nil end
  split_memo[e] = false
  local cells = {}
  local fixed = with_probe(e.to, function(env)
    local en = env.entrance(e.entrance)
    return en and not en.rel_x and not en.rel_y
  end)
  if fixed then
    cells[1] = { x = 0, y = 0, z = 0 }
  else
    local r = e.p and record_rect(scene_code(from), e.p)
    if not r or r.open or not r.z then return nil end
    for y = r.y0, r.y1 do
      for x = r.x0, r.x1 do cells[#cells + 1] = { x = x, y = y, z = r.z } end
    end
  end
  local a = arrival_area(e.to, e.entrance, cells, nil)
  if not a or a.found or next(area_touch(a)) == nil then return nil end
  local n = 0
  for _ in pairs(a.nodes) do
    n = n + 1
    if n >= SMALL_AREA then break end
  end
  if n < SMALL_AREA then return nil end
  split_memo[e] = a
  return a
end

-- The part of the scene played the player walks in, when it has warp tiles: { rid, g,
-- nodes } of the walk from his place, or nil. As for the arrival areas, the walk stops at
-- the tiles (a light graph) and keeps to the part of the map the camera shows now (ds:2..5,
-- set by the entrance; the walk graph of the guide goes on over the whole map).
local PART = 255
function player_area(rid)
  if not (G.code and G.code.rid == rid) or not warp_scene(rid) or G.room_based then return nil end
  local x, y, z = r8(0x20), r8(0x21), r8(0x22)
  if x > 0x7f or y > 0x4f or z > 63 then return nil end
  local c = cached()
  local key = x .. "," .. y .. "," .. z
  if c.player_area and c.player_area.key == key then return c.player_area.a end
  local env = played_env()
  local range = { x_min = r8(2), x_max = r8(3), y_min = r8(4), y_max = r8(5) }
  env.parts = true
  env.entrance = function(i)
    if i == PART - 1 then return range end
    return scene.entrance(i)
  end
  local stands = stands_on(env.map, 0, 80)
  local function area_from(k)
    local g = walk_graph_from(nil, rid, { k }, env, true)
    return g and next(g.contact) ~= nil and { rid = rid, g = g, nodes = g.nodes } or nil, g
  end
  local a
  for _, dz in ipairs({ 0, 1, -1, 2, -2 }) do
    local h = z + dz
    if h >= 0 and h < 64 and stands(x, y, h) then a = area_from(node_key(PART, x, y, h)); break end
  end
  if not a then
    -- not on a walk that comes to an exit (coming in from below the screen, G#22 into
    -- G#30): the walk from the nearest places to stand on in the part shown
    local x0, x1 = range.x_min, math.min(range.x_max + 31, 0x7e)
    local y0, y1 = range.y_min, math.min(range.y_max + 15, 0x4f)
    local cand = {}
    for cy = y0, y1 do
      for cx = x0, x1 do
        for h = 63, 0, -1 do
          if stands(cx, cy, h) then
            cand[#cand + 1] = { d = math.abs(cx - x) + math.abs(cy - y), k = node_key(PART, cx, cy, h) }
            break
          end
        end
      end
    end
    table.sort(cand, function(p, q) if p.d ~= q.d then return p.d < q.d end return p.k < q.k end)
    local walked, tries = {}, 0
    for _, cd in ipairs(cand) do
      if not walked[cd.k] then
        tries = tries + 1
        if tries > 16 then break end
        local g
        a, g = area_from(cd.k)
        if a then break end
        for n in pairs(g and g.nodes or {}) do walked[n] = true end
      end
    end
  end
  c.player_area = { key = key, a = a }
  return a
end

-- The goal of a guide from its spots (see goal_dist). entrances[rid]: the set of entrances
-- its places in rid are met by, when each is met by one only.
local function make_goal(spots, hold, use_links)
  local parts, entrances = {}, {}
  for _, sp in ipairs(spots) do
    parts[#parts + 1] = string.format("%d:%s:%s:%s:%s%s%s", sp.rid, tostring(sp.x), tostring(sp.y), tostring(sp.room),
      sp.open_x and "X" or "", sp.open_y and "Y" or "", sp.entrance and "E" .. sp.entrance or "")
    entrances[sp.rid] = entrances[sp.rid] or {}
    if sp.entrance then entrances[sp.rid][sp.entrance] = true end
  end
  for _, sp in ipairs(spots) do
    if not sp.entrance then entrances[sp.rid] = nil end
  end
  table.sort(parts)
  return { spots = spots, hold = hold, links = use_links, entrances = entrances,
           key = (use_links and "L" or "") .. table.concat(parts, " ") }
end
M.make_goal = make_goal

-- The cells of the walk graph g before the shut door of exit record item (기아's buildings):
-- up to three rows under its rectangle, on an examine record at its height that the up key
-- starts (it opens the door; shut, the door is a wall to the walk).
local function door_front(g, rid, item)
  local r, s = item.rect, scene_code(rid)
  if not r.z or not s then return nil end
  local room_based = u16s(s, 2) ~= 0
  local size, out = room_based and 10 or 8, nil
  for i = 0, u16s(s, 30) - 1 do
    local p = u16s(s, 28) + size * i
    local q = p + size <= #s and record_rect(s, p)
    if q and q.z == r.z and q.room == r.room and s:byte((room_based and p + 2 or p) + 4) & 0x3f == 1 then
      for y = math.max(q.y0, r.y1 + 1), math.min(q.y1, r.y1 + 3) do
        for x = math.max(q.x0, r.x0), math.min(q.x1, r.x1) do
          local k = node_key(r.room or 0, x, y, r.z)
          if g.nodes[k] then out = out or {}; out[#out + 1] = k end
        end
      end
    end
  end
  return out
end

-- Openings of the records toward the scenes of `want` in the walk graph: list of
-- { x, y, room, cells = set of keys, id }, in record order, each record's biggest first.
local function openings(g, rid, want)
  local out = {}
  local rooms = {}
  for room in pairs(g.records) do rooms[#rooms + 1] = room end
  table.sort(rooms)
  local items = {}
  for _, room in ipairs(rooms) do
    for _, item in ipairs(g.records[room]) do
      for _, e in ipairs(item.edges) do
        if want[e.to] and all_hold(e.terms, rid) then items[#items + 1] = item; break end
      end
    end
  end
  table.sort(items, function(a, b) return a.p < b.p end)
  for _, item in ipairs(items) do
    local r = item.rect
    local room = r.room or 0
    -- cells reached in the rectangle at its height; else at any height; else those before its
    -- shut door; else those within two cells of it (a record the walk only comes next to)
    local cells = {}
    local function gather(pad, any_z)
      for yy = r.y0 - pad, r.y1 + pad do
        for xx = r.x0 - pad, r.x1 + pad do
          if xx >= 0 and xx < 128 and yy >= 0 and yy < 80 then
            for zz = 0, 63 do
              if (any_z or not r.z or zz == r.z) then
                local k = node_key(room, xx, yy, zz)
                if g.nodes[k] then
                  local c = cells[yy * 256 + xx]
                  if not c then c = {}; cells[yy * 256 + xx] = c end
                  c[#c + 1] = k
                end
              end
            end
          end
        end
      end
      return next(cells) ~= nil
    end
    local front
    if not (gather(0, false) or gather(0, true)) then
      front = door_front(g, rid, item)
      for _, k in ipairs(front or {}) do
        local x, y = node_of(k)
        cells[y * 256 + x] = { k }
      end
      if not front then gather(2, true) end
    end
    -- the places reached joined 8 ways at heights one apart at most: a ledge at another
    -- height along the record (a cliff top at the map's edge) is an opening of its own
    local inset, list = {}, {}
    for _, ks in pairs(cells) do
      for _, k in ipairs(ks) do inset[k] = true; list[#list + 1] = k end
    end
    table.sort(list)
    local done, groups = {}, {}
    for _, k0 in ipairs(list) do
      if not done[k0] then
        local set, todo, cellset, group = {}, { k0 }, {}, {}
        done[k0] = true
        while #todo > 0 do
          local k = table.remove(todo)
          set[k] = true
          local x, y, z = node_of(k)
          local c = y * 256 + x
          if not cellset[c] then cellset[c] = true; group[#group + 1] = c end
          for dz = -1, 1 do
            for _, d in ipairs({ { 0, 0 }, table.unpack(STEPS) }) do
              local nx, ny, nz = x + d[1], y + d[2], z + dz
              if nx >= 0 and nx < 128 and ny >= 0 and ny < 128 and nz >= 0 and nz < 64 then
                local n = node_key(room, nx, ny, nz)
                if inset[n] and not done[n] then done[n] = true; todo[#todo + 1] = n end
              end
            end
          end
        end
        table.sort(group)
        local sx, sy = 0, 0
        for _, c in ipairs(group) do sx = sx + c % 256; sy = sy + c // 256 end
        local mx, my = sx / #group, sy / #group
        local best, bd
        for _, c in ipairs(group) do
          local dd = (c % 256 - mx) ^ 2 + (c // 256 - my) ^ 2
          if not bd or dd < bd then best, bd = c, dd end
        end
        groups[#groups + 1] = { x = best % 256, y = best // 256, room = r.room, cells = set, size = #group, item = item, front = front ~= nil,
                                id = string.format("%d:%d,%d", item.p, best % 256, best // 256) }
      end
    end
    table.sort(groups, function(a, b) return a.size > b.size end)
    for _, o in ipairs(groups) do out[#out + 1] = o end
  end
  return out
end

-- The opening of an exit toward `want` the player walks to now, or nil when the walk
-- reaches none. The openings and the steps to them are worked out again when the state
-- or the walk graph changes.
local choice_code                -- the scene the choices are of

-- The part of a scrolling scene's map the camera shows (ds:2..5, the minimap's picture):
-- x0, x1, y0, y1.
local function camera_part()
  return r8(2), math.min(r8(3) + 31, 0x7f), r8(4), math.min(r8(5) + 15, 0x4f)
end

-- Cells (y * 256 + x) joined 8 ways into groups, each marked at its cell nearest its
-- middle (as openings): cell -> { x, y, room, id }.
local function group_marks(cells, room, tag)
  local byc = {}
  do
    local list = {}
    for c in pairs(cells) do list[#list + 1] = c end
    table.sort(list)
    local done = {}
    for _, c0 in ipairs(list) do
      if not done[c0] then
        local group, todo = {}, { c0 }
        done[c0] = true
        while #todo > 0 do
          local c = table.remove(todo)
          group[#group + 1] = c
          for _, d in ipairs(STEPS) do
            local n = c + d[2] * 256 + d[1]
            if cells[n] and not done[n] then done[n] = true; todo[#todo + 1] = n end
          end
        end
        local sx, sy = 0, 0
        for _, c in ipairs(group) do sx = sx + c % 256; sy = sy + c // 256 end
        local mx, my = sx / #group, sy / #group
        local best, bd
        for _, c in ipairs(group) do
          local dd = (c % 256 - mx) ^ 2 + (c // 256 - my) ^ 2
          if not bd or dd < bd then best, bd = c, dd end
        end
        local o = { x = best % 256, y = best // 256, room = room,
                    id = string.format("%s:%d,%d", tag, best % 256, best // 256) }
        for _, c in ipairs(group) do byc[c] = o end
      end
    end
  end
  return byc
end

-- The opening of exit record item (an exit into the scene itself) that cell (x, y) of the
-- walk graph g is in, kept in g.
local function hop_opening(g, item, x, y)
  g.hop_open = g.hop_open or {}
  local byc = g.hop_open[item]
  if not byc then
    local r = item.rect
    local room = r.room or 0
    local cells = {}
    for yy = r.y0, r.y1 do
      for xx = r.x0, r.x1 do
        for zz = 0, 63 do
          if g.nodes[node_key(room, xx, yy, zz)] then cells[yy * 256 + xx] = true; break end
        end
      end
    end
    byc = group_marks(cells, r.room, "hop " .. item.p)
    g.hop_open[item] = byc
  end
  return byc[y * 256 + x] or { x = x, y = y, room = item.rect.room, id = string.format("hop %d:%d,%d", item.p, x, y) }
end

-- The part of opening o within the camera's part (x0, x1, y0, y1) that cell (x, y) is in,
-- kept in o.
local function opening_part(o, x, y, x0, x1, y0, y1)
  local key = x0 .. "," .. x1 .. "," .. y0 .. "," .. y1
  o.parts = o.parts or {}
  local byc = o.parts[key]
  if not byc then
    local cells = {}
    for k in pairs(o.cells) do
      local cx, cy = node_of(k)
      if cx >= x0 and cx <= x1 and cy >= y0 and cy <= y1 then cells[cy * 256 + cx] = true end
    end
    byc = group_marks(cells, o.room, o.id .. " part")
    o.parts[key] = byc
  end
  return byc[y * 256 + x]
end

-- Keys that take the player out where he stands (k), by the exit records there.
local function keys_out(g, k, rid)
  local out = 0
  for _, item in ipairs(g.contact[k] or {}) do out = out | leave_keys(item, rid) end
  return out
end

-- The way from place k to opening o (its steps o.dist): the opening of the first exit into
-- the scene itself it takes, or nil and the place where it comes onto o when it goes on
-- foot only (nil, nil: not known).
local function first_hop(g, o, k, rid)
  local dist = o.dist
  local cur = k
  if not dist[cur] then
    -- the player's place the count did not come to: the nearest place on he walks to, by a
    -- step taking him out only when no other comes there
    local best, bd
    local out = keys_out(g, cur, rid)
    for _, keys in ipairs({ out, out ~= 0 and 0 or nil }) do
      for _, t in ipairs(g.walk[cur] or {}) do
        local d = dist[t // 16]
        if d and t % 16 & keys == 0 and (not bd or d < bd) then best, bd = t // 16, d end
      end
      if best then break end
    end
    if not best then return nil end
    cur = best
  end
  for _ = 1, 4096 do
    local d = dist[cur]
    if not d then return nil end
    if d == 0 then return nil, cur end
    for _, h in ipairs(g.hops[cur] or {}) do
      if dist[h.to] == d - 1 and all_hold(h.e.terms, rid) then
        local x, y, _, room = node_of(cur)
        for _, item in ipairs(g.contact[cur] or {}) do
          for _, e in ipairs(item.edges) do
            if e == h.e then return hop_opening(g, item, x, y) end
          end
        end
        return { x = x, y = y, room = G.room_based and room or nil, id = "hop " .. cur }
      end
    end
    local nxt
    for _, t in ipairs(g.walk[cur] or {}) do
      if dist[t // 16] == d - 1 then nxt = t // 16; break end
    end
    if not nxt then return nil end
    cur = nxt
  end
  return nil
end

local function walk_exit(rid, want, goal)
  if choice_code ~= G.code then choice_code, walk_choice, fallback_choice, walk_mark = G.code, {}, {}, {} end
  local wkey = want_key(want) .. "|" .. (goal and goal.key or "")
  -- while the player crosses a room edge (his place already past the screen, the room
  -- not yet the next) or falls, the opening shown stays
  local held = walk_graph and walk_graph.code == G.code and walk_choice[wkey]
  if held then
    local x0, x1, y0, y1 = room_bounds(G.room_based and r8(7) * 16 + r8(6) or 0)
    local x, y = r8(0x20), r8(0x21)
    if not x0 or x < x0 or x > x1 or y < y0 or y > y1 or r8(0x2b) ~= 0 then return walk_mark[wkey] or held end
  end
  local k = player_node(rid)
  local g = walk_graph
  if not k or not g then return nil end
  local c = cached()
  c.walk = c.walk or {}
  local w = c.walk[wkey]
  if not w or w.g ~= g or w.pred ~= g.pred then
    w = { g = g, list = openings(g, rid, want) }
    for _, o in ipairs(w.list) do o.dist = steps_to(g, o.cells, rid) end
    w.pred = g.pred
    c.walk[wkey] = w
  end
  -- steps from the player: from his place, or (on a record that takes him out, or a place
  -- the steps were not counted from) one step on
  local function steps(o, first_out)
    local d = o.dist[k]
    if d then return d end
    -- the player stands where the count did not come (on the exit record he came in by):
    -- the nearest places he walks on to
    local seen, queue, head = { [k] = 0 }, { k }, 1
    while head <= #queue and head <= 256 do
      local a = queue[head]; head = head + 1
      -- not by a step taking him out (from his own place: by the keys first_out)
      local out = a == k and first_out or keys_out(g, a, rid)
      for _, t in ipairs(g.walk[a] or {}) do
        local keys = t % 16
        t = t // 16
        if seen[t] == nil and out & keys == 0 then
          seen[t] = seen[a] + 1
          local dt = o.dist[t]
          if dt then return dt + seen[t] end
          queue[#queue + 1] = t
        end
      end
    end
    return nil
  end
  -- the openings he walks to, the nearest first; when they are of more than one record,
  -- the nearest whose exit leads on toward the goal (exit_leads) and the one shown (when
  -- it does too), if any does
  -- On an exit record his first step is not one taking him out (C#22: at the foot of the
  -- cellar stairs the step back up them, through the wall, led along the map's top, job 58);
  -- by any step only when no opening is reached so.
  local reached, recs, nrec = {}, {}, 0
  local out = keys_out(g, k, rid)
  for _, first_out in ipairs({ out, out ~= 0 and 0 or nil }) do
    for i, o in ipairs(w.list) do
      local wrong = goal ~= nil
      for _, e in ipairs(o.item.edges) do
        if want[e.to] and not wrong_entrance(e, goal) then wrong = false end
      end
      local d = not wrong and steps(o, first_out)
      if d then
        reached[#reached + 1] = { o = o, d = d, i = i }
        if not recs[o.item] then recs[o.item] = true; nrec = nrec + 1 end
      end
    end
    if #reached > 0 then break end
  end
  if goal and nrec > 1 then
    table.sort(reached, function(p, q) if p.d ~= q.d then return p.d < q.d end return p.i < q.i end)
    w.leads = w.leads or {}
    local leads = w.leads[goal.key]
    if not leads then leads = {}; w.leads[goal.key] = leads end
    local function leads_on(o)
      if leads[o.id] == nil then
        local ok = false
        -- its cells in the part of a scrolling scene's map the camera shows (where the player
        -- steps onto it), if any are
        local keys, inside = {}, {}
        local vx0, vx1, vy0, vy1 = camera_part()
        for k in pairs(o.cells) do
          keys[#keys + 1] = k
          local x, y = node_of(k)
          if G.room_based or x >= vx0 and x <= vx1 and y >= vy0 and y <= vy1 then inside[#inside + 1] = k end
        end
        if #inside > 0 then keys = inside end
        table.sort(keys)
        -- before a shut door: he leaves from the record behind it
        if o.front then
          local r = o.item.rect
          keys = { node_key(r.room or 0, r.x0, r.y0, r.z) }
        end
        for _, e in ipairs(o.item.edges) do
          if want[e.to] and all_hold(e.terms, rid) and exit_leads(e, cells_of(keys), goal) then ok = true; break end
        end
        leads[o.id] = ok
      end
      return leads[o.id]
    end
    local first
    for _, r in ipairs(reached) do
      if leads_on(r.o) then first = r; break end
    end
    if first then
      local kept = { first }
      local shown = walk_choice[wkey]
      for _, r in ipairs(reached) do
        if r ~= first and shown and r.o.id == shown.id and r.d <= first.d + SWITCH and leads_on(r.o) then
          kept[#kept + 1] = r
        end
      end
      reached = kept
    end
  end
  local best, bd, last, ld
  local shown = walk_choice[wkey]
  for _, r in ipairs(reached) do
    local o, d = r.o, r.d
    if not bd or d < bd then best, bd = o, d end
    if shown and o.id == shown.id then last, ld = o, d end
  end
  if last and ld <= bd + SWITCH then best = last end
  if best then walk_choice[wkey] = best end
  -- an opening outside the part of a scrolling scene's map the camera shows (reached
  -- through an exit into the scene itself, another part of the map): the first such exit
  -- on the way, in the part the player is in
  if best and not G.room_based then
    local vx0, vx1, vy0, vy1 = camera_part()
    if best.x < vx0 or best.x > vx1 or best.y < vy0 or best.y > vy1 then
      -- an opening running out of the part (along a side): the stretch of it in the part
      -- the way comes onto; else the first exit into the scene itself the way takes
      local hop, at = first_hop(g, best, k, rid)
      local m = hop
      if not m and at then
        local x, y = node_of(at)
        if x >= vx0 and x <= vx1 and y >= vy0 and y <= vy1 then
          m = opening_part(best, x, y, vx0, vx1, vy0, vy1)
          if m then m.item = best.item end
        end
      end
      if m then walk_mark[wkey] = m; return m end
    end
  end
  walk_mark[wkey] = best
  return best
end

-- A place (x, y) of the played scrolling scene outside the part of its map the camera shows
-- (another part, reached through an exit into the scene itself): the opening of the first
-- such exit on the way the player walks there, or nil (in the part, or no walk there known).
function M.toward(rid, x, y)
  if G.room_based then return nil end
  local vx0, vx1, vy0, vy1 = camera_part()
  if x >= vx0 and x <= vx1 and y >= vy0 and y <= vy1 then return nil end
  local k = player_node(rid)
  local g = walk_graph
  if not k or not g then return nil end
  local c = cached()
  c.toward = c.toward or {}
  local key = x .. "," .. y
  local o = c.toward[key]
  if not o or o.g ~= g then
    local cells = {}
    for n in pairs(g.nodes) do
      local cx, cy = node_of(n)
      if math.abs(cx - x) <= 2 and math.abs(cy - y) <= 2 then cells[n] = true end
    end
    o = { g = g, dist = next(cells) and steps_to(g, cells, rid) or {} }
    c.toward[key] = o
  end
  return (first_hop(g, o, k, rid))
end

function M.dump_parts(put, places)
  DUMP_PARTS = true
  M.analysis()
  for _, pl in ipairs(places) do
    local rid, k, at = res.id(pl[1]), pl[2], pl[3]
    areas[rid] = nil
    local ok, why = pcall(function()
      local cells = with_probe(rid, function(env)
        local en = env.entrance(k)
        if not en then return {} end
        local rel = en.rel_x or en.rel_y
        return { at = at, { x = en.rel_x and (at[1] - en.x) & 0xff or 0, y = en.rel_y and (at[2] - en.y) & 0xff or 0, z = rel and (at[3] - en.z) & 0xff or 0 } }
      end)
      local a = cells and #cells > 0 and arrival_area(rid, k, cells, nil)
      if not a then put("PART", pl[1], k, "?", "", "", "", table.concat(at, ",")) return end
      local has, front = {}, {}
      for item in pairs(area_touch(a)) do for _, x in ipairs(item.edges) do has[x.rec] = true end end
      -- 닫힌 문 앞 (door_front 와 같은 규칙)
      local s = scene_code(rid)
      local room_based = u16s(s, 2) ~= 0
      local size = room_based and 10 or 8
      local at_cell = {}
      for n in pairs(a.nodes) do local x, y, z, room = node_of(n); at_cell[(room_based and room or 0) .. "," .. x .. "," .. y .. "," .. z] = true end
      for room, items in pairs(a.g.records) do for _, item in ipairs(items) do
        local r = item.rect
        if r.z and not has[item.edges[1].rec] then
          for i = 0, u16s(s, 30) - 1 do
            local p = u16s(s, 28) + size * i
            local q = p + size <= #s and record_rect(s, p)
            if q and q.z == r.z and q.room == r.room and s:byte((room_based and p + 2 or p) + 4) & 0x3f == 1 then
              for y = math.max(q.y0, r.y1 + 1), math.min(q.y1, r.y1 + 3) do for x = math.max(q.x0, r.x0), math.min(q.x1, r.x1) do
                if at_cell[(r.room or 0) .. "," .. x .. "," .. y .. "," .. r.z] then for _, e in ipairs(item.edges) do front[e.rec] = true end end
              end end
            end
          end
        end
      end end
      -- 카메라 범위 끝에 걸친 출구: 두 칸 안
      local flat = {}
      for n in pairs(a.nodes) do local x, y, z, room = node_of(n); flat[((room_based and room or 0) * 128 + y) * 128 + x] = true end
      for room, items in pairs(a.g.records) do for _, item in ipairs(items) do
        local r = item.rect
        if not has[item.edges[1].rec] and item.edges[1].to ~= rid then
          for y = math.max(0, r.y0 - 2), math.min(127, r.y1 + 2) do for x = math.max(0, r.x0 - 2), math.min(127, r.x1 + 2) do
            if flat[((r.room or 0) * 128 + y) * 128 + x] then for _, e in ipairs(item.edges) do front[e.rec] = true end end
          end end
        end
      end end
      local function l(t) local o = {} for k in pairs(t) do o[#o + 1] = k end table.sort(o) return table.concat(o, ",") end
      local by, o = {}, {}
      for n in pairs(a.nodes) do local x, y, _, room = node_of(n); by[(room_based and room or 0) .. ":" .. x // 2 .. ":" .. y // 2] = true end
      for q in pairs(by) do o[#o + 1] = q end
      table.sort(o)
      put("PART", pl[1], k, "ok", l(has), l(front), table.concat(o, " "), table.concat(at, ","))
    end)
    if not ok then put("PART", pl[1], k, "E", tostring(why):sub(1, 150), "", "", "") end
  end
  -- 전체 연결 (검토용)
  if #places == 1 then return end
  for rid, list in pairs(graph) do for _, e in ipairs(list) do put("EDGE", res.tag(rid), e.rec, res.tag(e.to), e.entrance) end end
end

-- Entrances of the scene loaded in the map browser (preview) with both coordinates given:
-- the starts of the walk there.
-- An entrance that keeps one coordinate (arriving along a side) starts the walk at every
-- cell of that line where a figure stands (its height is kept as well: the lowest).
local function preview_seeds()
  local info = preview.info()
  local out = {}
  if not info or info.room_based then return out end
  local stands = stands_on(PREVIEW, 0, 80)
  for k = 0, info.entrances - 1 do
    local e = preview.entrance(k)
    if e and not (e.rel_x and e.rel_y) then
      if not e.rel_x and not e.rel_y then
        if e.x < 0x80 and e.y < 0x50 then out[#out + 1] = { x = e.x, y = e.y, z = e.z } end
      else
        -- the height is kept too: the lowest a figure stands at there
        for v = 0, e.rel_x and 0x7e or 0x4f do
          local x, y = e.rel_x and v or e.x, e.rel_y and v or e.y
          if x < 0x7f and y < 0x50 then
            for z = 1, 62 do
              if stands(x, y, z) then out[#out + 1] = { x = x, y = y, z = z }; break end
            end
          end
        end
      end
    end
  end
  return out
end

-- Check table of the exit openings: every exit record leading to another scene, the cells
-- the guide marks (--job-guide-anchors OUT).
-- --ride-records OUT: the records of every scene stepped on (not asking the action key) that
-- take the player to no other scene and start an event of the every-frame script (ds:0x430..
-- 0x435 set), as tab separated rows (scene, record, x0, x1, y0, y1,
-- z, room column, room row, flags): where tools/ride_probe.py looks for rides (a mine cart)
-- moving the player within a scene.
function M.dump_ride_records(path)
  M.analysis()
  local rows = {}
  for _, tag in ipairs(scene.list()) do
    local rid = res.id(tag)
    local s = scene_code(rid)
    if s then
      local room = u16s(s, 2) ~= 0
      local size = room and 10 or 8
      local exits, starts = {}, {}
      for _, e in ipairs(graph[rid] or {}) do if e.p then exits[e.p] = true end end
      local c = select(2, scene_code(rid))
      local roots = roots_of(s)
      for _, r in ipairs(roots) do
        if r.kind == "record" then
          local ok, steps = pcall(root_steps, c, r.off)
          for _, st in ipairs(ok and steps or {}) do
            if st.op == "trigger" then starts[r.p] = true end
          end
        end
      end
      for k = 0, u16s(s, 30) - 1 do
        local p = u16s(s, 28) + size * k
        if p + size > #s then break end
        local r = record_rect(s, p)
        local fl = s:byte((room and p + 2 or p) + 4) or 0
        if r and r.z and not r.open and not exits[p] and starts[p] and fl & 0x10 == 0 then
          rows[#rows + 1] = table.concat({ tag, k, r.x0, r.x1, r.y0, r.y1, r.z,
            room and s:byte(p + 1) or "", room and s:byte(p + 2) or "", string.format("%02x", fl) }, "\t")
        end
      end
    end
  end
  engine.write_file(path, table.concat(rows, "\n") .. "\n")
end

function M.dump_anchors(path)
  M.analysis()
  local rows = { "장면\t조사 자리\t가는 장면과 조건\t열린 좌표\t가운데 X\t가운데 Y\t입구 자리\t걷기 시작 칸 수\t입구 칸 수" }
  local rids = {}
  for rid in pairs(graph) do rids[#rids + 1] = rid end
  table.sort(rids)
  for _, rid in ipairs(rids) do
    if preview.load(rid) then
      local said = {}
      for _, e in ipairs(graph[rid]) do
        if e.p and not said[e.p] then
          said[e.p] = true
          local a = exit_anchors(rid, e.p, PREVIEW, preview_seeds(), "entrances")
          local open = (e.pos.open_x and "X" or "") .. (e.pos.open_y and "Y" or "")
          local cells = {}
          for _, sp in ipairs(a or {}) do cells[#cells + 1] = sp.x .. "," .. sp.y end
          local sizes = {}
          for _, sp in ipairs(a or {}) do sizes[#sizes + 1] = tostring(sp.size) end
          local seeds = preview_seeds()
          local sd = { tostring(#seeds) }
          local U = engine.utf8
          rows[#rows + 1] = table.concat({ res.tag(rid) .. " " .. U(G.place_name(scene_place[rid] or 0)),
            tostring(e.rec), res.tag(e.to) .. " " .. U(G.place_name(scene_place[e.to] or 0)) .. " " .. M.terms_text(e.terms), open,
            tostring(e.pos.x), tostring(e.pos.y), table.concat(cells, " "), table.concat(sd, " "),
            table.concat(sizes, " ") }, "\t")
        end
      end
    end
  end
  engine.write_file(path, "\239\187\191" .. table.concat(rows, "\r\n") .. "\r\n")
end

-- Check table of the ways out of each scrolling scene: from each entrance (an entrance
-- along a side: one start for each stretch of that side a walk joins), the exit taken
-- toward each scene it borders, through the scene's exits into itself; and the borders
-- crossed one way only (--job-guide-ways OUT).
function M.dump_ways(path)
  M.analysis()
  local U = engine.utf8
  local function name(rid) return res.tag(rid) .. " " .. U(G.place_name(scene_place[rid] or 0)) end
  local rows = { "장면\t시작\t가는 장면\t출구 조사 자리\t안에서 거친 출구 수\t표시 X\t표시 Y\t비고" }
  local rids = {}
  for rid in pairs(graph) do rids[#rids + 1] = rid end
  table.sort(rids)
  for _, rid in ipairs(rids) do
    local info = preview.load(rid) and preview.info()
    if info and not info.room_based then
      local outs, seen_to = {}, {}
      for _, e in ipairs(graph[rid]) do
        if e.to ~= rid and not seen_to[e.to] then seen_to[e.to] = true; outs[#outs + 1] = e.to end
      end
      local stands = stands_on(PREVIEW, 0, 80)
      local starts = {}
      for k = 0, info.entrances - 1 do
        local en = preview.entrance(k)
        if en and not en.rel_x and not en.rel_y then
          starts[#starts + 1] = { x = en.x, y = en.y, z = en.z, label = "입구 " .. k }
        elseif en and not (en.rel_x and en.rel_y) then
          -- one start per stretch of the side
          local last
          for v = 0, en.rel_x and 0x7e or 0x4f do
            local x, y = en.rel_x and v or en.x, en.rel_y and v or en.y
            local hit
            if x < 0x7f and y < 0x50 then
              for z = 1, 62 do
                if stands(x, y, z) then hit = z; break end
              end
            end
            if hit and not last then
              starts[#starts + 1] = { x = x, y = y, z = hit, label = string.format("입구 %d (%d,%d)", k, x, y) }
            end
            last = hit
          end
        end
      end
      for _, st in ipairs(starts) do
        for _, to in ipairs(outs) do
          local sp, e, hops = inner_way(rid, { [to] = true }, PREVIEW, preview.entrance, st,
            string.format("start:%d,%d,%d", st.x, st.y, st.z))
          rows[#rows + 1] = table.concat({ name(rid), st.label, name(to), e and tostring(e.rec) or "",
            sp and tostring(hops) or "", sp and tostring(sp.x) or "", sp and tostring(sp.y) or "",
            sp and "" or "이 시작에서 걸어서 닿는 출구 없음" }, "\t")
        end
      end
    end
  end
  -- borders crossed one way only
  rows[#rows + 1] = ""
  rows[#rows + 1] = "한쪽으로만 이어진 장면\t\t가는 장면"
  for _, rid in ipairs(rids) do
    local done = {}
    for _, e in ipairs(graph[rid]) do
      if e.to ~= rid and not done[e.to] then
        done[e.to] = true
        local back = false
        for _, f in ipairs(graph[e.to] or {}) do if f.to == rid then back = true end end
        if not back then rows[#rows + 1] = name(rid) .. "\t\t" .. name(e.to) end
      end
    end
  end
  engine.write_file(path, "\239\187\191" .. table.concat(rows, "\r\n") .. "\r\n")
end

-- Marks of scene `rid` in map cells: { x, y, room = ry * 16 + rx or nil, exit = bool }.
-- live: rid is the current scene (objects where they stand, the player's place for exits
-- open along a side). objs (optional, other scenes): object index -> { x, y, room } as the
-- map browser has set the scene up.
local exit_marks

function M.marks(rid, live_scene, objs, map)
  local p = M.plan(rid)
  local out = {}
  local hx, hy = r8(0x20), r8(0x21)
  local function room_of(rx, ry)
    if rx and ry and rx & 0x80 == 0 and ry & 0x80 == 0 then return ry * 16 + rx end
    return nil
  end
  local function obj_mark(k, x, y, rx, ry)
    if live_scene and k < G.field.count() then
      local a = obj_addr(k)
      if r8(a + 0xc) & 0x80 ~= 0 then return end
      local room
      if G.room_based then
        -- an object stands in the current room only
        room = r8(7) * 16 + r8(6)
      end
      out[#out + 1] = { x = r8(a), y = r8(a + 1), room = room }
    elseif objs and objs[k] then
      out[#out + 1] = { x = objs[k].x, y = objs[k].y, room = objs[k].room }
    elseif x then
      out[#out + 1] = { x = x, y = y, room = room_of(rx, ry) }
    end
  end
  -- a person to go to: where he stands, in a room scene in every room he is met in
  local function person_mark(t)
    local at = present_in(rid)[t.obj]
    if at and (G.room_based or not live_scene) then
      local cur = live_scene and r8(7) * 16 + r8(6)
      for _, o in ipairs(at) do
        if o.room == cur then obj_mark(t.obj, t.x, t.y, t.rx, t.ry)
        else out[#out + 1] = { x = o.x, y = o.y, room = o.room } end
      end
    else
      obj_mark(t.obj, t.x, t.y, t.rx, t.ry)
    end
  end
  for _, t in ipairs(p.here) do
    if t.trigger then
      -- an event started on entering a room or by a script: the people it shows, else
      -- the talker / record / room
      local n = #out
      local here_room = live_scene and G.room_based and r8(7) * 16 + r8(6) or nil
      -- one mark for the people an event shows: the first with a name
      local pick
      for _, o in ipairs(t.shown or {}) do
        if not pick or (pick.name or "") == "" and (o.name or "") ~= "" then pick = o end
      end
      for _, o in ipairs({ pick }) do
        local a = obj_addr(o.obj)
        -- in a room scene an object index is the room's own: its place now only in its room
        if live_scene and o.obj < G.field.count() and r8(a + 0xc) & 0x80 == 0
          and (not G.room_based or o.room == here_room) then
          out[#out + 1] = { x = r8(a), y = r8(a + 1), room = G.room_based and r8(7) * 16 + r8(6) or nil }
        elseif objs and objs[o.obj] then
          out[#out + 1] = { x = objs[o.obj].x, y = objs[o.obj].y, room = o.room or objs[o.obj].room }
        else
          out[#out + 1] = { x = o.x, y = o.y, room = o.room }
        end
      end
      if #out == n then
        if (t.kind == "talk" or t.kind == "anim") and t.obj then
          person_mark(t)
        elseif t.x then
          out[#out + 1] = { x = t.x, y = t.y, room = room_of(t.rx, t.ry) }
        end
      end
    elseif t.kind == "talk" or t.kind == "anim" then
      person_mark(t)
    elseif t.kind == "record" and t.x then
      local x, y = t.x, t.y
      if t.open_x and live_scene then x = hx end
      if t.open_y and live_scene then y = hy end
      out[#out + 1] = { x = x, y = y, room = room_of(t.rx, t.ry) }
    elseif t.kind == "scene" then
      local n = #out
      for _, o in ipairs(t.shown or {}) do
        if live({ op = "show", obj = o.obj }, rid) then
          obj_mark(o.obj, o.x, o.y, o.room and o.room % 16, o.room and o.room // 16)
        end
      end
      -- a step of entering one room (a battle there): that room
      if #out == n and t.rx and t.x then
        out[#out + 1] = { x = t.x, y = t.y, room = room_of(t.rx, t.ry) }
      end
    end
  end
  -- one mark for the cells next to each other in a room (a person shown by an event
  -- standing beside the cell the event starts at)
  do
    local kept = {}
    for _, m in ipairs(out) do
      local dup = false
      for _, o in ipairs(kept) do
        if o.room == m.room and math.abs(o.x - m.x) <= 1 and math.abs(o.y - m.y) <= 1 then
          dup = true; break
        end
      end
      if not dup then kept[#kept + 1] = m end
    end
    out = kept
  end
  if live_scene then
    -- in another part of the map: the exit into the scene itself the way takes
    for i, m in ipairs(out) do
      local hop = M.toward(rid, m.x, m.y)
      if hop then out[i] = { x = hop.x, y = hop.y, room = hop.room, exit = true } end
    end
  end
  if #out > 0 or #p.next == 0 then return out, p end
  local want = {}
  for _, n in ipairs(p.next) do want[n] = true end
  local goal = job_goal()
  -- a next scene with places in more than one part of it: the exit to each of them, so that
  -- a way in that leads to one only is not the only one shown. Places each met by their own
  -- entrance (J#112: a miner at each of the three ways in from J#84) go by entrance, places
  -- standing at known cells (J#54: the dig spots, the far left, middle and right reached by
  -- three exits of J#52) one by one: an exit leading to more of them is shown once.
  local rest, any_rest, split = {}, false, {}
  for _, to in ipairs(p.next) do
    local by, n = goal.entrances[to], 0
    for _ in pairs(by or {}) do n = n + 1 end
    local groups = {}
    if n > 1 then
      local ens = {}
      for en in pairs(by) do ens[#ens + 1] = en end
      table.sort(ens)
      for _, en in ipairs(ens) do
        local g = { key = "E" .. en }
        for _, sp in ipairs(goal.spots) do
          if sp.rid == to and sp.entrance == en then g[#g + 1] = sp end
        end
        groups[#groups + 1] = g
      end
    else
      local at, placed = {}, true
      for _, sp in ipairs(goal.spots) do
        if sp.rid == to then
          if not sp.x or sp.whole then placed = false; break end
          local key = string.format("%d,%d,%s", sp.x, sp.y, tostring(sp.room))
          if not at[key] then at[key] = { key = key }; groups[#groups + 1] = at[key] end
          table.insert(at[key], sp)
        end
      end
      if not placed then groups = {} end
    end
    if #groups > 1 then split[#split + 1] = { to = to, groups = groups }
    else rest[to] = true; any_rest = true end
  end
  out = any_rest and exit_marks(rid, rest, live_scene, map, goal) or {}
  local c = cached()
  c.part_goals = c.part_goals or {}
  for _, sc in ipairs(split) do
    for _, g in ipairs(sc.groups) do
      local gkey = goal.key .. "/" .. sc.to .. "/" .. g.key
      local sub = c.part_goals[gkey]
      if not sub then
        local spots = {}
        for _, sp in ipairs(g) do spots[#spots + 1] = sp end
        sub = make_goal(spots, all_hold, false)
        c.part_goals[gkey] = sub
      end
      for _, m in ipairs(exit_marks(rid, { [sc.to] = true }, live_scene, map, sub)) do
        local dup = false
        for _, o in ipairs(out) do
          if o.room == m.room and math.abs(o.x - m.x) <= 1 and math.abs(o.y - m.y) <= 1 then
            dup = true; break
          end
        end
        if not dup then out[#out + 1] = m end
      end
    end
  end
  return out, p
end

-- The place of a mark on exit record rec of scene rid: that of the record's arrow
-- (lua/exit_spots.lua) nearest to (x, y), the opening the way takes; in the scrolling scene
-- played only one in the part of the map the camera shows. (x, y) itself when there is none.
local function exit_place(rid, rec, x, y, live_scene)
  local vx0, vx1, vy0, vy1 = 0, 0x7f, 0, 0x7f
  if live_scene and not G.room_based then vx0, vx1, vy0, vy1 = camera_part() end
  local bx, by, bd = x, y, nil
  for _, sp in ipairs((exit_spots[res.tag(rid)] or {})[rec] or {}) do
    local d = math.abs(sp[1] - x) + math.abs(sp[2] - y)
    if sp[1] >= vx0 and sp[1] <= vx1 and sp[2] >= vy0 and sp[2] <= vy1 and (not bd or d < bd) then
      bx, by, bd = sp[1], sp[2], d
    end
  end
  return bx, by
end

-- The played scene is in parts not joined on foot (`from` of lua/exit_spots.lua) and no exit
-- toward the scenes of `want` is in the player's: the exit of his part whose scene is nearest
-- the goal by the ways not through this scene again, unless it is farther from it than this
-- scene (the guide there would send him back). nil: not so.
local function part_exit(rid, want, goal)
  local spots = exit_spots[res.tag(rid)]
  local recs = goal and spots and spots.from and spots.from[r8(0x19)]
  if not recs then return nil end
  local mine = {}
  for _, k in ipairs(recs) do mine[k] = true end
  local near, best, bd = goal_dist(goal)[rid] or 0, nil, nil
  local dist = goal_dist(goal, rid)
  for _, e in ipairs(graph[rid] or {}) do
    if mine[e.rec] and all_hold(e.terms, rid) then
      if want[e.to] then return nil end
      local d = e.to ~= rid and dist[e.to]
      if d and d <= near and (not bd or d < bd) then best, bd = e, d end
    end
  end
  return best
end

-- Marks of the exits of scene rid toward the scenes of set `want` (the scenes entered first
-- on a way): the played scene, the opening the player walks to in the fewest steps
-- (walk_exit; from a part of the scene the way does not leave from, part_exit), else the
-- record nearest to him; another scene (the map browser), the opening of
-- each such record; each mark stands where the exit's arrow does (exit_place). Also used by the main story guide (lua/mainguide.lua).
function exit_marks(rid, want, live_scene, map, goal)
  local seeds, seed_key
  if live_scene then
    seeds, seed_key = { { x = r8(0x20), y = r8(0x21), z = r8(0x22) } }, "hero"
    map = map or PLAYED
  elseif map then
    seeds, seed_key = preview_seeds(), "entrances"
  end
  local hx, hy = r8(0x20), r8(0x21)
  local function room_of(rx, ry)
    if rx and ry and rx & 0x80 == 0 and ry & 0x80 == 0 then return ry * 16 + rx end
    return nil
  end
  if live_scene then
    local e = part_exit(rid, want, goal)
    if e then
      local sp = exit_spots[res.tag(rid)][e.rec][1]
      return { { x = sp[1], y = sp[2], room = room_of(e.rx, e.ry), exit = true } }
    end
    local o = walk_exit(rid, want, goal)
    if o then
      local x, y = o.x, o.y
      if o.item then x, y = exit_place(rid, o.item.edges[1].rec, x, y, true) end
      return { { x = x, y = y, room = o.room, exit = true } }
    end
  end
  -- no opening the walk reaches: the records' openings (or middles) by the distance on the
  -- map, the one shown kept until another is nearer by more than SWITCH cells
  local best, bd, kept, kd
  local fkey = live_scene and want_key(want) .. "|" .. (goal and goal.key or "")
  local shown = fkey and fallback_choice[fkey]
  -- worked out again when the player's place, the one shown or the state changes
  local memo, mkey
  if live_scene then
    local c = cached()
    c.fallback = c.fallback or {}
    memo = c.fallback
    mkey = string.format("%s/%d,%d,%d,%d,%d/%s/%s", fkey, hx, hy, r8(0x22), r8(6), r8(7), tostring(shown),
      goal and goal.key or "")
    if memo[mkey] then return memo[mkey] end
  end
  local cur_room = live_scene and G.room_based and r8(7) * 16 + r8(6) or nil
  local cands = {}
  for _, e in ipairs(graph[rid] or {}) do
    if want[e.to] and e.pos and all_hold(e.terms, rid) and not wrong_entrance(e, goal) then
      -- the openings of the record where it can be walked into, else its middle
      local spots = map and e.p and exit_anchors(rid, e.p, map, seeds, seed_key)
      if not spots then
        local x, y = e.pos.x, e.pos.y
        if e.pos.open_x and live_scene then x = hx end
        if e.pos.open_y and live_scene then y = hy end
        spots = { { x = x, y = y } }
      end
      -- the played scrolling scene: a spot outside the part of the map the camera shows
      -- moved onto the record's stretch in it nearest the player, when it runs through it
      -- (a record along a whole side)
      local r = live_scene and not G.room_based and e.p and scene_code(rid) and record_rect(scene_code(rid), e.p)
      if r and not r.open then
        local vx0, vx1, vy0, vy1 = camera_part()
        local ax0, ax1, ay0, ay1 = math.max(r.x0, vx0), math.min(r.x1, vx1), math.max(r.y0, vy0), math.min(r.y1, vy1)
        if ax0 <= ax1 and ay0 <= ay1 then
          for i, sp in ipairs(spots) do
            if sp.x < vx0 or sp.x > vx1 or sp.y < vy0 or sp.y > vy1 then
              spots[i] = { x = math.max(ax0, math.min(ax1, hx)), y = math.max(ay0, math.min(ay1, hy)), z = sp.z }
            end
          end
        end
      end
      cands[#cands + 1] = { e = e, spots = spots }
    end
  end
  -- those whose exit leads on toward the goal, when some do (exit_leads)
  local nrec, recs = 0, {}
  for _, cd in ipairs(cands) do
    if not recs[cd.e.p or cd.e] then recs[cd.e.p or cd.e] = true; nrec = nrec + 1 end
  end
  if goal and nrec > 1 then
    local kept = {}
    for _, cd in ipairs(cands) do
      local cells = {}
      for _, sp in ipairs(cd.spots) do cells[#cells + 1] = { x = sp.x, y = sp.y, z = sp.z or r8(0x22) } end
      if exit_leads(cd.e, cells, goal) then kept[#kept + 1] = cd end
    end
    if #kept > 0 then cands = kept end
  end
  for _, cd in ipairs(cands) do
    local e, spots = cd.e, cd.spots
    do
      local room = room_of(e.rx, e.ry)
      if not live_scene then spots = { spots[1] } end
      for i, sp in ipairs(spots) do
        local d = math.abs(sp.x - hx) + math.abs(sp.y - hy)
        if live_scene and not G.room_based then
          -- a cell outside the part of the map the camera shows comes after those in it
          local vx0, vx1, vy0, vy1 = camera_part()
          if sp.x < vx0 or sp.x > vx1 or sp.y < vy0 or sp.y > vy1 then d = d + 1000 end
        end
        if cur_room and room and room ~= cur_room then
          d = d + 1000 * (math.abs(room % 16 - cur_room % 16) + math.abs(room // 16 - cur_room // 16))
        end
        local mx, my = exit_place(rid, e.rec, sp.x, sp.y, live_scene)
        local m = { x = mx, y = my, room = room, exit = true, id = e.p .. ":" .. i }
        if live_scene then
          if not bd or d < bd then best, bd = { m }, d end
          if shown and m.id == shown and (not kd or d < kd) then kept, kd = { m }, d end
        else
          best = best or {}
          best[#best + 1] = m
        end
      end
    end
  end
  if live_scene then
    if kept and kd <= bd + SWITCH then best = kept end
    fallback_choice[fkey] = best and best[1].id
    memo[mkey] = best or {}
  end
  return best or {}
end
M.exit_marks = exit_marks

-- Shared with the main story guide (lua/mainguide.lua): the scene
-- code, rooms of a cell, the state cache (worked out again when the scene or the state
-- changes), the terms test, the objects standing in a scene.
M.scene_code = scene_code
M.rooms_at = rooms_at
M.cached = cached
M.present_in = present_in
M.all_hold = all_hold

-- Terms of a script of scene rid, with its event numbers (ds:0x430..0x435 == value) asked
-- of the scripts that store them (triggers): such a number holds only when one of those
-- scripts can run as the flags stand now. Away from the scene the event numbers are not
-- known and all_hold lets them pass; a scene script waiting on an event nothing can start
-- any more (a cave's way out after its fight) is not a way.
function M.event_hold(ts, rid, seen)
  if not all_hold(ts, rid) then return false end
  if G.code and G.code.rid == rid then return true end
  seen = seen or {}
  for k, t in pairs(ts) do
    if t.kind == "mem" and t.pos and t.addr >= 0x430 and t.addr < 0x436 then
      local ok = false
      for _, g in ipairs(triggers[rid] and triggers[rid][k] or {}) do
        if not seen[g] then
          seen[g] = true
          if M.event_hold(g.terms, rid, seen) then ok = true break end
        end
      end
      if not ok then return false end
    end
  end
  return true
end

function M.links()
  M.analysis()
  return links
end

-- Edge e of scene rid is an event of the story, not a way out: its record starts it once,
-- setting a flag the way asks to be off (J#69: finding 섀넌 sets 0x52 and the scene's script
-- then takes the party to B#2). A lift or a warp tile works again each time.
function story_event(rid, e)
  if not e.event then return false end
  for _, t in pairs(e.terms) do
    if t.kind == "flag" and not t.pos then
      for _, g in ipairs(setters["f" .. t.flag .. "+"] or {}) do
        if g.rid == rid and g.kind == "record" and g.rec == e.rec then return true end
      end
    end
  end
  return false
end

-- Exit records of scene rid that take the player into another scene as the flags stand
-- now (an op 14 of the record's script whose terms hold, event_hold; the lifts of
-- event_exits too), for the exit arrows (lua/corner.lua exit_arrows): { rect =
-- record_rect's, fl = the record's flags, to = { rid ... }, spots = its places { x, y } in
-- lua/exit_spots.lua (nil: none there) }, or nil while the scripts are not all read. Left
-- out: records of every room or of the whole map, and,
-- when the table has no place for them, events of the story (story_event), records on
-- another object than the player (fl 0x10) and op 14 into the scene itself. Added: the ways of the table that are no exit record's
-- (its `to`; no rect: the spot is all).
function M.exit_records(rid)
  if not read_done then return nil end
  local c = cached()
  c.exits = c.exits or {}
  if c.exits[rid] then return c.exits[rid] end
  local out, by_p = {}, {}
  local table_of = exit_spots[res.tag(rid)] or {}
  local s = scene_code(rid)
  if s then
    local room = u16s(s, 2) ~= 0
    for _, e in ipairs(graph[rid] or {}) do
      local spots = table_of[e.rec]
      if e.p and (e.to ~= rid or spots) and by_p[e.p] ~= false and spot_open(spots) and (spots or not story_event(rid, e))
         and M.event_hold(e.terms, rid) then
        local item = by_p[e.p]
        if not item then
          local r = record_rect(s, e.p)
          local fl = s:byte((room and e.p + 2 or e.p) + 4)
          if r and not r.open and (fl & 0x10 == 0 or spots) then
            item = { rect = r, fl = fl, to = {}, has = {}, spots = spots }
            out[#out + 1] = item
          else
            item = false
          end
          by_p[e.p] = item
        end
        if item and not item.has[e.to] then
          item.has[e.to] = true
          item.to[#item.to + 1] = e.to
        end
      end
    end
  end
  for _, spots in pairs(table_of) do
    if spots.to and spot_open(spots) then
      local sp = spots[1]
      out[#out + 1] = { rect = { x0 = sp[1], x1 = sp[1], y0 = sp[2], y1 = sp[2] }, fl = 0x20,
                        to = { res.id(spots.to) }, spots = spots }
    end
  end
  c.exits[rid] = out
  return out
end

-- Examine / exit records of scene rid, in order (record n at [n + 1]): { x, y (the bytes:
-- 0x80 and up = open), rx, ry (room scenes), pos = warp.exit_position's (x, y, open_x,
-- open_y) or nil }. Read once per scene.
local records_cache, objects_cache = {}, {}
function M.records(rid)
  if records_cache[rid] then return records_cache[rid] end
  local s = scene_code(rid)
  if not s then return {} end
  local room = u16s(s, 2) ~= 0
  local size = room and 10 or 8
  local out = {}
  for k = 0, u16s(s, 30) - 1 do
    local p = u16s(s, 28) + size * k
    if p + size > #s then break end
    local q = room and p + 2 or p
    out[k + 1] = { x = s:byte(q + 1), y = s:byte(q + 2), rx = room and s:byte(p + 1) or nil,
                   ry = room and s:byte(p + 2) or nil, pos = warp.exit_position(s, p, room) }
  end
  records_cache[rid] = out
  return out
end

-- Objects of scene rid: their places in the object table ([k] = { x, y, room }).
-- In a room scene also the room (ry * 16 + rx) whose screen holds it. Read once per scene.
function M.objects(rid)
  if objects_cache[rid] then return objects_cache[rid] end
  local s = scene_code(rid)
  if not s then return {} end
  local room = u16s(s, 2) ~= 0
  local out = {}
  for k = 1, u16s(s, 22) - 1 do
    local x, y = object_place(s, k)
    out[k] = { x = x, y = y, room = room and rooms_at(s, x, y)[1] or nil }
  end
  objects_cache[rid] = out
  return out
end

-- ---------------------------------------------------------------------------------------
-- Text for the table (TSV) and the log

local function flag_text(f) return string.format("0x%X", f) end

local function terms_text(ts, job)
  local keys = {}
  for k in pairs(ts) do keys[#keys + 1] = k end
  table.sort(keys)
  local out = {}
  for _, k in ipairs(keys) do
    local t = ts[k]
    if t.kind == "flag" then out[#out + 1] = (t.pos and "" or "!") .. "flag " .. flag_text(t.flag)
    elseif t.kind == "taken" and t.job ~= job then out[#out + 1] = (t.pos and "" or "!") .. "taken " .. t.job
    elseif t.kind == "state" and not (t.job == job and t.state == 2 and t.pos) then
      out[#out + 1] = string.format("job %d %s %d", t.job, t.pos and "==" or "!=", t.state)
    elseif t.kind == "item" then out[#out + 1] = (t.pos and "" or "!") .. "item " .. t.item
    elseif t.kind == "mem" and t.addr >= 0x436 and t.addr < 0x900 then
      out[#out + 1] = string.format("[0x%X] %s %d", t.addr, t.pos and "==" or "!=", t.value)
    end
  end
  return table.concat(out, " && ")
end
M.terms_text = terms_text

local function step_text(st)
  if st.op == "flag_set" then return "set " .. flag_text(st.flag) end
  if st.op == "flag_clear" then return "clear " .. flag_text(st.flag) end
  if st.op == "job_set" then return string.format("job %d = %d", st.job, st.state) end
  if st.op == "show" then return "show obj " .. st.obj end
  if st.op == "battle_once" then return "battle once " .. flag_text(st.flag) end
  if st.op == "store" then return string.format("[0x%X] = %s", st.addr, tostring(st.value)) end
  return st.op .. " " .. tostring(st.arg)
end
M.step_text = step_text

-- Log line of the guide now (headless checks: --job-guide-at N).
function M.log_plan()
  local U = engine.utf8
  local j = r8(0x8df)
  local targets, why = M.targets()
  G.log(string.format("job guide: scene %s job %d state %d (%s), %d target(s)", G.code and res.tag(G.code.rid) or "?",
    j, j ~= 0 and vm.job_get(j) or 0, why, #targets))
  for _, t in ipairs(targets) do
    G.log(string.format("  target %s %s %s %s (%s,%s)", t.tag, t.kind, tostring(t.obj or t.rec or t.word),
      U(t.name or ""), tostring(t.x), tostring(t.y)))
  end
  if engine.arg("job-guide-verbose") and j ~= 0 then
    for _, p in ipairs(places[j] or {}) do
      local bad, lv = {}, {}
      for _, t in pairs(p.terms) do
        if not holds(t, p.rid) then bad[#bad + 1] = terms_text({ x = t }, -1) end
      end
      for _, st in ipairs(p.steps) do if live(st, p.rid) then lv[#lv + 1] = step_text(st) end end
      G.log(string.format("  place %s %s %s: fails [%s] live [%s]", p.tag, p.kind, tostring(p.obj or p.rec or p.word),
        table.concat(bad, ", "), table.concat(lv, ", ")))
      for k, t in pairs(p.terms) do
        if not holds(t, p.rid) then
          for _, g in ipairs(setters[k] or {}) do
            G.log(string.format("    setter %s: %s %s %s if %s", k, g.tag, g.kind, tostring(g.obj or g.rec or g.word), terms_text(g.terms, -1)))
          end
        end
      end
    end
  end
  -- --job-guide-plan TAG: the plan of another scene too
  local other = engine.arg("job-guide-plan")
  if other and res.id(other) then
    local p = M.plan(res.id(other))
    local nx = {}
    for _, n in ipairs(p.next) do nx[#nx + 1] = res.tag(n) end
    G.log(string.format("  plan %s: here %d, next %s, dist %s", other, #p.here, table.concat(nx, " "), tostring(p.dist)))
  end
  if G.code then
    local marks, p = M.marks(G.code.rid, true)
    local nx = {}
    for _, n in ipairs(p.next) do nx[#nx + 1] = res.tag(n) end
    G.log(string.format("  here %d, next %s, dist %s", #p.here, table.concat(nx, " "), tostring(p.dist)))
    for _, m in ipairs(marks) do
      G.log(string.format("  mark x %d y %d room %s%s", m.x, m.y, tostring(m.room), m.exit and " exit" or ""))
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- Table of every job's places (--job-guide-dump OUT): UTF-8 TSV with a BOM, one row per
-- place, then the report row. Stage = 1 + the highest stage of the job's places that set
-- a flag or give an item this place asks for (the order a play meets them).

local KIND_TEXT = { talk = "말 걸기", anim = "인물 자동 행동", record = "조사·출구 자리" }
local WORD_TEXT = { [6] = "장면 매 프레임 w6", [7] = "장면 들어갈 때 w7", [8] = "장면 들어간 뒤 w8",
                    [9] = "장면 매 프레임 w9", [18] = "방 들어갈 때 w18" }

local function item_text(i)
  local ok, name = pcall(G.item_name, i)
  name = ok and name and name ~= "" and engine.utf8(name) or nil
  return name and string.format("%d %s", i, name) or tostring(i)
end

local function term_text_ko(t, job)
  if t.kind == "flag" then
    return string.format("%s0x%X %s", t.flag < LOCAL_FLAGS and "장면 플래그 " or "플래그 ", t.flag, t.pos and "켜짐" or "꺼짐")
  elseif t.kind == "taken" then
    if t.job == job and t.pos then return nil end
    return string.format("받은 의뢰 %s %d", t.pos and "=" or "≠", t.job)
  elseif t.kind == "state" then
    if t.job == job and t.state == 2 and t.pos then return nil end
    return string.format("의뢰 %d 상태 %s %d", t.job, t.pos and "=" or "≠", t.state)
  elseif t.kind == "item" then
    return string.format("도구 %s %s", item_text(t.item), t.pos and "있음" or "없음")
  elseif t.kind == "mem" and t.addr >= 0x436 and t.addr < 0x900 then
    return string.format("[0x%X] %s %d", t.addr, t.pos and "=" or "≠", t.value)
  end
  return nil
end

local function terms_ko(ts, job)
  local keys = {}
  for k in pairs(ts) do keys[#keys + 1] = k end
  table.sort(keys)
  local out = {}
  for _, k in ipairs(keys) do
    local s = term_text_ko(ts[k], job)
    if s then out[#out + 1] = s end
  end
  return table.concat(out, ", ")
end

local function step_ko(st)
  if st.op == "flag_set" then return string.format("플래그 0x%X 켬", st.flag) end
  if st.op == "flag_clear" then return string.format("플래그 0x%X 끔", st.flag) end
  if st.op == "job_set" then
    return st.state == 3 and string.format("의뢰 %d 완료", st.job)
      or string.format("의뢰 %d 상태 %d", st.job, st.state)
  end
  if st.op == "give" then return "도구 받음: " .. item_text(st.arg) end
  if st.op == "take" then return "도구 건넴: " .. item_text(st.arg) end
  if st.op == "battle" then return "전투 " .. st.arg end
  if st.op == "join" then return "동료 합류 " .. st.arg end
  if st.op == "leave" then return "동료 떠남 " .. st.arg end
  if st.op == "show" then return "인물 " .. st.obj .. " 나타남" end
  if st.op == "battle_once" then return string.format("방 전투, 이기면 플래그 0x%X 켬", st.flag) end
  if st.op == "store" then return string.format("[0x%X] = %s", st.addr, tostring(st.value)) end
  return st.op
end

-- Stages of a job's places.
local function stages(list)
  local stage = {}
  for _, p in ipairs(list) do stage[p] = 1 end
  for _ = 1, #list do
    local changed = false
    for _, p in ipairs(list) do
      for _, t in pairs(p.terms) do
        if (t.kind == "flag" and t.flag >= LOCAL_FLAGS) or (t.kind == "item" and t.pos) then
          for _, q in ipairs(list) do
            if q ~= p then
              for _, st in ipairs(q.steps) do
                local makes = t.kind == "item" and st.op == "give" and st.arg == t.item
                  or t.kind == "flag" and (t.pos and st.op == "flag_set" or not t.pos and st.op == "flag_clear")
                     and st.flag == t.flag
                if makes and stage[q] + 1 > stage[p] and stage[q] < #list then
                  stage[p] = stage[q] + 1
                  changed = true
                end
              end
            end
          end
        end
      end
    end
    if not changed then break end
  end
  return stage
end

function M.dump(path)
  M.analysis()
  local U = engine.utf8
  local guilds = require("guilds")
  local jobs, order, agencies = G.questbook.jobs()
  local CH = { "전장", "중장", "종장" }
  local function clean(s) return (s:gsub("[\t\r\n]", " ")) end
  local rows = { table.concat({ "의뢰 번호", "의뢰", "장", "받는 알선소", "단계", "의뢰 상태", "가야 할 곳",
    "장면", "대상", "종류", "X", "Y", "방", "조건", "하는 일", "설명" }, "\t") }
  local unknown = {}
  for _, j in ipairs(order) do
    local x = jobs[j]
    local title = clean(U(guilds.job_title(j)))
    local chapter = x.first and (x.first == x.last and CH[x.first] or CH[x.first] .. "~" .. CH[x.last]) or ""
    local agency = U(G.place_name(agencies[x.agency].place))
    local list = places[j] or {}
    local stage = stages(list)
    local sorted = {}
    for _, p in ipairs(list) do sorted[#sorted + 1] = p end
    table.sort(sorted, function(a, b)
      if stage[a] ~= stage[b] then return stage[a] < stage[b] end
      return false
    end)
    local any = false
    local said = {}
    for _, p in ipairs(sorted) do
      local steps, seen = {}, {}
      for _, st in ipairs(p.steps) do
        local t = step_ko(st)
        if not seen[t] then seen[t] = true; steps[#steps + 1] = t end
      end
      local target, note = "", ""
      if p.kind == "talk" or p.kind == "anim" then
        target = clean(U(p.name or ""))
        if target == "" then target = "인물 " .. p.obj end
      elseif p.kind == "record" then
        target = "조사 자리 " .. p.rec
      elseif p.shown then
        local names = {}
        for _, o in ipairs(p.shown) do
          local n = clean(U(o.name or ""))
          names[#names + 1] = n ~= "" and n or "인물 " .. o.obj
        end
        target = "나타나는 인물: " .. table.concat(names, ", ")
        note = "장면 스크립트가 인물을 나타나게 함. 길잡이는 그 인물 자리에 표시, 다른 사람·조사 자리가 남아 있지 않을 때만"
      elseif p.rx then
        target = "방 전체"
        note = "그 방에 들어가면 일어남. 길잡이는 방 격자의 그 방에 표시, 다른 사람·조사 자리가 남아 있지 않을 때만"
      else
        target = "장면 전체"
        note = "자리 없음: 그 장면에 들어가거나 그 안에서 조건이 차면 일어남. 길잡이는 그 장면까지만 안내하고, 다른 사람·조사 자리가 남아 있지 않을 때만"
      end
      for _, st in ipairs(p.steps) do
        if st.op == "battle_once" then
          note = string.format("퇴치 대상: 이 방의 전투. 플래그 0x%X 가 켜지면 쓰러뜨린 것으로 보고 표시에서 뺌", st.flag)
        elseif st.op == "battle" and (p.kind == "talk" or p.kind == "anim") then
          note = "퇴치 대상: 이 인물과 전투. 조건이 더는 맞지 않거나 인물이 숨겨지면 쓰러뜨린 것으로 보고 표시에서 뺌"
        end
      end
      if p.open_x or p.open_y then note = "맵 가장자리 출구, 한쪽 좌표는 열려 있음" end
      any = any or p.kind ~= "scene" or p.shown ~= nil or p.rx ~= nil
      local starts = (p.kind == "scene" and not p.shown) and M.starts_of(p) or {}
      for _, g in ipairs(starts) do
        any = true
        local what
        if g.shown then
          local names = {}
          for _, o in ipairs(g.shown) do
            local n = clean(U(o.name or ""))
            names[#names + 1] = n ~= "" and n or "인물 " .. o.obj
          end
          what = "나타나는 인물: " .. table.concat(names, ", ")
        elseif g.kind == "talk" or g.kind == "anim" then
          what = clean(U(g.name or ""))
          if what == "" then what = "인물 " .. g.obj end
        elseif g.kind == "record" then
          what = "조사 자리 " .. g.rec
        else
          what = "방 전체"
        end
        local sx = g.x or g.shown and g.shown[1].x
        local sy = g.y or g.shown and g.shown[1].y
        if g.shown and g.shown[1] then sx, sy = g.shown[1].x, g.shown[1].y end
        local key = what .. "|" .. tostring(sx) .. "|" .. tostring(sy) .. "|" .. tostring(g.rx) .. "|" .. tostring(g.ry)
        if said[key] then goto next_start end
        said[key] = true
        rows[#rows + 1] = table.concat({ tostring(j), title, chapter, agency, tostring(stage[p]), "진행 중",
          clean(U(G.place_name(scene_place[p.rid] or 0))), p.tag, what,
          g.kind == "scene" and (WORD_TEXT[g.word] or "장면") or KIND_TEXT[g.kind] or g.kind,
          sx and tostring(sx) or "", sy and tostring(sy) or "",
          g.rx and string.format("%d,%d", g.rx, g.ry) or "",
          terms_ko(g.terms, j), table.concat(steps, ", "),
          "장면의 매 프레임 스크립트가 일으키는 일. 이 자리에서 시작되며 길잡이도 여기에 표시" }, "\t")
        ::next_start::
      end
      if #starts == 0 then
      rows[#rows + 1] = table.concat({ tostring(j), title, chapter, agency, tostring(stage[p]), "진행 중",
        clean(U(G.place_name(scene_place[p.rid] or 0))), p.tag, target,
        p.kind == "scene" and (WORD_TEXT[p.word] or "장면") or KIND_TEXT[p.kind] or p.kind,
        p.x and tostring(p.x) or p.shown and tostring(p.shown[1].x) or "",
        p.y and tostring(p.y) or p.shown and tostring(p.shown[1].y) or "",
        p.rx and p.rx & 0x80 == 0 and string.format("%d,%d", p.rx, p.ry) or "",
        terms_ko(p.terms, j), table.concat(steps, ", "), note }, "\t")
      end
    end
    if #list == 0 then
      unknown[#unknown + 1] = j
      rows[#rows + 1] = table.concat({ tostring(j), title, chapter, agency, "", "진행 중", "", "", "", "", "", "", "",
        "", "", "자동으로 못 정함: 이 의뢰를 받은 동안에만 일어나는 일을 스크립트에서 찾지 못함" }, "\t")
    elseif not any then
      unknown[#unknown + 1] = j
    end
    rows[#rows + 1] = table.concat({ tostring(j), title, chapter, agency, "보고", "보고 전", agency, "", "알선소", "",
      "", "", "", "", "보수 받음", "어느 알선소에서나 보고할 수 있음. 길잡이는 지금 게시판이 열리는 알선소 중 가장 가까운 곳" }, "\t")
  end
  engine.write_file(path, "\239\187\191" .. table.concat(rows, "\r\n") .. "\r\n")
  local names = {}
  for _, j in ipairs(unknown) do names[#names + 1] = tostring(j) end
  G.log(string.format("job guide: %d jobs, table %s; no person or record found for: %s", #order, path,
    table.concat(names, " ")))
end

return M
