-- Play options of a save (remaster): save anywhere, experience / Pisca multipliers,
-- random encounters, shared experience and the switches below (좌표 표시, 의뢰 길잡이,
-- 메인 길잡이),
-- set from the field menu (편의기능; 좌표 표시 from 디버그)
-- and kept with the save in its .LTX file (sidecar.lua, section "OPTS"), so loading the
-- save brings them back. A new play and a save with no such section take the values of
-- lantern.ini (save_anywhere, exp_rate, pisca_rate, encounters, exp_share, exp_share_absent, job_guide,
-- weak_skip; the settings
-- screen writes the first four).
--
-- Section "OPTS": u8 save_anywhere, double exp_rate, double pisca_rate, u8 encounters,
-- then u8 exp_share (absent in files written before it: taken from lantern.ini), then one
-- u8 (0 / 1) for each switch of SWITCHES in its order, absent in older files: off (a new
-- play: off; job_guide: lantern.ini job_guide, default 0). A switch added later goes at
-- the end of SWITCHES, so every file written before it still reads.
--
-- exp_share: what a party member gains experience for (damage dealt, healing, a summons)
-- counts as if each other member had done exp_share percent of it: experience of the same
-- kind (martial / magic), worked out with that member's own level, then the multiplier,
-- rounded down (field_menu.share_exp).
-- exp_share and share_absent are percents, one of PERCENTS (0 = off). In the file a byte:
-- 0 off, 1 on (files written before the percents: 10), 100 + the percent. lantern.ini:
-- 0 off, 1 = 10, else the percent.

local sidecar = require("sidecar")

local M = {}
local G

M.PERCENTS = { 0, 1, 5, 10, 15, 20 }
local PERCENT = { exp_share = true, share_absent = true }

local function percent_of(v)                     -- the nearest of PERCENTS
  local best = 0
  for _, p in ipairs(M.PERCENTS) do
    if math.abs(p - v) < math.abs(best - v) then best = p end
  end
  return best
end
function M.next_percent(v)
  v = v or 0
  for _, p in ipairs(M.PERCENTS) do if p > v then return p end end
  return 0
end
function M.percent_text(v) return (v or 0) == 0 and "끔" or string.format("%d%%", v) end
local function percent_byte(v) return (v or 0) == 0 and 0 or 100 + v end
local function byte_percent(b) return b == 0 and 0 or b < 100 and 10 or percent_of(b - 100) end
local function ini_percent(v)
  v = tonumber(v or "") or 0
  return v == 1 and 10 or percent_of(v)
end

-- Switches after exp_share, in file order: G field names.
--   show_coords  좌표 표시 (lua/coords.lua)
--   job_guide    의뢰 길잡이 (lua/jobguide.lua)
--   spirit_exp   정령 경험치: damage a summoned spirit deals gives its caster magic
--                experience as if the caster dealt it (lua/battle.lua)
--   cave_bridges 다리 늘 연결 (lua/bridges.lua)
--   main_guide   메인 길잡이 (lua/mainguide.lua)
--   main_guide_text  메인 목표 문구: the guide's goal line under the minimap and over the
--                map browser's legend (mainguide.text)
--   gate_key     전위문 자동 열기 (lua/gatekey.lua)
--   inn_storage  여관 보관함 (lua/storage.lua)
--   weak_skip    약한 적 즉시 처리: a random encounter with enemies far under the party's
--                levels is won at once (lua/battle.lua weak_encounter)
--   share_absent 파티 밖 경험치: every character not in the party gets share_absent percent
--                of what a member gains experience for, met or not, whatever exp_share is
--                (field_menu.share_exp, level_absent)
--   place_names  지명 표시: the place name shown on entering a scene whose place name
--                differs from the last scene's (game.lua load_scene; not in the original)
--   glossary_guide  사전 대사 마커 (lua/glossguide.lua)
local SWITCHES = { "show_coords", "job_guide", "spirit_exp", "cave_bridges", "main_guide",
                   "main_guide_text", "gate_key", "inn_storage", "weak_skip", "share_absent",
                   "place_names", "glossary_guide" }
M.SWITCHES = SWITCHES

