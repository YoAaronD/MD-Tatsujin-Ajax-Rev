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
RAM_ORIGINAL = 0xFF1C02  # 0 = Redux (default after power-on), nonzero = Original rules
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

BNE, BEQ, BCS, BRA = 0x66, 0x67, 0x65, 0x60
a = Asm(FREE)

def if_original(lab):   # tst.b (RAM_ORIGINAL).l / bne lab
    a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_s(BNE, lab)
def drop_ret_jmp(t):    # leave the hooked caller and continue at t
    a.w(0x588F); a.jmp(t)              # addq.l #4,sp / jmp t
RTS = 0x4E75

# --- spawn: after the template copy ($1BCE), give Redux its small hitbox
a.L('SPAWNBOX')
a.w(0x5240)                            # addq.w #1,d0        (original)
a.w(0x3D41, 0x001E)                    # move.w d1,30(a6)    (original)
if_original('sb_r')
up, dn, lf, rt = (p * 0x80 for p in HITBOX)
a.w(0x2D7C); a.l(up << 16 | dn); a.w(0x0008)   # move.l #up:down,8(a6)
a.w(0x2D7C); a.l(lf << 16 | rt); a.w(0x000C)   # move.l #left:right,12(a6)
a.L('sb_r'); a.w(RTS)

# --- starting bombs ($AB2)
a.L('STARTBOMBS')
a.w(0x33FC, 0x0003); a.l(0xFF0050)     # move.w #3,($FF0050).l (original)
if_original('bo_r')
a.w(0x33FC, START_BOMBS); a.l(0xFF0050)
a.L('bo_r'); a.w(RTS)

# --- bomb duration compare ($2100); caller branches on the flags
#     The skull flashes by toggling VDP reg $11 (window) on bit 2 of the counter: $9114 = full-screen
#     window (skull), $918F = sidebar only. The original 48 frames happen to end on $918F; any other
#     length must restore it when the bomb ends, or the skull stays on screen.
a.L('BOMBCMP')
if_original('bc_o')
a.w(0x0C6E, BOMB_FRAMES, 0x001C)       # cmpi.w #BOMB_FRAMES,28(a6)
a.bcc_s(BNE, 'bc_r')
a.w(0x33FC, 0x918F); a.l(0xC00004)     # move.w #$918F,($C00004).l  window back to the sidebar
a.w(0x44FC, 0x0004)                    # move #4,ccr  (Z set: caller ends the bomb)
a.L('bc_r'); a.w(RTS)
a.L('bc_o'); a.w(0x0C6E, 0x0030, 0x001C); a.w(RTS)

# --- chip pickup: level up when the count reaches N ($3B44: cmpi #5,(a0) / bne.w $3466)
a.L('CHIPCMP')
if_original('cc_o')
a.w(0x0C50, CHIPS_PER_LEVEL); a.bcc_s(BRA, 'cc_t')
a.L('cc_o'); a.w(0x0C50, 0x0005)
a.L('cc_t'); a.bcc_s(BEQ, 'cc_r')
drop_ret_jmp(0x3466)
a.L('cc_r'); a.w(RTS)

# --- chip sprite: "next chip levels up" check ($39FC); caller branches on the flags
a.L('CHIPSPR')
if_original('cs_o')
a.w(0x0C79, CHIPS_PER_LEVEL - 1); a.l(0xFF003A); a.w(RTS)
a.L('cs_o'); a.w(0x0C79, 0x0004); a.l(0xFF003A); a.w(RTS)

def subq_d0(n): assert 1 <= n <= 8; return 0x5140 | ((n & 7) << 9)   # subq.w #n,d0
def chip_sub(tag):
    if_original(tag + 'o')
    a.w(subq_d0(CHIPS_PER_LEVEL)); a.bcc_s(BRA, tag + 't')
    a.L(tag + 'o'); a.w(subq_d0(5))
    a.L(tag + 't')

# --- respawn: stored chips -> level 2 ($1C3A: subq #5,d0 / bcs.w $32B2)
a.L('CHIPSUB1')
chip_sub('s1')
a.bcc_s(BCS, 's1f'); a.w(RTS)
a.L('s1f'); drop_ret_jmp(0x32B2)

