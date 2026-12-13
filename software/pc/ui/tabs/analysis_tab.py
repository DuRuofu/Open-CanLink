"""Live ID aggregation, independent from the raw-frame display and recorder."""
import csv
import time

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QTableView, QVBoxLayout, QWidget,
)

from core.bus_analysis import BusAnalysis, HIGHLIGHT_SECONDS

COLUMNS = ["CAN ID", "类型", "帧数", "DLC", *map(str, range(8)), "平均", "最小", "最大", "抖动"]
ROLES = Qt.ItemDataRole


def parse_range(text):
    if not text.strip():
        return 0, 0x1fffffff
    parts = text.split("-")
    if len(parts) > 2:
        raise ValueError
    lo, hi = int(parts[0], 16), int(parts[-1], 16)
    if not 0 <= lo <= hi <= 0x1fffffff:
        raise ValueError
    return lo, hi


def describe(key):
    cid, ext, rtr = key
    return f"0x{cid:03X}", ("EXT" if ext else "STD") + (" R" if rtr else "")


class StreamTable(QAbstractTableModel):
    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.keys = []
        self.streams = {}
        self.now = 0
        self.fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.keys)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, col, orientation, role):
        if orientation == Qt.Orientation.Horizontal and role == ROLES.DisplayRole:
            return COLUMNS[col]

    def data(self, idx, role=ROLES.DisplayRole):
        if not idx.isValid():
            return None
        key = self.keys[idx.row()]
        s = self.streams[key]
        col = idx.column()
        if role == ROLES.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignCenter
        if 4 <= col < 12 and col - 4 < len(s.payload):
            i = col - 4
            if role == ROLES.FontRole:
                return self.fixed
            if self.now - s.changed[i] < HIGHLIGHT_SECONDS and s.changed[i] >= 0:
                dark = self.view.palette().base().color().lightness() < 128
                if role == ROLES.BackgroundRole:
                    return QColor("#67481e" if dark else "#ffedbe")
                if role == ROLES.ForegroundRole:
                    return QColor("#ffdf90" if dark else "#844600")
        if role == ROLES.DisplayRole:
            if col < 2:
                return describe(key)[col]
            if col == 2:
                return f"{s.count:,}"
            if col == 3:
                return str(s.dlc)
            if col < 12:
                return f"{s.payload[col-4]:02X}" if col - 4 < len(s.payload) else ""
            if s.samples:
                value = (s.mean, s.minimum, s.maximum, s.jitter)[col-12]
                return f"{value / 1000:.3f}"
            return "—"
        if role == ROLES.ToolTipRole:
            intervals = " / ".join(s.metrics()) if s.samples else "—"
            return (f"{describe(key)[0]} · 有效间隔 {s.samples:,} 个" + (" · 远程帧" if key[2] else "")
                    + f"\n平均 / 最小 / 最大 / 抖动 (ms)  {intervals}")

    def update_rows(self, streams, keys, now):
        self.now = now
        if streams is not self.streams or keys != self.keys:
            self.beginResetModel()
            self.keys = keys
            self.streams = streams
            self.endResetModel()
        elif keys:
            self.dataChanged.emit(self.index(0, 0), self.index(len(keys)-1, len(COLUMNS)-1))