function M.init(game) G = game; G.magic_focus = G.magic_focus or {}; G.ai_rules = G.ai_rules or {} end

local function ini(key)
  local v = require("settings").ini_get(key)
  if v == nil or v == "" then v = engine.arg(key:gsub("_", "-")) end
  return v
end

function M.defaults()
  local b = G.battle()
  G.save_anywhere = (ini("save_anywhere") or "0") ~= "0"
  b.exp_rate = tonumber(ini("exp_rate") or "") or 1
  b.pisca_rate = tonumber(ini("pisca_rate") or "") or 1
  b.encounters = (ini("encounters") or "1") ~= "0"
  G.exp_share = ini_percent(ini("exp_share"))
  for _, k in ipairs(SWITCHES) do G[k] = false end
  G.job_guide = (ini("job_guide") or "0") ~= "0"
  G.spirit_exp = (ini("spirit_exp") or "0") ~= "0"
  G.cave_bridges = (ini("cave_bridges") or "0") ~= "0"
  G.gate_key = (ini("gate_key") or "0") ~= "0"
  G.inn_storage = (ini("inn_storage") or "0") ~= "0"
  G.weak_skip = (ini("weak_skip") or "0") ~= "0"
  G.share_absent = ini_percent(ini("exp_share_absent"))
  G.place_names = (ini("place_names") or "0") ~= "0"
  G.glossary_guide = (ini("glossary_guide") or "0") ~= "0"
end

sidecar.register("OPTS", {
  save = function()
    local b = G.battle()
    local s = string.pack("<BddBB", G.save_anywhere and 1 or 0, b.exp_rate, b.pisca_rate,
      b.encounters and 1 or 0, percent_byte(G.exp_share))
    for _, k in ipairs(SWITCHES) do
      s = s .. string.char(PERCENT[k] and percent_byte(G[k]) or G[k] and 1 or 0)
    end
    return s
  end,
  load = function(data)
    local b = G.battle()
    local sa, er, pr, en, pos = string.unpack("<BddB", data)
    G.save_anywhere = sa ~= 0
    b.exp_rate, b.pisca_rate, b.encounters = er, pr, en ~= 0
    if pos <= #data then G.exp_share = byte_percent(data:byte(pos))
    else G.exp_share = ini_percent(ini("exp_share")) end
    for i, k in ipairs(SWITCHES) do
      local v = pos + i <= #data and data:byte(pos + i) or 0
      if PERCENT[k] then G[k] = byte_percent(v) else G[k] = v ~= 0 end
    end
  end,
  reset = function() if G then M.defaults() end end,
})

