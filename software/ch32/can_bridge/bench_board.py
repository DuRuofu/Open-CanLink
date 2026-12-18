"""V2 single-board smoke test. Never starts CAN or sends CAN frames."""
import time

from bench import cmd, port


def check_led(p, color, tx=0, rx=0):
    # A query can coincide with a DMA refresh.
    for _ in range(10):
        led = cmd(p, "get_led")
        assert led["standby"] == 1 and not led["dma_error"], led
        if led["dma_done"] and led["pa8_grb"] == led["grb"] == color:
            assert (led["tx_led"], led["rx_led"]) == (tx, rx), led
            print(led)
            return
        time.sleep(.01)
    raise AssertionError(led)


def main():
    for session in range(5):
        with port(0x1a86, 0xfe0c) as p:
            info = cmd(p, "get_info")
            print(p.port, info)
            assert info["hw_version"] == "2.0" and info["clock"] == "HSE", info
            assert 1843 <= info["board_adc"] <= 2253 and info["mode_sw"] in (0, 1), info
            status = cmd(p, "get_status")
            assert status["state"] == "stopped", status
            time.sleep(.08)
            check_led(p, 0x282828)
            if session == 4:
                cmd(p, "led_test")
                time.sleep(.2)
                check_led(p, 0x001400, tx=1)
                time.sleep(.6)
                check_led(p, 0x140000, rx=1)
                time.sleep(.6)
                check_led(p, 0x000014)
                time.sleep(.6)
                check_led(p, 0x000014)
            for _ in range(20):
                assert cmd(p, "get_status") == status
            assert not status["usb_failures"] and not status["command_overflows"], status
        time.sleep(.15)
    print("PASS: 5 CDC sessions, 100 status checks, GPIO readback. CAN stopped.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    main()
