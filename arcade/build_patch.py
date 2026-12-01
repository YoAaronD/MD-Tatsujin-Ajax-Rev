#!/usr/bin/env python3
"""Tatsujin Ajax Rev. (arcade, MAME set `truxton`) - patch builder.

    python3 build_patch.py ROMDIR_OR_ZIP [OUTDIR]

Reads the original program ROMs (b65_11.7k even / b65_10.7l odd), applies the hooks below,
recomputes all five ROM checksums (boot check + four hidden in-game checks, see NOTES.md),
and writes:
  OUTDIR/<NAME>.mra                         MiSTer (forked Toaplan V1 core, 512 KB program window):
                                            loads the stock truxton.zip and patches it in memory
  OUTDIR/b65_11.7k, b65_10.7l, ajax_ev.bin, ajax_od.bin
                                            test set for the local MAME `tatsujinar` driver
  OUTDIR/<stem> <chip>.ips                  patches against the original chips (low 256 KB only)
Every hook asserts the original bytes it replaces.
"""
import os, struct, sys, zipfile, zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
import checksums

# ---------------------------------------------------------------- settings
def opt(name, default):
    v = os.environ.get(name)
    if v is None: return default
    return type(default)(int(v, 0)) if isinstance(default, int) else v

NAME        = opt('NAME', 'Tatsujin Ajax Rev. (trial)')   # .mra title; release name kept in one place
FILE_STEM   = opt('FILE_STEM', 'tatsujin ajax rev trial')
RBF         = opt('RBF', 'zerowing_ajaxrev')   # forked core's RBF name (512 KB Truxton program window)
# Controls under AJAX REV. rules (cabinet buttons 1/2/3 = MiSTer A/B/C):
#   button 1 = focus shot (auto fire, fixed slow speed), button 2 = bomb, button 3 = rapid shot
#   (auto fire, full speed). Original game: button 1 shot (a press fires; held, every 25 frames).
FOCUS       = opt('FOCUS', 1)          # buttons 1/3 = focus/rapid as above
FOCUS_SPEED = opt('FOCUS_SPEED', 13)   # fixed ship speed while focusing (original start speed)
SHOT_RATE   = opt('SHOT_RATE', 5)      # frames between auto shots, focus and rapid (MD rapid: 5)
# Ruleset values (in-place edits; the RULES option will make them runtime switches later)
CHIPS_PER_LEVEL = opt('CHIPS_PER_LEVEL', 3)   # P chips per power level; original 5
BASE_SPEED  = opt('BASE_SPEED', 0x11)  # ship speed at spawn (17 = one S step); original $0D (13)
BOMB_FRAMES = opt('BOMB_FRAMES', 0x48) # bomb object lifetime; original $40 (64). +12.5% like the MD (48 -> 54)
HITBOX      = opt('HITBOX', 1)         # 14 px disc instead of the 22x23 px box (bullets and bodies)
HIT_RADIUS  = opt('HIT_RADIUS', 0x0380) # disc radius in position units (8.8; 1.0 = 2 screen px): 7 px
# New code lives above the original 256 KB: the forked MiSTer core maps Truxton's program
# window as 512 KB ($000000-$07FFFF). Not covered by any of the game's checksums.
CODE_ORG    = opt('CODE_ORG', 0x40000)
CODE_END    = opt('CODE_END', 0x80000)
PROG_SIZE   = 0x80000

# new RAM (unreferenced by the game, zero through two loops of play: NOTES.md)
RAM_FOCUS = 0x81F00   # word: 1 while focus (button 1) is held this frame
RAM_FCNT  = 0x81F02   # word: frames until the next auto shot

ORIG_CRC = {'b65_11.7k': 0x1A62379A, 'b65_10.7l': 0xAFF5195D}

