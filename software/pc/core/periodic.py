"""One outstanding request. Only confirmed tasks may renew the device lease."""
from secrets import randbits
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Signal

from .can_protocol import build_periodic_control, build_periodic_start, build_periodic_stop


class PeriodicControl(QObject):
    send = Signal(str)
    changed = Signal()
    removed = Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.deadline = QTimer(self, singleShot=True)
        self.deadline.timeout.connect(self.timeout)
        self.pulse = QTimer(self, singleShot=True)
        self.pulse.timeout.connect(self._heartbeat)
        self.sequence = randbits(31)
        self.reset()

    def reset(self, ready=False):
        self.pulse.stop()
        self.deadline.stop()
        self.queue = []
        self.pending = None
        self.active = set()
        self.lease = 0
        self.ready = ready
        self.unknown = not ready
        self.error = ""
        self.changed.emit()

    @property
    def busy(self):
        return self.pending is not None and self.pending[0] != "heartbeat"

    def submit(self, operations):
        if self.ready and not self.unknown and not self.busy:
            self.queue = list(operations)
            self.error = ""
            self._next()

    def _next(self):
        while self.queue:
            action, meta = self.queue.pop(0)
            key = meta["can_id"], meta["ext"]
            if action == "remove" and key not in self.active:
                self.removed.emit(key)
                continue
            self._request("periodic_start" if action == "start" else "periodic_stop",
                          key, meta, action == "remove")
            return
        self.changed.emit()
        if self.active and self.lease and not self.pending:
            self.pulse.start(50)

    def stop_all(self):
        if self.ready:
            self.queue.clear()
            self.lease = 0
            self._request("periodic_stop_all")

    def _heartbeat(self):
        if self.lease and self.active and not self.pending:
            self._request("heartbeat")

    def _request(self, cmd, key=None, meta=None, remove=False):
        self.pulse.stop()
        self.sequence = self.sequence % 0xffffffff + 1
        rid = self.lease if cmd == "heartbeat" else self.sequence
        if cmd == "periodic_start":
            line = build_periodic_start(*key, meta["data"][:meta["dlc"]], meta["period_ms"], rid=rid)
        elif cmd == "periodic_stop":
            line = build_periodic_stop(*key, rid=rid)
        else:
            line = build_periodic_control(cmd, rid)
        self.pending = cmd, rid, key, remove
        self.expires = monotonic() + .14
        self.deadline.start(140)
        if cmd != "heartbeat":
            self.changed.emit()
        self.send.emit(line)

    def timeout(self):
        if not self.pending:
            return
        self.deadline.stop()
        cmd = self.pending[0]
        self.pending = None
        self.lease = 0
        self.queue.clear()
        self.unknown = True
        self.error = "确认超时"
        if cmd != "get_periodic":
            self._request("get_periodic")
        else:
            self.changed.emit()

    def receive(self, msg):
        if not self.pending or (msg.cmd, msg.rid) != self.pending[:2]:
            return
        # A stalled GUI may receive queued serial events before its timeout event.
        if monotonic() >= self.expires:
            self.timeout()
            return
        cmd, rid, key, remove = self.pending
        if not isinstance(msg.tasks, list) or len(msg.tasks) > 4:
            return
        tasks = set()
        for pair in msg.tasks:
            if (not isinstance(pair, list) or len(pair) != 2 or type(pair[0]) is not int
                    or pair[1] not in (0, 1) or not 0 <= pair[0] <= (0x1fffffff if pair[1] else 0x7ff)):
                return
            tasks.add((pair[0], bool(pair[1])))
        self.deadline.stop()
        self.pending = None
        expected = self.active.copy()
        if cmd == "periodic_start":
            expected.add(key)
        elif cmd == "periodic_stop":
            expected.discard(key)
        elif cmd == "periodic_stop_all":
            expected.clear()
        self.active = tasks
        if msg.status != "ok" or tasks != expected or cmd == "get_periodic":
            self.queue.clear()
            self.error = msg.message or "周期状态变化，已停止续期"
            self.lease = 0
            self.unknown = bool(tasks)
            self.changed.emit()
            return
        self.unknown = False
        self.error = ""
        if cmd == "periodic_start":
            self.lease = rid
        if not tasks:
            self.lease = 0
        if remove:
            self.removed.emit(key)
        if cmd == "heartbeat":
            self.pulse.start(50)
        else:
            self._next()
