import csv
from contextlib import closing
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from core.recording import Capture, export_csv

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from ui.tabs.can_tab import CanTab


def frame(seq, ms=1):
    return json.dumps(dict(type="rx", id=291, ext=False, data=[1, 255], dlc=2, seq=seq,
                           timestamp_ms=ms, timestamp_us=ms*1000+35)) + "\n"


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "run.sqlite"

    def test_gaps_wrap_reset_and_stats(self):
        c = Capture(self.path, {"note": "test"})
        c.feed("in", '{"type":"status","fifo_overruns":7,"rx_drops":2}\n')
        c.feed("out", '{"cmd":"get_status"}\n')
        for seq in (0xffffffff, 0, 2, 2, 1):
            line = frame(seq)
            c.feed("in", line[:10])
            c.feed("in", line[10:])
        c.feed("in", 'xxx\n{"type":"status","fifo_overruns":10,"rx_drops":3}\n')
        c.close()
        self.assertEqual((c.frames, c.gaps, c.resets, c.duplicates, c.malformed), (5, 1, 1, 1, 1))
        self.assertEqual((c.overruns, c.device_drops), (3, 1))
        with self.assertRaises(OSError):
            Capture(self.path, {})
        out = self.path.with_suffix(".csv")
        export_csv(self.path, out)
        with out.open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[2]["missing"], "1")
        self.assertEqual(rows[0]["data_hex"], "01 FF")

    def test_pause_clear_and_table_limit(self):
        app = QApplication.instance() or QApplication([])
        tab = CanTab()
        c = Capture(self.path, {})
        try:
            for start, end in [(0, 2000), (2000, 2005), (2005, 2200)]:
                data = "".join(frame(i, i) for i in range(start, end))
                c.feed("in", data)
                tab.on_data_received(data)
                tab._paint_frames()
                if end == 2005:
                    self.assertEqual(tab.table.rowCount(), 2000)
                    self.assertEqual(tab.table.item(0, 0).text(), "5")
                    self.assertEqual(tab.table.item(0, 1).text(), "0.005035")
                    tab.btn_pause.click()
                    tab._clear_monitor()
            self.assertEqual(tab.table.rowCount(), 0)
        finally:
            c.close()
            tab.deleteLater()
            app.processEvents()
        self.assertEqual(c.frames, 2200)
        self.assertEqual(c.dropped, 0)

    def test_backpressure_is_visible(self):
        import threading
        blocked, release = threading.Event(), threading.Event()
        original = Capture._row

        def slow(c, *args):
            blocked.set()
            release.wait(2)
            return original(c, *args)

        with patch.object(Capture, "_row", slow):
            c = Capture(self.path, {}, capacity=1)
            c.feed("in", frame(1))
            try:
                self.assertTrue(blocked.wait(1))
                c.feed("in", frame(2) + frame(3))
            finally:
                release.set()
                c.close()
            self.assertEqual((c.frames, c.dropped, c.peak), (2, 1, 1))

    def test_disk_failure(self):
        with patch("core.recording.Capture._row", side_effect=sqlite3.OperationalError("disk full")):
            c = Capture(self.path, {})
            c.feed("in", frame(1))
            with self.assertRaisesRegex(OSError, "disk full"):
                c.close()

    def test_windows_recording_power_release(self):
        kernel = Mock()
        state = kernel.kernel32.SetThreadExecutionState
        with patch("core.recording.sys.platform", "win32"), patch("ctypes.windll", kernel, create=True):
            c = Capture(self.path, {})
            state.assert_called_once_with(0x80000001)
            c.close()
            self.assertEqual(state.call_args_list, [call(0x80000001), call(0x80000000)])
            state.reset_mock()
            with patch("core.recording.sqlite3.connect", side_effect=sqlite3.OperationalError("locked")):
                with self.assertRaisesRegex(OSError, "locked"):
                    Capture(self.path.with_name("locked.sqlite"), {})
            self.assertEqual(state.call_args_list, [call(0x80000001), call(0x80000000)])

    def test_recovery(self):
        program = """import os,sys,time
from core.recording import Capture
c=Capture(sys.argv[1],{})
c.feed('in',sys.argv[2])
time.sleep(.7)
os._exit(1)
"""
        r = subprocess.run([sys.executable, "-c", program, str(self.path), frame(1)])
        self.assertEqual(r.returncode, 1)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 1)
            self.assertIsNone(db.execute("SELECT value FROM metadata WHERE key='end'").fetchone())
