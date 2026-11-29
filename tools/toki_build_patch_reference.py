#!/usr/bin/env python3
"""Toki: Going Ape Spit / JuJu Densetsu (Japan) (En) -- gameplay patch builder.

Changes:
  1. Faster walking speed (base speed x WALK_SPEED; shoes / underwater x1.5 still stack on top)
  2. Toki survives hits: dies on the MAX_HITS-th hit within one life
  3. 5 seconds of invincibility (blinking) after a hit
  4. Power-ups (star, shoes, weapon spit) last twice as long
  5. Walk animation sped up to match the new walk speed
  7. Level timer kept (TIMER=True; time over = death and refills hearts) - or disabled with TIMER=False
  9. Double jump (DOUBLE_JUMP, off by default)
 10. Hearts persist across section changes
 11. Spikes and pits kill instantly (SPIKES_HURT=False). With SPIKES_HURT=True, visible
     spikes cost a heart instead, and a deadly floor below the top of the HUD still counts as a pit
  8. HUD life bar: three hearts after the clock (weapon icon moved right), greyed out as you take hits
  6. Knockback on a non-fatal hit: hop away from the hit, tumbling through
     death-animation poses $29 -> $2C (tileset 3), control returns on landing

RAM used (unused fields in the player object at $FF1CD4):
  $FF1D2C = 88(a0) : i-frame timer (frames)
  $FF1D2E = 90(a0) : hits taken this life
  $FF1D30 = 92(a0) : knockback timer (frames)
  $FF1D32 = 94(a0) : knockback direction (-1 / +1)
"""
import struct, sys, os

def opt(name, default):
    """Setting, overridable from the environment as REDUX_<NAME> (used by tools/make_ports.py)."""
    v = os.environ.get('REDUX_' + name)
    if v is None: return default
    return {'True': True, 'False': False}.get(v, v)

# ---------------- tunables ----------------
WALK_SPEED  = 0x00018000   # 16.16 px/frame. Original = $00010000 (1.0). 1.5x = $18000
MAX_HITS    = 3            # die on the 3rd hit (original game = 1)
IFRAMES     = 300          # 5 s at 60 Hz
HURT_SFX    = 3            # sound played on a non-fatal hit
HURT_VOICE  = True         # True: HURT_SFX is a VOICE (options-menu voice test, via $40D4); 3 = enemy ape "oof"
                           # False: HURT_SFX is a regular sound effect (via $40BC)
SPIKES_HURT = opt('SPIKES_HURT', False)        # False: spikes (and pits) kill instantly, like the original game
                           # True:  spikes cost a heart (+ bounce off floor spikes); pits still kill
PIT_LINE    = 0xC0         # deadly floor touched at/below this screen line (top of the HUD) = pit: instant death
SPIKE_BOUNCE = 0xFFFA0000  # y velocity when bounced off floor spikes (-6.0 = normal jump)
STAR_TIME   = 0x0800       # original $0400
SHOES_TIME  = 0x0800       # original $0400
WEAPON_TIME = 0x50         # original $28
KNOCK_HOP   = 0xFFFC0000   # y velocity of the knockback hop (-4.0, same as an enemy stomp)
KNOCK_TIME  = 40           # max knockback frames (ends early on landing)
KNOCK_POSE2 = 10           # frames of pose $29 before switching to $2C
KNOCK_MIN   = 8            # knockback lasts at least this many frames
DOUBLE_JUMP = opt('DOUBLE_JUMP', False)        # one extra jump in mid-air (resets on landing)
DJ_FLAG     = 0xFF1B83     # 'air jump used' byte: only free when TIMER is off (it's the timer's seconds byte)
LIFE_ICON   = opt('LIFE_ICON', 'heart')      # 'heart' (custom art in heart_art.py) or 'banana' (fruit frame $231)
TIMER       = opt('TIMER', True)         # keep the level timer (time over = death, which also refills hearts)
HUD_COL     = 17 if TIMER else 12   # HUD column of the first heart: after the clock, or where TIME was
ICON_COL    = 24 if TIMER else 21   # weapon icon column (original 21) - moved right to make room
assert not (TIMER and DOUBLE_JUMP), 'DJ_FLAG lives in the timer RAM: pick another free byte first'
BANANA_VRAM = 0xBB00       # tiles $5D8-$5DF: free gap between item tiles ($5C0-$5D7) and the sprite table ($BC00)
import os
SFX_TEST    = os.environ.get('SFX_TEST') == '1'   # sound-finder build: each hit plays the next sound id
if SFX_TEST:
    SFX_BASE = int(os.environ.get('SFX_BASE', '0'))
    MAX_HITS = 18 if SFX_BASE else 45; IFRAMES = 45
