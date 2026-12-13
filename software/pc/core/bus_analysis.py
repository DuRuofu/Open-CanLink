"""Classic CAN receive statistics. No Qt or serial dependencies."""
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from math import sqrt

from .can_protocol import CanFrame

CLOCK_WRAP = (1 << 32) * 1000
HIGHLIGHT_SECONDS = .8


@lru_cache(maxsize=1024)
def frame_bits(cid: int, extended: bool, remote: bool, dlc: int, payload: bytes) -> int:
    """Reconstruct a classical CAN frame, including CRC-15, stuffing and intermission."""
    # SOF, arbitration and control fields. Reserved bits are dominant.
    if extended:
        header = (cid >> 18) << 27 | 3 << 25 | (cid & 0x3ffff) << 7 | remote << 6 | dlc
        width = 39
    else:
        header = cid << 7 | remote << 6 | dlc
        width = 19
    bits = f"{header:0{width}b}" + "".join(f"{b:08b}" for b in payload)
    crc = 0
    for bit in bits:
        feedback = (crc >> 14) ^ int(bit)
        crc = (crc << 1) & 0x7fff
        if feedback:
            crc ^= 0x4599
    bits += f"{crc:015b}"
    previous = None
    run = stuffed = 0
    for bit in bits:
        run = run + 1 if bit == previous else 1
        previous = bit
        if run == 5:
            stuffed += 1
            previous = "1" if bit == "0" else "0"
            run = 1
    return len(bits) + stuffed + 13  # CRC delimiter, ACK slot/delimiter, EOF, IFS


@dataclass
class Stream:
    count: int = 0
    dlc: int = 0
    payload: bytes = b""
    changed: list = field(default_factory=lambda: [-1.] * 8)
    last_us: int = 0
    epoch: int = -1
    samples: int = 0
    minimum: int = 0
    maximum: int = 0
    mean: float = 0.
    m2: float = 0.

    @property
    def jitter(self):
        return sqrt(max(0., self.m2 / self.samples)) if self.samples else 0.

    def update(self, dlc, payload, stamp, epoch, now):
        if self.epoch == epoch:
            interval = stamp - self.last_us
            self.samples += 1
            self.minimum = min(self.minimum, interval) if self.samples > 1 else interval
            self.maximum = max(self.maximum, interval)
            delta = interval - self.mean
            self.mean += delta / self.samples
            self.m2 += delta * (interval - self.mean)
            for i, value in enumerate(payload):
                if i >= len(self.payload) or self.payload[i] != value:
                    self.changed[i] = now
        else:
            self.changed = [-1.] * 8
        self.count += 1
        self.epoch, self.last_us = epoch, stamp
        self.dlc, self.payload = dlc, payload

    def metrics(self):
        if not self.samples:
            return ("",) * 4
        return tuple(f"{v / 1000:.3f}" for v in (self.mean, self.minimum, self.maximum, self.jitter))


class BusAnalysis:
    """One session, with a bounded stream table and one-second RX window."""
    def __init__(self, bitrate, limit=4096):
        self.bitrate = bitrate
        self.limit = limit
        self.streams = {}
        self.total = self.rejected = self.untracked = self.breaks = 0
        self._epoch = self._offset = self._bits = 0
        self._seq = self._raw = None
        self._window = deque()

    def window(self, now):
        while self._window and self._window[0][0] <= now - 1:
            self._bits -= self._window.popleft()[1]
        return len(self._window), self._bits * 100 / self.bitrate

    def feed(self, frame: CanFrame, now: float):
        raw = frame.timestamp_us if frame.timestamp_us is not None else frame.timestamp_ms * 1000
        if (not 0 <= frame.id <= (0x1fffffff if frame.ext else 0x7ff)
                or not 0 <= frame.dlc <= 8 or len(frame.data) != (0 if frame.rtr else frame.dlc)
                or not 0 <= raw < CLOCK_WRAP or any(not 0 <= v <= 255 for v in frame.data)):
            self.rejected += 1
            self._epoch += 1
            return
        discontinuity = (self._seq is not None and frame.seq is not None
                         and (frame.seq - self._seq) % (1 << 32) != 1)
        if self._raw is not None and raw < self._raw:
            if self._raw > CLOCK_WRAP * .9 and raw < CLOCK_WRAP * .1 and not discontinuity:
                self._offset += CLOCK_WRAP
            else:
                discontinuity = True
        if discontinuity:
            self.breaks += 1
            self._epoch += 1
        self._raw, self._seq = raw, frame.seq
        self.total += 1
        payload = bytes(frame.data)
        key = frame.id, frame.ext, frame.rtr
        bits = frame_bits(*key, frame.dlc, payload)
        self._bits += bits
        self._window.append((now, bits))
        self.window(now)
        if key not in self.streams:
            if len(self.streams) >= self.limit:
                self.untracked += 1
                return
            self.streams[key] = Stream()
        self.streams[key].update(frame.dlc, payload, raw + self._offset, self._epoch, now)
