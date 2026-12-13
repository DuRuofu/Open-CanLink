"""Check the connection pulse and PA7 readback on an idle CH32 bridge."""
import argparse
import time

import serial
from bench import cmd, read


def check_led(port, expected):
    for _ in range(5):
        port.write(b'{"cmd":"get_led"}\n')
        state = read(port, .2)
        assert state and state["type"] == "led" and not state["dma_error"], state
        if state["dma_done"] and state["pa7_grb"] == state["grb"] == expected:
            return
        time.sleep(.005)
    raise AssertionError(state)


def check(device):
    for attempt in range(2):
        with serial.Serial(device, 115200, timeout=.1, write_timeout=1, exclusive=True) as port:
            info = cmd(port, "get_info")
            assert info["hw"] == "CH32V203+TJA1051T", info
            assert cmd(port, "get_status")["state"] == "stopped"
            time.sleep(.08)
            check_led(port, 0x282828)
            time.sleep(.30)
            check_led(port, 0x000014)
            cmd(port, "get_info")
            time.sleep(.08)
            check_led(port, 0x000014)
            print(device, info["version"], attempt + 1, "PASS: white, blue, no pulse on refresh")
        time.sleep(.2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    check(parser.parse_args().device)