# ---------------------------------------------------------------- tiny 68000 emitter
class Asm:
    """Hand-encoded 68000: words in, labels, short/word branch fixups."""
    def __init__(self, org):
        self.org, self.b, self.labels, self.fix = org, bytearray(), {}, []
    @property
    def pc(self): return self.org + len(self.b)
    def L(self, name): self.labels[name] = self.pc
    def w(self, *ws):
        for x in ws: self.b += struct.pack('>H', x & 0xFFFF)
    def l(self, x): self.b += struct.pack('>I', x & 0xFFFFFFFF)
    def bcc_s(self, cond, lab):          # cond: 0x60 bra, 0x66 bne, 0x67 beq, 0x6E bgt ...
        self.fix.append(('s', len(self.b), lab)); self.w(cond << 8)
    def bcc_w(self, cond, lab):          # 16-bit displacement (bra.w/bsr.w/beq.w ...)
        self.fix.append(('w', len(self.b), lab)); self.w(cond << 8, 0)
    def done(self):
        for kind, at, lab in self.fix:
            disp = self.labels[lab] - (self.org + at + 2)
            if kind == 's':
                assert -128 <= disp <= 127 and disp != 0, (lab, disp)
                self.b[at + 1] = disp & 0xFF
            else:
                assert -32768 <= disp <= 32767, (lab, disp)
                self.b[at + 2:at + 4] = struct.pack('>h', disp)
        return bytes(self.b)

BRA, BSR, BEQ, BNE, BGT, BCC, BCS = 0x60, 0x61, 0x67, 0x66, 0x6E, 0x64, 0x65
def abs_l(a): return [(a >> 16) & 0xFFFF, a & 0xFFFF]

# ---------------------------------------------------------------- load
def load(src):
    want = ('b65_11.7k', 'b65_10.7l')
    if os.path.isdir(src):
        chips = {n: open(os.path.join(src, n), 'rb').read() for n in want}
    else:
        z = zipfile.ZipFile(src)
        names = {os.path.basename(i): i for i in z.namelist()}
        chips = {n: z.read(names[n]) for n in want}
    for n, d in chips.items():
        assert zlib.crc32(d) == ORIG_CRC[n], '%s: not the original chip (CRC %08X)' % (n, zlib.crc32(d))
    ev, od = chips['b65_11.7k'], chips['b65_10.7l']
    return bytearray(b for p in zip(ev, od) for b in p)

# ---------------------------------------------------------------- build
def patch(rom, at, orig, new, note):
    orig = bytes.fromhex(orig.replace(' ', ''))
    assert rom[at:at + len(orig)] == orig, 'hook %06X (%s): unexpected bytes %s' % (at, note, rom[at:at + len(orig)].hex())
    assert len(new) == len(orig), (note, len(new), len(orig))
    rom[at:at + len(new)] = new
    HOOKS.append((at, note))

HOOKS = []

