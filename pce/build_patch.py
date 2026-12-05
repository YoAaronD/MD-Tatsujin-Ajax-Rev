#!/usr/bin/env python3
"""Tatsujin Ajax Rev. (PC Engine) build script.

    python3 pce/build_patch.py "Tatsujin (Japan) (En).pce" out.pce [patch.ips]

Every setting sits at the top. Every patch lists its address, the original bytes it expects (asserted) and a note.
Reverse-engineering notes: pce/NOTES.md.
"""
import sys, zlib, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))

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
MUSIC_PRIORITY = False           # trials E/F; sounded choppy (effects cut into fragments)
MUSIC_PRIORITY_CHANNELS = 0x30   # PSG channel bits (4 and 5)
MUSIC_PRIORITY_MIN_VOL = 1       # music volume (0-31) at or above which an effect may not start

# Music first: no effect may start while music is playing (any music track on). Effects still play when the music
# is stopped (death explosion, silent moments). Overrides the channel-5 settings below in practice.
MUSIC_FIRST = False              # trial I

# Silent shots (Gunhed style): the shot sounds ($1D $1E $1F $20) never play; other effects follow the rules below.
SILENT_SHOTS = True              # decided 2026-12-02 (Gunhed approach)

# Effects channel. All small effects play on PSG channel 5 only (their channel-4 layer is dropped, channel-4-only
# effects move to 5), so the drums on channel 4 are never interrupted. The six-channel effects ($23 $28 $29) stay.
EFFECTS_ON_CH5 = True
# Effect priority on channel 5: a new effect may not cut off one with a higher priority (shots can't cut explosions).
EFFECT_PRIORITY = True
# Explosions a little quieter (b26: playtester, 1 step): extra volume attenuation on the effect tracks while one plays.
EXPLOSION_ATTEN = 2
EXPLOSION_IDS = (0x19, 0x23)     # enemy explosion, big explosion
RAM_EFFID = 0x36EF               # id of the effect that last took the channel
PRIORITY = {0x1D: 1, 0x1E: 1, 0x1F: 1, 0x20: 1,   # shots (blue start, blue hum, red, green)
            0x21: 2,                                # enemy hit
            0x23: 4, 0x28: 4, 0x29: 4}              # six-channel effects; everything else 3
# Channel 5 belongs to the effects: the music's channel-5 part (toms, hats) is muted all the time, so nothing
# switches in and out. False = the music's channel-5 part plays whenever no effect is sounding.
MUTE_MUSIC_CH5 = False           # True in trial G

# Controls: focus / bomb / rapid = III / II / I (same layout as MD and arcade). III comes from a 6-button pad
# (Avenue Pad 6, read on the alternate cycle) or from Select (3-button pad switched to SEL, or any pad's Select).
# Rapid = the original held shot (auto every 5 frames). Focus = the same shot with the ship at speed level 0
# (the original start speed, MD "13"). Soft reset = hold Run + Select for SOFT_RESET_FRAMES (not a tap).
NEW_CONTROLS = True
SOFT_RESET_FRAMES = 60

# ---- gameplay rules (each a switch; RAM_RULES = 1 (ORIGINAL in Options) turns all of them off at runtime)
RAM_RULES = 0x36F7               # 0 = AJAX REV., 1 = ORIGINAL ($36C4+ is never written after the boot clear)
RAM_SPEEDSEL = 0x36F8            # SHIP SPEED option, stored as (choice - default) mod 5 so 0 = default
CHIPS_PER_LEVEL = 3              # original 5
OWN_WEAPON_TO_P = True           # own-colour weapon item = a P chip while one is still usable (original 5000)
FIXED_SPEED = True               # ship speed from the SHIP SPEED option all game; S chips = 5000
SHIP_SPEED_DEFAULT = 3           # 1-5 = speed levels 0-4 (MD 13/17/22/29/38); 3 = level 2 ("22")
CARRIER_PATTERN = '10110'        # P-chip carriers in turn: 1 = P chip, 0 = S chip (5000 under FIXED_SPEED); '' = original
RAM_CARRIER = 0x36F9             # position in CARRIER_PATTERN
BOMB_FRAMES = 89                 # original 79 ($4F); MD/arcade rule +12.5%
# Bomb coverage (AJAX REV., b27): while the bomb object is out (slot 3, $2233 != 0: from the press frame to the end)
# the player can't die (contact still runs the original no-death path, so items are still collected) and the bomb
# hits every object on screen (normal damage; every enemy bullet is destroyed each frame).
BOMB_COVER = True
BOOSTER = True                   # exhaust flame: box 8x12 px, 14 px behind the ship centre (MD design)
BOOST_WEAK_HP = 35               # enemies with HP <= this die in the flame; tougher ones lose 1 HP per 3 frames
BOOST_MIN_BEHIND = 8             # enemy centre must be this far behind the ship centre (no side hits)
RAM_BOOSTCNT = 0x3702            # frame counter for the tough-enemy rate
WEAPON_BONUS = True              # +25% damage (an extra hit per 4) in one mode: red focus, green rapid, blue focus
WEAPON_BASE = (29, 16, 42)       # b29: extra damage on every hit, 64ths: red +45%, green +25%, blue +65% (b28 was +55/+30/+80, a touch easy)
BLUE_BOSS_HP = 85                # % of boss HP against blue (applied as extra damage while the boss music plays)
RAM_SONG = 0x3700                # current song id (written by the sound hook); 7 = boss music
RAM_DMGACC = 0x3701              # extra-damage accumulator (64 = one extra hit)
BOSS_SONG = 7

# Hitbox: 14 px disc (the marker's disc), centred HITBOX_DY px below the original box centre, tested against an
# enemy bullet's centre (boxes <= 5 px) or the nearest point of a bigger enemy's box. The original box test runs
# first. Marker: arcade art (level frame) in sprite entry 5, ship palette (= weapon), pattern at VRAM $0C00.
HITBOX_DISC = True
HITBOX_DY = 2
BANK_HITBOX = False              # b31: off again - playtester prefers a hitbox that never changes shape (b30 trialled an 8 px oval while banked)
HITBOX_RX_BANK = 4               # banked horizontal radius (vertical stays HITBOX_R); marker frame 1 of the PNG
HITBOX_FROM_MARKER = True        # b33: hit rows taken from the marker PNG's white ring (slot 3), so marker = hitbox exactly
HITBOX_R = 5                     # disc radius: 10 px across (b26; was 7 = 14 px). Same centre as before.
RAM_HITBOX_HIDE = 0x36FB         # HITBOX option: 0 = SHOW, 1 = HIDE (marker only)
RAM_MK_LOADED = 0x36FA           # $A5 once the marker pattern is in VRAM
MARKER_PNG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'art', 'marker_10px.png')   # PCE's own 10 px marker (b26)
# VRAM $0C00-$0FFF = BG tiles $C0-$FF loaded once at boot (0:E367, from bank $0A $0800): the starfield uses most
# of them. Tiles $EC-$EF ($0EC0) are never shown in play (pcesim scan of the BAT and SAT from all 40 training
# points, title, demos, ending), so the marker lives there; only the ending overwrites it (reloaded via the flag).
MK_VRAM = 0x0EC0
MK_PAT_BANK, MK_PAT_OFF = 0x0E, 0x16E0   # marker pattern (128 bytes) in bank $0E's $FF tail padding (never executed)                 # $0C00-$0FFF never written by the game (39k frames, title/demo/play)
# arcade marker index -> ship palette index (0 red / 1 green / 2 blue share this layout; 12/13 = animated flame)
MK_MAP = {1: 5, 2: 4, 3: 15, 4: 14, 5: 3, 6: 6, 7: 2, 8: 7, 9: 8, 10: 7}

# Title menu (GAME START / TRAINING / MUSIC / OPTIONS) and Options (LEVEL, EXTEND, RULES, HITBOX, SHIP SPEED),
# replacing PUSH RUN BUTTON and the hidden Select+Run options screen. Code: pce/menu.py, in MENU_BANK.
MENU = True

# ROM size: the 4 Mbit original is padded to 8 Mbit (banks $40-$7F, all $FF) for new code and data. HuCards up to
# 8 Mbit map linearly, no mapper. Checked in pcesim: with banks $40-$7F filled with $FF the original runs
# identically (12 saved states across all five stages, bosses and the ending; boot, title and 3 attract demos).
ROM_BYTES = 0x100000
# RANK nn under the score, AJAX REV. rules (pce/rankhud.py)
RANK_HUD = False   # removed: rank is fixed per stage on PCE; its per-frame redraw was implicated in sprite corruption (Beetle)
SPRITE_FLICKER = False           # AJAX REV.: reverse the object draw order on odd frames, so a full line flickers instead of dropping
TRAIN_HOLD = 120                 # frames to hold I + II + Run for the training restart (2 s)
CD_VRAM = 0x0900                 # countdown digit sprite patterns (2 x 64 words): $0900-$097F is never shown in the whole game
MENU_BANK = 0x44                 # title menu / Options / music player, at $C000 (banks $40-$44 mapped while it runs)

