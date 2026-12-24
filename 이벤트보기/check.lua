-- 이벤트 보기 전수 검사: 표의 이벤트를 하나씩 끝까지 돌려 첫 대사가 표와 같은지, 어떻게 끝났는지 적음 (check.py 가 부름)
return function(G)
  local EV, vm, LANG = G.eventview, G.vm, require("lang")
  local out = assert(io.open(engine.arg("check-out"), "w"))
  local from, step = engine.arg("check-from"):match("(%d+)/(%d+)")
  local i, now, tick = tonumber(from) - tonumber(step), nil, 0
  local party = engine.arg("event-party")
  local U = engine.utf8
  local function close(how)
    if not now then return end
    out:write(table.concat({ "END", now.i, how, now.scene, now.want or "-", now.first or "-", now.n, tick - now.from, table.concat(now.scenes, " ") }, "\t"), "\n")
    out:flush(); now = nil
  end
  local raw_arg = engine.arg
  engine.arg = function(k) if k == "event" then return tostring(i) end return raw_arg(k) end
  require("title").run = function()
    close(EV.why or "?")
    i = i + tonumber(step)
    if i > (tonumber(raw_arg("check-upto")) or EV.count()) then out:write("DONE\n"); out:close(); engine.quit(); return "quit" end
    local e = EV.event(i)
    now = { i = i, scene = e.scene, want = e.lines:match("=(%S+)"), n = 0, from = tick, scenes = {} }
    EV.why = "이벤트 끝"
    return "event"
  end
  EV.start = EV.from_args
  local notice = require("notice")
  notice.show = function(s) if s:find("일어나지 않는") then EV.why = "안 일어남" end end
  local raw = vm.H[0x0f]
  vm.H[0x0f] = function(c, pc, self)
    if not vm.dry and now then
      local s = vm.str(c, pc)
      local shown, key = LANG.script(c.rid, pc - 1, s)
      if shown:find("[\x20-\xff]") then now.first = now.first or key; now.n = now.n + 1
        if raw_arg("check-lines") then out:write("LINE\t", now.i, "\t", G.tag, "\t", U((shown:gsub("[%z\1-\31]+", " "))), "\n") end end
    end
    return raw(c, pc, self)
  end
  local raw_load = scene.load
  scene.load = function(rid, e) if now then local t = now.scenes; if t[#t] ~= res.tag(rid) then t[#t + 1] = res.tag(rid) end end return raw_load(rid, e) end
  local ending = require("ending")
  ending.run = function() if now then EV.why = "엔딩 프로그램" end end
  local raw_tick = EV.tick
  EV.tick = function()
    if now and now.kill then error(EV.EVENT_END, 0) end
    return raw_tick()
  end
  local raw_draw_field, drawing, owed = view.draw_field, true, false
  view.draw_field = function(full)
    if drawing then full = full or owed; owed = false; return raw_draw_field(full) end
    owed = true
  end
  local raw_update = update
  function update()
    for sub = 1, 40 do
      tick = tick + 1
      drawing = sub == 40
      raw_update()
      if now and tick - now.from > 60000 then
        if tick - now.from > 80000 then out:write("STUCK\t", now.i, "\t", G.tag or "", "\n"); close("안 끝남"); engine.quit(); return end
        EV.why = "안 끝남"; now.kill = true
      end
    end
  end
end
