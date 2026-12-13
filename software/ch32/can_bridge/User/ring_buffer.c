/*
 * ring_buffer.c - lock-free circular buffer implementation
 */

#include "ring_buffer.h"
#ifdef IAP_APP
#include "protocol.h"
#include "command_handler.h"
#endif

void ring_buffer_init(ring_buffer_t *rb)
{
    rb->discarding = false;
    rb->head = 0;
    rb->tail = 0;
}

void ring_buffer_write_isr(ring_buffer_t *rb, uint8_t byte)
{
    uint16_t next = (uint16_t)(rb->head + 1);

    if (next >= RING_BUFFER_SIZE) {
        next = 0;
    }

    /* Reserve one byte for a poison marker. Never let a truncated command
     * be joined with a later one, even when its delimiter was dropped. */
    if (rb->discarding) {
        if (byte != '\n' || next == rb->tail) return;
        rb->discarding = false;
    } else if ((next + 1u) % RING_BUFFER_SIZE == rb->tail) {
        rb->discarding = true;
        byte = 0;
#ifdef IAP_APP
        ++bridge_stats.command_overflows;
        periodic_revoke();
#endif
    }

    rb->buf[rb->head] = byte;
    rb->head = next;
}

bool ring_buffer_read(ring_buffer_t *rb, uint8_t *byte)
{
    if (rb->tail == rb->head) {
        return false;  /* empty */
    }

    *byte = rb->buf[rb->tail];
    rb->tail = (rb->tail + 1u) % RING_BUFFER_SIZE;
    return true;
}

uint16_t ring_buffer_available(ring_buffer_t *rb)
{
    if (rb->head >= rb->tail) {
        return (uint16_t)(rb->head - rb->tail);
    }
    return (uint16_t)(RING_BUFFER_SIZE - rb->tail + rb->head);
}
