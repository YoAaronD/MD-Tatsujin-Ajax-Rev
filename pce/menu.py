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
           'PHYS = $%04X' % s['PHYS'], 'WAITV = $E164',
           'M_CUR = $%04X' % (RAM + 0), 'M_OCUR = $%04X' % (RAM + 1), 'M_PREV = $%04X' % (RAM + 2),
           'M_PAL = $%04X' % (RAM + 3), 'M_NEW = $%04X' % (RAM + 4), 'M_CNT = $%04X' % (RAM + 5),
           'M_DIR = $%04X' % (RAM + 6), 'M_ROW = $%04X' % (RAM + 7), 'M_SEL = $%04X' % (RAM + 9),
           'M_MCUR = $%04X' % (RAM + 10), 'M_TRK = $%04X' % (RAM + 11), 'M_MODE = $%04X' % (RAM + 12),
           'M_PLAY = $%04X' % (RAM + 13), 'M_CL = $%04X' % (RAM + 14), 'M_CH = $%04X' % (RAM + 15),
           'NTRK = %d' % len(TRACKS), 'PLAYSND = $E2ED',
           'BUF = $%04X' % (RAM + 0x10), 'GLR = $%04X' % (RAM + 0x190), 'NSUB = %d' % nsub,
           'TILEV = $%04X' % TILE_VRAM, 'TLEN = %d' % len(tdata), 'RARROW = $%02X' % tn['>']]
    src.append(ASM)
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
    BNE loop                ; TRAINING: not built yet
    JSR options
    BRA t_redraw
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
    STZ EXITC
leave:
    JSR clear_rows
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

; rows 14-29 (all 64 columns) -> blank tile $0600
clear_rows:
    LDA #<(14*64)
    LDX #>(14*64)
    JSR mawr
    LDY #4
    LDX #0
    LDA #$06
cr_l:
    STZ VDC_L
    STA VDC_H
    DEX
    BNE cr_l
    DEY
    BNE cr_l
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
'''
