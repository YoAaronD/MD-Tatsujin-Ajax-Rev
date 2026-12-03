/* pcesim: headless PC Engine for testing ROM hacks.
   HuC6280 CPU, HuC6270 VDC (BG, sprites, raster/vblank IRQs, DMA), HuC6260 VCE, PSG (6 channels,
   register write log, audio), timer, joypad. Not cycle-exact: good for logic, screens, RAM and sound
   register traffic, not for timing-sensitive raster tricks. All state lives in one struct (save states). */
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>

#define LINES 263
#define CYC_LINE 455
#define FB_W 512
#define FB_H 256

typedef struct {
    /* CPU */
    uint8_t a, x, y, s, p; uint16_t pc;
    uint8_t mpr[8]; uint8_t speed_low;
    int64_t cyc;              /* high-speed cycles */
    int64_t timer_acc;
    uint8_t ram[0x2000];
    uint8_t io_buf;
    /* IRQ */
    uint8_t irq_mask, irq_pend;   /* bit0 IRQ2, bit1 VDC, bit2 timer */
    /* timer */
    uint8_t t_reload, t_cnt, t_on;
    /* joypad */
    uint8_t joy_sel, joy_clr; uint16_t pad; uint8_t region_jp; uint8_t pad6, pad6_ext;
    /* VDC */
    uint16_t vram[0x8000]; uint16_t reg[32]; uint8_t ar; uint8_t st;
    uint8_t wlatch; uint16_t rbuf; uint16_t sat[256];
    uint8_t satb_pending; int line; int yscroll; uint8_t byr_dirty;
    /* VCE */
    uint16_t cram[512]; uint16_t vce_addr; uint8_t vce_ctrl;
    /* PSG */
    uint8_t psel, pmain;
    struct { uint16_t freq; uint8_t ctrl, bal, noise, wave[32], widx, dda; double phase; uint32_t nlfsr; double nacc; } ch[6];
    uint8_t lfo_f, lfo_c;
    /* bookkeeping */
    uint64_t frame;
    int bad; uint16_t bad_pc; uint8_t bad_op;
} State;

static State S;
static uint8_t *ROM; static uint32_t ROMSZ;
static uint16_t FBUF[FB_W * FB_H]; static int fb_w = 256, fb_h = 224;

/* instrumentation (not in save states) */
static uint32_t *cov;          /* per physical ROM byte: logical addr+1 of last execution */
static uint32_t hits[65536];   /* per logical PC */
static uint32_t trace[65536]; static int trace_i;
static uint16_t bpc[16]; static int nbpc;
typedef struct { uint32_t frame; uint16_t pc; uint8_t a, x, y, bank; uint8_t mpr[8]; uint16_t line; } BLog;
static BLog blog[65536]; static int blog_n;
typedef struct { uint32_t frame; uint16_t cyc; uint8_t reg, val, ch; uint16_t pc; uint8_t bank; } PsgLog;
static PsgLog *plog; static int plog_n, plog_cap;
static int plog_on = 0;
typedef struct { uint32_t frame; uint16_t addr, pc; uint8_t val, bank; } WLog;
static WLog wlog[65536]; static int wlog_n; static uint16_t wlo = 1, whi = 0;
static WLog vlog[65536]; static int vlog_n; static uint16_t vlo = 1, vhi = 0;
/* audio */
#define SRATE 44100
static int16_t abuf[SRATE * 2 * 2]; static int an; static double atime;

/* ------------------------------------------------------------ VDC */
static const int incs[4] = {1, 32, 64, 128};
static void vdc_irq(int bit, int en) { if (!en) return; S.st |= bit; S.irq_pend |= 2; }

static void vdc_dma(void) {
    uint16_t src = S.reg[0x10], dst = S.reg[0x11]; int len = S.reg[0x12];
    int sd = (S.reg[0x0F] & 4) ? -1 : 1, dd = (S.reg[0x0F] & 8) ? -1 : 1;
    for (int i = 0; i <= len; i++) { S.vram[dst & 0x7FFF] = S.vram[src & 0x7FFF]; src += sd; dst += dd; }
    S.reg[0x10] = src; S.reg[0x11] = dst; S.reg[0x12] = 0xFFFF;
    vdc_irq(0x10, S.reg[0x0F] & 2);
}

static void vdc_w(int a, uint8_t v) {
    a &= 3;
    if (a == 0) { S.ar = v & 0x1F; return; }
    if (a == 1) return;
    int r = S.ar;
    if (r == 2) {
        if (a == 2) S.wlatch = v;
        else { uint16_t va = S.reg[0] & 0x7FFF; if (va >= vlo && va <= vhi && vlog_n < 65536) { WLog *e = &vlog[vlog_n++]; e->frame = (uint32_t)S.frame; e->addr = va; e->pc = S.pc; e->val = v; e->bank = S.mpr[S.pc >> 13]; } S.vram[va] = S.wlatch | v << 8; S.reg[0] += incs[(S.reg[5] >> 11) & 3]; }
        return;
    }
    if (a == 2) S.reg[r] = (S.reg[r] & 0xFF00) | v; else S.reg[r] = (S.reg[r] & 0x00FF) | v << 8;
    if (r == 1 && a == 3) S.rbuf = S.vram[S.reg[1] & 0x7FFF];
    if (r == 8) S.byr_dirty = 1;
    if (r == 0x12 && a == 3) vdc_dma();
    if (r == 0x13 && a == 3) S.satb_pending = 1;
}

