/* Z80 core + Mega Drive Z80 bus for mdsim (sound driver CPU).
 * Documented instruction set incl. CB/ED/DD/FD/DDCB. Undocumented X/Y flags approximated. */
#include <stdint.h>
#include <string.h>
#include "m68k.h"

uint8_t *md_z80ram(void);
int md_z80_busreq(void);
int md_z80_reset(void);
void ym_write(int port, uint8_t v);
uint8_t ym_read(void);
void psg_write(uint8_t v);

typedef struct {
    uint8_t a, f, b, c, d, e, h, l;
    uint8_t a2, f2, b2, c2, d2, e2, h2, l2;
    uint16_t ix, iy, sp, pc;
    uint8_t i, r, im, iff1, iff2, halted, irq, ei_delay;
    uint32_t bank;
    int32_t cyc;
    int was_reset;
} Z80;
static Z80 z;
uint32_t z80_int_count;   /* debug */

#define FC 0x01
#define FN 0x02
#define FP 0x04
#define FX 0x08
#define FH 0x10
#define FY 0x20
#define FZ 0x40
#define FS 0x80

/* ---- bus ---- */
uint32_t z80_rd_hist[16];   /* debug: reads per 4 KB region */
static uint8_t zrd(uint16_t a) {
    z80_rd_hist[a >> 12]++;
    if (a < 0x4000) return md_z80ram()[a & 0x1FFF];
    if (a < 0x6000) return ym_read();
    if (a >= 0x8000) { extern int md_cov_kind; int ck = md_cov_kind; if (ck) md_cov_kind = 4; uint32_t v = bus_read8((z.bank << 15) | (a & 0x7FFF)); md_cov_kind = ck; return v; }
    return 0xFF;
}
static void zwr(uint16_t a, uint8_t v) {
    if (a < 0x4000) { md_z80ram()[a & 0x1FFF] = v; return; }
    if (a < 0x6000) { ym_write(a & 3, v); return; }
    if (a < 0x6100) { z.bank = ((z.bank >> 1) | ((v & 1) << 8)) & 0x1FF; return; }
    if (a == 0x7F11) { psg_write(v); return; }
    if (a >= 0x8000) bus_write8((z.bank << 15) | (a & 0x7FFF), v);
}
/* 68k side of $A00000-$A0FFFF */
uint32_t z80_hook_read(uint32_t a) {
    a &= 0xFFFF;
    if (a < 0x4000) return md_z80ram()[a & 0x1FFF];
    if (a < 0x6000) return ym_read();
    return 0xFF;
}
void z80_hook_write(uint32_t a, uint32_t v) {
    a &= 0xFFFF;
    if (a < 0x4000) { md_z80ram()[a & 0x1FFF] = v; return; }
    if (a < 0x6000) { ym_write(a & 3, v); return; }
}

static inline uint8_t imm8(void) { return zrd(z.pc++); }
static inline uint16_t imm16(void) { uint16_t v = zrd(z.pc) | (zrd(z.pc + 1) << 8); z.pc += 2; return v; }
static inline uint16_t rd16(uint16_t a) { return zrd(a) | (zrd(a + 1) << 8); }
static inline void wr16(uint16_t a, uint16_t v) { zwr(a, v); zwr(a + 1, v >> 8); }
static inline void push(uint16_t v) { z.sp -= 2; wr16(z.sp, v); }
static inline uint16_t pop(void) { uint16_t v = rd16(z.sp); z.sp += 2; return v; }

#define BC ((z.b << 8) | z.c)
#define DE ((z.d << 8) | z.e)
#define HL ((z.h << 8) | z.l)
static inline void setBC(uint16_t v) { z.b = v >> 8; z.c = v; }
static inline void setDE(uint16_t v) { z.d = v >> 8; z.e = v; }
static inline void setHL(uint16_t v) { z.h = v >> 8; z.l = v; }

static inline int parity(uint8_t v) { v ^= v >> 4; v ^= v >> 2; v ^= v >> 1; return !(v & 1); }
static inline uint8_t szp(uint8_t v) { return (v & (FS | FY | FX)) | (v ? 0 : FZ) | (parity(v) ? FP : 0); }