RAM_CODE = 0x3800                # gameplay code copied into RAM at boot ($36C4-$3FFF is never written after the boot clear)
RAM_CODE_FLAG = 0x36FF           # $5A once copied
FREE_BANK9 = 0x7F00
FREE_BANK5 = 0xDDE0              # 5:BDDE-BFFF $FF padding; banks 1-5 sit at $4000-$DFFF whenever gameplay code runs
FREE_BANK0 = 0xFF20              # 0:FF19-FFDF is $FF padding before the vectors              # 9:7EFE-7FFF is $FF padding (no references); used for new driver code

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
    if len(new) > len(orig):                     # grow the file: fill the new area with $FF first (RLE records)
        for a in range(len(orig), len(new), 0xFFFF):
            ln = min(0xFFFF, len(new) - a)
            out += a.to_bytes(3, 'big') + b'\0\0' + ln.to_bytes(2, 'big') + b'\xFF'
        orig = bytes(orig) + b'\xFF' * (len(new) - len(orig))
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
    r = Rom(src + b'\xFF' * (ROM_BYTES - len(src)))
    r.src = bytes(src)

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
    if NEW_CONTROLS:
        add_controls(r)
    add_gameplay_rules(r)
    if HITBOX_DISC:
        add_hitbox(r)
    add_ram_loader(r)
    if MENU:
        add_menu(r, src)
        add_training(r)
        if RANK_HUD:
            add_rank_hud(r)
        add_marker_guard(r)
        if SPRITE_FLICKER:
            add_flicker(r)
    if EFFECTS_ON_CH5:
        move_effects_to_ch5(r)
    if EFFECT_PRIORITY or MUTE_MUSIC_CH5 or MUSIC_FIRST or SILENT_SHOTS:
        add_effect_channel_code(r)
    return bytes(src), bytes(r.d), r

def sound_list_ptr(r, sid):
    a = phys(8, 0x5223 + 2 * sid)
    return r.d[a] | r.d[a + 1] << 8

def move_effects_to_ch5(r):
    for sid in range(0x10, 0x2A):
        p = sound_list_ptr(r, sid)
        tracks = []
        q = p
        while r.d[phys(9, q)] < 0x80: tracks.append(r.d[phys(9, q)]); q += 3
        if tracks == [10, 11]:
            r.patch(8, 0x5223 + 2 * sid, [p & 0xFF, p >> 8], [(p + 3) & 0xFF, (p + 3) >> 8], 'effect $%02X: channel-5 layer only' % sid)
        elif tracks == [10]:
            r.patch(9, p, [10], [11], 'effect $%02X: channel 4 -> 5' % sid)

def add_effect_channel_code(r):
    a = Asm(FREE_BANK9 + 0x50)
    PRI = 0x36F0                                 # free RAM (never written after boot): priority of current ch5 effect
    # prio: replaces 8:4D8A-4D91 (LDY #$FF / STY $0801 / STY $36C3). A = sound id (music < $10).
    a.label('prio')
    if EFFECT_PRIORITY or MUSIC_FIRST or SILENT_SHOTS:
        a.db(0xC9, 0x10); a.br(0x90, 'p_music')  # CMP #$10 / BCC (music)
        a.db(0x48, 0xAA)                         # PHA / TAX
        if MUSIC_FIRST:
            a.db(0xA5, 0xBD, 0x29, 0x3F)         # LDA $BD / AND #$3F: any music track on?
            a.br(0xD0, 'p_reject')
        a.abs(0xBD, 'ptab_m10')                  # LDA ptab-$10,X
        a.br(0xF0, 'p_reject')                   # priority 0 = never plays
        if EFFECT_PRIORITY:
            a.br((0x5F, 0xBE), 'p_take')         # BBR5 $BE: no effect on channel 5
            a.abs(0xCD, PRI); a.br(0xB0, 'p_take')   # CMP current / BCS take
        else:
            a.br(0x80, 'p_take')
        a.label('p_reject')
        a.db(0x68, 0x68, 0x68, 0x60)             # PLA x3 / RTS: drop the request (return from $4D61)
        a.label('p_take')
        a.abs(0x8E, RAM_EFFID)                   # STX: id of the effect now playing
        a.abs(0x8D, PRI)                         # STA current
        a.db(0x68)                               # PLA
        a.br(0x80, 'p_go')
        a.label('p_music')
        a.abs(0x8D, RAM_SONG)                    # remember the song (boss = 7)
        if MUSIC_FIRST:                          # a new song ends any effect still playing
            a.db(0x64, 0xBE); a.abs(0x9C, 0x36BE)    # STZ $BE / STZ $36BE
    a.label('p_go')
    a.db(0xA0, 0xFF); a.abs(0x8C, 0x0801); a.abs(0x8C, 0x36C3)
    a.db(0x60)
    # mvol: replaces 8:4E82-4E88 (SEC / SBC $3669,X / BPL / CLA). Music track 5 always at volume 0.
    a.label('mvol')
    a.db(0x38); a.abs(0xFD, 0x3669); a.br(0x10, 'm_ok'); a.db(0x62)
    a.label('m_ok')
    if EXPLOSION_ATTEN:
        a.db(0xE0, 0x06); a.br(0x90, 'm_mus')    # CPX #6: effect tracks are 6-11
        a.db(0x48); a.abs(0xAD, RAM_EFFID)       # PHA / LDA id
        for i, sid in enumerate(EXPLOSION_IDS):
            a.db(0xC9, sid); a.br(0xF0, 'm_ex')
        a.db(0x68); a.br(0x80, 'm_mus')          # PLA: not an explosion
        a.label('m_ex'); a.db(0x68, 0x38, 0xE9, EXPLOSION_ATTEN); a.br(0x10, 'm_mus'); a.db(0x62)
        a.label('m_mus')
    if MUTE_MUSIC_CH5:
        a.db(0xE0, 0x05); a.br(0xD0, 'm_ret')    # CPX #5
        a.br((0xFF, 0xBD), 'm_ret')              # BBS7 $BD: effect pass
        a.db(0x62)                               # CLA
    a.label('m_ret')
    a.db(0x60)
    a.label('ptab')
    a.labels['ptab_m10'] = a.labels['ptab'] - 0x10
    for sid in range(0x10, 0x2A): a.db(0 if (SILENT_SHOTS and sid in (0x1D, 0x1E, 0x1F, 0x20)) else PRIORITY.get(sid, 3))
    code = a.done()
    assert a.org + len(code) <= 0x8000
    r.patch(9, a.org, b'\xFF' * len(code), code, 'effect channel code')
    p = a.labels['prio']
    r.patch(8, 0x4D8A, [0xA0, 0xFF, 0x8C, 0x01, 0x08, 0x8C, 0xC3, 0x36], [0x20, p & 0xFF, p >> 8] + [0xEA] * 5, 'effect start -> priority')
    if MUTE_MUSIC_CH5 or EXPLOSION_ATTEN:
        m = a.labels['mvol']
        r.patch(8, 0x4E82, [0x38, 0xFD, 0x69, 0x36, 0x10, 0x01, 0x62], [0x20, m & 0xFF, m >> 8] + [0xEA] * 4, 'music volume -> mvol')

