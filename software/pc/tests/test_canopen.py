import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from core.can_protocol import CanFrame
from core.canopen_monitor import Monitor, load_mapping
from core.serial_manager import SerialManager
from core.log_manager import LogManager
from ui.main_window import MainWindow

DEMO = Path(__file__).resolve().parents[1] / "examples/canopen-demo.json"


def frame(cid, data, **flags):
    return CanFrame(cid, flags.pop("ext", False), len(data), data, **flags)


class DecodeTests(unittest.TestCase):
    def test_heartbeat(self):
        m = Monitor(heartbeat_ms=300)
        for f in (frame(0x700, [5]), frame(0x701, [5], ext=True),
                  frame(0x701, [5], rtr=True), frame(0x701, [0x85]), frame(0x701, [0, 5])):
            m.feed(f, 0)
        self.assertFalse(m.nodes)
        m.feed(frame(0x701, [0]), 0)
        m.expire(1)
        self.assertFalse(m.nodes[1].expired)
        m.feed(frame(0x701, [127]), 1)
        m.feed(frame(0x701, [5]), 1.1)
        self.assertEqual(m.nodes[1].interval, 100)
        m.expire(1.5)
        m.expire(2)
        self.assertEqual(sum(e.detail == "超时" for e in m.events), 1)
        m.feed(frame(0x701, [4]), 2)
        self.assertIn("恢复", m.events[-1].detail)
        self.assertFalse(m.nodes[1].expired)

    def test_emcy_and_boot(self):
        m = Monitor()
        m.feed(frame(0x81, [0x10, 0x23, 3, 1, 2, 3, 4, 5]), 0)
        self.assertEqual(m.nodes[1].emergency, "0x2310")
        m.feed(frame(0x81, [0] * 8), 1)
        self.assertEqual(m.nodes[1].emergency, "已复位")
        m.feed(frame(0x181, [1]), 2)
        m.feed(frame(0x701, [0]), 3)
        self.assertFalse(m.pdos)

    def test_sdo(self):
        m = Monitor()
        m.feed(frame(0x601, [0x40, 0x18, 0x10, 1, 0, 0, 0, 0]), 0)
        self.assertFalse(m.nodes)
        m.feed(frame(0x581, [0x43, 0x18, 0x10, 1, 0x34, 0x12, 0, 0]), .01)
        self.assertEqual(m.nodes[1].identity[1], "0x00001234")
        self.assertFalse(m.pending)
        m.feed(frame(0x602, [0x40, 0, 0x20, 0, 0, 0, 0, 0]), .1)
        m.feed(frame(0x582, [0x80, 1, 0x20, 0, 0, 0, 2, 6]), .2)
        self.assertIn("对象不存在", m.events[-1].detail)
        m.expire(1.2)
        self.assertIn("未观察到响应", m.events[-1].detail)
        m.feed(frame(0x582, [0x4b, 1, 0x20, 0, 1, 2, 0, 0]), 1.4)
        self.assertIn("0x0201", m.events[-1].detail)

    def test_pdo(self):
        m = Monitor(load_mapping(DEMO))
        m.feed(frame(385, [0x85, 0xff, 42, 0]), 0)
        self.assertIn("-12.3 rpm", m.pdos[385].decoded)
        self.assertIn("42", m.pdos[385].decoded)
        m.feed(frame(385, [0]), 1)
        self.assertIn("数据不足", m.pdos[385].decoded)
        m.feed(frame(0x502, [1]), 2)
        self.assertEqual(m.pdos[0x502].name, "RPDO4")
        self.assertNotIn(2, m.nodes)
        m.feed(frame(0x180, [1]), 3)
        self.assertNotIn(0x180, m.pdos)

    def test_custom_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            items = json.loads(DEMO.read_text(encoding="utf-8"))
            item = items[0]
            item.update(id=0x321, node=7, pdo="TPDO4")
            item["signals"] = [dict(name="flag", bit=7, width=2)]
            path.write_text(json.dumps(items))
            m = Monitor(load_mapping(path))
            m.feed(frame(0x321, [128, 1]), 0)
            self.assertEqual(m.pdos[0x321].decoded, "flag 3")
            self.assertIn(7, m.nodes)
            for bad in (items * 2, [], [dict(item, node=0)], [dict(item, signals=item["signals"] * 2)],
                        [dict(item, signals=[dict(name="x", bit=63, width=2)])]):
                path.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    load_mapping(path)

    def test_offline_capture(self):
        from core.recording import Capture
        from tools.analyze_canopen import analyze
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.sqlite"
            capture = Capture(path, {})
            capture.feed("in", '{"type":"rx","id":1793,"dlc":1,"data":[5]}\n')
            capture.feed("in", '{"type":"rx","id":385,"dlc":4,"data":[133,255,42,0]}\n')
            capture.feed("out", '{"cmd":"send","id":1794,"data":[5]}')
            capture.close()
            before = path.read_bytes()
            result = analyze(path, load_mapping(DEMO))
            self.assertEqual(before, path.read_bytes())
            self.assertTrue(result["normal_end"])
            self.assertEqual(result["received_frames"], 2)
            self.assertEqual(list(result["nodes"]), [1])
            self.assertIn("-12.3 rpm", result["pdos"]["0x181"]["decoded"])

    def test_desktop_observer(self):
        app = QApplication.instance() or QApplication([])
        w = MainWindow(SerialManager(), LogManager())
        w.show()
        sent = []
        w.can_tab.send_requested.connect(sent.append)
        w.can_tab._set_running(True)
        w.can_tab.btn_pause.click()
        w._on_data_received('{"type":"rx","id":1793,"dlc":1,"data":[5]}\n')
        w.tab_widget.bar.setCurrentIndex(3)
        app.processEvents()
        self.assertEqual(w.canopen_tab.nodes.item(0, 1).text(), "运行")
        self.assertFalse(sent)
        w.can_tab._set_running(False)
        w.can_tab._set_running(True)
        self.assertFalse(w.canopen_tab.model.nodes)
        w.close()
