#!/usr/bin/env python3
"""Compact 68000 disassembler for ROM hacking."""
import struct, sys

class Dis:
    def __init__(self, data, base=0):
        self.d = data; self.base = base
    def w(self, a): return struct.unpack('>H', self.d[a-self.base:a-self.base+2])[0]
    def l(self, a): return struct.unpack('>I', self.d[a-self.base:a-self.base+4])[0]
    @staticmethod
    def sx16(v): return v-0x10000 if v & 0x8000 else v
    @staticmethod
    def sx8(v): return v-0x100 if v & 0x80 else v

    def ea(self, mode, reg, size, pc):
        """returns (text, new_pc)"""
        if mode == 0: return f"d{reg}", pc
        if mode == 1: return f"a{reg}", pc
        if mode == 2: return f"(a{reg})", pc
        if mode == 3: return f"(a{reg})+", pc
        if mode == 4: return f"-(a{reg})", pc
        if mode == 5:
            return f"{self.sx16(self.w(pc))}(a{reg})", pc+2
        if mode == 6:
            ext = self.w(pc); return self.idx(ext, f"a{reg}"), pc+2
        if mode == 7:
            if reg == 0:
                v = self.sx16(self.w(pc)) & 0xFFFFFFFF; return f"(${v:X}).w", pc+2
            if reg == 1: return f"(${self.l(pc):X}).l", pc+4
            if reg == 2:
                t = (pc + self.sx16(self.w(pc))) & 0xFFFFFF; return f"${t:X}(pc)", pc+2
            if reg == 3:
                ext = self.w(pc)
                xr = ('a' if ext & 0x8000 else 'd') + str((ext >> 12) & 7)
                t = (pc + self.sx8(ext & 0xFF)) & 0xFFFFFF
                return f"${t:X}(pc,{xr}.{'l' if ext & 0x800 else 'w'})", pc+2
            if reg == 4:
                if size == 'b': return f"#${self.w(pc)&0xFF:X}", pc+2
                if size == 'w': return f"#${self.w(pc):X}", pc+2
                return f"#${self.l(pc):X}", pc+4
        return "???", pc

    def idx(self, ext, base):
        xr = ('a' if ext & 0x8000 else 'd') + str((ext >> 12) & 7)
        return f"{self.sx8(ext & 0xFF)}({base},{xr}.{'l' if ext & 0x800 else 'w'})"

    SZ = {0: 'b', 1: 'w', 2: 'l'}
    CC = ['t','f','hi','ls','cc','cs','ne','eq','vc','vs','pl','mi','ge','lt','gt','le']

    def regmask(self, m, predec):
        if predec: m = int(format(m, '016b')[::-1], 2)
        names = [f"d{i}" for i in range(8)] + [f"a{i}" for i in range(8)]
        return '/'.join(n for i, n in enumerate(names) if m & (1 << i)) or '0'

    def one(self, pc):
        op = self.w(pc); p = pc+2
        hi = op >> 12
        mode = (op >> 3) & 7; reg = op & 7
        try:
            return self._one(op, p, hi, mode, reg)
        except Exception as e:
            return f"dc.w ${op:04X}", p

    def _one(self, op, p, hi, mode, reg):
        S = self.SZ; ea = self.ea
        if hi == 0:
            if op & 0x0100 and not (op & 0x38) == 0x08 or (op & 0x0138) == 0x0100:
                # dynamic bit op
                if (op & 0x38) == 0x08:
                    return f"movep ...", p+2
                t = ['btst','bchg','bclr','bset'][(op>>6)&3]
                e, p = ea(mode, reg, 'b', p)
                return f"{t} d{(op>>9)&7},{e}", p
            if (op & 0x0138) == 0x0108: return "movep", p+2
            sub = (op >> 9) & 7
            if sub == 4:  # static bit
                t = ['btst','bchg','bclr','bset'][(op>>6)&3]
                b = self.w(p) & 0xFF; p += 2
                e, p = ea(mode, reg, 'b', p)
                return f"{t} #{b},{e}", p
            names = {0:'ori',1:'andi',2:'subi',3:'addi',5:'eori',6:'cmpi'}
            sz = (op >> 6) & 3
            if op in (0x003C, 0x023C, 0x0A3C): return f"{names[sub]} #${self.w(p)&0xFF:X},ccr", p+2
            if op in (0x007C, 0x027C, 0x0A7C): return f"{names[sub]} #${self.w(p):X},sr", p+2
            s = S[sz]
            im, p = ea(7, 4, s, p)
            e, p = ea(mode, reg, s, p)
            return f"{names.get(sub,'?')}.{s} {im},{e}", p
        if hi in (1, 2, 3):
            s = {1:'b',3:'w',2:'l'}[hi]
            src, p = ea(mode, reg, s, p)
            dm = (op >> 6) & 7; dr = (op >> 9) & 7
            dst, p = ea(dm, dr, s, p)
            return (f"movea.{s} {src},{dst}" if dm == 1 else f"move.{s} {src},{dst}"), p
        if hi == 4:
            if op == 0x4E71: return "nop", p
            if op == 0x4E75: return "rts", p
            if op == 0x4E73: return "rte", p
            if op == 0x4E77: return "rtr", p
            if op == 0x4E70: return "reset", p
            if op == 0x4E72: return f"stop #${self.w(p):X}", p+2
            if op == 0x4E76: return "trapv", p
            if op == 0x4AFC: return "illegal", p
            if (op & 0xFFF0) == 0x4E40: return f"trap #{op&15}", p
            if (op & 0xFFF8) == 0x4E50: return f"link a{reg},#{self.sx16(self.w(p))}", p+2
            if (op & 0xFFF8) == 0x4E58: return f"unlk a{reg}", p
            if (op & 0xFFF0) == 0x4E60: return (f"move a{reg},usp" if not op & 8 else f"move usp,a{reg}"), p
            if (op & 0xFFC0) == 0x4E80: e, p = ea(mode, reg, 'l', p); return f"jsr {e}", p
            if (op & 0xFFC0) == 0x4EC0: e, p = ea(mode, reg, 'l', p); return f"jmp {e}", p
            if (op & 0xFFB8) == 0x4880:
                return f"ext.{'l' if op & 0x40 else 'w'} d{reg}", p
            if (op & 0xFB80) == 0x4880:
                s = 'l' if op & 0x40 else 'w'
                m = self.w(p); p += 2
                e, p = ea(mode, reg, s, p)
                if op & 0x400: return f"movem.{s} {e},{self.regmask(m, False)}", p
                return f"movem.{s} {self.regmask(m, mode==4)},{e}", p
            if (op & 0xF1C0) == 0x41C0: e, p = ea(mode, reg, 'l', p); return f"lea {e},a{(op>>9)&7}", p
            if (op & 0xF1C0) == 0x4180: e, p = ea(mode, reg, 'w', p); return f"chk {e},d{(op>>9)&7}", p
            if (op & 0xFFF8) == 0x4840: return f"swap d{reg}", p
            if (op & 0xFFC0) == 0x4840: e, p = ea(mode, reg, 'l', p); return f"pea {e}", p
            if (op & 0xFFC0) == 0x4800: e, p = ea(mode, reg, 'b', p); return f"nbcd {e}", p
            if (op & 0xFFC0) == 0x4AC0: e, p = ea(mode, reg, 'b', p); return f"tas {e}", p
            if (op & 0xFFC0) == 0x40C0: e, p = ea(mode, reg, 'w', p); return f"move sr,{e}", p
            if (op & 0xFFC0) == 0x44C0: e, p = ea(mode, reg, 'w', p); return f"move {e},ccr", p
            if (op & 0xFFC0) == 0x46C0: e, p = ea(mode, reg, 'w', p); return f"move {e},sr", p
            sz = (op >> 6) & 3
            t = {0x40:'negx',0x42:'clr',0x44:'neg',0x46:'not',0x4A:'tst'}.get(op >> 8)
            if t and sz < 3:
                e, p = ea(mode, reg, S[sz], p); return f"{t}.{S[sz]} {e}", p
            return f"dc.w ${op:04X}", p
        if hi == 5:
            sz = (op >> 6) & 3
            if sz == 3:
                cc = self.CC[(op >> 8) & 15]
                if mode == 1:
                    t = (p + self.sx16(self.w(p))) & 0xFFFFFF
                    return f"db{cc} d{reg},${t:X}", p+2
                e, p = ea(mode, reg, 'b', p); return f"s{cc} {e}", p
            q = (op >> 9) & 7 or 8
            e, p = ea(mode, reg, S[sz], p)
            return f"{'subq' if op & 0x100 else 'addq'}.{S[sz]} #{q},{e}", p
        if hi == 6:
            c = (op >> 8) & 15
            disp = op & 0xFF
            if disp == 0: disp = self.sx16(self.w(p)); np = p+2; suf = '.w'
            else: disp = self.sx8(disp); np = p; suf = '.s'
            t = (p + disp) & 0xFFFFFF
            n = 'bra' if c == 0 else 'bsr' if c == 1 else 'b' + self.CC[c]
            return f"{n}{suf} ${t:X}", np
        if hi == 7:
            return f"moveq #{self.sx8(op&0xFF)},d{(op>>9)&7}", p
        if hi in (8, 0xC):
            dn = (op >> 9) & 7; om = (op >> 6) & 7
            if om == 3 or om == 7:
                t = {8:('divu','divs'),0xC:('mulu','muls')}[hi][om == 7]
                e, p = ea(mode, reg, 'w', p); return f"{t} {e},d{dn}", p
            if (op & 0x1F0) == 0x100:
                t = 'sbcd' if hi == 8 else 'abcd'
                return (f"{t} -(a{reg}),-(a{dn})" if op & 8 else f"{t} d{reg},d{dn}"), p
            if hi == 0xC and (op & 0x1F8) in (0x140, 0x148, 0x188):
                m = op & 0x1F8
                if m == 0x140: return f"exg d{dn},d{reg}", p
                if m == 0x148: return f"exg a{dn},a{reg}", p
                return f"exg d{dn},a{reg}", p
            t = 'or' if hi == 8 else 'and'
            s = S[om & 3]
            e, p = ea(mode, reg, s, p)
            return (f"{t}.{s} d{dn},{e}" if om & 4 else f"{t}.{s} {e},d{dn}"), p
        if hi in (9, 0xD):
            t = 'sub' if hi == 9 else 'add'
            dn = (op >> 9) & 7; om = (op >> 6) & 7
            if om in (3, 7):
                s = 'w' if om == 3 else 'l'
                e, p = ea(mode, reg, s, p); return f"{t}a.{s} {e},a{dn}", p
            s = S[om & 3]
            if om & 4 and mode in (0, 1):
                return (f"{t}x.{s} -(a{reg}),-(a{dn})" if mode else f"{t}x.{s} d{reg},d{dn}"), p
            e, p = ea(mode, reg, s, p)
            return (f"{t}.{s} d{dn},{e}" if om & 4 else f"{t}.{s} {e},d{dn}"), p
        if hi == 0xB:
            dn = (op >> 9) & 7; om = (op >> 6) & 7
            if om in (3, 7):
                s = 'w' if om == 3 else 'l'
                e, p = ea(mode, reg, s, p); return f"cmpa.{s} {e},a{dn}", p
            s = S[om & 3]
            if om & 4:
                if mode == 1: return f"cmpm.{s} (a{reg})+,(a{dn})+", p
                e, p = ea(mode, reg, s, p); return f"eor.{s} d{dn},{e}", p
            e, p = ea(mode, reg, s, p); return f"cmp.{s} {e},d{dn}", p
        if hi == 0xE:
            sz = (op >> 6) & 3
            names = ['as', 'ls', 'rox', 'ro']
            if sz == 3:
                t = names[(op >> 9) & 3] + ('l' if op & 0x100 else 'r')
                e, p = ea(mode, reg, 'w', p); return f"{t} {e}", p
            t = names[(op >> 3) & 3] + ('l' if op & 0x100 else 'r')
            c = (op >> 9) & 7
            cnt = f"d{c}" if op & 0x20 else f"#{c or 8}"
            return f"{t}.{S[sz]} {cnt},d{reg}", p
        return f"dc.w ${op:04X}", p

    def run(self, start, end):
        pc = start; out = []
        while pc < end:
            t, np = self.one(pc)
            raw = self.d[pc-self.base:np-self.base].hex().upper()
            out.append((pc, raw, t)); pc = np
        return out

if __name__ == '__main__':
    rom = open(sys.argv[1], 'rb').read()
    s = int(sys.argv[2], 16); e = int(sys.argv[3], 16)
    for pc, raw, t in Dis(rom).run(s, e):
        print(f"{pc:06X}  {raw:<20} {t}")