static uint8_t vdc_r(int a) {
    a &= 3;
    if (a == 0) { uint8_t s = S.st; S.st &= 0x40; S.irq_pend &= ~2; return s; }
    if (a == 1) return 0;
    if (S.ar == 2) {
        if (a == 2) return S.rbuf & 0xFF;
        uint8_t h = S.rbuf >> 8; S.reg[1] += incs[(S.reg[5] >> 11) & 3]; S.rbuf = S.vram[S.reg[1] & 0x7FFF]; return h;
    }
    return 0;
}

static uint8_t linebuf_pri[FB_W];
static int dbg_layers = 3;   /* bit0 BG, bit1 sprites (debug rendering only) */
static void render_line(int ly) {
    if (ly < 0 || ly >= FB_H) return;
    uint16_t *out = FBUF + ly * FB_W;
    int w = fb_w;
    uint16_t bgc = S.cram[0];
    for (int x = 0; x < w; x++) { out[x] = bgc; linebuf_pri[x] = 0; }
    int cr = S.reg[5];
    if ((cr & 0x80) && (dbg_layers & 1)) {
        int mw = S.reg[9]; int tw = 32 << ((mw >> 4) & 3); if (tw > 128) tw = 128; int th = (mw & 0x40) ? 64 : 32;
        int y = S.yscroll & (th * 8 - 1), bx = S.reg[7] & 0x3FF;
        for (int x = 0; x < w; x++) {
            int px = (bx + x) & (tw * 8 - 1);
            uint16_t bat = S.vram[((y >> 3) * tw + (px >> 3)) & 0x7FFF];
            int t = bat & 0x7FF, pal = bat >> 12, r = y & 7;
            uint16_t w0 = S.vram[(t * 16 + r) & 0x7FFF], w1 = S.vram[(t * 16 + 8 + r) & 0x7FFF];
            int b = 7 - (px & 7);
            int c = ((w0 >> b) & 1) | ((w0 >> (b + 8)) & 1) << 1 | ((w1 >> b) & 1) << 2 | ((w1 >> (b + 8)) & 1) << 3;
            if (c) { out[x] = S.cram[pal * 16 + c]; linebuf_pri[x] = 1; }
        }
    }
    if ((cr & 0x40) && (dbg_layers & 2)) {
        /* draw from lowest priority (63) to highest (0) */
        int dy_line = ly + 64;
        static const int hs[4] = {16, 32, 64, 64};
        int count = 0; int list[64];
        for (int i = 0; i < 64 && count < 16; i++) {
            int sy = S.sat[i * 4] & 0x3FF, attr = S.sat[i * 4 + 3];
            int h = hs[(attr >> 12) & 3];
            if (dy_line >= sy && dy_line < sy + h) list[count++] = i;
        }
        for (int k = count - 1; k >= 0; k--) {
            int i = list[k];
            int sy = S.sat[i * 4] & 0x3FF, sx = (S.sat[i * 4 + 1] & 0x3FF) - 32;
            int pat = (S.sat[i * 4 + 2] >> 1) & 0x3FF, attr = S.sat[i * 4 + 3];
            int wdt = (attr & 0x100) ? 32 : 16, h = hs[(attr >> 12) & 3];
            int row = dy_line - sy; if (attr & 0x8000) row = h - 1 - row;
            int cy = row >> 4, ry = row & 15;
            if (wdt == 32) pat &= ~1;
            if (h == 32) pat &= ~2; else if (h == 64) pat &= ~6;
            for (int cx = 0; cx < wdt / 16; cx++) {
                int ccx = (attr & 0x800) ? (wdt / 16 - 1 - cx) : cx;
                int addr = ((pat + ccx + cy * 2) * 64) & 0x7FFF;
                uint16_t p0 = S.vram[addr + ry], p1 = S.vram[(addr + 16 + ry) & 0x7FFF], p2 = S.vram[(addr + 32 + ry) & 0x7FFF], p3 = S.vram[(addr + 48 + ry) & 0x7FFF];
                for (int px = 0; px < 16; px++) {
                    int b = (attr & 0x800) ? px : 15 - px;
                    int c = ((p0 >> b) & 1) | ((p1 >> b) & 1) << 1 | ((p2 >> b) & 1) << 2 | ((p3 >> b) & 1) << 3;
                    if (!c) continue;
                    int X = sx + cx * 16 + px; if (X < 0 || X >= w) continue;
                    if (!(attr & 0x80) && linebuf_pri[X]) continue;
                    out[X] = S.cram[256 + (attr & 15) * 16 + c];
                }
            }
        }
    }
}

/* ------------------------------------------------------------ PSG audio */
static double vol_tab[96];
static void psg_init_tabs(void) { for (int i = 0; i < 96; i++) vol_tab[i] = pow(10.0, -1.5 * i / 20.0); }

