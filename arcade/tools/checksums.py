#!/usr/bin/env python3
"""Truxton/Tatsujin program-ROM checksums (interleaved 256 KB image, big-endian words).

Boot ROM check ($503A, table $ABE8): per chip (even bytes = b65_11, odd = b65_10), two
segments ($0-$ABE7 and $AC00-$3FFF7); movep.l sums of 4 bytes at a stride of 2; the
table holds the negated sums (sum + entry == 0).
Hidden in-game checks (run a few words per frame, then compare):
  $1320: acc += w0             (2-byte steps, $0-$3FFF7), expected word at $3FFF8 (one word per
                                call: first finishes in loop 2, ~131k frames in)
  $3088: acc -= w0 & w1        (4-byte steps, $0-$3FFF7), expected word at $3FFFA
  $43D6: acc ^= (w0|w1) + w2   (6-byte steps, $0-$3FFF5), expected word at $3FFFC
  $4C96: acc += (w0-w1)*w2+w3  (8-byte steps, $0-$3FFF7), expected word at $3FFFE
On failure: $3088 jumps to 0, $4C96 resets, $43D6 quietly corrupts a RAM word ($2E3A).
"""
import struct, sys

M16 = 0xFFFF

def words(d, a, n):
    return struct.unpack('>%dH' % n, d[a:a + 2 * n])

def hidden(d):
    a0 = a1 = a2 = a3 = 0
    for a in range(0, 0x3FFF8, 2):
        a0 = (a0 + words(d, a, 1)[0]) & M16
    for a in range(0, 0x3FFF8, 4):
        w0, w1 = words(d, a, 2); a1 = (a1 - (w0 & w1)) & M16
    for a in range(0, 0x3FFF6, 6):
        w0, w1, w2 = words(d, a, 3); a2 ^= ((w0 | w1) + w2) & M16
    for a in range(0, 0x3FFF8, 8):
        w0, w1, w2, w3 = words(d, a, 4); a3 = (a3 + (((w0 - w1) & M16) * w2 + w3)) & M16
    return a0, a1, a2, a3

def boot(d):
    out = []
    for lane in (0, 1):
        for start, end in ((0, 0xABE8), (0xAC00, 0x3FFF8)):
            s = 0
            for a in range(start + lane, end, 8):
                s += (d[a] << 24) | (d[a + 2] << 16) | (d[a + 4] << 8) | d[a + 6]
            out.append((-s) & 0xFFFFFFFF)
    return out

def fix(d):
    """Return a copy of d with all checksum values recomputed: boot table first (the hidden
    checks cover it), then the hidden values at $3FFF8-$3FFFF (outside every summed range)."""
    d = bytearray(d)
    struct.pack_into('>4I', d, 0xABE8, *boot(d))
    a0, a1, a2, a3 = hidden(d)
    struct.pack_into('>H', d, 0x3FFF8, a0)
    struct.pack_into('>H', d, 0x3FFFA, a1)
    struct.pack_into('>H', d, 0x3FFFC, a2)
    struct.pack_into('>H', d, 0x3FFFE, a3)
    return bytes(d)

def check(d):
    h = hidden(d); b = boot(d)
    ok_h = h == words(d, 0x3FFF8, 4)
    ok_b = tuple(b) == struct.unpack('>4I', d[0xABE8:0xABF8])
    return ok_h, ok_b, h, b

if __name__ == '__main__':
    d = open(sys.argv[1], 'rb').read()
    ok_h, ok_b, h, b = check(d)
    print('hidden', ' '.join('%04X' % x for x in h), 'OK' if ok_h else 'MISMATCH')
    print('boot  ', ' '.join('%08X' % x for x in b), 'OK' if ok_b else 'MISMATCH')
