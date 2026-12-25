-- 안 들러도 되는 곳의 이벤트 뽑기: 단계 세이브에서 장면에 들어가 행동하고, 나온 이벤트를 capture.lua 형식으로 적음.
-- 엔진 lua 사본에 capture.lua 와 함께 넣고 main.lua 끝에 한 줄: if engine.arg("explore") then require("explore")(G) end
--   lantern.exe --headless --save-dir saves --ticks 100000000 --fast 1 --auto-advance 1 --explore 작업.txt --explore-out 결과.txt --explore-part k/N
-- 작업 줄: 세이브 \t 장면 \t 입구 \t 행동 \t 준비
--   행동: 빈칸(들어가기만) | obj n(말 걸기) | rec n(조사·밟기 칸) | hold 키(1 위 2 아래 4 왼 8 오른쪽으로 계속 걷기)
--         | room RRYYE(방 RR,YY 의 변 E 쪽에 섬: 0 위 1 아래 2 왼 3 오른쪽). ";" 로 이어 차례로 함
--   준비(없어도 됨): take58(의뢰를 맡음) done57(끝냄) item188(아이템) +81c -83(플래그, 16진)
-- 결과의 의뢰 칸에는 작업 이름이 들어가므로 gen.py 에 넣기 전에 의뢰 번호(메인은 0)로 바꿀 것. seen.txt = 이미 있는 첫 대사 키(비워도 됨).
return function(G)
  local EV, vm, field, CAP = G.eventview, G.vm, G.field, require("capture")
  local r8, w8 = mem.r8, mem.w8
  local base = mem.read(0, 0xb00)
  local k, N = engine.arg("explore-part"):match("(%d+)/(%d+)"); k, N = tonumber(k), tonumber(N)
  local tasks, n = {}, 0
  for l in engine.read_file(engine.arg("explore")):gmatch("[^\r\n]+") do
    n = n + 1
    if n % N == k % N then local t = {}; for c in (l .. "\t"):gmatch("([^\t]*)\t") do t[#t + 1] = c end; tasks[#tasks + 1] = t end
  end
  if engine.arg("explore-flags") then
    for _, t in ipairs(tasks) do
      G.save.load_file(t[1]); local o = {}
      for f in engine.arg("explore-flags"):gmatch("%x+") do o[#o + 1] = vm.flag(tonumber(f, 16)) and "1" or "0" end
      print(t[1], res.tag(mem.r16(0x12)), table.concat(o), mem.r8(0x661), mem.r8(0x662), mem.r8(0x663))
    end
    engine.quit(); function update() end return
  end
  local at, now, tick, blocks = 0, nil, 0, {}
  local push = 0
  local put            -- 자리 옮기기: 직전 상태를 적기 전에 하여, 밟자마자 일어나는 이벤트도 그 자리에서 시작하게
  field.steer = function() if put then put(); put, CAP.moved = nil, true; if not G.room_based then field.fit_camera() end end local v = push; push = 0; return v end
  CAP.attach(G, engine.arg("explore-out"))
  local seen = {}
  for key in (engine.read_file("seen.txt") or ""):gmatch("[^\r\n]+") do seen[key] = true end
  local raw_say = vm.H[0x0f]
  vm.H[0x0f] = function(c, pc, self)
    if not vm.dry and now and not now.said then
      local s = vm.str(c, pc)
      local shown, key = require("lang").script(c.rid, pc - 1, s)
      if shown:find("[\x20-\xff]") then now.said = true; if seen[key] and not now.seq and (now.act == "" or now.acted) then now.kill = true end end
    end
    return raw_say(c, pc, self)
  end
  local raw_load = scene.load
  scene.load = function(...)
    if now and not vm.dry then now.loads = (now.loads or 0) + 1; if now.loads > 8 and not now.seq then now.kill = true end end
    return raw_load(...)
  end
  local hero_control = field.hero_control
  EV.playing = function() return now ~= nil end
  EV.input = function() return nil end
  EV.tick = function() if now and now.kill then error(EV.EVENT_END, 0) end end
  local DX, DY = field.DX, field.DY
  local function place(d, o)
    local x, y = r8(o) - DX[d] * now.far, r8(o + 1) - DY[d]
    w8(0x20, x); w8(0x21, y); w8(0x22, r8(o + 2)); w8(0x23, d); w8(0x24, (r8(0x24) & 0xf8) | d); w8(0x2b, 0)
  end
  EV.control = function()
    if G.text.since_control then
      G.text.since_control = false
      if now.seq then
        if now.acted then now.seq_at = now.seq_at + 1; now.act = now.seq[now.seq_at] or ""; if now.act == "" then now.kill = true end end
      elseif now.act ~= "" and (now.acted or G.tag ~= now.t[2]) then now.kill = true end
      now.waited = 0; now.said = nil
    end
    if not now.seq and G.tag ~= now.t[2] and now.act ~= "" then now.kill = true return true end
    now.waited = now.waited + 1; if engine.arg("explore-dbg") then engine.log(("dbg %s %d act=%s said=%s room %d,%d hero %d,%d,%d d%d st%d o2 %d,%d,%d fl%x o3 %d,%d,%d fl%x n%d b%x f%x ts%x"):format(G.tag, now.waited, now.act, tostring(now.acted), r8(6), r8(7), r8(0x20), r8(0x21), r8(0x22), r8(0x23), r8(0x435), r8(0x40), r8(0x41), r8(0x42), r8(0x4c), r8(0x50), r8(0x51), r8(0x52), r8(0x5c), field.count(), r8(0x5b), r8(0x54), G.talk_script(3))) end
    if now.act ~= "" then
      local kind, i = now.act:match("(%a+) (%d+)"); i = tonumber(i)
      if now.waited == 1 then now.acted = nil end
      if kind == "obj" then
        if i >= field.count() or G.talk_script(i) == 0 or r8(0x20 + 16 * i + 0xc) & 0xa0 ~= 0 then now.kill = true return true end
        local s = (now.waited - 1) // 4
        if s >= 8 then now.kill = true return true end
        now.far = s >= 4 and 1 or 2         -- 인물은 두 칸 너비: 겹치지 않는 거리부터
        if now.waited % 4 == 1 then put = function() place(({ [0] = 0, 2, 6, 4 })[s % 4], 0x20 + 16 * i) end
        elseif now.waited % 4 == 2 then push = 0x20; now.acted = true end
        return false
      elseif kind == "room" then      -- room RRYYE: 방, 어느 변에서 들어왔는지(0 위 1 아래 2 왼 3 오른쪽)
        if now.waited == 1 then
          local e = i % 10; G.set_room(i // 1000, i // 10 % 100)
          local cx, cy = r8(0), r8(1); local best, bx, by, bz
          for y = cy + 1, cy + 14 do for x = cx + 1, cx + 29 do for z = 1, 30 do
            if field.can_stand(x, y, z, cy, cy + 15) then
              local d = ({ [0] = y - cy, cy + 14 - y, x - cx, cx + 29 - x })[e] * 100 + math.abs(x - cx - 15) + math.abs(y - cy - 8)
              if not best or d < best then best, bx, by, bz = d, x, y, z end
              break
            end
          end end end
          if not best then now.kill = true return true end
          put = function()
            w8(0x20, bx); w8(0x21, by); w8(0x22, bz); w8(0x2b, 0); field.update_ground(0x20); now.acted = true; G.enter_room()
          end
        elseif now.waited > 40 then now.kill = true end
        return false
      elseif kind == "hold" then
        push = i; now.acted = true
        if now.waited > 300 then now.kill = true end
        return false
      else
        local size = G.room_based and 10 or 8
        if i >= G.header(15) or now.waited > 60 then if now.seq and now.seq[now.seq_at + 1] then now.seq_at = now.seq_at + 1; now.act = now.seq[now.seq_at]; now.waited = 0 return true end now.kill = true return true end
        if now.waited == 1 then
          local p = G.header(14) + size * i; local b = G.code.b
          if G.room_based then p = p + 2 end
          local x, y, z, fl, w, h = b[p], b[p + 1], b[p + 2], b[p + 3], b[p + 4], b[p + 5]
          if fl & 0x10 ~= 0 then now.kill = true return true end
          put = function()
            if x & 0x80 == 0 then w8(0x20, x + w // 2) end
            if y & 0x80 == 0 then w8(0x21, y + h // 2) end
            if z & 0x80 == 0 then w8(0x22, z) end
            w8(0x2b, 0)
            now.acted = true
          end
          now.key = fl & 0x0f ~= 0 and fl & 0x0f or 0x20
        elseif now.waited == 2 then push = now.key; now.acted = true end
        return false
      end
    end
    if now.waited > 40 then now.kill = true end
    return true
  end
  EV.start = function()
    require("bookarchive").hold(); require("sidecar").reset(); G.save.forget_auto()
    EV.session = true
    local t = now.t
    if not blocks[t[1]] then
      G.save.load_file(t[1])
      blocks[t[1]] = mem.read(0, 0xb00)
      require("sidecar").reset()
    end
    mem.write(0, blocks[t[1]])
    for a, k, v in (t[5] or ""):gmatch("([%a+-]+)(%x+)=?(%d*)") do
      if a == "take" then w8(0x8df, tonumber(k)); vm.job_set(tonumber(k), 2)
      elseif a == "done" then vm.job_set(tonumber(k), 3)
      elseif a == "item" then G.items.give(tonumber(k))
      else vm.set_flag(tonumber(k, 16), a == "+") end
    end
    w8(0x1c, 0); w8(0x1fa7, 2); w8(0x1be9, 0); mem.write(0x880a, "\0\0\0\0\0")
    G.random_seed(4187371143); G.text.since_control = false
    G.party.build()
    return res.id(t[2]), tonumber(t[3])
  end
  require("title").run = function()
    now = nil; at = at + 1
    local t = tasks[at]; if at % 200 == 0 then engine.log("AT " .. at .. "/" .. #tasks) end
    if not t then engine.quit() return "quit" end
    now = { t = t, act = t[4] or "", waited = 0, from = tick, far = 1 }
    if now.act:find(";") then now.seq, now.seq_at = {}, 1; for a in now.act:gmatch("[^;]+") do now.seq[#now.seq + 1] = a end; now.act = now.seq[1] end
    CAP.task = (t[5] and t[5]:match("take(%d+)") and t[5]:match("take(%d+)") .. "~" or "") .. t[1]:match("([^/]*)%.DAT") .. "|" .. t[2] .. "|" .. t[3] .. "|" .. (t[4] or "")
    return "event"
  end
  require("ending").run = function() if now then now.kill = true end end
  G.field.hero_control = hero_control
  local raw_update, raw_draw, drawing, owed = update, view.draw_field, true, false
  view.draw_field = function(full) if drawing then full = full or owed; owed = false; return raw_draw(full) end owed = true end
  function update()
    for s = 1, 60 do
      tick = tick + 1; drawing = s == 60
      raw_update()
      if now and tick - now.from > (now.seq and 40000 or 6000) then now.kill = true end
      if now and tick - now.from > (now.seq and 60000 or 9000) then engine.log("STUCK " .. CAP.task); engine.quit() return end
    end
  end
end
