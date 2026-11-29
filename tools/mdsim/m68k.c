/* Minimal 68000 interpreter for the mdsim headless Mega Drive emulator.
 * Written for running and testing Mega Drive games; supervisor/user modes,
 * interrupts, traps. Cycle counts are approximate (bus accesses + extras). */
#include <stdint.h>
#include <string.h>
#include "m68k.h"

M68K cpu;

/* ---- bus with cycle accounting ---- */
static inline uint32_t rd8(uint32_t a)  { cpu.cyc += 4; return bus_read8(a & 0xFFFFFF); }
static inline uint32_t rd16(uint32_t a) { cpu.cyc += 4; return bus_read16(a & 0xFFFFFE); }
static inline uint32_t rd32(uint32_t a) { cpu.cyc += 8; a &= 0xFFFFFE; return (bus_read16(a) << 16) | bus_read16((a + 2) & 0xFFFFFF); }
static inline void wr8(uint32_t a, uint32_t v)  { cpu.cyc += 4; bus_write8(a & 0xFFFFFF, v & 0xFF); }
static inline void wr16(uint32_t a, uint32_t v) { cpu.cyc += 4; bus_write16(a & 0xFFFFFE, v & 0xFFFF); }
static inline void wr32(uint32_t a, uint32_t v) { cpu.cyc += 8; a &= 0xFFFFFE; bus_write16(a, v >> 16); bus_write16((a + 2) & 0xFFFFFF, v & 0xFFFF); }

static inline uint32_t fetch16(void) { uint32_t v = rd16(cpu.pc); cpu.pc += 2; return v; }
static inline uint32_t fetch32(void) { uint32_t v = rd32(cpu.pc); cpu.pc += 4; return v; }

#define XF 0x10
#define NF 0x08
#define ZF 0x04
#define VF 0x02
#define CF 0x01

static const uint32_t MASK[5] = {0, 0xFF, 0xFFFF, 0, 0xFFFFFFFF};
static const uint32_t MSB[5]  = {0, 0x80, 0x8000, 0, 0x80000000};
static inline int32_t sx(uint32_t v, int sz) { return sz == 1 ? (int8_t)v : sz == 2 ? (int16_t)v : (int32_t)v; }

/* ---- SR / stack ---- */
void m68k_set_sr(uint32_t v) {
    v &= 0xA71F;
    int was_s = cpu.sr & 0x2000, now_s = v & 0x2000;
    if (was_s && !now_s) { cpu.ssp = cpu.a[7]; cpu.a[7] = cpu.usp; }
    else if (!was_s && now_s) { cpu.usp = cpu.a[7]; cpu.a[7] = cpu.ssp; }
    cpu.sr = v;
}
static void push16(uint32_t v) { cpu.a[7] -= 2; wr16(cpu.a[7], v); }
static void push32(uint32_t v) { cpu.a[7] -= 4; wr32(cpu.a[7], v); }
static uint32_t pop16(void) { uint32_t v = rd16(cpu.a[7]); cpu.a[7] += 2; return v; }
static uint32_t pop32(void) { uint32_t v = rd32(cpu.a[7]); cpu.a[7] += 4; return v; }

static void exception(int vec) {
    uint32_t old = cpu.sr;
    m68k_set_sr((cpu.sr | 0x2000) & ~0x8000);
    push32(cpu.pc); push16(old);
    cpu.pc = rd32(vec * 4);
    cpu.cyc += 34;
}

void m68k_reset(void) {
    memset(cpu.d, 0, sizeof cpu.d); memset(cpu.a, 0, sizeof cpu.a);
    cpu.sr = 0x2700; cpu.usp = 0;
    cpu.a[7] = cpu.ssp = rd32(0); cpu.pc = rd32(4);
    cpu.stopped = 0; cpu.irq = 0; cpu.halted = 0;
}

/* ---- effective addresses ---- */
typedef struct { int kind; uint32_t addr; int reg; uint32_t imm; } EA; /* kind: 0 Dn, 1 An, 2 mem, 3 imm */

static uint32_t ext_index(uint32_t base) {
    uint32_t ext = fetch16();
    int r = (ext >> 12) & 7;
    uint32_t idx = (ext & 0x8000) ? cpu.a[r] : cpu.d[r];
    if (!(ext & 0x800)) idx = (int16_t)idx;
    cpu.cyc += 2;
    return base + (int8_t)(ext & 0xFF) + idx;
}

