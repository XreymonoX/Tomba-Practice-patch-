#!/usr/bin/env python3
"""Lists every store into a RAM range during an area transition, with its PC and stack pointer.
This is how the CD loader thread stack (thread 2, from 0x801FF400 down) was found inside the Practice reserve.

usage: reserve_writers.py IMAGE.bin BOOT.state AREA [LO_HEX HI_HEX]   (default range: the reserve 0x801FEBF8..0x801FFBF8)

Note: the interpreter's store hook recompiles code and is fragile; use a fresh BOOT.state.
"""
import sys
from collections import Counter
from _common import *  # noqa: F403

img, boot, area = sys.argv[1], sys.argv[2], int(sys.argv[3])
LO = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x801FEBF8
HI = int(sys.argv[5], 16) if len(sys.argv) > 5 else 0x801FFBF8
h = H(img); m, c = h.m, h.c
m.load_state(boot)
print('task table (stack top, gp):', [(hex(c.r32(TASK0 + 0x70 * i + 8)), hex(c.r32(TASK0 + 0x70 * i + 0x10))) for i in range(3)])
take_control(h)
rng = {}


def hook(cpu, pc, addr, val, size):
    a = addr | 0x80000000
    if LO <= a < HI:
        r = rng.setdefault(pc, [a, a, cpu.R[29]]); r[0] = min(r[0], a); r[1] = max(r[1], a)


c.set_store_hook(hook)
warp(h, area)
c.set_store_hook(None)
for pc, (a, b, sp) in sorted(rng.items(), key=lambda kv: kv[1][0]):
    print('  pc %08X writes %08X..%08X  sp %08X' % (pc, a, b, sp))
