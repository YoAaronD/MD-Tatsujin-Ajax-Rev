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
HIT_R       = 7                          # hitbox = disc of radius 7 px (14 px across), exactly the drawn marker
# Banking: the dome (marker rings + hitbox) narrows to an oval of these horizontal radii at slight / full bank;
# the core and glow never change. 6.0/5.0 = 14 -> 12 -> 10 px wide (playtester's pick, "stronger");
# 6.5/6.0 = 14 -> 12 -> 12 ("gentle").
BANK_OVAL   = tuple(float(x) for x in os.environ.get('BANK_OVAL', '6.0,5.0').split(','))
HIT_MASK    = opt('HIT_MASK', True)      # pixel-table hitbox; the game's rectangle test is only a pre-filter
HITBOX      = (HIT_R + 1,) * 4 if HIT_MASK else (5, 5, 5, 5)   # pre-filter rectangle, 1 px larger than the disc
# history: 4x4, 6x6, 10x10 square (checkpoint/10x10-core-marker), now a 14 px disc; original ~22x23
SHOW_HITBOX = opt('SHOW_HITBOX', True)  # Redux: hitbox marker (glowing core, grey ring, black outline) painted on the ship
SHIP_GFX    = 0x61540                   # ship tilt frames: $61540 + word[$2052 + tilt*4], 16 tiles (32x32) each
SHIP_FRAMES = (0x0000, 0x7120, 0x7320)   # level, tilt 1, tilt 2 (tilt counter only reaches $14, so the 4th table entry is never used)
SHIP_COPY   = 0x090000                  # expansion copy of $61540-$61540+$7800 with the marker painted in
START_BOMBS = opt('START_BOMBS', 3)     # original 3 (also used on continue); first Redux builds: 4
BASE_SPEED  = opt('BASE_SPEED', 0x11)   # ship speed at spawn; original $0D. One speed chip: x8/6 -> $11
                                        # (chips then go $16, $1D, $26 = same cap, one chip sooner)
BOMB_FRAMES = opt('BOMB_FRAMES', 0x36)  # bomb blast duration; original $30 (48); first Redux builds $3C (60)
CHIPS_PER_LEVEL = opt('CHIPS_PER_LEVEL', 3)   # original 5 (first Redux builds: 1, then 2; 3 chosen after trial)
CHIP_DROP_HALF  = opt('CHIP_DROP_HALF', True) # chip carriers drop a chip every other time
BLUE_BONUS  = opt('BLUE_BONUS', 4)      # blue: +1 hit per N hits in BLUE_BONUS_MODE (4 = +25%, 2 = +50%, 0 = off)
BLUE_BONUS_MODE = opt('BLUE_BONUS_MODE', 'focus')  # when blue's +1-per-N applies: 'focus' (A) or 'rapid' (C)
BLUE_BOSS_HP = opt('BLUE_BOSS_HP', 85)  # bosses' HP against blue, % of the original (blue gets 6-11x red's boss HP)
                                         # in the original (mdsim: 119 hits/s on the stage 1 boss vs 55-60 for maxed red/green)
BOOSTER     = opt('BOOSTER', True)      # the exhaust flame destroys/damages enemies behind the ship (approved after trial)
FOCUS       = opt('FOCUS', True)        # A = focus shot: C's fire rate, fixed slow movement, red/green +25% damage
FOCUS_SPEED = opt('FOCUS_SPEED', 0x0D)  # focus movement speed (13, playtester's pick 2026-11-30 after playing 10 and 13) (ship speeds: $0D original start, $11 Redux start,
                                         # $16, $1D, $26 with chips).
RANK_HUD = opt('RANK_HUD', True)   # Redux rules: HUD shows ROUND / STAGE / RANK(nn) on rows 3-5
GREEN_BONUS = opt('GREEN_BONUS', 'rapid')  # green's +25%: 'rapid' (C, narrow shot at speed) or 'focus' (A)
TRAIN_SPEED = opt('TRAIN_SPEED', True)  # approved 2026-12-03: Training gets a SPEED row under POWER (Ajax rules; '-' and skipped under ORIGINAL); EXIT row goes, B backs out
VALUE_LR = opt('VALUE_LR', True)   # approved 2026-12-04: Left/Right change values; Start/A/C only act (Options, pause TEMPO, music MODE/TEMPO). Training's start-from-any-row kept
START_HOLD = opt('START_HOLD', 40)  # frames the black screen is held after the start sound (with START_SFX)
START_SFX_TRAIN = opt('START_SFX_TRAIN', True)   # approved 2026-12-04: the start sound (and hold) for Training starts too
START_SFX = opt('START_SFX', 13)    # approved 2026-12-04: sound id played when the difficulty is picked (Ajax rules, not Training); 13 = $0D, the power-level-up sound. 0 = off
FOCUS_OVERRIDE = opt('FOCUS_OVERRIDE', True)  # approved 2026-12-03: A focuses even while C is held (hold C, tap A, as in modern STGs). Off: C wins
FOCUS_BONUS = opt('FOCUS_BONUS', True)  # red/green: 1 extra hit per 4 while focusing
BLUE_FOCUS_PENALTY = opt('BLUE_FOCUS_PENALTY', False)  # blue: 1 hit in 5 dropped while focusing (rapid > focus, Mushi 1.5 nod)
SMART_DROPS = opt('SMART_DROPS', True)  # Redux: a carrier's item you can't use becomes one you can (speed at top / P at full stock -> bomb, own-colour weapon -> P chip)
SMART_GENTLE = opt('SMART_GENTLE', True)  # with SMART_DROPS: only own-colour weapon -> P chip (when a P chip is still usable); no bombs
CHIP_PATTERN = opt('CHIP_PATTERN', '10110')  # with CHIP_DROP_HALF: which P-chip carriers drop, repeating (1 = drop, 0 = skip). '10' = every other; '10110' = 3 of 5
CHIP_GAP_ITEM = opt('CHIP_GAP_ITEM', 12)    # with CHIP_DROP_HALF: what the skipped P-chip carriers drop instead (0 = nothing, 12 = speed chip)
CHIP_FULL_BONUS = opt('CHIP_FULL_BONUS', True)  # P chip with a full stock -> the game's 5000 bonus ($3B74)
CHIP_STORE_CAP = opt('CHIP_STORE_CAP', 0)  # most P chips kept in stock once maxed; 0 = no cap (playtester: no reason to cap; was 6)
MENU_BUTTONS = opt('MENU_BUTTONS', True)  # approved 2026-12-03; menus: A or C confirm like Start; B goes back (pause: resume). Off = Start only
SPEED_OPTION = opt('SPEED_OPTION', True)  # Redux: Options SHIP SPEED 1-5 sets a fixed ship speed; S chips are point items (5000)
SPEED_LEVELS = (0x0D, 0x11, 0x16, 0x1D, 0x26)   # 13 17 22 29 38: the original's five speed levels
SPEED_DEFAULT = opt('SPEED_DEFAULT', 3)    # level shown as the default (1-5)
SPEED_TOP   = opt('SPEED_TOP', 0x1D)     # Redux top speed: $1D = 29 (playtester's pick over 33 and the original 38); 0 = original
SPEED_DOWN  = opt('SPEED_DOWN', False)  # off: the focus shot replaces it (was: Down + speed chip = one step slower)   # hold Down while collecting a speed chip (kept after trial)
                                        # to drop one speed step instead (at base speed: no change)
PAUSE_FIX   = opt('PAUSE_FIX', True)    # no collisions while paused (original: a bomb kept hitting during pause)
BOOST_KILL_HP = 72        # air enemies with max HP <= this die on touching the flame (stage 1: 18/30/48/72)
BOOST_EVERY = 3           # tougher enemies take 1 hit every N frames (3 -> 20/s, about green's max rate)
BOOST_BOX   = (14, 6, 4)  # flame box: centre px behind the ship centre, half-height px, half-width px
BOOST_MIN_BEHIND = 8      # an enemy's centre must be at least this far behind the ship (= where the flame starts)

ROM_SIZE = 0x100000   # expanded from 512 KB to 1 MB; the game never reads above $7FFFF
FREE     = 0x080000   # all new code and data live in the expansion
FREE_END = ROM_SIZE
# (also verified free, unused for now: $A7E6-$AAE7, 770 bytes of $FF before the Z80 driver)
RAM_CHIPTOG = 0xFF1C00   # free RAM: nothing references $FF1BD8 and up (cleared at boot)
RAM_BLUEACC = 0xFF1C01
RAM_BTICK = 0xFF1C03     # booster slow-damage frame counter
RAM_BOOSTOBJ = 0xFF1C20  # 32-byte fake object holding the flame's box (status word at +24)
RAM_PAUSED = 0xFF1C04    # set while the game is paused (PAUSE_FIX)
RAM_MENUSEL = 0xFF1C05   # title menu cursor
RAM_OPTSEL = 0xFF1C06    # options screen cursor
RAM_HIDEHB = 0xFF1C07    # 1 = hide the hitbox marker (Options)
RAM_NOBOOST = 0xFF1C08   # 1 = booster flame off (Options)
RAM_TRSEL = 0xFF1C09     # training screen cursor
RAM_TRSTG = 0xFF1C0A     # training: stage 0-4
RAM_TRPNT = 0xFF1C0B     # training: respawn point index within the stage
RAM_TRWPN = 0xFF1C0C     # training: weapon 0 red / 1 green / 2 blue
RAM_TRPWR = 0xFF1C0D     # training: power 0-2 (2 = max)
RAM_TRAIN = 0xFF1C0E     # 1 = the next game start is a training start
RAM_TRSPAWN = 0xFF1C0F   # 1 = apply the training weapon on the next spawn
RAM_TEMPO = 0xFF1C10     # 0 = music at 50 Hz tempo (default), 1 = original NTSC speed (20% fast)
RAM_TEMPOFX = 0xFF1C11   # 1 = the Z80 is currently skipping 1 tick in 6 (NTSC and RAM_TEMPO = 0)
RAM_MUSEL = 0xFF1C12     # music screen cursor
RAM_MUTRK = 0xFF1C13     # music: selected / playing track index
RAM_MUALL = 0xFF1C14     # music: 0 = play one, 1 = play all in turn
RAM_MUPLAY = 0xFF1C15    # music: 1 while a track started from the player is playing
RAM_MUCNT = 0xFF1C16     # music: word, play-all progress (tempo-weighted)
RAM_INTRAIN = 0xFF1C18   # 1 while a game started from Training is running (cleared on menu entry)
RAM_RSCNT = 0xFF1C19     # frames A+B+C+Start has been held in the pause loop (training restart)
RAM_TRSP = 0xFF1C1A      # long: stack pointer at the training game's start (restart returns to it)
RAM_RSBUF = 0xFF1C40     # 40 bytes: sidebar rows saved under the restart countdown
RAM_PMSEL = 0xFF1D80     # pause menu cursor
RAM_PRESTART = 0xFF1D81  # 1 = the next game start is a pause-menu stage restart (from zero)
RAM_PRSTG = 0xFF1D82
RAM_BFACC = 0xFF1D83     # blue focus penalty counter     # stage index for that restart
RAM_PMRB = 0xFF1D84      # word: plane A row of the menu's first screen row
RAM_PMCB = 0xFF1D86      # word: plane A column of the menu's first screen column
RAM_PMPAL = 0xFF1D88     # 48 words: palette lines 1-3 saved while dimmed
RAM_PMSAVE = 0xFF1E00    # 200 words: plane A cells under the menu (10 rows x 20 columns)
RAM_PMTILE = 0xFF2000    # 20 tiles: borrowed VRAM tiles (letters, countdown digits)
RAM_RANKSHOW = 0xFF1C70  # rank value currently drawn on the HUD ($FF = redraw)
RAM_STARTSFX = 0xFF1C73  # 1 = the start sound played: hold the black screen START_HOLD frames
RAM_TRSPD = 0xFF1C72     # training SPEED: level 0-4 (copied from Options when Training opens)
RAM_SPEEDSEL = 0xFF1C71  # Options SHIP SPEED: (level - default) mod 5, so 0 after power-on = default
RAM_WARM = 0xFF1CF0      # long: WARM_MAGIC = the next boot comes from the pause menu's TITLE
WARM_MAGIC = 0x52445857  # 'RDXW'
RAM_FOCACC = 0xFF1C1F    # focus damage accumulator (1 extra hit per 4)
RAM_BLOCKB = 0xFF1C1E    # 1 = ignore B (bomb) until it is released (set by the training restart)
RAM_RSTILE = 0xFF1C80    # 256 bytes: VRAM tiles borrowed for the countdown's letters
RAM_ORIGINAL = 0xFF1C02  # 0 = Redux (default after power-on), nonzero = Original rules
# ------------------------------------------

# ---------------- title menu text ----------------
def text_tiles(t):
    out = []
    for ch in t:
        if ch == ' ': out.append(0x83E4)
        elif 'A' <= ch <= 'Z': out.append(0x03E6 + ord(ch) - 65)
        elif '0' <= ch <= '9': out.append(0x83B4 + ord(ch) - 48)
        elif ch == '(': out.append(0x83CD)
        elif ch == ')': out.append(0x83CE)
        elif ch == '.': out.append(0x0402)
        elif ch == '-': out.append(0x8000 | DASH_TILE)   # written into VRAM when Training opens
        else: raise ValueError(ch)
    return out
def text_line(row, t, col=7, width=26):   # plane B is scrolled 40 px on the title: visible columns 5..34
    """Descriptor for the game's text routine $8062: VRAM address, nametable words, $FFFF (plane B)."""
    t = t.ljust(width)[:width]
    return [0x2000 + row * 128 + col * 2] + text_tiles(t) + [0xFFFF]
MENU_ITEMS = ['GAME START', 'TRAINING', 'MUSIC', 'OPTIONS']
MENU_ROWS = [14, 16, 18, 20]
def menu_line(i, sel):
    n = MENU_ITEMS[i]
    return text_line(MENU_ROWS[i], ' ' * 8 + ('(' + n + ')' if sel else ' ' + n + ' '))
SUBTITLE = opt('SUBTITLE', 'AJAX REV.')   # release name on the title screen (row 13, right-aligned under the logo, title screen only; "" = none)
RULES_NAME = opt('RULES_NAME', SUBTITLE or 'REDUX')   # the new ruleset is named after the release (RULES rows in Options and Training)
OPT_ROWS = [('RULES', (RULES_NAME, 'ORIGINAL')), ('HITBOX', ('SHOW', 'HIDE')),
            ('MUSIC TEMPO', ('50HZ', '60HZ')), ('EXIT', None)]   # booster: always on in Redux (no option)
OPT_Y = [14, 16, 18, 20]
SPEED_ROW = None
if SPEED_OPTION:                     # SHIP SPEED goes before EXIT; the copyright lines make room (cleared while open)
    SPEED_ROW = 2                    # under HITBOX (playtester)
    OPT_ROWS.insert(2, ('SHIP SPEED', tuple(str((v + SPEED_DEFAULT - 1) % 5 + 1) for v in range(5))))
    OPT_Y = [14, 16, 18, 20, 22]
OPT_NV = 5 if SPEED_OPTION else 2
N_OPT = len(OPT_ROWS)
def opt_line(i, val, sel):
    lab, vals = OPT_ROWS[i]
    body = lab.ljust(13) + (vals[val] if vals else '')
    body = body.rstrip()
    return text_line(OPT_Y[i], ' ' + ('(' + body + ')' if sel else ' ' + body + ' '))

# ---------------- training mode ----------------
def rewind_table(rom):
    """$1A82: groups of (offset, positions..., $FFFF); five groups (-4,-3,-2,0,+1). Others rewind by 1."""
    a = 0x1A82; off = {}
    for _ in range(5):
        delta = struct.unpack('>h', rom[a:a+2])[0]; a += 2
        while True:
            v = struct.unpack('>H', rom[a:a+2])[0]; a += 2
            if v == 0xFFFF: break
            off[v] = delta
    return off
TR_STARTS = (0x00, 0x14, 0x2A, 0x3D, 0x50)   # stage 1 counts from the game's own start position
TR_BOSSES = (0x10, 0x26, 0x39, 0x4C, 0x63)
def training_points(rom):
    """Per stage: the positions the game itself respawns you at, up to the boss restart (last = BOSS).
    Each entry: (position to store before the stage build, target position, music id)."""
    off = rewind_table(rom); rw = lambda q: q + off.get(q, -1)
    tab = [struct.unpack('>HHH', rom[0x1A46 + i*6:0x1A4C + i*6]) for i in range(10)]
    out = []
    for st, bo in zip(TR_STARTS, TR_BOSSES):
        last = rw(bo); pts = []
        for t in sorted({rw(q) for q in range(0, 0x70)}):
            if st <= t <= last and not 0 < t < 2:   # stage 1: the game start, then from the stage proper
                q = min(q for q in range(0, 0x70) if rw(q) == t)
                mus = 1
                for pos, area, m in tab:
                    if pos <= t: mus = m
                pts.append((q, t, mus))
        out.append(pts)
    return out
TR_ROWS = [14, 16, 18, 20, 22, 24, 26]
TR_LABELS = ['STAGE', 'POINT', 'WEAPON', 'POWER', 'RULES', 'START', 'EXIT']
TR_VALUES = [[str(i) for i in range(1, 6)], ['%02d' % i for i in range(1, 21)] + ['BOSS'],
             ['RED', 'GREEN', 'BLUE'], ['1', '2', '3'], [RULES_NAME, 'ORIGINAL']]
TR_MAX = [5, 20, 3, 3, 2]
TR_VADDR_NAMES = ['RAM_TRSTG', 'RAM_TRPNT', 'RAM_TRWPN', 'RAM_TRPWR', 'RAM_ORIGINAL']
DASH_TILE = 0x083                      # a never-written tile (the pause menu borrows it in play, not on the title)
if TRAIN_SPEED:                        # SPEED under POWER; no EXIT row (B backs out)
    assert MENU_BUTTONS and SPEED_OPTION, 'TRAIN_SPEED needs MENU_BUTTONS (B = back) and SPEED_OPTION'
    TR_LABELS = ['STAGE', 'POINT', 'WEAPON', 'POWER', 'SPEED', 'RULES', 'START']
    TR_VALUES.insert(4, ['1', '2', '3', '4', '5', '-'])   # '-' = ORIGINAL rules (the original's own speed)
    TR_MAX.insert(4, 5)
    TR_VADDR_NAMES.insert(4, 'RAM_TRSPD')
