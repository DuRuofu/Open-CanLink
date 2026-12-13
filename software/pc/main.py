"""open-can-link PC 上位机"""
import sys, os
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon

from core.version import APP_VERSION
from core.serial_manager import SerialManager
from core.log_manager import LogManager
from ui.main_window import MainWindow


def main():
    if sys.argv[1:] == ["--check-firmware"]:
        from core.firmware import BUNDLED, versions
        versions(BUNDLED.read_bytes())
        return
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationVersion(APP_VERSION)
    app.setApplicationName("open-can-link")

    logo_path = os.path.join(os.path.dirname(__file__), "logo.png")
    if os.path.exists(logo_path):
        app.setWindowIcon(QIcon(logo_path))

    serial_manager = SerialManager()
    log_manager = LogManager()

    window = MainWindow(serial_manager, log_manager)
    window.show()

    # 自动扫描 + 恢复上次配置
    window.refresh_ports()
    window.serial_panel.restore_settings()

    serial_manager.connected.connect(lambda: window.serial_panel.save_settings())
    serial_manager.disconnected.connect(lambda: window.serial_panel.save_settings())

    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if sys.platform != "win32" or sys.stderr is not None or getattr(sys, "frozen", False):
            raise
        import ctypes
        import traceback
        ctypes.windll.user32.MessageBoxW(None, traceback.format_exc(), "Open-CanLink 启动失败", 0x10)
        sys.exit(1)