def add_controls(r):
    FOCUS, RCNT, T1D, T1B, T2D, T2B = 0x36F1, 0x36F2, 0x36F3, 0x36F4, 0x36F5, 0x36F6
    JOY = 0x1000
    h = Asm(0xE0F3)                              # 0:E0F3-E134: rest of the original pad routine, now unused
    a = h
    h.label('cyc')                               # one pad read cycle (CLR pulse): X = directions, A = buttons
    h.db(0xA9, 0x01); a.abs(0x8D, JOY); a.db(0xA9, 0x03); a.abs(0x8D, JOY); a.db(0xA9, 0x01); a.abs(0x8D, JOY)
    h.db(0x48, 0x68, 0xEA)
    h.abs(0xAD, JOY); a.db(0x29, 0x0F, 0xAA)
    h.abs(0x9C, JOY); a.db(0x48, 0x68, 0xEA)
    h.abs(0xAD, JOY); a.db(0x29, 0x0F)
    h.db(0x60)
    # focus speed: replaces 1:58CD ORA $5E / TAY
    h.label('speed')
    h.db(0x48); a.abs(0xAD, FOCUS); a.br(0xF0, 'sp_norm')
    h.db(0x68, 0xA8, 0x60)                       # PLA / TAY / RTS  (speed level 0)
    h.label('sp_norm')
    h.db(0x68, 0x05, 0x5E, 0xA8, 0x60)           # PLA / ORA $5E / TAY / RTS
    hcode = h.done()
    assert h.org + len(hcode) <= 0xE135, hex(h.org + len(hcode))
    CYC, SPEED = h.labels['cyc'], h.labels['speed']
    a = Asm(FREE_BANK0)
    a.label('pad')
    a.db(0xA5, 0x05, 0x85, 0x0A)                 # LDA $05 / STA $0A (previous)
    a.abs(0x20, CYC); a.abs(0x8E, T1D); a.abs(0x8D, T1B)
    a.abs(0x20, CYC); a.abs(0x8E, T2D); a.abs(0x8D, T2B)
    a.db(0xA0, 0x0F)                             # LDY #$0F (no extended read)
    a.abs(0xAD, T1D); a.br(0xD0, 'c1')           # cycle 1 directions == 0 -> extended
    a.abs(0xAC, T1B); a.abs(0xAE, T2D); a.abs(0xAD, T2B); a.br(0x80, 'got')
    a.label('c1')
    a.abs(0xAD, T2D); a.br(0xD0, 'c2')
    a.abs(0xAC, T2B); a.abs(0xAE, T1D); a.abs(0xAD, T1B); a.br(0x80, 'got')
    a.label('c2')
    a.abs(0xAE, T2D); a.abs(0xAD, T2B)
    a.label('got')                               # X = dirs, A = buttons, Y = extended (all active low)
    a.db(0x49, 0x0F, 0x29, 0x0F); a.abs(0x8D, T1B)   # physical buttons, active high: I II Sel Run
    a.db(0x98, 0x49, 0x0F, 0x29, 0x01); a.abs(0x8D, FOCUS)   # III
    a.abs(0xAD, T1B); a.db(0x29, 0x04); a.br(0xF0, 'nosel')
    a.db(0xA9, 0x01); a.abs(0x8D, FOCUS)         # Select = III
    a.label('nosel')
    a.abs(0xAD, T1B); a.db(0x29, 0x0C); a.abs(0x8D, T2B)     # game: Select, Run pass through
    a.abs(0xAD, T1B); a.db(0x29, 0x02); a.br(0xF0, 'nob')
    a.db(0xA9, 0x01); a.abs(0x0C, T2B)           # II (bomb) -> game I
    a.label('nob')
    a.abs(0xAD, T1B); a.db(0x29, 0x01); a.abs(0x0D, FOCUS); a.br(0xF0, 'nos')
    a.db(0xA9, 0x02); a.abs(0x0C, T2B)           # I (rapid) or focus -> game II (shot)
    a.label('nos')
    a.db(0x8A, 0x49, 0x0F, 0x29, 0x0F, 0x0A, 0x0A, 0x0A, 0x0A)   # directions -> high nibble
    a.abs(0x0D, T2B); a.db(0x85, 0x05)           # ORA game buttons / STA $05
    a.db(0x45, 0x0A, 0x25, 0x05, 0x85, 0x0F)     # newly pressed -> $0F
    a.abs(0xAD, T1B); a.db(0x29, 0x0C, 0xC9, 0x0C); a.br(0xD0, 'norst')
    a.abs(0xEE, RCNT); a.abs(0xAD, RCNT); a.db(0xC9, SOFT_RESET_FRAMES); a.br(0x90, 'done')
    a.abs(0x4C, 0xE00B)                          # soft reset
    a.label('norst')
    a.abs(0x9C, RCNT)
    a.label('done')
    a.abs(0x4C, 0xE135)                          # back into the vblank handler
    code = a.done()
    assert a.org + len(code) <= 0xFFE0, hex(a.org + len(code))
    r.patch(0, FREE_BANK0, b'\xFF' * len(code), code, 'controls code')
    p = a.labels['pad']
    orig = bytes(r.d[phys(0, 0xE0F0):phys(0, 0xE135)])
    assert orig[:3] == bytes([0xA9, 0x01, 0x8D]) and orig[-3:] == bytes([0x4C, 0x0B, 0xE0]), 'pad routine moved?'
    r.patch(0, 0xE0F0, orig[:3 + len(hcode)], bytes([0x4C, p & 0xFF, p >> 8]) + hcode, 'pad read -> new controls; helpers')
    sp = SPEED
    r.patch(1, 0x58CD, [0x05, 0x5E, 0xA8], [0x20, sp & 0xFF, sp >> 8], 'movement speed -> focus')