static EA get_ea(int mode, int reg, int sz) {
    EA e = {2, 0, reg, 0};
    switch (mode) {
    case 0: e.kind = 0; break;
    case 1: e.kind = 1; break;
    case 2: e.addr = cpu.a[reg]; break;
    case 3: e.addr = cpu.a[reg]; cpu.a[reg] += (reg == 7 && sz == 1) ? 2 : sz; break;
    case 4: cpu.a[reg] -= (reg == 7 && sz == 1) ? 2 : sz; e.addr = cpu.a[reg]; cpu.cyc += 2; break;
    case 5: e.addr = cpu.a[reg] + (int16_t)fetch16(); break;
    case 6: e.addr = ext_index(cpu.a[reg]); break;
    case 7:
        switch (reg) {
        case 0: e.addr = (int16_t)fetch16(); break;
        case 1: e.addr = fetch32(); break;
        case 2: { uint32_t pc = cpu.pc; e.addr = pc + (int16_t)fetch16(); } break;
        case 3: { uint32_t pc = cpu.pc; e.addr = ext_index(pc); } break;
        case 4: e.kind = 3; e.imm = (sz == 4) ? fetch32() : (fetch16() & MASK[sz]); break;
        default: cpu.bad = 1; break;
        }
        break;
    }
    e.addr &= 0xFFFFFFFF;
    return e;
}
static uint32_t ea_rd(EA *e, int sz) {
    switch (e->kind) {
    case 0: return cpu.d[e->reg] & MASK[sz];
    case 1: return cpu.a[e->reg] & MASK[sz];
    case 3: return e->imm;
    }
    return sz == 1 ? rd8(e->addr) : sz == 2 ? rd16(e->addr) : rd32(e->addr);
}
static void ea_wr(EA *e, int sz, uint32_t v) {
    v &= MASK[sz];
    switch (e->kind) {
    case 0: cpu.d[e->reg] = (cpu.d[e->reg] & ~MASK[sz]) | v; return;
    case 1: cpu.a[e->reg] = (uint32_t)sx(v, sz); return;
    case 3: return;
    }
    if (sz == 1) wr8(e->addr, v); else if (sz == 2) wr16(e->addr, v); else wr32(e->addr, v);
}

/* ---- flags ---- */
static inline void setnz(uint32_t r, int sz) {
    cpu.sr &= ~(NF | ZF | VF | CF);
    if (!(r & MASK[sz])) cpu.sr |= ZF;
    if (r & MSB[sz]) cpu.sr |= NF;
}
static uint32_t do_add(uint32_t s, uint32_t d, int sz, int x) {
    uint32_t r = (d + s + x) & MASK[sz];
    uint32_t sm = s & MSB[sz], dm = d & MSB[sz], rm = r & MSB[sz];
    int c = (sm && dm) || (!rm && dm) || (sm && !rm);
    int v = (sm && dm && !rm) || (!sm && !dm && rm);
    cpu.sr &= ~(XF | NF | VF | CF);
    if (c) cpu.sr |= XF | CF;
    if (v) cpu.sr |= VF;
    if (rm) cpu.sr |= NF;
    if (x) { if (r) cpu.sr &= ~ZF; } else { cpu.sr &= ~ZF; if (!r) cpu.sr |= ZF; }
    return r;
}
static uint32_t do_sub(uint32_t s, uint32_t d, int sz, int x, int setx) {
    uint32_t r = (d - s - x) & MASK[sz];
    uint32_t sm = s & MSB[sz], dm = d & MSB[sz], rm = r & MSB[sz];
    int c = (sm && !dm) || (rm && !dm) || (sm && rm);
    int v = (!sm && dm && !rm) || (sm && !dm && rm);
    uint32_t keepx = cpu.sr & XF;
    cpu.sr &= ~(XF | NF | VF | CF);
    if (setx) { if (c) cpu.sr |= XF; } else cpu.sr |= keepx;
    if (c) cpu.sr |= CF;
    if (v) cpu.sr |= VF;
    if (rm) cpu.sr |= NF;
    if (x) { if (r) cpu.sr &= ~ZF; } else { cpu.sr &= ~ZF; if (!r) cpu.sr |= ZF; }
    return r;
}
static int cond(int c) {
    int n = !!(cpu.sr & NF), z = !!(cpu.sr & ZF), v = !!(cpu.sr & VF), C = !!(cpu.sr & CF);
    switch (c) {
    case 0: return 1; case 1: return 0;
    case 2: return !C && !z; case 3: return C || z;
    case 4: return !C; case 5: return C;
    case 6: return !z; case 7: return z;
    case 8: return !v; case 9: return v;
    case 10: return !n; case 11: return n;
    case 12: return n == v; case 13: return n != v;
    case 14: return !z && n == v; default: return z || n != v;
    }
}
static const int SZ2[4] = {1, 2, 4, 0}; /* size field 00/01/10 */

