#!/usr/bin/env python3
"""Minimal VCDIFF (RFC 3284) decoder/encoder compatible with xdelta3 (no secondary compression).

Usage:
  vcdiff.py decode SOURCE PATCH OUTPUT
  vcdiff.py encode SOURCE TARGET PATCH     (simple encoder: ADD/COPY from source, per-window)
"""
import sys, zlib, mmap

def read_varint(b, p):
    v = 0
    while True:
        c = b[p]; p += 1
        v = (v << 7) | (c & 0x7f)
        if not (c & 0x80):
            return v, p

def write_varint(v):
    out = [v & 0x7f]
    v >>= 7
    while v:
        out.append(0x80 | (v & 0x7f)); v >>= 7
    return bytes(reversed(out))

# Default code table (RFC 3284 section 5.6)
NOOP, ADD, RUN, COPY = 0, 1, 2, 3
def build_default_table():
    t = []
    t.append(((RUN, 0, 0), (NOOP, 0, 0)))
    t.append(((ADD, 0, 0), (NOOP, 0, 0)))
    for s in range(1, 18):
        t.append(((ADD, s, 0), (NOOP, 0, 0)))
    for m in range(9):
        t.append(((COPY, 0, m), (NOOP, 0, 0)))
        for s in range(4, 19):
            t.append(((COPY, s, m), (NOOP, 0, 0)))
    for m in range(6):
        for a in range(1, 5):
            for c in range(4, 7):
                t.append(((ADD, a, 0), (COPY, c, m)))
    for m in range(6, 9):
        for a in range(1, 5):
            t.append(((ADD, a, 0), (COPY, 4, m)))
    for m in range(9):
        t.append(((COPY, 4, m), (ADD, 1, 0)))
    assert len(t) == 256
    return t
TABLE = build_default_table()

class AddrCache:
    def __init__(self, s_near=4, s_same=3):
        self.s_near, self.s_same = s_near, s_same
        self.near = [0] * s_near; self.next = 0
        self.same = [0] * (s_same * 256)
    def update(self, addr):
        if self.s_near:
            self.near[self.next] = addr; self.next = (self.next + 1) % self.s_near
        if self.s_same:
            self.same[addr % (self.s_same * 256)] = addr
    def decode(self, here, mode, data, p):
        if mode == 0:
            addr, p = read_varint(data, p)
        elif mode == 1:
            v, p = read_varint(data, p); addr = here - v
        elif 2 <= mode < 2 + self.s_near:
            v, p = read_varint(data, p); addr = self.near[mode - 2] + v
        else:
            m = mode - (2 + self.s_near)
            addr = self.same[m * 256 + data[p]]; p += 1
        self.update(addr)
        return addr, p

def decode(src, patch):
    b = patch
    assert b[:3] == b'\xd6\xc3\xc4', 'not VCDIFF'
    p = 4
    hdr = b[p]; p += 1
    if hdr & 0x01:
        raise SystemExit('secondary compression not supported')
    if hdr & 0x02:
        raise SystemExit('custom code table not supported')
    if hdr & 0x04:
        n, p = read_varint(b, p); p += n
    out = bytearray()
    while p < len(b):
        win = b[p]; p += 1
        srcseg = None
        if win & 0x03:
            seglen, p = read_varint(b, p)
            segpos, p = read_varint(b, p)
            if win & 0x01:
                srcseg = src[segpos:segpos + seglen]
            else:
                srcseg = bytes(out[segpos:segpos + seglen])
        dlen, p = read_varint(b, p)
        tlen, p = read_varint(b, p)
        dind = b[p]; p += 1
        if dind:
            raise SystemExit('compressed sections not supported')
        alen, p = read_varint(b, p)
        ilen, p = read_varint(b, p)
        clen, p = read_varint(b, p)
        cksum = None
        if win & 0x04:
            cksum = int.from_bytes(b[p:p + 4], 'big'); p += 4
        data = b[p:p + alen]; p += alen
        inst = b[p:p + ilen]; p += ilen
        addr = b[p:p + clen]; p += clen
        S = len(srcseg) if srcseg is not None else 0
        tgt = bytearray()
        cache = AddrCache()
        dp = ip = ap = 0
        while ip < len(inst):
            code = inst[ip]; ip += 1
            for (typ, size, mode) in TABLE[code]:
                if typ == NOOP:
                    continue
                if size == 0:
                    size, ip = read_varint(inst, ip)
                if typ == ADD:
                    tgt += data[dp:dp + size]; dp += size
                elif typ == RUN:
                    tgt += bytes([data[dp]]) * size; dp += 1
                else:
                    here = S + len(tgt)
                    a, ap = cache.decode(here, mode, addr, ap)
                    if a < S:
                        # may span source/target boundary
                        take = min(size, S - a)
                        tgt += srcseg[a:a + take]
                        rest = size - take; t0 = 0
                    else:
                        rest = size; t0 = a - S
                    for i in range(rest):
                        tgt.append(tgt[t0 + i])
        assert len(tgt) == tlen, (len(tgt), tlen)
        if cksum is not None:
            assert zlib.adler32(bytes(tgt)) == cksum, 'adler32 mismatch'
        out += tgt
    return bytes(out)

