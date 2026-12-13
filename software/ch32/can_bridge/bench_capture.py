"""Qt + SQLite two-board capture smoke test. Isolated CH32 v0.6+ pair only.
Run with PYTHONPATH=../../pc and the desktop Python interpreter.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import csv
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from threading import Event
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QMessageBox
from bench import cmd
from core.ch32_iap import connect, find_port
from core.log_manager import LogManager
from core.recording import export_csv
from core.waveform import Channel, HISTORY_US
from core.serial_manager import SerialManager
from ui.main_window import MainWindow


def renew_sender(peer, stop, deadline):
    """Only the isolated stimulus board uses this worker, never the GUI port."""
    previous = time.monotonic()
    longest = 0
    while not stop.wait(.05):
        now = time.monotonic()
        if now >= deadline:
            raise TimeoutError("receiver loop failed to finish in time")
        longest = max(longest, now - previous)
        previous = now
        cmd(peer, "heartbeat", rid=85)
    return longest


def run(peer, target, folder, rate, seconds):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    manager = SerialManager()
    log = LogManager()
    window = MainWindow(manager, log)
    window.show()
    tab = window.can_tab
    warnings = []
    QMessageBox.warning = lambda *args: warnings.append(args[2])

    gui_gap = 0

    def wait(seconds):
        nonlocal gui_gap
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            before = time.monotonic()
            app.processEvents()
            time.sleep(.001)
            gui_gap = max(gui_gap, time.monotonic() - before)

    path = folder / "capture.sqlite"
    try:
        cmd(peer, "can_stop")
        cmd(peer, "set_bitrate", bitrate=rate)
        cmd(peer, "can_start")
        manager.connect(target, 115200, log)
        wait(.5)
        assert window.serial_panel.info.rx_stats
        tab.combo_bitrate.setCurrentText("500K" if rate == 500000 else "1M")
        tab.combo_mode.setCurrentIndex(0)
        tab.btn_set_bitrate.click()
        wait(.25)
        assert tab.can_transmit
        analysis = window.analysis_tab
        window.tab_widget.setCurrentWidget(analysis)
        assert analysis.live and analysis.stats.bitrate == rate
        wave = window.waveform_tab
        wave.configure([Channel(str(i), 0x321, i * 16, 16) for i in range(4)])
        wave.window.setCurrentIndex(3)
        window.recording.start(path, "isolated pair, nominal 1 ms")
        wait(.15)
        cmd(peer, "periodic_start", id=0x321, ext=False, data=list(range(8)), period_ms=1, rid=85)
        started = time.monotonic()
        cpu = time.process_time()
        gui_gap = 0
        report = started + 60
        i = 0
        stop = Event()
        with ThreadPoolExecutor(max_workers=1) as pool:
            worker = pool.submit(renew_sender, peer, stop, started + seconds + 1)
            try:
                while time.monotonic() - started < seconds:
                    if worker.done():
                        worker.result()
                    now = time.monotonic()
                    if now >= report:
                        print("elapsed", round(now-started), window.recording.capture.summary(),
                              "max GUI pump ms", round(gui_gap*1000, 1), flush=True)
                        report += 60
                    if i == 20:
                        tab.btn_pause.click()
                        tab.btn_clear_mon.click()
                        window.tab_widget.setCurrentWidget(wave)
                    if i == 45:
                        assert tab.table.rowCount() == 0
                        tab.btn_pause.click()
                    wait(.05)
                    i += 1
            finally:
                stop.set()
                longest = worker.result()
        window.tab_widget.setCurrentWidget(analysis)
        fps, load = analysis.stats.window(time.monotonic())
        assert 900 < fps < 1100 and 10 < load < 28, (fps, load)
        cmd(peer, "periodic_stop_all", rid=86)
        elapsed = time.monotonic() - started
        print("CPU % of one core", round(100*(time.process_time()-cpu)/elapsed, 2),
              "max GUI pump ms", round(gui_gap*1000, 1),
              "max heartbeat gap ms", round(longest*1000, 1), flush=True)
        manager.send('{"cmd":"get_status"}\n')
        wait(.3)
        tab.btn_record.click()
        deadline = time.monotonic() + 5
        while window.recording.capture and time.monotonic() < deadline:
            wait(.05)
        assert window.recording.capture is None
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            summary = json.loads(db.execute("SELECT value FROM metadata WHERE key='end'").fetchone()[0])
            # Stream checks so hours of capture never need to fit in RAM.
            first = last = None
            count = 0
            fine = False
            for stamp, cid, data in db.execute(
                    "SELECT device_us,can_id,data_hex FROM events WHERE kind='rx' ORDER BY rowid"):
                if first is None:
                    first = stamp
                assert last is None or stamp >= last
                assert cid == 0x321 and data == "00 01 02 03 04 05 06 07"
                fine |= bool(stamp % 1000)
                last = stamp
                count += 1
            assert fine
            retained = db.execute("SELECT count(*) FROM events WHERE kind='rx' AND device_us>=?",
                                  (last - HISTORY_US,)).fetchone()[0]
            stats = [json.loads(row[0]) for row in db.execute("SELECT raw FROM events WHERE kind='status'")]
            print(rate, summary, "display", tab.table.rowCount(), "fps", round(count/elapsed, 1),
                  "stats", stats[0], stats[-1], flush=True)
            stream = analysis.stats.streams[0x321, False, False]
            print("analysis", fps, "fps", round(load, 2), "%", stream.metrics(), flush=True)
            assert stream.count == count == summary["frames"] > 2000
            assert stream.samples == stream.count - 1
            for channel, value in zip(wave.scope.series, (256, 770, 1284, 1798)):
                assert len(channel.points) == retained
                assert all(point[1] == value for point in channel.points)
            print("PASS: four waveform channels", retained, "samples each", flush=True)
            assert abs(stream.mean - (last - first) / stream.samples) < .001
            assert count == stats[-1]["rx_seq"] - stats[0]["rx_seq"]
            assert not any(summary[k] for k in ("gaps", "duplicates", "malformed", "dropped", "resets"))
            assert not any(summary[k] for k in ("overruns", "usb_failures", "device_drops", "command_overflows"))
        out = path.with_suffix(".csv")
        export_csv(path, out)
        print("SQLite bytes", path.stat().st_size, "CSV bytes", out.stat().st_size, flush=True)
        with out.open(encoding="utf-8-sig") as f:
            assert sum(1 for _ in csv.reader(f)) == count + 1
        for ext in (False, True):
            for byte in (10, 20):
                cmd(peer, "send", id=0x123, ext=ext, data=[1, byte, 3])
        wait(.25)
        analysis.search.setText("123")
        analysis.refresh()
        assert analysis.model.rowCount() == 2
        for ext in (False, True):
            group = analysis.stats.streams[0x123, ext, False]
            assert group.count == 2 and group.payload == bytes([1, 20, 3])
            assert group.changed[0] < 0 and group.changed[1] >= 0 and group.changed[2] < 0
        stats_file = folder / "stats.csv"
        analysis.write_csv(stats_file)
        with stats_file.open(encoding="utf-8-sig") as file:
            assert [r["Type"] for r in csv.DictReader(file)] == ["STD", "EXT"]
        print("PASS: same ID, byte changes, view filter, statistics CSV", flush=True)
        assert not warnings, warnings
    finally:
        window.close()
        deadline = time.monotonic() + 3
        while manager.active and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.002)
        assert not manager.active, "serial shutdown timeout"
        cmd(peer, "can_stop")
        cmd(peer, "set_bitrate", bitrate=500000)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sender")
    parser.add_argument("receiver")
    parser.add_argument("--seconds", type=int, default=4, help="capture time per bitrate")
    parser.add_argument("--rate", type=int, choices=(500000, 1000000))
    args = parser.parse_args()
    if args.seconds < 4:
        parser.error("capture at least four seconds")
    assert args.sender != args.receiver
    for name in (args.receiver, args.sender):
        port, mode, info = connect(find_port(name))
        port.close()
        assert mode == "app" and info.get("rx_stats")
    for rate in ([args.rate] if args.rate else (500000, 1000000)):
        port, _, _ = connect(find_port(args.sender))
        with port, tempfile.TemporaryDirectory() as tmp:
            run(port, args.receiver, Path(tmp), rate, args.seconds)