/* ---- BCD ---- */
static uint32_t bcd_add(uint32_t s, uint32_t d) {
    int x = !!(cpu.sr & XF);
    int lo = (s & 15) + (d & 15) + x, carry = 0;
    int hi = (s >> 4) + (d >> 4);
    if (lo > 9) { lo -= 10; hi++; }
    if (hi > 9) { hi -= 10; carry = 1; }
    uint32_t r = ((hi << 4) | (lo & 15)) & 0xFF;
    cpu.sr &= ~(XF | CF); if (carry) cpu.sr |= XF | CF;
    if (r) cpu.sr &= ~ZF;
    return r;
}
static uint32_t bcd_sub(uint32_t s, uint32_t d) {
    int x = !!(cpu.sr & XF);
    int lo = (d & 15) - (s & 15) - x, borrow = 0;
    int hi = (d >> 4) - (s >> 4);
    if (lo < 0) { lo += 10; hi--; }
    if (hi < 0) { hi += 10; borrow = 1; }
    uint32_t r = ((hi << 4) | (lo & 15)) & 0xFF;
    cpu.sr &= ~(XF | CF); if (borrow) cpu.sr |= XF | CF;
    if (r) cpu.sr &= ~ZF;
    return r;
}

/* ---- shifts ---- */
static uint32_t shift(int type, int left, uint32_t v, int cnt, int sz) {
    uint32_t m = MASK[sz], msb = MSB[sz];
    v &= m;
    int c = 0, ov = 0;
    uint32_t x = !!(cpu.sr & XF);
    cpu.cyc += 2 * cnt;
    if (cnt == 0) {
        cpu.sr &= ~(VF | CF);
        if (type == 2) { if (x) cpu.sr |= CF; }
        cpu.sr &= ~(NF | ZF);
        if (!v) cpu.sr |= ZF; if (v & msb) cpu.sr |= NF;
        return v;
    }
    for (int i = 0; i < cnt; i++) {
        uint32_t before = v;
        if (left) {
            c = !!(v & msb);
            switch (type) {
            case 0: case 1: v = (v << 1) & m; break;          /* asl, lsl */
            case 2: v = ((v << 1) | x) & m; break;            /* roxl */
            case 3: v = ((v << 1) | c) & m; break;            /* rol */
            }
            if (type == 0 && ((before ^ v) & msb)) ov = 1;
        } else {
            c = v & 1;
            switch (type) {
            case 0: v = (v >> 1) | (v & msb); break;         /* asr */
            case 1: v = v >> 1; break;                        /* lsr */
            case 2: v = (v >> 1) | (x ? msb : 0); break;      /* roxr */
            case 3: v = (v >> 1) | (c ? msb : 0); break;      /* ror */
            }
        }
        if (type != 3) x = c;
    }
    cpu.sr &= ~(NF | ZF | VF | CF);
    if (c) cpu.sr |= CF;
    if (type != 3) { cpu.sr &= ~XF; if (x) cpu.sr |= XF; }
    if (type == 2) { cpu.sr &= ~CF; if (x) cpu.sr |= CF; }
    if (ov) cpu.sr |= VF;
    if (!v) cpu.sr |= ZF;
    if (v & msb) cpu.sr |= NF;
    return v;
}

/* ---- instruction groups ---- */
static void illegal(uint16_t op) { cpu.bad = 1; cpu.bad_op = op; cpu.bad_pc = cpu.pc - 2; exception(4); }