def add_gameplay_rules(r):
    a = Asm(FREE_BANK5)
    used = False
    if CHIPS_PER_LEVEL != 5:
        used = True
        a.label('chipcmp')                       # 2:71FB INC A / CMP #5  ->  INC A / CMP #n (rules)
        a.db(0x1A, 0x48); a.abs(0xAD, RAM_RULES); a.br(0xD0, 'cc_o')
        a.db(0x68, 0xC9, CHIPS_PER_LEVEL, 0x60)
        a.label('cc_o'); a.db(0x68, 0xC9, 0x05, 0x60)
        a.label('chipspr')                       # 2:71D0 LDA $55 / CMP #4 (sprite of the last chip before a level)
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'cs_o')
        a.db(0xA5, 0x55, 0xC9, CHIPS_PER_LEVEL - 1, 0x60)
        a.label('cs_o'); a.db(0xA5, 0x55, 0xC9, 0x04, 0x60)
    if OWN_WEAPON_TO_P:
        used = True
        a.label('ownwpn')                        # 2:72E1 (own colour): JMP $72E4 (5000) -> P chip while usable
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'ow_b')
        a.db(0xA5, 0x5D, 0xC9, 0x02); a.br(0xB0, 'ow_b')   # power maxed -> bonus
        a.abs(0x4C, 0x71F9)                      # P chip pickup
        a.label('ow_b'); a.abs(0x4C, 0x72E4)
    if FIXED_SPEED:
        used = True
        a.label('schip')                         # 2:714A LDA $5E / BMI bonus
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'sc_o')
        a.label('sc_bonus'); a.db(0x68, 0x68); a.abs(0x4C, 0x72E4)
        a.label('sc_o'); a.db(0xA5, 0x5E); a.br(0x30, 'sc_bonus'); a.db(0x60)
    if CARRIER_PATTERN:
        used = True
        a.label('pdrop')                         # 2:719E JSR $E82F (P-carrier item choice)
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'pd_o')
        a.db(0xA5, 0x5D, 0xC9, 0x02); a.br(0x90, 'pd_n')            # not maxed -> pattern
        a.db(0xA5, 0x55, 0xC9, CHIPS_PER_LEVEL - 1); a.br(0x90, 'pd_n')
        a.abs(0x4C, 0xE83B)                      # fully powered: the original random weapon item
        a.label('pd_n')
        a.abs(0xAC, RAM_CARRIER); a.abs(0xB9, 'cpat')
        a.db(0xC8, 0xC0, len(CARRIER_PATTERN)); a.br(0x90, 'pd_k'); a.db(0xA0, 0x00)
        a.label('pd_k'); a.abs(0x8C, RAM_CARRIER)
        a.db(0xC9, 0x00); a.br(0xF0, 'pd_s')
        a.abs(0x4C, 0xE852)                      # P chip
        a.label('pd_s')
        a.db(0xA9, 0x14, 0x85, 0x26, 0xA9, 0x71, 0x85, 0x27, 0x60)   # S chip spawn $7114
        a.label('pd_o'); a.abs(0x4C, 0xE82F)
        a.label('cpat')
        for ch in CARRIER_PATTERN: a.db(1 if ch == '1' else 0)
    if BOMB_FRAMES != 79:
        used = True
        a.label('bombinit')                      # 1:5F73 LDA #$4F / STA $2B60,X
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'bi_o')
        a.db(0xA9, BOMB_FRAMES); a.br(0x80, 'bi_s')
        a.label('bi_o'); a.db(0xA9, 0x4F)
        a.label('bi_s'); a.abs(0x9D, 0x2B60); a.db(0x60)
        a.label('bombfirst')                     # 1:5F99 LDA $2B60,X / CMP #$4F (first frame of the blast)
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'bf_o')
        a.abs(0xBD, 0x2B60); a.db(0xC9, BOMB_FRAMES, 0x60)
        a.label('bf_o'); a.abs(0xBD, 0x2B60); a.db(0xC9, 0x4F, 0x60)
    gameplay_a = a
    a = Asm(RAM_CODE)                            # booster + damage: run from RAM (copied at boot)
    if BOOSTER:
        used = True
        # replaces JSR $4AEB at 1:4A7D (per enemy, after its box is in zero page: L $32 T $35 R $29 B $2C)
        T0, T1 = 0x36FC, 0x36FD
        a.label('bo_out'); a.abs(0x4C, 0x4AEB)                                   # near exit for early branches
        a.label('boost')
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'bo_out')
        a.abs(0xAD, 0x2230); a.db(0xC9, 0x58); a.br(0xD0, 'bo_out')            # ship flying
        a.abs(0xAD, 0x2200); a.db(0xC9, 0x8D); a.br(0xD0, 'bo_out')
        a.abs(0xAD, 0x2980); a.db(0x18, 0x69, 7); a.abs(0x8D, T0)               # cx
        a.abs(0xAD, 0x29E0); a.db(0x18, 0x69, 7); a.abs(0x8D, T1)               # cy
        # x overlap: L < cx+4 and R > cx-4
        a.abs(0xAD, T0); a.db(0x18, 0x69, 4, 0xC5, 0x32); a.br(0x90, 'bo_out'); a.br(0xF0, 'bo_out')
        a.abs(0xAD, T0); a.db(0x38, 0xE9, 4, 0xC5, 0x29); a.br(0xB0, 'bo_out')
        # y overlap: T < cy+20 and B > cy+8
        a.abs(0xAD, T1); a.db(0x18, 0x69, 20, 0xC5, 0x35); a.br(0x90, 'bo_out'); a.br(0xF0, 'bo_out')
        a.abs(0xAD, T1); a.db(0x18, 0x69, 8, 0xC5, 0x2C); a.br(0xB0, 'bo_out')
        # behind: (T+B)/2 >= cy + MIN_BEHIND
        a.db(0x18, 0xA5, 0x35, 0x65, 0x2C, 0x6A, 0x38); a.abs(0xED, T1)
        a.db(0xC9, BOOST_MIN_BEHIND); a.br(0x90, 'bo_out2')
        # weak -> kill; tough -> 1 HP per 3 frames
        a.abs(0xBD, 0x23B0); a.br(0xD0, 'bo_tough')
        a.abs(0xBD, 0x2380); a.db(0xC9, BOOST_WEAK_HP + 1); a.br(0xB0, 'bo_tough')
        a.label('bo_kill')
        a.db(0x68, 0x68)                                                        # drop our return (as 4C55)
        a.abs(0xBD, 0x22C0); a.abs(0x9D, 0x2200); a.abs(0xBD, 0x22F0); a.abs(0x9D, 0x2230)
        a.abs(0x9E, 0x26E0); a.db(0x64, 0x39)
        a.db(0xA9, 0x19); a.abs(0x20, 0xE2ED)
        a.abs(0x4C, 0x5123)
        a.label('bo_tough')
        a.abs(0xEE, RAM_BOOSTCNT); a.abs(0xAD, RAM_BOOSTCNT); a.db(0xC9, 3); a.br(0x90, 'bo_out2')
        a.abs(0x9C, RAM_BOOSTCNT)
        a.db(0x38); a.abs(0xBD, 0x2380); a.db(0xE9, 0x01); a.abs(0x9D, 0x2380)
        a.abs(0xBD, 0x23B0); a.db(0xE9, 0x00); a.abs(0x9D, 0x23B0); a.br(0x30, 'bo_kill')
        a.label('bo_out2'); a.abs(0x4C, 0x4AEB)
    if WEAPON_BONUS or BLUE_BOSS_HP != 100:
        used = True
        # A = extra-damage step (out of 64) for the current hit; C set when the accumulator wraps = extra hit
        a.label('accum')
        a.db(0x18); a.abs(0x6D, RAM_DMGACC); a.abs(0x8D, RAM_DMGACC)
        a.db(0xC9, 64); a.br(0x90, 'ac_no')
        a.db(0xE9, 64); a.abs(0x8D, RAM_DMGACC); a.db(0x38, 0x60)
        a.label('ac_no'); a.db(0x18, 0x60)
        # bonus mode? A = 16 (+25%) or 0
        a.label('bonusmode')
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'bm_r0')
        if not WEAPON_BONUS: a.br(0x80, 'bm_0')
        # Must not touch Y: the shot-hit loop (1:4BF5-4C75) keeps the shot index in Y. An earlier version did
        # LDY $59 here, so after a bonus hit the loop ran on with Y = weapon and wrote $26E0,Y far past the
        # table, scrambling other objects' fields (big enemies drawn as junk in stage 1).
        a.db(0xA5, 0x59, 0xC9, 0x01); a.br(0xF0, 'bm_g')                   # weapon: green?
        a.abs(0xAD, 0x36F1); a.db(0x29, 0x01); a.br(0xF0, 'bm_0')         # red/blue: bonus while focusing
        a.br(0x80, 'bm_y')
        a.label('bm_g'); a.abs(0xAD, 0x36F1); a.db(0x29, 0x01); a.br(0xD0, 'bm_0')   # green: bonus when NOT focusing
        a.label('bm_y'); a.db(0xA9, 16); a.br(0x80, 'bm_base')
        a.label('bm_0'); a.db(0xA9, 0x00)
        # + the weapon's base extra (every hit, AJAX REV.); X kept (enemy), Y untouched (shot index)
        a.label('bm_base'); a.db(0xDA, 0xA6, 0x59, 0x18); a.abs(0x7D, 'wbase'); a.db(0xFA, 0x60)
        a.label('wbase'); a.db(*WEAPON_BASE)
        a.label('bm_r0'); a.db(0xA9, 0x00, 0x60)
        # shots (red/green), replaces 1:4C41-4C52 (X = enemy, Y = shot)
        a.label('dshot')
        for rep in range(2):
            a.db(0x18); a.abs(0xBD, 0x2380); a.abs(0xF9, 0x2380); a.abs(0x9D, 0x2380)
            a.abs(0xBD, 0x23B0); a.db(0xE9, 0x00); a.abs(0x9D, 0x23B0)
            if rep == 0:
                a.abs(0x20, 'bonusmode'); a.abs(0x20, 'accum'); a.br(0x90, 'ds_done')
        a.label('ds_done'); a.abs(0xBD, 0x23B0); a.db(0x60)
        # blue lightning, replaces 1:4CF9-4D09 (X = enemy): 1 per frame of contact + extra
        a.label('dblue')
        a.db(0x38); a.abs(0xBD, 0x2380); a.db(0xE9, 0x01); a.abs(0x9D, 0x2380)
        a.abs(0xBD, 0x23B0); a.db(0xE9, 0x00); a.abs(0x9D, 0x23B0)
        a.abs(0x20, 'bonusmode'); a.abs(0x8D, 0x36FC)
        bb = WEAPON_BASE[2]
        boss_step = round(64 * ((1 + bb / 64) * 100 / BLUE_BOSS_HP - 1))
        both_step = round(64 * ((1 + (bb + 16) / 64) * 100 / BLUE_BOSS_HP - 1))
        assert both_step < 128
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'db_go')
        a.abs(0xAD, RAM_SONG); a.db(0xC9, BOSS_SONG); a.br(0xD0, 'db_go')
        a.abs(0xAD, 0x36FC); a.db(0xC9, bb); a.br(0xF0, 'db_boss')
        a.db(0xA9, both_step); a.br(0x80, 'db_st')
        a.label('db_boss'); a.db(0xA9, boss_step)
        a.label('db_st'); a.abs(0x8D, 0x36FC)
        a.label('db_go'); a.abs(0xAD, 0x36FC); a.db(0xC9, 64); a.br(0x90, 'db_acc')
        a.db(0xE9, 64); a.abs(0x8D, 0x36FC)                                  # step >= 64: one sure extra hit
        a.db(0x38); a.abs(0xBD, 0x2380); a.db(0xE9, 0x01); a.abs(0x9D, 0x2380)
        a.abs(0xBD, 0x23B0); a.db(0xE9, 0x00); a.abs(0x9D, 0x23B0)
        a.abs(0xAD, 0x36FC)
        a.label('db_acc'); a.abs(0x20, 'accum'); a.br(0x90, 'db_done')
        a.db(0x38); a.abs(0xBD, 0x2380); a.db(0xE9, 0x01); a.abs(0x9D, 0x2380)
        a.abs(0xBD, 0x23B0); a.db(0xE9, 0x00); a.abs(0x9D, 0x23B0)
        a.label('db_done'); a.abs(0xBD, 0x23B0); a.db(0x60)
    ram_a = a
    a = gameplay_a
    # movement speed (replaces the controls' focus hook target): A = direction*2
    a.label('speed')
    a.db(0x48); a.abs(0xAD, 0x36F1); a.br(0xF0, 'sp_nf')
    a.db(0x68, 0xA8, 0x60)                       # focus: level 0
    a.label('sp_nf')
    if FIXED_SPEED:
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'sp_orig')
        a.db(0xDA); a.abs(0xAE, RAM_SPEEDSEL); a.abs(0xBD, 'spdtab'); a.db(0x85, 0x5E, 0xFA)   # $5E = chosen level; X kept
    a.label('sp_orig')
    a.db(0x68, 0x05, 0x5E, 0xA8, 0x60)
    a.label('spdtab')
    for sel in range(5): a.db((((SHIP_SPEED_DEFAULT - 1 + sel) % 5)) * 0x20)
    code = a.done()
    assert a.org + len(code) <= 0xE000, hex(a.org + len(code))
    r.patch(5, FREE_BANK5, b'\xFF' * len(code), code, 'gameplay rules code (bank 5)')
    r.bank5_pc = FREE_BANK5 + len(code)
    r.ram_code = ram_a.done()
    assert RAM_CODE + len(r.ram_code) <= 0x4000
    L = dict(a.labels); L.update(ram_a.labels)
    def jsr(bank, addr, orig, label, note, pad=0):
        t = L[label]; r.patch(bank, addr, orig, [0x20, t & 0xFF, t >> 8] + [0xEA] * pad, note)
    if CHIPS_PER_LEVEL != 5:
        jsr(2, 0x71FB, [0x1A, 0xC9, 0x05], 'chipcmp', 'P chips per level')
        jsr(2, 0x71D0, [0xA5, 0x55, 0xC9, 0x04], 'chipspr', 'last-chip sprite', pad=1)
    if OWN_WEAPON_TO_P:
        t = L['ownwpn']; r.patch(2, 0x72E1, [0x4C, 0xE4, 0x72], [0x4C, t & 0xFF, t >> 8], 'own-colour weapon item')
    if FIXED_SPEED:
        jsr(2, 0x714A, [0xA5, 0x5E, 0x30, 0x0D], 'schip', 'S chip', pad=1)
    if CARRIER_PATTERN:
        jsr(2, 0x719E, [0x20, 0x2F, 0xE8], 'pdrop', 'P-carrier drop pattern')
    if BOMB_FRAMES != 79:
        jsr(1, 0x5F73, [0xA9, 0x4F, 0x9D, 0x60, 0x2B], 'bombinit', 'bomb blast length', pad=2)
        jsr(1, 0x5F99, [0xBD, 0x60, 0x2B, 0xC9, 0x4F], 'bombfirst', 'bomb first frame', pad=2)
    if BOOSTER:
        jsr(1, 0x4A7D, [0x20, 0xEB, 0x4A], 'boost', 'enemy vs player -> booster flame first')
    if WEAPON_BONUS or BLUE_BOSS_HP != 100:
        assert SILENT_SHOTS or EFFECT_PRIORITY or MUSIC_FIRST, 'RAM_SONG needs the sound priority hook'
        jsr(1, 0x4C41, [0x18, 0xBD, 0x80, 0x23, 0xF9, 0x80, 0x23, 0x9D, 0x80, 0x23, 0xBD, 0xB0, 0x23, 0xE9, 0x00, 0x9D, 0xB0, 0x23],
            'dshot', 'shot damage + bonus', pad=15)
        jsr(1, 0x4CF9, [0x38, 0xBD, 0x80, 0x23, 0xE9, 0x01, 0x9D, 0x80, 0x23, 0xBD, 0xB0, 0x23, 0xE9, 0x00, 0x9D, 0xB0, 0x23],
            'dblue', 'blue damage + bonus + boss HP', pad=14)
    t = L['speed']
    # the controls hook already points 1:58CD at the fixed-bank speed helper; repoint it here
    cur = bytes(r.d[phys(1, 0x58CD):phys(1, 0x58CD) + 3])
    r.patch(1, 0x58CD, cur, [0x20, t & 0xFF, t >> 8], 'movement speed -> focus / fixed speed')

