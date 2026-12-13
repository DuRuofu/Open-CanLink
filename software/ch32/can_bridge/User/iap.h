#pragma once
#include <stdint.h>

/* dev.sh reserves the top 16 bytes of SRAM across software reset. */
#define IAP_REQUEST ((volatile uint32_t *)0x20004ff0u)
#define IAP_KEY 0x43554231u