static void grp0(uint16_t op) {
    int mode = (op >> 3) & 7, reg = op & 7;
    if (op & 0x100) {
        if (mode == 1) { /* movep */
            int dr = (op >> 9) & 7; uint32_t a = cpu.a[reg] + (int16_t)fetch16();
            switch ((op >> 6) & 3) {
            case 0: cpu.d[dr] = (cpu.d[dr] & 0xFFFF0000) | (rd8(a) << 8) | rd8(a + 2); break;
            case 1: cpu.d[dr] = (rd8(a) << 24) | (rd8(a + 2) << 16) | (rd8(a + 4) << 8) | rd8(a + 6); break;
            case 2: wr8(a, cpu.d[dr] >> 8); wr8(a + 2, cpu.d[dr]); break;
            case 3: wr8(a, cpu.d[dr] >> 24); wr8(a + 2, cpu.d[dr] >> 16); wr8(a + 4, cpu.d[dr] >> 8); wr8(a + 6, cpu.d[dr]); break;
            }
            return;
        }
        /* dynamic bit op */
        int bit = cpu.d[(op >> 9) & 7], t = (op >> 6) & 3;
        if (mode == 0) {
            bit &= 31; uint32_t *d = &cpu.d[reg];
            cpu.sr = (*d & (1u << bit)) ? cpu.sr & ~ZF : cpu.sr | ZF;
            if (t == 1) *d ^= 1u << bit; else if (t == 2) *d &= ~(1u << bit); else if (t == 3) *d |= 1u << bit;
        } else {
            bit &= 7; EA e = get_ea(mode, reg, 1); uint32_t v = ea_rd(&e, 1);
            cpu.sr = (v & (1u << bit)) ? cpu.sr & ~ZF : cpu.sr | ZF;
            if (t) { if (t == 1) v ^= 1u << bit; else if (t == 2) v &= ~(1u << bit); else v |= 1u << bit; ea_wr(&e, 1, v); }
        }
        return;
    }
    int kind = (op >> 9) & 7;
    if (kind == 4) { /* static bit op */
        int bit = fetch16() & 0xFF, t = (op >> 6) & 3;
        if (mode == 0) {
            bit &= 31; uint32_t *d = &cpu.d[reg];
            cpu.sr = (*d & (1u << bit)) ? cpu.sr & ~ZF : cpu.sr | ZF;
            if (t == 1) *d ^= 1u << bit; else if (t == 2) *d &= ~(1u << bit); else if (t == 3) *d |= 1u << bit;
        } else {
            bit &= 7; EA e = get_ea(mode, reg, 1); uint32_t v = ea_rd(&e, 1);
            cpu.sr = (v & (1u << bit)) ? cpu.sr & ~ZF : cpu.sr | ZF;
            if (t) { if (t == 1) v ^= 1u << bit; else if (t == 2) v &= ~(1u << bit); else v |= 1u << bit; ea_wr(&e, 1, v); }
        }
        return;
    }
    int szf = (op >> 6) & 3; if (szf == 3) { illegal(op); return; }
    int sz = SZ2[szf];
    uint32_t imm = (sz == 4) ? fetch32() : fetch16() & MASK[sz];
    if (mode == 7 && reg == 4) { /* to CCR / SR */
        uint32_t sr = cpu.sr;
        if (kind == 0) sr |= imm; else if (kind == 1) sr &= imm | (sz == 1 ? 0xFF00 : 0); else if (kind == 5) sr ^= imm;
        if (sz == 1) cpu.sr = (cpu.sr & 0xFF00) | (sr & 0x1F); else m68k_set_sr(sr);
        return;
    }
    EA e = get_ea(mode, reg, sz);
    uint32_t d = ea_rd(&e, sz), r;
    switch (kind) {
    case 0: r = d | imm; setnz(r, sz); ea_wr(&e, sz, r); break;
    case 1: r = d & imm; setnz(r, sz); ea_wr(&e, sz, r); break;
    case 2: r = do_sub(imm, d, sz, 0, 1); ea_wr(&e, sz, r); break;
    case 3: r = do_add(imm, d, sz, 0); ea_wr(&e, sz, r); break;
    case 5: r = d ^ imm; setnz(r, sz); ea_wr(&e, sz, r); break;
    case 6: do_sub(imm, d, sz, 0, 0); break;
    default: illegal(op);
    }
}

static void grp_move(uint16_t op) {
    int sz = (op >> 12) == 1 ? 1 : (op >> 12) == 3 ? 2 : 4;
    EA s = get_ea((op >> 3) & 7, op & 7, sz);
    uint32_t v = ea_rd(&s, sz);
    int dmode = (op >> 6) & 7, dreg = (op >> 9) & 7;
    if (dmode == 1) { cpu.a[dreg] = (uint32_t)sx(v, sz); return; }
    EA d = get_ea(dmode, dreg, sz);
    setnz(v, sz);
    ea_wr(&d, sz, v);
}