def marker_pattern(frame=0):
    from PIL import Image
    im = Image.open(MARKER_PNG)
    assert im.mode == 'P' and im.size == (80, 16), 'marker.png: 80x16 indexed expected'
    px = im.load()
    planes = [[0] * 16 for _ in range(4)]
    for y in range(16):
        for x in range(16):
            i = px[frame * 16 + x, y]
            c = MK_MAP[i] if i else 0
            for b in range(4):
                if c >> b & 1: planes[b][y] |= 0x8000 >> x
    words = [w for pl in planes for w in pl]
    return bytes(b for w in words for b in (w & 0xFF, w >> 8))

def disc_tables():
    lo, hi = [], []
    R = HITBOX_R
    if HITBOX_FROM_MARKER:                           # b33: the hit area is the marker's white ring and its inside
        from PIL import Image
        px = Image.open(MARKER_PNG).load()
        for dy in range(-R, R):
            xs = [x - 8 for x in range(16) if px[x, 8 + dy] == 3]
            assert xs, 'marker row %d has no white ring pixel' % (8 + dy)
            lo.append((min(xs) + 0x80) & 0xFF); hi.append((max(xs) + 0x80) & 0xFF)
    else:
      for dy in range(-R, R):
        xs = [dx for dx in range(-R - 1, R + 1) if (dx + 0.5) ** 2 + (dy + 0.5) ** 2 <= R * R]
        lo.append((min(xs) + 0x80) & 0xFF); hi.append((max(xs) + 0x80) & 0xFF)
    if BANK_HITBOX:                                  # rows 2R..4R-1: banked oval
        RX = HITBOX_RX_BANK
        for dy in range(-R, R):
            xs = [dx for dx in range(-R - 1, R + 1) if ((dx + 0.5) / RX) ** 2 + ((dy + 0.5) / R) ** 2 <= 1]
            lo.append((min(xs) + 0x80) & 0xFF); hi.append((max(xs) + 0x80) & 0xFF)
    return lo, hi

