/* YM2612 + SN76489 for mdsim. Approximate but structurally faithful: operators, 8 algorithms,
 * feedback, ADSR envelope generator (YM rate tables), detune/multiple, key scaling, timers A/B,
 * DAC, panning, LFO (AM/PM). Output: stereo int16 at the YM sample rate (~53267 Hz). */
#include <stdint.h>
#include <string.h>
#include <math.h>

#define FM_RATE 53267.0
#define SAMPLES_PER_LINE (FM_RATE / (60.0 * 262.0))
#define BUF_MAX (1 << 20)

static int16_t sbuf[BUF_MAX * 2];
static int sbuf_n;

/* ---------------- tables ---------------- */
static int sin_tab[1024];       /* attenuation in 1/32 dB-ish log units -> we use linear float below */
static float sin_lin[1024];
static float att_lin[4096];     /* 10-bit attenuation (+ headroom) -> linear */
static int tables_ok;
static const uint8_t eg_inc[19 * 8] = {
    0,1,0,1,0,1,0,1, 0,1,0,1,1,1,0,1, 0,1,1,1,0,1,1,1, 0,1,1,1,1,1,1,1,
    1,1,1,1,1,1,1,1, 1,1,1,2,1,1,1,2, 1,2,1,2,1,2,1,2, 1,2,2,2,1,2,2,2,
    2,2,2,2,2,2,2,2, 2,2,2,4,2,2,2,4, 2,4,2,4,2,4,2,4, 2,4,4,4,2,4,4,4,
    4,4,4,4,4,4,4,4, 4,4,4,8,4,4,4,8, 4,8,4,8,4,8,4,8, 4,8,8,8,4,8,8,8,
    8,8,8,8,8,8,8,8, 16,16,16,16,16,16,16,16, 0,0,0,0,0,0,0,0,
};
static const uint8_t dt_tab[4][32] = {
    {0},
    {0,0,0,0,1,1,1,1,1,1,1,1,2,2,2,2,2,3,3,3,4,4,4,5,5,6,6,7,8,8,8,8},
    {1,1,1,1,2,2,2,2,2,3,3,3,4,4,4,5,5,6,6,7,8,8,9,10,11,12,13,14,16,16,16,16},
    {2,2,2,2,2,3,3,3,4,4,4,5,5,6,6,7,8,8,9,10,11,12,13,14,16,17,19,20,22,22,22,22},
};
static const int lfo_period[8] = {108, 77, 71, 67, 62, 44, 8, 5};   /* samples per LFO step (approx) */
static void init_tables(void) {
    for (int i = 0; i < 1024; i++) { sin_lin[i] = sinf((i + 0.5f) * 2.0f * (float)M_PI / 1024.0f); sin_tab[i] = 0; }
    for (int i = 0; i < 4096; i++) att_lin[i] = powf(10.0f, -(i * 0.09375f) / 20.0f);
    tables_ok = 1;
}

/* ---------------- YM2612 ---------------- */
enum { EG_ATT, EG_DEC, EG_SUS, EG_REL };
typedef struct {
    int dt, mul, tl, ks, ar, dr, sr, rr, sl, am, ssg;
    uint32_t phase, inc;
    int env, state, key;
    float out;
} Op;
typedef struct {
    Op op[4];               /* register order: S1, S3, S2, S4 -> stored as op[0]=S1 op[1]=S2 op[2]=S3 op[3]=S4 */
    int fnum, block, kc, alg, fb, l, r, ams, pms;
    float fbbuf[2];
} Ch;
typedef struct {
    Ch ch[6];
    uint8_t regs[2][256];
    uint8_t a_latch[2], fhi[6], fhi3[3];
    int addr[2];
    int dac, dac_en;
    int ta, tb, ta_cnt, tb_cnt, tctrl, status;
    uint32_t eg_cnt; int eg_sub;
    int lfo_en, lfo_freq, lfo_cnt, lfo_step;
    double frac;
    /* PSG */
    int psg_reg[8], psg_latch, psg_cnt[4], psg_out[4], psg_lfsr;
    double psg_frac;
} YM;
static YM y;
int snd_mask = 0x7F;   /* bit 0-5 FM channels, bit 6 PSG (debug) */