static void movem(uint16_t op) {
    int sz = (op & 0x40) ? 4 : 2, mode = (op >> 3) & 7, reg = op & 7;
    uint32_t mask = fetch16();
    if (op & 0x400) { /* mem -> regs */
        uint32_t a;
        if (mode == 3) a = cpu.a[reg];
        else { EA e = get_ea(mode, reg, sz); a = e.addr; }
        for (int i = 0; i < 16; i++) if (mask & (1 << i)) {
            uint32_t v = sz == 2 ? (uint32_t)(int16_t)rd16(a) : rd32(a);
            if (i < 8) cpu.d[i] = v; else cpu.a[i - 8] = v;
            a += sz;
        }
        if (mode == 3) cpu.a[reg] = a;
    } else {
        if (mode == 4) {
            uint32_t a = cpu.a[reg];
            for (int i = 0; i < 16; i++) if (mask & (1 << i)) {
                int r = 15 - i; uint32_t v = r < 8 ? cpu.d[r] : cpu.a[r - 8];
                a -= sz; if (sz == 2) wr16(a, v); else wr32(a, v);
            }
            cpu.a[reg] = a;
        } else {
            EA e = get_ea(mode, reg, sz); uint32_t a = e.addr;
            for (int i = 0; i < 16; i++) if (mask & (1 << i)) {
                uint32_t v = i < 8 ? cpu.d[i] : cpu.a[i - 8];
                if (sz == 2) wr16(a, v); else wr32(a, v);
                a += sz;
            }
        }
    }
}

static void grp4(uint16_t op) {
    int mode = (op >> 3) & 7, reg = op & 7;
    if ((op & 0x1C0) == 0x1C0) { EA e = get_ea(mode, reg, 4); cpu.a[(op >> 9) & 7] = e.addr; return; } /* lea */
    if ((op & 0x1C0) == 0x180) { /* chk */
        EA e = get_ea(mode, reg, 2); int16_t b = ea_rd(&e, 2), v = cpu.d[(op >> 9) & 7];
        if (v < 0) { cpu.sr |= NF; exception(6); } else if (v > b) { cpu.sr &= ~NF; exception(6); }
        return;
    }
    switch (op) {
    case 0x4E70: cpu.cyc += 128; return;                    /* reset */
    case 0x4E71: return;                                     /* nop */
    case 0x4E72: { uint32_t v = fetch16(); m68k_set_sr(v); cpu.stopped = 1; return; }
    case 0x4E73: { uint32_t sr = pop16(); cpu.pc = pop32(); m68k_set_sr(sr); return; }
    case 0x4E75: cpu.pc = pop32(); return;
    case 0x4E76: if (cpu.sr & VF) exception(7); return;
    case 0x4E77: { uint32_t c = pop16(); cpu.sr = (cpu.sr & 0xFF00) | (c & 0x1F); cpu.pc = pop32(); return; }
    }
    if ((op & 0xFFF0) == 0x4E40) { exception(32 + (op & 15)); return; }
    if ((op & 0xFFF8) == 0x4E50) { /* link */
        int16_t d = fetch16(); push32(cpu.a[reg]); cpu.a[reg] = cpu.a[7]; cpu.a[7] += d; return;
    }
    if ((op & 0xFFF8) == 0x4E58) { cpu.a[7] = cpu.a[reg]; cpu.a[reg] = pop32(); return; }
    if ((op & 0xFFF8) == 0x4E60) { cpu.usp = cpu.a[reg]; return; }
    if ((op & 0xFFF8) == 0x4E68) { cpu.a[reg] = cpu.usp; return; }
    if ((op & 0xFFC0) == 0x4E80) { EA e = get_ea(mode, reg, 4); push32(cpu.pc); cpu.pc = e.addr; return; }
    if ((op & 0xFFC0) == 0x4EC0) { EA e = get_ea(mode, reg, 4); cpu.pc = e.addr; return; }
    if ((op & 0xFFF8) == 0x4840) { uint32_t v = cpu.d[reg]; v = (v >> 16) | (v << 16); cpu.d[reg] = v; setnz(v, 4); return; }
    if ((op & 0xFFC0) == 0x4840) { EA e = get_ea(mode, reg, 4); push32(e.addr); return; } /* pea */
    if ((op & 0xFFF8) == 0x4880) { uint32_t v = (uint16_t)(int8_t)cpu.d[reg]; cpu.d[reg] = (cpu.d[reg] & 0xFFFF0000) | v; setnz(v, 2); return; }
    if ((op & 0xFFF8) == 0x48C0) { uint32_t v = (int16_t)cpu.d[reg]; cpu.d[reg] = v; setnz(v, 4); return; }
    if ((op & 0xFB80) == 0x4880) { movem(op); return; }
    if ((op & 0xFFC0) == 0x40C0) { EA e = get_ea(mode, reg, 2); ea_wr(&e, 2, cpu.sr); return; }   /* move from sr */
    if ((op & 0xFFC0) == 0x44C0) { EA e = get_ea(mode, reg, 2); cpu.sr = (cpu.sr & 0xFF00) | (ea_rd(&e, 2) & 0x1F); return; }
    if ((op & 0xFFC0) == 0x46C0) { EA e = get_ea(mode, reg, 2); m68k_set_sr(ea_rd(&e, 2)); return; }
    if ((op & 0xFFC0) == 0x4800) { EA e = get_ea(mode, reg, 1); uint32_t d = ea_rd(&e, 1); ea_wr(&e, 1, bcd_sub(d, 0)); return; } /* nbcd */
    if ((op & 0xFFC0) == 0x4AC0) { EA e = get_ea(mode, reg, 1); uint32_t v = ea_rd(&e, 1); setnz(v, 1); ea_wr(&e, 1, v | 0x80); return; } /* tas */
    if (op == 0x4AFC) { illegal(op); return; }
    int szf = (op >> 6) & 3; if (szf == 3) { illegal(op); return; }
    int sz = SZ2[szf];
    EA e = get_ea(mode, reg, sz);
    switch ((op >> 8) & 0xF) {
    case 0x0: { uint32_t d = ea_rd(&e, sz); ea_wr(&e, sz, do_sub(d, 0, sz, !!(cpu.sr & XF), 1)); return; } /* negx */
    case 0x2: ea_wr(&e, sz, 0); cpu.sr = (cpu.sr & ~(NF | VF | CF)) | ZF; if (e.kind == 2) cpu.cyc += 4; return; /* clr */
    case 0x4: { uint32_t d = ea_rd(&e, sz); ea_wr(&e, sz, do_sub(d, 0, sz, 0, 1)); return; }
    case 0x6: { uint32_t v = ~ea_rd(&e, sz); setnz(v, sz); ea_wr(&e, sz, v); return; }
    case 0xA: setnz(ea_rd(&e, sz), sz); return;
    }
    illegal(op);
}

