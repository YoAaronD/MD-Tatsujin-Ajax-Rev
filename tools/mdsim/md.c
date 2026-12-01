/* mdsim: headless Mega Drive. Memory map, I/O, VDP, frame loop, ctypes API. */
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include "m68k.h"

#define LINES 262
#define CYC_PER_LINE 488

typedef struct {
    uint8_t ram[0x10000];
    uint8_t vram[0x10000];
    uint16_t cram[64];
    uint16_t vsram[40];
    uint8_t reg[32];
    uint8_t z80ram[0x2000];
    int pending; uint32_t code, addr;
    int line, vint_pending, hint_pending, hcounter, status_vblank, frame;
    uint32_t dma_fill;
    int z80_busreq, z80_reset;
    uint8_t io_data[3], io_ctrl[3];
    uint8_t pad[2];
    uint8_t version;
    uint32_t brk_hits[16];
} MD;

static MD md;
static uint8_t *rom; static uint32_t rom_len;
static uint8_t fb[320 * 224 * 3];
static uint32_t brk_pc[16]; static int nbrk;
extern void z80_hook_write(uint32_t a, uint32_t v);
extern uint32_t z80_hook_read(uint32_t a);

/* ---------------- VDP ---------------- */
#define R(n) md.reg[n]
static inline uint16_t vram16(uint32_t a) { a &= 0xFFFE; return (md.vram[a] << 8) | md.vram[a + 1]; }
uint32_t vram_touch[2048];   /* per 32-byte tile: number of writes (debug; not saved in states) */
static void vram_w16(uint32_t a, uint32_t v) {
    a &= 0xFFFF; vram_touch[a >> 5]++;
    md.vram[a] = v >> 8; md.vram[a ^ 1] = v & 0xFF;
}
static void vdp_write_target(uint32_t v) {
    switch (md.code & 0xF) {
    case 1: vram_w16(md.addr, v); break;
    case 3: md.cram[(md.addr >> 1) & 63] = v & 0xEEE; break;
    case 5: if (((md.addr >> 1) & 63) < 40) md.vsram[(md.addr >> 1) & 63] = v & 0x7FF; break;
    }
    md.addr = (md.addr + R(15)) & 0xFFFF;
}
uint8_t md_cov[0x400000]; int md_cov_kind = 0;   /* ROM read coverage (debug): 1 CPU, 2 DMA, 4 Z80; 0 = off */
static void vdp_dma(void) {
    uint32_t len = R(19) | (R(20) << 8); if (!len) len = 0x10000;
    int mode = R(23) >> 6;
    if (mode < 2) { /* 68k -> VDP */
        uint32_t src = ((R(21) | (R(22) << 8) | ((R(23) & 0x7F) << 16)) << 1);
        int ck = md_cov_kind; if (ck) md_cov_kind = 2;
        for (uint32_t i = 0; i < len; i++) {
            uint32_t v = bus_read16(src & 0xFFFFFE);
            vdp_write_target(v);
            src = (src & 0xFE0000) | ((src + 2) & 0x1FFFF);
        }
        md_cov_kind = ck;
        uint32_t s = src >> 1; R(21) = s; R(22) = s >> 8;
        R(19) = R(20) = 0;
        cpu.cyc += len / 2;
    } else if (mode == 2) {
        md.dma_fill = 1; /* happens on next data write */
    } else { /* VRAM copy */
        uint32_t src = R(21) | (R(22) << 8);
        for (uint32_t i = 0; i < len; i++) {
            md.vram[md.addr ^ 1] = md.vram[src ^ 1]; vram_touch[md.addr >> 5]++;
            src = (src + 1) & 0xFFFF; md.addr = (md.addr + R(15)) & 0xFFFF;
        }
        R(19) = R(20) = 0;
    }
}
static void vdp_ctrl(uint32_t v) {
    if (!md.pending) {
        if ((v & 0xC000) == 0x8000) {
            int r = (v >> 8) & 0x1F;
            if (r < 24) R(r) = v & 0xFF;
            md.code = 0;
            if (r <= 1) {   /* enabling an interrupt with its flag pending fires it */
                if (md.vint_pending && (R(1) & 0x20)) m68k_irq(6);
                else if (md.hint_pending && (R(0) & 0x10)) m68k_irq(4);
                else m68k_irq(0);
            }
            return;
        }
        md.code = (md.code & 0x3C) | (v >> 14);
        md.addr = (md.addr & 0xC000) | (v & 0x3FFF);
        md.pending = 1;
        return;
    }
    md.pending = 0;
    md.addr = (md.addr & 0x3FFF) | ((v & 3) << 14);
    md.code = (md.code & 3) | ((v >> 2) & 0x3C);
    if ((md.code & 0x20) && (R(1) & 0x10)) vdp_dma();
}
static void vdp_data_w(uint32_t v) {
    md.pending = 0;
    if (md.dma_fill) {
        md.dma_fill = 0;
        uint32_t len = R(19) | (R(20) << 8); if (!len) len = 0x10000;
        vdp_write_target(v);
        for (uint32_t i = 0; i < len; i++) { md.vram[md.addr ^ 1] = v >> 8; vram_touch[md.addr >> 5]++; md.addr = (md.addr + R(15)) & 0xFFFF; }
        R(19) = R(20) = 0;
        return;
    }
    vdp_write_target(v);
}
static uint32_t vdp_data_r(void) {
    uint32_t v = 0;
    md.pending = 0;
    switch (md.code & 0xF) {
    case 0: v = vram16(md.addr); break;
    case 8: v = md.cram[(md.addr >> 1) & 63]; break;
    case 4: v = md.vsram[((md.addr >> 1) & 63) % 40]; break;
    }
    md.addr = (md.addr + R(15)) & 0xFFFF;
    return v;
}
static uint32_t vdp_status(void) {
    md.pending = 0;
    uint32_t s = 0x3400 | 0x200;
    if (md.status_vblank || !(R(1) & 0x40)) s |= 8;
    if (md.vint_pending) s |= 0x80;
    if (md.hcounter > 400) s |= 4;
    return s;
}
static uint32_t vdp_hv(void) {
    int v = md.line; if (v > 0xEA) v -= 6;
    int h = (md.hcounter * 0xB6 / CYC_PER_LINE) & 0xFF;
    return ((v & 0xFF) << 8) | h;
}

