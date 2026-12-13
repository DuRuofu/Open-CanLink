"""Shared USB CDC settings. A port label must never replace its OS path."""
from serial.tools import list_ports

CDC_BAUDRATE = 115200
CH32_USB_ID = (0x1A86, 0xFE0C)
ESP32_USB_ID = (0x303A, 0x4001)


def available_ports():
    order = {CH32_USB_ID: 0, ESP32_USB_ID: 1}
    return sorted(list_ports.comports(), key=lambda p: (order.get((p.vid, p.pid), 2), p.device))


def display_name(port):
    if (port.vid, port.pid) != CH32_USB_ID:
        return port.device
    suffix = port.device.removeprefix("/dev/cu.usbmodem")
    return f"Open-CanLink · {suffix or port.device}"