def add_hitbox(r):
    # ---- disc test, bank 5 (gameplay banks mapped at 1:4B15)
    a = Asm(r.bank5_pc)
    T0, T1, T2 = 0x36FC, 0x36FD, 0x36FE          # scratch (never written by the game)
    a.label('disc')
    a.abs(0xAD, RAM_RULES); a.br(0xF0, 'd_aj'); a.abs(0x4C, 'd_orig')
    a.label('d_aj')
    # centre: cx = player L + 7, cy = player T + 7 + DY
    a.abs(0xAD, 0x2980); a.db(0x18, 0x69, 7); a.abs(0x8D, T0)
    a.abs(0xAD, 0x29E0); a.db(0x18, 0x69, 7 + HITBOX_DY); a.abs(0x8D, T1)
    # small box (bullet)? enemy box: L $32, T $35, R $29, B $2C
    a.db(0x38, 0xA5, 0x29, 0xE5, 0x32, 0xC9, 6); a.br(0xB0, 'd_big')
    a.db(0x38, 0xA5, 0x2C, 0xE5, 0x35, 0xC9, 6); a.br(0xB0, 'd_big')
    a.db(0x18, 0xA5, 0x32, 0x65, 0x29, 0x6A); a.abs(0x8D, T2)        # px = (L+R)/2
    a.db(0x18, 0xA5, 0x35, 0x65, 0x2C, 0x6A); a.br(0x80, 'd_have')     # py = (T+B)/2
    a.label('d_big')                                                   # nearest point of the box
    a.abs(0xAD, T0); a.db(0xC5, 0x32); a.br(0xB0, 'd_x1'); a.db(0xA5, 0x32)
    a.label('d_x1'); a.db(0xC5, 0x29); a.br(0x90, 'd_x2'); a.db(0xA5, 0x29)
    a.label('d_x2'); a.abs(0x8D, T2)
    a.abs(0xAD, T1); a.db(0xC5, 0x35); a.br(0xB0, 'd_y1'); a.db(0xA5, 0x35)
    a.label('d_y1'); a.db(0xC5, 0x2C); a.br(0x90, 'd_have'); a.db(0xA5, 0x2C)
    a.label('d_have')                                                  # A = py
    a.db(0x38); a.abs(0xED, T1)                                        # dy = py - cy
    a.db(0x18, 0x69, HITBOX_R, 0xC9, 2 * HITBOX_R); a.br(0xB0, 'd_miss')  # dy + R in 0..2R-1
    a.db(0xDA, 0xAA)                                                   # PHX / TAX
    if BANK_HITBOX:                                                    # banked: oval rows
        a.abs(0xAD, 0x27A0); a.br(0xF0, 'd_lvl')
        a.db(0x8A, 0x18, 0x69, 2 * HITBOX_R, 0xAA)                     # TXA / CLC / ADC #2R / TAX
        a.label('d_lvl')
    a.abs(0xAD, T2); a.db(0x38); a.abs(0xED, T0); a.db(0x49, 0x80)     # dx (+$80)
    a.abs(0xDD, 'dlo'); a.br(0x90, 'd_missx')
    a.abs(0xDD, 'dhi'); a.br(0xF0, 'd_hit'); a.br(0xB0, 'd_missx')
    a.label('d_hit'); a.db(0xFA)                                       # PLX
    a.label('d_orig')
    a.db(0xA5, 0x57); a.br(0xD0, 'd_inv')
    if BOMB_COVER:                                                     # AJAX REV.: bomb out -> no death
        a.abs(0xAD, RAM_RULES); a.br(0xD0, 'd_die')
        a.abs(0xAD, 0x2233); a.br(0xD0, 'd_inv')
    a.label('d_die'); a.db(0x60)                                       # death path (4B19)
    a.label('d_inv'); a.db(0x68, 0x68); a.abs(0x4C, 0x4B2C)           # invincible: original contact path
    a.label('d_missx'); a.db(0xFA)
    a.label('d_miss'); a.db(0x68, 0x68, 0x60)                          # no contact: return from 4AEB
    lo, hi = disc_tables()
    a.label('dlo'); a.db(*lo)
    a.label('dhi'); a.db(*hi)
    code = a.done()
    assert a.org + len(code) <= 0xE000, 'bank 5 full: %X' % (a.org + len(code))
    r.patch(5, a.org, b'\xFF' * len(code), code, 'hitbox disc code (bank 5)')
    L = a.labels
    t = L['disc']; r.patch(1, 0x4B15, [0xA5, 0x57, 0xD0, 0x13], [0x20, t & 0xFF, t >> 8, 0xEA], 'player hit -> disc test')
    r.bank5_pc = a.org + len(code)
    if BOMB_COVER:
        # 1:4B54 (bomb box vs object box) -> whole screen under AJAX REV.: hit when the object's bottom ($2C) is
        # on screen (box y = screen y + 9; above the screen wraps to $F0+).
        b = Asm(r.bank5_pc)
        b.label('bsc')
        b.abs(0xAD, RAM_RULES); b.br(0xD0, 'bs_o')
        b.db(0xA5, 0x2C, 0xC9, 0x08); b.br(0x90, 'bs_m')
        b.db(0xC9, 0xF0); b.br(0xB0, 'bs_m')
        b.abs(0x4C, 0x4B70)
        b.label('bs_m'); b.db(0x60)
        b.label('bs_o'); b.abs(0xAD, 0x29E3); b.abs(0x4C, 0x4B57)
        bc = b.done()
        assert b.org + len(bc) <= 0xE000, 'bank 5 full'
        r.patch(5, b.org, b'\xFF' * len(bc), bc, 'bomb coverage: whole screen (bank 5)')
        r.bank5_pc = b.org + len(bc)
        t = b.labels['bsc']; r.patch(1, 0x4B54, [0xAD, 0xE3, 0x29], [0x4C, t & 0xFF, t >> 8], 'bomb vs object -> whole screen')
    # ---- marker sprite entry 5: code + pattern in bank $0E's padding, run from the fixed-bank stub with
    # bank $0E mapped at MPR6 ($C000)
    VDC_AR, VDC_L, VDC_H = 0x0000, 0x0002, 0x0003
    a = Asm(0xC000 + MK_PAT_OFF)
    # LOADED: 0 = not in VRAM, $A5 = level shape, $A6 = banked shape (the guard at mk enters at mk+3 with A = LOADED)
    a.label('mk')
    a.abs(0xAD, RAM_MK_LOADED)
    a.abs(0x8D, 0x36FE)                                                # T2 = what's loaded
    a.db(0xA9, 0x00)
    if BANK_HITBOX:
        a.abs(0xAE, 0x27A0); a.br(0xF0, 'mk_s0'); a.db(0xA9, 0x01)     # banked -> shape 1
        a.label('mk_s0')
    a.db(0x18, 0x69, 0xA5); a.abs(0xCD, 0x36FE); a.br(0xF0, 'mk_ld')   # wanted shape already there
    a.db(0x48)                                                         # PHA wanted
    a.db(0xA9, 0x00, 0x85, 0x03); a.abs(0x8D, VDC_AR)                 # MAWR = MK_VRAM
    a.db(0xA9, MK_VRAM & 0xFF); a.abs(0x8D, VDC_L); a.db(0xA9, MK_VRAM >> 8); a.abs(0x8D, VDC_H)
    a.db(0xA9, 0x02, 0x85, 0x03); a.abs(0x8D, VDC_AR)
    a.db(0x68, 0x48, 0xC9, 0xA5); a.br(0xD0, 'mk_ov')                  # PLA / PHA / CMP #$A5
    a.db(0xE3); a.fix.append(('abs', len(a.b), 'mkpat')); a.db(0, 0, VDC_L & 0xFF, VDC_L >> 8, 0x80, 0x00)  # TIA mkpat,$0002,128
    a.br(0x80, 'mk_lp')
    a.label('mk_ov')
    a.db(0xE3); a.fix.append(('abs', len(a.b), 'mkpat2')); a.db(0, 0, VDC_L & 0xFF, VDC_L >> 8, 0x80, 0x00)
    a.label('mk_lp')
    a.db(0x68); a.abs(0x8D, RAM_MK_LOADED)
    a.db(0xA9, 0x00, 0x85, 0x03); a.abs(0x8D, VDC_AR)                 # MAWR back to entry 5
    a.db(0xA9, 0x14); a.abs(0x8D, VDC_L); a.db(0xA9, 0x08); a.abs(0x8D, VDC_H)
    a.db(0xA9, 0x02, 0x85, 0x03); a.abs(0x8D, VDC_AR)
    a.label('mk_ld')
    a.abs(0xAD, RAM_RULES); a.abs(0x0D, RAM_HITBOX_HIDE); a.br(0xD0, 'mk_off')
    a.abs(0xAD, 0x2230); a.db(0xC9, 0x58); a.br(0xD0, 'mk_off')       # ship flying (handler $588D)
    a.abs(0xAD, 0x2200); a.db(0xC9, 0x8D); a.br(0xD0, 'mk_off')
    a.abs(0xAD, 0x24D0); a.db(0xC9, 0x01); a.br(0xD0, 'mk_off')
    a.abs(0xAD, 0x24A0); a.db(0x18, 0x69, 64 - 8 + HITBOX_DY); a.abs(0x8D, VDC_L)   # y (screen + 64)
    a.db(0xA9, 0x00, 0x69, 0x00); a.abs(0x8D, VDC_H)
    a.abs(0xAD, 0x2410); a.db(0x38, 0xE5, 0x1E); a.abs(0x8D, T0)
    a.abs(0xAD, 0x2440); a.db(0xE5, 0x1F); a.abs(0x8D, T1)
    a.abs(0xAD, T0); a.db(0x18, 0x69, 32 - 8); a.abs(0x8D, VDC_L)    # x (screen + 32)
    a.abs(0xAD, T1); a.db(0x69, 0x00, 0x29, 0x03); a.abs(0x8D, VDC_H)
    a.db(0xA9, (MK_VRAM >> 5) & 0xFF); a.abs(0x8D, VDC_L); a.db(0xA9, MK_VRAM >> 13); a.abs(0x8D, VDC_H)  # pattern
    a.db(0xA5, 0x59, 0x29, 0x0F, 0x09, 0x80); a.abs(0x8D, VDC_L)      # palette = weapon, in front of BG
    a.db(0xA9, 0x00); a.abs(0x8D, VDC_H); a.db(0x60)
    a.label('mk_off')
    a.db(0xA2, 0x08)                                                   # 4 zero words
    a.label('mk_z'); a.abs(0x9C, VDC_L); a.db(0xCA); a.br(0xD0, 'mk_z'); a.db(0x60)
    a.label('mkpat'); a.b += marker_pattern(0)
    a.label('mkpat2'); a.b += marker_pattern(1 if BANK_HITBOX else 0)
    code = a.done()
    assert len(code) <= 2336
    r.patch(MK_PAT_BANK, a.org, b'\xFF' * len(code), code, 'hitbox marker code + pattern (bank $0E padding)')
    r.b0e_pc = a.org + len(code)
    L = a.labels
    r.mk_labels = dict(L)
    # ---- fixed-bank stub at the sprite renderer: start writes at entry 5 and write the marker first
    s5 = Asm(0xFFCC)
    s5.db(0x43, 0x40, 0x48)                     # TMA #$40 / PHA
    s5.db(0xA9, MK_PAT_BANK, 0x53, 0x40)        # LDA #$0E / TAM #$40
    s5.abs(0x20, L['mk'])
    s5.db(0x68, 0x53, 0x40)                     # PLA / TAM #$40
    s5.db(0xA9, 0x3A, 0x85, 0x2B, 0x60)         # original: LDA #$3A / STA $2B
    sc = s5.done()
    assert 0xFFCC + len(sc) <= 0xFFE0, hex(0xFFCC + len(sc))
    r.patch(0, 0xFFCC, b'\xFF' * len(sc), sc, 'marker stub (maps bank 5)')
    r.patch(0, 0xF8F9, [0xA9, 0x18], [0xA9, 0x14], 'sprite renderer starts at entry 5')
    r.patch(0, 0xF90A, [0xA9, 0x3A, 0x85, 0x2B], [0x20, 0xCC, 0xFF, 0xEA], 'renderer -> marker stub')
    r.patch(0, 0xFAD2, [0xE3, 0x41, 0xFC, 0x02, 0x00, 0x30, 0x00], [0xE3, 0x41, 0xFC, 0x02, 0x00, 0x28, 0x00], 'HUD copy: entries 0-4 only')

