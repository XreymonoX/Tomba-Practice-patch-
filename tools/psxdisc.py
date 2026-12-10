#!/usr/bin/env python3
"""Helpers for a PS1 MODE2/2352 BIN image: sector read, ISO9660 listing, file extract, sector diff."""
import sys, struct

SECT = 2352

def sector(img, lba):
    return img[lba * SECT:(lba + 1) * SECT]

def user_data(img, lba):
    s = sector(img, lba)
    # Mode2 Form1: 12 sync + 4 header + 8 subheader, then 2048 user data
    return s[24:24 + 2048]

def read_extent(img, lba, size):
    out = bytearray()
    n = (size + 2047) // 2048
    for i in range(n):
        out += user_data(img, lba + i)
    return bytes(out[:size])

def iso_list(img):
    pvd = user_data(img, 16)
    assert pvd[1:6] == b'CD001'
    root = pvd[156:156 + 34]
    rlba = struct.unpack_from('<I', root, 2)[0]
    rsize = struct.unpack_from('<I', root, 10)[0]
    files = []
    def walk(lba, size, path):
        d = read_extent(img, lba, size)
        p = 0
        while p < len(d):
            ln = d[p]
            if ln == 0:
                p = ((p // 2048) + 1) * 2048
                continue
            elba = struct.unpack_from('<I', d, p + 2)[0]
            esize = struct.unpack_from('<I', d, p + 10)[0]
            flags = d[p + 25]
            nl = d[p + 32]
            name = d[p + 33:p + 33 + nl]
            if name not in (b'\x00', b'\x01'):
                nm = name.decode('ascii', 'replace')
                if flags & 2:
                    walk(elba, esize, path + nm + '/')
                else:
                    files.append((path + nm, elba, esize))
            p += ln
    walk(rlba, rsize, '/')
    return files

if __name__ == '__main__':
    cmd = sys.argv[1]
    img = open(sys.argv[2], 'rb').read()
    if cmd == 'ls':
        for f in iso_list(img):
            print('%-30s LBA %7d size %9d' % f)
    elif cmd == 'extract':
        want = sys.argv[3]
        for name, lba, size in iso_list(img):
            if name.split(';')[0].lstrip('/').upper() == want.upper():
                open(sys.argv[4], 'wb').write(read_extent(img, lba, size))
                print(name, lba, size)
    elif cmd == 'diff':
        other = open(sys.argv[3], 'rb').read()
        files = iso_list(img)
        n = len(img) // SECT
        for lba in range(n):
            a = img[lba * SECT:(lba + 1) * SECT]
            b = other[lba * SECT:(lba + 1) * SECT]
            if a != b:
                owner = [f[0] for f in files if f[1] <= lba < f[1] + (f[2] + 2047) // 2048]
                nd = sum(1 for x, y in zip(a, b) if x != y)
                print('LBA %d  bytes-diff %d  %s' % (lba, nd, owner))
