"""Passive live and offline waveform viewer."""
from contextlib import closing
from bisect import bisect_left
from collections import deque
from itertools import islice
from pathlib import Path
import queue
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
    QAbstractItemView, QHeaderView, QVBoxLayout, QWidget,
)
from core.waveform import Channel, MAX_SIGNALS, Scope, playback, read_channels, write_channels

COLORS = ("#07877c", "#416ede", "#c36a14", "#ab4394")
NIGHT = ("#50dac4", "#8eafff", "#ffb967", "#f792dd")


def number(value):
    return f"{value:.7g}" if isinstance(value, float) else str(value)


class ChannelDialog(QDialog):
    def __init__(self, parent, channel):
        super().__init__(parent)
        self.setWindowTitle("配置信号")
        self.setMinimumWidth(395)
        form = QFormLayout(self)
        self.name = QLineEdit(channel.name)
        self.name.setMaxLength(32)
        self.cid = QLineEdit(f"{channel.cid:X}")
        self.kind = QComboBox()
        self.kind.addItems(["标准帧", "扩展帧"])
        self.kind.setCurrentIndex(int(channel.ext))
        self.start, self.width = QSpinBox(), QSpinBox()
        self.start.setRange(0, 63)
        self.start.setValue(channel.start)
        self.width.setRange(1, 64)
        self.width.setValue(channel.width)
        self.order = QComboBox()
        self.order.addItems(["小端 · 第 0 字节最低位起", "大端 · 第 0 字节最高位起"])
        self.order.setCurrentIndex(int(channel.order == "big"))
        self.sign = QComboBox()
        self.sign.addItems(["无符号", "有符号 · 二补码"])
        self.sign.setCurrentIndex(int(channel.signed))
        self.scale, self.offset = QLineEdit(str(channel.scale)), QLineEdit(str(channel.offset))
        self.unit = QLineEdit(channel.unit)
        self.unit.setMaxLength(12)
        for label, field in (("名称", self.name), ("CAN ID（十六进制）", self.cid), ("帧类型", self.kind),
                             ("字节序", self.order), ("起始位", self.start), ("位宽", self.width),
                             ("整数类型", self.sign), ("比例", self.scale), ("偏移", self.offset), ("单位", self.unit)):
            form.addRow(label, field)
        form.addRow(QLabel("物理值 = 原始整数 × 比例 + 偏移"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def accept(self):
        try:
            self.channel = Channel(self.name.text().strip(), int(self.cid.text(), 16), self.start.value(),
                                   self.width.value(), bool(self.kind.currentIndex()),
                                   "big" if self.order.currentIndex() else "little", bool(self.sign.currentIndex()),
                                   float(self.scale.text()), float(self.offset.text()), self.unit.text().strip())
        except ValueError as exc:
            QMessageBox.warning(self, "请检查信号参数", str(exc))
            return
        super().accept()


def envelope(points, left, duration, pixels):
    """Keep time order, segment boundaries and extrema inside each pixel column."""
    if len(points) <= pixels * 3:
        return points
    result = []
    start = low = high = 0
    last_column = None
    for i, (stamp, value, segment) in enumerate(points):
        column = (stamp - left) * pixels // duration
        if column != last_column or segment != points[start][2]:
            if i:
                for j in sorted({start, low, high, i - 1}):
                    result.append(points[j])
            start = low = high = i
            last_column = column
        elif value < points[low][1]:
            low = i
        elif value > points[high][1]:
            high = i
    result.extend(points[start:])
    return result


class Plot(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(220)
        self.setMouseTracking(True)
        self.cursor_x = None
        self.channels = []
        self.snapshot = 0, 1, []
        self._cache = None
        self.message = "添加信号，或在总线分析页双击数据字节"

    def mouseMoveEvent(self, event):
        self.cursor_x = event.position().x()
        self.update()

    def leaveEvent(self, event):
        self.cursor_x = None
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            self._draw(p)
        finally:
            p.end()

    def _draw(self, p):
        dark = self.palette().base().color().lightness() < 128
        grid = QColor("#414141" if dark else "#e2e2e2")
        text = QColor("#bdbdbd" if dark else "#606060")
        colors = NIGHT if dark else COLORS
        left, right, rows = self.snapshot
        rect = self.rect().adjusted(82, 12, -24, -32)
        if not any(rows) or rect.width() < 100:
            p.setPen(text)
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.message)
            return
        duration = right - left
        # Reuse reduced data while inspecting a frozen trace or moving the cursor.
        if self._cache is None or self._cache[0] is not self.snapshot or self._cache[1] != rect.width():
            curves = [envelope(points, left, duration, rect.width()) for points in rows]
            self._cache = self.snapshot, rect.width(), curves
        curves = self._cache[2]
        groups = {}
        for i, c in enumerate(self.channels):
            groups.setdefault(c.unit, []).append(i)
        ystep = rect.height() / len(groups)
        align = Qt.AlignmentFlag.AlignCenter
        for k in range(6):
            x = rect.left() + rect.width() * k / 5
            p.setPen(grid)
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            p.setPen(text)
            label = f"{(left + duration*k/5)/1e6:.2f}s"
            p.drawText(QRectF(min(x-43, self.width()-88), rect.bottom()+5, 88, 24), align, label)
        for lane, (unit, indices) in enumerate(groups.items()):
            top = rect.top() + lane * ystep
            height = ystep - 22 if len(groups) > 1 else ystep - 4
            bounds = [(min(v for _, v, _ in curves[i]), max(v for _, v, _ in curves[i]))
                      for i in indices if rows[i]]
            p.setPen(text)
            p.drawText(QRectF(0, top + height/2-9, 76, 18), align, unit or "数值")
            if not bounds:
                continue
            low, high = min(b[0] for b in bounds), max(b[1] for b in bounds)
            pad = (high - low) * .08 or max(1, abs(high) * .05)
            span = high - low + 2 * pad
            for n in range(5):
                y = top + height * n / 4
                p.setPen(grid)
                p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
                if n in (0, 4):
                    p.setPen(text)
                    p.drawText(QRectF(0, y-9, 76, 18), align, f"{high+pad-span*n/4:.5g}")
            for i in indices:
                points = curves[i]
                dense = len(points) > rect.width()
                p.setRenderHint(QPainter.RenderHint.Antialiasing, not dense)
                p.setPen(QPen(QColor(colors[i]), 1 if dense else 1.8))
                poly = QPolygonF()
                prev = None
                for stamp, v, segment in points:
                    if prev != segment and poly.size():
                        self._line(p, poly)
                        poly = QPolygonF()
                    poly.append(QPointF(rect.left() + (stamp-left)*rect.width()/duration,
                                        top + (high-v+pad)*height/span))
                    prev = segment
                self._line(p, poly)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        if self.cursor_x is not None and rect.left() <= self.cursor_x <= rect.right():
            x = self.cursor_x
            target = left + (x - rect.left()) * duration / rect.width()
            p.setPen(QPen(text, 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            lines = [f"{target / 1e6:.4f} s  ·  最近样点"]
            for channel, points in zip(self.channels, rows):
                if points:
                    i = bisect_left(points, target, key=lambda point: point[0])
                    stamp, value, _ = min(points[max(0, i-1):i+1], key=lambda point: abs(point[0]-target))
                    lines.append(f"{channel.name}   {number(value)} {channel.unit}   @ {stamp/1e6:.4f}s")
            width = min(self.width()-12, max(p.fontMetrics().horizontalAdvance(s) for s in lines) + 24)
            pos = min(self.width()-width-4, x+10) if x < self.width()/2 else max(4, x-width-10)
            p.fillRect(QRectF(pos, 15, width, 22*len(lines)+12), self.palette().base())
            p.setPen(self.palette().text().color())
            for i, line in enumerate(lines):
                p.drawText(QPointF(pos+10, 35+i*22), line)

    @staticmethod
    def _line(p, poly):
        if poly.size() == 1:
            p.drawEllipse(poly.at(0), 2, 2)
        elif poly.size():
            p.drawPolyline(poly)


class Reader(QThread):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.queue = queue.Queue(maxsize=8)
        self.error = ""

    def run(self):
        try:
            with closing(playback(self.path, self.isInterruptionRequested)) as rows:
                while not self.isInterruptionRequested():
                    batch = list(islice(rows, 256))
                    if not batch:
                        return
                    while not self.isInterruptionRequested():
                        try:
                            self.queue.put(batch, timeout=.05)
                            break
                        except queue.Full:
                            pass
        except Exception as exc:
            self.error = str(exc)


class WaveformTab(QWidget):
    replay_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self.channels = []
        self.live = False
        self.scope = Scope()
        self.reader = None
        self.batch = deque()
        self.position = 0
        self.finished = False
        self.dirty = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(10)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.status = QLabel()
        self.status.setObjectName("metric")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        bar.addWidget(self.status, 1)
        self.window = QComboBox()
        for sec in (1, 5, 10, 30):
            self.window.addItem(f"{sec} 秒", sec)
        self.window.setCurrentIndex(1)
        self.window.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.window)
        self.speed = QComboBox()
        for speed in (.25, .5, 1, 2, 4):
            self.speed.addItem(f"{speed}×", speed)
        self.speed.setCurrentIndex(2)
        self.speed.hide()
        bar.addWidget(self.speed)
        self.pause = QPushButton("冻结")
        self.pause.setCheckable(True)
        self.pause.toggled.connect(self._paused)
        bar.addWidget(self.pause)
        self.open_button = QPushButton("打开录制")
        self.open_button.clicked.connect(self.open_recording)
        bar.addWidget(self.open_button)
        self.exit_button = QPushButton("回到实时")
        self.exit_button.clicked.connect(self.exit_replay)
        self.exit_button.hide()
        bar.addWidget(self.exit_button)
        self.plot = Plot()
        layout.addWidget(self.plot, 1)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.add = QPushButton("添加信号")
        self.add.setObjectName("primary")
        self.add.clicked.connect(lambda: self.edit())
        controls.addWidget(self.add)
        self.remove = QPushButton("移除")
        self.remove.clicked.connect(self.remove_selected)
        controls.addWidget(self.remove)
        controls.addStretch()
        demo = QPushButton("示例配置")
        demo.clicked.connect(self.example)
        controls.addWidget(demo)
        self.load = QPushButton("导入配置")
        self.load.clicked.connect(self.load_file)
        controls.addWidget(self.load)
        self.save = QPushButton("保存配置")
        self.save.clicked.connect(self.save_file)
        controls.addWidget(self.save)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["信号", "来源", "位段", "最新值", "窗口最小", "窗口最大"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setFixedHeight(172)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.cellDoubleClicked.connect(lambda row, col: self.edit(row))
        self.table.itemSelectionChanged.connect(self.controls)
        layout.addWidget(self.table)
        self.note = QLabel()
        self.note.setObjectName("muted")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(80)
        self.controls()
        self.refresh()

    def controls(self):
        self.add.setEnabled(len(self.channels) < MAX_SIGNALS)
        self.remove.setEnabled(bool(self.table.selectedIndexes()))
        self.save.setEnabled(bool(self.channels))
        self.pause.setEnabled(bool(self.channels) and not self.finished)

    def configure(self, channels):
        if len(channels) > MAX_SIGNALS or len(set(c.name for c in channels)) != len(channels):
            raise ValueError("最多 4 路信号，名称不能重复")
        self.channels = list(channels)
        self.table.setRowCount(len(channels))
        self.controls()
        if self.reader:
            self.replay(self.reader.path)
        else:
            self.reset_scope()

    def reset_scope(self):
        self.scope = Scope(self.channels)
        self.controls()
        self.plot.channels = self.channels
        self.pause.setChecked(False)
        self.window.setEnabled(True)
        self.refresh()

    def edit(self, row=None, source=None):
        if row is None and not self.add.isEnabled():
            QMessageBox.information(self, "信号已满", "最多同时显示 4 路信号。")
            return
        if row is None:
            cid, ext, byte = source or (0x181, False, 0)
            name = next(f"信号 {n}" for n in range(1, 6) if all(c.name != f"信号 {n}" for c in self.channels))
            channel = Channel(name, cid, byte*8, 8 if source else 16, ext)
        else:
            channel = self.channels[row]
        dialog = ChannelDialog(self, channel)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            channels = self.channels.copy()
            if row is None:
                channels.append(dialog.channel)
            else:
                channels[row] = dialog.channel
            try:
                self.configure(channels)
                break
            except ValueError as exc:
                QMessageBox.warning(self, "配置无效", str(exc))

    def remove_selected(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.channels):
            self.configure(self.channels[:row] + self.channels[row+1:])

    def example(self):
        if self.channels and QMessageBox.question(
                self, "替换配置", "载入示例将替换当前信号并重新绘图，继续吗？") != QMessageBox.StandardButton.Yes:
            return
        self.configure(read_channels(Path(__file__).resolve().parents[2] / "examples/waveform-demo.json"))

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入波形配置", "", "JSON (*.json)")
        if path:
            try:
                self.configure(read_channels(path))
            except (OSError, ValueError, RecursionError) as exc:
                QMessageBox.warning(self, "配置无效", str(exc))

    def save_file(self):
        path, _ = QFileDialog.getSaveFileName(self, "保存波形配置", "signals.json", "JSON (*.json)")
        if path:
            try:
                write_channels(path, self.channels)
            except OSError as exc:
                QMessageBox.warning(self, "保存失败", str(exc))

    def set_live(self, active):
        self.live = active
        if not self.reader:
            if active:
                self.reset_scope()
            else:
                self.refresh()

    def receive(self, frame):
        if self.live and not self.reader and self.channels:
            self.scope.feed(frame)
            self.dirty = True

    def open_recording(self):
        if self.finished:
            self.replay(self.reader.path)
            return
        path, _ = QFileDialog.getOpenFileName(self, "离线回放录制文件", "", "SQLite (*.sqlite)")
        if path:
            self.replay(path)

    def shutdown(self):
        if self.reader:
            self.reader.requestInterruption()
            self.reader.wait()
            self.reader.deleteLater()
            self.reader = None
        self.batch.clear()

    def replay(self, path):
        self.shutdown()
        self.reader = Reader(path)
        self.replay_changed.emit(True)
        self.position = 0
        self.finished = False
        self.exit_button.show()
        self.speed.show()
        self.open_button.setText("打开录制")
        self.status.setToolTip(str(path))
        self.reset_scope()
        self.pause.setText("暂停")
        self.last_tick = time.monotonic()
        self.reader.start()

    def exit_replay(self):
        self.shutdown()
        self.replay_changed.emit(False)
        self.finished = False
        self.speed.hide()
        self.exit_button.hide()
        self.open_button.setText("打开录制")
        self.status.setToolTip("")
        self.pause.setText("冻结")
        self.reset_scope()

    def _paused(self, checked):
        self.window.setEnabled(not checked or bool(self.reader))
        self.pause.setText(("继续" if checked else "暂停") if self.reader else ("解冻" if checked else "冻结"))
        if not checked:
            self.refresh()

    def tick(self):
        if self.reader:
            now = time.monotonic()
            delta, self.last_tick = now - self.last_tick, now
            if not self.channels and self.reader.error and not self.finished:
                self.finished = True
                self.refresh()
            if self.finished or self.pause.isChecked() or not self.channels:
                return
            self.position += delta * self.speed.currentData()
            for _ in range(1024):
                if not self.batch:
                    try:
                        self.batch.extend(self.reader.queue.get_nowait())
                    except queue.Empty:
                        if not self.reader.isRunning() and self.reader.queue.empty():
                            self.finished = True
                            self.dirty = True
                            self.open_button.setText("重新回放")
                            self.pause.setEnabled(False)
                        break
                if self.batch[0][0] > self.position:
                    break
                self.scope.feed(self.batch.popleft()[1])
                self.dirty = True
        if self.isVisible() and not self.pause.isChecked() and self.dirty:
            self.refresh()

    def refresh(self):
        self.dirty = False
        if self.reader:
            mode = "回放结束" if self.finished else "离线回放"
        else:
            mode = "实时" if self.live else "已停止"
        self.status.setText(f"{mode}   ·   {self.scope.elapsed/1e6:.3f} s")
        self.plot.snapshot = self.scope.visible(self.window.currentData())
        self.plot.message = ("等待匹配的 CAN 数据帧" if self.channels else
                             "添加信号，或在总线分析页双击数据字节")
        if self.finished and not any(self.plot.snapshot[2]):
            self.plot.message = "当前窗口没有匹配的样点"
        self.plot.update()
        colors = NIGHT if self.palette().base().color().lightness() < 128 else COLORS
        for i, c in enumerate(self.channels):
            values = [v for _, v, _ in self.plot.snapshot[2][i]]
            metrics = [f"{number(v)} {c.unit}" for v in (values[-1], min(values), max(values))] if values else ["—"] * 3
            labels = [f"●  {c.name}", f"0x{c.cid:03X} {'EXT' if c.ext else 'STD'}",
                      f"{c.start} + {c.width} 位 · {'小端' if c.order == 'little' else '大端'}", *metrics]
            for col, label in enumerate(labels):
                item = self.table.item(i, col)
                if item is None:
                    item = QTableWidgetItem()
                    self.table.setItem(i, col, item)
                if item.text() != label:
                    item.setText(label)
                    item.setToolTip(label)
                if col == 0:
                    item.setForeground(QColor(colors[i]))
        short = sum(s.short for s in self.scope.series)
        info = f"序号或时间中断 {self.scope.breaks} 次 · 信号长度不足 {short} 次" if short or self.scope.breaks else ""
        if self.reader:
            info = ("回放失败 · " + self.reader.error) if self.reader.error else f"{Path(self.reader.path).name} · 仅本地显示，不发送 CAN 帧。 {info}"
        self.note.setText(info or "双击信号编辑。相同单位共用纵轴，悬停查看样点。更改配置将重新开始绘图。")

    def showEvent(self, event):
        super().showEvent(event)
        if not self.pause.isChecked():
            self.refresh()
