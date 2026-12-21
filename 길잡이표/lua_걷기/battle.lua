-- Battle (cs:1669 setup, cs:16d3 run, cs:2778 main loop).
--
-- The battle is fought on the field screen in view: no separate map. Units ds:0xB66,
-- 0x4A bytes x 16: 0..3 the party slots, 4..7 their summons, 8..15 the enemies.
--   +00/+01 martial / magic level  +02/+04 max HP / MP  +06/+08 HP / MP
--   +0A..+11 attack defence skill action magic m.defence spirit move
--   +12 first spell  +13 80 dead 40 paralysed 20 poisoned  +15 enemy weapon range
--   +18..+1E AI (flee HP step, stay, weak target, randomness, magic chance, near friends)
--   +1F 02 follows the leader, 01 extra Pisca when beaten, 10 sprite kept when dead
--   +20/+21 effect of its attacks / chance   +26 object   +28 side 1 party 2 summon 4 enemy
--   +29 character / monster group   +2A..+38 modifiers of the eight values
--   +3A 01 sleep 02 bind 04 silence 10 starting member 20 gone
--   +3B 02 haste 08 no turn 10 confusion 20 mist 40 magic shield 80 anti-magic
--   +3C high nibble: battle setting (80 AI, 40 magic first, 20 no magic, 10 wait)
--   +48 leader / master unit
--
-- Rules ported from the disassembly (see 구4_도구/전투AI/전투_조사.md): turn order
-- (cs:2930 / 29a4), moving range (cs:3d9b), distance (cs:418c), weapon range (cs:15a8),
-- physical attack (cs:36e7 / 3159 / 3041), counter (cs:3677), spells (cs:1d05 / 2218 /
-- 225c / ac41), flight (cs:2c4f), experience (cs:322e), Pisca (cs:3bab), level up after a
-- turn (cs:3259), results ds:0x1F = 1 won / 2 wiped out / 3 escaped, summoned spirits
-- (cs:1e46 / 25c9, below).
--
-- Screen (battle_ui.lua): party rows (cs:3bea), command window (cs:4bbc / 50db), target,
-- spell and item lists (cs:4c72 / 4f8a / 37c6), HP gauges in the strip (cs:75bb), effect
-- markers (cs:53b6), the moving range (cs:2cdb / 41bb / 86b2). The original shows no
-- message while fighting; battle_messages=1 (lantern.ini) adds the engine's own messages
-- and damage numbers. Not ported: the attack and spell animations (DATA13: the lunge and
-- flash below stand in), the sprite colour sequences (+46, cs:5340), the sliding of the
-- panel (cs:53ee); the AI's physical moves follow cs:4223 / 42a2 / 3565 (the place to
-- attack from over the whole field, walked to along the way), its spell choice is still
-- the reduced cs:23d8 from where it stands.

local ui = require("ui")
local field = require("field")
local fm = require("field_menu")
local sound = require("sound")
local BU = require("battle_ui")
local BA = require("battle_anim")
local FX4 = require("battle_fx4")

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G
local K, F = require("lang").K, require("lang").F
local UNITS, USIZE = 0xb66, 0x4a
local MREC = 0x1006                  -- monster records, 0x40 bytes per group
local SPELLS = 0x2d50
local HERO = 0x20
local WEAK_TEXT = 0xff00             -- the scratch place of ui.print_string

local function unit(i) return UNITS + USIZE * i end
local function s8(v) return v >= 0x80 and v - 0x100 or v end

function M.init(game)
  G = game
  G.battle_draw = M.draw
  BU.init(game)
  BA.init(game)
  FX4.init(game)
end

-- Options (lantern.ini): exp_rate, pisca_rate, encounters (default = the original).
local function opt_num(k, d) return tonumber(engine.arg(k) or "") or d end
M.exp_rate = opt_num("exp-rate", 1)
M.pisca_rate = opt_num("pisca-rate", 1)
M.encounters = (engine.arg("encounters") or "1") ~= "0"
M.all_auto = engine.arg("battle-auto") ~= nil       -- test: every member on AI
M.messages = (engine.arg("battle-messages") or "0") == "1"
-- remaster: a unit walks through the units of its own side (not stopping on them)
M.pass_allies = (engine.arg("pass-allies") or "0") == "1"


-- ---------------------------------------------------------------------------------------
-- State of one battle

local B                             -- current battle (nil outside)

local function present(u) return r8(u + 0x28) ~= 0 end
local function dead(u) return r8(u + 0x13) & 0x80 ~= 0 end
local function gone(u) return r8(u + 0x3a) & 0x20 ~= 0 end
local function active(u) return present(u) and not dead(u) and not gone(u) end
local function side(u) return r8(u + 0x28) end

-- A party member's AI byte at off (+19 .. +1D) as its 전투설정 rules set it, else the
-- unit's own (G.ai_rules, lua/playopts.lua); and whether its rules let it cast sp on AI.
local function ai_rules(u)
  return side(u) == 1 and G.ai_rules and G.ai_rules[r8(u + 0x29)] or nil
end
local function ai_byte(u, off)
  local r = ai_rules(u)
  return r and r[off] or r8(u + off)
end
local function ai_allowed(u, sp)
  if side(u) ~= 1 then return true end
  return G.playopts.ai_spell_state(ai_rules(u), sp) ~= "ban"
end
-- 자주 (전투설정, remaster): the spell's AI score counts double.
local function ai_often(u, sp)
  return side(u) == 1 and G.playopts.ai_spell_state(ai_rules(u), sp) == "often"
end
local function is_party(u) return side(u) == 1 or side(u) == 2 end
local function enemies_of(u, t) return is_party(u) ~= is_party(t) end
local function obj(u) return r16(u + 0x26) end

local function eff(u) return fm.effective(u) end

-- cs:3009: the next free object of the scene list.
local function new_object()
  local n = r8(0x420)
  local o = 0x20 + 16 * n
  w8(0x420, n + 1)
  mem.write(o, string.rep("\0", 16))
  return o
end
local function max_level(u) return math.max(r8(u), r8(u + 1)) end           -- cs:aceb

local function rand(n) return G.random(n & 0xff) end                      -- cs:0e50
local function avg8(n)                                                     -- cs:0e64
  if n == 0 then return 0 end
  local s = 0
  for _ = 1, 8 do s = s + G.random(n) end
  return s // 4
end

local function name_of(u)
  if side(u) == 1 then return G.party_name(r8(u + 0x29)) end
  local a = MREC + 0x40 * r8(u + 0x29) + 0x2e
  local t = {}
  for i = 0, 17 do
    local b = r8(a + i)
    if b == 0 then break end
    t[#t + 1] = string.char(b)
  end
  return require("lang").monster(r8(0xb62 + r8(u + 0x29)), table.concat(t))
end

-- Screen position of a map cell.
local function cell_xy(x, y) return 64 + (x - r8(0)) * 16, 8 + (y - r8(1)) * 16 end
local function scr(u) return r8(obj(u)) - r8(0), r8(obj(u) + 1) - r8(1) end

-- cs:418c: d = max(|dx|-1, 0) + |(y+z) - (y0+z0)| + max(|dz|-1, 0)
local function distance(x0, y0, z0, x1, y1, z1)
  return math.max(math.abs(x1 - x0) - 1, 0) + math.abs((y1 + z1) - (y0 + z0)) + math.max(math.abs(z1 - z0) - 1, 0)
end
local function udist(a, b, ax, ay, az)
  local oa, ob = obj(a), obj(b)
  ax, ay, az = ax or r8(oa), ay or r8(oa + 1), az or r8(oa + 2)
  return distance(ax, ay, az, r8(ob), r8(ob + 1), r8(ob + 2))
end

-- cs:15a8: enemies +15; party: 3 with a dagger / boomerang (item +3 & 0x50), else 1.
local function weapon_range(u)
  if side(u) ~= 1 then return math.max(r8(u + 0x15), 1) end
  local w = r8(0x880 + 4 * r8(u + 0x29))
  if w ~= 0 and r8(G.items.record(w) + 3) & 0x50 ~= 0 then return 3 end
  return 1
end

-- ---------------------------------------------------------------------------------------
-- Drawing over the field (main.lua draw()): the HP gauges in the strip, and with
-- battle_messages=1 the damage numbers.

local popups = {}

-- 신4 style (uistyle.on): an HP bar under each unit, as 신4's battle (47a680, its drawing
-- loop 40cf00), once the battle panel is up (start: the enemies have appeared and the party
-- walked out), for every unit, enemies too (신4 shows an enemy's only for 80 ticks after
-- it is hurt); none for a dead or hidden unit. The damage just taken stays dark blue for
-- 20 of 신4's ticks (60 a second), then shrinks away in 20 more (47a5c0 / 47a600).
-- Main-loop frames are 1/24 s: 8 and 8 frames.
local hp_marks = {}                   -- unit -> { dmg, frame of the hurt }
local HOLD, SHRINK = 8, 8
local function mark_hurt(u, dmg)
  local m = hp_marks[u]
  local pend = 0
  if m then
    local t = G.frame_no - m.at
    if t < HOLD + SHRINK then pend = t < HOLD and m.dmg or m.dmg * (HOLD + SHRINK - t) // SHRINK end
  end
  hp_marks[u] = { dmg = pend + dmg, at = G.frame_no }
end
local function draw_hp_bars()
  local uistyle = require("uistyle")
  for k = 0, 15 do
    local u = unit(k)
    local o = obj(u)
    if present(u) and not dead(u) and r8(o + 0xc) & 0x82 == 0 then
      local m = hp_marks[u]
      local t = m and G.frame_no - m.at or math.huge
      local pend = 0
      if t < HOLD then pend = m.dmg
      elseif t < HOLD + SHRINK then pend = m.dmg * (HOLD + SHRINK - t) // SHRINK end
      local x, y = cell_xy(r8(o), r8(o + 1))
      uistyle.battle_hp(x, y + 16, r16(u + 6), r16(u + 2), pend)
    end
  end
end

function M.draw()
  if not B then return end
  BU.draw_gauges()
  if B.hp_bars and require("uistyle").on() then draw_hp_bars() end
  for _, p in ipairs(popups) do
    local x, y = cell_xy(p.x, p.y)
    gfx.text(x + 4, y - 56 - (24 - p.t), p.s, p.c)
  end
end

-- cs:523d, from the effect update, for each unit's object: the colour sequence (cs:5340)
-- and the status colours (cs:52d4); then, but for the unit acting: a beaten unit
-- (+3A bit 20) goes on with its end on odd ticks (cs:5369), the others standing (not
-- paralysed, asleep or out of turns) step in place on odd ticks.

-- cs:5340: +3A bit 08 = a colour sequence runs: bytes from +46 into the object's +F,
-- FE = jump to the word after it, FF = end (+3A bit 40 off, +45 = 0).
local function colour_step(u, o)
  if r8(u + 0x3a) & 8 == 0 then return end
  local p = r16(u + 0x46)
  for _ = 1, 8 do
    local b = r8(p); p = p + 1
    if b == 0xfe then p = r16(p)
    elseif b == 0xff then
      w8(u + 0x3a, r8(u + 0x3a) & 0xbf); w8(u + 0x45, 0)
      return
    else
      w8(o + 0xf, b); w16(u + 0x46, p)
      return
    end
  end
end

-- cs:52d4: unless a beaten unit or a sequence of its own runs (+3A bits 20 / 40), the
-- unit's states choose a looping sequence (the last that applies): +3B 40 ds:0x2897,
-- +3B 02 ds:0x28A0, +3B 10 ds:0x2890, poison ds:0x2882, paralysis ds:0x2889; the
-- object's colour flag (+C bit 08) follows.
local STATE_COLOURS = {
  { 0x3b, 0x40, 0x2897, 2 }, { 0x3b, 0x02, 0x28a0, 4 }, { 0x3b, 0x10, 0x2890, 6 },
  { 0x13, 0x20, 0x2882, 8 }, { 0x13, 0x40, 0x2889, 10 },
}
-- With the 신4 effects (battle_fx4.lua) shield, haste and confusion show by those instead.
local NEW4_COLOURS = { [2] = true, [4] = true, [6] = true }
local function state_colour(u, o)
  if r8(u + 0x3a) & 0x60 ~= 0 then return end
  local seq, id = 0, 0
  local new4 = FX4.on()
  for _, c in ipairs(STATE_COLOURS) do
    if r8(u + c[1]) & c[2] ~= 0 and not (new4 and NEW4_COLOURS[c[4]]) then seq, id = c[3], c[4] end
  end
  w8(u + 0x3a, r8(u + 0x3a) & 0xf7)
  if id ~= 0 then
    w8(u + 0x3a, r8(u + 0x3a) | 8)
    if r8(u + 0x45) == id then return end
  end
  w16(u + 0x46, seq); w8(u + 0x45, id)
  w8(o + 0xc, (r8(o + 0xc) & 0xf7) | (id ~= 0 and 8 or 0))
end

-- cs:5369: a unit with +1F bit 0 fades out (colour effects 1..7 on the object, one a
-- tick) and is put away; the others turn round (+2 a tick) and after +3D whole turns
-- show frame DF with effect 26 and the type 0 effect object.
local function beaten_step(u, o)
  if r8(u + 0x1f) & 1 ~= 0 then
    local n = r8(o + 0xe) + 1
    if n < 8 then
      w8(o + 0xe, n); w8(o + 0xc, r8(o + 0xc) | 8); w8(o + 0xf, n)
    else
      w8(u + 0x28, 0)
      w8(o + 0xc, 0x80)                                              -- cs:2f86
    end
    return
  end
  local d = (r8(o + 3) + 2) & 6
  if d == 0 then
    w8(u + 0x3d, (r8(u + 0x3d) - 1) & 0xff)
    if r8(u + 0x3d) == 0 then
      w8(u + 0x3a, r8(u + 0x3a) & 0xdf)
      w8(o + 4, 0xdf)
      sound.effect(0x26)                                             -- cs:5389
      BU.effect(0, o)
      return
    end
  end
  w8(o + 3, d)
  w8(o + 4, ((r8(o + 4) & 0xf9) | d) ~ 1)                          -- cs:bf51
end

-- (cs:5219: by the object's +D through ds:0x284C; 0..3 are units, so a spirit being
-- placed, +D 10, is left alone.)
local function animate_units(t)
  for i = 0, 15 do
    local u = unit(i)
    local o = obj(u)
    if present(u) and o ~= 0 and r8(o + 0xd) < 4 then
      colour_step(u, o)
      state_colour(u, o)
      if u == B.current then
      elseif r8(u + 0x3a) & 0x20 ~= 0 then
        if t & 1 == 1 then beaten_step(u, o) end
      elseif r8(u + 0x13) & 0xc0 == 0 and r8(u + 0x3a) & 1 == 0
          and r8(u + 0x3b) & 8 == 0 and r8(o + 0xc) & 0x82 == 0 then
        w8(o + 4, r8(o + 4) ~ (t & 1))
      end
    end
  end
end

-- cs:51fb: the frame counter ds:0x1B (cs:f424), the scene's objects (cs:b10a, see
-- G.battle_autos), then the battle's objects (cs:5219).
local function animate()
  BU.animate(function(t)
    w8(0x1b, t)
    if B and B.saved_count then G.battle_autos(B.saved_count) end
    animate_units(t)
    local list = {}
    for i = 0, 15 do list[unit(i)] = obj(unit(i)) end
    FX4.sync(list)
  end)
end
-- cs:51fb in the menus' idle call: the units and effects animated and the field drawn
-- (the target marker of cs:4e63 shows only so)
BU.idle = function() animate(); G.present() end

local function frame()
  for i = #popups, 1, -1 do
    popups[i].t = popups[i].t - 1
    if popups[i].t <= 0 then table.remove(popups, i) end
  end
  animate()
  G.present()
  G.wait_frame()
end
local function frames(n) for _ = 1, n do frame() end end

-- cs:28db: frames pass while a present unit is still beaten (3A bit 20: turning round or
-- fading, cleared by cs:5369 or the unit put away). Units that walked off the field keep
-- the bit; the original clears their +28 (cs:2f39), here they are listed in B.fled.
-- No unit is the acting one meanwhile (cs:28dd), so a caster beaten by a counter turns too.
local function wait_beaten()
  B.current = nil
  while true do
    local busy = false
    for i = 0, 15 do
      local u = unit(i)
      if r8(u + 0x28) ~= 0 and r8(u + 0x3a) & 0x20 ~= 0 and not B.fled[u] then busy = true break end
    end
    if not busy then return end
    frame()
  end
end

