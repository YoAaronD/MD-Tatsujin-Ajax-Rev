#!/usr/bin/env python3
"""Tatsujin Redux build script.

usage: python3 build_patch.py "Truxton (World).md" out.bin out.ips

Every hook lists the original bytes it expects; the build refuses to patch if they
don't match. Settings below are the tunables; options are switches, not deletions.
"""
import os, sys, struct, zlib

# ---------------- settings ----------------
def opt(name, default):
    v = os.environ.get(name)
    if v is None: return default
    if isinstance(default, bool): return v not in ('0', 'false', 'False', '')
    return type(default)(v)

# Player bullet hitbox, half-extents in pixels (up, down, left, right) from the ship's
# position (the centre of its 32x32 sprite). Original: 10, 13, 11, 11 (~22x23 px).
HITBOX      = (2, 2, 2, 2)
START_BOMBS = opt('START_BOMBS', 4)     # original 3 (also used on continue)
BOMB_FRAMES = opt('BOMB_FRAMES', 0x3C)  # bomb blast duration; original $30 (48). +25% = $3C (60)
CHIPS_PER_LEVEL = opt('CHIPS_PER_LEVEL', 1)   # original 5
CHIP_DROP_HALF  = opt('CHIP_DROP_HALF', True) # chip carriers drop a chip every other time
BLUE_BONUS  = opt('BLUE_BONUS', True)   # blue (thunder laser) does 1.25x: 1 extra hit per 4 hits

ROM_SIZE = 0x100000   # expanded from 512 KB to 1 MB; the game never reads above $7FFFF
FREE     = 0x080000   # all new code and data live in the expansion
FREE_END = ROM_SIZE
# (also verified free, unused for now: $A7E6-$AAE7, 770 bytes of $FF before the Z80 driver)
RAM_CHIPTOG = 0xFF1C00   # free RAM: nothing references $FF1BD8 and up (cleared at boot)
RAM_BLUEACC = 0xFF1C01
# ------------------------------------------

class Asm:
    def __init__(self, org):
        self.org = org; self.b = bytearray(); self.labels = {}; self.fix = []
    @property
    def pc(self): return self.org + len(self.b)
    def L(self, name): self.labels[name] = self.pc
    def w(self, *ws):
        for x in ws: self.b += struct.pack('>H', x & 0xFFFF)
    def l(self, x): self.b += struct.pack('>I', x & 0xFFFFFFFF)
    def bcc_s(self, op, lab):   # op = high byte, e.g. 0x66 bne
        self.fix.append(('s', len(self.b), lab)); self.w(op << 8)
    def jmp(self, a): self.w(0x4EF9); self.l(a)
    def done(self):
        for kind, off, lab in self.fix:
            disp = self.labels[lab] - (self.org + off + 2)
            assert -128 <= disp <= 127 and disp != 0, (lab, disp)
            self.b[off+1] = disp & 0xFF
        return bytes(self.b)

BNE, BEQ, BCS = 0x66, 0x67, 0x65
a = Asm(FREE)

# --- chip drops: called from the enemy item-drop routine ($415C) in place of
#     "move.w d0,d2 / beq.w $4238". d0 = item type the dying enemy carries.
a.L('CHIPDROP')
a.w(0x3400)                         # move.w d0,d2
a.bcc_s(BEQ, 'cd_none')             # no item
if CHIP_DROP_HALF:
    a.w(0x0C42, 0x000D)             # cmpi.w #$D,d2      chip?
    a.bcc_s(BNE, 'cd_ok')
    a.w(0x0879, 0x0000); a.l(RAM_CHIPTOG)   # bchg #0,(CHIPTOG).l  Z = old bit was 0
    a.bcc_s(BEQ, 'cd_ok')           # old bit 0: drop this one
a.L('cd_none')
a.w(0x588F)                         # addq.l #4,sp (drop return address)
a.jmp(0x4238)                       # original "no item" path
a.L('cd_ok')
a.w(0x4E75)                         # rts -> $4162

# --- blue damage: replaces $48A-$497 (addq #1,18(a6) / cmpi #4,d5 / bne / ori #$8000,d3)
a.L('SHOTHIT')
a.w(0x526E, 0x0012)                 # addq.w #1,18(a6)   hit count this frame
a.w(0x0C45, 0x0004)                 # cmpi.w #4,d5       blue weapon?
a.bcc_s(BNE, 'sh_r')
a.w(0x0043, 0x8000)                 # ori.w #$8000,d3    (original)
if BLUE_BONUS:
    a.w(0x5239); a.l(RAM_BLUEACC)          # addq.b #1,(BLUEACC).l
    a.w(0x0C39, 0x0004); a.l(RAM_BLUEACC)  # cmpi.b #4,(BLUEACC).l
    a.bcc_s(BCS, 'sh_r')
    a.w(0x4239); a.l(RAM_BLUEACC)          # clr.b (BLUEACC).l
    a.w(0x526E, 0x0012)                    # addq.w #1,18(a6) one extra hit
a.L('sh_r')
a.w(0x4E75)

code = a.done()
L = a.labels
assert FREE + len(code) <= FREE_END

