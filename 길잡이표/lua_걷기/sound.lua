-- Sound: the engine's calls into the sound driver (int 64h) and the driver itself.
--
-- The engine (DATA11 #0) talks to the resident driver DATA10 #0 (int 64h handler at
-- 0x265). In the Korean release that driver passes everything on to the sound host
-- (DRIVER.EXE, int 69h), which streams track N as ED4-NN.RAW from the CD and plays
-- EFFECT\*.EFC (C++ side: src/audio.h).
--   ah=2 dx=rid  select the track whose resource id is dx: index+1 in the table of 54
--                words at DATA10 #0 + 0x379 (cs:0350); unknown id = none (silence)
--   ah=3         play the selected track from its start (cs:03e5 -> int 69h ax=9)
--   ah=4         stop the music (cs:03fb -> int 69h ax=0Ah); dl is ignored
--   ah=5 al=k    effect k (cs:0407 -> int 69h ax=8)
--   ah=9         music still playing (cs:09c8 -> int 69h ax=0Ch)
--   ah=0Ah       the driver's own effect playing: never in this release (cs:0807)
-- The host plays every track looped except 2 and 54 (DRIVER.EXE seg 2:0853).
-- Music only plays while ds:0x14 bit 1 is set (system menu "BGM"); effects always.
--
-- Music set (lantern.ini music_set, the settings screen's 배경음악, the system menu's 배경음악
-- 판본): original = the tracks above. The others stand in for a track by a table of
-- data/music (a track without a line there, or whose piece cannot be read, plays the original;
-- gain = percent that brings the piece to the loudness of the original track):
--   new4 = the 신4 release's arrangement, the user's 신4 WAVEDV folder (new4_music_dir) by
--          new4.tsv (track, file, gain);
--   ps   = the PlayStation release's piece, read from the user's PS disc image (ps_disc, a .bin
--          or its .cue) by ps.tsv (track, XA file, channel, gain);
--   psp  = the PSP release's piece (the 신4 one's, arranged again), PSP_NN.WAV written from the
--          user's UMD image by tools/extract_psp_music.py into psp_music_dir, by psp.tsv.

local M = {}
local r16, w16 = mem.r16, mem.w16
local snd = sound                 -- C side (script.h)

local tracks                      -- resource id -> track number
local selected                    -- ah=2 result (nil = none)

local SETS = { original = true, new4 = true, ps = true, psp = true }
local ORDER = { "original", "new4", "ps", "psp" }
local LABEL = { original = "원본", new4 = "신4", ps = "PS", psp = "PSP" }
local set = engine.arg("music-set")
if not SETS[set or ""] then set = "original" end

local function full_path(p)       -- a folder or file of lantern.ini, relative to the exe's folder
  if not p or p == "" then return nil end
  if not (p:match("^%a:[/\\]") or p:match("^[/\\]")) then p = engine.exe_dir() .. p end
  return p
end

-- The sets of WAV files in a folder: table, folder option, gain of a line without one.
local FOLDER = { new4 = { "new4.tsv", "new4-music-dir", 174 }, psp = { "psp.tsv", "psp-music-dir", 170 } }
local folder_lines = {}           -- set -> track -> { file, gain }
local function folder_line(name, track)
  local t = folder_lines[name]
  if not t then
    t = {}
    local f = FOLDER[name]
    local s = engine.read_file(engine.exe_dir() .. "data/music/" .. f[1]) or ""
    for line in s:gmatch("[^\r\n]+") do
      local n, file, g = line:match("^(%d+)\t([%w_%.%-]+)\t?(%d*)")
      if n then t[tonumber(n)] = { file, tonumber(g) or f[3] } end
    end
    folder_lines[name] = t
  end
  return t[track]
end
local function folder_file(name, track)
  local e, dir = folder_line(name, track), full_path(engine.arg(FOLDER[name][2]))
  if not e or not dir then return nil end
  if not dir:match("[/\\]$") then dir = dir .. "/" end
  return dir .. e[1]
end

local ps_place                    -- track -> { file, channel, gain } (data/music/ps.tsv)
local function ps_entry(track)
  if not ps_place then
    ps_place = {}
    local s = engine.read_file(engine.exe_dir() .. "data/music/ps.tsv") or ""
    for line in s:gmatch("[^\r\n]+") do
      local t, f, c, g = line:match("^(%d+)\t(%d+)\t(%d+)\t?(%d*)")
      if t then ps_place[tonumber(t)] = { tonumber(f), tonumber(c), tonumber(g) or 100 } end
    end
  end
  return ps_place[track]
