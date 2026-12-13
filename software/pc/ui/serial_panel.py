"""Serial Panel - 串口配置面板"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QGridLayout,
    QGroupBox, QLabel, QComboBox, QPushButton, QSizePolicy, QProgressBar
)
from PySide6.QtCore import Qt, QSettings



class SerialPanel(QWidget):
    """串口配置面板 - 设备选择和连接"""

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
        self.combo_ports.setPlaceholderText("请选择设备")
        self.combo_ports.currentIndexChanged.connect(self._port_changed)
        grid.addWidget(self.combo_ports, 0, 0, 1, 2)
        self.btn_refresh = QPushButton("刷新")
        grid.addWidget(self.btn_refresh, 1, 0)
        self.btn_connect = QPushButton("连接")
        self.btn_connect.setObjectName("primary")
        self.btn_connect.setEnabled(False)
        grid.addWidget(self.btn_connect, 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 2)
        layout.addWidget(group)

        card = QGroupBox("设备信息")
        fields = QGridLayout(card)
        fields.setContentsMargins(2, 4, 2, 2)
        fields.setVerticalSpacing(8)
        self.values = []
        for row, text in enumerate(("硬件型号", "PCB 版本", "设备固件")):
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
        fields.addWidget(self.iap_progress, len(self.values), 0, 1, 2)
        layout.addWidget(card)

    def show_info(self, info=None):
        self.info = info
        if not info:
            for label in self.values:
                label.setText("—")
            return
        boot = info.firmware == "ocl-v203-iap"
        values = ["CH32V203 · IAP" if boot else info.hw,
                  f"V{info.hw_version}" if info.hw_version else "",
                  ("IAP v" if boot else "v") + info.version if info.version else ""]
        for label, value in zip(self.values, values):
            label.setText(value or "未上报")

    def get_port(self):
        return self.combo_ports.currentData() or ""

    def select_port(self, device):
        self.combo_ports.setCurrentIndex(self.combo_ports.findData(device))

    def _port_changed(self):
        self.show_info()
        self.combo_ports.setToolTip(self.get_port())
        self.btn_connect.setEnabled(bool(self.get_port()))

    def set_port_list(self, ports):
        current = self.get_port()
        combo = self.combo_ports
        combo.clear()
        for port in ports:
            device = port.device
            label = device
            if (port.vid, port.pid) == (0x1A86, 0xFE0C):
                suffix = device.removeprefix("/dev/cu.usbmodem")
                label = f"Open-CanLink · {suffix or device}"
            combo.addItem(label, device)
            combo.setItemData(combo.count() - 1, device, Qt.ItemDataRole.ToolTipRole)
        combo.setPlaceholderText("请选择设备" if ports else "未发现串口")
        if current:
            # Never silently switch to a different board on refresh.
            self.select_port(current)
        elif ports:
            combo.setCurrentIndex(0)

    def set_connected_state(self, connected):
        self.combo_ports.setEnabled(not connected)
        self.btn_refresh.setEnabled(not connected)
        self.btn_connect.setText("断开" if connected else "连接")
        self.btn_connect.setEnabled(connected or bool(self.get_port()))

    def save_settings(self):
        if self.get_port():
            QSettings("open-can-link", "SerialPort").setValue("port", self.get_port())

    def restore_settings(self):
        device = QSettings("open-can-link", "SerialPort").value("port", "")
        if device and self.combo_ports.findData(device) >= 0:
            self.select_port(device)
