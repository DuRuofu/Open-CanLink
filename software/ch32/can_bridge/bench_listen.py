"""Only for two isolated CH32 v0.5+ boards. Intentionally induces ACK errors."""
import argparse
from contextlib import ExitStack
import json
import time

import serial
from serial.tools.list_ports import comports
from bench import cmd, read, transfer


def rejected(port, name, reason, **args):
    port.write((json.dumps(dict(cmd=name, **args)) + "\n").encode())
    msg = read(port)
    assert msg and msg.get("cmd") == name and msg["status"] == "error", msg
    assert reason in msg["message"], msg
    return msg


def check(tx, listener):
    frame = dict(id=0x324, ext=False, data=[42])
    for p in (tx, listener):
        cmd(p, "can_stop")
        cmd(p, "set_filter", filter=[])
        cmd(p, "set_bitrate", bitrate=500000)
    # Prove the peer can ACK first. A missing cable must never count as a pass.
    for p in (listener, tx):
        cmd(p, "can_start")
    time.sleep(.05)
    transfer(tx, listener, frame)
    transfer(listener, tx, frame)
    for p in (listener, tx):
        cmd(p, "can_stop")
    print("PASS: normal baseline", flush=True)
    rejected(listener, "send", "stopped", **frame)
    rejected(listener, "send", "invalid_frame", id=2048, ext=False, data=[])
    cmd(listener, "can_listen")
    assert cmd(listener, "get_status")["state"] == "listen_only"
    rejected(listener, "can_start", "stop CAN")
    rejected(listener, "set_bitrate", "Stop CAN", bitrate=250000)
    rejected(listener, "send", "listen_only", **frame)
    rejected(listener, "periodic_start", "listen_only", rid=45, period_ms=20, **frame)
    cmd(listener, "set_filter", filter=[])
    assert cmd(listener, "get_status")["state"] == "listen_only"
    cmd(tx, "can_start")
    time.sleep(.05)
    fault = rejected(tx, "send", "tx_timeout", **frame)
    print(listener.port, "listening, sender:", fault, flush=True)
    assert fault["lec"] == 3 and fault["tx_errors"] > 0, fault
    cmd(tx, "can_stop")
    frames = []
    while True:
        msg = read(listener, .1)
        if not msg:
            break
        assert msg["type"] == "rx" and msg["id"] == frame["id"], msg
        frames.append(msg)
    print("RX during unacknowledged retries:", len(frames), flush=True)
    assert frames and all(f["data"] == frame["data"] and not f["ext"] for f in frames), frames
    cmd(listener, "can_stop")
    for p in (listener, tx):
        cmd(p, "can_start")
    time.sleep(.05)
    transfer(tx, listener, frame)
    transfer(listener, tx, frame)
    print("PASS: reject TX, missing ACK, normal mode recovery", flush=True)
    for p in (listener, tx):
        cmd(p, "can_stop")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ports", nargs=2)
    args = parser.parse_args()
    devices = {p.device for p in comports() if (p.vid, p.pid) == (0x1a86, 0xfe0c)}
    if len(set(args.ports)) != 2 or not set(args.ports) <= devices:
        parser.error("Specify two different CH32 serial ports")
    with ExitStack() as stack:
        pair = [stack.enter_context(serial.Serial(d, 115200, timeout=.05, write_timeout=1,
                                                  exclusive=True)) for d in args.ports]
        for p in pair:
            assert cmd(p, "get_info").get("listen_only") is True
        try:
            check(*pair)
            check(*pair[::-1])
        finally:
            for p in pair:
                p.write(b'{"cmd":"can_stop"}\n')
