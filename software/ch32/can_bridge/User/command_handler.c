/*
 * command_handler.c - JSON command processing for open-can-link CH32
 *
 * Ported from ESP32 firmware. Key differences:
 *   - No FreeRTOS — mutex removed (single-threaded main loop)
 *   - can_driver_send() returns bool instead of esp_err_t
 *   - get_info reports CH32V203 hardware
 */

#ifdef PCB_V2
#include "board_v2.h"
#endif
#include "version.h"
#include "irq_guard.h"
#include "ws2812.h"
#include "command_handler.h"
#include "can_driver.h"
#include "protocol.h"
#include <string.h>
#include <stdio.h>

/* ── Constants ── */

#define MAX_PERIODIC_FRAMES 4

/* ── Periodic frame state ── */

typedef struct {
    bool     active;
    uint32_t id;
    bool     ext;
    uint8_t  data[8];
    uint8_t  dlc;
    uint32_t period_ms;
    uint32_t last_send_ms;
} periodic_frame_t;

static periodic_frame_t s_periodic[MAX_PERIODIC_FRAMES];
extern volatile uint32_t g_sys_tick_ms;
extern const char *bridge_clock;

/* Only the main loop mutates slots. Interrupts latch expiry even during USB waits. */
static volatile uint32_t renewed_ms;
static volatile uint32_t lease;
static volatile bool revoked;
static const char *periodic_fault;

void periodic_revoke(void) { revoked = true; }
bool periodic_revoked(void) { return revoked; }

void periodic_watchdog(void)
{
    if (lease && g_sys_tick_ms - renewed_ms >= 200u) periodic_revoke();
}

void command_handler_init(void)
{
    lease = 0;
    periodic_fault = NULL;
    revoked = false;
    for (int i = 0; i < MAX_PERIODIC_FRAMES; i++) {
        s_periodic[i].active = false;
    }
}

static void check_lease(void)
{
    periodic_watchdog();
    if (lease) {
        can_status_t status;
        can_driver_get_status(&status);
        if (status.state != CAN_STATE_RUNNING) periodic_revoke();
    }
    if (revoked) command_handler_init();
}

static int snapshot(const char *name, uint32_t rid, bool ok, const char *error,
                    char *out, size_t cap)
{
    int n = snprintf(out, cap,
        "{\"type\":\"response\",\"cmd\":\"%s\",\"rid\":%lu,\"status\":\"%s\","
        "\"message\":\"%s\",\"tasks\":[", name, (unsigned long)rid, ok ? "ok" : "error", error);
    if (n < 0 || (size_t)n >= cap) return 0;
    bool any = false;
    for (int i = 0; i < MAX_PERIODIC_FRAMES; ++i) {
        periodic_frame_t *p = &s_periodic[i];
        if (!p->active) continue;
        int k = snprintf(out+n, cap-n, "%s[%lu,%d]", any ? "," : "", (unsigned long)p->id, p->ext);
        if (k < 0 || (size_t)k >= cap-n) return 0;
        n += k;
        any = true;
    }
    if (!any) lease = 0;
    if (cap-n < 4) return 0;
    memcpy(out+n, "]}\n", 4);
    return n+3;
}

