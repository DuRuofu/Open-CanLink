"""Isolated pair only. Reconnect through Qt, then measure periodic traffic and USB stalls."""
import argparse
from contextlib import ExitStack
import json
import os
import statistics
import time
import serial

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from bench import cmd, read
from core.ch32_iap import find_port
from core.log_manager import LogManager
from core.serial_manager import SerialManager
from ui.main_window import MainWindow


def reconnect(devices, count):
    app = QApplication.instance() or QApplication([])
    manager = SerialManager()
    log = LogManager()
    w = MainWindow(manager, log)
    w.refresh_ports()
    w.show()

    def wait(until):
        deadline = time.monotonic() + 3
        while not until():
            if time.monotonic() > deadline:
                raise TimeoutError(w.log_panel.log_browser.toPlainText()[-700:])
            app.processEvents()
            time.sleep(.002)

    try:
        for i in range(count):
            w.serial_panel.select_port(devices[i % 2])
            w.serial_panel.btn_connect.click()
            wait(lambda: w.serial_panel.info and not w.can_tab.phase)
            assert w.serial_panel.info.filter_rid
            if i < 2:
                f = w.filter_tab
                f.table.setRowCount(0)
                f.btn_apply.click()
                wait(lambda: f.applied == [])
            w.serial_panel.btn_connect.click()
            wait(lambda: not manager.active)
            assert not w._stop_failed, i
        print("PASS: Qt connect, identify, filter ACK, stop and close", count, flush=True)
    finally:
        w.close()
        wait(lambda: not manager.active)


def measure(tx, rx, period, seconds):
    cmd(tx, "periodic_start", id=0x321, period_ms=period, rid=period, data=[period])
    start = last = time.monotonic()
    stamps = []
    while time.monotonic() - start < seconds:
        if time.monotonic() - last >= .05:
            cmd(tx, "heartbeat", rid=period)
            last = time.monotonic()
        frame = read(rx, .1 if period < 100 else .04)
        if frame is None and period == 100:
            # Keep renewing the lease between the slower 100 ms frames.
            continue
        assert frame and frame.get("data") == [period], frame
        if stamps:
            assert frame["seq"] == (previous + 1) & 0xffffffff, frame
        previous = frame["seq"]
        stamps.append(frame["timestamp_us"])
    cmd(tx, "periodic_stop_all", rid=50)
    while read(rx, .05):
        pass
    gaps = [b-a for a, b in zip(stamps, stamps[1:])]
    print(period, "ms, n", len(stamps), "device intervals us (min/mean/max)",
          min(gaps), round(statistics.mean(gaps), 1), max(gaps), flush=True)
    assert len(stamps) > .9 * seconds * 1000 / period


def drop_dtr(tx, rx):
    cmd(tx, "periodic_start", id=0x302, period_ms=10, rid=51, data=[1])
    assert read(rx, .1)["id"] == 0x302
    tx.dtr = False
    time.sleep(.04)
    tx.dtr = True
    time.sleep(.01)
    # Check before the 200 ms watchdog could account for the cancellation.
    assert cmd(tx, "get_periodic", rid=52)["tasks"] == []
    while read(rx, .03):
        pass
    print("PASS: DTR drop revoked lease", flush=True)


def stall(tx, rx):
    before = cmd(rx, "get_status")
    cmd(tx, "periodic_start", id=0x321, period_ms=1, rid=55, data=[1]*8)
    for _ in range(240):
        time.sleep(.05)
        cmd(tx, "heartbeat", rid=55)
    # Stop the congested receiver without first draining its USB port.
    rx.write(b'{"cmd":"can_stop"}\n')
    time.sleep(.04)
    cmd(tx, "periodic_stop_all", rid=56)
    deadline = time.monotonic() + 3
    buf = b""
    while time.monotonic() < deadline:
        buf += rx.read(rx.in_waiting or 1)
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            msg = json.loads(line)
            if msg.get("cmd") == "can_stop":
                assert msg["status"] == "ok"
                after = cmd(rx, "get_status")
                assert after["state"] == "stopped"
                print("PASS: host paused, stop ACK, RX drops", after["rx_drops"]-before["rx_drops"],
                      "peak", after["rx_peak"], flush=True)
                return
    raise TimeoutError("no stop ACK after USB stall")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("devices", nargs=2)
    parser.add_argument("--cycles", type=int, default=100)
    args = parser.parse_args()
    assert len({find_port(d).device for d in args.devices}) == 2
    reconnect(args.devices, args.cycles)
    with ExitStack() as stack:
        pair = [stack.enter_context(serial.Serial(d, 115200, timeout=.02, write_timeout=1,
                                                  exclusive=True)) for d in args.devices]
        try:
            for p in pair:
                cmd(p, "can_stop")
                cmd(p, "set_filter", filter=[])
                cmd(p, "set_bitrate", bitrate=500000)
                cmd(p, "can_start")
            for period in (1, 5, 10, 20, 50, 100):
                measure(*pair, period, 2.5)
            drop_dtr(*pair)
            stall(*pair)
        finally:
            for p in pair:
                p.write(b'{"cmd":"can_stop"}\n')
