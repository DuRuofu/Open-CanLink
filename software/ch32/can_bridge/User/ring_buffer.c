/*
 * ring_buffer.c - lock-free circular buffer implementation
 */

#include "ring_buffer.h"
#include "irq_guard.h"
#ifdef IAP_APP
#include "protocol.h"
#include "command_handler.h"
#endif

void ring_buffer_init(ring_buffer_t *rb)
{
    rb->discarding = false;
    rb->invalid = false;
    rb->head = 0;
    rb->tail = 0;
}

/* Save the boundary instead of writing the consumer's tail from an ISR. */
void ring_buffer_invalidate_isr(ring_buffer_t *rb)
{
    rb->boundary = rb->head;
    rb->invalid = true;
    rb->discarding = false;
#ifdef IAP_APP
    periodic_revoke();
#endif
}

bool ring_buffer_resync(ring_buffer_t *rb)
{
    if (!rb->invalid) return false;
    uint32_t mask = irq_save();
    rb->tail = rb->boundary;
    rb->invalid = false;
    irq_restore(mask);
    return true;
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
        ring_buffer_invalidate_isr(rb);
        rb->discarding = true;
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
