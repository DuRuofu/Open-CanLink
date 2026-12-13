"""Serial Panel - 串口配置面板"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QGridLayout,
    QGroupBox, QLabel, QComboBox, QPushButton, QSizePolicy, QProgressBar
)
from PySide6.QtCore import Qt, QSettings



class SerialPanel(QWidget):
    """串口配置面板 - 串口选择、波特率、连接按钮"""

    def __init__(self):
        super().__init__()
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        group = QGroupBox("设备连接")
        grid = QGridLayout(group)
        grid.setContentsMargins(2, 4, 2, 2)
        grid.setSpacing(8)
        self.combo_ports = QComboBox()
        self.combo_ports.setMinimumContentsLength(12)
        self.combo_ports.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_ports.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        grid.addWidget(self.combo_ports, 0, 0, 1, 2)
        self.btn_refresh = QPushButton("刷新")
        grid.addWidget(self.btn_refresh, 0, 2)
        grid.addWidget(QLabel("波特率"), 1, 0)
        self.combo_baudrate = QComboBox()
        self.combo_baudrate.addItems(["9600", "19200", "38400", "57600", "115200",
                                      "230400", "460800", "921600"])
        self.combo_baudrate.setCurrentText("115200")
        grid.addWidget(self.combo_baudrate, 1, 1)
        self.btn_connect = QPushButton("连接")
        self.btn_connect.setObjectName("primary")
        grid.addWidget(self.btn_connect, 1, 2)
        grid.setColumnStretch(1, 1)
        layout.addWidget(group)

        card = QGroupBox("设备信息")
        fields = QGridLayout(card)
        fields.setContentsMargins(2, 4, 2, 2)
        fields.setVerticalSpacing(8)
        self.values = []
        for row, text in enumerate(("硬件型号", "PCB 版本", "设备固件", "时钟来源")):
            label = QLabel(text)
            label.setObjectName("muted")
            fields.addWidget(label, row, 0)
            value = QLabel("—")
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            fields.addWidget(value, row, 1)
            self.values.append(value)
        self.values[2].setObjectName("metric")
        self.iap_progress = QProgressBar()
        self.iap_progress.hide()
        fields.addWidget(self.iap_progress, 4, 0, 1, 2)
        layout.addWidget(card)

    def show_info(self, info=None):
        self.info = info
        if not info:
            for label in self.values[:4]:
                label.setText("—")
            return
        boot = info.firmware == "ocl-v203-iap"
        values = ["CH32V203 · IAP" if boot else info.hw,
                  f"V{info.hw_version}" if info.hw_version else "",
                  ("IAP v" if boot else "v") + info.version if info.version else "",
                  {"HSI": "HSI · 内部", "HSE": "HSE · 外部"}.get(info.clock, info.clock)]
        for label, value in zip(self.values, values):
            label.setText(value or "未上报")

    def get_port(self):
        return self.combo_ports.currentText()

    def get_baudrate(self):
        return self.combo_baudrate.currentText()

    def set_port_list(self, ports):
        """设置串口列表"""
        current = self.get_port()
        self.combo_ports.clear()
        self.combo_ports.addItems(ports)
        self.combo_ports.setCurrentText(current)

    def set_connected_state(self, connected):
        """设置连接后的界面状态"""
        self.combo_ports.setEnabled(not connected)
        self.combo_baudrate.setEnabled(not connected)
        self.btn_refresh.setEnabled(not connected)
        self.btn_connect.setText("断开" if connected else "连接")

    def save_settings(self):
        """持久化当前配置到 QSettings"""
        s = QSettings("open-can-link", "SerialPort")
        s.setValue("port", self.combo_ports.currentText())
        s.setValue("baudrate", self.combo_baudrate.currentText())

    def restore_settings(self):
        """从 QSettings 恢复上次的配置"""
        s = QSettings("open-can-link", "SerialPort")
        last_port = s.value("port", "")
        last_baud = s.value("baudrate", "115200")
        if last_port:
            idx = self.combo_ports.findText(last_port)
            if idx >= 0:
                self.combo_ports.setCurrentIndex(idx)
        idx = self.combo_baudrate.findText(last_baud)
        if idx >= 0:
            self.combo_baudrate.setCurrentIndex(idx)