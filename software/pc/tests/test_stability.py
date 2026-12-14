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

    def test_previous_session_signals_ignored(self):
        m = SerialManager()
        old, current = Mailbox(), Mailbox()
        m._mailbox = current
        events = []
        m.connected.connect(lambda: events.append("connected"))
        m.data_received.connect(events.append)
        m.data_sent.connect(events.append)
        m.error_occurred.connect(events.append)
        m._on_connected(old)
        m._on_data_received(old, "old RX")
        m._on_sent(old, "old TX")
        m._on_error(old, "old error")
        self.assertFalse(m.is_connected)
        self.assertEqual(events, [])
        m._on_connected(current)
        m._on_data_received(current, "RX")
        m._on_sent(current, "TX")
        self.assertEqual(events, ["connected", "RX", "TX"])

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

    def test_windows_capture_without_gui_events(self):
        class Stream(Port):
            in_waiting = 1

            def read(self, size):
                self.in_waiting -= 1
                return b'{"type":"rx","id":1,"data":[],"dlc":0}\n'

        port = Stream()
        port.in_waiting = 0
        m = SerialManager()
        with tempfile.TemporaryDirectory() as tmp, patch("core.serial_manager.WINDOWS", True), \
                patch("serial.Serial", return_value=port):
            c = Capture(Path(tmp) / "test.sqlite", {})
            try:
                m.connect("COM12", 115200)
                self.pump(lambda: m.is_connected)
                m.set_capture(c)
                port.in_waiting = 40
                # Do not pump any GUI events until the worker has drained RX.
                deadline = time.monotonic() + 1.5
                while port.in_waiting and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertEqual(port.in_waiting, 0)
            finally:
                m.disconnect()
                self.pump(lambda: not m.active)
                c.close()
            self.assertEqual((c.frames, c.dropped), (40, 0))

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

    def test_replay_cancels_queued_tx(self):
        for windows in (False, True):
            entered, release = threading.Event(), threading.Event()

            class Slow(Port):
                def write(self, data):
                    entered.set()
                    release.wait(1)
                    return super().write(data)

            port, m = Slow(), SerialManager()
            with self.subTest(windows=windows), patch("core.serial_manager.WINDOWS", windows), \
                    patch("serial.Serial", return_value=port):
                try:
                    m.connect("test", 115200)
                    self.pump(lambda: m.is_connected)
                    m.send('{"cmd":"get_info"}')
                    self.assertTrue(entered.wait(.5))
                    commands = [json.dumps({"cmd": c}) for c in ("send", "periodic_start", "heartbeat")]
                    for line in commands:
                        self.assertTrue(m.send(line))
                    m.send('{"cmd":"get_status"}')
                    m.set_replay(True)
                    for line in commands:
                        self.assertFalse(m.send(line))
                    self.assertTrue(m.send('{"cmd":"periodic_stop_all"}'))
                    release.set()
                    self.pump(lambda: len(port.writes) >= 3)
                    self.assertEqual(port.writes, ["get_info", "periodic_stop_all", "get_status"])
                    m.disconnect()
                    self.pump(lambda: not m.active)
                    port.is_open = True
                    m.connect("test", 115200)
                    self.pump(lambda: m.is_connected)
                    self.assertFalse(m.send(commands[0]))
                    m.set_replay(False)
                    self.assertTrue(m.send(commands[0]))
                    self.pump(lambda: len(port.writes) == 4)
                    self.assertEqual(port.writes[-1], "send")
                finally:
                    release.set()
                    m.disconnect()
                    self.pump(lambda: not m.active)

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

    def test_filter_limit_and_clear(self):
        with patch.object(FilterTab, "_save"):
            tab = FilterTab()
            tab.set_connected(True, 4, True)
            tab._clear_all()
            tab.edit_fmask.setText("0x7ff")
            for i in range(5):
                tab.edit_fid.setText(str(i))
                tab._add_filter()
            self.assertEqual(tab.table.rowCount(), 4)
            tab._apply()
            tab.on_response(CommandResponse("set_filter", "ok", rid=tab.pending_rid))
            self.assertEqual([f["id"] for f in tab.applied], list(range(4)))
            tab._clear_all()
            tab._apply()
            tab.on_response(CommandResponse("set_filter", "ok", rid=tab.pending_rid))
            self.assertEqual(tab.applied, [])

    def test_csv_snapshot(self):
        import csv
        tab = CanTab()
        tab._add_frame(CanFrame(291, False, 0, []))
        tab._add_frame(CanFrame(291, True, 2, [1, 255]))
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "中文 快照.csv"
            with patch("PySide6.QtWidgets.QFileDialog.getSaveFileName", return_value=(str(out), "")):
                tab._save_csv()
            self.assertNotIn(b"\r\r\n", out.read_bytes())
            with out.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([(r["Type"], r["DLC"], r["Data"]) for r in rows],
                             [("STD", "0", "--"), ("EXT", "2", "01 FF")])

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

    def test_replay_disables_manual_and_periodic_tx(self):
        w = MainWindow(SerialManager(), LogManager())
        self.addCleanup(w.close)
        t = w.can_tab
        t.set_connected(True)
        t.supported = True
        t._set_running(True)
        q = w.quick_cmd_tab
        with patch("ui.tabs.quick_cmd_tab.QSettings") as store:
            q.add_from_can_tab(42, False, 1, [1])
            row = q.table.rowCount() - 1
            q.table.cellWidget(row, 3).setText("中文备注")
            saved = store.return_value.setValue.call_args.args[1]
            store.return_value.value.return_value = saved
            restored = type(q)()
            self.addCleanup(restored.close)
            self.assertEqual(restored.table.cellWidget(row, 3).text(), "中文备注")
            restored.table.selectRow(row)
            restored._del_cmd()
            self.assertEqual(restored.table.rowCount(), row)
        with patch.object(w._serial_manager, "send") as send:
            q.table.cellWidget(row, 4).click()
            send.assert_called_once()
            send.reset_mock()
            w.waveform_tab.replay_changed.emit(True)
            self.assertTrue(w._serial_manager._replaying)
            q.table.cellWidget(row, 4).click()
            t.btn_send.click()
            send.assert_not_called()
            self.assertFalse(t.periodic.ready)
            w.waveform_tab.replay_changed.emit(False)
            self.assertTrue(t.can_transmit)
            t.periodic.active.add((42, False))
            w.waveform_tab.replay_changed.emit(True)
            self.assertFalse(t.can_transmit)
            self.assertEqual(json.loads(send.call_args.args[0])["cmd"], "can_stop")

    def test_serial_timeout_and_read_failure(self):
        import serial
        for write in (True, False):
            m = SerialManager()
            errors = []
            m.error_occurred.connect(errors.append)
            class Broken(Port):
                @property
                def in_waiting(self):
                    if not write:
                        raise OSError("ClearCommError")
                    return 0

                def write(self, data):
                    raise serial.SerialTimeoutException("Write timeout")
            p = Broken()
            with patch("serial.Serial", return_value=p):
                m.connect("COM12", 115200)
                self.pump(lambda: m.is_connected)
                if write:
                    self.assertTrue(m.send('{"cmd":"get_info"}\n'))
                self.pump(lambda: not m.active)
            self.assertFalse(p.is_open)
            self.assertIn("Write timeout" if write else "ClearCommError", errors[0])
