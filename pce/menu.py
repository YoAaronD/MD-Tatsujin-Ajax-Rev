"""Title menu and Options for Tatsujin Ajax Rev. (PC Engine). Called from build_patch.py (add_menu).

Title (mocked up and approved 2026-12-02, layout A2):
    row 14  A J A X   R E V .        centred under the logo (pre-shifted tiles, palette 5 = logo blue)
    row 16  GAME START    TRAINING   2x2 grid; selected item in palette 4 (logo orange), others palette 2
    row 18  MUSIC         OPTIONS
    rows 20-22 TAITO logo, 24 / 26 copyright lines, 28 CREDIT (the original rows, moved down while the menu shows)
Options (replaces the hidden Select+Run screen): LEVEL ($4C, EASY/NORMAL/HARD/EXPART), EXTEND ($48, 8 settings),
RULES, HITBOX, SHIP SPEED. Up/Down picks, Left/Right changes at once, II goes back.
Buttons: I or Run confirms, II cancels, III/Select does nothing (read from the physical-button byte $36F4, since
the controls map I and III to the same game button).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
from asm6280 import assemble

FONT = 0x13C00                    # ROM offset of the 8x8 font = VRAM tiles $500-$55F (tile $500 + char code)
TILE_VRAM = 0x0C40                # custom tiles: $0C40-$0FFF is never written by the game (marker uses $0C00-$0C3F)
TILE0 = TILE_VRAM >> 4            # first custom tile number ($C4)
RAM = 0x3A00                      # menu variables + row buffer ($36C4-$3FFF is never written after the boot clear)


def mk(r, g, b): return g << 6 | r << 3 | b

PAL4 = [0, mk(7, 7, 6), mk(7, 7, 5), mk(7, 6, 4), mk(7, 5, 3), mk(7, 4, 2), mk(7, 3, 1)] + [0] * 9   # orange
PAL5 = [0, mk(7, 7, 7), mk(5, 5, 7), mk(3, 3, 7), mk(1, 1, 7), mk(0, 0, 7), mk(0, 0, 5)] + [0] * 9   # blue


def glyph(rom, c):
    o = FONT + c * 32
    t = rom[o:o + 32]
    px = []
    for y in range(8):
        p0, p1, p2, p3 = t[y * 2], t[y * 2 + 1], t[16 + y * 2], t[16 + y * 2 + 1]
        px.append([(p0 >> (7 - x) & 1) | (p1 >> (7 - x) & 1) << 1 | (p2 >> (7 - x) & 1) << 2 | (p3 >> (7 - x) & 1) << 3
                   for x in range(8)])
    return px


def enc(px):
    b = bytearray(32)
    for y in range(8):
        for x in range(8):
            v = px[y][x]; m = 1 << (7 - x)
            if v & 1: b[y * 2] |= m
            if v & 2: b[y * 2 + 1] |= m
            if v & 4: b[16 + y * 2] |= m
            if v & 8: b[16 + y * 2 + 1] |= m
    return bytes(b)


# Music player: (song id, name, ALL-mode length in frames, loops). Measured in pcesim from the PSG registers
# (driver request at the title, 9000 frames): loop = smallest exact repeat, intro = frames before it.
# Songs: intro + 2 loops. Jingles: last note + 90 frames. LAUNCH (id 1) runs 960 frames and then continues into
# the stage 1 song, so it is cut there (the game itself switches to stage 1 after 711 frames).
TRACKS = [(0x02, 'STAGE 1', 21 + 2 * 3040, 1), (0x03, 'STAGE 2', 1061 + 2 * 3760, 1),
          (0x04, 'STAGE 3', 341 + 2 * 2560, 1), (0x05, 'STAGE 4', 793 + 2 * 3456, 1),
          (0x06, 'STAGE 5', 1301 + 2 * 3520, 1), (0x07, 'BOSS', 821 + 2 * 2240, 1),
          (0x09, 'GAME OVER', 200 + 90, 0), (0x0A, 'CONTINUE', 904 + 90, 0),
          (0x08, 'ENDING', 2224 + 90, 0), (0x01, 'LAUNCH', 960, 0)]

# Training: the game's own respawn points (area = stage * 20 + section, as in the restart table 0:F637 and the
# start area $4D -> $53). Measured in pcesim: every area in the table started from $4D, grouped by the start
# position it lands on ($78/$79 after the stage build); the last of each stage is the boss restart (BOSS).
TRAIN_POINTS = [[0, 1, 3, 5, 8, 10, 13], [21, 23, 25, 26, 28, 30, 32, 35, 37],
                [44, 46, 47, 48, 49, 50, 51, 53, 55], [61, 63, 64, 65, 68, 72, 74],
                [80, 81, 84, 86, 89, 91, 93, 97]]
TRAM = 0x3BE0                     # training RAM (kept through the game): see TR_* below
TR = dict(INTRAIN=TRAM + 0, TRSPAWN=TRAM + 1, TRAREA=TRAM + 2, TRWPN=TRAM + 3, TRPOW=TRAM + 4, TRCNT=TRAM + 5,
          BLOCKB=TRAM + 6, TRSTG=TRAM + 7, TRPT=TRAM + 8, TRCUR=TRAM + 9, TRCNTV=TRAM + 10, TRVLO=TRAM + 11,
          TRVHI=TRAM + 12)                # TRAM + 13: countdown loaded ($A5); 14-18: rank HUD (build_patch)

# Pause menu (AJAX REV. rules; ORIGINAL keeps the plain pause). Sprites over the dimmed game: 2 letters per 16x16
# pattern (top 8 rows), selected item in the orange palette (sprite palette 15), the rest white (14).
PAUSE_ITEMS = ['RESUME', 'RESTART STAGE', 'TITLE']
PAUSE_Y = [92, 108, 124]          # screen y of each line
PZ = dict(PZACT=0x3703, PZCUR=0x3704, PZT=0x3705, PZHID=0x3706, PZPRV=0x3707, PZNEW=0x3708, PZK=0x3709,
          PZL=0x370A, PZH=0x370B, PZB=0x370C, PZN=0x370E, PZ26=0x370F, PZ27=0x3710, PZBLK=0x3711, PZBLKH=0x3719,
          PZPAL=0x3728, PZSAT2=0x3770, PZBITS=0x3A00, PZMAP=0x3B00, PZSAT=0x3B40, PZSV=0x3C00, TRAMP=0x39E0, PZUSE=0x37E0, PZPW=0x37E2, PZPO=0x37E3)
PZ_WHITE = [0, mk(7, 5, 7), mk(7, 7, 7), mk(7, 6, 7), mk(7, 5, 7), mk(7, 4, 7), mk(7, 3, 7), mk(1, 1, 1)] + [0] * 7 + [mk(7, 7, 7)]
PZ_ORANGE = PAL4[:7] + [mk(1, 1, 1)] + [0] * 7 + [mk(7, 7, 7)]


def pause_digit_patterns(rom):
    """Pause-menu countdown '2' and '1': the 8x8 menu font at its own size, centred in a 16x16 pattern, in the font's
    own colour indices (shown through the white pause palette, like the unselected menu items)."""
    out = b''
    for ch in '21':
        g = glyph(rom, ord(ch))
        planes = [[0] * 16 for _ in range(4)]
        for y in range(8):
            for x in range(8):
                v = g[y][x]
                for b in range(4):
                    if v >> b & 1: planes[b][y + 4] |= 0x8000 >> (x + 4)
        out += bytes(b for pl in planes for w in pl for b in (w & 0xFF, w >> 8))
    return out


def pause_data(rom):
    """-> (pattern bytes for the unique letter pairs, sprite list [(item, y, x, pattern index)])"""
    pairs, sprites = [], []
    for item, (text, y) in enumerate(zip(PAUSE_ITEMS, PAUSE_Y)):
        x0 = (256 - len(text) * 8) // 2
        t = text + (' ' if len(text) % 2 else '')
        for k in range(0, len(t), 2):
            pr = t[k:k + 2]
            if pr not in pairs: pairs.append(pr)
            sprites.append((item, y + 64, x0 + k * 8 + 32, pairs.index(pr)))
    assert len(pairs) == 10, pairs
    pats = b''
    for pr in pairs:
        planes = [[0] * 16 for _ in range(4)]
        for c, ch in enumerate(pr):
            if ch == ' ': continue
            g = glyph(rom, ord(ch))
            for y in range(8):
                for x in range(8):
                    v = g[y][x]
                    for b in range(4):
                        if v >> b & 1: planes[b][y] |= 0x8000 >> (c * 8 + x)
        pats += bytes(b for pl in planes for w in pl for b in (w & 0xFF, w >> 8))
    return pats, sprites

SUB = 'A J A X   R E V .'
SUB_X = 7 * 8 + 5                 # pixel x of the first letter: centres the text on the logo (x 127.5)


def tiles(rom):
    """-> (tile bytes, {name: tile number}, subtitle cells [(col, tile or None)])"""
    out, names = [], {}
    def add(px):
        out.append(enc(px)); return TILE0 + len(out) - 1
    names['>'] = add([r[::-1] for r in glyph(rom, 0x28)])             # mirror of the font's left arrow
    names['/'] = add([[1 if x == 6 else 0 for x in range(8)],
                      [2 if x in (5, 6) else 0 for x in range(8)], [3 if x in (4, 5) else 0 for x in range(8)],
                      [4 if x in (3, 4) else 0 for x in range(8)], [5 if x in (2, 3) else 0 for x in range(8)],
                      [6 if x in (1, 2) else 0 for x in range(8)], [6 if x == 1 else 0 for x in range(8)], [0] * 8])
    # subtitle: built at runtime from the font tiles in VRAM (cell = (left glyph << 3) | (right glyph >> 5) per
    # plane byte); here: the glyph pair for each cell, checked against a direct pixel rendering
    line = [[0] * 256 for _ in range(8)]
    for i, ch in enumerate(SUB):
        if ch == ' ': continue
        g = glyph(rom, 0x23 if ch == '.' else ord(ch))
        for y in range(8):
            for x in range(8):
                if g[y][x]: line[y][SUB_X + i * 8 + x] = g[y][x]
    assert SUB_X % 8 == 5
    first = SUB_X // 8
    code = lambda ch: 0x23 if ch == '.' else ord(ch)
    cells = []
    for k in range(len(SUB) + 1):
        a = code(SUB[k - 1]) if k > 0 else 0x20                 # glyph starting in the previous cell (pixels 3-7)
        b = code(SUB[k]) if k < len(SUB) else 0x20              # glyph starting 5 px into this cell (pixels 0-2)
        col = first + k
        ref = enc([row[col * 8:col * 8 + 8] for row in line])
        ga, gb = enc(glyph(rom, a)), enc(glyph(rom, b))
        assert bytes(((ga[j] << 3) | (gb[j] >> 5)) & 0xFF for j in range(32)) == ref, col
        cells.append((col, a, b))
    return b''.join(out), names, cells


def build_menu(rom, org, s):
    """rom = original ROM bytes; org = load address (bank $0E at $C000); s = dict of RAM addresses/settings."""
    tdata, tn, sub_cells = tiles(rom)
    pz_pat, pz_spr = pause_data(rom)
    assert TILE0 + len(tdata) // 32 <= 0x100

    def chars(text):
        out = []
        for ch in text:
            if ch == '.': out.append(0x23)
            elif ch == '<': out.append(0x28)
            elif ch in tn: out.append(tn[ch])
            else:
                assert 0x20 <= ord(ch) < 0x60, ch; out.append(ord(ch))
        return out

    def rec(row, col, text):           # BAT address + chars + $FF
        a = row * 64 + col
        return [a & 0xFF, a >> 8] + chars(text) + [0xFF]

    data = {}
    c0 = sub_cells[0][0]
    t0 = TILE0 + len(tdata) // 32                    # runtime subtitle tiles follow the static ones
    nsub = len(sub_cells)
    assert t0 + nsub <= 0x100
    data['s_sub'] = [(14 * 64 + c0) & 0xFF, (14 * 64 + c0) >> 8] + [t0 + k for k in range(nsub)] + [0xFF]
    data['sub_a'] = [a for _, a, _ in sub_cells]; data['sub_b'] = [b for _, _, b in sub_cells]
    data['sub_vlo'] = [((t0 + k) * 16) & 0xFF for k in range(nsub)]
    data['sub_vhi'] = [((t0 + k) * 16) >> 8 for k in range(nsub)]
    data['s_i0'] = rec(16, 5, 'GAME START'); data['s_i1'] = rec(16, 19, 'TRAINING')
    data['s_i2'] = rec(18, 5, 'MUSIC'); data['s_i3'] = rec(18, 19, 'OPTIONS')
    data['s_head'] = rec(16, (32 - 13) // 2, 'O P T I O N S')
    data['s_prompt'] = rec(28, (32 - 20) // 2, '< > CHANGE   II BACK')
    data['s_mhead'] = rec(16, (32 - 9) // 2, 'M U S I C')
    for i, l in enumerate(['TRACK', 'MODE', 'PLAY', 'STOP']):
        data['s_ml%d' % i] = rec(18 + 2 * i, 3, l.ljust(13))
    for i, (sid, name, ln, lp) in enumerate(TRACKS):
        data['t_%d' % i] = chars(name) + [0xFF]
        line = ('PLAYING  ' + name).center(24)
        data['s_pl%d' % i] = rec(26, 4, line)
    data['s_noplay'] = rec(26, 4, ' ' * 24)
    data['m_one'] = chars('ONE') + [0xFF]; data['m_all'] = chars('ALL') + [0xFF]
    data['s_thead'] = rec(16, (32 - 15) // 2, 'T R A I N I N G')
    data['s_tprompt'] = rec(28, (32 - 28) // 2, '< > CHANGE  I START  II BACK')
    for i, l in enumerate(['STAGE', 'POINT', 'WEAPON', 'POWER', 'RULES']):
        data['s_tl%d' % i] = rec(18 + 2 * i, 3, l.ljust(13))
    for i in range(5): data['ts_%d' % i] = chars(str(i + 1)) + [0xFF]
    for si, pts in enumerate(TRAIN_POINTS):
        for j in range(len(pts)):
            data['tp%d_%d' % (si, j)] = chars('BOSS' if j == len(pts) - 1 else '%02d' % (j + 1)) + [0xFF]
    for i, w in enumerate(['RED', 'GREEN', 'BLUE']): data['tw_%d' % i] = chars(w) + [0xFF]
    t = list(rom[0xF637 - 0xE000:0xF637 - 0xE000 + 100])
    for si, pts in enumerate(TRAIN_POINTS):
        for a in pts: assert a in t and a // 20 in (si, si + 1), (si, a)
    labels = ['LEVEL', 'EXTEND', 'RULES', 'HITBOX', 'SHIP SPEED']
    for i, l in enumerate(labels):
        data['s_l%d' % i] = rec(18 + 2 * i, 3, l.ljust(13))
    first = [20, 30, 50, 70, 90, 100, 300, 500]; every = [300, 250, 200, 200, 250, 300, 100, 50]
    # sanity: the game's own extend tables (bank 1 $4575 / $4595, BCD, x100 points)
    for i in range(8):
        f = rom[0x2000 + 0x0575 + i * 4: 0x2000 + 0x0575 + i * 4 + 4].hex()
        e = rom[0x2000 + 0x0595 + i * 4: 0x2000 + 0x0595 + i * 4 + 4].hex()
        assert int(f) * 100 == first[i] * 1000 and int(e) * 100 == every[i] * 1000, (i, f, e)
    vals = [['EASY', 'NORMAL', 'HARD', 'EXPART'],
            ['%dK/%dK' % (a, b) for a, b in zip(first, every)],
            ['AJAX REV.', 'ORIGINAL'],
            ['SHOW', 'HIDE'],
            [str((v + s['SPEED_DEFAULT'] - 1) % 5 + 1) for v in range(5)]]   # stored as (choice - default) mod 5
    for i, vl in enumerate(vals):
        for j, v in enumerate(vl):
            data['v%d_%d' % (i, j)] = chars(v) + [0xFF]
    addrs = [0x204C, 0x2048, s['RAM_RULES'], s['RAM_HITBOX_HIDE'], s['RAM_SPEEDSEL']]
    counts = [len(v) for v in vals]

    src = ['VDC_AR = $0000', 'VDC_L = $0002', 'VDC_H = $0003',
           'VCE_AL = $0402', 'VCE_AH = $0403', 'VCE_DL = $0404', 'VCE_DH = $0405',
           'REG = $03', 'NEWP = $0F', 'PTR = $26', 'TIM1 = $29', 'TIM2 = $2A', 'EXITC = $2B',
           'PHYS = $%04X' % s['PHYS'], 'WAITV = $E164', 'MKLOAD = $%04X' % s['MK_LOADED'],
           'M_CUR = $%04X' % (RAM + 0), 'M_OCUR = $%04X' % (RAM + 1), 'M_PREV = $%04X' % (RAM + 2),
           'M_PAL = $%04X' % (RAM + 3), 'M_NEW = $%04X' % (RAM + 4), 'M_CNT = $%04X' % (RAM + 5),
           'M_DIR = $%04X' % (RAM + 6), 'M_ROW = $%04X' % (RAM + 7), 'M_SEL = $%04X' % (RAM + 9),
           'M_MCUR = $%04X' % (RAM + 10), 'M_TRK = $%04X' % (RAM + 11), 'M_MODE = $%04X' % (RAM + 12),
           'M_PLAY = $%04X' % (RAM + 13), 'M_CL = $%04X' % (RAM + 14), 'M_CH = $%04X' % (RAM + 15),
           'NTRK = %d' % len(TRACKS), 'PLAYSND = $E2ED', 'RULESV = $%04X' % s['RAM_RULES'],
           'BUF = $%04X' % (RAM + 0x10), 'GLR = $%04X' % (RAM + 0x190), 'NSUB = %d' % nsub,
           'TILEV = $%04X' % TILE_VRAM, 'TLEN = %d' % len(tdata), 'RARROW = $%02X' % tn['>']]
    src += ['%s = $%04X' % (k, v) for k, v in TR.items()]
    src += ['%s = $%04X' % (k, v) for k, v in PZ.items()]
    src += ['MB4 = $%02X' % s['MB4'], 'HOLD = %d' % s['HOLD'], 'NSPR = %d' % len(pz_spr)]
    src.append(ASM)
    src.append(PAUSE_ASM)
    src.append('pz_sy: .db ' + ','.join('$%02X' % y for _, y, _, _ in pz_spr))
    src.append('pz_sx: .db ' + ','.join('$%02X' % x for _, _, x, _ in pz_spr))
    src.append('pz_sp: .db ' + ','.join('%d' % pi for _, _, _, pi in pz_spr))
    src.append('pz_si: .db ' + ','.join('%d' % it for it, _, _, _ in pz_spr))
    src.append('pzpals: .dw ' + ','.join('$%03X' % c for c in PZ_WHITE + PZ_ORANGE))
    src.append('pzpat: .db ' + ','.join('$%02X' % b for b in pz_pat))
    src.append('pzcd: .db ' + ','.join('$%02X' % b for b in s['PZCDPAT']))
    src.append('bitm: .db 1,2,4,8,16,32,64,128')
    # tables
    rows_src = [18, 19, 20, 22, 24, 27]; rows_dst = [20, 21, 22, 24, 26, 28]
    def tbl(name, vs): src.append('%s: .db %s' % (name, ','.join('$%02X' % (v & 0xFF) for v in vs)))
    tbl('row_slo', [r * 64 for r in rows_src]); tbl('row_shi', [(r * 64) >> 8 for r in rows_src])
    tbl('row_dlo', [r * 64 for r in rows_dst]); tbl('row_dhi', [(r * 64) >> 8 for r in rows_dst])
    src.append('buf_lo: .db ' + ','.join('<(BUF+%d)' % (k * 64) for k in range(6)))
    src.append('buf_hi: .db ' + ','.join('>(BUF+%d)' % (k * 64) for k in range(6)))
    src.append('itm_lo: .db <s_i0,<s_i1,<s_i2,<s_i3'); src.append('itm_hi: .db >s_i0,>s_i1,>s_i2,>s_i3')
    src.append('lab_lo: .db ' + ','.join('<s_l%d' % i for i in range(5)))
    src.append('lab_hi: .db ' + ','.join('>s_l%d' % i for i in range(5)))
    tbl('adr_lo', addrs); tbl('adr_hi', [a >> 8 for a in addrs]); tbl('cnt', counts)
    src.append('vt_lo: .db ' + ','.join('<vt%d' % i for i in range(5)))
    src.append('vt_hi: .db ' + ','.join('>vt%d' % i for i in range(5)))
    src.append('mlab_lo: .db ' + ','.join('<s_ml%d' % i for i in range(4)))
    src.append('mlab_hi: .db ' + ','.join('>s_ml%d' % i for i in range(4)))
    src.append('mvt_lo: .db <mvt0,<mvt1'); src.append('mvt_hi: .db >mvt0,>mvt1')
    src.append('mvt0: .dw ' + ','.join('t_%d' % i for i in range(len(TRACKS))))
    src.append('mvt1: .dw m_one,m_all')
    src.append('play_lo: .db ' + ','.join('<s_pl%d' % i for i in range(len(TRACKS))))
    src.append('play_hi: .db ' + ','.join('>s_pl%d' % i for i in range(len(TRACKS))))
    tbl('trk_id', [t[0] for t in TRACKS]); tbl('trk_lo', [t[2] for t in TRACKS]); tbl('trk_hi', [t[2] >> 8 for t in TRACKS])
    tbl('trk_loop', [t[3] for t in TRACKS])
    src.append('tl_lo: .db ' + ','.join('<s_tl%d' % i for i in range(5)))
    src.append('tl_hi: .db ' + ','.join('>s_tl%d' % i for i in range(5)))
    src.append('tvs: .dw ' + ','.join('ts_%d' % i for i in range(5)))
    for si, pts in enumerate(TRAIN_POINTS):
        src.append('tvp%d: .dw %s' % (si, ','.join('tp%d_%d' % (si, j) for j in range(len(pts)))))
    src.append('tvw: .dw tw_0,tw_1,tw_2')
    src.append('tvn: .dw ts_0,ts_1,ts_2')
    src.append('tri_alo: .db <TRSTG,<TRPT,<TRWPN,<TRPOW,<RULESV')
    src.append('tri_ahi: .db >TRSTG,>TRPT,>TRWPN,>TRPOW,>RULESV')
    src.append('tri_cnt: .db 5,0,3,3,2')
    src.append('tri_vlo: .db <tvs,0,<tvw,<tvn,<vt2'); src.append('tri_vhi: .db >tvs,0,>tvw,>tvn,>vt2')
    src.append('tp_vlo: .db ' + ','.join('<tvp%d' % i for i in range(5)))
    src.append('tp_vhi: .db ' + ','.join('>tvp%d' % i for i in range(5)))
    tbl('tp_n', [len(p) for p in TRAIN_POINTS])
    base = [sum(len(p) for p in TRAIN_POINTS[:i]) for i in range(5)]
    tbl('tp_base', base); tbl('tp_area', [a for p in TRAIN_POINTS for a in p])
    for i, vl in enumerate(vals):
        src.append('vt%d: .dw %s' % (i, ','.join('v%d_%d' % (i, j) for j in range(len(vl)))))
    for k, v in data.items():
        src.append('%s: .db %s' % (k, ','.join('$%02X' % b for b in v)))
    src.append('pals: .dw ' + ','.join('$%03X' % c for c in PAL4 + PAL5))
    src.append('tiles: .db ' + ','.join('$%02X' % b for b in tdata))
    code, lab = assemble('\n'.join(src), org)
    return code, lab


ASM = r'''
; ---------------------------------------------------------------- entry (bank $0E at $C000, from the title loop)
; out: EXITC ($2B) = 0 start the game, 1 attract demo (idle timeout, as the original)
menu:
    JSR WAITV
    JSR gfx_load
    JSR snap_rows
    STZ M_CUR
    STZ INTRAIN             ; back on the title: no training game running
    STZ TRCNT
    LDA PHYS
    AND #$0B
    STA M_PREV              ; a button still held from before does not count as a press
t_redraw:
    JSR draw_title
    JSR t_reset
loop:
    JSR WAITV
    JSR input
    LDA NEWP
    AND #$F0
    ORA M_NEW
    BEQ idle
    JSR t_reset
    LDA NEWP
    AND #$50                ; up / down
    BEQ act_lr
    LDA M_CUR
    EOR #2
    STA M_CUR
    JSR draw_items
act_lr:
    LDA NEWP
    AND #$A0                ; left / right
    BEQ act_btn
    LDA M_CUR
    EOR #1
    STA M_CUR
    JSR draw_items
act_btn:
    LDA M_NEW
    AND #$09                ; I or Run
    BEQ loop
    LDA M_CUR
    BEQ start
    CMP #2
    BEQ go_mus
    CMP #3
    BEQ go_opt
    JSR training            ; carry set: start the training game
    BCS start_tr
    JMP t_redraw
go_opt:
    JSR options
    JMP t_redraw
go_mus:
    JSR music
    JMP t_redraw
idle:
    DEC TIM1
    BNE loop
    LDA #$3C
    STA TIM1
    DEC TIM2
    BNE loop
    LDA #1
    STA EXITC
    BRA leave
start:
    STZ $4D                 ; normal game: stage 1 from the start
    STZ INTRAIN
start_tr:
    STZ EXITC
leave:
    JSR clear_rows
    SEI                     ; VRAM $0C00-$0FFF back from ROM (bank $0A $0800, as at boot): the starfield tiles
    TMA #$20
    PHA
    LDA #$0A
    TAM #$20
    LDA #0
    STA REG
    STA VDC_AR
    STZ VDC_L
    LDA #$0C
    STA VDC_H
    LDA #2
    STA REG
    STA VDC_AR
    TIA $A800,VDC_L,$0800
    PLA
    TAM #$20
    CLI
    STZ MKLOAD              ; marker pattern goes back in when the game draws it
    LDX #0
rs_l:
    LDA row_slo,X
    STA M_ROW
    LDA row_shi,X
    STA M_ROW+1
    JSR wr_row
    INX
    CPX #6
    BNE rs_l
    RTS

t_reset:
    LDA #$3C
    STA TIM1
    LDA #$0A
    STA TIM2
    RTS

; new presses of the physical buttons (I=1 II=2 Run=8) -> M_NEW; directions come from NEWP's high nibble
input:
    LDA M_PREV
    EOR #$FF
    STA M_NEW
    LDA PHYS
    AND #$0B
    STA M_PREV
    AND M_NEW
    STA M_NEW
    RTS

; ---------------------------------------------------------------- graphics
gfx_load:
    LDA #64
    STA VCE_AL
    STZ VCE_AH
    LDX #0
gl_p:
    LDA pals,X
    STA VCE_DL
    INX
    LDA pals,X
    STA VCE_DH
    INX
    CPX #64
    BNE gl_p
    LDA #0
    STA REG
    STA VDC_AR
    LDA #<TILEV
    STA VDC_L
    LDA #>TILEV
    STA VDC_H
    LDA #2
    STA REG
    STA VDC_AR
    TIA tiles,VDC_L,TLEN
; subtitle tiles: each cell combines two font tiles read back from VRAM ($5000 + char * 16)
    LDX #0
gs_l:
    LDA sub_a,X
    LDY #0
    JSR rd_glyph
    LDA sub_b,X
    LDY #32
    JSR rd_glyph
    LDY #31
gs_b:
    LDA GLR,Y
    ASL A
    ASL A
    ASL A
    STA M_CNT
    LDA GLR+32,Y
    LSR A
    LSR A
    LSR A
    LSR A
    LSR A
    ORA M_CNT
    STA GLR,Y
    DEY
    BPL gs_b
    PHX
    LDA sub_vhi,X
    PHA
    LDA sub_vlo,X
    PLX
    JSR mawr
    TIA GLR,VDC_L,32
    PLX
    INX
    CPX #NSUB
    BNE gs_l
    RTS

; A = char: read font tile $5xx (16 words) into GLR+Y
rd_glyph:
    PHX
    PHA
    LDA #1
    STA REG
    STA VDC_AR              ; MARR
    PLA
    PHA
    ASL A
    ASL A
    ASL A
    ASL A
    STA VDC_L
    PLA
    LSR A
    LSR A
    LSR A
    LSR A
    ORA #$50
    STA VDC_H
    LDA #2
    STA REG
    STA VDC_AR
    LDX #16
rg_l:
    LDA VDC_L
    STA GLR,Y
    INY
    LDA VDC_H
    STA GLR,Y
    INY
    DEX
    BNE rg_l
    PLX
    RTS

; MAWR = A (low) / X (high), then select the data register
mawr:
    LDY #0
    STY REG
    STY VDC_AR
    STA VDC_L
    STX VDC_H
    LDY #2
    STY REG
    STY VDC_AR
    RTS

; rows 14-29, visible columns 0-31 only -> blank tile $0600 (columns 32-63 hold the panel-wipe graphics)
clear_rows:
    LDA #14
    STA M_CNT
cr_r:
    LDA M_CNT               ; MAWR = row * 64
    LSR A
    LSR A
    TAX
    LDA M_CNT
    AND #3
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    JSR mawr
    LDX #32
    LDA #$06
cr_l:
    STZ VDC_L
    STA VDC_H
    DEX
    BNE cr_l
    INC M_CNT
    LDA M_CNT
    CMP #30
    BNE cr_r
    RTS

; copy the original title rows (logo, copyright, credit) into BUF
snap_rows:
    LDX #0
sn_l:
    LDA #1
    STA REG
    STA VDC_AR              ; MARR
    LDA row_slo,X
    STA VDC_L
    LDA row_shi,X
    STA VDC_H
    LDA #2
    STA REG
    STA VDC_AR
    LDA buf_lo,X
    STA PTR
    LDA buf_hi,X
    STA PTR+1
    LDY #0
sn_r:
    LDA VDC_L
    STA (PTR),Y
    INY
    LDA VDC_H
    STA (PTR),Y
    INY
    CPY #64
    BNE sn_r
    INX
    CPX #6
    BNE sn_l
    RTS

; write BUF row X to BAT address M_ROW
wr_row:
    PHX
    LDA buf_lo,X
    STA PTR
    LDA buf_hi,X
    STA PTR+1
    LDA M_ROW
    LDX M_ROW+1
    JSR mawr
    LDY #0
wr_l:
    LDA (PTR),Y
    STA VDC_L
    INY
    LDA (PTR),Y
    STA VDC_H
    INY
    CPY #64
    BNE wr_l
    PLX
    RTS

; A = char/tile code: < $C0 = font tile $5xx, >= $C0 = custom tile $0xx; palette = M_PAL (high nibble)
putc:
    STA VDC_L
    CMP #$C0
    LDA M_PAL
    BCS pc_c
    ORA #$05
pc_c:
    STA VDC_H
    INC M_CNT
    RTS

; PTR -> BAT address (2 bytes), chars, $FF
putstr:
    LDY #1
    LDA (PTR),Y
    TAX
    LDA (PTR)
    JSR mawr
    LDY #2
    BRA pch_l
; PTR -> chars, $FF (at the current MAWR)
putchars:
    LDY #0
pch_l:
    LDA (PTR),Y
    CMP #$FF
    BEQ pch_d
    JSR putc
    INY
    BRA pch_l
pch_d:
    RTS

; ---------------------------------------------------------------- title menu
draw_title:
    JSR clear_rows
    JSR draw_sub
    JSR draw_items
    LDX #0
dt_l:
    LDA row_dlo,X
    STA M_ROW
    LDA row_dhi,X
    STA M_ROW+1
    JSR wr_row
    INX
    CPX #6
    BNE dt_l
    RTS

draw_sub:
    LDA #$50
    STA M_PAL
    LDA #<s_sub
    STA PTR
    LDA #>s_sub
    STA PTR+1
    JMP putstr

draw_items:
    LDX #0
di_l:
    LDA #$20
    CPX M_CUR
    BNE di_p
    LDA #$40
di_p:
    STA M_PAL
    LDA itm_lo,X
    STA PTR
    LDA itm_hi,X
    STA PTR+1
    PHX
    JSR putstr
    PLX
    INX
    CPX #4
    BNE di_l
    RTS

; ---------------------------------------------------------------- options
options:
    STZ M_OCUR
    JSR clear_rows
    JSR draw_sub
    LDA #$20
    STA M_PAL
    LDA #<s_head
    STA PTR
    LDA #>s_head
    STA PTR+1
    JSR putstr
    LDA #<s_prompt
    STA PTR
    LDA #>s_prompt
    STA PTR+1
    JSR putstr
    JSR draw_opts
op_l:
    JSR WAITV
    JSR input
    LDA M_NEW
    AND #$02                ; II: back
    BNE op_x
    LDA NEWP
    AND #$10                ; up
    BEQ op_dn
    DEC M_OCUR
    BPL op_r
    LDA #4
    STA M_OCUR
    BRA op_r
op_dn:
    LDA NEWP
    AND #$40                ; down
    BEQ op_lr
    INC M_OCUR
    LDA M_OCUR
    CMP #5
    BCC op_r
    STZ M_OCUR
    BRA op_r
op_lr:
    LDA #$FF
    STA M_DIR
    LDA NEWP
    AND #$80                ; left
    BNE op_ch
    LDA #$01
    STA M_DIR
    LDA NEWP
    AND #$20                ; right
    BEQ op_l
op_ch:
    LDX M_OCUR
    JSR ptr_var
    LDA (PTR)
    CLC
    ADC M_DIR
    BPL op_c1
    LDA cnt,X
    DEC A
op_c1:
    CMP cnt,X
    BCC op_c2
    LDA #0
op_c2:
    STA (PTR)
op_r:
    JSR draw_opts
    BRA op_l
op_x:
    RTS

ptr_var:
    LDA adr_lo,X
    STA PTR
    LDA adr_hi,X
    STA PTR+1
    RTS

draw_opts:
    LDX #0
do_l:
    PHX
    LDA #$20
    STZ M_SEL
    CPX M_OCUR
    BNE do_p
    LDA #$40
    INC M_SEL
do_p:
    STA M_PAL
    LDA lab_lo,X
    STA PTR
    LDA lab_hi,X
    STA PTR+1
    JSR putstr              ; label, padded to column 16
    PLX
    PHX
    JSR ptr_var
    LDA (PTR)
    ASL A
    TAY
    LDA vt_lo,X
    STA PTR
    LDA vt_hi,X
    STA PTR+1
    JSR val_at
    PLX
    INX
    CPX #5
    BNE do_l
    RTS

; PTR -> table of string pointers, Y = 2 * index: write "< VALUE >" (or without arrows) and pad to 14 cells
val_at:
    LDA (PTR),Y
    PHA
    INY
    LDA (PTR),Y
    STA PTR+1
    PLA
    STA PTR
    STZ M_CNT
    LDA #$20
    LDY M_SEL
    BEQ va_a
    LDA #$28                ; left arrow
va_a:
    JSR putc
    LDA #$20
    JSR putc
    JSR putchars
    LDA #$20
    JSR putc
    LDA #$20
    LDY M_SEL
    BEQ va_b
    LDA #RARROW
va_b:
    JSR putc
va_pad:
    LDA M_CNT
    CMP #14
    BCS va_d
    LDA #$20
    JSR putc
    BRA va_pad
va_d:
    RTS

; ---------------------------------------------------------------- music player
; rows TRACK / MODE / PLAY / STOP; I or Run on TRACK or PLAY plays the track, on STOP stops, on MODE switches
; ONE / ALL. ONE: songs loop, jingles play once. ALL: each track for its measured length (intro + 2 loops,
; jingles + 1.5 s), then the next. Line 26 shows what is playing. II stops the music and goes back.
music:
    STZ M_MCUR
    LDA #$FF
    STA M_PLAY
    JSR clear_rows
    JSR draw_sub
    LDA #$20
    STA M_PAL
    LDA #<s_mhead
    STA PTR
    LDA #>s_mhead
    STA PTR+1
    JSR putstr
    LDA #<s_prompt
    STA PTR
    LDA #>s_prompt
    STA PTR+1
    JSR putstr
    JSR draw_mus
    JSR draw_playing
mu_l:
    JSR WAITV
    JSR mu_tick
    JSR input
    LDA M_NEW
    AND #$02                ; II: stop and go back
    BEQ mu_n2
    JMP mu_stop_x
mu_r:
    JSR draw_mus
    JMP mu_l
mu_n2:
    LDA NEWP
    AND #$10                ; up
    BEQ mu_dn
    DEC M_MCUR
    BPL mu_r
    LDA #3
    STA M_MCUR
    JMP mu_r
mu_dn:
    LDA NEWP
    AND #$40                ; down
    BEQ mu_lr
    INC M_MCUR
    LDA M_MCUR
    CMP #4
    BCC mu_r
    STZ M_MCUR
    JMP mu_r
mu_lr:
    LDA NEWP
    AND #$A0                ; left / right
    BEQ mu_btn
    LDX M_MCUR
    BEQ mu_trk
    CPX #1
    BNE mu_btn
    LDA M_MODE
    EOR #1
    STA M_MODE
    JMP mu_r
mu_trk:
    AND #$80
    BEQ mu_tr
    DEC M_TRK
    BPL mu_r
    LDA #NTRK-1
    STA M_TRK
    JMP mu_r
mu_tr:
    INC M_TRK
    LDA M_TRK
    CMP #NTRK
    BCC mu_r
    STZ M_TRK
    JMP mu_r
mu_btn:
    LDA M_NEW
    AND #$09                ; I or Run
    BNE mu_b2
    JMP mu_l
mu_b2:
    LDA M_MCUR
    CMP #1
    BEQ mu_mode
    CMP #3
    BEQ mu_stop
    LDX M_TRK
    JSR play_trk
    JMP mu_l
mu_mode:
    LDA M_MODE
    EOR #1
    STA M_MODE
    JMP mu_r
mu_stop:
    JSR stop_mus
    JMP mu_l
mu_stop_x:
    JSR stop_mus
    RTS

; X = track index
play_trk:
    STX M_PLAY
    LDA trk_lo,X
    STA M_CL
    LDA trk_hi,X
    STA M_CH
    LDA trk_id,X
    JSR PLAYSND
    JMP draw_playing

stop_mus:
    LDA #$FF
    STA M_PLAY
    CLA
    JSR PLAYSND
    JMP draw_playing

; once per frame: count the playing track down
mu_tick:
    LDX M_PLAY
    BMI mt_d
    LDA M_CL
    BNE mt_1
    DEC M_CH
mt_1:
    DEC M_CL
    LDA M_CL
    ORA M_CH
    BNE mt_d
    LDA M_MODE
    BEQ mt_one
    INX                     ; ALL: next track
    CPX #NTRK
    BCC mt_p
    LDX #0
mt_p:
    JMP play_trk
mt_one:
    LDA trk_loop,X
    BEQ stop_mus            ; jingle finished
    LDA trk_lo,X            ; looping song: keep going
    STA M_CL
    LDA trk_hi,X
    STA M_CH
mt_d:
    RTS

draw_mus:
    LDX #0
dm_l:
    PHX
    LDA #$20
    STZ M_SEL
    CPX M_MCUR
    BNE dm_p
    LDA #$40
    INC M_SEL
dm_p:
    STA M_PAL
    LDA mlab_lo,X
    STA PTR
    LDA mlab_hi,X
    STA PTR+1
    JSR putstr
    PLX
    PHX
    CPX #2
    BCS dm_n
    LDA mvt_lo,X
    STA PTR
    LDA mvt_hi,X
    STA PTR+1
    LDA M_TRK
    CPX #0
    BEQ dm_v
    LDA M_MODE
dm_v:
    ASL A
    TAY
    JSR val_at
dm_n:
    PLX
    INX
    CPX #4
    BNE dm_l
    RTS

draw_playing:
    LDA #$50
    STA M_PAL
    LDX M_PLAY
    BMI dp_none
    LDA play_lo,X
    STA PTR
    LDA play_hi,X
    STA PTR+1
    JMP putstr
dp_none:
    LDA #<s_noplay
    STA PTR
    LDA #>s_noplay
    STA PTR+1
    JMP putstr

; ---------------------------------------------------------------- training
; out: carry set = start a training game ($4D = start area, training flags set), clear = back to the title
training:
    LDA #$20
    STA M_PAL
    JSR clear_rows
    JSR draw_sub
    LDA #$20
    STA M_PAL
    LDA #<s_thead
    STA PTR
    LDA #>s_thead
    STA PTR+1
    JSR putstr
    LDA #<s_tprompt
    STA PTR
    LDA #>s_tprompt
    STA PTR+1
    JSR putstr
    JSR draw_tr
tr_l:
    JSR WAITV
    JSR input
    LDA M_NEW
    AND #$02                ; II: back
    BEQ tr_n2
    CLC
    RTS
tr_n2:
    LDA M_NEW
    AND #$09                ; I or Run: start
    BEQ tr_n3
    LDX TRSTG
    LDA tp_base,X
    CLC
    ADC TRPT
    TAX
    LDA tp_area,X
    STA $4D
    STA TRAREA
    LDA #1
    STA INTRAIN
    STA TRSPAWN
    INC $50                 ; training does not use up a credit
    SEC
    RTS
tr_n3:
    LDA NEWP
    AND #$10                ; up
    BEQ tr_dn
    DEC TRCUR
    BPL tr_r
    LDA #4
    STA TRCUR
    BRA tr_r
tr_dn:
    LDA NEWP
    AND #$40                ; down
    BEQ tr_lr
    INC TRCUR
    LDA TRCUR
    CMP #5
    BCC tr_r
    STZ TRCUR
    BRA tr_r
tr_lr:
    LDA #$FF
    STA M_DIR
    LDA NEWP
    AND #$80                ; left
    BNE tr_ch
    LDA #$01
    STA M_DIR
    LDA NEWP
    AND #$20                ; right
    BEQ tr_l
tr_ch:
    LDX TRCUR
    JSR tr_item
    LDA (PTR)
    CLC
    ADC M_DIR
    BPL tr_c1
    LDA TRCNTV
    DEC A
tr_c1:
    CMP TRCNTV
    BCC tr_c2
    LDA #0
tr_c2:
    STA (PTR)
    LDA TRCUR
    BNE tr_r
    STZ TRPT                ; new stage: first point
tr_r:
    JSR draw_tr
    JMP tr_l

; X = row: PTR = its variable, TRCNTV = number of values, TRVLO/HI = its value-string table
tr_item:
    LDA tri_alo,X
    STA PTR
    LDA tri_ahi,X
    STA PTR+1
    LDA tri_cnt,X
    STA TRCNTV
    LDA tri_vlo,X
    STA TRVLO
    LDA tri_vhi,X
    STA TRVHI
    CPX #1
    BNE ti_d
    LDY TRSTG               ; POINT: depends on the stage
    LDA tp_n,Y
    STA TRCNTV
    LDA tp_vlo,Y
    STA TRVLO
    LDA tp_vhi,Y
    STA TRVHI
ti_d:
    RTS

draw_tr:
    LDX #0
dr_l:
    PHX
    LDA #$20
    STZ M_SEL
    CPX TRCUR
    BNE dr_p
    LDA #$40
    INC M_SEL
dr_p:
    STA M_PAL
    LDA tl_lo,X
    STA PTR
    LDA tl_hi,X
    STA PTR+1
    JSR putstr
    PLX
    PHX
    JSR tr_item
    LDA (PTR)
    ASL A
    TAY
    LDA TRVLO
    STA PTR
    LDA TRVHI
    STA PTR+1
    JSR val_at
    PLX
    INX
    CPX #5
    BNE dr_l
    RTS
'''

PAUSE_ASM = r'''
; ---------------------------------------------------------------- pause menu
; from the game's pause (0:E6E6 stub, banks MB4.. mapped): Run pressed while the ship is flying
pause:
    LDA RULESV
    BEQ pz_m
    JSR $E32C               ; ORIGINAL: the game's own pause loop
    TII tramp_s,TRAMP,tramp_e-tramp_s
zpo_l:
    JSR WAITV
    JSR TRAMP               ; palette cycling ($E5DA leaves banks $0A-$0E mapped: the trampoline maps ours back)
    LDA NEWP
    AND #$08
    BEQ zpo_l
    JMP $E33B
tramp_s:
    JSR $E5DA
    LDA #MB4
    JSR $E2CB
    RTS
tramp_e:

pz_m:
    JSR $E32C               ; sound pause
    LDA #1
    STA PZACT
    LDA PTR
    STA PZ26
    LDA PTR+1
    STA PZ27
    LDA PHYS
    AND #$0B
    STA PZPRV
    STZ PZCUR
    STZ PZHID
    JSR pz_satsave
    JSR pz_pick
    JSR pz_dim
    JSR pz_text
    JSR pz_draw
pz_l:
    JSR WAITV
    LDA TRCNT               ; training hold (counted in vblank)
    BEQ pz_nt
    CMP #HOLD
    BCC pz_cd
    JMP pz_trgo
pz_cd:
    LDA PZHID
    BNE pz_cd2
    JSR pz_hide
    JSR pz_digits
    LDA #1
    STA PZHID
pz_cd2:
    LDX #0
    LDA TRCNT
    CMP #HOLD//2
    BCC pz_cd3
    INX
pz_cd3:
    JSR pz_digit
    BRA pz_l
pz_nt:
    LDA PZHID
    BEQ pz_in
    STZ PZHID
    JSR pz_text
    JSR pz_draw
pz_in:
    LDA PZPRV
    EOR #$FF
    STA PZNEW
    LDA PHYS
    AND #$0B
    STA PZPRV
    AND PZNEW
    STA PZNEW
    AND #$02                ; II: resume
    BEQ pz_n2
    JMP pz_resume
pz_n2:
    LDA PZNEW
    AND #$09                ; I or Run
    BEQ pz_ud
    LDA PZCUR
    BNE pz_n3
    JMP pz_resume
pz_n3:
    CMP #1
    BNE pz_n4
    JMP pz_restart
pz_n4:
    JMP pz_title
pz_ud:
    LDA NEWP
    AND #$10
    BEQ pz_dn
    DEC PZCUR
    BPL pz_r
    LDA #2
    STA PZCUR
    BRA pz_r
pz_dn:
    LDA NEWP
    AND #$40
    BEQ pz_l2
    INC PZCUR
    LDA PZCUR
    CMP #3
    BCC pz_r
    STZ PZCUR
pz_r:
    JSR pz_draw
pz_l2:
    JMP pz_l

pz_resume:
    JSR pz_hide
    JSR pz_digits
    LDA #80
    STA PZT
zpr_l:
    JSR WAITV
    LDX #0
    LDA PZT
    CMP #41
    BCS zpr_d
    INX
zpr_d:
    JSR pz_digit
    DEC PZT
    BNE zpr_l
    JSR pz_restore
    LDA PHYS
    AND #$02
    BEQ zpr_x
    LDA #1
    STA BLOCKB              ; II still held: no bomb until it is released
zpr_x:
    JMP $E33B               ; sound back on

pz_restart:                 ; from zero at the start of the current stage
    LDX $52
    LDA tp_base,X
    TAX
    LDA tp_area,X
    PHA
    JSR pz_restore
    STZ TRSPAWN
    PLA
    STA $4D
    BRA pz_go
pz_trgo:                    ; training hold reached: back to the training point
    JSR pz_restore
    STZ TRCNT
    LDA #1
    STA TRSPAWN
    STA BLOCKB
    LDA TRAREA
    STA $4D
pz_go:
    LDX #$FF
    TXS
    LDA #>($E390-1)
    PHA
    LDA #<($E390-1)
    PHA
    LDA #1
    STA $04
    JMP $E2DC               ; sound reset, banks 1-5 back, then the game start
pz_title:
    JSR pz_restore
    LDX #$FF
    TXS
    JMP $E371               ; the attract demo's way back to the title

; ---- everything back
pz_restore:
    JSR pz_undim
    JSR pz_satrest
    JSR pz_blkrest
    LDA PZ26
    STA PTR
    LDA PZ27
    STA PTR+1
    STZ PZACT
    RTS

; ---- VDC helpers (A = low, X = high)
pz_mawr:
    LDY #0
    STY REG
    STY VDC_AR
    STA VDC_L
    STX VDC_H
    LDY #2
    STY REG
    STY VDC_AR
    RTS
pz_marr:
    LDY #1
    STY REG
    STY VDC_AR
    STA VDC_L
    STX VDC_H
    LDY #2
    STY REG
    STY VDC_AR
    RTS
pz_satb:                    ; SAT DMA again (the renderer is stopped while paused)
    LDA #$13
    STA REG
    STA VDC_AR
    STZ VDC_L
    LDA #$08
    STA VDC_H
    LDA #2
    STA REG
    STA VDC_AR
    RTS

; ---- palettes: halve every colour, keep the dropped low bits (3 per entry) to put them back exactly
pz_dim:
    LDX PZPW
    LDY #0
    JSR zpal_save
    LDX PZPO
    LDY #32
    JSR zpal_save
    STZ PZL
    STZ PZH
zdm_l:
    LDA PZL
    STA VCE_AL
    LDA PZH
    STA VCE_AH
    LDA VCE_DL
    STA PZB
    LDA VCE_DH
    AND #1
    STA PZB+1
    LDA PZB
    AND #1
    STA PZK
    LDA PZB
    LSR A
    LSR A
    AND #2
    ORA PZK
    STA PZK
    LDA PZB
    LSR A
    LSR A
    LSR A
    LSR A
    AND #4
    ORA PZK
    STA PZK
    LDA PZH
    LSR A
    LDA PZL
    ROR A
    TAY
    LDA PZL
    AND #1
    BEQ zdm_ev
    LDA PZK
    ASL A
    ASL A
    ASL A
    ASL A
    ORA PZBITS,Y
    STA PZBITS,Y
    BRA zdm_w
zdm_ev:
    LDA PZK
    STA PZBITS,Y
zdm_w:
    LSR PZB+1
    ROR PZB
    LDA PZL
    STA VCE_AL
    LDA PZH
    STA VCE_AH
    LDA PZB
    AND #$DB
    STA VCE_DL
    STZ VCE_DH
    INC PZL
    BEQ zdm_l_h
    JMP zdm_l
zdm_l_h:
    INC PZH
    LDA PZH
    CMP #2
    BEQ zdm_l_x
    JMP zdm_l
zdm_l_x:
    LDX PZPW
    LDY #0
    JSR zpal_ours
    LDX PZPO
    LDY #32
    JMP zpal_ours

zpal_addr:                  ; X = sprite palette -> VCE address 256 + X * 16
    TXA
    ASL A
    ASL A
    ASL A
    ASL A
    STA VCE_AL
    LDA #1
    STA VCE_AH
    RTS
zpal_save:                  ; X = palette, Y = offset in PZPAL
    JSR zpal_addr
    LDX #16
zqs_l:
    LDA VCE_DL
    STA PZPAL,Y
    INY
    LDA VCE_DH
    AND #1
    STA PZPAL,Y
    INY
    DEX
    BNE zqs_l
    RTS
zpal_ours:                  ; X = palette, Y = 0 white / 32 orange (offset in pzpals)
    JSR zpal_addr
    LDX #16
zpu_l:
    LDA pzpals,Y
    STA VCE_DL
    INY
    LDA pzpals,Y
    STA VCE_DH
    INY
    DEX
    BNE zpu_l
    RTS
zpal_back:                  ; X = palette, Y = offset in PZPAL
    JSR zpal_addr
    LDX #16
zqb_l:
    LDA PZPAL,Y
    STA VCE_DL
    INY
    LDA PZPAL,Y
    STA VCE_DH
    INY
    DEX
    BNE zqb_l
    RTS

pz_undim:
    STZ PZL
    STZ PZH
zud_l:
    LDA PZL
    STA VCE_AL
    LDA PZH
    STA VCE_AH
    LDA VCE_DL
    STA PZB
    LDA VCE_DH
    AND #1
    STA PZB+1
    LDA PZH
    LSR A
    LDA PZL
    ROR A
    TAY
    LDA PZBITS,Y
    LDX PZL
    PHA
    TXA
    AND #1
    BEQ zud_ev
    PLA
    LSR A
    LSR A
    LSR A
    LSR A
    BRA zud_k
zud_ev:
    PLA
zud_k:
    AND #7
    STA PZK
    ASL PZB
    ROL PZB+1
    LDA PZK
    AND #1
    ORA PZB
    STA PZB
    LDA PZK
    AND #2
    ASL A
    ASL A
    ORA PZB
    STA PZB
    LDA PZK
    AND #4
    ASL A
    ASL A
    ASL A
    ASL A
    ORA PZB
    STA PZB
    LDA PZL
    STA VCE_AL
    LDA PZH
    STA VCE_AH
    LDA PZB
    STA VCE_DL
    LDA PZB+1
    STA VCE_DH
    INC PZL
    BEQ zud_l_h
    JMP zud_l
zud_l_h:
    INC PZH
    LDA PZH
    CMP #2
    BEQ zud_l_x
    JMP zud_l
zud_l_x:
    LDX PZPW
    LDY #0
    JSR zpal_back
    LDX PZPO
    LDY #32
    JMP zpal_back

; ---- sprite table entries 6.. (NSPR of them) saved / restored
pz_satsave:                 ; entries 6.. (text goes there) and the last NSPR entries (the game's 6.. move there)
    LDA #$18
    LDX #$08
    JSR pz_marr
    LDX #0
zss_l:
    LDA VDC_L
    STA PZSAT,X
    INX
    LDA VDC_H
    STA PZSAT,X
    INX
    CPX #NSPR*8
    BNE zss_l
    LDA #<($0800+(64-NSPR)*4)
    LDX #>($0800+(64-NSPR)*4)
    JSR pz_marr
    LDX #0
zs2_l:
    LDA VDC_L
    STA PZSAT2,X
    INX
    LDA VDC_H
    STA PZSAT2,X
    INX
    CPX #NSPR*8
    BNE zs2_l
    LDA #<($0800+(64-NSPR)*4)
    LDX #>($0800+(64-NSPR)*4)
    JSR pz_mawr
    LDX #0
zs3_l:
    LDA PZSAT,X
    STA VDC_L
    INX
    LDA PZSAT,X
    STA VDC_H
    INX
    CPX #NSPR*8
    BNE zs3_l
    RTS
pz_satrest:
    LDA #$18
    LDX #$08
    JSR pz_mawr
    LDX #0
zsr_l:
    LDA PZSAT,X
    STA VDC_L
    INX
    LDA PZSAT,X
    STA VDC_H
    INX
    CPX #NSPR*8
    BNE zsr_l
    LDA #<($0800+(64-NSPR)*4)
    LDX #>($0800+(64-NSPR)*4)
    JSR pz_mawr
    LDX #0
zr2_l:
    LDA PZSAT2,X
    STA VDC_L
    INX
    LDA PZSAT2,X
    STA VDC_H
    INX
    CPX #NSPR*8
    BNE zr2_l
    JMP pz_satb

; ---- pick 8 pattern blocks (64 words) that nothing on screen uses: mark every block the BAT and the SAT use
pz_mark:                    ; block PZL (low) / PZH (bit 8)
    LDA PZL
    LSR A
    LSR A
    LSR A
    LDY PZH
    BEQ zmk_1
    ORA #$20
zmk_1:
    TAY
    LDA PZL
    AND #7
    TAX
    LDA bitm,X
    ORA PZMAP,Y
    STA PZMAP,Y
    RTS
pz_pick:
    LDX #63
zpk_z:
    STZ PZMAP,X
    DEX
    BPL zpk_z
    LDA #0
    TAX
    JSR pz_marr             ; BAT: 64 x 32 words
    LDA #8
    STA PZN
    LDX #0
zpb_l:
    LDA VDC_L
    STA PZL
    LDA VDC_H
    AND #7
    ASL A
    ASL A
    ASL A
    STA PZH
    LDA PZL
    LSR A
    LSR A
    LSR A
    LSR A
    LSR A
    ORA PZH
    TAY
    LDA PZL
    LSR A
    LSR A
    AND #7
    PHX
    TAX
    LDA bitm,X
    PLX
    ORA PZMAP,Y
    STA PZMAP,Y
    INX
    BNE zpb_l
    DEC PZN
    BNE zpb_l
    STZ PZUSE
    STZ PZUSE+1
    LDA #0
    LDX #$08
    JSR pz_marr             ; SAT: 64 entries
    LDA #64
    STA PZN
zps_l:
    LDA VDC_L
    LDA VDC_H
    LDA VDC_L
    LDA VDC_H
    LDA VDC_L               ; pattern: block = word >> 1
    STA PZL
    LDA VDC_H
    AND #3
    LSR A
    ROR PZL
    STA PZH
    LDA VDC_L               ; attr low: palette in bits 0-3
    AND #$0F
    TAX
    CPX #8
    BCS zpu_h
    LDA bitm,X
    ORA PZUSE
    STA PZUSE
    BRA zpu_d
zpu_h:
    LDA bitm-8,X
    ORA PZUSE+1
    STA PZUSE+1
zpu_d:
    LDA VDC_H               ; attr high: bit 0 = 32 wide, bits 4-5 = height
    STA PZB
    AND #1                  ; 32 wide: 2 blocks per row
    INC A
    STA PZK
    LDA PZB
    AND #$30
    BEQ zps_c
    ASL PZK
    CMP #$10
    BEQ zps_c
    ASL PZK
zps_c:
    JSR pz_mark
    INC PZL
    BNE zps_c2
    INC PZH
zps_c2:
    DEC PZK
    BNE zps_c
    DEC PZN
    BNE zps_l
    LDA #14                 ; text palettes: two sprite palettes nothing on screen uses (15 down)
    STA PZPW
    LDA #15
    STA PZPO
    LDA #$FF
    STA PZK
    LDX #15
zch_l:
    CPX #8
    BCS zch_h
    LDA bitm,X
    AND PZUSE
    BRA zch_t
zch_h:
    LDA bitm-8,X
    AND PZUSE+1
zch_t:
    BNE zch_n
    LDA PZK
    BPL zch_2
    STX PZK
    BRA zch_n
zch_2:
    STX PZPW
    LDA PZK
    STA PZPO
    BRA zch_d
zch_n:
    DEX
    BPL zch_l
zch_d:
    ; pick: blocks 38 ($0980) up
    STZ PZN
    LDA #38
    STA PZL
    STZ PZH
zpp_l:
    LDA PZL
    LSR A
    LSR A
    LSR A
    LDY PZH
    BEQ zpp_1
    ORA #$20
zpp_1:
    TAY
    LDA PZL
    AND #7
    TAX
    LDA bitm,X
    AND PZMAP,Y
    BNE zpp_n
    LDX PZN
    LDA PZL
    STA PZBLK,X
    LDA PZH
    STA PZBLKH,X
    INX
    STX PZN
    CPX #8
    BEQ zpp_s
zpp_n:
    INC PZL
    BNE zpp_l
    INC PZH
    LDA PZH
    CMP #2
    BNE zpp_l
zpp_s:
    LDX #0                  ; save them
zsv_l:
    PHX
    JSR pz_baddr
    JSR pz_marr
    PLX
    PHX
    JSR pz_sptr
    LDY #0
zsv_r:
    LDA VDC_L
    STA (PTR),Y
    INY
    LDA VDC_H
    STA (PTR),Y
    INY
    BPL zsv_r
    PLX
    INX
    CPX #8
    BNE zsv_l
    RTS
pz_blkrest:
    LDX #0
zbl_l:
    PHX
    JSR pz_baddr
    JSR pz_mawr
    PLX
    PHX
    JSR pz_sptr
    LDY #0
zbl_r:
    LDA (PTR),Y
    STA VDC_L
    INY
    LDA (PTR),Y
    STA VDC_H
    INY
    BPL zbl_r
    PLX
    INX
    CPX #8
    BNE zbl_l
    RTS
pz_baddr:                   ; X = slot -> A/X = VRAM address of its block (block * 64)
    LDA PZBLK,X
    STA PZB
    LDA PZBLKH,X
    STA PZB+1
    LDA PZB
    LSR PZB+1
    ROR A
    LSR PZB+1
    ROR A
    PHA
    LDA PZB
    AND #3
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    PLX
    RTS
pz_sptr:                    ; X = slot -> PTR = PZSV + slot * 128
    TXA
    AND #1
    BEQ zsp_e
    LDA #$80
zsp_e:
    STA PTR
    TXA
    LSR A
    CLC
    ADC #>PZSV
    STA PTR+1
    RTS

; ---- letter patterns: 8 into the picked blocks, 2 into $0900 / $0940 (never shown by the game)
pz_text:
    LDX #0
ztx_l:
    PHX
    JSR pz_baddr
    JSR pz_mawr
    PLX
    PHX
    TXA                     ; PTR = pzpat + slot * 128
    LSR A
    STA PZB
    LDA #0
    ROR A
    CLC
    ADC #<pzpat
    STA PTR
    LDA PZB
    ADC #>pzpat
    STA PTR+1
    LDY #0
ztx_r:
    LDA (PTR),Y
    STA VDC_L
    INY
    LDA (PTR),Y
    STA VDC_H
    INY
    BPL ztx_r
    PLX
    INX
    CPX #8
    BNE ztx_l
    LDA #$00
    LDX #$09
    JSR pz_mawr
    TIA pzpat+8*128,VDC_L,256
    RTS
pz_digits:
    LDA #$00
    LDX #$09
    JSR pz_mawr
    TIA pzcd,VDC_L,256
    RTS

; ---- sprites: letters (entries 6..), or one countdown digit (X = 0 "2", 1 "1")
pz_draw:
    LDA #$18
    LDX #$08
    JSR pz_mawr
    LDX #0
zdw_l:
    LDA pz_sy,X
    STA VDC_L
    STZ VDC_H
    LDA pz_sx,X
    STA VDC_L
    STZ VDC_H
    LDY pz_sp,X             ; pattern index -> address >> 5
    CPY #8
    BCC zdw_b
    TYA
    SEC
    SBC #8
    ASL A
    CLC
    ADC #$48                ; $0900 >> 5
    STA VDC_L
    STZ VDC_H
    BRA zdw_a
zdw_b:
    LDA PZBLK,Y
    ASL A
    STA VDC_L
    LDA PZBLKH,Y
    ROL A
    STA VDC_H
zdw_a:
    LDA PZPW
    LDY pz_si,X
    CPY PZCUR
    BNE zdw_p
    LDA PZPO
zdw_p:
    ORA #$80
    STA VDC_L
    STZ VDC_H
    INX
    CPX #NSPR
    BNE zdw_l
    JMP pz_satb
pz_hide:
    LDA #$18
    LDX #$08
    JSR pz_mawr
    LDX #NSPR*4
zhd_l:
    STZ VDC_L
    STZ VDC_H
    DEX
    BNE zhd_l
    JMP pz_satb
pz_digit:                   ; entry 5 (marker / vblank countdown) cleared, digit in entry 6
    PHX
    LDA #$14
    LDX #$08
    JSR pz_mawr
    LDX #4
zdg_z:
    STZ VDC_L
    STZ VDC_H
    DEX
    BNE zdg_z
    PLX
    LDA #<(112-8+64)
    STA VDC_L
    STZ VDC_H
    LDA #<(128-8+32)
    STA VDC_L
    STZ VDC_H
    TXA
    ASL A
    CLC
    ADC #$48
    STA VDC_L
    STZ VDC_H
    LDA PZPW
    ORA #$80
    STA VDC_L
    STZ VDC_H
    JMP pz_satb
'''