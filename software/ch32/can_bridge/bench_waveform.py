"""Run only on an isolated CH32 pair. Synthetic signals, no external CAN nodes."""
import argparse
import math
import os
from pathlib import Path
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from bench import cmd, read
from core.ch32_iap import connect, find_port
from core.log_manager import LogManager
from core.serial_manager import SerialManager
from core.waveform import read_channels
from ui.main_window import MainWindow


def run(peer, receiver, path):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    manager, log = SerialManager(), LogManager()
    window = MainWindow(manager, log)
    window.show()
    tab, wave = window.can_tab, window.waveform_tab

    def wait_until(condition, timeout=4):
        end = time.monotonic() + timeout
        while not condition():
            app.processEvents()
            time.sleep(.002)
            if time.monotonic() > end:
                raise TimeoutError(condition)

    try:
        cmd(peer, "set_bitrate", bitrate=500000)
        cmd(peer, "can_start")
        manager.connect(receiver, 115200, log)
        wait_until(lambda: tab.listen_supported and not tab.phase)
        tab.combo_mode.setCurrentIndex(0)
        tab.btn_set_bitrate.click()
        wait_until(lambda: tab.can_transmit)
        window.tab_widget.setCurrentWidget(wave)
        wave.configure(read_channels(Path(__file__).resolve().parents[2] / "pc/examples/waveform-demo.json"))
        window.recording.start(path, "synthetic 3-channel data")
        expected = []
        for i in range(300):
            a = round(2000*math.sin(i/20))
            b = round(1950*math.sin(i/20-.3))
            c = round(1000+450*math.cos(i/10))
            data = a.to_bytes(2, "little", signed=True) + b.to_bytes(2, "little", signed=True) + c.to_bytes(2, "big")
            expected.append((a/10, b/10, c/100-10))
            cmd(peer, "send", id=385, ext=False, data=list(data))
            app.processEvents()
            if i in (60, 130):
                wave.pause.click()
            time.sleep(.003)
        wait_until(lambda: len(wave.scope.series[0].points) == len(expected))
        wave.refresh()
        live = [list(s.points) for s in wave.scope.series]
        for i, points in enumerate(live):
            assert len(points) == len(expected)
            assert all(abs(p[1] - ref[i]) < 1e-8 for p, ref in zip(points, expected))
            print(wave.channels[i].name, len(points), "samples", wave.table.item(i, 3).text(), flush=True)
        assert not wave.scope.breaks
        tab.btn_record.click()
        wait_until(lambda: window.recording.capture is None)
        wave.speed.setCurrentIndex(4)
        wave.replay(path)
        assert not tab.can_transmit and not tab.btn_send.isEnabled()
        tab.btn_send.click()
        wait_until(lambda: wave.finished, 10)
        assert not wave.reader.error, wave.reader.error
        assert live == [list(s.points) for s in wave.scope.series]
        assert read(peer, .1) is None
        wave.exit_replay()
        assert tab.can_transmit
        print("PASS: live values and SQLite replay match, no replay frames on CAN")
    finally:
        window.close()
        deadline = time.monotonic() + 3
        while manager.active and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.002)
        assert not manager.active, "serial shutdown timeout"
        cmd(peer, "can_stop")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sender")
    parser.add_argument("receiver")
    args = parser.parse_args()
    assert args.sender != args.receiver
    for name in (args.receiver, args.sender):
        port, mode, info = connect(find_port(name))
        with port:
            assert mode == "app" and info.get("rx_stats")
            cmd(port, "can_stop")
            cmd(port, "set_filter", filter=[])
    port, _, _ = connect(find_port(args.sender))
    with port, tempfile.TemporaryDirectory() as tmp:
        run(port, args.receiver, Path(tmp)/"signals.sqlite")
