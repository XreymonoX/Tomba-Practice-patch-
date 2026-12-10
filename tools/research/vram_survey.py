#!/usr/bin/env python3
"""Finds VRAM that no area writes: fills every 16x16 block that is still zero during gameplay with a pattern,
visits areas (opening the pause menu in each) and reports which blocks were never overwritten.

usage: vram_survey.py IMAGE.bin BOOT.state AREAS OUT.json
  e.g. vram_survey.py out/x.bin boot.state 1,2,3,4,5,6,8,9,10,13,14 vram.json

Note: the interpreter renders primitives outside VRAM, so this only sees uploads (LoadImage/MoveImage/...), not
drawing. Use it for regions outside the framebuffers only (the game uses 512x240 double buffering, y 0..479).
Result used by the save states: x 384..1023, y 480..511 untouched in areas 1-6, 8-10, 13 and 14.
"""
import json, sys
from _common import *  # noqa: F403

img, boot, areas, out = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(',')], sys.argv[4]
h = H(img); m, c = h.m, h.c
m.load_state(boot)
v = m.gpu.vram          # numpy array [512][1024] of 16-bit pixels
take_control(h)
blk = lambda bx, by: v[by * 16:by * 16 + 16, bx * 16:bx * 16 + 16]
free = [(bx, by) for by in range(32) for bx in range(64) if not blk(bx, by).any()]
PAT = 0x5A5A
for bx, by in free:
    v[by * 16:by * 16 + 16, bx * 16:bx * 16 + 16] = PAT
alive = set(free)
print('zero blocks during gameplay:', len(free), flush=True)
for area in areas:
    ok = warp(h, area)
    wander(h, 80)
    h.frames(4, START); h.frames(40, 0); h.frames(4, X); h.frames(40, 0)
    h.frames(4, CIR); h.frames(20, 0); h.frames(4, START); h.frames(30, 0)
    alive = {b for b in alive if (blk(*b) == PAT).all()}
    region = sum(1 for bx, by in alive if by >= 30 and bx >= 24)
    print('area %2d %s  untouched blocks %d  (x>=384, y>=480: %d / 80)' % (area, 'loaded' if ok else 'NOT LOADED', len(alive), region), flush=True)
json.dump(sorted([list(map(int, b)) for b in alive]), open(out, 'w'))