static void psg_gen(double upto) {
    /* generate samples until time 'upto' (seconds within current call stream) */
    while (atime < upto && an < SRATE * 2) {
        double l = 0, r = 0;
        for (int c = 0; c < 6; c++) {
            uint8_t ct = S.ch[c].ctrl;
            if (!(ct & 0x80)) continue;
            double v;
            if (c >= 4 && (S.ch[c].noise & 0x80)) {
                double f = 3579545.0 / 64.0 / (double)((~S.ch[c].noise & 0x1F) + 1) ;
                S.ch[c].nacc += f / SRATE;
                while (S.ch[c].nacc >= 1) { S.ch[c].nacc -= 1; uint32_t n = S.ch[c].nlfsr; n = (n >> 1) | (((n ^ (n >> 1)) & 1) << 17); if (!n) n = 1; S.ch[c].nlfsr = n; }
                v = (S.ch[c].nlfsr & 1) ? 15.5 : -15.5;
            } else if (ct & 0x40) {
                v = (S.ch[c].dda & 31) - 15.5;
            } else {
                int fr = S.ch[c].freq & 0xFFF; if (!fr) fr = 0x1000;
                double f = 3579545.0 / 32.0 / fr;
                S.ch[c].phase += f * 32.0 / SRATE;
                while (S.ch[c].phase >= 32) S.ch[c].phase -= 32;
                v = (S.ch[c].wave[(int)S.ch[c].phase & 31] & 31) - 15.5;
            }
            int cv = ct & 31;
            int al = (31 - cv) + 2 * (15 - (S.ch[c].bal >> 4)) + 2 * (15 - (S.pmain >> 4));
            int ar = (31 - cv) + 2 * (15 - (S.ch[c].bal & 15)) + 2 * (15 - (S.pmain & 15));
            if (al > 95) al = 95; if (ar > 95) ar = 95;
            if (cv == 0) continue;
            l += v * vol_tab[al]; r += v * vol_tab[ar];
        }
        l *= 480; r *= 480;
        if (l > 32767) l = 32767; if (l < -32768) l = -32768; if (r > 32767) r = 32767; if (r < -32768) r = -32768;
        abuf[an * 2] = (int16_t)l; abuf[an * 2 + 1] = (int16_t)r; an++;
        atime += 1.0 / SRATE;
    }
}

static double now_s(void) { return (double)S.cyc / 7159090.0; }
static double frame_t0;

static void psg_w(int a, uint8_t v) {
    a &= 15;
    if (plog_on) {
        if (plog_n >= plog_cap) { plog_cap = plog_cap ? plog_cap * 2 : 65536; plog = realloc(plog, plog_cap * sizeof(PsgLog)); }
        PsgLog *e = &plog[plog_n++]; e->frame = (uint32_t)S.frame; e->cyc = (uint16_t)(S.cyc % 60000); e->reg = a; e->val = v; e->ch = S.psel; e->pc = S.pc;
        e->bank = S.mpr[S.pc >> 13];
    }
    psg_gen(now_s() - frame_t0);
    int c = S.psel;
    switch (a) {
    case 0: S.psel = v & 7; break;
    case 1: S.pmain = v; break;
    case 2: if (c < 6) S.ch[c].freq = (S.ch[c].freq & 0xF00) | v; break;
    case 3: if (c < 6) S.ch[c].freq = (S.ch[c].freq & 0xFF) | (v & 15) << 8; break;
    case 4: if (c < 6) { if ((S.ch[c].ctrl & 0x40) && !(v & 0x40)) S.ch[c].widx = 0; if ((v & 0xC0) == 0x40) S.ch[c].widx = 0; S.ch[c].ctrl = v; } break;
    case 5: if (c < 6) S.ch[c].bal = v; break;
    case 6: if (c < 6) { if (S.ch[c].ctrl & 0x40) S.ch[c].dda = v & 31; else if (!(S.ch[c].ctrl & 0x80)) { S.ch[c].wave[S.ch[c].widx] = v & 31; S.ch[c].widx = (S.ch[c].widx + 1) & 31; } else { S.ch[c].wave[S.ch[c].widx] = v & 31; S.ch[c].widx = (S.ch[c].widx + 1) & 31; } } break;
    case 7: if (c < 6) S.ch[c].noise = v; break;
    case 8: S.lfo_f = v; break;
    case 9: S.lfo_c = v; break;
    }
}

/* ------------------------------------------------------------ memory */
static uint8_t io_r(uint16_t off) {
    if (off < 0x400) return vdc_r(off);
    if (off < 0x800) {
        int a = off & 7;
        if (a == 4) return S.cram[S.vce_addr & 511] & 0xFF;
        if (a == 5) { uint8_t v = (S.cram[S.vce_addr & 511] >> 8) | 0xFE; S.vce_addr++; return v; }
        return 0xFF;
    }
    if (off < 0xC00) return S.io_buf;
    if (off < 0x1000) return (S.io_buf & 0x80) | (S.t_cnt & 0x7F);
    if (off < 0x1400) {
        uint8_t n;
        if (S.joy_clr) n = 0;
        else if (S.pad6 && S.pad6_ext) n = S.joy_sel ? 0 : (~(S.pad >> 8)) & 15;   /* Avenue Pad 6: III IV V VI */
        else if (S.joy_sel) n = (~S.pad) & 15; /* bit0 Up, bit1 Right, bit2 Down, bit3 Left */
        else n = (~(S.pad >> 4)) & 15; /* I II SEL RUN */
        return n | 0x30 | (S.region_jp ? 0x40 : 0) | 0x80;
    }
    if (off < 0x1800) {
        int a = off & 3;
        if (a == 2) return (S.io_buf & 0xF8) | S.irq_mask;
        if (a == 3) return (S.io_buf & 0xF8) | ((S.irq_pend & 2) ? 2 : 0) | ((S.irq_pend & 4) ? 4 : 0) | (S.irq_pend & 1);
        return S.io_buf;
    }
    return 0xFF;
}

static void io_w(uint16_t off, uint8_t v) {
    if (off < 0x400) { vdc_w(off, v); return; }
    if (off < 0x800) {
        int a = off & 7;
        if (a == 0) S.vce_ctrl = v;
        else if (a == 2) S.vce_addr = (S.vce_addr & 0x100) | v;
        else if (a == 3) S.vce_addr = (S.vce_addr & 0xFF) | (v & 1) << 8;
        else if (a == 4) S.cram[S.vce_addr & 511] = (S.cram[S.vce_addr & 511] & 0x100) | v;
        else if (a == 5) { S.cram[S.vce_addr & 511] = (S.cram[S.vce_addr & 511] & 0xFF) | (v & 1) << 8; S.vce_addr = (S.vce_addr + 1) & 511; }
        return;
    }
    S.io_buf = v;
    if (off < 0xC00) { psg_w(off, v); return; }
    if (off < 0x1000) {
        if (!(off & 1)) S.t_reload = v & 0x7F;
        else { int on = v & 1; if (on && !S.t_on) { S.t_cnt = S.t_reload; S.timer_acc = 0; } S.t_on = on; }
        return;
    }
    if (off < 0x1400) { int clr = (v >> 1) & 1; if (clr && !S.joy_clr && S.pad6) S.pad6_ext ^= 1; S.joy_sel = v & 1; S.joy_clr = clr; return; }
    if (off < 0x1800) {
        int a = off & 3;
        if (a == 2) S.irq_mask = v & 7;
        else if (a == 3) S.irq_pend &= ~4;
    }
}

