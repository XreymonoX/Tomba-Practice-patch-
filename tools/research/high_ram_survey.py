#!/usr/bin/env python3
"""Measures how high the game writes in RAM below the task table (0x801FD800): fills LO..0x801FD800 with a pattern
and reports, per area, the lowest/highest address that changed.

usage: high_ram_survey.py IMAGE.bin BOOT.state AREAS [LO_HEX]
Result: the game's data reaches 0x801FD2FB in every area measured; 0x801FD300..0x801FD800 stays free (~1.25 KB).
"""
import sys
from _common import *  # noqa: F403

img, boot, areas = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(',')]
LO = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x801E0000
HI = 0x801FD800
h = H(img); m, c = h.m, h.c
m.load_state(boot)
take_control(h)
pat = bytes([0xA5]) * (HI - LO)
c.mem[LO & 0x1FFFFF:HI & 0x1FFFFF] = pat
for area in areas:
    ok = warp(h, area)
    wander(h, 120)
    cur = bytes(c.mem[LO & 0x1FFFFF:HI & 0x1FFFFF])
    changed = [i for i in (0, len(cur) - 1) if cur[i] != 0xA5]
    hi = next((i for i in range(len(cur) - 1, -1, -1) if cur[i] != 0xA5), None)
    print('area %2d %s  highest changed byte %s' % (area, 'loaded' if ok else 'NOT LOADED',
          hex(LO + hi) if hi is not None else None), flush=True)
