-- Strings dump (--strings-dump OUT.tsv): every string the scripts of the data can show, found by
-- following the flow of every scene script and op 5f sub-script as the VM reads them (scene
-- code with lua/fixes.lua applied, as game.lua loads it), and every scene's name table. The
-- language tables are checked against this list (구4_도구\언어팩\missing.py), so that a string without a
-- translation is found before the game is played.
--
-- One line per string, tab separated: kind, scene, record, offset (hex), op (hex), bytes (hex).
--   kind  T  text of an op (0f dialogue, 15, 58, 3b choice list: the whole operand)
--         N  name table entry op 12 shows: offset = its index k (G.scene_name)
--         P  place name k (DATA12 #8): offset = k
--         M  name of monster m: offset = m
--         J  string of the job records (DATA12 #9): record = job.t (title) / job.a, job.b
--            (description), offset = its offset there
--         D  zero-terminated run of the program's data segment (DATA11 #0 from 0xF480) with Korean
--            in it; offset = its ds address
-- scene = the scene the record runs in (a sub-script: once for each scene that calls it; "item"
-- for the item descriptions, DATA12 #10..#12).
-- A string a mod gave a key (0C <key> after it, lua/lang.lua) is listed with its key, as the data
-- holds it.

local vm = require("vm")
local fixes = require("fixes")

local TEXT_OPS = { [0x0f] = true, [0x15] = true, [0x58] = true, [0x3b] = true }

local function hex(s) return (s:gsub(".", function(c) return string.format("%02x", c:byte()) end)) end

return function(out_path)
  local lines, subs, sub_seen, used = {}, {}, {}, {}
  local function bytes_at(code, a, b)
    local t = {}
    for i = a, b - 1 do t[#t + 1] = string.char(code.b[i]) end
    return table.concat(t)
  end
  -- the operand string of a text op at a (op byte at a), without its terminating zero
  local function operand(code, a)
    local op = code.b[a]
    local start = a + 1
    if op == 0x58 then start = a + 2 elseif op == 0x3b then start = a + 5 end
    local stop = vm.skip_op(code, a)
    return bytes_at(code, start, stop - 1)
  end
  local function scan(scene_tag, rec_tag, code, roots)
    local seen = vm.walk(code, roots)
    local offs = {}
    for a, n in pairs(seen) do if n then offs[#offs + 1] = a end end
    table.sort(offs)
    for _, a in ipairs(offs) do
      local at = { a }
      for _, x in ipairs(vm.inline_ops(code, a)) do at[#at + 1] = x end
      for _, x in ipairs(at) do
        local op = code.b[x]
        if TEXT_OPS[op] then
          lines[#lines + 1] = table.concat({ "T", scene_tag, rec_tag, string.format("%x", x),
            string.format("%02x", op), hex(operand(code, x)) }, "\t")
        elseif op == 0x12 then
          used[scene_tag] = used[scene_tag] or {}
          used[scene_tag][code.b[x + 1]] = true
        elseif op == 0x5f then
          local id = code.b[x + 1] | code.b[x + 2] << 8
          local key = id .. " " .. scene_tag          -- op 12 in it names the calling scene's table
          if not sub_seen[key] then sub_seen[key] = true; subs[#subs + 1] = { id, scene_tag } end
        end
      end
    end
  end
  for _, tag in ipairs(scene.list()) do
    local s = fixes.code(tag, res.get(tag), function() end)
    local code = vm.code_from_string(s, res.id(tag))
    scan(tag, tag, code, vm.scene_roots(s))
  end
  -- item descriptions (field_menu.describe: DATA12 #10..#12 run from 0, in no scene)
  for id = 0xc00a, 0xc00c do
    local s = res.get(id)
    if s then scan("item", res.tag(id), vm.code_from_string(s, id), { 0 }) end
  end
  local i = 1
  while i <= #subs do                      -- sub-scripts may call more sub-scripts
    local id, tag = subs[i][1], subs[i][2]
    local s = res.get(id)
    if s then scan(tag, res.tag(id), vm.code_from_string(s, id), { 0 }) end
    i = i + 1
  end
  -- name table entries op 12 shows (header w17: map code, then the names; G.scene_name)
  for _, tag in ipairs(scene.list()) do
    local s = res.get(tag)
    local ks = {}
    for k in pairs(used[tag] or {}) do ks[#ks + 1] = k end
    table.sort(ks)
    for _, k in ipairs(ks) do
      local o = (s:byte(35) | s:byte(36) << 8) + 1
      for _ = 1, k do o = (s:find("\0", o, true) or #s) + 1 end
      local e = s:find("\0", o, true) or #s + 1
      lines[#lines + 1] = table.concat({ "N", tag, tag, string.format("%x", k), "12", hex(s:sub(o, e - 1)) }, "\t")
    end
  end
  -- place names (DATA12 #8: 6-byte entries, name offset first; the names follow the entries)
  local pl = res.get("DATA12#8") or ""
  local first = #pl
  local k = 0
  while 6 * k + 2 <= first do
    local o = pl:byte(6 * k + 1) | pl:byte(6 * k + 2) << 8
    if o < first then first = o end
    local e = pl:find("\0", o + 1, true) or #pl + 1
    lines[#lines + 1] = table.concat({ "P", "place", "place", string.format("%x", k), "00", hex(pl:sub(o + 1, e - 1)) }, "\t")
    k = k + 1
  end
  -- monster names (record of ds:0x2492 word m, +0x2E, 18 bytes) and the strings of the job
  -- records (DATA12 #9: 8-byte records, the first title offset / 8 of them; each job's title
-- and the two strings of its description after its items, guilds.lua)
  local ds0 = res.get(0xb000):sub(0xf481)
  local function dsw(a) return ds0:byte(a + 1) | ds0:byte(a + 2) << 8 end
  for m = 0, (0x2518 - 0x2492) // 2 - 1 do
    local rec = res.raw(dsw(0x2492 + 2 * m)) or ""
    local nm = (rec:sub(0x2f, 0x40):match("^([^%z]*)")) or ""
    lines[#lines + 1] = table.concat({ "M", "mon", "mon", string.format("%x", m), "00", hex(nm) }, "\t")
  end
  local jb = res.get("DATA12#9") or ""
  local function jstr(o, name)
    local e = jb:find("\0", o + 1, true) or #jb + 1
    lines[#lines + 1] = table.concat({ "J", "job", name, string.format("%x", o), "00", hex(jb:sub(o + 1, e - 1)) }, "\t")
    return e                                 -- offset of the next string
  end
  local njobs = #jb >= 2 and (jb:byte(1) | jb:byte(2) << 8) // 8 or 0
  for j = 0, njobs - 1 do                    -- title; description (two strings) after the items
    local function w(k) return jb:byte(8 * j + k + 1) | jb:byte(8 * j + k + 2) << 8 end
    jstr(w(0), j .. ".t")
    jstr(jstr(w(4), j .. ".a"), j .. ".b")
  end
  -- the program's data segment as the data has it (DATA11 #0 from 0xF480 = ds:0000)
  local img = res.get(0xb000)
  local ds = img:sub(0xf481)
  local p = 1
  while p <= #ds do
    local e = ds:find("\0", p, true) or #ds + 1
    local str = ds:sub(p, e - 1)
    if str:find("[\176-\200][\161-\254]") then
      lines[#lines + 1] = table.concat({ "D", "ds", "ds", string.format("%x", p - 1), "00", hex(str) }, "\t")
    end
    p = e + 1
  end
  engine.write_file(out_path, table.concat(lines, "\n") .. "\n")
  engine.log(string.format("strings dump: %d scenes, %d sub-script calls, %d strings -> %s",
    #scene.list(), #subs, #lines, out_path))
end