static inline uint8_t rd(uint16_t a) {
    uint8_t b = S.mpr[a >> 13]; uint16_t off = a & 0x1FFF;
    if (b < 0x80) {
        if (ROMSZ == 0x60000) return ROM[(b < 0x40 ? ((uint32_t)(b & 0x1F) << 13) : 0x40000 + ((uint32_t)(b & 0x0F) << 13)) | off];
        return ROM[((uint32_t)b << 13 | off) % ROMSZ];
    }
    if (b >= 0xF8 && b <= 0xFB) return S.ram[off];
    if (b == 0xFF) return io_r(off);
    return 0xFF;
}
static inline void wr(uint16_t a, uint8_t v) {
    uint8_t b = S.mpr[a >> 13]; uint16_t off = a & 0x1FFF;
    if (b >= 0xF8 && b <= 0xFB) {
        if (off >= wlo && off <= whi && wlog_n < 65536) { WLog *e = &wlog[wlog_n++]; e->frame = (uint32_t)S.frame; e->addr = off; e->pc = S.pc; e->val = v; e->bank = S.mpr[S.pc >> 13]; }
        S.ram[off] = v; return;
    }
    if (b == 0xFF) { io_w(off, v); return; }
}

/* ------------------------------------------------------------ CPU */
#define FC 0x01
#define FZ 0x02
#define FI 0x04
#define FD 0x08
#define FB 0x10
#define FT 0x20
#define FV 0x40
#define FN 0x80
#define ZP(a) (0x2000 | ((a) & 0xFF))
#define SETNZ(v) (S.p = (S.p & ~(FN | FZ)) | ((v) & 0x80) | (((v) & 0xFF) ? 0 : FZ))
static inline uint8_t fetch(void) { return rd(S.pc++); }
static inline uint16_t fetch16(void) { uint16_t l = fetch(); return l | fetch() << 8; }
static inline void push(uint8_t v) { wr(0x2100 | S.s, v); S.s--; }
static inline uint8_t pull(void) { S.s++; return rd(0x2100 | S.s); }
static inline uint16_t zpw(uint8_t z) { return rd(ZP(z)) | rd(ZP(z + 1)) << 8; }

static void do_irq(uint16_t vec) {
    push(S.pc >> 8); push(S.pc & 0xFF); push(S.p & ~FB);
    S.p = (S.p | FI) & ~(FD | FT);
    S.pc = rd(vec) | rd(vec + 1) << 8;
    S.cyc += 8;
}

static void adc(uint8_t m) {
    if (S.p & FD) {
        int c = S.p & FC;
        int lo = (S.a & 15) + (m & 15) + c, hi = (S.a >> 4) + (m >> 4);
        if (lo > 9) { lo += 6; hi++; }
        if (hi > 9) hi += 6;
        uint8_t r = (lo & 15) | (hi << 4);
        S.p = (S.p & ~FC) | (hi > 15 ? FC : 0);
        S.a = r; SETNZ(r); S.cyc++;
    } else {
        int r = S.a + m + (S.p & FC);
        S.p = (S.p & ~(FC | FV)) | (r > 255 ? FC : 0) | ((~(S.a ^ m) & (S.a ^ r) & 0x80) ? FV : 0);
        S.a = r; SETNZ(S.a);
    }
}
static void sbc(uint8_t m) {
    if (S.p & FD) {
        int c = 1 - (S.p & FC);
        int lo = (S.a & 15) - (m & 15) - c, hi = (S.a >> 4) - (m >> 4);
        if (lo < 0) { lo -= 6; hi--; }
        if (hi < 0) hi -= 6;
        uint8_t r = (lo & 15) | ((hi & 15) << 4);
        S.p = (S.p & ~FC) | (hi >= 0 ? FC : 0);
        S.a = r; SETNZ(r); S.cyc++;
    } else {
        int r = S.a - m - (1 - (S.p & FC));
        S.p = (S.p & ~(FC | FV)) | (r >= 0 ? FC : 0) | (((S.a ^ m) & (S.a ^ r) & 0x80) ? FV : 0);
        S.a = r; SETNZ(S.a);
    }
}
static void cmp(uint8_t r, uint8_t m) { int d = r - m; S.p = (S.p & ~FC) | (d >= 0 ? FC : 0); SETNZ(d); }

