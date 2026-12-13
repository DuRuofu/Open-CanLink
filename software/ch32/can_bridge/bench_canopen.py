"""Synthetic CANopen traffic. ONLY on an isolated pair of CH32 bridges."""
import argparse
import os
from pathlib import Path
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from bench import cmd, read
from core.canopen_monitor import load_mapping
from core.ch32_iap import connect, find_port
from core.log_manager import LogManager
from core.serial_manager import SerialManager
from ui.main_window import MainWindow


def run(peer, device):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    manager, log = SerialManager(), LogManager()
    window = MainWindow(manager, log)
    window.show()
    tab, observer = window.can_tab, window.canopen_tab

    def wait(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(.002)

    def emit(cid, data):
        cmd(peer, "send", id=cid, ext=False, data=data)

    try:
        cmd(peer, "can_stop")
        cmd(peer, "set_bitrate", bitrate=500000)
        cmd(peer, "can_start")
        manager.connect(device, 115200, log)
        wait(.6)
        assert tab.listen_supported and not tab.running
        tab.combo_mode.setCurrentIndex(0)  # provide ACK on the two-node bench
        tab.btn_set_bitrate.click()
        wait(.2)
        assert tab.can_transmit
        tab.btn_pause.click()
        window.tab_widget.bar.setCurrentIndex(3)
        demo = Path(__file__).resolve().parents[2] / "pc/examples/canopen-demo.json"
        observer.set_mapping(load_mapping(demo), demo.name)
        observer.timeout.setValue(500)
        emit(0x701, [0])
        emit(0x701, [127])
        emit(0x702, [5])
        emit(0x81, [0x10, 0x23, 2, 0, 0, 0, 0, 0])
        emit(0x181, [0x85, 0xff, 42, 0])
        emit(0x601, [0x40, 0x18, 0x10, 1, 0, 0, 0, 0])
        emit(0x581, [0x43, 0x18, 0x10, 1, 0x34, 0x12, 0, 0])
        emit(0x582, [0x80, 1, 0x20, 0, 0, 0, 2, 6])
        emit(0x602, [0x40, 0, 0x20, 0, 0, 0, 0, 0])
        wait(.25)
        m = observer.model
        assert m.nodes[1].identity[1] == "0x00001234"
        assert m.nodes[1].emergency == "0x2310"
        assert "-12.3 rpm" in m.pdos[385].decoded
        assert any(e.kind == "SDO Abort" for e in m.events)
        assert observer.nodes.rowCount() == 2
        print("PASS: nodes, identity, EMCY, SDO Abort,", m.pdos[385].decoded)
        wait(1.1)
        assert m.nodes[1].expired and m.nodes[2].expired
        assert any("未观察到响应" in e.detail for e in m.events)
        emit(0x701, [5])
        wait(.25)
        assert not m.nodes[1].expired and m.nodes[2].expired
        assert read(peer, .1) is None
        print("PASS: timeout, recovery, no application frames from observer")

        page = observer.dictionary
        page.search.setText("1018:01")
        for outcome in ("success", "abort", "timeout"):
            page.read.click()
            wait(.08)
            request = read(peer, .3)
            assert request and request["type"] == "rx" and request["id"] == 0x601, request
            assert request["data"] == [0x40, 0x18, 0x10, 1, 0, 0, 0, 0]
            emit(0x582, [0x43, 0x18, 0x10, 1, 1, 0, 0, 0])
            wait(.05)
            assert page.pending is not None
            if outcome == "timeout":
                wait(1.1)
                assert "超时" in page.status.text()
            elif outcome == "abort":
                emit(0x581, [0x80, 0x18, 0x10, 1, 0, 0, 2, 6])
                wait(.1)
                assert "06020000" in page.status.text()
            else:
                emit(0x581, [0x43, 0x18, 0x10, 1, 0x34, 0x12, 0, 0])
                wait(.1)
                assert page.table.item(page.row, 4).text() == "4660"
            assert page.pending is None and read(peer, .1) is None
        tab.stop_bus()
        wait(.25)
        tab.combo_mode.setCurrentIndex(1)
        tab.btn_set_bitrate.click()
        wait(.3)
        assert tab.running and not page.read.isEnabled()
        page.start()
        assert read(peer, .2) is None
        print("PASS: explicit upload, unrelated node, Abort, timeout, listen-only guard")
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
    port, mode, info = connect(find_port(args.receiver))
    with port:
        assert mode == "app" and info.get("rx_stats")
        cmd(port, "can_stop")
        cmd(port, "set_filter", filter=[])
    port, mode, info = connect(find_port(args.sender))
    with port:
        assert mode == "app" and info.get("rx_stats")
        cmd(port, "can_stop")
        cmd(port, "set_filter", filter=[])
        run(port, args.receiver)