def jsr_b(t): return bytes.fromhex('4EB9') + struct.pack('>I', t)
def w(x): return struct.pack('>H', x)
def subq_d0(n): assert 1 <= n <= 8; return w(0x5140 | ((n & 7) << 9))   # subq.w #n,d0
assert 1 <= CHIPS_PER_LEVEL <= 8

patches = [
    # addr, expected original bytes, new bytes, note
    (0x201A, '0500068005800580', b''.join(w(p * 0x80) for p in HITBOX), 'player template: hitbox extents'),
    (0x0AB4, '0003', w(START_BOMBS), 'starting bombs (new game and continue)'),
    (0x2102, '0030', w(BOMB_FRAMES), 'bomb blast duration'),
    (0x3B46, '0005', w(CHIPS_PER_LEVEL), 'chips needed per level'),
    (0x39FE, '0004', w(CHIPS_PER_LEVEL - 1), 'chip sprite: "next chip levels up" check'),
    (0x1C3A, '5B40', subq_d0(CHIPS_PER_LEVEL), 'respawn: stored chips -> level 2'),
    (0x1C4C, '5B40', subq_d0(CHIPS_PER_LEVEL), 'respawn: stored chips -> max level'),
    (0x415C, '3400670000D8', jsr_b(L['CHIPDROP']), 'item drop hook'),
    (0x048A, '526E00120C4500046604', jsr_b(L['SHOTHIT']) + bytes.fromhex('6006') + bytes.fromhex('4E71'),
     'shot hit hook (+ bra.s $498, nop)'),
    (0x0494, '00438000', bytes.fromhex('4E714E71'), 'nops (moved into SHOTHIT)'),
]

def build(src, dst):
    rom = bytearray(open(src, 'rb').read())
    assert len(rom) == 0x80000 and zlib.crc32(rom) == 0x5BD0882D, 'expected Truxton (World), CRC32 5BD0882D'
    for addr, exp, new, note in patches:
        exp = bytes.fromhex(exp)
        assert len(exp) == len(new), (hex(addr), note)
        assert rom[addr:addr+len(exp)] == exp, ('original bytes not found', hex(addr), note)
        rom[addr:addr+len(new)] = new
    rom += b'\xFF' * (ROM_SIZE - len(rom))
    rom[0x1A4:0x1A8] = struct.pack('>I', ROM_SIZE - 1)      # header: ROM end
    rom[FREE:FREE+len(code)] = code
    s = sum(struct.unpack('>%dH' % ((len(rom) - 0x200) // 2), rom[0x200:])) & 0xFFFF
    rom[0x18E:0x190] = struct.pack('>H', s)
    open(dst, 'wb').write(rom)
    return rom

def ips(orig, new, path):
    out = bytearray(b'PATCH'); i = 0; n = len(new)
    orig = bytes(orig) + b'\x00' * (n - len(orig))   # expansion: everything past the old end is new
    while i < n:
        # long runs of one byte (the $FF expansion padding) as RLE records
        r = i
        while r < n and r - i < 0xFFFF and new[r] == new[i]: r += 1
        if r - i >= 16 and new[i:r] != orig[i:r]:
            out += struct.pack('>I', i)[1:] + b'\x00\x00' + struct.pack('>H', r - i) + new[i:i+1]; i = r; continue
        if orig[i] == new[i]: i += 1; continue
        j = i
        while j < n and j - i < 0xFFFF and (orig[j] != new[j] or (j+1 < n and orig[j+1] != new[j+1])):
            j += 1
        k = i
        while k < j:   # stop a literal record where an RLE-worthy run starts
            r = k
            while r < j and new[r] == new[k]: r += 1
            if r - k >= 16: break
            k = r
        j = max(k, i + 1)
        assert i != 0x454F46, 'record at the EOF offset'
        out += struct.pack('>I', i)[1:] + struct.pack('>H', j - i) + new[i:j]; i = j
    out += b'EOF'
    open(path, 'wb').write(out)

def apply_ips(orig, path):
    p = open(path, 'rb').read(); assert p[:5] == b'PATCH'
    r = bytearray(orig); i = 5
    while p[i:i+3] != b'EOF':
        off = int.from_bytes(p[i:i+3], 'big'); n = int.from_bytes(p[i+3:i+5], 'big'); i += 5
        if n == 0:
            n = int.from_bytes(p[i:i+2], 'big'); data = p[i+2:i+3] * n; i += 3
        else:
            data = p[i:i+n]; i += n
        if len(r) < off + n: r += bytes(off + n - len(r))
        r[off:off+n] = data
    return bytes(r)

if __name__ == '__main__':
    src, dst, ipsp = sys.argv[1:4]
    orig = open(src, 'rb').read()
    new = build(src, dst)
    ips(orig, new, ipsp)
    assert apply_ips(orig, ipsp) == bytes(new), 'IPS does not reproduce the ROM'
    print('output CRC32 %08X  checksum %04X' % (zlib.crc32(new), struct.unpack('>H', new[0x18E:0x190])[0]))
    print('code %06X-%06X (%d bytes)' % (FREE, FREE + len(code), len(code)))
    for k, v in sorted(L.items(), key=lambda x: x[1]): print(f'  {k:10s} {v:06X}')
