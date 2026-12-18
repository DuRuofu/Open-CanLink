/*
 * Main.c - open-can-link CH32 USB-CAN Bridge Firmware
 *
 * USB CDC <=> CAN Bridge with JSON protocol.
 * Architecture: bare-metal super loop + ISR callbacks.
 *
 * Hardware:
 *   CH32V203C8T6 @ 96MHz
 *   CAN1 Remap1: PB9=TX, PB8=RX, PA2=STB (V1 TJA1051T / V2 isolated CA-IF1051HS)
 *   USB CDC: PA11=D-, PA12=D+ (WCH USBLIB)
 *   Debug UART: PA9=TX (USART1, 115200)
 *   WS2812 LED: V1 PA7 / V2 PA8
 */

#ifdef PCB_V2
#include "board_v2.h"
#endif
#include "version.h"
#include "debug.h"
#include "iap.h"
#include "ch32v20x.h"
#include <string.h>

/* USB library */
#include "usb_lib.h"
#include "usb_desc.h"
#include "hw_config.h"
#include "usb_pwr.h"
#include "usb_prop.h"

/* Application modules */
#include "can_driver.h"
#include "protocol.h"
#include "command_handler.h"
#include "ws2812.h"
#include "ring_buffer.h"
#include "usb_tx.h"

/* ── USB CDC globals ── */

ring_buffer_t g_usb_rx_ring;               /* USB EP2 → main loop */
extern volatile uint8_t USBD_Endp3_Busy;   /* from usb_endp.c */
static volatile bool reset_tx;
bool session_invalid(void) { return g_usb_rx_ring.invalid; }
void usb_session_end(void)
{
    ring_buffer_invalidate_isr(&g_usb_rx_ring);
    reset_tx = true;
}

/* ── System tick (incremented by TIM2 ISR every 1ms) ── */

extern volatile uint32_t g_sys_tick_ms;
/* Snapshot before the debug probe changes the PLL configuration. */
const char *bridge_clock;
uint32_t led_grb;
static uint32_t test_start;
static bool testing;
static uint32_t identified_session, flash_start;
static bool flashing;

static void update_led(uint32_t now)
{
    static uint32_t previous, activity_start;
    static bool active;
    static const uint32_t rgb[] = {WS2812_RED, WS2812_GREEN, WS2812_BLUE};
    can_status_t st;
    can_driver_get_status(&st);
    if (previous != st.transfers) {
        previous = st.transfers;
        if (!active) {
            active = true;
            activity_start = now;
        }
    }
    if (now - activity_start >= 180) active = false;
    uint32_t step = (now - test_start) / 600;
    if (step >= 3) testing = false;

    if (now - flash_start >= 300) flashing = false;
    if (st.bus_off) led_grb = WS2812_RED;
#ifndef PCB_V2
    else if (!GPIO_ReadInputDataBit(GPIOB, GPIO_Pin_4)) led_grb = 0x101010;
#endif
    else if (flashing) led_grb = 0x282828; /* one white connection pulse */
    else if (testing) led_grb = rgb[step];
    else if (st.state == CAN_STATE_STOPPED) led_grb = WS2812_BLUE;
    else if (active && now - activity_start < 90) led_grb = 0x101010;
    else if (st.state == CAN_STATE_LISTEN) led_grb = 0x100010; /* cyan */
    else led_grb = WS2812_GREEN;
#ifdef PCB_V2
    board_tick(now, testing, step);
#endif
    ws2812_set_packed(led_grb);
    ws2812_update();
}

/* ── Forward declarations ── */

void tim2_init(void);

/* ════════════════════════════════════════════════════════════════════ */

