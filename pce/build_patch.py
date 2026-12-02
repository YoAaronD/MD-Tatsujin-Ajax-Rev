#!/usr/bin/env python3
"""Tatsujin Ajax Rev. (PC Engine) build script.

    python3 pce/build_patch.py "Tatsujin (Japan) (En).pce" out.pce [patch.ips]

Every setting sits at the top. Every patch lists its address, the original bytes it expects (asserted) and a note.
Reverse-engineering notes: pce/NOTES.md.
"""
import sys, zlib

# ---------------------------------------------------------------- settings
NAME = 'Tatsujin Ajax Rev.'
SOURCE_CRC = 0xA6088275          # Tatsujin (Japan) (En).pce, 512 KB, no copier header

# Shot sound (effect $1F). The original plays two layers every 5 frames: a tone on PSG channel 4
# and a noise burst on channel 5, both louder than the music (vol 27/24 of 31 vs ~21).
# Layers: 'both' = original, 'noise' = drop the tone layer so channel 4 (drums) keeps playing.
SHOT_LAYERS = 'noise'
SHOT_ATTEN_TONE = 4 + 0          # original 4 (each step = 1.5 dB quieter)
SHOT_ATTEN_NOISE = 7 + 6         # original 7

# Green shot (effect $20): two copies of a 16-frame zap (ch4 attn 3, ch5 attn 6, detuned and 8 semitones lower),
# restarted every 5 frames, so only the first 5 frames (one buzzing note) are ever heard. Loudest effect in the game.
# 'own' = keep its sound on channel 5 only (frees channel 4), 'red' = use the red shot's sound, 'both' = original.
GREEN_SHOT = 'own'
GREEN_ATTEN = 6 + 8              # channel-5 layer, original 6

# ---------------------------------------------------------------- helpers
def phys(bank, logical):
    return bank * 0x2000 + (logical & 0x1FFF)

class Rom:
    def __init__(self, data):
        self.d = bytearray(data)
        self.patches = []
    def patch(self, bank, logical, expect, new, note):
        a = phys(bank, logical)
        old = bytes(self.d[a:a + len(expect)])
        assert old == bytes(expect), '%s at %02X:%04X: expected %s, found %s' % (note, bank, logical, bytes(expect).hex(), old.hex())
        self.d[a:a + len(new)] = bytes(new)
        self.patches.append((a, bank, logical, note))

def make_ips(orig, new):
    out = bytearray(b'PATCH')
    i, n = 0, len(new)
    while i < n:
        if i < len(orig) and orig[i] == new[i]:
            i += 1; continue
        j = i
        while j < n and j - i < 0xFFFF and (j >= len(orig) or orig[j] != new[j]): j += 1
        # RLE when the run is one repeated byte
        chunk = new[i:j]
        if i == 0x454F46: i -= 1; chunk = new[i:j]   # avoid the 'EOF' offset
        if len(chunk) > 8 and chunk.count(chunk[0]) == len(chunk):
            out += i.to_bytes(3, 'big') + b'\0\0' + len(chunk).to_bytes(2, 'big') + bytes([chunk[0]])
        else:
            out += i.to_bytes(3, 'big') + len(chunk).to_bytes(2, 'big') + chunk
        i = j
    return bytes(out + b'EOF')

def apply_ips(orig, ips):
    d = bytearray(orig); k = 5
    while ips[k:k + 3] != b'EOF':
        off = int.from_bytes(ips[k:k + 3], 'big'); ln = int.from_bytes(ips[k + 3:k + 5], 'big'); k += 5
        if ln == 0:
            ln = int.from_bytes(ips[k:k + 2], 'big'); b = ips[k + 2]; k += 3; data = bytes([b]) * ln
        else:
            data = ips[k:k + ln]; k += ln
        if off + ln > len(d): d += bytes(off + ln - len(d))
        d[off:off + ln] = data
    return bytes(d)

# ---------------------------------------------------------------- patches
def build(src):
    if len(src) % 0x2000 == 512: src = src[512:]
    assert zlib.crc32(src) == SOURCE_CRC, 'unexpected ROM (CRC %08X)' % zlib.crc32(src)
    r = Rom(src)

    # --- shot sound ($1F). Sound table $5223 (bank 8, 2 bytes per id) -> list of (track, ptr) entries.
    # Track 10 = PSG channel 4 (tone layer at $7415), track 11 = channel 5 (noise layer at $7427), bank 9.
    # Command F2 nn sets the track's volume attenuation ($3669,X; volume = envelope - nn).
    r.patch(9, 0x7415 + 6, [0xF2, 0x04], [0xF2, SHOT_ATTEN_TONE], 'shot tone layer volume')
    r.patch(9, 0x7427 + 4, [0xF2, 0x07], [0xF2, SHOT_ATTEN_NOISE], 'shot noise layer volume')
    if SHOT_LAYERS == 'noise':
        # skip the first (track 10) entry of the shot's track list at $740F
        r.patch(8, 0x5223 + 2 * 0x1F, [0x0F, 0x74], [0x12, 0x74], 'shot: noise layer only (frees channel 4)')

    # --- green shot ($20). List at 9:$7438: (10, $743E) (11, $7458). Track 11 sets F2 06 then jumps (F8) into
    # track 10's data after its F2 03, so it keeps its own volume.
    if GREEN_SHOT in ('own', 'both'):
        r.patch(9, 0x7458 + 2, [0xF2, 0x06], [0xF2, GREEN_ATTEN], 'green shot channel-5 layer volume')
    if GREEN_SHOT == 'own':
        r.patch(8, 0x5223 + 2 * 0x20, [0x38, 0x74], [0x3B, 0x74], 'green shot: channel-5 layer only (frees channel 4)')
    elif GREEN_SHOT == 'red':
        new = 0x7412 if SHOT_LAYERS == 'noise' else 0x740F
        r.patch(8, 0x5223 + 2 * 0x20, [0x38, 0x74], [new & 0xFF, new >> 8], 'green shot uses the red shot sound')
    return bytes(src), bytes(r.d), r

def main():
    src = open(sys.argv[1], 'rb').read()
    orig, out, r = build(src)
    open(sys.argv[2], 'wb').write(out)
    print('%s: %d patches, CRC32 %08X' % (sys.argv[2], len(r.patches), zlib.crc32(out)))
    if len(sys.argv) > 3:
        ips = make_ips(orig, out)
        assert apply_ips(orig, ips) == out, 'IPS round-trip failed'
        open(sys.argv[3], 'wb').write(ips)
        print('%s: %d bytes' % (sys.argv[3], len(ips)))

if __name__ == '__main__':
    main()