/* ---------------- I/O ---------------- */
static uint32_t pad_read(int port) {
    uint8_t p = md.pad[port];                    /* bits: U D L R A B C S, 1 = pressed */
    uint8_t th = (md.io_ctrl[port] & 0x40) ? (md.io_data[port] & 0x40) : 0x40;
    uint8_t v;
    if (th) v = 0x40 | (~((p & 0x0F) | ((p >> 5) & 1) << 4 | ((p >> 6) & 1) << 5) & 0x3F);
    else    v = (~((p & 0x03) | ((p >> 4) & 1) << 4 | ((p >> 7) & 1) << 5) & 0x33);
    return (md.io_data[port] & 0x80) | v;
}
static uint32_t io_read8(uint32_t a) {
    switch (a & 0x1F) {
    case 0x01: return md.version;
    case 0x03: return pad_read(0);
    case 0x05: return pad_read(1);
    case 0x07: return 0x7F;
    case 0x09: return md.io_ctrl[0];
    case 0x0B: return md.io_ctrl[1];
    case 0x0D: return md.io_ctrl[2];
    }
    return 0;
}
static void io_write8(uint32_t a, uint32_t v) {
    switch (a & 0x1F) {
    case 0x03: md.io_data[0] = v; break;
    case 0x05: md.io_data[1] = v; break;
    case 0x07: md.io_data[2] = v; break;
    case 0x09: md.io_ctrl[0] = v; break;
    case 0x0B: md.io_ctrl[1] = v; break;
    case 0x0D: md.io_ctrl[2] = v; break;
    }
}