def add_ram_loader(r):
    code = getattr(r, 'ram_code', b'')
    if not code: return
    org = getattr(r, 'b0e_pc', 0xC000 + MK_PAT_OFF)
    a = Asm(org)                                 # bank $0E, mapped at MPR6 by the stub
    a.label('init')
    a.abs(0xAD, RAM_CODE_FLAG); a.db(0xC9, 0x5A); a.br(0xF0, 'in_r')
    src = None
    a.db(0x73); a.fix.append(('abs', len(a.b), 'img')); a.db(0, 0, RAM_CODE & 0xFF, RAM_CODE >> 8, len(code) & 0xFF, len(code) >> 8)  # TII img,RAM_CODE,len
    a.db(0xA9, 0x5A); a.abs(0x8D, RAM_CODE_FLAG)
    a.label('in_r'); a.db(0x60)
    a.label('img'); a.b += code
    blob = a.done()
    assert org + len(blob) <= 0xE000
    r.patch(MK_PAT_BANK, org, b'\xFF' * len(blob), blob, 'RAM code loader + image (bank $0E)')
    r.loader_init = a.labels['init']
    # fixed-bank stub in the dead tail of the original pad routine (0:E125-E134, unreachable since the new controls)
    st = Asm(0xE125)
    st.db(0x43, 0x40, 0x48, 0xA9, MK_PAT_BANK, 0x53, 0x40)     # TMA #$40 / PHA / LDA #$0E / TAM #$40
    st.abs(0x20, a.labels['init'])
    st.db(0x68, 0x53, 0x40)                                 # PLA / TAM #$40
    st.abs(0x4C, 0xE135)                                    # continue the vblank handler
    sc = st.done(); assert len(sc) <= 16
    orig = bytes(r.d[phys(0, 0xE125):phys(0, 0xE125) + len(sc)])
    r.patch(0, 0xE125, orig, sc, 'RAM loader stub (dead pad-routine tail)')
    # the new pad routine ends with JMP $E135: route it through the stub
    pad_end = bytes([0x4C, 0x35, 0xE1])
    i = r.d.find(pad_end, phys(0, 0xFF20), phys(0, 0xFFE0))
    assert i > 0
    r.patch(0, 0xE000 + (i & 0x1FFF), pad_end, [0x4C, 0x25, 0xE1], 'pad routine -> RAM loader stub')

def add_menu(r, src):
    import menu
    assert NEW_CONTROLS, 'the menu reads the physical buttons from the new pad routine ($36F4)'
    org = 0xC000
    code, lab = menu.build_menu(bytes(src), org, {'PHYS': 0x36F4, 'RAM_RULES': RAM_RULES, 'MK_LOADED': RAM_MK_LOADED,
        'MB4': MENU_BANK - 4, 'HOLD': TRAIN_HOLD, 'CDPAT': countdown_patterns(bytes(src)), 'PZCDPAT': menu.pause_digit_patterns(bytes(src)),
        'RAM_HITBOX_HIDE': RAM_HITBOX_HIDE, 'RAM_SPEEDSEL': RAM_SPEEDSEL, 'SPEED_DEFAULT': SHIP_SPEED_DEFAULT})
    assert org + len(code) <= 0xE000, 'menu bank full: %X' % (org + len(code))
    r.patch(MENU_BANK, org, b'\xFF' * len(code), code, 'title menu, options, music player (new bank)')
    r.menu_end = org + len(code)
    # title wait loop (0:E9E1-E9F7: wait for Run or a 10 s timeout) -> menu, then the original exit.
    # Banks go through the game's own mapper ($E2CB: 5 banks from A into MPR2-6, shadow $04), because the vblank
    # handler remaps MPR2-6 from $04 after the sound driver: MENU_BANK - 4 .. MENU_BANK puts the menu at $C000.
    st = Asm(0xE9E1)
    st.db(0xA5, 0x04, 0x48, 0xA9, MENU_BANK - 4)       # LDA $04 / PHA / LDA #first bank
    st.abs(0x20, 0xE2CB)
    st.abs(0x20, lab['menu'])
    st.db(0x68); st.abs(0x20, 0xE2CB)                   # PLA / JSR $E2CB (banks back)
    st.abs(0x4C, 0xE9F8)
    sc = st.done()
    orig = bytes.fromhex('2064E1A50F2908D00EC629D0F3A93C8529C62AD0EBE62B')
    r.patch(0, 0xE9E1, orig[:len(sc)], sc, 'title wait loop -> menu')
    # the game's pause (0:E6E6-E6F7: sound pause, wait for Run with palette cycling, sound back) -> pause menu
    st = Asm(0xE6E6)
    st.db(0xA5, 0x04, 0x48, 0xA9, MENU_BANK - 4); st.abs(0x20, 0xE2CB)
    st.abs(0x20, lab['pause'])
    st.db(0x68); st.abs(0x20, 0xE2CB); st.db(0x60)
    sc = st.done()
    orig = bytes.fromhex('202CE32064E120DAE5A50F2908F0F4203BE3')
    assert len(sc) <= len(orig)
    r.patch(0, 0xE6E6, orig[:len(sc)], sc, 'pause -> pause menu')
    assert RAM_CODE + len(r.ram_code) <= 0x39E0, 'RAM code runs into the pause trampoline ($39E0)'
    # the hidden options screen (Select held at Run) is replaced by the menu's Options
    r.patch(0, 0xEA37, [0xA5, 0x05, 0x29, 0x04, 0xD0, 0x0C], [0xA5, 0x05, 0x29, 0x00, 0xD0, 0x0C], 'no Select+Run options')

def free_tail(r, bank, lo=0xC000):
    """First free ($FF) address after the last used byte of a bank mapped at lo (2 bytes gap)."""
    b0 = phys(bank, lo); i = b0 + 0x2000
    while i > b0 and r.d[i - 1] == 0xFF: i -= 1
    return lo + (i - b0) + 2

def add_training(r):
    import menu
    from asm6280 import assemble
    T = menu.TR
    # first spawn of a training game: weapon and power from the Training screen (as the demo does at 1:5825)
    org = free_tail(r, 5)
    src = '\n'.join(['%s = $%04X' % (k, v) for k, v in T.items()] + ['''
sp_hook:
    LDA $A5
    BNE sp_demo             ; attract demo: original path (1:5825 stores A in $57)
    LDA TRSPAWN
    BEQ sp_skip
    STZ TRSPAWN
    LDA TRWPN
    STA $59                 ; weapon 0 red, 1 green, 2 blue
    LDA TRPOW
    STA $5D                 ; power level 0-2
sp_skip:
    PLA
    PLA
    JMP $582F
sp_demo:
    RTS
'''])
    code, lab = assemble(src, org)
    assert org + len(code) <= 0xE000, 'bank 5 full'
    r.patch(5, org, b'\xFF' * len(code), code, 'training: weapon/power at the first spawn')
    h = lab['sp_hook']
    r.patch(1, 0x5821, [0xA5, 0xA5, 0xF0, 0x0A], [0x20, h & 0xFF, h >> 8, 0xEA], 'spawn -> training weapon/power')

    # quick restart: hold I + II + Run for TRAIN_HOLD frames in a training game. Runs every vblank (bank $0E,
    # after the RAM loader). Countdown "2", "1" in the marker's sprite entry. Restart: stack reset, sound reset
    # ($E2DC, which also maps banks 1-5 back), then the game start at $E390 (reads $4D). II (bomb) is ignored
    # after the restart until it is released.
    org = free_tail(r, 0x0E)
    pat = countdown_patterns(r.src)
    mk_ld = r.mk_labels['mk_ld']
    src = '\n'.join(['%s = $%04X' % (k, v) for k, v in T.items()] + ['PZACT = $%04X' % menu.PZ['PZACT'],
        'PHYS = $36F4', 'HOLD = %d' % TRAIN_HOLD, 'INIT = $%04X' % r.loader_init, 'MK_LD = $%04X' % mk_ld,
        'RULES = $%04X' % RAM_RULES, 'CDL = $%04X' % (menu.TRAM + 13), 'CDV = $%04X' % CD_VRAM, 'CDV2 = $%04X' % (CD_VRAM + 0x40), '''
vb:
    JSR INIT
    LDA BLOCKB
    BEQ vb_1
    LDA PHYS
    AND #$02
    BNE vb_blk
    STZ BLOCKB
    BRA vb_1
vb_blk:
    LDA $05
    AND #$FE                ; game I = bomb
    STA $05
    LDA $0F
    AND #$FE
    STA $0F
vb_1:
    LDA INTRAIN
    BEQ vb_clr
    LDA $A5
    BNE vb_clr
    LDA PHYS
    AND #$0B
    CMP #$0B                ; I + II + Run held
    BNE vb_clr
    INC TRCNT
    LDA TRCNT
    CMP #1
    BNE vb_c
    STZ CDL                 ; reload the digits each time (a game start clears that VRAM)
vb_c:
    CMP #HOLD
    BCC vb_e
    LDA PZACT
    BNE vb_cap              ; pause menu open: it restores everything and restarts itself
    JMP tr_go
vb_cap:
    LDA #HOLD
    STA TRCNT
    RTS
vb_e:
    LDA PZACT
    BNE vb_d                ; pause menu open: it draws the countdown (no VRAM writes from here)
    BBR7 $BD,vb_d           ; paused (sound driver pause bit): the renderer is stopped, draw the digit here
    JSR cd_load
    JSR mawr5
    JSR cd_write
    LDA #$13                ; SATB: DMA the sprite table again
    STA $0000
    STZ $0002
    LDA #$08
    STA $0003
    LDA $03
    STA $0000
vb_d:
    RTS
vb_clr:
    STZ TRCNT
    RTS

tr_go:
    LDX #$FF
    TXS
    LDA #>($E390-1)
    PHA
    LDA #<($E390-1)
    PHA
    STZ TRCNT
    LDA #1
    STA TRSPAWN
    STA BLOCKB
    STA $04                 ; $E2DC maps banks 1-5 back from this
    LDA TRAREA
    STA $4D
    CLI
    JMP $E2DC

; marker entry 5: while the restart is held, a big countdown digit in the middle of the screen instead
cd_chk:
    LDA TRCNT
    BNE cd_on
    LDA RULES
    JMP MK_LD+3
cd_on:
    JSR cd_load
    JSR mawr5
    JMP cd_write

; digit patterns into VRAM once (VRAM $0C00-$0FFF is never written by the game)
cd_load:
    LDA CDL
    CMP #$A5
    BEQ cl_d
    LDA #0
    STA $03
    STA $0000
    LDA #<CDV
    STA $0002
    LDA #>CDV
    STA $0003
    LDA #2
    STA $03
    STA $0000
    TIA cdpat,$0002,256
    LDA #$A5
    STA CDL
cl_d:
    RTS

mawr5:
    LDA #0
    STA $03
    STA $0000
    LDA #$14
    STA $0002
    LDA #$08
    STA $0003
    LDA #2
    STA $03
    STA $0000
    RTS

cd_write:
    LDA #<(112-8+64)
    STA $0002
    LDA #>(112-8+64)
    STA $0003
    LDA #<(128-8+32)
    STA $0002
    LDA #>(128-8+32)
    STA $0003
    LDA TRCNT
    CMP #HOLD//2
    LDA #(CDV>>5)&$FF
    BCC cd_p
    LDA #(CDV2>>5)&$FF
cd_p:
    STA $0002
    LDA #CDV>>13
    STA $0003
    LDA $59
    AND #$0F
    ORA #$80
    STA $0002
    STZ $0003
    RTS
'''] + ['cdpat: .db ' + ','.join('$%02X' % b for b in pat)])
    code, lab = assemble(src, org)
    assert org + len(code) <= 0xE000, 'bank $0E full'
    r.patch(0x0E, org, b'\xFF' * len(code), code, 'training restart + countdown (bank $0E)')
    r.training_labels = lab
    v = lab['vb']
    r.patch(0, 0xE12D, [r.loader_init & 0xFF, r.loader_init >> 8], [v & 0xFF, v >> 8], 'vblank stub -> training check')
    c = lab['cd_chk']
    rl = RAM_RULES
    r.patch(0x0E, mk_ld, [0xAD, rl & 0xFF, rl >> 8], [0x4C, c & 0xFF, c >> 8], 'marker -> countdown check')