static void grp5(uint16_t op) {
    int mode = (op >> 3) & 7, reg = op & 7;
    if (((op >> 6) & 3) == 3) {
        int c = (op >> 8) & 15;
        if (mode == 1) { /* dbcc */
            int16_t disp = fetch16();
            if (!cond(c)) {
                uint16_t v = (cpu.d[reg] - 1) & 0xFFFF;
                cpu.d[reg] = (cpu.d[reg] & 0xFFFF0000) | v;
                if (v != 0xFFFF) cpu.pc = cpu.pc - 2 + disp;
            }
            return;
        }
        EA e = get_ea(mode, reg, 1); ea_wr(&e, 1, cond(c) ? 0xFF : 0); return;
    }
    int sz = SZ2[(op >> 6) & 3], q = (op >> 9) & 7; if (!q) q = 8;
    if (mode == 1) { cpu.a[reg] += (op & 0x100) ? -q : q; return; }
    EA e = get_ea(mode, reg, sz); uint32_t d = ea_rd(&e, sz);
    ea_wr(&e, sz, (op & 0x100) ? do_sub(q, d, sz, 0, 1) : do_add(q, d, sz, 0));
}

static void grp6(uint16_t op) {
    int c = (op >> 8) & 15; uint32_t base = cpu.pc; int32_t disp = (int8_t)(op & 0xFF);
    if (disp == 0) disp = (int16_t)fetch16();
    if (c == 1) { push32(cpu.pc); cpu.pc = base + disp; return; }
    if (cond(c)) cpu.pc = base + disp;
}

static void divu(uint16_t op, int sgn) {
    EA e = get_ea((op >> 3) & 7, op & 7, 2); uint32_t s = ea_rd(&e, 2); int r = (op >> 9) & 7;
    cpu.cyc += sgn ? 150 : 130;
    if (!s) { exception(5); return; }
    if (!sgn) {
        uint32_t q = cpu.d[r] / s, m = cpu.d[r] % s;
        if (q > 0xFFFF) { cpu.sr |= VF; cpu.sr &= ~CF; return; }
        cpu.d[r] = (m << 16) | q; setnz(q, 2);
    } else {
        int32_t dv = cpu.d[r], sv = (int16_t)s;
        int32_t q = dv / sv, m = dv % sv;
        if (q > 32767 || q < -32768) { cpu.sr |= VF; cpu.sr &= ~CF; return; }
        cpu.d[r] = ((uint32_t)(m & 0xFFFF) << 16) | (q & 0xFFFF); setnz(q, 2);
    }
}
static void mul(uint16_t op, int sgn) {
    EA e = get_ea((op >> 3) & 7, op & 7, 2); uint32_t s = ea_rd(&e, 2); int r = (op >> 9) & 7;
    cpu.cyc += 54;
    uint32_t v = sgn ? (uint32_t)((int32_t)(int16_t)s * (int32_t)(int16_t)cpu.d[r]) : s * (cpu.d[r] & 0xFFFF);
    cpu.d[r] = v; setnz(v, 4);
}

