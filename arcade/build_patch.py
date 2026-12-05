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
import gfx

# ---------------------------------------------------------------- settings
def opt(name, default):
    v = os.environ.get(name)
    if v is None: return default
    return type(default)(int(v, 0)) if isinstance(default, int) else v

RELEASE     = opt('RELEASE', 0)        # 1: release names (scripts/release.sh); 0: trial build
NAME        = opt('NAME', 'Tatsujin Ajax Rev.' if RELEASE else 'Tatsujin Ajax Rev. (trial)')   # .mra title (MiSTer menu)
FILE_STEM   = opt('FILE_STEM', 'tatsujin ajax rev' if RELEASE else 'tatsujin ajax rev trial')
MRA_FILE    = opt('MRA_FILE', 'Tatsujin Ajax Rev.mra' if RELEASE else NAME + '.mra')
RBF         = opt('RBF', 'ajaxrev')   # forked core's RBF name (512 KB Truxton program window). Not zerowing_*: MiSTer matches the rbf by name prefix and would load it for every stock Toaplan V1 game
# Controls under AJAX REV. rules (cabinet buttons 1/2/3 = MiSTer A/B/C):
#   button 1 = focus shot (auto fire, fixed slow speed), button 2 = bomb, button 3 = rapid shot
#   (auto fire, full speed). Original game: button 1 shot (a press fires; held, every 25 frames).
BANKING     = opt('BANKING', 0)        # 1: hit disc narrows to 12 / 10 px and the marker follows while banking (trials 5-30)
FOCUS       = opt('FOCUS', 1)          # buttons 1/3 = focus/rapid as above
FOCUS_SPEED = opt('FOCUS_SPEED', 13)   # fixed ship speed while focusing (original start speed)
SHOT_RATE   = opt('SHOT_RATE', 5)      # frames between auto shots, focus and rapid (MD rapid: 5)
# Ruleset values (in-place edits; the RULES option will make them runtime switches later)
CHIPS_PER_LEVEL = opt('CHIPS_PER_LEVEL', 3)   # P chips per power level; original 5
SHIP_SPEED  = opt('SHIP_SPEED', 3)     # 1-5 = the original's levels 13/17/22/29/38; the ship stays at it all game
                                       # and every S chip gives the 5000 bonus (MD SHIP SPEED option, default 3)
SPEEDS      = (0x0D, 0x11, 0x16, 0x1D, 0x26)
BOOSTER     = opt('BOOSTER', 1)        # the exhaust flame kills weak rammers behind the ship, damages tough ones
BOOST_WEAK  = opt('BOOST_WEAK', 128)   # base HP (power 1) up to which a big enemy dies in the flame
BOOST_EVERY = opt('BOOST_EVERY', 3)    # tougher ones: one hit every N frames
BOOST_FLICKER = opt('BOOST_FLICKER', 0)  # 1: box follows the drawn flame (long/short by frame); 0: always the long one (playtester)
BOOST_HALFW = opt('BOOST_HALFW', 0x180) # flame half width (X units, $80 = 1 px): 3 px = 6 px wide
BASE_PCT    = opt('BASE_PCT', 10)      # extra shot damage vs big enemies/bosses, % (every shot)
BONUS_PCT   = opt('BONUS_PCT', 35)     # extra damage in the weapon's bonus mode, % (was +25%):
                                       #   red and blue while focusing (A), green on rapid (C)
BLUE_BOSS_HP = opt('BLUE_BOSS_HP', 60) # bosses' HP against blue, % of the original (100 = off)
BOSS_TYPES  = (0x52, 0x4F, 0x56, 0x53, 0x57)   # stage 1-5 bosses (object +$20), same IDs as the MD
DROPS       = opt('DROPS', 1)          # MD item drops: 3 of 5 P-chip carriers drop a P chip, the other 2 a speed
CHIP_PATTERN = '10110'                 #   chip (= 5000); an own-colour weapon item becomes a P chip
BOMB_SCREEN = opt('BOMB_SCREEN', 1)    # bomb blast hits every enemy and bullet on screen (same damage)
BOMB_GUARD  = opt('BOMB_GUARD', 1)     # invincible from launch to the end of the bomb, bullets cancelled throughout
BOMB_FRAMES = opt('BOMB_FRAMES', 0x48) # bomb object lifetime; original $40 (64). +12.5% like the MD (48 -> 54)
HITBOX      = opt('HITBOX', 1)         # 14 px disc instead of the 22x23 px box (bullets and bodies)
HIT_RADIUS  = opt('HIT_RADIUS', 0x0380) # disc radius in position units (8.8; 1.0 = 2 screen px): 7 px
RANKHUD     = opt('RANKHUD', 1)        # AJAX REV.: round-stage and RANK nn top right
TRAIN       = opt('TRAIN', 1)          # TRAINING: start at any respawn point; no score entry / high score / ending
SCORES      = opt('SCORES', 1)         # separate AJAX REV. / ORIGINAL score tables; the AJAX REV. one restyled
PAUSE       = opt('PAUSE', 1)          # Start in play: pause menu (AJAX REV.) / plain pause (ORIGINAL)
MUSIC       = opt('MUSIC', 1)          # MUSIC page in the title menu: every track, ONE / ALL, through the game's queue
MENU_LEFT   = opt('MENU_LEFT', 1)      # main / pause menus: one left-aligned column, centred as a block (0: each line centred)
MENU        = opt('MENU', 1)           # title menu on the push-start screen: GAME START / OPTIONS
MARKER      = opt('MARKER', 1)         # hitbox marker (style A): weapon-coloured core in a dome
MARKER_SLOT = 240                      # FCU sprite slot, never used by the game (NOTES.md); higher slots are drawn in front, the ship is 229
MARKER_TILE = 0x3F00                   # 20 blank sprite tiles at the end of the sprite ROMs (5 frames x 2x2)
MARKER_PAL  = 63                       # sprite palette, never used by the game
# marker palette (art/marker.png slots, playtester's art 2026-12-01). Every slot follows the weapon
# so the marker matches the ship's own palette swap (red ship / green ship / blue ship):
#   1 core light, 2 core mid, 5 core speckle, 6 core centre, 7 core edge,
#   8 dark rim shade, 9 / 10 rim greys (the ship's greys), 3 rim light, 4 outline (same for all).
# Red = the art as drawn; green and blue: core from the shot colours, greys and speckle from the
# ship's green / blue palettes (proposal).
MK_WEAPON = {
    'red':   {1: (255, 206, 99), 2: (247, 107, 0), 5: (152, 32, 0), 6: (248, 244, 0), 7: (134, 43, 10),
              8: (48, 64, 48), 9: (112, 128, 112), 10: (72, 88, 72)},
    'green': {1: (189, 255, 107), 2: (24, 231, 49), 5: (8, 112, 8), 6: (232, 255, 160), 7: (8, 112, 8),
              8: (64, 64, 64), 9: (128, 128, 128), 10: (88, 88, 88)},
    'blue':  {1: (165, 255, 255), 2: (0, 181, 255), 5: (0, 48, 152), 6: (224, 255, 255), 7: (0, 48, 152),
              8: (64, 64, 64), 9: (128, 128, 128), 10: (88, 88, 88)},
}
MK_FIXED = {3: (255, 231, 231), 4: (0, 0, 0)}
# New code lives above the original 256 KB: the forked MiSTer core maps Truxton's program
# window as 512 KB ($000000-$07FFFF). Not covered by any of the game's checksums.
CODE_ORG    = opt('CODE_ORG', 0x40000)
CODE_END    = opt('CODE_END', 0x80000)
PROG_SIZE   = 0x80000

# new RAM: $82800-$83FFF is never written by the game (zero through two loops of play, and the
# reset stack at $84000 is not used once the task system runs). $81F00 was too close to the task
# stacks ($81F92 up). NOTES.md.
RAM_FOCUS = 0x83C00   # word: 1 while focus (button 1) is held this frame
RAM_FCNT  = 0x83C02   # word: frames until the next auto shot
RAM_DROPIDX = 0x83C04 # word: position in CHIP_PATTERN (P-chip carriers so far, mod 5)
RAM_BONUSACC = 0x83C06 # word: bonus damage accumulator (100 = one extra hit)
RAM_BOOSTCNT = 0x83C08 # word: booster frame counter (0 .. BOOST_EVERY-1)
RAM_MENU     = 0x83C10 # word: title menu page (0 closed, 1 main, 2 options)
RAM_CUR      = 0x83C12 # word: menu cursor
RAM_PREVIN   = 0x83C14 # word: last frame's menu inputs (edge detection)
RAM_RULES    = 0x83C16 # word: 0 = AJAX REV., 1 = ORIGINAL         (settings: 0 = default,
RAM_HIDE     = 0x83C18 # word: 0 = HITBOX SHOW, 1 = HIDE             kept until power-off)
RAM_SPEED    = 0x83C1A # word: SHIP SPEED - 3 (-2 .. +2)
RAM_PAUSED   = 0x83C1C # word: 1 while paused (the vblank IRQ skips collisions)
RAM_PPREV    = 0x83C1E # word: last frame's Start / pause-menu inputs
RAM_PCUR     = 0x83C20 # word: pause menu cursor
# $82800-$83BFF: never read or written after the boot RAM test (MAME map, two loops). NOT $82000-$827FF:
# the stage-scroll task reads a pointer table at $82000 (task 2, $2042), written during boot.
RAM_TBLMODE  = 0x83C22 # word: which table is in $819DE (0 AJAX REV., 1 ORIGINAL)
RAM_DECO     = 0x83C24 # word: 1 while the AJAX REV. table styling is on screen
RAM_BGSAVE   = 0x83C26 # word: backdrop colour (palette $30 entry 0) under the styling
RAM_TRAIN    = 0x83C28 # word: 1 in a training game
RAM_TRPOINT  = 0x83C2A # word: progress ($81D1C) to start from
RAM_TRWEAP   = 0x83C2C # word: weapon (0 red, 8 green, $10 blue)
RAM_TRPOW    = 0x83C2E # word: power 0-2 (level 1-3)
RAM_TRSPAWN  = 0x83C30 # word: 1 until the first spawn has taken the weapon / power
RAM_TRSTAGE  = 0x83C32 # word: menu: stage 0-4
RAM_TRPIDX   = 0x83C34 # word: menu: point index in the stage
RAM_TRHOLD   = 0x83C36 # word: A+B+C+Start held frames (restart)
RAM_BLOCKB   = 0x83C38 # word: after a restart, B is ignored until released
RAM_RKON     = 0x83C3A # word: 1 while the rank HUD text is on screen
RAM_MUTRK    = 0x83C3C # word: music player: selected / playing track index
RAM_MUALL    = 0x83C3E # word: music player: 0 ONE, 1 ALL
RAM_MUPLAY   = 0x83C40 # word: 1 while a track started from the player plays
RAM_MUCNT    = 0x83C42 # word: frames into the track (looping tracks wind back one loop at the ALL length)
RAM_TRSPEED  = 0x83C44 # word: training SPEED - 3 (-2 .. +2), from SHIP SPEED when the page opens
HOLD_FR      = 115     # training restart: A+B+C+Start held this long (2 s at 57.6 Hz)
TBL          = 0x819DE # the game's table: top score, 20 scores, 20 names, 20 areas ($94C)
TBL_LEN      = 0x16C   # bytes ($819DE-$81B49)
TBL_STORE    = 0x81D8C # the other rules' table ($81D8A-$81F8F: never touched, MAME map; stack ends $81F92)
SAVE_BGPAL   = 0x82800 # $800 bytes: background palettes while paused
SAVE_SPPAL   = 0x83000 # $800 bytes: sprite palettes
SAVE_TEXT    = 0x83800 # text rows under the pause menu: 8 rows x 30 longs = 960 bytes (to $83BC0)

# music player: (sound commands, official name, ALL length in seconds). Names and order as the 1989 album
# (Toaplan Game Music Scene One; arcade VGM pack): BRAVE MAN~FAR AWAY is one piece, queued $1C + $01 as the
# game does at the first spawn ($59A2), so Brave Man runs straight into Far Away
# (the driver starts $01 21.11 s after $1C). Looping tracks: 2 loops;
# one-shots: last note + 1.5 s. Measured from MAME WAVs (loop = exact repeat of the waveform, NOTES.md).
LOOP = {0x01: 50.030, 0x02: 61.879, 0x05: 42.130, 0x04: 53.321, 0x03: 57.929, 0x06: 36.864}
MU_TRACKS = [((0x1C, 0x01), 'BRAVE MAN', 21.11 + 2 * LOOP[0x01]), ((0x02,), 'SALLY', 2 * LOOP[0x02]),
             ((0x05,), 'HOPE', 2 * LOOP[0x05]), ((0x04,), 'FRIEND', 2 * LOOP[0x04]),
             ((0x03,), 'UNKNOWN', 2 * LOOP[0x03]), ((0x06,), 'CRISIS', 2 * LOOP[0x06]),
             ((0x1D,), 'RECOLLECTION', 2.38 + 1.5), ((0x1E,), 'DOWN FALL', 34.23 + 1.5),
             ((0x21,), 'AGAIN', 13.58 + 1.5)]
def mu_len(sec): return round(sec * 57.61)
MU_LOOPS = [mu_len(LOOP[t[0][-1]]) if t[0][-1] in LOOP else 0 for t in MU_TRACKS]   # 0: one-shot
MU_W = max(len(t[1]) for t in MU_TRACKS)

ORIG_CRC = {'b65_11.7k': 0x1A62379A, 'b65_10.7l': 0xAFF5195D,
            'b65_04.20c': 0x8C6FF461, 'b65_03.20b': 0x58B1350B, 'b65_02.20ab': 0x1DD55161, 'b65_01.20a': 0xE974937F}
GFX2_BASE = 0x180000   # sprite ROMs in the MiSTer romdata: 32-bit interleave 04,03,02,01 (Truxton .mra)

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
            if kind == 'w2':
                disp = self.labels[lab] - (self.org + at)
                self.b[at:at + 2] = struct.pack('>h', disp); continue
            if kind == 'l':
                self.b[at:at + 4] = struct.pack('>I', self.labels[lab]); continue
            if kind == 's':
                assert -128 <= disp <= 127 and disp != 0, (lab, disp)
                self.b[at + 1] = disp & 0xFF
            else:
                assert -32768 <= disp <= 32767, (lab, disp)
                self.b[at + 2:at + 4] = struct.pack('>h', disp)
        return bytes(self.b)

BRA, BSR, BEQ, BNE, BGT, BCC, BCS = 0x60, 0x61, 0x67, 0x66, 0x6E, 0x64, 0x65
BHI, BLS = 0x62, 0x63
BPL, BGE, BLE = 0x6A, 0x6C, 0x6F
def abs_l(a): return [(a >> 16) & 0xFFFF, a & 0xFFFF]
def rgb15(r, g, b): return (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)   # palette word xBBBBBGGGGGRRRRR

# ---------------------------------------------------------------- load
def load_chips(src, want):
    if os.path.isdir(src):
        chips = {n: open(os.path.join(src, n), 'rb').read() for n in want}
    else:
        z = zipfile.ZipFile(src)
        names = {os.path.basename(i): i for i in z.namelist()}
        chips = {n: z.read(names[n]) for n in want}
    for n, d in chips.items():
        assert zlib.crc32(d) == ORIG_CRC[n], '%s: not the original chip (CRC %08X)' % (n, zlib.crc32(d))
    return chips