FREE        = 0x07D600     # free space (ROM is $FF-padded from $7D5B2)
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
    def bcc_s(self, op, lab):   # op = high byte e.g. 0x66 bne
        self.fix.append(('s', len(self.b), lab)); self.w(op << 8)
    def bcc_w(self, op, lab):
        self.w(op << 8); self.fix.append(('w', len(self.b), lab)); self.w(0)
    def lea_lab(self, lab, reg):   # lea (label).l,aN
        self.w(0x41F9 | (reg << 9)); self.fix.append(('l', len(self.b), lab)); self.l(0)
    def jmp(self, a): self.w(0x4EF9); self.l(T(a))
    def jsr(self, a): self.w(0x4EB9); self.l(T(a))
    def done(self):
        for kind, off, lab in self.fix:
            tgt = self.labels[lab]
            if kind == 'l':
                self.b[off:off+4] = struct.pack('>I', tgt); continue
            if kind == 's':
                disp = tgt - (self.org + off + 2)
                assert -128 <= disp <= 127 and disp != 0, (lab, disp)
                self.b[off+1] = disp & 0xFF
            else:
                disp = tgt - (self.org + off)
                assert -32768 <= disp <= 32767
                self.b[off:off+2] = struct.pack('>h', disp)
        return bytes(self.b)

BNE, BEQ, BCC, BRA, BSR = 0x66, 0x67, 0x64, 0x60, 0x61

# ---- banana graphics: fruit frame $231 = tiles $64-$67 of the item set at $57C94
def _decomp(rom, a):
    hdr = struct.unpack('>H', rom[a:a+2])[0]; a += 2
    n = hdr & 0x3FFF; sh = 4 - (hdr >> 14); mask = (1 << sh) - 1; out = bytearray()
    for _ in range(n + 1):
        fl = rom[a]; a += 1
        for bit in range(8):
            if fl & (0x80 >> bit):
                b = rom[a]; a += 1; src = len(out) - (b >> sh) - 1
                for i in range((b & mask) + 1): out.append(out[src + i])
            else:
                out.append(rom[a]); a += 1
    return bytes(out)
def _grey(tiles):
    # yellow(1)->light grey(4), highlight(4)->4, shade(8)->outline(9)
    m = {1: 4, 4: 4, 8: 9}
    out = bytearray()
    for b in tiles:
        hi, lo = b >> 4, b & 15
        out.append((m.get(hi, hi) << 4) | m.get(lo, lo))
    return bytes(out)
_src = open(sys.argv[1], 'rb').read() if len(sys.argv) > 1 else None

# ---- which release are we patching? Addresses in this file are JuJu Densetsu (JP) addresses;
#      for other releases each one is translated through ports.py (generated by tools/make_ports.py
#      from both ROMs), or live via xlate.py when JP_REF=<path to the JP ROM> is set.
import zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
VERSIONS = {
    0xD09B1EF1: ('jp', 'JuJu Densetsu (Japan) (En)'),
    0x7362C3F4: ('us', 'Toki - Going Ape Spit (USA, Europe)'),
}
TARGET, TARGET_NAME = 'jp', VERSIONS[0xD09B1EF1][1]
if _src:
    _crc = zlib.crc32(_src)
    if _crc not in VERSIONS:
        raise SystemExit('Unrecognised ROM (CRC32 %08X). Supported: %s' % (
            _crc, ', '.join('%s %08X' % (n, c) for c, (_, n) in VERSIONS.items())))
    TARGET, TARGET_NAME = VERSIONS[_crc]
USED = set()
if TARGET == 'jp':
    _T = lambda x: x
elif os.environ.get('JP_REF'):
    from xlate import Xlate
    _T = Xlate(open(os.environ['JP_REF'], 'rb').read(), _src)
else:
    from ports import PORTS
    def _T(x):
        try: return PORTS[TARGET][x]
        except KeyError: raise SystemExit('ports.py has no %s address for $%X - run tools/make_ports.py' % (TARGET, x))
def T(x):
    """JP ROM address -> address in the ROM being patched (RAM and our own code pass through)."""
    if x >= FREE: return x
    USED.add(x)
    return _T(x)
