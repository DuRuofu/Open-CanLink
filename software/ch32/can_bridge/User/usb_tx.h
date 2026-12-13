#pragma once
#include <stdbool.h>
#include <stdint.h>

/* One in-flight JSON line and three queued control responses. */
bool usb_tx_ready(void);
bool usb_tx_submit(const char *line, bool control);
void usb_tx_poll(void);
void usb_tx_reset(void);
bool usb_tx_packet(const uint8_t *data, uint16_t length);