/* ---------------- bus ---------------- */
uint32_t __attribute__((weak)) z80_hook_read(uint32_t a) { return a < 0xA02000 ? md.z80ram[a & 0x1FFF] : (a >= 0xA04000 && a < 0xA04004 ? 0 : 0xFF); }
void __attribute__((weak)) z80_hook_write(uint32_t a, uint32_t v) { if (a < 0xA02000) md.z80ram[a & 0x1FFF] = v; }
uint8_t *md_z80ram(void) { return md.z80ram; }
int md_z80_busreq(void) { return md.z80_busreq; }
int md_z80_reset(void) { return md.z80_reset; }

uint8_t *md_cov_ptr(void) { return md_cov; }
void md_cov_set(int k) { md_cov_kind = k; }
uint32_t bus_read8(uint32_t a) {
    if (a < 0x400000) { if (md_cov_kind && a < rom_len) md_cov[a] |= md_cov_kind; return a < rom_len ? rom[a] : 0xFF; }
    if (a >= 0xE00000) return md.ram[a & 0xFFFF];
    if (a >= 0xA00000 && a < 0xA10000) return z80_hook_read(a);
    if ((a & 0xFFFFE0) == 0xA10000) return io_read8(a);
    if (a == 0xA11100) return md.z80_busreq ? 0 : 1;
    if (a == 0xA11101) return 0;
    if ((a & 0xFFFFE0) == 0xC00000) {
        uint32_t w = bus_read16(a & ~1);
        return (a & 1) ? w & 0xFF : w >> 8;
    }
    return 0xFF;
}
uint32_t bus_read16(uint32_t a) {
    if (a < 0x400000) { if (md_cov_kind && a + 1 < rom_len) { md_cov[a] |= md_cov_kind; md_cov[a + 1] |= md_cov_kind; } return a + 1 < rom_len ? (rom[a] << 8) | rom[a + 1] : 0xFFFF; }
    if (a >= 0xE00000) { a &= 0xFFFF; return (md.ram[a] << 8) | md.ram[a + 1]; }
    if ((a & 0xFFFFE0) == 0xC00000) {
        switch (a & 0x1E) {
        case 0x00: case 0x02: return vdp_data_r();
        case 0x04: case 0x06: return vdp_status();
        case 0x08: case 0x0A: case 0x0C: case 0x0E: return vdp_hv();
        }
        return 0;
    }
    if (a == 0xA11100) return (md.z80_busreq ? 0 : 0x100);
    if (a >= 0xA00000 && a < 0xA10000) { uint32_t v = z80_hook_read(a); return (v << 8) | v; }
    if ((a & 0xFFFFE0) == 0xA10000) { uint32_t v = io_read8(a | 1); return (v << 8) | v; }
    return 0xFFFF;
}
void bus_write8(uint32_t a, uint32_t v) {
    if (a >= 0xE00000) { md.ram[a & 0xFFFF] = v; return; }
    if (a >= 0xA00000 && a < 0xA10000) { z80_hook_write(a, v); return; }
    if ((a & 0xFFFFE0) == 0xA10000) { io_write8(a, v); return; }
    if (a == 0xA11100) { md.z80_busreq = v & 1; return; }
    if (a == 0xA11200) { md.z80_reset = !(v & 1); return; }
    if ((a & 0xFFFFE0) == 0xC00000) {
        if ((a & 0x1F) >= 0x10) { extern void psg_write(uint8_t) __attribute__((weak)); if (psg_write && (a & 0x1F) == 0x11) psg_write(v); return; }
        bus_write16(a & ~1, (v << 8) | v);
        return;
    }
}
void bus_write16(uint32_t a, uint32_t v) {
    if (a >= 0xE00000) { a &= 0xFFFF; md.ram[a] = v >> 8; md.ram[a + 1] = v; return; }
    if ((a & 0xFFFFE0) == 0xC00000) {
        switch (a & 0x1E) {
        case 0x00: case 0x02: vdp_data_w(v); return;
        case 0x04: case 0x06: vdp_ctrl(v); return;
        }
        if ((a & 0x1F) >= 0x10) { bus_write8(a | 1, v & 0xFF); }
        return;
    }
    if (a == 0xA11100) { md.z80_busreq = (v >> 8) & 1; return; }
    if (a == 0xA11200) { md.z80_reset = !((v >> 8) & 1); return; }
    if (a >= 0xA00000 && a < 0xA10000) { z80_hook_write(a, v >> 8); return; }
    if ((a & 0xFFFFE0) == 0xA10000) { io_write8(a | 1, v & 0xFF); return; }
}
void irq_ack(int level) {
    if (level == 6) md.vint_pending = 0;
    if (level == 4) md.hint_pending = 0;
    if (md.vint_pending && (R(1) & 0x20)) m68k_irq(6);
    else if (md.hint_pending && (R(0) & 0x10)) m68k_irq(4);
}