BANANA_TILES = b''
if _src:
    if LIFE_ICON == 'banana':
        _t = _decomp(_src, T(0x57C94) + 4)[4*32:8*32]
        _t = bytes(((b >> 4 or 5) << 4) | ((b & 15) or 5) for b in _t)   # opaque black background (slot 5)
        BANANA_TILES = _t + _grey(_t)
    else:
        import os
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import heart_art
        BANANA_TILES = heart_art.tiles(heart_art.HEART) + heart_art.tiles(heart_art.HEART, grey=True)
    assert len(BANANA_TILES) == 256

a = Asm(FREE)
# ---- HURT: a0 = player. Replaces calls to the kill routine $ABF0 for damage sources.
a.L('HURT')
a.w(0x7001)                                 # moveq #1,d0       knock right...
a.w(0x0828, 0x0001, 0x0037)                 # btst #1,55(a0)    ...unless facing right
a.bcc_s(BEQ, 'HURT_D0')
a.w(0x70FF)                                 # moveq #-1,d0
a.L('HURT_D0')                              # d0.w = knockback direction
a.w(0x0839, 0x0002); a.l(0xFF0000)          # btst #2,($FF0000).l   debug invincibility
a.bcc_w(BNE, 'KILLRAW')
a.w(0x0C79, 0x2710); a.l(0xFF00D8)          # cmpi.w #$2710,($FF00D8).l
a.bcc_w(BEQ, 'KILLRAW')
a.w(0x0828, 0x0000, 0x0036)                 # btst #0,54(a0)   already dying?
a.bcc_s(BNE, 'RET')
a.w(0x4A68, 0x0058)                         # tst.w 88(a0)     invincible?
a.bcc_s(BNE, 'RET')
a.w(0x5268, 0x005A)                         # addq.w #1,90(a0)
a.w(0x0C68, MAX_HITS, 0x005A)               # cmpi.w #MAX,90(a0)
a.bcc_s(BCC, 'KILL')                        # bhs -> kill
a.w(0x317C, IFRAMES, 0x0058)                # move.w #IFRAMES,88(a0)
a.w(0x0C39, 0x0002); a.l(0xFF1B8A)          # cmpi.b #2,($FF1B8A).l  underwater: no knockback
a.bcc_s(BEQ, 'NOKNOCK')
a.w(0x3140, 0x005E)                         # move.w d0,94(a0)  direction
a.w(0x317C, KNOCK_TIME, 0x005C)             # move.w #T,92(a0)
a.w(0x217C); a.l(KNOCK_HOP); a.w(0x0024)    # move.l #hop,36(a0)
a.w(0x0268, 0xC402, 0x0036)                 # andi.w #$C402,54(a0)
a.w(0x0068, 0x0001, 0x0036)                 # ori.w #1,54(a0)   airborne
a.L('NOKNOCK')
a.w(0x48E7, 0x7F7E)                         # movem.l d1-d7/a1-a6,-(sp)
if SFX_TEST:
    a.w(0x3028, 0x005A)                     # move.w 90(a0),d0   sound id = hit count (+ base)
    if SFX_BASE: a.w(0x0640, SFX_BASE)      # addi.w #base,d0
else:
    a.w(0x7000 | (HURT_SFX & 0xFF))         # moveq #sfx,d0
a.jsr(0x40D4 if (HURT_VOICE and not SFX_TEST) else 0x40BC)   # play voice / sound effect
a.w(0x4CDF, 0x7EFE)                         # movem.l (sp)+,d1-d7/a1-a6
a.L('RET'); a.w(0x4E75)                     # rts
a.L('KILL')
a.w(0x42A8, 0x0058)                         # clr.l 88(a0)   reset timer + hits
a.w(0x42A8, 0x005C)                         # clr.l 92(a0)   reset knockback
a.L('KILLRAW')
a.jmp(0xABF0)                               # original kill routine

# ---- enemy body contact (was jsr $ABF0 at $9D5C, then fell into death cleanup)
a.L('ENEMYHIT')
a.w(0x7001)                                 # moveq #1,d0
a.w(0x3E28, 0x0018)                         # move.w 24(a0),d7   (d7 is reloaded at $9D6A path? saved below)
a.w(0xBE6D, 0x0018)                         # cmp.w 24(a5),d7
a.bcc_s(0x6C, 'EH_DIR')                     # bge: player right of enemy -> +1
a.w(0x70FF)                                 # moveq #-1,d0
a.L('EH_DIR')
a.w(0x3E39); a.l(0xFF00D8)                  # move.w ($FF00D8).l,d7  restore d7 as original code had it
a.bcc_w(BSR, 'HURT_D0')
a.w(0x0828, 0x0000, 0x0036)                 # btst #0,54(a0)
a.bcc_s(BNE, 'EH_DEAD')
a.w(0x588F)                                 # addq.l #4,sp
a.jmp(0x9D6A)                               # resume normal update
a.L('EH_DEAD'); a.w(0x4E75)