static const int slot_map[4] = {0, 2, 1, 3}; /* register slot index (0,4,8,C) -> operator S1,S3,S2,S4 */

static void calc_freq(Ch *c) {
    int n4 = (c->fnum >> 10) & 1, n3 = (c->fnum >> 9) & 1, n2 = (c->fnum >> 8) & 1, n1 = (c->fnum >> 7) & 1;
    c->kc = (c->block << 2) | (n4 << 1) | (n4 ? (n3 | n2 | n1) : (n3 & n2 & n1));
    for (int i = 0; i < 4; i++) {
        Op *o = &c->op[i];
        int base = (c->fnum << c->block) >> 1;
        int d = dt_tab[o->dt & 3][c->kc];
        if (o->dt & 4) base -= d; else base += d;
        base &= 0x1FFFF;
        o->inc = o->mul ? base * o->mul : base / 2;
    }
}

static int rate_of(Op *o, Ch *c, int r) {
    if (!r) return 0;
    int rr = 2 * r + (c->kc >> (3 - o->ks));
    return rr > 63 ? 63 : rr;
}
static void key(Ch *c, int i, int on) {
    Op *o = &c->op[i];
    if (on && !o->key) {
        o->phase = 0; o->state = EG_ATT;
        if (rate_of(o, c, o->ar) >= 62) { o->env = 0; o->state = EG_DEC; }
    } else if (!on && o->key) o->state = EG_REL;
    o->key = on;
}

static void write_reg(int part, int r, int v) {
    y.regs[part][r] = v;
    if (part == 0 && r < 0x30) {
        switch (r) {
        case 0x22: y.lfo_en = v & 8; y.lfo_freq = v & 7; break;
        case 0x24: y.ta = (y.ta & 3) | (v << 2); break;
        case 0x25: y.ta = (y.ta & 0x3FC) | (v & 3); break;
        case 0x26: y.tb = v; break;
        case 0x27:
            if ((v & 1) && !(y.tctrl & 1)) y.ta_cnt = 1024 - y.ta;
            if ((v & 2) && !(y.tctrl & 2)) y.tb_cnt = (256 - y.tb) * 16;
            if (v & 0x10) y.status &= ~1;
            if (v & 0x20) y.status &= ~2;
            y.tctrl = v; break;
        case 0x28: {
            int chn = v & 3; if (chn == 3) break; if (v & 4) chn += 3;
            Ch *c = &y.ch[chn];
            key(c, 0, v & 0x10); key(c, 1, v & 0x20); key(c, 2, v & 0x40); key(c, 3, v & 0x80);
            break; }
        case 0x2A: y.dac = v; break;
        case 0x2B: y.dac_en = v & 0x80; break;
        }
        return;
    }
    int cn = r & 3; if (cn == 3) return;
    Ch *c = &y.ch[cn + part * 3];
    if (r >= 0x30 && r < 0xA0) {
        Op *o = &c->op[slot_map[(r >> 2) & 3]];
        switch (r & 0xF0) {
        case 0x30: o->dt = (v >> 4) & 7; o->mul = v & 15; calc_freq(c); break;
        case 0x40: o->tl = v & 0x7F; break;
        case 0x50: o->ks = v >> 6; o->ar = v & 31; break;
        case 0x60: o->am = v >> 7; o->dr = v & 31; break;
        case 0x70: o->sr = v & 31; break;
        case 0x80: o->sl = v >> 4; o->rr = v & 15; break;
        case 0x90: o->ssg = v & 15; break;
        }
        return;
    }
    switch (r & 0xFC) {
    case 0xA0: c->fnum = ((y.fhi[cn + part * 3] & 7) << 8) | v; c->block = (y.fhi[cn + part * 3] >> 3) & 7; calc_freq(c); break;
    case 0xA4: y.fhi[cn + part * 3] = v; break;
    case 0xB0: c->alg = v & 7; c->fb = (v >> 3) & 7; break;
    case 0xB4: c->l = v & 0x80; c->r = v & 0x40; c->ams = (v >> 4) & 3; c->pms = v & 7; break;
    }
}

