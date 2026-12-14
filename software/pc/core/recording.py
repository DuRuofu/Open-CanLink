"""Bounded serial capture. SQLite is owned exclusively by the writer thread."""
import csv
import json
import queue
import sqlite3
import sys
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path

from .can_protocol import LineBuffer, parse_rx

FIELDS = ("host_ns", "monotonic_ns", "direction", "kind", "device_us", "seq",
          "can_id", "ext", "rtr", "dlc", "data_hex", "missing", "raw")


@contextmanager
def _recording_power():
    """Request wakefulness only for the lifetime of the SQLite writer."""
    if sys.platform != "win32":
        yield
        return
    import ctypes
    continuous, system_required = 0x80000000, 1
    set_state = ctypes.windll.kernel32.SetThreadExecutionState
    requested = set_state(continuous | system_required)
    try:
        yield
    finally:
        if requested:
            set_state(continuous)


class Capture:
    def __init__(self, path, metadata, capacity=8192):
        self.path = Path(path)
        self.metadata = dict(metadata, schema=1, start_ns=time.time_ns(), channel="CAN1")
        self.queue = queue.Queue(capacity)
        self.done = threading.Event()
        self.ready = threading.Event()
        self.lock = threading.Lock()
        self.lines = LineBuffer()
        self.error = ""
        self.peak = self.dropped = self.gaps = self.resets = self.malformed = 0
        self.device_drops = self.command_overflows = self.invalid_dlc = 0
        self.samples = 0
        self.frames = self.duplicates = self.overruns = self.usb_failures = 0
        self.previous = self.last_ms = None
        self.baseline = {}
        self.writer = threading.Thread(target=self._run, name="CAN SQLite")
        self.writer.start()
        self.ready.wait()
        if self.error:
            raise OSError(self.error)

    def feed(self, direction, data):
        with self.lock:
            if self.done.is_set() or self.error:
                return
            wall, mono = time.time_ns(), time.monotonic_ns()
            lines = self.lines.feed(data) if direction == "in" else [data.strip()]
            if len(self.lines._buffer) > 65536:
                self.lines.reset()
                self.malformed += 1
            for line in lines:
                try:
                    self.queue.put_nowait((wall, mono, direction, line))
                    self.peak = max(self.peak, self.queue.qsize())
                except queue.Full:
                    self.dropped += 1

    def finish(self):
        with self.lock:
            self.done.set()

    def close(self):
        self.finish()
        self.writer.join()
        if self.error:
            raise OSError(self.error)

    def summary(self):
        return {key: getattr(self, key) for key in (
            "frames", "gaps", "duplicates", "resets", "malformed", "peak", "dropped",
            "overruns", "usb_failures", "device_drops", "command_overflows", "invalid_dlc", "samples")}

    def _row(self, wall, mono, direction, raw):
        try:
            obj = json.loads(raw)
            if not isinstance(obj, dict):
                raise ValueError
            kind = obj.get("type" if direction == "in" else "cmd")
            if not isinstance(kind, str):
                raise ValueError
            if kind == "status":
                if "fifo_overruns" in obj:
                    self.samples += 1
                for key, attr in (("fifo_overruns", "overruns"), ("usb_failures", "usb_failures"),
                                  ("rx_drops", "device_drops"), ("command_overflows", "command_overflows"),
                                  ("invalid_dlc", "invalid_dlc")):
                    value = obj.get(key)
                    if type(value) is int:
                        prev = self.baseline.get(key, value)
                        setattr(self, attr, getattr(self, attr) + max(0, value - prev))
                        self.baseline[key] = value
            if direction == "in" and kind == "rx":
                frame = parse_rx(obj)
                if frame is None:
                    raise ValueError
                data = bytes(frame.data)
                cid, dlc, ext, rtr = frame.id, frame.dlc, frame.ext, frame.rtr
                ms, seq, us = obj.get("timestamp_ms"), frame.seq, frame.timestamp_us
                if us is None and ms is not None:
                    us = ms * 1000
                missing = 0
                if seq is not None and self.previous is not None:
                    delta = (seq - self.previous) & 0xffffffff
                    if delta >= 0x80000000 or (ms is not None and self.last_ms is not None
                                                and ms < self.last_ms < 0xf0000000):
                        self.resets += 1
                    elif delta == 0:
                        self.duplicates += 1
                    else:
                        missing = delta - 1
                        self.gaps += missing
                self.previous, self.last_ms = seq, ms
                self.frames += 1
                return (wall, mono, direction, kind, us, seq, cid, ext, rtr, dlc,
                        data.hex(" ").upper(), missing, raw)
        except (KeyError, ValueError, TypeError, OverflowError):
            kind = "invalid"
            with self.lock:
                self.malformed += 1
        return (wall, mono, direction, kind, *([None] * 8), raw)

    def _run(self):
        try:
            # Exclusive creation protects existing recordings and unrelated files.
            self.path.touch(exist_ok=False)
            with _recording_power(), closing(sqlite3.connect(self.path)) as db:
                db.execute("PRAGMA synchronous=FULL")
                db.execute("CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT)")
                db.execute("CREATE TABLE events(host_ns INTEGER,monotonic_ns INTEGER,direction TEXT,"
                           "kind TEXT,device_us INTEGER,seq INTEGER,can_id INTEGER,ext INTEGER,"
                           "rtr INTEGER,dlc INTEGER,data_hex TEXT,missing INTEGER,raw TEXT)")
                db.execute("INSERT INTO metadata VALUES ('session',?)", (json.dumps(self.metadata, ensure_ascii=False),))
                db.commit()
                self.ready.set()
                while not self.done.is_set() or not self.queue.empty():
                    batch = []
                    until = time.monotonic() + .25
                    while len(batch) < 512 and time.monotonic() < until:
                        try:
                            item = self.queue.get(timeout=0 if self.done.is_set() else .025)
                        except queue.Empty:
                            if self.done.is_set():
                                break
                            continue
                        batch.append(self._row(*item))
                    if batch:
                        db.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", batch)
                        db.execute("INSERT OR REPLACE INTO metadata VALUES ('progress',?)",
                                   (json.dumps(self.summary()),))
                        db.commit()
                db.execute("INSERT INTO metadata VALUES ('end',?)",
                           (json.dumps(dict(self.summary(), end_ns=time.time_ns())),))
                db.commit()
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.ready.set()


def export_csv(source, destination):
    """Stream committed frames from a closed or recovered recording."""
    uri = Path(source).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = db.execute("SELECT " + ",".join(FIELDS) + " FROM events WHERE kind='rx' ORDER BY rowid")
        with open(destination, "x", newline="", encoding="utf-8-sig") as stream:
            out = csv.writer(stream)
            out.writerow(FIELDS)
            out.writerows(rows)
