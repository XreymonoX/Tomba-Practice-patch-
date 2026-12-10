#!/usr/bin/env python3
"""Run-time check of dead-code candidates: references in RAM with each area's overlays loaded, and execution.

usage: dead_code_runtime.py IMAGE.bin BOOT.state AREAS ADDR:SIZE[,ADDR:SIZE...]
  e.g. dead_code_runtime.py out/x.bin boot.state 1,3,4,5,6,9,10,14,2,8 800448D4:568,8005606C:536

For every area: warp there, move around for a while, then scan the whole RAM for jal/j/raw words/lui+addiu pairs
that point at each candidate, and report whether any instruction inside a candidate was executed.
A usable candidate shows no references and no executions in every area.
"""
import struct, sys
from collections import Counter
from _common import *  # noqa: F403

img, boot, areas = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(',')]
C = {}
for item in sys.argv[4].split(','):
    a, s = item.split(':')
    C[int(a, 16)] = int(s, 0)
h = H(img); m, c = h.m, h.c
m.load_state(boot)
executed = Counter()
ranges = [(a, a + s) for a, s in C.items()]


def tr(cpu, pc):
    for a, b in ranges:
        if a <= pc < b:
            executed[a] += 1


def ramscan():
    ws = struct.unpack('<%dI' % 0x80000, bytes(c.mem[:0x200000]))
    want = {}
    for a in C:
        want[0x0C000000 | ((a >> 2) & 0x3FFFFFF)] = a; want[0x08000000 | ((a >> 2) & 0x3FFFFFF)] = a; want[a] = a
    refs = Counter()
    for i, w in enumerate(ws):
        if w in want:
            addr = 0x80000000 + 4 * i; a = want[w]
            if not (a <= addr < a + C[a]):
                refs[a] += 1
        if w >> 26 == 0xF and 0x8001 <= (w & 0xFFFF) <= 0x8007:
            r = (w >> 16) & 31; hi = (w & 0xFFFF) << 16
            for j in range(i + 1, min(i + 16, len(ws))):
                w2 = ws[j]
                if w2 >> 26 in (9, 0xD) and (w2 >> 21) & 31 == r:
                    lo = w2 & 0xFFFF
                    t = (hi + (lo - 0x10000 if (lo & 0x8000 and w2 >> 26 == 9) else lo)) & 0xFFFFFFFF
                    if t in C:
                        refs[t] += 1
    return refs


take_control(h)
c.trace = tr
for area in areas:
    ok = warp(h, area)
    wander(h, 240)
    r = ramscan()
    print('area %2d %s  RAM refs %s  executed %s' % (area, 'loaded' if ok else 'NOT LOADED',
          {hex(k): v for k, v in r.items()}, {hex(k): v for k, v in executed.items()}), flush=True)
