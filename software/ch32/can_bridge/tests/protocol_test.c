#include "protocol.h"
#include "ring_buffer.h"
static bool revoked;
void periodic_revoke(void) { revoked = true; }
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    parsed_cmd_t c;
    char line[512];
    const char *stream = "{\"cmd\":\"get_info\"}\r\n{\"cmd\":\"get_status\"}\n";
    int lines = 0;
    for (; *stream; ++stream) {
        protocol_feed_byte(*stream);
        if (protocol_get_line(line, sizeof line)) {
            assert(protocol_parse(line, &c));
            assert(c.cmd == (lines ? CMD_GET_STATUS : CMD_GET_INFO));
            ++lines;
        }
    }
    assert(lines == 2);
    assert(protocol_parse("{\"cmd\":\"led_test\"}", &c) && c.cmd == CMD_LED_TEST);
    assert(protocol_parse("{\"cmd\":\"get_led\"}", &c) && c.cmd == CMD_GET_LED);
    assert(protocol_parse("{\"cmd\":\"enter_iap\"}", &c) && c.cmd == CMD_ENTER_IAP);
    assert(!protocol_parse("{\"cmd\":\"enter_iap\",\"id\":1}", &c));
    for (int i = 0; i < 700; ++i) protocol_feed_byte('x');
    protocol_feed_byte('\n');
    assert(protocol_get_line(line, sizeof line) == 1 && !protocol_parse(line, &c));
    assert(protocol_parse("{\"cmd\":\"can_start\"}", &c) && c.cmd == CMD_CAN_START);
    assert(protocol_parse("{\"cmd\":\"can_stop\"}", &c) && c.cmd == CMD_CAN_STOP);
    assert(protocol_parse("{\"cmd\":\"set_bitrate\",\"bitrate\":500000}", &c));
    assert(c.set_bitrate.bitrate == 500000);
    assert(protocol_parse("{\"cmd\":\"set_filter\",\"filter\":[{\"id\":1,\"mask\":2047},{\"ext\":true,\"mask\":536870911,\"id\":32}]}", &c));
    assert(c.set_filter.count == 2 && c.set_filter.entries[1].ext);
    assert(protocol_parse("{\"cmd\":\"set_filter\",\"filter\":[]}", &c) && !c.set_filter.count);
    assert(protocol_parse("{\"cmd\":\"periodic_start\",\"id\":1,\"period_ms\":7,\"data\":[]}", &c));
    assert(c.frame.period_ms == 7 && !c.frame.dlc);
    assert(protocol_parse("{\"cmd\":\"periodic_stop\",\"id\":1}", &c));
    assert(protocol_parse("{\"data\":[0,1,2,3,4,5,6,255],\"id\":536870911,\"ext\":true,\"cmd\":\"send\"}", &c));
    assert(c.frame.dlc == 8 && c.frame.data[7] == 255 && c.frame.id == 0x1fffffff);
    const char *bad[] = {
        "{\"cmd\":\"send\",\"id\":2048,\"data\":[]}",
        "{\"cmd\":\"send\",\"id\":1,\"data\":[-1]}",
        "{\"cmd\":\"send\",\"id\":1,\"data\":[256]}",
        "{\"cmd\":\"send\",\"id\":1,\"data\":[0,1,2,3,4,5,6,7,8]}",
        "{\"cmd\":\"send\",\"id\":4294967296,\"data\":[]}",
        "{\"cmd\":\"send\",\"id\":1,\"id\":2,\"data\":[]}",
        "{\"cmd\":\"periodic_start\",\"id\":1,\"data\":[],\"period_ms\":0}",
        "{\"cmd\":\"set_filter\",\"filter\":[{}]}",
        "{\"cmd\":\"can_start\"", "{\"cmd\":\"can_start\"}junk", ""
    };
    for (size_t i = 0; i < sizeof bad / sizeof *bad; ++i) assert(!protocol_parse(bad[i], &c));
    rx_time_t ts = {.ms = 0, .sub_us = 7};
    uint8_t data[8] = {255};
    protocol_build_rx_frame(1, false, 1, data, &ts, line, sizeof line);
    assert(strstr(line, "\"timestamp_us\":7,"));
    ts.ms = UINT32_MAX;
    ts.rtr = true;
    bridge_stats.seq = UINT32_MAX;
    protocol_build_rx_frame(1, true, 1, data, &ts, line, sizeof line);
    assert(strstr(line, "\"timestamp_us\":4294967295007,") && strstr(line, "\"data\":[]"));
    ring_buffer_t ring;
    ring_buffer_init(&ring);
    for (unsigned i = 0; i < RING_BUFFER_SIZE; ++i) ring_buffer_write_isr(&ring, 'x');
    assert(revoked && bridge_stats.command_overflows == 1 && ring.tail == 0);
    uint8_t byte;
    while (ring_buffer_read(&ring, &byte)) protocol_feed_byte(byte);
    for (const char *p = "{\"cmd\":\"can_start\"}\n{\"cmd\":\"get_info\"}\n"; *p; ++p)
        ring_buffer_write_isr(&ring, *p);
    while (ring_buffer_read(&ring, &byte)) {
        protocol_feed_byte(byte);
        if (byte == '\n') break;
    }
    assert(protocol_get_line(line, sizeof line) && !protocol_parse(line, &c));
    while (ring_buffer_read(&ring, &byte)) protocol_feed_byte(byte);
    assert(protocol_get_line(line, sizeof line) && protocol_parse(line, &c) && c.cmd == CMD_GET_INFO);
    assert(!protocol_build_response("send", true, "", line, 4));
    assert(!protocol_build_status("running", 0, 0, false, 0, line, 8));
    assert(!protocol_build_info("test", "1", "ch32", "HSE", line, 8));
    assert(!protocol_build_rx_frame(1, false, 1, data, &ts, line, 55));
    ring_buffer_init(&ring);
    for (const char *p = "{\"cmd\":\"can_start\"}\n"; *p; ++p) ring_buffer_write_isr(&ring, *p);
    ring_buffer_invalidate_isr(&ring);
    for (const char *p = "{\"cmd\":\"get_info\"}\n"; *p; ++p) ring_buffer_write_isr(&ring, *p);
    assert(ring_buffer_resync(&ring));
    protocol_reset();
    while (ring_buffer_read(&ring, &byte)) protocol_feed_byte(byte);
    assert(protocol_get_line(line, sizeof line) && protocol_parse(line, &c) && c.cmd == CMD_GET_INFO);
    puts("PASS: 12 commands, stream framing, oversize recovery, invalid frames");
}