def encode(src, tgt, sector=2352, copy_win=8 * 1024 * 1024):
    """Sector-sparse encoder (same scheme as the project's earlier, user-tested patches):
    unchanged stretches -> COPY windows from the source (VCD_SOURCE, no checksum);
    changed sector runs -> ADD windows. Same-size images only."""
    assert len(src) == len(tgt)
    n = len(src) // sector
    runs = []
    for l in range(n):
        if src[l * sector:(l + 1) * sector] != tgt[l * sector:(l + 1) * sector]:
            if runs and runs[-1][1] == l:
                runs[-1][1] = l + 1
            else:
                runs.append([l, l + 1])
    def copywin(pos, ln):
        inst = bytes([19]) + write_varint(ln); addr = write_varint(0)
        body = write_varint(ln) + b'\0' + write_varint(0) + write_varint(len(inst)) + write_varint(len(addr)) + inst + addr
        return b'\x01' + write_varint(ln) + write_varint(pos) + write_varint(len(body)) + body
    def addwin(chunk):
        inst = bytes([1]) + write_varint(len(chunk))
        body = write_varint(len(chunk)) + b'\0' + write_varint(len(chunk)) + write_varint(len(inst)) + write_varint(0) + chunk + inst
        return b'\0' + write_varint(len(body)) + body
    out = bytearray(b'\xd6\xc3\xc4\x00\x00'); cur = 0
    for a, z in runs:
        s, e = a * sector, z * sector
        while cur < s:
            k = min(copy_win, s - cur); out += copywin(cur, k); cur += k
        out += addwin(tgt[s:e]); cur = e
    while cur < len(src):
        k = min(copy_win, len(src) - cur); out += copywin(cur, k); cur += k
    return bytes(out)


def encode_window_diff(src, tgt, winsize=1 << 22):
    """Simple encoder: per window, COPY runs that match source at same offset, ADD otherwise."""
    out = bytearray(b'\xd6\xc3\xc4\x00\x00')
    for w0 in range(0, len(tgt), winsize):
        T = tgt[w0:w0 + winsize]
        S = src[w0:w0 + winsize]
        data = bytearray(); inst = bytearray(); addr = bytearray()
        i = 0; n = len(T)
        cache = AddrCache()
        while i < n:
            j = i
            while j < n and j < len(S) and T[j] == S[j]:
                j += 1
            if j - i >= 16 or (j == n and j > i):
                ln = j - i
                inst += bytes([19]) + write_varint(ln)  # COPY size0 mode0
                addr += write_varint(i); cache.update(i)
                i = j
                continue
            k = i
            while k < n:
                # find next spot with >=16 matching bytes
                if k + 16 <= min(n, len(S)) and T[k:k + 16] == S[k:k + 16]:
                    break
                k += 1
            ln = k - i
            inst += bytes([1]) + write_varint(ln)
            data += T[i:k]
            i = k
        body = bytearray()
        body += write_varint(len(T)) + b'\x00'
        body += write_varint(len(data)) + write_varint(len(inst)) + write_varint(len(addr))
        body += zlib.adler32(T).to_bytes(4, 'big')
        body += data + inst + addr
        out += bytes([0x01 | 0x04]) + write_varint(len(S)) + write_varint(w0)
        out += write_varint(len(body)) + body
    return bytes(out)

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'decode':
        src = open(sys.argv[2], 'rb').read()
        res = decode(src, open(sys.argv[3], 'rb').read())
        open(sys.argv[4], 'wb').write(res)
    elif cmd == 'encode':
        src = open(sys.argv[2], 'rb').read()
        tgt = open(sys.argv[3], 'rb').read()
        open(sys.argv[4], 'wb').write(encode(src, tgt))
    else:
        raise SystemExit(__doc__)
