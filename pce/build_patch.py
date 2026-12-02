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

# Music priority on the drum channels. Channels 4 and 5 carry the drum kit in every song; the effects share
# them. Original: an effect takes the channel and the drums drop out until it ends. Ajax Rev.: an effect may
# only start while the music is silent on that channel, and a new music note on that channel ends the effect.
MUSIC_PRIORITY = True
MUSIC_PRIORITY_CHANNELS = 0x30   # PSG channel bits (4 and 5)
MUSIC_PRIORITY_MIN_VOL = 1       # music volume (0-31) at or above which an effect may not start

FREE_BANK9 = 0x7F00              # 9:7EFE-7FFF is $FF padding (no references); used for new driver code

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

class Asm:
    """Tiny HuC6280 assembler: emit bytes, labels, relative branches (8-bit) and absolute fixups."""
    def __init__(self, org):
        self.org = org; self.b = bytearray(); self.labels = {}; self.fix = []
    @property
    def pc(self): return self.org + len(self.b)
    def label(self, n): self.labels[n] = self.pc
    def db(self, *v): self.b += bytes(v)
    def br(self, op, lab):            # op = branch opcode (or BBSx with zp: op, zp)
        if isinstance(op, tuple): self.b += bytes(op); 
        else: self.db(op)
        self.fix.append(('rel', len(self.b), lab)); self.db(0)
    def abs(self, op, lab_or_addr):
        self.db(op)
        if isinstance(lab_or_addr, str): self.fix.append(('abs', len(self.b), lab_or_addr)); self.db(0, 0)
        else: self.db(lab_or_addr & 0xFF, lab_or_addr >> 8)
    def done(self):
        for kind, at, lab in self.fix:
            t = self.labels[lab]
            if kind == 'rel':
                d = t - (self.org + at + 1); assert -128 <= d < 128, lab; self.b[at] = d & 0xFF
            else:
                self.b[at] = t & 0xFF; self.b[at + 1] = t >> 8
        return bytes(self.b)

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

    if MUSIC_PRIORITY:
        add_music_priority(r)
    return bytes(src), bytes(r.d), r

def add_music_priority(r):
    a = Asm(FREE_BANK9)
    BD, BE, C0 = 0xBD, 0xBE, 0xC0
    # gate: called at effect start (8:4DC4) with X = track 6-11, A = channel bit; Y must survive.
    a.label('gate')
    a.db(0x5A)                                   # PHY
    a.db(0x48)                                   # PHA
    a.db(0x29, MUSIC_PRIORITY_CHANNELS)          # AND #mask
    a.br(0xF0, 'g_allow')                        # BEQ allow (not a priority channel)
    a.db(0x8A, 0x38, 0xE9, 0x06, 0xA8)           # TXA / SEC / SBC #6 / TAY   (Y = channel)
    a.db(0x68, 0x48)                             # PLA / PHA
    a.db(0x25, BD)                               # AND $BD (music track on?)
    a.br(0xF0, 'g_allow')
    a.abs(0xB9, 0x36B7)                          # LDA $36B7,Y (music volume shadow)
    a.db(0x29, 0x1F, 0xC9, MUSIC_PRIORITY_MIN_VOL)
    a.br(0x90, 'g_allow')                        # BCC allow (music quiet)
    a.db(0x68, 0x7A)                             # PLA / PLY
    a.db(0x14, BE)                               # TRB $BE   (no effect on this channel)
    a.db(0x60)                                   # RTS
    a.label('g_allow')
    a.db(0x68, 0x7A)                             # PLA / PLY
    a.db(0x04, BE)                               # TSB $BE   (original)
    a.abs(0x1C, 0x36BE)                          # TRB $36BE (original)
    a.db(0x60)
    # keyon: replaces 8:4F40-4F4A (music note on). Original: BBS7 $BD,skip / LDY $C0 / LDA $515F,Y / TRB $36C1
    a.label('keyon')
    a.br((0xFF, BD), 'k_ret')                    # BBS7 $BD (effect pass): nothing
    a.db(0xA4, C0)                               # LDY $C0
    a.abs(0xB9, 0x515F)                          # LDA $515F,Y
    a.abs(0x1C, 0x36C1)                          # TRB $36C1 (original)
    a.db(0x29, MUSIC_PRIORITY_CHANNELS)
    a.br(0xF0, 'k_ret')
    a.db(0x25, BE)                               # AND $BE: effect on this channel?
    a.br(0xF0, 'k_ret')
    a.db(0x14, BE)                               # TRB $BE    end the effect
    a.abs(0x1C, 0x36BE)                          # TRB $36BE
    a.db(0xDA)                                   # PHX (note value, used after return)
    a.abs(0xB9, 0x36B1)                          # LDA $36B1,Y (music waveform)
    a.abs(0x20, 0x5026)                          # JSR $5026 (load waveform into the selected channel)
    a.db(0xFA)                                   # PLX
    a.label('k_ret')
    a.db(0x60)
    code = a.done()
    assert len(code) <= 0x100
    r.patch(9, FREE_BANK9, b'\xFF' * len(code), code, 'music priority code')
    g, k = a.labels['gate'], a.labels['keyon']
    r.patch(8, 0x4DC4, [0x04, 0xBE, 0x1C, 0xBE, 0x36], [0x20, g & 0xFF, g >> 8, 0xEA, 0xEA], 'effect start -> gate')
    r.patch(8, 0x4F40, [0xFF, 0xBD, 0x08, 0xA4, 0xC0, 0xB9, 0x5F, 0x51, 0x1C, 0xC1, 0x36],
            [0x20, k & 0xFF, k >> 8, 0x80, 0x06, 0xEA, 0xEA, 0xEA, 0xEA, 0xEA, 0xEA], 'music note on -> keyon')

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
