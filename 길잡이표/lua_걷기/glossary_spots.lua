-- lang: dev-fields key scene who
-- Places of the glossary's side lines (lua/glossguide.lua): made by
-- 구4_도구\사전\glossary_spots.py from lua/glossary_data.lua and the scripts. A line
-- (its key, as glossary.lua names it) and the places that say it: kind obj n (talk / animation of object n) or rec n
-- (examine record n) of scene `scene` (a place's own scene: the way into the line's scene,
-- when it plays by itself on entering), and the ways: lists of terms (mainguide_data's
-- forms, and "job:j=s" job j in state s, "taken:j" job j taken, "party:c" c in the party),
-- one of which must hold.
-- A mod's line has the places of that mod's data.
return {
  { key = "A#72@048d", scene = "A#16", who = "", spots = {
    { kind = "rec", n = 20, ways = { { "job:95=3" } } },
    { kind = "rec", n = 21, ways = { { "job:95=3" } } },
    { kind = "rec", n = 22, ways = { { "job:95=3" } } },
  } },
  { key = "A#16@1940", scene = "A#16", who = "", spots = {
    { kind = "rec", n = 9, ways = { {  } } },
  } },
  { key = "C#1@06e9", scene = "C#1", who = "쿨러", spots = {
    { kind = "obj", n = 4, ways = { { "0x0" }, { "!0x0" } } },
  } },
  { key = "A#35@1010", scene = "A#35", who = "디너켄", spots = {
    { kind = "obj", n = 2, ways = { { "!0x451", "!0x53", "0x54" } } },
    { kind = "obj", n = 3, ways = { { "!0x451", "!0x53", "0x54" } } },
  } },
  { key = "initial-scenario-restore.A#21.event1.14", scene = "A#21", who = "스튜워트", spots = {
    { scene = "A#22", kind = "rec", n = 0, ways = { { "job:153=2", "!0x104", "!party:5" } } },
  } },
  { key = "initial-scenario-restore.A#21.event1.15", scene = "A#21", who = "어빈", spots = {
    { scene = "A#22", kind = "rec", n = 0, ways = { { "job:153=2", "!0x104", "!party:5" } } },
  } },
  { key = "initial-scenario-restore.A#21.event1.16", scene = "A#21", who = "스튜워트", spots = {
    { scene = "A#22", kind = "rec", n = 0, ways = { { "job:153=2", "!0x104", "!party:5" } } },
  } },
  { key = "initial-scenario-restore.A#21.event1.20", scene = "A#21", who = "어빈", spots = {
    { scene = "A#22", kind = "rec", n = 0, ways = { { "job:153=2", "!0x104", "!party:5" } } },
  } },
  { key = "initial-scenario-restore.A#21.event1.21", scene = "A#21", who = "스튜워트", spots = {
    { scene = "A#22", kind = "rec", n = 0, ways = { { "job:153=2", "!0x104", "!party:5" } } },
  } },
  { key = "E#30@0eb4", scene = "E#30", who = "승려", spots = {
    { kind = "obj", n = 12, ways = { {  } } },
  } },
  { key = "initial-scenario-restore.C#41.hook1.35", scene = "C#41", who = "루키어스", spots = {
    { kind = "obj", n = 1, ways = { { "!0x53", "!0x54", "!0x841", "job:55=2" } } },
  } },
  { key = "D#34@0dc0", scene = "D#34", who = "수사나", spots = {
    { kind = "obj", n = 4, ways = { { "!0x53", "0x54", "0x75" } } },
  } },
  { key = "E#30@0fe7", scene = "E#30", who = "「진실의 섬」", spots = {
    { kind = "rec", n = 33, ways = { {  } } },
    { scene = "E#27", kind = "rec", n = 33, ways = { {  } } },
  } },
  { key = "D#2@1403", scene = "D#2", who = "아료", spots = {
    { kind = "obj", n = 22, ways = { { "0x53" } } },
  } },
  { key = "D#34@0f3a", scene = "D#34", who = "수사나", spots = {
    { kind = "obj", n = 4, ways = { { "0x53" } } },
  } },
  { key = "C#80@0133", scene = "C#41", who = "가웨인", spots = {
    { kind = "obj", n = 1, ways = { { "!0x863", "job:55=2" } } },
  } },
  { key = "C#80@020f", scene = "C#41", who = "도리아 교수", spots = {
    { kind = "obj", n = 1, ways = { { "!0x863", "job:55=2" } } },
  } },
  { key = "C#80@02bf", scene = "C#41", who = "가웨인", spots = {
    { kind = "obj", n = 1, ways = { { "!0x863", "job:55=2" } } },
  } },
  { key = "C#80@03e2", scene = "C#41", who = "도리아 교수", spots = {
    { kind = "obj", n = 1, ways = { { "!0x863", "job:55=2" } } },
  } },
  { key = "C#80@0461", scene = "C#41", who = "가웨인", spots = {
    { kind = "obj", n = 1, ways = { { "!0x863", "job:55=2" } } },
  } },
  { key = "C#80@0516", scene = "C#41", who = "도리아 교수", spots = {
    { kind = "obj", n = 1, ways = { { "!0x863", "job:55=2" } } },
  } },
  { key = "initial-scenario-restore.A#16.touch2.2", scene = "A#16", who = "<4정령의 서>", spots = {
    { kind = "rec", n = 26, ways = { {  } } },
  } },
  { key = "C#45@10df", scene = "C#45", who = "이둔", spots = {
    { scene = "C#14", kind = "rec", n = 1, ways = { { "!0x8b", "0x7a", "0x7b", "0x7c", "0x7d", "!0x8c" } } },
  } },
  { key = "C#45@11ce", scene = "C#45", who = "이둔", spots = {
    { scene = "C#14", kind = "rec", n = 1, ways = { { "!0x8b", "0x7a", "0x7b", "0x7c", "0x7d", "!0x8c" } } },
  } },
  { key = "C#45@1213", scene = "C#45", who = "네프티스", spots = {
    { scene = "C#14", kind = "rec", n = 1, ways = { { "!0x8b", "0x7a", "0x7b", "0x7c", "0x7d", "!0x8c" } } },
  } },
  { key = "C#45@123a", scene = "C#45", who = "스코티아", spots = {
    { scene = "C#14", kind = "rec", n = 1, ways = { { "!0x8b", "0x7a", "0x7b", "0x7c", "0x7d", "!0x8c" } } },
  } },
  { key = "C#45@1264", scene = "C#45", who = "잘", spots = {
    { scene = "C#14", kind = "rec", n = 1, ways = { { "!0x8b", "0x7a", "0x7b", "0x7c", "0x7d", "!0x8c" } } },
  } },
  { key = "C#45@128a", scene = "C#45", who = "어빈", spots = {
    { scene = "C#14", kind = "rec", n = 1, ways = { { "!0x8b", "0x7a", "0x7b", "0x7c", "0x7d", "!0x8c" } } },
  } },
  { key = "C#45@1299", scene = "C#45", who = "이둔", spots = {
    { scene = "C#14", kind = "rec", n = 1, ways = { { "!0x8b", "0x7a", "0x7b", "0x7c", "0x7d", "!0x8c" } } },
  } },
  { key = "E#27@1008", scene = "E#27", who = "승려", spots = {
    { kind = "obj", n = 12, ways = { { "0xa" }, { "!0xa" } } },
  } },
  { key = "initial-scenario-restore.E#27.talk1.1", scene = "E#27", who = "승려", spots = {
    { kind = "obj", n = 12, ways = { { "!0x26", "0xa" }, { "!0x26", "!0xa" } } },
  } },
  { key = "D#24@0502", scene = "D#24", who = "어빈", spots = {
    { scene = "D#24", kind = "rec", n = 4, ways = { { "!0xa14" } } },
  } },
  { key = "A#35@173d", scene = "A#35", who = "디너켄", spots = {
    { kind = "obj", n = 2, ways = { { "!0x53", "0x451", "0x54" }, { "!0x451", "!0x53", "0x54" } } },
    { kind = "obj", n = 3, ways = { { "!0x53", "0x451", "0x54" }, { "!0x451", "!0x53", "0x54" } } },
  } },
  { key = "B#9@10ac", scene = "B#9", who = "오레시아 원장", spots = {
    { kind = "obj", n = 1, ways = { { "!0x53", "0x54", "0x60d" }, { "!0x53", "!0x60d", "0x54" } } },
  } },
  { key = "D#34@0bce", scene = "D#34", who = "롯소", spots = {
    { kind = "obj", n = 3, ways = { { "0x53" } } },
  } },
  { key = "C#80@055c", scene = "C#41", who = "가웨인", spots = {
    { kind = "obj", n = 1, ways = { { "!0x863", "job:55=2" } } },
  } },
  { key = "B#9@14d9", scene = "B#9", who = "미스런", spots = {
    { kind = "obj", n = 2, ways = { { "0x53" } } },
  } },
  { key = "B#10@0332", scene = "B#10", who = "드라크 할아버지", spots = {
    { kind = "obj", n = 1, ways = { { "0x53", "0x611" }, { "!0x611", "0x53" } } },
  } },
  { key = "E#63@0450", scene = "E#12", who = "마티", spots = {
    { kind = "obj", n = 4, ways = { { "0x41", "0x53" } } },
    { kind = "obj", n = 5, ways = { { "0x41", "0x53" } } },
    { kind = "obj", n = 6, ways = { { "0x41", "0x53" } } },
    { kind = "obj", n = 7, ways = { { "0x41", "0x53" } } },
  } },
  { key = "A#35@1443", scene = "A#35", who = "디너켄", spots = {
    { kind = "obj", n = 2, ways = { { "!0x451", "!0x53", "0x54" } } },
    { kind = "obj", n = 3, ways = { { "!0x451", "!0x53", "0x54" } } },
  } },
  { key = "A#35@18fb", scene = "A#35", who = "디너켄", spots = {
    { kind = "obj", n = 2, ways = { { "0x452", "0x53" }, { "!0x452", "0x53" } } },
    { kind = "obj", n = 3, ways = { { "0x452", "0x53" }, { "!0x452", "0x53" } } },
  } },
  { key = "C#45@0cb3", scene = "C#45", who = "레뮤라스", spots = {
    { scene = "C#14", kind = "rec", n = 1, ways = { { "!0x8b", "0x7a", "0x7b", "0x7c", "0x7d", "!0x8c" } } },
  } },
  { key = "A#16@19c4", scene = "A#16", who = "", spots = {
    { kind = "rec", n = 10, ways = { {  } } },
  } },
  { key = "A#16@1aaf", scene = "A#16", who = "", spots = {
    { kind = "rec", n = 12, ways = { {  } } },
  } },
  { key = "A#21@0477", scene = "A#21", who = "미리건16세", spots = {
    { kind = "rec", n = 11, ways = { { "!0x2", "party:2" } } },
  } },
  { key = "A#21@04fd", scene = "A#21", who = "미리건16세", spots = {
    { kind = "rec", n = 11, ways = { { "0x2", "party:2" }, { "!0x2", "party:2" } } },
  } },
  { key = "A#22@08ce", scene = "A#22", who = "문지기", spots = {
    { kind = "obj", n = 3, ways = { { "!party:2" } } },
  } },
  { key = "E#11@05a6", scene = "E#11", who = "칼포", spots = {
    { kind = "obj", n = 8, ways = { { "!0x53" } } },
  } },
  { key = "E#26@1ae3", scene = "E#26", who = "승려", spots = {
    { kind = "obj", n = 23, ways = { {  } } },
  } },
  { key = "E#25@0940", scene = "E#25", who = "승려", spots = {
    { kind = "obj", n = 7, ways = { {  } } },
  } },
  { key = "E#25@09da", scene = "E#25", who = "승려", spots = {
    { kind = "obj", n = 8, ways = { {  } } },
  } },
  { key = "E#25@0a44", scene = "E#25", who = "승려", spots = {
    { kind = "obj", n = 9, ways = { {  } } },
  } },
  { key = "E#25@0a92", scene = "E#25", who = "승려", spots = {
    { kind = "obj", n = 10, ways = { {  } } },
  } },
  { key = "E#25@0ad2", scene = "E#25", who = "승려", spots = {
    { kind = "obj", n = 11, ways = { {  } } },
  } },
  { key = "E#25@0c08", scene = "E#25", who = "승려", spots = {
    { kind = "obj", n = 14, ways = { { "!0x5d" } } },
  } },
  { key = "D#3@1208", scene = "D#3", who = "첸트", spots = {
    { kind = "obj", n = 9, ways = { { "!0xa48", "job:108=2" } } },
  } },
  { key = "initial-scenario-restore.A#14.npc1.2", scene = "A#14", who = "비숍", spots = {
    { kind = "obj", n = 18, ways = { { "!job:24=2" } } },
  } },
  { key = "A#16@0ad9", scene = "A#16", who = "어빈", spots = {
    { kind = "obj", n = 4, ways = { { "!party:3", "job:7=2" } } },
  } },
  { key = "initial-scenario-restore.A#16.talk2.1", scene = "A#16", who = "박사", spots = {
    { kind = "rec", n = 7, ways = { { "!0x1d", "!0x3", "!0x53", "!0x54" } } },
  } },
  { key = "initial-scenario-restore.A#16.talk3.2", scene = "A#16", who = "박사", spots = {
    { kind = "rec", n = 7, ways = { { "!0x3", "!0x53", "!0x54", "0x1d" } } },
  } },
  { key = "initial-scenario-restore.A#16.touch1.2", scene = "A#16", who = "<필딘의 수수께끼>", spots = {
    { kind = "rec", n = 25, ways = { {  } } },
  } },
  { key = "D#14@09ab", scene = "D#14", who = "피에트", spots = {
    { kind = "obj", n = 13, ways = { { "!0x53", "!0x54" } } },
  } },
  { key = "A#16@1be3", scene = "A#16", who = "(전위문 전승·번역판)", spots = {
    { kind = "rec", n = 23, ways = { { "!taken:7", "0x54", "job:7=3" } } },
  } },
  { key = "A#16@1cd9", scene = "A#16", who = "해설", spots = {
    { kind = "rec", n = 23, ways = { { "!taken:7", "0x54", "job:7=3" } } },
  } },
  { key = "D#0@09bb", scene = "D#0", who = "리무즈", spots = {
    { kind = "obj", n = 23, ways = { { "!0x53", "0x54" } } },
  } },
  { key = "D#14@0a4a", scene = "D#14", who = "피에트", spots = {
    { kind = "obj", n = 13, ways = { { "!0x53", "0x54" } } },
  } },
  { key = "initial-scenario-restore.E#25.talk7.1", scene = "E#25", who = "가웨인", spots = {
    { kind = "obj", n = 17, ways = { { "0x10d" } } },
  } },
  { key = "initial-scenario-restore.E#25.talk2.1", scene = "E#25", who = "승려", spots = {
    { kind = "obj", n = 5, ways = { { "!0x5e", "0x5d", "0xc5c" } } },
  } },
  { key = "initial-scenario-restore.G#74.touch1.1", scene = "G#74", who = "루티스", spots = {
    { kind = "rec", n = 8, ways = { { "!0xe4f", "party:10" } } },
  } },
  { key = "G#74@06aa", scene = "G#74", who = "어빈", spots = {
    { scene = "G#74", kind = "rec", n = 1, ways = { { "!0xe01" } } },
  } },
  { key = "G#74@06ba", scene = "G#74", who = "루티스", spots = {
    { scene = "G#74", kind = "rec", n = 1, ways = { { "!0xe01" } } },
  } },
  { key = "G#74@06d5", scene = "G#74", who = "어빈", spots = {
    { scene = "G#74", kind = "rec", n = 1, ways = { { "!0xe01" } } },
  } },
  { key = "G#74@076c", scene = "G#74", who = "루티스", spots = {
    { scene = "G#74", kind = "rec", n = 1, ways = { { "!0xe01" } } },
  } },
  { key = "B#20@0622", scene = "B#20", who = "카보촌장", spots = {
    { kind = "obj", n = 1, ways = { { "!0x53", "!0x666", "!0x7c", "0x54" } } },
  } },
  { key = "B#20@0902", scene = "B#20", who = "루티스", spots = {
    { kind = "obj", n = 2, ways = { { "!0x667" } } },
  } },
  { key = "B#20@0a10", scene = "B#20", who = "카보촌장", spots = {
    { kind = "obj", n = 2, ways = { { "!0x667" } } },
  } },
  { key = "A#35@15ce", scene = "A#35", who = "어빈", spots = {
    { kind = "obj", n = 2, ways = { { "!0x451", "!0x53", "0x54" } } },
    { kind = "obj", n = 3, ways = { { "!0x451", "!0x53", "0x54" } } },
  } },
  { key = "A#16@1a48", scene = "A#16", who = "", spots = {
    { kind = "rec", n = 11, ways = { {  } } },
  } },
  { key = "C#74@0444", scene = "C#41", who = "어빈", spots = {
    { kind = "obj", n = 1, ways = { { "!0x838", "job:55=2" } } },
  } },
  { key = "C#74@0503", scene = "C#41", who = "도리아 교수", spots = {
    { kind = "obj", n = 1, ways = { { "!0x838", "job:55=2" } } },
  } },
  { key = "C#74@06c7", scene = "C#41", who = "도리아 교수", spots = {
    { kind = "obj", n = 1, ways = { { "!0x838", "job:55=2" } } },
  } },
  { key = "E#30@0dc1", scene = "E#30", who = "승려", spots = {
    { kind = "obj", n = 10, ways = { {  } } },
  } },
  { key = "F#14@0b27", scene = "F#14", who = "리멘", spots = {
    { kind = "obj", n = 9, ways = { { "!0xd14", "0x7a" } } },
  } },
  { key = "D#3@0734", scene = "D#3", who = "파이스", spots = {
    { kind = "obj", n = 8, ways = { { "0x53" } } },
  } },
}
