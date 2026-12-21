"""Finds the rides of the game (a mine cart) and writes lua/rides_data.lua.

Usage:
  python ride_probe.py GAME_DIR [--lua LUA_DIR] [--jobs N] [--work DIR]

A ride is a record stepped on whose script carries the player to another place of the same
scene. The guides' walk (lua/jobguide.lua) knows only steps on foot and exits; with this
table it also goes on from a ride's record to where the ride puts the player down.

GAME_DIR holds lantern.exe (and its data). Each record the engine lists (--ride-records:
stepped on, not asking the action key, leading to no other scene) is tried in a headless
run: the player is put on its first cell, nothing is pressed, and after RUN_TICKS ticks his
place is read (--dump-at). It is tried twice, as the game starts and with the chapter flags
0x54 and 0x53 set. A record is a ride when the player ends in the same scene, off the
record and at least MIN_DIST cells from it, at the same place in both tries: an event that
runs only at one time of the story (a push back at the start, a scene of the story) is not.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

RUN_TICKS = 520
MIN_DIST = 4
FLAG_SETS = ['', '0x54,0x53']
# records moved by a scene of the story, not a ride: (scene, record)
NOT_RIDES = {('A#0', 7), ('G#9', 3)}
# 라엘's teleport over the broken bridges before 피트동굴, 쿠쿠일동굴 and 비샤나동굴 (asked for
# in a talk, so not found by the runs): scene -> its records at the lower and the upper end.
# Taken only while the bridge is broken: no figure can stand on its middle, BRIDGE_GAP.
TELEPORTS = {'J#85': (2, 3), 'J#100': (4, 5), 'J#125': (2, 3)}
TELEPORT_TO = ((16, 13, 7), (16, 23, 7))
BRIDGE_GAP = (16, 18, 7)

SCENE_RE = re.compile(r'^scene (\S+) ')
OBJ0_RE = re.compile(r'^obj  0: x +(\d+) y +(\d+) z +(\d+)')


def run(exe, args, cwd):
    p = subprocess.run([exe] + args, cwd=cwd, capture_output=True, timeout=300)
    return p.stdout.decode('utf-8', 'replace') + p.stderr.decode('utf-8', 'replace')


def try_record(exe, game, lua, rec, flags):
    tag, k, x0, x1, y0, y1, z, rx, ry = rec[:9]
    warp = f'{x0} {y0} {z}' + (f' {rx} {ry}' if rx != '' else '')
    args = ['--headless', '--lua', lua, '--scene', tag, '--warp', warp,
            '--ticks', str(RUN_TICKS), '--dump-at', str(RUN_TICKS - 10)]
    if flags:
        args += ['--main-guide-flags', flags]
    out = run(exe, args, game)
    scene, pos = None, None
    for line in out.splitlines():
        m = SCENE_RE.match(line)
        if m:
            scene = m.group(1)
        m = OBJ0_RE.match(line)
        if m:
            pos = tuple(int(v) for v in m.groups())
    return scene, pos


def is_ride(rec, scene, pos):
    tag, k, x0, x1, y0, y1 = rec[0], *map(int, rec[1:6])
    if scene != tag or not pos:
        return False
    x, y, _ = pos
    if x > 0x7f or y > 0x4f:
        return False
    dx = max(x0 - x, 0, x - x1)
    dy = max(y0 - y, 0, y - y1)
    return max(dx, dy) >= MIN_DIST


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('game')
    ap.add_argument('--lua', default=os.path.join(ROOT, 'lua'))
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--work', default=None, help='folder for the record list (default: a temporary one)')
    a = ap.parse_args()
    game = os.path.abspath(a.game)
    exe = os.path.join(game, 'lantern.exe')
    lua = os.path.abspath(a.lua)
    work = a.work or tempfile.mkdtemp(prefix='ride_probe_')
    os.makedirs(work, exist_ok=True)
    listing = os.path.join(work, 'ride_records.tsv')
    run(exe, ['--headless', '--lua', lua, '--ride-records', listing], game)
    recs = [l.rstrip('\n').split('\t') for l in open(listing, encoding='utf-8') if l.strip()]
    print(f'{len(recs)} records to try', file=sys.stderr)

    tasks = [(rec, fl) for rec in recs for fl in FLAG_SETS]
    with ThreadPoolExecutor(a.jobs) as pool:
        results = list(pool.map(lambda t: try_record(exe, game, lua, *t), tasks))

    ends = {}
    for (rec, fl), (scene, pos) in zip(tasks, results):
        key = (rec[0], int(rec[1]))
        ends.setdefault(key, []).append(pos if is_ride(rec, scene, pos) else None)
    rides = {}
    for key, places in ends.items():
        if key in NOT_RIDES:
            continue
        if places[0] and all(p == places[0] for p in places):
            rides[key] = places[0]
            print(f'ride {key[0]} record {key[1]} -> {places[0]}', file=sys.stderr)
        elif any(places):
            print(f'not a ride {key[0]} record {key[1]}: {places}', file=sys.stderr)

    by_scene = {}
    for (tag, k), (x, y, z) in sorted(rides.items()):
        by_scene.setdefault(tag, []).append(f'{{ rec = {k}, x = {x}, y = {y}, z = {z} }}')
    for tag, recs in TELEPORTS.items():
        for k, (x, y, z) in zip(recs, TELEPORT_TO):
            gap = ', '.join(map(str, BRIDGE_GAP))
            by_scene.setdefault(tag, []).append(f'{{ rec = {k}, x = {x}, y = {y}, z = {z}, gap = {{ {gap} }} }}')
    lines = ['-- Rides within a scene (a mine cart): record -> where it puts the player down.',
             "-- gap: taken only while no figure can stand there (라엘's teleport over a broken bridge).",
             '-- Written by tools/ride_probe.py; read by lua/jobguide.lua (scene_rides).',
             'return {']
    for tag in sorted(by_scene):
        lines.append(f'  ["{tag}"] = {{ ' + ', '.join(by_scene[tag]) + ' },')
    lines.append('}')
    out = os.path.join(lua, 'rides_data.lua')
    with open(out, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'{len(rides)} rides written to {out}', file=sys.stderr)


if __name__ == '__main__':
    main()