TR_NV = len(TR_VALUES)                 # rows with a value; the rest are START (and EXIT)
def tr_label(i, sel):
    lab = TR_LABELS[i]
    if i >= TR_NV: return text_line(TR_ROWS[i], ('  (' + lab + ')') if sel else '   ' + lab)
    return text_line(TR_ROWS[i], ('  (' if sel else '   ') + lab, width=13)
def tr_value(i, v, sel):
    return text_line(TR_ROWS[i], TR_VALUES[i][v] + (')' if sel else ''), col=20, width=13)

# ---------------- music player ----------------
# (sound id, name, play-all length in 60 Hz driver ticks). Loops: intro + 2 loops; jingles: last note + 1.5 s.
# Measured in mdsim from the YM key-on / frequency stream (loop = smallest exact repeat).
MU_TRACKS = [(0x01, 'STAGE 1', 1 + 2 * 2432), (0x02, 'STAGE 2', 1 + 2 * 3008), (0x05, 'STAGE 3', 1 + 2 * 2048),
             (0x04, 'STAGE 4', 10 + 2 * 2592), (0x03, 'STAGE 5', 4 + 2 * 2816), (0x06, 'BOSS', 129 + 2 * 1792),
             (0x1B, 'MISS', 266 + 90), (0x1D, 'GAME OVER', 136 + 90), (0x21, 'CONTINUE', 1269 + 90),
             (0x1E, 'ENDING', 1665 + 2 * 1664), (0x1C, 'LAUNCH', 768 + 90)]
MU_NAMES = opt('MU_NAMES', False)      # trial: official names (Toaplan Game Music Scene One / PC Engine pack) in album order,
if MU_NAMES:                           # as on the arcade version; MISS (no official name) last
    _mu = {t[0]: t for t in MU_TRACKS}
    MU_TRACKS = [(i, n, _mu[i][2]) for i, n in ((0x1C, 'BRAVE MAN'), (0x01, 'FAR AWAY'), (0x02, 'SALLY'), (0x05, 'HOPE'),
                 (0x04, 'FRIEND'), (0x03, 'UNKNOWN'), (0x06, 'CRISIS'), (0x1D, 'RECOLLECTION'), (0x1E, 'DOWN FALL'),
                 (0x21, 'AGAIN'), (0x1B, 'MISS'))]
MU_ROWS = [14, 16, 18, 20, 22, 24]
MU_LABELS = ['TRACK', 'MODE', 'TEMPO', 'PLAY', 'STOP', 'EXIT']
MU_VALUES = [[t[1] for t in MU_TRACKS], ['ONE', 'ALL'], ['50HZ', '60HZ']]
def mu_label(i, sel):
    lab = MU_LABELS[i]
    if i >= 3: return text_line(MU_ROWS[i], ('  (' + lab + ')') if sel else '   ' + lab)
    return text_line(MU_ROWS[i], ('  (' if sel else '   ') + lab, width=13)
def mu_value(i, v, sel):
    return text_line(MU_ROWS[i], MU_VALUES[i][v] + (')' if sel else ''), col=20, width=13)

# Z80 tick handler at Z80 $1760 (free, never written at runtime); $0038 jumps here. Flag $17FF, counter $17FE.
# On 5 ticks in 6 it runs the driver as before. On the 6th (flag set) it runs only the effect channel blocks of
# both sequencers (FM: 6 blocks at $1E22 -> $0BCC; PSG: 3 blocks at $1EE2 -> $0FA2), so music runs at 50 Hz
# tempo and effects keep their 60 Hz speed. Block byte +$1F is the sound-data entry index: music entries are
# $01-$32 (stages, boss), $49-$65 (miss, launch, game over, secret), $68-$6F (continue); effects are the rest.
def z80_tick():
    org = 0x1760; b = bytearray(); lab = {}; fix = []
    def e(*x): b.extend(x)
    def L(n): lab[n] = org + len(b)
    def jr(op, n): e(op, 0); fix.append((len(b) - 1, n))
    def w(v): e(v & 0xFF, v >> 8)
    TAB = 0x17E0
    e(0xCD); w(0x0AE9); e(0xCD); w(0x092E)                  # key on/off, mailbox (every tick)
    e(0x3A); w(0x17FF); e(0xB7); jr(0x28, 'run')            # ld a,(flag) / or a / jr z,run
    e(0x21); w(0x17FE); e(0x34, 0x7E, 0xFE, 6); jr(0x38, 'run')   # inc counter / cp 6 / jr c,run
    e(0x36, 0)                                              # ld (hl),0
    for base, n, call, use_hl, tag in ((0x1E22, 6, 0x0BCC, False, 'f'), (0x1EE2, 3, 0x0FA2, True, 'p')):
        e(0xDD, 0x21); w(base); e(0x06, n)                  # ld ix,base / ld b,n
        L(tag + 'l'); e(0xC5)                               # push bc
        e(0xDD, 0x7E, 0x1F); e(0xCD); fix.append((len(b), 'ismus')); w(0); jr(0x20, tag + 'n')   # music: skip
        if use_hl: e(0xDD, 0xE5, 0xE1, 0x23, 0x7E)         # push ix / pop hl / inc hl / ld a,(hl)  (as $0F89)
        else: e(0xDD, 0x7E, 0x01)                           # ld a,(ix+1)                            (as $0BB5)
        e(0x07, 0xDC); w(call)                              # rlca / call c,channel
        L(tag + 'n'); e(0x11); w(0x20); e(0xDD, 0x19, 0xC1); jr(0x10, tag + 'l')   # next block / djnz
    jr(0x18, 'out')
    L('run'); e(0xCD); w(0x0BB5); e(0xCD); w(0x0F89)        # full sequencers
    L('out'); e(0xCD); w(0x0AFB); e(0xED, 0x4D)             # register output / reti
    L('ismus')                                              # a = entry index -> NZ if music
    e(0x5F, 0x0F, 0x0F, 0x0F, 0xE6, 0x1F, 0x21); w(TAB); e(0x85, 0x6F, 0x4E, 0x7B, 0xE6, 7)
    jr(0x28, 'im2'); e(0x47); L('im1'); e(0xCB, 0x09); jr(0x10, 'im1')
    L('im2'); e(0xCB, 0x41, 0xC9)
    for off, n in fix:
        if isinstance(n, str) and off + 2 <= len(b) and b[off - 1] == 0xCD:
            b[off:off + 2] = lab[n].to_bytes(2, 'little'); continue
        d = lab[n] - (org + off + 1); assert -128 <= d <= 127; b[off] = d & 0xFF
    assert org + len(b) <= TAB, hex(org + len(b))
    music = set(range(0x01, 0x33)) | set(range(0x49, 0x66)) | set(range(0x68, 0x70))
    tab = bytes(sum(1 << k for k in range(8) if i * 8 + k in music) for i in range(16))
    return bytes(b), tab
Z80_DRV = 0xAAE8
Z80_TICK, Z80_MUSTAB = z80_tick()

def in_dome(col, row, rx):
    return ((col + 0.5) / rx) ** 2 + ((row + 0.5) / HIT_R) ** 2 < 1
def hit_mask(rx=HIT_R):
    """14 words, one per pixel row -7..6 (screen order, top = ahead); bit c = column c-7. Same shape as the marker."""
    words = []
    for row in range(-HIT_R, HIT_R):
        w = 0
        for col in range(-HIT_R, HIT_R):
            if in_dome(col, row, rx): w |= 1 << (col + HIT_R)
        words.append(w)
    return words
def dome_marker(rx):
    """{(col,row): colour}: core 1 and glow 2 by distance (never change); rings 5/12/15 follow the dome's edge.
    Level (rx = HIT_R) is the original disc marker; ovals use 1-pixel erosion layers of the oval."""
    out = {}
    for row in range(-HIT_R, HIT_R):
        for col in range(-HIT_R, HIT_R):
            r = ((col + 0.5) ** 2 + (row + 0.5) ** 2) ** 0.5
            if r <= 2.0: out[(col, row)] = 1
            elif r <= 3.4: out[(col, row)] = 2
    if rx == HIT_R:
        for row in range(-HIT_R, HIT_R):
            for col in range(-HIT_R, HIT_R):
                r = ((col + 0.5) ** 2 + (row + 0.5) ** 2) ** 0.5
                if (col, row) in out: continue
                if HIT_R - 3 <= r < HIT_R - 2: out[(col, row)] = 5
                elif HIT_R - 2 <= r < HIT_R - 1: out[(col, row)] = 12
                elif HIT_R - 1 <= r < HIT_R: out[(col, row)] = 15
        return out
    S = {(c, r) for r in range(-HIT_R, HIT_R) for c in range(-HIT_R, HIT_R) if in_dome(c, r, rx)}
    erode = lambda T: {p for p in T if all((p[0] + dx, p[1] + dy) in T for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))}
    e1 = erode(S); e2 = erode(e1); e3 = erode(e2)
    for p in S:
        if p in out: continue
        if p not in e1: out[p] = 15
        elif p not in e2: out[p] = 12
        elif p not in e3: out[p] = 5
    return out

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
    def bcc_w(self, op, lab):  # 16-bit displacement branch
        self.w(op << 8); self.fix.append(('w', len(self.b), lab)); self.w(0)
    def dbf(self, reg, lab):   # dbf dN,label
        self.w(0x51C8 | reg); self.fix.append(('w', len(self.b), lab)); self.w(0)
    def done(self):
        for kind, off, lab in self.fix:
            if kind == 'l':
                self.b[off:off+4] = struct.pack('>I', self.labels[lab]); continue
            if kind == 'w':
                disp = self.labels[lab] - (self.org + off)
                assert -32768 <= disp <= 32767; self.b[off:off+2] = struct.pack('>h', disp); continue
            disp = self.labels[lab] - (self.org + off + 2)
            assert -128 <= disp <= 127 and disp != 0, (lab, disp)
            self.b[off+1] = disp & 0xFF
        return bytes(self.b)

BNE, BEQ, BCS, BRA, BCC, BHI = 0x66, 0x67, 0x65, 0x60, 0x64, 0x62
a = Asm(FREE)

def if_original(lab, wide=False):   # tst.b (RAM_ORIGINAL).l / bne lab
    a.w(0x4A39); a.l(RAM_ORIGINAL); (a.bcc_w if wide else a.bcc_s)(BNE, lab)
def drop_ret_jmp(t):    # leave the hooked caller and continue at t
    a.w(0x588F); a.jmp(t)              # addq.l #4,sp / jmp t
RTS = 0x4E75

# --- spawn: after the template copy ($1BCE), give Redux its small hitbox and base speed
a.L('SPAWNBOX')
a.w(0x5240)                            # addq.w #1,d0        (original)
a.w(0x3D41, 0x001E)                    # move.w d1,30(a6)    (original)
a.w(0x4A39); a.l(RAM_TRSPAWN); a.bcc_s(BEQ, 'sb_nt')   # training start: chosen weapon and power
a.w(0x4239); a.l(RAM_TRSPAWN)
a.w(0x2F02, 0x7400, 0x1439); a.l(RAM_TRWPN)            # move.l d2,-(sp) / moveq #0,d2 / move.b (TRWPN),d2
a.w(0xE74A, 0x3D42, 0x0020, 0x3D42, 0x0022)            # lsl.w #3,d2 / weapon to +32 and +34
a.w(0x1439); a.l(RAM_TRPWR); a.bcc_s(BEQ, 'sb_tp')     # power 1: level 0
a.w(0x3D7C, 0x0001, 0x0024, 0x5302); a.bcc_s(BEQ, 'sb_tp')   # level 1 / subq.b #1,d2
a.w(0x08EE, 0x0004, 0x001B)                            # bset #4,27(a6)   max
a.L('sb_tp'); a.w(0x241F)                              # move.l (sp)+,d2
a.L('sb_nt')
if_original('sb_r', wide=TRAIN_SPEED)
up, dn, lf, rt = (p * 0x80 for p in HITBOX)
a.w(0x2D7C); a.l(up << 16 | dn); a.w(0x0008)   # move.l #up:down,8(a6)
a.w(0x2D7C); a.l(lf << 16 | rt); a.w(0x000C)   # move.l #left:right,12(a6)
if TRAIN_SPEED:                        # a game started from Training: its own SPEED
    a.w(0x4A39); a.l(RAM_INTRAIN); a.bcc_s(BEQ, 'sb_ntr')
    for v in range(5):
        a.w(0x0C39, v); a.l(RAM_TRSPD); a.bcc_s(BNE, 'sb_t%d' % v)
        a.w(0x3D7C, SPEED_LEVELS[v], 0x0034); a.bcc_w(BRA, 'sb_r')
        a.L('sb_t%d' % v)
    a.L('sb_ntr')
if SPEED_OPTION:                       # the chosen fixed speed
    for v in range(5):
        lvl = (v + SPEED_DEFAULT - 1) % 5
        a.w(0x0C39, v); a.l(RAM_SPEEDSEL); a.bcc_s(BNE, 'sb_s%d' % v)
        a.w(0x3D7C, SPEED_LEVELS[lvl], 0x0034); (a.bcc_w if TRAIN_SPEED else a.bcc_s)(BRA, 'sb_r')
        a.L('sb_s%d' % v)
a.w(0x3D7C, BASE_SPEED, 0x0034)        # move.w #BASE_SPEED,52(a6)   speed
a.L('sb_r'); a.w(RTS)

# --- starting bombs ($AB2)
a.L('STARTBOMBS')
a.w(0x33FC, 0x0003); a.l(0xFF0050)     # move.w #3,($FF0050).l (original)
if START_SFX and START_HOLD:           # the start sound played: keep the black screen a little longer
    a.w(0x4A39); a.l(RAM_STARTSFX); a.bcc_s(BEQ, 'bo_nh')
    a.w(0x4239); a.l(RAM_STARTSFX)
    a.w(0x48E7, 0xF0C0, 0x7600 | (START_HOLD - 1))            # movem.l d0-d3/a0-a1,-(sp) / moveq #n-1,d3
    a.L('bo_hw'); a.w(0x7000, 0x4EB9); a.l(0x2D94); a.dbf(3, 'bo_hw')   # one vblank each
    a.w(0x4CDF, 0x030F)                                       # movem.l (sp)+,d0-d3/a0-a1
    a.L('bo_nh')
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
if not CHIP_DROP_HALF:
    a.bcc_s(BRA, 'cd_ok')
if CHIP_DROP_HALF:
    a.w(0x0C42, 0x000D)                # cmpi.w #$D,d2      chip?
    a.bcc_s(BNE, 'cd_ok')
    if_original('cd_ok')
    if CHIP_PATTERN == '10':
        a.w(0x0879, 0x0000); a.l(RAM_CHIPTOG)   # bchg #0,(CHIPTOG).l  Z = old bit was 0
        a.bcc_s(BEQ, 'cd_ok')          # old bit 0: drop this one
    else:                              # step through CHIP_PATTERN (d3/d4 are free: $4162/$4186 reload them)
        mask = sum(1 << i for i, c in enumerate(CHIP_PATTERN) if c == '1')
        a.w(0x7600); a.w(0x1639); a.l(RAM_CHIPTOG)                    # moveq #0,d3 / move.b (CHIPTOG).l,d3
        a.w(0x5239); a.l(RAM_CHIPTOG)                                 # addq.b #1,(CHIPTOG).l
        a.w(0x0C39, len(CHIP_PATTERN)); a.l(RAM_CHIPTOG); a.bcc_s(BCS, 'cd_pt')   # cmpi.b #n,(CHIPTOG).l
        a.w(0x4239); a.l(RAM_CHIPTOG)                                 # clr.b (CHIPTOG).l
        a.L('cd_pt')
        a.w(0x383C, mask, 0x0704); a.bcc_s(BNE, 'cd_ok')              # move.w #mask,d4 / btst d3,d4: 1 = drop
    if CHIP_GAP_ITEM:                  # the skipped one drops another item instead of nothing
        a.w(0x7400 | CHIP_GAP_ITEM, 0x3002); a.bcc_s(BRA, 'cd_ok')   # moveq #item,d2 / move.w d2,d0
a.L('cd_none'); drop_ret_jmp(0x4238)   # original "no item" path
a.L('cd_ok')
if SMART_DROPS:                        # d2 = item type; $4162 overwrites d3, so d3 is free here
    if_original('cd_r')
    top = SPEED_TOP or 0x21            # the speed at which an S chip is "useless" (the game's 5000 case)
    if SMART_GENTLE: a.bcc_s(BRA, 'cd_w')                          # gentle: only the weapon rule
    a.w(0x0C42, 0x000C); a.bcc_s(BNE, 'cd_p')                      # speed chip?
    a.w(0x0C79, top); a.l(0xFF00E4); a.bcc_s(BCS, 'cd_r')          # cmpi.w #top,(speed): below -> keep
    a.bcc_s(BRA, 'cd_bomb')
    a.L('cd_p')
    a.w(0x0C42, 0x000D); a.bcc_s(BNE, 'cd_w')                      # P chip?
    a.w(0x0839, 0x0004); a.l(0xFF00CB); a.bcc_s(BEQ, 'cd_r')       # weapon not maxed -> keep
    if CHIP_STORE_CAP: a.w(0x0C79, CHIP_STORE_CAP); a.l(0xFF003A); a.bcc_s(BCS, 'cd_r')   # stock not full -> keep
    else: a.bcc_s(BRA, 'cd_r')         # no cap: a P chip is always usable
    a.bcc_s(BRA, 'cd_bomb')
    a.L('cd_w')
    a.w(0x3602, 0x0443, 0x0009); a.bcc_s(BCS, 'cd_r')              # move.w d2,d3 / subi.w #9,d3: not a weapon
    a.w(0x0C43, 0x0002); a.bcc_s(0x62, 'cd_r')                     # cmpi.w #2,d3 / bhi
    a.w(0xE74B); a.w(0xB679); a.l(0xFF00D2); a.bcc_s(BNE, 'cd_r')  # lsl.w #3,d3 / cmp.w (weapon),d3: other colour -> keep
    if CHIP_STORE_CAP:
        a.w(0x0839, 0x0004); a.l(0xFF00CB); a.bcc_s(BEQ, 'cd_chip')    # own colour: P chip if it can still be used
        a.w(0x0C79, CHIP_STORE_CAP); a.l(0xFF003A); a.bcc_s(BCS, 'cd_chip')
    else: a.bcc_s(BRA, 'cd_chip')      # no cap: own colour always becomes a P chip
    if SMART_GENTLE: a.bcc_s(BRA, 'cd_r')                          # gentle: P useless too -> keep (5000)
    a.L('cd_bomb')
    a.w(0x0C79, 0x000A); a.l(0xFF0050); a.bcc_s(0x64, 'cd_r')      # bombs already at 10: keep (5000 as before)
    a.w(0x7408); a.bcc_s(BRA, 'cd_set')                            # moveq #8,d2   bomb
    a.L('cd_chip'); a.w(0x740D)                                    # moveq #$D,d2  P chip
    a.L('cd_set'); a.w(0x3002)                                     # move.w d2,d0