end
local function ps_disc() return full_path(engine.arg("ps-disc")) end

-- Track n (1..54) of the chosen set.
local playing_file                -- the piece playing (nil = an original track or none)

local function piece(n)           -- what stands in for track n in the set (nil = the original)
  if FOLDER[set] then return folder_file(set, n) end
  if set == "ps" then
    local e, d = ps_entry(n), ps_disc()
    if e and d then return d .. "|" .. e[1] .. ":" .. e[2] end
  end
  return nil
end

local function music(n, loop)
  local f, ok = piece(n), nil
  if f and set == "ps" then
    local e = ps_entry(n)
    ok = snd.music_xa(n, loop, ps_disc(), e[1], e[2], e[3])
  else
    ok = snd.music(n, loop, f, f and folder_line(set, n)[2] or 100)
  end
  playing_file = ok and f or nil
  return ok
end

local function table_of_tracks()
  if tracks then return tracks end
  tracks = {}
  local d = res.raw("DATA10#0") or ""
  for i = 0, 53 do
    local o = 0x379 + 2 * i
    if o + 2 <= #d then
      local v = d:byte(o + 1) | d:byte(o + 2) << 8
      if not tracks[v] then tracks[v] = i + 1 end
    end
  end
  return tracks
end

-- The 신4 set sometimes has one piece where the original has two (the opening: track 3 for
-- the children, then track 4 when Bellias comes, both in N28, which 신4 plays through):
-- a change to a track whose file is the one playing goes on instead of starting again.
local function same_file(rid)
  if not playing_file or not snd.playing() then return false end
  local n = table_of_tracks()[rid]
  return n ~= nil and piece(n) == playing_file
end

function M.music_on() return r16(0x14) & 2 ~= 0 end

-- int 64h
function M.select(rid) selected = table_of_tracks()[rid] end
function M.play()
  if selected then music(selected, selected ~= 2 and selected ~= 54)
  else snd.stop() end
end

-- The music set: "original", "new4", "ps" or "psp". Changing it plays the track that is playing
-- again from its start in the new set.
function M.music_set() return set end
function M.music_set_label(name) return LABEL[name or set] end
-- The set's files are there: its folder (the first file of its table can be found), the PS
-- disc image.
function M.available(name)
  if name == "original" then return true end
  if FOLDER[name] then                -- the first file of the table can be found
    for t = 1, 54 do
      if folder_line(name, t) then
        local p = folder_file(name, t)
        return p ~= nil and engine.file_time(p) ~= nil
      end
    end
    return false
  end
  if name == "ps" then
    local d = ps_disc()
    return d ~= nil and engine.file_time(d) ~= nil
  end
  return false
end
function M.new4_available() return M.available("new4") end
-- The set after the one in use whose files are there (원본 → 신4 → PS → PSP → 원본).
function M.next_music_set()
  local i = 1
  for k, v in ipairs(ORDER) do if v == set then i = k end end
  for d = 1, #ORDER do
    local v = ORDER[(i - 1 + d) % #ORDER + 1]
    if M.available(v) then return v end
  end
  return set
end
function M.set_music_set(name)
  if not SETS[name] or name == set then return end
  set = name
  local n = snd.track()
  if n ~= 0 then music(n, n ~= 2 and n ~= 54) end
end
function M.stop() snd.stop(); playing_file = nil end
function M.playing() return snd.playing() end
function M.effect(k) snd.effect(k) end

-- cs:de43: the scene music becomes rid ([888E]); the music stops unless it is already
-- that one (and music is on).
function M.prepare(rid)
  w16(0x888e, rid)
  if M.music_on() and (r16(0x214c) == rid or same_file(rid)) then return end
  M.stop()
end

-- cs:de69: start [888E] if music is on: the same id as before only restarts when it has
-- ended; otherwise select it, stop, play.
function M.start()
  if not M.music_on() then return end
  local rid = r16(0x888e)
  if rid ~= 0 and r16(0x214c) == rid then
    if not M.playing() then M.play() end
    return
  end
  if rid ~= 0 and same_file(rid) then w16(0x214c, rid) return end
  w16(0x214c, rid)
  if rid ~= 0 then
    M.select(rid)
    M.stop()
    M.play()
  end
end

-- op 1B / 46 and the system menu (cs:de3e): both steps at once.
function M.bgm(rid)
  M.prepare(rid)
  M.start()
end

-- After loading a save the music of its scene plays again from the start.
function M.reset() w16(0x214c, 0) end

return M
