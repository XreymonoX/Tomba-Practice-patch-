#!/usr/bin/env python3
"""Static checker for PS1 (R3000A, MIPS-I) code blobs.

Errors:
  - opcodes that do not exist on MIPS-I (TEQ/TGE/... traps, branch-likely, LL/SC, COP1/COP3, SYNC, ...)
  - load-delay hazard: the instruction right after a load (or MFC0/MFC2/CFC2) reads the loaded register
Warnings:
  - MFHI/MFLO followed within two instructions by MULT/DIV/MTHI/MTLO (classic R3000 HI/LO hazard)

usage: r3000_lint.py BLOB VMA [--ranges start:end,...]   (ranges = code-only spans, hex VMAs)
"""
import struct, sys

LOADS = {0x20, 0x21, 0x23, 0x24, 0x25, 0x22, 0x26}   # lb lh lw lbu lhu lwl lwr
STORES = {0x28, 0x29, 0x2B, 0x2A, 0x2E}
VALID_OP = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF, 0x10, 0x12,
            0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x28, 0x29, 0x2A, 0x2B, 0x2E, 0x30 + 2, 0x38 + 2}
# 0x32 = LWC2, 0x3A = SWC2 (GTE) are valid on PS1
VALID_FUNCT = {0x00, 0x02, 0x03, 0x04, 0x06, 0x07, 0x08, 0x09, 0x0C, 0x0D, 0x10, 0x11, 0x12, 0x13,
               0x18, 0x19, 0x1A, 0x1B, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2A, 0x2B}
HILO_WRITERS = {0x11, 0x13, 0x18, 0x19, 0x1A, 0x1B}


def decode(w):
    return w >> 26, (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31, (w >> 6) & 31, w & 63


def reads(w):
    op, rs, rt, rd, sa, f = decode(w)
    if w == 0:
        return set()
    if op == 0:
        if f in (0, 2, 3):
            return {rt}
        if f in (0x08, 0x09, 0x11, 0x13):
            return {rs}
        if f in (0x10, 0x12, 0x0C, 0x0D):
            return set()
        return {rs, rt}
    if op == 1:
        return {rs}
    if op in (2, 3, 0xF):
        return set()
    if op in (4, 5) or op in STORES:
        return {rs, rt}
    if op == 0x12:  # COP2: MTC2/CTC2 read rt
        return {rt} if rs in (4, 6) else set()
    if op in (0x22, 0x26):  # lwl/lwr merge into rt: reading rt right after another lwl/lwr is allowed
        return {rs}
    return {rs}


def writes_load(w):
    op, rs, rt, rd, sa, f = decode(w)
    if op in LOADS:
        return rt
    if op in (0x10, 0x12) and rs in (0, 2):  # MFC0/MFC2/CFC2
        return rt
    return None


def valid(w):
    op, rs, rt, rd, sa, f = decode(w)
    if op not in VALID_OP and op not in (0x10, 0x12):
        return False
    if op == 0 and f not in VALID_FUNCT:
        return False
    if op == 1 and rt not in (0, 1, 0x10, 0x11):
        return False
    if op == 0x10 and rs not in (0, 4, 0x10):
        return False
    return True


def lint(blob, vma, ranges=None):
    errs, warns = [], []
    words = struct.unpack('<%dI' % (len(blob) // 4), blob[:len(blob) // 4 * 4])
    def in_code(a):
        return ranges is None or any(s <= a < e for s, e in ranges)
    for i, w in enumerate(words):
        a = vma + 4 * i
        if not in_code(a):
            continue
        if not valid(w):
            errs.append('%08x: %08x opcode no MIPS-I/R3000A' % (a, w))
        r = writes_load(w)
        if r and i + 1 < len(words) and in_code(a + 4):
            nxt = words[i + 1]
            if r in reads(nxt) and not (decode(nxt)[0] in (0x22, 0x26) and decode(nxt)[2] == r):
                errs.append('%08x: load-delay: %08x reads $%d loaded by %08x' % (a + 4, nxt, r, w))
        op, rs, rt, rd, sa, f = decode(w)
        if op == 0 and f in (0x10, 0x12):
            for k in (1, 2):
                if i + k < len(words) and in_code(a + 4 * k):
                    o2 = decode(words[i + k])
                    if o2[0] == 0 and o2[5] in HILO_WRITERS:
                        warns.append('%08x: MF%s seguido a %d instr. de MULT/DIV en %08x' % (a, 'HI' if f == 0x10 else 'LO', k, a + 4 * k))
    return errs, warns


if __name__ == '__main__':
    blob = open(sys.argv[1], 'rb').read()
    vma = int(sys.argv[2], 16)
    rng = None
    if len(sys.argv) > 4 and sys.argv[3] == '--ranges':
        rng = [tuple(int(x, 16) for x in r.split(':')) for r in sys.argv[4].split(',')]
    e, w = lint(blob, vma, rng)
    for x in e: print('ERROR', x)
    for x in w: print('WARN ', x)
    print('%d errores, %d avisos' % (len(e), len(w)))
    sys.exit(1 if e else 0)