def jsr_nop(target, total):
    b = struct.pack('>HI', 0x4EB9, target)
    return b + b'\x4e\x71' * ((total - 6) // 2)

def build(rom):
    a = Asm(CODE_ORG)
    if FOCUS:
        # --- hook A ($5B34, player control): read the input word; button 1 = focus, button 3 = rapid
        a.L('focus_in')
        a.w(0x3010)                                  # move.w (a0),d0      (replaced)
        a.w(0x7218)                                  # moveq  #24,d1       (replaced)
        a.w(0x4279, *abs_l(RAM_FOCUS))               # clr.w  (RAM_FOCUS).l
        a.w(0x0800, 0x0004)                          # btst   #4,d0        button 1: focus
        a.bcc_s(BEQ, 'f_nofocus')
        a.w(0x33FC, 0x0001, *abs_l(RAM_FOCUS))       # move.w #1,(RAM_FOCUS).l
        a.bcc_s(BRA, 'f_auto')
        a.L('f_nofocus')
        a.w(0x0800, 0x0006)                          # btst   #6,d0        button 3: rapid
        a.bcc_s(BEQ, 'f_off')
        a.L('f_auto')
        a.w(0x08C0, 0x0004)                          # bset   #4,d0        shot held
        a.w(0x5379, *abs_l(RAM_FCNT))                # subq.w #1,(RAM_FCNT).l
        a.bcc_s(BGT, 'f_done')
        a.w(0x33FC, SHOT_RATE, *abs_l(RAM_FCNT))     # move.w #RATE,(RAM_FCNT).l
        a.w(0x3D7C, 0x0018, 0x0028)                  # move.w #24,40(a6)   counts as a new press: fires now
        a.bcc_s(BRA, 'f_done')
        a.L('f_off')
        a.w(0x4279, *abs_l(RAM_FCNT))                # clr.w  (RAM_FCNT).l  next press fires at once
        a.L('f_done')
        a.w(0x0880, 0x0006)                          # bclr   #6,d0        keep bit 6 out of the direction maths
        a.w(0x0800, 0x0004)                          # btst   #4,d0        (replaced; Z is used by the caller)
        a.w(0x4E75)                                  # rts (keeps CCR)
        # --- hook B ($5BB2, ship speed): fixed speed while focusing
        a.L('focus_speed')
        a.w(0x4A79, *abs_l(RAM_FOCUS))               # tst.w  (RAM_FOCUS).l
        a.bcc_s(BEQ, 'fs_norm')
        a.w(0x0640, FOCUS_SPEED)                     # addi.w #SPEED,d0
        a.bcc_s(BRA, 'fs_set')
        a.L('fs_norm')
        a.w(0xD06E, 0x0034)                          # add.w  52(a6),d0    (replaced) speed level
        a.L('fs_set')
        a.w(0x3D40, 0x0010)                          # move.w d0,16(a6)    (replaced)
        a.w(0x4E75)
    if HITBOX:
        # The game's collision tests ($1AF0 box-box, $1B36 point-in-box; C set = hit) are copied
        # unchanged into the expansion. Their entries jump to wrappers: when the player's hit
        # descriptor (PDESC, player +$18) is involved, the original test is a prefilter (the
        # 22x23 box contains the disc) and a disc test decides. Item pickups (player in a6 on
        # $1B36) keep the original box. Descriptor fields: -20 Y, -18 X, -16 up, -14 down,
        # -12 right, -10 left extents.
        PDESC = 0x81838
        RR = HIT_RADIUS * HIT_RADIUS
        a.L('hb_boxbox')
        a.w(0xBBFC, *abs_l(PDESC)); a.bcc_s(BEQ, 'hb_bb_p5')      # cmpa.l #PDESC,a5
        a.w(0xBDFC, *abs_l(PDESC)); a.bcc_s(BEQ, 'hb_bb_p6')      # cmpa.l #PDESC,a6
        a.bcc_w(BRA, 'orig_1af0')
        a.L('hb_bb_p5')
        a.bcc_w(BSR, 'orig_1af0'); a.bcc_s(BCC, 'hb_ret')
        a.w(0x48E7, 0x3880)                                          # movem.l d2-d4/a0,-(sp)
        a.w(0x204E)                                                  # movea.l a6,a0  (other object)
        a.bcc_s(BRA, 'hb_box_go')
        a.L('hb_bb_p6')
        a.bcc_w(BSR, 'orig_1af0'); a.bcc_s(BCC, 'hb_ret')
        a.w(0x48E7, 0x3880)
        a.w(0x204D)                                                  # movea.l a5,a0
        a.L('hb_box_go')
        a.bcc_w(BSR, 'hb_disc_box')
        a.w(0x4CDF, 0x011C)                                          # movem.l (sp)+,d2-d4/a0 (keeps CCR)
        a.L('hb_ret')
        a.w(0x4E75)
        a.L('hb_point')
        a.w(0xBBFC, *abs_l(PDESC)); a.bcc_w(BNE, 'orig_1b36')       # only the bullet path (a5 = player)
        a.bcc_w(BSR, 'orig_1b36'); a.bcc_s(BCC, 'hb_ret2')
        a.w(0x48E7, 0x3880)
        a.w(0x204E)                                                  # movea.l a6,a0  (the bullet)
        a.bcc_w(BSR, 'hb_disc_pt')
        a.w(0x4CDF, 0x011C)
        a.L('hb_ret2')
        a.w(0x4E75)
        # disc vs box: distance from the ship centre to the nearest point of the other box
        a.L('hb_disc_box')
        a.w(0x3439, *abs_l(PDESC - 0x12))                            # move.w (player X).l,d2
        a.w(0x3639, *abs_l(PDESC - 0x14))                            # move.w (player Y).l,d3
        a.w(0x3028, 0xFFEE)                                          # move.w -18(a0),d0  other X
        a.w(0x3228, 0xFFEC)                                          # move.w -20(a0),d1  other Y
        a.w(0x3800); a.w(0x9868, 0xFFF6)                             # d4 = X - left
        a.w(0xB444); a.bcc_s(BCC, 'hb_nl')                           # px >= left edge?
        a.w(0x9842); a.w(0x3004); a.bcc_s(BRA, 'hb_xd')              # dx = left - px
        a.L('hb_nl')
        a.w(0xD068, 0xFFF4)                                          # d0 = X + right
        a.w(0xB042); a.bcc_s(BCC, 'hb_inx')                          # right >= px: inside
        a.w(0x3802); a.w(0x9840); a.w(0x3004); a.bcc_s(BRA, 'hb_xd') # dx = px - right
        a.L('hb_inx')
        a.w(0x7000)
        a.L('hb_xd')
        a.w(0x3801); a.w(0x9868, 0xFFF2)                             # d4 = Y - down
        a.w(0xB644); a.bcc_s(BCC, 'hb_nb')
        a.w(0x9843); a.w(0x3204); a.bcc_s(BRA, 'hb_join')            # dy = bottom - py
        a.L('hb_nb')
        a.w(0xD268, 0xFFF0)                                          # d1 = Y + up
        a.w(0xB243); a.bcc_s(BCC, 'hb_iny')
        a.w(0x3803); a.w(0x9841); a.w(0x3204); a.bcc_s(BRA, 'hb_join')
        a.L('hb_iny')
        a.w(0x7200)
        a.bcc_s(BRA, 'hb_join')
        # disc vs point
        a.L('hb_disc_pt')
        a.w(0x3439, *abs_l(PDESC - 0x12)); a.w(0x3639, *abs_l(PDESC - 0x14))
        a.w(0x3028, 0xFFEE); a.w(0x3228, 0xFFEC)
        a.w(0x3802); a.w(0x9840); a.bcc_s(BCC, 'hb_p1'); a.w(0x4444)  # |px - X|
        a.L('hb_p1')
        a.w(0x3004)
        a.w(0x3803); a.w(0x9841); a.bcc_s(BCC, 'hb_p2'); a.w(0x4444)  # |py - Y|
        a.L('hb_p2')
        a.w(0x3204)
        # d0 = |dx|, d1 = |dy|: C set = hit when dx^2 + dy^2 < R^2
        a.L('hb_join')
        a.w(0x0C40, HIT_RADIUS); a.bcc_s(BCC, 'hb_miss')
        a.w(0x0C41, HIT_RADIUS); a.bcc_s(BCC, 'hb_miss')
        a.w(0xC0C0); a.w(0xC2C1); a.w(0xD081)                        # d0 = dx*dx + dy*dy
        a.w(0x0C80, *abs_l(RR))                                      # cmpi.l #R*R,d0
        a.w(0x4E75)
        a.L('hb_miss')
        a.w(0x7000)                                                  # moveq #0,d0: C clear
        a.w(0x4E75)
        # unchanged copies of the game's tests (short relative branches only, end in rts)
        a.L('orig_1af0'); a.b += bytes(rom[0x1AF0:0x1B36])
        a.L('orig_1b36'); a.b += bytes(rom[0x1B36:0x1B64])
    code = a.done()
    assert CODE_ORG + len(code) <= CODE_END, 'new code overflows its free block'
    if code:
        rom[CODE_ORG:CODE_ORG + len(code)] = code
        HOOKS.append((CODE_ORG, 'new code, %d bytes' % len(code)))
    if FOCUS:
        patch(rom, 0x5B34, '3010 7218 0800 0004', jsr_nop(a.labels['focus_in'], 8), 'focus: input')
        patch(rom, 0x5BB2, 'D06E 0034 3D40 0010', jsr_nop(a.labels['focus_speed'], 8), 'focus: speed')
    if HITBOX:
        patch(rom, 0x1AF0, '302D FFEE 906E FFEE', struct.pack('>HI', 0x4EF9, a.labels['hb_boxbox']) + b'\x4e\x71', 'hitbox: box-box test entry')
        patch(rom, 0x1B36, '302D FFEE 906E FFEE', struct.pack('>HI', 0x4EF9, a.labels['hb_point']) + b'\x4e\x71', 'hitbox: point-in-box test entry')
    if CHIPS_PER_LEVEL != 5:
        assert 1 <= CHIPS_PER_LEVEL <= 7
        patch(rom, 0x6AFE, '7205', struct.pack('>H', 0x7200 | CHIPS_PER_LEVEL), 'P chips per level (chip handler)')
        patch(rom, 0x68CA, '0004', struct.pack('>H', CHIPS_PER_LEVEL - 1), 'P item: "next chip levels up" sprite when chips == per-level - 1')
        patch(rom, 0x51EE, '0C50 0005', struct.pack('>HH', 0x0C50, CHIPS_PER_LEVEL), 'P chips per level (death: full counter cleared)')
    if BASE_SPEED != 0x0D:
        patch(rom, 0x5E30, '000D', struct.pack('>H', BASE_SPEED), 'spawn speed (player template +$10)')
        patch(rom, 0x5E54, '000D', struct.pack('>H', BASE_SPEED), 'spawn speed level (player template +$34)')
    if BOMB_FRAMES != 0x40:
        patch(rom, 0x662C, '0C41 0040', struct.pack('>HH', 0x0C41, BOMB_FRAMES), 'bomb lifetime')
    return bytes(checksums.fix(rom))

# ---------------------------------------------------------------- outputs
def diff_runs(orig, new, gap=8, maxlen=0xFFFF):
    """Changed byte runs, merging runs separated by fewer than `gap` equal bytes."""
    runs, i, n = [], 0, len(new)
    while i < n:
        if orig[i] == new[i]: i += 1; continue
        j = i + 1
        while j < n and j - i < maxlen:
            if orig[j] != new[j]: j += 1; continue
            k = j
            while k < n and k - j < gap and orig[k] == new[k]: k += 1
            if k < n and k - j < gap and k - i < maxlen: j = k
            else: break
        runs.append((i, new[i:j])); i = j
    return runs

def ips(orig, new):
    out = bytearray(b'PATCH')
    for at, data in diff_runs(orig, new):
        assert at != 0x454F46
        out += struct.pack('>I', at)[1:] + struct.pack('>H', len(data)) + data
    return bytes(out + b'EOF')

def ips_apply(orig, p):
    d = bytearray(orig); i = 5
    assert p[:5] == b'PATCH'
    while p[i:i + 3] != b'EOF':
        at = int.from_bytes(p[i:i + 3], 'big'); ln = int.from_bytes(p[i + 3:i + 5], 'big'); i += 5
        d[at:at + ln] = p[i:i + ln]; i += ln
    return bytes(d)

def mra(orig, new):
    recs = diff_runs(orig, new, maxlen=1024)   # MiSTer patch elements: 68000 addresses (the core's
                                               # program image is big-endian, b65_11 at even bytes)
    patches = '\n'.join('        <patch offset="0x%06X">%s</patch>' % (o, ' '.join('%02X' % b for b in d)) for o, d in recs)
    tpl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mister', 'template.mra')).read()
    return tpl.replace('@RBF@', RBF).replace('@NAME@', NAME).replace('@PATCHES@', patches)

def main():
    src = sys.argv[1]; out = sys.argv[2] if len(sys.argv) > 2 else 'build'
    os.makedirs(out, exist_ok=True)
    orig = bytes(load(src)) + b'\xff' * (PROG_SIZE - 0x40000)   # the .mra fills the expansion with $FF
    new = build(bytearray(orig))
    ok_h, ok_b, _, _ = checksums.check(new); assert ok_h and ok_b
    lo, hi = new[:0x40000], new[0x40000:]
    ev, od = lo[0::2], lo[1::2]
    # MAME test set (local tatsujinar driver): patched chips + expansion halves
    open(os.path.join(out, 'b65_11.7k'), 'wb').write(ev)
    open(os.path.join(out, 'b65_10.7l'), 'wb').write(od)
    open(os.path.join(out, 'ajax_ev.bin'), 'wb').write(hi[0::2])
    open(os.path.join(out, 'ajax_od.bin'), 'wb').write(hi[1::2])
    for chip, o, n in (('b65_11.7k', orig[0:0x40000:2], ev), ('b65_10.7l', orig[1:0x40000:2], od)):
        p = ips(o, n); assert ips_apply(o, p) == n
        open(os.path.join(out, '%s %s.ips' % (FILE_STEM, chip)), 'wb').write(p)
    open(os.path.join(out, NAME + '.mra'), 'w').write(mra(orig, new))
    for at, note in HOOKS: print('%06X  %s' % (at, note))
    print('b65_11.7k %08X   b65_10.7l %08X   program (512 KB) %08X' % (zlib.crc32(ev), zlib.crc32(od), zlib.crc32(new)))

if __name__ == '__main__':
    main()
