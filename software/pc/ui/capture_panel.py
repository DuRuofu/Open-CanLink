"""Recording controls and session lifecycle for the CAN monitor."""
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import sqlite3

from PySide6.QtCore import QObject, QThread, QTimer
from PySide6.QtWidgets import QFileDialog, QMessageBox, QInputDialog

from core.can_protocol import build_get_status
from core.version import APP_VERSION
from core.recording import Capture, export_csv
from .tabs.can_tab import BITRATE_VALUES


class ExportJob(QThread):
    def __init__(self, source, target, parent):
        super().__init__(parent)
        self.source, self.target = source, target
        self.error = ""

    def run(self):
        try:
            export_csv(self.source, self.target)
        except (OSError, sqlite3.Error) as exc:
            self.error = str(exc)


class CapturePanel(QObject):
    def __init__(self, window, manager):
        super().__init__(window)
        self.window = window
        self.manager = manager
        self.tab = window.can_tab
        self.label = self.tab.record_status
        self.button = self.tab.btn_record
        self.button.clicked.connect(self.toggle)
        self.export = window.tools_menu.addAction("录制文件导出 CSV…")
        self.export.triggered.connect(self.export_file)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(500)
        self.capture = self.job = None
        self.last_file = ""
        self.poll = 0
        self.stop_timer = QTimer(self, singleShot=True)
        self.stop_timer.timeout.connect(self.finish)
        self.tab.running_changed.connect(self.bus_changed)

    def bus_changed(self, _):
        if not self.tab.running and self.capture:
            self.finish()
        self.button.setEnabled(self.tab.running and not self.capture)

    def toggle(self):
        if self.capture:
            self.button.setEnabled(False)
            self.manager.send(build_get_status())
            self.stop_timer.start(150)
            return
        name = datetime.now().strftime("CAN-%Y%m%d-%H%M%S.sqlite")
        path, _ = QFileDialog.getSaveFileName(self.window, "新建录制文件", name, "SQLite (*.sqlite)")
        if not path:
            return
        note, ok = QInputDialog.getText(self.window, "录制信息", "节点配置与备注（可留空）")
        if ok and self.tab.running:
            try:
                self.start(path, note)
            except OSError as exc:
                QMessageBox.warning(self.window, "无法录制", f"请选择未使用的文件名并检查磁盘。\n{exc}")

    def start(self, path, note=""):
        if self.capture or not self.tab.running:
            return
        info = self.window.serial_panel.info
        self.capture = Capture(path, dict(
            device=asdict(info), port=self.window.serial_panel.get_port(),
            bitrate=BITRATE_VALUES[self.tab.combo_bitrate.currentText()],
            mode=self.tab.combo_mode.currentText(), filters=self.window.filter_tab.applied,
            note=note, software=f"Open-CanLink {APP_VERSION} / capture 1",
            timebase="USB batch receive epoch ns + monotonic ns, device uptime us"))
        self.last_file = str(path)
        self.manager.set_capture(self.capture)
        self.tab.recording_active = True
        self.button.setText("停止录制")
        self.button.setEnabled(True)
        self.label.setToolTip(str(path))
        self.label.show()
        self.poll = 0
        self.refresh()

    def finish(self):
        self.stop_timer.stop()
        if self.capture:
            self.manager.set_capture(None)
            self.capture.finish()
            self.button.setEnabled(False)
            self.refresh()

    def refresh(self):
        c = self.capture
        if not c:
            return
        ended = not c.writer.is_alive()
        if not c.done.is_set() and not ended and self.poll % 2 == 0:
            self.manager.send(build_get_status())
        self.poll += 1
        state = "已保存" if ended else "写入中" if c.done.is_set() else "录制中"
        if c.error:
            text = f"录制失败 · {c.error}"
        else:
            text = f"{state} · {c.frames:,} 帧"
            if c.samples >= 2:
                text += f" · 缺号 {c.gaps} · FIFO 溢出 {c.overruns} · 设备丢弃 {c.device_drops} · USB 失败 {c.usb_failures}"
            else:
                text += " · 设备统计样本不足"
            if c.command_overflows or c.invalid_dlc:
                text += f" · 命令溢出 {c.command_overflows} · 无效 DLC {c.invalid_dlc}"
            if c.dropped or c.malformed or c.resets or c.duplicates:
                text += f" · 队列丢弃 {c.dropped} · 异常行 {c.malformed} · 回退 {c.resets} · 重复 {c.duplicates}"
            if not ended and c.queue.qsize() > c.queue.maxsize // 2:
                text += " · 写盘积压"
            if ended:
                text += " · " + c.path.name
        self.label.setText(text)
        if ended:
            self.manager.set_capture(None)
            self.capture = None
            self.tab.recording_active = False
            self.button.setText("录制")
            self.button.setEnabled(self.tab.running)
            if c.error:
                self.window._log_manager.error(text)

    def export_file(self):
        source, _ = QFileDialog.getOpenFileName(self.window, "选择录制文件", self.last_file, "SQLite (*.sqlite)")
        if not source:
            return
        if self.capture and Path(source).resolve() == self.capture.path.resolve():
            QMessageBox.information(self.window, "正在录制", "请先停止录制并等待保存完成。")
            return
        target, _ = QFileDialog.getSaveFileName(self.window, "导出到新 CSV 文件", str(Path(source).with_suffix(".csv")), "CSV (*.csv)")
        if target:
            self.export.setEnabled(False)
            self.job = ExportJob(source, target, self)
            self.job.finished.connect(self.exported)
            self.job.start()

    def exported(self):
        if self.job.error:
            QMessageBox.warning(self.window, "导出失败", self.job.error)
        else:
            self.window._log_manager.info(f"已导出 {self.job.target}")
        self.job.deleteLater()
        self.job = None
        self.export.setEnabled(True)

    def shutdown(self):
        if self.capture:
            self.finish()
            if self.capture:
                self.capture.writer.join()
                self.refresh()
        if self.job:
            self.job.wait()