/* or(8)/and(C)/sub(9)/add(D)/cmp/eor(B) with Dn */
static void arith(uint16_t op) {
    int top = op >> 12, rx = (op >> 9) & 7, opm = (op >> 6) & 7, mode = (op >> 3) & 7, reg = op & 7;
    if (opm == 3 || opm == 7) { /* address forms / div / mul */
        if (top == 8) { divu(op, opm == 7); return; }
        if (top == 0xC) { mul(op, opm == 7); return; }
        int sz = opm == 3 ? 2 : 4; EA e = get_ea(mode, reg, sz); uint32_t s = (uint32_t)sx(ea_rd(&e, sz), sz);
        if (top == 9) cpu.a[rx] -= s; else if (top == 0xD) cpu.a[rx] += s;
        else if (top == 0xB) do_sub(s, cpu.a[rx], 4, 0, 0);
        return;
    }
    int sz = SZ2[opm & 3];
    if (opm >= 4) {
        if (mode <= 1 && top != 0xB) { /* addx/subx/abcd/sbcd/exg */
            if (top == 0xC) {
                if (opm == 4) { /* abcd */
                    if (mode == 0) { cpu.d[rx] = (cpu.d[rx] & ~0xFF) | bcd_add(cpu.d[reg] & 0xFF, cpu.d[rx] & 0xFF); }
                    else { cpu.a[reg] -= (reg == 7) ? 2 : 1; uint32_t s = rd8(cpu.a[reg]); cpu.a[rx] -= (rx == 7) ? 2 : 1; uint32_t d = rd8(cpu.a[rx]); wr8(cpu.a[rx], bcd_add(s, d)); }
                    return;
                }
                uint32_t t; /* exg */
                if (opm == 5 && mode == 0) { t = cpu.d[rx]; cpu.d[rx] = cpu.d[reg]; cpu.d[reg] = t; }
                else if (opm == 5 && mode == 1) { t = cpu.a[rx]; cpu.a[rx] = cpu.a[reg]; cpu.a[reg] = t; }
                else if (opm == 6 && mode == 1) { t = cpu.d[rx]; cpu.d[rx] = cpu.a[reg]; cpu.a[reg] = t; }
                else illegal(op);
                return;
            }
            if (top == 8) {
                if (opm == 4) { /* sbcd */
                    if (mode == 0) { cpu.d[rx] = (cpu.d[rx] & ~0xFF) | bcd_sub(cpu.d[reg] & 0xFF, cpu.d[rx] & 0xFF); }
                    else { cpu.a[reg] -= (reg == 7) ? 2 : 1; uint32_t s = rd8(cpu.a[reg]); cpu.a[rx] -= (rx == 7) ? 2 : 1; uint32_t d = rd8(cpu.a[rx]); wr8(cpu.a[rx], bcd_sub(s, d)); }
                    return;
                }
                illegal(op); return;
            }
            int x = !!(cpu.sr & XF);
            if (mode == 0) {
                uint32_t r = top == 0xD ? do_add(cpu.d[reg] & MASK[sz], cpu.d[rx] & MASK[sz], sz, x) : do_sub(cpu.d[reg] & MASK[sz], cpu.d[rx] & MASK[sz], sz, x, 1);
                cpu.d[rx] = (cpu.d[rx] & ~MASK[sz]) | r;
            } else {
                int st = (sz == 1 && 0) ? 2 : sz;
                cpu.a[reg] -= (reg == 7 && sz == 1) ? 2 : st; uint32_t s = sz == 1 ? rd8(cpu.a[reg]) : sz == 2 ? rd16(cpu.a[reg]) : rd32(cpu.a[reg]);
                cpu.a[rx] -= (rx == 7 && sz == 1) ? 2 : st; uint32_t d = sz == 1 ? rd8(cpu.a[rx]) : sz == 2 ? rd16(cpu.a[rx]) : rd32(cpu.a[rx]);
                uint32_t r = top == 0xD ? do_add(s, d, sz, x) : do_sub(s, d, sz, x, 1);
                if (sz == 1) wr8(cpu.a[rx], r); else if (sz == 2) wr16(cpu.a[rx], r); else wr32(cpu.a[rx], r);
            }
            return;
        }
        if (top == 0xB) {
            if (mode == 1) { /* cmpm */
                EA a = get_ea(3, reg, sz); uint32_t sv = ea_rd(&a, sz);
                EA b = get_ea(3, rx, sz); uint32_t dv = ea_rd(&b, sz);
                do_sub(sv, dv, sz, 0, 0); return;
            }
            EA e = get_ea(mode, reg, sz); uint32_t d = ea_rd(&e, sz); uint32_t r = d ^ cpu.d[rx]; setnz(r, sz); ea_wr(&e, sz, r); return; /* eor */
        }
        /* <ea> op Dn -> <ea> */
        EA e = get_ea(mode, reg, sz); uint32_t d = ea_rd(&e, sz), s = cpu.d[rx] & MASK[sz], r;
        switch (top) {
        case 8: r = d | s; setnz(r, sz); break;
        case 0xC: r = d & s; setnz(r, sz); break;
        case 9: r = do_sub(s, d, sz, 0, 1); break;
        default: r = do_add(s, d, sz, 0); break;
        }
        ea_wr(&e, sz, r);
        return;
    }
    EA e = get_ea(mode, reg, sz); uint32_t s = ea_rd(&e, sz), d = cpu.d[rx] & MASK[sz], r;
    switch (top) {
    case 8: r = d | s; setnz(r, sz); break;
    case 0xC: r = d & s; setnz(r, sz); break;
    case 9: r = do_sub(s, d, sz, 0, 1); break;
    case 0xB: do_sub(s, d, sz, 0, 0); return;
    default: r = do_add(s, d, sz, 0); break;
    }
    cpu.d[rx] = (cpu.d[rx] & ~MASK[sz]) | r;
}