static uint8_t add8(uint8_t a, uint8_t b, int c) {
    int r = a + b + c;
    z.f = (r & (FS | FY | FX)) | ((r & 0xFF) ? 0 : FZ) | ((a ^ b ^ r) & FH) | (((a ^ ~b) & (a ^ r) & 0x80) ? FP : 0) | (r > 0xFF ? FC : 0);
    return r;
}
static uint8_t sub8(uint8_t a, uint8_t b, int c) {
    int r = a - b - c;
    z.f = (r & (FS | FY | FX)) | ((r & 0xFF) ? 0 : FZ) | ((a ^ b ^ r) & FH) | (((a ^ b) & (a ^ r) & 0x80) ? FP : 0) | FN | (r < 0 ? FC : 0);
    return r;
}
static void alu(int op, uint8_t v) {
    switch (op) {
    case 0: z.a = add8(z.a, v, 0); break;
    case 1: z.a = add8(z.a, v, z.f & FC); break;
    case 2: z.a = sub8(z.a, v, 0); break;
    case 3: z.a = sub8(z.a, v, z.f & FC); break;
    case 4: z.a &= v; z.f = szp(z.a) | FH; break;
    case 5: z.a ^= v; z.f = szp(z.a); break;
    case 6: z.a |= v; z.f = szp(z.a); break;
    case 7: sub8(z.a, v, 0); z.f = (z.f & ~(FY | FX)) | (v & (FY | FX)); break;
    }
}
static uint8_t inc8(uint8_t v) { uint8_t r = v + 1; z.f = (z.f & FC) | (r & (FS | FY | FX)) | (r ? 0 : FZ) | ((r & 15) == 0 ? FH : 0) | (v == 0x7F ? FP : 0); return r; }
static uint8_t dec8(uint8_t v) { uint8_t r = v - 1; z.f = (z.f & FC) | (r & (FS | FY | FX)) | (r ? 0 : FZ) | ((v & 15) == 0 ? FH : 0) | (v == 0x80 ? FP : 0) | FN; return r; }
static uint16_t add16(uint16_t a, uint16_t b) {
    uint32_t r = a + b;
    z.f = (z.f & (FS | FZ | FP)) | ((r >> 8) & (FY | FX)) | (((a ^ b ^ r) >> 8) & FH) | (r > 0xFFFF ? FC : 0);
    return r;
}
static uint16_t adc16(uint16_t a, uint16_t b) {
    uint32_t r = a + b + (z.f & FC);
    z.f = ((r >> 8) & (FS | FY | FX)) | ((r & 0xFFFF) ? 0 : FZ) | (((a ^ b ^ r) >> 8) & FH) | (((a ^ ~b) & (a ^ r) & 0x8000) ? FP : 0) | (r > 0xFFFF ? FC : 0);
    return r;
}
static uint16_t sbc16(uint16_t a, uint16_t b) {
    int32_t r = a - b - (z.f & FC);
    z.f = ((r >> 8) & (FS | FY | FX)) | ((r & 0xFFFF) ? 0 : FZ) | (((a ^ b ^ r) >> 8) & FH) | (((a ^ b) & (a ^ r) & 0x8000) ? FP : 0) | FN | (r < 0 ? FC : 0);
    return r;
}
static int cc(int c) {
    switch (c) {
    case 0: return !(z.f & FZ); case 1: return z.f & FZ;
    case 2: return !(z.f & FC); case 3: return z.f & FC;
    case 4: return !(z.f & FP); case 5: return z.f & FP;
    case 6: return !(z.f & FS); default: return z.f & FS;
    }
}

/* register access by index (0 b,1 c,2 d,3 e,4 h,5 l,6 (hl),7 a); xy: 0 hl, 1 ix, 2 iy */
static int xy; static int8_t xyd;
static uint16_t xyaddr(void) { return xy == 0 ? HL : (xy == 1 ? z.ix : z.iy) + xyd; }
static uint8_t getr(int r) {
    switch (r) {
    case 0: return z.b; case 1: return z.c; case 2: return z.d; case 3: return z.e;
    case 4: return xy == 0 ? z.h : xy == 1 ? z.ix >> 8 : z.iy >> 8;
    case 5: return xy == 0 ? z.l : xy == 1 ? z.ix & 0xFF : z.iy & 0xFF;
    case 6: return zrd(xyaddr());
    default: return z.a;
    }
}
static void setr(int r, uint8_t v) {
    switch (r) {
    case 0: z.b = v; break; case 1: z.c = v; break; case 2: z.d = v; break; case 3: z.e = v; break;
    case 4: if (xy == 0) z.h = v; else if (xy == 1) z.ix = (z.ix & 0xFF) | (v << 8); else z.iy = (z.iy & 0xFF) | (v << 8); break;
    case 5: if (xy == 0) z.l = v; else if (xy == 1) z.ix = (z.ix & 0xFF00) | v; else z.iy = (z.iy & 0xFF00) | v; break;
    case 6: zwr(xyaddr(), v); break;
    default: z.a = v;
    }
}
/* plain register (no ix/iy substitution), used when (ix+d) is the other operand */
static uint8_t getr0(int r) { int s = xy; xy = 0; uint8_t v = getr(r); xy = s; return v; }
static void setr0(int r, uint8_t v) { int s = xy; xy = 0; setr(r, v); xy = s; }
static uint16_t getrp(int p) { switch (p) { case 0: return BC; case 1: return DE; case 2: return xy == 0 ? HL : xy == 1 ? z.ix : z.iy; default: return z.sp; } }
static void setrp(int p, uint16_t v) { switch (p) { case 0: setBC(v); break; case 1: setDE(v); break; case 2: if (xy == 0) setHL(v); else if (xy == 1) z.ix = v; else z.iy = v; break; default: z.sp = v; } }
static uint16_t getrp2(int p) { return p == 3 ? (z.a << 8) | z.f : getrp(p); }
static void setrp2(int p, uint16_t v) { if (p == 3) { z.a = v >> 8; z.f = v; } else setrp(p, v); }