class AnalysisTab(QWidget):
    def __init__(self):
        super().__init__()
        self.live = False
        self.stats = BusAnalysis(500000)
        self.stopped_at = time.monotonic()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(14)
        bar = QHBoxLayout()
        self.summary = QLabel()
        self.summary.setObjectName("metric")
        bar.addWidget(self.summary, 1)
        self.load = QLabel()
        self.gauge = QProgressBar()
        self.gauge.setRange(0, 1000)
        self.gauge.setTextVisible(False)
        self.gauge.setStyleSheet("QProgressBar { min-height: 8px; max-height: 8px; }")
        self.gauge.setFixedSize(105, 8)
        bar.addWidget(self.load)
        bar.addWidget(self.gauge)
        layout.addLayout(bar)

        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("十六进制 ID 或范围，如 180–1FF")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        controls.addWidget(self.search, 1)
        self.kind = QComboBox()
        self.kind.addItems(["全部类型", "标准帧", "扩展帧", "远程帧"])
        self.kind.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.kind)
        self.order = QComboBox()
        self.order.addItems(["按 ID 排序", "帧数最多", "抖动最大"])
        self.order.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.order)
        self.reset = QPushButton("清空统计")
        self.reset.clicked.connect(self.clear)
        controls.addWidget(self.reset)
        self.export = QPushButton("导出统计")
        self.export.clicked.connect(self.save)
        controls.addWidget(self.export)
        layout.addLayout(controls)

        self.view = QTableView()
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setDefaultSectionSize(32)
        self.view.setShowGrid(False)
        self.view.setAlternatingRowColors(True)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.model = StreamTable(self.view)
        self.view.setModel(self.model)
        header = self.view.horizontalHeader()
        header.setMinimumSectionSize(26)
        for i, width in enumerate([104, 63, 76, 38, *([30]*8), 78, 74, 74, 74]):
            self.view.setColumnWidth(i, width)
            if i >= 12:
                header.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        self.empty = QLabel(self.view.viewport())
        self.empty.setObjectName("empty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        QVBoxLayout(self.view.viewport()).addWidget(self.empty)
        layout.addWidget(self.view)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("muted")
        layout.addWidget(self.note)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(200)

    def set_live(self, enabled, bitrate):
        if enabled:
            self.stats = BusAnalysis(bitrate)
        elif self.live:
            self.stopped_at = time.monotonic()
        self.live = enabled
        self.refresh()

    def receive(self, frame):
        if self.live:
            self.stats.feed(frame, time.monotonic())

    def clear(self):
        self.stats = BusAnalysis(self.stats.bitrate)
        self.refresh()

    def visible_keys(self):
        lo, hi = parse_range(self.search.text().replace("–", "-"))
        kind = self.kind.currentIndex()
        streams = self.stats.streams
        keys = [k for k in streams if lo <= k[0] <= hi and (True, not k[1], k[1], k[2])[kind]]
        order = self.order.currentIndex()
        if order == 1:
            return sorted(keys, key=lambda k: (-streams[k].count, k))
        if order == 2:
            return sorted(keys, key=lambda k: (-streams[k].jitter, k))
        return sorted(keys)

    def refresh(self):
        if not self.isVisible():
            return
        now = time.monotonic()
        stats = self.stats
        fps, load = stats.window(now if self.live else self.stopped_at)
        try:
            keys = self.visible_keys()
            hint = "没有匹配的帧" if stats.total else "等待接收 CAN 帧" if self.live else "请先在 CAN 收发页启动 CAN"
        except ValueError:
            keys = []
            hint = "请输入有效的十六进制 ID 或范围，例如 180-1FF"
        self.model.update_rows(stats.streams, keys, now)
        self.empty.setText(hint)
        self.empty.setVisible(not keys)
        self.export.setEnabled(bool(keys))
        state = "接收中" if self.live else "已停止"
        self.summary.setText(f"{state}   ·   {len(keys)}/{len(stats.streams)} 组   ·   {stats.total:,} 帧   ·   {fps:,} 帧/s")
        self.load.setText(f"{stats.bitrate // 1000} kbit/s    接收负载估算 {load:.1f}%")
        self.gauge.setValue(min(1000, round(load * 10)))
        warnings = []
        if stats.breaks:
            warnings.append(f"序号或时间中断 {stats.breaks} 次")
        if stats.rejected or stats.untracked:
            warnings.append(f"无效 {stats.rejected} 帧，超出分组上限 {stats.untracked} 帧")
        self.note.setText((" · ".join(warnings) + "\n" if warnings else "") +
                          "黄色标出最近 0.8 秒变化的字节。周期单位为 ms，抖动取间隔标准差。R 表示远程帧。\n"
                          "负载按最近 1 秒接收帧估算，含填充位，不含本机发送、错误帧和被硬件过滤的帧。")

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出筛选后的统计", "CAN-stats.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            self.write_csv(path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "导出失败", str(exc))

    def write_csv(self, path):
        keys = self.visible_keys()
        with open(path, "w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.writer(stream)
            writer.writerow(["ID", "Type", "Frames", "DLC", "Data", "Intervals",
                             "Mean_ms", "Min_ms", "Max_ms", "StdDev_ms"])
            for key in keys:
                s = self.stats.streams[key]
                writer.writerow([*describe(key), s.count, s.dlc, s.payload.hex(" ").upper(), s.samples, *s.metrics()])