# ---- floor spikes (was bsr $ABF0 at $A888)
a.L('SPIKEFLOOR')
if SPIKES_HURT:
    a.w(0x3028, 0x001C)                     # move.w 28(a0),d0      feet y
    a.w(0x9079); a.l(0xFF1BC8)              # sub.w ($FF1BC8).l,d0  - camera y = screen line
    a.w(0x0C40, PIT_LINE)                   # cmpi.w #PIT_LINE,d0
    a.bcc_s(0x6D, 'SF_SPIKE')               # blt: visible -> spikes
    a.bcc_w(BSR, 'KILL')                    # out of sight -> pit: instant death
    a.bcc_s(BRA, 'SF_CHECK')
    a.L('SF_SPIKE')
    a.bcc_w(BSR, 'HURT')
else:
    a.bcc_w(BSR, 'KILL')                    # spikes and pits: instant death (resets hearts)
a.L('SF_CHECK')
a.w(0x0828, 0x0000, 0x0036)                 # btst #0,54(a0)
a.bcc_s(BEQ, 'SF_ALIVE')
a.jmp(0xA3FC)
a.L('SF_ALIVE')
a.w(0x0C39, 0x0002); a.l(0xFF1B8A)          # cmpi.b #2,($FF1B8A).l  underwater stage
a.bcc_s(BNE, 'SF_BOUNCE')
a.jmp(0xA6DC)                               # treat as solid floor
a.L('SF_BOUNCE')
a.w(0x217C); a.l(SPIKE_BOUNCE); a.w(0x0024) # move.l #v,36(a0)
a.w(0x0268, 0xC402, 0x0036)                 # andi.w #$C402,54(a0)
a.w(0x0068, 0x0001, 0x0036)                 # ori.w #1,54(a0)   airborne
a.jmp(0xA3FC)

# ---- ceiling spikes (was bsr $ABF0 / bra $A9BE at $A9DE)
a.L('SPIKECEIL')
a.bcc_w(BSR, 'HURT' if SPIKES_HURT else 'KILL'); a.jmp(0xA9BE)
# ---- wall spikes (was bsr $ABF0 / bra $AB60 at $ABE6)
a.L('SPIKEWALL')
a.bcc_w(BSR, 'HURT' if SPIKES_HURT else 'KILL'); a.jmp(0xAB60)

# ---- per-frame tick (hooked at $A1B8: tst.w 82(a0) / beq.s $A1F6)
a.L('TICK')
a.w(0x4A68, 0x0058)                         # tst.w 88(a0)
a.bcc_s(BEQ, 'STAR')
a.w(0x0250, 0xF7FF)                         # andi.w #$F7FF,(a0)  visible
a.w(0x5368, 0x0058)                         # subq.w #1,88(a0)
a.bcc_s(BEQ, 'STAR')
a.w(0x0828, 0x0002, 0x0059)                 # btst #2,89(a0)  (timer bit 2 -> 4-frame blink)
a.bcc_s(BEQ, 'STAR')
a.w(0x0050, 0x0800)                         # ori.w #$800,(a0)  hide sprite
a.L('STAR')
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)
a.bcc_s(BEQ, 'STAR2')
a.w(0x5368, 0x005C)                         # subq.w #1,92(a0)
a.bcc_s(BEQ, 'STAR2')
a.w(0x0828, 0x0000, 0x0037)                 # btst #0,55(a0)   airborne?
a.bcc_s(BNE, 'STAR2')
a.w(0x0C68, KNOCK_TIME-KNOCK_MIN, 0x005C)   # cmpi.w #T-MIN,92(a0)
a.bcc_s(0x62, 'STAR2')                      # bhi: too early to end
a.w(0x4268, 0x005C)                         # clr.w 92(a0)    landed: knockback over
a.L('STAR2')
a.w(0x4A68, 0x0052)                         # tst.w 82(a0)  star timer (original test)
a.bcc_s(BNE, 'TK_RET')
a.w(0x588F)                                 # addq.l #4,sp
a.jmp(0xA1F6)
a.L('TK_RET'); a.w(0x4E75)

