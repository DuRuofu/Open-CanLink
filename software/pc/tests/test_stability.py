"""Fault injection for serial lifecycle, ambiguous ACKs and frame validation."""
import os
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from core.can_protocol import CanFrame, CommandResponse, parse_message
from core.log_manager import LogManager
from core.recording import Capture
from core.serial_manager import Mailbox, SerialManager
from ui.main_window import MainWindow
from ui.tabs.filter_tab import FilterTab
from ui.tabs.can_tab import CanTab


class Port:
    is_open = True
    in_waiting = 0

    def __init__(self):
        self.writes = []

    def write(self, data):
        self.writes.append(json.loads(data)["cmd"])
        return len(data)

    def close(self):
        self.closed_on = threading.get_ident()
        self.is_open = False


class StabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def pump(self, condition):
        deadline = time.monotonic() + 2
        while not condition() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.002)
        self.assertTrue(condition())

    def test_open_failure_and_reconnect(self):
        m = SerialManager()
        errors = []
        m.error_occurred.connect(errors.append)
        with patch("serial.Serial", side_effect=OSError("unplugged")):
            m.connect("test", 115200)
            self.pump(lambda: not m.active)
        self.assertFalse(m.is_connected)
        self.assertTrue(errors)
        with patch("serial.Serial", return_value=Port()):
            m.connect("test", 115200)
            self.pump(lambda: m.is_connected)
            m.disconnect()
            self.pump(lambda: not m.active)

    def test_slow_write_and_stop_priority(self):
        entered, release = threading.Event(), threading.Event()
        class Slow(Port):
            def write(self, data):
                self.writer = threading.get_ident()
                entered.set()
                release.wait(1)
                return super().write(data)
        p, m = Slow(), SerialManager()
        with patch("serial.Serial", return_value=p):
            try:
                m.connect("test", 115200)
                self.pump(lambda: m.is_connected)
                self.assertTrue(m.send('{"cmd":"get_info"}\n'))
                self.assertTrue(entered.wait(.5))
                self.assertNotEqual(threading.get_ident(), p.writer)
                m.send('{"cmd":"periodic_start"}\n')
                m.send('{"cmd":"can_stop"}\n')
                release.set()
                self.pump(lambda: len(p.writes) == 2)
                self.assertEqual(p.writes, ["get_info", "can_stop"])
            finally:
                release.set()
                m.disconnect()
                self.pump(lambda: not m.active)
            self.assertEqual(p.writer, p.closed_on)

    def test_expired_frame_and_partial_write(self):
        class Short(Port):
            def write(self, data):
                return len(data) - 1
        m, port = SerialManager(), Short()
        errors = []
        m.error_occurred.connect(errors.append)
        with patch("serial.Serial", return_value=port):
            try:
                m.connect("test", 115200)
                self.pump(lambda: m.is_connected)
                with patch("core.serial_manager.monotonic", return_value=-1):
                    m._mailbox.put('{"cmd":"send"}')
                m._write.emit()
                self.pump(lambda: errors)
                self.assertIn("过期", errors[0])
                self.assertTrue(m.send('{"cmd":"get_info"}'))
                self.pump(lambda: not m.active)
                self.assertFalse(port.is_open)
                self.assertIn("不完整", errors[-1])
            finally:
                m.disconnect()
                self.pump(lambda: not m.active)

    def test_unplug_during_close(self):
        class Unplug(Port):
            failed = False

            @property
            def in_waiting(self):
                if self.failed:
                    raise OSError("unplugged")
                return 0

        m, port = SerialManager(), Unplug()
        w = MainWindow(m, LogManager())
        with patch("serial.Serial", return_value=port), patch.object(w, "_start_upgrade") as upgrade:
            m.connect("test", 115200, w.get_log_manager())
            self.pump(lambda: m.is_connected)
            w.serial_panel.show_info(parse_message('{"type":"info","firmware":"open-can-link"}'))
            w._pending_upgrade = ("unused", "test")
            w._disconnect()
            port.failed = True
            self.pump(lambda: not m.active)
            self.assertTrue(w._stop_failed)
            self.assertFalse(w._stop_timer.isActive())
            upgrade.assert_not_called()
            w.close()

    def test_queue_bound(self):
        q = Mailbox()
        for _ in range(32):
            self.assertTrue(q.put('{"cmd":"send"}'))
        self.assertFalse(q.put('{"cmd":"heartbeat"}'))
        self.assertTrue(q.put('{"cmd":"periodic_stop_all"}'))
        self.assertLessEqual(len(q.queue), 33)
        self.assertIsNone(q.pop()[1])
        q.stop()
        self.assertFalse(q.put('{"cmd":"send"}'))

    def test_close_without_ack(self):
        m = SerialManager()
        w = MainWindow(m, LogManager())
        w.show()
        with patch("serial.Serial", return_value=Port()), patch("ui.main_window.QMessageBox.warning") as modal:
            m.connect("test", 115200)
            self.pump(lambda: m.is_connected)
            w.serial_panel.show_info(parse_message('{"type":"info","firmware":"open-can-link"}'))
            w.close()
            self.assertTrue(w._stop_timer.isActive())
            w._stop_timer.start(15)
            self.pump(lambda: not m.active and not w.isVisible())
            modal.assert_not_called()
            self.assertIn("未确认", w.status.text())

    def test_late_filter_ack(self):
        f = FilterTab()
        f.table.setRowCount(0)
        for correlated in (False, True):
            f.set_connected(True, 4, correlated)
            f._apply()
            old = f.pending_rid
            f.timer.start(10)
            self.pump(lambda: not f.timer.isActive())
            self.assertTrue(f.isEnabled())
            self.assertEqual(f.btn_apply.isEnabled(), correlated)
            if correlated:
                f._apply()
            f.on_response(CommandResponse("set_filter", "ok", rid=old))
            self.assertIsNone(f.applied)
            if correlated:
                f.on_response(CommandResponse("set_filter", "ok", rid=f.pending_rid))
                self.assertEqual(f.applied, [])

    def test_rtr_and_empty(self):
        tab = CanTab()
        tab.edit_data.setText("42")
        tab._add_frame(CanFrame(291, False, 4, [], rtr=True))
        tab._add_frame(CanFrame(291, False, 0, []))
        tab._paint_frames()
        tab._on_row_double_clicked(tab.table.model().index(0, 0))
        self.assertEqual(tab.edit_data.text(), "42")
        tab._on_row_double_clicked(tab.table.model().index(1, 0))
        self.assertEqual(tab.edit_data.text(), "")
        self.assertEqual(tab._parse_data(0), [])

    def test_live_recording_parity(self):
        with tempfile.TemporaryDirectory() as folder:
            capture = Capture(Path(folder) / "test.sqlite", {})
            try:
                base = dict(type="rx", id=12, data=[], dlc=0, seq=None, timestamp_us=None)
                for update, valid in (({}, True), (dict(id=2048), False), (dict(dlc=2), False),
                                      (dict(ext="false"), False), (dict(seq=-1), False),
                                      (dict(dlc=4, rtr=True), True)):
                    line = json.dumps(dict(base, **update)) + "\n"
                    capture.feed("in", line)
                    self.assertEqual(parse_message(line) is not None, valid)
                capture.feed("in", b"x" * 65537)
            finally:
                capture.close()
            self.assertEqual((capture.frames, capture.malformed), (2, 5))
