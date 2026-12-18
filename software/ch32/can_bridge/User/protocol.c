/*
 * protocol.c - JSON command protocol implementation
 *
 * Implements the line-delimited JSON protocol defined in docs/protocol.md.
 * Uses minimal, stack-based JSON parsing (no heap allocation, no cJSON dependency).
 */

#ifdef PCB_V2
#include "board_v2.h"
#endif
#include "version.h"
#include <string.h>
#include <stdio.h>
#include <stdarg.h>
#include <ctype.h>
#include "protocol.h"

/* ---- Line buffer ---- */

#define LINE_BUF_SIZE 512

bridge_stats_t bridge_stats;

static char buffer[LINE_BUF_SIZE];
static size_t used;
static bool overflow, ready;

void protocol_reset(void)
{
    used = 0;
    overflow = ready = false;
}

void protocol_feed_byte(char c)
{
    if (ready) return;
    if (c == '\r' || c == '\n') {
        ready = used || overflow;
    } else if (!c || used >= sizeof(buffer) - 1) {
        overflow = true;
    } else {
        buffer[used++] = c;
    }
}

int protocol_get_line(char *line, size_t capacity)
{
    if (!ready || !line || !capacity) return 0;
    size_t n = overflow || used >= capacity ? 0 : used;
    memcpy(line, buffer, n);
    line[n] = 0;
    protocol_reset();
    return (int)n + 1; /* empty invalid line signals an overflow */
}

/* Only the protocol's ASCII tokens, unsigned integers and booleans are accepted. */
static bool take(const char **p, char ch)
{
    while (isspace((unsigned char)**p)) ++*p;
    if (**p != ch) return false;
    ++*p;
    return true;
}

static bool token(const char **p, char *out, size_t len)
{
    if (!take(p, '"')) return false;
    while (**p != '"') {
        if (len <= 1 || (unsigned char)**p < 32 || **p == '\\') return false;
        *out++ = *(*p)++;
        len--;
    }
    *out = 0;
    ++*p;
    return true;
}

static bool number(const char **p, uint32_t *value)
{
    while (isspace((unsigned char)**p)) ++*p;
    if (!isdigit((unsigned char)**p)) return false;
    if (**p == '0' && isdigit((unsigned char)(*p)[1])) return false;
    uint32_t n = 0;
    while (isdigit((unsigned char)**p)) {
        uint32_t digit = *(*p)++ - '0';
        if (n > (UINT32_MAX - digit) / 10) return false;
        n = n * 10 + digit;
    }
    *value = n;
    return true;
}

static bool boolean(const char **p, bool *out)
{
    while (isspace((unsigned char)**p)) ++*p;
    if (!strncmp(*p, "true", 4)) *out = true;
    else if (!strncmp(*p, "false", 5)) *out = false;
    else return false;
    *p += *out ? 4 : 5;
    return true;
}

static bool filters(const char **p, parsed_cmd_t *cmd)
{
    if (!take(p, '[')) return false;
    if (take(p, ']')) return true;
    do {
        if (cmd->set_filter.count == MAX_FILTER_ENTRIES || !take(p, '{')) return false;
        filter_entry_t *f = &cmd->set_filter.entries[cmd->set_filter.count++];
        unsigned seen = 0;
        do {
            char key[12];
            if (!token(p, key, sizeof key) || !take(p, ':')) return false;
            if (!strcmp(key, "id") && !(seen & 1) && number(p, &f->id)) seen |= 1;
            else if (!strcmp(key, "mask") && !(seen & 2) && number(p, &f->mask)) seen |= 2;
            else if (!strcmp(key, "ext") && !(seen & 4) && boolean(p, &f->ext)) seen |= 4;
            else return false;
        } while (take(p, ','));
        if (!take(p, '}') || (seen & 3) != 3 ||
            (f->id | f->mask) > (f->ext ? 0x1fffffffu : 0x7ffu)) return false;
    } while (take(p, ','));
    return take(p, ']');
}

