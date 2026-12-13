/*
 * ch32v20x_it.c - interrupt service routines for open-can-link CH32 bridge
 */

#include "ch32v20x_it.h"
#include "command_handler.h"
#include "ch32v20x.h"

/* External system tick counter (incremented every 1ms from TIM2 ISR) */
volatile uint32_t g_sys_tick_ms;
static volatile uint16_t us_accum;

/* Called only from CAN RX1. TIM2 and RX1 have the same preemption
 * priority: account for a pending tick without waiting on another ISR. */
void bridge_time(uint32_t *ms, uint16_t *sub_us)
{
    uint32_t m = g_sys_tick_ms;
    uint16_t a = us_accum;
    uint16_t c = TIM2->CNT;
    if (TIM2->INTFR & TIM_IT_Update) {
        c = TIM2->CNT;
        a += 100;
        if (a >= 1000) {
            a = 0;
            ++m;
        }
    }
    *ms = m;
    *sub_us = a + c;
}

void NMI_Handler(void) __attribute__((interrupt("WCH-Interrupt-fast")));
void HardFault_Handler(void) __attribute__((interrupt("WCH-Interrupt-fast")));
void TIM2_IRQHandler(void) __attribute__((interrupt("WCH-Interrupt-fast")));

void NMI_Handler(void)
{
    while (1) { }
}

void HardFault_Handler(void)
{
    NVIC_SystemReset();
    while (1) { }
}

/*
 * TIM2_IRQHandler — 100μs tick
 *   Each interrupt: accumulate 100μs → 1ms → increment g_sys_tick_ms
 */
void TIM2_IRQHandler(void)
{


    us_accum += 100;  /* 100μs per tick */
    if (us_accum >= 1000) {
        us_accum -= 1000;
        g_sys_tick_ms++;
#ifdef IAP_APP
        periodic_watchdog();
#endif
    }

    TIM_ClearITPendingBit(TIM2, TIM_IT_Update);
}

void tim2_init(void)
{
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM2, ENABLE);

    TIM_TimeBaseInitTypeDef tim = {0};
    /* APB1 = 48 MHz, timer clock = 96 MHz. */
    tim.TIM_Period = 100 - 1;
    tim.TIM_Prescaler = 96 - 1;
    tim.TIM_ClockDivision = TIM_CKD_DIV1;
    tim.TIM_CounterMode   = TIM_CounterMode_Up;
    TIM_TimeBaseInit(TIM2, &tim);

    TIM_ITConfig(TIM2, TIM_IT_Update, ENABLE);

    NVIC_InitTypeDef nvic = {0};
    nvic.NVIC_IRQChannel    = TIM2_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 1;
    nvic.NVIC_IRQChannelSubPriority        = 1;
    nvic.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&nvic);

    TIM_Cmd(TIM2, ENABLE);
}
