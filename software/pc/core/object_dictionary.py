"""CANopen EDS scalar entries and single expedited SDO uploads."""
from configparser import ConfigParser, Error
from dataclasses import dataclass
import re
import struct

from core.can_protocol import build_send

# CiA 301 type ID, little-endian byte width, display name
TYPES = {
    1: (1, "BOOLEAN"), 2: (1, "INTEGER8"), 3: (2, "INTEGER16"),
    4: (4, "INTEGER32"), 5: (1, "UNSIGNED8"), 6: (2, "UNSIGNED16"),
    7: (4, "UNSIGNED32"), 8: (4, "REAL32"), 9: (None, "VISIBLE_STRING"),
    10: (None, "OCTET_STRING"), 16: (3, "INTEGER24"), 22: (3, "UNSIGNED24"),
}
ABORTS = {
    0x05040000: "协议超时", 0x06010000: "访问不支持", 0x06010001: "只写对象",
    0x06020000: "对象不存在", 0x06090011: "子索引不存在", 0x08000022: "设备状态不允许",
}


@dataclass(frozen=True)
class Entry:
    index: int
    sub: int
    name: str
    dtype: int
    access: str

    @property
    def address(self):
        return f"{self.index:04X}:{self.sub:02X}"

    @property
    def readable(self):
        return self.access in ("ro", "rw", "rwr", "rww", "const") and self.dtype in TYPES

    @property
    def key(self):
        return self.index.to_bytes(2, "little") + bytes([self.sub])


DEFAULTS = [Entry(0x1000, 0, "设备类型", 7, "ro"), Entry(0x1001, 0, "错误寄存器", 5, "ro")]
DEFAULTS += [Entry(0x1018, i, name, 7, "ro")
             for i, name in enumerate(("厂商 ID", "产品代码", "修订号", "序列号"), 1)]


def load_eds(path):
    with open(path, "rb") as file:
        raw = file.read(2**21 + 1)
    if len(raw) > 2**21:
        raise ValueError("EDS 文件超过 2 MiB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gb18030")
    parser = ConfigParser(interpolation=None, inline_comment_prefixes=(";",))
    try:
        parser.read_string(text)
    except Error as exc:
        raise ValueError(f"EDS 格式错误 · {exc}") from exc
    items = {}
    for section in parser.sections():
        match = re.fullmatch(r"([0-9a-f]{4})(?:sub([0-9a-f]{1,2}))?", section, re.I)
        if not match:
            continue
        obj = parser[section]
        index, sub = int(match[1], 16), int(match[2] or "0", 16)
        if index < 0x1000 or "datatype" not in obj:
            continue
        def number(key, default):
            value = obj.get(key, default).split(";")[0].strip()
            return int(value, 16 if value.lower().startswith("0x") else 10)
        if number("objecttype", "7") != 7:
            continue
        dtype = number("datatype", "0")
        if not 0 < dtype <= 65535 or (index, sub) in items:
            raise ValueError(f"[{section}] 数据类型无效或对象重复")
        access = obj.get("accesstype", "").split(";")[0].strip().lower()
        items[index, sub] = Entry(index, sub, obj.get("parametername", section), dtype, access)
        if len(items) > 8192:
            raise ValueError("EDS 超过 8192 个对象")
    if not items:
        raise ValueError("未找到带 DataType 的变量或子索引")
    return [items[k] for k in sorted(items)]


@dataclass(frozen=True)
class Upload:
    node: int
    entry: Entry

    def request(self):
        if not 1 <= self.node <= 127 or not self.entry.readable:
            raise ValueError("节点或对象不可读取")
        return build_send(0x600 + self.node, False, [0x40, *self.entry.key, 0, 0, 0, 0])

    def decode(self, frame):
        if (frame.ext or frame.rtr or frame.id != 0x580 + self.node or
                frame.dlc != 8 or len(frame.data) != 8 or bytes(frame.data[1:4]) != self.entry.key):
            return None
        cmd, payload = frame.data[0], bytes(frame.data[4:])
        if cmd == 0x80:
            code = int.from_bytes(payload, "little")
            raise ValueError(f"Abort 0x{code:08X} · {ABORTS.get(code, '设备拒绝读取')}")
        if cmd in (0x40, 0x41):
            raise ValueError("设备要求分段上传，当前仅支持快速上传")
        if cmd not in (0x42, 0x43, 0x47, 0x4B, 0x4F):
            return None
        dtype = self.entry.dtype
        width, label = TYPES[dtype]
        size = width if cmd == 0x42 else 4 - ((cmd >> 2) & 3)
        if size is None or (width and width != size):
            raise ValueError(f"响应长度与 {label} 不匹配或未指定")
        data = payload[:size]
        if dtype == 8:
            value = format(struct.unpack("<f", data)[0], ".9g")
        elif dtype == 9:
            value = data.rstrip(b"\0").decode("ascii", "replace")
        elif dtype == 10:
            value = data.hex(" ").upper()
        else:
            value = str(int.from_bytes(data, "little", signed=label.startswith("INTEGER")))
        return value, data.hex(" ").upper()
