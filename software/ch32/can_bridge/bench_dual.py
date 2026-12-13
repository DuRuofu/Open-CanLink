"""Run only on two isolated CH32 boards wired together. No ESP32 required."""
import argparse
from contextlib import ExitStack
import time
import serial
from serial.tools.list_ports import comports
from bench import cmd, read, test


def verify(tx, rx, duration):
    for p in (tx, rx):
        cmd(p, "can_start")
    time.sleep(.06)
    for rid, ext in enumerate((False, True), 1):
        msg = cmd(tx, "periodic_start", rid=rid, id=0x123, ext=ext, period_ms=10, data=[rid])
        assert len(msg["tasks"]) == rid, msg
    frames = [read(rx, .1) for _ in range(6)]
    assert {f["ext"] for f in frames} == {True, False}, frames
    assert all(f["id"] == 0x123 and f["data"] == [1 + f["ext"]] for f in frames)
    msg = cmd(tx, "periodic_stop", rid=3, id=0x123, ext=True)
    assert msg["tasks"] == [[0x123, 0]], msg
    # Drain complete lines so a USB packet boundary cannot truncate JSON.
    for _ in range(3):
        assert read(rx, .1)["id"] == 0x123
    for _ in range(3):
        f = read(rx, .1)
        assert f and f["id"] == 0x123 and not f["ext"], f
    cmd(tx, "periodic_stop_all", rid=4)
    for _ in range(10):
        if read(rx, .04) is None:
            break
    else:
        raise AssertionError("traffic after stop")
    msg = cmd(tx, "periodic_start", rid=5, id=0x800, ext=True, period_ms=10, data=[5])
    assert msg["tasks"] == [[0x800, 1]]
    for _ in range(6):
        cmd(tx, "heartbeat", rid=5)
        for _ in range(4):
            f = read(rx, .1)
            assert f and f["id"] == 0x800 and f["ext"], f
    cmd(tx, "heartbeat", rid=5)
    start = time.monotonic()
    last = 0
    while time.monotonic() - start < .45:
        f = read(rx, .025)
        if f:
            assert f["id"] == 0x800
            last = time.monotonic() - start
        cmd(tx, "get_status")
    print(tx.port, "last RX after heartbeat (host ms)", round(last*1000, 1), flush=True)
    assert .12 < last < .28 and cmd(tx, "get_periodic", rid=6)["tasks"] == []
    cmd(tx, "periodic_start", rid=7, id=0x800, ext=True, period_ms=30, data=[])
    assert read(rx, .1)["id"] == 0x800
    assert not cmd(tx, "periodic_stop", rid=8, id=0x800, ext=True)["tasks"]
    assert read(rx, .25) is None
    cmd(tx, "periodic_start", rid=10, id=0x800, ext=True, period_ms=30, data=[])
    assert read(rx, .1)["id"] == 0x800
    assert not cmd(tx, "periodic_stop_all", rid=11)["tasks"]
    assert not cmd(tx, "periodic_stop_all", rid=9)["tasks"]
    assert read(rx, duration) is None
    for p in (tx, rx):
        assert cmd(p, "get_status")["state"] == "running"
        cmd(p, "can_stop")
    print(tx.port, "PASS: same-ID STD/EXT, heartbeat expiry, all-stop quiet", duration, "s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ports", nargs=2)
    args = parser.parse_args()
    devices = {p.device for p in comports() if (p.vid, p.pid) == (0x1a86, 0xfe0c)}
    if len(set(args.ports)) != 2 or not set(args.ports) <= devices:
        parser.error("Specify two different CH32 serial ports")
    with ExitStack() as stack:
        pair = [stack.enter_context(serial.Serial(d, 115200, timeout=.025, write_timeout=1,
                                                  exclusive=True)) for d in args.ports]
        test(*pair, dual=True)
        try:
            verify(*pair, 60)
            verify(*pair[::-1], 1)
        finally:
            for p in pair:
                p.write(b'{"cmd":"can_stop"}\n')