local function popup(u, s, c)
  if not M.messages then return end
  local o = obj(u)
  popups[#popups + 1] = { x = r8(o), y = r8(o + 1), s = s, c = c or 7, t = 24 }
end

-- The engine's message in the dialogue panel (battle_messages=1 only), kept for a moment
-- (a key shortens it); the battle panel comes back after it.
local function say(s)
  if G.trace then G.log("battle: " .. s) end
  if not M.messages then return end
  G.text.reset()
  G.text.put(s)
  local n = G.fast and 1 or 30
  for _ = 1, n do
    frame()
    if G.keys.confirm() or G.keys.cancel_held() then G.keys.take_cancel() break end
  end
  G.text.battle_panel()
end

local function show_status(u)
  BU.status(u or B.current)
  frame()
end


-- ---------------------------------------------------------------------------------------
-- Turn order (cs:2930 / 29a4)

local function setup_speed()
  local best = 0
  B.speed, B.acc = {}, {}
  for i = 0, 15 do
    local u = unit(i)
    local v = 0
    if present(u) then v = math.max(eff(u)[3], 1) end
    B.speed[i] = v
    if v > best then best = v end
  end
  B.T = best + 1
  B.round, B.round_frac = 0, 0
  B.round_inc = 10000 // B.T
  for i = 0, 15 do B.acc[i] = B.speed[i] ~= 0 and rand(B.T >> 1) or 0 end
  B.queue = {}
end

local new_round

local function next_unit()
  while true do
    while #B.queue > 0 do
      local i = table.remove(B.queue, 1)
      if present(unit(i)) then return unit(i) end
    end
    local q = {}
    for i = 0, 15 do
      local u = unit(i)
      if present(u) and not dead(u) then
        local a = B.acc[i] + B.speed[i]
        if a >= B.T then
          q[#q + 1] = { i = i, over = a - B.T }
          a = a - B.T
        end
        B.acc[i] = a
      end
    end
    if #q > 0 then
      table.sort(q, function(a, b) if a.over ~= b.over then return a.over > b.over end return a.i < b.i end)
      for _, e in ipairs(q) do B.queue[#B.queue + 1] = e.i end
      B.round_frac = B.round_frac + B.round_inc
      while B.round_frac >= 100 do
        B.round_frac = B.round_frac - 100
        B.round = B.round + 1
        new_round()
      end
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- States with a time (rounds)

local TIMED = {   -- field, bit, undo
  sleep = { 0x3a, 0x01 }, bind = { 0x3a, 0x02 }, confusion = { 0x3b, 0x10 }, mist = { 0x3b, 0x20 },
  haste = { 0x3b, 0x02 }, shield = { 0x3b, 0x40 }, antimagic = { 0x3b, 0x80 },
}

-- Effect object over the unit while the state lasts (cs:aa92 anti-magic, aab3 bind, aad9
-- sleep, ab89 mist; taken away with the state, cs:39ad..3a88). The others show by the
-- unit's colours only (state_colour).
local STATE_EFFECT = { antimagic = 4, bind = 8, sleep = 6, mist = 0xe }

local function set_state(u, k, rounds, undo)
  local d = TIMED[k]
  local o = obj(u)
  if STATE_EFFECT[k] and o ~= 0 and r8(u + d[1]) & d[2] == 0 then
    if k == "sleep" then w8(o + 4, 0xdf) end                           -- cs:aaf5: lying
    BU.effect(STATE_EFFECT[k], o)
  end
  if r8(u + d[1]) & d[2] == 0 then FX4.begin(u, k) end
  w8(u + d[1], r8(u + d[1]) | d[2])
  B.timers[u] = B.timers[u] or {}
  local old = B.timers[u][k]
  if old and old.undo then old.undo() end
  B.timers[u][k] = { left = rounds, undo = undo }
end

local function clear_state(u, k)
  local d = TIMED[k]
  local o = obj(u)
  if STATE_EFFECT[k] and o ~= 0 and r8(u + d[1]) & d[2] ~= 0 then
    BU.remove_type(STATE_EFFECT[k], o)
    if k == "sleep" and r8(u + 0x13) & 0x80 == 0 then                  -- cs:3a15: up again
      w8(o + 3, 6); w8(o + 4, r8(o + 4) & 1 | 6)
    end
  end
  w8(u + d[1], r8(u + d[1]) & ~d[2] & 0xff)
  local t = B.timers[u] and B.timers[u][k]
  if t then
    if t.undo then t.undo() end
    B.timers[u][k] = nil
  end
end

new_round = function()
  for u, ts in pairs(B.timers) do
    for k, t in pairs(ts) do
      if t.left < 255 then
        t.left = t.left - 1
        if t.left <= 0 then clear_state(u, k) end
      end
    end
  end
  -- poison: party only, 2 HP a round (never to 0 here)
  for i = 0, 3 do
    local u = unit(i)
    if active(u) and r8(u + 0x13) & 0x20 ~= 0 and r16(u + 6) > 2 then w16(u + 6, r16(u + 6) - 2) end
  end
end

local function add_mod(u, k, v)
  local a = u + 0x2a + 2 * k
  w16(a, (r16(a) + v) & 0xffff)
  return function() w16(a, (r16(a) - v) & 0xffff) end
end

-- ---------------------------------------------------------------------------------------
-- Damage, death, experience

-- exp_at(level): the same experience at another level, for the shared part (fm.share_exp).
local function give_exp(u, v, magic, exp_at)
  if side(u) ~= 1 then return end
  v = math.floor(v * M.exp_rate)
  if v > 0 then
    if magic then fm.add_magic_exp(u, v) else fm.add_martial_exp(u, v) end
  end
  fm.share_exp(u, exp_at, magic)           -- level ups: after_turn checks every member
end

-- cs:322e: experience for damage dealt (martial or magic level of the attacker).
local function damage_exp(att, target, dmg, magic)
  local lt = max_level(target) + 9
  local lv = (magic and r8(att + 1) or r8(att)) + 9
  return dmg * 11 * lt * lt // (lv * lv * lv)
end

-- Experience for dmg dealt by att to t. 정령 경험치 (G.spirit_exp, not in the original): a
-- summoned spirit's damage (side 2, its caster at +48) is the caster's magic experience,
-- worked out with the caster's magic level as if the caster had dealt it.
local function damage_gain(att, t, dmg, magic)
  if side(att) == 2 then
    local c = r16(att + 0x48)
    if not G.spirit_exp or c == 0 or side(c) ~= 1 then return end
    att, magic = c, true
  end
  local lt = max_level(t) + 9
  give_exp(att, damage_exp(att, t, dmg, magic), magic,
    function(l) return dmg * 11 * lt * lt / (l + 9) ^ 3 end)
end

-- cs:309b (and cs:3b8b): a unit beaten. Its object keeps being drawn: marked (+C bits
-- 20 unless +1F bit 4, and 04), colour flag off, its effects removed (cs:3b6e). A unit
-- standing in a frame under 8, or with +1F bit 0, ends through cs:5369 (turning round
-- three times / fading); the others show the type 0 effect object at once (cs:53b6).
local function kill(u)
  w16(u + 6, 0)
  w8(u + 0x13, 0x80)
  -- monster book (monbook.lua): an enemy of a group (+29 0..3; a summoned spirit has its
  -- power there), its monster ds:0xB62 + group
  if side(u) == 4 and r8(u + 0x29) < 4 and G.monbook then G.monbook.killed(r8(0xb62 + r8(u + 0x29))) end
  local i = (u - UNITS) // USIZE
  if B.speed and obj(u) ~= 0 then B.speed[i], B.acc[i] = 0, 0 end      -- cs:2f54
  if side(u) == 4 and r8(u + 0x1f) & 1 ~= 0 then
    local l = max_level(u) + 9
    B.pisca = B.pisca + l * l // 70
  end
  local o = obj(u)
  if G.trace then G.log(string.format("battle: unit %d down, frame byte %02x (frame %d)", (u - UNITS) // USIZE, o ~= 0 and r8(o + 4) or 0, G.frame_no)) end
  sound.effect(r8(u + 0x1f) & 1 ~= 0 and 8 or 0x25)
  w8(u + 0x3a, r8(u + 0x3a) | 0x20)
  if o ~= 0 then
    -- The original leaves a unit whose figure stays when beaten (+1F bit 10) in the way
    -- (cs:30be), so its body blocks every move and the AI's paths (cs:3f2b); here every
    -- beaten unit can be walked over.
    w8(o + 0xc, r8(o + 0xc) | 0x20)
    w8(o + 0xc, (r8(o + 0xc) | 0x04) & 0xf7)
    BU.remove(o)
    w8(o + 0xe, 0)
    if r8(o + 4) & 0xf8 ~= 0 and r8(u + 0x1f) & 1 == 0 then
      w8(u + 0x3a, r8(u + 0x3a) & 0xdf)
      BU.effect(0, o)
    end
  end
  w8(u + 0x3a, r8(u + 0x3a) & 0x34)
  w8(u + 0x3b, 0)
  w8(u + 0x3d, 3)
  if B.timers[u] then for k in pairs(B.timers[u]) do clear_state(u, k) end end
  for o2 = 0x2a, 0x38, 2 do w16(u + o2, 0) end
  say(F("%s^은 쓰러졌다.", name_of(u)))
  -- cs:312d: in its half of the units (party and their spirits / enemies), those that die
  -- with their master (+1F bit 2, +48 = this unit)
  local base = side(u) == 4 and unit(8) or UNITS
  for k = 0, 7 do
    local x = base + USIZE * k
    if r8(x + 0x28) ~= 0 and not dead(x) and r8(x + 0x1f) & 4 ~= 0 and r16(x + 0x48) == u then kill(x) end
  end
end

-- cs:3069: HP down (0 = dead); a sleeping unit wakes.
local function hurt(u, dmg)
  local hp = r16(u + 6) - dmg
  if hp < 0 then hp = 0 end
  mark_hurt(u, r16(u + 6) - hp)
  w16(u + 6, hp)
  popup(u, tostring(dmg), 7)
  if hp == 0 then kill(u) return end
  if r8(u + 0x3a) & 1 ~= 0 then clear_state(u, "sleep") end
end

-- Battle animation (system menu, ds:0x14): bit 2 clear = off, bit 3 = fast.
local function anim_off() return r16(0x14) & 4 == 0 end
local function anim_frames(n)
  if r16(0x14) & 8 ~= 0 then n = (n + 1) // 2 end
  frames(n)
end

-- cs:2dbe: a hit: effect 24 and the spark (effect object type 3) for a frame, then four
-- frames. (With the battle animation on, the original plays the DATA13 animation here.)
local function hit_spark(t)
  frames(3)
  sound.effect(0x24)
  local s = BU.effect(3, obj(t))
  frame()
  BU.remove(s)
  frames(4)
end

local function face(u, t)
  if obj(u) ~= 0 and obj(t) ~= 0 then field.face_toward(obj(u), obj(t)) end
end

-- Battle animation off with a sprite pack whose model of the attacker has the 신4 battle
-- sheet's attack frames (make_pack.py "pose" lines: 16 + 2d raised, 17 + 2d swung, d = 0
-- left, 1 up, 2 right, 3 down as the original's direction / 2): the attacker swings within
-- the frames the hit or the miss takes anyway (신4 shows every plain attack this way on the
-- field; the longer 신4 timings and the 마티 / 뮤즈 extra strokes are left out to keep the
-- pace of the setting). Returns nil without such a model.
local function swing_poses(u)
  local o = obj(u)
  if o == 0 then return nil end
  local k = (o - 0x20) // 16
  local d = (r8(o + 3) >> 1) & 3
  local up, down = 16 + 2 * d, 17 + 2 * d
  if not (view.has_pose(k, up) and view.has_pose(k, down)) then return nil end
  return function(n) view.pose(k, n == 1 and up or n == 2 and down or -1) end
end

-- cs:2db2 -> 6206: the close-up scene (battle_anim.lua) when the battle animation is on.
-- a acts with script type ta on t (type tt; t = nil: no other unit, type 4). The
-- scene's arguments go party side first (al, si), enemy side second (ah, di). The
-- shown HP of t goes down hit by hit (cs:66aa); t's HP itself is set afterwards.
local function close_up(a, ta, t, tt, o)
  if anim_off() then return end
  o = o or {}
  local party, enemy, al, ah = a, t, ta, tt
  if side(a) == 4 then party, enemy, al, ah = t, a, tt, ta end
  if not t then
    if side(a) == 4 then party, al = nil, 4 else enemy, ah = nil, 4 end
  end
  local hp = t and r16(t + 6)
  BU.closeup_party = side(a) ~= 4
  BA.play({
    party = party, enemy = enemy, al = al, ah = ah, hit = o.hit, damage = o.damage or 0,
    cont = o.cont, shift = o.shift or 0, spell = o.spell, no_effect = o.no_effect,
    mirror = B and B.show and ah == 2,
    on_hit = t and function(shown)
      local left = math.max(hp - shown, 0)
      w16(t + 6, left); BU.gauges(a, t); w16(t + 6, hp)
      return left
    end,
  })
end
M.close_up = close_up

local function lunge(u, t) face(u, t) end

local function helpless(t)
  return r8(t + 0x13) & 0x40 ~= 0 or r8(t + 0x3a) & 0x03 ~= 0
end

-- cs:36e7 -> 3159 / 3041: one physical attack. Returns true if it hit.
local function strike(a, t)
  local sa, st = eff(a), eff(t)
  local hit, crit
  if helpless(t) then hit, crit = true, true
  else
    local ch = sa[2] * 80 // math.max(st[2], 1)
    local r = rand(100)
    hit, crit = r < ch, r < (ch >> 4)
  end
  BU.gauges(a, t)                                     -- cs:36ee
  local ma = BU.effect(0xa, obj(a))
  local mt = BU.effect(0xb, obj(t))
  lunge(a, t)
  local function done()                               -- cs:3765
    BU.gauges(a, t)
    BU.remove(ma); BU.remove(mt)
  end
  local dmg = 0
  if hit then
    dmg = sa[0] * avg8(0x200) // (math.max(st[1], 1) * 32)
    if crit then dmg = dmg * 2 end
  end
  close_up(a, crit and 1 or 0, t, 2, { hit = hit, damage = dmg })   -- cs:3744
  local pose = anim_off() and swing_poses(a)
  if not hit then
    if pose then                                      -- the three frames of cs:2dbe, before the MISS
      pose(1); frame(); pose(2); frames(2); pose(0)
    end
    popup(t, "MISS", 7)
    say(F("%s의 공격. %s^은 피했다.", name_of(a), name_of(t)))
    if anim_off() and not pose then frames(3) end     -- cs:2dbe
    done()
    return false
  end
  if pose then                                        -- hit_spark's eight frames
    pose(1); frames(2); pose(2); frame()
    sound.effect(0x24)
    local s = BU.effect(3, obj(t))
    frame()
    BU.remove(s)
    frames(2); pose(0); frames(2)
  elseif anim_off() then hit_spark(t) end
  local msg = crit and F("%s의 공격. 통한의 일격! %s에게 %d의 데미지.", name_of(a), name_of(t), dmg)
    or F("%s의 공격. %s에게 %d의 데미지.", name_of(a), name_of(t), dmg)
  damage_gain(a, t, math.min(dmg, r16(t + 6)), false)
  local alive_before = not dead(t)
  say(msg)
  hurt(t, dmg)
  -- cs:3172: added effect (7 poison, 8 paralysis)
  if alive_before and not dead(t) and dmg ~= 0 and rand(100) < r8(a + 0x21) then
    local e = r8(a + 0x20)
    if e == 7 then w8(t + 0x13, r8(t + 0x13) | 0x20); say(F("%s^은 독에 걸렸다.", name_of(t)))
    elseif e == 8 then w8(t + 0x13, r8(t + 0x13) | 0x40); say(F("%s^은 마비되었다.", name_of(t))) end
  end
  done()
  return true
end

-- cs:2c4f: wants to flee (HP under the step of +18, the leader dead, no means to attack).
local function wants_flight(u)
  if side(u) == 2 then return false end
  if r8(u + 0x1f) & 2 ~= 0 then
    local l = r16(u + 0x48)
    if l ~= 0 and dead(l) then return true end
  end
  if r8(u) == 0 then
    local silent = r8(u + 0x3a) & 4 ~= 0 and r8(u + 0x1f) & 0x40 == 0
    local sp = r8(u + 0x12)
    if silent or sp == 0 or r16(u + 8) < r8(SPELLS + 9 * sp + 4) then return true end
  end
  local th = r8(0x27f8 + math.min(r8(u + 0x18), 8)) * r16(u + 2) // 100 + 1
  return r16(u + 6) < th
end

-- cs:3677: counter by the target.
local function counter(t, a)
  if not active(t) or helpless(t) or r8(t + 0x13) & 0x40 ~= 0 then return end
  if r8(t) == 0 or wants_flight(t) then return end
  if udist(t, a) > weapon_range(t) then return end
  if rand(100) < 10 * eff(t)[2] // math.max(eff(a)[2], 1) then
    say(F("%s의 반격!", name_of(t)))
    strike(t, a)
  end
end

local function attack(a, t)
  local alive = strike(a, t)
  if alive ~= nil and active(t) and active(a) then counter(t, a) end
end

-- ---------------------------------------------------------------------------------------
-- Spells

local function spell(sp) return SPELLS + 9 * sp end
-- cs:e244: the school of a spell by the table ds:0x3E34 (01 0A 32 37 3C 41 FF): 0 white,
-- 1 black and monster arts, 2..5 the spirits from 50 / 55 / 60 / 65 on.
local function spell_class(sp)
  local k = 1
  while sp >= r8(0x3e34 + k) do k = k + 1 end
  return k - 1
end
local function spell_name(sp) return ui.cstr and ui.cstr(r16(spell(sp) + 7)) or "" end
local SQRT64 = { [0] = 0, 64, 90, 110, 128, 143, 156, 169 }      -- ds:0x2716

-- Spells a unit knows: party = as many of its school (+12) as learned (ds:0x8C1 + c * 2,
-- as the field's list cs:5a6b); others = +12. Only those usable in battle (flag 08).
local function known_spells(u)
  local t = {}
  if side(u) == 1 then
    for k = 0, r8(0x8c1 + 2 * r8(u + 0x29)) - 1 do t[#t + 1] = r8(u + 0x12) + k end
  elseif r8(u + 0x12) ~= 0 then
    t[1] = r8(u + 0x12)
  end
  local out = {}
  for _, sp in ipairs(t) do
    if r16(spell(sp)) & 0x08 ~= 0 then out[#out + 1] = sp end
  end
  return out
end

-- cs:2e14 -> 4f8a: the battle's list of a member: first row the character's own art
-- (+14: dash, confusion, ... , 70 Dami), then the school (+12) as far as learned
-- (ds:0x8C1 + c * 2). Nothing is left out by the spell's flags.
local function battle_spells(u)
  local t = { r8(u + 0x14) }
  for k = 0, r8(0x8c1 + 2 * r8(u + 0x29)) - 1 do t[#t + 1] = r8(u + 0x12) + k end
  return t
end

local function can_cast(u)
  return r8(u + 0x3a) & 4 == 0 or r8(u + 0x1f) & 0x40 ~= 0
end

local function offensive(sp) return r16(spell(sp)) & 0x02 ~= 0 end

-- Experience of the out-of-battle effects is the same (cs:a89f etc.).
local STATUS = {
  [9] = function(c, t) set_state(t, "antimagic", 3) end,
  [10] = function(c, t, sc, st) set_state(t, "bind", math.min(255, 160 // math.max(st[5], 1))) end,
  [11] = function(c, t, sc, st) set_state(t, "sleep", math.min(255, 320 // math.max(st[5], 1))) end,
  [12] = function(c, t) w16(t + 0x38, r8(t + 0x11)) end,              -- cs:ab03, dash: move x2
  [13] = function(c, t, sc, st) set_state(t, "confusion", math.min(255, 320 // math.max(st[5], 1))) end,
  [14] = function(c, t) set_state(t, "haste", 12, add_mod(t, 2, eff(t)[2] // 2)) end,
  [15] = function(c, t) set_state(t, "shield", 6, add_mod(t, 5, eff(t)[5])) end,
  [17] = function(c, t, sc, st) set_state(t, "mist", math.min(255, 480 // math.max(st[5], 1)), add_mod(t, 2, -(eff(t)[2] // 2))) end,
}

-- cs:1fd4: into the turn order with nothing gathered; a faster unit than all so far
-- sets the round length.
local function join_turns(s)
  local i = (s - UNITS) // USIZE
  local v = eff(s)[3]
  B.acc[i], B.speed[i] = 0, v
  if v > B.T then
    B.T = v
    B.round_inc = 10000 // v
  end
end

-- An attack spell on one target designated n times.
local function cast_on(c, sp, t, n, base, later)
  local e = spell(sp)
  local ef = r8(e + 2)
  local sc, st = eff(c), eff(t)
  if ef == 1 then                                    -- attack (cs:1d05 / 2218)
    -- cs:2218 gives 0 for an anti-magic target and for a miss; cs:1dc9 plays the
    -- close-up then too, with no hit
    local missed = r8(t + 0x3b) & 0x80 ~= 0
      or (not helpless(t) and rand(100) >= sc[6] * 95 // math.max(st[6], 1))
    if missed then
      close_up(c, 3, t, 2, { hit = false, damage = 0, spell = sp, cont = later })
      if r8(t + 0x3b) & 0x80 ~= 0 then say(F("%s에게는 마법이 듣지 않는다.", name_of(t))) return end
      popup(t, "MISS", 7); say(F("%s^은 견뎌냈다.", name_of(t))) return
    end
    local b = (sc[4] * r8(e + 5) * SQRT64[math.min(n, 7)]) >> 6
    local dmg = b * avg8(0x80) // (128 * math.max(st[5], 1))
    -- cs:1dc9: caster type 3, target 2; from the second target on the caster's script
    -- goes on from where its effect started (ds:0x615C)
    close_up(c, 3, t, 2, { hit = true, damage = dmg, spell = sp, cont = later })
    damage_gain(c, t, math.min(dmg, r16(t + 6)), true)
    say(F("%s에게 %d의 데미지.", name_of(t), dmg))
    hurt(t, dmg)
  end
end

-- cs:1bf3 / 22a0: a colour sequence of its own (bytes at `seq`, see colour_step) on a unit;
-- `keep` = +3A bit 40, the state colours stay off until it ends.
local function colour_seq(u, seq, keep)
  w8(u + 0x3a, r8(u + 0x3a) | (keep and 0x48 or 8))
  w16(u + 0x46, seq); w8(u + 0x45, 0xff)
  local o = obj(u)
  if o ~= 0 then w8(o + 0xc, r8(o + 0xc) | 8) end
end

-- cs:3adc on a unit: effect object `t`, the unit's colours held by +3A bit 40 meanwhile.
local function play_on(u, t, se, hold)
  w8(u + 0x3a, r8(u + 0x3a) | 0x40)
  BU.play(t, se, hold, obj(u), frame)
  w8(u + 0x3a, r8(u + 0x3a) & 0xbf)
end

-- cs:22a0: the caster's flash: effect object 2 with effect 1A and the colour sequence
-- ds:0x2731[k] (k = 0 the other spells, 1 the attack spells).
local function caster_flash(c, k)
  colour_seq(c, r16(0x2731 + 2 * k))
  play_on(c, 2, 0x1a, 1)
end

-- cs:21da: the flash and the caster alone in the close-up; not for an item (+3A bit 80).
local function cast_show(c, item)
  if item then return end
  BU.gauges(c, nil)
  caster_flash(c, 0)
  close_up(c, 3, nil, 4, { shift = side(c) == 4 and 0 or -10 })
end

-- Sound of the effect on its targets (ds:0x8818 set by cs:aa92 ..), played by cs:2209.
local STATUS_SOUND = { [9] = 0x1d, [10] = 0x1f, [11] = 0x22, [12] = 0x1b, [13] = 0x1c, [14] = 0x15,
  [15] = 0x20, [17] = 0x23 }

-- The effect itself on one target (cs:a892). Returns its sound or nil.
local function apply(c, sp, t, base)
  local ef = r8(spell(sp) + 2)
  if STATUS[ef] then
    STATUS[ef](c, t, eff(c), eff(t))
    say(F("%s에게 %s의 효과.", name_of(t), spell_name(sp)))
    return STATUS_SOUND[ef]
  end
  local f = fm.SPELL_EFFECTS[ef]
  if not f then say(K("아무 일도 일어나지 않았다.")) return nil end
  local was_dead = dead(t)
  local hp, poisoned, paralysed = r16(t + 6), r8(t + 0x13) & 0x20 ~= 0, r8(t + 0x13) & 0x40 ~= 0
  local lv = r8(c + 1)
  local exp = f(t, base, lv)
  give_exp(c, exp, true, fm.exp_scaled(exp, lv, fm.effect_power(ef)))
  if ef == 6 and was_dead and not dead(t) and obj(t) ~= 0 then        -- cs:aa33..aa64
    local o = obj(t)
    w8(o + 3, 6)
    w8(o + 0xc, r8(o + 0xc) & 0xdb)
    w8(o + 4, r8(o + 4) & 1 | 6)
    BU.remove_type(0, o)
    join_turns(t)
  end
  if r16(t + 6) > hp then popup(t, tostring(r16(t + 6) - hp), 11) end
  say(F("%s에게 %s.", name_of(t), spell_name(sp)))
  if ef == 6 then return was_dead and 0x0c or nil end
  if was_dead then return nil end
  if ef == 0 or ef == 5 or (ef == 3 and poisoned) or (ef == 4 and paralysed) then return 0x0b end
end

-- cs:1ae4 (healing, curing, anti-magic, haze, magic shield) and cs:1c12 (bind, sleep,
-- confusion, mist: spell flag 10): the caster's part once, then the effect on every target
-- together. An anti-magic target is left out (cs:1b3e; not for an item), one that resists
-- a hostile state too (cs:225c). The others light up (the first kind with effect object
-- 7), the effects are set, then their sound.
local function cast_states(c, sp, order, base, item)
  local hostile = r16(spell(sp)) & 0x10 ~= 0
  local mc = BU.effect(0xa, obj(c))
  if not hostile then cast_show(c, item)
  elseif not item then
    caster_flash(c, 0)
    close_up(c, 3, order[1], 2, { hit = false, damage = 0, no_effect = true })      -- cs:1c39
  end
  local first = order[1] ~= c and order[1] or nil
  BU.gauges(c, first)
  BU.remove(mc)
  local sc, on = eff(c), {}
  for _, t in ipairs(order) do
    local shut = r8(t + 0x3b) & 0x80 ~= 0
    local takes
    if hostile then
      takes = not shut and (helpless(t) or rand(100) < sc[6] * 50 // math.max(eff(t)[6], 1))
    else takes = item or not shut end
    if takes then
      on[#on + 1] = t
      colour_seq(t, hostile and 0x270d or 0x2704, true)
      if not hostile then BU.effect(7, obj(t), true) end
    else say(F("%s에게는 효과가 없었다.", name_of(t))) end
    BU.remove_type(0xb, obj(t))
  end
  if #on == 0 then return end
  sound.effect(hostile and 0x27 or 0x28)
  frames(hostile and 8 or 14)
  local se
  for _, t in ipairs(on) do se = apply(c, sp, t, base) end
  if se then sound.effect(se) end
  BU.gauges(c, first)
  frame()
end

-- cs:2029: dash, on the caster.
local function cast_dash(c, sp, item)
  if not item and r8(c + 0x3b) & 0x80 ~= 0 then return end
  cast_show(c, item)
  local se = apply(c, sp, c, 0)
  colour_seq(c, 0x2722)
  -- 신4 graphics: its green ring (battle_fx4.lua) in place of effect object 0D
  w8(c + 0x3a, r8(c + 0x3a) | 0x40)
  local done = FX4.on() and FX4.dash(obj(c), se, frame)
  w8(c + 0x3a, r8(c + 0x3a) & 0xbf)
  if not done then play_on(c, 0xd, se, 5) end
end

-- cs:2075: silence, everyone on the field (cs:ab66); the music stops with it.
local function cast_silence(c, item)
  cast_show(c, item)
  for i = 0, 15 do
    local u = unit(i)
    if active(u) and r8(u + 0x1f) & 0x40 == 0 then
      if r8(u + 0x3a) & 4 == 0 then FX4.begin(u, "silence") end
      w8(u + 0x3a, r8(u + 0x3a) | 4)
    end
  end
  sound.effect(0x21)
  if not B.show then sound.stop() end
  say(K("모두 마법을 쓸 수 없게 되었다."))
end

-- targets = list of units (a unit may appear several times).
local function cast(c, sp, targets, item_power)
  local e = spell(sp)
  local base = item_power and (40 * item_power) or eff(c)[4] * r8(e + 5)
  if not item_power then
    w16(c + 8, math.max(r16(c + 8) - r8(e + 4) * math.max(#targets, 1), 0))
    local n = spell_name(sp)
    if n == "" then say(F("%s의 기술.", name_of(c)))
    else say(F("%s^은 %s^을 외쳤다.", name_of(c), n)) end
  end
  if #targets > 0 then face(c, targets[1]) end
  local ef, item = r8(e + 2), item_power ~= nil
  local count, order = {}, {}
  for _, t in ipairs(targets) do
    if present(t) and (not dead(t) or ef == 6) then
      if not count[t] then order[#order + 1] = t end
      count[t] = (count[t] or 0) + 1
    end
  end
  if ef == 12 then cast_dash(c, sp, item)
  elseif ef == 16 then cast_silence(c, item)
  elseif ef ~= 1 then
    if #order > 0 then cast_states(c, sp, order, base, item) end
  else                                                -- cs:1d05
    caster_flash(c, 1)
    local mc = BU.effect(0xa, obj(c))
    for _, t in ipairs(order) do BU.show_type(0xb, obj(t), false) end
    for k, t in ipairs(order) do
      if active(t) then
        BU.gauges(c, t)
        BU.show_type(0xb, obj(t), true)
        face(c, t)
        G.present()
        cast_on(c, sp, t, count[t], base, k > 1)
        BU.gauges(c, t)
      end
      BU.remove_type(0xb, obj(t))
      if not anim_off() then wait_beaten() end        -- cs:1e02
      frames(4)
    end
    BU.remove(mc)
    for _, t in ipairs(order) do                      -- cs:1e2e: the counters, after all
      if active(t) and active(c) then counter(t, c) end
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- Moving (cs:3d9b): cells reachable with the move value, one step each, other units block.
-- `limit` other than the move value: the AI's search over the whole field (cs:3e1c with
-- 0x80FF, up to 0x80 steps). Each cell is { x, y, z, steps, previous cell }.
-- With M.pass_allies (remaster) the unit's own side does not block the way: a cell where
-- its body would overlap one of them (on = true: the step that the original's collision
-- with the own side, cs:bea2, refuses; units are two columns wide, frame mask 0x77) is
-- walked over but not stopped on, and left out of the list unless `with_on`. So a move
-- ends where the original lets a unit stand without the option: two columns or more
-- from a unit at the same depth (y + z). Player (move_mode: not drawn as in range, decide
-- refused), AI (ai_turn: back along the way) and flight / spirits (reach without on).

local friends
local function allies_passable(u, on)
  for _, f in ipairs(friends(u)) do
    local fo = obj(f)
    if f ~= u and fo ~= 0 then
      if on and r8(fo + 0xc) & 0x20 == 0 then
        w8(fo + 0xc, r8(fo + 0xc) | 0x20); B.let_through = B.let_through or {}
        B.let_through[#B.let_through + 1] = fo
      end
    end
  end
  if not on then
    for _, fo in ipairs(B.let_through or {}) do w8(fo + 0xc, r8(fo + 0xc) & 0xdf) end
    B.let_through = nil
  end
end

-- one step: nx, ny, nz and whether the cell is reached only through an ally
local function step_from(u, o, x, y, z, d)
  if not M.pass_allies then return field.probe_step(o, x, y, z, d) end
  allies_passable(u, true)
  local nx, ny, nz = field.probe_step(o, x, y, z, d)
  allies_passable(u, false)
  if not nx then return nil end
  local sx, sy, sz = field.probe_step(o, x, y, z, d)
  return nx, ny, nz, not (sx == nx and sy == ny and sz == nz)
end

local function reach(u, limit, with_on)
  local o = obj(u)
  local cx, cy = r8(0), r8(1)
  local mv = limit or eff(u)[7]
  local start = { r8(o), r8(o + 1), r8(o + 2) }
  local key = function(x, y, z) return x .. "," .. y .. "," .. z end
  local seen = { [key(start[1], start[2], start[3])] = { start[1], start[2], start[3], 0, nil } }
  local list = { seen[key(start[1], start[2], start[3])] }
  local qi = 1
  while qi <= #list do
    local c = list[qi]; qi = qi + 1
    if c[4] < mv then
      for d = 0, 6, 2 do
        local nx, ny, nz, on = step_from(u, o, c[1], c[2], c[3], d)
        if nx and nx >= cx and nx <= cx + 30 and ny >= cy and ny <= cy + 15 then
          local k = key(nx, ny, nz)
          if not seen[k] then
            local n = { nx, ny, nz, c[4] + 1, c, on = on }
            seen[k] = n
            list[#list + 1] = n
          end
        end
      end
    end
  end
  if with_on or not M.pass_allies then return list end
  local out = {}
  for _, c in ipairs(list) do if not c.on then out[#out + 1] = c end end
  return out
end

local function walk_path(u, cell)
  local path = {}
  while cell do table.insert(path, 1, cell); cell = cell[5] end
  local o = obj(u)
  for i = 2, #path do
    local p, q = path[i - 1], path[i]
    local dx, dy = q[1] - p[1], q[2] - p[2]
    local d = dx < 0 and 0 or dx > 0 and 4 or (q[2] + q[3] < p[2] + p[3] or dy < 0) and 2 or 6
    w8(o, q[1]); w8(o + 1, q[2]); w8(o + 2, q[3])
    field.set_dir(o, d)
    w8(o + 4, r8(o + 4) ~ 1)
    field.update_ground(o)
    frames(2)
  end
  w8(o + 4, r8(o + 4) & 0xfe)
end

-- ---------------------------------------------------------------------------------------
-- Moving (cs:2cdb): the unit walks with the arrow keys over the cells reachable from
-- `from` (its place at the start of the turn), the other cells of the field drawn
-- dithered (cs:41bb / 86b2); decide ends the move (effect 3), cancel (effect 4) brings
-- it back to where the move began and goes on, or ends without a move when it is there.
-- Returns true when moved.

local KEY_DIR = { [1] = 2, [2] = 6, [4] = 0, [8] = 4 }

local function move_mode(u, from, quiet)
  local o = obj(u)
  local now = mem.read(o, 16)                         -- ds:0x5FFB
  mem.write(o, from)
  local cells = reach(u, nil, true)
  mem.write(o, now)
  local inside, shown, on_ally = {}, {}, {}
  for _, c in ipairs(cells) do
    inside[c[1] .. "," .. c[2] .. "," .. c[3]] = true
    if c.on then on_ally[c[1] .. "," .. c[2] .. "," .. c[3]] = true
    else
      shown[#shown + 1] = c[1]; shown[#shown + 1] = c[2]
      shown[#shown + 1] = c[1] + 1; shown[#shown + 1] = c[2]
    end
  end
  view.range(shown)
  G.screen.mark_all()
  ui.wait_release()
  local moved
  while moved == nil do
    frame()
    local k = ui.key()
    if k ~= 0 and G.trace then G.log(string.format("battle: move key %02x", k)) end
    if k & 0x20 ~= 0 and on_ally[r8(o) .. "," .. r8(o + 1) .. "," .. r8(o + 2)] then
      sound.effect(1)                                 -- standing on an ally: refused
      if G.trace then G.log(string.format("battle: move refused at %d,%d,%d", r8(o), r8(o + 1), r8(o + 2))) end
    elseif k & 0x20 ~= 0 then
      moved = true
    elseif k & 0x40 ~= 0 then
      sound.effect(4)                                 -- cs:2d55
      if mem.read(o, 4) == now:sub(1, 4) then moved = false
      else
        mem.write(o, now)
        field.update_ground(o)
      end
    else
      -- cs:4051, once a frame (cs:2d19 loop, 5 ticks): a held arrow turns the unit and
      -- steps it one cell when the cell is in range; the walk frame toggles either way
      -- (cs:bf51), so a unit pressing against the edge walks in place.
      local held = G.keys.bits() & 0x0f
      for bit, d in pairs(KEY_DIR) do
        if held & bit ~= 0 then
          local nx, ny, nz = step_from(u, o, r8(o), r8(o + 1), r8(o + 2), d)
          field.set_dir(o, d)
          if nx and inside[nx .. "," .. ny .. "," .. nz] then
            w8(o, nx); w8(o + 1, ny); w8(o + 2, nz)
            field.update_ground(o)
          end
          w8(o + 4, r8(o + 4) ~ 1)
          break
        end
      end
    end
  end
  view.range(nil)
  G.screen.mark_all()
  if moved and not quiet then sound.effect(3) end     -- cs:2cd7, in the move command
  return moved
end

-- trace: where the unit ends its turn, and the units its body overlaps there (same
-- depth y + z, columns within 1, rows within 3: the collision test of cs:bea2)
local function trace_place(u)
  local o = obj(u)
  if o == 0 or not active(u) then return end
  local x, y, z = r8(o), r8(o + 1), r8(o + 2)
  local over = {}
  for i = 0, 15 do
    local t = unit(i)
    local p = obj(t)
    if t ~= u and active(t) and p ~= 0 and r8(p + 2) + r8(p + 1) == y + z
      and math.abs(r8(p) - x) <= 1 and math.abs(r8(p + 1) - y) <= 3 then
      over[#over + 1] = tostring(i)
    end
  end
  G.log(string.format("battle: unit %d at %d,%d,%d%s", (u - UNITS) // USIZE, x, y, z,
    #over > 0 and " overlaps unit " .. table.concat(over, ",") or ""))
end

local function units_where(f)
  local t = {}
  for i = 0, 15 do
    local u = unit(i)
    if present(u) and f(u) then t[#t + 1] = u end
  end
  return t
end

local function in_range(u, range, want_enemy, allow_dead)
  return units_where(function(t)
    if gone(t) and not (allow_dead and dead(t)) then return false end
    if dead(t) and not allow_dead then return false end
    if want_enemy ~= nil and enemies_of(u, t) ~= want_enemy then return false end
    return udist(u, t) <= range
  end)
end

-- ---------------------------------------------------------------------------------------
-- Summoning (spell effect 2). The spirit is the unit 4 places after its caster (+128):
-- the first 0x26 bytes of the spirit record ds:0x1006 + power * 0x40 (summ.txt), side 2
-- (4 for an enemy's), +29 = power, +48 = the caster, +1F 47 (fades out, dies with the
-- caster, ignores silence). It stays until beaten, its caster is beaten (cs:312d) or
-- retreats (cs:2f1e); it acts on its own (AI) in the turn order. Dami (power 24) has
-- no turn (+3B bit 08) and no scaling.

-- cs:3f2b / 4037: no other unit standing (object without +C bit 20) on the spirit's cell.
local function spirit_free(s)
  local o = obj(s)
  for i = 0, 15 do
    local u = unit(i)
    local p = obj(u)
    if u ~= s and present(u) and p ~= 0 and r8(p + 0xc) & 0x20 == 0
        and r8(p) == r8(o) and r8(p + 1) == r8(o + 1) then return false end
  end
  return true
end

-- cs:1e46 / 26a2: the unit and its object, on the caster's place and frame.
local function summon_unit(c, pow, bank)
  local s = c + 0x128
  mem.write(s, mem.read(MREC + 0x40 * pow, 0x26))
  w8(s + 0x28, side(c) == 4 and 4 or 2)
  w8(s + 0x29, pow)
  for k = 0x2a, 0x38, 2 do w16(s + k, 0) end
  local o = new_object()
  w16(s + 0x26, o)
  for k = 0x3a, 0x48, 2 do w16(s + k, 0) end
  if pow == 0x18 then w8(s + 0x3b, 8) end
  w16(s + 0x48, c)
  local co = obj(c)
  mem.write(o, mem.read(co, 5))
  w8(o + 5, bank)
  w16(o + 8, s)
  w8(o + 0xa, 0); w8(o + 0xb, r8(co + 0xb))
  return s, o
end

-- cs:a92b: attack .. spirit (+0A..+10) become modifiers of value x the caster's magic / 32
-- (the values themselves 0); the caster's magic experience (cs:e28d):
-- (rank * 7 + 10) * 72 / (magic level + 9), rank = (power - 4) mod 5.
local function spirit_power(c, s)
  local m = eff(c)[4]
  for k = 0, 6 do
    w16(s + 0x2a + 2 * k, (r8(s + 0xa + k) * m // 32) & 0xffff)
    w8(s + 0xa + k, 0)
  end
  local rank = (r8(s + 0x29) - 4) % 5
  local v = (rank * 7 + 10) * 72
  give_exp(c, v // (r8(c + 1) + 9), true, function(l) return v / (l + 9) end)
end

-- cs:40eb .. 2002, once the place is set: hidden, the caster's close-up (type 3, the
-- other side empty, shifted 10 cells for the party; none with +1F bit 20), the
-- scaling, the turn order, effect 18, then the spirit fades in through colour effects
-- 7 .. 0, one a frame (+3A bit 40 keeps the state colours off meanwhile).
local function summon_finish(c, s, o)
  local show = r8(c + 0x1f) & 0x20 == 0
  field.update_ground(o)
  w8(o + 0xc, r8(o + 0xc) | 2)
  frame()
  if show then
    BU.gauges(c, nil)                                              -- cs:3188
    close_up(c, 3, nil, 4, { shift = side(c) == 4 and 0 or -10 })
  end
  if r8(s + 0x29) ~= 0x18 then spirit_power(c, s) end
  join_turns(s)
  if show then sound.effect(0x18) end
  w8(o + 0xc, r8(o + 0xc) ~ 2)
  w8(s + 0x3a, r8(s + 0x3a) | 0x40)
  w8(o + 0xc, r8(o + 0xc) | 8)
  for f = 7, 0, -1 do
    w8(o + 0xf, f)
    frame()
  end
  w8(s + 0x3a, r8(s + 0x3a) ~ 0x40)
  w8(o + 0xc, r8(o + 0xc) ~ 8)
  if G.trace then
    G.log(string.format("battle: unit %d summoned unit %d (power %d) at %d,%d", (c - UNITS) // USIZE,
      (s - UNITS) // USIZE, r8(s + 0x29), r8(o) - r8(0), r8(o + 1) - r8(1)))
  end
end

local function summon_said(c, sp)
  say(F("%s^은 %s^을 소환했다.", name_of(c), spell_name(sp)))
end

-- cs:1e46: the player places the spirit with the moving of cs:2cdb from the caster's
-- cell (drawn with colour effect 9, walking through units: +C 28). Decide on a cell
-- with a unit: effect 1 and place again (now +C 08); free: effect 3. Cancel on the
-- start cell takes the spirit away (cs:2f86) and nothing is spent. Returns true when cast.
local function summon_player(c, sp)
  local e = spell(sp)
  local s, o = summon_unit(c, r8(e + 5), r8(0x271e + (c - UNITS) // USIZE))
  w8(o + 0xc, 0x28); w8(o + 0xd, 0x10); w8(o + 0xe, 0); w8(o + 0xf, 9)
  local from = mem.read(o, 16)                                     -- ds:0x5FD8
  while true do
    if not move_mode(s, from, true) then
      w8(s + 0x28, 0)
      w8(o + 0xc, 0x80)
      return false
    end
    w8(o + 0xc, 8)
    if spirit_free(s) then break end
    sound.effect(1)
  end
  sound.effect(3)
  w16(c + 8, math.max(r16(c + 8) - r8(e + 4), 0))                  -- cs:2e92
  summon_said(c, sp)
  summon_finish(c, s, o)
  w8(o + 0xd, 1); w8(o + 0xc, 1)
  return true
end

-- ---------------------------------------------------------------------------------------
-- Leaving the field (cs:2ee8 retreat, cs:2c0e enemy flight): edge cells x 0 / 30, y 0 / 15.

-- cs:19b1: the edge the unit stands on, among those of ds:0x26CA[last / 2] (bits left,
-- top, right, bottom; last = ds:0x6028, 8 before anyone retreated = all four), tried in
-- that order; nil off those edges. After the first retreat only its edge is left open.
local function edge_dir(u, last)
  local x, y = scr(u)
  local m = r8(0x26ca + last // 2)
  if m & 1 ~= 0 and x <= 0 then return 0 end
  if m & 2 ~= 0 and y <= 0 then return 2 end
  if m & 4 ~= 0 and x >= 30 then return 4 end
  if m & 8 ~= 0 and y >= 15 then return 6 end
end

local function at_edge(u)
  return edge_dir(u, 8) ~= nil
end

-- cs:19b1 (edge order ds:0x26CA: left, top, right, bottom) and cs:8355: the unit turns
-- to the edge it stands on and walks off the screen, one cell a frame, for the count of
-- ds:0x2AF4 (step ds:0x2AEC) in that direction; then it is put away (cs:2c37 / 2f02).
local function leave(u, d)
  local o = obj(u)
  d = d or edge_dir(u, 8)
  local dx, dy = s8(r8(0x2aec + d)), s8(r8(0x2aed + d))
  field.set_dir(o, d)
  for _ = 1, r16(0x2af4 + d) do
    w8(o + 4, ((r8(o + 4) & 0xf9) | d) ~ 1)              -- cs:bf51
    w8(o, (r8(o) + dx) & 0xff); w8(o + 1, (r8(o + 1) + dy) & 0xff)
    field.update_ground(o)
    frame()
  end
  if side(u) ~= 4 and r8(u + 0x150) ~= 0 then kill(u + 0x128) end  -- cs:2f1e
  BU.remove(o)                                                     -- cs:2f30
  w8(o + 0xc, (r8(o + 0xc) | 0x80 | 0x20) & ~0x02 & 0xff)
  w8(u + 0x3a, r8(u + 0x3a) | 0x20)
  B.fled[u] = true
  if side(u) == 4 then w8(u + 0x28, 0)
  else
    w8(0x6028, d)                                                  -- cs:2f36
    B.flee = { r8(o) - r8(0), r8(o + 1) - r8(1), r8(o + 2), d }    -- ds:0x6063 (cs:2f0d)
  end
  say(F("%s^은 도망쳤다.", name_of(u)))
end

-- ---------------------------------------------------------------------------------------
-- Player's turn (cs:2a6a): move once, then one action.

-- cs:20aa: teleport. The place is chosen as a spirit's is (colour effect 9, walking
-- through units; 78 cells more to move) while the caster still stands on his own. Then his
-- close-up alone, the colours of ds:0x272B with effect 0D, six frames gone, and the colours
-- of ds:0x272E with effect 0E on the new place. Cancel on the start cell spends nothing;
-- under anti-magic the spell is lost. Returns true when cast.
local function teleport_said(c, sp)
  say(F("%s^은 %s^을 외쳤다.", name_of(c), spell_name(sp)))
end
-- the place chosen (the first four bytes of the object there)
local function teleport_to(c, sp, place)
  local o, cost = obj(c), r8(spell(sp) + 4)
  w16(c + 8, math.max(r16(c + 8) - cost, 0))                       -- cs:2e92
  teleport_said(c, sp)
  G.present()
  BU.gauges(c, nil)
  close_up(c, 3, nil, 4, { shift = side(c) == 4 and 0 or -10 })
  colour_seq(c, 0x272b, true)
  sound.effect(0x0d)
  frames(3)
  w8(o + 0xc, r8(o + 0xc) | 2)
  frames(6)
  mem.write(o, place)
  field.update_ground(o)
  colour_seq(c, 0x272e, true)
  w8(o + 0xc, r8(o + 0xc) & 0xfd)
  sound.effect(0x0e)
  frames(3)
  w8(o + 0xc, r8(o + 0xc) & 0xdf)
  if G.trace then
    G.log(string.format("battle: unit %d teleported to %d,%d", (c - UNITS) // USIZE, r8(o) - r8(0), r8(o + 1) - r8(1)))
  end
end

local function teleport(c, sp)
  local o, cost = obj(c), r8(spell(sp) + 4)
  if r8(c + 0x3b) & 0x80 ~= 0 then
    w16(c + 8, math.max(r16(c + 8) - cost, 0))
    teleport_said(c, sp)
    return true
  end
  local home, reach_mod = mem.read(o, 16), r16(c + 0x38)
  local still = BU.copy(o)
  w16(c + 0x38, 0x78)
  w8(c + 0x3a, (r8(c + 0x3a) | 0x40) & 0xf7)
  w8(o + 0xc, r8(o + 0xc) | 0x28); w8(o + 0xd, 0x10); w8(o + 0xf, 9)
  local from = mem.read(o, 16)
  local placed
  while true do
    placed = move_mode(c, from, true)
    if not placed then break end
    w8(o + 0xc, 8)
    if spirit_free(c) then break end
    sound.effect(1)
  end
  local place = mem.read(o, 4)
  mem.write(o, home)
  BU.drop_copy(still)
  w16(c + 0x38, reach_mod)
  w8(c + 0x3a, r8(c + 0x3a) & 0xbf)
  if not placed then return false end
  sound.effect(3)
  teleport_to(c, sp, place)
  return true
end

-- cs:2e98: targets of a spell from the list (cs:4c72), at most max_n designations;
-- a spell without flag 01 acts on the caster. Returns the units (a unit once per
-- designation) and the target markers, or nil.
local function choose_targets(c, sp, max_n)
  local e = spell(sp)
  local flags = r16(e)
  if flags & 1 == 0 then return { c }, {} end
  local range = math.max(r8(e + 6), 1)
  local revive = r8(e + 2) == 6
  local list = in_range(c, range, offensive(sp), revive)
  local picked, markers = BU.targets(list, math.max(max_n, 1))
  if not picked then return nil end
  local out = {}
  for _, p in ipairs(picked) do
    for _ = 1, p[2] do out[#out + 1] = p[1] end
  end
  return out, markers
end

-- cs:ad00, for each row of the list (cs:4ff6): by the spell's effect (+2) through the
-- table ds:0x2D28: cs:ad0d = some opponent standing (alive) within the spell's range
-- (+6) of the caster (cs:2ca6); cs:ad18 = the caster's spirit place (unit + 4) empty;
-- the others (healing, curing, ...) are always open. Nothing looks at whether an ally
-- needs the healing.
local function spell_ready(u, sp)
  local e = spell(sp)
  local h = r16(0x2d28 + 2 * r8(e + 2))
  if h == 0xad0d then return #in_range(u, r8(e + 6), true, false) > 0 end
  if h == 0xad18 then return r8(u + 0x150) == 0 end
  return true
end

-- The target markers (type 0B) still there: a cast takes them away itself (cs:1b3e
-- remove_type), and an object freed so may already be another effect (a state's).
local function drop_markers(m)
  for _, o in ipairs(m or {}) do
    if BU.type_of(o) == 0xb then BU.remove(o) end
  end
end

-- cs:2e14: spell list, then targets; cancelling the targets goes back to the list.
-- cs:4ff6: a row is open with MP for one cast and cs:ad00 (summoning: the spirit place
-- empty).
local function magic_command(u)
  local list = battle_spells(u)
  local entries = {}
  for _, sp in ipairs(list) do
    local e = spell(sp)
    entries[#entries + 1] = { sp = sp, usable = r16(u + 8) >= r8(e + 4) and spell_ready(u, sp) }
  end
  while true do
    local k = BU.spells(entries)
    if not k then return false end
    local sp = list[k]
    local e = spell(sp)
    if r8(e + 2) == 2 then
      if summon_player(u, sp) then return true end
    elseif r8(e + 2) == 18 then
      if teleport(u, sp) then return true end
    else
      local cost = math.max(r8(e + 4), 1)
      local max_n = math.min(r8(e + 3), r16(u + 8) // cost)    -- cs:2e3f
      local targets, markers = choose_targets(u, sp, max_n)
      if targets then
        cast(u, sp, targets)
        drop_markers(markers)
        return true
      end
    end
  end
end

-- cs:37c6: item list over the 32 slots; the user shows effect object 5 with effect 19
-- (cs:3830 -> 3adc), then the item's spell; a used-up kind (+2 bit 1) is taken.
local function item_usable(id)
  local sp = r8(G.items.record(id) + 6)
  return sp ~= 0 and r16(spell(sp)) & 0x08 ~= 0
end

local function item_command(u)
  while true do
    local slot = BU.items(item_usable)
    if not slot then return false end
    local id = r8(0x610 + slot)
    local sp = r8(G.items.record(id) + 6)
    local targets, markers = choose_targets(u, sp, r8(spell(sp) + 3))
    if targets then
      BU.play(5, 0x19, 5, obj(u), frame)
      say(F("%s^은 %s^을 사용했다.", name_of(u), G.item_name(id)))
      cast(u, sp, targets, r8(spell(sp) + 5))
      drop_markers(markers)
      if r8(G.items.record(id) + 2) & 2 ~= 0 then G.items.take(id) end
      return true
    end
  end
end

-- cs:31dc: the field's status panel (cs:e028 for each member) until a key.
local function check_command()
  G.text.status_panel()
  frame()
  ui.wait_release()
  while ui.key(true) & 0x6f == 0 do frame() end
  ui.wait_release()
  G.text.battle_panel()
end

local function item_count()                            -- cs:391f
  local n = 0
  while n < 32 and r8(0x610 + n) ~= 0 do n = n + 1 end
  return n
end

-- cs:2a6a: the command window with the mask of cs:2aac; cancelling after a move goes
-- back to moving from the turn's start (cs:2b16), cancelling that puts the unit back.
local function player_turn(u)
  local o = obj(u)
  B.current = u
  local home = mem.read(o, 16)                         -- ds:0x5FEB
  local moved = false
  while true do
    BU.gauges(u, nil)                                  -- cs:2aa9
    local mask = 0xa8
    if not moved then mask = mask | 0x01 end
    if #in_range(u, weapon_range(u), true) > 0 then mask = mask | 0x02 end
    if r8(u + 0x3a) & 4 == 0 and r8(u + 1) > 0 then mask = mask | 0x04 end   -- cs:2ada
    if item_count() > 0 then mask = mask | 0x10 end
    local exit = edge_dir(u, r8(0x6028))                -- cs:2ac9 .. 2ad7 (ds:0x6029)
    if exit then mask = mask | 0x40 end
    local marker = BU.effect(9, o)                     -- cs:2afb
    local r = BU.command(mask, u, frame)
    BU.remove(marker)
    if G.trace then G.log(string.format("battle: command %s (mask %02x)", tostring(r), mask)) end
    if r == nil then
      if moved then
        moved = move_mode(u, home)
        if not moved then
          mem.write(o, home)
          field.update_ground(o)
        end
      end
    elseif r == 0 then
      moved = move_mode(u, home)
    elseif r == 1 then                                 -- cs:2d87
      local picked, markers = BU.targets(in_range(u, weapon_range(u), true), 1)
      if picked then
        drop_markers(markers)
        attack(u, picked[1][1])
        return
      end
    elseif r == 2 then
      if magic_command(u) then return end
    elseif r == 3 then
      fm.battle_settings()
      ui.clear()
      G.text.battle_panel()
      if r8(u + 0x3c) & 0x80 ~= 0 then return "ai" end
    elseif r == 4 then
      if item_command(u) then return end
    elseif r == 5 then
      return
    elseif r == 6 then
      leave(u, exit)
      B.retreated = true
      return
    elseif r == 7 then
      check_command()
    end
  end
end

-- ---------------------------------------------------------------------------------------
-- AI (cs:3293): flight, spells, the best cell to attack from, or closing in.

local function opponents(u)
  local conf = r8(u + 0x3b) & 0x10 ~= 0
  return units_where(function(t) return active(t) and t ~= u and (conf or enemies_of(u, t)) end)
end

friends = function(u)
  return units_where(function(t) return active(t) and not enemies_of(u, t) end)
end

-- cs:4223: value of hitting t: lost HP share x 8 + randomness, weighted by +1A.
local function target_value(u, t)
  local lost = (r16(t + 2) - r16(t + 6)) * 8 // math.max(r16(t + 2), 1)
  return ((lost + rand(ai_byte(u, 0x1b) + 1)) << math.min(ai_byte(u, 0x1a), 4)) + 4
end

-- cs:245f / 24e6: the targets of the AI's attack spell (effect 1), each opponent in
-- range at most once. Up to +3 of them (0 = no limit, cs:2540 dec ch), drawn one by one
-- out of the range mask (cs:2ca6, units with spell set 0x51 left out by cs:2550) by
-- cs:362f: with +1A set and not confused, at random among those with the most lost HP
-- (cs:485d al=0 dx=8: 8 - (HP-1)*8/max HP, at least 1; fixed for the whole draw), else at
-- random among all. Then cut to MP / cost (cs:2480, a cost of 0 counts as 1; the low
-- byte of the quotient, none when it is 0). Each target is designated once (cs:24c7
-- ds:0x604E = 1), so the MP is cost x targets (cs:1aca).
-- focus (remaster, 전투설정 마법집중 of an auto party member): one opponent drawn the same
-- way, designated as many times as the player may designate one target (cs:2e3f: the
-- spell's count +3 and MP / cost, at least once); cast takes the MP per designation and
-- hits with SQRT64 of the count.
local function split_targets(u, e, opp, focus)
  local left = {}
  for _, t in ipairs(opp) do if r8(t + 0x12) ~= 0x51 then left[#left + 1] = t end end
  local weigh = ai_byte(u, 0x1a) ~= 0 and r8(u + 0x3b) & 0x10 == 0
  local value = {}
  if weigh then
    for _, t in ipairs(left) do
      local v
      if r8(t + 0x13) & 0x80 ~= 0 then v = 0
      elseif r8(t + 0x29) == 0x18 then v = 1
      else
        v = 8 - (r16(t + 6) - 1) * 8 // math.max(r16(t + 2), 1)
        if v <= 0 then v = 1 end
      end
      value[t] = v
    end
  end
  local n = r8(e + 3)
  if n == 0 then n = 255 end
  local q = (r16(u + 8) // math.max(r8(e + 4), 1)) & 0xff
  n = math.min(n, q)
  if focus then n = math.min(n, 1) end
  local targets = {}
  while #targets < n and #left > 0 do
    local pool = {}
    if weigh then
      local top
      for _, t in ipairs(left) do
        if not top or value[t] > top then top = value[t]; pool = {} end
        if value[t] == top then pool[#pool + 1] = t end
      end
    else
      pool = left
    end
    local t = pool[rand(#pool) + 1]
    targets[#targets + 1] = t
    for i, x in ipairs(left) do if x == t then table.remove(left, i) break end end
  end
  if focus and targets[1] then
    local times = math.max(math.min(r8(e + 3), r16(u + 8) // math.max(r8(e + 4), 1)), 1)
    for k = 2, times do targets[k] = targets[1] end
  end
  return targets
end

-- 마법집중 (G.magic_focus by character, lua/playopts.lua): a party member on AI, or the
-- spirit of one (side 2, by its caster +48), not confused; enemies and their spirits
-- keep the split of cs:24e6.
local function magic_focus(u)
  if r8(u + 0x3b) & 0x10 ~= 0 or not G.magic_focus then return false end
  local c = side(u) == 2 and r16(u + 0x48) or u
  return c ~= 0 and side(c) == 1 and G.magic_focus[r8(c + 0x29)] == true
end

-- Remaster scoring of the spells the original's AI leaves alone (playopts AI_OPTIONAL),
-- for a party member on AI that has them let on in 전투설정.

-- An opponent's or a friend's caster: a magic level, a spell, not silenced. For silence
-- those it does not reach (+1F bit 40) are left out.
local function caster(t, for_silence)
  if r8(t + 1) == 0 or r8(t + 0x12) == 0 then return false end
  if r8(t + 0x1f) & 0x40 ~= 0 then return not for_silence end
  return r8(t + 0x3a) & 4 == 0
end
local function count_casters(list, for_silence)
  local n = 0
  for _, t in ipairs(list) do if caster(t, for_silence) then n = n + 1 end end
  return n
end

-- The most a unit takes off t at one go, by the mean of the formulas: a physical hit
-- (strike: attack x 2 / defence x 32 at a mean avg8(0x200) of 511) or one designation
-- of an attack spell it may cast (cast_on: power x magic attack / magic defence).
local function one_hit(u, t)
  local su, st = eff(u), eff(t)
  local best = 0
  if r8(u) ~= 0 then best = su[0] * 511 // (math.max(st[1], 1) * 32) end
  if can_cast(u) and r8(t + 0x3b) & 0x80 == 0 then
    for _, sp in ipairs(known_spells(u)) do
      local e = spell(sp)
      if r8(e + 2) == 1 and r16(u + 8) >= r8(e + 4) and ai_allowed(u, sp) then
        best = math.max(best, su[4] * r8(e + 5) * 127 // (128 * math.max(st[5], 1)))
      end
    end
  end
  return best
end

local HOSTILE_STATE = { [10] = { 0x3a, 0x02 }, [11] = { 0x3a, 0x01 }, [13] = { 0x3b, 0x10 },
                        [17] = { 0x3b, 0x20 } }
local GUARD_STATE = { [9] = 0x80, [15] = 0x40 }

-- Score and targets of such a spell (effect ef, range) or nil:
--   6 리스토어       a fallen member in range: 500, as the best healing (프레아라)
--   9 / 15 안티매직 / 매직실드  casters among the opponents x 100, on the friend in range
--                    without it with the least HP left (share)
--   16 사일러스      (casting opponents - casting friends, the caster too) x 100
--   10 / 11 / 13 / 17 바인드 / 슬립 / 컨퓨젼 / 미스트  an opponent in range not in the
--                    state nor helpless, that the unit's best one hit (one_hit) takes less
--                    than 20 % of its HP left from: the chance it takes (cast_states) x 10,
--                    the best of them
local function optional_score(u, ef, range)
  if ef == 6 then
    for _, f in ipairs(in_range(u, range, false, true)) do
      if dead(f) and side(f) == 1 then return 500, { f } end
    end
  elseif GUARD_STATE[ef] then
    local n = count_casters(opponents(u))
    if n == 0 then return nil end
    local best, br
    for _, f in ipairs(in_range(u, range, false)) do
      if r8(f + 0x3b) & (0x80 | GUARD_STATE[ef]) == 0 then
        local ratio = r16(f + 6) * 100 // math.max(r16(f + 2), 1)
        if not br or ratio < br then best, br = f, ratio end
      end
    end
    if best then return n * 100, { best } end
  elseif ef == 16 then
    local n = count_casters(opponents(u), true) - count_casters(friends(u), true)
    if n > 0 then return n * 100, {} end
  elseif HOSTILE_STATE[ef] then
    local bit = HOSTILE_STATE[ef]
    local sc = eff(u)
    local best, bc
    for _, t in ipairs(in_range(u, range, true)) do
      if not helpless(t) and r8(t + bit[1]) & bit[2] == 0 and r8(t + 0x3b) & 0x80 == 0
        and one_hit(u, t) * 5 < r16(t + 6) then
        local ch = math.min(100, sc[6] * 50 // math.max(eff(t)[6], 1))
        if ch > 0 and (not bc or ch > bc) then best, bc = t, ch end
      end
    end
    if best then return bc * 10, { best } end
  end
  return nil
end

-- Arts for a turn with nothing else to do (ai_idle), not weighed by choose_spell: Dami,
-- dash, haze.
local IDLE_ARTS = { [70] = true, [71] = true, [74] = true }

-- The spells choose_spell weighs: the known ones, and for a party member the own art
-- (+14) if let on.
local function ai_spells(u)
  local t = known_spells(u)
  if side(u) == 1 then
    local art = r8(u + 0x14)
    if G.playopts.AI_OPTIONAL[art] and not IDLE_ARTS[art] and ai_allowed(u, art) then t[#t + 1] = art end
  end
  return t
end

-- cs:23d8: best spell and its targets from the current place.
local function choose_spell(u)
  if not can_cast(u) or r8(u + 0x3c) & 0x20 ~= 0 or r8(u + 1) == 0 then return nil end
  local best, bscore, btargets = nil, 0, nil
  for _, sp in ipairs(ai_spells(u)) do
    local e = spell(sp)
    if r16(u + 8) >= r8(e + 4) and ai_allowed(u, sp) then
      local ef, range = r8(e + 2), math.max(r8(e + 6), 1)
      local score, targets = 0, nil
      if side(u) == 1 and G.playopts.AI_OPTIONAL[sp] then
        local sc2, t2 = optional_score(u, ef, range)
        if sc2 then score, targets = sc2, t2 end
      elseif ef == 0 or ef == 5 then
        local worst, wr
        for _, f in ipairs(in_range(u, range, false)) do
          local ratio = r16(f + 6) * 100 // math.max(r16(f + 2), 1)
          if not wr or ratio < wr then worst, wr = f, ratio end
        end
        if worst then
          local need = ef == 0 and (r8(e + 5) >= 10 and 60 or 40) or 80
          if 100 - wr >= need then score = ef == 0 and (r8(e + 5) >= 10 and 300 or 100) or 500; targets = { worst } end
        end
      elseif ef == 3 or ef == 4 then
        local bit = ef == 3 and 0x20 or 0x40
        for _, f in ipairs(in_range(u, range, false)) do
          if r8(f + 0x13) & bit ~= 0 then score = ef == 3 and 200 or 400; targets = { f } break end
        end
      elseif ef == 2 then                            -- cs:23ba: rank x 100, none with a spirit out
        if (u - UNITS) // USIZE + 4 <= 15 and r8(u + 0x150) == 0 then
          score = ((r8(e + 5) - 4) % 5 + 1) * 100
          targets = {}
        end
      elseif ef == 1 then
        local list = in_range(u, range, true)
        local opp = {}
        for _, t in ipairs(list) do if active(t) then opp[#opp + 1] = t end end
        if #opp > 0 then
          score = sp >= 20 and sp < 50 and 100 or (range * 80 + r8(e + 3) * 100 + (sp - 9) * 60)
          targets = split_targets(u, e, opp, magic_focus(u))
        end
      end
      if targets and ai_often(u, sp) then score = score * 2 end
      if targets and score > bscore then best, bscore, btargets = sp, score, targets end
    end
  end
  return best, bscore, btargets
end

-- cs:23d8 apart from the place: the attack spell (effect 1) of the best fixed score
-- that the MP pays for, the one a unit without a martial level closes in to cast.
local function approach_spell(u)
  if not can_cast(u) or r8(u + 0x3c) & 0x20 ~= 0 or r8(u + 1) == 0 then return nil end
  local best, bs
  for _, sp in ipairs(known_spells(u)) do
    local e = spell(sp)
    if r8(e + 2) == 1 and r16(u + 8) >= r8(e + 4) and ai_allowed(u, sp) then
      local score = sp >= 20 and sp < 50 and 100 or (math.max(r8(e + 6), 1) * 80 + r8(e + 3) * 100 + (sp - 9) * 60)
      if not bs or score > bs then best, bs = sp, score end
    end
  end
  return best
end

-- cs:245f / 2577: the AI's targets carry effect 0xB (as the player's choice, cs:4d36)
-- while its spell is cast.
local function ai_cast(u, sp, targets)
  if r8(spell(sp) + 2) == 1 and #targets == 0 then return end      -- cs:2492
  local markers, seen = {}, {}
  for _, t in ipairs(targets) do
    if not seen[t] and obj(t) ~= 0 then
      seen[t] = true
      markers[#markers + 1] = BU.effect(0xb, obj(t))
    end
  end
  local mp = r16(u + 8)
  cast(u, sp, targets)
  if G.trace then
    local ids = {}
    for _, t in ipairs(targets) do ids[#ids + 1] = tostring((t - UNITS) // USIZE) end
    G.log(string.format("battle: unit %d spell %d on units %s, MP %d -> %d", (u - UNITS) // USIZE,
      sp, table.concat(ids, ","), mp, r16(u + 8)))
  end
  drop_markers(markers)
end

-- cs:25c9: the AI's spirit (bank ds:0x27E3 by the member, 8 for an enemy's) goes to
-- the best cell it reaches from the caster: where it can hit an opponent (the attack
-- scoring of cs:4a58 / 4223), else the nearest to one (cs:4b10); then as the player's,
-- +D 3 for an enemy's, the spell's MP taken.
local function spirit_cell(s)
  local opp = opponents(s)
  local range = weapon_range(s)
  local best, bs
  for _, c in ipairs(reach(s)) do
    local o = obj(s)
    local keep = mem.read(o, 3)
    w8(o, c[1]); w8(o + 1, c[2]); w8(o + 2, c[3])
    local free = spirit_free(s)
    mem.write(o, keep)
    if free then
      local sc
      for _, t in ipairs(opp) do
        if udist(s, t, c[1], c[2], c[3]) <= range then
          local v = 0x4000 + target_value(s, t) * 4 - c[4]
          if not sc or v > sc then sc = v end
        end
      end
      if not sc then
        local nd = 0
        for _, t in ipairs(opp) do
          local p = obj(t)
          local d = distance(c[1], c[2], c[3], r8(p), r8(p + 1), r8(p + 2))
          if nd == 0 or d < nd then nd = d end
        end
        sc = -nd * 4 - c[4]
      end
      if not bs or sc > bs then best, bs = c, sc end
    end
  end
  return best
end

local function summon_ai(c, sp)
  local e = spell(sp)
  local bank = side(c) == 1 and r8(0x27e3 + (c - UNITS) // USIZE) or 8
  local s, o = summon_unit(c, r8(e + 5), bank)
  w8(o + 0xc, 2); w8(o + 0xd, 1); w8(o + 0xe, 0); w8(o + 0xf, 0)
  local cell = spirit_cell(s)
  if not cell then                     -- no cell (cs:25e4): nothing is cast
    w8(s + 0x28, 0)
    w8(o + 0xc, 0x80)
    return
  end
  w8(o, cell[1]); w8(o + 1, cell[2]); w8(o + 2, cell[3])
  summon_said(c, sp)
  summon_finish(c, s, o)
  w8(o + 0xc, 1); w8(o + 0xd, side(c) == 4 and 3 or 1)
  w16(c + 8, math.max(r16(c + 8) - r8(e + 4), 0))
end

local ai_attack_cell, ai_target_here

-- cs:485d: an opponent's worth, 8 for the unhurt down to 1 (HP against the maximum, or
-- against 0xC0 with +1F bit 80), plus rand(its +1B + 1); character 0x18 is always 1.
local function opp_worth(u, t)
  if r8(t + 0x29) == 0x18 then return 1 end
  local base = r8(u + 0x1f) & 0x80 ~= 0 and 0xc0 or r16(t + 2)
  local v = 8 - ((r16(t + 6) - 1) & 0xffff) * 8 // math.max(base, 1)
  if v <= 0 then v = 1 end
  return v + rand(r8(t + 0x1b) + 1)
end

-- cs:4223: a value for every cell of the field, then cs:42a2 scores the cells the unit
-- can walk to (cs:3e1c: other units in the way, up to 0x80 steps) and cs:4921 takes the
-- best, the fewest steps among equal ones. Physical (al 0): the weapon range and one
-- hit (cs:15a8); a spell: its range and count (ds:0x2D56 / 0x2D53).
--   cs:45e7  a cell reached this turn, n opponents in range from it: 0x20 n up to the
--            count, past it 0x20 count - 8 << (n - count)
--   cs:4646  over the opponents in range: 2 x the mean of (distance + weight), weight =
--            worth << (+1A) + 4 (4 when +1A is 0); 0x10 x the mean height above them
--            (1 .. range - 1, cs:46b0 / 472a)
--   cs:479f  each friend within +1D: ((+1D) + 1 - distance) x 8 / (9 - (+1D))
--   cs:430a  the unit's own cell: (+19) x 8
--   cs:42a2  score = value x 4 - steps + rand((+1B)^2 x 4) x 2, cells of value 0 left out
-- Returns the cell and the best opponent from it, or nil.
ai_attack_cell = function(u, range, count)
  local o = obj(u)
  local opp = opponents(u)
  range, count = range or weapon_range(u), count or 1
  local mv = eff(u)[7]
  local cells = r8(u + 0x3c) & 0x10 ~= 0 and { { r8(o), r8(o + 1), r8(o + 2), 0 } } or reach(u, 0x80)
  local weight = {}
  for _, t in ipairs(opp) do
    local a = ai_byte(u, 0x1a)
    weight[t] = a == 0 and 4 or (opp_worth(u, t) << a) + 4
  end
  local near = ai_byte(u, 0x1d)
  local mates = {}
  if near > 0 then
    for _, f in ipairs(friends(u)) do if f ~= u then mates[#mates + 1] = f end end
  end
  local n = ai_byte(u, 0x1b) * ai_byte(u, 0x1b) * 4
  n = (n == 0 and 1 or n) & 0xff
  local best, bscore, btarget
  for _, c in ipairs(cells) do
    local x, y, z = c[1], c[2], c[3]
    local v, k, sum, hs, hk, t, tv = 0, 0, 0, 0, 0, nil, nil
    for _, p in ipairs(opp) do
      local d = udist(u, p, x, y, z)
      if d <= range then
        k = k + 1
        sum = sum + d + weight[p]
        local h = z - (r8(obj(p) + 2) + 1)
        if h > 0 and h < range then hs = hs + h; hk = hk + 1 end
        if not tv or weight[p] > tv then t, tv = p, weight[p] end
      end
    end
    if k > 0 then
      if c[4] <= mv then v = v + (k <= count and 0x20 * k or 0x20 * count - (8 << (k - count))) end
      v = v + 2 * sum // k
      if hk > 0 then v = v + 0x10 * hs // hk end
    end
    for _, f in ipairs(mates) do
      local d = udist(u, f, x, y, z)
      if d <= near then v = v + (near + 1 - d) * 8 // (9 - near) end
    end
    if c[4] == 0 then v = v + ai_byte(u, 0x19) * 8 end
    if v ~= 0 then
      local sc = v * 4 - c[4] + (n > 0 and rand(n) or 0) * 2
      if not bscore or sc > bscore or (sc == bscore and c[4] < best[4]) then
        best, bscore, btarget = c, sc, t
      end
    end
  end
  return best, btarget
end

-- cs:35dc: the opponent to hit from where the unit stands (the best value in range).
ai_target_here = function(u)
  local range = weapon_range(u)
  local best, bv
  for _, t in ipairs(opponents(u)) do
    if udist(u, t) <= range then
      local v = target_value(u, t)
      if not bv or v > bv then best, bv = t, v end
    end
  end
  return best
end

-- Dami's cell: of those it reaches from the caster with no unit on them, the nearest to
-- an opponent, the fewest steps among equal ones.
local function dami_cell(s)
  local opp = opponents(s)
  local o = obj(s)
  local best, bd
  for _, c in ipairs(reach(s)) do
    local keep = mem.read(o, 3)
    w8(o, c[1]); w8(o + 1, c[2]); w8(o + 2, c[3])
    local free = spirit_free(s)
    mem.write(o, keep)
    if free then
      local nd
      for _, t in ipairs(opp) do
        local p = obj(t)
        local d = distance(c[1], c[2], c[3], r8(p), r8(p + 1), r8(p + 2))
        if not nd or d < nd then nd = d end
      end
      if nd and (not bd or nd < bd or (nd == bd and c[4] < best[4])) then best, bd = c, nd end
    end
  end
  return best
end

-- Dami for a party member on AI (as summon_ai, the cell by dami_cell).
local function dami_ai(c, sp)
  local e = spell(sp)
  local s, o = summon_unit(c, r8(e + 5), r8(0x27e3 + (c - UNITS) // USIZE))
  w8(o + 0xc, 2); w8(o + 0xd, 1); w8(o + 0xe, 0); w8(o + 0xf, 0)
  local cell = dami_cell(s)
  if not cell then
    w8(s + 0x28, 0)
    w8(o + 0xc, 0x80)
    return
  end
  w8(o, cell[1]); w8(o + 1, cell[2]); w8(o + 2, cell[3])
  summon_said(c, sp)
  summon_finish(c, s, o)
  w8(o + 0xc, 1); w8(o + 0xd, 1)
  w16(c + 8, math.max(r16(c + 8) - r8(e + 4), 0))
end

-- A turn that would end with no attack and no spell (remaster, a party member's own art
-- let on in 전투설정): 대쉬 on itself once a battle (+38 is kept until the battle ends),
-- 더미 when no spirit of its own is out, 헤이즈 on the friend in range without it with
-- the highest attack.
local function ai_idle(u)
  if side(u) ~= 1 then return end
  local sp = r8(u + 0x14)
  local e = spell(sp)
  if not IDLE_ARTS[sp] or not ai_allowed(u, sp) then return end
  if not can_cast(u) or r8(u + 0x3b) & 0x90 ~= 0 or r16(u + 8) < r8(e + 4) then return end
  if sp == 71 then
    if r16(u + 0x38) == 0 then ai_cast(u, sp, {}) end
  elseif sp == 70 then
    if (u - UNITS) // USIZE + 4 <= 15 and r8(u + 0x150) == 0 and #opponents(u) > 0 then dami_ai(u, sp) end
  elseif sp == 74 then
    local best, ba
    for _, f in ipairs(in_range(u, math.max(r8(e + 6), 1), false)) do
      if side(f) == 1 and r8(f + 0x3b) & 0x82 == 0 and (not ba or eff(f)[0] > ba) then
        best, ba = f, eff(f)[0]
      end
    end
    if best then ai_cast(u, sp, { best }) end
  end
end

local function ai_turn(u)
  local o = obj(u)
  -- cs:3293: the spell of cs:23d8 first; for a summoner's school (cs:e241: class 2 and
  -- up) it is cast at once (cs:3488 -> 2bc0 -> 25c9)
  if r8(u + 0x3b) & 0x10 == 0 and r8(u + 0x3c) & 0x10 == 0 and spell_class(r8(u + 0x12)) >= 2 then
    local sp = choose_spell(u)
    if sp and r8(spell(sp) + 2) == 2 then summon_ai(u, sp) return end
  end
  -- flight (cs:2c0e)
  if wants_flight(u) then
    if at_edge(u) then leave(u) return end
    local cells = reach(u)
    local best, bd
    for _, c in ipairs(cells) do
      local x, y = c[1] - r8(0), c[2] - r8(1)
      local d = math.min(x, 30 - x, y, 15 - y)
      if not bd or d < bd or (d == bd and c[4] < best[4]) then best, bd = c, d end
    end
    if best then walk_path(u, best) end
    if at_edge(u) and side(u) == 4 then leave(u) end
    return
  end
  -- spell (magic chance +1C of 8, or the "magic first" setting)
  local wants_magic = r8(u + 0x3c) & 0x40 ~= 0 or rand(8) < ai_byte(u, 0x1c)
  if wants_magic then
    local sp, score, targets = choose_spell(u)
    if sp then ai_cast(u, sp, targets) return end
  end
  -- physical (cs:3293 -> 4223 / 4921 / 3565). cs:331a / 33b8 score it only for a unit
  -- with a martial level (+00, cs:e1ac); the spirits of the magic schools have none (and
  -- no attack script in their DATA13 animation). Such a unit closes in on a place to
  -- cast its spell from (cs:3375: cs:4223 with the spell) and casts from where it stops
  -- (cs:2baf -> 245f).
  if #opponents(u) == 0 then return end
  local sp, range, count
  if r8(u) == 0 then
    sp = approach_spell(u)
    if not sp then ai_idle(u) return end
    range, count = math.max(r8(spell(sp) + 6), 1), math.max(r8(spell(sp) + 3), 1)
  end
  local function cast_here()
    local s2, _, targets = choose_spell(u)
    if s2 then ai_cast(u, s2, targets) else ai_idle(u) end
  end
  local mv = eff(u)[7]
  local best, target = ai_attack_cell(u, range, count)
  if not best then
    -- cs:3375: no place to attack from can be walked to with the units in the way; the
    -- own side is let through (cs:48cf, +C bit 20), and the unit goes only as far along
    -- that way as the cells it reaches now (cs:49c4)
    local let = {}
    for _, f in ipairs(friends(u)) do
      local fo = obj(f)
      if f ~= u and r8(fo + 0xc) & 0x20 == 0 then
        w8(fo + 0xc, r8(fo + 0xc) | 0x20); let[#let + 1] = fo
      end
    end
    best = ai_attack_cell(u, range, count)
    for _, fo in ipairs(let) do w8(fo + 0xc, r8(fo + 0xc) & 0xdf) end
    target = nil
    if best then
      local now = {}
      for _, c in ipairs(reach(u)) do now[c[1] .. "," .. c[2] .. "," .. c[3]] = c end
      local c = best
      while c and (c[4] > mv or not now[c[1] .. "," .. c[2] .. "," .. c[3]]) do c = c[5] end
      best = c and now[c[1] .. "," .. c[2] .. "," .. c[3]]
    end
  end
  if not best then
    if sp then cast_here() else ai_idle(u) end
    return
  end
  -- cs:3565 / 4a08: along the way to the chosen cell as far as the move value goes
  -- (with M.pass_allies the way may cross the own side: it stops on the last cell
  -- before that is no one's, reach's `on`)
  local dest = best
  while dest[4] > mv or dest.on do dest = dest[5] end
  if dest[4] > 0 then walk_path(u, dest) end
  if sp then cast_here() return end
  if dest ~= best or not target then target = ai_target_here(u) end
  if target then attack(u, target) else ai_idle(u) end
end

-- ---------------------------------------------------------------------------------------
-- Setup (cs:1669)

local function load_monsters()
  for k = 0, 3 do
    local n, m = r8(0x5fcc + 2 * k), r8(0x5fcd + 2 * k)
    if n ~= 0 then
      local rec = res.raw(r16(0x2492 + 2 * m))           -- cs:11b8 (int 65h ah=11: stored)
      if rec then mem.write(MREC + 0x40 * k, rec:sub(1, 0x40)) end
      w8(0xb62 + k, m)
      if G.monbook then G.monbook.met(m) end              -- monster book (monbook.lua)
    end
  end
  -- cs:11ec: enemy units 8.. per group, first 0x26 bytes of the record
  local i = 8
  for k = 0, 3 do
    local n = r8(0x5fcc + 2 * k)
    for _ = 1, n do
      if i > 15 then break end
      local u = unit(i)
      mem.write(u, mem.read(MREC + 0x40 * k, 0x26))
      w16(u + 0x26, 0)
      w8(u + 0x28, 4)
      w8(u + 0x29, k)
      for o = 0x2a, 0x49, 2 do w16(u + o, 0) end
      i = i + 1
    end
  end
  for j = i, 15 do w16(unit(j) + 0x26, 0); w8(unit(j) + 0x28, 0) end
  for j = 4, 7 do w16(unit(j) + 0x26, 0); w8(unit(j) + 0x28, 0) end
end

-- Positions of the enemies: script battle = the scene objects from obj on (cs:12f9),
-- random = the screen's placement block (cs:133b): map segment +0x5000 + block * 18,
-- words 1..8: x = w & 31, y = (w >> 5) & 15, z = w >> 9 on the screen.
-- Cells 6..9 steps from the leader, two columns apart.
local function open_cells(hero)
  local cx, cy = r8(0), r8(1)
  local key = function(x, y) return x * 256 + y end
  local seen = { [key(r8(hero), r8(hero + 1))] = true }
  local list, out, used = { { r8(hero), r8(hero + 1), r8(hero + 2), 0 } }, {}, {}
  local qi = 1
  while qi <= #list do
    local c = list[qi]; qi = qi + 1
    if c[4] >= 6 and c[4] <= 9 and not used[key(c[1], c[2])] then
      out[#out + 1] = c
      for dx = -2, 2 do used[key(c[1] + dx, c[2])] = true end
    end
    if c[4] < 9 then
      for d = 0, 6, 2 do
        local nx, ny, nz = field.probe_step(hero, c[1], c[2], c[3], d)
        if nx and nx >= cx and nx <= cx + 30 and ny >= cy + 1 and ny <= cy + 15 and not seen[key(nx, ny)] then
          seen[key(nx, ny)] = true
          list[#list + 1] = { nx, ny, nz, c[4] + 1 }
        end
      end
    end
  end
  return out
end

local function place_enemies(scene_objs, from)
  local hero = B.hero
  local cx, cy = r8(0), r8(1)
  local block
  if not from then
    local idx = ((r8(hero + 1) >> 4) * 4 + ((r8(hero) & 0x60) >> 5)) * 4 + (((r8(hero + 3) ~ 4) & 7) >> 1)
    block = r8(0x2b82 + idx)
  end
  local k = 0
  local free
  for i = 8, 15 do
    local u = unit(i)
    if present(u) then
      local o = new_object()
      local x, y, z, d, f
      if from then
        local src = scene_objs[from + k]
        if src then
          x, y, z = src:byte(1), src:byte(2), src:byte(3)
          d, f = src:byte(4), src:byte(5)
          -- cs:132e: the scene object stands in for the enemy and is put away (+C bit
          -- 80) for good, whatever the outcome
          local a = 0x20 + 16 * (from + k)
          B.taken = B.taken or {}
          B.taken[#B.taken + 1] = a
          w8(a + 0xc, r8(a + 0xc) | 0x80)
        end
      end
      if not x and block and block ~= 0xff then
        local w = scene.map16(0x5002 + 18 * block + 2 * k)
        if w ~= 0 then
          x, y, z = cx + (w & 31), cy + ((w >> 5) & 15), w >> 9
          d = (r8(hero + 3) ~ 4) & 7
          f = r8(hero + 4) ~ 4
        end
      end
      if not x then                     -- no placement (test battles): ground the leader can walk to
        free = free or open_cells(hero)
        local c = table.remove(free, 1)
        if c then x, y, z = c[1], c[2], c[3] else x, y, z = r8(hero), r8(hero + 1), r8(hero + 2) end
        d = x > r8(hero) and 0 or 4; f = d
      end
      w8(o, x); w8(o + 1, y); w8(o + 2, z); w8(o + 3, d)
      w8(o + 4, f & 0xff); w8(o + 5, r8(0x2518 + r8(u + 0x29)))
      w8(o + 0xc, 1)
      w16(u + 0x26, o)
      field.update_ground(o)
      k = k + 1
    end
  end
end

-- cs:18d0: the members walk out of the leader along the formation scripts ds:0x26A0
-- (facing sideways) / 0x26A8 (up or down), one step per two frames.
-- The battle's objects are a table of their own in the original (ds:0x5C00, cs:12a2 / 3009)
-- and a step (cs:b949 / ba50) tests only walls and the field's objects (ds:0x20, cs:bea2):
-- the units never block one another here. Here they share the table, so the walkers pass
-- through objects (+C bit 20) until cs:1970 takes the bit off.
local function walk_out()
  local hero = B.hero
  local base = r8(hero + 3) & 2 ~= 0 and 0x26a8 or 0x26a0
  local facing = r8(hero + 3)
  local scripts = {}
  for s = 0, 3 do
    local u = unit(s)
    if present(u) and obj(u) ~= 0 then
      scripts[#scripts + 1] = { u = u, p = r16(base + 2 * r8(0x664 + s)) }
      w8(obj(u) + 0xc, r8(obj(u) + 0xc) | 0x20)
    end
  end
  for _ = 1, 24 do
    local any = false
    for _, sc in ipairs(scripts) do
      local b = r8(sc.p)
      if b < 0x80 then
        any = true
        local o = obj(sc.u)
        if sc.wait then
          -- cs:b95f: the round after a climb (+E 1 -> 0), then the script goes on
          sc.wait = false
          sc.p = sc.p + 1
        else
          local moved = field.step(o, (b + r8(o + 3)) & 7, { keep_face = false })
          if moved and r8(o + 0xb) == 0xff then
            -- a step down: landed at once, b949 has no falling frames
            for _ = 1, 32 do if not field.fall_if_airborne(o) then break end end
            w8(o + 0xb, 0)
          end
          if moved and r8(o + 0xb) == 1 then
            -- cs:b96e / baee: blocked, but one height up goes: +E 1, the script waits a round
            w8(o + 0xb, 0)
            sc.wait = true
          else
            sc.p = sc.p + 1      -- moved, or blocked and given up at once (baee: +E 0)
          end
        end
      elseif not sc.done then
        sc.done = true
        field.set_dir(obj(sc.u), facing)
      end
    end
    frames(2)
    if not any then break end
  end
  G.screen.drop_overlay()                              -- cs:1964
  for s = 0, 3 do                                      -- cs:1970: no longer walking through
    local u = unit(s)
    if present(u) and obj(u) ~= 0 then w8(obj(u) + 0xc, r8(obj(u) + 0xc) & 0xdf) end
  end
end

local function setup(from_obj)
  B = { pisca = 0, timers = {}, result = 0, fled = {} }
  w8(0x6028, 8)                                       -- cs:27a6
  B.saved_objects = mem.read(0x20, 16 * 64)
  B.saved_count = r8(0x420)
  B.hero = HERO
  view.battle(B.saved_count)
  local scene_objs = {}
  for k = 0, B.saved_count - 1 do scene_objs[k] = mem.read(0x20 + 16 * k, 16) end

  load_monsters()
  -- cs:27c1: states cleared, starting members marked; battle setting from ds:0x9A0 + c
  for i = 0, 15 do
    local u = unit(i)
    for o = 0x3a, 0x49, 2 do w16(u + o, 0) end
    if i < 4 and present(u) then
      w8(u + 0x3a, 0x10)
      w8(u + 0x3c, r8(0x290c + r8(0x9a0 + r8(u + 0x29))))
    end
  end
  for i = 9, 15 do
    local u = unit(i)
    if present(u) and r8(u + 0x1f) & 2 ~= 0 then w16(u + 0x48, unit(8)) end
  end

  -- objects: the scene's stay on the field (drawn by cs:88d2 -> 87f1 over ds:0x20, moved
  -- by cs:b10a every frame) and the battle's follow them (the original's own table
  -- ds:0x5C00, cleared by cs:1429); the leader is the first unit, the members start on
  -- him hidden (cs:13d3), the enemies on their places
  local hero = HERO
  w8(hero + 0xc, 0x21)                                -- cs:12d6: the others walk through him
  w8(hero + 0xd, 0); w8(hero + 0xe, 0); w8(hero + 0xf, 0)     -- cs:12d1: a unit, not the field's way bits
  for s = 0, 3 do
    local u = unit(s)
    if present(u) then
      if s == 0 then w16(u + 0x26, hero)
      else
        local o = new_object()
        mem.write(o, mem.read(hero, 16))
        w8(o + 5, r8(0x251c + s - 1))
        w8(o + 0xc, 0x01 | 0x02)
        w8(o + 0xd, 0)
        w16(u + 0x26, o)
      end
    end
  end
  place_enemies(scene_objs, from_obj)

  -- sprites (cs:143b / 146e / 8029)
  for s = 0, 3 do
    local u = unit(s)
    if present(u) then scene.load_sheet(r16(0x25fa + 2 * r8(u + 0x29)), r8(obj(u) + 5), 4) end
  end
  for k = 0, 3 do
    if r8(0x5fcc + 2 * k) ~= 0 then scene.load_sheet(r16(MREC + 0x40 * k + 0x26), r8(0x2518 + k), 4) end
  end
  scene.load_frames(0xc022, 0x18, 4)
  scene.load_frames(0xc023, 0x1c, 4)
  -- cs:14a4: each member's spirit sheet (ds:0x2523: DATA12 #29 #31 #32 #30 by the
  -- school's class 2..5, #33 for the art 70 Dami) into its bank ds:0x251F (18 04 1C 20)
  for s = 0, 3 do
    local u = unit(s)
    if present(u) then
      local k = r8(u + 0x14) == 0x46 and 6 or spell_class(r8(u + 0x12))
      if k >= 2 then scene.load_sheet(r16(0x2523 + 2 * (k - 2)), r8(0x251f + s), 4) end
    end
  end
  scene.load_sheet(0xc024, 0x30, 15)                  -- cs:16b1: DATA12 #36, effect objects

  if G.trace then M.dump() end
  BU.reset()
  BU.clear_effects()
  FX4.clear()
  BU.clear_gauges()
end

-- cs:16d3 .. 2809: the members appear and walk out on the field screen as it is; then
-- cs:2778 puts up the strip (cs:9ce4) and the battle panel (cs:9cff) and shows them
-- with one frame (cs:2809..2811) before the first turn.
local function start()
  for s = 1, 3 do                                      -- cs:18ae
    local u = unit(s)
    if present(u) then w8(obj(u) + 0xc, r8(obj(u) + 0xc) & ~0x02 & 0xff) end
  end
  if G.trace then G.log(string.format("battle: walk out (frame %d)", G.frame_no)) end
  walk_out()                                           -- cs:18d0
  for i = 0, 15 do                                     -- cs:395e: the fallen lie with their mark
    local u = unit(i)
    local o = obj(u)
    if present(u) and dead(u) and o ~= 0 then
      w8(o + 4, 0xdf)
      w8(o + 0xc, r8(o + 0xc) | 0x24)
      BU.effect(0, o)
    end
  end
  if G.trace then G.log(string.format("battle: panel (frame %d)", G.frame_no)) end
  G.strip = "DATA12#7"
  G.text.battle_panel()
  BU.status(nil)
  B.hp_bars = true                     -- 신4 style HP bars from here (draw_hp_bars)
  frames(1)
end

local function finish()
  -- cs:198d: units back to the records, sprites and objects of the scene again
  for i = 0, 3 do
    local u = unit(i)
    if present(u) then
      w8(u + 0x3a, 0)
      w8(u + 0x3b, 0)
      for o = 0x2a, 0x38, 2 do w16(u + o, 0) end
    end
  end
  for i = 4, 7 do w8(unit(i) + 0x28, 0); w16(unit(i) + 0x26, 0) end
  -- the leader is back where the battle was met (his field object was kept apart, cs:16bd);
  -- the scene's people are where their behaviour took them meanwhile
  mem.write(HERO, B.saved_objects:sub(1, 16))
  for _, a in ipairs(B.taken or {}) do w8(a + 0xc, r8(a + 0xc) | 0x80) end
  view.battle(nil)
  view.cut()                       -- shown at once where the battle was met, no glide
  w8(0x420, B.saved_count)
  field.update_ground(HERO)
  G.party.sync()
  scene.reload_sprites()
  G.strip = nil
  popups = {}
  BU.clear_effects()
  FX4.clear()
  BU.clear_gauges()
  BU.reset()
  view.range(nil)
  w8(0x5fd4, 0)
  G.text.status_panel()
  G.screen.mark_all()
  B = nil
end

-- ---------------------------------------------------------------------------------------
-- Main loop (cs:2778)

local function all_down(lo, hi)
  for i = lo, hi do
    local u = unit(i)
    if present(u) and not dead(u) and not gone(u) then return false end
  end
  return true
end

local function after_turn()
  -- cs:3259: each level up shows effect object 0C with effect 0 (cs:3280 -> 3adc)
  for s = 0, 3 do
    local u = unit(s)
    if side(u) == 1 then
      while fm.check_level(u) do
        colour_seq(u, 0x2805)                                        -- cs:326c
        play_on(u, 0xc, 0, 5)
        say(F("%s의 레벨이 올랐다. (무술 %d / 마법 %d)", name_of(u), r8(u), r8(u + 1)))
      end
    end
  end
  fm.level_absent()                     -- 경험치 공유 전원: those not in the party, in their records
end

local function run_battle()
  setup_speed()
  local names = {}
  for k = 0, 3 do
    local n = r8(0x5fcc + 2 * k)
    if n ~= 0 then
      for i = 8, 15 do
        local u = unit(i)
        if present(u) and r8(u + 0x29) == k then names[#names + 1] = n > 1 and F("%s %d마리", name_of(u), n) or name_of(u) break end
      end
    end
  end
  say(F("%s^이 나타났다.", table.concat(names, K(", "))))
  G.keys.take_cancel()
  while true do
    -- cs:3cb9 (each pass of the loop, cs:2817): with cancel held, the settings window
    -- (cs:565c, al 1) as the command 설정 opens it, so a member on AI can be set back
    -- (remaster: also a tap since the last pass, G.keys.take_cancel)
    if G.keys.cancel_held() or G.keys.take_cancel() then
      fm.battle_settings()
      G.keys.take_cancel()
      ui.clear()
      G.text.battle_panel()
      BU.status(nil)
    end
    local u = next_unit()
    if G.trace then G.log(string.format("battle: turn of unit %d (round %d, frame %d)", (u - UNITS) // USIZE, B.round, G.frame_no)) end
    local skip = dead(u) or gone(u) or r8(u + 0x13) & 0xc0 ~= 0 or r8(u + 0x3a) & 0x23 ~= 0
      or (side(u) ~= 1 and r8(u + 0x3b) & 8 ~= 0)
    if not skip then
      B.current = u
      local manual = side(u) == 1 and r8(u + 0x3c) & 0x80 == 0 and r8(u + 0x3b) & 0x10 == 0
        and not M.all_auto
      if manual then
        if player_turn(u) == "ai" then manual = false end
        G.keys.take_cancel()                         -- cancels of its own menus
      end
      if not manual then
        show_status(u)                                -- cs:2839
        ai_turn(u)
      end
      B.current = nil
      if G.trace then trace_place(u) end
      after_turn()
      wait_beaten()                                   -- cs:2848
      frames(4)
    end
    if all_down(8, 15) then B.result = 1 break end
    if all_down(0, 3) then
      B.result = B.retreated and 3 or 2
      for s = 0, 3 do
        local x = unit(s)
        if present(x) and not dead(x) then B.result = 3 end
      end
      break
    end
  end
end

-- Results (cs:16ec .. 17fb). cs:2887 / 2894: the party rows again and 0x90 ticks. Won:
-- the Pisca of the beaten enemies (cs:3bc1) into the battle Pisca dword ds:0x654 (at most
-- 999999), the window ds:0x1CB6 at VRAM 0x259C with "%3D 피스카를 얻었다" (ds:0x1686) and
-- effect 2A, until a key or 0x78 ticks; the battle's music goes on. Wiped out (cs:1841):
-- song 0xC081, the window at 0x259D with ds:0x268D (GAME OVER), 0x3C ticks then a key,
-- music stopped (cs:188b / 1894).
local function wait_ticks(n, key)
  local f = 0
  while f * 5 < n do
    frame()
    f = f + 1
    if key and ui.key(true) & 0x6f ~= 0 then return end
  end
end

-- weak: an encounter won at once (약한 적 즉시 처리, below): its own line in the same
-- window, "약한 적을 물리쳤다. N 피스카", the amount in full.
local function rewards(weak)
  for i = 8, 15 do
    local u = unit(i)
    if present(u) and dead(u) then
      local l = max_level(u) + 9
      B.pisca = B.pisca + l * l // 70
    end
  end
  local p = math.floor(B.pisca * M.pisca_rate)
  if p > 0 then
    local cur = r16(0x654) | r16(0x656) << 16
    cur = math.min(cur + p, 999999)
    w16(0x654, cur & 0xffff); w16(0x656, cur >> 16)
    local saved, field_list
    if weak then
      -- the text through the scratch place of ui.print_string (put back after), the
      -- window centred where the original's stands (row 120, byte 28 for width 22). The
      -- battle's own list (BU.banner) shows only under the battle panel, which a battle
      -- won at once never opens: the window goes into the field's list for the wait, the
      -- status panel stays.
      if G.text.panel() ~= "status" then G.text.status_panel() end
      local s = F("약한 적을 물리쳤다. %s 피스카", p)
      saved = mem.read(WEAK_TEXT, #s + 1)
      mem.write(WEAK_TEXT, s .. "\0")
      w16(0x1cb6, 120 * 80 + 39 - (#s + 2) // 2); w8(0x1cb8, #s + 2); w8(0x1cb9, 1)
      w16(0x1cbd, WEAK_TEXT)
      field_list = ui.swap_list({})
      ui.swap_list({ table.unpack(field_list) })
      ui.draw_info(0x1cb6)
    else
      w16(0x169a, math.min(p, 0xffff))
      -- "%3D" shows the last three digits only; with pisca_rate the amount can be longer,
      -- so the message (ds:0x1686 as shown) goes with a wider field, and its argument, to
      -- the scratch place of ui.print_string (the window has room).
      local digits = #tostring(math.min(p, 0xffff))
      local text = 0x1686
      if digits > 3 then
        local fmt = require("lang").ds_string(0x1686):gsub("%%3D", "%%" .. digits .. "D", 1)
        saved = mem.read(WEAK_TEXT, #fmt + 3)
        mem.write(WEAK_TEXT, fmt .. "\0" .. string.pack("<I2", math.min(p, 0xffff)))
        text = WEAK_TEXT
      end
      BU.banner(0x259c, 0x16, text)
    end
    sound.effect(0x2a)                                -- cs:174a
    ui.wait_release()
    wait_ticks(0x78, true)
    if field_list then ui.swap_list(field_list) end
    if saved then mem.write(WEAK_TEXT, saved) end
  end
end

-- Battle with the reserved groups (ds:0x5FCC). from_obj = first scene object standing in
-- for the enemies (op 30 / 5b), nil = random encounter. Returns ds:0x1F.
-- cs:1669: the enemies are placed and the field's people put away as soon as the
-- encounter is known. Entering a room (cs:842b) this comes before the room's scroll, so
-- the enemies scroll in with the screen; the fight itself (cs:16d3) starts after it.
-- 약한 적 즉시 처리 (G.weak_skip, lua/playopts.lua; not in the original): a random
-- encounter (no scene object for the enemies: the battles of op 30 / 5b, bosses and
-- events, never) whose enemies' highest level (martial or magic, the larger) is WEAK_GAP
-- or more under the lowest level of the party members (beaten ones too) is placed as usual, then
-- every enemy is beaten at once (the original's beaten turn / fade), with experience,
-- level ups, Pisca and the monster book as if fought; no walk out, no battle panel, the
-- field music goes on.
M.WEAK_GAP = 10

local function weak_encounter()
  local top
  for k = 0, 3 do
    local n, m = r8(0x5fcc + 2 * k), r8(0x5fcd + 2 * k)
    if n ~= 0 then
      local rec = res.raw(r16(0x2492 + 2 * m))
      if not rec then return false end
      top = math.max(top or 0, rec:byte(1), rec:byte(2))
    end
  end
  local low
  for s = 0, 3 do
    local u = unit(s)
    if side(u) == 1 then low = math.min(low or 255, max_level(u)) end
  end
  return top ~= nil and low ~= nil and low >= top + M.WEAK_GAP
end

-- Experience of an encounter won at once: each enemy's max HP as damage dealt by the
-- party member of the highest level, half of it martial and half magic (cs:322e at that
-- level each), with the experience multiplier and shared experience as in a fight; no
-- magic experience to a member of magic level 0, the share still goes to the others.
local function weak_exp()
  local r, best
  for s = 0, 3 do
    local u = unit(s)
    if side(u) == 1 and not dead(u) and (not best or max_level(u) > best) then r, best = u, max_level(u) end
  end
  if not r then return end
  local parts = {}                                  -- { hp half, (enemy level + 9)^2 }
  for i = 8, 15 do
    local u = unit(i)
    if present(u) and side(u) == 4 then
      local hp, lt = r16(u + 2), max_level(u) + 9
      parts[#parts + 1] = { hp / 2, lt * lt }
    end
  end
  for _, magic in ipairs({ false, true }) do
    local function exp_at(l)
      local v = 0
      for _, p in ipairs(parts) do v = v + p[1] * 11 * p[2] / (l + 9) ^ 3 end
      return v
    end
    local lv = magic and r8(r + 1) or r8(r)
    local v = (magic and lv == 0) and 0 or math.floor(exp_at(lv))
    give_exp(r, v, magic, exp_at)
  end
end

local function quick_win()
  B.current = nil
  local messages = M.messages              -- all at once: no "…는 쓰러졌다." one by one
  M.messages = false
  for i = 8, 15 do
    local u = unit(i)
    if active(u) and side(u) == 4 then kill(u) end
  end
  M.messages = messages
  wait_beaten()
  weak_exp()
  after_turn()
  return 1
end

function M.prepare(from_obj)
  if B or r8(0x5fd4) == 0 then return end
  local weak = not from_obj and G.weak_skip and weak_encounter()
  if not weak then sound.prepare(r16(0x65a)) end  -- cs:166c
  setup(from_obj)
  B.weak = weak
  if G.trace then G.log(string.format("battle: enemies placed (frame %d)", G.frame_no)) end
end

-- cs:19ef, after a retreat: the leader stands where the last member to flee left the
-- field (its place off the edge less ds:0x26CF[d], i.e. the edge cell; facing d). An exit
-- of the scene under that edge's key (ds:0x26D7, cs:c751 / c578 with the leader copy at
-- ds:0xB02) runs as if walked into. In a scene of rooms the party goes on into the next
-- room that way (cs:825b): the edge's effect closes the window, the place in the room is
-- kept (x & 31, y & 15), the height changes by the two rooms' edge cells, and the room is
-- entered (cs:c4c4: encounter roll, room script).
local function flee_position(f)
  local d = f[4]
  local x = (f[1] - s8(r8(0x26cf + d))) & 0xff
  local y = (f[2] - s8(r8(0x26d0 + d))) & 0xff
  w8(HERO, (x + r8(0)) & 0xff); w8(HERO + 1, (y + r8(1)) & 0xff); w8(HERO + 2, f[3])
  field.set_dir(HERO, d)
  field.update_ground(HERO)
  mem.write(0xb02, mem.read(HERO, 16))
  if G.trace then G.log(string.format("battle: fled %d, leader at %d,%d,%d (camera %d,%d, flags %02x)", d, r8(HERO), r8(HERO + 1), r8(HERO + 2), r8(0), r8(1), r8(HERO + 0xc))) end
  field.examine_check(r8(0x26d7 + d // 2))
  if not G.room_based then return end
  local side = d // 2
  local rx, ry = r8(6), r8(7)
  local nrx = rx + ({ -1, 0, 1, 0 })[side + 1]
  local nry = ry + ({ 0, -1, 0, 1 })[side + 1]
  local old_screen, screen = scene.room_screen(rx, ry), scene.room_screen(nrx, nry)
  if screen < 0 then return end
  G.screen.close(d)                                   -- cs:1a42
  local zn, zo = field.edge_z(screen, side ~ 2), field.edge_z(old_screen, side)
  if zn and zo then w8(HERO + 2, (r8(HERO + 2) + zn - zo) & 0xff) end
  G.set_room(nrx, nry)
  -- cs:1a5d: the place in the new room is that of the last member off the edge (ds:0x5C00,
  -- beyond the edge), so it wraps to the side of the new room the party comes in by
  w8(HERO, (f[1] & 31) + r8(0)); w8(HERO + 1, (f[2] & 15) + r8(1))
  field.update_ground(HERO)
  view.cut()
  G.screen.mark_all()
  if G.trace then G.log(string.format("battle: into room %d,%d, leader at %d,%d,%d", nrx, nry, r8(HERO), r8(HERO + 1), r8(HERO + 2))) end
  G.enter_room()                                      -- cs:1a7f
end

-- After GAME OVER (remaster; the original ends the program): 다시 싸운다 = the same battle
-- from its start, 자동 저장에서 계속한다 (only when there is one of this play, save.lua
-- has_auto), 시작 메뉴로. Cancel does nothing.
local DEFEAT = 0xfe00                    -- menu descriptor (ui.lua), own text

local function defeat_menu()
  local rows, what = { "다시 싸운다" }, { "retry" }
  if G.save.has_auto() then
    rows[2], what[2] = "자동 저장에서 계속한다", "autosave"
  end
  rows[#rows + 1], what[#what + 1] = "시작 메뉴로", "title"
  local width = 0
  for i, t in ipairs(rows) do
    rows[i] = K(t)
    width = math.max(width, #rows[i])
  end
  width = width + 4
  -- in the middle under the GAME OVER window, the cursor on the first row
  local off = 172 * 80 + (80 - (width + 2)) // 2
  mem.write(DEFEAT, string.pack("<I2BBBBI2I2I2I2I2BBB", off, width, #rows, 0, 0x23, 0, 0, 0, 0, 0, 0, 0, 0)
    .. "\x17" .. table.concat(rows, "\1\x17") .. "\0")
  local under = ui.save_area(off, width, #rows)
  local k = ui.run(DEFEAT)
  ui.restore_area(under)
  return what[k + 1]
end

-- The state a battle starts from, taken with its enemies placed (M.prepare) and before the
-- first step: the saved block with the field's objects as they were before the enemies, the
-- party's units, the monster groups, the flag of op 5b, the books a battle writes in.
-- Returns the function that puts it back after finish(). The tactics (ds:0x9A0 + character)
-- stay as set during the battle, and so do the random numbers (G.random): the battle does
-- not go the same way again.
local TACTICS, CHARACTERS = 0x9a0, 13
local function battle_start()
  local s = mem.read(0, 0xb00)
  local state = s:sub(1, 0x20) .. B.saved_objects .. string.char(B.saved_count) .. s:sub(0x422)
  local units = mem.read(UNITS, 4 * USIZE)
  local groups, flag = mem.read(0x5fcc, 9), r8(0x1f6b)
  local books = require("sidecar").keep({ MONS = true, MAGI = true })
  return function()
    local tactics = mem.read(TACTICS, CHARACTERS)
    mem.write(0, state)
    mem.write(TACTICS, tactics)
    mem.write(UNITS, units)
    mem.write(0x5fcc, groups)
    w8(0x1f6b, flag)
    books()
  end
end

-- cs:16da .. 1894: the battle with the enemies placed; a lost one again as often as the
-- player wants. Returns 1 or 3.
local function fight(from_obj)
  while true do
    local restore = battle_start()
    sound.start()  -- cs:16da
    start()
    run_battle()
    if B.result ~= 2 then return B.result end
    w8(0x1f, 2)
    BU.status(nil)                                    -- cs:2894
    wait_ticks(0x90)
    sound.bgm(0xc081)                                 -- cs:1841
    BU.banner(0x259d, 0x14, 0x268d)
    say(K("파티는 전멸했다..."))
    wait_ticks(0x3c)
    ui.wait_release()
    local choice = defeat_menu()
    if G.trace then G.log(string.format("battle: lost, %s (frame %d)", choice, G.frame_no)) end
    sound.stop()                                      -- cs:188b / 1894
    if choice ~= "retry" then
      w8(0x1f6b, 0)
      finish()
      error(choice == "autosave" and G.TO_AUTOSAVE or G.GAME_OVER, 0)
    end
    B.hp_bars = false                                 -- not over the closing field
    G.screen.close(8)
    finish()
    restore()
    sound.reset()                                     -- the battle's music from its start
    M.prepare(from_obj)
    view.fill("shown", 0)
    G.screen.draw_field()
    G.screen.open(8)
    view.flip()
  end
end

function M.run(from_obj)
  if r8(0x5fd4) == 0 then return r8(0x1f) end
  M.prepare(from_obj)
  local weak = B.weak
  local result
  if weak then
    result = quick_win()
  else
    result = fight(from_obj)
  end
  w8(0x1f, result)
  if not weak then
    BU.status(nil)                                    -- cs:2894
    wait_ticks(0x90)
  end
  if result == 1 then
    rewards(weak)
    w16(0x68c, 0)
    if r8(0x1f6b) ~= 0 then G.vm.set_flag(r16(0x884c), true) end
  elseif result == 3 then
    say(K("전투에서 벗어났다."))
  end
  w8(0x1f6b, 0)
  -- cs:1771 .. 17f5: the battle field closes (after a retreat: the leader is placed by
  -- cs:19ef instead), the field music, the window filled with [B12], 0x1C ticks, the field
  -- drawn with the window black and opened with effect [6028] (8 = dissolve, a retreat:
  -- the wipe of its edge), unless op 5b cleared ds:0x169C (cs:cb8c): then it is shown at
  -- once. A battle met in the room fled into (cs:180b) is set up instead of the music and
  -- the wait.
  local fx = r8(0x6028)
  local flee = result == 3 and B.flee
  local show_open = r8(0x169c) ~= 0
  w8(0x169c, 1)
  B.hp_bars = false                                   -- not over the closing field
  if result ~= 3 then G.screen.close(fx) end         -- cs:17a6
  finish()
  if flee then flee_position(flee) end               -- cs:17fc
  local again = r8(0x5fd4) ~= 0
  if not again then sound.bgm(r16(0x10)) end         -- cs:17b1
  view.fill("shown", r8(0xb12))                       -- cs:9bea
  if not again then G.wait_ticks_partial(0x1c) end   -- cs:17ac / 7c48
  view.fill("shown", 0)                               -- cs:e758
  G.screen.draw_field()
  if show_open then G.screen.open(fx) end             -- cs:e671
  view.flip()
  return result
end

-- cs:15ce, on entering a room (cs:c4c4): the room record (map segment +0x53A8 + room*10)
-- +1 rate step (ds:0x2682 %), +2..+9 groups; out of 100 (200 when walking up or down);
-- the room the party fled from (ds:0x68C scene, 0x68E room) always fights.
-- encounters=0 (lantern.ini) leaves out the roll; battles of the scripts stay.
function M.roll_encounter()
  local room = r8(7) * 16 + r8(6)
  local rec = 0x53a8 + room * 10
  local total = 0
  for k = 0, 3 do
    local v = scene.map16(rec + 2 + 2 * k)
    w16(0x5fcc + 2 * k, v)
    total = total + (v & 0xff)
  end
  w8(0x5fd4, 0)
  if G.trace then
    G.log(string.format("battle: room %d,%d rate %d groups %04x %04x %04x %04x", r8(6), r8(7), scene.map16(rec) >> 8,
      r16(0x5fcc), r16(0x5fce), r16(0x5fd0), r16(0x5fd2)))
  end
  if not M.encounters then return end
  local forced = r16(0x12) == r16(0x68c) and r16(6) == r16(0x68e)
  if not forced then
    local rate = scene.map16(rec) >> 8
    local n = r8(0x23) & 2 ~= 0 and 200 or 100
    if rand(n) >= r8(0x2682 + rate) then return end
  end
  if total >= 1 and total <= 8 then w8(0x5fd4, 1) end
  w16(0x68c, r16(0x12))
  w16(0x68e, r16(6))
end

function M.active() return B ~= nil end

-- The number of the scene's own objects in a battle (the battle's follow them), nil outside.
function M.scene_count() return B and B.saved_count end

-- ---------------------------------------------------------------------------------------
-- A spell shown outside a battle (the magic book, lua/magicbook.lua; not in the original):
-- on a field of its own Alchem casts it on another Alchem, with the battle's own pictures
-- and sounds, the battle animation always on. The game (memory, scene, pages) is kept aside
-- meanwhile and put back, so nothing of it stays. The caster is unit 0; the other one unit
-- 8, of monster group 0 whose record is given Alchem's pictures, turned left to right in
-- the close-up. Values are set so that the spell always takes and beats nobody. Summoning
-- looks the same for every spirit, so a spirit stands there from the start and attacks the
-- other one, with its blow (+00) or its spell (+12); Dami, which has no turn, is summoned.

local ALCHEM = 6
-- scene, camera, the places of the caster and the other (cells of the screen), of a spirit
-- (beside: one that strikes), and where a teleport goes
local STAGE = { scene = "J#93", cam = { 32, 12 }, z = 7, caster = { 19, 11 }, other = { 8, 11 },
  spirit = { 15, 11 }, beside = { 10, 11 }, away = { 8, 11 } }

local function stage_object(o, place, d, bank)
  mem.write(o, string.rep("\0", 16))
  local x, y = STAGE.cam[1] + place[1], STAGE.cam[2] + place[2]
  w8(o, x); w8(o + 1, y); w8(o + 2, STAGE.z)
  w8(o + 3, d); w8(o + 4, d); w8(o + 5, bank)
  w8(o + 0xc, 1)
  field.update_ground(o)
end

local function attacking_spirit(sp) return r8(spell(sp) + 2) == 2 and r8(spell(sp) + 5) ~= 0x18 end

local function spell_stage(sp)
  B = { pisca = 0, timers = {}, result = 0, fled = {}, show = true, hero = HERO }
  local ef = r8(spell(sp) + 2)
  mem.write(0x660, string.char(ALCHEM, 0x80, 0x80, 0x80))
  assert(scene.load(res.id(STAGE.scene), 0))
  w8(0, STAGE.cam[1]); w8(1, STAGE.cam[2])
  w16(0x14, (r16(0x14) | 4) & ~0x400)
  w16(0x85fa, 0)
  for i = 0, 15 do mem.write(unit(i), string.rep("\0", USIZE)) end
  local c, t = unit(0), unit(8)
  mem.write(c, mem.read(0x6a0 + ALCHEM * 0x18, 0x18))
  w8(c, 0); w8(c + 1, 20)
  w16(c + 2, 200); w16(c + 4, 200); w16(c + 6, 200); w16(c + 8, 200)
  w8(c + 0xe, 40); w8(c + 0x10, 200); w8(c + 0x13, 0)
  w8(c + 0x28, 1); w8(c + 0x29, ALCHEM)
  w16(c + 0x26, HERO)
  w8(0x420, 1)
  stage_object(HERO, STAGE.caster, 0, 0)
  scene.load_sheet(r16(0x25fa), 0, 4)                    -- Irvin's: the shadows in its 4th bank
  scene.load_sheet(r16(0x25fa + 2 * ALCHEM), 0, 3)       -- (leader.lua)
  if attacking_spirit(sp) or (ef ~= 2 and ef ~= 12 and ef ~= 18) then  -- not on the caster alone
    mem.write(MREC, string.rep("\0", 0x40))
    w16(MREC + 0x26, r16(0x25fa + 2 * ALCHEM))
    w16(MREC + 0x28, r16(0x252d + 2 * ALCHEM))
    w16(MREC + 0x2a, r16(0x2547 + 2 * ALCHEM))
    mem.write(MREC + 0x2e, G.party_name(ALCHEM))
    mem.write(t, mem.read(c, 0x12))
    w16(t + 2, 999); w16(t + 4, 99); w16(t + 6, 999); w16(t + 8, 99)
    w8(t + 0xf, 20); w8(t + 0x10, 1)
    w8(t + 0x28, 4)
    local o = new_object()
    w16(t + 0x26, o)
    stage_object(o, STAGE.other, 4, r8(0x2518))
    scene.load_sheet(r16(0x25fa + 2 * ALCHEM), r8(0x2518), 4)
    -- something for the healing spells to heal
    if ef == 0 or ef == 5 then w16(t + 6, 250)
    elseif ef == 3 then w8(t + 0x13, 0x20)
    elseif ef == 4 then w8(t + 0x13, 0x40)
    elseif ef == 6 then w8(t + 0x13, 0x80); w16(t + 6, 0)
    end
  end
  view.battle(1)
  scene.load_frames(0xc022, 0x18, 4)
  scene.load_frames(0xc023, 0x1c, 4)
  if ef == 2 then                                        -- cs:14a4, by the spell itself
    local k = sp == 0x46 and 6 or spell_class(sp)
    scene.load_sheet(r16(0x2523 + 2 * (k - 2)), r8(0x251f), 4)
  end
  scene.load_sheet(0xc024, 0x30, 15)
  BU.reset()
  BU.clear_effects()
  FX4.clear()
  BU.clear_gauges()
  if present(t) and dead(t) then
    local o = obj(t)
    w8(o + 4, 0xdf)
    w8(o + 0xc, r8(o + 0xc) | 0x24)
    BU.effect(0, o)
  end
  G.strip = "DATA12#7"
  G.text.battle_panel()
  BU.status(nil)
  B.hp_bars = true
  setup_speed()
  B.current = c
  BU.gauges(c, present(t) and t or nil)
  G.screen.mark_all()
end

-- The spirit of spell sp and its attack on t.
local function spirit_show(c, sp, t)
  local s, o = summon_unit(c, r8(spell(sp) + 5), r8(0x271e))
  local strikes = r8(s) ~= 0
  local at = strikes and STAGE.beside or STAGE.spirit
  w8(o, STAGE.cam[1] + at[1]); w8(o + 1, STAGE.cam[2] + at[2])
  w8(o + 0xc, 1); w8(o + 0xd, 1)
  field.update_ground(o)
  spirit_power(c, s)
  w8(t + 0xc, math.max(eff(s)[2] * 4 // 5, 1))           -- hit always, a critical now and then
  w8(t + 0xf, 99)
  face(s, t)
  BU.gauges(s, t)
  frames(12)
  if strikes then strike(s, t) else cast(s, r8(s + 0x12), { t }) end
end

local function spell_show(sp)
  spell_stage(sp)
  local c, t = unit(0), unit(8)
  if attacking_spirit(sp) then
    spirit_show(c, sp, t)
    frames(24)
    return
  end
  frames(12)
  local ef = r8(spell(sp) + 2)
  if ef == 2 then
    local s, o = summon_unit(c, r8(spell(sp) + 5), r8(0x271e))
    w8(o, STAGE.cam[1] + STAGE.spirit[1]); w8(o + 1, STAGE.cam[2] + STAGE.spirit[2])
    w8(o + 0xc, 0x28); w8(o + 0xd, 0x10)
    summon_finish(c, s, o)
    w8(o + 0xd, 1); w8(o + 0xc, 1)
  elseif ef == 18 then
    teleport_to(c, sp, string.char(STAGE.cam[1] + STAGE.away[1], STAGE.cam[2] + STAGE.away[2], STAGE.z, 0))
  else
    cast(c, sp, present(t) and { t } or { c })
  end
  frames(STATUS[ef] and 48 or 24)                        -- a state shows for a while
end

-- Returns when it is over or a key (decide / cancel) ends it.
function M.show_spell(sp)
  if B then return end
  local title, strip = G.title, G.strip
  local screen_back = G.screen.stash()
  local list = ui.swap_list({})
  scene.stash()
  G.title = false
  local co = coroutine.create(spell_show)
  local ok, err
  while true do
    ok, err = coroutine.resume(co, sp)
    if not ok or coroutine.status(co) == "dead" then break end
    coroutine.yield()
    if G.keys.confirm() or G.keys.cancel() then break end
  end
  coroutine.close(co)
  BA.stop()
  B = nil
  popups, hp_marks = {}, {}
  BU.clear_effects()
  FX4.clear()
  BU.clear_gauges()
  BU.reset()
  G.text.status_panel()
  scene.unstash()
  screen_back()
  ui.swap_list(list)
  G.title, G.strip = title, strip
  if not ok then error(err, 0) end
end

function M.dump()
  for i = 0, 15 do
    local u = unit(i)
    if present(u) then
      local h = {}
      for k = 0, 0x3c do h[#h + 1] = string.format("%02x", r8(u + k)) end
      G.log(string.format("unit %2d: %s", i, table.concat(h, " ")))
    end
  end
  for k = 0, 3 do
    local h = {}
    for j = 0, 0x3f do h[#h + 1] = string.format("%02x", r8(MREC + 0x40 * k + j)) end
    G.log(string.format("group %d: %s", k, table.concat(h, " ")))
  end
  G.dump_objects()
end

return M
