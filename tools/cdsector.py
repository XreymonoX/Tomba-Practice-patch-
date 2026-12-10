"""CD-ROM XA Mode 2 Form 1 sector helpers: EDC (CRC) and ECC (P/Q Reed-Solomon) generation/verification.

Layout of a 2352-byte Mode 2 Form 1 sector:
  0x000  12  sync
  0x00C   4  header (MSF + mode)
  0x010   8  subheader (2 copies)
  0x018 2048 user data
  0x818   4  EDC over 0x010..0x817
  0x81C 172  ECC P
  0x8C8 104  ECC Q
ECC is computed with the 4 header bytes treated as zero (Mode 2).
"""
SECT = 2352
DATA = 2048

_ecc_f = [0] * 256
_ecc_b = [0] * 256
_edc = [0] * 256
for i in range(256):
    j = (i << 1) ^ (0x11D if i & 0x80 else 0)
    _ecc_f[i] = j & 0xFF
    _ecc_b[i ^ j & 0xFF] = i
    e = i
    for _ in range(8):
        e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
    _edc[i] = e


def edc(data):
    e = 0
    for b in data:
        e = (e >> 8) ^ _edc[(e ^ b) & 0xFF]
    return e


def _ecc_block(buf, major_count, minor_count, major_mult, minor_inc, dest):
    # buf: bytes from header start (sector offset 0xC); dest: index in buf where parity goes
    size = major_count * minor_count
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            t = buf[index]
            index += minor_inc
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = _ecc_f[a]
        a = _ecc_b[_ecc_f[a] ^ b]
        buf[dest + major] = a
        buf[dest + major + major_count] = a ^ b


def build_sector(old_sector, payload):
    """Return a new Mode2 Form1 sector keeping sync/header/subheader of old_sector, with new payload, EDC and ECC."""
    assert len(old_sector) == SECT and len(payload) == DATA
    s = bytearray(old_sector)
    assert s[0x12] & 0x20 == 0, 'not a Form 1 sector'
    s[0x18:0x818] = payload
    s[0x818:0x81C] = edc(s[0x10:0x818]).to_bytes(4, 'little')
    buf = bytearray(s[0xC:])
    hdr = bytes(buf[0:4])
    buf[0:4] = b'\0\0\0\0'
    _ecc_block(buf, 86, 24, 2, 86, 0x81C - 0xC)
    _ecc_block(buf, 52, 43, 86, 88, 0x8C8 - 0xC)
    buf[0:4] = hdr
    s[0xC:] = buf
    return bytes(s)


def check_sector(sector):
    s = bytes(sector)
    if s[0x12] & 0x20:  # form 2: EDC only (optional, may be 0)
        e = int.from_bytes(s[0x92C:0x930], 'little')
        return e == 0 or e == edc(s[0x10:0x92C])
    return build_sector(s, s[0x18:0x818]) == s
