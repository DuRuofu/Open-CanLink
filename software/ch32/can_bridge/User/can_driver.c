/*
 * can_driver.c - CAN1 driver implementation for CH32V203
 *
 * Uses WCH HAL: CAN_Init / CAN_Transmit / CAN_Receive / CAN_MessagePending
 * Register names: CH32V20x uses STATR/ERRSR/BTIMR (not STM32 MSR/ESR/BTR).
 * Baudrate computed for APB1=48MHz: tq = (prescaler) / 48MHz
 * Bit time = (1 + BS1 + BS2) * tq
 */

#ifdef PCB_V2
#include "board_v2.h"
#endif
#include "can_driver.h"
#include "debug.h"
#include "irq_guard.h"
#include "command_handler.h"
#include <string.h>

/* ── Internal state ── */

/* Single producer (RX1 ISR), single consumer (main loop). The USB
 * interrupt shares RX0, so all acceptance filters route to FIFO1. */
#define RX_SIZE 128u
typedef struct {
    rx_time_t stamp;
    uint32_t id;
    uint8_t data[8], dlc;
    bool ext;
} rx_entry_t;
static rx_entry_t rx_queue[RX_SIZE];
static volatile uint32_t rx_head, rx_tail;
static uint32_t configured_rate;
static can_filter_entry_t saved_filters[MAX_FILTER_ENTRIES];
static uint8_t saved_count;
static void apply_filters(const can_filter_entry_t *filters, uint8_t count);

static can_state_t g_can_state = CAN_STATE_STOPPED;
static uint16_t    g_can_stb_pin;    /* GPIO_Pin_X bitmask */
static GPIO_TypeDef *g_can_stb_port; /* GPIOB or GPIOA etc. */

/* ── GPIO + CAN Init ── */

void can_driver_init(uint16_t tx_pin, uint16_t rx_pin, uint16_t stb_pin,
                     uint32_t bitrate)
{
    if (!bitrate) bitrate = 500000;

    GPIO_InitTypeDef  gpio = {0};
    configured_rate = bitrate;

    g_can_stb_pin  = stb_pin;
    g_can_stb_port = GPIOA;

    /* 1. Clocks */
    /* GPIOB (TX/RX), GPIOA (S) and AFIO (CAN remap) on APB2 */
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_AFIO | RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB, ENABLE);
    /* CAN1 on APB1 */
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_CAN1, ENABLE);

    /* CAN1 Remap1: PB8=RX, PB9=TX */
    GPIO_PinRemapConfig(GPIO_Remap1_CAN1, ENABLE);

    /* PB9 = CAN_TX (alternate function push-pull, 50MHz) */
    gpio.GPIO_Pin   = tx_pin;
    gpio.GPIO_Mode  = GPIO_Mode_AF_PP;
    gpio.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOB, &gpio);

    /* PB8 = CAN_RX (input pull-up) */
    gpio.GPIO_Pin  = rx_pin;
    gpio.GPIO_Mode = GPIO_Mode_IPU;
    GPIO_Init(GPIOB, &gpio);

    /* STB pin (controls TJA1051 S pin: LOW=normal, HIGH=silent) */
    gpio.GPIO_Pin   = stb_pin;
    gpio.GPIO_Mode  = GPIO_Mode_Out_PP;
    gpio.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_SetBits(g_can_stb_port, stb_pin);
    GPIO_Init(g_can_stb_port, &gpio);

    CAN_DeInit(CAN1);
    can_driver_stop();
    NVIC_InitTypeDef irq = {0};
    irq.NVIC_IRQChannel = CAN1_RX1_IRQn;
    irq.NVIC_IRQChannelPreemptionPriority = 1;
    irq.NVIC_IRQChannelSubPriority = 2;
    irq.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&irq);
}

/* Reinitialize the peripheral on each new session, including after ACK errors.
 * Keep S high until timing, filters and the requested mode are verified. */
