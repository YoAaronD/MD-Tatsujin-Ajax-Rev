#!/usr/bin/env python3
"""HuC6280 disassembler (65C02 + PC Engine extensions).

    python3 dis6280.py rom.pce BANK LOGICAL_START [LOGICAL_END]
        disassemble one 8 KB bank as if mapped at LOGICAL_START (e.g. 3 $C000)
    python3 dis6280.py rom.pce --cov coverage.txt > full.dis
        disassemble every byte the simulator executed, at the logical address it ran at
        (coverage.txt comes from pcesim: lines "PHYS LOGICAL"), with data gaps shown as .db

As a module: decode(read, pc) -> (length, text), where read(addr) returns a byte.
"""
import sys

# addressing modes: name -> (operand bytes, format)
M = {
    'imp': (0, ''), 'acc': (0, 'A'), 'imm': (1, '#${0:02X}'), 'zp': (1, '${0:02X}'),
    'zpx': (1, '${0:02X},X'), 'zpy': (1, '${0:02X},Y'), 'izx': (1, '(${0:02X},X)'),
    'izy': (1, '(${0:02X}),Y'), 'izp': (1, '(${0:02X})'), 'abs': (2, '${0:04X}'),
    'abx': (2, '${0:04X},X'), 'aby': (2, '${0:04X},Y'), 'ind': (2, '(${0:04X})'),
    'iax': (2, '(${0:04X},X)'), 'rel': (1, None), 'zrel': (2, None),
    'imzp': (2, None), 'imab': (3, None), 'imzx': (2, None), 'imax': (3, None), 'blk': (6, None),
}

T = {}
def op(code, name, mode): T[code] = (name, mode)

ALU = ['ORA', 'AND', 'EOR', 'ADC', 'STA', 'LDA', 'CMP', 'SBC']
for i, n in enumerate(ALU):
    b = i << 5
    op(b | 0x01, n, 'izx'); op(b | 0x05, n, 'zp'); op(b | 0x0D, n, 'abs')
    op(b | 0x11, n, 'izy'); op(b | 0x12, n, 'izp'); op(b | 0x15, n, 'zpx')
    op(b | 0x19, n, 'aby'); op(b | 0x1D, n, 'abx')
    if n != 'STA': op(b | 0x09, n, 'imm')
for i, n in enumerate(['ASL', 'ROL', 'LSR', 'ROR']):
    b = i << 5
    op(b | 0x06, n, 'zp'); op(b | 0x0A, n, 'acc'); op(b | 0x0E, n, 'abs')
    op(b | 0x16, n, 'zpx'); op(b | 0x1E, n, 'abx')
for i in range(8):
    op(0x07 | i << 4, 'RMB%d' % i, 'zp'); op(0x87 | i << 4, 'SMB%d' % i, 'zp')
    op(0x0F | i << 4, 'BBR%d' % i, 'zrel'); op(0x8F | i << 4, 'BBS%d' % i, 'zrel')
for c, n in [(0x10, 'BPL'), (0x30, 'BMI'), (0x50, 'BVC'), (0x70, 'BVS'), (0x90, 'BCC'), (0xB0, 'BCS'),
             (0xD0, 'BNE'), (0xF0, 'BEQ'), (0x80, 'BRA'), (0x44, 'BSR')]:
    op(c, n, 'rel')
for c, n in [(0x00, 'BRK'), (0x02, 'SXY'), (0x08, 'PHP'), (0x18, 'CLC'), (0x1A, 'INC'), (0x22, 'SAX'),
             (0x28, 'PLP'), (0x38, 'SEC'), (0x3A, 'DEC'), (0x40, 'RTI'), (0x42, 'SAY'), (0x48, 'PHA'),
             (0x54, 'CSL'), (0x58, 'CLI'), (0x5A, 'PHY'), (0x60, 'RTS'), (0x62, 'CLA'), (0x68, 'PLA'),
             (0x78, 'SEI'), (0x7A, 'PLY'), (0x82, 'CLX'), (0x88, 'DEY'), (0x8A, 'TXA'), (0x98, 'TYA'),
             (0x9A, 'TXS'), (0xA8, 'TAY'), (0xAA, 'TAX'), (0xB8, 'CLV'), (0xBA, 'TSX'), (0xC2, 'CLY'),
             (0xC8, 'INY'), (0xCA, 'DEX'), (0xD4, 'CSH'), (0xD8, 'CLD'), (0xDA, 'PHX'), (0xE8, 'INX'),
             (0xEA, 'NOP'), (0xF4, 'SET'), (0xF8, 'SED'), (0xFA, 'PLX')]:
    op(c, n, 'imp')