int command_handler_process(const parsed_cmd_t *cmd, char *out, size_t max_len)
{
    if (!cmd || !out || max_len == 0) return 0;

    bool        ok     = true;
    const char *errmsg = "";

    if (session_invalid()) return 0;
    check_lease();
    switch (cmd->cmd) {

    case CMD_CAN_START:
    case CMD_CAN_LISTEN:
#ifdef PCB_V2
        if (!board_v2_detected()) { errmsg = "Check PCB ID divider"; break; }
#endif
        ok = can_driver_start(cmd->cmd == CMD_CAN_LISTEN);
        if (!ok) errmsg = "Start failed: stop CAN before switching mode";
        break;

    case CMD_ENTER_IAP:
    case CMD_CAN_STOP:
        can_driver_stop();
        command_handler_init();
        break;

    case CMD_SET_BITRATE:
        if (cmd->set_bitrate.bitrate == 125000 ||
            cmd->set_bitrate.bitrate == 250000 ||
            cmd->set_bitrate.bitrate == 500000 ||
            cmd->set_bitrate.bitrate == 1000000) {
            ok = can_driver_set_bitrate(cmd->set_bitrate.bitrate);
            if (!ok) errmsg = "Stop CAN before configuring bitrate";
        } else {
            ok     = false;
            errmsg = "Unsupported bitrate (use 125000/250000/500000/1000000)";
        }
        break;

    case CMD_SET_FILTER: {
        can_filter_entry_t entries[MAX_FILTER_ENTRIES];
        for (unsigned i = 0; i < cmd->set_filter.count; ++i) {
            const filter_entry_t *f = &cmd->set_filter.entries[i];
            entries[i] = (can_filter_entry_t){f->id, f->mask, f->ext};
        }
        can_driver_set_filter(entries, cmd->set_filter.count);
        if (cmd->rid)
            return json_format(out, max_len,
                "{\"type\":\"response\",\"cmd\":\"set_filter\",\"rid\":%lu,\"status\":\"ok\",\"message\":\"\"}\n",
                (unsigned long)cmd->rid);
        break;
    }

    case CMD_SEND:
        ok = can_driver_send(cmd->frame.id, cmd->frame.ext,
                              cmd->frame.dlc, cmd->frame.data, false);
        if (!ok) {
            can_status_t st;
            can_driver_get_status(&st);
            return json_format(out, max_len,
                "{\"type\":\"response\",\"cmd\":\"send\",\"status\":\"error\","
                "\"message\":\"%s\",\"lec\":%u,\"tx_errors\":%u,\"rx_errors\":%u}\n",
                can_driver_tx_error(), st.lec, st.tx_errors, st.rx_errors);
        }
        break;

    case CMD_PERIODIC_START: {
        can_status_t status;
        can_driver_get_status(&status);
        if (status.state != CAN_STATE_RUNNING) {
            ok = false;
            errmsg = status.state == CAN_STATE_LISTEN ? "listen_only" :
                     status.state == CAN_STATE_BUS_OFF ? "bus_off" : "CAN not running";
            break;
        }
        if (!cmd->rid) {
            ok = false;
            errmsg = "Requires rid and heartbeat";
            break;
        }
        int slot = -1;
        for (int i = 0; i < MAX_PERIODIC_FRAMES; i++) {
            if (s_periodic[i].active && s_periodic[i].id == cmd->frame.id &&
                s_periodic[i].ext == cmd->frame.ext) {
                slot = i;
                break;
            }
        }
        if (slot < 0) {
            for (int i = 0; i < MAX_PERIODIC_FRAMES; i++) {
                if (!s_periodic[i].active) {
                    slot = i;
                    break;
                }
            }
        }
        if (slot < 0) {
            ok     = false;
            errmsg = "No free periodic slot (max 4)";
        } else {
            uint32_t mask = irq_save();
            periodic_watchdog();
            if (revoked || session_invalid()) {
                irq_restore(mask);
                command_handler_init();
                ok = false;
                errmsg = "revoked";
                break;
            }
            periodic_fault = NULL;
            renewed_ms = g_sys_tick_ms;
            lease = cmd->rid;
            s_periodic[slot].active       = true;
            s_periodic[slot].id           = cmd->frame.id;
            s_periodic[slot].ext          = cmd->frame.ext;
            s_periodic[slot].dlc          = cmd->frame.dlc;
            memcpy(s_periodic[slot].data, cmd->frame.data, 8);
            s_periodic[slot].period_ms    = cmd->frame.period_ms;
            s_periodic[slot].last_send_ms = renewed_ms;
            irq_restore(mask);
        }
        break;
    }

    case CMD_PERIODIC_STOP: {
        periodic_frame_t *match = NULL;
        for (int i = 0; i < MAX_PERIODIC_FRAMES; i++) {
            periodic_frame_t *p = &s_periodic[i];
            if (!p->active || p->id != cmd->frame.id ||
                (cmd->has_ext && p->ext != cmd->frame.ext)) continue;
            if (match) {
                ok = false;
                errmsg = "Ambiguous ID: specify ext";
                break;
            }
            match = p;
        }
        if (ok && match) match->active = false;
        break;
    }
    case CMD_PERIODIC_STOP_ALL:
        command_handler_init();
        break;
    case CMD_GET_PERIODIC:
        break;
    case CMD_HEARTBEAT: {
        uint32_t mask = irq_save();
        periodic_watchdog();
        if (!revoked && !session_invalid() && lease && lease == cmd->rid)
            renewed_ms = g_sys_tick_ms;
        else {
            ok = false;
            errmsg = periodic_fault ? periodic_fault : "Periodic lease inactive";
        }
        irq_restore(mask);
        if (revoked) command_handler_init();
        break;
    }
    case CMD_GET_STATUS: {
        can_status_t st;
        can_driver_get_status(&st);
        const char *state_str = "stopped";
        if (st.state == CAN_STATE_RUNNING) state_str = "running";
        else if (st.state == CAN_STATE_LISTEN) state_str = "listen_only";
        else if (st.state == CAN_STATE_BUS_OFF) state_str = "bus_off";
        return protocol_build_status(state_str, st.tx_errors, st.rx_errors,
                                      st.bus_off, st.lec, out, max_len);
    }

    case CMD_LED_TEST:
        return protocol_build_response("led_test", true, "", out, max_len);

    case CMD_GET_LED: {
        extern uint32_t led_grb;
#ifdef PCB_V2
        return json_format(out, max_len,
            "{\"type\":\"led\",\"grb\":%lu,\"pa8_grb\":%ld,\"dma_done\":%u,\"dma_error\":%u,"
            "\"tx_led\":%u,\"rx_led\":%u,\"standby\":%u}\n",
            (unsigned long)led_grb, (long)ws2812_readback(), !!DMA_GetFlagStatus(DMA1_FLAG_TC5),
            !!DMA_GetFlagStatus(DMA1_FLAG_TE5), !(GPIOB->INDR & GPIO_Pin_12),
            !(GPIOB->INDR & GPIO_Pin_13), !!(GPIOA->INDR & GPIO_Pin_2));
#else
        return json_format(out, max_len,
            "{\"type\":\"led\",\"grb\":%lu,\"pa7_grb\":%ld,\"dma_done\":%u,\"dma_error\":%u}\n",
            (unsigned long)led_grb, (long)ws2812_readback(), !!DMA_GetFlagStatus(DMA1_FLAG_TC3),
            !!DMA_GetFlagStatus(DMA1_FLAG_TE3));
#endif
    }

    case CMD_GET_INFO:
        return protocol_build_info("open-can-link", BRIDGE_VERSION,
                                    BRIDGE_HW, bridge_clock, out, max_len);

    default:
        ok     = false;
        errmsg = "Unknown command";
        break;
    }

    /* ── Build standard response ── */

    const char *cmd_name = "unknown";
    switch (cmd->cmd) {
    case CMD_ENTER_IAP:      cmd_name = "enter_iap";      break;
    case CMD_CAN_LISTEN:     cmd_name = "can_listen"; break;
    case CMD_CAN_START:      cmd_name = "can_start";      break;
    case CMD_CAN_STOP:       cmd_name = "can_stop";       break;
    case CMD_SET_BITRATE:    cmd_name = "set_bitrate";    break;
    case CMD_SET_FILTER:     cmd_name = "set_filter";     break;
    case CMD_SEND:           cmd_name = "send";           break;
    case CMD_PERIODIC_START: cmd_name = "periodic_start"; break;
    case CMD_PERIODIC_STOP:  cmd_name = "periodic_stop";  break;
    case CMD_PERIODIC_STOP_ALL: cmd_name = "periodic_stop_all"; break;
    case CMD_GET_PERIODIC: cmd_name = "get_periodic"; break;
    case CMD_HEARTBEAT: cmd_name = "heartbeat"; break;
    default: break;
    }

    if (cmd->cmd >= CMD_PERIODIC_START && cmd->cmd <= CMD_HEARTBEAT) {
        int n = snapshot(cmd_name, cmd->rid, ok, errmsg, out, max_len);
        if (revoked && (cmd->cmd == CMD_PERIODIC_START || cmd->cmd == CMD_HEARTBEAT)) {
            command_handler_init();
            return snapshot(cmd_name, cmd->rid, false, "revoked", out, max_len);
        }
        return n;
    }
    return protocol_build_response(cmd_name, ok, errmsg, out, max_len);
}

/* ── Periodic tick ── */

void command_handler_periodic_tick(void)
{
    check_lease();
    if (!lease) return;
    uint32_t now = g_sys_tick_ms;

    for (int i = 0; i < MAX_PERIODIC_FRAMES; i++) {
        if (!s_periodic[i].active) continue;

        periodic_frame_t *pf = &s_periodic[i];
        uint32_t elapsed = now - pf->last_send_ms;

        /* Handle timer wraparound */
        if (elapsed >= pf->period_ms) {
            if (revoked || !can_driver_send(pf->id, pf->ext, pf->dlc, pf->data, true)) {
                const char *reason = revoked ? "revoked" : can_driver_tx_error();
                command_handler_init();
                periodic_fault = reason;
                return;
            }
            pf->last_send_ms = now;
        }
    }
}
