
-- ---------------------------------------------------------------------------------------
-- 의뢰 길잡이 검사 (run.py 가 lua/main.lua 사본 끝에 붙임; 게임에는 들어가지 않음)
--   --check stages  세이브 폴더의 세이브를 바탕으로 의뢰마다 단계를 만들어 적음
--   --check marks   --check-in 의 줄(번호, 세이브, 바꿀 것, 장면, 입구)마다 장면에 들어가 마커를 적음
--   바꿀 것: "taken=39 j39=2 +676 -c3 i+12 i-12 m4a0=3" (플래그·주소 16진, 아이템 10진)
local J = G.jobguide
local r8, w8 = mem.r8, mem.w8
local out = assert(io.open(engine.arg("check-out"), "wb"))
local function put(...) out:write(table.concat({ ... }, "\t"), "\n") end
local save_dir = engine.arg("check-saves-dir")
local U = engine.utf8
function draw() end
function draw_back() end

local function fresh(save, changes)
  mem.reset()
  G.msglog.clear()
  require("ui").clear()
  G.strip, G.warp = nil, nil
  G.code, G.tag = nil, nil      -- 앞 경우의 장면이 남아 길잡이의 기억에 섞이지 않게
  J.cached()
  G.save.load_file(save_dir .. "/" .. save)
  G.party.build()
  for c in changes:gmatch("%S+") do
    local a, b = c:match("^taken=(%d+)$")
    if a then w8(0x8df, tonumber(a)) goto next end
    a, b = c:match("^j(%d+)=(%d+)$")
    if a then vm.job_set(tonumber(a), tonumber(b)) goto next end
    a, b = c:match("^m(%x+)=(%d+)$")
    if a then w8(tonumber(a, 16), tonumber(b)) goto next end
    a, b = c:match("^i([+-])(%d+)$")
    if a then
      b = tonumber(b)
      if a == "+" then if not G.items.has(b) then G.items.give(b) end
      elseif G.items.has(b) then G.items.take(b) end
      goto next
    end
    a, b = c:match("^([+-])(%x+)$")
    vm.set_flag(tonumber(b, 16), a == "+")
    ::next::
  end
end

-- the next entrance read is taken as the place { x, y, z } (read once, entering the scene)
local place_at
local raw_entrance = scene.entrance
function scene.entrance(k)
  local e = raw_entrance(k)
  if e and place_at then
    local x, y, z = table.unpack(place_at)
    place_at = nil
    if not scene.info().room_based and (e.rel_x or e.rel_y) then
      e.a = math.max(e.x_min, math.min(e.x_max, x - 15))
      e.b = math.max(e.y_min, math.min(e.y_max, y - 8))
    end
    e.x, e.y, e.z, e.rel_x, e.rel_y = x, y, z, false, false
  end
  return e
end

