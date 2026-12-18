#pragma once
#include <stdint.h>

extern int board_adc;
extern unsigned board_mode;
static inline int board_v2_detected(void)
{
    /* R11 = R12 = 10k, nominally half of VDDA. */
    return board_adc >= 1843 && board_adc <= 2253;
}
void board_init(void);
void board_tick(uint32_t now, int testing, unsigned step);
void board_activity(int tx);