/* ---------------- rendering ---------------- */
static const uint8_t LV[8] = {0, 52, 87, 116, 144, 172, 206, 255};
typedef struct { uint8_t col, pri; } Px;

static void plane_line(Px *out, int y, int W, uint32_t base, int is_b, int width, int win_lo, int win_hi, int win_all) {
    int pw = (R(16) & 3) == 3 ? 128 : (R(16) & 3) == 1 ? 64 : 32;
    int ph = ((R(16) >> 4) & 3) == 3 ? 128 : ((R(16) >> 4) & 3) == 1 ? 64 : 32;
    uint32_t hsbase = (R(13) & 0x3F) << 10;
    int hmode = R(11) & 3, vmode = (R(11) >> 2) & 1;
    uint32_t hsaddr = hsbase + (hmode == 0 ? 0 : hmode == 2 ? (y & ~7) * 4 : y * 4) + (is_b ? 2 : 0);
    int hs = vram16(hsaddr) & 0x3FF;
    uint32_t wbase = (R(3) & (width == 320 ? 0x3C : 0x3E)) << 10;
    int ww = width == 320 ? 64 : 32;
    for (int x = 0; x < width; x++) {
        uint16_t cell; int px, py;
        if (!is_b && (win_all || (x >= win_lo && x < win_hi))) {
            px = x; py = y;
            cell = vram16(wbase + ((py >> 3) * ww + (px >> 3)) * 2);
        } else {
            int vs = vmode ? md.vsram[((((x - (hs & 15)) & 0x1FF) >> 4) * 2 + is_b) % 40] : md.vsram[is_b];
            px = (x - hs) & (pw * 8 - 1);
            py = (y + vs) & (ph * 8 - 1);
            cell = vram16(base + ((py >> 3) * pw + (px >> 3)) * 2);
        }
        int row = py & 7, col = px & 7;
        if (cell & 0x1000) row = 7 - row;
        if (cell & 0x800) col = 7 - col;
        uint8_t b = md.vram[((cell & 0x7FF) * 32 + row * 4 + col / 2) & 0xFFFF];
        int c = (col & 1) ? b & 15 : b >> 4;
        out[x].col = c ? (((cell >> 13) & 3) << 4) | c : 0;
        out[x].pri = cell >> 15;
    }
}

