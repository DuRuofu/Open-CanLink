"""
CAN Tab — Combined CAN monitor + send in a single page.

Top: CAN frame monitor with frame rate
Bottom: CAN frame send area with clickable history and periodic list
"""

from collections import deque

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QGroupBox, QLabel, QLineEdit, QPushButton, QComboBox,
    QSpinBox, QRadioButton, QButtonGroup, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QMessageBox, QSplitter,
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QAction, QFont, QFontDatabase, QRegularExpressionValidator

from core.periodic import PeriodicControl
from core.can_protocol import (
    LineBuffer, parse_message, CanFrame, CanStatus, CommandResponse, DeviceInfo,
    build_send, build_can_start, build_can_listen, build_can_stop,
    build_set_bitrate, build_get_status, build_get_info,
)

MAX_ROWS = 2000
MAX_PERIODIC = 4
BITRATES = ["125K", "250K", "500K", "1M"]
BITRATE_VALUES = {"125K": 125000, "250K": 250000, "500K": 500000, "1M": 1000000}


class CanTab(QWidget):
    """Merged CAN monitor + send page."""

    frame_received = Signal(object)
    bus_active = Signal(bool)
    running_changed = Signal(bool)
    response = Signal(object)
    device_info = Signal(object)
    send_requested = Signal(str)
    add_to_quick_cmd = Signal(int, bool, int, list, int)  # id, ext, dlc, data, period_ms

    def __init__(self):
        super().__init__()
        self._line_buffer = LineBuffer()
        self._is_connected = False
        self.running = False
        self.replaying = False
        self.listen_supported = False
        self.supported = False
        self.phase = ""
        self.bus_timer = QTimer(self, singleShot=True)
        self.bus_timer.timeout.connect(self._bus_timeout)
        self.periodic = PeriodicControl(self)
        self.periodic.send.connect(self._send_json)
        self.periodic.changed.connect(self._update_slots)
        self.periodic.removed.connect(self._remove_key)
        self._frame_count = 0
        self._last_sec_count = 0
        self._fps = 0
        self.recording_active = False
        self._paused = False
        self.pending_display = deque(maxlen=MAX_ROWS)
        self.paint_timer = QTimer(self)
        self.paint_timer.timeout.connect(self._paint_frames)
        self.paint_timer.start(60)
        self._setup_ui()

        # Frame rate timer
        self._fps_timer = QTimer(self)
        self._fps_timer.timeout.connect(self._update_fps)
        self._fps_timer.start(1000)

    # ── UI Setup ─────────────────────────────────────────

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)

        layout.setSpacing(14)

        # ── Top: Monitor + Control ──
        top = QWidget()
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)

        # Control bar
        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        top_layout.setSpacing(14)

        ctrl.addWidget(QLabel("速率"))
        self.combo_bitrate = QComboBox()
        self.combo_bitrate.addItems(BITRATES)
        self.combo_bitrate.setCurrentText("500K")
        ctrl.addWidget(self.combo_bitrate)

        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["正常", "只听"])
        self.combo_mode.setToolTip("正常模式会应答总线。只听模式不应答，也不能发送。")
        ctrl.addWidget(self.combo_mode)
        self.btn_set_bitrate = QPushButton("启动 CAN")
        self.btn_set_bitrate.setToolTip("修改速率或模式前请停止 CAN。")
        self.btn_set_bitrate.clicked.connect(self._toggle_bus)
        ctrl.addWidget(self.btn_set_bitrate)

        self.btn_get_status = QAction("查询总线状态", self)
        self.btn_get_status.triggered.connect(lambda: self._send_json(build_get_status()))
        self.btn_get_info = QAction("刷新设备信息", self)
        self.btn_get_info.triggered.connect(lambda: self._send_json(build_get_info()))

        ctrl.addStretch()

        self.btn_pause = QPushButton("暂停")
        self.btn_pause.setCheckable(True)
        self.btn_pause.toggled.connect(self._pause)
        ctrl.addWidget(self.btn_pause)

        self.btn_clear_mon = QPushButton("清空")
        self.btn_clear_mon.clicked.connect(self._clear_monitor)
        ctrl.addWidget(self.btn_clear_mon)

        self.btn_record = QPushButton("录制")
        self.btn_record.setEnabled(False)
        ctrl.addWidget(self.btn_record)
        self.btn_save_csv = QPushButton("快照")
        self.btn_save_csv.setToolTip("仅导出当前表格，最多 2,000 帧。完整录制请从工具菜单导出。")
        self.btn_save_csv.clicked.connect(self._save_csv)
        ctrl.addWidget(self.btn_save_csv)

        self.lbl_fps = QLabel("0 fps   ·   0 帧")
        self.lbl_fps.setObjectName("metric")
        ctrl.insertWidget(5, self.lbl_fps)
        ctrl.insertSpacing(6, 12)

        for button in (self.btn_save_csv, self.btn_clear_mon):
            button.setObjectName("flat")
        top_layout.addLayout(ctrl)
        self.diagnostic = QLabel()
        self.diagnostic.setTextFormat(Qt.TextFormat.PlainText)
        self.diagnostic.setWordWrap(True)
        self.diagnostic.hide()
        top_layout.addWidget(self.diagnostic)

        self.record_status = QLabel()
        self.record_status.setWordWrap(True)
        self.record_status.setTextFormat(Qt.TextFormat.PlainText)
        self.record_status.hide()
        top_layout.addWidget(self.record_status)
        # Monitor table
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["序号", "设备时间 (s)", "ID", "类型", "DLC", "数据"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        h.setStretchLastSection(True)
        self.table.setColumnWidth(0, 88)
        self.table.setColumnWidth(1, 142)
        self.table.setColumnWidth(2, 114)
        self.table.setColumnWidth(3, 65)
        self.table.setColumnWidth(4, 55)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        fixed_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        fixed_font.setPointSize(10)
        self.table.setFont(fixed_font)
        self.table.doubleClicked.connect(self._on_row_double_clicked)
        self.empty = QLabel("等待接收 CAN 帧", self.table.viewport())
        self.empty.setObjectName("empty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        QVBoxLayout(self.table.viewport()).addWidget(self.empty)
        top_layout.addWidget(self.table)

        layout.addWidget(top, 1)

        # ── Bottom: Send area ──
        bottom = QWidget()
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 2, 0, 0)
        bottom_layout.setSpacing(8)

        send_group = QGroupBox("发送 CAN 帧")
        send_layout = QGridLayout(send_group)
        send_layout.setContentsMargins(2, 4, 2, 2)
        send_layout.setVerticalSpacing(12)

        # Row 0: ID [Hex][Dec] [STD][EXT] DLC:[▾]
        id_row = QHBoxLayout()
        id_row.setSpacing(9)
        id_row.addWidget(QLabel("帧 ID"))
        self.edit_id = QLineEdit("0x123")
        self.edit_id.setMaximumWidth(100)
        id_row.addWidget(self.edit_id)

        self.radio_hex = QRadioButton("Hex")
        self.radio_hex.setChecked(True)
        self.radio_dec = QRadioButton("Dec")
        self._id_fmt_group = QButtonGroup(self)
        self._id_fmt_group.addButton(self.radio_hex)
        self._id_fmt_group.addButton(self.radio_dec)
        self._id_fmt_group.buttonClicked.connect(self._on_id_format)
        id_row.addWidget(self.radio_hex)
        id_row.addWidget(self.radio_dec)

        id_row.addSpacing(8)
        self.radio_std = QRadioButton("STD")
        self.radio_std.setChecked(True)
        self.radio_ext = QRadioButton("EXT")
        self._type_group = QButtonGroup(self)
        self._type_group.addButton(self.radio_std)
        self._type_group.addButton(self.radio_ext)
        id_row.addWidget(self.radio_std)
        id_row.addWidget(self.radio_ext)

        id_row.addSpacing(8)
        id_row.addWidget(QLabel("DLC"))
        self.spin_dlc = QSpinBox()
        self.spin_dlc.setRange(0, 8)
        self.spin_dlc.setValue(4)
        self.spin_dlc.setMaximumWidth(50)
        self.spin_dlc.valueChanged.connect(self._on_dlc)
        id_row.addWidget(self.spin_dlc)
        id_row.addStretch()
        send_layout.addLayout(id_row, 0, 0, 1, 3)

        # Row 1: Data + buttons in one compact row
        data_btn_row = QHBoxLayout()
        data_btn_row.setSpacing(8)
        data_btn_row.addWidget(QLabel("数据"))
        self.edit_data = QLineEdit("01 02 03 04")
        self.edit_data.setPlaceholderText("01 02 03 04 ... 空格分隔")
        data_btn_row.addWidget(self.edit_data, stretch=1)

        self.btn_send = QPushButton("发送一次")
        self.btn_send.setObjectName("primary")
        self.btn_send.clicked.connect(self._send_once)
        self.btn_save_quick = QPushButton("存为快捷")
        self.btn_save_quick.clicked.connect(self._save_to_quick)
        data_btn_row.addWidget(self.btn_save_quick)
        self.show_periodic = QPushButton("周期发送")
        self.show_periodic.setCheckable(True)
        data_btn_row.addWidget(self.show_periodic)
        self.btn_send.setMinimumWidth(92)
        data_btn_row.addWidget(self.btn_send)
        send_layout.addLayout(data_btn_row, 1, 0, 1, 3)

        bottom_layout.addWidget(send_group)

        # Periodic list
        list_group = QWidget()
        list_group.hide()
        self.show_periodic.toggled.connect(list_group.setVisible)
        list_layout = QVBoxLayout(list_group)
        list_layout.setContentsMargins(2, 4, 2, 2)
        list_layout.setSpacing(7)
        period = QHBoxLayout()
        period.addWidget(QLabel("间隔"))
        self.edit_period = QLineEdit("100")
        self.edit_period.setMaximumWidth(80)
        period.addWidget(self.edit_period)
        period.addWidget(QLabel("ms"))
        self.btn_add_list = QPushButton("添加周期")
        self.btn_add_list.clicked.connect(self._add_to_list)
        period.addWidget(self.btn_add_list)
        period.addStretch()
        list_layout.addLayout(period)
        self.periodic_table = QTableWidget(0, 5)
        self.periodic_table.setHorizontalHeaderLabels(["ID", "类型", "数据", "周期", "操作"])
        h2 = self.periodic_table.horizontalHeader()
        h2.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        h2.setStretchLastSection(False)
        h2.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.periodic_table.setColumnWidth(4, 100)
        self.periodic_table.setColumnWidth(0, 120)
        self.periodic_table.setColumnWidth(1, 70)
        self.periodic_table.setColumnWidth(2, 140)
        self.periodic_table.setColumnWidth(3, 90)
        self.periodic_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.periodic_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.periodic_table.verticalHeader().setVisible(False)
        self.periodic_table.setFixedHeight(164)
        list_layout.addWidget(self.periodic_table)

        list_bar = QHBoxLayout()
        list_bar.setSpacing(8)
        self.btn_stop_all = QPushButton("全部停止")
        self.btn_stop_all.clicked.connect(self._stop_all)
        list_bar.addWidget(self.btn_stop_all)
        self.btn_start_all = QPushButton("全部启动")
        self.btn_start_all.clicked.connect(self._start_all)
        list_bar.addWidget(self.btn_start_all)
        self.btn_remove_sel = QPushButton("移除选中")
        self.btn_remove_sel.clicked.connect(self._remove_selected)
        list_bar.addWidget(self.btn_remove_sel)
        list_bar.addStretch()
        self.lbl_slots = QLabel(f"0/{MAX_PERIODIC}")
        list_bar.addWidget(self.lbl_slots)
        list_layout.addLayout(list_bar)
        bottom_layout.addWidget(list_group)

        layout.addWidget(bottom)

        # Init
        self._on_dlc(4)

    # ── Connection state ─────────────────────────────────

    def set_connected(self, connected: bool):
        self._is_connected = connected
        self.pending_display.clear()
        self.bus_timer.stop()
        self.phase = ""
        self.supported = False
        self.listen_supported = False
        self.combo_mode.setCurrentIndex(0)
        self.diagnostic.hide()
        self._set_running(False)
        for w in (self.btn_get_status, self.btn_get_info, self.btn_save_quick):
            w.setEnabled(connected)
        if not connected:
            self._line_buffer.reset()

    def identify(self, info):
        self.set_connected(True)
        self.supported = info.periodic_v2
        self.listen_supported = info.listen_only
        self.combo_mode.setCurrentIndex(1 if self.listen_supported else 0)
        self.combo_mode.setToolTip("只听不应答、不发送。正常模式会应答总线。" if self.listen_supported
                                   else "此固件未提供只听模式，仅支持正常模式。")
        self._update_slots()
        # A previous client may have left CAN running.
        self.stop_bus()

    @property
    def can_transmit(self):
        return self.running and not self.replaying and self.combo_mode.currentIndex() == 0

    def set_replay(self, active):
        if active == self.replaying:
            return
        self.replaying = active
        if active and (self.periodic.active or self.periodic.pending or self.periodic.unknown and self.periodic.ready):
            # A pending start may already have reached the board.
            self.stop_bus()
        else:
            self._update_transmit()

    def _set_running(self, running):
        self.running = running
        self.bus_active.emit(running)
        self._update_transmit()
        self._bus_controls()

    def _update_transmit(self):
        self.btn_send.setEnabled(self.can_transmit)
        self.running_changed.emit(self.can_transmit)
        self.periodic.reset(self.can_transmit and self.supported)

    def _bus_controls(self):
        self.btn_set_bitrate.setEnabled(self._is_connected and self.phase in ("", "unknown"))
        self.combo_bitrate.setEnabled(self._is_connected and not self.phase and not self.running)
        self.combo_mode.setEnabled(self.listen_supported and self.combo_bitrate.isEnabled())
        self.btn_set_bitrate.setText("状态未知 · 停止" if self.phase == "unknown" else
                                     "等待确认" if self.phase else "停止 CAN" if self.running else "启动 CAN")

    def _bus_request(self, phase, line):
        self.phase = phase
        self._bus_controls()
        self.bus_timer.start(800)
        self._send_json(line)

    def _toggle_bus(self):
        if self.running or self.phase == "unknown":
            self.stop_bus()
        elif self._is_connected and not self.phase:
            self.diagnostic.hide()
            self._bus_request("set_bitrate", build_set_bitrate(BITRATE_VALUES[self.combo_bitrate.currentText()]))

    def stop_bus(self):
        self._set_running(False)
        self._bus_request("can_stop", build_can_stop())

    def _bus_timeout(self):
        self.phase = "unknown"
        self._set_running(False)

    def _on_response(self, msg):
        self.periodic.receive(msg)
        if self.phase and self.phase == msg.cmd:
            self.bus_timer.stop()
            if msg.status != "ok":
                self._bus_timeout()
            elif msg.cmd == "set_bitrate":
                if self.combo_mode.currentIndex() == 1:
                    self._bus_request("can_listen", build_can_listen())
                else:
                    self._bus_request("can_start", build_can_start())
            elif msg.cmd in ("can_start", "can_listen") and self.listen_supported:
                self._bus_request("verify", build_get_status())
            else:
                self.phase = ""
                self._set_running(msg.cmd == "can_start")
        if msg.status == "error" and msg.cmd in ("send", "can_start", "can_listen", "set_bitrate", "heartbeat"):
            reasons = {"listen_only": "只听模式禁止发送", "stopped": "CAN 未启动",
                       "bus_off": "总线关闭", "no_mailbox": "无空闲发送邮箱",
                       "tx_timeout": "发送超时", "invalid_frame": "帧参数错误", "revoked": "发送已撤销"}
            self._diagnose(reasons.get(msg.message, msg.message), msg)
            if msg.message in ("bus_off", "stopped", "listen_only") and self.can_transmit:
                self._bus_timeout()
        elif msg.cmd == "send" and msg.status == "ok":
            self.diagnostic.hide()
        self.response.emit(msg)

    def _diagnose(self, label, msg):
        if msg.lec is not None:
            errors = {0: "无错误", 1: "填充错误", 2: "格式错误", 3: "未收到 ACK，请核对对端模式和速率",
                      4: "隐性位错误", 5: "显性位错误", 6: "CRC 错误", 7: "软件置位"}
            label += f"  ·  {errors.get(msg.lec, '未知错误')}  ·  LEC {msg.lec}   TEC {msg.tx_errors}   REC {msg.rx_errors}"
        self.diagnostic.setText(label)
        self.diagnostic.show()

    # ── Monitor ──────────────────────────────────────────

    def on_data_received(self, data: str):
        lines = self._line_buffer.feed(data)
        for line in lines:
            msg = parse_message(line)
            if isinstance(msg, CanFrame):
                self.frame_received.emit(msg)
                self._add_frame(msg)
            elif isinstance(msg, CommandResponse):
                self._on_response(msg)
                icon = "✓" if msg.status == "ok" else "✗"
                self._log(f"<<< [{icon}] {msg.cmd} {msg.message}".rstrip())
                if msg.cmd == "can_start" and msg.status == "ok":
                    self._log("<<< CAN 已启动")
            elif isinstance(msg, CanStatus):
                expected = "listen_only" if self.combo_mode.currentIndex() else "running"
                verifying = self.phase == "verify"
                if verifying:
                    self.bus_timer.stop()
                if (verifying or self.running) and msg.state != expected:
                    self.stop_bus()
                    self._diagnose("总线状态不符，已请求停止", msg)
                elif verifying:
                    self.phase = ""
                    self._set_running(True)
                elif not self.recording_active or msg.lec:
                    self._diagnose({"listen_only": "只听", "running": "正常模式", "stopped": "已停止",
                                    "bus_off": "总线关闭"}.get(msg.state, "状态未知"), msg)
                color = "green" if msg.state == "running" else ("red" if msg.state == "bus_off" else "gray")
                self._log(f"<<< CAN: <span style='color:{color}'>{msg.state}</span> tx_err={msg.tx_errors} rx_err={msg.rx_errors}")
            elif isinstance(msg, DeviceInfo):
                self.device_info.emit(msg)
                self._log(f"<<< 设备: {msg.firmware} v{msg.version} ({msg.hw})")

    def _add_frame(self, frame: CanFrame):
        self._frame_count += 1
        self._last_sec_count += 1
        if not self._paused:
            self.pending_display.append((self._frame_count, frame))

    def _paint_frames(self):
        if not self.pending_display or self._paused:
            return
        self.empty.hide()
        table = self.table
        vbar = table.verticalScrollBar()
        follow = vbar.value() >= vbar.maximum() - 10
        table.setUpdatesEnabled(False)
        try:
            excess = table.rowCount() + len(self.pending_display) - MAX_ROWS
            if excess > 0:
                table.model().removeRows(0, excess)
            row = table.rowCount()
            table.setRowCount(row + len(self.pending_display))
            while self.pending_display:
                index, frame = self.pending_display.popleft()
                us = frame.timestamp_us
                stamp = f"{us // 1000000}.{us % 1000000:06d}" if us is not None else f"{frame.timestamp_ms / 1000:.3f}"
                self._set_cell(row, 0, str(frame.seq if frame.seq is not None else index), Qt.AlignmentFlag.AlignCenter)
                self._set_cell(row, 1, stamp, Qt.AlignmentFlag.AlignCenter)
                self._set_cell(row, 2, f"0x{frame.id:X}", Qt.AlignmentFlag.AlignCenter)
                self._set_cell(row, 3, "EXT" if frame.ext else "STD", Qt.AlignmentFlag.AlignCenter)
                self._set_cell(row, 4, str(frame.dlc), Qt.AlignmentFlag.AlignCenter)
                self._set_cell(row, 5, "RTR" if frame.rtr else " ".join(f"{b:02X}" for b in frame.data) or "--")
                row += 1
            if follow:
                table.scrollToBottom()
        finally:
            table.setUpdatesEnabled(True)

    def _on_row_double_clicked(self, idx):
        """Fill send area from monitor row."""
        row = idx.row()
        id_text = self.table.item(row, 2)
        type_text = self.table.item(row, 3)
        dlc_text = self.table.item(row, 4)
        data_text = self.table.item(row, 5)
        if not all([id_text, type_text, dlc_text, data_text]):
            return

        if data_text.text() == "RTR":
            self.diagnostic.setText("远程帧不能作为数据帧复用，发送区保持不变")
            self.diagnostic.show()
            return
        self.edit_id.setText(id_text.text())
        self.radio_hex.setChecked(True)
        if type_text.text() == "EXT":
            self.radio_ext.setChecked(True)
        else:
            self.radio_std.setChecked(True)
        dlc = int(dlc_text.text())
        self.spin_dlc.setValue(dlc)
        self.edit_data.setText("" if dlc == 0 else data_text.text())

    def _pause(self, paused):
        if paused:
            self._paint_frames()
        self._paused = paused
        self.btn_pause.setText("继续" if paused else "暂停")

    def _clear_monitor(self):
        self.pending_display.clear()
        self.empty.show()
        self.table.setRowCount(0)
        self._frame_count = 0

    def _update_fps(self):
        self._fps = self._last_sec_count
        self._last_sec_count = 0
        self.lbl_fps.setText(f"{self._fps} fps   ·   {self._frame_count} 帧")

    # ── Save ────────────────────────────────────────────

    def _save_csv(self):
        self._paint_frames()
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getSaveFileName(self, "保存当前窗口快照", "", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write("Seq,DeviceSeconds,ID,Type,DLC,Data\n")
            for row in range(self.table.rowCount()):
                cols = [self.table.item(row, c).text() if self.table.item(row, c) else ""
                        for c in range(6)]
                f.write(",".join(cols) + "\n")

    # ── Send ─────────────────────────────────────────────


    def _send_once(self):
        if not self.can_transmit:
            return
        try:
            can_id, ext = self._parse_id()
            dlc = self.spin_dlc.value()
            data = self._parse_data(dlc)
        except ValueError as e:
            QMessageBox.warning(self, "检查发送参数", str(e))
            return
        self._send_json(build_send(can_id, ext, data))

    def _save_to_quick(self):
        try:
            can_id, ext = self._parse_id()
            dlc = self.spin_dlc.value()
            data = self._parse_data(dlc)
            period_ms = int(self.edit_period.text() or "0")
        except ValueError as e:
            QMessageBox.warning(self, "检查发送参数", str(e))
            return
        self.add_to_quick_cmd.emit(can_id, ext, dlc, data, period_ms)

    def _add_to_list(self):
        try:
            can_id, ext = self._parse_id()
            dlc = self.spin_dlc.value()
            data = self._parse_data(dlc)
            period_ms = int(self.edit_period.text() or "100")
            if period_ms < 1:
                raise ValueError("周期 >= 1 ms")
        except ValueError as e:
            QMessageBox.warning(self, "检查发送参数", str(e))
            return

        if not self.periodic.ready or self.periodic.busy or self.periodic.unknown:
            return
        key = can_id, ext
        if key in self.periodic.active:
            QMessageBox.warning(self, "周期发送", "请先停止该任务再修改。")
            return
        if key in self._rows():
            if QMessageBox.question(self, "重复", f"覆盖 0x{can_id:X} 的配置？") != QMessageBox.StandardButton.Yes:
                return
            if not self.periodic.ready or self.periodic.busy or self.periodic.unknown:
                return
            self._remove_key(key)
        elif self.periodic_table.rowCount() >= MAX_PERIODIC:
            QMessageBox.warning(self, "槽位已满", f"最多 {MAX_PERIODIC} 个")
            return

        self._add_periodic_row(can_id, ext, dlc, data, period_ms, active=True)

    def _parse_id(self) -> tuple[int, bool]:
        text = self.edit_id.text().strip()
        if self.radio_hex.isChecked():
            if text.lower().startswith("0x"):
                can_id = int(text, 16)
            else:
                can_id = int(text, 16) if all(c in "0123456789ABCDEFabcdef" for c in text) else int(text)
        else:
            can_id = int(text)
        ext = self.radio_ext.isChecked()
        max_id = 0x1FFFFFFF if ext else 0x7FF
        if can_id < 0 or can_id > max_id:
            raise ValueError(f"ID 超范围 (max 0x{max_id:X})")
        return can_id, ext

    def _parse_data(self, dlc: int) -> list[int]:
        text = self.edit_data.text().strip()
        # Accept "01 02 03" or "0x01 0x02" or "01,02,03" or "010203"
        import re
        parts = re.split(r'[\s,]+', text)
        parts = [p for p in parts if p]
        if len(parts) == 1 and len(parts[0]) >= 2 and ' ' not in text and ',' not in text:
            # Treat as concatenated hex: "010203"
            hex_str = parts[0]
            parts = [hex_str[i:i+2] for i in range(0, len(hex_str), 2)]

        data = []
        for i in range(min(dlc, len(parts))):
            p = parts[i].strip()
            if p.lower().startswith("0x"):
                p = p[2:]
            val = int(p, 16)
            if val < 0 or val > 255:
                raise ValueError(f"字节 {i} 超范围")
            data.append(val)
        # Pad to dlc
        while len(data) < dlc:
            data.append(0)
        return data

    def _on_id_format(self):
        text = self.edit_id.text().strip()
        if not text:
            return
        # Parse consistently: if text has 0x prefix, always treat as hex
        # Otherwise parse by the OPPOSITE format (converting FROM what it currently is)
        try:
            if text.lower().startswith("0x"):
                val = int(text, 16)
            else:
                # Currently displayed as decimal — parse as decimal
                val = int(text)

            if self.radio_hex.isChecked():
                self.edit_id.setText(f"0x{val:X}")
            else:
                self.edit_id.setText(str(val))
        except ValueError:
            pass

    def _on_dlc(self, dlc: int):
        # Keep existing data, just change how many bytes are used
        pass

    # ── Periodic list ────────────────────────────────────

    def _add_periodic_row(self, can_id, ext, dlc, data, period_ms, active):
        row = self.periodic_table.rowCount()
        self.periodic_table.insertRow(row)
        meta = {"can_id": can_id, "ext": ext, "dlc": dlc, "data": data, "period_ms": period_ms}

        self._set_per_cell(row, 0, f"0x{can_id:X}", Qt.AlignmentFlag.AlignCenter)
        self._set_per_cell(row, 1, "EXT" if ext else "STD", Qt.AlignmentFlag.AlignCenter)
        self._set_per_cell(row, 2, " ".join(f"{b:02X}" for b in data[:dlc]) if dlc > 0 else "--")
        self._set_per_cell(row, 3, str(period_ms), Qt.AlignmentFlag.AlignCenter)
        self.periodic_table.item(row, 0).setData(Qt.ItemDataRole.UserRole, meta)

        btn = QPushButton("停止" if active else "启动")
        anchor = self.periodic_table.item(row, 0)
        btn.clicked.connect(lambda: self._toggle_row(anchor.row()))
        self.periodic_table.setCellWidget(row, 4, btn)

        self._update_slots()
        if active:
            self.periodic.submit([("start", meta)])

    def _rows(self):
        result = {}
        for row in range(self.periodic_table.rowCount()):
            meta = self.periodic_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            result[meta["can_id"], meta["ext"]] = (row, meta)
        return result

    def _toggle_row(self, row):
        meta = self.periodic_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        action = "stop" if (meta["can_id"], meta["ext"]) in self.periodic.active else "start"
        self.periodic.submit([(action, meta)])

    def _stop_all(self):
        self.periodic.stop_all()

    def _start_all(self):
        self.periodic.submit([("start", meta) for key, (_, meta) in self._rows().items()
                              if key not in self.periodic.active])

    def _remove_selected(self):
        rows = {i.row() for i in self.periodic_table.selectedIndexes()}
        self.periodic.submit([("remove", meta) for row, meta in self._rows().values() if row in rows])

    def _remove_key(self, key):
        self.periodic_table.removeRow(self._rows()[key][0])

    def _update_slots(self):
        p = self.periodic
        enabled = p.ready and not p.busy and not p.unknown
        for w in (self.btn_add_list, self.btn_start_all, self.btn_remove_sel, self.periodic_table):
            w.setEnabled(enabled)
        self.btn_stop_all.setEnabled(p.ready)
        state = ("状态未知" if p.unknown else "等待确认" if p.busy else "") if p.ready else ""
        for key, (row, _) in self._rows().items():
            self.periodic_table.cellWidget(row, 4).setText(state or (
                "停止" if key in p.active else "启动" if p.ready else "—"))
        note = p.error
        if self._is_connected and not self.supported:
            note = "固件未提供周期保护"
        elif self.replaying:
            note = "离线回放期间禁止发送"
        elif self.running and not self.can_transmit:
            note = "只听模式禁止发送"
        elif not p.ready:
            note = "请先启动 CAN"
        self.lbl_slots.setText(f"{note}   {self.periodic_table.rowCount()}/{MAX_PERIODIC}")
        label = state or (f"{len(p.active)} 运行中" if p.active else "异常" if p.error else "")
        self.show_periodic.setText("周期发送" + (f" · {label}" if label else ""))

    # ── History ──────────────────────────────────────────

    def _send_json(self, json_str: str):
        self.send_requested.emit(json_str)

    def _log(self, msg: str):
        pass  # 右侧日志面板已显示所有通信，此处不再重复

    # ── Helpers ──────────────────────────────────────────

    def _set_cell(self, row, col, text, align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter):
        item = QTableWidgetItem(text)
        item.setTextAlignment(align)
        self.table.setItem(row, col, item)

    def _set_per_cell(self, row, col, text, align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter):
        item = QTableWidgetItem(text)
        item.setTextAlignment(align)
        self.periodic_table.setItem(row, col, item)