int ym_log[4096][3]; int ym_log_n; int ym_log_on;
void ym_write(int port, uint8_t v) {
    if (!tables_ok) init_tables();
    if (ym_log_on && (port & 1) && ym_log_n < 4096) { ym_log[ym_log_n][0] = port >> 1; ym_log[ym_log_n][1] = y.addr[port >> 1]; ym_log[ym_log_n][2] = v; ym_log_n++; }
    int part = port >> 1;
    if (!(port & 1)) y.addr[part] = v;
    else write_reg(part, y.addr[part], v);
}
uint8_t ym_read(void) { return y.status; }

static void eg_step(Op *o, Ch *c) {
    int r, sl = o->sl == 15 ? 31 * 32 : o->sl * 32;
    switch (o->state) {
    case EG_ATT: r = rate_of(o, c, o->ar); break;
    case EG_DEC: r = rate_of(o, c, o->dr); break;
    case EG_SUS: r = rate_of(o, c, o->sr); break;
    default: r = rate_of(o, c, o->rr * 2 + 1); break;
    }
    int shift = r < 48 ? 11 - (r >> 2) : 0;
    if (shift < 0) shift = 0;
    if (y.eg_cnt & ((1u << shift) - 1)) return;
    int row = r < 2 ? 18 : r < 48 ? (r & 3) : r < 60 ? 4 + (r - 48) : 16;
    int inc = eg_inc[row * 8 + ((y.eg_cnt >> shift) & 7)];
    switch (o->state) {
    case EG_ATT:
        if (inc) o->env += (~o->env * inc) >> 4;
        if (o->env <= 0) { o->env = 0; o->state = EG_DEC; }
        break;
    case EG_DEC:
        o->env += inc; if (o->env >= sl) { o->env = sl; o->state = EG_SUS; }
        break;
    default:
        o->env += inc; if (o->env > 1023) o->env = 1023;
        break;
    }
}

static inline float op_calc(Op *o, float mod, int am_att) {
    int att = o->env + (o->tl << 3) + (o->am ? am_att : 0);
    if (att >= 1023) return 0.0f;
    uint32_t idx = ((o->phase >> 10) + (int)mod) & 1023;   /* mod in sine-table index units */
    return sin_lin[idx] * att_lin[att];
}