bool protocol_parse(const char *p, parsed_cmd_t *cmd)
{
    if (!cmd) return false;
    memset(cmd, 0, sizeof *cmd);
    if (!p || !take(&p, '{')) return false;
    char key[16], name[24] = {0};
    uint32_t id = 0, period = 0, bitrate = 0;
    bool ext = false;
    uint8_t data[8], count = 0;
    enum { NAME=1, ID=2, EXT=4, DATA=8, PERIOD=16, RATE=32, FILTER=64 };
    unsigned seen = 0;
    do {
        if (!token(&p, key, sizeof key) || !take(&p, ':')) return false;
        if (!strcmp(key, "rid")) {
            if (cmd->rid || !number(&p, &cmd->rid) || !cmd->rid) return false;
            continue;
        }
        unsigned field;
        if (!strcmp(key, "cmd") && token(&p, name, sizeof name)) field = NAME;
        else if (!strcmp(key, "id") && number(&p, &id)) field = ID;
        else if (!strcmp(key, "ext") && boolean(&p, &ext)) field = EXT;
        else if (!strcmp(key, "bitrate") && number(&p, &bitrate)) field = RATE;
        else if (!strcmp(key, "period_ms") && number(&p, &period)) field = PERIOD;
        else if (!strcmp(key, "filter") && filters(&p, cmd)) field = FILTER;
        else if (!strcmp(key, "data") && take(&p, '[')) {
            field = DATA;
            if (!take(&p, ']')) {
                do {
                    uint32_t byte;
                    if (count >= 8 || !number(&p, &byte) || byte > 255) return false;
                    data[count++] = (uint8_t)byte;
                } while (take(&p, ','));
                if (!take(&p, ']')) return false;
            }
        } else return false;
        if (seen & field) return false;
        seen |= field;
    } while (take(&p, ','));
    if (!take(&p, '}') || !take(&p, 0) || !(seen & NAME)) return false;
    if (cmd->rid && strcmp(name, "periodic_start") && strcmp(name, "periodic_stop") &&
        strcmp(name, "periodic_stop_all") && strcmp(name, "get_periodic") &&
        strcmp(name, "heartbeat") && strcmp(name, "set_filter")) return false;
    if (!strcmp(name, "periodic_stop_all")) cmd->cmd = CMD_PERIODIC_STOP_ALL;
    else if (!strcmp(name, "get_periodic")) cmd->cmd = CMD_GET_PERIODIC;
    else if (!strcmp(name, "heartbeat") && cmd->rid) cmd->cmd = CMD_HEARTBEAT;
    else if (!strcmp(name, "can_start")) cmd->cmd = CMD_CAN_START;
    else if (!strcmp(name, "can_listen")) cmd->cmd = CMD_CAN_LISTEN;
    else if (!strcmp(name, "can_stop")) cmd->cmd = CMD_CAN_STOP;
    else if (!strcmp(name, "get_status")) cmd->cmd = CMD_GET_STATUS;
#ifdef IAP_APP
    else if (!strcmp(name, "enter_iap")) cmd->cmd = CMD_ENTER_IAP;
#endif
    else if (!strcmp(name, "led_test")) cmd->cmd = CMD_LED_TEST;
    else if (!strcmp(name, "get_led")) cmd->cmd = CMD_GET_LED;
    else if (!strcmp(name, "get_info")) cmd->cmd = CMD_GET_INFO;
    else if (!strcmp(name, "set_bitrate")) {
        cmd->cmd = CMD_SET_BITRATE;
        cmd->set_bitrate.bitrate = bitrate;
        return seen == (NAME | RATE);
    } else if (!strcmp(name, "set_filter")) {
        cmd->cmd = CMD_SET_FILTER;
        return seen == (NAME | FILTER);
    } else {
        if (!strcmp(name, "send")) cmd->cmd = CMD_SEND;
        if (!(seen & ID) || id > 0x1fffffffu) return false;
        cmd->has_ext = (seen & EXT) != 0;
        if (!ext && id > 0x7ffu && (cmd->has_ext || strcmp(name, "periodic_stop"))) return false;
        if (!strcmp(name, "periodic_stop")) {
            cmd->cmd = CMD_PERIODIC_STOP;
            cmd->frame.id = id;
            cmd->frame.ext = ext;
            return (seen & ~EXT) == (NAME | ID);
        }
        if (!strcmp(name, "periodic_start") && period) cmd->cmd = CMD_PERIODIC_START;
        else if (cmd->cmd != CMD_SEND) return false;
        unsigned required = NAME | ID | DATA;
        if (cmd->cmd == CMD_PERIODIC_START) required |= PERIOD;
        if ((seen & ~EXT) != required) return false;
        cmd->frame.id = id;
        cmd->frame.ext = ext;
        cmd->frame.dlc = count;
        memcpy(cmd->frame.data, data, count);
        cmd->frame.period_ms = period;
        return true;
    }
    return seen == NAME;
}