T[0x1A] = ('INC', 'acc'); T[0x3A] = ('DEC', 'acc')
for c, n, m in [(0x03, 'ST0', 'imm'), (0x13, 'ST1', 'imm'), (0x23, 'ST2', 'imm'), (0x43, 'TMA', 'imm'),
                (0x53, 'TAM', 'imm'), (0x04, 'TSB', 'zp'), (0x0C, 'TSB', 'abs'), (0x14, 'TRB', 'zp'),
                (0x1C, 'TRB', 'abs'), (0x20, 'JSR', 'abs'), (0x24, 'BIT', 'zp'), (0x2C, 'BIT', 'abs'),
                (0x34, 'BIT', 'zpx'), (0x3C, 'BIT', 'abx'), (0x89, 'BIT', 'imm'), (0x4C, 'JMP', 'abs'),
                (0x6C, 'JMP', 'ind'), (0x7C, 'JMP', 'iax'), (0x64, 'STZ', 'zp'), (0x74, 'STZ', 'zpx'),
                (0x9C, 'STZ', 'abs'), (0x9E, 'STZ', 'abx'), (0x84, 'STY', 'zp'), (0x94, 'STY', 'zpx'),
                (0x8C, 'STY', 'abs'), (0x86, 'STX', 'zp'), (0x96, 'STX', 'zpy'), (0x8E, 'STX', 'abs'),
                (0xA0, 'LDY', 'imm'), (0xA4, 'LDY', 'zp'), (0xB4, 'LDY', 'zpx'), (0xAC, 'LDY', 'abs'),
                (0xBC, 'LDY', 'abx'), (0xA2, 'LDX', 'imm'), (0xA6, 'LDX', 'zp'), (0xB6, 'LDX', 'zpy'),
                (0xAE, 'LDX', 'abs'), (0xBE, 'LDX', 'aby'), (0xC0, 'CPY', 'imm'), (0xC4, 'CPY', 'zp'),
                (0xCC, 'CPY', 'abs'), (0xE0, 'CPX', 'imm'), (0xE4, 'CPX', 'zp'), (0xEC, 'CPX', 'abs'),
                (0xC6, 'DEC', 'zp'), (0xD6, 'DEC', 'zpx'), (0xCE, 'DEC', 'abs'), (0xDE, 'DEC', 'abx'),
                (0xE6, 'INC', 'zp'), (0xF6, 'INC', 'zpx'), (0xEE, 'INC', 'abs'), (0xFE, 'INC', 'abx'),
                (0x83, 'TST', 'imzp'), (0x93, 'TST', 'imab'), (0xA3, 'TST', 'imzx'), (0xB3, 'TST', 'imax'),
                (0x73, 'TII', 'blk'), (0xC3, 'TDD', 'blk'), (0xD3, 'TIN', 'blk'), (0xE3, 'TIA', 'blk'),
                (0xF3, 'TAI', 'blk')]:
    op(c, n, m)

# well-known PC Engine I/O addresses when MPR0 = $FF
IO = {0x0000: 'VDC_AR', 0x0002: 'VDC_L', 0x0003: 'VDC_H', 0x0400: 'VCE_CR', 0x0402: 'VCE_AL',
      0x0403: 'VCE_AH', 0x0404: 'VCE_DL', 0x0405: 'VCE_DH', 0x0800: 'PSG_CH', 0x0801: 'PSG_MAIN',
      0x0802: 'PSG_FL', 0x0803: 'PSG_FH', 0x0804: 'PSG_CTRL', 0x0805: 'PSG_BAL', 0x0806: 'PSG_WAVE',
      0x0807: 'PSG_NOISE', 0x0808: 'PSG_LFOF', 0x0809: 'PSG_LFOC', 0x0C00: 'TIMER_CNT',
      0x0C01: 'TIMER_CTL', 0x1000: 'JOY', 0x1402: 'IRQ_MASK', 0x1403: 'IRQ_STAT'}

