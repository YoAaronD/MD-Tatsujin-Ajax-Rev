#pragma once
#include <stdint.h>

typedef struct {
    uint32_t d[8], a[8], pc, sr, usp, ssp;
    uint32_t cyc;
    int irq, stopped, halted;
    int bad; uint32_t bad_op, bad_pc;
    void (*trace_pc)(uint32_t pc);
} M68K;

extern M68K cpu;

uint32_t bus_read8(uint32_t a);
uint32_t bus_read16(uint32_t a);
void bus_write8(uint32_t a, uint32_t v);
void bus_write16(uint32_t a, uint32_t v);
void irq_ack(int level);

void m68k_reset(void);
int m68k_step(void);
void m68k_set_sr(uint32_t v);
void m68k_irq(int level);
