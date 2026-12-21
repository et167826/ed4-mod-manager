-- Battle animation: the close-up scene of the original (cs:6206), played in the panel
-- under the field when the system menu's battle animation is on (ds:0x14 bit 2; bit 3 =
-- fast). Notes: 구4_도구/전투AI/전투_애니.md.
--
-- The scene is a 32 x 6 grid of 16 x 16 cells at (64,296). Each cell is drawn from the
-- background (DATA12 #40 map, DATA12 #39 tiles; FF = colour 15) and four layers, in the
-- order C, D, A, B. Each layer holds one frame (192 cell bytes, FF = empty) of a script:
--   A  the active unit's script        (unit animation, frames + 0, scripts + 0xF00)
--   D  the passive unit's script       (same record of the other unit)
--   C, B the two scripts of the effect (effect animation, frames + 0, scripts + 0x1800):
--        the first one (backdrops) behind the units, the second one in front of them
-- Layers A / D take tiles from the unit's close-up sheet, B / C from the effect sheet.
-- Script entries are 3 bytes: frame, cell shift (signed, added to ds:0x6166), duration - 1
-- (timer ticks); FE ends; FF = command (table ds:0x2AB2, or b1 bit 7 = backdrop colour).
-- Every pass waits the smallest timer of the running scripts, then steps those that run
-- out. The unit "types" (al for the party side, ah for the enemy side) choose the script
-- of each unit's record: 0 attack, 1 critical attack, 2 dodge, 3 casting; 4 = no unit.
--
-- With a battle pack (battle_pack=, src/battle_pack.h) a record found in the pack is
-- played from the pack's animation: its own frames (u16 chip numbers), scripts and sheet
-- of direct-colour chips; records not in the pack come from DATA13 as above. Both are
-- read into the same form (anim()): cell(f, i) = frame f's cell i or -1, scripts[k] =
-- list of entries { "f", frame, shift, t } / { "c", b1, b2 } / { "rgb", r, g, b }.

local sound = require("sound")

local M = {}
local G
local r8, r16 = mem.r8, mem.r16

local MREC = 0x1006
local active
local tick_len                          -- tick length before the scene

function M.init(g) G = g end

function M.active() return active ~= nil end

-- The scene given up half way (battle.lua show_spell): nothing drawn any more, the game's
-- tick length back. Its colours are the caller's to put back.
function M.stop()
  if not active then return end
  active = nil
  engine.set_tick_length(tick_len)
end

local function s8(v) return v >= 0x80 and v - 0x100 or v end
local function sb(s, i) return s and s:byte(i + 1) or 0xfe end           -- 0-based

local function rgb4(b, r, g)
  local f = function(v) if v == 0 then return 0 end local x = v * 4 + 3 return (x << 2) | (x >> 4) end
  return f(r), f(g), f(b)
end

-- DATA13 record: frames of 0xC0 bytes from 0 (FF = empty), scripts of 3-byte entries from
-- base (FE ends one; the last ends with the record).
local function data13_anim(rec, base, sheet)
  local a = { scripts = {}, sheet = sheet }
  a.cell = function(f, i)
    local v = sb(rec, f * 0xc0 + i)
    return v == 0xff and -1 or v
  end
  local p, cur = base, {}
  while p < #rec do
    local b0, b1, b2 = sb(rec, p), sb(rec, p + 1), sb(rec, p + 2)
    if b0 == 0xfe then
      a.scripts[#a.scripts + 1] = cur; cur = {}
    elseif b0 < 0xfe then cur[#cur + 1] = { "f", b0, s8(b1), b2 }
    elseif b1 & 0x80 ~= 0 then cur[#cur + 1] = { "rgb", rgb4(b2 & 0xf, b2 >> 4, b1 & 0xf) }   -- cs:664e
    else cur[#cur + 1] = { "c", b1, b2 } end
    p = p + 3
  end
  a.scripts[#a.scripts + 1] = cur
  return a
end

-- Battle pack animation (text, see src/battle_pack.h), drawn with pack sheet `chips`.
local pack_cache = {}
local function pack_anim(rid)
  if pack_cache[rid] ~= nil then return pack_cache[rid] or nil end
  local text, chips = battle_pack.anim(rid)
  if not text then pack_cache[rid] = false; return nil end
  local a = { scripts = {}, chips = chips }
  local grid, cur, frame, row = {}, nil, nil, 0
  for line in text:gmatch("[^\r\n]+") do
    local w = {}
    for t in line:gmatch("%S+") do w[#w + 1] = t end
    local k = w[1]
    if k == "#" or k == nil or k == "sheet" then
    elseif k == "frame" then frame, row = tonumber(w[2]), 0
    elseif k == "script" then cur = {}; a.scripts[tonumber(w[2]) + 1] = cur; frame = nil
    elseif k == "f" then cur[#cur + 1] = { "f", tonumber(w[2]), tonumber(w[3]), tonumber(w[4]) }
    elseif k == "c" then cur[#cur + 1] = { "c", tonumber(w[2]), tonumber(w[3]) }
    elseif k == "rgb" then cur[#cur + 1] = { "rgb", tonumber(w[2], 16), tonumber(w[3], 16), tonumber(w[4], 16) }
    elseif frame then
      for c = 1, #w do
        local v = tonumber(w[c], 16)
        if v ~= 0xffff then grid[frame * 192 + row * 32 + c - 1] = v end
      end
      row = row + 1
    end
  end
  for k = 1, #a.scripts do a.scripts[k] = a.scripts[k] or {} end
  a.cell = function(f, i) return grid[f * 192 + i] or -1 end
  pack_cache[rid] = a
  return a
end

-- The pack switched on or off (lua/gfxswitch.lua): records looked up again.
function M.forget_pack() pack_cache = {} end

local data13_cache = {}
local function anim(rid, base, sheet)
  if not rid then return nil end
  local a = pack_anim(rid)
  if a then return a end
  local key = string.format("%d/%d/%s", rid, base, tostring(sheet))
  if not data13_cache[key] then
    local rec = res.get(rid)
    data13_cache[key] = rec and data13_anim(rec, base, sheet) or false
  end
  return data13_cache[key] or nil
end

-- cs:14f1: the records of one side. Party (+28 = 1): sheet ds:0x252D[ch], animation
-- ds:0x2547[ch]; enemies: the group's monster record +28 / +2A. Type 3 adds the spell's
-- effect sheet / animation (ds:0x2561 / 0x25AD [spell - 10]), types 0 / 1 the unit's own
-- attack effect (+22 / +24); type 2 none.
local function side_res(u, typ, sp, one_sided, no_effect)
  local t = { }
  if not u then return t end
  if r8(u + 0x28) == 1 then
    local ch = r8(u + 0x29)
    t.sheet, t.anim_id = r16(0x252d + 2 * ch), r16(0x2547 + 2 * ch)
  else
    local k = r8(u + 0x29)
    t.sheet, t.anim_id = r16(MREC + 0x40 * k + 0x28), r16(MREC + 0x40 * k + 0x2a)
  end
  t.anim = anim(t.anim_id, 0xf00, t.sheet)
  if typ == 3 then
    if not one_sided and not no_effect and sp and sp >= 10 then
      t.fx_sheet, t.fx_id = r16(0x2561 + 2 * (sp - 10)), r16(0x25ad + 2 * (sp - 10))
    end
  elseif typ ~= 2 then
    if r16(u + 0x22) ~= 0 then t.fx_sheet = r16(u + 0x22) end
    if r16(u + 0x24) ~= 0 then t.fx_id = r16(u + 0x24) end
  end
  if t.fx_id then t.fx = anim(t.fx_id, 0x1800, t.fx_sheet) end
  return t
end

-- cs:68a5: frame f of the animation shifted by `shift` cells (linear: a cell pushed off
-- one end of a row goes on in the next).
local function put_frame(layer, an, f, shift)
  for i = 0, 191 do layer[i] = -1 end
  for i = 0, 191 do
    local j = i + shift
    if j >= 0 and j < 192 then layer[j] = an.cell(f, i) end
  end
end

-- Dissolves (commands 5..9). One layer at a time owns the dissolve (ds:0x615D); S.dis[c]
-- is its level 0..15 in cell c (ds:0x6476), nil = the cell is drawn whole. The command
-- sets mode and levels (cs:791e / 7942), the next frame of the layer puts them on its
-- cells (cs:7985) and the layer's next step takes them away (cs:7a98).
--   5     all cells, level b2
--   6, 8  8 columns from the frame's shift, left to right / right to left
--   7, 9  the 6 rows, top to bottom / bottom to top
local function dissolve_set(S, name, cmd, b2)
  local d = { owner = name, cmd = cmd, level = {} }
  if cmd == 5 then d.level[0] = math.min(b2, 15)
  else
    local n = (cmd == 6 or cmd == 8) and 8 or 6
    for i = 0, n - 1 do
      d.level[i] = math.min(math.max(b2 - i, 0), n) * (n == 8 and 0x78 or 0xa0) >> 6
    end
  end
  S.dissolve = d
end

local function dissolve_frame(S, name, shift)
  local d = S.dissolve
  if not d or d.owner ~= name then return end
  local layer, dis = S.layers[name], S.dis
  for c = 0, 191 do
    local col, row, v = c % 32, c // 32, nil
    if d.cmd == 5 then v = d.level[0]
    elseif d.cmd == 7 then v = d.level[row]
    elseif d.cmd == 9 then v = d.level[5 - row]
    elseif shift >= 0 and col >= shift and col < shift + 8 then
      v = d.level[d.cmd == 6 and col - shift or 7 - (col - shift)]
    end
    -- level 0 draws the cell whole, except with command 5 (cs:7a73 keeps the layer bit)
    if v then dis[c] = layer[c] >= 0 and (v > 0 or d.cmd == 5) and v or nil end
  end
end

local function dissolve_end(S, name)
  if S.dissolve and S.dissolve.owner == name then S.dissolve, S.dis = nil, {} end
end

-- cs:681a: script n of an animation (an empty list past the last one)
local function script(an, n) return an and an.scripts[n + 1] or {} end

-- p = { party, enemy, al, ah, hit, damage, cont, shift, spell, no_effect, hp_shown, mirror }
-- mirror: the passive unit's pictures turned left to right (a party character standing on
-- the enemy side, battle.lua show_spell; not in the original).
function M.play(p)
  local fast = r16(0x14) & 8 ~= 0
  local al, ah = p.al, p.ah
  local one_sided = al >= 4 or ah >= 4                                     -- ds:0x6160
  local S = {
    layers = { A = {}, B = {}, C = {}, D = {} },
    dis = {}, flash = 0, fade = 0, shown_hits = 0,
  }
  for _, l in pairs(S.layers) do for i = 0, 191 do l[i] = -1 end end
  local sides = {
    [0] = side_res(p.party, al, p.spell, one_sided, p.no_effect),
    [2] = side_res(p.enemy, ah, p.spell, one_sided, p.no_effect),
  }
  if G.trace then
    G.log(string.format("close-up: al %d ah %d anim %s / %s fx %s / %s", al, ah, tostring(sides[0].anim_id), tostring(sides[2].anim_id),
      tostring(sides[0].fx_id), tostring(sides[2].fx_id)))
  end
  if not sides[0].anim and not sides[2].anim then return end
  S.sides = sides
  S.bg_tiles, S.bg_map = 0xc027, res.get(0xc028) or ""

  -- cs:67e4 / 62ce: A = the active unit's script, D = the passive one's
  local sa = { an = sides[0].anim, s = script(sides[0].anim, al == 4 and 2 or al) }
  local sd = { an = sides[2].anim, s = script(sides[2].anim, ah == 4 and 2 or ah) }
  if al == 2 or al == 4 then sa, sd = sd, sa end
  local T = {
    A = { an = sa.an, s = sa.s, i = 1, stopped = false, timer = 0 },
    D = { an = sd.an, s = sd.s, i = 1, stopped = true, timer = 0 },
    B = { stopped = true, timer = 0 },
    C = { stopped = true, timer = 0 },
  }
  T.D.mirror = p.mirror
  -- cs:6311: the effect's two scripts (cs:682f, from + 0x1800) of the side that acts:
  -- the first to layer C (di -> ds:0x612A), the second to layer B (si -> ds:0x6130)
  if not one_sided then
    local bx
    if al == 3 then bx = 0
    elseif ah == 3 then bx = 2
    elseif al == 2 then if ah ~= 2 and p.enemy and r16(p.enemy + 0x22) ~= 0 then bx = 2 end
    elseif p.party and r16(p.party + 0x22) ~= 0 then bx = 0 end
    local fx = bx and sides[bx].fx
    if fx then
      T.C.an, T.C.s, T.C.i = fx, script(fx, 0), 1
      T.B.an, T.B.s, T.B.i = fx, script(fx, 1), 1
    end
  end
  if p.cont and M.saved and M.saved.s == T.A.s then T.A.i = M.saved.i end   -- ds:0x615C / 615A
  S.T = T

  -- ds:0x6122: hits of the scene (cs:78ea): the hit commands of A's script from where it
  -- starts; a command 1 in it (the effect starts) makes the count go on, at A's end, through
  -- the effect's first script (ds:0x612A) and then its second (ds:0x6130). The shown HP
  -- goes down by damage x hits so far / this count (cs:66ec).
  local hits = 0
  do
    local seq = { T.A.s or {}, T.C.s or {}, T.B.s or {} }
    local cur, q, follow, guard = 1, T.A.i, 0, 0
    while guard < 4096 do
      guard = guard + 1
      local e = seq[cur][q]
      if not e then                                                       -- FE
        follow = follow - 1
        if follow < 0 then break end
        cur, q = follow == 1 and 2 or 3, 1
      else
        if e[1] == "c" then
          if e[2] == 3 then hits = hits + 1 elseif e[2] == 1 then follow = 2 end
        end
        q = q + 1
      end
    end
  end
  if hits == 0 then hits = 1 end
  if G.trace then G.log(string.format("close-up: %d hit(s), damage %d", hits, p.damage or 0)) end

  -- colour 14 from a monster sheet's last 3 bytes (cs:7eaa -> ds:0x1F20; pack chips have
  -- their own colours), colour 15 the backdrop (ds:0x1F23, black until a command sets it)
  local keep14 = { scene.get_rgb(14) }
  local keep15 = { scene.get_rgb(15) }
  if sides[2].sheet then
    local sh = res.get(sides[2].sheet)
    if sh and #sh >= 3 and #sh % 128 == 3 then
      local b, r, g = sh:byte(#sh - 2), sh:byte(#sh - 1), sh:byte(#sh)
      if b ~= 0 or r ~= 0 or g ~= 0 then scene.set_rgb(14, rgb4(b, r, g)) end
    end
  end
  scene.set_rgb(15, 0, 0, 0)

  local step = 0                                                          -- ds:0x6124
  local se                                                                -- ds:0x6144

  -- one script step: commands up to a frame (cs:6729 / 6760 / 64b9 / 651a)
  -- layer_only (the first picture, cs:6729 / 6760): the pointer is not kept.
  local function run(name, layer_only)
    local t = T[name]
    local layer = S.layers[name]
    local q = t.i
    if not layer_only then dissolve_end(S, name) end
    while true do
      local e = t.s and t.s[q]
      if not e then                                                       -- FE
        if not layer_only then t.stopped = true end
        return
      end
      local op, b1, b2 = e[1], e[2], e[3]
      if op == "f" then
        put_frame(layer, t.an, b1, b2 + p.shift)
        dissolve_frame(S, name, b2 + p.shift)
        if layer_only then return end
        t.timer = e[4] + 1
        t.i = q + 1
        return
      end
      if op == "rgb" then                                                 -- cs:664e
        scene.set_rgb(15, b1, b2, e[4])
      elseif b1 == 0 then                                                 -- cs:666c
        for i = 0, 191 do layer[i] = -1 end
        if layer_only then return end
        t.timer = b2 + 1
        t.i = q + 1
        return
      elseif b1 == 1 then                                                 -- cs:6671
        if not one_sided and not p.no_effect and T.B.an then
          M.saved = { s = t.s, i = q }
          T.B.stopped, T.C.stopped = false, false
          T.B.timer, T.C.timer = step, step
        end
      elseif b1 == 2 then se = b2                                         -- cs:66a1
      elseif b1 == 3 then                                                 -- cs:66aa
        if p.hit then
          se = b2
          S.flash = step + 4
          S.shown_hits = S.shown_hits + 1
          if p.on_hit then
            local left = p.on_hit(S.shown_hits * (p.damage or 0) // hits)
            if left == 0 then S.fade = fast and 0xf1 or 0xf5 end
          end
        end
      elseif b1 == 4 then                                                 -- cs:67b5
        if not p.hit then T.D.stopped = false; T.D.timer = step end
      elseif b1 <= 9 then dissolve_set(S, name, b1, b2)                   -- cs:791e / 7942
      end
      q = q + 1
    end
  end

  run("A", true)
  if not one_sided then run("D", true) end
  active = S

  -- The passes last 1..4 timer ticks: meanwhile the game runs one tick per timer tick,
  -- so every pass is shown for its own time, not gathered into 5-tick frames.
  tick_len = engine.tick_length()
  engine.set_tick_length(1)
  local function wait(n)
    if G.fast then return end
    for _ = 1, n do G.wait_frame() end
  end
  local fast_acc = 0
  while true do
    -- cs:63cb: the pass lasts the smallest timer of the running scripts; 1..2 ticks while
    -- the hit flash runs, 1 while the fade runs
    local w = 0xff
    if S.flash > 0 then w = ((S.flash - 1) & 1) + 1 end
    if S.fade > 0 and not fast then w = 1 end
    for _, n in ipairs({ "C", "D", "A", "B" }) do
      if not T[n].stopped and T[n].timer < w then w = T[n].timer end
    end
    step = w
    G.present()
    if M.on_present then M.on_present() end
    if se then sound.effect(0x64 + se); se = nil end                    -- cs:65c1
    if fast then
      fast_acc = fast_acc + 12                                            -- a page flip: 1/70 s
      wait(fast_acc // 7); fast_acc = fast_acc % 7
    else
      wait(w)
    end
    if not T.A.stopped then
      T.A.timer = T.A.timer - w
      if T.A.timer <= 0 then run("A") end
    end
    for _, n in ipairs({ "B", "C" }) do
      if not T[n].stopped then
        T[n].timer = T[n].timer - w
        if T[n].timer <= 0 then run(n) end
      end
    end
    if S.flash > 0 then                                                   -- cs:6552
      S.flash = math.max(S.flash - w, 0)
    elseif not T.D.stopped then
      T.D.timer = T.D.timer - w
      if T.D.timer <= 0 then run("D") end
    end
    local running = not (T.A.stopped and T.B.stopped and T.C.stopped and T.D.stopped)
    if not running and S.flash == 0 then
      if S.fade == 0 then break end
      -- cs:6843: the passive unit's cells fade through the dither levels
      local v = (S.fade - 1) & 0xff
      S.fade = v
      if v & 0xf == 0 then
        S.level = (v >> 4) ~ 0xf
        if v ~= 0 then S.fade = (v - (fast and 0xf or 0xb)) & 0xff end
      end
    end
  end
  G.present()
  active = nil
  scene.set_rgb(14, keep14[1], keep14[2], keep14[3])
  scene.set_rgb(15, keep15[1], keep15[2], keep15[3])
  engine.set_tick_length(tick_len)
  G.wait_ticks(0x1c)                                                      -- cs:662a
end

-- Test (--close-up-test SPEC --close-up-shots PREFIX): close-ups without a battle, one
-- screenshot per picture shown (PREFIX<scene>_<n>.bmp). Scenes are separated by ';',
-- each "key=value" words: party=CH (party character) or spirit=REC (DATA13 animation
-- record of a summoned spirit, its sheet REC - 5), enemy=M (monster), al=, ah= (types),
-- spell=N, hit=0|1, kill=1 (the target's shown HP reaches 0: the fade).
function M.test(spec, prefix)
  require("text").battle_panel()
  local UNITS, USIZE = 0xb66, 0x4a
  local pu, eu = UNITS, UNITS + 8 * USIZE
  local n = 0
  for sc in spec:gmatch("[^;]+") do
    n = n + 1
    local o = {}
    for k, v in sc:gmatch("(%w+)=(%d+)") do o[k] = tonumber(v) end
    mem.write(pu, string.rep(" ", USIZE)); mem.write(eu, string.rep(" ", USIZE))
    if o.spirit then
      mem.w8(pu + 0x28, 2); mem.w8(pu + 0x29, 1)
      mem.write(MREC + 0x40, string.rep(" ", 0x40))
      mem.w16(MREC + 0x40 + 0x28, 0xd000 + o.spirit - 5); mem.w16(MREC + 0x40 + 0x2a, 0xd000 + o.spirit)
    else
      mem.w8(pu + 0x28, 1); mem.w8(pu + 0x29, o.party or 0)
    end
    local rec = res.raw(r16(0x2492 + 2 * (o.enemy or 0)))
    if rec then mem.write(MREC, rec:sub(1, 0x40)); mem.write(eu, rec:sub(1, 0x26)) end
    mem.w8(eu + 0x28, 4); mem.w8(eu + 0x29, 0); mem.w16(eu + 6, 100)
    local k = 0
    M.on_present = function()
      k = k + 1
      engine.screenshot(string.format("%s%d_%03d.bmp", prefix, n, k))
      G.wait_frame()
    end
    M.saved = nil
    M.play({ party = pu, enemy = eu, al = o.al or 0, ah = o.ah or 2, hit = (o.hit or 1) == 1,
      damage = 10, spell = o.spell, shift = o.shift or 0,
      on_hit = function() return (o.kill or 0) == 1 and 0 or 50 end })
    M.on_present = nil
  end
end

-- Draws the scene (from battle_ui's panel).
-- y: top of the scene (default 296, the panel; the 신4 style puts it in the field window,
-- battle_ui.draw_panel).
function M.draw(y0)
  y0 = y0 or 296
  local S = active
  if not S then return false end
  local T = S.T
  -- ds:0x19DD: 16 dither patterns of 32 bytes, a set bit leaves the pixel out
  local patterns = {}
  local function pattern_of(level)
    patterns[level] = patterns[level] or mem.read(0x19dd + 32 * level, 32)
    return patterns[level]
  end
  local pattern = S.level and pattern_of(S.level)
  local owner = S.dissolve and S.dissolve.owner
  for c = 0, 191 do
    local x, y = 64 + (c % 32) * 16, y0 + (c // 32) * 16
    local m = S.bg_map:byte(c + 1) or 0xff
    if m == 0xff then gfx.rect(x, y, 16, 16, 15)
    else gfx.tile(S.bg_tiles, m, x, y, "raw") end
    for _, n in ipairs({ "C", "D", "A", "B" }) do
      local flip = T[n].mirror
      local i = flip and c + 31 - 2 * (c % 32) or c
      local v = S.layers[n][i]
      local an = T[n].an
      if v >= 0 and an then
        local draw = an.chips and function(mode, arg) gfx.chip(an.chips, v, x, y, mode, arg, flip) end
          or an.sheet and function(mode, arg) gfx.tile(an.sheet, v, x, y, mode, arg, flip) end
        if draw then
          if n == "D" and S.flash > 0 then
            draw("solid", S.flash > 2 and 7 or 0)                               -- cs:71f2
          elseif n == "D" and pattern then
            draw("dither", pattern)                                             -- cs:6dd6
          elseif n == owner and S.dis[i] then
            draw("dither", pattern_of(S.dis[i]))
          else
            draw()
          end
        end
      end
    end
  end
  return true
end

return M