static void grpE(uint16_t op) {
    int left = !!(op & 0x100);
    if (((op >> 6) & 3) == 3) { /* memory, 1 bit */
        int type = (op >> 9) & 3; EA e = get_ea((op >> 3) & 7, op & 7, 2);
        ea_wr(&e, 2, shift(type, left, ea_rd(&e, 2), 1, 2)); return;
    }
    int sz = SZ2[(op >> 6) & 3], type = (op >> 3) & 3, reg = op & 7, c = (op >> 9) & 7;
    int cnt = (op & 0x20) ? (cpu.d[c] & 63) : (c ? c : 8);
    uint32_t r = shift(type, left, cpu.d[reg], cnt, sz);
    cpu.d[reg] = (cpu.d[reg] & ~MASK[sz]) | r;
}

void m68k_irq(int level) { cpu.irq = level; }

int m68k_step(void) {
    uint32_t start = cpu.cyc;
    if (cpu.irq > ((cpu.sr >> 8) & 7) || cpu.irq == 7) {
        int lvl = cpu.irq; cpu.irq = 0; cpu.stopped = 0;
        uint32_t old = cpu.sr;
        m68k_set_sr((cpu.sr | 0x2000) & ~0x8000);
        cpu.sr = (cpu.sr & ~0x700) | (lvl << 8);
        push32(cpu.pc); push16(old);
        cpu.pc = rd32((24 + lvl) * 4);
        cpu.cyc += 44;
        irq_ack(lvl);
        return cpu.cyc - start;
    }
    if (cpu.stopped) { cpu.cyc += 4; return 4; }
    if (cpu.trace_pc) cpu.trace_pc(cpu.pc);
    uint16_t op = fetch16();
    switch (op >> 12) {
    case 0: grp0(op); break;
    case 1: case 2: case 3: grp_move(op); break;
    case 4: grp4(op); break;
    case 5: grp5(op); break;
    case 6: grp6(op); break;
    case 7: if (op & 0x100) illegal(op); else { uint32_t v = (int8_t)(op & 0xFF); cpu.d[(op >> 9) & 7] = v; setnz(v, 4); } break;
    case 8: case 9: case 0xB: case 0xC: case 0xD: arith(op); break;
    case 0xE: grpE(op); break;
    case 0xA: cpu.pc -= 2; exception(10); break;
    case 0xF: cpu.pc -= 2; exception(11); break;
    }
    return cpu.cyc - start;
}
