"""Destructive bench test. Reset with Link afterwards, then reflash over USB."""
from pathlib import Path
import zlib

from core.ch32_iap import WORD, connect, find_port, packets, query


def check(port, frame, expected):
    port.write(frame)
    response = port.readline()
    assert response == expected + b'\n', response


if __name__ == "__main__":
    frames = list(packets(Path("obj/can_bridge.iap").read_bytes()))
    target = find_port()
    port, mode, info = connect(target)
    print(info)
    if mode == "app":
        with port:
            query(port, "enter_iap")
        port, _, info = connect(target, "boot")
    with port:
        print(info)
        port.timeout = 3
        body = bytes.fromhex(frames[0][1][1:-1].decode())[:-4]
        bad = body[:8] + WORD.pack(65536) + body[12:]
        check(port, b'!' + (bad + WORD.pack(zlib.crc32(bad))).hex().encode() + b'\n', b'ERR')
        check(port, frames[0][1][:-9] + b'00000000\n', b'ERR')
        check(port, frames[1][1], b'ERR')
        print("Rejected bad size, CRC and offset")
        for sent, frame in frames[:10]:
            check(port, frame, b'OK')
            print(sent)