a.L('cd_r'); a.w(RTS)                  # -> $4162

# --- blue damage: replaces $48A-$497 (addq #1,18(a6) / cmpi #4,d5 / bne / ori #$8000,d3)
a.L('SHOTHIT')
a.w(0x526E, 0x0012)                    # addq.w #1,18(a6)   hit count this frame
a.w(0x0C45, 0x0004)                    # cmpi.w #4,d5       blue weapon?
a.bcc_s(BNE, 'sh_nb')
a.w(0x0043, 0x8000)                    # ori.w #$8000,d3    (original)
if FOCUS and BLUE_FOCUS_PENALTY:
    if_original('sh_bpx')
    a.w(0x0839, 0x0004); a.l(0xFF0059); a.bcc_s(BEQ, 'sh_bpx')    # A held
    if not FOCUS_OVERRIDE: a.w(0x0839, 0x0006); a.l(0xFF0059); a.bcc_s(BNE, 'sh_bpx')    # and not C
    a.w(0x5239); a.l(RAM_BFACC)
    a.w(0x0C39, 0x0005); a.l(RAM_BFACC); a.bcc_s(BCS, 'sh_bpx')
    a.w(0x4239); a.l(RAM_BFACC)
    a.L('sh_bpd'); a.w(0x536E, 0x0012)                          # subq.w #1,18(a6)   drop this hit
    a.w(RTS)
a.L('sh_bpx')
if BLUE_BONUS:
    if_original('sh_r')
    if FOCUS and BLUE_BONUS_MODE == 'rapid':   # rapid fire only: no bonus while focusing (A held, C not)
        a.w(0x0839, 0x0004); a.l(0xFF0059); a.bcc_s(BEQ, 'sh_bb')
        if FOCUS_OVERRIDE: a.bcc_s(BRA, 'sh_r')                    # A held = focus, whatever C does
        else: a.w(0x0839, 0x0006); a.l(0xFF0059); a.bcc_s(BEQ, 'sh_r')
    elif FOCUS:                                # focus only: A held and C not
        a.w(0x0839, 0x0004); a.l(0xFF0059); a.bcc_s(BEQ, 'sh_r')
        if not FOCUS_OVERRIDE: a.w(0x0839, 0x0006); a.l(0xFF0059); a.bcc_s(BNE, 'sh_r')
    a.L('sh_bb')
    a.w(0x5239); a.l(RAM_BLUEACC)          # addq.b #1,(BLUEACC).l
    a.w(0x0C39, BLUE_BONUS); a.l(RAM_BLUEACC)  # cmpi.b #N,(BLUEACC).l
    a.bcc_s(BCS, 'sh_r')
    a.w(0x4239); a.l(RAM_BLUEACC)          # clr.b (BLUEACC).l
    a.w(0x526E, 0x0012)                    # addq.w #1,18(a6) one extra hit
a.w(RTS)
a.L('sh_nb')                           # red: focus bonus (A held, C not); green: rapid or focus per GREEN_BONUS
if FOCUS and FOCUS_BONUS:
    if_original('sh_r')
    if GREEN_BONUS == 'rapid':
        a.w(0x0C45, 0x0002); a.bcc_s(BNE, 'sh_fb')               # cmpi.w #2,d5: green?
        a.w(0x0839, 0x0006); a.l(0xFF0059); a.bcc_s(BEQ, 'sh_r')  # green: C held (rapid) gets the bonus
        if FOCUS_OVERRIDE: a.w(0x0839, 0x0004); a.l(0xFF0059); a.bcc_s(BNE, 'sh_r')   # unless A focuses
        a.bcc_s(BRA, 'sh_ga')
    a.L('sh_fb')
    a.w(0x0839, 0x0004); a.l(0xFF0059); a.bcc_s(BEQ, 'sh_r')     # A held?
    if not FOCUS_OVERRIDE: a.w(0x0839, 0x0006); a.l(0xFF0059); a.bcc_s(BNE, 'sh_r')     # C held: normal shot
    a.L('sh_ga')
    a.w(0x5239); a.l(RAM_FOCACC)
    a.w(0x0C39, 0x0004); a.l(RAM_FOCACC); a.bcc_s(BCS, 'sh_r')
    a.w(0x4239); a.l(RAM_FOCACC)
    a.w(0x526E, 0x0012)                # one extra hit
a.L('sh_r'); a.w(RTS)

# --- enemy HP at spawn: replaces $4678-$468D (HP = table[weapon] * 3/4). Redux: bosses get
#     BLUE_BOSS_HP % of their HP against blue. Boss types (32(a6)): $4F S2, $52 S1, $53 S4, $56 S3, $57 S5.
a.L('ENEMYHP')
a.w(0x3039); a.l(0xFF00D2)             # move.w ($FF00D2).l,d0   weapon
a.w(0xE458, 0x3232, 0x0000)            # ror.w #2,d0 / move.w 0(a2,d0.w),d1
a.w(0x3001, 0xE449, 0x9041)            # move.w d1,d0 / lsr.w #2,d1 / sub.w d1,d0
if BLUE_BOSS_HP != 100:
    if_original('eh_w')
    a.w(0x0C79, 0x0010); a.l(0xFF00D2); a.bcc_s(BNE, 'eh_w')    # blue?
    a.w(0x322E, 0x0020)                # move.w 32(a6),d1   enemy type
    for t in (0x4F, 0x52, 0x53, 0x56, 0x57):
        a.w(0x0C41, t); a.bcc_s(BEQ, 'eh_b')
    a.bcc_s(BRA, 'eh_w')
    a.L('eh_b')
    a.w(0xC0FC, BLUE_BOSS_HP)          # mulu.w #pct,d0
    a.w(0x80FC, 100)                   # divu.w #100,d0
a.L('eh_w')
a.w(0x3D40, 0x001C)                    # move.w d0,28(a6)
a.w(RTS)


# --- booster flame: runs once per frame in place of "lea ($FF0B48).l,a6" at $4C6 (after the
#     shot-vs-air-enemy pass). An enemy is hit when its body overlaps the flame's box (the game's
#     box test $6D6, with a fake object for the flame) AND its centre is behind the ship's centre,
#     so enemies level with or ahead of the ship still collide with it normally.
a.L('BOOST')
a.w(0x48E7, 0xFFFE)                    # movem.l d0-d7/a0-a6,-(sp)
if BOOSTER:
    a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_w(BNE, 'bt_done')   # Original rules: no booster
    a.w(0x3039); a.l(0xFF00C8)         # move.w ($FF00C8).l,d0   player status
    a.w(0x0240, 0xC000, 0x0C40, 0x8000)  # andi.w #$C000,d0 / cmpi.w #$8000,d0  alive, not hit
    a.bcc_w(BNE, 'bt_done')
    by, bh, bw = BOOST_BOX
    a.w(0x4BF9); a.l(RAM_BOOSTOBJ + 24)  # lea (flame status).l,a5
    a.w(0x3039); a.l(0xFF00B4)         # move.w ($FF00B4).l,d0   player y (y up)
    a.w(0x0440, by * 0x80)             # subi.w #behind,d0
    a.w(0x3B40, 0xFFEC)                # move.w d0,-20(a5)
    a.w(0x3B79); a.l(0xFF00B6); a.w(0xFFEE)          # move.w ($FF00B6).l,-18(a5)  x
    a.w(0x2B7C); a.l((bh * 0x80) << 16 | bh * 0x80); a.w(0xFFF0)   # move.l #h:h,-16(a5)
    a.w(0x2B7C); a.l((bw * 0x80) << 16 | bw * 0x80); a.w(0xFFF4)   # move.l #w:w,-12(a5)
    a.w(0x5239); a.l(RAM_BTICK)                       # addq.b #1,(BTICK).l
    a.w(0x0C39, BOOST_EVERY); a.l(RAM_BTICK)          # cmpi.b #N,(BTICK).l
    a.bcc_s(BCS, 'bt_t')
    a.w(0x4239); a.l(RAM_BTICK)                       # clr.b (BTICK).l
    a.L('bt_t')
    a.w(0x3C39); a.l(0xFF00B4)         # move.w ($FF00B4).l,d6   player y, for the 'behind' test
    a.w(0x4DF9); a.l(0xFF0B48)         # lea ($FF0B48).l,a6   enemy status words
    a.w(0x7E0E)                        # moveq #14,d7
    a.L('bt_loop')
    a.w(0x0C6E, 0x0040, 0x0008)        # cmpi.w #$40,8(a6)   air enemy?
    a.bcc_s(BCS, 'bt_next')
    a.w(0x3016, 0x0240, 0xE800, 0x0C40, 0x8000)   # move.w (a6),d0 / andi #$E800 / cmpi #$8000
    a.bcc_s(BNE, 'bt_next')
    a.w(0x3006, 0x906E, 0xFFEC)        # move.w d6,d0 / sub.w -20(a6),d0   player y - enemy y
    a.w(0x0C40, BOOST_MIN_BEHIND * 0x80)   # cmpi.w #min,d0
    a.bcc_s(0x6F, 'bt_next')           # ble: not clearly behind the ship -> a side/front collision
    a.w(0x4EB9); a.l(0x6D6)            # jsr $6D6   enemy body overlaps the flame box -> C
    a.bcc_s(BCC, 'bt_next')
    a.w(0x0C6E, BOOST_KILL_HP, 0x0004) # cmpi.w #KILL_HP,4(a6)   max HP
    a.bcc_s(BHI, 'bt_tough')
    a.w(0x066E, 0x0100, 0x0012)        # addi.w #$100,18(a6)   lethal hits
    a.bcc_s(BRA, 'bt_next')
    a.L('bt_tough')
    a.w(0x4A39); a.l(RAM_BTICK)        # tst.b (BTICK).l
    a.bcc_s(BNE, 'bt_next')
    a.w(0x526E, 0x0012)                # addq.w #1,18(a6)
    a.L('bt_next')
    a.w(0x4DEE, 0x00C0)                # lea 192(a6),a6
    a.dbf(7, 'bt_loop')
    # second pass: one-hit enemies (type < $40). Same filter as the game's own contact check for
    # them ($63E: status & $F800 = $9000, y < $7800); killed like a shot kills them (bset #6).
    a.w(0x4DF9); a.l(0xFF0B48)         # lea ($FF0B48).l,a6
    a.w(0x7E0E)                        # moveq #14,d7
    a.L('b2_loop')
    a.w(0x0C6E, 0x0040, 0x0008)        # cmpi.w #$40,8(a6)
    a.bcc_s(BCC, 'b2_next')            # type >= $40: handled above
    a.w(0x3016, 0x0240, 0xF800, 0x0C40, 0x9000)   # move.w (a6),d0 / andi #$F800 / cmpi #$9000
    a.bcc_s(BNE, 'b2_next')
    a.w(0x0C6E, 0x7800, 0xFFEC)        # cmpi.w #$7800,-20(a6)
    a.bcc_s(BCC, 'b2_next')
    a.w(0x3006, 0x906E, 0xFFEC)        # move.w d6,d0 / sub.w -20(a6),d0   behind?
    a.w(0x0C40, BOOST_MIN_BEHIND * 0x80)   # cmpi.w #min,d0
    a.bcc_s(0x6F, 'b2_next')           # ble
    a.w(0x4EB9); a.l(0x6D6)            # jsr $6D6
    a.bcc_s(BCC, 'b2_next')
    a.w(0x08D6, 0x0006)                # bset #6,(a6)   destroyed
    a.L('b2_next')
    a.w(0x4DEE, 0x00C0)                # lea 192(a6),a6
    a.dbf(7, 'b2_loop')
a.L('bt_done')
if RANK_HUD: a.w(0x4EB9); a.fix.append(('l', len(a.b), 'RANKHUD')); a.l(0)
a.w(0x4CDF, 0x7FFF)                    # movem.l (sp)+,d0-d7/a0-a6
a.w(0x4DF9); a.l(0xFF0B48)             # lea ($FF0B48).l,a6   (original instruction)
a.w(RTS)