static int step(void) {
    uint16_t pc0 = S.pc;
    uint8_t bnk = S.mpr[pc0 >> 13];
    if (bnk < 0x80 && cov) { uint32_t ph = ROMSZ == 0x60000 ? ((bnk < 0x40 ? ((uint32_t)(bnk & 0x1F) << 13) : 0x40000 + ((uint32_t)(bnk & 0x0F) << 13)) | (pc0 & 0x1FFF)) : (((uint32_t)bnk << 13) | (pc0 & 0x1FFF)) % ROMSZ; cov[ph] = pc0 + 1; }
    hits[pc0]++;
    for (int i = 0; i < nbpc; i++) if (bpc[i] == pc0 && blog_n < 65536) { BLog *e = &blog[blog_n++]; e->frame = (uint32_t)S.frame; e->pc = pc0; e->a = S.a; e->x = S.x; e->y = S.y; e->bank = bnk; memcpy(e->mpr, S.mpr, 8); e->line = (uint16_t)S.line; }
    trace[trace_i++ & 65535] = pc0 | (uint32_t)bnk << 16 | (uint32_t)S.s << 24;
    uint8_t op = fetch();
    int tflag = S.p & FT; S.p &= ~FT;
    uint16_t ea = 0; uint8_t m; int c = 2;
    /* addressing mode helpers */
#define IMM() (ea = S.pc++, 0)
#define ZPA() (ea = ZP(fetch()), c = 4)
#define ZPX() (ea = ZP(fetch() + S.x), c = 4)
#define ZPY() (ea = ZP(fetch() + S.y), c = 4)
#define ABS() (ea = fetch16(), c = 5)
#define ABX() (ea = fetch16() + S.x, c = 5)
#define ABY() (ea = fetch16() + S.y, c = 5)
#define IZX() (ea = zpw(fetch() + S.x), c = 7)
#define IZY() (ea = zpw(fetch()) + S.y, c = 7)
#define IZP() (ea = zpw(fetch()), c = 7)
    /* group: ALU ops cc=01 */
    if (op != 0x89 && ((op & 3) == 1 || ((op & 0x1F) == 0x12))) {
        int mode = (op >> 2) & 7;
        if ((op & 0x1F) == 0x12) IZP();
        else switch (mode) {
            case 0: IZX(); break; case 1: ZPA(); break; case 2: IMM(); c = 2; break; case 3: ABS(); break;
            case 4: IZY(); break; case 5: ZPX(); break; case 6: ABY(); break; case 7: ABX(); break; }
        int alu = op >> 5;
        if (alu == 4) { wr(ea, S.a); S.cyc += c; return 0; }
        m = rd(ea);
        uint8_t sa = S.a;
        if (tflag && (alu == 0 || alu == 1 || alu == 2 || alu == 3)) { S.a = rd(ZP(S.x)); c += 3; }
        switch (alu) {
            case 0: S.a |= m; SETNZ(S.a); break; case 1: S.a &= m; SETNZ(S.a); break;
            case 2: S.a ^= m; SETNZ(S.a); break; case 3: adc(m); break;
            case 5: S.a = m; SETNZ(m); break; case 6: cmp(S.a, m); break; case 7: sbc(m); break;
        }
        if (tflag && alu <= 3) { wr(ZP(S.x), S.a); S.a = sa; }
        S.cyc += c; return 0;
    }
    switch (op) {
    /* shifts / rmw */
#define RMW(body) { m = rd(ea); body; wr(ea, m); SETNZ(m); c += 2; break; }
    case 0x06: ZPA(); RMW(S.p = (S.p & ~FC) | (m >> 7); m <<= 1)
    case 0x16: ZPX(); RMW(S.p = (S.p & ~FC) | (m >> 7); m <<= 1)
    case 0x0E: ABS(); RMW(S.p = (S.p & ~FC) | (m >> 7); m <<= 1)
    case 0x1E: ABX(); RMW(S.p = (S.p & ~FC) | (m >> 7); m <<= 1)
    case 0x26: ZPA(); RMW({int o = S.p & FC; S.p = (S.p & ~FC) | (m >> 7); m = m << 1 | o;})
    case 0x36: ZPX(); RMW({int o = S.p & FC; S.p = (S.p & ~FC) | (m >> 7); m = m << 1 | o;})
    case 0x2E: ABS(); RMW({int o = S.p & FC; S.p = (S.p & ~FC) | (m >> 7); m = m << 1 | o;})
    case 0x3E: ABX(); RMW({int o = S.p & FC; S.p = (S.p & ~FC) | (m >> 7); m = m << 1 | o;})
    case 0x46: ZPA(); RMW(S.p = (S.p & ~FC) | (m & 1); m >>= 1)
    case 0x56: ZPX(); RMW(S.p = (S.p & ~FC) | (m & 1); m >>= 1)
    case 0x4E: ABS(); RMW(S.p = (S.p & ~FC) | (m & 1); m >>= 1)
    case 0x5E: ABX(); RMW(S.p = (S.p & ~FC) | (m & 1); m >>= 1)
    case 0x66: ZPA(); RMW({int o = S.p & FC; S.p = (S.p & ~FC) | (m & 1); m = m >> 1 | o << 7;})
    case 0x76: ZPX(); RMW({int o = S.p & FC; S.p = (S.p & ~FC) | (m & 1); m = m >> 1 | o << 7;})
    case 0x6E: ABS(); RMW({int o = S.p & FC; S.p = (S.p & ~FC) | (m & 1); m = m >> 1 | o << 7;})
    case 0x7E: ABX(); RMW({int o = S.p & FC; S.p = (S.p & ~FC) | (m & 1); m = m >> 1 | o << 7;})
    case 0xC6: ZPA(); RMW(m--) case 0xD6: ZPX(); RMW(m--) case 0xCE: ABS(); RMW(m--) case 0xDE: ABX(); RMW(m--)
    case 0xE6: ZPA(); RMW(m++) case 0xF6: ZPX(); RMW(m++) case 0xEE: ABS(); RMW(m++) case 0xFE: ABX(); RMW(m++)
    case 0x0A: S.p = (S.p & ~FC) | (S.a >> 7); S.a <<= 1; SETNZ(S.a); break;
    case 0x2A: { int o = S.p & FC; S.p = (S.p & ~FC) | (S.a >> 7); S.a = S.a << 1 | o; SETNZ(S.a); break; }
    case 0x4A: S.p = (S.p & ~FC) | (S.a & 1); S.a >>= 1; SETNZ(S.a); break;
    case 0x6A: { int o = S.p & FC; S.p = (S.p & ~FC) | (S.a & 1); S.a = S.a >> 1 | o << 7; SETNZ(S.a); break; }
    case 0x1A: S.a++; SETNZ(S.a); break;
    case 0x3A: S.a--; SETNZ(S.a); break;
    /* RMB/SMB/BBR/BBS */
    case 0x07: case 0x17: case 0x27: case 0x37: case 0x47: case 0x57: case 0x67: case 0x77:
        ZPA(); m = rd(ea); m &= ~(1 << (op >> 4)); wr(ea, m); c = 7; break;
    case 0x87: case 0x97: case 0xA7: case 0xB7: case 0xC7: case 0xD7: case 0xE7: case 0xF7:
        ZPA(); m = rd(ea); m |= 1 << ((op >> 4) & 7); wr(ea, m); c = 7; break;
    case 0x0F: case 0x1F: case 0x2F: case 0x3F: case 0x4F: case 0x5F: case 0x6F: case 0x7F:
    case 0x8F: case 0x9F: case 0xAF: case 0xBF: case 0xCF: case 0xDF: case 0xEF: case 0xFF: {
        uint8_t z = fetch(); int8_t r = (int8_t)fetch(); m = rd(ZP(z)); c = 6;
        int bit = (m >> ((op >> 4) & 7)) & 1;
        if ((op & 0x80) ? bit : !bit) { S.pc += r; c += 2; }
        break; }
    /* branches */
#define BR(cond) { int8_t r = (int8_t)fetch(); if (cond) { S.pc += r; c = 4; } else c = 2; break; }
    case 0x10: BR(!(S.p & FN)) case 0x30: BR(S.p & FN) case 0x50: BR(!(S.p & FV)) case 0x70: BR(S.p & FV)
    case 0x90: BR(!(S.p & FC)) case 0xB0: BR(S.p & FC) case 0xD0: BR(!(S.p & FZ)) case 0xF0: BR(S.p & FZ)
    case 0x80: BR(1)
    case 0x44: { int8_t r = (int8_t)fetch(); uint16_t ret = S.pc - 1; push(ret >> 8); push(ret & 0xFF); S.pc += r; c = 8; break; }
    case 0x20: { uint16_t t = fetch16(); uint16_t ret = S.pc - 1; push(ret >> 8); push(ret & 0xFF); S.pc = t; c = 7; break; }
    case 0x60: { uint16_t l = pull(); S.pc = (l | pull() << 8) + 1; c = 7; break; }
    case 0x40: { S.p = pull(); uint16_t l = pull(); S.pc = l | pull() << 8; c = 7; break; }
    case 0x00: { S.pc++; push(S.pc >> 8); push(S.pc & 0xFF); push(S.p | FB); S.p = (S.p | FI) & ~(FD | FT); S.pc = rd(0xFFF6) | rd(0xFFF7) << 8; c = 8; break; }
    case 0x4C: S.pc = fetch16(); c = 4; break;
    case 0x6C: { uint16_t a = fetch16(); S.pc = rd(a) | rd(a + 1) << 8; c = 7; break; }
    case 0x7C: { uint16_t a = fetch16() + S.x; S.pc = rd(a) | rd(a + 1) << 8; c = 7; break; }
    /* stack/flags/transfers */
    case 0x08: push(S.p | FB); c = 3; break;
    case 0x28: S.p = pull(); c = 4; tflag = 0; break;
    case 0x48: push(S.a); c = 3; break; case 0x68: S.a = pull(); SETNZ(S.a); c = 4; break;
    case 0xDA: push(S.x); c = 3; break; case 0xFA: S.x = pull(); SETNZ(S.x); c = 4; break;
    case 0x5A: push(S.y); c = 3; break; case 0x7A: S.y = pull(); SETNZ(S.y); c = 4; break;
    case 0x18: S.p &= ~FC; break; case 0x38: S.p |= FC; break; case 0x58: S.p &= ~FI; break; case 0x78: S.p |= FI; break;
    case 0xB8: S.p &= ~FV; break; case 0xD8: S.p &= ~FD; break; case 0xF8: S.p |= FD; break;
    case 0xF4: S.p |= FT; S.cyc += 2; return 0;
    case 0xAA: S.x = S.a; SETNZ(S.x); break; case 0xA8: S.y = S.a; SETNZ(S.y); break;
    case 0x8A: S.a = S.x; SETNZ(S.a); break; case 0x98: S.a = S.y; SETNZ(S.a); break;
    case 0xBA: S.x = S.s; SETNZ(S.x); break; case 0x9A: S.s = S.x; break;
    case 0xE8: S.x++; SETNZ(S.x); break; case 0xCA: S.x--; SETNZ(S.x); break;
    case 0xC8: S.y++; SETNZ(S.y); break; case 0x88: S.y--; SETNZ(S.y); break;
    case 0x22: { uint8_t t = S.a; S.a = S.x; S.x = t; c = 3; break; }
    case 0x42: { uint8_t t = S.a; S.a = S.y; S.y = t; c = 3; break; }
    case 0x02: { uint8_t t = S.x; S.x = S.y; S.y = t; c = 3; break; }
    case 0x62: S.a = 0; break; case 0x82: S.x = 0; break; case 0xC2: S.y = 0; break;
    case 0x54: S.speed_low = 1; c = 3; break; case 0xD4: S.speed_low = 0; c = 3; break;
    case 0xEA: break;
    case 0x53: { uint8_t mk = fetch(); for (int i = 0; i < 8; i++) if (mk & (1 << i)) S.mpr[i] = S.a; c = 5; break; }
    case 0x43: { uint8_t mk = fetch(); for (int i = 0; i < 8; i++) if (mk & (1 << i)) { S.a = S.mpr[i]; break; } c = 4; break; }
    case 0x03: { uint8_t v = fetch(); vdc_w(0, v); c = 4; break; }
    case 0x13: { uint8_t v = fetch(); vdc_w(2, v); c = 4; break; }
    case 0x23: { uint8_t v = fetch(); vdc_w(3, v); c = 4; break; }
    /* loads/stores */
    case 0xA2: S.x = fetch(); SETNZ(S.x); break; case 0xA6: ZPA(); S.x = rd(ea); SETNZ(S.x); break;
    case 0xB6: ZPY(); S.x = rd(ea); SETNZ(S.x); break; case 0xAE: ABS(); S.x = rd(ea); SETNZ(S.x); break;
    case 0xBE: ABY(); S.x = rd(ea); SETNZ(S.x); break;
    case 0xA0: S.y = fetch(); SETNZ(S.y); break; case 0xA4: ZPA(); S.y = rd(ea); SETNZ(S.y); break;
    case 0xB4: ZPX(); S.y = rd(ea); SETNZ(S.y); break; case 0xAC: ABS(); S.y = rd(ea); SETNZ(S.y); break;
    case 0xBC: ABX(); S.y = rd(ea); SETNZ(S.y); break;
    case 0x86: ZPA(); wr(ea, S.x); break; case 0x96: ZPY(); wr(ea, S.x); break; case 0x8E: ABS(); wr(ea, S.x); break;
    case 0x84: ZPA(); wr(ea, S.y); break; case 0x94: ZPX(); wr(ea, S.y); break; case 0x8C: ABS(); wr(ea, S.y); break;
    case 0x64: ZPA(); wr(ea, 0); break; case 0x74: ZPX(); wr(ea, 0); break;
    case 0x9C: ABS(); wr(ea, 0); break; case 0x9E: ABX(); wr(ea, 0); break;
    case 0xE0: cmp(S.x, fetch()); break; case 0xE4: ZPA(); cmp(S.x, rd(ea)); break; case 0xEC: ABS(); cmp(S.x, rd(ea)); break;
    case 0xC0: cmp(S.y, fetch()); break; case 0xC4: ZPA(); cmp(S.y, rd(ea)); break; case 0xCC: ABS(); cmp(S.y, rd(ea)); break;
    /* BIT/TSB/TRB/TST */
#define BITF(m) S.p = (S.p & ~(FN | FV | FZ)) | ((m) & 0xC0) | ((S.a & (m)) ? 0 : FZ)
    case 0x89: m = fetch(); BITF(m); break;
    case 0x24: ZPA(); m = rd(ea); BITF(m); break; case 0x34: ZPX(); m = rd(ea); BITF(m); break;
    case 0x2C: ABS(); m = rd(ea); BITF(m); break; case 0x3C: ABX(); m = rd(ea); BITF(m); break;
    case 0x04: ZPA(); goto tsb; case 0x0C: ABS(); tsb: m = rd(ea); BITF(m); wr(ea, m | S.a); c += 2; break;
    case 0x14: ZPA(); goto trb; case 0x1C: ABS(); trb: m = rd(ea); BITF(m); wr(ea, m & ~S.a); c += 2; break;
    case 0x83: case 0x93: case 0xA3: case 0xB3: {
        uint8_t im = fetch();
        if (op == 0x83) ZPA(); else if (op == 0xA3) ZPX(); else if (op == 0x93) ABS(); else ABX();
        m = rd(ea); S.p = (S.p & ~(FN | FV | FZ)) | (m & 0xC0) | ((im & m) ? 0 : FZ); c += 3; break; }
    /* block transfers */
    case 0x73: case 0xC3: case 0xD3: case 0xE3: case 0xF3: {
        uint16_t src = fetch16(), dst = fetch16(), len = fetch16(); uint32_t n = len ? len : 65536;
        int alt = 0;
        for (uint32_t i = 0; i < n; i++) {
            uint8_t v = rd(src); wr(dst, v);
            switch (op) {
            case 0x73: src++; dst++; break; case 0xC3: src--; dst--; break;
            case 0xD3: src++; break; case 0xE3: src++; dst += alt ? -1 : 1; alt ^= 1; break;
            case 0xF3: dst++; src += alt ? -1 : 1; alt ^= 1; break; }
        }
        c = 17 + 6 * n; break; }
    default:
        /* unused opcodes are NOPs on the HuC6280 */
        break;
    }
    S.cyc += c * (S.speed_low ? 4 : 1);
    (void)pc0;
    return 0;
}