def decode(read, pc):
    o = read(pc)
    if o not in T:
        return 1, '.db $%02X' % o
    name, mode = T[o]
    n, fmt = M[mode]
    b = [read((pc + 1 + i) & 0xFFFF) for i in range(n)]
    if mode == 'rel':
        t = (pc + 2 + (b[0] - 256 if b[0] > 127 else b[0])) & 0xFFFF
        s = '$%04X' % t
    elif mode == 'zrel':
        t = (pc + 3 + (b[1] - 256 if b[1] > 127 else b[1])) & 0xFFFF
        s = '$%02X,$%04X' % (b[0], t)
    elif mode == 'imzp': s = '#$%02X,$%02X' % (b[0], b[1])
    elif mode == 'imzx': s = '#$%02X,$%02X,X' % (b[0], b[1])
    elif mode == 'imab': s = '#$%02X,$%04X' % (b[0], b[1] | b[2] << 8)
    elif mode == 'imax': s = '#$%02X,$%04X,X' % (b[0], b[1] | b[2] << 8)
    elif mode == 'blk':
        s = '$%04X,$%04X,$%04X' % (b[0] | b[1] << 8, b[2] | b[3] << 8, b[4] | b[5] << 8)
    elif n == 2: s = fmt.format(b[0] | b[1] << 8)
    elif n == 1: s = fmt.format(b[0])
    else: s = fmt
    if mode in ('abs', 'abx', 'aby') and (b[0] | b[1] << 8) in IO:
        s += '  ; ' + IO[b[0] | b[1] << 8]
    return 1 + n, (name + ' ' + s).rstrip()

def dis_range(rom, bank, base, start, end, out=sys.stdout):
    def rd(a):
        off = a - base
        return rom[(bank * 0x2000 + off) % len(rom)] if 0 <= off < 0x2000 else 0
    pc = start
    while pc < end:
        n, t = decode(rd, pc)
        raw = ' '.join('%02X' % rd(pc + i) for i in range(n))
        out.write('%02X:%04X  %-20s %s\n' % (bank, pc, raw, t))
        pc += n

def dis_coverage(rom, covfile, out=sys.stdout):
    """Coverage lines: 'PHYS LOGICAL' (hex) for each executed instruction start."""
    cov = {}
    for line in open(covfile):
        p, l = line.split()[:2]
        cov[int(p, 16)] = int(l, 16)
    phys = sorted(cov)
    i = 0
    last_end = None
    while i < len(phys):
        p = phys[i]
        if last_end is not None and p > last_end:
            gap = p - last_end
            out.write('        ; ---- %d bytes not executed ($%05X-$%05X)\n' % (gap, last_end, p - 1))
        l = cov[p]
        bank = p >> 13
        base = l & 0xE000
        def rd(a, p=p, l=l):
            return rom[(p + (a - l)) % len(rom)]
        n, t = decode(rd, l)
        raw = ' '.join('%02X' % rd(l + k) for k in range(n))
        out.write('%05X %02X:%04X  %-20s %s\n' % (p, bank, l, raw, t))
        last_end = p + n
        i += 1
        while i < len(phys) and phys[i] < last_end: i += 1

if __name__ == '__main__':
    rom = open(sys.argv[1], 'rb').read()
    if len(rom) % 0x2000 == 512: rom = rom[512:]
    if sys.argv[2] == '--cov':
        dis_coverage(rom, sys.argv[3])
    else:
        bank = int(sys.argv[2], 0); start = int(sys.argv[3].replace('$', '0x'), 0)
        end = int(sys.argv[4].replace('$', '0x'), 0) if len(sys.argv) > 4 else (start & 0xE000) + 0x2000
        dis_range(rom, bank, start & 0xE000, start, end)