# ---- walk speed (hooked at $9BEA: move.w 0(a3),d7 / swap d7)
a.L('SPEED')
a.w(0x3E2B, 0x0000)                         # move.w 0(a3),d7
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)
a.bcc_s(BEQ, 'SP_IN')
a.w(0x3E28, 0x005E)                         # move.w 94(a0),d7  knockback direction
a.L('SP_IN')
a.w(0x4A47)                                 # tst.w d7
a.bcc_s(BEQ, 'SP_ZERO')
a.bcc_s(0x6B, 'SP_NEG')                     # bmi
a.w(0x2E3C); a.l(WALK_SPEED); a.w(0x4E75)   # move.l #spd,d7 / rts
a.L('SP_NEG')
a.w(0x2E3C); a.l(-WALK_SPEED); a.w(0x4E75)
a.L('SP_ZERO')
a.w(0x7E00, 0x4E75)                         # moveq #0,d7 / rts

# ---- walk animation rate (hooked at $9F3E: addq.w #1,d7 / move.b (a2),d0 / ext.w d0)
# Walk cycle table is at $9F68 (a2 = $9F69 here). Original: +1 tick/frame, 8 ticks per cell.
# Normal walk: +1.5/frame on average (matches 1.5x speed).
# Shoes or underwater stage (extra x1.5 speed): +2/frame.
a.L('ANIM')
a.w(0x5247)                                 # addq.w #1,d7
a.w(0xB5FC); a.l(T(0x9F69))                 # cmpa.l #walk-table,a2
a.bcc_s(BNE, 'AN_DONE')
a.w(0x4A6B, 0x0000)                         # tst.w 0(a3)   d-pad left/right held?
a.bcc_s(BEQ, 'AN_DONE')                     # no: standing pose (game parks counter at 6)
a.w(0x4A68, 0x0050)                         # tst.w 80(a0)  shoes?
a.bcc_s(BNE, 'AN_EXTRA')
a.w(0x0C39, 0x0002); a.l(0xFF1B8A)          # cmpi.b #2,($FF1B8A).l
a.bcc_s(BEQ, 'AN_EXTRA')
a.w(0x0828, 0x0000, 0x0047)                 # btst #0,71(a0)  every other frame
a.bcc_s(BEQ, 'AN_DONE')
a.L('AN_EXTRA')
a.w(0x5247)                                 # addq.w #1,d7
a.L('AN_DONE')
a.w(0x1012, 0x4880, 0x4E75)                 # move.b (a2),d0 / ext.w d0 / rts

# ---- animation select (hooked at $9EA6: moveq #0,d0 / move.b (a2)+,d0 / cmp.w 62(a0),d0)
# During knockback keep tileset 3 (death poses) in VRAM and skip normal animation.
a.L('ANIMSEL')
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)
a.bcc_s(BNE, 'AS_HURT')
a.w(0x7000, 0x101A, 0xB068, 0x003E, 0x4E75) # moveq #0,d0 / move.b (a2)+,d0 / cmp.w 62(a0),d0 / rts
a.L('AS_HURT')
a.w(0x588F)                                 # addq.l #4,sp
a.w(0x7003)                                 # moveq #3,d0
a.w(0xB068, 0x003E)                         # cmp.w 62(a0),d0
a.bcc_s(BEQ, 'AS_OK')
a.w(0x3140, 0x003E)                         # move.w d0,62(a0)
a.jsr(0x124A8)                              # queue tileset 3 upload
a.L('AS_OK')
a.jmp(0x9FE8)

# ---- player sprite draw (hooked at $A312: jsr $27A2)
# Swap in the tumble pose only for drawing; collision keeps using the normal frame.
a.L('DRAW')
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)
a.bcc_s(BNE, 'DR_HURT')
a.jmp(0x27A2)
a.L('DR_HURT')
a.w(0x2F08)                                 # move.l a0,-(sp)
a.w(0x3F28, 0x0002)                         # move.w 2(a0),-(sp)
a.w(0x7029)                                 # moveq #$29,d0
a.w(0x0C68, KNOCK_TIME-KNOCK_POSE2, 0x005C) # cmpi.w #T-P2,92(a0)
a.bcc_s(0x62, 'DR_P1')                      # bhi: still first pose
a.w(0x702C)                                 # moveq #$2C,d0
a.L('DR_P1')
a.w(0x4A68, 0x005E)                         # tst.w 94(a0)    knocked left = facing right
a.bcc_s(0x6B, 'DR_FACE')                    # bmi
a.w(0x0640, 0x0043)                         # addi.w #$43,d0  mirrored set
a.L('DR_FACE')
a.w(0x3140, 0x0002)                         # move.w d0,2(a0)
a.jsr(0x27A2)
a.w(0x301F)                                 # move.w (sp)+,d0
a.w(0x205F)                                 # movea.l (sp)+,a0
a.w(0x3140, 0x0002)                         # move.w d0,2(a0)
a.w(0x4E75)

