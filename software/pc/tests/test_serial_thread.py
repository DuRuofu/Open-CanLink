"""A serial worker must never update Qt text widgets from its own thread."""
import os
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication
from core.serial_manager import SerialManager


class SerialThreadTests(unittest.TestCase):
    def test_log_callbacks_run_in_gui_thread(self):
        app = QApplication.instance() or QApplication([])
        calls = []

        class Log:
            def recv(self, data):
                calls.append((data, QThread.currentThread()))

            send = error = recv

        class Port:
            is_open = True
            in_waiting = 3

            def read(self, count):
                self.in_waiting = 0
                return b"ok\n"

            def close(self):
                self.is_open = False

        manager = SerialManager()
        with patch("serial.Serial", return_value=Port()):
            try:
                manager.connect("test", 115200, Log())
                end = time.monotonic() + 2
                while not calls and time.monotonic() < end:
                    app.processEvents()
                    time.sleep(.002)
                self.assertEqual(calls, [("ok\n", app.thread())])
            finally:
                manager.disconnect()
                end = time.monotonic() + 2
                while manager.active and time.monotonic() < end:
                    app.processEvents()
                    time.sleep(.002)
                self.assertFalse(manager.active)