def add_marker_guard(r):
    """The marker pattern sits in BG tiles $EC-$EF (boot data from bank $0A), which the metal-panel wipes use.
    Load it only while the ship is flying; whenever it isn't, put the boot tiles back (once)."""
    from asm6280 import assemble
    L = r.mk_labels
    mk, mk_ld = L['mk'], L['mk_ld']
    org = free_tail(r, 0x0E)
    src = '\n'.join(['LOADED = $%04X' % RAM_MK_LOADED, 'MKV = $%04X' % MK_VRAM,
                      'SRC = $%04X' % (0xA800 + (MK_VRAM - 0x0C00) * 2), 'MK3 = $%04X' % (mk + 3), 'MKLD = $%04X' % mk_ld, '''
mkpre:
    LDA $2230
    CMP #$58                ; ship flying (handler $588D)
    BNE mg_no
    LDA LOADED
    JMP MK3
mg_no:
    LDA LOADED
    BEQ mg_x                ; any shape loaded ($A5/$A6)
    SEI                     ; boot tiles back: bank $0A at $A000 (interrupts off: vblank remaps MPR2-6)
    TMA #$20
    PHA
    LDA #$0A
    TAM #$20
    LDA #0
    STA $03
    STA $0000
    LDA #<MKV
    STA $0002
    LDA #>MKV
    STA $0003
    LDA #2
    STA $03
    STA $0000
    TIA SRC,$0002,128
    LDA #0                  ; MAWR back to SAT entry 5
    STA $03
    STA $0000
    LDA #$14
    STA $0002
    LDA #$08
    STA $0003
    LDA #2
    STA $03
    STA $0000
    PLA
    TAM #$20
    CLI
    STZ LOADED
mg_x:
    JMP MKLD
'''])
    code, lab = assemble(src, org)
    assert org + len(code) <= 0xE000, 'bank $0E full'
    r.patch(0x0E, org, b'\xFF' * len(code), code, 'marker pattern only while flying (bank $0E)')
    m = lab['mkpre']
    rl = RAM_MK_LOADED
    r.patch(0x0E, mk, [0xAD, rl & 0xFF, rl >> 8], [0x4C, m & 0xFF, m >> 8], 'marker entry -> flying check')

def add_flicker(r):
    """Under AJAX REV. rules, reverse the game's object draw list ($2BF0, $FF-terminated) on odd frames.
    Object 0 (the player) stays first. Runs from the marker stub at 0:FFCC, after the list is built (0:FA4B)."""
    from asm6280 import assemble
    org = free_tail(r, 0x0E)
    mk = r.mk_labels['mk']
    src = """
RULES = $%04X
LIST = $2BF0
HI = $2C
fl:
    LDA RULES
    BNE fl_out
    LDA $01
    LSR A
    BCC fl_out
    CLX
    LDA LIST
    BNE fl_s
    INX                     ; keep the player first
fl_s:
    TXA
    TAY
fl_e:
    LDA LIST,Y
    BMI fl_f
    INY
    BRA fl_e
fl_f:
    STY HI
    CPX HI
    BEQ fl_out              ; nothing to reverse
    DEY
    STY HI
fl_r:
    CPX HI
    BCS fl_out
    LDA LIST,X
    PHA
    LDA LIST,Y
    STA LIST,X
    PLA
    STA LIST,Y
    INX
    DEY
    STY HI
    BRA fl_r
fl_out:
    JMP $%04X
""" % (RAM_RULES, mk)
    code, lab = assemble(src, org)
    assert org + len(code) <= 0xE000, 'bank $0E full'
    r.patch(0x0E, org, b'\xFF' * len(code), code, 'sprite flicker: reverse draw order on odd frames (bank $0E)')
    fl = lab['fl']
    r.patch(0, 0xFFD4, [mk & 0xFF, mk >> 8], [fl & 0xFF, fl >> 8], 'marker stub -> flicker, then marker')

def add_rank_hud(r):
    import menu, rankhud
    org = free_tail(r, 0x0E)
    code, lab = rankhud.build(r.src, org, {'RULES': RAM_RULES, 'RKLAST': menu.TRAM + 14, 'RKT': menu.TRAM + 15,
                                           'RKO': menu.TRAM + 17, 'RKTN': menu.TRAM + 18, 'TRCNT': menu.TR['TRCNT']})
    assert org + len(code) <= 0xE000, 'bank $0E full'
    r.patch(0x0E, org, b'\xFF' * len(code), code, 'rank on the HUD (bank $0E)')
    cd = r.training_labels['cd_chk']
    tc = menu.TR['TRCNT']
    rk = lab['rk']
    r.patch(0x0E, cd, [0xAD, tc & 0xFF, tc >> 8], [0x20, rk & 0xFF, rk >> 8], 'marker entry -> rank HUD (returns LDA TRCNT)')

def countdown_patterns(rom):
    """'2' and '1' from the game's font, doubled to 16x16, white (15) with a dark outline (7): 2 sprite patterns."""
    import menu
    out = b''
    for ch in '21':
        g = menu.glyph(rom, ord(ch))
        big = [[1 if g[y // 2][x // 2] else 0 for x in range(16)] for y in range(16)]
        px = [[0] * 16 for _ in range(16)]
        for y in range(16):
            for x in range(16):
                if big[y][x]: px[y][x] = 15
                elif any(0 <= y + dy < 16 and 0 <= x + dx < 16 and big[y + dy][x + dx]
                         for dy in (-1, 0, 1) for dx in (-1, 0, 1)): px[y][x] = 7
        planes = [[0] * 16 for _ in range(4)]
        for y in range(16):
            for x in range(16):
                for b in range(4):
                    if px[y][x] >> b & 1: planes[b][y] |= 0x8000 >> x
        out += bytes(b for pl in planes for w in pl for b in (w & 0xFF, w >> 8))
    return out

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

SRC_PATH = None

def main():
    global SRC_PATH
    SRC_PATH = sys.argv[1]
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
