import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from core.bus_analysis import CLOCK_WRAP
from core.can_protocol import CanFrame
from core.recording import Capture
from core.waveform import Channel, Scope, playback, read_channels, write_channels
from ui.tabs.waveform_tab import WaveformTab, envelope


def rx(us, seq, data=(10, 0), **kw):
    return CanFrame(385, kw.pop("ext", False), len(data), list(data), us//1000, us, seq, **kw)


class DecoderTests(unittest.TestCase):
    def test_endian_and_scaling(self):
        self.assertEqual(Channel("x", 0, 4, 8).decode(b"\x12\x34"), 0x41)
        self.assertEqual(Channel("x", 0, 4, 8, order="big").decode(b"\x12\x34"), 0x23)
        self.assertEqual(Channel("x", 0, 0, 12, signed=True, order="big").decode(b"\xff\xe0"), -2)
        self.assertAlmostEqual(Channel("rpm", 1, 0, 16, signed=True, scale=.1, offset=1).decode(b"\x85\xff"), -11.3)
        self.assertIsNone(Channel("x", 0, 1, 8).decode(b"\xff"))
        self.assertEqual(Channel("x", 0, 0, 64, signed=True).decode(b"\xff"*8), -1)

    def test_validation_and_config(self):
        for spec in (dict(width=65), dict(start=-1), dict(scale=float("inf")), dict(offset=float("nan")),
                     dict(cid=2048), dict(order="middle"), dict(signed="yes")):
            with self.assertRaises(ValueError):
                Channel(**dict({"name":"s","cid":1,"start":1,"width":8}, **spec))
        demo = read_channels(Path(__file__).resolve().parents[1] / "examples/waveform-demo.json")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"signals.json"
            write_channels(path, demo)
            self.assertEqual(read_channels(path), demo)
            write_channels(path, demo[:1] * 2)
            with self.assertRaises(ValueError):
                read_channels(path)

    def test_identity_gaps_short_and_wrap(self):
        scope = Scope([Channel("x", 385, 0, 16)])
        scope.feed(rx(CLOCK_WRAP-100, 0xffffffff))
        scope.feed(rx(200, 0))
        scope.feed(rx(210, 1, ext=True))
        scope.feed(rx(220, 2, (), rtr=True))
        scope.feed(rx(230, 3, (1,)))
        scope.feed(rx(240, 4))
        scope.feed(rx(250, 6))
        scope.feed(rx(10, 7))
        points = scope.series[0].points
        self.assertEqual(points[1][0], 300)
        self.assertEqual(scope.breaks, 2)
        self.assertEqual(scope.series[0].short, 1)
        self.assertEqual([p[2] for p in points], [0,0,1,2,3])
        scope.feed(rx(31_000_000, 8))
        self.assertEqual(len(scope.series[0].points), 1)

    def test_peak_preservation(self):
        data = [(i, 0, 0) for i in range(10000)]
        data[45] = (45, 900, 0)
        data[46] = (46, -990, 0)
        result = envelope(data, 0, 10000, 100)
        self.assertIn(data[45], result)
        self.assertIn(data[46], result)
        self.assertLess(len(result), 500)
        self.assertEqual(result, sorted(result))
        # Two segments in one pixel must retain both sides of the gap.
        split = [(i, 7, int(i >= 13)) for i in range(100)]
        self.assertEqual(envelope(split, 0, 100, 2)[:4],
                         [split[0], split[12], split[13], split[49]])


class ViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_example_and_view(self):
        t = WaveformTab()
        self.addCleanup(t.close)
        t.resize(860, 620)
        t.show()
        t.example()
        t.set_live(True)
        for i in range(2500):
            t.receive(rx(i * 1000, i, (0x85, 0xff, 42, 0, 4, 1)))
        t.refresh()
        self.assertEqual(t.table.item(0, 3).text(), "-12.3 rpm")
        self.assertEqual(t.table.item(2, 3).text(), "0.25 A")
        t.plot.cursor_x = 210
        self.assertFalse(t.grab().isNull())

    def test_freeze_and_offline_isolation(self):
        t = WaveformTab()
        self.addCleanup(t.close)
        self.addCleanup(t.shutdown)
        t.show()
        t.configure([Channel("rpm",385,0,16)])
        t.set_live(True)
        t.receive(rx(100,1))
        t.refresh()
        t.pause.click()
        t.receive(rx(200,2))
        t.tick()
        self.assertEqual(len(t.plot.snapshot[2][0]), 1)
        t.pause.click()
        self.assertEqual(len(t.plot.snapshot[2][0]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"record.sqlite"
            c = Capture(path, {})
            c.feed("out",'{"cmd":"send","id":385,"data":[1,0]}')
            c.feed("in",'{"type":"rx","id":385,"data":[2,0],"dlc":2,"timestamp_us":100}\n')
            c.close()
            before = path.read_bytes()
            self.assertEqual(len(list(playback(path))), 1)
            for speed in (.25, .5, 1, 2, 4):
                t.speed.setCurrentIndex(t.speed.findData(speed))
                self.assertEqual(t.speed.currentData(), speed)
                t.replay(path)
                self.assertTrue(t.pause.isEnabled())
                t.receive(rx(300,3))
                deadline = time.monotonic()+2
                while not t.finished and time.monotonic()<deadline:
                    self.app.processEvents()
                    time.sleep(.005)
                self.assertTrue(t.finished)
                self.assertEqual(list(t.scope.series[0].points), [(0,2,0)])
            t.exit_replay()
            self.assertEqual(before, path.read_bytes())
            t.receive(rx(400,4))
            self.assertEqual(len(t.scope.series[0].points), 1)