# ---- HUD life bar: drawn after the FOOD counter (hook at $11CD4), or in place of the timer draw
a.L('LIFE2')
a.jsr(0x31AC)                               # the FOOD digits this call replaced
# ...falls straight through into LIFEBAR
# 3 bananas (frame $231 tiles) in HUD rows 25-26; spent ones drawn grey.
def vcmd(addr): return 0x40000000 | ((addr & 0x3FFF) << 16) | (addr >> 14)
BT = BANANA_VRAM // 32
if SFX_TEST:
    a.L('LIFEBAR')
    a.w(0x48E7, 0xFFFE)                     # movem.l d0-d7/a0-a6,-(sp)
    a.lea_lab('SFXDESC', 1)                 # lea SFXDESC,a1  -> becomes 'lea ...,a1'? fixed below
    a.w(0x2C59)                             # movea.l (a1)+,a6
    a.w(0x3611)                             # move.w (a1),d3
    a.w(0x7C00)                             # moveq #0,d6
    a.w(0x3C39); a.l(0xFF1D2E)              # move.w ($FF1D2E).l,d6
    if SFX_BASE: a.w(0x0646, SFX_BASE)      # addi.w #base,d6
    a.jsr(0x43E4)                           # binary -> BCD
    a.jsr(0x31AC)                           # draw 2 digits
    a.w(0x4CDF, 0x7FFF)                     # movem.l (sp)+,d0-d7/a0-a6
    a.w(0x4E75)
    a.L('SFXDESC'); a.l(0xA000 + 26*128 + 13*2); a.w(0x8000)
    a.L('LIFEBAR_REAL')
a.L('LIFEBAR' if not SFX_TEST else 'LIFEBAR_UNUSED')
a.w(0x40E7)                                 # move sr,-(sp)
a.w(0x48E7, 0xF0E0)                         # movem.l d0-d3/a0-a2,-(sp)
a.w(0x46FC, 0x2700)                         # move #$2700,sr
a.w(0x43F9); a.l(0xC00004)                  # lea $C00004,a1
a.w(0x45F9); a.l(0xC00000)                  # lea $C00000,a2
a.w(0x22BC); a.l(vcmd(BANANA_VRAM))         # move.l #cmd,(a1)
a.lea_lab('BANANAS', 0)                     # lea BANANAS,a0
a.w(0x703F)                                 # moveq #63,d0
a.L('LB_UP'); a.w(0x2498)                   # move.l (a0)+,(a2)
a.w(0x51C8); a.fix.append(('w', len(a.b), 'LB_UP')); a.w(0)   # dbf d0,LB_UP
a.w(0x7200 | MAX_HITS)                      # moveq #MAX,d1
a.w(0x9279); a.l(0xFF1D2E)                  # sub.w ($FF1D2E).l,d1   bananas left
for row, (t0, t1) in ((25, (0, 2)), (26, (1, 3))):
    a.w(0x22BC); a.l(vcmd(0xA000 + row*128 + HUD_COL*2))   # move.l #cmd,(a1)
    a.w(0x7400)                             # moveq #0,d2   banana index
    lab = f'LB_R{row}'; a.L(lab)
    a.w(0x363C, 0xE000 | (BT + 0))          # move.w #yellow base,d3
    a.w(0xB441)                             # cmp.w d1,d2
    a.bcc_s(0x6D, lab + 'Y')                # blt: still have it
    a.w(0x363C, 0xE000 | (BT + 4))          # grey base
    a.L(lab + 'Y')
    a.w(0x3003); a.w(0x0640, t0); a.w(0x3480)   # move.w d3,d0 / addi.w #t0,d0 / move.w d0,(a2)
    a.w(0x3003); a.w(0x0640, t1); a.w(0x3480)   # right column
    a.w(0x5242)                             # addq.w #1,d2
    a.w(0x0C42, MAX_HITS)                   # cmpi.w #MAX,d2
    a.bcc_s(0x6D, lab)                      # blt