static void sprite_line(Px *out, int y, int width) {
    uint32_t sbase = (R(5) & (width == 320 ? 0x7E : 0x7F)) << 9;
    int maxs = width == 320 ? 80 : 64, maxl = width == 320 ? 20 : 16, n = 0, idx = 0;
    uint8_t drawn[320]; memset(drawn, 0, sizeof drawn);
    for (int i = 0; i < width; i++) { out[i].col = 0; out[i].pri = 0; }
    for (int k = 0; k < maxs; k++) {
        uint32_t s = sbase + idx * 8;
        int sy = (vram16(s) & ((R(12) & 6) == 6 ? 0x3FF : 0x1FF)) - 128;
        int size = md.vram[(s + 2) & 0xFFFF], link = md.vram[(s + 3) & 0xFFFF] & 0x7F;
        int h = ((size & 3) + 1) * 8, w = (((size >> 2) & 3) + 1) * 8;
        if (y >= sy && y < sy + h) {
            if (++n > maxl) break;
            uint16_t attr = vram16(s + 4);
            int sx = (vram16(s + 6) & 0x1FF) - 128;
            int row = y - sy; if (attr & 0x1000) row = h - 1 - row;
            for (int xx = 0; xx < w; xx++) {
                int X = sx + xx; if (X < 0 || X >= width) continue;
                int col = (attr & 0x800) ? w - 1 - xx : xx;
                int tile = (attr & 0x7FF) + (col >> 3) * (h >> 3) + (row >> 3);
                uint8_t b = md.vram[(tile * 32 + (row & 7) * 4 + (col & 7) / 2) & 0xFFFF];
                int c = (col & 1) ? b & 15 : b >> 4;
                if (!c || drawn[X]) continue;
                drawn[X] = 1;
                out[X].col = (((attr >> 13) & 3) << 4) | c;
                out[X].pri = attr >> 15;
            }
        }
        idx = link; if (!idx) break;
    }
}

static void render_line(int y) {
    int width = (R(12) & 0x81) ? 320 : 256;
    uint8_t *o = fb + y * 320 * 3;
    uint16_t bgc = md.cram[R(7) & 63];
    if (!(R(1) & 0x40)) {
        for (int x = 0; x < 320; x++) { o[x*3] = LV[(bgc >> 1) & 7]; o[x*3+1] = LV[(bgc >> 5) & 7]; o[x*3+2] = LV[(bgc >> 9) & 7]; }
        return;
    }
    Px A[320], B[320], S[320];
    /* window region */
    int wh = R(17), wv = R(18), win_lo = 0, win_hi = 0, win_all = 0;
    int wx = (wh & 0x1F) * 16; if (wx > width) wx = width;
    if (wh & 0x80) { win_lo = wx; win_hi = width; } else { win_lo = 0; win_hi = wx; }
    int wy = (wv & 0x1F) * 8;
    if ((wv & 0x80) ? (y >= wy) : (y < wy)) win_all = 1;
    plane_line(A, y, 0, (R(2) & 0x38) << 10, 0, width, win_lo, win_hi, win_all);
    plane_line(B, y, 0, (R(4) & 7) << 13, 1, width, 0, 0, 0);
    sprite_line(S, y, width);
    for (int x = 0; x < 320; x++) {
        int c;
        if (x >= width) c = R(7) & 63;
        else {
            Px a = A[x], b = B[x], s = S[x];
            if (s.col && s.pri) c = s.col;
            else if (a.col && a.pri) c = a.col;
            else if (b.col && b.pri) c = b.col;
            else if (s.col) c = s.col;
            else if (a.col) c = a.col;
            else if (b.col) c = b.col;
            else c = R(7) & 63;
        }
        uint16_t v = md.cram[c];
        o[x*3] = LV[(v >> 1) & 7]; o[x*3+1] = LV[(v >> 5) & 7]; o[x*3+2] = LV[(v >> 9) & 7];
    }
}

/* ---------------- frame loop ---------------- */
static void trace(uint32_t pc) {
    for (int i = 0; i < nbrk; i++) if (brk_pc[i] == pc) md.brk_hits[i]++;
}
extern void z80_run_line(void) __attribute__((weak));
extern void audio_line(void) __attribute__((weak));
extern void z80_vint(void) __attribute__((weak));
extern void z80_reset_state(void) __attribute__((weak));
extern void snd_reset(void) __attribute__((weak));
extern int z80_state_size(void) __attribute__((weak));
extern void *z80_state(void) __attribute__((weak));
extern int snd_state_size(void) __attribute__((weak));
extern void *snd_state(void) __attribute__((weak));
static int extra_size(void) { return (z80_state_size ? z80_state_size() : 0) + (snd_state_size ? snd_state_size() : 0); }