bool can_driver_start(bool listen)
{
    can_state_t desired = listen ? CAN_STATE_LISTEN : CAN_STATE_RUNNING;
    if (g_can_state != CAN_STATE_STOPPED) return g_can_state == desired;

    GPIO_SetBits(g_can_stb_port, g_can_stb_pin);
    CAN_DeInit(CAN1);
    CAN_InitTypeDef can = {0};
    can.CAN_ABOM = ENABLE;
    can.CAN_Mode = listen ? CAN_Mode_Silent : CAN_Mode_Normal;
    can.CAN_SJW = CAN_SJW_1tq;
    can.CAN_BS1 = CAN_BS1_12tq;
    can.CAN_BS2 = CAN_BS2_3tq;
    can.CAN_Prescaler = 48000000u / (16 * configured_rate);
    if (CAN_Init(CAN1, &can) != CAN_InitStatus_Success ||
        (CAN1->BTIMR & (CAN_BTIMR_SILM | CAN_BTIMR_LBKM)) != ((uint32_t)can.CAN_Mode << 30) ||
        (CAN1->BTIMR & CAN_BTIMR_BRP) != can.CAN_Prescaler - 1u) {
        can_driver_stop();
        return false;
    }
    apply_filters(saved_filters, saved_count);
    if (!listen) GPIO_ResetBits(g_can_stb_port, g_can_stb_pin);
    Delay_Us(5);
    if (!!GPIO_ReadInputDataBit(g_can_stb_port, g_can_stb_pin) != listen) {
        can_driver_stop();
        return false;
    }
    g_can_state = desired;
    CAN_ITConfig(CAN1, CAN_IT_FMP1, ENABLE);
    return true;
}

void can_driver_stop(void)
{
    GPIO_SetBits(g_can_stb_port, g_can_stb_pin);
    CAN_ITConfig(CAN1, CAN_IT_FMP1, DISABLE);
    bridge_stats.rx_drops += rx_head - rx_tail;
    rx_tail = rx_head;
    for (uint8_t i = 0; i < 3; ++i) CAN_CancelTransmit(CAN1, i);
    /* Request enter init mode */
    CAN1->CTLR |= CAN_CTLR_INRQ;
    uint32_t timeout = 1000000;
    while (!(CAN1->STATR & CAN_STATR_INAK) && --timeout) { }


    g_can_state = CAN_STATE_STOPPED;
}

static uint32_t transfers;
static const char *tx_error = "";
const char *can_driver_tx_error(void) { return tx_error; }

static bool tx_failed(const char *reason)
{
    tx_error = reason;
    return false;
}

/* ── Send ── */

bool can_driver_send(uint32_t id, bool ext, uint8_t dlc, const uint8_t *data, bool periodic)
{
    if (g_can_state == CAN_STATE_LISTEN) return tx_failed("listen_only");
    if (g_can_state != CAN_STATE_RUNNING) return tx_failed("stopped");
    if (dlc > 8 || (dlc && !data) || id > (ext ? 0x1fffffffu : 0x7ffu))
        return tx_failed("invalid_frame");
    if (CAN_GetFlagStatus(CAN1, CAN_FLAG_BOF) == SET) return tx_failed("bus_off");

    CanTxMsg tx;
    memset(&tx, 0, sizeof(tx));

    if (ext) {
        tx.ExtId = id;
        tx.IDE   = CAN_Id_Extended;
    } else {
        tx.StdId = id;
        tx.IDE   = CAN_Id_Standard;
    }
    tx.RTR = CAN_RTR_Data;
    tx.DLC = (dlc > 8) ? 8 : dlc;
    if (dlc > 0) {
        memcpy(tx.Data, data, tx.DLC);
    }

    uint32_t mask = irq_save();
    if (session_invalid() || (periodic && periodic_revoked())) {
        irq_restore(mask);
        return tx_failed("revoked");
    }
    uint8_t mbox = CAN_Transmit(CAN1, &tx);
    irq_restore(mask);

    if (mbox == CAN_TxStatus_NoMailBox) return tx_failed("no_mailbox");
    extern volatile uint32_t g_sys_tick_ms;
    uint32_t started = g_sys_tick_ms;
    uint32_t timeout = 0xFFFFF;
    while (CAN_TransmitStatus(CAN1, mbox) != CAN_TxStatus_Ok && --timeout) {
        if (session_invalid() || (periodic && periodic_revoked()) || g_sys_tick_ms - started >= 10 ||
            CAN_GetFlagStatus(CAN1, CAN_FLAG_BOF) == SET) {
            timeout = 0;
            break;
        }
    }

    if (!timeout) {
        CAN_CancelTransmit(CAN1, mbox);
        if (session_invalid() || (periodic && periodic_revoked())) return tx_failed("revoked");
        if (CAN_GetFlagStatus(CAN1, CAN_FLAG_BOF) == SET) return tx_failed("bus_off");
        return tx_failed("tx_timeout");
    }
    tx_error = "";
#ifdef PCB_V2
    board_activity(1);
#endif
    ++transfers;
    return true;
}