a.w(0x4CDF, 0x070F)                         # movem.l (sp)+,d0-d3/a0-a2
a.w(0x46DF)                                 # move (sp)+,sr
a.w(0x4E75)
a.L('BANANAS')
a.b += BANANA_TILES

# ---- double jump (hooked at $9882: move.w 54(a0),d0 / btst #2,d0)
# The game clears the jump-press bit whenever Toki isn't on the ground ($989A).
# Let one fresh press through per airtime.
a.L('DJ')
a.w(0x3028, 0x0036)                         # move.w 54(a0),d0
a.w(0x0800, 0x0002)                         # btst #2,d0        on ground?
a.bcc_s(BNE, 'DJ_GROUND')
a.w(0x082C, 0x0004, 0x0001)                 # btst #4,1(a4)     jump just pressed?
a.bcc_s(BEQ, 'DJ_BLOCK')
a.w(0x4A39); a.l(DJ_FLAG)                   # tst.b flag        already used?
a.bcc_s(BNE, 'DJ_BLOCK')
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)      in knockback?
a.bcc_s(BNE, 'DJ_BLOCK')
a.w(0x0828, 0x0000, 0x0036)                 # btst #0,54(a0)    dying?
a.bcc_s(BNE, 'DJ_BLOCK')
a.w(0x13FC, 0x0001); a.l(DJ_FLAG)           # move.b #1,flag
a.w(0x588F)                                 # addq.l #4,sp
a.jmp(0x989E)                               # skip the mask -> jump code runs
a.L('DJ_BLOCK')
a.w(0x44FC, 0x0004)                         # move #4,ccr  (Z=1 -> caller masks the press)
a.w(0x4E75)
a.L('DJ_GROUND')
a.w(0x4239); a.l(DJ_FLAG)                   # clr.b flag
a.w(0x0800, 0x0002)                         # btst #2,d0   (restore Z=0)
a.w(0x4E75)

# ---- keep the hit count across section changes (hooked at $2820, the object-area clear)
# The game wipes $FF1CD4-$FF43D2 (player + all objects) when it redraws for a new section,
# which used to refill the hearts. Death already resets the count via KILL.
a.L('CLEARKEEP')
a.w(0x3F39); a.l(0xFF1D2E)                  # move.w ($FF1D2E).l,-(sp)   hits taken
a.w(0x41F9); a.l(0xFF1CD4)                  # lea $FF1CD4,a0
a.w(0x43F9); a.l(0xFF43D2)                  # lea $FF43D2,a1
a.w(0x7000)                                 # moveq #0,d0
a.L('CK_LOOP')
a.w(0x10C0)                                 # move.b d0,(a0)+
a.w(0xB1C9)                                 # cmpa.l a1,a0
a.bcc_s(BNE, 'CK_LOOP')
a.w(0x33DF); a.l(0xFF1D2E)                  # move.w (sp)+,($FF1D2E).l
a.w(0x4E75)

code = a.done()
L = a.labels

