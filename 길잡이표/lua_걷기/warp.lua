-- Warp destinations (remaster convenience): the groups, places and arrivals of the boost /
-- warp DOS mod (구4_도구/boost_build.py GROUPS, whose places, entrances and base positions
-- are those of the warp table of the Izuren patch, ED4_EXT.DAT), grouped here by region:
-- 노토스 (south of the river at the 보레아스 bridge, between 보른 and 뉴보른), 보레아스 (north
-- of it) and 듀시스 (over the sea, from 세타), each in kinds of place: 마을, 명소, 동굴·미궁,
-- and in 듀시스 봉인의 땅 (the last places); in each the mod's order, but 코르나 after 기아. The region
-- of a place the dialogue does not name is that of its world map place (worldguide.place).
--
-- A place is W(d, scene, entrance, a, c, e[, ovr]): an op 14 of direction d into scene
-- record `scene` at `entrance`, made as if the party stood at
--   hero x = a & 0xFF, camera x = a >> 8, hero y = c & 0xFF, camera y = c >> 8, height e
-- (the previous position ds:0x880A..0x880E of cs:8186 that relative entrances add to).
-- ovr: the entrance's y is absolute in the data, and the table's base y is meant to be
-- added to it as well (Izuren's position overwrite after loading; the DOS mod sets the
-- entrance's relative-y bit, ds:4 bit 0x80, at cs:7c38).
-- { "cond", flag, off, on }: the destination as the field exit has it, off while the flag
-- is clear, on when set.

local M = {}

local function W(d, scene, ent, a, c, e, ovr)
  return { kind = d, rid = scene, entrance = ent, from = { x = a & 0xff, cx = a >> 8,
    y = c & 0xff, cy = c >> 8, z = e, rel_y = ovr or nil } }
end

local function cond(flag, off, on) return { flag = flag, off = off, on = on } end

M.GROUPS = {
  { "노토스", {
    { "마을", {
      { "울트 마을", W(0, 0x0000, 0, 0x0e32, 0x0000, 4) },
      { "필딘", W(1, 0x000a, 1, 0x000f, 0x0000, 3) },
      { "치브리", W(1, 0x001e, 0, 0x000f, 0x0000, 3) },
      { "보른", W(0, 0x1000, 0, 0x0000, 0xfe06, 3) },
    } },
    { "명소", {
      { "전망 좋은 오두막", W(1, 0x0004, 0, 0x000e, 0x0000, 8) },
      { "현자의 관", cond(0x56, W(1, 0x0022, 0, 0x0110, 0x0000, 9), W(1, 0x0023, 0, 0x0110, 0x0000, 9)) },
      { "필딘 채굴소", W(0, 0x9038, 0, 0x0000, 0x0008, 7) },
    } },
    { "동굴·미궁", {
      { "지지키 동굴", W(1, 0x903b, 0, 0x000f, 0x0000, 8) },
      { "피트 동굴", W(0, 0x9055, 0, 0x0000, 0x0007, 7) },
      { "톨카스 동굴", W(1, 0x9058, 0, 0x000f, 0x0000, 9) },
      { "노토스 미궁", W(0, 0x002b, 4, 0x3f4e, 0x141b, 4) },
    } },
  } },
  { "보레아스", {
    { "마을", {
      { "뉴보른", W(0, 0x1002, 0, 0x0000, 0xfe06, 3) },
      { "가든힐", W(3, 0x1012, 2, 0x000f, 0x474f, 7) },
      { "기아", W(0, 0x2014, 0, 0x0000, 0xff0a, 3) },
      { "코르나", cond(0x54, W(1, 0x2000, 0, 0x0010, 0x0000, 3), W(1, 0x2002, 0, 0x0010, 0x0000, 3)) },
      { "바로아", W(3, 0x3000, 0, 0x202f, 0x0000, 3) },
    } },
    { "명소", {
      { "수도원", W(1, 0x100e, 0, 0x000f, 0x0000, 3) },
      { "마법대학교", W(1, 0x2029, 0, 0x0110, 0x0000, 3) },
      { "얼음의 신전", W(1, 0x200e, 0, 0x202f, 0x0000, 5) },
      { "가든힐 유적", W(1, 0x1013, 0, 0x010f, 0x0000, 8) },
      { "사냥꾼 오두막", W(1, 0x2031, 0, 0x000f, 0x0000, 9) },
      { "마타 광산", W(0, 0x9061, 0, 0x0000, 0xf107, 7) },
    } },
    { "동굴·미궁", {
      { "가라일 동굴", W(0, 0x9066, 0, 0xe000, 0xfe06, 7) },
      { "루마 동굴", W(0, 0x905a, 0, 0x0000, 0xff07, 7) },
      { "스콜파 동굴", W(2, 0x905b, 0, 0x0000, 0xfe06, 7) },
      { "골다 동굴", W(1, 0x905f, 0, 0x000f, 0x0000, 8) },
      { "쿠쿠일 동굴", W(0, 0x9064, 0, 0x0000, 0xfe06, 7) },
      { "바딘 동굴", W(2, 0x9076, 0, 0x0000, 0xff07, 7) },
      { "비샤나 동굴", W(0, 0x907d, 0, 0x0000, 0x0007, 9) },
      { "바로아 은광산", W(2, 0x907c, 0, 0x0000, 0xff07, 7) },
      { "이둔굴", W(0, 0x1013, 4, 0x3f4e, 0x141b, 4) },
    } },
  } },
  { "듀시스", {
    { "마을", {
      { "세타", W(1, 0x3002, 2, 0x000f, 0x0000, 3) },
      { "도쿠스", W(1, 0x3022, 0, 0x000f, 0x0000, 3) },
      { "키트", W(0, 0x4000, 3, 0x0000, 0x2107, 7) },
      { "발크드", W(3, 0x400c, 1, 0x404f, 0x0000, 7) },
      { "브리작", W(2, 0x5005, 0, 0x0000, 0x0007, 3) },
      { "카나피아 섬", W(0, 0x5022, 1, 0x3e4d, 0x4149, 11) },
    } },
    { "동굴·미궁", {
      { "사플 동굴", W(1, 0x9095, 0, 0x0010, 0x0000, 8) },
      { "노카크 동굴", W(2, 0x9096, 0, 0x0000, 0xff07, 7) },
      { "샤카 동굴", W(0, 0x9097, 0, 0x0000, 0xff07, 7) },
      { "발파 동굴", W(1, 0x9098, 0, 0x0010, 0x0000, 9) },
      { "다루인 동굴", W(2, 0x909b, 0, 0x0000, 0xff07, 7) },
      { "오오스 동굴", W(2, 0x90b5, 0, 0x0000, 0xfe06, 7) },
      { "에이프 동굴", W(1, 0x90b6, 0, 0x000f, 0x0000, 8) },
      { "프레곤 동굴", W(0, 0x90b7, 0, 0xe200, 0xff07, 7) },
      { "아이톤 동굴", W(1, 0x90b9, 0, 0x000f, 0x0000, 8) },
      { "성스러운 미궁", W(0, 0x4027, 4, 0x3f4e, 0x141b, 4) },
      { "정숙의 미궁", W(1, 0x501e, 0, 0xf807, 0xf0f7, 0) },
    } },
    { "봉인의 땅", {
      { "해저 동굴", W(2, 0x5030, 1, 0x6878, 0x2f37, 3) },
      { "용암 지대", W(1, 0x6014, 2, 0x000f, 0xf5ee, 8, true) },
      { "시공간의 미궁", W(1, 0x601e, 0, 0x2033, 0xfef7, 8, true) },
    } },
  } },
}

-- The arrival of place p (an entry of a group's list) as the flags stand now.
function M.arrival(p)
  local d = p[2]
  if d.flag then
    return require("vm").flag(d.flag) and d.on or d.off
  end
  return d
end


-- Exit positions, for the whole-map view (lua/mapview.lua).

local function u16(s, o) return s:byte(o + 1) | s:byte(o + 2) << 8 end

-- Position standing on exit record p of scene record s: x, y, z (nil = open), camera x, y,
-- open_x / open_y = a coordinate left open in a scene without rooms (not known at all).
-- Room scenes: rx, ry, then x, y, z, flags, w, h, script; others the same without rx, ry.
local function exit_position(s, p, room)
  local cx, cy = nil, nil
  if room then
    local rx, ry = s:byte(p + 1), s:byte(p + 2)
    if rx & 0x80 ~= 0 or ry & 0x80 ~= 0 then return nil end
    local rt = res.get(u16(s, 2))
    if not rt or #rt < 2560 then return nil end
    local sc = rt:byte((ry * 16 + rx) * 10 + 1)
    if sc & 0x80 ~= 0 then return nil end
    cx, cy = (sc & 3) * 32, (sc >> 2 & 7) * 16
    p = p + 2
  end
  local x, y, z, w, h = s:byte(p + 1), s:byte(p + 2), s:byte(p + 3), s:byte(p + 5), s:byte(p + 6)
  local open_x, open_y = x & 0x80 ~= 0 and not cx, y & 0x80 ~= 0 and not cy
  if x & 0x80 ~= 0 then
    x = cx and cx + 15 or 63
  else
    x = x + (w - 1) // 2
  end
  if y & 0x80 ~= 0 then
    y = cy and cy + 8 or 39
  else
    y = y + (h - 1) // 2
  end
  if z & 0x80 ~= 0 then z = nil end
  if not cx then cx, cy = math.max(x - 15, 0), math.max(y - 8, 0) end
  return { x = x, y = y, z = z, cx = cx, cy = cy, open_x = open_x, open_y = open_y }
end

M.exit_position = exit_position

return M
