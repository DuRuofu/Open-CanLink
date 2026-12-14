"""Serial Manager - 串口通信管理，线程安全"""
import sys
import threading
import json
from collections import deque
from time import monotonic
from PySide6.QtCore import QObject, Signal, QThread, Slot, QTimer

WINDOWS = sys.platform == "win32"


class SerialWorker(QObject):
    """串口工作线程，负责底层串口通信"""

    # Queued signals can outlive the worker. Identify the session without
    # asking Qt for a wrapper around a QObject being destroyed on its thread.
    connected = Signal(object)
    error_occurred = Signal(object, str)
    data_received = Signal(object, str)
    data_sent = Signal(object, str)

    def __init__(self, mailbox):
        super().__init__()
        self.mailbox = mailbox
        self.serial_port = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.read_data)
        self.is_running = False
        self._read_error_count = 0

    @Slot()
    def open_serial(self):
        port_name, baud_rate = self.settings
        import serial
        try:
            self.serial_port = serial.Serial(
                port=port_name,
                baudrate=int(baud_rate),
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                write_timeout=0.1,
                timeout=0.1
            )
            self.is_running = True
            self._read_error_count = 0
            if WINDOWS:
                # Windows timer delivery can pause during power transitions.
                # Run on the serial QThread, independently of WM_TIMER.
                QTimer.singleShot(0, self._serve_windows)
            else:
                self.timer.start(5)
            self.connected.emit(self.mailbox)
        except Exception as e:
            self.error_occurred.emit(self.mailbox, f"串口打开失败: {str(e)}")
            self.close_serial()

    @Slot()
    def _serve_windows(self):
        while self.is_running:
            with self.mailbox.changed:
                self.mailbox.changed.wait_for(
                    lambda: self.mailbox.closed or self.mailbox.queue, timeout=.005)
                closing = self.mailbox.closed
            if closing:
                self.close_serial()
                return
            self.write_next()
            self.read_data()

    @Slot()
    def close_serial(self):
        self.timer.stop()
        self.is_running = False
        self.mailbox.stop()
        try:
            if self.serial_port and self.serial_port.is_open:
                self.serial_port.close()
        except Exception as exc:
            self.error_occurred.emit(self.mailbox, f"关闭串口失败: {exc}")
        finally:
            QThread.currentThread().quit()

    @Slot()
    def write_next(self):
        if not self.is_running:
            return
        request = self.mailbox.pop()
        if request is None:
            return
        data, expires = request
        if expires and monotonic() >= expires:
            self.error_occurred.emit(self.mailbox, "串口拥塞，已丢弃过期命令")
            return
        try:
            payload = data.encode("utf-8")
            if self.serial_port.write(payload) != len(payload):
                raise OSError("串口写入不完整")
            self.mailbox.record("out", data)
            self.data_sent.emit(self.mailbox, data.strip())
        except Exception as exc:
            self.error_occurred.emit(self.mailbox, f"数据发送失败: {exc}")
            # A partial JSON command must never be joined to a later write.
            self.close_serial()

    @Slot()
    def read_data(self):
        if not self.is_running:
            return
        try:
            size = self.serial_port.in_waiting
            if size:
                data = self.serial_port.read(size)
                self.mailbox.record("in", data)
                self.data_received.emit(self.mailbox, data.decode("utf-8", errors="ignore"))
            self._read_error_count = 0
        except Exception as exc:
            self._read_error_count += 1
            if self._read_error_count == 1:
                self.error_occurred.emit(self.mailbox, f"数据读取失败: {exc}")
            if self._read_error_count >= 5:
                self.close_serial()


TX_COMMANDS = ("send", "periodic_start", "heartbeat")


class Mailbox:
    """Only short queue operations share a lock. Serial I/O never holds it."""
    def __init__(self, replaying=False):
        self.replaying = replaying
        self.lock = threading.Lock()
        self.changed = threading.Condition(self.lock)
        self.queue = deque()
        self.closed = False
        self.capture = None

    def stop(self):
        with self.lock:
            self.closed = True
            self.queue.clear()
            self.changed.notify()

    def set_replay(self, active):
        # Serialize with put/pop, leaving stop commands and queries intact.
        with self.lock:
            self.replaying = active
            if active:
                self.queue = deque(item for item in self.queue if item[0] not in TX_COMMANDS)

    def put(self, data):
        try:
            command = json.loads(data).get("cmd")
        except (ValueError, AttributeError):
            return False
        with self.lock:
            if self.closed or (self.replaying and command in TX_COMMANDS):
                return False
            if command == "can_stop":
                self.queue.clear()
            elif command == "periodic_stop_all":
                self.queue = deque(item for item in self.queue
                                   if item[0] not in ("heartbeat", "periodic_start", "periodic_stop_all"))
            # Reserve one extra slot for stop-all, never evict unrelated commands.
            elif len(self.queue) >= 32:
                return False
            if command in ("can_stop", "periodic_stop_all"):
                if self.queue and self.queue[0][0] == "can_stop" and command != "can_stop":
                    return False
                self.queue.appendleft((command, data, None))
            else:
                self.queue.append((command, data, monotonic() + .1))
            self.changed.notify()
            return True

    def pop(self):
        with self.lock:
            if self.queue:
                _, data, expires = self.queue.popleft()
                return data, expires

    def record(self, direction, data):
        with self.lock:
            capture = self.capture
        if capture:
            capture.feed(direction, data)


