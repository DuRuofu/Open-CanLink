#include "usb_tx.h"
#include "protocol.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

bridge_stats_t bridge_stats;
static char output[256];
static unsigned used, zlp;
static bool busy;

bool usb_tx_packet(const uint8_t *bytes, uint16_t length)
{
    if (busy) return false;
    assert(length <= 64 && used + length < sizeof output);
    if (!length) ++zlp;
    memcpy(output + used, bytes, length);
    used += length;
    return true;
}

int main(void)
{
    char frame[129];
    memset(frame, 'x', 127);
    frame[127] = '\n';
    frame[128] = 0;
    assert(usb_tx_submit(frame, false));
    usb_tx_poll();
    busy = true;
    for (int i = 0; i < 10000; ++i) usb_tx_poll();
    assert(used == 64 && !usb_tx_ready());
    for (int i = 0; i < 3; ++i) assert(usb_tx_submit("ok\n", true));
    assert(!usb_tx_submit("full\n", true) && bridge_stats.usb_failures == 1);
    busy = false;
    while (!usb_tx_ready()) usb_tx_poll();
    assert(zlp == 1 && !memcmp(frame, output, 128) && !strcmp(output+128, "ok\nok\nok\n"));
    assert(usb_tx_submit("pending\n", true));
    usb_tx_reset();
    assert(usb_tx_ready() && bridge_stats.usb_failures == 2);
    puts("PASS: busy endpoint, intact suffix, ZLP, control queue, reset");
}
