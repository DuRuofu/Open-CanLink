import os
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from core.can_protocol import parse_message
from core.firmware import BUNDLED, versions
from core.serial_manager import SerialManager
from core.log_manager import LogManager
from ui.main_window import MainWindow
from tools.sync_firmware import sync


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def test_bundle(self):
        data = BUNDLED.read_bytes()
        version, pcb = versions(data)
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        self.assertEqual(pcb, "1.0")
        with TemporaryDirectory() as directory:
            target = Path(directory) / "bundle.iap"
            bad = Path(directory) / "bad.iap"
            bad.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
            with patch("tools.sync_firmware.BUNDLED", target):
                sync(BUNDLED)
                with self.assertRaises(ValueError):
                    sync(bad)
                self.assertEqual(target.read_bytes(), data)

    def test_navigation_and_controls(self):
        w = MainWindow(SerialManager(), LogManager())
        w.show()
        for i in (1, 2, 0):
            w.tab_widget.bar.setCurrentIndex(i)
            self.assertEqual(w.tab_widget.currentIndex(), i)
        tab = w.can_tab
        self.assertFalse(tab.periodic_table.isVisible())
        tab.show_periodic.click()
        self.assertTrue(tab.periodic_table.isVisible())
        tab.btn_pause.click()
        self.assertTrue(tab._paused)
        self.assertEqual(tab.btn_pause.text(), "继续")
        tab.btn_pause.click()
        w._tools_opened()
        self.assertNotIn("指示灯自检", [a.text() for a in w.tools_menu.actions()])
        for table in (tab.table, w.analysis_tab.view, w.waveform_tab.table):
            self.assertTrue(table.showGrid())
            self.assertTrue(table.alternatingRowColors())
        w.close()

    def test_usb_labels_and_connection(self):
        manager, log = SerialManager(), LogManager()
        window = MainWindow(manager, log)
        panel = window.serial_panel
        self.assertFalse(hasattr(panel, "combo_baudrate"))
        first, second, win = [SimpleNamespace(device=path, vid=0x1a86, pid=0xfe0c)
                              for path in ("/dev/cu.usbmodem114101", "/dev/cu.usbmodem114301", "COM7")]
        other = SimpleNamespace(device="COM9", vid=None, pid=None)
        panel.set_port_list([first, second, win, other])
        self.assertEqual([panel.combo_ports.itemText(i) for i in range(4)],
                         ["Open-CanLink · 114101", "Open-CanLink · 114301", "Open-CanLink · COM7", "COM9"])
        with patch("ui.serial_panel.QSettings") as settings:
            settings.return_value.value.return_value = second.device
            panel.restore_settings()
            panel.save_settings()
            settings.return_value.setValue.assert_called_once_with("port", second.device)
        panel.set_port_list([second, first])
        self.assertEqual(panel.combo_ports.toolTip(), second.device)
        with patch.object(manager, "connect") as connect:
            panel.btn_connect.click()
            connect.assert_called_once_with(second.device, 115200, log)
        panel.set_port_list([first])
        self.assertFalse(panel.btn_connect.isEnabled())
        self.assertEqual(panel.get_port(), "")
        window._iap = Mock(device=second.device, error=None, result=None)
        with patch("serial.tools.list_ports.comports", return_value=[first, second]):
            window._upgrade_finished()
        self.assertEqual(panel.get_port(), second.device)
        window.close()

    def test_neutral_themes(self):
        from ui.theme import LIGHT, DARK, stylesheet
        from PySide6.QtGui import QColor
        for dark, colors in ((False, LIGHT), (True, DARK)):
            self.assertNotIn("$", stylesheet(dark))
            for key, color in colors.items():
                if key != "online":
                    self.assertEqual(QColor(color).saturation(), 0, key)

    def test_device_info(self):
        w = MainWindow(SerialManager(), LogManager())
        panel = w.serial_panel
        self.assertFalse(hasattr(panel, "btn_iap"))
        panel.show_info(parse_message('{"type":"info","hw":"ESP32-S3+TJA1051","version":"0.1.0"}'))
        self.assertEqual(panel.values[1].text(), "未上报")
        w._tools_opened()
        self.assertFalse(w.upgrade_action.isEnabled())
        panel.show_info(parse_message('{"type":"info","hw":"CH32V203+TJA1051T",'
                                      '"hw_version":"1.0","version":"0.3.1","clock":"HSI"}'))
        self.assertEqual([x.text() for x in panel.values][1:], ["V1.0", "v0.3.1"])
        w._tools_opened()
        self.assertTrue(w.upgrade_action.isEnabled())
        panel.show_info(parse_message('{"type":"info","firmware":"ocl-v203-iap","version":"1"}'))
        self.assertEqual(panel.values[2].text(), "IAP v1")
        for action in w.themes.actions():
            action.setChecked(True)
            w._apply_theme()
            if action.data() != "system":
                self.assertEqual(w.palette().window().color().lightness() < 128, action.data() == "dark")
        w._on_serial_disconnected()
        self.assertTrue(all(v.text() == "—" for v in panel.values))
        w.close()