static uint8_t rot(int y, uint8_t v) {
    int c;
    switch (y) {
    case 0: c = v >> 7; v = (v << 1) | c; break;
    case 1: c = v & 1; v = (v >> 1) | (c << 7); break;
    case 2: c = v >> 7; v = (v << 1) | (z.f & FC); break;
    case 3: c = v & 1; v = (v >> 1) | ((z.f & FC) << 7); break;
    case 4: c = v >> 7; v <<= 1; break;
    case 5: c = v & 1; v = (v >> 1) | (v & 0x80); break;
    case 6: c = v >> 7; v = (v << 1) | 1; break;
    default: c = v & 1; v >>= 1; break;
    }
    z.f = szp(v) | c;
    return v;
}

static void exec_cb(void) {
    uint16_t addr = 0; uint8_t op;
    if (xy) { addr = xyaddr(); op = imm8(); } else op = imm8();
    int x = op >> 6, y = (op >> 3) & 7, r = op & 7;
    uint8_t v = xy ? zrd(addr) : getr(r);
    z.cyc += 8;
    switch (x) {
    case 0: v = rot(y, v); break;
    case 1: z.f = (z.f & FC) | FH | ((v & (1 << y)) ? 0 : (FZ | FP)) | ((y == 7 && (v & 0x80)) ? FS : 0) | (v & (FY | FX)); return;
    case 2: v &= ~(1 << y); break;
    case 3: v |= 1 << y; break;
    }
    if (xy) { zwr(addr, v); if (r != 6) setr0(r, v); } else setr(r, v);
}

static void exec_ed(void) {
    uint8_t op = imm8();
    int x = op >> 6, y = (op >> 3) & 7, zz = op & 7, p = y >> 1, q = y & 1;
    z.cyc += 8;
    if (x == 1) {
        switch (zz) {
        case 0: { uint8_t v = 0xFF; if (y != 6) setr0(y, v); z.f = (z.f & FC) | szp(v); return; } /* in r,(c) */
        case 1: return;                                                         /* out (c),r */
        case 2: { int s = xy; xy = 0; uint16_t v = q ? adc16(HL, getrp(p)) : sbc16(HL, getrp(p)); setHL(v); xy = s; return; }
        case 3: if (q) setrp(p, rd16(imm16())); else wr16(imm16(), getrp(p)); return;
        case 4: { uint8_t a = z.a; z.a = 0; z.a = sub8(0, a, 0); return; }
        case 5: z.pc = pop(); z.iff1 = z.iff2; return;
        case 6: z.im = (y & 3) == 2 ? 1 : (y & 3) == 3 ? 2 : 0; return;
        case 7:
            switch (y) {
            case 0: z.i = z.a; return; case 1: z.r = z.a; return;
            case 2: z.a = z.i; z.f = (z.f & FC) | (z.a & (FS | FY | FX)) | (z.a ? 0 : FZ) | (z.iff2 ? FP : 0); return;
            case 3: z.a = z.r; z.f = (z.f & FC) | (z.a & (FS | FY | FX)) | (z.a ? 0 : FZ) | (z.iff2 ? FP : 0); return;
            case 4: { uint8_t m = zrd(HL); zwr(HL, (z.a << 4) | (m >> 4)); z.a = (z.a & 0xF0) | (m & 15); z.f = (z.f & FC) | szp(z.a); return; } /* rrd */
            case 5: { uint8_t m = zrd(HL); zwr(HL, (m << 4) | (z.a & 15)); z.a = (z.a & 0xF0) | (m >> 4); z.f = (z.f & FC) | szp(z.a); return; } /* rld */
            }
            return;
        }
    }
    if (x == 2 && y >= 4 && zz <= 3) {
        int dir = (y & 1) ? -1 : 1, rep = y >= 6;
        do {
            if (zz == 0) { /* ldi/ldd */
                uint8_t v = zrd(HL); zwr(DE, v);
                setHL(HL + dir); setDE(DE + dir); setBC(BC - 1);
                z.f = (z.f & (FS | FZ | FC)) | (BC ? FP : 0);
            } else if (zz == 1) { /* cpi/cpd */
                uint8_t v = zrd(HL); uint8_t r = z.a - v;
                setHL(HL + dir); setBC(BC - 1);
                z.f = (z.f & FC) | FN | (r & FS) | (r ? 0 : FZ) | ((z.a ^ v ^ r) & FH) | (BC ? FP : 0);
                if (rep && (z.f & FZ)) break;
            } else { /* ini/outi: no I/O on MD */
                setHL(HL + dir); z.b--; z.f = FN | (z.b ? 0 : FZ);
            }
            z.cyc += rep ? 21 : 16;
        } while (rep && BC && zz != 2 && zz != 3);
        return;
    }
}

