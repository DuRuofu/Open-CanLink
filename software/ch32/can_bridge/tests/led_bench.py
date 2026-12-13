"""Run from can_bridge with PYTHONPATH=. on the isolated CH32/ESP32 test bus."""
from time import monotonic, sleep
from bench import cmd, port, transfer


def expect(ch, grb):
    deadline = monotonic() + .4
    while monotonic() < deadline:
        state = cmd(ch, 'get_led')
        assert not state['dma_error'], state
        if state['grb'] == grb and state['dma_done']:
            if 'pa7_grb' in state:
                assert state['pa7_grb'] == grb, state
            print(f'GRB {grb:06x} DMA complete')
            return
        sleep(.005)
    raise AssertionError(state)


if __name__ == '__main__':
    with port(0x1A86, 0xFE0C) as ch, port(0x303A, 0x4001) as esp:
        assert cmd(ch, 'get_info')['hw'].startswith('CH32V203')
        assert cmd(esp, 'get_info')['hw'].startswith('ESP32-S3')
        try:
            for device in (ch, esp):
                cmd(device, 'can_stop')
                cmd(device, 'set_bitrate', bitrate=500000)
            cmd(ch, 'led_test')
            start = monotonic()
            for n, color in enumerate((0x001400, 0x140000, 0x000014)):
                sleep(max(0, start + n * .6 + .12 - monotonic()))
                expect(ch, color)
            sleep(.65)
            for device in (esp, ch):
                cmd(device, 'can_start')
            expect(ch, 0x140000)
            for tx, rx in ((ch, esp), (esp, ch)):
                transfer(tx, rx, dict(id=0x321, ext=False, data=[1, 2]))
                expect(ch, 0x101010)
                sleep(.23)
                expect(ch, 0x140000)
        finally:
            for device in (ch, esp):
                cmd(device, 'can_stop')
        expect(ch, 0x000014)
