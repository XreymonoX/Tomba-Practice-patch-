#!/usr/bin/env python3
"""AREA14 fight restart with the BOSS option (psxemu interpreter; not DuckStation).

usage: boss_test.py IMAGE.bin BOOT.state [SECTION]   (BOOT.state = mkboot.py state of that same image)

Takes Tomba to AREA14/SECTION through the game's own areaTransitionHandler (mode 7), lets the Evil Pig
introduce itself, simulates damage and restarts: with BOSS OFF (no introduction, damaged health) and with
BOSS ON via L1+SELECT (introduction again and entrance health); R1+SELECT does not restart.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from h import *

img, boot = sys.argv[1], sys.argv[2]
sect = int(sys.argv[3]) if len(sys.argv) > 3 else 0
G, P = 0x8009BCC8, 0x800A5398
INTRO_TALK, MSGBOX, SETAREA, DRAWTXT = 0x8011E55C, 0x800307AC, 0x8001CF7C, 0x80023AA4
INTRO_FLAG = 0x8009C273 + sect
results = []
def check(name, cond, detail=''):
    results.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + name + ('  ' + str(detail) if detail else ''), flush=True)

h = H(img); m, c = h.m, h.c
calls, texts = {}, []
def tr(cpu, pc):
    if pc in (INTRO_TALK, MSGBOX, SETAREA): calls[pc] = calls.get(pc, 0) + 1
    if pc == DRAWTXT:
        p = cpu.R[7]; s = bytearray()
        for i in range(40):
            b = cpu.r8(p + i)
            if not b: break
            s.append(b)
        texts.append(s.decode('latin1'))

m.load_state(boot)
px = lambda: c.r32(P + 0x10)
for k in range(12):                      # opening AREA00 dialogue until Tomba can be controlled
    for i in range(4): h.frames(3, X); h.frames(12, 0)
    x0 = px(); h.frames(20, RIGHT)
    if px() != x0: break
c.trace = tr
c.w16(G + 0x434, 14); c.w16(G + 0x436, sect); c.w16(G + 0x440, 0)   # nextArea/Section/SpawnPoint
t = c.r32(0x1F8001D4); c.w16(t + 0x4C, 7); c.w16(t + 0x4E, 0)       # areaTransitionHandler
for i in range(60):
    h.frames(10, 0)
    if h.task()[0] == 1 and c.r16(0x8009C610) == 14 and calls.get(INTRO_TALK, 0) > 30: break
check('boss room AREA14/%d loaded' % sect, c.r16(0x8009C610) == 14 and c.r16(0x8009C612) == sect)
for i in range(40): h.frames(3, X); h.frames(10, 0)        # close the introduction
check('introduction the first time', calls.get(MSGBOX, 0) == 1 and c.r8(INTRO_FLAG) == 2, (calls.get(MSGBOX, 0), c.r8(INTRO_FLAG)))
entry = c.r8(G + 0x10)
m.save_state('/tmp/_boss_fight.state')

def restart(boss_on, combo):
    m.load_state('/tmp/_boss_fight.state'); c.trace = tr
    c.w8(G + 0x10, 1); c.w16(P + 0x98, 1)                    # simulated damage
    if boss_on:
        h.frames(3, L1 | L2 | R1); h.frames(4, 0); h.frames(3, DOWN); h.frames(4, 0)
        h.frames(3, X); h.frames(4, 0); h.frames(3, CIR); h.frames(4, 0)
    calls.clear(); texts.clear()
    h.frames(3, combo); h.frames(70, 0)
    return calls.get(MSGBOX, 0), c.r8(G + 0x10), [s for s in dict.fromkeys(texts) if not s.startswith('SPD')]

mb, hp, tx = restart(False, L1 | SELECT)
check('BOSS OFF: restart without introduction, same health', mb == 0 and hp == 1 and 'SECTION RESTART' in tx, (mb, hp, tx))
mb, hp, tx = restart(True, L1 | SELECT)
check('BOSS ON (L1+SELECT): introduction again', mb == 1, mb)
check('BOSS ON (L1+SELECT): entrance health', hp == entry, (hp, entry))
check('BOSS ON (L1+SELECT): BOSS RESTART message', 'BOSS RESTART' in tx, tx)
calls.clear()
mb, hp, tx = restart(True, R1 | SELECT)
check('R1+SELECT does not restart', calls.get(SETAREA, 0) == 0 and hp == 1, (calls.get(SETAREA, 0), hp))
print('\n%d/%d passed' % (sum(results), len(results)))