def marker_tiles(c, use_png=True):
    """Hitbox marker, style A (mock-up approved 2026-12-01), drawn in hardware orientation:
    5 sprites of 2x2 tiles at MARKER_TILE (level, slight left, full left, slight right, full right;
    the built-in art uses the same frames for both directions). The screen's x axis
    is the hardware y axis, so banking narrows the dome along hardware y: 14 / 12 / 10 px.
    Colours (palette MARKER_PAL): 1 core hi, 2 core lo, 3 rim, 4 outline, 5 inner ring."""
    png = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'art', 'marker.png')
    if use_png and os.path.exists(png):
        import marker_png
        marker_png.png_to_tiles(png, c, MARKER_TILE)
        return
    import math
    for frame, hw in enumerate((7.0, 6.0, 5.0, 6.0, 5.0)):
        stage = frame
        for y in range(16):
            for x in range(16):
                dx, dy = x + 0.5 - 8, y + 0.5 - 8
                r = math.hypot(dx, dy * 7.0 / hw)
                v = 0
                if math.hypot(dx, dy) <= 1.2: v = 1          # core: never changes with banking
                elif math.hypot(dx, dy) <= 2.4: v = 2
                elif 6.0 <= r < 7.0: v = 3
                elif 7.0 <= r < 8.0: v = 4
                elif 3.6 <= r < 4.6 and int((math.atan2(dy, dx) + math.pi) / (2 * math.pi / 12)) % 2 == 0: v = 5
                t = MARKER_TILE + stage * 4 + (y // 8) * 2 + (x // 8)
                gfx.put_pixel(c, t, x % 8, y % 8, v)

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
    HOOKS.append((at, note, len(new)))

HOOKS = []

def jsr_nop(target, total):
    b = struct.pack('>HI', 0x4EB9, target)
    return b + b'\x4e\x71' * ((total - 6) // 2)

def build(rom):
    a = Asm(CODE_ORG)
    if FOCUS:
        # --- hook A ($5B34, player control): read the input word; button 1 = focus, button 3 = rapid
        a.L('focus_in')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'o_focus_in')                  # RULES: ORIGINAL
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
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'o_focus_speed')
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
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'orig_1af0')
        if BOMB_SCREEN:
            a.bcc_w(BSR, 'hb_bomb'); a.bcc_s(BNE, 'hb_bb_nb')         # a5 = a bomb: on screen = hit
            a.w(0x4E75)
            a.L('hb_bb_nb')
        a.w(0xBBFC, *abs_l(PDESC)); a.bcc_s(BEQ, 'hb_bb_p5')      # cmpa.l #PDESC,a5
        a.w(0xBDFC, *abs_l(PDESC)); a.bcc_s(BEQ, 'hb_bb_p6')      # cmpa.l #PDESC,a6
        a.bcc_w(BRA, 'orig_1af0')
        a.L('hb_bb_p5')
        if BOMB_GUARD: a.bcc_w(BSR, 'hb_safe'); a.bcc_w(BNE, 'hb_nohit')   # bomb out: bodies can't hurt
        a.bcc_w(BSR, 'orig_1af0'); a.bcc_s(BCC, 'hb_ret')
        a.w(0x48E7, 0x3880)                                          # movem.l d2-d4/a0,-(sp)
        a.w(0x204E)                                                  # movea.l a6,a0  (other object)
        a.bcc_s(BRA, 'hb_box_go')
        a.L('hb_bb_p6')
        if BOMB_GUARD: a.bcc_w(BSR, 'hb_safe'); a.bcc_w(BNE, 'hb_nohit')
        a.bcc_w(BSR, 'orig_1af0'); a.bcc_s(BCC, 'hb_ret')
        a.w(0x48E7, 0x3880)
        a.w(0x204D)                                                  # movea.l a5,a0
        a.L('hb_box_go')
        a.bcc_w(BSR, 'hb_disc_box')
        a.w(0x4CDF, 0x011C)                                          # movem.l (sp)+,d2-d4/a0 (keeps CCR)
        a.L('hb_ret')
        a.w(0x4E75)
        a.L('hb_point')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'orig_1b36')
        if BOMB_SCREEN:
            a.bcc_w(BSR, 'hb_bomb'); a.bcc_s(BNE, 'hb_pt_nb')
            a.w(0x4E75)
            a.L('hb_pt_nb')
        a.w(0xBBFC, *abs_l(PDESC)); a.bcc_w(BNE, 'orig_1b36')       # only the bullet path (a5 = player)
        if BOMB_GUARD: a.bcc_w(BSR, 'hb_safe'); a.bcc_w(BNE, 'hb_nohit')   # bomb out: bullets can't hurt
        a.bcc_w(BSR, 'orig_1b36'); a.bcc_s(BCC, 'hb_ret2')
        a.w(0x48E7, 0x3880)
        a.w(0x204E)                                                  # movea.l a6,a0  (the bullet)
        a.bcc_w(BSR, 'hb_disc_pt')
        a.w(0x4CDF, 0x011C)
        a.L('hb_ret2')
        a.w(0x4E75)
        if BOMB_GUARD:
            # Bomb invincibility (trial 24): the player's collision bit is no longer cleared for the bomb
            # (that also blocked item pickups for the whole bomb, and had to be restored at its end).
            # Instead the enemy-body and enemy-bullet tests report no hit while a bomb object is out
            # (descriptor +$18 of $80AE0 / $80BE0 is live from the launch to the end); pickups still work.
            a.L('hb_safe')                                           # Z clear = a bomb is out
            a.w(0x4A79, *abs_l(0x80AF8)); a.bcc_s(BNE, 'hb_safe_x')
            a.w(0x4A79, *abs_l(0x80BF8))
            a.L('hb_safe_x'); a.w(0x4E75)
            a.L('hb_nohit'); a.w(0x44FC, 0x0000, 0x4E75)             # move #0,ccr (C clear: no hit); rts
        if BOMB_SCREEN:
            # Z clear if a5 is not a bomb descriptor ($80AF8 / $80BF8, bomb objects +$18; the
            # callers only test an active blast). Z set if it is: then C = other object on screen.
            a.L('hb_bomb')
            a.w(0xBBFC, *abs_l(0x80AF8)); a.bcc_s(BEQ, 'hb_bomb_y')
            a.w(0xBBFC, *abs_l(0x80BF8)); a.bcc_s(BEQ, 'hb_bomb_y')
            a.w(0x4E75)                                              # Z clear: not a bomb
            a.L('hb_bomb_y')
            # the descriptor is live from the launch ($65FC); the blast starts 24 frames in
            # (bomb +$1A = descriptor +2): before that the bomb keeps its own small box
            a.w(0x0C6D, 0x0018, 0x0002); a.bcc_s(BCC, 'hb_bomb_bl')  # cmpi.w #$18,2(a5)
            a.w(0x023C, 0x00FB)                                      # andi #$FB,ccr: Z clear = original test
            a.w(0x4E75)
            a.L('hb_bomb_bl')
            a.w(0x48E7, 0x8000)                                      # movem.l d0,-(sp)
            a.w(0x302E, 0xFFEC)                                      # move.w -20(a6),d0  Y
            a.w(0x0C40, 0xA000); a.bcc_s(BCC, 'hb_bomb_off')         # above the top (or wrapped)?
            a.w(0x302E, 0xFFEE)                                      # move.w -18(a6),d0  X
            a.w(0x0C40, 0x7800); a.bcc_s(BCC, 'hb_bomb_off')
            a.w(0x4CDF, 0x0001)                                      # movem.l (sp)+,d0
            a.w(0x003C, 0x0005)                                      # ori #$05,ccr: Z and C set = hit
            a.w(0x4E75)
            a.L('hb_bomb_off')
            a.w(0x4CDF, 0x0001)
            a.w(0x44FC, 0x0004)                                      # move #$04,ccr: Z set, C clear = miss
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
        # banking (player +$2E: 0-7 level, 8-15 slight, 16-20 full): the disc becomes an oval
        # 14 / 12 / 10 px wide, i.e. dx is scaled by 7/6 or 7/5 before the test
        if BANKING:   # off since trial 31 (playtester); kept for a quick return
            a.w(0x3839, *abs_l(0x8184E))                             # move.w (player +$2E).l,d4
            a.w(0x0244, 0x0018); a.bcc_s(BEQ, 'hb_noscale')          # andi.w #$18,d4
            a.w(0x0C44, 0x0010); a.bcc_s(BCC, 'hb_full')
            a.w(0xC0FC, 299); a.bcc_s(BRA, 'hb_sh')                  # mulu #299,d0  (256*7/6)
            a.L('hb_full')
            a.w(0xC0FC, 358)                                         # mulu #358,d0  (256*7/5)
            a.L('hb_sh')
            a.w(0xE088)                                              # lsr.l #8,d0
            a.w(0x0C40, HIT_RADIUS); a.bcc_s(BCC, 'hb_miss')
            a.L('hb_noscale')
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
    if MARKER:
        # hook at $5CA0 (player routine: bsr.w $2262 draws the ship; then move.w 30(a6),d0)
        PALADDR = 0x146000 + MARKER_PAL * 32
        a.L('mk_draw')
        a.w(0x4EB9, *abs_l(0x2262))                                  # jsr $2262: the ship, as before
        if TRAIN:
            a.w(0x4A79, *abs_l(RAM_TRSPAWN)); a.bcc_s(BEQ, 'mk_nosp')    # training: first spawn takes weapon/power
            a.w(0x3D79, *abs_l(RAM_TRWEAP), 0x0020, 0x3D79, *abs_l(RAM_TRWEAP), 0x0022)
            a.w(0x0C79, 1, *abs_l(RAM_TRPOW)); a.bcc_s(BCS, 'mk_spx')
            a.w(0x3D7C, 0x0001, 0x0024)                              # level 2
            a.w(0x0C79, 2, *abs_l(RAM_TRPOW)); a.bcc_s(BCS, 'mk_spx')
            a.w(0x08EE, 0x0004, 0x001B)                              # level 3 (max bit, as $6B24)
            a.L('mk_spx')
            a.w(0x4279, *abs_l(RAM_TRSPAWN))
            a.L('mk_nosp')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'mk_orig')      # ORIGINAL: nothing else (no extra load)
        a.w(0x48E7, 0xC0C0)                                          # movem.l d0-d1/a0-a1,-(sp)
        a.w(0x41F9, *abs_l(0xC0004))                                 # lea ($C0004).l,a0
        a.w(0x317C, MARKER_SLOT * 4, 0xFFFE)                         # move.w #slot*4,-2(a0)
        a.L('mk_wait')
        a.w(0x0839, 0x0000, *abs_l(0xC0001)); a.bcc_s(BNE, 'mk_wait')  # btst #0,($C0001).l: FCU busy
        if BANKING:
            a.w(0x302E, 0x002E)                                      # move.w 46(a6),d0   bank counter
            a.w(0x0240, 0x0018)                                      # andi.w #$18,d0
            a.w(0xE248)                                              # lsr.w #1,d0        0/4/8
            a.bcc_s(BEQ, 'mk_level')
            a.w(0x082E, 0x0001, 0x001B)                              # btst #1,27(a6): banking right
            a.bcc_s(BEQ, 'mk_level')                                 #   (the ship uses the same bit, $5C76)
            a.w(0x0640, 0x0008)                                      # addi.w #8,d0       12/16: right frames
            a.L('mk_level')
        else:
            a.w(0x7000)                                              # moveq #0,d0: always the level marker
        a.w(0x0640, MARKER_TILE)                                     # addi.w #tile,d0
        # hidden unless the ship itself is shown: ship tiles are $00-$4F (5 bank poses); the
        # explosion and the invisible respawn frames (bit 15) are >= $50
        a.w(0x3216)                                                  # move.w (a6),d1
        a.w(0x0C41, 0x0050); a.bcc_s(BCS, 'mk_vis')                  # cmpi.w #$50,d1
        a.w(0x08C0, 0x000F)                                          # bset #15,d0: invisible
        a.L('mk_vis')
        a.w(0x4A79, *abs_l(RAM_HIDE)); a.bcc_s(BEQ, 'mk_show')       # OPTIONS: HITBOX HIDE
        a.w(0x08C0, 0x000F)
        a.L('mk_show')
        a.w(0x3080)                                                  # move.w d0,(a0)     tile
        a.w(0x30BC, 0x6000 | (2 << 6) | MARKER_PAL)                  # attr: priority 6, size LUT 2 (2x2), palette
        a.w(0x302E, 0x0004); a.w(0x0440, 0x0400); a.w(0x3080)        # hw x = +4 - 8 px
        a.w(0x302E, 0x0006); a.w(0x0440, 0x0400); a.w(0x3080)        # hw y = +6 - 8 px
        # palette: slots 1-15 from a 16-word block per weapon (+$22 = 0/8/$10 -> x4 = 0/32/64 bytes)
        a.w(0x43F9); a.fix.append(('l', len(a.b), 'mk_cols')); a.l(0)  # lea (mk_cols).l,a1
        a.w(0x322E, 0x0022)                                          # move.w 34(a6),d1
        a.w(0xE549)                                                  # lsl.w #2,d1
        a.w(0xD2C1)                                                  # adda.w d1,a1
        a.w(0x5489)                                                  # addq.l #2,a1  (skip slot 0)
        a.w(0x41F9, *abs_l(PALADDR + 2))                             # lea (pal+2).l,a0
        a.w(0x720E)                                                  # moveq #14,d1
        a.L('mk_pal')
        a.w(0x30D9)                                                  # move.w (a1)+,(a0)+
        a.w(0x51C9); a.fix.append(('w2', len(a.b), 'mk_pal')); a.w(0)
        if MENU:
            # OPTIONS: SHIP SPEED, forced every frame (S chips never change it under these rules)
            a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BNE, 'mk_nospd')  # ORIGINAL: S chips as before
            a.w(0x3239, *abs_l(RAM_SPEED))                           # move.w (speed).l,d1  -2..+2
            if TRAIN:
                a.w(0x4A79, *abs_l(RAM_TRAIN)); a.w(0x6706)               # training: its own SPEED
                a.w(0x3239, *abs_l(RAM_TRSPEED))
            a.w(0x5441, 0xD241)                                      # addq.w #2,d1; add.w d1,d1
            a.w(0x43F9); a.fix.append(('l', len(a.b), 'spdtab')); a.l(0)  # lea spdtab,a1
            a.w(0x3231, 0x1000)                                      # move.w 0(a1,d1.w),d1
            a.w(0x3D41, 0x0010, 0x3D41, 0x0034)                      # speed +$10 and level +$34
            a.L('mk_nospd')
        a.w(0x4CDF, 0x0303)                                          # movem.l (sp)+,d0-d1/a0-a1
        if BOOSTER:
            a.w(0x4EB9); a.fix.append(('l', len(a.b), 'booster')); a.l(0)  # jsr booster
        a.L('mk_orig')
        a.w(0x302E, 0x001E)                                          # move.w 30(a6),d0   (replaced)
        a.w(0x4E75)
        # death ($51CC: moveq #1,d1; bsr.w $2318 clears the two flame sprites): clear the marker too,
        # since the player routine stops drawing it while the ship explodes
        a.L('mk_death')
        a.w(0x7201); a.w(0x4EB9, *abs_l(0x2318))                     # moveq #1,d1; jsr $2318  (replaced)
        a.w(0x303C, MARKER_SLOT * 4); a.w(0x7200)                    # move.w #slot*4,d0; moveq #0,d1
        a.w(0x4EB9, *abs_l(0x2318))                                  # jsr $2318: one sprite off screen
        a.w(0x4E75)
        a.L('mk_cols')                                               # 16 words per weapon: slots 0-15
        for w in ('red', 'green', 'blue'):
            cols = dict(MK_FIXED); cols.update(MK_WEAPON[w])
            a.w(*(rgb15(*cols[k]) if k in cols else 0 for k in range(16)))
    # ---- RULES: ORIGINAL. Every hook runs the instructions it replaced (o_*), or the original copy.
    a.L('o_rts'); a.w(0x4E75)
    a.L('o_focus_in'); a.w(0x3010, 0x7218, 0x0800, 0x0004, 0x4E75)
    a.L('o_focus_speed'); a.w(0xD06E, 0x0034, 0x3D40, 0x0010, 0x4E75)
    a.L('o_bomb_tick'); a.w(0x322E, 0x001A, 0x526E, 0x001A, 0x4E75)
    a.L('o_bonus'); a.w(0x0055, 0x4400, 0x526E, 0x0012, 0x4E75)
    a.L('o_bosshp'); a.w(0x3D71, 0x0000, 0x001C, 0x4E75)
    if CHIPS_PER_LEVEL != 5:
        # chips per level at run time: $6AF8 lea/moveq #5,d1 ; $68C8 cmpi.w #4,($81D2C) ; $51E8 lea/cmpi.w #5,(a0)
        def n_to_d0(n_ajax, n_orig):       # d0 untouched callers: use flags only via the cmpi
            pass
        a.L('cp_6af8')
        a.w(0x41F9, *abs_l(0x81D2C), 0x7200 | CHIPS_PER_LEVEL)
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BEQ, 'cp_6af8x'); a.w(0x7205)
        a.L('cp_6af8x'); a.w(0x4E75)
        a.L('cp_68c8')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BNE, 'cp_68c8o')
        a.w(0x0C79, CHIPS_PER_LEVEL - 1, *abs_l(0x81D2C), 0x4E75)
        a.L('cp_68c8o'); a.w(0x0C79, 0x0004, *abs_l(0x81D2C), 0x4E75)
        a.L('cp_51e8')
        a.w(0x41F9, *abs_l(0x81D2C))
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BNE, 'cp_51e8o')
        a.w(0x0C50, CHIPS_PER_LEVEL, 0x4E75)
        a.L('cp_51e8o'); a.w(0x0C50, 0x0005, 0x4E75)
    if SHIP_SPEED:
        a.L('sc_6ade')                     # S chip: $6ADE move.w 52(a5),d0 / cmpi.w #$21,d0 / bcc bonus
        a.w(0x302D, 0x0034)
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BNE, 'sc_o')
        a.w(0x0C40, 0x0000, 0x4E75)        # always the bonus
        a.L('sc_o'); a.w(0x0C40, 0x0021, 0x4E75)
    if BOMB_GUARD:
        a.L('bg_launch')                   # launch: player collision off (ORIGINAL only; see hb_safe)
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BEQ, 'bl_x')
        a.w(0x08AD, 0x0007, 0x0018)        # bclr #7,24(a5) (replaced)
        a.L('bl_x'); a.w(0x4E75)
        a.L('bg_6714')                     # frame 24 of the bomb: collision back on (ORIGINAL only)
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BEQ, 'bg_x')
        a.w(0x08ED, 0x0007, 0x0018)
        a.L('bg_x'); a.w(0x4E75)
    if MENU:
        assert MARKER, 'SHIP SPEED and HITBOX run from the marker hook'
        a.L('spdtab'); a.w(*SPEEDS)
        # ---- title menu. The push-start screen ($EEE sets it up, then $F5A runs every frame)
        # reads Start at $F66: move.w ($81B7E).l,d0 / andi.w #$60,d0 / beq (nothing). The move is
        # replaced by jsr menu_tick, which returns d0 = the Start bits the original should see:
        # $20 when GAME START is chosen, $40 (2P start) passes through, otherwise 0.
        # Text: VRAM offset $3000 + col*$40 + (39 - row), long = attr $70pp << 16 | char ($2BB2).
        def enc(t): return bytes([0x2D if ch == ' ' else 0x26 if ch == '.' else 0x28 if ch == '-' else
                                 int(ch) if ch.isdigit() else ord(ch) - 55 for ch in t]) + b'\xff'
        def voff(col, row): return 0x3000 + col * 0x40 + (39 - row)
        strs = {}
        def S(name, t):
            strs[name] = enc(t)
        GREY_A, ORANGE_A = 0x7030, 0x702F
        MAIN = ['GAME START'] + ['TRAINING'] * TRAIN + ['MUSIC'] * MUSIC + ['OPTIONS']
        MUROWS = ['TRACK', 'MODE', 'PLAY', 'STOP', 'EXIT']; MU_ROW = 20
        MAIN_ROW, OPT_ROW = 21, 20
        OPTS = ['RULES', 'HITBOX', 'SHIP SPEED', 'EXIT']
        for i, t in enumerate(MAIN): S('m%d' % i, t)
        for i, t in enumerate(OPTS): S('o%d' % i, t)
        S('sub', 'AJAX REV.'); S('blank', ' ' * 30)
        for i, t in enumerate(['STAGE', 'POINT', 'WEAPON', 'POWER', 'SPEED', 'RULES', 'START']): S('tr%d' % i, t)
        S('boss', 'BOSS'); S('tdash', '-'); S('rs2', 'RESTART 2'); S('rs1', 'RESTART 1'); S('rsb', ' ' * 9)
        S('rank', 'RANK')
        for i, t in enumerate(MUROWS): S('mu%d' % i, t)
        S('v_one', 'ONE'); S('v_all', 'ALL')
        S('trn', ' TRAINING '); S('blank8', ' ' * 8)
        S('ajx', 'AJAX REV. '); S('tpl', 'TOP PLAYERS')
        S('p0', 'RESUME'); S('p1', 'RESTART' if TRAIN else 'TITLE'); S('p2', 'TITLE'); S('d2', '2'); S('d1', '1')
        S('v_ajax', 'AJAX REV.'); S('v_orig', 'ORIGINAL '); S('v_show', 'SHOW'); S('v_hide', 'HIDE')
        def lea_a0(name): a.w(0x41F9); a.fix.append(('l', len(a.b), 'str_' + name)); a.l(0)
        def pr(name, col, row, attr=None):                      # attr None: d5 already set
            lea_a0(name)
            a.w(0x383C, voff(col, row))                         # move.w #off,d4
            if attr is not None: a.w(0x3A3C, attr)              # move.w #attr,d5
            a.bcc_w(BSR, 'mn_pr')
        def sel_attr(i):                                        # d5 = orange if CUR == i else grey
            a.w(0x3A3C, GREY_A, 0x0C79, i, *abs_l(RAM_CUR)); a.w(0x6604, 0x3A3C, ORANGE_A)
        a.L('menu_tick')
        a.w(0x48E7, 0x7EC0)                                     # movem.l d1-d6/a0-a1,-(sp)
        a.w(0x3439, *abs_l(0x81B82), 0x0242, 0x007F)            # d2 = P1 (0 up 1 down 2 left 3 right 4 A 5 B 6 C)
        a.w(0x3039, *abs_l(0x81B7E), 0x0240, 0x0060)            # d0 = Start bits ($20 1P, $40 2P)
        a.w(0x3200, 0xE749, 0x8441)                             # d1 = d0 << 3; or.w d1,d2  ($100 1P start)
        a.w(0x3602)                                             # move.w d2,d3
        a.w(0x3239, *abs_l(RAM_PREVIN), 0x4641, 0xC641)         # d3 &= ~prev: just pressed
        a.w(0x33C2, *abs_l(RAM_PREVIN))
        a.w(0x4A79, *abs_l(RAM_MENU)); a.bcc_w(BNE, 'mt_open')
        a.w(0x0803, 0x0008); a.bcc_s(BEQ, 'mt_pass')            # 1P Start pressed: open the menu
        a.w(0x33FC, 1, *abs_l(RAM_MENU), 0x4279, *abs_l(RAM_CUR))
        a.bcc_w(BSR, 'mn_main'); a.w(0x7000); a.bcc_w(BRA, 'mt_x')
        a.L('mt_pass')
        a.w(0x0240, 0x0040); a.bcc_w(BRA, 'mt_x')               # 2P start: as before
        a.L('mt_open')
        a.w(0x7000)                                             # moveq #0,d0
        a.w(0x0C79, 2, *abs_l(RAM_MENU)); a.bcc_w(BEQ, 'mt_opt')
        if TRAIN:
            a.w(0x0C79, 3, *abs_l(RAM_MENU)); a.bcc_w(BEQ, 'mt_tr')
        if MUSIC:
            a.w(0x0C79, 4, *abs_l(RAM_MENU)); a.bcc_w(BEQ, 'mt_mu')
        # main page
        a.w(0x0803, 0x0005); a.bcc_s(BEQ, 'mm_nb')              # B: close, back to PLEASE PUSH
        a.w(0x4279, *abs_l(RAM_MENU)); a.bcc_w(BSR, 'mn_restore'); a.w(0x7000); a.bcc_w(BRA, 'mt_x')  # $2BB2 leaves $FF in d0
        a.L('mm_nb')
        a.w(0x0803, 0x0000); a.bcc_s(BEQ, 'mm_nu')
        a.w(0x5379, *abs_l(RAM_CUR)); a.bcc_s(BPL, 'mm_rd')
        a.w(0x33FC, len(MAIN) - 1, *abs_l(RAM_CUR)); a.bcc_s(BRA, 'mm_rd')
        a.L('mm_nu')
        a.w(0x0803, 0x0001); a.bcc_s(BEQ, 'mm_nd')
        a.w(0x5279, *abs_l(RAM_CUR), 0x0C79, len(MAIN), *abs_l(RAM_CUR)); a.bcc_s(BCS, 'mm_rd')
        a.w(0x4279, *abs_l(RAM_CUR))
        a.L('mm_rd')
        a.bcc_w(BSR, 'mn_main'); a.bcc_w(BRA, 'mt_x')
        a.L('mm_nd')
        a.w(0x0243, 0x0110); a.bcc_w(BEQ, 'mt_x')               # A or 1P Start: confirm
        a.w(0x0C79, MAIN.index('GAME START'), *abs_l(RAM_CUR)); a.bcc_s(BNE, 'mm_ng')
        a.w(0x303C, MARKER_SLOT * 4, 0x7200, 0x4EB9, *abs_l(0x2318))  # marker sprite off (ORIGINAL never draws it)
        a.w(0x4279, *abs_l(RAM_MENU), 0x7020); a.bcc_w(BRA, 'mt_x')   # the game starts as before
        a.L('mm_ng')
        if TRAIN:
            a.w(0x0C79, MAIN.index('TRAINING'), *abs_l(RAM_CUR)); a.bcc_w(BNE, 'mm_nt')
            a.w(0x33FC, 3, *abs_l(RAM_MENU), 0x4279, *abs_l(RAM_CUR))
            a.w(0x33F9, *abs_l(RAM_SPEED), *abs_l(RAM_TRSPEED))         # SPEED starts at the Options SHIP SPEED
            a.bcc_w(BSR, 'mn_tr'); a.bcc_w(BRA, 'mt_x')
            a.L('mm_nt')
        if MUSIC:
            a.w(0x0C79, MAIN.index('MUSIC'), *abs_l(RAM_CUR)); a.bcc_w(BNE, 'mm_nm')
            a.w(0x33FC, 4, *abs_l(RAM_MENU), 0x4279, *abs_l(RAM_CUR))
            a.bcc_w(BSR, 'mn_mu'); a.bcc_w(BRA, 'mt_x')
            a.L('mm_nm')
        a.w(0x33FC, 2, *abs_l(RAM_MENU), 0x4279, *abs_l(RAM_CUR))      # OPTIONS
        a.bcc_w(BSR, 'mn_opts'); a.bcc_w(BRA, 'mt_x')
        # options page
        a.L('mt_opt')
        a.w(0x0803, 0x0005); a.bcc_w(BNE, 'mo_back')            # B: back
        a.w(0x0803, 0x0000); a.bcc_s(BEQ, 'mo_nu')
        a.w(0x5379, *abs_l(RAM_CUR)); a.bcc_w(BPL, 'mo_rd')
        a.w(0x33FC, len(OPTS) - 1, *abs_l(RAM_CUR)); a.bcc_w(BRA, 'mo_rd')
        a.L('mo_nu')
        a.w(0x0803, 0x0001); a.bcc_s(BEQ, 'mo_nd')
        a.w(0x5279, *abs_l(RAM_CUR), 0x0C79, len(OPTS), *abs_l(RAM_CUR)); a.bcc_w(BCS, 'mo_rd')
        a.w(0x4279, *abs_l(RAM_CUR))
        a.L('mo_rd')
        a.bcc_w(BSR, 'mn_opts'); a.bcc_w(BRA, 'mt_x')
        a.L('mo_nd')
        a.w(0x7801)                                             # moveq #1,d4: +1
        a.w(0x0803, 0x0003); a.bcc_s(BNE, 'mo_chg')             # right
        a.w(0x0803, 0x0002); a.bcc_s(BEQ, 'mo_na')              # left: -1
        a.w(0x78FF); a.bcc_s(BRA, 'mo_chg')
        a.L('mo_na')
        a.w(0x0243, 0x0110); a.bcc_w(BEQ, 'mt_x')               # A / Start
        a.w(0x0C79, OPTS.index('EXIT'), *abs_l(RAM_CUR)); a.bcc_w(BEQ, 'mo_back')
        a.bcc_w(BRA, 'mt_x')                                    # trial 29: values change with Left/Right only
        a.L('mo_chg')                                           # change the value on the cursor row by d4
        a.w(0x3239, *abs_l(RAM_CUR))                            # move.w cur,d1
        a.w(0x0C41, OPTS.index('RULES')); a.bcc_s(BNE, 'mc_1')
        a.w(0x0A79, 1, *abs_l(RAM_RULES))
        if SCORES: a.bcc_w(BSR, 'tbl_swap'); a.w(0x7000)          # the other table (d0 = 0 again)
        a.bcc_w(BRA, 'mo_rd')
        a.L('mc_1')
        a.w(0x0C41, OPTS.index('HITBOX')); a.bcc_s(BNE, 'mc_2')
        a.w(0x0A79, 1, *abs_l(RAM_HIDE)); a.bcc_w(BRA, 'mo_rd')
        a.L('mc_2')
        a.w(0x0C41, OPTS.index('SHIP SPEED')); a.bcc_w(BNE, 'mo_rd2')
        a.w(0xD979, *abs_l(RAM_SPEED))                          # add.w d4,(speed).l
        a.w(0x0C79, 2, *abs_l(RAM_SPEED)); a.bcc_s(BLE, 'mc_lo')
        a.w(0x33FC, 0xFFFE, *abs_l(RAM_SPEED))                  # 6 -> 1
        a.L('mc_lo')
        a.w(0x0C79, 0xFFFE, *abs_l(RAM_SPEED)); a.bcc_w(BGE, 'mo_rd2')
        a.w(0x33FC, 2, *abs_l(RAM_SPEED))                       # 0 -> 5
        a.L('mo_rd2')
        a.bcc_w(BRA, 'mo_rd')
        a.L('mo_back')
        a.w(0x33FC, 1, *abs_l(RAM_MENU), 0x33FC, MAIN.index('OPTIONS'), *abs_l(RAM_CUR))
        a.bcc_w(BSR, 'mn_main')
        a.w(0x7000); a.bcc_w(BRA, 'mt_x')                       # trial 29: it fell into the Training page code
        if TRAIN:
            TROWS = ['STAGE', 'POINT', 'WEAPON', 'POWER', 'SPEED', 'RULES', 'START']
            TR_ROW = 19
            a.L('mt_tr')
            a.w(0x0803, 0x0005); a.bcc_w(BNE, 'tr_back')            # B: back
            a.w(0x0803, 0x0008); a.bcc_w(BNE, 'tr_go')              # Start: go, from any row (trial 30: A only on START)
            a.w(0x0803, 0x0000); a.bcc_w(BEQ, 'tr_nu')
            a.L('tr_up')
            a.w(0x5379, *abs_l(RAM_CUR)); a.bcc_s(BPL, 'tr_u1')
            a.w(0x33FC, len(TROWS) - 1, *abs_l(RAM_CUR))
            a.L('tr_u1')
            a.bcc_w(BSR, 'tr_skip'); a.bcc_w(BNE, 'tr_up'); a.bcc_w(BRA, 'tr_rd')
            a.L('tr_nu')
            a.w(0x0803, 0x0001); a.bcc_w(BEQ, 'tr_nd')
            a.L('tr_dn')
            a.w(0x5279, *abs_l(RAM_CUR), 0x0C79, len(TROWS), *abs_l(RAM_CUR)); a.bcc_s(BCS, 'tr_d1')
            a.w(0x4279, *abs_l(RAM_CUR))
            a.L('tr_d1')
            a.bcc_w(BSR, 'tr_skip'); a.bcc_w(BNE, 'tr_dn'); a.bcc_w(BRA, 'tr_rd')
            a.L('tr_skip')                                          # Z clear: cursor on SPEED under ORIGINAL rules
            a.w(0x0C79, TROWS.index('SPEED'), *abs_l(RAM_CUR)); a.bcc_s(BEQ, 'tsk_s')
            a.w(0x003C, 0x0004, 0x4E75)                             # ori #4,ccr (Z set: stay); rts
            a.L('tsk_s')
            a.w(0x4A79, *abs_l(RAM_RULES), 0x4E75)                  # Z clear under ORIGINAL: skip
            a.L('tr_nd')
            a.w(0x7801)
            a.w(0x0803, 0x0003); a.bcc_w(BNE, 'tr_chg')
            a.w(0x0803, 0x0002); a.bcc_w(BEQ, 'tr_na')
            a.w(0x78FF); a.bcc_w(BRA, 'tr_chg')
            a.L('tr_na')
            a.w(0x0803, 0x0004); a.bcc_w(BEQ, 'mt_x')               # A: only on the START row
            a.w(0x0C79, TROWS.index('START'), *abs_l(RAM_CUR)); a.bcc_w(BEQ, 'tr_go')
            a.bcc_w(BRA, 'mt_x')
            a.L('tr_chg')                                           # d4 = +1 / -1 on the cursor row
            a.w(0x3239, *abs_l(RAM_CUR))
            a.w(0x0C41, TROWS.index('STAGE')); a.bcc_w(BNE, 'tc_1')
            a.w(0xD979, *abs_l(RAM_TRSTAGE), 0x4279, *abs_l(RAM_TRPIDX))
            a.w(0x0C79, 4, *abs_l(RAM_TRSTAGE)); a.bcc_w(BLE, 'tc_s0')
            a.w(0x4279, *abs_l(RAM_TRSTAGE))
            a.L('tc_s0')
            a.w(0x4A79, *abs_l(RAM_TRSTAGE)); a.bcc_w(BGE, 'tr_rd')
            a.w(0x33FC, 4, *abs_l(RAM_TRSTAGE)); a.bcc_w(BRA, 'tr_rd')
            a.L('tc_1')
            a.w(0x0C41, TROWS.index('POINT')); a.bcc_w(BNE, 'tc_2')
            a.w(0x41F9); a.fix.append(('l', len(a.b), 'tr_cnt')); a.l(0)
            a.w(0x3039, *abs_l(RAM_TRSTAGE), 0xD040, 0x3430, 0x0000)    # d2 = points in the stage
            a.w(0xD979, *abs_l(RAM_TRPIDX))
            a.w(0xB479, *abs_l(RAM_TRPIDX)); a.bcc_w(BGT, 'tc_p0')       # cmp.w idx,d2: idx < count
            a.w(0x4279, *abs_l(RAM_TRPIDX))
            a.L('tc_p0')
            a.w(0x4A79, *abs_l(RAM_TRPIDX)); a.bcc_w(BGE, 'tr_rd')
            a.w(0x5342, 0x33C2, *abs_l(RAM_TRPIDX)); a.bcc_w(BRA, 'tr_rd')
            a.L('tc_2')
            a.w(0x0C41, TROWS.index('WEAPON')); a.bcc_w(BNE, 'tc_3')
            a.w(0x3404, 0xE74A, 0xD579, *abs_l(RAM_TRWEAP))              # += d4*8
            a.w(0x0C79, 0x0010, *abs_l(RAM_TRWEAP)); a.bcc_w(BLE, 'tc_w0')
            a.w(0x4279, *abs_l(RAM_TRWEAP))
            a.L('tc_w0')
            a.w(0x4A79, *abs_l(RAM_TRWEAP)); a.bcc_w(BGE, 'tr_rd')
            a.w(0x33FC, 0x0010, *abs_l(RAM_TRWEAP)); a.bcc_w(BRA, 'tr_rd')
            a.L('tc_3')
            a.w(0x0C41, TROWS.index('POWER')); a.bcc_w(BNE, 'tc_4')
            a.w(0xD979, *abs_l(RAM_TRPOW))
            a.w(0x0C79, 2, *abs_l(RAM_TRPOW)); a.bcc_w(BLE, 'tc_q0')
            a.w(0x4279, *abs_l(RAM_TRPOW))
            a.L('tc_q0')
            a.w(0x4A79, *abs_l(RAM_TRPOW)); a.bcc_w(BGE, 'tr_rd')
            a.w(0x33FC, 2, *abs_l(RAM_TRPOW)); a.bcc_w(BRA, 'tr_rd')
            a.L('tc_4')
            a.w(0x0C41, TROWS.index('SPEED')); a.bcc_w(BNE, 'tc_5')
            a.w(0xD979, *abs_l(RAM_TRSPEED))
            a.w(0x0C79, 2, *abs_l(RAM_TRSPEED)); a.bcc_s(BLE, 'tc_v0')
            a.w(0x33FC, 0xFFFE, *abs_l(RAM_TRSPEED))
            a.L('tc_v0')
            a.w(0x0C79, 0xFFFE, *abs_l(RAM_TRSPEED)); a.bcc_w(BGE, 'tr_rd')
            a.w(0x33FC, 2, *abs_l(RAM_TRSPEED)); a.bcc_w(BRA, 'tr_rd')
            a.L('tc_5')
            a.w(0x0C41, TROWS.index('RULES')); a.bcc_w(BNE, 'mt_x')       # START row: left/right nothing
            a.w(0x0A79, 1, *abs_l(RAM_RULES))
            if SCORES: a.bcc_w(BSR, 'tbl_swap')
            a.w(0x7000)
            a.L('tr_rd')
            a.bcc_w(BSR, 'mn_tr'); a.w(0x7000); a.bcc_w(BRA, 'mt_x')
            a.L('tr_back')
            a.w(0x33FC, 1, *abs_l(RAM_MENU), 0x33FC, MAIN.index('TRAINING'), *abs_l(RAM_CUR))
            a.bcc_w(BSR, 'mn_main'); a.w(0x7000); a.bcc_w(BRA, 'mt_x')
            a.L('tr_go')                                            # a training game, with the credit
            a.bcc_w(BSR, 'tr_pt')
            a.w(0x33FC, 1, *abs_l(RAM_TRAIN), 0x4279, *abs_l(RAM_BLOCKB))
            a.w(0x303C, MARKER_SLOT * 4, 0x7200, 0x4EB9, *abs_l(0x2318))
            a.w(0x4279, *abs_l(RAM_MENU), 0x7020); a.bcc_w(BRA, 'mt_x')
        if MUSIC:
            # music player page. The push-start screen is "attract" for $2ED0 (state bit 7), which drops
            # music there when the attract-sound DIP is off, so commands go into the queue directly:
            # $2F28 puts $FE (all sound off) at the head and clears the rest, the track goes behind it.
            NMU = len(MU_TRACKS)
            a.L('mt_mu')
            a.w(0x4A79, *abs_l(RAM_MUPLAY)); a.bcc_s(BEQ, 'mu_in')          # ALL: next track at the length
            a.w(0x4A79, *abs_l(RAM_MUALL)); a.bcc_s(BEQ, 'mu_in')
            a.w(0x3239, *abs_l(RAM_MUTRK), 0xD241)                  # (MUCNT counts in the vblank IRQ)
            a.w(0x41F9); a.fix.append(('l', len(a.b), 'mu_lens')); a.l(0)
            a.w(0x3230, 0x1000, 0xB279, *abs_l(RAM_MUCNT)); a.bcc_s(BHI, 'mu_in')   # length > count: not yet
            a.w(0x5279, *abs_l(RAM_MUTRK), 0x0C79, NMU, *abs_l(RAM_MUTRK)); a.bcc_s(BCS, 'mu_nw')
            a.w(0x4279, *abs_l(RAM_MUTRK))
            a.L('mu_nw')
            a.bcc_w(BSR, 'mu_play'); a.bcc_w(BRA, 'mu_rd')
            a.L('mu_in')
            a.w(0x0803, 0x0005); a.bcc_w(BNE, 'mu_back')            # B: back (stops the music)
            a.w(0x0803, 0x0000); a.bcc_s(BEQ, 'mu_nu')
            a.w(0x5379, *abs_l(RAM_CUR)); a.bcc_w(BPL, 'mu_rd')
            a.w(0x33FC, len(MUROWS) - 1, *abs_l(RAM_CUR)); a.bcc_w(BRA, 'mu_rd')
            a.L('mu_nu')
            a.w(0x0803, 0x0001); a.bcc_s(BEQ, 'mu_nd')
            a.w(0x5279, *abs_l(RAM_CUR), 0x0C79, len(MUROWS), *abs_l(RAM_CUR)); a.bcc_w(BCS, 'mu_rd')
            a.w(0x4279, *abs_l(RAM_CUR)); a.bcc_w(BRA, 'mu_rd')
            a.L('mu_nd')
            a.w(0x7801)
            a.w(0x0803, 0x0003); a.bcc_s(BNE, 'mu_chg')             # right
            a.w(0x0803, 0x0002); a.bcc_s(BEQ, 'mu_na')              # left
            a.w(0x78FF); a.bcc_s(BRA, 'mu_chg')
            a.L('mu_na')
            a.w(0x0243, 0x0110); a.bcc_w(BEQ, 'mt_x')               # A / Start
            a.w(0x0C79, MUROWS.index('STOP'), *abs_l(RAM_CUR)); a.bcc_s(BNE, 'mu_ns')
            a.bcc_w(BSR, 'mu_stop'); a.bcc_w(BRA, 'mu_rd')
            a.L('mu_ns')
            a.w(0x0C79, MUROWS.index('EXIT'), *abs_l(RAM_CUR)); a.bcc_w(BEQ, 'mu_back')
            a.w(0x0C79, MUROWS.index('MODE'), *abs_l(RAM_CUR)); a.bcc_w(BEQ, 'mt_x')   # MODE: Left/Right only
            a.bcc_w(BSR, 'mu_play'); a.bcc_w(BRA, 'mu_rd')          # TRACK / PLAY: play
            a.L('mu_chg')
            a.w(0x0C79, MUROWS.index('TRACK'), *abs_l(RAM_CUR)); a.bcc_s(BNE, 'mu_c1')
            a.w(0xD979, *abs_l(RAM_MUTRK))
            a.w(0x0C79, NMU - 1, *abs_l(RAM_MUTRK)); a.bcc_s(BLE, 'mu_c0')
            a.w(0x4279, *abs_l(RAM_MUTRK))
            a.L('mu_c0')
            a.w(0x4A79, *abs_l(RAM_MUTRK)); a.bcc_s(BGE, 'mu_rd')
            a.w(0x33FC, NMU - 1, *abs_l(RAM_MUTRK)); a.bcc_s(BRA, 'mu_rd')
            a.L('mu_c1')
            a.w(0x0C79, MUROWS.index('MODE'), *abs_l(RAM_CUR)); a.bcc_w(BNE, 'mt_x')
            a.w(0x0A79, 1, *abs_l(RAM_MUALL))
            a.L('mu_rd')
            a.bcc_w(BSR, 'mn_mu'); a.w(0x7000); a.bcc_w(BRA, 'mt_x')
            a.L('mu_back')
            a.bcc_w(BSR, 'mu_stop')
            a.w(0x33FC, 1, *abs_l(RAM_MENU), 0x33FC, MAIN.index('MUSIC'), *abs_l(RAM_CUR))
            a.bcc_w(BSR, 'mn_main'); a.w(0x7000); a.bcc_w(BRA, 'mt_x')
            a.L('mu_play')                                          # play track MUTRK (d0/d1/a0 used)
            a.w(0x40E7, 0x007C, 0x0700)                             # move sr,-(sp); ori #$700,sr
            a.bcc_w(BSR, 'mu_fe')                                   # queue = $FE, rest cleared
            a.w(0x3239, *abs_l(RAM_MUTRK), 0x7000)
            a.w(0x41F9); a.fix.append(('l', len(a.b), 'mu_ids')); a.l(0)
            a.w(0x1030, 0x1000, 0x33C0, *abs_l(0x81B98))            # move.b 0(a0,d1.w),d0; move.w d0,($81B98)
            a.w(0x1030, 0x1000 + NMU, 0x33C0, *abs_l(0x81B9A))     # second command (0 = none: the queue's end)
            a.w(0x46DF)                                             # move (sp)+,sr
            a.w(0x33FC, 1, *abs_l(RAM_MUPLAY), 0x4279, *abs_l(RAM_MUCNT), 0x4E75)
            a.L('mu_stop')
            a.w(0x40E7, 0x007C, 0x0700); a.bcc_w(BSR, 'mu_fe'); a.w(0x46DF)
            a.w(0x4279, *abs_l(RAM_MUPLAY), 0x4E75)
            a.L('mu_fe'); a.b += bytes(rom[0x2F28:0x2F40])         # the game's "all sound off" ($2F28), d0/a0
            # With a credit in, the push-start screen still cycles title / demo / scores behind the menu.
            # While the MUSIC page is open that cycle must not touch the sound: $2ED0 drops every attract
            # command, and the game's own calls of $2F28 (screen changes, $E4C / $1058) do nothing.
            a.L('mu_gate')                                          # at $2ED2: Z=1 queue as in play,
            a.w(0x0839, 0x0007, *abs_l(0x81CFD)); a.bcc_s(BEQ, 'mg_r')   # Z=0 attract checks as before
            a.w(0x0C79, 4, *abs_l(RAM_MENU)); a.bcc_s(BNE, 'mg_r')
            a.w(0x588F)                                             # addq.l #4,sp: return from $2ED0 itself
            a.L('mg_r')
            a.w(0x4E75)
            a.L('mu_off')                                           # at $2F28
            a.w(0x0C79, 4, *abs_l(RAM_MENU)); a.bcc_s(BEQ, 'mo_r')
            a.w(0x33FC, 0x00FE, *abs_l(0x81B96), 0x4EF9, *abs_l(0x2F30))
            a.L('mo_r')
            a.w(0x4E75)
        a.L('mt_x')
        a.w(0x4CDF, 0x037E)                                     # movem.l (sp)+,d1-d6/a0-a1
        a.w(0x4E75)
        # Trial 25: once Start opens the menu, the attract cycle stops. With a credit in, every attract
        # screen (title, demo, score table) calls the Start check $F5A each frame and the cycle went on
        # behind the menu: demo screens wiped the menu text (it stayed open but invisible) and cut into
        # the TAITO logo. Now the first open kills the demo and draws the push-start title (as $ED0-$F08),
        # and menu_frz stays in its own frame loop until a game starts (menu_tick returns d0 non-zero).
        # Closing the menu leaves the PLEASE PUSH title up; Start opens it again.
        a.L('menu_frz')
        a.bcc_w(BSR, 'menu_tick')
        a.w(0x4A79, *abs_l(RAM_MENU)); a.bcc_s(BNE, 'mf_open')
        a.w(0x4E75)
        a.L('mf_open')
        a.w(0x48E7, 0x7FFE)                                     # movem.l d1-d7/a0-a6,-(sp)
        a.w(0x4EB9, *abs_l(0xC6A))                              # demo off: tasks 1-$21, objects, sprites
        a.w(0x4EB9, *abs_l(0x2F28))                             # any attract sound off
        for t in (0xD9E, 0x2BF4, 0x29F2, 0x2C26):               # the push-start title ($ED0-$EDC)
            a.w(0x4EB9, *abs_l(t))
        a.w(0x203C, 0x5032, 0x002E, 0x323C, 0x1000, 0x743F, 0x3602, 0x4EB9, *abs_l(0x2974))   # text layer blank ($EEE)
        for t in (0x2C26, 0x2C58, 0x3050):                      # logo (+ AJAX REV.), $3050 as $F08
            a.w(0x4EB9, *abs_l(t))
        a.w(0x4EB9, *abs_l(0x2B92))                             # as $F42
        a.bcc_w(BSR, 'mn_main')                                 # the menu page (main: Start just opened it)
        a.L('mf_loop')
        a.w(0x7001, 0x4EB9, *abs_l(0x26C2))                     # wait a frame
        a.bcc_w(BSR, 'menu_tick')
        a.w(0x4A40); a.bcc_s(BEQ, 'mf_loop')                    # tst.w d0: no game start yet
        a.w(0x4CDF, 0x7FFE)
        a.w(0x4E75)                                             # d0 = start bits, back into $F6C
        # -- draw helpers (d4 offset, d5 attr, a0 string; d6 scratch)
        # every title logo ($2C58: text-layer tiles, rows 3-14; called by the attract title $E10, the
        # push-start screen $F04, and $47B8/$4926) gets "AJAX REV." under its right edge, after the logo
        a.L('logo_wrap')
        a.bcc_w(BSR, 'orig_2c58')
        a.w(0x2F06)                                             # move.l d6,-(sp)
        pr('sub', 18, 14, GREY_A)
        a.w(0x2C1F, 0x4E75)                                     # move.l (sp)+,d6; rts
        a.L('orig_2c58'); a.b += bytes(rom[0x2C58:0x2CB0])      # the original routine, branches all internal
        # $F46-$F59 reprints ONLY ONE PLAYER / ONE OR TWO PLAYER every frame: skipped while the menu
        # is open ($F42 and $F5A are branch targets from elsewhere; $F46-$F59 is not)
        a.L('mn_who')
        a.w(0x4A79, *abs_l(RAM_MENU)); a.bcc_s(BNE, 'mw_x')
        a.w(0x7013, 0x0C79, 0x0002, *abs_l(0x81B80)); a.bcc_s(BCS, 'mw_1')
        a.w(0x7014)
        a.L('mw_1')
        a.w(0x4EB9, *abs_l(0x2BB2))
        a.L('mw_x')
        a.w(0x4BF9, *abs_l(0x81B80), 0x4E75)                    # lea ($81B80).l,a5 (as $F48)
        a.L('mn_pr')
        a.w(0x3C05, 0x4846)                                     # move.w d5,d6; swap d6
        a.L('mn_prl')
        a.w(0x4246, 0x1C18, 0x0C06, 0x00FF); a.bcc_s(BEQ, 'mn_prx')
        a.w(0x33C4, *abs_l(0x100002), 0x23C6, *abs_l(0x100004), 0x0644, 0x0040)
        a.bcc_s(BRA, 'mn_prl')
        a.L('mn_prx')
        a.w(0x4E75)
        a.L('mn_clear')                                         # rows 19-31: the push / extend text
        for row in range(19, 32): pr('blank', 0, row, GREY_A)
        a.w(0x4E75)
        a.L('mn_main')
        a.bcc_w(BSR, 'mn_clear')
        for i, t in enumerate(MAIN):
            sel_attr(i); pr('m%d' % i, (30 - max(map(len, MAIN))) // 2 if MENU_LEFT else (30 - len(t)) // 2, MAIN_ROW + 2 * i)
        a.w(0x4E75)
        a.L('mn_opts')
        a.bcc_w(BSR, 'mn_clear')
        for i, t in enumerate(OPTS):
            row = OPT_ROW + 2 * i
            sel_attr(i); pr('o%d' % i, 5, row)
            if t == 'RULES':
                a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BNE, 'mv_ro')
                pr('v_ajax', 17, row); a.bcc_s(BRA, 'mv_rx')
                a.L('mv_ro'); pr('v_orig', 17, row)
                a.L('mv_rx')
            if t == 'HITBOX':
                a.w(0x4A79, *abs_l(RAM_HIDE)); a.bcc_s(BNE, 'mv_hh')
                pr('v_show', 17, row); a.bcc_s(BRA, 'mv_hx')
                a.L('mv_hh'); pr('v_hide', 17, row)
                a.L('mv_hx')
            if t == 'SHIP SPEED':
                a.w(0x41F9); a.fix.append(('l', len(a.b), 'str_digits')); a.l(0)
                a.w(0x3C39, *abs_l(RAM_SPEED), 0x5446, 0xDC46, 0xD0C6)  # a0 += (speed+2)*2
                a.w(0x383C, voff(17, row)); a.bcc_w(BSR, 'mn_pr')
        a.w(0x4E75)
        if TRAIN:
            a.L('mn_tr')
            a.bcc_w(BSR, 'mn_clear')
            for i, t in enumerate(TROWS):
                row = TR_ROW + 2 * i
                sel_attr(i); pr('tr%d' % i, 5, row)
                def tbl_val(table, ram, shift, stride):           # a0 = table + (ram >> shift) * stride
                    a.w(0x41F9); a.fix.append(('l', len(a.b), table)); a.l(0)
                    a.w(0x3C39, *abs_l(ram))
                    if shift: assert shift == 3; a.w(0xE64E)             # lsr.w #3,d6
                    a.w(0xCCFC, stride, 0xD0C6)                       # mulu #stride,d6; adda.w d6,a0
                if t == 'STAGE':
                    tbl_val('str_digits', RAM_TRSTAGE, 0, 2)
                    a.w(0x383C, voff(17, row)); a.bcc_w(BSR, 'mn_pr')
                if t == 'POINT':
                    # BOSS when idx == count-1, else the number
                    a.w(0x41F9); a.fix.append(('l', len(a.b), 'tr_cnt')); a.l(0)
                    a.w(0x3C39, *abs_l(RAM_TRSTAGE), 0xDC46, 0x3C30, 0x6000, 0x5346)   # d6 = count-1
                    a.w(0xBC79, *abs_l(RAM_TRPIDX)); a.bcc_w(BNE, 'mtp_n')
                    pr('boss', 17, row); a.bcc_w(BRA, 'mtp_x')
                    a.L('mtp_n')
                    tbl_val('str_pnum', RAM_TRPIDX, 0, 5)
                    a.w(0x383C, voff(17, row)); a.bcc_w(BSR, 'mn_pr')
                    a.L('mtp_x')
                if t == 'WEAPON':
                    tbl_val('str_weap', RAM_TRWEAP, 3, 6)
                    a.w(0x383C, voff(17, row)); a.bcc_w(BSR, 'mn_pr')
                if t == 'POWER':
                    tbl_val('str_digits', RAM_TRPOW, 0, 2)
                    a.w(0x383C, voff(17, row)); a.bcc_w(BSR, 'mn_pr')
                if t == 'SPEED':
                    a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'mts_o')    # ORIGINAL: the original's speed
                    a.w(0x41F9); a.fix.append(('l', len(a.b), 'str_digits')); a.l(0)
                    a.w(0x3C39, *abs_l(RAM_TRSPEED), 0x5446, 0xDC46, 0xD0C6)  # a0 += (speed+2)*2
                    a.w(0x383C, voff(17, row)); a.bcc_w(BSR, 'mn_pr'); a.bcc_w(BRA, 'mts_x')
                    a.L('mts_o'); pr('tdash', 17, row)
                    a.L('mts_x')
                if t == 'RULES':
                    a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'mtr_o')
                    pr('v_ajax', 17, row); a.bcc_w(BRA, 'mtr_x')
                    a.L('mtr_o'); pr('v_orig', 17, row)
                    a.L('mtr_x')
            a.w(0x4E75)
        if MUSIC:
            a.L('mn_mu')
            a.bcc_w(BSR, 'mn_clear')
            for i, t in enumerate(MUROWS):
                row = MU_ROW + 2 * i
                sel_attr(i); pr('mu%d' % i, 5, row)
                if t == 'TRACK':
                    a.w(0x41F9); a.fix.append(('l', len(a.b), 'str_mtrk')); a.l(0)
                    a.w(0x3C39, *abs_l(RAM_MUTRK), 0xCCFC, MU_W + 1, 0xD0C6)   # a0 += track * (width + 1)
                    a.w(0x383C, voff(17, row)); a.bcc_w(BSR, 'mn_pr')
                if t == 'MODE':
                    a.w(0x4A79, *abs_l(RAM_MUALL)); a.bcc_s(BNE, 'mv_ma')
                    pr('v_one', 17, row); a.bcc_s(BRA, 'mv_mx')
                    a.L('mv_ma'); pr('v_all', 17, row)
                    a.L('mv_mx')
            a.w(0x4E75)
        a.L('mn_restore')                                       # the original push-start text ($F0C-$F56)
        a.bcc_w(BSR, 'mn_clear')
        a.w(0x3039, *abs_l(0x81B7A), 0x0240, 0x000C, 0x0C40, 0x000C); a.bcc_s(BEQ, 'mr_ne')
        a.w(0xE258, 0xD07C, 0x0016, 0x3F00, 0x4EB9, *abs_l(0x2BB2))
        a.w(0x301F, 0x5240, 0x4EB9, *abs_l(0x2BB2), 0x7015, 0x4EB9, *abs_l(0x2BB2))
        a.L('mr_ne')
        a.w(0x7011, 0x4EB9, *abs_l(0x2BB2), 0x7012, 0x4EB9, *abs_l(0x2BB2))
        a.w(0x7013, 0x0C79, 0x0002, *abs_l(0x81B80)); a.bcc_s(BCS, 'mr_1')
        a.w(0x7014)
        a.L('mr_1')
        a.w(0x4EB9, *abs_l(0x2BB2), 0x4E75)
        if PAUSE:
            assert MENU, 'the pause menu uses the title-menu print helpers'
            # ---- pause. $21E-$231 of the scheduler loop was the DIP pause (DSWB bit 6, not on the title):
            # jsr pause_hook keeps it, and adds Start (edge) in normal play ($81CFD = 4).
            # The vblank IRQ runs collisions ($17C bsr $2F40 / bsr $1800): irq_col skips $1800 while paused,
            # so nothing collides (a bomb would keep hitting otherwise).
            P_ROWS = (13, 21)                                       # text rows saved/restored (13-20)
            assert SAVE_TEXT + (P_ROWS[1] - P_ROWS[0]) * 30 * 4 <= RAM_FOCUS, 'pause text save overruns our RAM'
            P_ITEMS = ['RESUME', 'RESTART', 'TITLE'] if TRAIN else ['RESUME', 'TITLE']
            P_ROW0 = 15
            a.L('irq_col')
            a.w(0x4EB9, *abs_l(0x2F40))
            if MUSIC:   # music player ALL: frames since the track started. Counted here, not in menu_tick: the
                        # title/demo cycle behind the menu skips its Start check ($F5A) for ~60 frames per screen change
                # Trial 29: counts whenever a track plays. In ONE mode, a looping track winds back one loop
                # when it reaches its ALL length (a one-shot stops at it), so switching to ALL moves on
                # at the end of the current pass, never restarting it.
                a.w(0x0C79, 4, *abs_l(RAM_MENU)); a.bcc_s(BNE, 'ic_m')
                a.w(0x4A79, *abs_l(RAM_MUPLAY)); a.bcc_s(BEQ, 'ic_m')
                a.w(0x5279, *abs_l(RAM_MUCNT))
                a.w(0x4A79, *abs_l(RAM_MUALL)); a.bcc_s(BNE, 'ic_m')
                a.w(0x48E7, 0x4080)                                  # movem.l d1/a0,-(sp)
                a.w(0x3239, *abs_l(RAM_MUTRK), 0xD241)
                a.w(0x41F9); a.fix.append(('l', len(a.b), 'mu_lens')); a.l(0)
                a.w(0xD0C1)                                          # adda.w d1,a0
                a.w(0x3210, 0xB279, *abs_l(RAM_MUCNT)); a.bcc_s(BHI, 'ic_mr')   # length > count
                a.w(0x3228, 2 * len(MU_TRACKS)); a.bcc_s(BEQ, 'ic_m1')   # loop length (0: one-shot)
                a.w(0x9379, *abs_l(RAM_MUCNT)); a.bcc_s(BRA, 'ic_mr')    # sub.w d1,(cnt).l
                a.L('ic_m1')
                a.w(0x33D0, *abs_l(RAM_MUCNT))                       # move.w (a0),(cnt).l: stays at the end
                a.L('ic_mr')
                a.w(0x4CDF, 0x0102)
                a.L('ic_m')
            a.w(0x4A79, *abs_l(RAM_PAUSED)); a.bcc_s(BNE, 'ic_x')
            a.w(0x4EB9, *abs_l(0x1800))
            a.L('ic_x'); a.w(0x4E75)
            def wait_frame():                                       # as the main loop's own wait ($26C2):
                a.w(0x33FC, 0x0001, *abs_l(0x140002), 0x46FC, 0x2300)  # re-arm the vblank IRQ (it acks with 0)
                a.w(0x4279, *abs_l(0x819D6))
                lab = 'wf%d' % len(a.b)
                a.L(lab); a.w(0x4A79, *abs_l(0x819D6)); a.bcc_s(BEQ, lab)
            def edges():                                            # d3 = just pressed: P1 bits 0-6, $100 Start
                a.w(0x3439, *abs_l(0x81B82), 0x0242, 0x007F)
                a.w(0x3039, *abs_l(0x81B7E), 0x0240, 0x0020, 0xE748, 0x8440)   # lsl #3 -> $100; or
                a.w(0x3602, 0x3239, *abs_l(RAM_PPREV), 0x4641, 0xC641, 0x33C2, *abs_l(RAM_PPREV))
            a.L('pause_hook')
            if RANKHUD: a.bcc_w(BSR, 'rk_tick')
            a.w(0x0839, 0x0007, *abs_l(0x81CFD)); a.bcc_w(BNE, 'ph_rts')     # title / attract: as before
            a.L('ph_dip')
            a.w(0x0839, 0x0006, *abs_l(0x180009)); a.bcc_s(BNE, 'ph_dip')   # DIP pause, as before
            a.w(0x48E7, 0xFFFE)                                     # movem.l d0-d7/a0-a6,-(sp)
            edges()
            if TRAIN:
                a.w(0x4A79, *abs_l(RAM_TRAIN)); a.bcc_w(BEQ, 'ph_nt')
                pr('trn', 10, 0, ORANGE_A); pr('blank8', 10, 1, GREY_A)          # no HIGH SCORE in training
                a.w(0x4A79, *abs_l(0x81D1E)); a.bcc_w(BNE, 'ph_tend')            # loop 2 would start: stop
                a.w(0x3039, *abs_l(0x81B82), 0x0240, 0x0070, 0x0C40, 0x0070); a.bcc_w(BNE, 'ph_hr')
                a.w(0x0839, 0x0005, *abs_l(0x81B7F)); a.bcc_w(BEQ, 'ph_hr')
                a.w(0x1039, *abs_l(0x81CFD), 0x0200, 0x00EF, 0x0C00, 0x0004); a.bcc_w(BNE, 'ph_hr')
                a.w(0x5279, *abs_l(RAM_TRHOLD), 0x0C79, HOLD_FR, *abs_l(RAM_TRHOLD)); a.bcc_w(BCC, 'ph_hold')
                a.w(0x0C79, HOLD_FR // 2, *abs_l(RAM_TRHOLD)); a.bcc_w(BCC, 'ph_h1')
                pr('rs2', 10, 13, ORANGE_A); a.bcc_w(BRA, 'ph_x')               # holding: no pause
                a.L('ph_h1'); pr('rs1', 10, 13, ORANGE_A); a.bcc_w(BRA, 'ph_x')
                a.L('ph_hr')
                a.w(0x4A79, *abs_l(RAM_TRHOLD)); a.bcc_w(BEQ, 'ph_nt')
                a.w(0x4279, *abs_l(RAM_TRHOLD)); pr('rsb', 10, 13, GREY_A)
                a.L('ph_nt')
            a.w(0x1039, *abs_l(0x81CFD), 0x0200, 0x00EF, 0x0C00, 0x0004); a.bcc_w(BNE, 'ph_x')      # normal play only
            a.w(0x0803, 0x0008); a.bcc_w(BEQ, 'ph_x')               # Start just pressed?
            a.w(0x33FC, 1, *abs_l(RAM_PAUSED))
            a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BEQ, 'ph_menu')
            # ORIGINAL: plain pause until Start again
            a.L('ph_plain')
            wait_frame(); edges()
            a.w(0x0803, 0x0008); a.bcc_s(BEQ, 'ph_plain')
            a.bcc_w(BRA, 'ph_go')
            # AJAX REV.: dim, menu
            a.L('ph_menu')
            a.w(0x41F9, *abs_l(0x144000), 0x43F9, *abs_l(SAVE_BGPAL))   # save + dim bg palettes
            a.L('ph_bg')
            a.w(0x3010, 0x32C0)                                     # move.w (a0),d0; move.w d0,(a1)+
            a.w(0x3208, 0xEA49, 0x0241, 0x003F)                     # d1 = palette number ((a0 & $FFFF) >> 5 & $3F)
            a.w(0x0C41, 0x002F); a.bcc_s(BEQ, 'ph_bgk')             # text palettes $2F/$30 stay bright
            a.w(0x0C41, 0x0030); a.bcc_s(BEQ, 'ph_bgk')
            a.w(0xE248, 0x0240, 0x3DEF, 0x3080)                     # lsr #1; andi #$3DEF: half brightness
            a.L('ph_bgk')
            a.w(0x5488)                                             # addq.l #2,a0
            a.w(0xB1FC, *abs_l(0x144800)); a.bcc_s(BCS, 'ph_bg')    # cmpa.l #end,a0
            a.w(0x41F9, *abs_l(0x146000), 0x43F9, *abs_l(SAVE_SPPAL))   # sprites: all dimmed
            a.L('ph_sp')
            a.w(0x3010, 0x32C0, 0xE248, 0x0240, 0x3DEF, 0x30C0)
            a.w(0xB1FC, *abs_l(0x146800)); a.bcc_s(BCS, 'ph_sp')
            # save the text rows the menu covers (VRAM is readable through $100004, as $2C18 does)
            a.w(0x43F9, *abs_l(SAVE_TEXT), 0x3E3C, 0x3000 + (39 - P_ROWS[0]))     # d7 = offset col 0
            a.w(0x7C00 | (P_ROWS[1] - P_ROWS[0] - 1))               # moveq #rows-1,d6
            a.L('ph_sr')
            a.w(0x3A07, 0x781D)                                     # move.w d7,d5; moveq #29,d4
            a.L('ph_sc')
            a.w(0x33C5, *abs_l(0x100002), 0x22F9, *abs_l(0x100004), 0x0645, 0x0040)
            a.w(0x51CC); a.fix.append(('w2', len(a.b), 'ph_sc')); a.w(0)
            a.w(0x5347)                                             # subq.w #1,d7: next row down
            a.w(0x51CE); a.fix.append(('w2', len(a.b), 'ph_sr')); a.w(0)
            a.w(0x4279, *abs_l(RAM_PCUR))
            a.L('ph_draw')
            for row in range(P_ROWS[0], P_ROWS[1]): pr('blank', 0, row, GREY_A)
            for i, t in enumerate(P_ITEMS):
                a.w(0x3A3C, GREY_A, 0x0C79, i, *abs_l(RAM_PCUR)); a.w(0x6604, 0x3A3C, ORANGE_A)
                pr('p%d' % i, (30 - max(map(len, P_ITEMS))) // 2 if MENU_LEFT else (30 - len(t)) // 2, P_ROW0 + 2 * i)
            a.L('ph_loop')
            wait_frame(); edges()
            a.w(0x0803, 0x0005); a.bcc_w(BNE, 'ph_resume')          # B: back to the game
            a.w(0x0803, 0x0000); a.bcc_s(BEQ, 'ph_nu')
            a.w(0x5379, *abs_l(RAM_PCUR)); a.bcc_w(BPL, 'ph_draw')
            a.w(0x33FC, len(P_ITEMS) - 1, *abs_l(RAM_PCUR)); a.bcc_w(BRA, 'ph_draw')
            a.L('ph_nu')
            a.w(0x0803, 0x0001); a.bcc_s(BEQ, 'ph_nd')
            a.w(0x5279, *abs_l(RAM_PCUR), 0x0C79, len(P_ITEMS), *abs_l(RAM_PCUR)); a.bcc_w(BCS, 'ph_draw')
            a.w(0x4279, *abs_l(RAM_PCUR)); a.bcc_w(BRA, 'ph_draw')
            a.L('ph_nd')
            a.w(0x0243, 0x0110); a.bcc_w(BEQ, 'ph_loop')            # A / Start: confirm
            a.w(0x0C79, P_ITEMS.index('TITLE'), *abs_l(RAM_PCUR)); a.bcc_w(BEQ, 'ph_title')
            if TRAIN:
                a.w(0x0C79, P_ITEMS.index('RESTART'), *abs_l(RAM_PCUR)); a.bcc_w(BEQ, 'ph_restart')
            a.L('ph_resume')
            a.bcc_w(BSR, 'ph_restore')
            for digit in (2, 1):                                    # 2, 1 countdown over the restored game
                a.w(0x41F9); a.fix.append(('l', len(a.b), 'str_d%d' % digit)); a.l(0)
                a.w(0x383C, voff(14, 13), 0x3A3C, ORANGE_A); a.bcc_w(BSR, 'mn_pr')
                a.w(0x3E3C, 29)                                     # moveq won't do: 30 frames each
                lab = 'cd%d' % digit
                a.L(lab); wait_frame(); a.w(0x51CF); a.fix.append(('w2', len(a.b), lab)); a.w(0)
            a.bcc_w(BSR, 'ph_text_back')                            # put the digit's cell back
            a.L('ph_go')
            edges()                                                 # don't let the confirm press fire later
            if TRAIN: a.w(0x33FC, 1, *abs_l(RAM_BLOCKB))            # B (resume) is no bomb until released
            a.w(0x4279, *abs_l(RAM_PAUSED))
            a.L('ph_x')
            a.w(0x4CDF, 0x7FFF)                                     # movem.l (sp)+,d0-d7/a0-a6
            a.L('ph_rts')
            a.w(0x4E75)
            # TITLE: what the game does after a game over without a name entry ($9B8-$9F0: objects off,
            # screen reset, state $0080/$0000, the flow task restarted), from this same scheduler level
            if TRAIN:
                a.L('ph_restart')                                   # a normal game becomes a training game here
                a.bcc_w(BSR, 'ph_restore')
                a.w(0x4A79, *abs_l(RAM_TRAIN)); a.bcc_w(BNE, 'phr_k')
                a.w(0x41F9); a.fix.append(('l', len(a.b), 'tr_stg')); a.l(0)
                a.w(0x3039, *abs_l(0x81D1C), 0x0C40, 0x0063); a.bcc_w(BLS, 'phr_p')
                a.w(0x7063)
                a.L('phr_p')
                a.w(0x7200, 0x1230, 0x0000, 0x33C1, *abs_l(RAM_TRSTAGE))   # stage of the current progress
                a.w(0x4279, *abs_l(RAM_TRPIDX), 0x4279, *abs_l(RAM_TRWEAP), 0x4279, *abs_l(RAM_TRPOW))
                a.L('phr_k')
                a.w(0x4CDF, 0x7FFF)
                a.bcc_w(BRA, 'tr_restart')
                a.L('ph_hold')                                      # A+B+C+Start held 2 s in a training game
                a.w(0x4279, *abs_l(RAM_TRHOLD), 0x33FC, 1, *abs_l(RAM_BLOCKB))
                pr('rsb', 10, 13, GREY_A)
                a.w(0x4CDF, 0x7FFF)
                a.bcc_w(BRA, 'tr_restart')
                a.L('ph_tend')                                      # training: the loop wrapped (last boss done)
                a.w(0x4CDF, 0x7FFF)
                a.bcc_w(BRA, 'go_title')
            a.L('ph_title')
            a.bcc_w(BSR, 'ph_restore')
            a.w(0x4279, *abs_l(RAM_PAUSED))
            a.w(0x4CDF, 0x7FFF)
            a.L('go_title')
            if TRAIN: a.w(0x4279, *abs_l(RAM_TRAIN), 0x4279, *abs_l(RAM_TRHOLD))
            a.w(0x4EB9, *abs_l(0xC6A))                              # tasks 1-$21 off, object RAM cleared, sprites off
            a.w(0x303C, 0x009E, 0x4EB9, *abs_l(0x2ED0))             # sound commands of the game-over path ($B8C)
            a.w(0x303C, 0x00A1, 0x4EB9, *abs_l(0x2ED0))
            a.w(0x4EB9, *abs_l(0x2F28))                             # trial 25: and all sound off ($FE): the stage music kept playing
            a.w(0x08B9, 0x0000, *abs_l(0x81CFD), 0x08B9, 0x0000, *abs_l(0x81D01))   # as $B9C-$BA4
            a.w(0x08B9, 0x0000, *abs_l(0x81BAF))                 # drop the HUD rows saved by $2BF4 (they say TRAINING)
            a.w(0x4EB9, *abs_l(0xC92))                              # HUD texts and scores back (no TRAINING left over)
            a.w(0x4EF9, *abs_l(0x9CA))                              # where the game-over path enters ($BCA); its bra $2624 returns to our caller
            a.L('ph_restore')                                       # palettes and text back
            a.w(0x41F9, *abs_l(0x144000), 0x43F9, *abs_l(SAVE_BGPAL), 0x323C, 0x03FF)
            a.L('pr_p'); a.w(0x30D9); a.w(0x51C9); a.fix.append(('w2', len(a.b), 'pr_p')); a.w(0)
            a.w(0x41F9, *abs_l(0x146000), 0x43F9, *abs_l(SAVE_SPPAL), 0x323C, 0x03FF)
            a.L('pr_q'); a.w(0x30D9); a.w(0x51C9); a.fix.append(('w2', len(a.b), 'pr_q')); a.w(0)
            a.L('ph_text_back')
            a.w(0x43F9, *abs_l(SAVE_TEXT), 0x3E3C, 0x3000 + (39 - P_ROWS[0]), 0x7C00 | (P_ROWS[1] - P_ROWS[0] - 1))
            a.L('pt_r')
            a.w(0x3A07, 0x781D)
            a.L('pt_c')
            a.w(0x33C5, *abs_l(0x100002), 0x23D9, *abs_l(0x100004), 0x0645, 0x0040)
            a.w(0x51CC); a.fix.append(('w2', len(a.b), 'pt_c')); a.w(0)
            a.w(0x5347)
            a.w(0x51CE); a.fix.append(('w2', len(a.b), 'pt_r')); a.w(0)
            a.w(0x4E75)
        if SCORES:
            # ---- separate tables. The default table is built once at boot ($94C) and falls into $9B8:
            # there a copy goes to TBL_STORE for the other rules. Changing RULES swaps the two.
            def pal15(r, g, b): return (min(31, round(r)) | (min(31, round(g)) << 5) | (min(31, round(b)) << 10))
            def gradient(src, rgb):          # same brightness steps as an original 6-entry text palette
                def lum(v): return (v & 31) + ((v >> 5) & 31) + ((v >> 10) & 31)
                l1 = lum(src[0])
                return [pal15(*(c * lum(v) / l1 for c in rgb)) for v in src]
            P2E = [0x5FFF, 0x4FDF, 0x33BC, 0x1F79, 0x16FE, 0x0E1A]
            P3C = [0x2EE8, 0x2224, 0x15E2, 0x11C1, 0x0DA0, 0x0980]
            PINK, CYAN, GREEN = 13, 14, 15                       # background palettes free on these screens
            TPALS = {PINK: gradient(P2E, (31, 14, 27)), CYAN: gradient(P3C, (10, 28, 31)), GREEN: gradient(P3C, (9, 29, 19))}
            PURPLE = pal15(1.7, 0.7, 3.7)                        # backdrop (14,6,30)
            BOMB34 = [0x1022, 0x7FFF, 0x7FF4, 0x7F6F, 0x7EE6, 0x7E20, 0x7D80, 0x7BF9, 0x77F3, 0x63CF, 0x4FA9,
                      0x4346, 0x7FBF, 0x7F1F, 0x7E3F, 0x7DDD]     # sprite palette 34 (the bomb)
            DIM = [0] + [pal15((v & 31) * .18, ((v >> 5) & 31) * .18, ((v >> 10) & 31) * .18) for v in BOMB34[1:]]
            BD_PAL, BD_SLOT = 62, 192                            # free sprite palette / slots 192-199
            CX, CY = 168, 120                                    # backdrop centre (hardware px) = table centre
            QUADS = [(0, CX, CY - 96), (0x90, CX, CY), (0x120, CX - 96, CY - 96), (0x1B0, CX - 96, CY)]   # as the bomb
            BD_ATTR = (4 << 12) | (0x15 << 6) | BD_PAL           # priority 4 (text is 7), size $15 = 12x12, palette 62
            a.L('tbl_init')                                      # $9B8 (replaced: bsr $C92 / bsr $2BF4)
            a.w(0x41F9, *abs_l(TBL), 0x43F9, *abs_l(TBL_STORE), 0x303C, TBL_LEN // 4 - 1)
            a.L('ti_l'); a.w(0x22D8); a.w(0x51C8); a.fix.append(('w2', len(a.b), 'ti_l')); a.w(0)
            a.w(0x4279, *abs_l(RAM_TBLMODE))
            a.w(0x4EB9, *abs_l(0xC92), 0x4EB9, *abs_l(0x2BF4), 0x4E75)
            a.L('tbl_swap')                                      # d0-d5/a0-a1 clobbered
            a.w(0x41F9, *abs_l(TBL), 0x43F9, *abs_l(TBL_STORE), 0x323C, TBL_LEN // 4 - 1)
            a.L('ts_l'); a.w(0x2010, 0x20D1, 0x22C0); a.w(0x51C9); a.fix.append(('w2', len(a.b), 'ts_l')); a.w(0)
            a.w(0x0A79, 1, *abs_l(RAM_TBLMODE))
            a.w(0x303C, 0x32A6, 0x41F9, *abs_l(TBL), 0x4EB9, *abs_l(0x2DEA))   # HIGH SCORE on the HUD ($CBA)
            a.w(0x4E75)
            # ---- styling, from the frame wait ($26C2: every frame, incl. blocking waits like the
            # game-over table $B6C), AJAX REV. only. The table is on screen when the header "RANK" is at
            # row 7 col 2 (all three table screens: attract $E68, game over $B5C, name entry $40C).
            def vread(col, row):                                 # d0 = long at a text cell
                a.w(0x33FC, voff(col, row), *abs_l(0x100002), 0x2039, *abs_l(0x100004))
            a.L('deco_wait')
            a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BNE, 'dw_x')
            a.w(0x48E7, 0xFFE0)                                  # movem.l d0-d7/a0-a2,-(sp)
            a.bcc_w(BSR, 'deco')
            a.w(0x4CDF, 0x07FF)
            a.L('dw_x')
            a.w(0x33FC, 0x0001, *abs_l(0x140002), 0x4E75)        # (replaced)
            a.L('deco')
            vread(2, 7); a.w(0x0C40, 0x001B); a.bcc_w(BNE, 'dc_off')    # 'R'
            vread(3, 7); a.w(0x0C40, 0x000A); a.bcc_w(BNE, 'dc_off')    # 'A'
            a.w(0x4A79, *abs_l(RAM_DECO)); a.bcc_w(BNE, 'dc_on')
            bgc = 0x144000 + 0x30 * 32
            a.w(0x33F9, *abs_l(bgc), *abs_l(RAM_BGSAVE), 0x33FC, PURPLE, *abs_l(bgc))
            for n, pl in TPALS.items():
                for k, v in enumerate(pl): a.w(0x33FC, v, *abs_l(0x144000 + n * 32 + 2 + 2 * k))
            for k, v in enumerate(DIM): a.w(0x33FC, v, *abs_l(0x146000 + BD_PAL * 32 + 2 * k))
            a.w(0x33FC, 1, *abs_l(RAM_DECO))
            a.L('dc_on')
            # recolour: title row 4, header row 7, rank column (rows 9-28, cols 0-5)
            for row, c0, n in [(4, 0, 30), (7, 0, 30)] + [(r, 0, 6) for r in range(9, 29)]:
                a.w(0x383C, voff(c0, row), 0x363C, n - 1); a.bcc_w(BSR, 'dc_row')
            # title: "AJAX REV. TOP PLAYERS" where the game drew TOP PLAYERS (not over RESERVE YOUR NAME)
            vread(10, 4); a.w(0x0C40, 0x001D); a.bcc_s(BEQ, 'dc_tt')     # original 'T' at col 10
            vread(4, 4); a.w(0x0C80, *abs_l((0x7000 | GREEN) << 16 | 0x0A)); a.bcc_s(BNE, 'dc_spr')   # ours already
            a.L('dc_tt')
            pr('ajx', 4, 4, 0x7000 | GREEN); pr('tpl', 14, 4, 0x7000 | PINK)
            a.L('dc_spr')
            a.w(0x45F9); a.fix.append(('l', len(a.b), 'bd_tab')); a.l(0)   # lea bd_tab,a2
            a.w(0x7E07)                                          # moveq #7,d7
            # follow the text layer: the attract table slides in by scrolling layer 3 ($81B92, copied to
            # the hardware by the vblank IRQ) from $8400 to its normal $E400. Sprite x and the layer
            # both wrap at 512 px, so x - (scroll - $E400) in 16 bits tracks it.
            a.w(0x3C39, *abs_l(0x81B92), 0x0446, 0xE400)         # d6 = scroll - normal
            a.L('dc_sl')
            a.w(0x41F9, *abs_l(0xC0004), 0x315A, 0xFFFE)         # move.w (a2)+,-2(a0): slot*4
            a.L('dc_w'); a.w(0x0839, 0x0000, *abs_l(0xC0001)); a.bcc_s(BNE, 'dc_w')
            a.w(0x309A, 0x309A)                                  # tile, attr
            a.w(0x301A, 0x9046, 0x3080)                          # x - d6
            a.w(0x309A)                                          # y
            a.w(0x51CF); a.fix.append(('w2', len(a.b), 'dc_sl')); a.w(0)
            a.w(0x4E75)
            a.L('dc_off')
            a.w(0x4A79, *abs_l(RAM_DECO)); a.bcc_s(BEQ, 'dc_rts')
            a.w(0x33F9, *abs_l(RAM_BGSAVE), *abs_l(bgc))         # backdrop colour back
            a.w(0x7E07, 0x343C, BD_SLOT * 4)                     # moveq #7,d7; move.w #slot*4,d2
            a.L('dc_hl')
            a.w(0x41F9, *abs_l(0xC0004), 0x3142, 0xFFFE)
            a.L('dc_hw'); a.w(0x0839, 0x0000, *abs_l(0xC0001)); a.bcc_s(BNE, 'dc_hw')
            a.w(0x30BC, 0x8000)                                  # tile bit 15: not drawn
            a.w(0x5842); a.w(0x51CF); a.fix.append(('w2', len(a.b), 'dc_hl')); a.w(0)
            a.w(0x4279, *abs_l(RAM_DECO))
            a.L('dc_rts'); a.w(0x4E75)
            a.L('dc_row')                                        # d4 offset, d3 cells-1: palette $33/$2E -> pink, $3C -> cyan
            a.w(0x33C4, *abs_l(0x100002), 0x2039, *abs_l(0x100004), 0x4840, 0x3200, 0x0241, 0x003F)
            a.w(0x343C, 0x7000 | PINK, 0x0C41, 0x0033); a.bcc_s(BEQ, 'dr_set')
            a.w(0x0C41, 0x002E); a.bcc_s(BEQ, 'dr_set')
            a.w(0x343C, 0x7000 | CYAN, 0x0C41, 0x003C); a.bcc_s(BNE, 'dr_n')
            a.L('dr_set')
            a.w(0x3002, 0x4840)                                  # move.w d2,d0 (attr); swap: char back low
            a.w(0x33C4, *abs_l(0x100002), 0x23C0, *abs_l(0x100004))
            a.L('dr_n')
            a.w(0x0644, 0x0040); a.w(0x51CB); a.fix.append(('w2', len(a.b), 'dc_row')); a.w(0)
            a.w(0x4E75)
            a.L('bd_tab')                                        # slot*4, tile, attr, x, y per sprite
            i = 0
            for base in (0x28AC, 0x2D2C):                        # bomb blast frames 06 and 08: an X
                for q, hx, hy in QUADS:
                    a.w((BD_SLOT + i) * 4, base + q, BD_ATTR, hx << 7, hy << 7); i += 1
        if TRAIN:
            assert PAUSE and MARKER
            a.L('tr_prog')                                       # $1034 (game start clears the progress)
            a.w(0x42B9, *abs_l(0x81D1A))                         # clr.l $81D1A (replaced): $81D1A, $81D1C
            a.w(0x4A79, *abs_l(RAM_TRAIN)); a.bcc_s(BEQ, 'tp_x')
            a.w(0x33F9, *abs_l(RAM_TRPOINT), *abs_l(0x81D1A))    # as the demo start ($10E2-$10E6)
            a.w(0x33F9, *abs_l(RAM_TRPOINT), *abs_l(0x81D1C))
            a.w(0x33FC, 1, *abs_l(RAM_TRSPAWN))
            a.L('tp_x'); a.w(0x4E75)
            a.L('tr_hs')                                         # $38E: high score = score if higher; never in training
            a.w(0x2039, *abs_l(TBL), 0x4A79, *abs_l(RAM_TRAIN)); a.bcc_s(BEQ, 'th_x')
            a.w(0x70FF)                                          # moveq #-1,d0: "higher than any score"
            a.L('th_x'); a.w(0x4E75)
            a.L('tr_over')                                       # $B38, the flow task's game-over sequence
            a.w(0x33FC, 0xAAAA, *abs_l(0x81CE0))                 # (replaced)
            a.w(0x4A79, *abs_l(RAM_TRAIN)); a.bcc_s(BNE, 'to_t'); a.w(0x4E75)
            a.L('to_t')
            a.w(0x4279, *abs_l(RAM_TRAIN), 0x4279, *abs_l(RAM_TRSPAWN))
            a.w(0x4EB9, *abs_l(0xC6A))                           # as pause TITLE
            a.w(0x303C, 0x009E, 0x4EB9, *abs_l(0x2ED0), 0x303C, 0x00A1, 0x4EB9, *abs_l(0x2ED0))
            a.w(0x4EB9, *abs_l(0x2F28))                          # all sound off
            a.w(0x08B9, 0x0000, *abs_l(0x81CFD), 0x08B9, 0x0000, *abs_l(0x81D01))
            a.w(0x08B9, 0x0000, *abs_l(0x81BAF))                 # drop the HUD rows saved by $2BF4 (they say TRAINING)
            a.w(0x4EB9, *abs_l(0xC92))                           # HUD texts and scores back (no TRAINING left)
            a.w(0x588F)                                          # addq.l #4,sp: drop our return
            a.w(0x4EF9, *abs_l(0x9CA))                           # title, as the game-over path does
        if TRAIN:
            # ---- respawn points (build time, from the death rewind table $2186: groups -4,-3,-2,0,+1, else -1)
            def rewind_groups():
                p, groups, cur = 0x2186, [], []
                while len(groups) < 5:
                    w = struct.unpack('>H', rom[p:p + 2])[0]; p += 2
                    if w == 0xFF: groups.append(cur); cur = []
                    else: cur.append(w)
                return groups
            RG = rewind_groups()
            def respawn(q):
                for d, g in zip((-4, -3, -2, 0, 1), RG):
                    if q in g: return q + d
                return q - 1
            BOSSPT = [respawn(b) for b in (0x10, 0x26, 0x39, 0x4C, 0x63)]   # boss music starts at these ($1E6A)
            targets = sorted(set(respawn(q) for q in range(1, 0x64)))
            TPTS, lo = [], 0
            for bp in BOSSPT:
                TPTS.append([t for t in targets if lo < t <= bp]); lo = bp
            assert all(TPTS) and max(len(t) for t in TPTS) <= 12
            STAGE_OF = []                                    # progress -> stage, by where a death would take you
            for q in range(0x64):
                t = respawn(q) if q > 1 else 1
                k = next((k for k, pts in enumerate(TPTS) if q in pts), None)   # a respawn point is in its own stage
                STAGE_OF.append(k if k is not None else next((k for k, bp in enumerate(BOSSPT) if t <= bp), 4))
            STAGE_MUSIC = [1, 2, 5, 4, 3]                     # $1E6A: the track each stage switches to
            a.L('tr_cnt'); a.w(*[len(t) for t in TPTS])
            a.L('tr_pts')
            for t in TPTS: a.w(*(t + [0] * (12 - len(t))))
            a.L('tr_mus'); a.w(*STAGE_MUSIC)
            a.L('tr_stg'); a.b += bytes(STAGE_OF)
            if len(a.b) & 1: a.b += b'\x00'
                # TRPOINT = tr_pts[stage][pidx]  (d0, d1, a0)
            a.L('tr_pt')
            a.w(0x41F9); a.fix.append(('l', len(a.b), 'tr_pts')); a.l(0)
            a.w(0x3039, *abs_l(RAM_TRSTAGE), 0xC0FC, 24, 0x3239, *abs_l(RAM_TRPIDX), 0xD241, 0xD041)
            a.w(0x33F0, 0x0000, *abs_l(RAM_TRPOINT), 0x4E75)
            # first-spawn music ($59A8 moveq #1,d0 / move.w d0,$81D30): the training stage's track
            # first spawn ($597A bset #0,$81D2F / beq $599A): in training take the respawn branch, so no
            # launcher ship and no BRAVE MAN; the respawn starts the track in $81D30 = the stage's track
            a.L('tr_first')
            a.w(0x4A79, *abs_l(RAM_TRAIN)); a.bcc_s(BNE, 'tf_t')
            a.w(0x08F9, 0x0000, *abs_l(0x81D2F), 0x4E75)        # as before (Z = first spawn)
            a.L('tf_t')
            a.w(0x48E7, 0x8080)                                  # movem.l d0/a0,-(sp)
            a.w(0x41F9); a.fix.append(('l', len(a.b), 'tr_mus')); a.l(0)
            a.w(0x3039, *abs_l(RAM_TRSTAGE), 0xD040, 0x33F0, 0x0000, *abs_l(0x81D30))   # $81D30 = tr_mus[stage]
            a.w(0x4CDF, 0x0101)
            a.w(0x08F9, 0x0000, *abs_l(0x81D2F))
            a.w(0x023C, 0x00FB, 0x4E75)                          # Z clear: "not the first spawn"
            a.L('tr_music')
            a.w(0x7001, 0x4A79, *abs_l(RAM_TRAIN)); a.bcc_w(BEQ, 'tm_x')
            a.w(0x41F9); a.fix.append(('l', len(a.b), 'tr_mus')); a.l(0)
            a.w(0x3039, *abs_l(RAM_TRSTAGE), 0xD040, 0x3030, 0x0000)
            a.L('tm_x')
            a.w(0x33C0, *abs_l(0x81D30), 0x4E75)
            # input ($5AE4 bsr $2846 / move.w (a0),d0): after a hold restart B stays off until released
            a.L('tr_input')
            a.w(0x4EB9, *abs_l(0x2846))
            a.w(0x4A79, *abs_l(RAM_BLOCKB)); a.bcc_w(BEQ, 'tin_x')
            a.w(0x0828, 0x0005, 0x0001); a.bcc_w(BNE, 'tin_h')    # B still held?
            a.w(0x4279, *abs_l(RAM_BLOCKB)); a.bcc_w(BRA, 'tin_x')
            a.L('tin_h'); a.w(0x08A8, 0x0005, 0x0001)              # bclr: not pressed
            a.L('tin_x'); a.w(0x3010, 0x4E75)
            # restart a training game from the scheduler level (regs restored, return address on the stack):
            # everything off as for TITLE, then the game's own start sequence at $F96 without taking a credit
            a.L('tr_restart')
            a.w(0x33FC, 1, *abs_l(RAM_TRAIN), 0x4279, *abs_l(RAM_PAUSED))
            a.bcc_w(BSR, 'tr_pt')
            a.w(0x4EB9, *abs_l(0xC6A))
            a.w(0x303C, 0x009E, 0x4EB9, *abs_l(0x2ED0), 0x303C, 0x00A1, 0x4EB9, *abs_l(0x2ED0))
            a.w(0x4EB9, *abs_l(0x2F28))                          # all sound off
            a.w(0x08B9, 0x0000, *abs_l(0x81CFD), 0x08B9, 0x0000, *abs_l(0x81D01))
            a.w(0x7210, 0x4EF9, *abs_l(0xF96))                     # moveq #$10,d1 (1P); its bra $2624 returns to our caller
        if RANKHUD:
            assert TRAIN, 'uses the progress -> stage table built for training'
            # top right (rows 0-1, cols 21-27, empty in the stock HUD): "R-S" / "RANK nn", AJAX REV. only, and only
            # in play (state & $EF = $02 stage start, $04 play, $44 dying). Leaving play erases it, also from the
            # HUD rows the game saved at $81BB0 ($2BF4, restored by $2C26 later), else it would come back.
            RK_CELLS = [(c, r) for r in (0, 1) for c in range(21, 28)]
            def cell(col, row, attr, reg):                      # font code in d<reg>
                a.w(0x3C3C, attr, 0x4846, 0x3C00 | reg)          # move.w #attr,d6; swap d6; move.w dN,d6
                a.w(0x33FC, voff(col, row), *abs_l(0x100002), 0x23C6, *abs_l(0x100004))
            a.L('rk_tick')                                      # top of the scheduler hook, every frame
            a.w(0x48E7, 0xCE80)                                 # movem.l d0-d1/d4-d6/a0,-(sp)
            a.w(0x1039, *abs_l(0x81CFD), 0x0200, 0x00EF)
            a.w(0x0C00, 0x0004); a.bcc_w(BEQ, 'rk_play')
            a.w(0x0C00, 0x0002); a.bcc_w(BEQ, 'rk_play')
            a.w(0x0C00, 0x0044); a.bcc_w(BEQ, 'rk_play')
            a.L('rk_off')
            a.w(0x4A79, *abs_l(RAM_RKON)); a.bcc_w(BEQ, 'rk_ret')
            a.w(0x4279, *abs_l(RAM_RKON))
            for col, row in RK_CELLS:
                a.w(0x33FC, voff(col, row), *abs_l(0x100002), 0x23FC, 0x7030, 0x002D, *abs_l(0x100004))
            a.w(0x0839, 0x0000, *abs_l(0x81BAF)); a.bcc_w(BEQ, 'rk_ret')   # HUD rows saved?
            for col, row in RK_CELLS:
                a.w(0x23FC, 0x7030, 0x002D, *abs_l(0x81BB0 + row * 120 + col * 4))
            a.bcc_w(BRA, 'rk_ret')
            a.L('rk_play')
            a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'rk_off')
            a.w(0x33FC, 1, *abs_l(RAM_RKON))
            a.w(0x3039, *abs_l(0x81D1E), 0x5240, 0x0240, 0x0007)           # round = loop + 1
            cell(23, 0, 0x7031, 0)
            a.w(0x7028); cell(24, 0, 0x7031, 0)                            # '-'
            a.w(0x41F9); a.fix.append(('l', len(a.b), 'tr_stg')); a.l(0)
            a.w(0x3039, *abs_l(0x81D1C), 0x0C40, 0x0063); a.bcc_w(BLS, 'rk_p')
            a.w(0x7063)
            a.L('rk_p')
            a.w(0x7200, 0x1230, 0x0000, 0x5241)                            # stage = tr_stg[progress] + 1
            cell(25, 0, 0x7031, 1)
            pr('rank', 21, 1, 0x7035)
            a.w(0x7000, 0x3039, *abs_l(0x81D22), 0x80FC, 0x000A)           # divu #10: tens | ones << 16
            cell(26, 1, 0x7030, 0)
            a.w(0x4840); cell(27, 1, 0x7030, 0)
            a.L('rk_ret')
            a.w(0x4CDF, 0x0173, 0x4E75)                         # movem.l (sp)+,d0-d1/d4-d6/a0
        # strings
        for name, b in strs.items():
            a.L('str_' + name); a.b += b
        a.L('str_digits'); a.b += bytes([1, 0xFF, 2, 0xFF, 3, 0xFF, 4, 0xFF, 5, 0xFF])
        a.L('str_pnum'); a.b += b''.join(enc('%-4d' % (i + 1))[:4] + b'\xff' for i in range(12))    # 5 bytes each
        a.L('str_weap'); a.b += b''.join(enc(w) for w in ('RED  ', 'GREEN', 'BLUE '))            # 6 bytes each
        if MUSIC:
            a.L('str_mtrk'); a.b += b''.join(enc(t[1].ljust(MU_W)) for t in MU_TRACKS)
            a.L('mu_ids'); a.b += bytes(t[0][0] for t in MU_TRACKS) + bytes((t[0] + (0,))[1] for t in MU_TRACKS)
            if len(a.b) & 1: a.b += b'\x00'
            a.L('mu_lens')
            for t in MU_TRACKS: assert mu_len(t[2]) < 0x8000; a.w(mu_len(t[2]))
            for l in MU_LOOPS: a.w(l)                                   # mu_lens + 2*NMU: loop length
        if len(a.b) & 1: a.b += b'\x00'
    if BOOSTER:
        assert MARKER, 'the booster runs from the marker hook ($5CA0)'
        # Booster flame (MD ruleset): called once per frame from the ship draw ($5CA0, a6 = player).
        # Box = the flame graphic drawn just after ($5CAA-$5CCA: tile $50 on even frames, 8 px
        # long, $51 on odd ones, 4 px; at ship Y-$A80, X-$200, 8x8). Bright core: Y from -$A80
        # ($50) or -$880 ($51) to -$680, X +-BOOST_HALFW (6 px: the core + 1 px each side, playtester). Only enemies that can ram the ship
        # (the game's own player loop $1A0A-$1A52) and whose centre is 8 px or more behind it:
        #   big list $80618 (5 x $60, desc & $B800 = $9000): base HP <= BOOST_WEAK dies (its HP
        #     added to this frame's damage, normal death), tougher: 1 hit every BOOST_EVERY frames
        #   small list $807F8 (12 x $40, desc & $F800 = $9000, on screen): killed as the bomb does
        a.L('booster')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'o_rts')
        a.w(0x48E7, 0xFF84)                                          # movem.l d0-d7/a0/a5,-(sp)
        a.w(0x3016)                                                  # move.w (a6),d0  ship tile
        a.w(0x0C40, 0x0050); a.bcc_w(BCC, 'bo_x')                    # not shown (explosion, respawn)
        a.w(0x5279, *abs_l(RAM_BOOSTCNT))                            # addq.w #1,(cnt).l
        a.w(0x0C79, BOOST_EVERY, *abs_l(RAM_BOOSTCNT)); a.bcc_s(BCS, 'bo_c')
        a.w(0x4279, *abs_l(RAM_BOOSTCNT))                            # clr.w (cnt).l
        a.L('bo_c')
        a.w(0x322E, 0x0004)                                          # move.w 4(a6),d1  ship Y
        a.w(0x3401)                                                  # move.w d1,d2
        a.w(0x3A01)                                                  # move.w d1,d5
        a.w(0x0445, 0x0400)                                          # subi.w #$400,d5  behind limit (8 px)
        if BOOST_FLICKER:
            a.w(0x0839, 0x0000, *abs_l(0x81897)); a.bcc_s(BNE, 'bo_sm')  # same test as the flame draw ($5CAC)
            a.w(0x0441, 0x0A80); a.bcc_s(BRA, 'bo_ys')                   # $50: tip 21 px behind
            a.L('bo_sm')
            a.w(0x0441, 0x0880)                                          # $51: tip 17 px behind
            a.L('bo_ys')
        else:
            a.w(0x0441, 0x0A80)                                          # always the long flame: tip 21 px behind
        a.w(0x0442, 0x0680)                                          # flame base 13 px behind
        a.w(0x362E, 0x0006)                                          # move.w 6(a6),d3  ship X
        a.w(0x3803)                                                  # move.w d3,d4
        a.w(0x0443, BOOST_HALFW)                                     # subi.w #halfw,d3
        a.w(0x0644, BOOST_HALFW)                                     # addi.w #halfw,d4
        a.w(0x3C39, *abs_l(0x81844))                                 # move.w ($81844).l,d6  power 0-2
        a.w(0xED4E)                                                  # lsl.w #6,d6
        a.w(0x0646, BOOST_WEAK)                                      # addi.w #weak,d6: weak x (1 + p/2) ($829E)
        a.w(0x4BF9, *abs_l(0x80618))                                 # lea ($80618).l,a5
        a.w(0x7E04)                                                  # moveq #4,d7
        a.L('bo_bl')
        a.w(0x3015, 0x0240, 0xB800, 0x0C40, 0x9000); a.bcc_s(BNE, 'bo_bn')
        a.bcc_w(BSR, 'bo_hit'); a.bcc_s(BEQ, 'bo_bn')
        a.w(0x302D, 0x0004)                                          # move.w 4(a5),d0  HP
        a.w(0xB046); a.bcc_s(BHI, 'bo_tough')                        # cmp.w d6,d0
        a.w(0xD16D, 0x0012); a.bcc_s(BRA, 'bo_bn')                   # add.w d0,18(a5): dies this frame
        a.L('bo_tough')
        a.w(0x4A79, *abs_l(RAM_BOOSTCNT)); a.bcc_s(BNE, 'bo_bn')
        a.w(0x526D, 0x0012)                                          # addq.w #1,18(a5): one hit
        a.L('bo_bn')
        a.w(0x4BED, 0x0060)
        a.w(0x51CF); a.fix.append(('w2', len(a.b), 'bo_bl')); a.w(0)   # dbf d7,bo_bl
        a.w(0x4BF9, *abs_l(0x807F8))                                 # lea ($807F8).l,a5
        a.w(0x7E0B)                                                  # moveq #11,d7
        a.L('bo_sl')
        a.w(0x3015, 0x0240, 0xF800, 0x0C40, 0x9000); a.bcc_s(BNE, 'bo_sn')
        a.w(0x0C6D, 0xA000, 0xFFEC); a.bcc_s(BCC, 'bo_sn')          # on screen, as $1A38
        a.w(0x0C6D, 0x7800, 0xFFEE); a.bcc_s(BCC, 'bo_sn')
        a.bcc_w(BSR, 'bo_hit'); a.bcc_s(BEQ, 'bo_sn')
        a.w(0x08D5, 0x0006)                                          # bset #6,(a5)
        a.w(0x506D, 0x0014)                                          # addq.w #8,20(a5)  (as $1998)
        a.L('bo_sn')
        a.w(0x4BED, 0x0040)
        a.w(0x51CF); a.fix.append(('w2', len(a.b), 'bo_sl')); a.w(0)   # dbf d7,bo_sl
        a.L('bo_x')
        a.w(0x4CDF, 0x21FF)                                          # movem.l (sp)+,d0-d7/a0/a5
        a.w(0x4E75)
        # a5 = enemy descriptor (object +$18): Y -$14, X -$12; extents (from the game's box test
        # $1AF0): -$10 toward +Y, -$E toward -Y, -$C toward +X, -$A toward -X. d0 = 1 (Z clear) if
        # its centre is behind d5 and its box overlaps the flame [d1,d2) x [d3,d4); unsigned
        # compares like the game's own tests.
        a.L('bo_hit')
        a.w(0x302D, 0xFFEC); a.w(0xB045); a.bcc_s(BHI, 'bo_miss')   # Y > limit: not behind
        a.w(0xD06D, 0xFFF0); a.w(0xB041); a.bcc_s(BLS, 'bo_miss')   # front edge <= flame tip
        a.w(0x302D, 0xFFEC); a.w(0x906D, 0xFFF2); a.w(0xB042); a.bcc_s(BCC, 'bo_miss')  # back edge >= base
        a.w(0x302D, 0xFFEE); a.w(0xD06D, 0xFFF4); a.w(0xB043); a.bcc_s(BLS, 'bo_miss')  # +X edge <= d3
        a.w(0x302D, 0xFFEE); a.w(0x906D, 0xFFF6); a.w(0xB044); a.bcc_s(BCC, 'bo_miss')  # -X edge >= d4
        a.w(0x7001, 0x4E75)                                          # moveq #1,d0; rts
        a.L('bo_miss')
        a.w(0x7000, 0x4E75)                                          # moveq #0,d0; rts
    if BOMB_GUARD:
        # launch ($65DA bclr #7,24(a5)) turns the player's collision off; originally $6714 turns it
        # back on 24 frames in. Now it stays off until the bomb object ends ($6632).
        # The hook sits on the lifetime test ($662C cmpi / $6630 bcs / $6632 clr), NOT on $6632-$6639:
        # the blast code jumps back to $6636 every other frame ($6740 beq $6636), so $6636 must
        # stay a real instruction (trial 10 hooked over it: the CPU ran half a jsr there, a
        # bchg that flipped the player's collision bit every 2 frames).
        a.L('bomb_end')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_s(BEQ, 'be_ajax')
        a.w(0x0C41, 0x0040); a.bcc_s(BCC, 'be_o_end'); a.w(0x4E75)  # ORIGINAL: $40 frames
        a.L('be_o_end'); a.w(0x426E, 0x0018, 0x44FC, 0x0000, 0x4E75)  # clr.w 24(a6); C clear
        a.L('be_ajax')
        a.w(0x0C41, BOMB_FRAMES); a.bcc_s(BCC, 'be_end')             # cmpi.w #frames,d1 (replaced)
        a.w(0x4E75)                                                  # C set: still running ($6632 bcs)
        a.L('be_end')
        a.w(0x426E, 0x0018)                                          # clr.w 24(a6) (replaced): the bomb is over
        a.w(0x44FC, 0x0000)                                          # move #0,ccr: C clear (ended)
        a.w(0x4E75)
        # every frame a bomb is out ($6624, the bomb routine): cancel every enemy bullet
        # (24 x 32-byte list at $81538; active = $8000, bit 6 = destroyed, as the blast does at $19BA)
        a.L('bomb_tick')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'o_bomb_tick')
        a.w(0x41F9, *abs_l(0x81538))                                 # lea ($81538).l,a0
        a.w(0x7217)                                                  # moveq #23,d1
        a.L('bt_loop')
        a.w(0x0C50, 0x8000); a.bcc_s(BNE, 'bt_next')                 # cmpi.w #$8000,(a0)
        a.w(0x08D0, 0x0006)                                          # bset #6,(a0)
        a.L('bt_next')
        a.w(0x41E8, 0x0020)                                          # lea 32(a0),a0
        a.w(0x51C9); a.fix.append(('w2', len(a.b), 'bt_loop')); a.w(0) # dbf d1,bt_loop
        a.w(0x322E, 0x001A)                                          # move.w 26(a6),d1 (replaced)
        a.w(0x526E, 0x001A)                                          # addq.w #1,26(a6) (replaced)
        a.w(0x4E75)
    if BONUS_PCT or BASE_PCT:
        # player shot hits a big enemy or boss ($1842: ori.w #$4400,(a5) marks the shot,
        # addq.w #1,18(a6) adds one hit to the enemy's damage this frame, +$2A). Each hit adds
        # BASE_PCT (or BONUS_PCT in the weapon's bonus mode) to an accumulator; every 100 = 1 extra hit.
        a.L('bonus')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'o_bonus')
        a.w(0x0055, 0x4400)                                          # ori.w #$4400,(a5) (replaced)
        a.w(0x526E, 0x0012)                                          # addq.w #1,18(a6)  (replaced)
        a.w(0x3F00)                                                  # move.w d0,-(sp)
        a.w(0x7000 | BASE_PCT)                                       # moveq #base,d0
        a.w(0x0C79, 0x0008, *abs_l(0x81842)); a.bcc_s(BNE, 'bn_foc')  # green?
        a.w(0x4A79, *abs_l(RAM_FOCUS)); a.bcc_s(BNE, 'bn_add')       # green: bonus when not focusing
        a.bcc_s(BRA, 'bn_bon')
        a.L('bn_foc')
        a.w(0x4A79, *abs_l(RAM_FOCUS)); a.bcc_s(BEQ, 'bn_add')       # red / blue: bonus when focusing
        a.L('bn_bon')
        a.w(0x7000 | BONUS_PCT)                                      # moveq #bonus,d0
        a.L('bn_add')
        a.w(0xD179, *abs_l(RAM_BONUSACC))                            # add.w d0,(acc).l
        a.w(0x0C79, 100, *abs_l(RAM_BONUSACC)); a.bcc_s(BCS, 'bn_x')
        a.w(0x0479, 100, *abs_l(RAM_BONUSACC))                       # subi.w #100,(acc).l
        a.w(0x526E, 0x0012)                                          # one extra hit
        a.L('bn_x')
        a.w(0x301F)                                                  # move.w (sp)+,d0
        a.w(0x4E75)
    if BLUE_BOSS_HP != 100:
        # enemy spawn ($85EA: move.w 0(a1,d0.w),28(a6) = HP for the current weapon; d0 = weapon ror 2,
        # 4 = blue; type in 32(a6)). The power scaling 2:3:4 happens later at $82A8, on top of this.
        a.L('bosshp')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'o_bosshp')
        a.w(0x3D71, 0x0000, 0x001C)                                  # (replaced)
        a.w(0x0C40, 0x0004); a.bcc_s(BNE, 'bh_r')                    # blue?
        a.w(0x48E7, 0xC000)                                          # movem.l d0-d1,-(sp)
        a.w(0x302E, 0x0020)                                          # move.w 32(a6),d0  type
        for t in BOSS_TYPES:
            a.w(0x0C40, t); a.bcc_s(BEQ, 'bh_boss')
        a.bcc_s(BRA, 'bh_x')
        a.L('bh_boss')
        a.w(0x7200)                                                  # moveq #0,d1 (divu takes 32 bits)
        a.w(0x322E, 0x001C)                                          # move.w 28(a6),d1
        a.w(0xC2FC, BLUE_BOSS_HP)                                    # mulu #pct,d1
        a.w(0x82FC, 100)                                             # divu #100,d1
        a.w(0x3D41, 0x001C)                                          # move.w d1,28(a6)
        a.L('bh_x')
        a.w(0x4CDF, 0x0003)                                          # movem.l (sp)+,d0-d1
        a.L('bh_r')
        a.w(0x4E75)
    if DROPS:
        # $6EF8 gives a carrier the next item of the 60-entry rotation ($6F1A) in 25(a6) (8 bomb,
        # 9 red, 10 green, 11 blue, 12 speed, 13 P chip, 2 = 1UP). Called when a carrier spawns
        # ($6F9E) or dies ($6FC8, then ori.w #$9130,24(a6) turns it into the item). Its entry jumps
        # here; the original routine runs from a copy, then the rules adjust 25(a6).
        pmask = sum(1 << i for i, ch in enumerate(CHIP_PATTERN) if ch == '1')
        a.L('drop')
        a.w(0x4A79, *abs_l(RAM_RULES)); a.bcc_w(BNE, 'orig_6ef8')
        a.bcc_w(BSR, 'orig_6ef8')                                    # the original draw
        a.w(0x48E7, 0x6000)                                          # movem.l d1-d2,-(sp)
        a.w(0x102E, 0x0019)                                          # move.b 25(a6),d0
        a.w(0x0C00, 0x000D); a.bcc_s(BNE, 'drop_notp')               # P chip carrier?
        a.w(0x3239, *abs_l(RAM_DROPIDX))                             # move.w (idx).l,d1
        a.w(0x343C, pmask)                                           # move.w #pattern,d2
        a.w(0x0302); a.bcc_s(BNE, 'drop_keep')                       # btst d1,d2: 1 = P chip
        a.w(0x1D7C, 0x000C, 0x0019)                                  # move.b #12,25(a6): speed chip
        a.L('drop_keep')
        a.w(0x5241)                                                  # addq.w #1,d1
        a.w(0x0C41, len(CHIP_PATTERN)); a.bcc_s(BCS, 'drop_idx')
        a.w(0x7200)                                                  # moveq #0,d1
        a.L('drop_idx')
        a.w(0x33C1, *abs_l(RAM_DROPIDX))                             # move.w d1,(idx).l
        a.bcc_s(BRA, 'drop_done')
        a.L('drop_notp')                                             # own-colour weapon item -> P chip
        a.w(0x3239, *abs_l(0x81842))                                 # move.w (weapon).l,d1  0/8/$10
        a.w(0xE649)                                                  # lsr.w #3,d1
        a.w(0x0641, 0x0009)                                          # addi.w #9,d1          9/10/11
        a.w(0xB001); a.bcc_s(BNE, 'drop_done')                       # cmp.b d1,d0
        a.w(0x1D7C, 0x000D, 0x0019)                                  # move.b #13,25(a6)
        a.L('drop_done')
        a.w(0x4CDF, 0x0006)                                          # movem.l (sp)+,d1-d2
        a.w(0x7000); a.w(0x102E, 0x0019)                            # moveq #0,d0; move.b 25(a6),d0
        a.w(0x4E75)
        a.L('orig_6ef8'); a.b += bytes(rom[0x6EF8:0x6F1A])           # unchanged copy (ends in rts)
    code = a.done()
    assert CODE_ORG + len(code) <= CODE_END, 'new code overflows its free block'
    if code:
        rom[CODE_ORG:CODE_ORG + len(code)] = code
        HOOKS.append((CODE_ORG, 'new code, %d bytes' % len(code), 0))
    if FOCUS:
        patch(rom, 0x5B34, '3010 7218 0800 0004', jsr_nop(a.labels['focus_in'], 8), 'focus: input')
        patch(rom, 0x5BB2, 'D06E 0034 3D40 0010', jsr_nop(a.labels['focus_speed'], 8), 'focus: speed')
    if HITBOX:
        # Only the player and bomb collision calls go through the wrappers; the shot loops ($183C,
        # $18C2: hundreds of tests a frame) keep calling the stock routines, so ORIGINAL rules cost
        # nothing there (an entry hook at $1AF0 cost one slowdown frame per ~40k vs the real board).
        # bsr.w reaches +-32 KB: two jmp stubs sit in the 12 bytes the title-menu patch freed at $F4E.
        assert MENU, 'the hitbox call stubs live in the title-menu patch at $F4E'
        for site, tgt, stub in ((0x191E, 0x1B36, 0xF54), (0x1946, 0x1AF0, 0xF4E), (0x1992, 0x1B36, 0xF54),
                                (0x19B4, 0x1B36, 0xF54), (0x19EA, 0x1B36, 0xF54), (0x1A1C, 0x1AF0, 0xF4E),
                                (0x1A48, 0x1AF0, 0xF4E), (0x1A76, 0x1B36, 0xF54), (0x1A98, 0x1B36, 0xF54),
                                (0x1AD2, 0x1AF0, 0xF4E)):
            patch(rom, site, '6100 %04X' % ((tgt - site - 2) & 0xFFFF), struct.pack('>Hh', 0x6100, stub - site - 2),
                  'hitbox: player/bomb test -> wrapper')
    if MARKER:
        patch(rom, 0x5CA0, '6100 C5C0 302E 001E', struct.pack('>HI', 0x4EB9, a.labels['mk_draw']) + b'\x4e\x71', 'hitbox marker: after the ship sprite')
        patch(rom, 0x51CC, '7201 6100 D148', struct.pack('>HI', 0x4EB9, a.labels['mk_death']), 'hitbox marker: cleared when the ship explodes')
    if CHIPS_PER_LEVEL != 5:
        assert 1 <= CHIPS_PER_LEVEL <= 7
        patch(rom, 0x6AF8, '41F9 0008 1D2C 7205', jsr_nop(a.labels['cp_6af8'], 8), 'P chips per level (chip handler)')
        patch(rom, 0x68C8, '0C79 0004 0008 1D2C', jsr_nop(a.labels['cp_68c8'], 8), 'P item: "next chip levels up" sprite when chips == per-level - 1')
        patch(rom, 0x51E8, '41F9 0008 1D2C 0C50 0005', jsr_nop(a.labels['cp_51e8'], 10), 'P chips per level (death: full counter cleared)')
    if MENU:
        patch(rom, 0xF46, '7013 4BF9 0008 1B80 0C55 0002 6502 7014 6100 1C5A',
              struct.pack('>HIH', 0x4EB9, a.labels['mn_who'], 0x600C) +
            (struct.pack('>HIHI', 0x4EF9, a.labels['hb_boxbox'], 0x4EF9, a.labels['hb_point']) if HITBOX else b'\x4e\x71' * 6),
            'title menu: no ONE PLAYER line over it (+ hitbox jmp stubs at $F4E/$F54)')
        if MUSIC:
            patch(rom, 0x2ED2, '0839 0007 0008 1CFD 6714', struct.pack('>HIHH', 0x4EB9, a.labels['mu_gate'], 0x6716, 0x4E71),
                  'music player: no demo sounds while the MUSIC page is open')
            patch(rom, 0x2F28, '33FC 00FE 0008 1B96', struct.pack('>HIH', 0x4EF9, a.labels['mu_off'], 0x4E71),
                  'music player: the demo cycle does not stop the track')
        if PAUSE:
            patch(rom, 0x17C, '6100 2DC2 6100 167E', jsr_nop(a.labels['irq_col'], 8), 'pause: no collisions while paused (vblank IRQ)')
            patch(rom, 0x21E, '0839 0007 0008 1CFD 660A 0839 0006 0018 0009 66F6',
                  struct.pack('>HIH', 0x4EB9, a.labels['pause_hook'], 0x6000 | (0x232 - 0x226)) + b'\x4e\x71' * 6, 'pause: Start in play (DIP pause kept)')
        if TRAIN:
            patch(rom, 0x1034, '42B9 0008 1D1A', struct.pack('>HI', 0x4EB9, a.labels['tr_prog']), 'training: start progress')
            patch(rom, 0x38E, '2039 0008 19DE', struct.pack('>HI', 0x4EB9, a.labels['tr_hs']), 'training: no high score')
            patch(rom, 0xB38, '33FC AAAA 0008 1CE0', jsr_nop(a.labels['tr_over'], 8), 'training: game over -> title (no continue / name entry)')
            patch(rom, 0x59A8, '7001 33C0 0008 1D30', jsr_nop(a.labels['tr_music'], 8), 'training: first-spawn music = the stage track')
            patch(rom, 0x597A, '08F9 0000 0008 1D2F', jsr_nop(a.labels['tr_first'], 8), 'training: first spawn like a respawn (no launcher, no BRAVE MAN)')
            patch(rom, 0x5AE4, '6100 CD60 3010', struct.pack('>HI', 0x4EB9, a.labels['tr_input']), 'training: B off after a hold restart')
        if SCORES:
            patch(rom, 0x9B8, '6100 02D8 6100 2236', jsr_nop(a.labels['tbl_init'], 8), 'score tables: copy for the other rules')
            patch(rom, 0x26C2, '33FC 0001 0014 0002', jsr_nop(a.labels['deco_wait'], 8), 'score table: AJAX REV. styling (frame wait)')
        patch(rom, 0x2C58, '303C 3064 223C 7002 15D0', struct.pack('>HI', 0x4EF9, a.labels['logo_wrap']) + b'\x4e\x71' * 2, 'title logo: AJAX REV. under it')
        patch(rom, 0xF66, '3039 0008 1B7E', struct.pack('>HI', 0x4EB9, a.labels['menu_frz']), 'title menu: push-start screen reads Start')
    if SHIP_SPEED:
        # the speed itself is forced every frame from the marker hook (OPTIONS: SHIP SPEED)
        patch(rom, 0x6ADE, '302D 0034 0C40 0021', jsr_nop(a.labels['sc_6ade'], 8), 'S chip: always the 5000 bonus')
    if BOMB_GUARD:
        assert HITBOX, 'bomb invincibility lives in the hitbox wrappers (hb_safe)'
        patch(rom, 0x65DA, '08AD 0007 0018', struct.pack('>HI', 0x4EB9, a.labels['bg_launch']), 'bomb: launch keeps player collision on (pickups); hb_safe ignores hits')
        patch(rom, 0x6714, '08ED 0007 0018', struct.pack('>HI', 0x4EB9, a.labels['bg_6714']), 'bomb: player collision stays off after the launch')
        # $662C cmpi.w #$40,d1 / $6630 bcs $6640 / $6632 clr.w 24(a6) -> jsr bomb_end / bcs $6640 / nop
        patch(rom, 0x662C, '0C41 0040 650E 426E 0018', struct.pack('>HIHH', 0x4EB9, a.labels['bomb_end'], 0x650C, 0x4E71), 'bomb: lifetime test + collision back on when it ends')
        patch(rom, 0x6624, '322E 001A 526E 001A', struct.pack('>HI', 0x4EB9, a.labels['bomb_tick']) + b'\x4e\x71', 'bomb: cancel enemy bullets every frame')
    if BONUS_PCT or BASE_PCT:
        patch(rom, 0x1842, '0055 4400 526E 0012', struct.pack('>HI', 0x4EB9, a.labels['bonus']) + b'\x4e\x71', 'weapon bonus: shot hits a big enemy')
    if BLUE_BOSS_HP != 100:
        patch(rom, 0x85EA, '3D71 0000 001C', struct.pack('>HI', 0x4EB9, a.labels['bosshp']), 'bosses vs blue: HP %')
    if DROPS:
        patch(rom, 0x6EF8, '2079 0008 18B2', struct.pack('>HI', 0x4EF9, a.labels['drop']), 'item drops: next carrier item')
    if BOMB_FRAMES != 0x40 and not BOMB_GUARD:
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