# --- speed chip ($3B10, in place of "moveq #0,d0 / move.w 52(a5),d0")
steps = [BASE_SPEED]
while steps[-1] < 0x21: steps.append(steps[-1] * 8 // 6)      # the game's x8/6 per chip, up to the cap
a.L('SPDCHIP')
a.w(0x7000, 0x302D, 0x0034)            # moveq #0,d0 / move.w 52(a5),d0   (original)
if SPEED_OPTION:                       # fixed speed: every S chip is the 5000 point item
    if_original('sp_o')
    a.w(0x7021, RTS)                   # moveq #$21,d0 -> the original's "can't use it" 5000 bonus
    a.L('sp_o')
if SPEED_TOP:
    if_original('sp_x')
    a.w(0x0C40, SPEED_TOP); a.bcc_s(BCS, 'sp_t')                 # cmpi.w #top,d0 / bcs: below the top
    a.w(0x7021, RTS)                   # at the top: moveq #$21,d0 -> the original's "can't use it" 5000 bonus
    a.L('sp_t')
    a.w(0x7200, 0x3200, 0xE749, 0x82FC, 0x0006)  # moveq #0,d1 / move.w d0,d1 / lsl.w #3,d1 / divu #6,d1   next step
                                       # (moveq first: divu divides all 32 bits, and garbage up there overflowed it -> straight to top speed)
    a.w(0xB27C, SPEED_TOP); a.bcc_s(0x63, 'sp_x')                # cmp.w #top,d1 / bls: next step fits
    a.w(0x3B7C, SPEED_TOP, 0x0034)     # move.w #top,52(a5)   last step lands exactly on the top
    a.w(0x700A); drop_ret_jmp(0x3466)  # moveq #10,d0 / leave via the pickup sound, like the original
    a.L('sp_x')
if SPEED_DOWN:
    if_original('sp_r')
    a.w(0x0839, 0x0001); a.l(0xFF0059) # btst #1,($FF0059).l   Down held?
    a.bcc_s(BEQ, 'sp_r')
    down = list(reversed(steps[:-1]))
    for k, t in enumerate(down):       # highest step below the current speed
        a.w(0x0C40, t)                 # cmpi.w #t,d0
        a.bcc_s(0x63, 'sp_n%X' % t)    # bls: not above this step, try the next one down
        a.w(0x3B7C, t, 0x0034)         # move.w #t,52(a5)
        if k < len(down) - 1: a.bcc_s(BRA, 'sp_done')
        a.L('sp_n%X' % t)
    a.L('sp_done')                     # (at base speed: nothing changes, the chip is still used up)
    a.w(0x700A); drop_ret_jmp(0x3466)  # moveq #10,d0 / leave via the pickup sound, like the original
a.L('sp_r'); a.w(RTS)

# --- pause: flag while paused; the vblank skips collisions while it is set (Redux)
a.L('PAUSECHK')                        # replaces "btst #7,($FF005B).l / bne.s $B98" at $B9A
a.w(0x0839, 0x0007); a.l(0xFF005B)     # btst #7,($FF005B).l   Start held last frame?
a.bcc_s(BEQ, 'pc_p')
a.w(0x588F, RTS)                       # addq.l #4,sp / rts   (= bne $B98: rts)
a.L('pc_p'); a.w(0x13FC, 0x0001); a.l(RAM_PAUSED); a.w(RTS)   # move.b #1,(PAUSED).l
a.L('PAUSEOFF')                        # replaces "move.w ($FF0038).l,d0" at $BC8 (resume)
a.w(0x4239); a.l(RAM_PAUSED)           # clr.b (PAUSED).l
a.w(0x3039); a.l(0xFF0038); a.w(RTS)   # move.w ($FF0038).l,d0
a.L('VCOLL')                           # replaces "bsr.w $438 / move.w #$100,($A11100).l" at $2CB0
if PAUSE_FIX:
    a.w(0x4A39); a.l(RAM_PAUSED); a.bcc_s(BEQ, 'vc_run')
    if_original('vc_run')
    a.bcc_s(BRA, 'vc_skip')
a.L('vc_run'); a.w(0x4EB9); a.l(0x438)   # jsr $438   collisions
a.L('vc_skip'); a.w(0x33FC, 0x0100); a.l(0xA11100); a.w(RTS)  # move.w #$100,($A11100).l (original)

# --- hitbox width: the game rewrites the box's left/right extents every frame from a tilt table
#     ($1E40: move.l 0(a0,d0.w),12(a6); 11 px level, 7 px banking). Redux keeps its own width.
a.L('XBOX')
if_original('xb_o')
a.w(0x2D7C); a.l((HITBOX[2] * 0x80) << 16 | HITBOX[3] * 0x80); a.w(0x000C); a.w(RTS)   # move.l #l:r,12(a6)
a.L('xb_o'); a.w(0x2D70, 0x0000, 0x000C); a.w(RTS)        # move.l 0(a0,d0.w),12(a6)  (original)

# --- ship graphics source ($1E52: addi.l #$61540,d1): Redux + SHOW_HITBOX read the marked copies.
#     Leaves Z clear for the following beq, like the original add.
a.L('SHIPSRC')
a.w(0x0681); a.l(SHIP_GFX)             # addi.l #$61540,d1
if SHOW_HITBOX:
    if_original('ss_r')
    a.w(0x4A39); a.l(RAM_HIDEHB); a.bcc_s(BNE, 'ss_r')     # Options: hitbox hidden
    a.w(0x0681); a.l(SHIP_COPY - SHIP_GFX)   # addi.l #(copy - original),d1
a.L('ss_r'); a.w(RTS)

# --- pixel-table hitbox (HIT_MASK). MASKCHK: d0 = x offset, d1 = y offset (1/128 px, y up) of the point
#     from the ship position -> C set if that pixel is inside the disc. Pixel maths matches the sprite
#     writer: column = floor((px & $7F) + dx) >> 7, row = -(((py & $7F) + dy) >> 7).
a.L('MASKCHK')
a.w(0x48E7, 0x2080)                    # movem.l d2/a0,-(sp)
a.w(0x3439); a.l(0xFF00B6)             # move.w ($FF00B6).l,d2   px
a.w(0x0242, 0x007F, 0xD042, 0xEE40)    # andi.w #$7F,d2 / add.w d2,d0 / asr.w #7,d0
a.w(0x3439); a.l(0xFF00B4)             # move.w ($FF00B4).l,d2   py
a.w(0x0242, 0x007F, 0xD242, 0xEE41)    # andi.w #$7F,d2 / add.w d2,d1 / asr.w #7,d1
a.w(0x4441)                            # neg.w d1                 row (screen down)
a.w(0x5E40, 0x0C40, 2 * HIT_R - 1)     # addq.w #7,d0 / cmpi.w #13,d0
a.bcc_s(BHI, 'mk_miss')                # outside (unsigned: also catches negatives)
a.w(0x5E41, 0x0C41, 2 * HIT_R - 1)     # addq.w #7,d1 / cmpi.w #13,d1
a.bcc_s(BHI, 'mk_miss')
a.w(0x41F9); a.fix.append(('l', len(a.b), 'MASKTAB')); a.l(0)   # lea MASKTAB,a0
a.w(0x3439); a.l(0xFF00B0 + 46)        # move.w (ship+46).l,d2   tilt counter
a.w(0x0242, 0x0018, 0xE64A, 0xC4FC, 28, 0xD0C2)   # andi.w #$18 / lsr.w #3 / mulu #28 / adda.w d2,a0  (stage 0-3)
a.w(0xD241, 0x3230, 0x1000)            # add.w d1,d1 / move.w 0(a0,d1.w),d1
a.w(0x0300)                            # btst d1,d0? no: btst d0,d1 below
a.b[-2:] = bytes.fromhex('0101')       # btst d0,d1
a.bcc_s(BEQ, 'mk_miss')
a.w(0x4CDF, 0x0104, 0x44FC, 0x0001, RTS)   # movem.l (sp)+,d2/a0 / move #1,ccr (C) / rts
a.L('mk_miss')
a.w(0x4CDF, 0x0104, 0x44FC, 0x0000, RTS)   # movem.l (sp)+,d2/a0 / move #0,ccr / rts

# CONTEST: a5 = enemy, a6 = player. Game's summed-box test, then the closest point of the enemy's box
# to the ship centre goes through MASKCHK. C = hit.
a.L('CONTEST')
a.w(0x4EB9); a.l(0x6D6)                # jsr $6D6
a.bcc_s(BCC, 'ct_r')                   # no overlap (C clear)
if HIT_MASK:
    a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_s(BNE, 'ct_hit')
    a.w(0x2F02)                        # move.l d2,-(sp)
    a.w(0x302D, 0xFFEE, 0x906E, 0xFFEE)   # move.w -18(a5),d0 / sub.w -18(a6),d0   dx = enemy - ship
    a.w(0x3200, 0x926D, 0xFFF6)        # move.w d0,d1 / sub.w -10(a5),d1        left edge
    a.bcc_s(0x6E, 'ct_xl')             # bgt: box entirely right -> closest x = left edge
    a.w(0xD06D, 0xFFF4)                # add.w -12(a5),d0                       right edge
    a.bcc_s(0x6B, 'ct_xd')             # bmi: box entirely left -> closest x = right edge
    a.w(0x7000); a.bcc_s(BRA, 'ct_xd') # moveq #0,d0   ship x inside the box's span
    a.L('ct_xl'); a.w(0x3001)          # move.w d1,d0
    a.L('ct_xd')
    a.w(0x322D, 0xFFEC, 0x926E, 0xFFEC)   # move.w -20(a5),d1 / sub.w -20(a6),d1   dy = enemy - ship (y up)
    a.w(0x3401, 0x946D, 0xFFF2)        # move.w d1,d2 / sub.w -14(a5),d2        lower edge
    a.bcc_s(0x6E, 'ct_yl')             # bgt: box entirely above
    a.w(0xD26D, 0xFFF0)                # add.w -16(a5),d1                       upper edge
    a.bcc_s(0x6B, 'ct_yd')             # bmi: box entirely below
    a.w(0x7200); a.bcc_s(BRA, 'ct_yd') # moveq #0,d1
    a.L('ct_yl'); a.w(0x3202)          # move.w d2,d1
    a.L('ct_yd')
    a.w(0x241F)                        # move.l (sp)+,d2
    a.w(0x4EB9); a.fix.append(('l', len(a.b), 'MASKCHK')); a.l(0)   # jsr MASKCHK -> C
    a.w(RTS)
a.L('ct_hit'); a.w(0x44FC, 0x0001)     # move #1,ccr
a.L('ct_r'); a.w(RTS)

a.L('PCONT1')                          # $624: bsr $6D6 / bcc.s $636   (enemy with HP)
a.w(0x4EB9); a.fix.append(('l', len(a.b), 'CONTEST')); a.l(0)
a.bcc_s(BCC, 'p1_miss'); a.w(RTS)      # hit -> $62A
a.L('p1_miss'); drop_ret_jmp(0x636)
a.L('PCONT2')                          # $662: bsr $6D6 / bcs.s $678   (one-hit enemy)
a.w(0x4EB9); a.fix.append(('l', len(a.b), 'CONTEST')); a.l(0)
a.bcc_s(BCC, 'p2_miss'); drop_ret_jmp(0x678)
a.L('p2_miss'); a.w(RTS)               # -> $668
a.L('PBULLET')                         # $6BC: bsr $71C / bcc.s $6CC   (a5 = ship, a6 = bullet point)
a.w(0x4EB9); a.l(0x71C)
a.bcc_s(BCC, 'pb_miss')
if HIT_MASK:
    a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_s(BNE, 'pb_hit')
    a.w(0x302E, 0xFFEE, 0x906D, 0xFFEE)   # move.w -18(a6),d0 / sub.w -18(a5),d0   dx = bullet - ship
    a.w(0x322E, 0xFFEC, 0x926D, 0xFFEC)   # move.w -20(a6),d1 / sub.w -20(a5),d1   dy
    a.w(0x4EB9); a.fix.append(('l', len(a.b), 'MASKCHK')); a.l(0)
    a.bcc_s(BCC, 'pb_miss')
a.L('pb_hit'); a.w(RTS)                # -> $6C2
a.L('pb_miss'); drop_ret_jmp(0x6CC)

a.L('MASKTAB')                          # level, slight bank, full bank, (unused 4th tilt step = full)
for rx in (HIT_R, BANK_OVAL[0], BANK_OVAL[1], BANK_OVAL[1]):
    for wd in hit_mask(rx): a.w(wd)

# ---------------- title menu ----------------
# Entered in place of the first two instructions of the difficulty screen ($914: bsr $34BC / bsr $390E).
# Game Start continues the original code at $924 (difficulty line, secret code input, game start).
def jsr(t): a.w(0x4EB9); a.l(t)
def jsr_l(lab): a.w(0x4EB9); a.fix.append(('l', len(a.b), lab)); a.l(0)
def lea_a0(lab): a.w(0x41F9); a.fix.append(('l', len(a.b), lab)); a.l(0)
def wait1():                           # moveq #0,d0 / jsr $2D94   (one vblank)
    a.w(0x7000); jsr(0x2D94)
def edges():                           # d1 = buttons pressed this frame ($FF0059 & ~$FF005B)
    a.w(0x1239); a.l(0xFF0059); a.w(0x1439); a.l(0xFF005B); a.w(0x4602, 0xC202)   # move.b / move.b / not.b d2 / and.b d2,d1
    if MENU_BUTTONS:                   # Sega standard: A (bit 4) or C (bit 6) pressed on its own counts as Start (bit 7).
        # "On its own": no other face button held, so holding A+B+C for the ending code never confirms.
        a.w(0x1439); a.l(0xFF0059); a.w(0x0202, 0x0070)       # move.b pad,d2 / andi.b #$70,d2
        a.w(0x0C02, 0x0010, 0x6608, 0x0801, 0x0004, 0x6712, 0x600C)   # cmpi #$10 / bne +8 / btst #4,d1 / beq out / bra set
        a.w(0x0C02, 0x0040, 0x660A, 0x0801, 0x0006, 0x6704)           # cmpi #$40 / bne out / btst #6,d1 / beq out
        a.w(0x08C1, 0x0007)                                           # set: bset #7,d1
def cancel(lab):                       # B pressed this frame (after edges) -> lab
    if MENU_BUTTONS:
        a.w(0x0801, 0x0005); a.bcc_w(BNE, lab)                # btst #5,d1 / bne.w lab
def go_diff(waited=True):              # wait until A, C and Start are all up, then the difficulty screen: it records
    lab = 'gd_rel%d' % len(a.b)        # every input change (the ending code), so a held button would spoil the first entry
    if MENU_BUTTONS:                   # B held = the ending-code posture (arrive holding A+B+C): wait for Start only
        a.L(lab); wait1()
        a.w(0x1039); a.l(0xFF0059); a.w(0x0800, 0x0005); a.bcc_s(BEQ, lab + 'n')   # move.b pad,d0 / btst #5,d0
        a.w(0x0200, 0x0080); a.bcc_s(BNE, lab); a.bcc_s(BRA, lab + 'g')          # B held: andi.b #$80 / bne
        a.L(lab + 'n'); a.w(0x0200, 0x00D0); a.bcc_s(BNE, lab)                   # else andi.b #$D0 / bne
        a.L(lab + 'g')
    elif waited:                       # Start-only build: the original wait (title menu path only)
        a.L(lab); wait1()
        a.w(0x0839, 0x0007); a.l(0xFF0059); a.bcc_s(BNE, lab)
    a.jmp(0x924)
# Difficulty screen (original code) under MENU_BUTTONS: Start, or a fresh A or C pressed on its own, starts the game.
# The ending code never presses A or C alone (every press lands while another button is held), so it still works.
if MENU_BUTTONS:
    a.L('DIFFOK')                      # replaces the Start-edge test at $A36; returns Z=0 to start
    a.w(0x48E7, 0x6000)                # movem.l d1-d2,-(sp)
    a.w(0x1239); a.l(0xFF0059); a.w(0x1439); a.l(0xFF005B); a.w(0x4602, 0xC401)   # held / prev / not / and -> d2 edges
    a.w(0x7000, 0x0802, 0x0007); a.bcc_s(BNE, 'do_y')     # moveq #0,d0 / Start pressed?
    a.w(0x0201, 0x0070)                # andi.b #$70,d1   face buttons held
    a.w(0x0C01, 0x0020); a.bcc_s(BNE, 'do_a')                         # B alone, freshly pressed: back
    a.w(0x0802, 0x0005); a.bcc_s(BEQ, 'do_n')
    a.w(0x4CDF, 0x0006, 0x588F)        # movem.l (sp)+,d1-d2 / addq.l #4,sp   (leave the difficulty loop)
    lea_a0('trclr17'); jsr(0x8062); a.w(0x7020); jsr(0x3466)   # clear that row / cursor sound
    a.w(0x4A39); a.l(RAM_TRAIN); a.bcc_w(BEQ, 'mn_draw')              # from GAME START: the title menu
    a.w(0x4239); a.l(RAM_TRAIN)                                       # from Training: its screen, cursor on START
    a.w(0x13FC, 0x0005 if not TRAIN_SPEED else 0x0006); a.l(RAM_TRSEL)
    a.bcc_w(BRA, 'tr_draw')
    a.L('do_a')
    a.w(0x0C01, 0x0010); a.bcc_s(BNE, 'do_c')
    a.w(0x0802, 0x0004); a.bcc_s(BNE, 'do_y'); a.bcc_s(BRA, 'do_n')   # A alone, freshly pressed
    a.L('do_c'); a.w(0x0C01, 0x0040); a.bcc_s(BNE, 'do_n')
    a.w(0x0802, 0x0006); a.bcc_s(BEQ, 'do_n')                         # C alone, freshly pressed
    a.L('do_y')
    if START_SFX:                      # the difficulty is picked: the start sound (Ajax rules, not Training)
        a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_s(BNE, 'do_y1')
        if not START_SFX_TRAIN: a.w(0x4A39); a.l(RAM_TRAIN); a.bcc_s(BNE, 'do_y1')
        a.w(0x48E7, 0x80C0, 0x7000 | START_SFX, 0x4EB9); a.l(0x3466); a.w(0x4CDF, 0x0301)   # movem d0/a0-a1 / moveq / jsr / movem
        if START_HOLD: a.w(0x13FC, 0x0001); a.l(RAM_STARTSFX)
        a.L('do_y1')
    a.w(0x7001)                        # moveq #1,d0
    a.L('do_n'); a.w(0x4CDF, 0x0006, 0x4A40, RTS)   # movem.l (sp)+,d1-d2 / tst.w d0 / rts
def beep(): a.w(0x7020); jsr(0x3466)  # moveq #32,d0 / jsr $3466   (the game's cursor sound)

a.L('MENU')
jsr(0x34BC); jsr(0x390E); jsr(0x31D4); jsr(0xDE2)     # the setup $914-$920 did
lea_a0('subclr'); jsr(0x8062)                       # clear the title subtitle (title screen only)
jsr_l('SETTEMPO')                                    # tell the Z80 the tempo setting (every game passes here)
a.w(0x4239); a.l(RAM_INTRAIN)                        # clr.b (INTRAIN): no training run from here on
a.w(0x08B9, 0x0007); a.l(0xFF0001)                   # bclr #7,($FF0001): leave demo mode (the queue mutes music in it)
a.w(0x33FC, 0x0080); a.l(0xFF0058)                   # Start counts as held: the press that left the demo/title can't pick
a.L('mn_draw')
a.w(0x7600)                            # moveq #0,d3   item index
a.L('mn_dl')
a.w(0x7000, 0x1039); a.l(RAM_MENUSEL)  # moveq #0,d0 / move.b (MENUSEL).l,d0
a.w(0x7200, 0xB003, 0x6602, 0x7201)    # moveq #0,d1 / cmp.b d3,d0 / bne.s +2 / moveq #1,d1   d1 = selected?
a.w(0x3003, 0xD040, 0xD041, 0xE540)    # move.w d3,d0 / add.w d0,d0 / add.w d1,d0 / asl.w #2,d0   (item*2+sel)*4
lea_a0('MENUPTR'); a.w(0x2070, 0x0000) # movea.l 0(a0,d0.w),a0
jsr(0x8062)
a.w(0x5203, 0x0C03, 0x0004)            # addq.b #1,d3 / cmpi.b #4,d3
a.bcc_s(BCS, 'mn_dl')
a.L('mn_loop')
wait1(); edges()
a.w(0x0801, 0x0000); a.bcc_s(BEQ, 'mn_nu')          # btst #0,d1  Up
a.w(0x5339); a.l(RAM_MENUSEL); a.bcc_s(0x6A, 'mn_mv')   # subq.b #1,(MENUSEL) / bpl
a.w(0x13FC, 0x0003); a.l(RAM_MENUSEL); a.bcc_s(BRA, 'mn_mv')
a.L('mn_nu')
a.w(0x0801, 0x0001); a.bcc_s(BEQ, 'mn_nd')          # btst #1,d1  Down
a.w(0x5239); a.l(RAM_MENUSEL)
a.w(0x0C39, 0x0004); a.l(RAM_MENUSEL); a.bcc_s(BCS, 'mn_mv')
a.w(0x4239); a.l(RAM_MENUSEL)
a.L('mn_mv'); beep(); a.bcc_w(BRA, 'mn_draw')
a.L('mn_nd')
a.w(0x0801, 0x0007); (a.bcc_w if MENU_BUTTONS else a.bcc_s)(BEQ, 'mn_loop')        # btst #7,d1  Start
a.w(0x1039); a.l(RAM_MENUSEL)                        # move.b (MENUSEL).l,d0
a.bcc_s(BNE, 'mn_n0')
a.w(0x4239); a.l(RAM_TRAIN)                          # clr.b (TRAIN)  normal game
for r in range(4):                                   # clear the menu rows, then the original difficulty screen
    lea_a0('mclr%d' % r); jsr(0x8062)
go_diff()
a.L('mn_n0')
a.w(0x0C00, 0x0003); a.bcc_w(BEQ, 'OPTIONS')         # OPTIONS
a.w(0x0C00, 0x0001); a.bcc_w(BEQ, 'TRAINING')        # TRAINING
a.bcc_w(BRA, 'MUSIC')                                # MUSIC

a.L('OPTIONS')
beep(); a.w(0x4239); a.l(RAM_OPTSEL)
if SPEED_OPTION:
    for r in (22, 24, 26): lea_a0('opclr%d' % r); jsr(0x8062)
a.L('op_draw')
a.w(0x7600)
a.L('op_dl')
a.w(0x7000, 0x1039); a.l(RAM_OPTSEL)
a.w(0x7200, 0xB003, 0x6602, 0x7201)    # d1 = selected?
# value of row d3 -> d2 (0/1): rows 0..2 read their flag byte; row 3 has none
a.w(0x7400)                            # moveq #0,d2
lea_a0('OPTFLAGS'); a.w(0x3003, 0xE540, 0x2270, 0x0000)   # move.w d3,d0 / asl.w #2,d0 / movea.l 0(a0,d0.w),a1
a.w(0x2009); a.bcc_s(BEQ, 'op_nv')     # move.l a1,d0 / beq  (no flag)
if SPEED_OPTION:
    a.w(0x0C43, SPEED_ROW); a.bcc_s(BNE, 'op_2v')
    a.w(0x1411); a.bcc_s(BRA, 'op_nv')                   # move.b (a1),d2   0-4
    a.L('op_2v')
a.w(0x4A11); a.bcc_s(BEQ, 'op_nv'); a.w(0x7401)          # tst.b (a1) / beq / moveq #1,d2
a.L('op_nv')
if OPT_NV == 2:
    a.w(0x3003, 0xE540, 0xD042, 0xD042, 0xD041, 0xE540)  # d0 = ((row*4 + val*2) + sel) * 4
else:
    a.w(0x3003, 0xC0FC, OPT_NV * 2, 0xD042, 0xD042, 0xD041, 0xE540)   # d0 = ((row*2NV + val*2) + sel) * 4
lea_a0('OPTPTR'); a.w(0x2070, 0x0000)
jsr(0x8062)
a.w(0x5203, 0x0C03, N_OPT); a.bcc_s(BCS, 'op_dl')
a.L('op_loop')
wait1(); edges(); cancel('tr_exit')
a.w(0x0801, 0x0000); a.bcc_s(BEQ, 'op_nu')
a.w(0x5339); a.l(RAM_OPTSEL); a.bcc_s(0x6A, 'op_mv')
a.w(0x13FC, N_OPT - 1); a.l(RAM_OPTSEL); a.bcc_s(BRA, 'op_mv')
a.L('op_nu')
a.w(0x0801, 0x0001); a.bcc_s(BEQ, 'op_nd')
a.w(0x5239); a.l(RAM_OPTSEL)
a.w(0x0C39, N_OPT); a.l(RAM_OPTSEL); a.bcc_s(BCS, 'op_mv')
a.w(0x4239); a.l(RAM_OPTSEL)
a.L('op_mv'); beep(); a.bcc_w(BRA, 'op_draw')
a.L('op_nd')
a.w(0x0201, 0x008C)                    # andi.b #$8C,d1   Left / Right / Start
(a.bcc_w if MENU_BUTTONS else a.bcc_s)(BEQ, 'op_loop')
a.w(0x7000, 0x1039); a.l(RAM_OPTSEL)
a.w(0x0C00, N_OPT - 1); a.bcc_s(BNE, 'op_tg')
a.bcc_w(BRA, 'tr_exit')                # EXIT -> copyright lines back, then the menu
a.L('op_tg')
if VALUE_LR: a.w(0x1401, 0x0202, 0x000C); a.bcc_w(BEQ, 'op_loop')   # move.b d1,d2 / andi.b #$0C,d2: Start alone does nothing
lea_a0('OPTFLAGS'); a.w(0xE540, 0x2270, 0x0000)   # asl.w #2,d0 / movea.l 0(a0,d0.w),a1
if SPEED_OPTION:
    a.w(0x0C39, SPEED_ROW); a.l(RAM_OPTSEL); a.bcc_s(BNE, 'op_t2')
    a.w(0x0801, 0x0002); a.bcc_s(BEQ, 'op_sr')                    # Left?
    a.w(0x5311); a.bcc_s(0x6A, 'op_sd'); a.w(0x12BC, 0x0004); a.bcc_s(BRA, 'op_sd')   # subq.b #1,(a1) / bpl / move.b #4,(a1)
    a.L('op_sr')
    a.w(0x5211, 0x0C11, 0x0005); a.bcc_s(BCS, 'op_sd'); a.w(0x4211)  # addq.b #1,(a1) / cmpi.b #5,(a1) / bcs / clr.b (a1)
    a.L('op_sd'); a.bcc_s(BRA, 'op_mv')
    a.L('op_t2')
a.w(0x0A11, 0x0001)                    # eori.b #1,(a1)   toggle
jsr_l('SETTEMPO')
a.bcc_s(BRA, 'op_mv')


# --- Training screen (layout B): 7 rows, the copyright lines are hidden while it is open
def tr_sel():                          # d1 = 1 if row d3 is selected
    a.w(0x7000, 0x1039); a.l(RAM_TRSEL); a.w(0x7200, 0xB003, 0x6602, 0x7201)
def tr_clear_restore():                # clear rows 14-26, redraw the title's three copyright lines
    for r in range(7):
        lea_a0('trclr%d' % r); jsr(0x8062)
    for d in (0x80A8, 0x80C2, 0x80E0):
        a.w(0x41F9); a.l(d); jsr(0x8062)
a.L('TRAINING')
beep(); a.w(0x4239); a.l(RAM_TRSEL)
if TRAIN_SPEED:
    a.w(0x40E7, 0x007C, 0x0700)                                  # move sr,-(sp) / ori #$700,sr
    a.w(0x23FC); a.l(0x40000000 | ((DASH_TILE * 32) & 0x3FFF) << 16 | (DASH_TILE * 32) >> 14); a.l(0xC00004)
    for row in range(8):                                         # the dash: one bar on row 3, like E's middle stroke
        a.w(0x23FC); a.l(0x55111155 if row == 3 else 0x55555555); a.l(0xC00000)
    a.w(0x46DF)                                                  # move (sp)+,sr
    a.w(0x7000, 0x1039); a.l(RAM_SPEEDSEL)                       # level = (SPEEDSEL + default-1) mod 5
    a.w(0x5000 | ((SPEED_DEFAULT - 1) << 9) if SPEED_DEFAULT > 1 else 0x4E71)   # addq.b #default-1,d0
    a.w(0x0C00, 0x0005); a.bcc_s(BCS, 'tr_spd')
    a.w(0x5B00)                                                  # subq.b #5,d0
    a.L('tr_spd'); a.w(0x13C0); a.l(RAM_TRSPD)
a.L('tr_draw')
a.w(0x7600)                            # moveq #0,d3   row
a.L('tr_dl')
tr_sel()
a.w(0x3003, 0xD040, 0xD041, 0xE540)    # d0 = (row*2 + sel)*4
lea_a0('TRLBL'); a.w(0x2070, 0x0000); jsr(0x8062)
a.w(0x0C03, TR_NV); a.bcc_s(BCC, 'tr_nx')             # START / EXIT rows have no value
a.w(0x7400)                                           # moveq #0,d2
lea_a0('TRVADDR'); a.w(0x3003, 0xE540, 0x2270, 0x0000, 0x1411)   # a1 = TRVADDR[row] / move.b (a1),d2
if TRAIN_SPEED:                                       # SPEED under ORIGINAL rules shows '-'
    a.w(0x0C03, 0x0004); a.bcc_s(BNE, 'tr_v1')
    a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_s(BEQ, 'tr_v1')
    a.w(0x7405)                                       # moveq #5,d2
    a.L('tr_v1')
a.w(0x0C03, 0x0001); a.bcc_s(BNE, 'tr_v2')            # POINT: last point shows BOSS
a.w(0x7000, 0x1039); a.l(RAM_TRSTG)
lea_a0('TRPCOUNT'); a.w(0x1030, 0x0000, 0x5300, 0xB400)   # d0 = count-1 / cmp.b d0,d2
a.bcc_s(BNE, 'tr_v2'); a.w(0x7414)                    # moveq #20,d2
a.L('tr_v2')
lea_a0('TRVBASE'); a.w(0x3003, 0xE540, 0x2270, 0x0000)  # a1 = value table of this row
tr_sel()
a.w(0x3002, 0xD040, 0xD041, 0xE540, 0x2071, 0x0000)   # d0 = (v*2+sel)*4 / movea.l 0(a1,d0.w),a0
jsr(0x8062)
a.L('tr_nx')
a.w(0x5203, 0x0C03, 0x0007); a.bcc_w(BCS, 'tr_dl')
a.L('tr_loop')
wait1(); edges(); cancel('tr_exit')
if not TRAIN_SPEED:
    a.w(0x0801, 0x0000); a.bcc_s(BEQ, 'tr_nu')                       # Up
    a.w(0x5339); a.l(RAM_TRSEL); a.bcc_s(0x6A, 'tr_mv')
    a.w(0x13FC, 0x0006); a.l(RAM_TRSEL); a.bcc_s(BRA, 'tr_mv')
    a.L('tr_nu')
    a.w(0x0801, 0x0001); a.bcc_s(BEQ, 'tr_nd')                       # Down
    a.w(0x5239); a.l(RAM_TRSEL)
    a.w(0x0C39, 0x0007); a.l(RAM_TRSEL); a.bcc_s(BCS, 'tr_mv')
    a.w(0x4239); a.l(RAM_TRSEL)
else:                                  # same, but SPEED (row 4) is skipped under ORIGINAL rules
    a.w(0x0801, 0x0000); a.bcc_s(BEQ, 'tr_nu')                       # Up
    a.L('tr_up'); a.w(0x5339); a.l(RAM_TRSEL); a.bcc_s(0x6A, 'tr_uk')
    a.w(0x13FC, 0x0006); a.l(RAM_TRSEL)
    a.L('tr_uk'); a.w(0x0C39, 0x0004); a.l(RAM_TRSEL); a.bcc_s(BNE, 'tr_mv')
    a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_s(BNE, 'tr_up'); a.bcc_s(BRA, 'tr_mv')
    a.L('tr_nu')
    a.w(0x0801, 0x0001); a.bcc_s(BEQ, 'tr_nd')                       # Down
    a.L('tr_dn'); a.w(0x5239); a.l(RAM_TRSEL)
    a.w(0x0C39, 0x0007); a.l(RAM_TRSEL); a.bcc_s(BCS, 'tr_dk')
    a.w(0x4239); a.l(RAM_TRSEL)
    a.L('tr_dk'); a.w(0x0C39, 0x0004); a.l(RAM_TRSEL); a.bcc_s(BNE, 'tr_mv')
    a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_s(BNE, 'tr_dn')
a.L('tr_mv'); beep(); a.bcc_w(BRA, 'tr_draw')
a.L('tr_nd')
a.w(0x0801, 0x0007); a.bcc_w(BNE, 'tr_start')                    # Start
a.w(0x0201, 0x000C); (a.bcc_w if MENU_BUTTONS else a.bcc_s)(BEQ, 'tr_loop')                     # Left / Right
a.w(0x7000, 0x1039); a.l(RAM_TRSEL)
a.w(0x0C00, TR_NV); (a.bcc_w if MENU_BUTTONS else a.bcc_s)(BCC, 'tr_loop')                     # START / EXIT rows: no value
a.w(0x3600, 0xE543); lea_a0('TRVADDR'); a.w(0x2270, 0x3000)      # a1 = TRVADDR[row]
a.w(0x0C00, 0x0001); a.bcc_s(BNE, 'tr_mx')
a.w(0x7000, 0x1039); a.l(RAM_TRSTG); lea_a0('TRPCOUNT'); a.w(0x1430, 0x0000)   # d2 = point count
a.bcc_s(BRA, 'tr_ch')
a.L('tr_mx')
lea_a0('TRMAX'); a.w(0x1430, 0x0000)                             # d2 = value count of the row
a.L('tr_ch')
a.w(0x7600, 0x1611)                                              # moveq #0,d3 / move.b (a1),d3
a.w(0x0801, 0x0003); a.bcc_s(BEQ, 'tr_lf')
a.w(0x5203, 0xB602); a.bcc_s(BCS, 'tr_st'); a.w(0x7600); a.bcc_s(BRA, 'tr_st')   # Right: wrap to 0
a.L('tr_lf')
a.w(0x5303); a.bcc_s(0x6A, 'tr_st'); a.w(0x1602, 0x5303)         # Left: wrap to count-1
a.L('tr_st')
a.w(0x1283)                                                      # move.b d3,(a1)
a.w(0x4A39); a.l(RAM_TRSEL); a.bcc_s(BNE, 'tr_mv2')
a.w(0x4239); a.l(RAM_TRPNT)                                      # new stage: back to its first point
a.L('tr_mv2'); a.bcc_w(BRA, 'tr_mv')
a.L('tr_start')
if not TRAIN_SPEED: a.w(0x0C39, 0x0006); a.l(RAM_TRSEL); a.bcc_w(BEQ, 'tr_exit')   # EXIT row
a.w(0x13FC, 0x0001); a.l(RAM_TRAIN)                              # training start
tr_clear_restore()
go_diff(waited=False)                                            # difficulty screen, then the game
a.L('tr_exit')
tr_clear_restore()
beep(); a.bcc_w(BRA, 'mn_draw')

# --- Music tempo: the Z80 handler (patched into the driver image) skips the sequencer on 1 tick in 6 when the
# flag byte at Z80 $17FF is set. SETTEMPO sets it on NTSC when RAM_TEMPO = 0 (PAL already runs at 50 Hz).
a.L('SETTEMPO')
a.w(0x7000)                                          # moveq #0,d0
a.w(0x4A39); a.l(RAM_TEMPO); a.bcc_s(BNE, 'stp_w')
a.w(0x0839, 0x0006); a.l(0xA10001); a.bcc_s(BNE, 'stp_w')   # PAL console
a.w(0x7001)
a.L('stp_w')
a.w(0x13C0); a.l(RAM_TEMPOFX)
a.w(0x33FC, 0x0100); a.l(0xA11100)                   # Z80 bus request
a.L('stp_b'); a.w(0x0839, 0x0000); a.l(0xA11100); a.bcc_s(BNE, 'stp_b')
a.w(0x13C0); a.l(0xA017FF)
a.w(0x33FC, 0x0000); a.l(0xA11100)
a.w(RTS)

# --- Music player: TRACK, MODE (one / all in turn), TEMPO, PLAY, STOP, EXIT (rows 14-24)
def mu_sel():
    a.w(0x7000, 0x1039); a.l(RAM_MUSEL); a.w(0x7200, 0xB003, 0x6602, 0x7201)
MU_ROWS_FIX = opt('MU_ROWS_FIX', True)   # approved 2026-12-04: Start/A/C on MODE or TEMPO change the value (like Options) instead of restarting the track
MU_ALL_FIX = opt('MU_ALL_FIX', True)     # approved 2026-12-04: the play-all counter runs in ONE mode too (wrapping a loop at a time), so ONE -> ALL moves on when the current pass ends
MU_LOOPS = {0x01: 2432, 0x02: 3008, 0x03: 2816, 0x04: 2592, 0x05: 2048, 0x06: 1792, 0x1E: 1664}   # loop lengths, 60 Hz frames (NOTES)
MU_SWITCH = opt('MU_SWITCH', True)     # approved 2026-12-04: stop the playing track first, so a new pick always takes over
def mu_play():                         # play track RAM_MUTRK, reset the play-all counter
    if MU_SWITCH: a.w(0x70FE); jsr(0x3466)                  # moveq #-2,d0 / jsr $3466   ($FE: stop all sound)
    a.w(0x7000, 0x1039); a.l(RAM_MUTRK); lea_a0('MUIDS'); a.w(0x1030, 0x0000)   # d0 = id
    jsr(0x3466)
    a.w(0x13FC, 0x0001); a.l(RAM_MUPLAY); a.w(0x4279); a.l(RAM_MUCNT)
a.L('MUSIC')
beep(); a.w(0x4239); a.l(RAM_MUSEL)
a.L('mu_draw')
a.w(0x7600)
a.L('mu_dl')
mu_sel()
a.w(0x3003, 0xD040, 0xD041, 0xE540)
lea_a0('MULBL'); a.w(0x2070, 0x0000); jsr(0x8062)
a.w(0x0C03, 0x0003); a.bcc_s(BCC, 'mu_nx')
a.w(0x7400)
lea_a0('MUVADDR'); a.w(0x3003, 0xE540, 0x2270, 0x0000, 0x1411)
lea_a0('MUVBASE'); a.w(0x3003, 0xE540, 0x2270, 0x0000)
mu_sel()
a.w(0x3002, 0xD040, 0xD041, 0xE540, 0x2071, 0x0000)
jsr(0x8062)
a.L('mu_nx')
a.w(0x5203, 0x0C03, 0x0006); a.bcc_s(BCS, 'mu_dl')
a.L('mu_loop')
wait1()
# play all: advance when the tempo-weighted counter passes the track's length (in 60 Hz driver ticks * 6)
a.w(0x4A39); a.l(RAM_MUPLAY); (a.bcc_w if MU_ALL_FIX else a.bcc_s)(BEQ, 'mu_in')
if not MU_ALL_FIX: a.w(0x4A39); a.l(RAM_MUALL); (a.bcc_w if MU_ALL_FIX else a.bcc_s)(BEQ, 'mu_in')
a.w(0x7006, 0x4A39); a.l(RAM_TEMPOFX); a.bcc_s(BEQ, 'mu_c6'); a.w(0x7005)   # +6 per frame, +5 when skipping
a.L('mu_c6')
a.w(0xD179); a.l(RAM_MUCNT)                          # add.w d0,(MUCNT)
a.w(0x7000, 0x1039); a.l(RAM_MUTRK); a.w(0xD040)     # d0 = track*2
lea_a0('MULEN'); a.w(0x3030, 0x0000)                 # move.w 0(a0,d0.w),d0
a.w(0xB079); a.l(RAM_MUCNT); (a.bcc_w if MU_ALL_FIX else a.bcc_s)(BHI, 'mu_in')   # cmp.w (MUCNT),d0 / bhi  not yet
if MU_ALL_FIX:                                       # ONE: stay on this track, keep the counter on a loop boundary
    a.w(0x4A39); a.l(RAM_MUALL); a.bcc_s(BNE, 'mu_adv')
    a.w(0x7200, 0x1239); a.l(RAM_MUTRK); a.w(0xD241)  # moveq #0,d1 / move.b (MUTRK),d1 / add.w d1,d1
    lea_a0('MULOOP'); a.w(0x3230, 0x1000)             # move.w 0(a0,d1.w),d1   loop length * 6
    a.bcc_s(BEQ, 'mu_sat')                           # a jingle: hold the counter at its end
    a.w(0x9379); a.l(RAM_MUCNT); (a.bcc_w if MU_ALL_FIX else a.bcc_s)(BRA, 'mu_in')   # sub.w d1,(MUCNT)   back one loop
    a.L('mu_sat'); a.w(0x33C0); a.l(RAM_MUCNT); (a.bcc_w if MU_ALL_FIX else a.bcc_s)(BRA, 'mu_in')   # move.w d0,(MUCNT)
    a.L('mu_adv')
a.w(0x5239); a.l(RAM_MUTRK)
a.w(0x0C39, len(MU_TRACKS)); a.l(RAM_MUTRK); a.bcc_s(BCS, 'mu_np'); a.w(0x4239); a.l(RAM_MUTRK)
a.L('mu_np')
mu_play(); a.bcc_w(BRA, 'mu_draw')
a.L('mu_in')
edges(); cancel('mu_exit')
a.w(0x0801, 0x0000); a.bcc_s(BEQ, 'mu_nu')
a.w(0x5339); a.l(RAM_MUSEL); a.bcc_s(0x6A, 'mu_mv')
a.w(0x13FC, 0x0005); a.l(RAM_MUSEL); a.bcc_s(BRA, 'mu_mv')
a.L('mu_nu')
a.w(0x0801, 0x0001); a.bcc_s(BEQ, 'mu_nd')
a.w(0x5239); a.l(RAM_MUSEL)
a.w(0x0C39, 0x0006); a.l(RAM_MUSEL); a.bcc_s(BCS, 'mu_mv')
a.w(0x4239); a.l(RAM_MUSEL)
a.L('mu_mv'); beep(); a.bcc_w(BRA, 'mu_draw')
a.L('mu_nd')
a.w(0x0801, 0x0007); a.bcc_w(BNE, 'mu_start')
a.w(0x0201, 0x000C); a.bcc_w(BEQ, 'mu_loop')                     # Left / Right
a.L('mu_lr')
a.w(0x7000, 0x1039); a.l(RAM_MUSEL)
a.w(0x0C00, 0x0003); a.bcc_w(BCC, 'mu_loop')
a.w(0x3600, 0xE543); lea_a0('MUVADDR'); a.w(0x2270, 0x3000)
lea_a0('MUMAX'); a.w(0x1430, 0x0000)
a.w(0x7600, 0x1611)
a.w(0x0801, 0x0003); a.bcc_s(BEQ, 'mu_lf')
a.w(0x5203, 0xB602); a.bcc_s(BCS, 'mu_st'); a.w(0x7600); a.bcc_s(BRA, 'mu_st')
a.L('mu_lf')
a.w(0x5303); a.bcc_s(0x6A, 'mu_st'); a.w(0x1602, 0x5303)
a.L('mu_st')
a.w(0x1283)
jsr_l('SETTEMPO')                                    # (harmless for the other rows)
a.bcc_w(BRA, 'mu_mv')
a.L('mu_start')
a.w(0x7000, 0x1039); a.l(RAM_MUSEL)
if MU_ROWS_FIX:                                      # MODE / TEMPO: confirm = Right (change the value), no restart
    a.w(0x5300, 0x0C00, 0x0001); a.bcc_s(BHI, 'mu_s2')   # subq.b #1,d0 / cmpi.b #1,d0 / bhi  (rows 1-2 -> 0-1)
    if VALUE_LR: a.bcc_w(BRA, 'mu_loop')             # values change with Left/Right only
    else: a.w(0x7208); a.bcc_w(BRA, 'mu_lr')         # moveq #8,d1 (Right)
    a.L('mu_s2'); a.w(0x5200)                        # addq.b #1,d0   (restore)
a.w(0x0C00, 0x0004); a.bcc_s(BEQ, 'mu_stop')
a.bcc_s(BHI, 'mu_exit')
mu_play(); a.bcc_w(BRA, 'mu_draw')                   # Start on TRACK / MODE / TEMPO / PLAY: play
a.L('mu_stop')
a.w(0x4239); a.l(RAM_MUPLAY); a.w(0x70FE); jsr(0x3466)                # moveq #-2,d0 ($FE: stop all sound)
a.bcc_w(BRA, 'mu_loop')
a.L('mu_exit')
a.w(0x4239); a.l(RAM_MUPLAY); a.w(0x70FE); jsr(0x3466)
a.bcc_w(BRA, 'tr_exit')

# --- Training restart: hold A+B+C+Start for 2 s. Start pauses the game first, so this runs in the pause loop's
# "wait for Start release" ($BA8-$BB6), once per frame. Countdown on the HUD sidebar (window plane, rows 10/12).
RS_ROWS = (10, 12)
# In play only digits and the ROUND/STAGE letters are in VRAM, so the countdown borrows 8 tiles that a full
# 5-stage mdsim run never wrote (every 4th tile from $083) and copies title-font letters into them
# (ROM $E608+, uncompressed, colours 1 white / 5 black = same in the in-game palette 0). Saved and restored.
RS_LETTERS = 'AERSTING'
RS_TILES = {c: 0x083 + 4 * i for i, c in enumerate(RS_LETTERS)}
def font_rom(c): return {'A': 0xE628, 'E': 0xE608, 'R': 0xEBE8, 'S': 0xE648, 'T': 0xEC28, 'I': 0xEAC8, 'N': 0xEB68, 'G': 0xEA88}[c]
def win_addr(row): return 0x1000 + (row * 64 + 30) * 2      # window nametable $1000, 64 wide, sidebar cols 30-39
def vdp_cmd(addr, write): return (0x40000000 if write else 0) | ((addr & 0x3FFF) << 16) | (addr >> 14)
def ints_off(): a.w(0x40E7, 0x007C, 0x0700)              # move sr,-(sp) / ori #$700,sr
def ints_on(): a.w(0x46DF)                               # move (sp)+,sr
a.L('HOLDCHK')
a.w(0x48E7, 0x40C0)                                      # movem.l d1/a0/a1,-(sp)
a.w(0x4A39); a.l(RAM_INTRAIN); a.bcc_w(BEQ, 'hc_out')
a.w(0x1039); a.l(0xFF0059); a.w(0x0200, 0x00F0, 0x0C00, 0x00F0)   # move.b pad,d0 / andi.b #$F0 / cmpi.b #$F0
a.bcc_w(BNE, 'hc_rel')
a.w(0x5239); a.l(RAM_RSCNT); a.w(0x1039); a.l(RAM_RSCNT)
a.w(0x0C00, 0x0001); a.bcc_w(BNE, 'hc_c2')
ints_off()                                               # first frame: save rows and tiles, load letters, draw
for i, c in enumerate(RS_LETTERS):
    t = RS_TILES[c]
    a.w(0x23FC); a.l(vdp_cmd(t * 32, False)); a.l(0xC00004)
    a.w(0x43F9); a.l(RAM_RSTILE + i * 32); a.w(0x720F)    # lea buf,a1 / moveq #15,d1
    a.L('hc_ts%d' % i); a.w(0x32F9); a.l(0xC00000); a.dbf(1, 'hc_ts%d' % i)
    a.w(0x23FC); a.l(vdp_cmd(t * 32, True)); a.l(0xC00004)
    a.w(0x43F9); a.l(font_rom(c)); a.w(0x720F)
    a.L('hc_tl%d' % i); a.w(0x33D9); a.l(0xC00000); a.dbf(1, 'hc_tl%d' % i)
for i, r in enumerate(RS_ROWS):
    a.w(0x23FC); a.l(vdp_cmd(win_addr(r), False)); a.l(0xC00004)
    a.w(0x43F9); a.l(RAM_RSBUF + i * 20); a.w(0x7209)     # lea buf,a1 / moveq #9,d1
    a.L('hc_sv%d' % i); a.w(0x32F9); a.l(0xC00000); a.dbf(1, 'hc_sv%d' % i)   # move.w ($C00000),(a1)+
lea_a0('rs_l1'); jsr(0x8062); lea_a0('rs_l2'); jsr(0x8062)
ints_on(); a.bcc_w(BRA, 'hc_out')
a.L('hc_c2')
a.w(0x0C00, 61); a.bcc_s(BNE, 'hc_c3')
ints_off(); lea_a0('rs_l3'); jsr(0x8062); ints_on(); a.bcc_w(BRA, 'hc_out')
a.L('hc_c3')
a.w(0x0C00, 121); a.bcc_w(BCS, 'hc_out')
jsr_l('rs_restore')                                      # 2 s: restart from the training point
a.w(0x4239); a.l(RAM_RSCNT); a.w(0x4239); a.l(RAM_PAUSED)
a.w(0x13FC, 0x0001); a.l(RAM_TRAIN); a.w(0x13FC, 0x0001); a.l(RAM_BLOCKB)   # fingers are still on B
a.w(0x2E79); a.l(RAM_TRSP)                               # movea.l (TRSP),sp
a.jmp(0xA4E)                                             # the game-start path the difficulty screen takes
a.L('hc_rel')
a.w(0x4A39); a.l(RAM_RSCNT); a.bcc_s(BEQ, 'hc_out')
a.w(0x4239); a.l(RAM_RSCNT); jsr_l('rs_restore')         # let go early: put the sidebar back, stay paused
a.L('hc_out')
a.w(0x4CDF, 0x0302)                                      # movem.l (sp)+,d1/a0/a1
a.w(0x0839, 0x0007); a.l(0xFF0059)                       # original: btst #7,($FF0059)  (caller: bne.s $BA8)
a.w(RTS)
a.L('rs_restore')
ints_off()
for i, r in enumerate(RS_ROWS):
    a.w(0x23FC); a.l(vdp_cmd(win_addr(r), True)); a.l(0xC00004)
    a.w(0x43F9); a.l(RAM_RSBUF + i * 20); a.w(0x7209)
    a.L('rs_rs%d' % i); a.w(0x33D9); a.l(0xC00000); a.dbf(1, 'rs_rs%d' % i)  # move.w (a1)+,($C00000)
for i, c in enumerate(RS_LETTERS):
    a.w(0x23FC); a.l(vdp_cmd(RS_TILES[c] * 32, True)); a.l(0xC00004)
    a.w(0x43F9); a.l(RAM_RSTILE + i * 32); a.w(0x720F)
    a.L('rs_tr%d' % i); a.w(0x33D9); a.l(0xC00000); a.dbf(1, 'rs_tr%d' % i)
ints_on(); a.w(RTS)

# --- bomb button ($1D4A "btst #5,d0 / beq.s $1D62"): holding B repeats a bomb every 40 frames. After a training
# restart B is still held, so it is ignored until released once. Not pressed -> return to $1D62 (+$12).
a.L('BOMBIN')
a.w(0x0800, 0x0005); a.bcc_s(BEQ, 'bi_no')
a.w(0x4A39); a.l(RAM_BLOCKB); a.bcc_s(BNE, 'bi_skip')
a.w(RTS)                                                 # pressed: continue at $1D50
a.L('bi_no'); a.w(0x4239); a.l(RAM_BLOCKB)
a.L('bi_skip'); a.w(0x0697, 0x0000, 0x0012); a.w(RTS)   # addi.l #$12,(sp)

# --- Focus shot (A). $1D06 picks the fire repeat: C ($40) -> every 5 frames, A only -> every 25. FOCFIRE gives A
# C's rate; FOCSPD replaces "add.w 52(a6),d0 / move.w d0,16(a6)" at $1D8A with the fixed focus speed while A is
# held and C is not. Original rules: untouched.
a.L('FOCFIRE')                          # at $1D0E: replaces "andi.w #$40,d2 / beq.s $1D16"; return $1D14 = fast
a.w(0x0242, 0x0040); a.bcc_s(BNE, 'ff_fast')
if FOCUS:
    if_original('ff_slow')
    a.w(0x0839, 0x0004); a.l(0xFF0059); a.bcc_s(BNE, 'ff_fast')
a.L('ff_slow'); a.w(0x5497)             # addq.l #2,(sp)  -> $1D16 (keeps the slow repeat)
a.L('ff_fast'); a.w(RTS)
a.L('FOCSPD')
if FOCUS:
    if_original('fs_n')
    a.w(0x0839, 0x0004); a.l(0xFF0059); a.bcc_s(BEQ, 'fs_n')     # A held
    if not FOCUS_OVERRIDE: a.w(0x0839, 0x0006); a.l(0xFF0059); a.bcc_s(BNE, 'fs_n')     # and not C
    a.w(0x0640, FOCUS_SPEED); a.bcc_s(BRA, 'fs_w')               # addi.w #FOCUS_SPEED,d0
a.L('fs_n'); a.w(0xD06E, 0x0034)        # add.w 52(a6),d0   (original)
a.L('fs_w'); a.w(0x3D40, 0x0010, RTS)   # move.w d0,16(a6)

# --- Pause menu (Redux). Replaces the "wait for Start" loop at $BB8. Dims palette lines 1-3 (line 0 = ship, HUD,
# text stays bright), draws RESUME / MUSIC TEMPO / RESTART STAGE / TITLE into plane A (cells saved and put back),
# with title-font letters copied into the borrowed VRAM tiles. RESUME counts 2, 1 with 2x2 digits.
PM_ROWS, PM_COLS, PM_R0, PM_C0 = 10, 20, 7, 4            # screen rows 7-16, columns 4-23 of the play area
PM_TILES = [0x083 + 4 * k for k in range(20)]           # same never-written tiles the restart countdown borrows
PM_LETTERS = 'PAUSERMICTOHZLG506()'                   # 20 glyphs, one per borrowed tile
PM_FONT = {'A': 58920, 'C': 59912, 'E': 58888, 'G': 60040, 'H': 60072, 'I': 60104, 'L': 60200, 'M': 60232,
           'O': 60296, 'P': 60328, 'R': 60392, 'S': 58952, 'T': 60456, 'U': 60488, 'Z': 60648}
PM_FONT.update({'5': 0xE428, '0': 0xE388, '6': 0xE448, '(': 0xE6A8, ')': 0xE6C8})
PM_DIGIT = {'1': 58280, '2': 58312}
PM_DIGIT_NATIVE = opt('PM_DIGIT_NATIVE', False)   # trial: resume countdown in the game's own 8x8 digits (as the score / continue screen), not doubled
PM_OUTLINE = opt('PM_OUTLINE', True)    # pause text: keep a 1-px black edge (else white strokes only)
def see_through(tile):
    """Font tile (32 bytes, black = colour 5 fills the background) -> colour 0 (transparent) where it is not
    next to a stroke, so the dimmed game shows around the letters. With PM_OUTLINE, a 1-px black edge stays."""
    h = len(tile) * 2 // 8
    px = [[(tile[y * 4 + x // 2] >> (4 if x % 2 == 0 else 0)) & 15 for x in range(8)] for y in range(h)]
    def stroke(x, y): return 0 <= x < 8 and 0 <= y < h and px[y][x] not in (0, 5)
    out = bytearray()
    for y in range(h):
        row = []
        for x in range(8):
            v = px[y][x]
            if v == 5 and not (PM_OUTLINE and any(stroke(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))): v = 0
            row.append(v)
        for x in range(0, 8, 2): out.append((row[x] << 4) | row[x + 1])
    return bytes(out)
KEEP_ON_TITLE = {RAM_SPEEDSEL, RAM_ORIGINAL, RAM_HIDEHB, RAM_NOBOOST, RAM_TRSTG, RAM_TRPNT, RAM_TRWPN, RAM_TRPWR, RAM_TEMPO,
                 RAM_MUTRK, RAM_MUALL}
def pm_char(ch):
    if ch == ' ': return 0
    return 0x8000 | PM_TILES[PM_LETTERS.index(ch)]
def pm_frame(sel, tempo):
    g = [[0] * PM_COLS for _ in range(PM_ROWS)]
    def put(r, c, t):
        for i, ch in enumerate(t): g[r][c + i] = pm_char(ch)
    put(0, 5, 'PAUSE')
    items = ['RESUME', 'MUSIC TEMPO  ' + ('60HZ' if tempo else '50HZ'), 'RESTART STAGE', 'TITLE']
    for i, it in enumerate(items):
        put(3 + 2 * i, 0, ('(' + it + ')') if i == sel else ' ' + it + ' ')
    return [w for row in g for w in row]
def pm_count_frame():
    g = [[0] * PM_COLS for _ in range(PM_ROWS)]
    for k, (r, c) in enumerate(((6, 10), (6, 11), (7, 10), (7, 11))): g[r][c] = 0x8000 | PM_TILES[15 + k]
    return [w for row in g for w in row]
def big_digit(rom, addr):
    """8x8 font digit -> 16x16, as 4 tiles (TL, TR, BL, BR). PM_DIGIT_NATIVE: the digit at its own size,
    centred in the 16x16 block (background colour 5 around it, which see_through() clears)."""
    px = [[(rom[addr + y * 4 + x // 2] >> (4 if x % 2 == 0 else 0)) & 15 for x in range(8)] for y in range(8)]
    if PM_DIGIT_NATIVE:
        g = [[5] * 16 for _ in range(16)]
        for y in range(8):
            for x in range(8): g[4 + y][4 + x] = px[y][x]
        out = bytearray()
        for ty, tx in ((0, 0), (0, 1), (1, 0), (1, 1)):
            for y in range(8):
                for x in range(0, 8, 2): out.append((g[ty * 8 + y][tx * 8 + x] << 4) | g[ty * 8 + y][tx * 8 + x + 1])
        return bytes(out)
    out = bytearray()
    for ty, tx in ((0, 0), (0, 1), (1, 0), (1, 1)):
        for y in range(8):
            for x in range(0, 8, 2):
                a = px[(ty * 8 + y) // 2][(tx * 8 + x) // 2]; b = px[(ty * 8 + y) // 2][(tx * 8 + x + 1) // 2]
                out.append((a << 4) | b)
    return bytes(out)
_pmc_n = 0
def pm_cell_addr():
    """d3 = row, d4 = column of the menu box -> d0 = VRAM address of that plane A cell (plane A at $0000, 64x32)."""
    a.w(0x3039); a.l(RAM_PMRB); a.w(0xD043, 0x0240, 0x001F, 0xED48)   # move.w RB,d0 / add.w d3,d0 / andi #31 / lsl.w #6
    a.w(0x3239); a.l(RAM_PMCB); a.w(0xD244, 0x0241, 0x003F, 0xD041, 0xD040)   # col: +d4, &63; add; *2
    a.w(0x0280, 0x0000, 0xFFFF, 0x4840)                       # andi.l #$FFFF,d0 / swap d0
def pm_cells(kind):
    """kind 'save': plane -> PMSAVE; 'restore': PMSAVE -> plane; 'frame': (a1) frame, 0 = saved cell."""
    global _pmc_n
    _pmc_n += 1; lab = 'pmc_%s%d' % (kind, _pmc_n)
    a.w(0x45F9); a.l(RAM_PMSAVE)                              # lea PMSAVE,a2
    a.w(0x7600)                                               # moveq #0,d3   row
    a.L(lab + '_r'); a.w(0x7800)                              # moveq #0,d4   column
    a.L(lab + '_c')
    pm_cell_addr()
    if kind == 'save':
        a.w(0x23C0); a.l(0xC00004); a.w(0x34F9); a.l(0xC00000)   # move.l d0,ctrl / move.w data,(a2)+
    else:
        a.w(0x0080, 0x4000, 0x0000, 0x23C0); a.l(0xC00004)    # ori.l #$40000000,d0 / move.l d0,ctrl
        if kind == 'restore':
            a.w(0x33DA); a.l(0xC00000)                        # move.w (a2)+,data
        else:
            a.w(0x3019, 0x6602, 0x3012, 0x548A)               # move.w (a1)+,d0 / bne +2 / move.w (a2),d0 / addq.l #2,a2
            a.w(0x33C0); a.l(0xC00000)
    a.w(0x5244, 0x0C44, PM_COLS); a.bcc_s(BCS, lab + '_c')     # addq #1,d4 / cmpi #20,d4
    a.w(0x5243, 0x0C43, PM_ROWS); a.bcc_w(BCS, lab + '_r')
def pm_tiles(save):
    a.w(0x45F9); a.l(RAM_PMTILE)
    for k, t in enumerate(PM_TILES):
        a.w(0x23FC); a.l(vdp_cmd(t * 32, not save)); a.l(0xC00004); a.w(0x720F)
        a.L('pmt%d%d' % (save, k))
        if save: a.w(0x34F9); a.l(0xC00000)
        else: a.w(0x33DA); a.l(0xC00000)
        a.dbf(1, 'pmt%d%d' % (save, k))
def pm_upload(slot, label):                                    # 16 words from ROM label into a borrowed tile
    a.w(0x23FC); a.l(vdp_cmd(PM_TILES[slot] * 32, True)); a.l(0xC00004)
    a.w(0x43F9); a.fix.append(('l', len(a.b), label)); a.l(0); a.w(0x720F)
    a.L('pmu_%s_%d' % (label, slot)); a.w(0x33D9); a.l(0xC00000); a.dbf(1, 'pmu_%s_%d' % (label, slot))
a.L('PMENU')
a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_w(BNE, 'pm_orig')
a.w(0x48E7, 0x7CE0)                                           # movem.l d1-d5/a0-a2,-(sp)
a.w(0x4239); a.l(RAM_PMSEL)
ints_off()
a.w(0x33FC, 0x918F); a.l(0xC00004)                            # window = sidebar only (a bomb may have left it full)
a.w(0x23FC); a.l(0x00200020); a.l(0xC00004)                   # CRAM read from colour 16 (lines 1-3)
a.w(0x43F9); a.l(RAM_PMPAL); a.w(0x722F)
a.L('pm_pr'); a.w(0x3039); a.l(0xC00000); a.w(0x0240, 0x0EEE, 0x32C0); a.dbf(1, 'pm_pr')
a.w(0x23FC); a.l(0xC0200000); a.l(0xC00004)                   # CRAM write from colour 16: halved
a.w(0x43F9); a.l(RAM_PMPAL); a.w(0x722F)
a.L('pm_pd'); a.w(0x3019, 0xE248, 0x0240, 0x0EEE, 0x33C0); a.l(0xC00000); a.dbf(1, 'pm_pd')
a.w(0x23FC); a.l(0x00000010); a.l(0xC00004)                   # VSRAM read: plane A vertical scroll
a.w(0x3039); a.l(0xC00000); a.w(0x0240, 0x03FF, 0xE648, 0x5E40)   # & $3FF / lsr #3 / + 7 (first menu row)
a.w(0x33C0); a.l(RAM_PMRB)
a.w(0x23FC); a.l(vdp_cmd(0x3000, False)); a.l(0xC00004)       # plane A horizontal scroll
a.w(0x3039); a.l(0xC00000); a.w(0xE640, 0x4440, 0x5840)       # asr #3 / neg / + 4 (first menu column)
a.w(0x33C0); a.l(RAM_PMCB)
pm_cells('save'); pm_tiles(True)
for k, ch in enumerate(PM_LETTERS):
    a.w(0x23FC); a.l(vdp_cmd(PM_TILES[k] * 32, True)); a.l(0xC00004)
    a.w(0x43F9); a.fix.append(('l', len(a.b), 'pmg%d' % k)); a.l(0); a.w(0x720F)
    a.L('pm_l%d' % k); a.w(0x33D9); a.l(0xC00000); a.dbf(1, 'pm_l%d' % k)
ints_on()
a.L('pm_draw')
a.w(0x7000, 0x1039); a.l(RAM_PMSEL); a.w(0xD040)              # d0 = sel*2
a.w(0x4A39); a.l(RAM_TEMPO); a.bcc_s(BEQ, 'pm_t0'); a.w(0x5240)
a.L('pm_t0'); a.w(0xC0FC, PM_ROWS * PM_COLS * 2)              # mulu #400,d0
a.w(0x43F9); a.fix.append(('l', len(a.b), 'PMFRAMES')); a.l(0); a.w(0xD3C0)   # lea frames,a1 / adda.l d0,a1
ints_off(); pm_cells('frame'); ints_on()
a.L('pm_loop')
wait1(); edges(); cancel('pm_bres')
a.w(0x0801, 0x0000); a.bcc_s(BEQ, 'pm_nu')
a.w(0x5339); a.l(RAM_PMSEL); a.bcc_s(0x6A, 'pm_mv')
a.w(0x13FC, 0x0003); a.l(RAM_PMSEL); a.bcc_s(BRA, 'pm_mv')
a.L('pm_nu')
a.w(0x0801, 0x0001); a.bcc_s(BEQ, 'pm_nd')
a.w(0x5239); a.l(RAM_PMSEL)
a.w(0x0C39, 0x0004); a.l(RAM_PMSEL); a.bcc_s(BCS, 'pm_mv')
a.w(0x4239); a.l(RAM_PMSEL)
a.L('pm_mv'); beep(); a.bcc_w(BRA, 'pm_draw')
a.L('pm_nd')
a.w(0x7000, 0x1039); a.l(RAM_PMSEL)
a.w(0x0C00, 0x0001); a.bcc_s(BNE, 'pm_nt')
a.w(0x0201, 0x000C if VALUE_LR else 0x008C); (a.bcc_w if MENU_BUTTONS else a.bcc_s)(BEQ, 'pm_loop')   # tempo row: Left / Right (/ Start) toggle
a.w(0x0A39, 0x0001); a.l(RAM_TEMPO); jsr_l('SETTEMPO'); a.bcc_s(BRA, 'pm_mv')
a.L('pm_nt')
a.w(0x0801, 0x0007); a.bcc_w(BEQ, 'pm_loop')                  # Start
a.w(0x4A00); a.bcc_s(BEQ, 'pm_resume')
a.w(0x0C00, 0x0002); a.bcc_w(BEQ, 'pm_restart')
a.bcc_w(BRA, 'pm_title')
if MENU_BUTTONS:                                              # (the code above ends in bra pm_title)
    a.L('pm_bres')                                            # B = resume; B is the bomb, so ignore it until released
    a.w(0x13FC, 0x0001); a.l(RAM_BLOCKB)
a.L('pm_resume')                                              # countdown 2, 1 with big digits, then play
for dig in '21':
    ints_off()
    for k in range(4):
        a.w(0x23FC); a.l(vdp_cmd(PM_TILES[15 + k] * 32, True)); a.l(0xC00004)
        a.w(0x43F9); a.fix.append(('l', len(a.b), 'pmbig%s' % dig)); a.l(0)
        a.w(0x41E9, k * 32)                                   # lea k*32(a1),a0
        a.w(0x720F); a.L('pmb%s%d' % (dig, k)); a.w(0x33D8); a.l(0xC00000); a.dbf(1, 'pmb%s%d' % (dig, k))
    a.w(0x43F9); a.fix.append(('l', len(a.b), 'PMCOUNT')); a.l(0)
    pm_cells('frame'); ints_on()
    a.w(0x7A27)                                               # moveq #39,d5
    a.L('pmw%s' % dig); wait1(); a.dbf(5, 'pmw%s' % dig)
jsr_l('pm_clean')
a.w(0x4CDF, 0x073E)                                           # movem.l (sp)+,d1-d5/a0-a2
a.jmp(0xBC8)                                                  # original resume (PAUSEOFF: music back)
a.L('pm_restart')                                             # RESTART STAGE: this stage's start, from zero
jsr_l('pm_clean')
a.w(0x4239); a.l(RAM_PAUSED)
a.w(0x13F9); a.l(0xFF0035); a.l(RAM_PRSTG)                    # move.b (area).l,(PRSTG).l
a.w(0x13FC, 0x0001); a.l(RAM_PRESTART); a.w(0x13FC, 0x0001); a.l(RAM_TRAIN)
a.w(0x2E79); a.l(RAM_TRSP); a.jmp(0xA4E)
a.L('pm_title')                                               # TITLE: soft reset that keeps the options
a.w(0x70FE); jsr(0x3466)                                      # stop the music
a.w(0x23FC); a.l(WARM_MAGIC); a.l(RAM_WARM)
a.w(0x46FC, 0x2700); a.jmp(0x200)                             # move #$2700,sr / boot

# Boot RAM clear ($2BA-$2C9, jumped to with RAM untouched): on a TITLE reset (magic set) keep the option bytes
# of $FF1C00-$FF1C1F (rules, hitbox, booster, training settings, tempo, music player), clear all else.
a.L('BOOTCLR')
a.w(0x0CB9); a.l(WARM_MAGIC); a.l(RAM_WARM); a.bcc_s(BEQ, 'bc_warm')
a.w(0x41F9); a.l(0xFF0000); a.w(0x303C, 0x3FFF)
a.L('bc_c1'); a.w(0x4298); a.dbf(0, 'bc_c1')
a.jmp(0x2CA)
a.L('bc_warm')
a.w(0x4CF9, 0x02FE); a.l(0xFF1C00)                            # movem.l ($FF1C00).l,d1-d7/a1  (32 bytes)
a.w(0x41F9); a.l(0xFF0000); a.w(0x303C, 0x3FFF)
a.L('bc_c2'); a.w(0x4298); a.dbf(0, 'bc_c2')
a.w(0x48F9, 0x02FE); a.l(0xFF1C00)                            # movem.l d1-d7/a1,($FF1C00).l
for k in range(8):                                            # keep only the option bytes
    m = 0
    for j in range(4):
        if 0xFF1C00 + 4 * k + j in KEEP_ON_TITLE: m |= 0xFF << (24 - 8 * j)
    a.w(0x02B9); a.l(m); a.l(0xFF1C00 + 4 * k)                # andi.l #mask,(addr).l
a.jmp(0x2CA)
a.L('pm_clean')                                               # put back cells, tiles, palette
ints_off(); pm_cells('restore'); pm_tiles(False)
a.w(0x23FC); a.l(0xC0200000); a.l(0xC00004)
a.w(0x43F9); a.l(RAM_PMPAL); a.w(0x722F)
a.L('pm_pw'); a.w(0x33D9); a.l(0xC00000); a.dbf(1, 'pm_pw')
ints_on(); a.w(RTS)
a.L('pm_orig')                                                # Original rules: the plain pause
a.w(0x7000); jsr(0x2D94)
a.w(0x0839, 0x0007); a.l(0xFF0059); a.bcc_s(BEQ, 'pm_orig')
a.jmp(0xBC8)

# --- P chip stock cap ($3B32: "addq.w #1,(a0) / bsr.w $2FB8"): once the weapon is maxed, chips are stored in
# $FF003A (shown on the sidebar, converted back into levels on respawn). Redux keeps at most CHIP_STORE_CAP.
a.L('CHIPADD')
a.w(0x5250)                                   # addq.w #1,(a0)   (original)
if CHIP_STORE_CAP:
    if_original('ca_r')
    a.w(0x0C50, CHIP_STORE_CAP); a.bcc_s(0x63, 'ca_r')        # cmpi.w #cap,(a0) / bls
    a.w(0x30BC, CHIP_STORE_CAP)                               # move.w #cap,(a0)
    if CHIP_FULL_BONUS:                                       # stock already full: the 5000 bonus, like S / same-
        a.w(0x588F); a.jmp(0x3B74)                            # colour weapon / bombs at 10 (popup + score)
a.L('ca_r'); a.jmp(0x2FB8)                                    # bsr $2FB8 tail (it returns to $3B38)

# --- game start, just before the first stage build ($B5A): place a training start
a.L('TRAINGO')
a.w(0x23CF); a.l(RAM_TRSP)                                       # move.l sp,(TRSP): every game's restart level
a.w(0x4A39); a.l(RAM_TRAIN); a.bcc_w(BEQ, 'tg_x')
a.w(0x0839, 0x0007); a.l(0xFF0001); a.bcc_w(BNE, 'tg_x')         # not in the demo
a.w(0x4239); a.l(RAM_TRAIN)
a.w(0x48E7, 0x4080)                                              # movem.l d1/a0,-(sp)
a.w(0x4A39); a.l(RAM_PRESTART); a.bcc_s(BNE, 'tg_pr')
a.w(0x13FC, 0x0001); a.l(RAM_INTRAIN)                            # training start
a.w(0x13FC, 0x0001); a.l(RAM_TRSPAWN)
a.w(0x7000, 0x1039); a.l(RAM_TRSTG)
lea_a0('TRPSTART'); a.w(0x7200, 0x1230, 0x0000)                  # d1 = first index of the stage
a.w(0x1039); a.l(RAM_TRPNT); a.w(0xD240)                         # + point
a.bcc_s(BRA, 'tg_set')
a.L('tg_pr')                                                     # pause-menu restart: stage start, from zero
a.w(0x4239); a.l(RAM_PRESTART)
a.w(0x7000, 0x1039); a.l(RAM_PRSTG)
lea_a0('TRPSTART'); a.w(0x7200, 0x1230, 0x0000)                  # d1 = the stage's first point
a.L('tg_set')
a.w(0xD241, 0xD241)                                              # d1 * 4
lea_a0('TRPTAB')
a.w(0x33F0, 0x1000); a.l(0xFF0032)                               # progress (the build rewinds it to the target)
a.w(0x33F0, 0x1002); a.l(0xFF0038)                               # music of that point
a.w(0x08F9, 0x0000); a.l(0xFF002F)                               # first spawn plays $FF0038
a.w(0x4CDF, 0x0102)                                              # movem.l (sp)+,d1/a0
a.L('tg_x')
a.w(0x7000); a.jmp(0x2D94)                                       # original: moveq #0,d0 / bra.w $2D94

a.L('SUBT')                                   # title setup: PUSH START BUTTON (as $CAC did), then the subtitle
a.w(0x41F9); a.l(0x8082); jsr(0x8062)
lea_a0('subtxt'); jsr(0x8062)
a.w(0x4E75)
SUB_COL = 33 - len(SUBTITLE)
a.L('subtxt'); a.w(*text_line(13, SUBTITLE, col=SUB_COL, width=len(SUBTITLE)))
a.L('subclr'); a.w(*text_line(13, '', col=SUB_COL, width=len(SUBTITLE)))
# --- rank on the HUD (Redux rules). The HUD text routine at $2FDC draws ROUND (row 3) and STAGE (row 5);
#     Redux draws STAGE on row 4 and RANK(nn) on row 5. R A N K are HUD-style tiles (colour 9) kept in
#     tiles $F3/$F7/$FB/$FF (the unused right end of window rows 28-31), reloaded with every HUD redraw.
#     RANKHUD (every frame, from the booster pass) redraws the two digits when $FF0052 changes.
RANK_TILES = (0xF3, 0xF7, 0xFB, 0xFF)   # window nametable rows 28-31, cols 48-63: never shown, never written
def _hud_tile(t, recolor):
    d = open(sys.argv[1], 'rb').read()[0xE388 + (t - 0x3B4) * 32:][:32]
    out = bytearray()
    for b in d:
        hi, lo = b >> 4, b & 15
        out.append(((recolor.get(hi, hi)) << 4) | recolor.get(lo, lo))
    return bytes(out)
def _k_tile():
    pat = [".BC..BC.", ".BC.BC..", ".BCBC...", ".BCC....", ".BCBC...", ".BC.CC..", ".CC..CC.", "........"]
    v = {'.': 5, 'B': 1, 'C': 9}
    return bytes((v[r[x]] << 4) | v[r[x + 1]] for r in pat for x in range(0, 8, 2))
a.L('HUDTXT')                           # replaces $2FDC-$3023, continues at $3024
a.w(0x41F9); a.l(0x814A); jsr(0x8062)   # ROUND (row 3), as before
a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_w(BNE, 'ht_o')
ints_off()
lea_a0('rank_tiles')
for _i, _t in enumerate(RANK_TILES):
    a.w(0x23FC); a.l(vdp_cmd(_t * 32, True)); a.l(0xC00004)
    a.w(0x700F)                         # moveq #15,d0
    a.L('ht_tl%d' % _i); a.w(0x33D8); a.l(0xC00000); a.dbf(0, 'ht_tl%d' % _i)   # move.w (a0)+,($C00000).l
ints_on()
lea_a0('ht_stage'); jsr(0x8062)         # STAGE on row 4
lea_a0('ht_rank'); jsr(0x8062)          # RANK(  ) on row 5
a.w(0x13FC, 0x00FF); a.l(RAM_RANKSHOW)  # force the digits
a.w(0x343C, 0x124A)                     # stage digit address (row 4)
a.bcc_s(BRA, 'ht_d')
a.L('ht_o')
lea_a0('ht_row4'); jsr(0x8062)          # clear row 4 (a Redux HUD may have drawn there)
a.w(0x41F9); a.l(0x815E); jsr(0x8062)   # STAGE (row 5), as before
a.w(0x343C, 0x12CA)
a.L('ht_d')
ints_off()
a.w(0x303C, 0x83B5); a.w(0xD079); a.l(0xFF0036)                 # round digit
a.w(0x23FC); a.l(vdp_cmd(0x11CA, True)); a.l(0xC00004); a.w(0x33C0); a.l(0xC00000)
a.w(0x303C, 0x83B5); a.w(0xD079); a.l(0xFF0034)                 # stage digit at d2
a.w(0x7200, 0x3202, 0x4841)            # moveq #0,d1 / move.w d2,d1 / swap d1   (addr < $4000)
a.w(0x0681, 0x4000, 0x0000)             # addi.l #$40000000,d1  -> VRAM write command
a.w(0x23C1); a.l(0xC00004); a.w(0x33C0); a.l(0xC00000)
ints_on()
a.jmp(0x3024)
a.L('RANKHUD')
a.w(0x4A39); a.l(RAM_ORIGINAL); a.bcc_s(BNE, 'rk_r')
a.w(0x3039); a.l(0xFF0052)              # move.w ($FF0052).l,d0   rank
a.w(0xB039); a.l(RAM_RANKSHOW); a.bcc_s(BEQ, 'rk_r')            # cmp.b (shown).l,d0
a.w(0x13C0); a.l(RAM_RANKSHOW)
a.w(0x0280, 0x0000, 0x00FF)             # andi.l #$FF,d0
a.w(0x80FC, 0x000A)                     # divu.w #10,d0   low = tens, high = ones
a.w(0x3200, 0x4840)                     # move.w d0,d1 / swap d0
a.w(0x0641, 0x83B4, 0x0640, 0x83B4)     # addi.w #$83B4,d1 / addi.w #$83B4,d0
ints_off()
a.w(0x23FC); a.l(vdp_cmd(0x12C8, True)); a.l(0xC00004)
a.w(0x33C1); a.l(0xC00000); a.w(0x33C0); a.l(0xC00000)
ints_on()
a.L('rk_r'); a.w(RTS)


a.L('rank_tiles')
for _t in (_hud_tile(0x3BE, {10: 9}), _hud_tile(0x3C5, {13: 9}), _hud_tile(0x3C1, {10: 9}), _k_tile()):
    a.w(*struct.unpack('>16H', _t))
a.L('ht_stage'); a.w(0x123E, 0x83C3, 0x83C4, 0x83C5, 0x83C6, 0x83C7, 0x83CD, 0x83E5, 0x83CE, 0xFFFF)
a.L('ht_rank'); a.w(0x12BE, *[0x8000 | t for t in RANK_TILES], 0x83CD, 0x83E5, 0x83E5, 0x83CE, 0xFFFF)
a.L('ht_row4'); a.w(0x123E, *([0x83E5] * 8), 0xFFFF)
a.L('MENUPTR')
for i in range(4):
    for sel in (0, 1): a.fix.append(('l', len(a.b), 'mt%d%d' % (i, sel))); a.l(0)
a.L('OPTFLAGS')
_flags = [RAM_ORIGINAL, RAM_HIDEHB, RAM_TEMPO, 0]
if SPEED_OPTION: _flags.insert(SPEED_ROW, RAM_SPEEDSEL)
for f in _flags: a.l(f)
a.L('OPTPTR')
for i in range(N_OPT):
    for val in range(OPT_NV):
        for sel in (0, 1): a.fix.append(('l', len(a.b), 'ot%d%d%d' % (i, val, sel))); a.l(0)
for i in range(4):
    for sel in (0, 1):
        a.L('mt%d%d' % (i, sel)); a.w(*menu_line(i, sel))
for r in range(4):
    a.L('mclr%d' % r); a.w(*text_line(MENU_ROWS[r], ''))
for i in range(N_OPT):
    for val in range(OPT_NV):
        for sel in (0, 1):
            nv = len(OPT_ROWS[i][1]) if OPT_ROWS[i][1] else 1
            a.L('ot%d%d%d' % (i, val, sel)); a.w(*opt_line(i, val if val < nv else 0, sel))
if SPEED_OPTION:
    for r in (22, 24, 26): a.L('opclr%d' % r); a.w(*text_line(r, ''))

TRP = training_points(open(sys.argv[1], 'rb').read())   # tables $1A46/$1A82 of the source ROM
a.L('TRPTAB')
for pts in TRP:
    for q, t, mus in pts: a.w(q, mus)
a.L('TRPSTART'); n = 0
for pts in TRP: a.b.append(n); n += len(pts)
a.L('TRPCOUNT')
for pts in TRP: assert 1 < len(pts) <= 20; a.b.append(len(pts))
a.L('TRMAX'); a.b += bytes(TR_MAX); a.b += b'\0' * ((-len(a.b)) % 2)
a.L('TRVADDR')
for f in TR_VADDR_NAMES: a.l(globals()[f])
a.L('TRVBASE')
for i in range(TR_NV): a.fix.append(('l', len(a.b), 'trvt%d' % i)); a.l(0)
a.L('TRLBL')
for i in range(7):
    for sel in (0, 1): a.fix.append(('l', len(a.b), 'trl%d%d' % (i, sel))); a.l(0)
for i in range(TR_NV):
    a.L('trvt%d' % i)
    for v in range(len(TR_VALUES[i])):
        for sel in (0, 1): a.fix.append(('l', len(a.b), 'trv%d_%d%d' % (i, v, sel))); a.l(0)
for i in range(7):
    for sel in (0, 1): a.L('trl%d%d' % (i, sel)); a.w(*tr_label(i, sel))
for i in range(TR_NV):
    for v in range(len(TR_VALUES[i])):
        for sel in (0, 1): a.L('trv%d_%d%d' % (i, v, sel)); a.w(*tr_value(i, v, sel))
if MENU_BUTTONS: a.L('trclr17'); a.w(*text_line(17, ''))   # the difficulty screen's EASY NORMAL HARD row
for r in range(7):
    a.L('trclr%d' % r); a.w(*text_line(TR_ROWS[r], ''))

a.L('MUIDS'); a.b += bytes(t[0] for t in MU_TRACKS); a.b += b'\0' * (len(a.b) % 2)
a.L('MULEN')
for t in MU_TRACKS: assert t[2] * 6 < 0x10000; a.w(t[2] * 6)
if MU_ALL_FIX:
    a.L('MULOOP')
    for t in MU_TRACKS: a.w(MU_LOOPS.get(t[0], 0) * 6)
a.L('MUMAX'); a.b += bytes([len(MU_TRACKS), 2, 2, 0])
a.L('MUVADDR')
for f in (RAM_MUTRK, RAM_MUALL, RAM_TEMPO): a.l(f)
a.L('MUVBASE')
for i in range(3): a.fix.append(('l', len(a.b), 'muvt%d' % i)); a.l(0)
a.L('MULBL')
for i in range(6):
    for sel in (0, 1): a.fix.append(('l', len(a.b), 'mul%d%d' % (i, sel))); a.l(0)
for i in range(3):
    a.L('muvt%d' % i)
    for v in range(len(MU_VALUES[i])):
        for sel in (0, 1): a.fix.append(('l', len(a.b), 'muv%d_%d%d' % (i, v, sel))); a.l(0)
for i in range(6):
    for sel in (0, 1): a.L('mul%d%d' % (i, sel)); a.w(*mu_label(i, sel))
for i in range(3):
    for v in range(len(MU_VALUES[i])):
        for sel in (0, 1): a.L('muv%d_%d%d' % (i, v, sel)); a.w(*mu_value(i, v, sel))

def hud_line(row, t):                    # sidebar text: priority tiles, HUD blank $83E5
    w = [0x83E5 if c == ' ' else 0x8000 | RS_TILES[c] if c.isalpha() else 0x83B4 + ord(c) - 48 for c in t.ljust(10)[:10]]
    return [win_addr(row)] + w + [0xFFFF]
a.L('rs_l1'); a.w(*hud_line(RS_ROWS[0], 'RESTARTING'))
a.L('rs_l2'); a.w(*hud_line(RS_ROWS[1], '   IN 2'))
a.L('rs_l3'); a.w(*hud_line(RS_ROWS[1], '   IN 1'))

a.L('PMFRAMES')
for sel in range(4):
    for tempo in (0, 1): a.w(*pm_frame(sel, tempo))
a.L('PMCOUNT'); a.w(*pm_count_frame())
_rom = open(sys.argv[1], 'rb').read()
def _see4(t): return b''.join(see_through(t[i:i + 32]) for i in range(0, 128, 32))
a.L('pmbig2'); a.b += _see4(big_digit(_rom, PM_DIGIT['2']))
a.L('pmbig1'); a.b += _see4(big_digit(_rom, PM_DIGIT['1']))
for k, ch in enumerate(PM_LETTERS):
    a.L('pmg%d' % k); a.b += see_through(_rom[PM_FONT[ch]:PM_FONT[ch] + 32])

code = a.done()
L = a.labels
assert FREE + len(code) <= FREE_END

def jsr_b(t): return bytes.fromhex('4EB9') + struct.pack('>I', t)
NOP = bytes.fromhex('4E71')
assert 1 <= CHIPS_PER_LEVEL <= 8

patches = [] if not MENU_BUTTONS else [
    (0x0A36, '0839000700FF00596700FF0E0839000700FF005B6600FF02',
     jsr_b(L['DIFFOK']) + bytes.fromhex('6700FF10') + NOP * 7, 'difficulty screen: A or C (alone) also start'),
]
patches += [
    # addr, expected original bytes, new bytes, note
    (0x1BCE, '52403D41001E', jsr_b(L['SPAWNBOX']), 'spawn: Redux hitbox after template copy'),
    (0x0AB2, '33FC000300FF0050', jsr_b(L['STARTBOMBS']) + NOP, 'starting bombs (new game and continue)'),
    (0x2100, '0C6E0030001C', jsr_b(L['BOMBCMP']), 'bomb blast duration'),
    (0x3B32, '52506100F482', jsr_b(L['CHIPADD']), 'P chip stock cap'),
    (0x3B44, '0C5000056600F91C', jsr_b(L['CHIPCMP']) + NOP, 'chips needed per level'),
    (0x39FC, '0C79000400FF003A', jsr_b(L['CHIPSPR']) + NOP, 'chip sprite: "next chip levels up" check'),
    (0x1C3A, '5B4065001674', jsr_b(L['CHIPSUB1']), 'respawn: stored chips -> level 2'),
    (0x1C4C, '5B40650C33C000FF003A08EE0004001B',
     jsr_b(L['CHIPSUB2']) + bytes.fromhex('6008') + NOP * 4, 'respawn: stored chips -> max (+ bra.s $1C5C)'),
    (0x415C, '3400670000D8', jsr_b(L['CHIPDROP']), 'item drop hook'),
    (0x048A, '526E00120C4500046604', jsr_b(L['SHOTHIT']) + bytes.fromhex('6006') + NOP,
     'shot hit hook (+ bra.s $498, nop)'),
    (0x0494, '00438000', NOP * 2, 'nops (moved into SHOTHIT)'),
    (0x04C6, '4DF900FF0B48', jsr_b(L['BOOST']), 'booster flame pass (after shots vs air enemies)'),
    (0x3B10, '7000302D0034', jsr_b(L['SPDCHIP']), 'speed chip (Down = speed down, trial)'),
    (0x0B9A, '0839000700FF005B66F4', jsr_b(L['PAUSECHK']) + NOP * 2, 'pause: set flag'),
    (0x0BC8, '303900FF0038', jsr_b(L['PAUSEOFF']), 'resume: clear flag'),
    (0x2CB0, '6100D78633FC010000A11100', jsr_b(L['VCOLL']) + NOP * 3, 'vblank: no collisions while paused'),
    (0x1E40, '2D700000000C', jsr_b(L['XBOX']), 'per-frame hitbox width (Redux keeps 2 px)'),
    (0x1E52, '068100061540', jsr_b(L['SHIPSRC']), 'ship graphics source (marked copy)'),
    (0x0624, '610000B0640C', jsr_b(L['PCONT1']), 'ship vs enemy with HP: box test + pixel table'),
    (Z80_DRV + 0x38, 'CDE90A', bytes.fromhex('C36017'), 'Z80: tick handler -> $1760 (tempo)'),
    (Z80_DRV + 0x1760, '00' * len(Z80_TICK), Z80_TICK, 'Z80: tick handler, 1-in-6 skip for music blocks only'),
    (Z80_DRV + 0x17E0, '00' * 16, Z80_MUSTAB, 'Z80: music/effect entry table'),
    (0x1D0E, '024200406702', jsr_b(L['FOCFIRE']), 'fire repeat: A (focus) fires at C\'s rate'),
    (0x1D8A, 'D06E00343D400010', jsr_b(L['FOCSPD']) + NOP, 'movement speed: fixed while focusing (A)'),
    (0x1D4A, '080000056712', jsr_b(L['BOMBIN']), 'bomb button: ignore B after a restart until released'),
    (0x02BA, '41F900FF0000', bytes.fromhex('4EF9') + struct.pack('>I', L['BOOTCLR']), 'boot RAM clear: keep options on a TITLE reset'),
    (0x0BB8, '7000610021D8', bytes.fromhex('4EF9') + struct.pack('>I', L['PMENU']), 'pause: menu instead of "wait for Start"'),
    (0x0BAE, '0839000700FF0059', jsr_b(L['HOLDCHK']) + NOP, 'pause: training restart hold (keeps bne.s $BA8)'),
    (0x0B5A, '700060002236', bytes.fromhex('4EF9') + struct.pack('>I', L['TRAINGO']), 'game start: training position'),
    (0x07E8, '41F90000808260007872', bytes.fromhex('4EF9') + struct.pack('>I', L['SUBT']) + NOP * 2, 'title blink: PUSH START BUTTON + subtitle'),
    (0x4678, '303900FF00D2E45832320000300' + '1E44990413D40001C', jsr_b(L['ENEMYHP']) + NOP * 8, 'enemy HP at spawn (blue vs bosses)'),
    (0x2FDC, '41F90000814A', bytes.fromhex('4EF9') + struct.pack('>I', L['HUDTXT']), 'HUD text: ROUND / STAGE / RANK'),
    (0x0CAC, '41F900008082610073AE', jsr_b(L['SUBT']) + NOP * 2, 'title: PUSH START BUTTON + subtitle'),
    (0x0914, '61002BA661002FF4', bytes.fromhex('4EF9') + struct.pack('>I', L['MENU']) + NOP, 'title: Start opens the menu'),
    (0x0662, '610000726510', jsr_b(L['PCONT2']), 'ship vs one-hit enemy: box test + pixel table'),
    (0x06BC, '6100005E640A', jsr_b(L['PBULLET']), 'ship vs enemy bullet: box test + pixel table'),
]

MARKER_ARTS = {   # playtester's Aseprite designs: one hex palette index per pixel, '.' = ship shows through
    'v2': ('....111111....',
           '...1CCCCCC1...',
           '..1C555555C1..',
           '.1C55322355C1.',
           '1C5542222455C1',
           '1C5192992915C1',
           '1C5229119225C1',
           '1C5329119235C1',
           '1C5522992255C1',
           '1C5552222555C1',
           '.1C55322355C1.',
           '..1C555555C1..',
           '...1CCCCCC1...',
           '....111111....'),   # 2026-12-04 'new round': white rim, weapon-coloured core, gold (9) inner ring
}
MARKER_ART = os.environ.get('MARKER_ART', '')   # trial: a MARKER_ARTS design on every frame (round hitbox)
def marked_ship(rom):
    """Copy of the ship graphics with the hitbox marker painted into each tilt frame.
    Frame = 32x32 sprite, 4x4 tiles column-major; the ship's position is sprite pixel (16, 16)."""
    g = bytearray(rom[SHIP_GFX:SHIP_GFX + 0x7800])
    def put(fr, x, y, c):
        t = (x >> 3) * 4 + (y >> 3); o = fr + t * 32 + (y & 7) * 4 + (x & 7) // 2
        g[o] = (g[o] & 0x0F) | (c << 4) if x % 2 == 0 else (g[o] & 0xF0) | c
    # Hitbox marker (playtester's design): white core, glow in the weapon colour (index 2), then rings of
    # black (5), dark grey $242 (12) and light grey $8A8 (15); the light ring's outer edge IS the hitbox edge. Pixel (col,row) offsets from the ship position,
    # sprite pixel (16+col, 16+row); r measured from the pixel centre.
    # Banked frames get the oval dome (same core and glow); the mirrored frames for the other direction follow.
    if MARKER_ART:                     # a drawn design: same on every frame
        for fr in SHIP_FRAMES:
            for r, line in enumerate(MARKER_ARTS[MARKER_ART]):
                for c, ch in enumerate(line):
                    if ch != '.': put(fr, 16 - HIT_R + c, 16 - HIT_R + r, int(ch, 16))
        return bytes(g)
    for fr, rx in zip(SHIP_FRAMES, (HIT_R, BANK_OVAL[0], BANK_OVAL[1])):
        for (col, row), c in dome_marker(rx).items(): put(fr, 16 + col, 16 + row, c)
    return bytes(g)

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
    assert FREE + len(code) <= SHIP_COPY
    rom[SHIP_COPY:SHIP_COPY+0x7800] = marked_ship(rom)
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