# ---------------- hooks into original code ----------------
def jsr_b(t): return bytes.fromhex('4EB9') + struct.pack('>I', t)
def jmp_b(t): return bytes.fromhex('4EF9') + struct.pack('>I', t)
patches = [
    # addr, expected original bytes, new bytes, note
    (0x9BEA, '3E2B00004847', jsr_b(L['SPEED']), 'walk speed hook'),
    (0x9D5C, '4EB90000ABF0', jsr_b(L['ENEMYHIT']), 'enemy contact -> HURT'),
    (0xA888, '610003660828', jmp_b(L['SPIKEFLOOR']), 'floor spikes -> HURT + bounce'),
    (0xA9DE, '6100021060DA', jmp_b(L['SPIKECEIL']), 'ceiling spikes -> HURT'),
    (0xABE6, '610000086000', jmp_b(L['SPIKEWALL']), 'wall spikes -> HURT'),
    (0x1B4C6, '4EB90000ABF0', jsr_b(L['HURT']), 'object/projectile hit -> HURT'),
    (0x11F7E, '4EF90000ABF0', jmp_b(L['KILL']), 'time over: kill + reset hits'),
    (0xA1B8, '4A6800526738', jsr_b(L['TICK']), 'i-frame tick hook'),
    (0x9F3E, '524710124880', jsr_b(L['ANIM']), 'walk animation rate hook'),
    (0x9EA6, '7000101AB068', jsr_b(L['ANIMSEL']), 'anim select hook (knockback tileset)'),
    (0x9EAC, '003E', bytes.fromhex('4E71'), 'nop (rest of replaced cmp)'),
    (0xA312, '4EB9000027A2', jsr_b(L['DRAW']), 'player draw hook (tumble pose)'),
    *([(0x11CD4, '4EB9000031AC', jsr_b(L['LIFE2']), 'HUD: FOOD digits, then the life bar'),
       (0x57E8, '0000ACAA', struct.pack('>I', 0xAC80 + ICON_COL*2), 'HUD weapon icon position')]
      if TIMER else
      [(0x11C60, '43F900005788', jsr_b(L['LIFEBAR']), 'HUD: life bar instead of timer'),
       (0x11C66, '2C59', bytes.fromhex('6024'), 'bra.s $11C8C (skip old timer draw)'),
       (0x562C, '54494D45', b'    ', 'HUD label TIME -> blank'),
       (0x5654, '783A7878', b'    ', 'HUD x:xx -> blank')]),
    *([(0x9882, '302800360800', jsr_b(L['DJ']), 'double jump hook'),
       (0x9888, '0002', bytes.fromhex('4E71'), 'nop (rest of btst)')] if DOUBLE_JUMP else []),
    (0x2820, '41F900FF1CD4', jmp_b(L['CLEARKEEP']), 'object clear keeps hit count'),
    *([] if TIMER else [(0x11DEC, '4A39', bytes.fromhex('4E75'), 'timer countdown disabled (rts)')]),
    (0xA2B2, '0400', struct.pack('>H', SHOES_TIME), 'shoes duration'),
    (0xA2C4, '0400', struct.pack('>H', STAR_TIME), 'star duration'),
    (0x11380, '0028', struct.pack('>H', WEAPON_TIME), 'weapon duration'),
]

def _masked(b):
    """Blank out pointer-like longs (they legitimately differ between releases)."""
    b = bytearray(b)
    for i in range(0, len(b) - 3, 2):
        if 0x200 <= struct.unpack('>I', b[i:i+4])[0] < 0x80000: b[i:i+4] = bytes(4)
    return bytes(b)

def build(src, dst):
    rom = bytearray(open(src, 'rb').read())
    assert len(rom) == 0x80000
    assert rom[FREE-0x10:FREE+len(code)+0x10] == b'\xFF' * (len(code)+0x20), 'free space not free'
    for jp_addr, exp, new, note in patches:
        addr = T(jp_addr)
        exp = bytes.fromhex(exp)
        cur = bytes(rom[addr:addr+len(new)])
        assert len(exp) == len(new), (hex(jp_addr), note)
        assert _masked(cur) == _masked(exp), ('original code not found', TARGET, hex(addr), cur.hex(), exp.hex(), note)
        rom[addr:addr+len(new)] = new
    rom[FREE:FREE+len(code)] = code
    s = sum(struct.unpack('>%dH' % ((len(rom)-0x200)//2), rom[0x200:])) & 0xFFFF
    rom[0x18E:0x190] = struct.pack('>H', s)
    open(dst, 'wb').write(rom)
    return rom

def ips(orig, new, path):
    out = bytearray(b'PATCH'); i = 0; n = len(orig)
    while i < n:
        if orig[i] == new[i]: i += 1; continue
        j = i
        while j < n and j - i < 0xFFFF and (orig[j] != new[j] or (j+1 < n and orig[j+1] != new[j+1] and j+1-i < 0xFFFF)):
            j += 1
        if i == 0x454F46: i -= 1   # avoid 'EOF' offset
        out += struct.pack('>I', i)[1:] + struct.pack('>H', j-i) + new[i:j]; i = j
    out += b'EOF'
    open(path, 'wb').write(out)

if __name__ == '__main__':
    src, dst, ipsp = sys.argv[1:4]
    orig = open(src, 'rb').read()
    new = build(src, dst)
    ips(orig, new, ipsp)
    print('target: %s (%s)  output CRC32 %08X' % (TARGET_NAME, TARGET, zlib.crc32(new)))
    if os.environ.get('WRITE_PORTS') and TARGET != 'jp':
        import ports_io
        ports_io.update(TARGET, {x: _T(x) for x in USED})
    print('code %06X-%06X (%d bytes)' % (FREE, FREE+len(code), len(code)))
    for k, v in sorted(L.items(), key=lambda x: x[1]): print(f'  {k:10s} {v:06X}')
    print('checksum %04X' % struct.unpack('>H', new[0x18E:0x190]))
