"""GAM (the game's LZ) decoder, a port of lzDecompress (USA 0x8003EF50).

Layout: "GAM\\0", u32 decoded length (read by the game as b0 | b1<<8 | b2<<16 | b3<<8; real files keep b3 = 0),
then u16 flag words consumed LSB first. Bit 0: one literal byte. Bit 1: two bytes (back offset, length) and the
copy runs forward one byte at a time from dst-offset (it may overlap what it writes).
"""
import struct


def decode(data, start=0):
    p = start
    if data[p:p + 4] != b'GAM\0':
        raise ValueError('not a GAM stream')
    b = data[p + 4:p + 8]
    total = b[0] | b[1] << 8 | b[2] << 16 | b[3] << 8
    p += 8
    out = bytearray()
    mask = struct.unpack_from('<H', data, p)[0]; p += 2
    bit = 0
    while len(out) < total:
        if (mask >> bit) & 1:
            off, n = data[p], data[p + 1]; p += 2
            s = len(out) - off
            for i in range(n):
                out.append(out[s + i])
        else:
            out.append(data[p]); p += 1
        bit += 1
        if bit >= 16:
            mask = struct.unpack_from('<H', data, p)[0]; p += 2
            bit = 0
    return bytes(out[:total])