-- Magic targets of a party member on AI (전투설정 마법분산 / 마법집중, lua/field_menu.lua),
-- by character like the original's tactic (ds:0x9A0 + character): G.magic_focus[c] = true
-- for 마법집중 (lua/battle.lua split_targets), absent = 마법분산, the original's split.
-- Section "TACT": u8 n, then n character numbers set to 마법집중.
sidecar.register("TACT", {
  save = function()
    local s = ""
    for c = 0, 255 do if G.magic_focus[c] then s = s .. string.char(c) end end
    return string.char(#s) .. s
  end,
  load = function(data)
    G.magic_focus = {}
    for i = 2, 1 + data:byte(1) do G.magic_focus[data:byte(i)] = true end
  end,
  reset = function() if G then G.magic_focus = {} end end,
})

-- Rules of a party member on AI (전투설정, the window after a tactic on AI, lua/field_menu.lua
-- ai_rules_window): G.ai_rules[c] = { ban = { [spell] = true }, [off] = value } by
-- character; the values stand for the unit's AI bytes AI_RULES offsets while it fights
-- (lua/battle.lua ai_byte), the spells banned are not cast on AI (battle.lua ai_allowed)
-- nor by 자동 회복 (field_menu.lua heal_spells).
-- Section "AIRU": u8 n, then n times: u8 character, one u8 per AI_RULES offset (0xFF = the
-- character's own), u8 m, m spell numbers banned.
-- Section "AIR2" (after AIRU): u8 n, then n times: u8 character, u8 m, m times u8 spell,
-- u8 state (1 = on, 2 = 자주). r.on = spells of AI_OPTIONAL let on AI, r.often = spells
-- whose AI score counts double (lua/battle.lua choose_spell).
M.AI_RULES = { 0x1a, 0x19, 0x1d, 0x1c, 0x1b }

-- Spells the original's AI never casts (its score table ds:0x273F gives them nothing or
-- 0: 리스토어 and the characters' own arts) that the remaster's AI uses when they are let
-- on: off unless r.on. Teleport (76) is not used.
M.AI_OPTIONAL = { [6] = true, [70] = true, [71] = true, [72] = true, [73] = true, [74] = true,
                  [75] = true, [77] = true, [78] = true, [79] = true, [80] = true }

-- "ban", "on" or "often" for spell sp under the rules r (nil = none set).
function M.ai_spell_state(r, sp)
  if r and r.often and r.often[sp] then return "often" end
  if r and r.ban[sp] then return "ban" end
  if M.AI_OPTIONAL[sp] and not (r and r.on and r.on[sp]) then return "ban" end
  return "on"
end

function M.set_ai_spell_state(r, sp, state)
  r.on, r.often = r.on or {}, r.often or {}
  r.ban[sp], r.on[sp], r.often[sp] = nil, nil, nil
  if state == "often" then r.often[sp] = true
  elseif state == "ban" then
    if not M.AI_OPTIONAL[sp] then r.ban[sp] = true end
  elseif M.AI_OPTIONAL[sp] then r.on[sp] = true end
end

function M.ai_rules_empty(r)
  if next(r.ban) or (r.on and next(r.on)) or (r.often and next(r.often)) then return false end
  for _, off in ipairs(M.AI_RULES) do if r[off] then return false end end
  return true
end
sidecar.register("AIRU", {
  save = function()
    local out, n = {}, 0
    for c = 0, 255 do
      local r = G.ai_rules[c]
      if r then
        local s = string.char(c)
        for _, off in ipairs(M.AI_RULES) do s = s .. string.char(r[off] or 0xff) end
        local b = {}
        for sp in pairs(r.ban) do b[#b + 1] = sp end
        table.sort(b)
        s = s .. string.char(#b) .. string.char(table.unpack(b))
        out[#out + 1] = s
        n = n + 1
      end
    end
    return string.char(n) .. table.concat(out)
  end,
  load = function(data)
    G.ai_rules = {}
    local p = 2
    for _ = 1, data:byte(1) do
      local r = { ban = {}, on = {}, often = {} }
      local c = data:byte(p); p = p + 1
      for _, off in ipairs(M.AI_RULES) do
        local v = data:byte(p); p = p + 1
        if v ~= 0xff then r[off] = v end
      end
      local m = data:byte(p); p = p + 1
      for _ = 1, m do r.ban[data:byte(p)] = true; p = p + 1 end
      G.ai_rules[c] = r
    end
  end,
  reset = function() if G then G.ai_rules = {} end end,
})
sidecar.register("AIR2", {
  save = function()
    local out, n = {}, 0
    for c = 0, 255 do
      local r = G.ai_rules[c]
      if r then
        local b = {}
        for sp in pairs(r.on or {}) do b[#b + 1] = { sp, 1 } end
        for sp in pairs(r.often or {}) do b[#b + 1] = { sp, 2 } end
        if #b > 0 then
          table.sort(b, function(x, y) return x[1] < y[1] end)
          local s = string.char(c, #b)
          for _, e in ipairs(b) do s = s .. string.char(e[1], e[2]) end
          out[#out + 1] = s
          n = n + 1
        end
      end
    end
    return string.char(n) .. table.concat(out)
  end,
  load = function(data)
    local p = 2
    for _ = 1, data:byte(1) do
      local c, m = data:byte(p, p + 1); p = p + 2
      local r = G.ai_rules[c] or { ban = {} }
      r.on, r.often = r.on or {}, r.often or {}
      for _ = 1, m do
        local sp, st = data:byte(p, p + 1); p = p + 2
        if st == 1 then r.on[sp] = true elseif st == 2 then r.often[sp] = true end
      end
      G.ai_rules[c] = r
    end
  end,
  reset = function() end,                        -- AIRU's reset empties G.ai_rules
})

return M
