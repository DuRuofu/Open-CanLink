"""Run blocking USB operations outside the Qt event loop."""
from PySide6.QtCore import QThread, Signal

from core.ch32_iap import upgrade


class IapWorker(QThread):
    progress = Signal(int, str)

    def __init__(self, filename, device, parent):
        super().__init__(parent)
        self.filename = filename
        self.device = device
        self.error = self.result = None

    def run(self):
        try:
            self.result = upgrade(self.filename, self.device, self.progress.emit)
        except Exception as exc:
            self.error = str(exc)
