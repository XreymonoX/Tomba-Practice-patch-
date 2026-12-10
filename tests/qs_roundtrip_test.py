#!/usr/bin/env python3
"""Quick Save -> another area -> back -> Quick Load: the GAME copy must come back intact
(psxemu interpreter; not DuckStation). Works with both variants.

usage: qs_roundtrip_test.py IMAGE.bin BOOT.state      (BOOT.state = mkboot.py state of that same image)

Before v0.38.15 / v0.38.14-qsfix the CD loader thread stack overwrote GAME+0x208..0x290 of the Quick Save
copy on every area load; with v0.38.14 this test fails (bytes 0x218.. differ).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from h import *

img, boot = sys.argv[1], sys.argv[2]
G, P = 0x8009BCC8, 0x800A5398
SEED = 0x1F800200
DRAWTXT = 0x80023AA4
s16 = lambda v: v - 0x10000 if v & 0x8000 else v
results = []
def check(name, cond, detail=''):
    results.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + name + ('  ' + str(detail) if detail else ''), flush=True)

h = H(img); m, c = h.m, h.c
texts = []
def tr(cpu, pc):
    if pc == DRAWTXT:
        p = cpu.R[7]; s = bytearray()
        for i in range(40):
            b = cpu.r8(p + i)
            if not b: break
            s.append(b)
        texts.append(s.decode('latin1'))
def press(b, n=3, after=6): h.frames(n, b); h.frames(after, 0)
pos = lambda: (c.r32(P + 0x10), c.r32(P + 0x14), c.r32(P + 0x18))
loaded = lambda: (c.r16(0x8009C610), c.r16(0x8009C612))
def game(): return bytes(c.r8(G + i) for i in range(0x988))

def menu_item(idx):
    """opens the menu, moves to option idx (0..8) and presses X"""
    press(L1 | L2 | R1)
    for i in range(10): press(UP, 2, 3)
    for i in range(idx): press(DOWN, 2, 3)
    press(X)
def wait_msg(prefix, frames=60):
    for i in range(frames):
        texts.clear(); h.frames(1, 0)
        hit = [t for t in texts if t.startswith(prefix)]
        if hit: return hit[0]
    return None
def wait_gameplay(area, sect, limit=120):
    for i in range(limit):
        h.frames(10, 0)
        if h.task() == (1, 1, 1, 1) and loaded() == (area, sect) and c.r8(0x1F8001CE): return True
    return False
def warp(area, sect):
    c.w16(G + 0x434, area); c.w16(G + 0x436, sect); c.w16(G + 0x440, 0)
    t = 0x801FD800                       # task 0 (gameplay); the current-task pointer may not point to it between frames
    c.w16(t + 0x4C, 7); c.w16(t + 0x4E, 0)
    return wait_gameplay(area, sect)
def settle(frames=60):
    for i in range(frames): h.frames(1, 0)

m.load_state(boot)
px = lambda: c.r32(P + 0x10)
for k in range(12):
    for i in range(4): h.frames(3, X); h.frames(12, 0)
    x0 = px(); h.frames(20, RIGHT)
    if px() != x0: break
settle(30)
c.trace = tr
press(L2 | START); settle(10)
gq = game(); pq = pos(); secq = loaded()
ok1 = warp(1, 0); ok2 = warp(*secq)
settle(30)
press(L2 | SELECT); settle(80)
g_now = game()
diff = [i for i in range(0x100, 0x400) if g_now[i] != gq[i]]
check('Quick Load after going to AREA01 and back: GAME+0x100..0x3FF intact', ok1 and ok2 and not diff, [hex(i) for i in diff[:8]])
check('Quick Load: position', pos()[0] == pq[0], (pq, pos()))
print('\n%d/%d passed' % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
