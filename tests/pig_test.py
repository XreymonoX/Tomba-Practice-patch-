#!/usr/bin/env python3
"""Evil Pig marker (PIG option) in an AREA14 fight (psxemu interpreter; not DuckStation).

usage: pig_test.py IMAGE.bin BOOT.state [SECTION]   (BOOT.state = mkboot.py state of that same image)

Takes Tomba to the room through the game's own areaTransitionHandler, turns PIG on in the menu and, with
Tomba moving and attacking at random, checks over several teleports:
  - outside the teleport: a white + on every visible destination and a blue [ ] on the predicted one;
    during the wait, the countdown (pig timer + 1) next to it
  - the [ ] of the last frame before the teleport is where the red [+] then appears, and the pig
    reappears at that destination
With a 4th argument (prefix) it saves PNG captures of the prediction and of the teleport.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from h import *
import random
from psxemu import capture

img, boot = sys.argv[1], sys.argv[2]
sect = int(sys.argv[3]) if len(sys.argv) > 3 else 0
G, P, POOL, DRAWTXT = 0x8009BCC8, 0x800A5398, 0x800A5970, 0x80023AA4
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
        texts.append((s16(cpu.R[4] & 0xFFFF), s16(cpu.R[5] & 0xFFFF), cpu.R[6], s.decode('latin1')))
def press(b, n=3, after=6): h.frames(n, b); h.frames(after, 0)

m.load_state(boot)
px = lambda: c.r32(P + 0x10)
for k in range(12):                      # opening AREA00 dialogue until Tomba can be controlled
    for i in range(4): h.frames(3, X); h.frames(12, 0)
    x0 = px(); h.frames(20, RIGHT)
    if px() != x0: break
h.frames(10, 0)
c.w16(G + 0x434, 14); c.w16(G + 0x436, sect); c.w16(G + 0x440, 0)
t = c.r32(0x1F8001D4); c.w16(t + 0x4C, 7); c.w16(t + 0x4E, 0)
for i in range(120):
    h.frames(10, 0)
    if h.task()[2] == 1 and c.r16(0x8009C610) == 14 and c.r16(0x8009C612) == sect: break
check('warp a AREA14/%d' % sect, c.r16(0x8009C610) == 14 and c.r16(0x8009C612) == sect)
c.trace = tr
press(L1 | L2 | R1)
for i in range(4): press(DOWN)
press(X); press(CIR)
check('PIG ON', c.r8(0x801FECEF) == 1)
for i in range(40): h.frames(3, X); h.frames(10, 0)      # introduction
pig = next((POOL + 0xD4 * i for i in range(200) if c.r8(POOL + 0xD4 * i) and c.r8(POOL + 0xD4 * i + 2) == 59 + sect and c.r32(POOL + 0xD4 * i + 0x94)), None)
check('Evil Pig in the object pool', pig, hex(pig or 0))

def visible_count():
    tab = c.r32(pig + 0x94); cx = c.r16(0x1F8000EE); cy = c.r16(0x1F8000F2)
    return sum(1 for k in range(16) if ((c.r16(tab + 8 * k) - cx + 0xA0) & 0xFFFF) < 0x141
               and ((c.r16(tab + 8 * k + 2) - cy + 0x6E) & 0xFFFF) < 0xDD)
shots = sys.argv[4] if len(sys.argv) > 4 else None
rng = random.Random(sect); inp = 0
seen = 0; prev_frame = None; pending = None; bad_dots = bad_count = frames_pred = counts = missing = 0
shot_pred = shot_tele = False
for f in range(2600):
    if f % 20 == 0:
        inp = rng.choice([0, LEFT, RIGHT, LEFT | X, RIGHT | X, SQU, 0, 0])
    texts.clear(); h.frames(1, inp)
    st = (c.r8(pig + 4), c.r8(pig + 5), c.r8(pig + 6))
    red = [t for t in texts if t[3] == '[+]' and t[2] == 2]
    frame = [t for t in texts if t[3] == '[ ]' and t[2] == 1]
    dots = [t for t in texts if t[3] == '+' and t[2] == 0]
    num = [t for t in texts if t[2] == 1 and t[3].isdigit()]
    if frame:
        frames_pred += 1
        if abs(len(dots) + 1 - visible_count()) > 1:
            bad_dots += 1; print('   +', len(dots), 'visibles', visible_count(), 'estado', st, flush=True)
        if st[0] == 1 and st[1] == 2:
            counts += 1
            # the first wait frame has no number (timer not loaded yet)
            if not num: missing += 1
            elif abs(int(num[0][3]) - (s16(c.r16(pig + 0x20)) + 1)) > 2:
                bad_count += 1; print('   cuenta', num[:1], 'timer', s16(c.r16(pig + 0x20)), 'estado', st, flush=True)
        if shots and not shot_pred and num and len(dots) >= 3:
            capture.frame_image(m).convert('RGB').save(shots + '_prediccion.png'); shot_pred = True
        prev_frame = frame[0]
    if red and pending is not None:            # it teleports again if it lands far from Tomba (state 5)
        e = c.r32(pig + 0x94) + 8 * c.r16(pig + 0xAE)
        pending = (s16(c.r16(e)), s16(c.r16(e + 2)))
    if red and pending is None and prev_frame is not None:
        d = max(abs(red[0][0] - prev_frame[0]), abs(red[0][1] - prev_frame[1]))
        e = c.r32(pig + 0x94) + 8 * c.r16(pig + 0xAE)
        pending = (s16(c.r16(e)), s16(c.r16(e + 2)))
        check('teleport %d: the previous [ ] was where the red [+] appears' % (seen + 1), d <= 6, (prev_frame[:2], red[0][:2]))
        if shots and not shot_tele:
            capture.frame_image(m).convert('RGB').save(shots + '_teleport.png'); shot_tele = True
    if pending and not red and st[1] != 0:
        p = (s16(c.r16(pig + 0x12)), s16(c.r16(pig + 0x16)))
        check('teleport %d: the pig reappears at the destination' % (seen + 1), p == pending, (p, pending))
        seen += 1; pending = None; prev_frame = None
        if seen >= 3: break
check('prediction drawn with + on the visible destinations', frames_pred > 100 and bad_dots * 50 <= frames_pred, (frames_pred, bad_dots))
check('wait countdown == pig timer', counts > 20 and bad_count == 0 and missing * 8 <= counts, (counts, bad_count, missing))
check('tres teletransportes observados', seen == 3)
print('\n%d/%d passed' % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