void CAN1_RX1_IRQHandler(void) __attribute__((interrupt("WCH-Interrupt-fast")));

void CAN1_RX1_IRQHandler(void)
{
    extern void bridge_time(uint32_t *, uint16_t *);
    /* Limit work per interrupt. A nonempty FIFO keeps FMP1 asserted. */
    for (unsigned n = 0; n < 3 && CAN_MessagePending(CAN1, CAN_FIFO1); ++n) {
        rx_time_t stamp;
        bridge_time(&stamp.ms, &stamp.sub_us);
        if (CAN1->RFIFO1 & CAN_RFIFO1_FOVR1) {
            CAN1->RFIFO1 = CAN_RFIFO1_FOVR1;
            ++bridge_stats.fifo_overruns;
        }
        CanRxMsg frame;
        CAN_Receive(CAN1, CAN_FIFO1, &frame);
        if (frame.DLC > 8) {
            ++bridge_stats.invalid_dlc;
            continue;
        }
        stamp.seq = ++bridge_stats.seq;
        stamp.rtr = frame.RTR != 0;
        uint32_t head = rx_head;
        uint32_t used = head - rx_tail;
        if (used >= RX_SIZE) {
            ++bridge_stats.rx_drops;
            continue;
        }
        rx_entry_t *e = &rx_queue[head % RX_SIZE];
        e->stamp = stamp;
        e->ext = frame.IDE == CAN_Id_Extended;
        e->id = e->ext ? frame.ExtId : frame.StdId;
        e->dlc = frame.DLC;
        memcpy(e->data, frame.Data, 8);
        if (used + 1 > bridge_stats.rx_peak) bridge_stats.rx_peak = used + 1;
        __asm volatile ("" ::: "memory");
        rx_head = head + 1;
    }
}

bool can_driver_poll_receive(uint32_t *id, bool *ext, uint8_t *dlc,
                              uint8_t *data, rx_time_t *stamp)
{
    uint32_t tail = rx_tail;
    if (tail == rx_head) return false;
    __asm volatile ("" ::: "memory");
    const rx_entry_t *e = &rx_queue[tail % RX_SIZE];
    *id = e->id;
    *ext = e->ext;
    *dlc = e->dlc;
    *stamp = e->stamp;
    memcpy(data, e->data, 8);
    __asm volatile ("" ::: "memory");
    rx_tail = tail + 1;
#ifdef PCB_V2
    board_activity(0);
#endif
    ++transfers;
    return true;
}

/* ── Bitrate ── */

bool can_driver_set_bitrate(uint32_t bitrate)
{
    if (g_can_state != CAN_STATE_STOPPED) return false;
    if (bitrate != 125000 && bitrate != 250000 &&
        bitrate != 500000 && bitrate != 1000000) return false;
    configured_rate = bitrate;
    return true;
}

