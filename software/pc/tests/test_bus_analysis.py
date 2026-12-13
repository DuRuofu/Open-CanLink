import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from core.bus_analysis import BusAnalysis, CLOCK_WRAP, frame_bits
from core.can_protocol import CanFrame
from ui.tabs.analysis_tab import AnalysisTab, parse_range


def rx(stamp, data=(1, 2), cid=0x123, ext=False, seq=None):
    return CanFrame(cid, ext, len(data), list(data), timestamp_us=stamp, seq=seq)


class StatsTests(unittest.TestCase):
    def test_identity_and_bytes(self):
        stats = BusAnalysis(500000)
        stats.feed(rx(0), 1)
        stats.feed(rx(100, ext=True), 1.1)
        stats.feed(CanFrame(0x123, False, 8, [], timestamp_us=200, rtr=True), 1.2)
        stats.feed(rx(300, [1, 4, 9]), 1.3)
        self.assertEqual(len(stats.streams), 3)
        std = stats.streams[0x123, False, False]
        self.assertEqual(std.count, 2)
        self.assertEqual(std.changed[:3], [-1., 1.3, 1.3])
        self.assertEqual(std.metrics(), ("0.300", "0.300", "0.300", "0.000"))
        self.assertEqual(stats.streams[0x123, False, True].payload, b"")

    def test_mean_stddev_and_gap(self):
        stats = BusAnalysis(500000)
        for seq, us in [(1, 10), (2, 9010), (3, 20010), (5, 70010), (6, 80010), (7, 0)]:
            stats.feed(rx(us, seq=seq), 1)
        s = stats.streams[0x123, False, False]
        self.assertEqual(stats.breaks, 2)
        self.assertEqual(s.samples, 3)
        self.assertEqual(s.metrics(), ("10.000", "9.000", "11.000", "0.816"))

    def test_clock_and_sequence_wrap(self):
        stats = BusAnalysis(500000)
        stats.feed(rx(CLOCK_WRAP - 123, seq=0xffffffff), 1)
        stats.feed(rx(77, seq=0), 1.01)
        self.assertEqual(stats.breaks, 0)
        self.assertEqual(stats.streams[0x123, False, False].mean, 200)
        stats.feed(CanFrame(0x456, False, 0, [], timestamp_ms=20), 2)
        stats.feed(CanFrame(0x456, False, 0, [], timestamp_ms=25), 3)
        self.assertEqual(stats.streams[0x456, False, False].mean, 5000)

    def test_stuffing_and_window(self):
        # All-zero STD frame: 19 header + 15 CRC zeros, six stuffed bits, 13 trailing bits.
        self.assertEqual(frame_bits(0, False, False, 0, b""), 53)
        self.assertEqual(frame_bits(0, False, False, 8, bytes(8)), 127)
        self.assertTrue(67 <= frame_bits(1, True, True, 8, b"") <= 80)
        stats = BusAnalysis(500000)
        for i in range(1000):
            stats.feed(rx(i * 1000, range(8), cid=0x321), i / 1000)
        self.assertEqual(stats.window(.999), (1000, 24.2))
        self.assertEqual(stats.window(1.5)[0], 499)
        self.assertEqual(stats.window(2), (0, 0))

    def test_limits(self):
        stats = BusAnalysis(500000, limit=1)
        stats.feed(rx(0), 0)
        stats.feed(rx(5, ext=True), 1)
        stats.feed(rx(10, cid=2048), 2)
        self.assertEqual((len(stats.streams), stats.untracked, stats.rejected), (1, 1, 1))

    def test_range(self):
        self.assertEqual(parse_range("0x180 - 1FF"), (384, 511))
        self.assertEqual(parse_range("0"), (0, 0))
        for text in ("321-123", "1-2-3", "-1", "20000000", "xyz"):
            with self.assertRaises(ValueError):
                parse_range(text)


class ViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_highlight_export_and_reset(self):
        t = AnalysisTab()
        self.addCleanup(t.close)
        t.show()
        t.set_live(True, 500000)
        with patch("ui.tabs.analysis_tab.time.monotonic", return_value=10.):
            t.receive(rx(0))
            t.receive(rx(10000, [1, 3]))
            t.receive(rx(11000, ext=True))
            t.refresh()
            self.assertEqual(t.model.rowCount(), 2)
            role = Qt.ItemDataRole.BackgroundRole
            self.assertIsNone(t.model.data(t.model.index(0, 4), role))
            self.assertIsNotNone(t.model.data(t.model.index(0, 5), role))
        with patch("ui.tabs.analysis_tab.time.monotonic", return_value=11.):
            t.refresh()
            self.assertIsNone(t.model.data(t.model.index(0, 5), role))
        t.kind.setCurrentIndex(1)
        self.assertEqual(t.model.rowCount(), 1)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "stats.csv"
            t.write_csv(target)
            with target.open(encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["Mean_ms"], "10.000")
        t.search.setText("123-")
        self.assertFalse(t.export.isEnabled())
        t.set_live(False, 500000)
        t.receive(rx(12000))
        self.assertEqual(t.stats.total, 3)
        t.set_live(True, 1000000)
        self.assertEqual(t.stats.total, 0)
