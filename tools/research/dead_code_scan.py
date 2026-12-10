#!/usr/bin/env python3
"""Static search for dead functions in SCUS_942.36 (USA) that can host extension code.

usage: dead_code_scan.py CLEAN.bin SYMBOL_ADDRS [MIN_SIZE]
  SYMBOL_ADDRS = Tombi-Decomp config/scus94236/symbol_addrs_scus94236.txt (function starts and sizes)

A function is reported when nothing outside its own body refers to its start address:
  - no jal / j to it, no 32-bit word equal to it and no lui/addiu (or lui/ori) pair building it in the EXE;
  - no jal / j / 32-bit word / lui+addiu pair in ANY file of the disc (area overlays, LDAR/LDSYS lists, ...).
This is only the first filter: compressed data is not scanned, so every candidate must then be checked in RAM
with the overlays loaded and at run time (dead_code_runtime.py), and its bounds must be clean (the previous
function ends with jr ra + delay slot). Also search the decompilation sources for callers in any version.
"""
import re, struct, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import psxdisc  # noqa: E402

V = 0x80010000


def words_of(data):
    return struct.unpack('<%dI' % (len(data) // 4), data[:len(data) // 4 * 4])


def refs_in(ws, base=None):
    """Targets referenced by jal/j, raw words and lui/addiu|ori pairs. base = load address (None: unknown)."""
    out = {}
    for i, w in enumerate(ws):
        if w >> 26 in (2, 3):
            pc = (base + 4 * i) if base is not None else 0x80000000
            out.setdefault((pc & 0xF0000000) | ((w & 0x3FFFFFF) << 2), []).append(i)
        if 0x80010000 <= w < 0x80080000:
            out.setdefault(w, []).append(i)
        if w >> 26 == 0xF and 0x8001 <= (w & 0xFFFF) <= 0x8007:
            r = (w >> 16) & 31; hi = (w & 0xFFFF) << 16
            for j in range(i + 1, min(i + 16, len(ws))):
                w2 = ws[j]
                if w2 >> 26 in (9, 0xD) and (w2 >> 21) & 31 == r:
                    lo = w2 & 0xFFFF
                    t = (hi + (lo - 0x10000 if (lo & 0x8000 and w2 >> 26 == 9) else lo)) & 0xFFFFFFFF
                    out.setdefault(t, []).append(i)
    return out


def main():
    img = open(sys.argv[1], 'rb').read()
    min_size = int(sys.argv[3]) if len(sys.argv) > 3 else 100
    syms = []
    for line in open(sys.argv[2]):
        m = re.match(r'\s*(\w+)\s*=\s*0x([0-9A-Fa-f]+);.*type:func size:0x([0-9A-Fa-f]+)', line)
        if m:
            syms.append((int(m.group(2), 16), int(m.group(3), 16), m.group(1)))
    files = psxdisc.iso_list(img)
    exe = next(psxdisc.read_extent(img, l, s) for n, l, s in files if n.startswith('/SCUS_942.36'))
    text = exe[0x800:]
    exe_refs = refs_in(words_of(text), V)
    disc_refs = {}
    for n, l, s in files:
        if n.startswith('/SCUS_942.36') or s > 8_000_000:
            continue
        for t in refs_in(words_of(psxdisc.read_extent(img, l, s))):
            disc_refs[t] = disc_refs.get(t, 0) + 1
    out = []
    for a, size, name in syms:
        if not (V <= a < V + len(text)) or size < min_size:
            continue
        inside = [i for i in exe_refs.get(a, []) if not (a <= V + 4 * i < a + size)]
        if not inside and not disc_refs.get(a):
            out.append((size, a, name))
    for size, a, name in sorted(out, reverse=True):
        print('%5d  %08X  %s' % (size, a, name))


if __name__ == '__main__':
    main()
