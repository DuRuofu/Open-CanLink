/* PA7 = TIM3_CH2. At 96 MHz, each 120-tick PWM period is 1.25 us.
 * DMA1 channel 3 loads the next compare at each TIM3 update. */
#include "ws2812.h"
#include "ch32v20x.h"

static uint16_t widths[24 + 2];
static uint32_t pending;
#ifndef IAP_BOOT
/* TIM3_CH1 triggers a GPIO input sample between the 0 and 1 falling edges.
 * First two samples are idle while the update DMA fills the PWM preload. */
static volatile uint16_t samples[26];

int32_t ws2812_readback(void)
{
    if (!DMA_GetFlagStatus(DMA1_FLAG_TC6)) return -1;
    uint32_t result = 0;
    for (int i = 2; i < 26; i++)
        result = (result << 1) | !!(samples[i] & GPIO_Pin_7);
    return result;
}
#endif

void ws2812_init(void)
{
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE);
    RCC_AHBPeriphClockCmd(RCC_AHBPeriph_DMA1, ENABLE);
    TIM_DeInit(TIM3);
    TIM_TimeBaseInitTypeDef time = {0};
    time.TIM_Period = 119;
    time.TIM_CounterMode = TIM_CounterMode_Up;
    TIM_TimeBaseInit(TIM3, &time);
    TIM_OCInitTypeDef oc = {0};
    oc.TIM_OCMode = TIM_OCMode_PWM1;
    oc.TIM_OutputState = TIM_OutputState_Enable;
    oc.TIM_OCPolarity = TIM_OCPolarity_High;
    TIM_OC2Init(TIM3, &oc);
    TIM_OC2PreloadConfig(TIM3, TIM_OCPreload_Enable);
    TIM_GenerateEvent(TIM3, TIM_EventSource_Update);

    GPIO_InitTypeDef pin = {.GPIO_Pin = GPIO_Pin_7, .GPIO_Mode = GPIO_Mode_AF_PP,
                            .GPIO_Speed = GPIO_Speed_50MHz};
    GPIO_Init(GPIOA, &pin);
    DMA_DeInit(DMA1_Channel3);
    DMA_InitTypeDef dma = {0};
    dma.DMA_PeripheralBaseAddr = (uint32_t)&TIM3->CH2CVR;
    dma.DMA_MemoryBaseAddr = (uint32_t)widths;
    dma.DMA_DIR = DMA_DIR_PeripheralDST;
    dma.DMA_MemoryInc = DMA_MemoryInc_Enable;
    dma.DMA_PeripheralDataSize = DMA_PeripheralDataSize_HalfWord;
    dma.DMA_MemoryDataSize = DMA_MemoryDataSize_HalfWord;
    dma.DMA_Priority = DMA_Priority_High;
    DMA_Init(DMA1_Channel3, &dma);
    TIM_DMACmd(TIM3, TIM_DMA_Update, ENABLE);
#ifndef IAP_BOOT
    DMA_DeInit(DMA1_Channel6);
    dma.DMA_PeripheralBaseAddr = (uint32_t)&GPIOA->INDR;
    dma.DMA_MemoryBaseAddr = (uint32_t)samples;
    dma.DMA_DIR = DMA_DIR_PeripheralSRC;
    DMA_Init(DMA1_Channel6, &dma);
    TIM_SetCompare1(TIM3, 48);
    TIM_DMACmd(TIM3, TIM_DMA_CC1, ENABLE);
#endif
}

void ws2812_set_packed(uint32_t grb)
{
    pending = grb;
}

void ws2812_update(void)
{
    if (DMA_GetCurrDataCounter(DMA1_Channel3) && !DMA_GetFlagStatus(DMA1_FLAG_TE3))
        return;
    TIM_Cmd(TIM3, DISABLE);
    TIM_SetCounter(TIM3, 0);
#ifndef IAP_BOOT
    DMA_Cmd(DMA1_Channel6, DISABLE);
    DMA_ClearFlag(DMA1_FLAG_GL6);
    DMA1_Channel6->CNTR = sizeof(samples) / sizeof(samples[0]);
    DMA_Cmd(DMA1_Channel6, ENABLE);
#endif
    DMA_Cmd(DMA1_Channel3, DISABLE);
    DMA_ClearFlag(DMA1_FLAG_GL3);
    for (int bit = 0; bit < 24; ++bit)
        widths[bit] = pending & (1u << (23 - bit)) ? 82 : 30;
    /* Two zero compares flush the preload and hold PA7 low until next frame. */
    DMA1_Channel3->MADDR = (uint32_t)widths;
    DMA1_Channel3->CNTR = sizeof(widths) / sizeof(widths[0]);
    DMA_Cmd(DMA1_Channel3, ENABLE);
    TIM_Cmd(TIM3, ENABLE);
}
