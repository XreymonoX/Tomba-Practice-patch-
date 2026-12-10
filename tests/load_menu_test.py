#!/usr/bin/env python3
"""Practice menu during an area change (the dancing-pigs loading screen).

usage: load_menu_test.py IMAGE.bin BOOT.state AREA OFFSETS [HOLD_FRAMES]
  OFFSETS: frames after starting the transition at which L1+L2+R1 is pressed (e.g. 0,30,52,84,98,140,158)

The menu must only open in normal gameplay (not during the transition) and, in every case, the area must
finish loading and Tomba must move. On hardware the bug was a hang when the menu was drawn from the
dispatcher during the load; the interpreter does not reproduce it, so this checks the condition instead.
"""
import sys; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from h import *
from psxemu import capture
img, boot, area = sys.argv[1], sys.argv[2], int(sys.argv[3])
offs = [int(x) for x in sys.argv[4].split(',')]
hold = int(sys.argv[5]) if len(sys.argv) > 5 else 4
G, P = 0x8009BCC8, 0x800A5398
h = H(img); m, c = h.m, h.c; m.load_state(boot)
px = lambda: c.r32(P + 0x10)
for k in range(12):
    for i in range(4): h.frames(3, X); h.frames(12, 0)
    x0 = px(); h.frames(20, RIGHT)
    if px() != x0: break
h.frames(10, 0)
pre = '/tmp/prewarp_%d.state' % area
results = []
m.save_state(pre)
for off in offs:
    m.load_state(pre)
    c.w16(G + 0x434, area); c.w16(G + 0x436, 0); c.w16(G + 0x440, 0)
    t = c.r32(0x1F8001D4); c.w16(t + 0x4C, 7); c.w16(t + 0x4E, 0)
    opened = None; err = None
    for f in range(330):
        pad = 0
        if off <= f < off + hold: pad = L1 | L2 | R1
        elif off + hold + 6 <= f < off + 80: pad = [DOWN, 0, X, 0, UP, 0][(f // 4) % 6]
        try:
            h.frames(1, pad)
        except Exception as e:
            err = repr(e)[:120]; break
        if c.r8(0x801FFB04) and opened is None: opened = f
    # close the menu if it stayed open and check that Tomba moves
    ok = False
    if not err:
        try:
            if c.r8(0x801FFB04): h.frames(3, CIR); h.frames(5, 0)
            x0 = px(); h.frames(30, RIGHT); ok = px() != x0 and h.task() == (1, 1, 1, 1)
        except Exception as e:
            err = repr(e)[:120]
    results.append(ok and (opened is None or opened >= 150))
    print('offset %3d: menu opened at f=%s  %s  task=%s pc=%s' % (off, opened, 'OK' if ok else 'FAIL ' + str(err), h.task(), hex(c.pc)), flush=True)
    if not ok:
        capture.frame_image(m).convert('RGB').save('/tmp/loadfuzz_%d_%d.png' % (area, off))
print('\n%d/%d passed' % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
