import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from core.can_protocol import DeviceInfo
from ui.tabs.can_tab import CanTab
from ui.tabs.filter_tab import FilterTab


class PeriodicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tab = CanTab()
        self.sent = []
        self.tab.send_requested.connect(lambda line: self.sent.append(json.loads(line)))
        self.tab.identify(DeviceInfo(periodic_v2=True))
        self.assertEqual(self.sent, [{"cmd": "can_stop"}])
        self.reply()
        self.tab.btn_set_bitrate.click()
        self.assertEqual(self.sent[-1]["cmd"], "set_bitrate")
        self.reply()
        self.assertFalse(self.tab.btn_send.isEnabled())
        self.reply()
        self.assertTrue(self.tab.btn_send.isEnabled())

    def tearDown(self):
        self.tab.set_connected(False)
        self.tab.deleteLater()

    def reply(self, tasks=None, status="ok", **kwargs):
        msg = dict(self.sent[-1], type="response", status=status, tasks=tasks, **kwargs)
        self.tab.on_data_received(json.dumps(msg) + "\n")

    def test_listen_requires_status_and_never_sends(self):
        t = self.tab
        t.identify(DeviceInfo(periodic_v2=True, listen_only=True))
        self.reply()
        self.assertEqual(t.combo_mode.currentText(), "只听")
        t.btn_set_bitrate.click()
        self.reply()
        self.assertEqual(self.sent[-1]["cmd"], "can_listen")
        self.reply()
        self.assertEqual(self.sent[-1]["cmd"], "get_status")
        self.assertFalse(t.running)
        t.on_data_received('{"type":"status","state":"listen_only"}\n')
        self.assertTrue(t.running)
        self.assertFalse(t.can_transmit)
        self.assertFalse(t.btn_send.isEnabled())
        self.assertFalse(t.btn_add_list.isEnabled())
        self.assertFalse(t.combo_mode.isEnabled())
        t._send_once()
        self.assertEqual(self.sent[-1]["cmd"], "get_status")
        t.btn_set_bitrate.click()
        self.reply()
        t.combo_mode.setCurrentIndex(0)
        t.btn_set_bitrate.click()
        self.reply()
        self.assertEqual(self.sent[-1]["cmd"], "can_start")
        self.reply()
        self.assertFalse(t.can_transmit)
        t.on_data_received('{"type":"status","state":"running"}\n')
        self.assertTrue(t.can_transmit)
        t.on_data_received('{"type":"response","cmd":"send","status":"error","message":"tx_timeout",'
                           '"lec":3,"tx_errors":128,"rx_errors":0}\n')
        self.assertIn("ACK", t.diagnostic.text())
        self.assertIn("TEC 128", t.diagnostic.text())

    def test_wrong_mode_stops_instead_of_fallback(self):
        t = self.tab
        t.identify(DeviceInfo(listen_only=True))
        self.reply()
        t.btn_set_bitrate.click()
        self.reply()
        self.reply()
        t.on_data_received('{"type":"status","state":"running"}\n')
        self.assertEqual(self.sent[-1]["cmd"], "can_stop")
        self.assertFalse(t.can_transmit)

    def test_delete_and_rejection(self):
        t = self.tab
        t._add_periodic_row(291, False, 0, [], 10, True)
        self.assertFalse(t.periodic.active)
        self.reply([[291, 0]])
        t._add_periodic_row(291, True, 0, [], 10, True)
        self.reply([[291, 0], [291, 1]])
        t.periodic_table.selectRow(1)
        t._remove_selected()
        self.assertTrue(self.sent[-1]["ext"])
        self.assertEqual(t.periodic_table.rowCount(), 2)
        self.reply([[291, 0]])
        self.assertEqual(t.periodic_table.rowCount(), 1)
        t._stop_all()
        self.assertEqual(self.sent[-1]["cmd"], "periodic_stop_all")
        self.reply([[291, 0]], status="error")
        self.assertTrue(t.periodic.unknown)
        self.assertFalse(t.btn_start_all.isEnabled())
        t._stop_all()
        self.reply([])
        self.assertFalse(t.periodic.active)

    def test_stalled_gui_cancels_queued_starts(self):
        t = self.tab
        for i in (1, 2):
            t._add_periodic_row(i, False, 0, [], 10, False)
        t._start_all()
        t.periodic.expires = 0
        self.reply([[1, 0]])
        self.assertEqual(self.sent[-1]["cmd"], "get_periodic")
        self.assertFalse(t.periodic.queue)
        self.assertFalse(t.periodic.pulse.isActive())

    def test_timeout_and_reconnect(self):
        t = self.tab
        t._add_periodic_row(2048, True, 0, [], 10, True)
        stale = self.sent[-1]
        t.periodic.timeout()
        self.assertEqual(self.sent[-1]["cmd"], "get_periodic")
        t.on_data_received(json.dumps(dict(stale, type="response", tasks=[[2048, 1]], status="ok")) + "\n")
        self.assertTrue(t.periodic.unknown)
        self.reply([[2048, 1]])
        self.assertFalse(t.periodic.pulse.isActive())
        self.assertTrue(t.btn_stop_all.isEnabled())
        t.set_connected(False)
        t.identify(DeviceInfo())
        self.reply()
        t.btn_set_bitrate.click()
        self.reply()
        self.reply()
        self.assertTrue(t.running)
        self.assertFalse(t.btn_add_list.isEnabled())

    def test_empty_filter_and_start_failure(self):
        f = FilterTab()
        sent = []
        f.send_requested.connect(sent.append)
        f.table.setRowCount(0)
        f._apply()
        self.assertEqual(json.loads(sent[0])["filter"], [])
        f.set_connected(False)
        self.tab.stop_bus()
        self.reply()
        self.tab.btn_set_bitrate.click()
        self.reply(status="error")
        self.assertFalse(self.tab.btn_send.isEnabled())
        self.assertEqual(self.sent[-1]["cmd"], "set_bitrate")
