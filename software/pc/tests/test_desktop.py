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
            settings.return_value.value.side_effect = {"port": second.device}.get
            panel.restore_settings()
            panel.save_settings()
            settings.return_value.setValue.assert_any_call("port", second.device)
        panel.set_port_list([second, first])
        self.assertEqual(panel.combo_ports.toolTip(), second.device)
        with patch.object(manager, "connect") as connect:
            panel.btn_connect.click()
            connect.assert_called_once_with(second.device, 115200, log)
        panel.set_port_list([first])
        self.assertFalse(panel.btn_connect.isEnabled())
        self.assertEqual(panel.get_port(), "")
        panel.set_port_list([first])
        self.assertEqual(panel.get_port(), "")
        panel.set_port_list([first, second])
        self.assertEqual(panel.get_port(), second.device)
        with patch("ui.serial_panel.QSettings") as settings:
            settings.return_value.value.return_value = "COM10"
            panel.restore_settings()
            self.assertEqual(panel.get_port(), "")
            self.assertFalse(panel.btn_connect.isEnabled())
        window._iap = Mock(device=second.device, location=None, error=None, result=None)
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

    def test_small_workspace(self):
        from PySide6.QtWidgets import QScrollArea
        w = MainWindow(SerialManager(), LogManager())
        self.addCleanup(w.close)
        w.resize(660, 310)
        w.show()
        self.app.processEvents()
        area = w.findChild(QScrollArea)
        self.assertEqual((w.width(), w.height()), (660, 310))
        for bar in (area.horizontalScrollBar(), area.verticalScrollBar()):
            self.assertGreater(bar.maximum(), 0)
        w.resize(1366, 768)
        self.app.processEvents()
        self.assertEqual(area.horizontalScrollBar().maximum(), 0)
        self.assertEqual(area.verticalScrollBar().maximum(), 0)

    def test_reused_port_before_upgrade(self):
        w = MainWindow(SerialManager(), LogManager())
        self.addCleanup(w.close)
        panel = w.serial_panel
        def board(name, location):
            return SimpleNamespace(device=name, location=location, vid=0x1a86, pid=0xfe0c)

        original = board("COM7", "1-3.1")
        swapped = [board("COM7", "1-3.3"), board("COM12", original.location)]
        panel.set_port_list([original])
        panel.select_port("COM7")
        with patch("core.ch32_iap.comports", return_value=swapped), \
                patch("ui.main_window.QMessageBox") as dialog, patch.object(w, "_start_upgrade") as start:
            w._upgrade()
            dialog.warning.assert_called_once()
            dialog.assert_not_called()
            start.assert_not_called()
        saved = {}
        with patch("ui.serial_panel.QSettings") as settings:
            settings.return_value.setValue.side_effect = saved.__setitem__
            settings.return_value.value.side_effect = saved.get
            panel.save_settings()
            self.assertEqual(saved, {"port": "COM7", "location": original.location})
            panel.set_port_list(swapped)
            self.assertFalse(panel.get_port())
            panel.select_port("COM7")
            self.assertEqual(panel.get_location(), "1-3.3")
            panel.restore_settings()
            self.assertFalse(panel.get_port())
            panel.set_port_list([original])
            self.assertEqual(panel.get_port(), "COM7")
            self.assertEqual(panel.get_location(), original.location)

    def test_windows_iap_identity(self):
        from core import ch32_iap as iap
        def port(name, location):
            return SimpleNamespace(device=name, location=location, vid=0x1a86, pid=0xfe0c)

        target = port("COM7", "1-3.1")
        with patch.object(iap.sys, "platform", "win32"), patch.object(iap, "comports") as ports, \
                patch.object(iap.serial, "Serial") as serial, patch.object(iap.time, "sleep"):
            for devices in ([port("COM7", None)], [target, port("COM10", target.location)]):
                ports.return_value = devices
                with self.assertRaises(RuntimeError):
                    iap.upgrade(BUNDLED, "COM7")
            ports.return_value = [port("COM7", "1-3.3"), port("COM12", target.location)]
            with self.assertRaises(RuntimeError):
                iap.upgrade(BUNDLED, "COM7", location=target.location)
            self.assertEqual(iap.upgrade_target(None, target.location).device, "COM12")
            serial.assert_not_called()
            with patch.object(iap, "identify", return_value=("boot", {})):
                iap.connect(target, "boot")
            self.assertEqual(serial.call_args.args[0], "COM12")