def mra(orig, new, extra=()):
    recs = diff_runs(orig, new, maxlen=1024)   # MiSTer patch elements: 68000 addresses (the core's
                                               # program image is big-endian, b65_11 at even bytes)
    recs += list(extra)                        # sprite-ROM patches, already at romdata offsets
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
    # sprite ROMs: new tiles (marker)
    gnames = gfx.CHIPS
    gorig = load_chips(src, gnames)
    gnew = {n: bytearray(d) for n, d in gorig.items()}
    if MARKER:
        for n in gnames:   # the tiles must be blank in the original
            assert not any(gorig[n][MARKER_TILE * 8:(MARKER_TILE + 20) * 8]), n
        marker_tiles(gnew)
    gextra = []
    for k, n in enumerate(gnames):
        open(os.path.join(out, n), 'wb').write(gnew[n])   # MAME test set
    il_o = bytes(b for q in zip(*(gorig[n] for n in gnames)) for b in q)
    il_n = bytes(b for q in zip(*(gnew[n] for n in gnames)) for b in q)
    for at, data in diff_runs(il_o, il_n, maxlen=1024):
        gextra.append((GFX2_BASE + at, data))
    open(os.path.join(out, MRA_FILE), 'w').write(mra(orig, new, gextra))
    mame_script(out, orig, new, gorig, gnew)

    for at, note, _n in HOOKS: print('%06X  %s' % (at, note))
    print('b65_11.7k %08X   b65_10.7l %08X   program (512 KB) %08X' % (zlib.crc32(ev), zlib.crc32(od), zlib.crc32(new)))