/* Never return a positive length for a partial JSON line. */
int json_format(char *out, size_t cap, const char *fmt, ...)
{
    if (!cap || !out) return 0;
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(out, cap, fmt, ap);
    va_end(ap);
    if (n < 0 || (size_t)n >= cap) {
        out[0] = 0;
        return 0;
    }
    return n;
}

int protocol_build_response(const char *cmd_name, bool ok, const char *message,
                             char *out, size_t max_len)
{
    return json_format(out, max_len,
        "{\"type\":\"response\",\"cmd\":\"%s\",\"status\":\"%s\",\"message\":\"%s\"}\n",
        cmd_name ? cmd_name : "unknown",
        ok ? "ok" : "error",
        message ? message : "");
}

int protocol_build_rx_frame(uint32_t id, bool ext, uint8_t dlc,
                             const uint8_t *data, const rx_time_t *stamp,
                             char *out, size_t max_len)
{
    if (!out || !max_len) return 0;
    int pos = snprintf(out, max_len,
        "{\"type\":\"rx\",\"id\":%lu,\"ext\":%s,\"dlc\":%u,\"data\":[",
        (unsigned long)id, ext ? "true" : "false", dlc);

    /* Guard against initial snprintf overflow */
    if (pos < 0 || (size_t)pos >= max_len) {
        out[max_len > 0 ? max_len - 1 : 0] = '\0';
        return 0;
    }

    for (uint8_t i = 0; !stamp->rtr && i < dlc; i++) {
        int remaining = (int)max_len - pos;
        if (remaining <= 1) return 0;  /* no room */
        int added = snprintf(out + pos, (size_t)remaining, "%s%u",
                             i > 0 ? "," : "", data ? data[i] : 0);
        if (added < 0 || added >= remaining) return 0;
        pos += added;
    }

    int remaining = (int)max_len - pos;
    if (remaining > 1) {
        char coarse[11] = "";
        if (stamp->ms) snprintf(coarse, sizeof coarse, "%lu", (unsigned long)stamp->ms);
        int added = snprintf(out + pos, (size_t)remaining,
            "],\"timestamp_ms\":%lu,\"timestamp_us\":%s%0*u,\"seq\":%lu,\"rtr\":%s}\n",
            (unsigned long)stamp->ms, coarse, stamp->ms ? 3 : 1, stamp->sub_us,
            (unsigned long)stamp->seq, stamp->rtr ? "true" : "false");
        if (added > 0 && added < remaining) return pos + added;
    }

    return 0;
}

int protocol_build_status(const char *state, int tx_errors, int rx_errors,
                           bool bus_off, unsigned lec, char *out, size_t max_len)
{
    return json_format(out, max_len,
        "{\"type\":\"status\",\"state\":\"%s\",\"tx_errors\":%d,"
        "\"rx_errors\":%d,\"bus_off\":%s,\"lec\":%u,"
        "\"rx_seq\":%lu,\"fifo_overruns\":%lu,\"usb_failures\":%lu,"
        "\"invalid_dlc\":%lu,\"command_overflows\":%lu,\"rx_drops\":%lu,\"rx_peak\":%lu}\n",
        state ? state : "unknown", tx_errors, rx_errors,
        bus_off ? "true" : "false", lec,
        (unsigned long)bridge_stats.seq, (unsigned long)bridge_stats.fifo_overruns,
        (unsigned long)bridge_stats.usb_failures, (unsigned long)bridge_stats.invalid_dlc,
        (unsigned long)bridge_stats.command_overflows,
        (unsigned long)bridge_stats.rx_drops, (unsigned long)bridge_stats.rx_peak);
}

int protocol_build_info(const char *firmware, const char *version,
                         const char *hw, const char *clock, char *out, size_t max_len)
{
    return json_format(out, max_len,
        "{\"type\":\"info\",\"firmware\":\"%s\",\"version\":\"%s\","
#ifdef PCB_V2
        "\"hw\":\"%s\",\"hw_version\":\"%s\","
        "\"board_adc\":%d,\"mode_sw\":%u,"
#else
        "\"hw\":\"%s\",\"hw_version\":\"" PCB_VERSION "\","
#endif
        "\"clock\":\"%s\",\"periodic_v2\":true,\"listen_only\":true,\"rx_stats\":true,\"filter_rid\":true}\n",
        firmware ? firmware : "unknown",
        version ? version : "0.0.0",
        hw ? hw : "unknown",
#ifdef PCB_V2
        board_v2_detected() ? PCB_VERSION : "unknown", board_adc, board_mode,
#endif
        clock);
}