static void exec_main(uint8_t op) {
    int x = op >> 6, y = (op >> 3) & 7, zz = op & 7, p = y >> 1, q = y & 1;
    z.cyc += 4;
    if (xy && (op == 0xCB)) { xyd = (int8_t)imm8(); exec_cb(); return; }
    /* (ix+d) displacement fetch for instructions that use (hl) */
    int uses_m = (x == 1 && (y == 6 || zz == 6) && op != 0x76) || (x == 2 && zz == 6) || (x == 0 && (zz == 4 || zz == 5 || zz == 6) && y == 6);
    if (xy && uses_m) { xyd = (int8_t)imm8(); z.cyc += 8; }
    switch (x) {
    case 0:
        switch (zz) {
        case 0:
            switch (y) {
            case 0: return;
            case 1: { uint8_t t; t = z.a; z.a = z.a2; z.a2 = t; t = z.f; z.f = z.f2; z.f2 = t; return; }
            case 2: { int8_t d = imm8(); if (--z.b) { z.pc += d; z.cyc += 5; } return; }
            case 3: { int8_t d = imm8(); z.pc += d; return; }
            default: { int8_t d = imm8(); if (cc(y - 4)) { z.pc += d; z.cyc += 5; } return; }
            }
        case 1: if (q) setrp(2, add16(getrp(2), getrp(p))); else setrp(p, imm16()); return;
        case 2:
            switch (y) {
            case 0: zwr(BC, z.a); return; case 1: z.a = zrd(BC); return;
            case 2: zwr(DE, z.a); return; case 3: z.a = zrd(DE); return;
            case 4: wr16(imm16(), getrp(2)); return; case 5: setrp(2, rd16(imm16())); return;
            case 6: zwr(imm16(), z.a); return; default: z.a = zrd(imm16()); return;
            }
        case 3: setrp(p, getrp(p) + (q ? -1 : 1)); return;
        case 4: setr(y, inc8(getr(y))); return;
        case 5: setr(y, dec8(getr(y))); return;
        case 6: setr(y, imm8()); return;
        case 7:
            switch (y) {
            case 0: { int c = z.a >> 7; z.a = (z.a << 1) | c; z.f = (z.f & (FS | FZ | FP)) | (z.a & (FY | FX)) | c; return; }
            case 1: { int c = z.a & 1; z.a = (z.a >> 1) | (c << 7); z.f = (z.f & (FS | FZ | FP)) | (z.a & (FY | FX)) | c; return; }
            case 2: { int c = z.a >> 7; z.a = (z.a << 1) | (z.f & FC); z.f = (z.f & (FS | FZ | FP)) | (z.a & (FY | FX)) | c; return; }
            case 3: { int c = z.a & 1; z.a = (z.a >> 1) | ((z.f & FC) << 7); z.f = (z.f & (FS | FZ | FP)) | (z.a & (FY | FX)) | c; return; }
            case 4: { /* daa */
                uint8_t a = z.a, corr = 0; int c = z.f & FC;
                if ((z.f & FH) || (a & 15) > 9) corr = 6;
                if (c || a > 0x99) { corr |= 0x60; c = 1; }
                if (z.f & FN) { z.f = (z.f & FH && (a & 15) < 6) ? FH : 0; z.a = a - corr; z.f |= FN; }
                else { z.f = ((a & 15) > 9) ? FH : 0; z.a = a + corr; }
                z.f = (z.f & (FH | FN)) | szp(z.a) | c; return;
            }
            case 5: z.a = ~z.a; z.f = (z.f & (FS | FZ | FP | FC)) | FH | FN | (z.a & (FY | FX)); return;
            case 6: z.f = (z.f & (FS | FZ | FP)) | FC | (z.a & (FY | FX)); return;
            default: z.f = ((z.f & (FS | FZ | FP)) | ((z.f & FC) ? FH : 0) | (z.a & (FY | FX)) | ((z.f & FC) ^ FC)); return;
            }
        }
        return;
    case 1:
        if (op == 0x76) { z.halted = 1; z.pc--; return; }
        if (xy && (y == 6)) { zwr(xyaddr(), getr0(zz)); return; }
        if (xy && (zz == 6)) { setr0(y, zrd(xyaddr())); return; }
        setr(y, getr(zz)); return;
    case 2: alu(y, getr(zz)); return;
    case 3:
        switch (zz) {
        case 0: if (cc(y)) { z.pc = pop(); z.cyc += 6; } return;
        case 1:
            if (!q) { setrp2(p, pop()); return; }
            switch (p) {
            case 0: z.pc = pop(); return;
            case 1: { uint8_t t;
                t = z.b; z.b = z.b2; z.b2 = t; t = z.c; z.c = z.c2; z.c2 = t;
                t = z.d; z.d = z.d2; z.d2 = t; t = z.e; z.e = z.e2; z.e2 = t;
                t = z.h; z.h = z.h2; z.h2 = t; t = z.l; z.l = z.l2; z.l2 = t; return; }
            case 2: z.pc = getrp(2); return;
            default: z.sp = getrp(2); return;
            }
        case 2: { uint16_t a = imm16(); if (cc(y)) z.pc = a; return; }
        case 3:
            switch (y) {
            case 0: z.pc = imm16(); return;
            case 1: exec_cb(); return;
            case 2: imm8(); return;                       /* out (n),a */
            case 3: imm8(); z.a = 0xFF; return;           /* in a,(n) */
            case 4: { uint16_t t = rd16(z.sp); wr16(z.sp, getrp(2)); setrp(2, t); return; }
            case 5: { uint8_t t; t = z.d; z.d = z.h; z.h = t; t = z.e; z.e = z.l; z.l = t; return; }
            case 6: z.iff1 = z.iff2 = 0; return;
            default: z.iff1 = z.iff2 = 1; z.ei_delay = 1; return;
            }
        case 4: { uint16_t a = imm16(); if (cc(y)) { push(z.pc); z.pc = a; z.cyc += 7; } return; }
        case 5:
            if (!q) { push(getrp2(p)); return; }
            if (p == 0) { uint16_t a = imm16(); push(z.pc); z.pc = a; return; }
            if (p == 2) { exec_ed(); return; }
            return; /* DD/FD handled by caller */
        case 6: alu(y, imm8()); return;
        default: push(z.pc); z.pc = y * 8; return;
        }
    }
}

