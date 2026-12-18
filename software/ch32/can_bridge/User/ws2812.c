#include "ws2812.h"
#include "ch32v20x.h"

/* 96 MHz / 120 = 800 kHz. Update DMA loads PWM, CC DMA samples GPIO. */
#ifdef PCB_V2
#define LED_TIM TIM1
#define LED_DATA GPIO_Pin_8
#define PWM_DMA DMA1_Channel5
#define PWM_CLEAR DMA1_FLAG_GL5
#define PWM_ERROR DMA1_FLAG_TE5
#define PWM_COMPARE TIM1->CH1CVR
#define PWM_INIT TIM_OC1Init
#define PWM_PRELOAD TIM_OC1PreloadConfig
#define SAMPLE_DMA DMA1_Channel3
#define SAMPLE_CLEAR DMA1_FLAG_GL3
#define SAMPLE_DONE DMA1_FLAG_TC3
#define SET_SAMPLE TIM_SetCompare2
#define SAMPLE_EVENT TIM_DMA_CC2
#else
#define LED_TIM TIM3
#define LED_DATA GPIO_Pin_7
#define PWM_DMA DMA1_Channel3
#define PWM_CLEAR DMA1_FLAG_GL3
#define PWM_ERROR DMA1_FLAG_TE3
#define PWM_COMPARE TIM3->CH2CVR
#define PWM_INIT TIM_OC2Init
#define PWM_PRELOAD TIM_OC2PreloadConfig
#define SAMPLE_DMA DMA1_Channel6
#define SAMPLE_CLEAR DMA1_FLAG_GL6
#define SAMPLE_DONE DMA1_FLAG_TC6
#define SET_SAMPLE TIM_SetCompare1
#define SAMPLE_EVENT TIM_DMA_CC1
#endif

static uint16_t widths[24 + 2];
static uint32_t pending;
#ifndef IAP_BOOT
/* A second compare triggers a GPIO input sample between the 0 and 1 falling edges.
 * First two samples are idle while the update DMA fills the PWM preload. */
static volatile uint16_t samples[26];

int32_t ws2812_readback(void)
{
    if (!DMA_GetFlagStatus(SAMPLE_DONE)) return -1;
    uint32_t result = 0;
    for (int i = 2; i < 26; i++)
        result = (result << 1) | !!(samples[i] & LED_DATA);
    return result;
}
#endif

void ws2812_init(void)
{
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);
#ifdef PCB_V2
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_TIM1, ENABLE);
#else
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE);
#endif
    RCC_AHBPeriphClockCmd(RCC_AHBPeriph_DMA1, ENABLE);
    TIM_DeInit(LED_TIM);
    TIM_TimeBaseInitTypeDef time = {0};
    time.TIM_Period = 119;
    time.TIM_CounterMode = TIM_CounterMode_Up;
    TIM_TimeBaseInit(LED_TIM, &time);
    TIM_OCInitTypeDef oc = {0};
    oc.TIM_OCMode = TIM_OCMode_PWM1;
    oc.TIM_OutputState = TIM_OutputState_Enable;
    oc.TIM_OCPolarity = TIM_OCPolarity_High;
    PWM_INIT(LED_TIM, &oc);
    PWM_PRELOAD(LED_TIM, TIM_OCPreload_Enable);
#ifdef PCB_V2
    TIM_CtrlPWMOutputs(TIM1, ENABLE);
#endif
    TIM_GenerateEvent(LED_TIM, TIM_EventSource_Update);

    GPIO_InitTypeDef pin = {.GPIO_Pin = LED_DATA, .GPIO_Mode = GPIO_Mode_AF_PP,
                            .GPIO_Speed = GPIO_Speed_50MHz};
    GPIO_Init(GPIOA, &pin);
    DMA_DeInit(PWM_DMA);
    DMA_InitTypeDef dma = {0};
    dma.DMA_PeripheralBaseAddr = (uint32_t)&PWM_COMPARE;
    dma.DMA_MemoryBaseAddr = (uint32_t)widths;
    dma.DMA_DIR = DMA_DIR_PeripheralDST;
    dma.DMA_MemoryInc = DMA_MemoryInc_Enable;
    dma.DMA_PeripheralDataSize = DMA_PeripheralDataSize_HalfWord;
    dma.DMA_MemoryDataSize = DMA_MemoryDataSize_HalfWord;
    dma.DMA_Priority = DMA_Priority_High;
    DMA_Init(PWM_DMA, &dma);
    TIM_DMACmd(LED_TIM, TIM_DMA_Update, ENABLE);
#ifndef IAP_BOOT
    DMA_DeInit(SAMPLE_DMA);
    dma.DMA_PeripheralBaseAddr = (uint32_t)&GPIOA->INDR;
    dma.DMA_MemoryBaseAddr = (uint32_t)samples;
    dma.DMA_DIR = DMA_DIR_PeripheralSRC;
    DMA_Init(SAMPLE_DMA, &dma);
    SET_SAMPLE(LED_TIM, 48);
    TIM_DMACmd(LED_TIM, SAMPLE_EVENT, ENABLE);
#endif
}

void ws2812_set_packed(uint32_t grb)
{
    pending = grb;
}

void ws2812_update(void)
{
    if (DMA_GetCurrDataCounter(PWM_DMA) && !DMA_GetFlagStatus(PWM_ERROR))
        return;
    TIM_Cmd(LED_TIM, DISABLE);
    TIM_SetCounter(LED_TIM, 0);
#ifndef IAP_BOOT
    DMA_Cmd(SAMPLE_DMA, DISABLE);
    DMA_ClearFlag(SAMPLE_CLEAR);
    SAMPLE_DMA->CNTR = sizeof(samples) / sizeof(samples[0]);
    DMA_Cmd(SAMPLE_DMA, ENABLE);
#endif
    DMA_Cmd(PWM_DMA, DISABLE);
    DMA_ClearFlag(PWM_CLEAR);
    for (int bit = 0; bit < 24; ++bit)
        widths[bit] = pending & (1u << (23 - bit)) ? 82 : 30;
    /* Two zero compares flush the preload and hold the output low until next frame. */
    PWM_DMA->MADDR = (uint32_t)widths;
    PWM_DMA->CNTR = sizeof(widths) / sizeof(widths[0]);
    DMA_Cmd(PWM_DMA, ENABLE);
    TIM_Cmd(LED_TIM, ENABLE);
}
