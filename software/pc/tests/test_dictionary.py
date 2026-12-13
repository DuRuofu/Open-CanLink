import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from core.can_protocol import CanFrame
from core.object_dictionary import DEFAULTS, Entry, Upload, load_eds
from ui.tabs.dictionary_page import DictionaryPage


def response(cmd=0x43, payload=(1, 2, 3, 4), **kwargs):
    return CanFrame(0x581, False, 8, [cmd, 0x18, 0x10, 1, *payload], **kwargs)


class DictionaryTests(unittest.TestCase):
    def parse(self, data):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "device.eds"
            path.write_bytes(data)
            return load_eds(path)

    def test_eds_records(self):
        text = """[DeviceInfo]
VendorName=Demo
[2000]
ObjectType=0x9
SubNumber=2
[2000subA]
ParameterName=电流 %
DataType=0x0003 ; signed
AccessType=RW
[1000]
DataType=7
AccessType=const
"""
        for encoding in ("utf-8-sig", "gb18030"):
            objects = self.parse(text.encode(encoding))
            self.assertEqual([x.address for x in objects], ["1000:00", "2000:0A"])
            self.assertEqual(objects[1].name, "电流 %")
            self.assertTrue(all(x.readable for x in objects))

    def test_reject_invalid(self):
        for data in (b"", b"[2000]\nDataType=X", b"[2000]\nDataType=7\n[2000sub0]\nDataType=5"):
            with self.assertRaises(ValueError):
                self.parse(data)
        for entry in self.parse(b"[2000]\nDataType=7\nAccessType=wo\n[2001]\nDataType=99\nAccessType=ro"):
            with self.assertRaises(ValueError):
                Upload(1, entry).request()
        for node in (0, 128):
            with self.assertRaises(ValueError):
                Upload(node, DEFAULTS[0]).request()

    def test_match_only(self):
        req = Upload(1, DEFAULTS[2])
        self.assertEqual(json.loads(req.request()), {
            "cmd": "send", "id": 0x601, "ext": False, "data": [64, 24, 16, 1, 0, 0, 0, 0]})
        for attr, value in (("rtr", True), ("ext", True), ("dlc", 7), ("id", 0x582)):
            frame = response()
            setattr(frame, attr, value)
            self.assertIsNone(req.decode(frame))
        for i in (1, 2, 3):
            frame = response()
            frame.data[i] += 1
            self.assertIsNone(req.decode(frame))
        with self.assertRaisesRegex(ValueError, "06020000"):
            req.decode(response(0x80, [0, 0, 2, 6]))
        for cmd in (0x41, 0x4b):
            with self.assertRaises(ValueError):
                req.decode(response(cmd))

    def test_scalars(self):
        for dtype, cmd, data, expected in (
                (3, 0x4b, [0x85, 255, 0, 0], "-123"), (5, 0x4f, [255, 0, 0, 0], "255"),
                (16, 0x47, [255]*4, "-1"), (7, 0x42, [255]*4, "4294967295"),
                (8, 0x43, [0, 0, 128, 63], "1")):
            req = Upload(1, Entry(0x1018, 1, "test", dtype, "ro"))
            self.assertEqual(req.decode(response(cmd, data))[0], expected)

    def test_page_lifecycle(self):
        app = QApplication.instance() or QApplication([])
        sent = []
        page = DictionaryPage(lambda line: sent.append(line) or True)
        page.search.setText("0x1018:01")
        page.start()
        self.assertFalse(sent)
        page.set_transmit(True)
        page.read.click()
        page.start()
        self.assertEqual(len(sent), 1)
        page.receive(response())
        self.assertEqual(page.table.item(2, 4).text(), "67305985")
        page.node.setValue(2)
        self.assertEqual(page.table.item(2, 4).text(), "—")
        page.read.click()
        page.set_transmit(False)
        self.assertFalse(page.timer.isActive())
        page.populate(DEFAULTS[:1], "demo")
        page.set_transmit(True)
        page.search.setText("missing")
        page.start()
        self.assertEqual(len(sent), 2)
        page.search.clear()
        page.send = lambda line: False
        page.read.click()
        self.assertIn("发送失败", page.status.text())
        self.assertIsNone(page.pending)
        page.close()