void md_frame(void) {
    int hint_ctr = R(10);
    for (int line = 0; line < LINES; line++) {
        md.line = line;
        if (line == 224) {
            if (z80_vint) z80_vint();
            md.status_vblank = 1;
            md.vint_pending = 1;
            if (R(1) & 0x20) m68k_irq(6);
        }
        if (line == 0) md.status_vblank = 0;
        if (line < 224) render_line(line);
        int target = cpu.cyc + CYC_PER_LINE;
        while ((int)(target - cpu.cyc) > 0) { md.hcounter = CYC_PER_LINE - (target - cpu.cyc); m68k_step(); }
        if (z80_run_line) z80_run_line();
        if (audio_line) audio_line();
        if (line < 224) {
            if (--hint_ctr < 0) {
                hint_ctr = R(10);
                md.hint_pending = 1;
                if ((R(0) & 0x10) && !(md.vint_pending && (R(1) & 0x20))) m68k_irq(4);
            }
        } else hint_ctr = R(10);
    }
    md.frame++;
}

/* ---------------- API ---------------- */
int md_load(const uint8_t *data, uint32_t len) {
    free(rom); rom = malloc(len); memcpy(rom, data, len); rom_len = len;
    memset(&md, 0, sizeof md); md.version = 0xA0;
    if (z80_reset_state) z80_reset_state();
    if (snd_reset) snd_reset();
    m68k_reset();
    return 0;
}
void md_reset(void) { uint8_t v = md.version; memset(&md, 0, sizeof md); md.version = v; md.z80_reset = 1; if (z80_reset_state) z80_reset_state(); if (snd_reset) snd_reset(); m68k_reset(); }
void md_set_version(int v) { md.version = v; }
void md_set_pad(int port, int bits) { md.pad[port & 1] = bits; }
uint8_t *md_fb(void) { return fb; }
int md_width(void) { return (R(12) & 0x81) ? 320 : 256; }
uint8_t *md_ram(void) { return md.ram; }
uint8_t *md_vram(void) { return md.vram; }
uint16_t *md_cram(void) { return md.cram; }
uint8_t *md_regs(void) { return md.reg; }
uint16_t *md_vsram(void) { return md.vsram; }
int md_framecount(void) { return md.frame; }
M68K *md_cpu(void) { return &cpu; }
uint32_t md_read16(uint32_t a) { return bus_read16(a & 0xFFFFFE); }
uint32_t md_read8(uint32_t a) { return bus_read8(a & 0xFFFFFF); }
void md_write8(uint32_t a, uint32_t v) { bus_write8(a & 0xFFFFFF, v); }
void md_write16(uint32_t a, uint32_t v) { bus_write16(a & 0xFFFFFE, v); }
int md_state_size(void) { return sizeof md + sizeof cpu + extra_size(); }
void md_state_save(uint8_t *p) {
    memcpy(p, &md, sizeof md); p += sizeof md; memcpy(p, &cpu, sizeof cpu); p += sizeof cpu;
    if (z80_state_size) { memcpy(p, z80_state(), z80_state_size()); p += z80_state_size(); }
    if (snd_state_size) memcpy(p, snd_state(), snd_state_size());
}
void md_state_load(const uint8_t *p) {
    void (*t)(uint32_t) = cpu.trace_pc;
    memcpy(&md, p, sizeof md); p += sizeof md; memcpy(&cpu, p, sizeof cpu); p += sizeof cpu; cpu.trace_pc = t;
    if (z80_state_size) { memcpy(z80_state(), p, z80_state_size()); p += z80_state_size(); }
    if (snd_state_size) memcpy(snd_state(), p, snd_state_size());
}
void md_set_breaks(const uint32_t *pcs, int n) {
    nbrk = n > 16 ? 16 : n; memcpy(brk_pc, pcs, nbrk * 4); memset(md.brk_hits, 0, sizeof md.brk_hits);
    cpu.trace_pc = nbrk ? trace : 0;
}
uint32_t *md_brk_hits(void) { return md.brk_hits; }