static void z80_step(void) {
    if (z.irq && z.iff1 && !z.ei_delay) {
        z.irq = 0; z.halted = 0; z.iff1 = z.iff2 = 0; z80_int_count++;
        push(z.pc); z.pc = 0x38; z.cyc += 13;
        return;
    }
    z.ei_delay = 0;
    if (z.halted) { z.cyc += 4; return; }
    uint8_t op = imm8();
    z.r = (z.r & 0x80) | ((z.r + 1) & 0x7F);
    xy = 0;
    while (op == 0xDD || op == 0xFD) { xy = op == 0xDD ? 1 : 2; op = imm8(); z.cyc += 4; }
    if (!xy && op == 0xCB) { z.cyc += 4; exec_cb(); return; }
    if (op == 0xED) { xy = 0; z.cyc += 4; exec_ed(); return; }
    exec_main(op);
}

/* ---- per-line scheduling (called by md_frame) ---- */
void z80_run_line(void) {
    if (md_z80_reset()) { if (!z.was_reset) { memset(&z, 0, sizeof z); z.was_reset = 1; } return; }
    z.was_reset = 0;
    if (md_z80_busreq()) return;
    z.cyc -= 228;
    while (z.cyc < 0) z80_step();
    z.irq = 0;   /* the Z80 INT line is only held for about one line */
}
int z80_vint_skip = 0, z80_vint_ctr = 0;   /* debug: drop 1 of every N Z80 vblank interrupts */
void z80_vint(void) { if (z80_vint_skip && ++z80_vint_ctr >= z80_vint_skip) { z80_vint_ctr = 0; return; } z.irq = 1; }   /* taken during the next z80_run_line */
void z80_reset_state(void) { memset(&z, 0, sizeof z); }
int z80_state_size(void) { return sizeof z; }
void *z80_state(void) { return &z; }
