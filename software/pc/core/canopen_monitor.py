"""Passive CANopen decoding. No serial, GUI, or transmit dependency."""
from collections import deque
from dataclasses import dataclass, field
import json
import math
from pathlib import Path

from .can_protocol import CanFrame

STATES = {0: "Boot-up", 4: "已停止", 5: "运行", 127: "预操作"}
IDENTITY = {1: "厂商 ID", 2: "产品代码", 3: "修订号", 4: "序列号"}
ABORTS = {0x05040000: "协议超时", 0x06010001: "只写对象", 0x06020000: "对象不存在",
          0x06090011: "子索引不存在", 0x08000022: "当前状态不允许"}
PDO_TYPES = tuple(f"{direction}PDO{i}" for i in range(1, 5) for direction in ("T", "R"))


@dataclass(frozen=True)
class Signal:
    name: str
    bit: int
    width: int
    signed: bool = False
    scale: float = 1
    unit: str = ""

    def decode(self, payload):
        if self.bit + self.width > len(payload) * 8:
            return f"{self.name} 数据不足"
        value = (int.from_bytes(payload, "little") >> self.bit) & ((1 << self.width) - 1)
        if self.signed and value & (1 << (self.width - 1)):
            value -= 1 << self.width
        result = value if self.scale == 1 else round(value * self.scale, 10)
        return f"{self.name} {result}{self.unit}"


def load_mapping(path):
    """Validate the entire file before replacing a live mapping."""
    if Path(path).stat().st_size > 1024 * 1024:
        raise ValueError("映射文件超过 1 MiB")
    items = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(items, list) or not items:
        raise ValueError("需要非空 PDO 数组")
    mapping = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {"id", "node", "pdo", "signals"}:
            raise ValueError("每条映射须包含 id、node、pdo 和 signals")
        cid, node, name = item["id"], item["node"], item["pdo"]
        if (type(cid) is not int or not 1 <= cid <= 2047 or cid in mapping or name not in PDO_TYPES
                or type(node) is not int or not 1 <= node <= 127):
            raise ValueError("COB-ID 重复、超出范围，或节点、PDO 类型无效")
        if not isinstance(item["signals"], list) or not item["signals"]:
            raise ValueError("每个 PDO 至少需要一个信号")
        signals = []
        used = 0
        for spec in item["signals"]:
            try:
                signal = Signal(**spec)
            except TypeError as exc:
                raise ValueError("信号字段有误，请检查 name、bit、width") from exc
            if (not isinstance(signal.name, str) or not signal.name.strip() or not isinstance(signal.unit, str)
                    or type(signal.bit) is not int or type(signal.width) is not int
                    or signal.bit < 0 or signal.width <= 0 or signal.bit + signal.width > 64
                    or type(signal.signed) is not bool or type(signal.scale) not in (float, int)
                    or abs(signal.scale) > 1e100 or not math.isfinite(signal.scale)):
                raise ValueError("请检查信号名称、位范围、符号和比例")
            mask = ((1 << signal.width) - 1) << signal.bit
            if used & mask:
                raise ValueError("信号位范围重叠")
            used |= mask
            signals.append(signal)
        mapping[cid] = (node, name, signals)
    return mapping


@dataclass
class Node:
    state: str = "未见心跳"
    heartbeat: float | None = None
    interval: int | None = None
    expired: bool = False
    emergency: str = ""
    identity: dict = field(default_factory=dict)


@dataclass
class PDO:
    node: int
    name: str
    data: str
    decoded: str
    count: int
    last: float


@dataclass(frozen=True)
class Event:
    time: float
    node: int
    kind: str
    detail: str


