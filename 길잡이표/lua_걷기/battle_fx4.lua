-- 신4 graphics: the state effects on the battle field drawn as the Windows remake draws them,
-- in place of the original's (remaster option, with the graphics switch, gfxswitch.lua).
-- With the original graphics the original's effects show (battle.lua STATE_EFFECT and the
-- state colours); switching (F9) changes them over at the next frame.
--
-- The pictures are poses of the sprite pack model of the effect sheet DATA12 #36
-- (BATTLE_FX, 구4_도구/신4_스프라이트팩/battle_fx_model.py): BATTLE.DAT 267/268 (buff rings
-- and orbs, red / blue / cyan), 269/270 (status clouds and colours, sleep clouds and zzz),
-- 271/272 (dash ring), 317/318 (anti-magic ring and crescents). Without that model (an older
-- pack) the original's effects stay.
--
-- What 신4 shows (ED4_XP.exe; 신4 ticks are 1/60 s, here frames of 1/24 s count 2.5 ticks):
--   buff (44a040): on the target its ring, frames base..base+7, 5 ticks each (43da80); then,
--     while the state lasts, orbs going round: frame base+8 + (n & 7), n + 1 every 4 ticks,
--     frames 8..11 in front of the unit (depth + 5), 12..15 behind it (depth - 5).
--     anti-magic 317/318 base 0 (yellow; its frames 12..15 are empty), 임팩트 268 base 0
--     (red), 매직 쉴드 268 base 0x20 (cyan). 대쉬 271/272: the ring only (44a040 with no orbs,
--     the object hidden after it, 442680).
--   status (441e70): clouds on the target, frames base+1..base+4, 6 ticks each, going up 32
--     pixels in those 24 ticks (43caa0: the object's drawing shift); then, while the
--     state lasts, the unit drawn with the colour frame `base` laid over its figure at 20/32
--     (441d80 -> 4357b0, view.tint). 슬로우 base 0 (white), 바인드 0x10 (black), 사일런스 0x18
--     (purple), 컨퓨전 0x20 (orange). One colour at a time: the slow one only when none of the
--     others applies (441d80); else the state that came last.
--   sleep (447d20): clouds 0x28..0x2e, 4 ticks each, going up the same way until the last;
--     then zzz 0x30..0x33, one every 12 ticks, at the height the clouds reached: over the head.
-- The original's states paired with them: 안티매직 -> anti-magic, 헤이즈 -> 임팩트 (red),
-- 매직실드 -> 매직 쉴드 (cyan), 미스트 -> 슬로우 (white), 바인드, 사일러스 -> 사일런스,
-- 컨퓨젼 -> 컨퓨전, 슬립 -> sleep, 대쉬 -> 대쉬.

local BU = require("battle_ui")
local r8, w8 = mem.r8, mem.w8

local M = {}
local G
function M.init(game) G = game end

local P_RED, P_CYAN, P_STATUS, P_DASH, P_ANTI = 0, 32, 64, 128, 144   -- first pose of each picture

-- kind = { field, bit, what, pose base }
local KINDS = {
  antimagic = { 0x3b, 0x80, "buff", P_ANTI },
  haste = { 0x3b, 0x02, "buff", P_RED },
  shield = { 0x3b, 0x40, "buff", P_CYAN },
  mist = { 0x3b, 0x20, "status", P_STATUS + 0x00 },
  bind = { 0x3a, 0x02, "status", P_STATUS + 0x10 },
  silence = { 0x3a, 0x04, "status", P_STATUS + 0x18 },
  confusion = { 0x3b, 0x10, "status", P_STATUS + 0x20 },
  sleep = { 0x3a, 0x01, "sleep", P_STATUS + 0x28 },
}
local ORDER = { "antimagic", "haste", "shield", "mist", "bind", "silence", "confusion", "sleep" }
-- the original's effect objects of these states (battle.lua STATE_EFFECT), hidden meanwhile
local OLD_TYPES = { 4, 6, 8, 0xe }

local units = {}          -- unit -> { [kind] = { o =, start = frame | nil, at = frame } }
local started = {}        -- unit -> { [kind] = frame }: states begun while the 신4 effects show
local on = false          -- 신4 effects shown (last sync)

local function num(o) return (o - 0x20) // 16 end
local function ticks_since(f) return (G.frame_no - f) * 5 // 2 end

local function wanted() return engine.graphics().sprites end

-- Whether the 신4 effects show now (also for battle.lua's state colours).
function M.on() return on end

-- A state of unit u begins (battle.lua set_state, silence): its ring or clouds play first.
function M.begin(u, kind)
  if not wanted() then return end
  started[u] = started[u] or {}
  started[u][kind] = G.frame_no
end

-- Whether the effect object of entry e is still that one (taken away with its owner, the
-- slot may hold another effect by now).
local function mine(e) return BU.record(e.o) == e.rec end

local function drop(u, kind)
  local e = units[u] and units[u][kind]
  if not e then return end
  if mine(e) then BU.remove(e.o) end
  units[u][kind] = nil
end

local function drop_all(u)
  if not units[u] then return end
  for k in pairs(units[u]) do drop(u, k) end
end

-- Pose `p` on the effect object (or hidden with p = nil); tint = object number to lay it over,
-- lift = pixels higher.
local function show(o, p, front, tint, lift)
  local k = num(o)
  if not p then
    w8(o + 0xc, 0x22)
    view.pose(k, -1)
    view.tint(k, -1)
    return
  end
  view.pose(k, p, lift or 0)
  view.tint(k, tint or -1)
  BU.front(o, front)
  w8(o + 0xc, 0x20)
end

-- How far the clouds have gone up `t` ticks after they began (441f4c, 447ede: t * 32 / 24
-- while t < 24, then as it was).
local function risen(t) return math.min(t, 23) * 32 // 24 end

-- The picture of a kind at `t` ticks after it began (intro = the time of the ring / clouds,
-- nil when it began before the 신4 effects were on): pose, in front, laid over the unit, lift.
local function picture(d, e, t, colour)
  local base = d[4]
  if d[3] == "buff" then
    if e.start and t < 40 then return base + t // 5, true end
    local n = ((e.start and (t - 40) or t) // 4 + 1) & 7
    return base + 8 + n, n < 4
  elseif d[3] == "status" then
    if e.start and t < 24 then return base + 1 + t // 6, true, false, risen(t) end
    if colour then return base, true, true end
    return nil
  else                                                                 -- sleep
    if e.start and t < 28 then return base + t // 4, true, false, risen(t) end
    local n = ((e.start and (t - 28) or t) // 12) & 3
    return base + 8 + n, true, false, risen(24)
  end
end

-- Once a frame (battle.lua animate): the effects of the units `list` (unit -> object or 0)
-- brought in line with their states and the graphics.
function M.sync(list)
  local want = wanted()
  for u, o in pairs(list) do
    local alive = o ~= 0 and r8(u + 0x28) ~= 0 and r8(u + 0x13) & 0x80 == 0 and r8(u + 0x3a) & 0x20 == 0
    if not want or not alive then
      drop_all(u)
      started[u] = nil
    else
      units[u] = units[u] or {}
      local have = units[u]
      -- the colour over the unit: the last status begun, slow only without another
      local colour, latest = nil, -math.huge
      for _, k in ipairs(ORDER) do
        local d = KINDS[k]
        if d[3] == "status" and r8(u + d[1]) & d[2] ~= 0 then
          local at = have[k] and have[k].at or G.frame_no
          if k == "mist" then at = -1 end
          if at > latest then colour, latest = k, at end
        end
      end
      for _, k in ipairs(ORDER) do
        local d = KINDS[k]
        if r8(u + d[1]) & d[2] ~= 0 then
          local e = have[k]
          if e and not mine(e) then e = nil; have[k] = nil end
          if not e then
            local s = started[u] and started[u][k]
            local eo = BU.effect4(o, 0x100)
            if eo then
              e = { o = eo, rec = BU.record(eo), start = s, at = s or G.frame_no }
              have[k] = e
            end
          end
          if e then
            if not view.has_pose(num(e.o), d[4]) then
              want = false
              break
            end
            local t = ticks_since(e.start or 0)
            local p, front, over, lift = picture(d, e, t, colour == k)
            show(e.o, p, front, over and num(o) or nil, lift)
          end
        elseif have[k] then
          drop(u, k)
        end
        if started[u] then started[u][k] = nil end
      end
      if not want then drop_all(u); started[u] = nil end
    end
    if o ~= 0 then
      for _, t in ipairs(OLD_TYPES) do BU.show_type(t, o, not want) end
    end
  end
  on = want
end

-- The dash ring on the caster's object `owner` (cs:2029 in place of effect object 0D):
-- frames 0..7, 5 ticks each; `frame` = the battle's frame step. False without the model.
function M.dash(owner, se, frame)
  local o = BU.effect4(owner, 0x101)
  if not o then return false end
  if not view.has_pose(num(o), P_DASH) then BU.remove(o) return false end
  if se and se ~= 0xff then require("sound").effect(se) end
  local f0 = G.frame_no
  while true do
    local t = ticks_since(f0)
    if t >= 40 then break end
    show(o, P_DASH + t // 5, true)
    frame()
  end
  BU.remove(o)
  return true
end

function M.clear()
  units, started, on = {}, {}, false
end

return M