static void tick_timer(int64_t dc) {
    if (!S.t_on) return;
    S.timer_acc += dc;
    while (S.timer_acc >= 1024) {
        S.timer_acc -= 1024;
        if (S.t_cnt == 0) { S.t_cnt = S.t_reload; S.irq_pend |= 4; } else S.t_cnt--;
    }
}

static void run_until(int64_t target) {
    while (S.cyc < target) {
        if (!(S.p & FI)) {
            uint8_t pend = S.irq_pend & ~S.irq_mask;
            if (pend & 4) { do_irq(0xFFFA); continue; }
            if (pend & 2) { do_irq(0xFFF8); continue; }
            if (pend & 1) { do_irq(0xFFF6); continue; }
        }
        int64_t c0 = S.cyc;
        step();
        tick_timer(S.cyc - c0);
    }
}

/* ------------------------------------------------------------ API */
void pce_load(const uint8_t *d, int n) {
    if (n % 0x2000 == 512) { d += 512; n -= 512; }
    free(ROM); ROM = malloc(n); memcpy(ROM, d, n); ROMSZ = n;
    free(cov); cov = calloc(ROMSZ, 4);
    psg_init_tabs();
}
void pce_reset(void) {
    uint8_t jp = S.region_jp;
    memset(&S, 0, sizeof S);
    S.region_jp = jp;
    for (int i = 0; i < 8; i++) S.mpr[i] = 0; S.mpr[7] = 0;
    S.p = FI; S.s = 0xFF;
    for (int i = 0; i < 512; i++) S.cram[i] = 0;
    for (int c = 0; c < 6; c++) S.ch[c].nlfsr = 1;
    S.pc = rd(0xFFFE) | rd(0xFFFF) << 8;
    S.reg[0x0B] = 0x1F; S.reg[0x0D] = 0xEF; S.reg[0x0A] = 0x0202; S.reg[0x0C] = 0x0F02;
}
void pce_set_region(int jp) { S.region_jp = jp; }

