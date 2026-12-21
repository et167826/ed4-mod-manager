-- Rides within a scene (a mine cart): record -> where it puts the player down.
-- gap: taken only while no figure can stand there (라엘's teleport over a broken bridge).
-- Written by tools/ride_probe.py; read by lua/jobguide.lua (scene_rides).
return {
  ["J#100"] = { { rec = 4, x = 16, y = 13, z = 7, gap = { 16, 18, 7 } }, { rec = 5, x = 16, y = 23, z = 7, gap = { 16, 18, 7 } } },
  ["J#125"] = { { rec = 2, x = 16, y = 13, z = 7, gap = { 16, 18, 7 } }, { rec = 3, x = 16, y = 23, z = 7, gap = { 16, 18, 7 } } },
  ["J#136"] = { { rec = 2, x = 119, y = 19, z = 6 }, { rec = 3, x = 105, y = 62, z = 6 } },
  ["J#138"] = { { rec = 2, x = 73, y = 13, z = 6 }, { rec = 3, x = 116, y = 24, z = 6 } },
  ["J#139"] = { { rec = 2, x = 110, y = 41, z = 6 }, { rec = 3, x = 70, y = 41, z = 6 } },
  ["J#85"] = { { rec = 2, x = 16, y = 13, z = 7, gap = { 16, 18, 7 } }, { rec = 3, x = 16, y = 23, z = 7, gap = { 16, 18, 7 } } },
}