static void ym_sample(float *L, float *R) {
    /* LFO */
    int am_att = 0; float pm = 0;
    if (y.lfo_en) {
        if (++y.lfo_cnt >= lfo_period[y.lfo_freq]) { y.lfo_cnt = 0; y.lfo_step = (y.lfo_step + 1) & 127; }
        int tri = y.lfo_step < 64 ? y.lfo_step : 127 - y.lfo_step;
        am_att = tri * 2;
        pm = sinf(y.lfo_step * 2.0f * (float)M_PI / 128.0f);
    }
    /* EG runs every 3 samples */
    if (++y.eg_sub >= 3) {
        y.eg_sub = 0; y.eg_cnt++;
        for (int ci = 0; ci < 6; ci++) for (int i = 0; i < 4; i++) eg_step(&y.ch[ci].op[i], &y.ch[ci]);
    }
    /* timers (A counts samples, B counts 16-sample units) */
    if (y.tctrl & 1) { if (--y.ta_cnt <= 0) { y.ta_cnt += 1024 - y.ta; if (y.tctrl & 4) y.status |= 1; } }
    if (y.tctrl & 2) { if (--y.tb_cnt <= 0) { y.tb_cnt += (256 - y.tb) * 16; if (y.tctrl & 8) y.status |= 2; } }

    float l = 0, r = 0;
    static const float ams_shift[4] = {0, 1.0f / 8, 1.0f / 2, 1};
    static const float pms_depth[8] = {0, 0.034f, 0.067f, 0.1f, 0.14f, 0.2f, 0.4f, 0.8f}; /* semitones-ish */
    for (int ci = 0; ci < 6; ci++) {
        Ch *c = &y.ch[ci];
        float out;
        if (ci == 5 && y.dac_en) out = (y.dac - 128) / 128.0f;
        else {
            int am = (int)(am_att * ams_shift[c->ams]);
            float pmul = (y.lfo_en && c->pms) ? powf(2.0f, pm * pms_depth[c->pms] / 12.0f) : 1.0f;
            for (int i = 0; i < 4; i++) c->op[i].phase += pmul == 1.0f ? c->op[i].inc : (uint32_t)(c->op[i].inc * pmul);
            Op *o = c->op;
            float fbm = c->fb ? (c->fbbuf[0] + c->fbbuf[1]) * (float)(1 << (c->fb + 3)) : 0;
            const float M = 4096.0f;
            float o1 = op_calc(&o[0], fbm, am);
            c->fbbuf[1] = c->fbbuf[0]; c->fbbuf[0] = o1;
            float o2, o3, o4;
            switch (c->alg) {
            case 0: o2 = op_calc(&o[1], o1 * M, am); o3 = op_calc(&o[2], o2 * M, am); out = op_calc(&o[3], o3 * M, am); break;
            case 1: o2 = op_calc(&o[1], 0, am); o3 = op_calc(&o[2], (o1 + o2) * M, am); out = op_calc(&o[3], o3 * M, am); break;
            case 2: o2 = op_calc(&o[1], 0, am); o3 = op_calc(&o[2], o2 * M, am); out = op_calc(&o[3], (o1 + o3) * M, am); break;
            case 3: o2 = op_calc(&o[1], o1 * M, am); o3 = op_calc(&o[2], 0, am); out = op_calc(&o[3], (o2 + o3) * M, am); break;
            case 4: o2 = op_calc(&o[1], o1 * M, am); o3 = op_calc(&o[2], 0, am); o4 = op_calc(&o[3], o3 * M, am); out = o2 + o4; break;
            case 5: o2 = op_calc(&o[1], o1 * M, am); o3 = op_calc(&o[2], o1 * M, am); o4 = op_calc(&o[3], o1 * M, am); out = o2 + o3 + o4; break;
            case 6: o2 = op_calc(&o[1], o1 * M, am); o3 = op_calc(&o[2], 0, am); o4 = op_calc(&o[3], 0, am); out = o2 + o3 + o4; break;
            default: o2 = op_calc(&o[1], 0, am); o3 = op_calc(&o[2], 0, am); o4 = op_calc(&o[3], 0, am); out = o1 + o2 + o3 + o4; break;
            }
        }
        if (!(snd_mask & (1 << ci))) continue;
        if (c->l) l += out;
        if (c->r) r += out;
    }
    *L = l; *R = r;
}

