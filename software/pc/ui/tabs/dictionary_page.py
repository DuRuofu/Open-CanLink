"""Offline object browser with explicit, one-at-a-time SDO reads."""
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QHeaderView, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from core.object_dictionary import DEFAULTS, TYPES, Upload, load_eds


class DictionaryPage(QWidget):
    def __init__(self, send):
        super().__init__()
        self.send = send
        self.enabled = False
        self.pending = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._timeout)
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.load = QPushButton("导入 EDS…")
        self.load.clicked.connect(self._import)
        self.reset = QPushButton("标准对象")
        self.reset.clicked.connect(lambda: self.populate(DEFAULTS, "标准对象"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("索引或名称")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.node = QSpinBox()
        self.node.setRange(1, 127)
        self.node.valueChanged.connect(self.clear_results)
        self.read = QPushButton("读取 SDO")
        self.read.setObjectName("primary")
        self.read.setToolTip("向所选节点发送一次 SDO 上传请求，不写入参数")
        self.read.clicked.connect(self.start)
        for widget in (self.load, self.reset, self.search, QLabel("节点"), self.node, self.read):
            controls.addWidget(widget)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["索引:子索引", "对象名称", "数据类型", "访问", "读取值", "原始字节"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for i, width in enumerate((108, 160, 138, 68, 126, 122)):
            self.table.setColumnWidth(i, width)
        self.table.itemSelectionChanged.connect(self._controls)
        layout.addWidget(self.table)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.populate(DEFAULTS, "标准对象")

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入对象字典", "", "EDS (*.eds *.EDS)")
        if path:
            try:
                self.populate(load_eds(path), Path(path).name)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "导入失败", str(exc)[:300])

    def populate(self, entries, source):
        self.table.setRowCount(0)
        self.results = set()
        self.entries = entries
        self.source = source
        self.table.setRowCount(len(entries))
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        for row, e in enumerate(entries):
            label = TYPES.get(e.dtype, (None, f"0x{e.dtype:04X}"))[1]
            for col, text in enumerate((e.address, e.name, label, e.access or "—", "—", "—")):
                item = QTableWidgetItem(text)
                item.setToolTip(text if e.readable else "访问权限或数据类型不支持快速读取")
                self.table.setItem(row, col, item)
        self._filter()

    def _filter(self):
        query = self.search.text().strip().casefold().removeprefix("0x")
        first = None
        for row, entry in enumerate(self.entries):
            visible = query in entry.address.casefold() or query in entry.name.casefold()
            self.table.setRowHidden(row, not visible)
            if visible and first is None:
                first = row
        if first is None:
            self.table.clearSelection()
        else:
            self.table.selectRow(first)
        self._controls()

    def _controls(self):
        busy = self.pending is not None
        for widget in (self.load, self.reset, self.node, self.search, self.table):
            widget.setEnabled(not busy)
        rows = self.table.selectionModel().selectedRows()
        readable = bool(rows and self.entries[rows[0].row()].readable)
        self.read.setEnabled(self.enabled and readable and not busy)
        if not busy:
            hint = "正常模式启动 CAN 后可读取" if not self.enabled else (
                "点击读取将发送一次请求" if readable else "请选择支持快速读取的对象")
            self.status.setText(f"{self.source}  ·  {len(self.entries)} 项  ·  {hint}")

    def clear_results(self):
        self.timer.stop()
        self.pending = None
        for row in self.results:
            for col in (4, 5):
                self.table.item(row, col).setText("—")
                self.table.item(row, col).setToolTip("")
        self.results = set()
        self._controls()

    def set_transmit(self, enabled):
        self.enabled = enabled
        self.clear_results()

    def start(self):
        if not self.enabled or self.pending:
            return
        rows = self.table.selectionModel().selectedRows()
        if not rows or not self.entries[rows[0].row()].readable:
            return
        row = rows[0].row()
        self.pending = Upload(self.node.value(), self.entries[row])
        self.row = row
        self.results.add(row)
        self.table.item(row, 4).setText("…")
        self.table.item(row, 4).setToolTip("")
        self.table.item(row, 5).setText("—")
        self._controls()
        self.status.setText(f"等待响应  ·  {self.pending.entry.address}")
        self.deadline = monotonic() + 1
        self.timer.start(1000)
        if not self.send(self.pending.request()):
            self._finish("串口发送失败")

    def _timeout(self):
        if self.pending:
            self._finish("响应超时，请检查节点、速率及接收过滤器")

    def receive(self, frame):
        if not self.pending:
            return
        if monotonic() >= self.deadline:
            return self._timeout()
        try:
            result = self.pending.decode(frame)
        except ValueError as exc:
            self._finish(str(exc))
            return
        if result is not None:
            self._finish("读取成功", *result)

    def _finish(self, message, value="—", raw="—"):
        self.timer.stop()
        obj = self.pending
        self.pending = None
        self.table.item(self.row, 4).setText(value)
        self.table.item(self.row, 4).setToolTip(value)
        self.table.item(self.row, 5).setText(raw)
        self._controls()
        self.status.setText(f"节点 {obj.node}  ·  {obj.entry.address}  ·  {message}")