void pce_frame(void) {
    an = 0; atime = 0; frame_t0 = now_s();
    int vpr = S.reg[0x0C], vdw = (S.reg[0x0D] & 0x1FF) + 1;
    (void)vpr;
    int hdw = ((S.reg[0x0B] & 0x7F) + 1) * 8; if (hdw > FB_W) hdw = FB_W;
    fb_w = hdw; fb_h = vdw > FB_H ? FB_H : vdw;
    int64_t base = S.cyc;
    for (int line = 0; line < LINES; line++) {
        S.line = line;
        int rc = line + 64;
        if ((S.reg[6] & 0x3FF) == rc) vdc_irq(0x04, S.reg[5] & 0x04);
        if (line == 0) { S.yscroll = S.reg[8]; S.byr_dirty = 0; }
        else { S.yscroll++; if (S.byr_dirty) { S.yscroll = S.reg[8] + 1; S.byr_dirty = 0; } }
        /* run the first part of the line, then draw (so raster IRQ handlers take effect) */
        run_until(base + (int64_t)line * CYC_LINE + 60);
        if (line < vdw) render_line(line);
        if (line == vdw) {
            if (S.satb_pending || (S.reg[0x0F] & 0x10)) {
                for (int i = 0; i < 256; i++) S.sat[i] = S.vram[(S.reg[0x13] + i) & 0x7FFF];
                S.satb_pending = 0; vdc_irq(0x08, S.reg[0x0F] & 1);
            }
            vdc_irq(0x20, S.reg[5] & 0x08);
        }
        run_until(base + (int64_t)(line + 1) * CYC_LINE);
        if (S.bad) break;
    }
    psg_gen(now_s() - frame_t0);
    S.frame++;
}