/* ---------------- PSG (SN76489) ---------------- */
void psg_write(uint8_t v) {
    if (v & 0x80) { y.psg_latch = (v >> 4) & 7; int r = y.psg_latch;
        if (r & 1) y.psg_reg[r] = v & 15;
        else y.psg_reg[r] = (y.psg_reg[r] & 0x3F0) | (v & 15);
        if (r == 6) y.psg_lfsr = 0x8000;
    } else {
        int r = y.psg_latch;
        if (r & 1) y.psg_reg[r] = v & 15;
        else if (r == 6) { y.psg_reg[6] = v & 7; y.psg_lfsr = 0x8000; }
        else y.psg_reg[r] = (y.psg_reg[r] & 15) | ((v & 0x3F) << 4);
    }
}
static float psg_sample(void) {
    static const float vol[16] = {1, .794f, .631f, .501f, .398f, .316f, .251f, .2f, .158f, .126f, .1f, .079f, .063f, .05f, .04f, 0};
    /* PSG clock 3579545/16 = 223722 Hz; ~4.2 PSG ticks per FM sample */
    y.psg_frac += 223722.0 / FM_RATE;
    int ticks = (int)y.psg_frac; y.psg_frac -= ticks;
    if (!y.psg_lfsr) y.psg_lfsr = 0x8000;
    for (int t = 0; t < ticks; t++) {
        for (int i = 0; i < 3; i++) {
            if (--y.psg_cnt[i] <= 0) { int p = y.psg_reg[i * 2]; y.psg_cnt[i] = p ? p : 1; y.psg_out[i] ^= 1; }
        }
        if (--y.psg_cnt[3] <= 0) {
            int n = y.psg_reg[6] & 3;
            y.psg_cnt[3] = n == 3 ? (y.psg_reg[4] ? y.psg_reg[4] : 1) : (0x10 << n);
            int fb = (y.psg_reg[6] & 4) ? ((y.psg_lfsr & 1) ^ ((y.psg_lfsr >> 3) & 1)) : (y.psg_lfsr & 1);
            y.psg_lfsr = (y.psg_lfsr >> 1) | (fb << 15);
            y.psg_out[3] = y.psg_lfsr & 1;
        }
    }
    float s = 0;
    for (int i = 0; i < 3; i++) if (y.psg_reg[i * 2] > 1) s += (y.psg_out[i] ? 1 : -1) * vol[y.psg_reg[i * 2 + 1]];
    s += (y.psg_out[3] ? 1 : -1) * vol[y.psg_reg[7]] * 0.5f;
    return s;
}

/* ---------------- output ---------------- */
void audio_line(void) {
    if (!tables_ok) init_tables();
    y.frac += SAMPLES_PER_LINE;
    while (y.frac >= 1.0) {
        y.frac -= 1.0;
        float l, r; ym_sample(&l, &r);
        float p = psg_sample() * 0.15f; if (!(snd_mask & 64)) p = 0;
        l = l * 0.25f + p; r = r * 0.25f + p;
        if (l > 1) l = 1; if (l < -1) l = -1; if (r > 1) r = 1; if (r < -1) r = -1;
        if (sbuf_n < BUF_MAX) { sbuf[sbuf_n * 2] = (int16_t)(l * 32000); sbuf[sbuf_n * 2 + 1] = (int16_t)(r * 32000); sbuf_n++; }
    }
}
int16_t *snd_buf(void) { return sbuf; }
int snd_count(void) { return sbuf_n; }
void snd_clear(void) { sbuf_n = 0; }
double snd_rate(void) { return FM_RATE; }
void snd_reset(void) { memset(&y, 0, sizeof y); y.psg_reg[1] = y.psg_reg[3] = y.psg_reg[5] = y.psg_reg[7] = 15; }
int snd_state_size(void) { return sizeof y; }
void *snd_state(void) { return &y; }

void snd_debug(int ci, int *out) {
    Ch *c = &y.ch[ci]; int k = 0;
    out[k++] = c->alg; out[k++] = c->fb; out[k++] = c->fnum; out[k++] = c->block; out[k++] = c->l | c->r; out[k++] = y.dac_en;
    for (int i = 0; i < 4; i++) { Op *o = &c->op[i]; out[k++] = o->tl; out[k++] = o->env; out[k++] = o->state; out[k++] = o->mul; out[k++] = o->ar; out[k++] = o->dr; out[k++] = o->sr; out[k++] = o->rr; out[k++] = o->sl; out[k++] = o->key; }
}
