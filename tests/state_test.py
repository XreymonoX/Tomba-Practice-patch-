#!/usr/bin/env python3
"""Practice-menu save states (SAVE 1/2, LOAD 1/2) and Quick Save/Load (psxemu interpreter; not DuckStation).
Variant "full" only.

usage: state_test.py IMAGE.bin BOOT.state      (BOOT.state = mkboot.py state of that same image)

  - LOAD of an empty slot shows STATE n: EMPTY
  - SAVE 1 / LOAD 1 in the same section: Tomba returns to the saved position without CD access
  - SAVE 2 in AREA00, warp to AREA01, LOAD 2: back in AREA00 with the saved position, GAME block and health
  - Quick Save, warp to another area and back, Quick Load: the GAME copy is not corrupted (before v0.38.15 the
    CD loader thread overwrote it)
  - SAVE 1 in Evil Pig room 0, warp out, LOAD 1: the fight starts from the introduction with the saved health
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
for k in range(12):                      # opening AREA00 dialogue until Tomba can be controlled
    for i in range(4): h.frames(3, X); h.frames(12, 0)
    x0 = px(); h.frames(20, RIGHT)
    if px() != x0: break
settle(30)
c.trace = tr

# 1) empty slot
menu_item(8)
msg = wait_msg('STATE')
check('LOAD 2 without a save: STATE 2: EMPTY', msg == 'STATE 2: EMPTY', msg)

# 2) same section
h.frames(40, RIGHT); settle(30)
p1 = pos(); sec1 = loaded()
menu_item(5)
msg = wait_msg('STATE')
check('SAVE 1: STATE 1: SAVED', msg == 'STATE 1: SAVED', msg)
h.frames(60, RIGHT); settle(20)
moved = pos() != p1
menu_item(7)
msg = wait_msg('STATE')
settle(60)
check('LOAD 1 in the same section: STATE 1: LOADED and Tomba returns', msg == 'STATE 1: LOADED' and moved and pos()[0] == p1[0] and loaded() == sec1, (msg, moved, p1, pos()))

# 3) across areas, with GAME and seed
c.w8(G + 0x10, 3)                        # different health, to check that it is restored
g_saved_hp = c.r8(G + 0x10)
menu_item(6)
msg = wait_msg('STATE')
seed_saved = c.r32(SEED)
p2 = pos(); sec2 = loaded(); g2 = game()
check('SAVE 2: STATE 2: SAVED', msg == 'STATE 2: SAVED', msg)
ok = warp(1, 0)
check('warp a AREA01', ok, loaded())
c.w8(G + 0x10, 1)
menu_item(8)
msg = wait_msg('STATE', 30)
ok = wait_gameplay(*sec2)
settle(60)
check('LOAD 2 from AREA01: back in the saved section', ok and loaded() == sec2, (msg, loaded(), sec2))
check('LOAD 2: saved position', pos()[0] == p2[0] and abs(s16(pos()[1] >> 16 & 0xFFFF) - s16(p2[1] >> 16 & 0xFFFF)) <= 8, (p2, pos()))
check('LOAD 2: saved health', c.r8(G + 0x10) == g_saved_hp, c.r8(G + 0x10))
g_now = game()
diff = [i for i in range(0x200, 0x400) if g_now[i] != g2[i]]
check('LOAD 2: GAME flags (0x200..0x3FF) equal to the saved ones', not diff, [hex(i) for i in diff[:8]])
x0 = px(); h.frames(30, RIGHT)
check('LOAD 2: Tomba moves afterwards', px() != x0)

# 4) Quick Save across an area load (the loader-thread stack used to overwrite the copy)
settle(20)
press(L2 | START); settle(10)
gq = game(); pq = pos(); secq = loaded()
ok1 = warp(1, 0); ok2 = warp(*secq)
settle(30)
press(L2 | SELECT); settle(80)
g_now = game()
# the loader-thread stack fell on GAME+0x208..0x290 of the old copy; play time (0x8) advances by itself
diff = [i for i in range(0x100, 0x400) if g_now[i] != gq[i]]
check('Quick Load after going to AREA01 and back: GAME+0x100..0x3FF intact', ok1 and ok2 and not diff, [hex(i) for i in diff[:8]])
check('Quick Load: position', pos()[0] == pq[0], (pq, pos()))

# 5) Evil Pig room
ok = warp(14, 0)
for i in range(40): h.frames(3, X); h.frames(10, 0)
c.w8(G + 0x10, 2)
menu_item(5)
msg = wait_msg('STATE')
check('SAVE 1 in the Evil Pig room', ok and msg == 'STATE 1: SAVED', msg)
ok = warp(1, 0)
msgbox = [0]
def tr2(cpu, pc):
    tr(cpu, pc)
    if pc == 0x800307AC: msgbox[0] += 1      # message box: the Evil Pig introduction text
c.trace = tr2
c.w8(G + 0x10, 1)
menu_item(7)
wait_msg('STATE', 30)
ok = wait_gameplay(14, 0)
for i in range(30): h.frames(3, X); h.frames(10, 0)
check('LOAD 1: back in AREA14/0 and the Evil Pig introduces itself again', ok and msgbox[0] >= 1, (loaded(), msgbox[0]))
check('LOAD 1: saved health in the boss room', c.r8(G + 0x10) == 2, c.r8(G + 0x10))

print('\n%d/%d passed' % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
