#!/usr/bin/env python3
"""Regression test of a Tomba! Practice build in the Tombi-Decomp psxemu (HLE interpreter, NOT DuckStation/hardware).

usage: regress.py IMAGE.bin [--state boot.state] [--save-boot boot.state] [--png out_prefix]
"""
import sys, os, struct, argparse, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from h import *

ap = argparse.ArgumentParser()
ap.add_argument('image')
ap.add_argument('--state')
ap.add_argument('--save-boot')
ap.add_argument('--report', help='build_report.json (extension addresses)')
a = ap.parse_args()

h = H(a.image)
m, c = h.m, h.c
results = []
def check(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print(('PASS ' if cond else 'FAIL ') + name + ('  ' + str(detail) if detail else ''), flush=True)

ENTRY, HUD, SIG, SIGADDR = 0x8009A468, 0x8009A680, (0x3C015052, 0x34224331), 0x80099FB0
if a.report:
    r = json.load(open(a.report))
    if 'extension' in r:
        sy = r['extension']['symbols']
        ENTRY, HUD = int(sy['practiceExtensionEntry'], 16), int(sy['practiceHudDrawWrapper'], 16)
        SIG = (0x43525054, None)
        SIGADDR = int(sy['practiceHeader'], 16)
GAME = 0x8009BCC8
SETAREA = 0x8001CF7C
DRAWTXT = 0x80023AA4
calls = {}
texts = []
def trace(cpu, pc):
    if pc in (0x80099FB0, ENTRY, SETAREA, DRAWTXT, 0x8005B7E0):
        calls[pc] = calls.get(pc, 0) + 1
    if pc == DRAWTXT:
        p = cpu.R[7]; s = bytearray()
        for i in range(32):
            b = cpu.r8(p + i)
            if not b: break
            s.append(b)
        texts.append((cpu.R[4], cpu.R[5], s.decode('latin1')))

if a.state:
    m.load_state(a.state)
else:
    # Same intro progression as earlier project validation: tap X to advance dialogue.
    for i in range(45):
        h.frames(3, X); h.frames(30, 0)
    if a.save_boot:
        m.save_state(a.save_boot)
c = m.cpu
c.trace = trace

def press(btn, hold=3, after=6):
    h.frames(hold, btn); h.frames(after, 0)

t = h.task()
check('boot: gameplay task state0==1', t and t[0] == 1, h.info())
check('ext: extension signature', c.r32(SIGADDR) == SIG[0] and (SIG[1] is None or c.r32(SIGADDR + 4) == SIG[1]), hex(SIGADDR))
h.frames(10, 0)
check('ext: entry called each frame', calls.get(ENTRY, 0) >= 9, calls.get(ENTRY))

# --- Practice menu
texts.clear()
press(L1 | L2 | R1)
check('menu: L1+L2+R1 opens', c.r8(0x801FFB04) == 1)
h.frames(2, 0)
check('menu: text drawn', any('PRACTICE' in s for _, _, s in texts), texts[-1:] if texts else None)
press(X)
check('menu: X toggles SPEED ON', c.r8(0x801FFB05) == 1)
texts.clear(); h.frames(2, 0)
check('menu: shows SPEED ON', any(s in ('PRACTICE: SPEED ON', '>SPEED: ON') for _, _, s in texts), [s for *_, s in texts])
if SIG[1] is None:   # multi-option menu (>= 0.38.6)
    press(DOWN); press(X); texts.clear(); h.frames(2, 0)
    check('menu: down + X turns BOSS on', c.r8(0x801FECE5) == 1 and '>BOSS:  ON' in [s for *_, s in texts], [s for *_, s in texts])
    press(X); press(UP)
    check('menu: X again turns BOSS off and up returns to SPEED', c.r8(0x801FECE5) == 0 and c.r8(0x801FECE6) == 0)
if any(s == ' INPUT: OFF' or s == '>INPUT: OFF' for _, _, s in texts) or c.r8(0x801FECE6) == 0 and SIG[1] is None:
    press(DOWN); press(DOWN); press(X); texts.clear(); h.frames(2, 0)
    menu_input_on = c.r8(0x801FECE7) == 1
    check('menu: INPUT ON', menu_input_on and '>INPUT: ON' in [s for *_, s in texts], [s for *_, s in texts])
    press(UP); press(UP)
if any(s in (' PIG:   OFF', '>PIG:   OFF') for _, _, s in texts):
    for i in range(4): press(DOWN)
    press(X); texts.clear(); h.frames(2, 0)
    check('menu: PIG ON (fifth option)', c.r8(0x801FECEF) == 1 and '>PIG:   ON' in [s for *_, s in texts], [s for *_, s in texts])
    press(X); texts.clear(); h.frames(2, 0)
    check('menu: X turns PIG off', c.r8(0x801FECE6) == 4 and c.r8(0x801FECEF) == 0, [s for *_, s in texts])
    for i in range(6): press(DOWN)
    texts.clear(); h.frames(2, 0)
    shown = [s for *_, s in texts]
    if any(x.endswith('SAVE 1') for x in shown):     # variant full (>= 0.38.15)
        check('menu: SAVE 1/2 and LOAD 1/2 at the end; the cursor stops at LOAD 2',
              c.r8(0x801FECE6) == 8 and all(x in shown for x in (' SAVE 1', ' SAVE 2', ' LOAD 1', '>LOAD 2')), shown)
    else:                                            # variant qsfix
        check('menu: the cursor stops at PIG (variant qsfix)', c.r8(0x801FECE6) == 4, shown)
    for i in range(8): press(UP)
press(CIR)
check('menu: Circle closes', c.r8(0x801FFB04) == 0)

# --- Input viewer (INPUT ON): only the pressed buttons, in a row at the bottom left
if SIG[1] is None and c.r8(0x801FECE7) == 1:
    calls_dt = []
    def tr3(cpu, pc):
        trace(cpu, pc)
        if pc == DRAWTXT:
            p = cpu.R[7]
            calls_dt.append((cpu.R[4], cpu.R[5], cpu.R[6], bytes(cpu.read(p, 2))))
    c.trace = tr3
    h.frames(1, RIGHT | L1 | CIR); calls_dt.clear(); h.frames(1, RIGHT | L1 | CIR)
    c.trace = trace
    row = [(x, y, col, s) for x, y, col, s in calls_dt if y in (196, 200, 204)]
    exp = [(40, 196, 10, b'\x66\x67'), (40, 204, 10, b'\x76\x77'),    # right arrow (icon 3, arrow palette)
           (54, 196, 9, b'\x6a\x6b'), (54, 204, 9, b'\x7a\x7b'),     # circle (icon 5, button palette)
           (68, 200, 0, b'L1')]
    check('input: right + circle as icons and L1 as text, in order', row == exp, row)
    V = m.gpu.vram
    up = all(V[304 + y, 320:352].any() for y in (4, 8, 12))
    check('input: icons uploaded to VRAM (320,304) and palettes to rows 505/506',
          up and V[505, 368 + 8] == 0x2B44 and V[506, 368 + 15] == 0x35AD, (up, hex(int(V[505, 376])), hex(int(V[506, 383]))))
    calls_dt.clear(); c.trace = tr3; h.frames(2, 0); c.trace = trace
    check('input: nothing when no button is pressed', not [1 for x, y, col, s in calls_dt if y in (196, 200, 204)], calls_dt)
    c.w8(0x801FECE7, 0)

# --- Speedometer: inject velH (test value) right before the wrapper reads it
texts.clear()
for v in (512, -512, 0, 32767):
    c.w16(0x800A5418, v & 0xFFFF)
    texts.clear()
    # set value immediately before the draw hook runs: use trace on wrapper
    def tr2(cpu, pc, v=v):
        trace(cpu, pc)
        if pc == HUD:
            cpu.w16(0x800A5418, v & 0xFFFF)
    c.trace = tr2
    h.frames(1, 0)
    c.trace = trace
    exp = 'SPD %03d' % min(999, (abs(v) * 15) >> 6)
    got = [s for *_, s in texts if s.startswith('SPD')]
    check('speed: velH=%d -> %s' % (v, exp), exp in got, got)

# --- Quick save / load
before = calls.get(SETAREA, 0)
press(L2 | START, 3, 10)
if SIG[1] is None:   # >= 0.38.15: Quick Save in VRAM (slot 0: x 896, metadata in row 490)
    vmagic = int(m.gpu.vram[490, 896]) | int(m.gpu.vram[490, 897]) << 16
    check('qs: L2+START writes the checkpoint (magic TOLS in VRAM)', vmagic == 0x534C4F54 and c.r32(0x801FF400) == 0x534C4F54, hex(vmagic))
else:
    check('qs: L2+START writes QSAV magic', c.r32(0x801FF150) == 0x51534156, hex(c.r32(0x801FF150)))
saved = c.r8(GAME + 0x987)
c.w8(GAME + 0x987, saved ^ 0xA5)
press(L2 | SELECT, 3, 10)
check('ql: L2+SELECT restores GAME byte', c.r8(GAME + 0x987) == saved, (hex(saved), hex(c.r8(GAME + 0x987))))
check('ql: calls setAreaModeFromSection', calls.get(SETAREA, 0) > before)
h.frames(120, 0)
check('ql: back to gameplay after reload', h.task() and h.task()[0] == 1 and c.r8(0x801FFAFD) == 0, (h.info(), c.r8(0x801FFAFD)))

# --- Restart section
before = calls.get(SETAREA, 0)
press(L1 | SELECT, 3, 10)
check('restart: L1+SELECT calls setAreaModeFromSection', calls.get(SETAREA, 0) > before)
h.frames(120, 0)
check('restart: back to gameplay', h.task() and h.task()[0] == 1, h.info())

# --- Speed still visible after reloads
texts.clear(); h.frames(2, 0)
check('speed: still drawn after reloads', any(s.startswith('SPD') for *_, s in texts))

# --- Quick Load with Tomba under control: he must stand still, in place, with the same facing
P = 0x800A5398
px = lambda: c.r32(P + 0x10)
for k in range(12):                      # finish the opening dialogue until the pad moves Tomba
    for i in range(4): press(X, 3, 12)
    x0 = px(); h.frames(20, RIGHT)
    if px() != x0: break
check('control: Tomba responds to the pad', px() != x0)
for facing, walk, other in ((1, LEFT, RIGHT), (0, RIGHT, LEFT)):
    h.frames(12, walk); h.frames(25, 0)
    sx, sy, sface = px(), c.r32(P + 0x14), c.r16(P + 0x2E) & 1
    press(L2 | START, 3, 5)
    scam = tuple(c.r32(0x801FF4D4 + 4 * i) for i in range(3)) if SIG[1] is None else None   # checkpoint camera (META + 0xA8 + 0x2C)
    h.frames(30, other); h.frames(5, 0)
    moved = px()
    press(L2 | SELECT, 3, 0)
    xs = []; cams = []; ys = []
    for i in range(45):
        h.frames(1, 0); xs.append(px()); ys.append(c.r32(P + 0x14)); cams.append(tuple(c.r32(0x1F8000EC + 4 * i) for i in range(3)))
    tag = 'left' if facing else 'right'
    check('ql still (%s): saved facing %s' % (tag, tag), sface == facing, sface)
    check('ql still (%s): final x == saved x' % tag, xs[-1] == sx, (hex(sx), hex(xs[-1]), hex(moved)))
    check('ql still (%s): no movement for 45 frames' % tag, len(set(xs[3:])) == 1, sorted(set(map(hex, xs)))[:6])
    # the game's idle animation lowers Tomba by 8 units for 1 frame now and then:
    # compare the stable height (the most frequent one), not a single frame
    ystable = max(set(ys[5:]), key=ys[5:].count)
    check('ql still (%s): stable y == saved y' % tag, ystable == sy, (hex(sy), hex(ystable)))
    if SIG[1] is None:   # source builds >= 0.38.3: camera restored
        d0 = max(abs(((a - b + 0x80000000) & 0xFFFFFFFF) - 0x80000000) for a, b in zip(cams[0], scam)) / 65536
        check('ql camera (%s): at the saved point from the first frame (< 1 unit)' % tag, d0 < 1, ([hex(v) for v in scam], [hex(v) for v in cams[0]]))
        dcam = max(abs(((a - b + 0x80000000) & 0xFFFFFFFF) - 0x80000000) for a, b in zip(cams[-1], scam)) / 65536
        check('ql camera (%s): no travel afterwards (< 2 units)' % tag, dcam < 2, dcam)
    check('ql still (%s): facing restored' % tag, (c.r16(P + 0x2E) & 1) == facing, c.r16(P + 0x2E))
    check('ql still (%s): normal mode, zero speed, tangible' % tag,
          c.r8(P + 4) == 1 and c.r16(P + 0x80) == 0 and c.r8(P) == 1, (c.r8(P + 4), c.r16(P + 0x80), c.r8(P)))
    check('ql still (%s): restorePending finished' % tag, c.r8(0x801FFAFD) == 0)
    check('ql still (%s): ground flag restored' % tag, c.r8(0x8009BCA2) == 1, c.r8(0x8009BCA2))
    x0 = px(); h.frames(15, other); h.frames(3, 0)
    check('ql still (%s): the pad still moves Tomba' % tag, px() != x0)

# --- Section restart after Quick Load: back to the entrance, not to the checkpoint
cam0 = lambda: c.r32(0x1F8000EC)
press(L1 | SELECT, 3, 0); h.frames(80, 0)
ref = (px(), cam0())                       # reference restart
h.frames(25, RIGHT); h.frames(10, 0)
texts.clear(); press(L2 | START, 3, 2)
if SIG[1] is None:
    check('message: QS: SAVED', any(s == 'QS: SAVED' for *_, s in texts))
h.frames(20, RIGHT); h.frames(5, 0)
texts.clear(); press(L2 | SELECT, 3, 2)
if SIG[1] is None:
    check('message: QL: LOADED', any(s == 'QL: LOADED' for *_, s in texts))
h.frames(40, 0)
qlpos = px()
h.frames(20, RIGHT); h.frames(5, 0)
texts.clear(); press(L1 | SELECT, 3, 2)
if SIG[1] is None:
    check('message: SECTION RESTART', any(s == 'SECTION RESTART' for *_, s in texts))
h.frames(78, 0)
check('restart after QL: Tomba at the entrance, not at the checkpoint', px() == ref[0] and px() != qlpos, (hex(ref[0]), hex(px()), hex(qlpos)))
check('restart after QL: spawn camera', cam0() == ref[1], (hex(ref[1]), hex(cam0())))

# --- Contiguous sections: GAME.selectedSection != LOADED_SECTION (AREA00 after the river)
if SIG[1] is None:
    h.frames(20, RIGHT); h.frames(10, 0)
    c.w16(0x8009BCCA, 1); h.frames(5, 0)     # same as updateA00ScrollController does
    texts.clear(); press(L2 | START, 3, 2)
    check('subsection: Quick Save works', any(s == 'QS: SAVED' for *_, s in texts), sorted(set(s for *_, s in texts)))
    sx = px()
    h.frames(20, LEFT); h.frames(5, 0)
    texts.clear(); press(L2 | SELECT, 3, 0); h.frames(45, 0)
    check('subsection: Quick Load returns to the point', px() == sx and c.r16(0x8009BCCA) == 1, (hex(sx), hex(px()), c.r16(0x8009BCCA)))
    h.frames(20, LEFT); h.frames(5, 0)
    press(L1 | SELECT, 3, 0); h.frames(80, 0)
    check('subsection: restart goes to the entrance of the loaded section', px() == ref[0] and c.r16(0x8009BCCA) == c.r16(0x8009C612), (hex(ref[0]), hex(px()), c.r16(0x8009BCCA)))
    # unsafe condition -> message with the letter
    c.w8(0x1F8001CC, 1); texts.clear(); press(L2 | START, 3, 2); c.w8(0x1F8001CC, 0)
    check('message NOT AVAILABLE HERE with reason', any(s == 'NOT AVAILABLE HERE: M' for *_, s in texts), sorted(set(s for *_, s in texts)))
    h.frames(60, 0)

# --- Quick Load with a save from another section: does nothing and says so
if SIG[1] is None:
    real = int(m.gpu.vram[490, 906])          # saved section (CK_AREASECT, low halfword) in VRAM
    m.gpu.vram[490, 906] = real ^ 1
    before = calls.get(SETAREA, 0); texts.clear()
    press(L2 | SELECT, 3, 5)
    check('ql other section: no restart', calls.get(SETAREA, 0) == before)
    check('ql other section: on-screen message', any(s == 'QL: SAVE IS FROM ANOTHER SECTION' for *_, s in texts), sorted(set(s for *_, s in texts)))
    h.frames(100, 0); texts.clear(); h.frames(2, 0)
    check('ql other section: the message goes away', not any(s.startswith('QL:') for *_, s in texts))
    m.gpu.vram[490, 906] = real

# --- R2 opens the native save menu only with the "R2 SAVE" option on (>= 0.38.10; always before)
before_task = h.task()
if SIG[1] is None and c.r8(0x801FECEE) == 0:
    press(R2, 3, 30)
    check('r2: with R2 SAVE OFF the menu does not open', h.task() == before_task, (before_task, h.task()))
    press(L1 | L2 | R1)
    for i in range(3): press(DOWN)
    press(X); texts.clear(); h.frames(2, 0)
    check('menu: R2 SAVE ON', c.r8(0x801FECEE) == 1 and '>R2 SAVE: ON' in [s for *_, s in texts], [s for *_, s in texts])
    press(CIR)
    before_task = h.task()
press(R2, 3, 30)
check('r2: native menu opens (task changes)', h.task() != before_task, (before_task, h.task()))

n_ok = sum(1 for r in results if r[1])
print('\n%d/%d passed' % (n_ok, len(results)))
json.dump([{'test': n, 'pass': p, 'detail': str(d)} for n, p, d in results], open(os.path.splitext(os.path.basename(a.image))[0] + '_regress.json', 'w'), indent=1)
