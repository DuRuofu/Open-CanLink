"""
CAN Protocol - JSON line-delimited protocol codec.

Implements the protocol defined in docs/protocol.md.
Handles line buffering, JSON parsing, and command building.
"""

import json
from dataclasses import dataclass, field


# ---- Data Models ----


@dataclass
class CanFrame:
    """A received or sent CAN frame."""
    id: int
    ext: bool
    dlc: int
    data: list[int]
    timestamp_ms: int = 0
    timestamp_us: int | None = None
    seq: int | None = None
    rtr: bool = False


@dataclass
class CanStatus:
    """CAN bus status from device."""
    state: str = "stopped"  # "stopped", "running", "bus_off"
    tx_errors: int = 0
    rx_errors: int = 0
    bus_off: bool = False
    lec: int | None = None


@dataclass
class CommandResponse:
    """Response to a command."""
    cmd: str = ""
    status: str = ""  # "ok" or "error"
    message: str = ""
    rid: int = 0
    tasks: list | None = None
    lec: int | None = None
    tx_errors: int = 0
    rx_errors: int = 0


@dataclass
class DeviceInfo:
    """Device identification info."""
    firmware: str = ""
    version: str = ""
    hw: str = ""
    hw_version: str = ""
    clock: str = ""
    periodic_v2: bool = False
    listen_only: bool = False
    rx_stats: bool = False
    filter_rid: bool = False


# ---- Line Buffer ----


class LineBuffer:
    """
    Accumulates bytes from serial reads and yields complete
    newline-terminated lines.
    """

    def __init__(self):
        self._buffer = bytearray()

    def feed(self, data: str | bytes) -> list[str]:
        """
        Feed raw data. Returns a list of complete lines (strings).
        Incomplete last line is kept in the buffer.
        """
        if isinstance(data, str):
            data = data.encode("utf-8", errors="ignore")
        self._buffer.extend(data)
        lines = []
        while b"\n" in self._buffer:
            idx = self._buffer.index(b"\n")
            line = self._buffer[:idx]
            self._buffer = self._buffer[idx + 1:]
            # Strip \r if present
            if line.endswith(b"\r"):
                line = line[:-1]
            try:
                lines.append(line.decode("utf-8", errors="ignore").strip())
            except Exception:
                pass
        return [l for l in lines if l]

    def reset(self):
        """Clear the buffer."""
        self._buffer.clear()


# ---- Message Parsing ----


def parse_rx(obj):
    """Validate classic CAN input identically for live display and recording."""
    cid, dlc, data = obj.get("id"), obj.get("dlc"), obj.get("data")
    ext, rtr = obj.get("ext", False), obj.get("rtr", False)
    ms, us, seq = obj.get("timestamp_ms"), obj.get("timestamp_us"), obj.get("seq")
    if (type(ext) is not bool or type(rtr) is not bool
            or type(cid) is not int or not 0 <= cid <= (0x1fffffff if ext else 0x7ff)
            or type(dlc) is not int or not 0 <= dlc <= 8
            or not isinstance(data, list) or len(data) != (0 if rtr else dlc)
            or any(type(b) is not int or not 0 <= b <= 255 for b in data)
            or any(v is not None and (type(v) is not int or not 0 <= v <= limit)
                   for v, limit in ((ms, 0xffffffff), (seq, 0xffffffff), (us, 2**63-1)))):
        return None
    return CanFrame(cid, ext, dlc, data, ms or 0, us, seq, rtr)


def parse_message(line: str):
    """
    Parse a JSON line from the device.
    Returns one of: CanFrame, CanStatus, CommandResponse, DeviceInfo, or None.
    """
    try:
        obj = json.loads(line)
    except (json.JSONDecodeError, TypeError):
        return None

    if not isinstance(obj, dict):
        return None
    msg_type = obj.get("type")

    if msg_type == "rx":
        return parse_rx(obj)
    elif msg_type == "status":
        return CanStatus(
            state=obj.get("state", "unknown"),
            tx_errors=obj.get("tx_errors", 0),
            rx_errors=obj.get("rx_errors", 0),
            lec=obj.get("lec"),
            bus_off=obj.get("bus_off", False),
        )
    elif msg_type == "response":
        return CommandResponse(
            cmd=obj.get("cmd", ""),
            status=obj.get("status", ""),
            lec=obj.get("lec"), tx_errors=obj.get("tx_errors", 0), rx_errors=obj.get("rx_errors", 0),
            rid=obj.get("rid", 0), tasks=obj.get("tasks"),
            message=obj.get("message", ""),
        )
    elif msg_type == "info":
        return DeviceInfo(
            firmware=obj.get("firmware", ""),
            version=obj.get("version", ""),
            hw=obj.get("hw", ""),
            hw_version=obj.get("hw_version", ""),
            filter_rid=obj.get("filter_rid") is True,
            rx_stats=obj.get("rx_stats") is True,
            listen_only=obj.get("listen_only") is True,
            periodic_v2=obj.get("periodic_v2") is True,
            clock=obj.get("clock", ""),
        )

    return None


# ---- Command Builders (Host -> Device) ----


def _to_json(obj: dict) -> str:
    return json.dumps(obj, separators=(",", ":")) + "\n"


def build_can_start() -> str:
    return _to_json({"cmd": "can_start"})


def build_can_listen() -> str:
    return _to_json({"cmd": "can_listen"})

def build_can_stop() -> str:
    return _to_json({"cmd": "can_stop"})


def build_send(can_id: int, ext: bool, data: list[int]) -> str:
    return _to_json({
        "cmd": "send",
        "id": can_id,
        "ext": ext,
        "data": data,
    })


def build_periodic_start(can_id: int, ext: bool,
                         data: list[int], period_ms: int, *, rid: int) -> str:
    return _to_json({
        "cmd": "periodic_start", "rid": rid,
        "id": can_id,
        "ext": ext,
        "data": data,
        "period_ms": period_ms,
    })


def build_periodic_stop(can_id: int, ext: bool | None = None, *, rid: int = 0) -> str:
    obj = {"cmd": "periodic_stop", "id": can_id}
    if ext is not None:
        obj["ext"] = ext
    if rid:
        obj["rid"] = rid
    return _to_json(obj)


def build_periodic_control(cmd: str, rid: int) -> str:
    if cmd not in ("periodic_stop_all", "get_periodic", "heartbeat"):
        raise ValueError(cmd)
    return _to_json({"cmd": cmd, "rid": rid})


def build_set_bitrate(bitrate: int) -> str:
    return _to_json({"cmd": "set_bitrate", "bitrate": bitrate})


def build_set_filter(filters: list[dict], rid=0) -> str:
    obj = {"cmd": "set_filter", "filter": filters}
    if rid:
        obj["rid"] = rid
    return _to_json(obj)


def build_get_status() -> str:
    return _to_json({"cmd": "get_status"})


def build_get_info() -> str:
    return _to_json({"cmd": "get_info"})
