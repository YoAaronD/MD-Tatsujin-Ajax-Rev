"""RANK nn under the score (AJAX REV. rules), drawn in the empty bottom halves of the score's two 32x16 HUD sprites.

rank = 4 x difficulty ($51: LEVEL, +1 per loop up to 3) + stage ($52) + 1 = 1-17: the mix the enemies' bullet speed
and fire rate use most (bank 4: 4L+S+10, 4L+S+14, 2L+2S+12, 4L+2S+14, 2L+2S+16, fire delay - (4L+S)*2).
Runs every frame from the marker routine (sprite renderer; MAWR is at SAT entry 5 on entry and is put back there),
and only writes when the rank changes or a HUD reload has cleared the patterns (checked with one VRAM word).
"""
import menu

SCORE_BLOCKS = [0x0A80, 0x0AC0, 0x0B00, 0x0B40]   # score sprites (SAT 2, 3), 32 px wide = 2 blocks each
TEXT = ' RANK '                                   # 8-px cells from x 8; the last block holds the two digits


def glyph_rows(rom, ch):
    """[plane][row] bytes of one 8-px character in the score's colours: font 1-2 white (15), 3-4 cyan (5),
    5-6 cyan (4)."""
    cmap = {0: 0, 1: 15, 2: 15, 3: 5, 4: 5, 5: 4, 6: 4}
    g = menu.glyph(rom, ord(ch)) if ch != ' ' else [[0] * 8 for _ in range(8)]
    out = [[0] * 8 for _ in range(4)]
    for y in range(8):
        for x in range(8):
            c = cmap.get(g[y][x], 15)
            for pl in range(4):
                if c >> pl & 1: out[pl][y] |= 0x80 >> x
    return out


def build(rom, org, syms):
    from asm6280 import assemble
    cells = [glyph_rows(rom, c) for c in TEXT]
    static = []
    for b in range(3):
        L, R = cells[b * 2], cells[b * 2 + 1]
        for pl in range(4):
            for y in range(8):
                w = L[pl][y] << 8 | R[pl][y]
                static += [w & 0xFF, w >> 8]
    dig = []
    for d in range(10):
        rows = glyph_rows(rom, str(d))
        for pl in range(4): dig += rows[pl]
    pl, y = next((pl, y) for pl in range(4) for y in range(8)
                 if static[(pl * 8 + y) * 2] | static[(pl * 8 + y) * 2 + 1])
    cw = static[(pl * 8 + y) * 2] | static[(pl * 8 + y) * 2 + 1] << 8
    src = ['%s = $%04X' % kv for kv in syms.items()]
    src += ['CHKA = $%04X' % (SCORE_BLOCKS[0] + pl * 16 + 8 + y), 'CHKW = $%04X' % cw, ASM]
    src.append('rk_blo: .db ' + ','.join('$%02X' % (b & 0xFF) for b in SCORE_BLOCKS))
    src.append('rk_bhi: .db ' + ','.join('$%02X' % (b >> 8) for b in SCORE_BLOCKS))
    src.append('rk_static: .db ' + ','.join('$%02X' % b for b in static))
    src.append('rk_dig: .db ' + ','.join('$%02X' % b for b in dig))
    return assemble('\n'.join(src), org)


ASM = r'''
; in: called from the marker routine entry. out: A = TRCNT with flags set (what the replaced LDA did)
rk:
    LDA RULES
    BEQ rk_on
    JMP rk_off
rk_on:
    LDA $51
    ASL A
    ASL A
    CLC
    ADC $52
    INC A
    CMP RKLAST
    BNE rk_draw
    LDA #1                  ; same rank: still drawn? (a HUD reload clears the patterns)
    STA $03
    STA $0000
    LDA #<CHKA
    STA $0002
    LDA #>CHKA
    STA $0003
    LDA #2
    STA $03
    STA $0000
    LDA $0002
    CMP #<CHKW
    BNE rk_d2
    LDA $0003
    CMP #>CHKW
    BNE rk_d2
    JMP rk_x
rk_d2:
    LDA RKLAST
rk_draw:
    STA RKLAST
    LDX #0                  ; the three static blocks
    LDY #0
rs_b:
    PHX
    LDA rk_blo,X
    STA RKT
    LDA rk_bhi,X
    STA RKT+1
    LDX #0
rs_p:
    PHX
    JSR rk_mawr
    LDX #8
rs_w:
    LDA rk_static,Y
    STA $0002
    INY
    LDA rk_static,Y
    STA $0003
    INY
    DEX
    BNE rs_w
    PLX
    INX
    CPX #4
    BNE rs_p
    PLX
    INX
    CPX #3
    BNE rs_b
    LDA RKLAST              ; the digits, last block: tens left, ones right
    LDX #0
rd_t:
    CMP #10
    BCC rd_o
    SBC #10
    INX
    BRA rd_t
rd_o:
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    STA RKO
    TXA
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    STA RKTN
    LDA rk_blo+3
    STA RKT
    LDA rk_bhi+3
    STA RKT+1
    LDX #0
rd_p:
    PHX
    JSR rk_mawr
    LDY #8
rd_w:
    LDX RKO
    LDA rk_dig,X
    STA $0002
    LDX RKTN
    LDA rk_dig,X
    STA $0003
    INC RKO
    INC RKTN
    DEY
    BNE rd_w
    PLX
    INX
    CPX #4
    BNE rd_p
    BRA rk_x
rk_off:
    LDA RKLAST
    CMP #$FF
    BEQ rk_x2
    LDA #$FF                ; ORIGINAL rules: clear the text once
    STA RKLAST
    LDX #0
ro_b:
    PHX
    LDA rk_blo,X
    STA RKT
    LDA rk_bhi,X
    STA RKT+1
    LDX #0
ro_p:
    PHX
    JSR rk_mawr
    LDX #8
ro_w:
    STZ $0002
    STZ $0003
    DEX
    BNE ro_w
    PLX
    INX
    CPX #4
    BNE ro_p
    PLX
    INX
    CPX #4
    BNE ro_b
rk_x:
    LDA #0                  ; MAWR back to SAT entry 5 for the marker and the renderer
    STA $03
    STA $0000
    LDA #$14
    STA $0002
    LDA #$08
    STA $0003
    LDA #2
    STA $03
    STA $0000
rk_x2:
    LDA TRCNT
    RTS

rk_mawr:                    ; X = plane: MAWR = RKT + X * 16 + 8
    TXA
    ASL A
    ASL A
    ASL A
    ASL A
    CLC
    ADC #8
    CLC
    ADC RKT
    PHA
    LDA RKT+1
    ADC #0
    TAX
    LDA #0
    STA $03
    STA $0000
    PLA
    STA $0002
    STX $0003
    LDA #2
    STA $03
    STA $0000
    RTS
'''
