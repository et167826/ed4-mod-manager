-- Script VM of the original engine (DATA11 #0 cs:c554..d0dd): bytecode in scene records and
-- op 5f sub-script records, the RPN expression language and all 0x90 ops.
--
-- Scripts are not coroutines in the original: an op that waits loops inside the op while
-- the screen is redrawn. Here the whole main loop runs in one Lua coroutine and a waiting
-- op calls G.wait_frame(), which yields once per field frame - externally the same.
--
-- Code objects: { b = {[0] = byte, ...}, n = size, rid = resource id }. All jump and call
-- addresses are offsets from the start of the record that holds the running script.
-- "self" (di in the original) is the ds address of the current object structure.

local M = {}

local r8, r16, w8, w16 = mem.r8, mem.r16, mem.w8, mem.w16
local G                      -- game services, set by M.init
local LANG = require("lang")

M.ABORT = setmetatable({}, { __tostring = function() return "script abort (op 28)" end })

-- Operand formats (identical to the reference disassembler): B byte, W word, O object, V value token,
-- E expression, J/C jump/call address, S/T zero-terminated string, * switch table,
-- N length byte + data, X 6 bytes, L choice list.
M.FORMAT = {
  [0x00] = '', [0x01] = 'EJ', [0x02] = 'J', [0x03] = 'E*', [0x04] = 'E', [0x05] = 'BE', [0x06] = 'VE',
  [0x07] = 'C', [0x08] = 'V', [0x09] = '', [0x0a] = 'V', [0x0b] = 'V', [0x0c] = '', [0x0d] = '',
  [0x0e] = 'C', [0x0f] = 'T', [0x10] = '', [0x11] = '', [0x12] = 'B', [0x13] = 'B', [0x14] = 'BWBB',
  [0x15] = 'S', [0x16] = 'OB', [0x17] = '', [0x18] = '', [0x19] = '', [0x1a] = '', [0x1b] = 'W',
  [0x1c] = '', [0x1d] = 'OB', [0x1e] = 'B', [0x1f] = 'OB', [0x20] = 'B', [0x21] = 'C', [0x22] = 'OB',
  [0x23] = 'W', [0x24] = 'WW', [0x25] = 'WWW', [0x26] = 'WWWW', [0x27] = 'B', [0x28] = '', [0x29] = '',
  [0x2a] = '', [0x2b] = '', [0x2c] = 'B', [0x2d] = '', [0x2e] = 'OB', [0x2f] = 'OWB', [0x30] = 'O',
  [0x31] = '', [0x32] = 'B', [0x33] = 'OO', [0x34] = '', [0x35] = '', [0x36] = 'VWWWW', [0x37] = 'B',
  [0x38] = '', [0x39] = 'B', [0x3a] = 'W', [0x3b] = 'L', [0x3c] = 'B', [0x3d] = 'B', [0x3e] = 'B',
  [0x3f] = 'B', [0x40] = 'V', [0x41] = 'V', [0x42] = 'B', [0x43] = 'BB', [0x44] = 'BB', [0x45] = '',
  [0x46] = 'W', [0x47] = 'B', [0x48] = 'N', [0x49] = 'WWW', [0x4a] = '', [0x4b] = 'B', [0x4c] = 'B',
  [0x4d] = '', [0x4e] = 'B', [0x4f] = '', [0x50] = 'W', [0x51] = 'B', [0x52] = 'OO', [0x53] = 'B',
  [0x54] = 'B', [0x55] = 'B', [0x56] = '', [0x57] = '', [0x58] = 'BS', [0x59] = '', [0x5a] = 'B',
  [0x5b] = 'O', [0x5f] = 'W', [0x60] = '', [0x61] = 'B', [0x62] = '', [0x63] = 'BW', [0x64] = 'WW',
  [0x65] = 'OW', [0x66] = 'B', [0x67] = 'WW', [0x68] = 'V', [0x69] = 'B', [0x6a] = 'W', [0x6b] = '',
  [0x6c] = '', [0x6d] = '', [0x6e] = '', [0x6f] = '', [0x70] = 'B', [0x71] = 'W', [0x72] = 'W',
  [0x73] = 'B', [0x74] = 'B', [0x75] = 'X', [0x76] = 'O', [0x77] = 'W', [0x78] = 'W', [0x79] = 'B',
  [0x7a] = 'B', [0x7b] = 'B', [0x7c] = 'B', [0x7d] = 'O', [0x7e] = 'O', [0x7f] = 'O', [0x80] = 'O',
  [0x81] = 'O', [0x82] = 'O', [0x83] = 'B', [0x84] = 'B', [0x85] = 'B', [0x86] = 'B', [0x87] = 'B',
  [0x88] = 'W', [0x89] = 'B', [0x8a] = 'B', [0x8b] = 'W', [0x8c] = 'W', [0x8d] = '', [0x8e] = '',
  [0x8f] = '',
  -- engine extension, not in the original engine: portrait directives (lua/portraits.lua)
  [0x90] = 'S',
}

-- Expression operators that end an expression (60 and the assignments).
local TERM = { [0x60] = true, [0x72] = true, [0x73] = true, [0x74] = true, [0x75] = true, [0x76] = true,
               [0x77] = true, [0x78] = true, [0x79] = true, [0x7a] = true, [0x7c] = true }

function M.code_from_string(s, rid)
  local b = {}
  for i = 1, #s do b[i - 1] = s:byte(i) end
  return { b = b, n = #s, rid = rid }
end

-- ---------------------------------------------------------------------------------------
-- Decoder (structure only): used to verify op boundaries against the reference disassembler.

local function bad(msg) error({ bad = msg }, 0) end

local function skip_value(c, pc)
  local v = c.b[pc] or bad("value past end")
  if v < 0x60 then return pc + 1 end
  if v < 0x80 then bad(string.format("value %02x", v)) end
  if v < 0xe0 then return pc + 2 end
  return pc + 3
end

local skip_op
local inline_seen                -- ops_reached: table of the ops called inside expressions
local inline_at                  -- inline_ops: list of the addresses of those ops

local function skip_expr(c, pc)
  while true do
    local v = c.b[pc] or bad("expression past end")
    if v == 0x7b then
      if inline_seen and c.b[pc + 1] then inline_seen[c.b[pc + 1]] = true end
      if inline_at then inline_at[#inline_at + 1] = pc + 1 end
      pc = skip_op(c, pc + 1)
    elseif v >= 0x60 and v <= 0x7f then
      if v == 0x7d or v == 0x7e or v == 0x7f then bad(string.format("expression op %02x", v)) end
      pc = pc + 1
      if TERM[v] then return pc end
    else
      pc = skip_value(c, pc)
    end
  end
end

local function u16(c, pc) return (c.b[pc] or 0) | (c.b[pc + 1] or 0) << 8 end

local function skip_string(c, pc)
  while true do
    local v = c.b[pc] or bad("string past end")
    pc = pc + 1
    if v == 0 then return pc end
  end
end

-- Returns the offset after the op at pc; targets (optional table) receives jump/call addresses.
function skip_op(c, pc, targets)
  local op = c.b[pc] or bad("op past end")
  local fmt = M.FORMAT[op]
  if not fmt then bad(string.format("op %02x", op)) end
  pc = pc + 1
  for i = 1, #fmt do
    local f = fmt:sub(i, i)
    if f == 'B' or f == 'O' then pc = pc + 1
    elseif f == 'W' then pc = pc + 2
    elseif f == 'J' or f == 'C' then
      if targets then targets[#targets + 1] = u16(c, pc) end
      pc = pc + 2
    elseif f == 'V' then pc = skip_value(c, pc)
    elseif f == 'E' then pc = skip_expr(c, pc)
    elseif f == '*' then
      local n = u16(c, pc)
      if n > 400 then bad("switch size") end
      pc = pc + 2
      for _ = 1, n do
        if targets then targets[#targets + 1] = u16(c, pc + 2) end
        pc = pc + 4
      end
      if targets then targets[#targets + 1] = u16(c, pc) end
      pc = pc + 2
    elseif f == 'S' or f == 'T' then pc = skip_string(c, pc)
    elseif f == 'N' then pc = pc + 1 + (c.b[pc] or 0)
    elseif f == 'X' then pc = pc + 6
    elseif f == 'L' then pc = skip_string(c, pc + 4)
    end
  end
  return pc
end
M.skip_op = skip_op

-- Follows the flow from the given roots like the reference disassembler's walk. Returns a table
-- offset -> next offset (or false where decoding failed) and a list of errors.
function M.walk(c, roots)
  local seen, todo, errors = {}, {}, {}
  for _, r in ipairs(roots) do todo[#todo + 1] = r end
  while #todo > 0 do
    local a = table.remove(todo)
    while not seen[a] and a < c.n do
      local targets = {}
      local ok, nxt = pcall(skip_op, c, a, targets)
      if not ok then
        seen[a] = false
        errors[#errors + 1] = string.format("%04x: %s", a, type(nxt) == "table" and nxt.bad or tostring(nxt))
        break
      end
      seen[a] = nxt
      for _, t in ipairs(targets) do todo[#todo + 1] = t end
      local op = c.b[a]
      if op == 0x00 or op == 0x02 or op == 0x03 or op == 0x28 or op == 0x14 then break end
      a = nxt
    end
  end
  return seen, errors
end

-- Ops any path from the roots can reach (every branch, calls followed, op 5f sub-scripts
-- not): a set op -> true that includes the ops called inside expressions ({inn} etc.).
function M.ops_reached(c, roots)
  local seen = M.walk(c, roots)
  local ops = {}
  inline_seen = ops
  for a, nxt in pairs(seen) do
    if nxt then
      ops[c.b[a]] = true
      pcall(skip_op, c, a)
    end
  end
  inline_seen = nil
  return ops
end

-- Addresses of the ops called inside the expressions of the op at a ({item_give 86} ...),
-- those called inside them too.
function M.inline_ops(c, a)
  local t = {}
  inline_at = t
  pcall(skip_op, c, a)
  inline_at = nil
  return t
end

-- Roots of a scene record's scripts (as the reference disassembler): header words 6..9,
-- 18 (room scenes), the object animation (w12) and talk (w13) tables, the exit table (w14,
-- w15 entries of 8 bytes, 10 in room scenes, script word last).
function M.scene_roots(s)
  local function w(o) return s:byte(o + 1) | s:byte(o + 2) << 8 end
  local function wk(k) return w(2 * k) end
  local roots = {}
  local add = function(a) if a and a > 0 and a < #s then roots[#roots + 1] = a end end
  add(wk(6)); add(wk(7)); add(wk(8)); add(wk(9))
  if wk(1) ~= 0 then add(wk(18)) end
  local n = wk(11) - 1
  for k = 0, n - 1 do
    local a = w(wk(12) + 2 * k)
    if a ~= 0 and a < 0x8000 then add(a) end
    local t = w(wk(13) + 2 * k)
    if t ~= 0 and t < 0x7000 then add(t) end
  end
  local size = wk(1) ~= 0 and 10 or 8
  for k = 0, wk(15) - 1 do add(w(wk(14) + size * k + size - 2)) end
  return roots
end

-- ---------------------------------------------------------------------------------------
-- Interpreter

local exec          -- exec(c, pc, self) -> next pc, ax   (pc at the op byte)

-- Value token (cs:de0e).
local function value(c, pc)
  local b = c.b[pc]
  if b < 0x60 then return b, pc + 1 end
  if b < 0x80 then error(string.format("bad value token %02x at %04x", b, pc)) end
  local lo = c.b[pc + 1]
  if b < 0xa0 then return r8((b & 0x1f) << 8 | lo), pc + 2 end
  if b < 0xc0 then return r16((b & 0x1f) << 8 | lo), pc + 2 end
  if b < 0xe0 then return (b & 0x1f) << 8 | lo, pc + 2 end
  return lo | c.b[pc + 2] << 8, pc + 3
end

local function flag(n)
  n = n & 0x1fff
  return (r8(0x430 + (n >> 3)) >> (n & 7)) & 1 == 1
end

local function set_flag(n, on)
  n = n & 0x1fff
  local a, bit = 0x430 + (n >> 3), 1 << (n & 7)
  local v = r8(a)
  w8(a, on and (v | bit) or (v & ~bit))
end
M.flag, M.set_flag = flag, set_flag

local function store(a, v)
  if a & 0x2000 ~= 0 then w16(a & 0x1fff, v) else w8(a & 0x1fff, v) end
  a = a & 0x1fff
  if a >= 0x20 and a < 0x420 and a & 15 < 2 then view.moved((a - 0x20) >> 4) end   -- an object's cell
end

local function load(a)
  if a & 0x2000 ~= 0 then return r16(a & 0x1fff) end
  return r8(a & 0x1fff)
end

local TRUE = 0xffff

-- Expression (cs:dc72). stack: values pushed before the expression (op 05/06 address).
local function expr(c, pc, self, stack)
  local s = stack or {}
  local n = #s
  while true do
    local b = c.b[pc]
    if b == 0x7b then
      local nxt, ax = exec(c, pc + 1, self)
      n = n + 1; s[n] = (ax or 0) & 0xffff
      pc = nxt
    elseif b >= 0x60 and b <= 0x7f then
      pc = pc + 1
      if b == 0x60 then return s[n] or 0, pc end
      if b == 0x71 then
        local a = s[n]
        s[n] = load(((self or 0x20) + (a & 0x1fff)) | (a & 0x2000))
      elseif b == 0x61 then s[n] = flag(s[n]) and TRUE or 0
      elseif b == 0x66 then s[n] = (s[n] == 0) and TRUE or 0
      elseif b == 0x6c then s[n] = (-s[n]) & 0xffff
      else
        local bv, av = s[n], s[n - 1]
        s[n] = nil
        n = n - 1
        local r
        if b == 0x62 then r = (av == bv) and TRUE or 0
        elseif b == 0x63 then r = (av ~= bv) and TRUE or 0
        elseif b == 0x64 then r = (av < bv) and TRUE or 0
        elseif b == 0x65 then r = (av > bv) and TRUE or 0
        elseif b == 0x67 then r = (av ~= 0 and bv ~= 0) and TRUE or 0
        elseif b == 0x68 then r = av & bv
        elseif b == 0x69 then r = av | bv
        elseif b == 0x6d then r = av ~ bv
        elseif b == 0x6a then r = (av + bv) & 0xffff
        elseif b == 0x6b then r = (av - bv) & 0xffff
        elseif b == 0x6e then r = (av * bv) & 0xffff
        elseif b == 0x6f then r = bv == 0 and 0xffff or (av // bv)
        elseif b == 0x70 then r = bv == 0 and av or (av % bv)
        elseif b == 0x72 then store(av, bv); return bv, pc
        elseif b == 0x7c then set_flag(av, bv ~= 0); return bv, pc
        else
          -- compound assignments: [a] op= b
          local cur = load(av)
          local mask = (av & 0x2000 ~= 0) and 0xffff or 0xff
          if b == 0x73 then r = cur * bv
          elseif b == 0x74 then r = bv == 0 and mask or cur // bv
          elseif b == 0x75 then r = bv == 0 and 0 or cur % bv
          elseif b == 0x76 then r = cur + bv
          elseif b == 0x77 then r = cur - bv
          elseif b == 0x78 then r = cur & bv
          elseif b == 0x79 then r = cur ~ bv
          elseif b == 0x7a then r = cur | bv
          else error(string.format("bad expression op %02x at %04x", b, pc - 1)) end
          store(av, r & mask)
          return r & mask, pc
        end
        s[n] = r
      end
    else
      local v
      v, pc = value(c, pc)
      n = n + 1; s[n] = v
    end
  end
end

local function str(c, pc)
  local t = {}
  while true do
    local b = c.b[pc]
    pc = pc + 1
    if b == 0 or b == nil then break end
    t[#t + 1] = string.char(b)
  end
  return table.concat(t), pc
end

M.str = str            -- (code, offset of the string) -> string, offset after its NUL

-- The cases of the switch (op 03) at pc: { { value, target }, ... }, default target; nil when
-- the op there is no switch.
function M.switch_cases(c, pc)
  if c.b[pc] ~= 0x03 then return nil end
  local ok, p = pcall(skip_expr, c, pc + 1)
  if not ok then return nil end
  local n = u16(c, p); p = p + 2
  if n > 400 then return nil end
  local t = {}
  for i = 1, n do t[i] = { u16(c, p), u16(c, p + 2) }; p = p + 4 end
  return t, u16(c, p)
end

local function obj(c, pc) return 0x20 + 16 * c.b[pc] end

-- Runs a block until op 00 (cs:c57d); offset 0 means "no script" except for sub-scripts,
-- which start at 0 (cs:c56a).
function M.call(c, off, self, at_zero)
  if off == 0 and not at_zero then return end
  local pc = off
  while true do
    local op = c.b[pc]
    if op == 0 or op == nil then return end
    pc = exec(c, pc, self)
  end
end

-- Entry point (cs:c554): op 28 inside ends only this entry.
function M.run(c, off, self, at_zero)
  if not off or (off == 0 and not at_zero) then return end
  local ok, err = pcall(M.call, c, off, self or 0x20, at_zero)
  if not ok then
    if err == M.ABORT then
      w8(0x8875, 2)
      return
    end
    error(err, 0)
  end
end

-- ---------------------------------------------------------------------------------------
-- Op handlers: h(c, pc, self) with pc at the first operand; return next pc, ax.

local H = {}
M.H = H
local unknown_logged = {}

-- 3.1 flow
H[0x01] = function(c, pc, self)
  local v; v, pc = expr(c, pc, self)
  if v == 0 then return u16(c, pc) end
  return pc + 2
end
H[0x02] = function(c, pc) return u16(c, pc) end
H[0x03] = function(c, pc, self)
  local v; v, pc = expr(c, pc, self)
  local n = u16(c, pc); pc = pc + 2
  for _ = 1, n do
    if u16(c, pc) == v then return u16(c, pc + 2) end
    pc = pc + 4
  end
  return u16(c, pc)
end
H[0x04] = function(c, pc, self)
  local v; v, pc = expr(c, pc, self)
  return pc, v
end
H[0x05] = function(c, pc, self)
  local v; v, pc = expr(c, pc + 1, self, { (self + c.b[pc]) & 0xffff })
  return pc, v
end
H[0x06] = function(c, pc, self)
  local a; a, pc = value(c, pc)
  local v; v, pc = expr(c, pc, self, { a })
  return pc, v
end
H[0x07] = function(c, pc, self)
  M.call(c, u16(c, pc), self)
  return pc + 2
end
H[0x0e] = function(c, pc, self)
  w8(0x8807, 1)
  G.present()
  M.call(c, u16(c, pc), self)
  return pc + 2
end
H[0x21] = function(c, pc)
  M.call(c, u16(c, pc), 0x20)
  return pc + 2
end
H[0x28] = function() error(M.ABORT, 0) end
H[0x5f] = function(c, pc, self)
  local rid = u16(c, pc)
  w16(0xb16, rid)
  local sub = G.subscript(rid)
  if sub then M.run(sub, 0, self, true) end
  return pc + 2
end
-- Native x86 routines inside scene records, ported per call site (lua/native.lua).
H[0x50] = function(c, pc)
  G.native(c, u16(c, pc))
  return pc + 2
end
local function nop(c, pc) return pc end
H[0x6f], H[0x8d], H[0x8e], H[0x8f] = nop, nop, nop, nop

-- 3.2 flags, variables, system
H[0x0a] = function(c, pc)
  local v; v, pc = value(c, pc)
  local was = flag(v)
  set_flag(v, false)
  return pc, was and TRUE or 0
end
H[0x0b] = function(c, pc)
  local v; v, pc = value(c, pc)
  local was = flag(v)
  set_flag(v, true)
  return pc, was and 0 or TRUE
end
H[0x2b] = function(c, pc) return pc, (r8(0x1b) & 1 == 1) and TRUE or 0 end
H[0x32] = function(c, pc)
  local n = c.b[pc]
  return pc + 1, n > 0 and G.random(n) or 0
end
H[0x54] = function(c, pc) w16(0x14, r16(0x14) & ~(c.b[pc] << 8)); return pc + 1 end
H[0x55] = function(c, pc) w16(0x14, r16(0x14) | (c.b[pc] << 8)); return pc + 1 end
H[0x56] = function(c, pc) G.snapshot(); return pc end

-- 3.3 dialogue
H[0x0f] = function(c, pc)
  local at = pc - 1
  local s; s, pc = str(c, pc)
  local shown, key, t = LANG.script(c.rid, at, s)
  if G.seen then G.seen.mark(t, c.rid, at, G.tag) end
  G.text.put(shown, G.portraits.anchors(key, shown), true)
  return pc
end
H[0x10] = function(c, pc) G.text.finish(); return pc end
H[0x11] = function(c, pc) G.text.page(); return pc end
H[0x12] = function(c, pc)
  local name = LANG.npc_name(G.tag, c.b[pc], G.scene_name(c.b[pc]))
  G.text.speaker(name, G.scene_speaker(c.b[pc]))
  return pc + 1
end
H[0x13] = function(c, pc)
  local k = c.b[pc]
  G.text.speaker(G.party_name(k), G.portraits.party_speaker(k))
  return pc + 1
end
-- op 90 (engine extension): portrait directives, applied at once.
H[0x90] = function(c, pc)
  local s; s, pc = str(c, pc)
  G.portraits.apply(G.portraits.parse(s))
  return pc
end
H[0x15] = function(c, pc)
  local at = pc - 1
  local s; s, pc = str(c, pc)
  local shown, _, t = LANG.script(c.rid, at, s)
  G.text.named(t, shown)
  return pc
end
H[0x31] = function(c, pc) G.text.reset(); return pc end
-- op 3b (cs:cc6a): the menu result byte is written back over the script's cursor byte
-- (remembered for the next time); variable = result + 1, 0 when cancelled (0xFF + 1).
H[0x3b] = function(c, pc)
  local var = c.b[pc]
  local s, nxt = str(c, pc + 4)
  local shown, key = LANG.script(c.rid, pc - 1, s)
  local al = G.text.choose(shown, c.b[pc + 3], u16(c, pc + 1), G.magicbook.choice_tips(key))
  G.msglog.choice(shown, al)
  c.b[pc + 3] = al
  w8(0x430 + var, (al + 1) & 0xff)
  return nxt
end
H[0x17] = function(c, pc)
  local yes = G.text.yes_no()
  G.msglog.yes_no(yes)
  return pc, yes and TRUE or 0
end
H[0x58] = function(c, pc)
  local s, nxt = str(c, pc + 1)
  G.overlay_text_at(c.b[pc], (LANG.script(c.rid, pc - 1, s)))
  return nxt
end
H[0x66] = function(c, pc) G.overlay_place(c.b[pc]); return pc + 1 end
H[0x67] = function(c, pc) return pc + 4 end
H[0x68] = function(c, pc)
  local v; v, pc = value(c, pc)
  w16(0x85fc, v)
  return pc
end
H[0x59] = function(c, pc) G.overlay_clear(); return pc end

-- 3.4 screen
-- op 09 (cs:c5f4): all cells redrawn (cs:9935) and shown; with the dialogue window open
-- the field is drawn once more into the other page.
-- Drawing every cell took the original visible time, and scripts pause by repeating the op
-- (09 09 09 between the turns of a spinning NPC): each 09 of such a row lasts one frame.
-- A single 09 takes no time.
local row_c, row_pc           -- where a 09 right after the last one run would be
H[0x09] = function(c, pc)
  local in_row = c.b[pc] == 0x09 or (row_c == c and row_pc == pc - 1)
  row_c, row_pc = c, pc
  G.screen.mark_all()
  G.present()
  if in_row then G.wait_frame() end
  if r8(0x8820) & 1 ~= 0 then G.screen.draw_field() end
  return pc
end
-- op 4f (cs:cdeb): like 09 with the [1BE6] wait between drawing and the page flip.
H[0x4f] = function(c, pc)
  G.screen.mark_all()
  G.screen.draw_field()
  G.wait_timer(0x1be6)
  view.flip()
  if r8(0x8820) & 1 ~= 0 then G.screen.draw_field() end
  return pc
end
-- op 4a (cs:cdac): shown page copied to the draw page, status panel, flip.
H[0x4a] = function(c, pc)
  G.screen.copy_shown()
  G.text.status_panel()
  view.flip()
  return pc
end
H[0x18] = function(c, pc) G.fade_out(); return pc end
H[0x19] = function(c, pc) G.fade_in(); return pc end
H[0x29] = function(c, pc) w8(0xb12, 7); return pc end
H[0x2a] = function(c, pc) w8(0xb12, 0); return pc end
H[0x23] = function(c, pc) G.camera_scroll(c.b[pc], c.b[pc + 1]); return pc + 2 end
H[0x24] = function(c, pc)
  scene.anim_add(u16(c, pc), c.b[pc + 2], c.b[pc + 3])
  return pc + 4
end
-- Map segment copy: source offset, (width | height << 8), destination offset; the
-- destination is a width x height rectangle (row = 256 bytes).
-- op 49 (cs:cd79): the source is the same rectangle.
-- op 25 (cs:ca93): the source is one column of width*height cells read downwards, filling
-- the destination column by column (si is not reset between columns), e.g. A#16 keeps
-- its 2x3 library doors as 6 cells in map column 127.
local function map_moves(c, pc, strip)
  local src, w, h, dst = u16(c, pc), c.b[pc + 2], c.b[pc + 3], u16(c, pc + 4)
  local moves = {}
  for y = 0, h - 1 do
    for x = 0, w - 1 do
      local off = strip and (x * h + y) * 256 or y * 256 + x * 2
      moves[#moves + 1] = (src + off) & 0xffff
      moves[#moves + 1] = (dst + y * 256 + x * 2) & 0xffff
    end
  end
  return moves
end
local function map_copy(c, pc, strip)
  scene.copy_cells(map_moves(c, pc, strip))   -- all read before any is written; a map pack decoration goes along
  G.map_version = G.map_version + 1
  return pc + 6
end
H[0x25] = function(c, pc) return map_copy(c, pc, true) end
H[0x49] = function(c, pc) return map_copy(c, pc, false) end
H[0x63] = function(c, pc)
  local k, v = c.b[pc], u16(c, pc + 1)
  scene.set_color(12 + (k & 3), v & 15, (v >> 4) & 15, (v >> 8) & 15)
  G.map_version = G.map_version + 1
  w8(0x8830, 1)
  return pc + 3
end
H[0x64] = function(c, pc)
  w16(0x688, u16(c, pc)); w16(0x68a, u16(c, pc + 2))
  return pc + 4
end
H[0x2c] = function(c, pc) w8(0x1be6, c.b[pc]); return pc + 1 end
H[0x2d] = function(c, pc) G.wait_timer(0x1be6); return pc end
H[0x08] = function(c, pc)
  local v; v, pc = value(c, pc)
  G.wait_ticks(v)
  return pc
end
H[0x27] = function(c, pc)
  for _ = 1, c.b[pc] do G.present(); G.wait_frame() end
  return pc + 1
end
H[0x1a] = function(c, pc) G.field.hero_control(); return pc end
H[0x0c] = function(c, pc) G.field.talk_check(); return pc end
H[0x0d] = function(c, pc) G.field.examine_check(); return pc end

-- 3.5 sound (lua/sound.lua = int 64h)
local snd = require("sound")
H[0x42] = function(c, pc) snd.effect(c.b[pc]); return pc + 1 end            -- cs:ccf9
H[0x1b] = function(c, pc) w16(0x10, u16(c, pc)); snd.bgm(r16(0x10)); return pc + 2 end   -- cs:c8cd
H[0x46] = function(c, pc) w16(0x10, u16(c, pc)); snd.bgm(r16(0x10)); return pc + 2 end   -- cs:cd43
-- cs:cd4d: B <> FF: int 64h ah=4 (in this release: the music stops; the jingle B of the
-- original sound driver is not played). FF: music on -> the selected track from its start.
H[0x47] = function(c, pc)
  if c.b[pc] ~= 0xff then snd.stop()
  elseif snd.music_on() then snd.play() end
  return pc + 1
end
H[0x5a] = function(c, pc) snd.stop(); return pc + 1 end                       -- cs:ced5: ah=4
H[0x6b] = function(c, pc) return pc end      -- cs:ded5: waits for ah=0Ah, never set here
-- cs:c8d7: music on: wait until the track ends (at most 0x1518 timer ticks of 1/120 s),
-- otherwise 0xF0 ticks.
H[0x1c] = function(c, pc)
  if snd.music_on() then
    local n = 0
    while snd.playing() and n < 0x1518 do G.wait_frame(); n = n + 5 end
  else
    G.wait_ticks(0xf0)
  end
  return pc
end

-- 3.6 scene change, battles
H[0x14] = function(c, pc)
  G.goto_scene(c.b[pc], u16(c, pc + 1), c.b[pc + 3], c.b[pc + 4])
  return pc + 5
end
local function battle_set(c, pc)
  local total = 0
  for k = 0, 3 do
    local v = u16(c, pc + 2 * k)
    w16(0x5fcc + 2 * k, v)
    total = total + (v & 0xff)
  end
  if total >= 1 and total <= 8 then w8(0x5fd4, 1) else w8(0x5fd4, 0) end
  return pc + 8
end
H[0x26] = battle_set
H[0x36] = function(c, pc)
  local v; v, pc = value(c, pc)
  w16(0x884c, v)
  if flag(v) then return pc + 8 end
  w8(0x1f6b, 1)
  return battle_set(c, pc)
end
H[0x30] = function(c, pc) return pc + 1, G.battle_with(c.b[pc]) end
-- op 5b (cs:cb8c): as op 30, but after the battle the field is shown without the opening
-- effect (ds:0x169C = 0)
H[0x5b] = function(c, pc) w8(0x169c, 0); return pc + 1, G.battle_with(c.b[pc]) end

-- 3.7 items, money, party
H[0x3c] = function(c, pc) local b = c.b[pc]; w8(0xb14, b); return pc + 1, G.items.give(b) and TRUE or 0 end
H[0x3d] = function(c, pc) local b = c.b[pc]; w8(0xb14, b); return pc + 1, G.items.take(b) and TRUE or 0 end
H[0x3e] = function(c, pc) local b = c.b[pc]; w8(0xb14, b); return pc + 1, G.items.room_for(b) and TRUE or 0 end
H[0x3f] = function(c, pc) local b = c.b[pc]; w8(0xb14, b); return pc + 1, G.items.has(b) and TRUE or 0 end
H[0x37] = function(c, pc) local b = c.b[pc]; w8(0xb14, b); return pc + 1, G.items.buy(b) and TRUE or 0 end
H[0x39] = function(c, pc) local b = c.b[pc]; w8(0xb14, b); G.items.sell(b); return pc + 1 end
H[0x40] = function(c, pc)
  local v; v, pc = value(c, pc)
  w16(0xb18, v); w16(0xb1a, 0)
  return pc, G.items.pay(v) and TRUE or 0
end
H[0x41] = function(c, pc)
  local v; v, pc = value(c, pc)
  w16(0xb18, v); w16(0xb1a, 0)
  G.items.earn(v)
  return pc
end
H[0x43] = function(c, pc) return pc + 2, G.party.hp_at_least(c.b[pc], c.b[pc + 1]) and TRUE or 0 end
H[0x44] = function(c, pc) G.party.hurt(c.b[pc], c.b[pc + 1]); return pc + 2 end
H[0x45] = function(c, pc) G.party.heal_all(); return pc end
H[0x4e] = function(c, pc) G.party.join(c.b[pc]); return pc + 1 end
H[0x3a] = function(c, pc) G.party.leave(c.b[pc], c.b[pc + 1]); return pc + 2 end
H[0x4c] = function(c, pc) return pc + 1, r8(0x668 + c.b[pc]) end
H[0x51] = function(c, pc) return pc + 1, r8(0x660 + (c.b[pc] & 3)) end
H[0x53] = function(c, pc)
  local ch = c.b[pc]
  for k = 0, 3 do if r8(0x660 + k) == ch then return pc + 1, TRUE end end
  return pc + 1, 0
end
-- Menu screens (lua/menus.lua).
H[0x57] = function(c, pc) return pc, G.menus.pick_member() end
H[0x34] = function(c, pc) G.menus.sword_guild(); return pc end
H[0x35] = function(c, pc) G.menus.magic_guild(); return pc end
H[0x38] = function(c, pc) G.menus.info_broker(); return pc end
H[0x48] = function(c, pc)
  local n, list = c.b[pc], {}
  for i = 1, n do list[i] = c.b[pc + i] end
  G.menus.item_shop(list)
  return pc + 1 + n
end
H[0x4d] = function(c, pc) G.menus.weapon_shop(); return pc end
H[0x4b] = function(c, pc) return pc + 1, G.menus.inn(c.b[pc]) end

-- 3.8 job agency (job states: nibble array at ds:0x8E0)
-- Jobs 0x80 and up (added by mods; the DOS mod manager patches cs:b82a the same way) keep
-- their state 0x320 lower, at ds:0x5C0 + job/2 (0x8E..0x9F -> 0x607..0x60F).
local function job_addr(j) return 0x8e0 + (j >> 1) - (j >= 0x80 and 0x320 or 0) end
local function job_get(j) local v = r8(job_addr(j)); return (j & 1 == 0) and (v & 15) or (v >> 4) end
local function job_set(j, s)
  local a = job_addr(j)
  local v = r8(a)
  if j & 1 == 0 then v = (v & 0xf0) | (s & 15) else v = (v & 0x0f) | (s & 15) << 4 end
  w8(a, v)
end
M.job_get, M.job_set = job_get, job_set
-- Job agency board list (cs:b49c / b4a3): word count at ds:0x1EE4, up to 16 job ids
-- as bytes at ds:0x1ED4. A finished job (state 3) is not listed; an unposted one
-- (state 0) becomes posted (1) when listed.
H[0x60] = function(c, pc) w16(0x1ee4, 0); return pc end
H[0x61] = function(c, pc)
  local j, n = c.b[pc], r16(0x1ee4)
  if n < 16 then
    local s = job_get(j)
    if s ~= 3 then
      w8(0x1ed4 + n, j)
      w16(0x1ee4, n + 1)
      if s == 0 then job_set(j, 1) end
      if not M.dry and G.questbook then G.questbook.know(j) end   -- seen on a board
    end
  end
  return pc + 1
end
H[0x62] = function(c, pc) return pc, G.menus.job_board() end
H[0x69] = function(c, pc) return pc + 1, job_get(c.b[pc]) & 3 end
H[0x6a] = function(c, pc)
  local j, st = c.b[pc], c.b[pc + 1]
  if not M.dry and G.questbook then G.questbook.note_set(j, st, job_get(j)) end
  job_set(j, st)
  -- the value is ax as cs:b846 leaves it, never 0 for a state other than 0: D#0 hands
  -- Andy the answer under if_not {job_set 0x50 3}
  local v = r8(job_addr(j))
  return pc + 2, ((st & 15) << (j & 1 == 0 and 8 or 12)) | v
end

-- 3.9 objects by number
local F = function() return G.field end
H[0x16] = function(c, pc) F().set_dir(obj(c, pc), c.b[pc + 1]); return pc + 2 end
H[0x52] = function(c, pc) F().face_toward(obj(c, pc), obj(c, pc + 1)); return pc + 2 end
H[0x1d] = function(c, pc) local a = obj(c, pc) + 0xc; w8(a, r8(a) | c.b[pc + 1]); return pc + 2 end
H[0x1f] = function(c, pc) local a = obj(c, pc) + 0xc; w8(a, r8(a) & c.b[pc + 1]); return pc + 2 end
H[0x22] = function(c, pc) w8(obj(c, pc) + 0xc, c.b[pc + 1]); return pc + 2 end
H[0x2e] = function(c, pc) w8(obj(c, pc) + 4, c.b[pc + 1]); return pc + 2 end
H[0x65] = function(c, pc) w16(obj(c, pc) + 4, u16(c, pc + 1)); return pc + 3 end
H[0x2f] = function(c, pc)
  F().place(obj(c, pc), c.b[pc + 1], c.b[pc + 2], c.b[pc + 3])
  return pc + 4
end
H[0x33] = function(c, pc)
  local a, b = obj(c, pc), obj(c, pc + 1)
  local dx, dy = math.abs(r8(a) - r8(b)), math.abs(r8(a + 1) - r8(b + 1))
  return pc + 2, math.max(dx, dy)
end
H[0x6c] = function(c, pc)
  for k = 0, r8(0x420) - 1 do w8(0x20 + 16 * k + 0xa, 0) end
  return pc
end
H[0x6d] = function(c, pc)
  for k = 0, r8(0x420) - 1 do w8(0x20 + 16 * k + 0xe, 0) end
  return pc
end
H[0x6e] = function(c, pc) w8(0x610e, 1); return pc end

-- 3.10 self
H[0x1e] = function(c, pc, self) F().set_dir(self, c.b[pc]); return pc + 1 end
H[0x20] = function(c, pc, self) w8(self + 0xc, r8(self + 0xc) & c.b[pc]); return pc + 1 end
H[0x83] = function(c, pc, self) w8(self + 0xc, r8(self + 0xc) | c.b[pc]); return pc + 1 end
H[0x8a] = function(c, pc, self) w8(self + 0xc, c.b[pc]); return pc + 1 end
H[0x88] = function(c, pc, self) w16(self + 4, u16(c, pc)); return pc + 2 end
H[0x89] = function(c, pc, self) w8(self + 4, c.b[pc]); return pc + 1 end
H[0x70] = function(c, pc, self) F().builtin(self, c.b[pc]); return pc + 1 end
-- Walks: (target kind, every frame?)
local function walker(kind, every, keep_face)
  local len = (kind == 'xy' or kind == 'xyz') and 2 or 1
  -- the tick variants and 8B / 8C start with cs:b1e4 (fall while in the air); the
  -- every-frame ones go straight to the step (cs:b1fb b25d b287 b2a8), which falls only
  -- while the target is not reached
  local air_first = not every or kind == 'xyz'
  return function(c, pc, self)
    if air_first and F().fall_if_airborne(self) then return pc + len end
    if not every and r8(0x1b) & 1 == 0 then return pc + len end
    local f = F()
    if kind == 'x' then f.walk_to(self, c.b[pc], nil, keep_face)
    elseif kind == 'y' then f.walk_to(self, nil, c.b[pc], keep_face)
    elseif kind == 'xy' then f.walk_to(self, c.b[pc], c.b[pc + 1], keep_face)
    elseif kind == 'xyz' then f.walk_to(self, c.b[pc], (c.b[pc + 1] - r8(self + 2)) & 0xff, keep_face, true)
    elseif kind == 'ox' then f.walk_to(self, r8(obj(c, pc)), nil, keep_face)
    elseif kind == 'oy' then f.walk_to(self, nil, r8(obj(c, pc) + 1), keep_face)
    end
    return pc + len
  end
end
H[0x79] = walker('x', false); H[0x7b] = walker('x', true)
H[0x7a] = walker('y', false); H[0x7c] = walker('y', true)
H[0x71] = walker('xy', false); H[0x72] = walker('xy', true)
H[0x77] = walker('xy', false, true); H[0x78] = walker('xy', true, true)
H[0x8b] = walker('xyz', false); H[0x8c] = walker('xyz', true)
H[0x7f] = walker('ox', false); H[0x80] = walker('oy', false)
H[0x81] = walker('ox', true); H[0x82] = walker('oy', true)
local function toward(every)
  return function(c, pc, self)
    if not every and F().fall_if_airborne(self) then return pc + 1 end   -- cs:b2f9
    if every or r8(0x1b) & 1 == 1 then F().step_toward(self, obj(c, pc)) end
    return pc + 1
  end
end
H[0x7d] = toward(false); H[0x7e] = toward(true)
H[0x76] = function(c, pc, self)
  F().face_toward(self, obj(c, pc))
  F().builtin(self, 0)
  return pc + 1
end
local function stepper(every, count, teleport)
  return function(c, pc, self)
    if every or r8(0x1b) & 1 == 1 then
      if count then w8(self + 0xa, r8(self + 0xa) + 1) end
      if teleport then F().teleport(self, c.b[pc]) else F().npc_step(self, c.b[pc]) end
    end
    return pc + 1
  end
end
H[0x73] = stepper(false); H[0x74] = stepper(true)
H[0x84] = stepper(false, true); H[0x85] = stepper(true, true)
H[0x86] = stepper(false, true, true); H[0x87] = stepper(true, true, true)
H[0x75] = function(c, pc, self)
  F().wander(self, c.b[pc], c.b[pc + 1], c.b[pc + 2], c.b[pc + 3], u16(c, pc + 4))
  return pc + 6
end

-- Executes the op at pc. Returns the next pc and the op's value (ax).
exec = function(c, pc, self)
  local op = c.b[pc]
  local h = H[op]
  if not h then
    if not unknown_logged[op] then
      unknown_logged[op] = true
      G.log(string.format("op %02x at %04x: invalid op, script stops", op, pc))
    end
    error(M.ABORT, 0)
  end
  return h(c, pc + 1, self)
end
M.exec = exec

-- Logs every executed op (--trace-ops).
function M.enable_trace()
  local raw = exec
  exec = function(c, pc, self)
    G.log(string.format("op %s %04x: %02x self %02x", res.tag(c.rid or 0), pc, c.b[pc], self or 0))
    return raw(c, pc, self)
  end
  M.exec = exec
end

-- Watch on object 0 (lua/leader.lua): fn(0x1a) after every op 1a (hero control, cs:c876),
-- fn(op) after any other op whose run changed bytes +0..+5 of ds:0x20 (position, direction,
-- frame, bank). 0c / 0d move the hero themselves (turning to the one talked to, walking over
-- a room edge) and the call ops 07 0e 21 5f only run other ops, which are checked one by one.
local WATCH_SKIP = { [0x07] = true, [0x0c] = true, [0x0d] = true, [0x0e] = true, [0x21] = true, [0x5f] = true }
function M.watch_hero(fn)
  local raw = exec
  exec = function(c, pc, self)
    local op = c.b[pc]
    if WATCH_SKIP[op] then return raw(c, pc, self) end
    if op == 0x1a then
      local nxt, ax = raw(c, pc, self)
      fn(0x1a)
      return nxt, ax
    end
    local before = mem.read(0x20, 6)
    local nxt, ax = raw(c, pc, self)
    if mem.read(0x20, 6) ~= before then fn(op) end
    return nxt, ax
  end
  M.exec = exec
end

-- ---------------------------------------------------------------------------------------
-- Dry run: the first op 0f string a script would show, with no effect on the game.
--
-- Only ops that read or write ds memory (flags, variables, compares, jumps, calls, object
-- bytes, job states, item / party queries) run as usual. Speaker ops (12 13 15 31 90),
-- window ops (10 11), turning ops (16 1e 52 76), op 09 (field redrawn) and op 23 (camera
-- scroll: the village head of B#20) are skipped, as they only set what the text window and
-- the field draw. Strings accept() turns down are
-- skipped too. op 0e calls without
-- showing the screen first, op 5f reads its record without replacing the sub-script
-- buffer (game.lua). Any other op (waits, screen, sound, scene change, battle, items
-- given or taken, party, menus, choices, random numbers, native code) ends the run with no
-- answer, as do op 28, the end of the script and more than `limit` ops.
--
-- What those ops can write: expression stores and flags (ds:0..0x2000), object bytes
-- (0x20..0x41F), and the fixed bytes of ops 26/36, 2c, 29/2a, 54/55, 5f, 60/61, 64, 68, 6e,
-- 3e/3f and op 28 inside op 5f (0x8875). Those areas are copied before and written back
-- after (all 64 KiB take some milliseconds each time).
local DRY_AREAS = { { 0, 0x2002 }, { 0x5fcc, 9 }, { 0x610e, 1 }, { 0x85fc, 2 },
                    { 0x884c, 2 }, { 0x8875, 1 } }

local DRY_PURE = {}
for _, op in ipairs({ 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x21, 0x0a, 0x0b, 0x2b, 0x54, 0x55,
                      0x26, 0x36, 0x2c, 0x29, 0x2a, 0x64, 0x68, 0x6f, 0x8d, 0x8e, 0x8f,
                      0x3e, 0x3f, 0x43, 0x4c, 0x51, 0x53, 0x60, 0x61, 0x69, 0x6a,
                      0x1d, 0x1f, 0x22, 0x2e, 0x65, 0x33, 0x6c, 0x6d, 0x6e,
                      0x20, 0x83, 0x8a, 0x88, 0x89 }) do
  DRY_PURE[op] = true
end

local function skip_bytes(n) return function(c, pc) return pc + n end end
local function skip_str(c, pc) local _; _, pc = str(c, pc); return pc end
local DRY = {
  [0x0e] = function(c, pc, self) M.call(c, u16(c, pc), self); return pc + 2 end,
  [0x5f] = function(c, pc, self)
    local rid = u16(c, pc)
    w16(0xb16, rid)
    local sub = G.subscript_peek(rid)
    if sub then M.run(sub, 0, self, true) end
    return pc + 2
  end,
  [0x12] = skip_bytes(1), [0x13] = skip_bytes(1), [0x15] = skip_str, [0x31] = skip_bytes(0),
  [0x90] = skip_str, [0x16] = skip_bytes(2), [0x52] = skip_bytes(2), [0x1e] = skip_bytes(1),
  [0x76] = skip_bytes(1), [0x23] = skip_bytes(2), [0x09] = skip_bytes(0), [0x10] = skip_bytes(0), [0x11] = skip_bytes(0),
}

local DRY_STOP = setmetatable({}, { __tostring = function() return "dry run stop" end })

-- Runs the block at off of c (as M.call) until an op 0f whose string accept(s) takes.
-- Returns that string, or nil, why the run gave up, the op it stopped at (if any) and the
-- byte after it (op 32: how many numbers it draws from).
-- With `answer`, a yes / no (op 17) is answered yes and a choice (op 3b) takes its first
-- row (variable = 1, the script's cursor byte is left as it is). `pass` (optional, a set
-- op -> true) lists ops passed over by their length instead of ending the run. `at_zero`:
-- off 0 is a sub-script's start (M.call).
-- `roll`: what a random number (op 32) comes out as, at most its highest; without it op 32
-- ends the run.
function M.first_text(c, off, self, accept, limit, answer, pass, at_zero, roll)
  if off == 0 and not at_zero then return nil, "no script" end
  local snap = {}
  for i, a in ipairs(DRY_AREAS) do snap[i] = mem.read(a[1], a[2]) end
  local raw = exec
  local steps, found, why, stop_op, stop_arg = 0, nil, nil, nil, nil
  exec = function(cc, pc, slf)
    steps = steps + 1
    if steps > limit then why = "step limit"; error(DRY_STOP, 0) end
    local op = cc.b[pc]
    if op == 0x0f then
      local s, nxt = str(cc, pc + 1)
      s = LANG.split(s)
      if accept(s, cc.rid, pc) then found = s; error(DRY_STOP, 0) end
      return nxt
    end
    if answer and op == 0x17 then return pc + 1, TRUE end
    if answer and op == 0x3b then
      local _, nxt = str(cc, pc + 5)
      w8(0x430 + cc.b[pc + 1], 1)
      return nxt
    end
    if roll and op == 0x32 then return pc + 2, math.max(0, math.min(roll, cc.b[pc + 1] - 1)) end
    -- an item handed over (3d: 가르시아's goods, B#18): whether he has it, nothing taken
    if op == 0x3d then return pc + 2, G.items.has(cc.b[pc + 1]) and TRUE or 0 end
    local h = DRY[op] or (DRY_PURE[op] and H[op])
    if not h and pass and pass[op] then return skip_op(cc, pc) end
    if not h then why, stop_op, stop_arg = string.format("op %02x", op or 0), op, cc.b[pc + 1]; error(DRY_STOP, 0) end
    return h(cc, pc + 1, slf)
  end
  M.exec = exec
  M.dry = true
  local ok, err = pcall(M.call, c, off, self, at_zero)
  M.dry = false
  exec = raw
  M.exec = raw
  for i, a in ipairs(DRY_AREAS) do mem.write(a[1], snap[i]) end
  if found then return found end
  if ok then return nil, "end" end
  if err == DRY_STOP then return nil, why, stop_op, stop_arg end
  if err == M.ABORT then return nil, "op 28" end
  return nil, tostring(err)
end

-- Dry run of an examine record's script up to the first item it would give (chests on the
-- minimap and the map browser, lua/chests.lua): op 3c, also called inside an expression
-- such as {item_give 86}. Runs the ops of first_text; strings (0f) are passed over, a yes /
-- no (17) is answered yes and a choice (3b) takes its first row; scene changes (14), op 28,
-- battles (30, 5b), the field ops (1a 0c 0d) and more than `limit` ops end the run; any
-- other op (sound, waits, op 09, cell copies 25 / 49, object frames) is passed over by its
-- length. ds is put back as by first_text. Returns the item number, or nil.
local DRY_GIVE_STOP = { [0x14] = true, [0x28] = true, [0x30] = true, [0x5b] = true,
                        [0x1a] = true, [0x0c] = true, [0x0d] = true }
function M.dry_give(c, off, self, limit)
  if not off or off == 0 then return nil end
  local snap = {}
  for i, a in ipairs(DRY_AREAS) do snap[i] = mem.read(a[1], a[2]) end
  local raw = exec
  local steps, item = 0, nil
  exec = function(cc, pc, slf)
    steps = steps + 1
    if steps > limit then error(DRY_STOP, 0) end
    local op = cc.b[pc]
    if op == 0x3c then item = cc.b[pc + 1]; error(DRY_STOP, 0) end
    if op == 0x0f then local _, nxt = str(cc, pc + 1); return nxt end
    if op == 0x17 then return pc + 1, TRUE end
    if op == 0x3b then
      local _, nxt = str(cc, pc + 5)
      w8(0x430 + cc.b[pc + 1], 1)
      return nxt
    end
    local h = DRY[op] or (DRY_PURE[op] and H[op])
    if h then return h(cc, pc + 1, slf) end
    if DRY_GIVE_STOP[op] then error(DRY_STOP, 0) end
    local ok, nxt = pcall(skip_op, cc, pc)
    if not ok then error(DRY_STOP, 0) end
    return nxt
  end
  M.exec = exec
  M.dry = true
  pcall(M.call, c, off, self)
  M.dry = false
  exec = raw
  M.exec = raw
  for i, a in ipairs(DRY_AREAS) do mem.write(a[1], snap[i]) end
  return item
end

-- Set-up run of another scene's scripts (map browser, lua/mapview.lua): the init and
-- room-enter scripts as when the scene is entered, for where its objects stand and which are
-- shown, without loading the scene. The memory ops run as in first_text (DRY_PURE, DRY),
-- op 2f puts the object at its place (init scripts run with ds:0x1F6A = 1, so the ground is
-- not looked up), op 25 / 49 hand their cell moves to copy(moves) (the browsed map), op 0f
-- is passed over, and every other op is passed over by its length (waits, screen, sound,
-- speakers, items, party, menus). op 14, 28, 1a, 0c, 0d, an op with no length and more
-- than `limit` ops end the run. The caller keeps and puts back ds itself.
-- Returns true when the script reached its end.
function M.setup_run(c, off, self, limit, copy)
  if not off or off == 0 then return true end
  local raw = exec
  local steps = 0
  local STOP = { [0x14] = true, [0x28] = true, [0x1a] = true, [0x0c] = true, [0x0d] = true }
  exec = function(cc, pc, slf)
    steps = steps + 1
    if steps > limit then error(DRY_STOP, 0) end
    local op = cc.b[pc]
    if op == 0x2f then
      local a = obj(cc, pc + 1)
      w8(a, cc.b[pc + 2]); w8(a + 1, cc.b[pc + 3]); w8(a + 2, cc.b[pc + 4])
      w8(a + 6, cc.b[pc + 4]); w8(a + 7, cc.b[pc + 4])
      return pc + 5
    end
    if op == 0x25 or op == 0x49 then
      if copy then copy(map_moves(cc, pc + 1, op == 0x25)) end
      return pc + 7
    end
    if STOP[op] then error(DRY_STOP, 0) end
    local h = DRY[op] or (DRY_PURE[op] and H[op])
    if h then return h(cc, pc + 1, slf) end
    local ok, nxt = pcall(skip_op, cc, pc)
    if not ok then error(DRY_STOP, 0) end
    return nxt
  end
  M.exec = exec
  local ok, err = pcall(M.call, c, off, self)
  exec = raw
  M.exec = raw
  if ok then return true end
  if err == DRY_STOP or err == M.ABORT then return false end
  return false, tostring(err)
end

-- Dry run of a job agency's list script (questbook.lua): from its op 60 at `off` up to the
-- board (op 62), with the same ops as first_text. Returns the job ids then on the board
-- list (ds:0x1ED4, count ds:0x1EE4), or nil when the run stopped before the board.
function M.dry_board(c, off, self, limit)
  local snap = {}
  for i, a in ipairs(DRY_AREAS) do snap[i] = mem.read(a[1], a[2]) end
  local raw = exec
  local steps, list = 0, nil
  exec = function(cc, pc, slf)
    steps = steps + 1
    if steps > limit then error(DRY_STOP, 0) end
    local op = cc.b[pc]
    if op == 0x62 then
      list = {}
      for i = 0, math.min(r16(0x1ee4), 16) - 1 do list[#list + 1] = r8(0x1ed4 + i) end
      error(DRY_STOP, 0)
    end
    local h = DRY[op] or (DRY_PURE[op] and H[op])
    if not h then error(DRY_STOP, 0) end
    return h(cc, pc + 1, slf)
  end
  M.exec = exec
  M.dry = true
  pcall(M.call, c, off, self)
  M.dry = false
  exec = raw
  M.exec = raw
  for i, a in ipairs(DRY_AREAS) do mem.write(a[1], snap[i]) end
  return list
end

-- Self-check: run each op and compare the next pc with the decoder (--vm-check).
function M.enable_check()
  local raw = exec
  exec = function(c, pc, self)
    local op = c.b[pc]
    local expect = (op ~= 0x01 and op ~= 0x02 and op ~= 0x03 and op ~= 0x28 and op ~= 0x14) and skip_op(c, pc) or nil
    local nxt, ax = raw(c, pc, self)
    if expect and nxt ~= expect then
      G.log(string.format("VM CHECK: op %02x at %04x returned %04x, decoder says %04x", op, pc, nxt, expect))
    end
    return nxt, ax
  end
  M.exec = exec
end

function M.init(game) G = game end

return M