class Monitor:
    def __init__(self, mapping=None, heartbeat_ms=1500, sdo_ms=1000):
        self.mapping = mapping or {}
        self.heartbeat_ms = heartbeat_ms
        self.sdo_ms = sdo_ms
        self.nodes = {}
        self.pdos = {}
        self.events = deque(maxlen=200)
        self.pending = {}

    def expire(self, now):
        for nid, node in self.nodes.items():
            if (node.heartbeat is not None and not node.expired and
                    (now - node.heartbeat) * 1000 >= self.heartbeat_ms):
                node.expired = True
                self.events.append(Event(now, nid, "Heartbeat", "超时"))
        for nid, (obj, sent) in list(self.pending.items()):
            if (now - sent) * 1000 >= self.sdo_ms:
                del self.pending[nid]
                self.events.append(Event(now, nid, "SDO", f"{obj} 未观察到响应"))

    def feed(self, frame: CanFrame, now: float):
        if (frame.ext or frame.rtr or len(frame.data) != frame.dlc or not 0 <= frame.dlc <= 8
                or not 0 <= frame.id <= 0x7ff):
            return
        cid = frame.id
        data = bytes(frame.data)
        nid = cid & 127
        base = cid - nid
        if cid in self.mapping:
            nid, name, signals = self.mapping[cid]
        elif nid and 0x180 <= base <= 0x500:
            name, signals = PDO_TYPES[(base - 0x180) // 128], []
        elif nid and base == 0x700 and len(data) == 1 and data[0] in STATES:
            self.expire(now)
            node = self.nodes.setdefault(nid, Node())
            state = STATES[data[0]]
            if data[0] == 0:
                self.pending.pop(nid, None)
                self.nodes[nid] = node = Node()
                self.pdos = {k: p for k, p in self.pdos.items() if p.node != nid}
            if node.heartbeat is not None:
                node.interval = round((now - node.heartbeat) * 1000)
            if node.expired or node.state != state:
                self.events.append(Event(now, nid, "Heartbeat", ("恢复 · " if node.expired else "") + state))
            node.heartbeat = now if data[0] else None
            node.state, node.expired = state, False
            return
        elif nid and base == 0x80 and len(data) == 8:
            node = self.nodes.setdefault(nid, Node())
            code = int.from_bytes(data[:2], "little")
            node.emergency = f"0x{code:04X}" if code else "已复位"
            self.events.append(Event(now, nid, "EMCY",
                                     f"{node.emergency} · 寄存器 0x{data[2]:02X} · {data[3:].hex(' ').upper()}"))
            return
        elif nid and base in (0x580, 0x600) and len(data) == 8:
            self.expire(now)
            self._sdo(nid, base == 0x580, data, now)
            return
        else:
            return
        previous = self.pdos.get(cid)
        self.pdos[cid] = PDO(nid, name, data.hex(" ").upper(),
                             "  ·  ".join(s.decode(data) for s in signals),
                             previous.count + 1 if previous else 1, now)
        if name.startswith("T"):
            self.nodes.setdefault(nid, Node())

    def _sdo(self, nid, response, data, now):
        command, sub = data[0], data[3]
        index = int.from_bytes(data[1:3], "little")
        obj = f"0x{index:04X}:{sub:02X}"
        if not response and command == 0x40:
            self.pending[nid] = obj, now
            self.events.append(Event(now, nid, "SDO 请求", obj))
            return
        if command != 0x80 and (not response or command not in (0x41, 0x40, 0x42, 0x43, 0x47, 0x4b, 0x4f)):
            return
        if self.pending.get(nid, (None,))[0] == obj:
            del self.pending[nid]
        if response:
            self.nodes.setdefault(nid, Node())
        if command == 0x80:
            code = int.from_bytes(data[4:], "little")
            detail = f"{obj} · 0x{code:08X} {ABORTS.get(code, '')}".strip()
            self.events.append(Event(now, nid, "SDO Abort", detail))
            return
        if command in (0x40, 0x41):
            detail = "分段上传，未重组"
        elif command == 0x42:
            detail = "长度未指定 · " + data[4:].hex(" ").upper()
        else:
            length = 4 - ((command >> 2) & 3)
            value = int.from_bytes(data[4:4+length], "little")
            detail = f"0x{value:0{length*2}X}"
            if index == 0x1018 and sub in IDENTITY and length == 4:
                self.nodes[nid].identity[sub] = detail
                detail = IDENTITY[sub] + " " + detail
        self.events.append(Event(now, nid, "SDO 上传", f"{obj} · {detail}"))
