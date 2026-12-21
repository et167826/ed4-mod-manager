-- Field rules: walking (cs:b901 / b9ee / bc6b / bab2), falling (bb2a / bdc0), sliding
-- along walls (bba3), object collision (bea2 / becf), NPC walking ops, wandering (op 75),
-- the camera, the player's control (op 1a), talking (op 0c), the examine table and room
-- edges (op 0d).
--
-- Objects are the engine's 16-byte structures in memory (ds:0x20 + 16k):
--   +0 x  +1 y  +2 z  +3 direction  +4 frame  +5 bank  +6/+7 ground height per column
--   +A step counter  +B between-cells state (<0 falling, >0 resting)  +C flags
--   +D slide order bits  +E wander timer  +F effect

local M = {}
local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G
local gatekey = require("gatekey")

local HERO = 0x20

local function s8(v) return v >= 0x80 and v - 0x100 or v end

-- Engine tables (read from memory, which holds the engine's data segment).
local DX, DY = {}, {}          -- ds:0x3350 direction -> step
local KEY_DIR = {}             -- ds:0x333C input bits -> direction (0xFF none)
local DIR_KEY = {}             -- ds:0x334C direction/2 -> input bit
local ALT = {}                 -- ds:0x3360 alternatives when blocked (4 per direction)

function M.init(game)
  G = game
  for d = 0, 7 do
    DX[d] = s8(r8(0x3350 + 2 * d))
    DY[d] = s8(r8(0x3351 + 2 * d))
    ALT[d] = { r8(0x3360 + 4 * d), r8(0x3361 + 4 * d), r8(0x3362 + 4 * d), r8(0x3363 + 4 * d) }
  end
  for i = 0, 15 do KEY_DIR[i] = r8(0x333c + i) end
  for i = 0, 3 do DIR_KEY[i] = r8(0x334c + i) end
end

M.DX, M.DY, M.KEY_DIR = DX, DY, KEY_DIR

function M.obj(k) return 0x20 + 16 * k end
function M.count() return r8(0x420) end

local function mask_of(a) return scene.frame_mask(r8(a + 4)) end

-- ---------------------------------------------------------------------------------------
-- Map height model

-- Movement range (ds:0x8868..0x886B) and height-check rows (ds:0x886C / 0x886E).
function M.set_range(x0, x1, y0, y1)
  w8(0x8868, x0); w8(0x8869, x1 + 30)
  w8(0x886a, y0); w8(0x886b, y1 + 15)
  w8(0x886c, y0); w8(0x886e, math.min(y1 + 16, 80))
end

-- cs:bcf1: wall bits (body cells that are solid) and floor bits (column has ground).
local function probe(x, y, z, m)
  local wall, floor = 0, 0
  local ymin, ymax = r8(0x886c), r8(0x886e)
  for col = 0, 1 do
    if (m >> (4 * col)) & 15 ~= 0 then
      local fr = (y + 1 < ymax) and y + 1 or y
      if scene.solid(x + col, fr, z - 1) then floor = floor | (1 << (4 * col)) end
      for k = 0, 3 do
        local r = y - k
        if r < ymin then break end
        if scene.solid(x + col, r, z + k) then wall = wall | (1 << (4 * col + k)) end
      end
    end
  end
  return wall, floor
end

-- cs:bdc0 / be15: where a fall from (x, y, z) ends: (row, z), higher of the two columns;
-- an empty raw cell (height 0) means there is no ground (z 1). Past the last height-check
-- row (be74) the row above it is looked at once more at the next height down.
local function land(x, y, z, m)
  local best_y, best_z
  local ymax = r8(0x886e)
  for col = 0, 1 do
    if (m >> (4 * col)) & 1 == 1 then
      local h, r = z, y
      local oy, oz = y, 1
      while true do
        h = h - 1; r = r + 1
        if h < 0 then break end
        if r >= ymax then
          if scene.solid(x + col, r - 1, h) then oy, oz = r - 1, h + 1 end
          break
        end
        local v = scene.cell(x + col, r)
        if v & 0x3f == 0 and v < 0x8000 then break end
        if scene.solid(x + col, r, h) then oy, oz = r - 1, h + 1; break end
      end
      if not best_z or oz > best_z then best_y, best_z = oy, oz end
    end
  end
  if not best_z then return y, z end
  return best_y, best_z
end

-- Ground height under each column for the shadow (cs:b46e). Only a column whose bottom cell
-- the frame fills looks for ground (bdc0: mask bits 0x01 / 0x10); the other one keeps z.
local function ground(x, y, z)
  for k = 1, z do
    local row = y + k
    if row >= 80 then break end
    local h = z - k
    if scene.solid(x, row, h) then return h + 1 end
    local v = scene.cell(x, row)
    if v < 0x4000 and v & 0x3f == 0 then return 1 end
  end
  return z
end

-- Highest height at which a standing figure (mask 0x77) has ground and a free body at (x, y).
function M.stand_height(x, y)
  for z = 62, 1, -1 do
    local wall, floor = probe(x, y, z, 0x77)
    if wall & 0x77 == 0 and floor & 0x77 ~= 0 then return z end
  end
  return 1
end

-- A standing figure (mask 0x77) has ground and a free body at (x, y, z), with the
-- height-check rows ymin..ymax (ds:0x886C / 0x886E; default the current ones).
function M.can_stand(x, y, z, ymin, ymax)
  local s0, s1 = r8(0x886c), r8(0x886e)
  if ymin then w8(0x886c, ymin); w8(0x886e, ymax) end
  local wall, floor = probe(x, y, z, 0x77)
  w8(0x886c, s0); w8(0x886e, s1)
  return wall & 0x77 == 0 and floor & 0x77 ~= 0
end

function M.update_ground(a)
  if r8(a + 0xc) & 1 == 0 then return end
  local x, y, z = r8(a), r8(a + 1), r8(a + 2)
  local m = mask_of(a)
  w8(a + 6, m & 0x01 ~= 0 and ground(x, y, z) or z)
  w8(a + 7, m & 0x10 ~= 0 and ground(x + 1, y, z) or z)
end

-- ---------------------------------------------------------------------------------------
-- Collision with other objects (cs:bea2 / becf): same world depth (y + z), rows within 3,
-- columns within 1, frame masks overlapping.

local function overlap(x, y, m, ox, oy, om)
  for c = 0, 1 do
    for k = 0, 3 do
      if (m >> (4 * c + k)) & 1 == 1 then
        local cx, cy = x + c, y - k
        local oc, ok = cx - ox, oy - cy
        if oc >= 0 and oc <= 1 and ok >= 0 and ok <= 3 and (om >> (4 * oc + ok)) & 1 == 1 then return true end
      end
    end
  end
  return false
end

-- Objects lo..hi only (nil = all): the scene's people walking during a battle.
local range_lo, range_hi
function M.object_range(lo, hi) range_lo, range_hi = lo, hi end

local function blocked_by_object(a, nx, ny, z, m)
  if r8(a + 0xc) & 0x20 ~= 0 then return false end
  for k = range_lo or 0, range_hi or M.count() - 1 do
    local o = 0x20 + 16 * k
    if o ~= a and r8(o + 0xc) & 0xa0 == 0 then
      local ox, oy, oz = r8(o), r8(o + 1), r8(o + 2)
      if ny + z == oy + oz and math.abs(ny - oy) <= 3 and math.abs(nx - ox) <= 1 then
        if overlap(nx, ny, m, ox, oy, mask_of(o)) then return true end
      end
    end
  end
  return false
end

-- ---------------------------------------------------------------------------------------
-- One step (cs:b9ee + bc6b). Pure: returns result, x, y, z
--   result = "ok" | "fall" | "wall" | "obj"
-- "wall" is also a step out of the movement range and one whose landing is 5 or more
-- heights down or on no ground (ba27; bc6b works the landing out even when a column has
-- ground under it, so ground at height 0 counts as none).
local function try_step(a, x, y, z, d, m)
  local nx, ny = x + DX[d], y + DY[d]
  if nx < 0 or nx > 0x7e or ny < 0 or ny >= 0x50 then return "wall" end
  if nx < r8(0x8868) or nx > r8(0x8869) or ny < r8(0x886a) or ny > r8(0x886b) then return "wall" end
  if a and blocked_by_object(a, nx, ny, z, m) then return "obj" end
  local wall, floor = probe(nx, ny, z, m)
  if wall & m ~= 0 then return "wall" end
  local _, lz = land(nx, ny, z, m)
  local drop = (lz == 1) and 5 or z - lz
  if drop >= 5 then return "wall" end
  if floor & m == 0 then return "fall", nx, ny, z end
  return "ok", nx, ny, z
end

-- cs:bab2 (battle baee): after a "wall", the same step once more from one height up
-- (y - 1, z + 1) if the body is free there. Only the first step of a walk climbs; the
-- alternatives of a slide (cs:bc60) do not.
local function try_climb(a, x, y, z, d, m)
  if y < 1 then return "wall" end
  local wall = probe(x, y - 1, z + 1, m)
  if wall & m ~= 0 then return "wall" end
  return try_step(a, x, y - 1, z + 1, d, m)
end

-- try_step, and try_climb when it meets a "wall". The fifth result is true after a climb.
local function step_or_climb(a, x, y, z, d, m)
  local r, nx, ny, nz = try_step(a, x, y, z, d, m)
  if r ~= "wall" then return r, nx, ny, nz end
  local r2, cx, cy, cz = try_climb(a, x, y, z, d, m)
  if r2 == "ok" or r2 == "fall" then return r2, cx, cy, cz, true end
  return r
end

-- One step of object a from (x, y, z) in direction d without moving it (the battle's range
-- search cs:3d9b walks cs:b949 the same way). Returns the cell reached (after a fall, the
-- landing cell) or nil.
function M.probe_step(a, x, y, z, d)
  local m = mask_of(a)
  local r, nx, ny, nz = step_or_climb(a, x, y, z, d, m)
  if r == "ok" then return nx, ny, nz end
  if r == "fall" then
    local ly, lz = land(nx, ny, nz, m)
    return nx, ly, lz
  end
end

-- Every place a figure with frame mask m reaches from (x, y, z) by single steps in the
-- 8 directions (try_step without other objects: climbs, falls, the movement range and
-- height-check rows as they are now). Returns { [y * 128 + x] = { [z] = true } } of the
-- positions (x = the left column of the figure) and their number.
function M.reach(x, y, z, m)
  local seen, n = {}, 0
  local stack = { { x, y, z } }
  local function add(px, py, pz)
    local k = py * 128 + px
    local s = seen[k]
    if not s then s = {}; seen[k] = s end
    if s[pz] then return false end
    s[pz] = true
    n = n + 1
    return true
  end
  add(x, y, z)
  while #stack > 0 do
    local p = table.remove(stack)
    for d = 0, 7 do
      local r, nx, ny, nz = step_or_climb(nil, p[1], p[2], p[3], d, m)
      if r == "fall" then ny, nz = land(nx, ny, nz, m) end
      if (r == "ok" or r == "fall") and add(nx, ny, nz) then stack[#stack + 1] = { nx, ny, nz } end
    end
  end
  return seen, n
end

local function animate(a, d, moved)
  local dir = r8(a + 3)
  if dir >= 8 then return end
  local f = r8(a + 4)
  f = (f & 0xf9) | (d & 6)
  if moved then f = f ~ 1 end
  w8(a + 4, f)
end

-- Falling (+B < 0) one frame: accelerating 1, 2, 3 ... heights per frame along the same depth.
local function fall(a)
  local x, y, z, b = r8(a), r8(a + 1), r8(a + 2), s8(r8(a + 0xb))
  local ly, lz = land(x, y, z, mask_of(a))
  if z + b <= lz then
    w8(a + 1, ly); w8(a + 2, lz); w8(a + 0xb, 1)
  else
    w8(a + 1, y - b); w8(a + 2, z + b); w8(a + 0xb, (b - 1) & 0xff)
  end
  M.update_ground(a)
end

-- cs:b1e4, called first by the walk ops 71 77 79 7A 7F 80 7D 8B 8C (before the odd-frame
-- test): while the object is in the air (+B < 0) it only falls (cs:bb2a) this frame.
function M.fall_if_airborne(a)
  if s8(r8(a + 0xb)) >= 0 then return false end
  fall(a)
  return true
end

local function is_guide(x, y)
  local v = scene.cell(x, y)
  if v < 0x8000 then return false end
  local k = (v >> 6) & 0x1ff
  return k >= 0x1f0 and k <= 0x1ff
end

-- cs:b9be: a step in direction d (before it is tried) notes in +D, for the directions at
-- right angles to it, which side to try first when one of them is blocked: the bit of a
-- direction (1 << direction) clear = the third alternative of ds:0x3360, set = the fourth,
-- i.e. the way the object was going before.
local function note_side(a, d)
  local v = r8(a + 0xd)
  local function one(c)
    local bits = 0x44 << (c & 7)
    bits = (bits | bits >> 8) & 0xff
    if c & 4 == 0 then v = v & ~bits & 0xff else v = v | bits end
  end
  if d & 1 == 1 then one(d - 1); one(d + 1) else one(d) end
  w8(a + 0xd, v)
end

-- Walks object a one cell in direction d. opts.slide: try the alternatives when blocked
-- (cs:bba3): 45 degrees to either side, then 90 degrees; opts.hero: the player, whose
-- 90-degree alternatives count only when ds:0x14 bit 0 is set (cs:b933 calls bba3 with
-- al = 1; the walk ops and op 75 come in at cs:bba1, al = 0); opts.keep_face;
-- opts.step_anim: the walking frame turns over even when the object stays where it is
-- (the player and the walk ops end in cs:bf51 whether they moved or not).
-- An alternative that is taken turns the object to its own direction (cs:bc60 sets +3);
-- when all are blocked it faces d again (bc55), except beside one guide cell, where it keeps
-- the guide's direction.
-- Returns true if the object moved (or started to fall).
function M.step(a, d, opts)
  opts = opts or {}
  local b = s8(r8(a + 0xb))
  if b < 0 then fall(a) return true end
  if b > 0 then w8(a + 0xb, b - 1) return false end
  if d == nil or d > 7 then return false end
  -- not in a battle (cs:b949), where +D is something else and nothing slides
  if opts.slide ~= nil then note_side(a, d) end
  local m = mask_of(a)
  local x, y, z = r8(a), r8(a + 1), r8(a + 2)
  local face = r8(a + 3)

  local function apply(r, nx, ny, nz, climbed, dd)
    w8(a, nx); w8(a + 1, ny); w8(a + 2, nz)
    if r == "fall" then w8(a + 0xb, 0xff) elseif climbed then w8(a + 0xb, 1) end
    if opts.keep_face then w8(a + 3, face) else w8(a + 3, dd) end
    animate(a, r8(a + 3), true)
    M.update_ground(a)
    return true
  end
  local function ok(r) return r == "ok" or r == "fall" end

  if not opts.keep_face then w8(a + 3, d) end
  local r, nx, ny, nz, climbed = step_or_climb(a, x, y, z, d, m)
  if ok(r) then return apply(r, nx, ny, nz, climbed, d) end
  local fail_dir = d
  if opts.slide then
    local try_alt = true
    if d % 2 == 0 then
      local gl, gr = is_guide(x, y), is_guide(x + 1, y)
      if gl and gr then try_alt = false
      elseif gl or gr then
        local sd = gl and 0 or 4
        if sd ~= (d + 4) % 8 then
          try_alt = false
          r, nx, ny, nz = try_step(a, x, y, z, sd, m)
          if ok(r) then return apply(r, nx, ny, nz, false, sd) end
          fail_dir = sd
        end
      end
    end
    if try_alt then
      local alt = ALT[d]
      for i = 1, 2 do
        r, nx, ny, nz = try_step(a, x, y, z, alt[i], m)
        if ok(r) then return apply(r, nx, ny, nz, false, alt[i]) end
      end
      if not opts.hero or r16(0x14) & 1 ~= 0 then
        -- cs:bc08: the side of the direction's bit in +D first; when that one is blocked
        -- the bit is turned over and the other side tried
        local bit = 1 << d
        for i = 1, 2 do
          local dd = alt[r8(a + 0xd) & bit == 0 and 3 or 4]
          r, nx, ny, nz = try_step(a, x, y, z, dd, m)
          if ok(r) then return apply(r, nx, ny, nz, false, dd) end
          if i == 1 then w8(a + 0xd, r8(a + 0xd) ~ bit) end
        end
      end
    end
  end
  if opts.keep_face then w8(a + 3, face) elseif opts.slide then w8(a + 3, fail_dir) end
  animate(a, r8(a + 3), opts.step_anim)
  return false
end

-- ---------------------------------------------------------------------------------------
-- Object helpers used by ops

function M.set_dir(a, d)
  w8(a + 3, d)
  if d < 8 then w8(a + 4, (r8(a + 4) & 0xf9) | (d & 6)) end
end

-- op 52: a turns toward b; sideways if the horizontal distance is more than twice the vertical.
function M.face_toward(a, b)
  local dx, dy = r8(b) - r8(a), r8(b + 1) - r8(a + 1)
  local d
  if math.abs(dx) > 2 * math.abs(dy) then d = dx < 0 and 0 or 4 else d = dy < 0 and 2 or 6 end
  M.set_dir(a, d)
end

-- op 2f: during the init script the display heights are set directly, otherwise recomputed.
function M.place(a, x, y, z)
  w8(a, x); w8(a + 1, y); w8(a + 2, z)
  if r8(0x1f6a) == 1 then w8(a + 6, z); w8(a + 7, z) else M.update_ground(a) end
end

-- op 70: built-in behaviours (ds:0x30A6): 0 step in place on odd frames (cs:b146),
-- 1 ground update (b468), 2 flight under gravity (b157): +B is the vertical speed (up
-- while positive), the object moves along its depth and lands on the ground below, then
-- +B = 0 and the step counter +A goes up.
function M.builtin(a, n)
  if n == 0 then
    if r8(a + 3) < 8 and r8(0x1b) & 1 == 1 then w8(a + 4, r8(a + 4) ~ 1) end
  elseif n == 1 then
    M.update_ground(a)
  elseif n == 2 then
    local x, y, z, b = r8(a), r8(a + 1), r8(a + 2), s8(r8(a + 0xb))
    local ly, lz = land(x, y, z, mask_of(a))
    if z + b <= lz then
      w8(a + 1, ly); w8(a + 2, lz); w8(a + 0xb, 0)
      w8(a + 0xa, r8(a + 0xa) + 1)
    else
      w8(a + 1, y - b); w8(a + 2, z + b)
      if b > -128 then w8(a + 0xb, (b - 1) & 0xff) end
    end
    M.update_ground(a)
  end
end

local function dir_of(dx, dy)
  if dx < 0 then return dy < 0 and 1 or dy > 0 and 7 or 0 end
  if dx > 0 then return dy < 0 and 3 or dy > 0 and 5 or 4 end
  return dy < 0 and 2 or dy > 0 and 6 or nil
end
M.dir_of = dir_of

local function sign(v) return v < 0 and -1 or v > 0 and 1 or 0 end

-- NPC step (cs:b335): like the player's, but no sliding when +C bit 0x10 is set.
function M.npc_step(a, d, keep_face)
  return M.step(a, d, { slide = r8(a + 0xc) & 0x10 == 0, keep_face = keep_face, step_anim = true })
end

-- Walk ops 79..82, 71/72, 77/78, 8B/8C: one step toward the target; the step counter +A
-- goes up when the target is reached.
function M.walk_to(a, tx, ty, keep_face, need_ground)
  local x, y = r8(a), r8(a + 1)
  local function arrived()
    return (tx == nil or r8(a) == tx) and (ty == nil or r8(a + 1) == ty)
      and (not need_ground or s8(r8(a + 0xb)) >= 0)
  end
  if not arrived() then
    local d = dir_of(tx and sign(tx - x) or 0, ty and sign(ty - y) or 0)
    if d then M.npc_step(a, d, keep_face) end
  end
  if arrived() then w8(a + 0xa, r8(a + 0xa) + 1) end
end

function M.step_toward(a, b)
  local d = dir_of(sign(r8(b) - r8(a)), sign(r8(b + 1) - r8(a + 1)))
  if d then M.npc_step(a, d) end
end

-- op 86/87: one cell without any check.
function M.teleport(a, d)
  if d > 7 then return end
  w8(a, r8(a) + DX[d]); w8(a + 1, r8(a + 1) + DY[d])
  w8(a + 3, d)
  animate(a, d, true)
end

-- op 75: wander inside (x0,y0)-(x1,y1); tile: cell value (low 6 bits clear) the object
-- must stay on (or keep off) (cs:b187 / b3c2). Runs on odd frames.
function M.wander(a, x0, y0, x1, y1, tile)
  local b = s8(r8(a + 0xb))
  if b > 0 then w8(a + 0xb, b - 1) return end
  if b < 0 then fall(a) return end
  if r8(0x1b) & 1 == 0 then return end
  local function rest() w8(a + 0xe, 0x99 + G.random(16)) end
  local v = (r8(a + 0xe) - 1) & 0xff
  w8(a + 0xe, v)
  if v == 0 then rest() return end
  if v >= 0x80 then
    if v > 0xa8 then rest() return end
    animate(a, r8(a + 3), true)
    return
  end
  if v == 0x7f then
    local d
    repeat d = 2 * G.random(4) until d ~= r8(a + 3)
    w8(a + 3, d)
    w8(a + 0xe, 4 + G.random(7))
    animate(a, d, true)
    return
  end
  local x, y, z = r8(a), r8(a + 1), r8(a + 2)
  local d = r8(a + 3) & 6
  local on_tile = scene.cell(x, y) & 0xffc0 == tile
  local moved = M.step(a, d, { slide = r8(a + 0xc) & 0x10 == 0 })
  local nx, ny = r8(a), r8(a + 1)
  local ok = moved and nx >= x0 and nx <= x1 and ny >= y0 and ny <= y1
  if ok and on_tile ~= (scene.cell(nx, ny) & 0xffc0 == tile) then ok = false end
  if not ok then
    w8(a, x); w8(a + 1, y); w8(a + 2, z); w8(a + 0xb, 0)
    M.update_ground(a)
    rest()
  end
end

-- ---------------------------------------------------------------------------------------
-- Camera (cs:819d): free scenes follow the player one cell per frame.

function M.follow_camera()
  if G.room_based or r16(0x14) & 0x100 ~= 0 then return end
  local cx, cy = r8(0), r8(1)
  local hx, hy = r8(HERO), r8(HERO + 1)
  local rx, ry = hx - cx, hy - cy
  if rx < 6 and cx > 0 then cx = cx - 1 elseif rx > 24 and cx < 96 then cx = cx + 1 end
  if ry < 4 and cy > 0 then cy = cy - 1 elseif ry > 12 and cy < 64 then cy = cy + 1 end
  cx = math.max(r8(2), math.min(cx, math.max(r8(2), r8(3))))
  cy = math.max(r8(4), math.min(cy, math.max(r8(4), r8(5))))
  w8(0, cx); w8(1, cy)
end

-- Places the camera so the player is inside the central part of the window, within the
-- range (cs:80ec).
function M.fit_camera()
  local cx, cy = r8(0), r8(1)
  local hx, hy = r8(HERO), r8(HERO + 1)
  if hx - cx < 6 then cx = hx - 6 end
  if hx - cx > 0x18 then cx = hx - 0x18 end
  if hy - cy < 4 then cy = hy - 4 end
  if hy - cy > 0x0c then cy = hy - 0x0c end
  cx = math.max(r8(2), math.min(cx, math.max(r8(2), r8(3))))
  cy = math.max(r8(4), math.min(cy, math.max(r8(4), r8(5))))
  w8(0, cx); w8(1, cy)
end

-- ---------------------------------------------------------------------------------------
-- Player

local function input_dir()
  return KEY_DIR[r8(0x88a2) & 15]
end

-- Copy of the player moved by this frame's input (ds:0xB02), for examine entries with flag 0x10.
function M.preview()
  local saved = mem.read(HERO, 16)
  local d = input_dir()
  if d ~= 0xff then M.step(HERO, d, { slide = true, hero = true, step_anim = true }) end
  mem.write(0xb02, mem.read(HERO, 16))
  mem.write(HERO, saved)
end

-- cs:ac7e (ax = 1 from cs:c8a1): poison while the hero is under control. Each poisoned
-- party unit adds 1 to the counter in the low four bits of +13; every 16th call takes
-- 1 HP (cs:3069: at 0 the unit is down, poison and paralysis cleared, +3B bit 4).
-- The original draws the panel values again when someone lost HP (cs:df3b); here the
-- status panel is drawn from the units every frame (menus.draw_status_panel), and values
-- printed into the window list would stay there (the minimap counts it as a menu open).
local function poison_tick()
  for slot = 0, 3 do
    local u = 0xb66 + 0x4a * slot
    local st = r8(u + 0x13)
    if r8(u + 0x28) ~= 0 and st & 0x20 ~= 0 then
      local n = (st & 15) + 1
      w8(u + 0x13, (st & 0xf0) | (n & 15))
      if n >> 4 ~= 0 then
        local hp = r16(u + 6) - (n >> 4)
        if hp < 0 then hp = 0 end
        w16(u + 6, hp)
        if hp == 0 then
          w8(u + 0x13, (r8(u + 0x13) | 0x80) & 0x9f)
          w8(u + 0x3b, r8(u + 0x3b) | 4)
        end
      end
    end
  end
end

-- op 1a (cs:c876)
function M.hero_control()
  if r8(0x8870) & 1 ~= 0 or r8(0x5fd4) ~= 0 or r8(0x8875) ~= 0 then return end
  G.text.since_control = false             -- 지명 표시 (game.lua place_sign)
  poison_tick()
  local input = r8(0x88a2)
  if s8(r8(HERO + 0xb)) ~= 0 then M.step(HERO, nil) return end
  G.save.player_control()                  -- remaster: autosave on entering a scene (save.lua)
  -- remaster: J opens the job book (questbook.lua), B the monster book (monbook.lua),
  -- I the item book (itembook.lua), K the magic book (magicbook.lua), where the field
  -- menu could open
  if input & 0x2f == 0 and G.keys.pressed_key("j") then
    G.corner.close()
    G.questbook.open()
    return
  end
  if input & 0x2f == 0 and G.keys.pressed_key("b") then
    G.corner.close()
    G.monbook.open()
    return
  end
  if input & 0x2f == 0 and G.keys.pressed_key("i") then
    G.corner.close()
    G.itembook.open()
    return
  end
  if input & 0x2f == 0 and G.keys.pressed_key("k") then
    G.corner.close()
    G.magicbook.open()
    return
  end
  -- keypad 0: the warp windows of the convenience menu (field_menu.lua); not W, which
  -- players of WASD games press by habit
  if input & 0x2f == 0 and G.keys.pressed_key("warp") then
    G.corner.close()
    require("field_menu").warp_key()
    return
  end
  if input & 0x2f == 0 then
    if input & 0x40 ~= 0 then
      if G.menus.field_menu() then w8(0x8875, 2) end
    end
    return
  end
  local d = input_dir()
  if d ~= 0xff then M.step(HERO, d, { slide = true, hero = true, step_anim = true }) end
end

-- op 0c (cs:c62e)
function M.talk_check()
  if r8(0x8870) & 1 ~= 0 or r8(HERO + 0xb) ~= 0 then return end
  local input = r8(0x88a2)
  local d
  if input & 15 ~= 0 then
    -- cs:c64f: the count goes down only while it stays non-negative; once it would go
    -- below zero it is left as it is, so every later frame with a direction checks
    -- (ds:0x1FA7 = 2 again after a talk, cs:c8fe)
    local c = (r8(0x1fa7) - 1) & 0xff
    if c < 0x80 then w8(0x1fa7, c) return end
    d = input_dir()
    if d == 0xff then return end
  elseif input & 0x20 ~= 0 then
    d = r8(HERO + 3)
    if d > 7 then return end
  else
    return
  end
  d = d & 6
  local hx, hy, hz = r8(HERO) + DX[d], r8(HERO + 1) + DY[d], r8(HERO + 2)
  -- cs:c682: mask of the hero's frame with the low 3 bits replaced by the direction
  local m = scene.frame_mask((r8(HERO + 4) & 0xf8) | d)
  -- cs:c69a / becf: same z (so the same row y as the cell in front), x within one cell,
  -- column masks overlapping
  for k = 1, M.count() - 1 do
    local o = 0x20 + 16 * k
    if r8(o + 0xc) & 0xa0 == 0 and r8(o + 0xb) == 0 and r8(o + 2) == hz then
      local ox, oy = r8(o), r8(o + 1)
      if hy == oy and math.abs(hx - ox) <= 1 and overlap(hx, hy, m, ox, oy, mask_of(o)) then
        local script = G.talk_script(k)
        if script ~= 0 then
          M.set_dir(HERO, d)
          if r8(o + 0xc) & 4 == 0 then M.set_dir(o, (d + 4) % 8) end
          w8(0x8807, 1)
          G.present()
          G.vm.call(G.code, script, HERO)
        end
        return
      end
    end
  end
end

-- Room edges (cs:c805, table ds:0x3436): down, right, up, left.
local EDGES = {
  { key = 2, test = function(sx, sy, rx, ry) return sy == 15 and ry ~= 15 end, dx = 0, dy = 1, steps = 3 },
  { key = 8, test = function(sx, sy, rx, ry) return sx == 30 and rx ~= 15 end, dx = 1, dy = 0, steps = 2 },
  { key = 1, test = function(sx, sy, rx, ry) return sy == 0 and ry ~= 0 end, dx = 0, dy = -1, steps = 1 },
  { key = 4, test = function(sx, sy, rx, ry) return sx == 0 and rx ~= 0 end, dx = -1, dy = 0, steps = 2 },
}

local function edge_spot_z(screen, side)
  local block = r8(0x2b82 + (screen & 0x1f) * 4 + side)
  if block == 0xff then return nil end
  local w = scene.map16(0x5000 + block * 18)
  if w == 0x8000 then return nil end
  return w >> 9
end

M.edge_z = edge_spot_z

local function cross_room(e)
  local rx, ry = r8(6), r8(7)
  local nrx, nry = rx + e.dx, ry + e.dy
  local old_screen, screen = scene.room_screen(rx, ry), scene.room_screen(nrx, nry)
  if screen < 0 then return false end
  -- walk out of the screen (cs:8398 -> 8355)
  G.screen.drop_overlay()
  local d = dir_of(e.dx, e.dy)
  w8(HERO + 3, d)
  for _ = 1, e.steps do
    w8(HERO, r8(HERO) + e.dx); w8(HERO + 1, r8(HERO + 1) + e.dy)
    animate(HERO, d, true)
    G.side_frame()
  end
  G.screen.drop_overlay()                             -- cs:83a6
  local enter_side = e.dx > 0 and 0 or e.dx < 0 and 2 or e.dy > 0 and 1 or 3
  local leave_side = (enter_side + 2) % 4
  local zn, zo = edge_spot_z(screen, enter_side), edge_spot_z(old_screen, leave_side)
  if zn and zo then w8(HERO + 2, r8(HERO + 2) + zn - zo) end
  local old_cx, old_cy = r8(0), r8(1)
  G.set_room(nrx, nry)
  w8(HERO, (r8(HERO) & 31) + r8(0)); w8(HERO + 1, (r8(HERO + 1) & 15) + r8(1))
  w8(HERO + 0xb, 0)
  M.update_ground(HERO)
  G.enter_room()
  local steps = e.dx ~= 0 and 16 or 8
  for i = 1, steps - 1 do
    view.scroll(old_cx, old_cy, e.dx, e.dy, i, steps)
    G.present()
    G.wait_frame()
  end
  view.scroll()
  w8(0x8870, r8(0x8870) | 1)
  return true
end

-- op 0d (cs:c70e / c751). keys = direction key bits to look up instead of the keys held
-- (cs:19ef after a retreat): the exits only, no room edge walked over.
-- The first entry that matches runs its script; in a room scene the room edges are then
-- looked at in any case (cs:c745 -> c805 after c578), with the keys held after the script.
-- An entry on the player (no flag 0x10) is skipped while he falls (+B < 0, cs:c7ad).
function M.examine_check(keys)
  local input = keys or r8(0x88a2)
  local dirbits = input & 15
  if dirbits == 0 and input & 0x20 ~= 0 then
    local hd = r8(HERO + 3)
    if hd < 8 then dirbits = DIR_KEY[(hd & 6) >> 1] end
  end
  local s = G.code
  local w14, n = G.header(14), G.header(15)
  local room = G.room_based
  local size = room and 10 or 8
  for k = 0, n - 1 do
    local p = w14 + size * k
    local ok = true
    if room then
      local erx, ery = s.b[p], s.b[p + 1]
      ok = (erx & 0x80 ~= 0 or erx == r8(6)) and (ery & 0x80 ~= 0 or ery == r8(7))
      p = p + 2
    end
    if ok then
      local x, y, z, fl, w, h = s.b[p], s.b[p + 1], s.b[p + 2], s.b[p + 3], s.b[p + 4], s.b[p + 5]
      local t = (fl & 0x10 ~= 0) and 0xb02 or HERO
      if t == HERO and r8(HERO + 0xb) >= 0x80 then ok = false end
      local f = fl & 0x2f
      local key = (fl & 0x20 ~= 0) and dirbits or input
      if f ~= 0 and f & key == 0 then ok = false end
      if ok then
        local tx, ty, tz = r8(t), r8(t + 1), r8(t + 2)
        ok = (x & 0x80 ~= 0 or (tx >= x and tx < x + w))
          and (y & 0x80 ~= 0 or (ty >= y and ty < y + h))
          and (z & 0x80 ~= 0 or tz == z)
      end
      if ok then
        local script = s.b[p + 6] | s.b[p + 7] << 8
        if fl & 0x80 == 0 then
          local kd = KEY_DIR[f & key & 15]
          if kd and kd ~= 0xff then
            M.set_dir(HERO, kd)
            G.present()
          end
        end
        w8(0x1d, input)
        -- remaster: the key used on a warp gate's locked door (G.gate_key)
        if not (G.gate_key and gatekey.try(G)) then G.vm.call(s, script, HERO) end
        break
      end
    end
  end
  if room and not keys and r8(HERO + 0xb) == 0 then
    local held = r8(0x88a2)
    local sx, sy = r8(HERO) - r8(0), r8(HERO + 1) - r8(1)
    for _, e in ipairs(EDGES) do
      if held & e.key ~= 0 and e.test(sx, sy, r8(6), r8(7)) then
        if cross_room(e) then return end
      end
    end
  end
end

return M