# Stock MAME (truxton set): the plugin mame/ajaxrev patches the loaded regions in memory at reset and serves
# the expansion through a read tap, so truxton.zip stays untouched (no checksum warning). Its data files are
# made here from the same build as the .mra; the MiSTer outputs do not depend on any of this.
MAME_SPRITES = {'b65_04.20c': 0x00000, 'b65_03.20b': 0x00001, 'b65_02.20ab': 0x40000, 'b65_01.20a': 0x40001}  # :sprites, every 2nd byte

def mame_script(out, orig, new, gorig, gnew):
    diffs = {'maincpu': {i: new[i] for i in range(0x40000) if new[i] != orig[i]}, 'sprites': {}}
    for n, base in MAME_SPRITES.items():
        diffs['sprites'].update({base + 2 * i: b for i, (a, b) in enumerate(zip(gorig[n], gnew[n])) if a != b})
    lines = []
    for rn, d in diffs.items():
        ks = sorted(d); i = 0
        while i < len(ks):
            j = i
            while j + 1 < len(ks) and ks[j + 1] == ks[j] + 1 and j - i < 60: j += 1
            lines.append('%s %X %s' % (rn, ks[i], ''.join('%02X' % d[k] for k in ks[i:j + 1]))); i = j + 1
    plug = os.path.join(out, 'mame', 'ajaxrev'); os.makedirs(plug, exist_ok=True)   # MAME plugin folder
    open(os.path.join(plug, 'tatsujin_ajax_rev_patch.txt'), 'w').write('\n'.join(lines) + '\n')
    open(os.path.join(plug, 'tatsujin_ajax_rev_hi.bin'), 'wb').write(bytes(new[0x40000:PROG_SIZE]))
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mame')
    for f in ('ajaxrev/plugin.json', 'ajaxrev/init.lua', 'README.txt'):
        open(os.path.join(out, 'mame', f), 'wb').write(open(os.path.join(here, f), 'rb').read())

if __name__ == '__main__':
    main()
