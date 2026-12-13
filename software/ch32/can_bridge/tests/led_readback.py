"""CH32 only. Check the local PA7 logic samples during an RGB cycle."""
import argparse
from time import monotonic, sleep

import serial
from bench import cmd

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port')
    args = parser.parse_args()
    with serial.Serial(args.port, 115200, timeout=.1, write_timeout=1, exclusive=True) as p:
        info = cmd(p, 'get_info')
        if info.get('hw') != 'CH32V203+TJA1051T':
            raise RuntimeError(info)
        print(info)
        cmd(p, 'led_test')
        start = monotonic()
        for index, grb in enumerate((0x001400, 0x140000, 0x000014)):
            sleep(max(0, start + index * .6 + .2 - monotonic()))
            for retry in range(5):
                state = cmd(p, 'get_led')
                if state.get('dma_done') and state.get('pa7_grb', -1) != -1:
                    break
                sleep(.005)
            print(state)
            assert not state['dma_error'] and state['dma_done'], state
            assert state['grb'] == state['pa7_grb'] == grb, state