# --- respawn: stored chips -> max level ($1C4C-$1C5B: subq / bcs.s / move.w d0,P / bset #4,27(a6))
a.L('CHIPSUB2')
chip_sub('s2')
a.bcc_s(BCS, 's2r')
a.w(0x33C0); a.l(0xFF003A)             # move.w d0,($FF003A).l
a.w(0x08EE, 0x0004, 0x001B)            # bset #4,27(a6)
a.L('s2r'); a.w(RTS)

# --- chip drops: called from the item-drop routine ($415C) in place of
#     "move.w d0,d2 / beq.w $4238". d0 = item type the dying enemy carries.
a.L('CHIPDROP')
a.w(0x3400)                            # move.w d0,d2
a.bcc_s(BEQ, 'cd_none')                # no item
if CHIP_DROP_HALF:
    a.w(0x0C42, 0x000D)                # cmpi.w #$D,d2      chip?
    a.bcc_s(BNE, 'cd_ok')
    if_original('cd_ok')
    a.w(0x0879, 0x0000); a.l(RAM_CHIPTOG)   # bchg #0,(CHIPTOG).l  Z = old bit was 0
    a.bcc_s(BEQ, 'cd_ok')              # old bit 0: drop this one
a.L('cd_none'); drop_ret_jmp(0x4238)   # original "no item" path
a.L('cd_ok'); a.w(RTS)                 # -> $4162

# --- blue damage: replaces $48A-$497 (addq #1,18(a6) / cmpi #4,d5 / bne / ori #$8000,d3)
a.L('SHOTHIT')
a.w(0x526E, 0x0012)                    # addq.w #1,18(a6)   hit count this frame
a.w(0x0C45, 0x0004)                    # cmpi.w #4,d5       blue weapon?
a.bcc_s(BNE, 'sh_r')
a.w(0x0043, 0x8000)                    # ori.w #$8000,d3    (original)
if BLUE_BONUS:
    if_original('sh_r')
    a.w(0x5239); a.l(RAM_BLUEACC)          # addq.b #1,(BLUEACC).l
    a.w(0x0C39, 0x0004); a.l(RAM_BLUEACC)  # cmpi.b #4,(BLUEACC).l
    a.bcc_s(BCS, 'sh_r')
    a.w(0x4239); a.l(RAM_BLUEACC)          # clr.b (BLUEACC).l
    a.w(0x526E, 0x0012)                    # addq.w #1,18(a6) one extra hit
a.L('sh_r'); a.w(RTS)

code = a.done()
L = a.labels
assert FREE + len(code) <= FREE_END

def jsr_b(t): return bytes.fromhex('4EB9') + struct.pack('>I', t)
NOP = bytes.fromhex('4E71')
assert 1 <= CHIPS_PER_LEVEL <= 8

patches = [
    # addr, expected original bytes, new bytes, note
    (0x1BCE, '52403D41001E', jsr_b(L['SPAWNBOX']), 'spawn: Redux hitbox after template copy'),
    (0x0AB2, '33FC000300FF0050', jsr_b(L['STARTBOMBS']) + NOP, 'starting bombs (new game and continue)'),
    (0x2100, '0C6E0030001C', jsr_b(L['BOMBCMP']), 'bomb blast duration'),
    (0x3B44, '0C5000056600F91C', jsr_b(L['CHIPCMP']) + NOP, 'chips needed per level'),
    (0x39FC, '0C79000400FF003A', jsr_b(L['CHIPSPR']) + NOP, 'chip sprite: "next chip levels up" check'),
    (0x1C3A, '5B4065001674', jsr_b(L['CHIPSUB1']), 'respawn: stored chips -> level 2'),
    (0x1C4C, '5B40650C33C000FF003A08EE0004001B',
     jsr_b(L['CHIPSUB2']) + bytes.fromhex('6008') + NOP * 4, 'respawn: stored chips -> max (+ bra.s $1C5C)'),
    (0x415C, '3400670000D8', jsr_b(L['CHIPDROP']), 'item drop hook'),
    (0x048A, '526E00120C4500046604', jsr_b(L['SHOTHIT']) + bytes.fromhex('6006') + NOP,
     'shot hit hook (+ bra.s $498, nop)'),
    (0x0494, '00438000', NOP * 2, 'nops (moved into SHOTHIT)'),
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
