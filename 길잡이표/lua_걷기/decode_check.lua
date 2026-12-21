-- Decoder check: follows the flow of every scene script and op 5f sub-script in the data
-- and writes one line per decoded op ("TAG offset next-offset", "!!" where decoding fails).
-- The same listing from the reference disassembler must be identical.

local vm = require("vm")

return function(out_path)
  local lines, subs, nrec, nerr = {}, {}, 0, 0
  local function dump(tag, code, roots)
    local seen, errors = vm.walk(code, roots)
    local offs = {}
    for a in pairs(seen) do offs[#offs + 1] = a end
    table.sort(offs)
    for _, a in ipairs(offs) do
      local n = seen[a]
      lines[#lines + 1] = n and string.format("%s %x %x", tag, a, n) or string.format("%s %x !!", tag, a)
      if n and code.b[a] == 0x5f then
        local id = code.b[a + 1] | code.b[a + 2] << 8
        subs[id] = true
      end
    end
    nerr = nerr + #errors
    nrec = nrec + 1
  end
  for _, tag in ipairs(scene.list()) do
    local s = res.get(tag)
    dump(tag, vm.code_from_string(s, res.id(tag)), vm.scene_roots(s))
  end
  local ids = {}
  for id in pairs(subs) do ids[#ids + 1] = id end
  table.sort(ids)
  for _, id in ipairs(ids) do
    local s = res.get(id)
    if s then dump("sub " .. res.tag(id), vm.code_from_string(s, id), { 0 }) end
  end
  local f = assert(io.open(out_path, "wb"))
  f:write(table.concat(lines, "\n"), "\n")
  f:close()
  engine.log(string.format("decode check: %d records (%d scenes, %d sub-scripts), %d ops, %d errors -> %s",
    nrec, #scene.list(), #ids, #lines, nerr, out_path))
end
