#pragma once
#include <stdint.h>

/* WCH QingKe global interrupt mask, as in core_riscv.h. Preserve nesting. */
static inline uint32_t irq_save(void)
{
#ifdef __riscv
    uint32_t old;
    __asm volatile("csrrc %0, 0x800, %1; fence.i" : "=r"(old) : "r"(0x88) : "memory");
    return old & 0x88;
#else
    return 0; /* host tests */
#endif
}

static inline void irq_restore(uint32_t mask)
{
#ifdef __riscv
    __asm volatile("csrs 0x800, %0" :: "r"(mask) : "memory");
#else
    (void)mask;
#endif
}
