-- 자동 진행(bot.lua)이 지나간 이벤트마다 그 직전 상태를 적음 (--bot-events 파일). gen.py 가 읽어 data/events/*.tsv 를 만듦.
-- 이벤트 하나 = 대사가 처음 나온 때부터 조작이 돌아오거나 장면이 바뀔 때까지.
--   scene  조작 없이 장면에 들어서며 시작: 장면을 읽기 직전의 상태, 장면·입구
--   field  걷다가 시작: 조작이 있던 마지막 프레임의 상태와 그때부터 대사까지의 입력
local C = {}
local r8, r16 = mem.r8, mem.r16
local function hex(s) return (s:gsub(".", function(c) return ("%02x"):format(c:byte()) end)) end

function C.attach(G, path)
  local out = assert(io.open(path, "w"))
  local vm, field = G.vm, G.field
  local EV = require("eventview")
  local U = engine.utf8
  local control, open = false, nil        -- 이 장면에서 조작이 있었나, 적는 중인 이벤트
  local entry, frame, last                -- 장면 들어가기 직전 / 이번 프레임 / 조작이 있던 마지막 프레임
  local inputs, using = {}, nil           -- using: 지금 조작 프레임에 쓴 아이템
  local function snap()
    return { state = mem.read(0, 0xb00), near = mem.read(0x880a, 5), turn = r8(0x1fa7), seed = G.random_seed(), rid = r16(0x12), entrance = r8(0x19) }
  end
  local function close(why)
    if not open then return end
    local e = open
    open = nil
    local s = e.at
    out:write(table.concat({ "EVENT", e.kind, res.tag(s.rid), s.entrance, hex(s.near), s.turn, s.seed, e.inputs, e.key,
      EV.encode(s.state), C.task or G.vm and tostring(r8(0x8df)) or "0", why }, "\t"), "\n")
    for _, l in ipairs(e.lines) do out:write("LINE\t", l, "\n") end
    out:flush()
  end
  local raw_load = scene.load
  scene.load = function(rid, entrance)
    if not vm.dry and rid == r16(0x12) and entrance == r8(0x19) and not C.loading then
      if entry and not control and not open and not entry.said then       -- 대사 없는 장면
        open = { kind = "scene", at = entry, key = "-", inputs = "", lines = {} }
      end
      close("scene " .. res.tag(rid))
      control, entry, last = false, snap(), nil
      C.loading = true
    end
    return raw_load(rid, entrance)
  end
  local raw_steer = field.steer
  field.steer = function(...)
    C.loading = false
    local v = raw_steer(...)
    frame = snap()
    frame.state = frame.state:sub(1, 0x1b) .. string.char((frame.state:byte(0x1c) - 1) & 0xff) .. frame.state:sub(0x1d)  -- 다시 볼 때 이 프레임부터 셈
    if last then inputs[#inputs + 1] = v else inputs = { v } end
    frame.input = v
    if C.moved then last, inputs, C.moved = frame, { v }, nil end          -- explore.lua 가 이 프레임에 옮겨 세움
    return v
  end
  local raw_hero = field.hero_control
  field.hero_control = function()
    if r8(0x8870) & 1 == 0 and r8(0x5fd4) == 0 and r8(0x8875) == 0 then
      close("control")
      control, last, inputs, using = true, frame, { frame and frame.input }, nil
    end
    return raw_hero()
  end
  local raw_run = vm.run
  vm.run = function(code, pc, ...)        -- 아이템 처리 스크립트: 뒤따르는 대사는 쓴 아이템의 것
    if not vm.dry and code == G.code and pc == G.header(5) and pc ~= 0 then using = r8(0xb14) end
    return raw_run(code, pc, ...)
  end
  local speaker, speaker_code = "", ""     -- 코드: p<인물> / n<장면 이름 번호>
  for _, op in ipairs({ 0x12, 0x13 }) do
    local raw = vm.H[op]
    vm.H[op] = function(c, pc, self)
      if not vm.dry then
        speaker = op == 0x13 and G.party_name(c.b[pc]) or require("lang").npc_name(G.tag, c.b[pc], G.scene_name(c.b[pc]))
        speaker_code = (op == 0x13 and "p" or "n") .. c.b[pc]
      end
      return raw(c, pc, self)
    end
  end
  local raw_say = vm.H[0x0f]
  vm.H[0x0f] = function(c, pc, self)
    if not vm.dry then
      local s = vm.str(c, pc)
      local shown, key = require("lang").script(c.rid, pc - 1, s)
      if shown:find("[\x20-\xff]") then
        if not open then
          local at = control and last or entry
          if at then
            at.said = true
            open = { kind = not control and "scene" or using and "item" or "field", at = at, key = key, inputs = not control and "" or using and tostring(using) or table.concat(inputs, ","), lines = {} }
          end
        end
        if open then open.lines[#open.lines + 1] = (G.tag or "") .. "\t" .. key .. "\t" .. speaker_code .. "\t" .. U((speaker:gsub("[%z\1-\31]", ""))) .. "\t" .. U((shown:gsub("\x0e[^\x0e]*\x0e?", ""):gsub("[%z\1-\31]+", " "))) end
      end
    end
    return raw_say(c, pc, self)
  end
  local quit = engine.quit
  engine.quit = function() close("quit"); out:flush(); return quit() end
end
return C
