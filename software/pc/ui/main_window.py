"""Main Window - 主窗口，左右分割布局"""
import json
from PySide6.QtWidgets import (
    QApplication, QMenu, QPushButton, QLabel, QFrame, QTableView, QWidget, QHBoxLayout, QVBoxLayout, QSplitter, QSizePolicy, QFileDialog, QMessageBox, QScrollArea
)
from PySide6.QtCore import Qt, QSettings, QTimer
from PySide6.QtGui import QActionGroup

from core.usb_ports import CDC_BAUDRATE, available_ports
from core.version import APP_VERSION
from core.firmware import BUNDLED, BUNDLED_V2, BOARDS, versions
from .theme import stylesheet, palette
from .capture_panel import CapturePanel
from .iap_worker import IapWorker
from .serial_panel import SerialPanel
from .log_panel import LogPanel
from .tab_widget import TabWidget
from .tabs.can_tab import CanTab, BITRATE_VALUES
from .tabs.waveform_tab import WaveformTab
from .tabs.analysis_tab import AnalysisTab
from .tabs.canopen_tab import CanOpenTab
from .tabs.quick_cmd_tab import QuickCmdTab
from .tabs.filter_tab import FilterTab
from core.can_protocol import parse_message, build_get_info


class MainWindow(QWidget):
    """主窗口"""

    def __init__(self, serial_manager, log_manager):
        super().__init__()
        self._serial_manager = serial_manager
        self._log_manager = log_manager
        self._iap = None
        self._disconnecting = self._close_pending = self._stop_failed = False
        self._pending_upgrade = None
        self._stop_timer = QTimer(self, singleShot=True)
        self._stop_timer.timeout.connect(self._stop_unconfirmed)
        self._setup_ui()
        self._connect_signals()
        self.tools_menu.insertAction(self.upgrade_action, self.can_tab.btn_get_info)
        self.tools_menu.insertAction(self.upgrade_action, self.can_tab.btn_get_status)
        self.tools_menu.insertSeparator(self.upgrade_action)
        self.recording = CapturePanel(self, serial_manager)

    def closeEvent(self, event):
        if self._iap is not None:
            event.ignore()
            return
        if self._serial_manager.active:
            self._close_pending = True
            self._pending_upgrade = None
            event.ignore()
            self._disconnect()
            return
        self.waveform_tab.shutdown()
        self.recording.shutdown()
        event.accept()

    def _setup_ui(self):
        self.setWindowTitle(f"Open-CanLink v{APP_VERSION}  ·  CAN 调试助手")
        available = self.screen().availableGeometry()
        self.resize(min(1190, available.width() - 24), min(730, available.height() - 48))
        self.setObjectName("workspace")

        # Keep controls reachable on small, high-DPI work areas.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        content = QWidget()
        content.setObjectName("workspace")
        scroll.setWidget(content)
        main_layout = QVBoxLayout(content)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        mast = QFrame()
        mast.setObjectName("mast")
        header = QHBoxLayout(mast)
        header.setContentsMargins(22, 0, 18, 0)
        mast.setFixedHeight(60)
        brand = QLabel("Open-CanLink")
        brand.setObjectName("brand")
        header.addWidget(brand)
        self.tab_widget = TabWidget()
        brand.setFixedWidth(276)
        header.addWidget(self.tab_widget.bar)
        header.addStretch()
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        header.addWidget(self.status)
        self._status("未连接")
        header.addSpacing(12)
        self.theme_button = QPushButton("外观")
        menu = QMenu(self.theme_button)
        self.theme_button.setMenu(menu)
        header.addWidget(self.theme_button)
        self.themes = QActionGroup(self)
        self.settings = QSettings("open-can-link", "Appearance")
        selected = self.settings.value("theme", "system")
        for key, name in [("system", "跟随系统"), ("light", "浅色"), ("dark", "深色")]:
            action = menu.addAction(name)
            action.setData(key)
            action.setCheckable(True)
            self.themes.addAction(action)
            action.setChecked(key == selected)
        self.themes.triggered.connect(self._change_theme)
        QApplication.styleHints().colorSchemeChanged.connect(self._apply_theme)
        self._apply_theme()
        tools = QPushButton("工具")
        menu = QMenu(tools)
        self.tools_menu = menu
        tools.setMenu(menu)
        self.upgrade_action = menu.addAction("CH32 固件升级…")
        menu.aboutToShow.connect(self._tools_opened)
        header.addWidget(tools)
        main_layout.addWidget(mast)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        # 左侧面板
        left_widget = QWidget()
        left_widget.setObjectName("sidebar")
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(16, 10, 16, 16)

        self.serial_panel = SerialPanel()
        self.serial_panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        left_layout.addWidget(self.serial_panel)

        self.log_panel = LogPanel()
        left_layout.addWidget(self.log_panel, stretch=1)

        # 右侧功能页面
        self.can_tab = CanTab()
        self.tab_widget.add_tab(self.can_tab, "CAN 收发")
        self.quick_cmd_tab = QuickCmdTab()
        self.tab_widget.add_tab(self.quick_cmd_tab, "快捷指令")
        self.filter_tab = FilterTab()
        self.tab_widget.add_tab(self.filter_tab, "过滤器")
        self.canopen_tab = CanOpenTab(lambda line: self.can_tab.can_transmit and self.send_data(line))
        self.tab_widget.add_tab(self.canopen_tab, "CANopen")
        self.analysis_tab = AnalysisTab()
        self.tab_widget.add_tab(self.analysis_tab, "总线分析")
        self.waveform_tab = WaveformTab()
        self.tab_widget.add_tab(self.waveform_tab, "波形")

        splitter.addWidget(left_widget)
        splitter.addWidget(self.tab_widget)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 4)
        splitter.setHandleWidth(3)
        splitter.setChildrenCollapsible(False)
        left_layout.setSpacing(10)
        left_widget.setMinimumWidth(312)
        splitter.setSizes([316, 874])
        self.serial_panel.show_info()
        for table in self.findChildren(QTableView):
            table.setShowGrid(True)
            table.setAlternatingRowColors(True)
            table.verticalHeader().setDefaultSectionSize(32)
        for tab in [self.can_tab, self.quick_cmd_tab, self.filter_tab]:
            tab.set_connected(False)

    def _change_theme(self, action):
        self.settings.setValue("theme", action.data())
        self._apply_theme()

    def _apply_theme(self):
        action = self.themes.checkedAction()
        mode = action.data() if action else "system"
        dark = mode == "dark" or (mode == "system" and
                                 QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        QApplication.setPalette(palette(dark))
        self.setStyleSheet(stylesheet(dark))
        self._log_manager.set_dark(dark)

    def _tools_opened(self):
        info = self.serial_panel.info
        allowed = not info or info.firmware == "ocl-v203-iap" or info.hw in {hw for _, hw in BOARDS.values()}
        idle = not self._serial_manager.active or self._serial_manager.is_connected
        self.upgrade_action.setEnabled(allowed and idle and not self._iap and not self._disconnecting)
        self.upgrade_action.setText("CH32 固件升级…" if allowed else "CH32 固件升级（设备不匹配）")

    def _status(self, text, online=False):
        self.status.setObjectName("online" if online else "offline")
        self.status.setText("●   " + text)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _connect_signals(self):
        self._log_manager.set_text_browser(self.log_panel.get_log_browser())

        self.can_tab.device_info.connect(self._identified)
        self.upgrade_action.triggered.connect(self._upgrade)
        self.serial_panel.btn_refresh.clicked.connect(self.refresh_ports)
        self.serial_panel.btn_connect.clicked.connect(self._on_toggle_connection)

        self._serial_manager.connected.connect(self._on_serial_connected)
        self._serial_manager.disconnected.connect(self._on_serial_disconnected)
        self._serial_manager.data_received.connect(self._on_data_received)

        self.log_panel.btn_clear.clicked.connect(self._log_manager.clear)
        self.log_panel.btn_save.clicked.connect(self._on_save_log)

        self.can_tab.frame_received.connect(self.canopen_tab.receive)
        self.can_tab.bus_active.connect(self.canopen_tab.set_live)
        self.can_tab.frame_received.connect(self.waveform_tab.receive)
        self.waveform_tab.replay_changed.connect(self._serial_manager.set_replay)
        self.waveform_tab.replay_changed.connect(self.can_tab.set_replay)
        self.can_tab.bus_active.connect(self.waveform_tab.set_live)
        self.analysis_tab.view.doubleClicked.connect(self._plot_byte)
        self.can_tab.frame_received.connect(self.analysis_tab.receive)
        self.can_tab.bus_active.connect(lambda enabled: self.analysis_tab.set_live(
            enabled, BITRATE_VALUES[self.can_tab.combo_bitrate.currentText()]))
        self.can_tab.send_requested.connect(self.send_data)
        self.can_tab.add_to_quick_cmd.connect(self.quick_cmd_tab.add_from_can_tab)
        self.can_tab.running_changed.connect(self.canopen_tab.dictionary.set_transmit)
        self.can_tab.running_changed.connect(self.quick_cmd_tab.set_connected)
        self.can_tab.response.connect(self.filter_tab.on_response)
        self.can_tab.response.connect(self._stop_reply)
        self.quick_cmd_tab.send_requested.connect(self._quick_send)
        self.filter_tab.send_requested.connect(self.send_data)

    def _plot_byte(self, index):
        byte = index.column() - 4
        model = self.analysis_tab.model
        key = model.keys[index.row()]
        if 0 <= byte < len(model.streams[key].payload):
            self.tab_widget.setCurrentWidget(self.waveform_tab)
            self.waveform_tab.edit(source=(*key[:2], byte))

    def refresh_ports(self):
        self.serial_panel.set_port_list(available_ports())

    def _upgrade(self):
        from core.ch32_iap import upgrade_target

        device = self.serial_panel.get_port()
        if not device or self._iap is not None:
            return
        try:
            location = self.serial_panel.get_location()
            upgrade_target(device, location)
        except RuntimeError as exc:
            QMessageBox.warning(self, "CH32 固件升级", str(exc))
            return
        panel = self.serial_panel
        try:
            image = BUNDLED_V2 if panel.info and panel.info.hw_version == "2.0" else BUNDLED
            version, pcb = versions(image.read_bytes())
        except (OSError, ValueError):
            version = pcb = ""
        prompt = QMessageBox(self)
        prompt.setWindowTitle("CH32 固件升级")
        prompt.setText(f"升级 {device} 的应用固件？")
        info = panel.info
        current = f"设备 v{info.version}" if info and info.hw else "等待设备确认"
        prompt.setInformativeText(f"{current}    ·    内置 v{version or '不可用'}\n"
                                  f"适用 CH32V203C8 / PCB V{pcb}。升级会停止 CAN，请保持 USB 连接。")
        bundled = prompt.addButton("使用内置固件", QMessageBox.ButtonRole.AcceptRole)
        bundled.setEnabled(bool(version) and (not info or not info.hw_version or info.hw_version == pcb))
        local = prompt.addButton("选择文件…", QMessageBox.ButtonRole.ActionRole)
        cancel = prompt.addButton(QMessageBox.StandardButton.Cancel)
        prompt.setDefaultButton(cancel)
        prompt.exec()
        if prompt.clickedButton() == bundled:
            filename = str(image)
        elif prompt.clickedButton() == local:
            filename, _ = QFileDialog.getOpenFileName(
                self, "选择 CH32V203C8 升级包", "", "CH32 固件 (*.iap)")
            if not filename:
                return
        else:
            return
        if self._serial_manager.active:
            self._pending_upgrade = (filename, device, location)
            self._disconnect()
            return
        self._start_upgrade(filename, device, location)

    def _start_upgrade(self, filename, device, location):
        panel = self.serial_panel
        panel.setEnabled(False)
        self._status("正在升级")
        panel.iap_progress.show()
        self._iap = IapWorker(filename, device, self, location)
        self._iap.progress.connect(self._upgrade_progress)
        self._iap.finished.connect(self._upgrade_finished)
        self._iap.start()

    def _upgrade_progress(self, percent, message):
        bar = self.serial_panel.iap_progress
        bar.setValue(percent)
        bar.setFormat(message + "  %p%")
        if percent == 100:
            self._log_manager.info(message)

    def _upgrade_finished(self):
        worker = self._iap
        self._iap = None
        worker.deleteLater()
        panel = self.serial_panel
        panel.setEnabled(True)
        panel.iap_progress.hide()
        self.refresh_ports()
        panel.select_port(worker.device, worker.location or "")
        self._status("未连接")
        if worker.result:
            result = worker.result
            if panel.get_port() == worker.device:
                panel.show_info(parse_message(json.dumps(dict(result, type="info"))))
            self._status(f"已升级至 v{result['version']}   ·   未连接")
        if worker.error:
            self._log_manager.error(worker.error)
            QMessageBox.warning(self, "CH32 升级失败", worker.error)

    def _disconnect(self):
        if self._disconnecting:
            return
        self._disconnecting = True
        self._stop_failed = False
        self.serial_panel.setEnabled(False)
        self.tab_widget.setEnabled(False)
        self._status("正在断开")
        info = self.serial_panel.info
        if self._serial_manager.is_connected and info and info.firmware != "ocl-v203-iap":
            self._stop_timer.start(850)
            self.can_tab.stop_bus()
        else:
            self._serial_manager.disconnect()

    def _stop_reply(self, msg):
        if self._stop_timer.isActive() and msg.cmd == "can_stop":
            if msg.status != "ok":
                self._stop_unconfirmed()
                return
            self._stop_timer.stop()
            self._serial_manager.disconnect()

    def _stop_unconfirmed(self):
        self._stop_timer.stop()
        self._pending_upgrade = None
        self._log_manager.warning("设备未确认停止 CAN，请检查总线状态")
        self._stop_failed = True
        self._status("未确认停止 CAN")
        self._serial_manager.disconnect()

    def _on_toggle_connection(self):
        if self._serial_manager.is_connected:
            self._disconnect()
        else:
            port = self.serial_panel.get_port()
            if not port:
                self._log_manager.warning("请先选择串口")
                return
            if self._serial_manager.connect(port, CDC_BAUDRATE, self._log_manager):
                self.serial_panel.setEnabled(False)
                self._status("正在连接")

    def _on_serial_connected(self):
        self._stop_failed = False
        self.serial_panel.setEnabled(True)
        self.serial_panel.show_info()
        self.serial_panel.set_connected_state(True)
        for tab in [self.can_tab, self.quick_cmd_tab, self.filter_tab]:
            tab.set_connected(False)
        self._log_manager.info("串口已连接")
        self._status("已连接  ·  等待设备信息", True)
        self._serial_manager.send(build_get_info())

    def _identified(self, info):
        if self._disconnecting or not self._serial_manager.is_connected:
            return
        first = self.serial_panel.info is None
        self.serial_panel.show_info(info)
        if info.firmware == "ocl-v203-iap":
            self._status("已连接  ·  IAP 升级模式", True)
            for tab in [self.can_tab, self.quick_cmd_tab, self.filter_tab]:
                tab.set_connected(False)
            return
        if info.firmware != "open-can-link" or info.hw not in {hw for _, hw in BOARDS.values()} | {"ESP32-S3+TJA1051"}:
            self._status("未识别设备")
            for tab in [self.can_tab, self.quick_cmd_tab, self.filter_tab]:
                tab.set_connected(False)
            return
        self._status("已连接" if info.periodic_v2 else "已连接 · 无周期保护", True)
        if first:
            self.can_tab.identify(info)
            self.filter_tab.set_connected(True, 4 if info.hw.startswith("CH32") else 1, info.filter_rid)

    def _on_serial_disconnected(self):
        if self._stop_timer.isActive():
            self._stop_unconfirmed()
        self._disconnecting = False
        self.serial_panel.setEnabled(True)
        self.tab_widget.setEnabled(True)
        self.serial_panel.set_connected_state(False)
        self.serial_panel.show_info()
        if not self._iap and not self._stop_failed:
            self._status("未连接")
        for tab in [self.can_tab, self.quick_cmd_tab, self.filter_tab]:
            tab.set_connected(False)
        self._log_manager.info("串口已断开")
        if self._close_pending:
            self.close()
        elif self._pending_upgrade:
            args = self._pending_upgrade
            self._pending_upgrade = None
            self._start_upgrade(*args)

    def _on_data_received(self, data):
        for i in range(self.tab_widget.count()):
            widget = self.tab_widget.widget(i)
            if hasattr(widget, 'on_data_received'):
                widget.on_data_received(data)

    def _on_save_log(self):
        path, _ = QFileDialog.getSaveFileName(self, "保存日志", "", "Text Files (*.txt)")
        if path:
            self._log_manager.save_to_file(path)

    def _quick_send(self, data):
        if not self.can_tab.can_transmit:
            return
        try:
            cmd = json.loads(data)
        except (TypeError, ValueError):
            return
        if isinstance(cmd, dict) and cmd.get("cmd") == "send":
            self.send_data(data)

    def send_data(self, data):
        return self._serial_manager.send(data)

    def get_log_manager(self):
        return self._log_manager
