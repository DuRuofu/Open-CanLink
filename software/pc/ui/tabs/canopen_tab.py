"""CANopen observer. Separate explicit object reads from passive monitoring."""
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QTabWidget,
)

from .dictionary_page import DictionaryPage
from core.canopen_monitor import IDENTITY, Monitor, load_mapping


class CanOpenTab(QWidget):
    def __init__(self, send):
        super().__init__()
        self.live = False
        self.model = Monitor()
        self.origin = time.monotonic()
        pages = QTabWidget()
        QVBoxLayout(self).addWidget(pages)
        monitor = QWidget()
        pages.addTab(monitor, "总线监视")
        self.dictionary = DictionaryPage(send)
        pages.addTab(self.dictionary, "对象字典")
        layout = QVBoxLayout(monitor)
        top = QHBoxLayout()
        layout.addLayout(top)
        self.summary = QLabel()
        top.addWidget(self.summary, 1)
        top.addWidget(QLabel("心跳超时"))
        self.timeout = QSpinBox()
        self.timeout.setRange(50, 120000)
        self.timeout.setValue(self.model.heartbeat_ms)
        self.timeout.setSuffix(" ms")
        self.timeout.valueChanged.connect(self._timeout)
        top.addWidget(self.timeout)
        for label, callback in (("导入映射", self._import_file), ("默认映射", self._default),
                                ("清空", self.clear)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            top.addWidget(button)
        self.hint = QLabel()
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.nodes = self._table(layout, "节点", ["节点", "最近状态", "心跳间隔", "距上次心跳", "EMCY", "身份对象 0x1018"], 2)
        self.pdos = self._table(layout, "过程数据", ["节点", "COB-ID", "类型", "帧数", "原始数据", "映射值"], 3)
        self.events = self._table(layout, "事件", ["会话时间", "节点", "类型", "详情"], 2)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(200)
        self._default()

    @staticmethod
    def _table(layout, title, labels, stretch):
        box = QGroupBox(title)
        inner = QVBoxLayout(box)
        inner.setContentsMargins(0, 0, 0, 0)
        table = QTableWidget(0, len(labels))
        table.setHorizontalHeaderLabels(labels)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.horizontalHeader().setStretchLastSection(True)
        for col, label in enumerate(labels[:-1]):
            table.setColumnWidth(col, {"节点": 64, "原始数据": 206, "帧数": 72,
                                       "COB-ID": 86, "会话时间": 112}.get(label, 108))
        inner.addWidget(table)
        layout.addWidget(box, stretch)
        return table

    def _timeout(self, value):
        self.model.heartbeat_ms = value

    def _default(self):
        self.set_mapping({}, "默认 COB-ID，仅作识别提示")

    def _import_file(self):
        name, _ = QFileDialog.getOpenFileName(self, "导入 PDO 映射", "", "JSON (*.json)")
        if name:
            try:
                self.set_mapping(load_mapping(name), Path(name).name)
            except (OSError, ValueError, OverflowError, RecursionError) as exc:
                QMessageBox.warning(self, "无法导入映射", str(exc))

    def set_mapping(self, mapping, name):
        self.model.mapping = mapping
        self.hint.setText(f"{name}。本页只分析收到的标准数据帧。无应答监听请在 CAN 收发页选择只听。")
        self.clear()

    def clear(self):
        self.model = Monitor(self.model.mapping, self.timeout.value())
        self.origin = time.monotonic()
        self.refresh()

    def set_live(self, enabled):
        self.live = enabled
        if enabled:
            self.clear()
        else:
            self.refresh()

    def receive(self, frame):
        if self.live:
            self.dictionary.receive(frame)
            self.model.feed(frame, time.monotonic() - self.origin)

    @staticmethod
    def _rows(table, rows):
        table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for col, text in enumerate(values):
                item = table.item(row, col)
                if item is None:
                    item = QTableWidgetItem()
                    table.setItem(row, col, item)
                if item.text() != text:
                    item.setText(text)
                    item.setToolTip(text)

    def refresh(self):
        now = time.monotonic() - self.origin
        m = self.model
        if self.live:
            m.expire(now)
        if not self.isVisible():
            return
        mode = "分析中" if self.live else "已停止"
        self.summary.setText(f"{mode}  ·  {len(m.nodes)} 个候选节点  ·  {len(m.pdos)} 个 PDO")
        nodes = []
        for nid, n in sorted(m.nodes.items()):
            identity = " · ".join(f"{IDENTITY[k]} {v}" for k, v in sorted(n.identity.items()))
            age = f"{(now - n.heartbeat)*1000:.0f} ms" if self.live and n.heartbeat is not None else "—"
            nodes.append((str(nid), "心跳超时" if n.expired else n.state,
                          f"{n.interval} ms" if n.interval is not None else "—", age, n.emergency or "—", identity or "—"))
        self._rows(self.nodes, nodes)
        self._rows(self.pdos, [(str(p.node), f"0x{cid:03X}", p.name, str(p.count), p.data,
                                p.decoded or "未映射") for cid, p in sorted(m.pdos.items())])
        self._rows(self.events, [(f"{e.time:.3f} s", str(e.node), e.kind, e.detail)
                                 for e in reversed(m.events)])

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