int main(void)
{
    /* ── 1. Core setup ── */
    NVIC_PriorityGroupConfig(NVIC_PriorityGroup_1);
    SystemCoreClockUpdate();
    bridge_clock = (RCC->CFGR0 & RCC_PLLSRC) ? "HSE" : "HSI";
    Delay_Init();
    USART_Printf_Init(115200);

    printf("\r\n");
    printf("=============================================\r\n");
    printf("  open-can-link Bridge Firmware v" BRIDGE_VERSION " PCB v" PCB_VERSION "\r\n");
#ifdef PCB_V2
    printf("  HW: " BRIDGE_HW "\r\n");
#else
    printf("  HW: CH32V203C8T6 + TJA1051T\r\n");
#endif
    printf("  F_CPU: %u Hz\r\n", (unsigned int)SystemCoreClock);
    printf("=============================================\r\n");

    /* ── 2. Peripherals ── */
    ring_buffer_init(&g_usb_rx_ring);

    ws2812_init();
    ws2812_set_packed(WS2812_BLUE);
    ws2812_update();

    /* CAN: PB9=TX, PB8=RX, PA2=STB, 500kbps default */
    can_driver_init(GPIO_Pin_9, GPIO_Pin_8, GPIO_Pin_2, 500000);
#ifdef PCB_V2
    board_init();
#else
    GPIO_InitTypeDef key = { .GPIO_Pin = GPIO_Pin_4, .GPIO_Mode = GPIO_Mode_IPU };
    GPIO_Init(GPIOB, &key);
#endif
    command_handler_init();

    /* ── 3. System tick (100μs → 1ms) ── */
    tim2_init();

    /* ── 4. USB CDC ── */
    Set_USBConfig();
    USB_Init();
    USB_Interrupts_Config();

    printf("Bridge ready. CAN stopped.\r\n");
    printf("Send {\"cmd\":\"can_start\"} to begin.\r\n");

    /* ════════════════════════════════════════════════════════════════
     * Main Loop
     * ════════════════════════════════════════════════════════════════ */

    uint32_t last_periodic = 0;

    uint32_t last_led = 0;
    test_start = g_sys_tick_ms;
    testing = true;

    while (1)
    {
        if (ring_buffer_resync(&g_usb_rx_ring)) {
            protocol_reset();
            command_handler_init();
        }
        if (reset_tx) {
            reset_tx = false;
            usb_tx_reset();
        }
        usb_tx_poll();
        /*
         * A. CAN → USB
         *    Drain the CAN1 RX1 software queue. On frame received, build JSON and
         *    send to host via USB CDC bulk-IN endpoint.
         */
        {
            uint32_t can_id;
            bool     can_ext;
            uint8_t  can_dlc;
            uint8_t  can_data[8];
            rx_time_t can_ts;

            if (usb_tx_ready() && can_driver_poll_receive(&can_id, &can_ext, &can_dlc,
                                         can_data, &can_ts)) {
                char json_line[256];
                int len = protocol_build_rx_frame(can_id, can_ext, can_dlc,
                                                   can_data, &can_ts,
                                                   json_line, sizeof(json_line));
                if (len > 0) {
                    usb_tx_submit(json_line, false);
                }

            }
        }

        /*
         * B. USB → CAN
         *    Drain ring buffer filled by EP2_OUT_Callback ISR.
         *    Feed bytes to protocol line parser, process complete
         *    JSON commands.
         */
        {
            uint8_t byte;
            while (!session_invalid() && ring_buffer_read(&g_usb_rx_ring, &byte)) {
                protocol_feed_byte((char)byte);
                if (byte == '\n' || byte == '\r') break;
            }

            char line[512];
            while (protocol_get_line(line, sizeof(line)) > 0) {
                parsed_cmd_t cmd;
                if (protocol_parse(line, &cmd)) {
                    if (session_invalid()) break;
                    if (cmd.cmd == CMD_GET_INFO) {
                        uint32_t session = cdc_session;
                        if (session != identified_session) {
                            identified_session = session;
                            testing = false;
                            flash_start = g_sys_tick_ms;
                            flashing = true;
                        }
                    } else if (cmd.cmd == CMD_LED_TEST) {
                        flashing = false;
                        test_start = g_sys_tick_ms;
                        testing = true;
                    }
                    static char response[320];
                    int rlen = command_handler_process(&cmd, response,
                                                        sizeof(response));
                    if (rlen > 0 && !session_invalid() && usb_tx_submit(response, true)) {
#ifdef IAP_APP
                        if (cmd.cmd == CMD_ENTER_IAP) {
                            /* CAN is stopped. Drain the acknowledgement before resetting. */
                            uint32_t start = g_sys_tick_ms;
                            while ((!usb_tx_ready() || USBD_Endp3_Busy) &&
                                   !session_invalid() && g_sys_tick_ms - start < 150)
                                usb_tx_poll();
                            if (session_invalid() || !usb_tx_ready() || USBD_Endp3_Busy) break;
                            Delay_Ms(80);
                            IAP_REQUEST[0] = IAP_KEY;
                            IAP_REQUEST[1] = ~IAP_KEY;
                            NVIC_SystemReset();
                        }
#endif
                    }
                } else {
                    /* Invalid JSON */
                    char err_resp[128];
                    bool frame_error = cmd.cmd == CMD_SEND;
                    int rlen = protocol_build_response(frame_error ? "send" : NULL, false,
                                frame_error ? "invalid_frame" : "Invalid command or parameters",
                                err_resp, sizeof(err_resp));
                    if (rlen > 0) usb_tx_submit(err_resp, true);
                }
            }
        }

        /*
         * C. Periodic CAN transmit (every 1ms)
         */
        if (g_sys_tick_ms - last_periodic >= 1) {
            command_handler_periodic_tick();
            last_periodic = g_sys_tick_ms;
        }

        if (g_sys_tick_ms - last_led >= 20) {
            last_led = g_sys_tick_ms;
            update_led(last_led);
        }
        usb_tx_poll();
    }
}
