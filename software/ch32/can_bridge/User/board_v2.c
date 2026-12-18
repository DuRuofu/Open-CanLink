#ifdef PCB_V2
#include "debug.h"
#include "board_v2.h"

#define TX_LED GPIO_Pin_12
#define RX_LED GPIO_Pin_13
#define MODE GPIO_Pin_7
int board_adc = -1;
unsigned board_mode;
static uint32_t tx_time, rx_time;
static int tx_active, rx_active;

static int sample_id(void)
{
    RCC_ADCCLKConfig(RCC_PCLK2_Div8);
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_ADC1, ENABLE);
    ADC_InitTypeDef cfg = {0};
    ADC_StructInit(&cfg);
    cfg.ADC_ExternalTrigConv = ADC_ExternalTrigConv_None;
    ADC_Init(ADC1, &cfg);
    ADC_Cmd(ADC1, ENABLE);
    Delay_Us(20);
    ADC_ResetCalibration(ADC1);
    unsigned timeout = 100000;
    while (ADC_GetResetCalibrationStatus(ADC1)) if (!--timeout) return -1;
    ADC_StartCalibration(ADC1);
    timeout = 100000;
    while (ADC_GetCalibrationStatus(ADC1)) if (!--timeout) return -1;
    ADC_RegularChannelConfig(ADC1, ADC_Channel_4, 1, ADC_SampleTime_239Cycles5);
    unsigned sum = 0;
    for (int i = 0; i <= 16; ++i) {
        ADC_SoftwareStartConvCmd(ADC1, ENABLE);
        timeout = 100000;
        while (!ADC_GetFlagStatus(ADC1, ADC_FLAG_EOC)) if (!--timeout) return -1;
        unsigned sample = ADC_GetConversionValue(ADC1);
        if (i) sum += sample;
    }
    return (sum + 8) / 16;
}

void board_init(void)
{
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB, ENABLE);
    GPIO_InitTypeDef cfg = {.GPIO_Pin = GPIO_Pin_4, .GPIO_Mode = GPIO_Mode_AIN};
    GPIO_Init(GPIOA, &cfg);
    board_adc = sample_id();
    ADC_Cmd(ADC1, DISABLE);
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_ADC1, DISABLE);
    cfg.GPIO_Pin = MODE;
    cfg.GPIO_Mode = GPIO_Mode_IPU;
    GPIO_Init(GPIOB, &cfg);
    board_mode = GPIO_ReadInputDataBit(GPIOB, MODE);
    cfg.GPIO_Pin = TX_LED | RX_LED;
    cfg.GPIO_Mode = GPIO_Mode_Out_PP;
    cfg.GPIO_Speed = GPIO_Speed_2MHz;
    GPIO_SetBits(GPIOB, cfg.GPIO_Pin);
    GPIO_Init(GPIOB, &cfg);
}

/* Both hooks run in the main loop, after successful TX or RX dequeue. */
extern volatile uint32_t g_sys_tick_ms;
void board_activity(int tx)
{
    if (tx) { tx_active = 1; tx_time = g_sys_tick_ms; }
    else { rx_active = 1; rx_time = g_sys_tick_ms; }
}

void board_tick(uint32_t now, int testing, unsigned step)
{
    static unsigned changed;
    unsigned input = GPIO_ReadInputDataBit(GPIOB, MODE);
    if (input == board_mode) changed = 0;
    else if (++changed >= 3) { board_mode = input; changed = 0; }
    if (now - tx_time >= 60) tx_active = 0;
    if (now - rx_time >= 60) rx_active = 0;
    GPIO_WriteBit(GPIOB, TX_LED, tx_active || (testing && step == 0) ? Bit_RESET : Bit_SET);
    GPIO_WriteBit(GPIOB, RX_LED, rx_active || (testing && step == 1) ? Bit_RESET : Bit_SET);
}
#endif
