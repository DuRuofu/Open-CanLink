"""Isolated dual CH32 test. Check source sequence against SQLite, not just RX sequence."""
import argparse
from contextlib import ExitStack, closing
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time

from bench import cmd
from core.ch32_iap import connect, find_port
from core.recording import Capture


def measure(tx, rx, bitrate, fps, path):
    for p in (tx, rx):
        cmd(p, "can_stop")
        cmd(p, "set_bitrate", bitrate=bitrate)
        cmd(p, "set_filter", filter=[])
        cmd(p, "can_start")
    before = cmd(rx, "get_status")
    c = Capture(path, dict(bitrate=bitrate, fps=fps))
    done = threading.Event()

    def reader():
        while not done.is_set() or rx.in_waiting:
            data = rx.read(rx.in_waiting or 1)
            if data:
                c.feed("in", data)

    rx.timeout = .01
    thread = threading.Thread(target=reader)
    thread.start()
    count = fps * 5
    sent = 0
    ack = 0
    buf = bytearray()
    tx.timeout = .01
    try:
        start = time.monotonic()
        while ack < count:
            now = time.monotonic()
            if now - start > 12:
                raise TimeoutError((sent, ack))
            if sent < count and sent - ack < 12 and now >= start + sent / fps:
                payload = list(sent.to_bytes(4, "little")) + [1, 2, 3, 4]
                line = json.dumps(dict(cmd="send", id=0x423, ext=False, data=payload), separators=(",", ":"))
                tx.write((line + "\n").encode())
                sent += 1
            if tx.in_waiting:
                buf.extend(tx.read(tx.in_waiting))
                while b"\n" in buf:
                    line, _, rest = buf.partition(b"\n")
                    buf[:] = rest
                    msg = json.loads(line)
                    assert msg.get("cmd") == "send" and msg.get("status") == "ok", msg
                    ack += 1
            else:
                time.sleep(.0001)
        elapsed = time.monotonic() - start
        time.sleep(.25)
    finally:
        done.set()
        thread.join()
        c.close()
    after = cmd(rx, "get_status")
    delta = {k: after[k] - before[k] for k in ("fifo_overruns", "rx_drops", "usb_failures", "rx_seq")}
    with closing(sqlite3.connect(path)) as db:
        ids = [int.from_bytes(bytes.fromhex(data)[:4], "little") for data, in
               db.execute("SELECT data_hex FROM events WHERE kind='rx' ORDER BY rowid")]
    print(bitrate, fps, "actual", round(count/elapsed, 1), "ACK", ack, "saved", len(ids),
          "source_match", ids == list(range(count)), delta, c.summary(), flush=True)
    assert ids == list(range(count)) and not c.gaps and not c.dropped and not c.malformed
    assert delta == dict(fifo_overruns=0, rx_drops=0, usb_failures=0, rx_seq=count)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ports", nargs=2)
    args = parser.parse_args()
    assert args.ports[0] != args.ports[1]
    with ExitStack() as stack:
        pair = []
        for name in args.ports:
            port, mode, info = connect(find_port(name))
            pair.append(stack.enter_context(port))
            assert mode == "app" and info.get("rx_stats")
        try:
            for rate in (500000, 1000000):
                for fps in (600, 1000):
                    with tempfile.TemporaryDirectory() as tmp:
                        measure(*pair, rate, fps, Path(tmp)/"run.sqlite")
        finally:
            for port in pair:
                port.write(b'{"cmd":"can_stop"}\n{"cmd":"set_bitrate","bitrate":500000}\n')
                port.flush()
