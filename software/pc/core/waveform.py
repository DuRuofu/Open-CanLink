"""Passive signal decoding and bounded time series for live and recorded CAN frames."""
from collections import deque
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import sqlite3
from contextlib import closing

from .bus_analysis import CLOCK_WRAP
from .can_protocol import CanFrame

MAX_SIGNALS = 4
MAX_POINTS = 60000
HISTORY_US = 30_000_000


@dataclass(frozen=True)
class Channel:
    name: str
    cid: int
    start: int
    width: int
    ext: bool = False
    order: str = "little"
    signed: bool = False
    scale: float = 1
    offset: float = 0
    unit: str = ""

    def __post_init__(self):
        if (not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 32
                or not isinstance(self.unit, str) or len(self.unit) > 12):
            raise ValueError("请填写信号名，名称限 32 字，单位限 12 字")
        if (type(self.ext) is not bool or type(self.cid) is not int
                or not 0 <= self.cid <= (0x1fffffff if self.ext else 0x7ff)):
            raise ValueError("帧 ID 超出所选格式范围")
        if (type(self.start) is not int or type(self.width) is not int
                or self.start < 0 or self.width <= 0 or self.start + self.width > 64):
            raise ValueError("起始位与位宽之和不能超过 64")
        if self.order not in ("little", "big") or type(self.signed) is not bool:
            raise ValueError("字节序或符号配置无效")
        for value in (self.scale, self.offset):
            if type(value) not in (int, float) or abs(value) > 1e100 or not math.isfinite(value):
                raise ValueError("系数和偏移必须是有效数字")

    def decode(self, payload):
        # Count from byte 0, LSB first for little endian, MSB first for big endian.
        end = self.start + self.width
        if end > len(payload) * 8:
            return None
        shift = self.start if self.order == "little" else len(payload) * 8 - end
        raw = (int.from_bytes(payload, self.order) >> shift) & ((1 << self.width) - 1)
        if self.signed and raw & (1 << (self.width - 1)):
            raw -= 1 << self.width
        return raw * self.scale + self.offset


def read_channels(path):
    path = Path(path)
    if path.stat().st_size > 65536:
        raise ValueError("配置文件超过 64 KiB")
    items = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_SIGNALS:
        raise ValueError("配置中应包含 1 至 4 个信号")
    try:
        result = [Channel(**item) for item in items]
    except TypeError as exc:
        raise ValueError("请检查信号字段") from exc
    if len({s.name for s in result}) != len(result):
        raise ValueError("信号名称不能重复")
    return result


def write_channels(path, channels):
    Path(path).write_text(json.dumps([asdict(c) for c in channels], ensure_ascii=False, indent=2)
                          + "\n", encoding="utf-8")


class Series:
    def __init__(self, channel):
        self.channel = channel
        self.points = deque(maxlen=MAX_POINTS)
        self.short = 0
        self.segment = 0

    def append(self, stamp, payload):
        value = self.channel.decode(payload)
        if value is None:
            self.short += 1
            self.segment += 1
            return
        self.points.append((stamp, value, self.segment))
        while self.points[0][0] < stamp - HISTORY_US:
            self.points.popleft()


class Scope:
    def __init__(self, channels=()):
        self.series = [Series(c) for c in channels]
        self.origin = self.last = self.seq = None
        self.wrap = self.breaks = self.elapsed = 0

    def feed(self, frame):
        if not self.series:
            return
        stamp = frame.timestamp_us if frame.timestamp_us is not None else frame.timestamp_ms * 1000
        gap = (self.seq is not None and frame.seq is not None
               and (frame.seq - self.seq) % (1 << 32) != 1)
        if self.last is not None and stamp < self.last:
            if self.last > CLOCK_WRAP * .9 and stamp < CLOCK_WRAP * .1 and not gap:
                self.wrap += CLOCK_WRAP
            else:
                # Unknown elapsed time after a device reset. Never join the two runs.
                self.wrap += self.last - stamp + 1
                gap = True
        if gap:
            self.breaks += 1
            for series in self.series:
                series.segment += 1
        if self.origin is None:
            self.origin = stamp
        self.seq, self.last = frame.seq, stamp
        self.elapsed = stamp + self.wrap - self.origin
        if frame.rtr or frame.dlc != len(frame.data):
            return
        for series in self.series:
            c = series.channel
            if (c.cid, c.ext) == (frame.id, frame.ext):
                series.append(self.elapsed, bytes(frame.data))

    def visible(self, seconds):
        left = max(0, self.elapsed - seconds * 1_000_000)
        rows = []
        for s in self.series:
            points = []
            for point in reversed(s.points):
                if point[0] < left:
                    break
                points.append(point)
            rows.append(points[::-1])
        return left, left + seconds * 1_000_000, rows


def playback(path, cancelled=None):
    """Yield only RX records. Replay timing follows the original host arrival batches."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=.2)) as db:
        if cancelled:
            db.set_progress_handler(cancelled, 4096)
        rows = db.execute("SELECT monotonic_ns,device_us,seq,can_id,ext,rtr,dlc,data_hex "
                          "FROM events WHERE kind='rx' AND direction='in' ORDER BY rowid")
        origin = None
        for mono, stamp, seq, cid, ext, rtr, dlc, data in rows:
            if origin is None:
                origin = mono
            if stamp is None:
                stamp = (mono - origin) // 1000
            payload = list(bytes.fromhex(data))
            if not 0 <= dlc <= 8 or len(payload) != (0 if rtr else dlc):
                raise ValueError("录制中的 DLC 与载荷长度不符")
            yield (mono - origin) / 1e9, CanFrame(cid, bool(ext), dlc, payload,
                                                stamp // 1000, stamp, seq, bool(rtr))