/* Filter banks use FINIT and can be changed without rewriting bus mode. */
void can_driver_set_filter(const can_filter_entry_t *filters, uint8_t count)
{
    if (count > MAX_FILTER_ENTRIES || (count && !filters)) return;
    saved_count = count;
    if (count) memcpy(saved_filters, filters, count * sizeof(*filters));
    if (g_can_state != CAN_STATE_STOPPED) apply_filters(saved_filters, count);
}

static void apply_filters(const can_filter_entry_t *filters, uint8_t count)
{
    /* Remove stale banks when replacing a list with fewer filters. */
    CAN1->FCTLR |= CAN_FCTLR_FINIT;
    CAN1->FWR = 0;
    CAN1->FCTLR &= ~CAN_FCTLR_FINIT;
    if (count == 0 || filters == NULL) {
        /* Set pass-all */
        CAN_FilterInitTypeDef f = {0};
        f.CAN_FilterNumber         = 0;
        f.CAN_FilterMode           = CAN_FilterMode_IdMask;
        f.CAN_FilterScale          = CAN_FilterScale_32bit;
        f.CAN_FilterIdHigh         = 0;
        f.CAN_FilterIdLow          = 0;
        f.CAN_FilterMaskIdHigh     = 0;
        f.CAN_FilterMaskIdLow      = 0;
        f.CAN_FilterFIFOAssignment = CAN_Filter_FIFO1;
        f.CAN_FilterActivation     = ENABLE;
        CAN_FilterInit(&f);
    } else {
        if (count > 14) count = 14;

        for (uint8_t i = 0; i < count; i++) {
            CAN_FilterInitTypeDef f = {0};
            f.CAN_FilterNumber = i;
            f.CAN_FilterMode   = CAN_FilterMode_IdMask;
            f.CAN_FilterScale  = CAN_FilterScale_32bit;
            f.CAN_FilterFIFOAssignment = CAN_Filter_FIFO1;
            f.CAN_FilterActivation     = ENABLE;

            if (filters[i].ext) {
                /* Extended ID: 29 bits packed in WCH format */
                f.CAN_FilterIdHigh = (uint16_t)((filters[i].id >> 13) & 0xFFFF);
                f.CAN_FilterIdLow  = (uint16_t)(((filters[i].id & 0x1FFF) << 3) | 0x04);
                f.CAN_FilterMaskIdHigh = (uint16_t)((filters[i].mask >> 13) & 0xFFFF);
                f.CAN_FilterMaskIdLow  = (uint16_t)(((filters[i].mask & 0x1FFF) << 3) | 0x04);
            } else {
                /* Standard ID: 11 bits in upper part of 16-bit field */
                f.CAN_FilterIdHigh = (uint16_t)((filters[i].id & 0x7FF) << 5);
                f.CAN_FilterIdLow  = 0;
                f.CAN_FilterMaskIdHigh = (uint16_t)((filters[i].mask & 0x7FF) << 5);
                f.CAN_FilterMaskIdLow  = 4; /* match IDE too */
            }

            CAN_FilterInit(&f);
        }
    }
}

/* ── Status ── */

void can_driver_get_status(can_status_t *status)
{
    /* Use WCH API functions for error counters */
    status->transfers = transfers;
    status->lec = CAN_GetLastErrorCode(CAN1) >> 4;
    status->tx_errors = CAN_GetLSBTransmitErrorCounter(CAN1);
    status->rx_errors = CAN_GetReceiveErrorCounter(CAN1);

    if (g_can_state != CAN_STATE_STOPPED && CAN_GetFlagStatus(CAN1, CAN_FLAG_BOF) == SET) {
        status->state   = CAN_STATE_BUS_OFF;
        status->bus_off = true;

    } else {
        status->state   = g_can_state;
        status->bus_off = false;
    }
}