local function marks()
  for line in io.lines(engine.arg("check-in")) do
    local id, save, changes, tag, en, at = line:match("^([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t\r]*)")
    local ok, err = pcall(function()
      fresh(save, changes)
      G.job_guide = true
      local rid
      place_at = nil
      if tag ~= "" then
        rid = res.id(tag)
        w8(0x1c, 0)
        local x, y, z = at:match("(%d+),(%d+),(%d+)")
        if x then place_at = { tonumber(x), tonumber(y), tonumber(z) } end
      end
      local co = coroutine.create(function() G.main(rid, tonumber(en)) end)
      for _ = 1, 30 do
        local good, why = coroutine.resume(co)
        if not good then error(type(why) == "string" and why or "stopped", 0) end
        if coroutine.status(co) == "dead" then break end
      end
      local j = r8(0x8df)
      local ts, why = J.targets()
      local a, b = {}, {}
      for _, t in ipairs(ts) do
        local name = t.name and t.name ~= "" and "'" .. U(t.name) .. "'" or ""
        a[#a + 1] = string.format("%s %s%s%s(%s,%s)", t.tag or "?", t.kind or "?",
          tostring(t.rec or t.obj or t.word), name, tostring(t.x), tostring(t.y))
      end
      table.sort(a)
      local ms, p = J.marks(G.code.rid, true)
      for _, m in ipairs(ms) do
        b[#b + 1] = string.format("%d,%d%s%s", m.x, m.y, m.room and "@" .. m.room or "", m.exit and " 출구" or "")
      end
      table.sort(b)
      local nx = {}
      for _, r in ipairs(p.next) do nx[#nx + 1] = res.tag(r) end
      table.sort(nx)
      local uniq = {}
      for i, s in ipairs(a) do if s ~= a[i - 1] then uniq[#uniq + 1] = s end end
      put(id, tostring(j), tostring(j ~= 0 and vm.job_get(j) or 0), res.tag(G.code.rid), why,
        table.concat(uniq, "; "), table.concat(nx, " "), table.concat(b, "; "),
        string.format("%d,%d", r8(0x20), r8(0x21)), tostring(p.dist or ""))
    end)
    if not ok then put(id, "", "", "", "ERROR", (tostring(err):gsub("[\r\n\t]+", " ")), "", "", "", "") end
  end
end

-- ---------------------------------------------------------------------------------------
local function stages()
  local T = assert(require("guidecache").load(), "no cache")
  local places, setters, triggers, local_setters = T.places, T.setters, T.triggers, T.local_setters
  local jobs, order, agencies = G.questbook.jobs()
  local LOCAL = 0x30
  -- the job book's list, and the jobs posted that it leaves out
  local listed, posts = {}, {}
  for _, j in ipairs(order) do listed[j] = true end
  for ai, ag in ipairs(agencies) do
    for _, ad in ipairs(ag.list.adds) do posts[ad.job] = posts[ad.job] or ai end
  end
  do
    local more = {}
    for _, j in ipairs(order) do more[#more + 1] = j end
    for j = 1, 255 do
      if posts[j] and jobs[j] and not listed[j] then more[#more + 1] = j; put("UNLISTED", tostring(j), U(require("guilds").job_title(j))) end
    end
    order = more
  end

  -- 게시판에 붙지 않고 이야기 도중 맡겨지는 의뢰 (의뢰 도감에도 없음): 맡을 때의 상태
  local GIVEN = { [58] = { chapters = { [2] = true }, after = { [57] = true }, start = { "+81c", "+81d" } } }
  for j, x in pairs(GIVEN) do
    if not jobs[j] then order[#order + 1] = j end
  end
  jobs = setmetatable(GIVEN, { __index = jobs })

  local function key(t)
    if t.kind == "flag" then return "f" .. t.flag .. (t.pos and "+" or "-") end
    if t.kind == "item" then return "i" .. t.item .. (t.pos and "+" or "-") end
    if t.kind == "mem" then return "m" .. t.addr .. "=" .. t.value .. (t.pos and "+" or "-") end
  end
  local function event(t) return t.kind == "mem" and t.addr >= 0x430 and t.addr < 0x436 end
  local all
  local function holds(t, rid, depth)
    if t.kind == "flag" then
      if t.flag < LOCAL then
        -- a scene flag: some script of the scene can set it now
        if not t.pos or depth > 3 then return true end
        local by = local_setters[rid] and local_setters[rid][t.flag]
        if not by then return true end
        for _, g in ipairs(by) do if all(g.terms, rid, depth + 1) then return true end end
        return false
      end
      return vm.flag(t.flag) == t.pos
    elseif t.kind == "taken" then return (r8(0x8df) == t.job) == t.pos
    elseif t.kind == "state" then return (vm.job_get(t.job) == t.state) == t.pos
    elseif t.kind == "item" then return G.items.has(t.item) == t.pos
    elseif t.kind == "mem" then
      if event(t) then
        if t.stored then t = t.from end        -- stored by a script run under another number
        if not t or not event(t) or not t.pos or depth > 6 then return true end
        local by = triggers[rid] and triggers[rid][key(t)]
        if not by or #by == 0 then return true end
        for _, g in ipairs(by) do if all(g.terms, rid, depth + 1) then return true end end
        return false
      end
      if t.addr >= 0x436 and t.addr < 0x900 then return (r8(t.addr) == t.value) == t.pos end
    end
    return true
  end
  function all(ts, rid, depth)
    for _, t in pairs(ts) do if not holds(t, rid, depth or 0) then return false end end
    return true
  end

  -- what a step leaves behind, as a change; nil when nothing
  local function change(st)
    if st.op == "flag_set" and st.flag >= LOCAL and not vm.flag(st.flag) then return string.format("+%x", st.flag) end
    if st.op == "battle_once" and st.flag >= LOCAL and not vm.flag(st.flag) then return string.format("+%x", st.flag) end
    if st.op == "flag_clear" and st.flag >= LOCAL and vm.flag(st.flag) then return string.format("-%x", st.flag) end
    if st.op == "job_set" and vm.job_get(st.job) ~= st.state then return string.format("j%d=%d", st.job, st.state) end
    if st.op == "give" and not G.items.has(st.arg) then return "i+" .. st.arg end
    if st.op == "take" and G.items.has(st.arg) then return "i-" .. st.arg end
    if st.op == "store" and st.value and r8(st.addr) ~= st.value then return string.format("m%x=%d", st.addr, st.value) end
  end
  local function root(p)
    local ev = {}
    for _, t in pairs(p.terms) do if event(t) or t.kind == "mem" and (t.addr == 6 or t.addr == 7) then ev[#ev + 1] = key(t) end end
    table.sort(ev)
    return p.tag .. " " .. p.kind .. tostring(p.rec or p.obj or p.word) .. (#ev > 0 and "[" .. table.concat(ev, ",") .. "]" or "")
  end

  -- saves of the folder
  local saves = {}
  for name in (engine.arg("check-saves") or ""):gmatch("[^,]+") do
    local ok = pcall(fresh, name, "")
    if ok then
      local s = { name = name, ch = G.questbook.chapter_now(), taken = r8(0x8df), st = {}, posted = {} }
      for _, j in ipairs(order) do s.st[j] = vm.job_get(j) end
      for _, ag in ipairs(agencies) do
        for _, j in ipairs(vm.dry_board(ag.code, ag.start, 0x20, 4000) or {}) do s.posted[j] = true end
      end
      saves[#saves + 1] = s
    end
  end

  -- 스크립트를 읽는 것만으로 이어지지 않는 곳 (대화 도중 켜지는 플래그, 함께 불리는 스크립트):
  -- 의뢰 -> { 켜져 있어야 할 플래그, 하는 일, 이름, 장면 }
  local EXTRA = {
    [58] = { { { 0x820, 0x81f }, { "+822", "+823", "j58=3" }, "J#130 지작과 다렌을 잡음", "J#130" } },
    [11] = { { { 0x467 }, { "j11=3" }, "J#53 릭을 찾음", "J#53" } },
    [70] = { { { 0x854 }, { "+85c" }, "J#113 남매를 만남", "J#113" } },
    [90] = { { { 0x830 }, { "+82f" }, "J#126 팀과의 대화", "J#126" },
             { { 0x82d, 0x82f }, { "j90=3" }, "J#118 밖으로", "J#118" } },
    [95] = { { { 0xc7 }, { "j95=3" }, "E#11 카라무스를 만남", "E#11" } },
    [100] = { { {}, { "+a23" }, "J#158 곰인형을 건넴", "J#158" }, { { 0xa23 }, { "j100=3" }, "J#151 여자아이와 밖으로", "J#151" } },
    [99] = { { { 0xa1a, 0xa1b, 0xa1c }, { "j99=3" }, "J#159 부적을 다 건넴", "J#159" } },
  }

  local function actions(j, list)
    local act, names = {}, {}
    local function add(p)
      if p.broker or not all(p.terms, p.rid) then return false end
      local r, any = root(p), false
      for _, st in ipairs(p.steps) do
        local c = change(st)
        if c then
          any = true
          if not act[r] then act[r] = { p = p, set = {}, name = r }; names[#names + 1] = r end
          if not act[r].set[c] then act[r].set[c] = true; table.insert(act[r].set, c) end
        end
      end
      return any
    end
    for _, p in ipairs(list) do add(p) end
    -- what the places held back ask for
    local met = {}
    local need
    local function ask(k, by, depth)         -- what makes k hold: those that can now, else what holds them back
      if met[k] or depth > 5 then return end
      met[k] = true
      local any, held = false, {}
      for _, g in ipairs(by or {}) do
        if all(g.terms, g.rid) then any = add(g) or any else held[#held + 1] = g end
      end
      if not any then for _, g in ipairs(held) do need(g.terms, g.rid, depth + 1) end end
    end
    function need(ts, rid, depth)
      local k = {}
      for _, t in pairs(ts) do
        if not holds(t, rid, 0) then
          local x = t.stored and t.from or t
          if event(x) then
            k[#k + 1] = { "e" .. rid .. key(x), triggers[rid] and triggers[rid][key(x)] }
          elseif t.kind == "flag" and t.flag < LOCAL then
            k[#k + 1] = { "l" .. rid .. key(t), local_setters[rid] and local_setters[rid][t.flag] }
          elseif (t.kind == "flag" and t.flag ~= 0x53 and t.flag ~= 0x54 or t.kind == "item" and t.pos) and setters[key(t)] then
            k[#k + 1] = { key(t), setters[key(t)] }
          elseif t.kind == "item" and t.pos then      -- no script gives it: bought
            local r = "상점에서 아이템 " .. t.item
            if not act[r] then
              act[r] = { p = { kind = "shop" }, set = { "i+" .. t.item }, name = r }
              names[#names + 1] = r
            end
          elseif t.kind == "mem" and t.pos and t.addr >= 0x436 and t.addr < 0x660 then
            -- eight flags at once
            for b = 0, 7 do
              local u = { kind = "flag", flag = (t.addr - 0x430) * 8 + b, pos = true }
              if t.value >> b & 1 == 1 and not vm.flag(u.flag) and setters[key(u)] then k[#k + 1] = { key(u), setters[key(u)] } end
            end
          else return end
        end
      end
      for _, x in ipairs(k) do ask(x[1], x[2], depth) end
    end
    for _, p in ipairs(list) do if not p.broker then need(p.terms, p.rid, 0) end end
    for _, e in ipairs(EXTRA[j] or {}) do
      local ok = not act[e[3]]
      for _, f in ipairs(e[1]) do ok = ok and vm.flag(f) end
      for _, c in ipairs(e[2]) do ok = ok and not (c:sub(1, 1) == "+" and vm.flag(tonumber(c:sub(2), 16))) end
      if ok then act[e[3]] = { p = { kind = "scene", tag = e[4] }, set = e[2], name = e[3] }; names[#names + 1] = e[3] end
    end
    table.sort(names)
    local o = {}
    for _, n in ipairs(names) do o[#o + 1] = act[n] end
    return o
  end

  local MAX = tonumber(engine.arg("check-max") or "14")
  for _, j in ipairs(order) do
    local list = places[j] or {}
    local bases, x = {}, jobs[j]
    for ch = 1, 3 do
      local best
      for _, s in ipairs(saves) do
        if s.ch == ch and s.posted[j] and s.st[j] ~= 3 and s.st[j] ~= 2 then
          if not best or s.taken == 0 or best.taken ~= 0 then best = s end
        end
      end
      if best then bases[#bases + 1] = { s = best, how = "게시됨" } end
    end
    if #bases == 0 then
      local best, score
      for _, s in ipairs(saves) do
        if x.chapters[s.ch] then
          local v = (s.st[j] == 0 and 4 or s.st[j] ~= 3 and 2 or 0) + (s.taken == 0 and 1 or 0)
          if not score or v >= score then best, score = s, v end
        end
      end
      if best then bases[1] = { s = best, how = best.st[j] == 3 and "끝낸 세이브를 되돌림" or "게시 전" } end
    end
    if #bases == 0 then put("NOBASE", tostring(j), U(require("guilds").job_title(j))) end
    for _, b in ipairs(bases) do
      local s = b.s
      local start = {}
      local guilds = require("guilds")
      if s.taken ~= 0 and s.taken ~= j then
        start[#start + 1] = "j" .. s.taken .. "=0"
        for _, id in ipairs(guilds.job_items(s.taken)) do start[#start + 1] = "i-" .. id end
      end
      start[#start + 1] = "taken=" .. j
      start[#start + 1] = "j" .. j .. "=2"
      if b.how ~= "게시됨" then
        for a in pairs(x.after) do start[#start + 1] = "j" .. a .. "=3" end
        for _, c in ipairs(x.start or {}) do start[#start + 1] = c end
        fresh(s.name, "")
        local did = {}
        for _, p in ipairs(list) do
          for _, st in ipairs(p.steps) do
            local c = (st.op == "flag_set" or st.op == "battle_once") and st.flag >= LOCAL and vm.flag(st.flag)
              and string.format("-%x", st.flag) or st.op == "give" and G.items.has(st.arg) and "i-" .. st.arg
            if c and not did[c] then did[c] = true; start[#start + 1] = c end
          end
        end
      end
      -- scenes of the job: those of its places, and where it is taken
      local tags, put_tag = {}, {}
      local function tagged(t) if t and not put_tag[t] then put_tag[t] = true; tags[#tags + 1] = t end end
      for _, sp in ipairs(T.agency_spots) do if sp.ai == (x.agency or posts[j]) then tagged(res.tag(sp.rid)) break end end
      for _, p in ipairs(list) do if not p.broker then tagged(p.tag) end end
      local seen, n, ended = {}, 0, false
      -- one stage: written once; the changes by what can be done there, the job's end first,
      -- people and records before the scenes' own scripts
      local function visit(changes, by, parent)
        fresh(s.name, changes)
        local sig = engine.sha1(mem.read(0x436, 0xb00 - 0x436))
        if seen[sig] then return nil end
        seen[sig] = true
        n = n + 1
        local st = vm.job_get(j)
        if st == 2 or st == 3 then put("STAGE", tostring(j), U(guilds.job_title(j)), tostring(s.ch), b.how, s.name, tostring(n),
          tostring(parent), by, tostring(st), changes) end
        local o = { n = n, st = st }
        for _, a in ipairs(st == 2 and actions(j, list) or {}) do
          tagged(a.p.tag)
          local set, rank = {}, a.p.kind == "scene" and 2 or 1
          for _, c in ipairs(a.set) do
            local jj, v = c:match("^j(%d+)=(%d+)$")
            if tonumber(jj) == j and v == "3" then rank = 0 end
            -- the end of the job and its giving up both met: the end
            if not (jj and v ~= "3" and a.set["j" .. jj .. "=3"]) then set[#set + 1] = c end
          end
          o[#o + 1] = { changes .. " " .. table.concat(set, " "), a.name, rank, #o }
        end
        table.sort(o, function(x, y) if x[3] ~= y[3] then return x[3] < y[3] end return x[4] < y[4] end)
        return o
      end
      -- one way through to the end (back where a way has nothing new), then every other
      -- thing that could be done at each of its stages
      local path = {}
      local function walk(changes, by, parent, depth)
        local o = visit(changes, by, parent)
        if not o then return false end
        path[#path + 1] = o
        if o.st == 3 then ended = true return true end
        if o.st ~= 2 or depth > 30 then return false end
        for _, q in ipairs(o) do
          if n < 60 and walk(q[1], q[2], o.n, depth + 1) then return true end
        end
        return false
      end
      walk(table.concat(start, " "), "맡은 직후", 0, 0)
      local full = n + MAX
      for _, o in ipairs(path) do
        for _, q in ipairs(o) do
          if n < full then visit(q[1], q[2], o.n) end
        end
      end
      if not ended then
        -- why: the terms of the places ending the job that never held, at the last stage
        for _, p in ipairs(list) do
          for _, st in ipairs(p.steps) do
            if st.op == "job_set" and st.job == j and st.state == 3 then
              local bad = {}
              for _, t in pairs(p.terms) do
                if not holds(t, p.rid, 0) then
                  bad[#bad + 1] = (key(t) or t.kind .. tostring(t.job) .. tostring(t.state) .. tostring(t.pos))
                    .. (t.stored and " from " .. (t.from and key(t.from) or "?") or "")
                end
              end
              put("WHY", tostring(j), root(p), p.broker and "broker" or "", table.concat(bad, " "))
            end
          end
        end
      end
      put("END", tostring(j), tostring(s.ch), ended and "끝남" or "못 끝남", n >= full and "더 있음" or "", table.concat(tags, " "))
    end
  end
  -- where the player stands coming into each scene: by each entrance, from each exit that
  -- leads to it (an entrance along a side keeps the place along it), where a figure can stand
  local into = {}
  for _, list in pairs(T.graph) do
    for _, e in ipairs(list) do
      if e.entrance and e.pos then
        into[e.to] = into[e.to] or {}
        table.insert(into[e.to], e)
      end
    end
  end
  for rid, list in pairs(into) do
    if scene.load(rid, 0) then
      local info, put_at = scene.info(), {}
      table.sort(list, function(a, b) if a.entrance ~= b.entrance then return a.entrance < b.entrance end
        if a.pos.x ~= b.pos.x then return a.pos.x < b.pos.x end return a.pos.y < b.pos.y end)
      for _, e in ipairs(list) do
        local en = e.entrance < info.entrances and scene.entrance(e.entrance)
        if en then
          local x = (en.x + (en.rel_x and e.pos.x or 0)) & 0xff
          local y = (en.y + (en.rel_y and e.pos.y or 0)) & 0xff
          local z = (not en.rel_x and not en.rel_y) and en.z or e.pos.z and (en.z + e.pos.z) & 0xff
          local x0, x1, y0, y1, ymin, ymax = 0, 0x7e, 0, 0x4f, 0, 80
          local ok = true
          if info.room_based then
            local sc = scene.room_screen(en.a, en.b)
            ok = sc >= 0
            x0, y0 = (sc & 3) * 32, (sc >> 2 & 7) * 16
            x1, y1, ymin, ymax = x0 + 31, y0 + 15, y0, math.min(y0 + 16, 80)
          end
          local best, bd
          for cy = y0, ok and y1 or -1 do
            for cx = x0, x1 do
              -- off the kept side only when nothing else does
              local d = math.abs(cx - x) * (en.rel_x and 1 or 8) + math.abs(cy - y) * (en.rel_y and 1 or 8)
              if not bd or d < bd then
                local bz
                for h = 1, 62 do
                  local wall, floor = scene.probe(cx, cy, h, ymin, ymax)
                  if wall & 0x77 == 0 and floor & 0x77 ~= 0 and (not bz or z and math.abs(h - z) < math.abs(bz - z)) then bz = h end
                end
                if bz then best, bd = { cx, cy, bz }, d end
              end
            end
          end
          if best then
            local near = false
            for _, o in ipairs(put_at[e.entrance] or {}) do
              if math.abs(o[1] - best[1]) <= 12 and math.abs(o[2] - best[2]) <= 12 then near = true end
            end
            if not near then
              put_at[e.entrance] = put_at[e.entrance] or {}
              table.insert(put_at[e.entrance], best)
              put("ENTR", res.tag(rid), tostring(e.entrance), table.concat(best, ","))
            end
          end
        end
      end
    end
  end
end

local done = false
function update()
  if done then return end
  done = true
  local ok, err = xpcall(engine.arg("check") == "stages" and stages or marks, debug.traceback)
  if not ok then put("FATAL", (tostring(err):gsub("[\r\n]+", " | "))) end
  out:close()
  engine.quit()
end