class SerialManager(QObject):
    """串口通信管理器 - 对外提供统一接口"""

    connected = Signal()
    disconnected = Signal()
    _write = Signal()
    _close = Signal()
    error_occurred = Signal(str)
    data_received = Signal(str)
    data_sent = Signal(str)

    def __init__(self):
        super().__init__()
        self._worker = None
        self._log_manager = None
        self._thread = None
        self._replaying = False
        self._is_connected = False
        self._closing = False
        self._partial_log = ""

    @property
    def is_connected(self):
        return self._is_connected

    @property
    def active(self):
        return self._thread is not None

    def connect(self, port_name, baud_rate, log_manager=None):
        if self.active:
            return False
        self._closing = False
        self._mailbox = Mailbox(self._replaying)
        self._thread = QThread()
        self._worker = SerialWorker(self._mailbox)
        self._worker.moveToThread(self._thread)
        if not WINDOWS:
            self._write.connect(self._worker.write_next)
            self._close.connect(self._worker.close_serial)
        self._worker.connected.connect(self._on_connected)
        # Bound QObject slots marshal worker events to the GUI thread. A lambda
        # runs in the emitter thread and must never append to a QTextBrowser.
        self._log_manager = log_manager
        self._worker.error_occurred.connect(self._on_error)
        self._worker.data_received.connect(self._on_data_received)
        self._worker.data_sent.connect(self._on_sent)

        self._partial_log = ""
        self._worker.settings = port_name, baud_rate
        self._thread.started.connect(self._worker.open_serial)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._finished)
        self._thread.start()
        return True

    def disconnect(self):
        if self.active and not self._closing:
            self._closing = True
            self._is_connected = False
            self._mailbox.stop()
            self._close.emit()

    def set_replay(self, active):
        self._replaying = active
        if self.active:
            self._mailbox.set_replay(active)

    def set_capture(self, capture):
        if self.active:
            with self._mailbox.lock:
                self._mailbox.capture = capture

    def send(self, data):
        """True means queued. Completion and errors arrive asynchronously."""
        if not self.is_connected:
            return False
        if not self._mailbox.put(data):
            self._on_error(self._mailbox, "串口发送队列不可用，命令未发送")
            return False
        self._write.emit()
        return True

    @Slot(object)
    def _on_connected(self, mailbox):
        if mailbox is self._mailbox and not self._closing:
            self._is_connected = True
            self.connected.emit()

    @Slot()
    def _finished(self):
        if self.sender() is not self._thread:
            return
        # finished is emitted before deferred worker deletion completes.
        self._thread.wait()
        self._thread.deleteLater()
        self._thread = self._worker = self._mailbox = None
        self._is_connected = self._closing = False
        self.disconnected.emit()

    @Slot(object, str)
    def _on_error(self, mailbox, msg):
        # The QObject may already be deleted when an open/close error arrives.
        if mailbox is self._mailbox:
            self.error_occurred.emit(msg)
            if self._log_manager:
                self._log_manager.error(msg)

    @Slot(object, str)
    def _on_data_received(self, mailbox, data):
        if mailbox is not self._mailbox:
            return
        log_manager = self._log_manager
        self.data_received.emit(data)
        if log_manager:
            lines = (self._partial_log + data).split("\n")
            self._partial_log = lines.pop()[-4096:]
            for line in lines:
                if line.startswith('{"type":"rx",'):
                    continue
                if not line.startswith('{"type":"response","cmd":"heartbeat",') or '"status":"ok"' not in line:
                    log_manager.recv(line + "\n")

    @Slot(object, str)
    def _on_sent(self, mailbox, data):
        if mailbox is not self._mailbox:
            return
        log_manager = self._log_manager
        self.data_sent.emit(data)
        if log_manager and not data.startswith('{"cmd":"heartbeat",'):
            log_manager.send(data)
