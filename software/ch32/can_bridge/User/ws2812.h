/* V1 PA7 TIM3_CH2, V2 PA8 TIM1_CH1. 800 kHz GRB using DMA. */
#ifndef WS2812_H
#define WS2812_H

#include <stdint.h>

/* Function-like convenience macros (GRB order) */
#define WS2812_OFF   0x000000  /*  G=0, R=0, B=0  */
#define WS2812_BLUE  0x000014  /*  G=0, R=0, B=20 (dim)  */
#define WS2812_GREEN 0x140000  /*  G=20,R=0, B=0 (dim)  */
#define WS2812_RED   0x001400  /*  G=0, R=20,B=0 (dim)  */

void ws2812_init(void);
#ifndef IAP_BOOT
int32_t ws2812_readback(void);
#endif

/* Set color from a packed 24-bit value (0xGGRRBB) */
void ws2812_set_packed(uint32_t grb);

/* Push buffer to LED via DMA (skip if the previous transfer is busy) */
void ws2812_update(void);

#endif
