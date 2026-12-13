#include "usb_tx.h"
#include "protocol.h"
#include <string.h>

#define SLOTS 4
#define PACKET 64
static struct {
    uint16_t length;
    uint8_t data[320];
} slots[SLOTS];
static unsigned head, count, offset;

bool usb_tx_ready(void) { return count == 0; }

void usb_tx_reset(void)
{
    bridge_stats.usb_failures += count;
    head = count = offset = 0;
}

bool usb_tx_submit(const char *line, bool control)
{
    size_t len = strlen(line);
    if (count == SLOTS || (!control && count) || !len ||
        len > sizeof slots[0].data || line[len-1] != '\n') {
        ++bridge_stats.usb_failures;
        return false;
    }
    unsigned i = (head + count) % SLOTS;
    memcpy(slots[i].data, line, len);
    slots[i].length = len;
    ++count;
    return true;
}

/* Main loop only. A busy endpoint leaves the whole unsent suffix intact.
 * An exact multiple of 64 needs a final zero-length packet. */
void usb_tx_poll(void)
{
    if (!count) return;
    unsigned n = slots[head].length - offset;
    if (n > PACKET) n = PACKET;
    if (!usb_tx_packet(slots[head].data + offset, n)) return;
    if (n == PACKET) {
        offset += n;
    } else {
        offset = 0;
        head = (head + 1) % SLOTS;
        --count;
    }
}