/* accessors */
uint8_t *pce_ram(void) { return S.ram; }
uint16_t *pce_vram(void) { return S.vram; }
uint16_t *pce_cram(void) { return S.cram; }
uint16_t *pce_sat(void) { return S.sat; }
uint16_t *pce_regs(void) { return S.reg; }
uint16_t *pce_fb(void) { return FBUF; }
int pce_fb_w(void) { return fb_w; }
int pce_fb_h(void) { return fb_h; }
void pce_set_layers(int l) { dbg_layers = l; }
void pce_set_pad(int p) { S.pad = p; }
void pce_set_pad_type(int six) { S.pad6 = six; S.pad6_ext = 0; }
uint8_t *pce_rom(void) { return ROM; }
uint32_t *pce_trace(int *i) { *i = trace_i; return trace; }
void pce_bp_set(int i, int pc) { bpc[i] = pc; if (i + 1 > nbpc) nbpc = i + 1; }
void pce_bp_clear(void) { nbpc = 0; blog_n = 0; }
int pce_blog_n(void) { return blog_n; }
BLog *pce_blog(void) { return blog; }
void pce_blog_reset(void) { blog_n = 0; }
int pce_state_size(void) { return sizeof S; }
void pce_save(uint8_t *d) { memcpy(d, &S, sizeof S); }
void pce_load_state(const uint8_t *d) { memcpy(&S, d, sizeof S); }
uint32_t *pce_cov(void) { return cov; }
uint32_t *pce_hits(void) { return hits; }
void pce_clear_hits(void) { memset(hits, 0, sizeof hits); }
uint8_t pce_read(int a) { return rd(a); }
void pce_write(int a, int v) { wr(a, v); }
void pce_cpu(int *out) { out[0] = S.a; out[1] = S.x; out[2] = S.y; out[3] = S.s; out[4] = S.p; out[5] = S.pc; for (int i = 0; i < 8; i++) out[6 + i] = S.mpr[i]; out[14] = S.speed_low; out[15] = (int)S.frame; }
void pce_plog_enable(int on) { plog_on = on; if (!on) plog_n = 0; }
int pce_plog_n(void) { return plog_n; }
PsgLog *pce_plog(void) { return plog; }
void pce_plog_clear(void) { plog_n = 0; }
void pce_vlog_set(int lo, int hi) { vlo = lo; vhi = hi; vlog_n = 0; }
int pce_vlog_n(void) { return vlog_n; }
WLog *pce_vlog(void) { return vlog; }
int pce_wlog_n(void) { return wlog_n; }
WLog *pce_wlog(void) { return wlog; }
void pce_wlog_set(int lo, int hi) { wlo = lo; whi = hi; wlog_n = 0; }
int16_t *pce_audio(void) { return abuf; }
int pce_audio_n(void) { return an; }
uint8_t *pce_psg_state(void) { return (uint8_t *)S.ch; }
int pce_psg_ch_size(void) { return sizeof S.ch[0]; }
int pce_psg_main(void) { return S.pmain; }
