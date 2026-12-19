"""Shared package checks for the firmware build, desktop app and CLI."""
import re
import struct
import zlib
from pathlib import Path

BUNDLED = Path(__file__).resolve().parents[1] / "firmware" / "can_bridge.iap"
BUNDLED_V2 = BUNDLED.with_name("can_bridge_v2.iap")
BOARDS = {b"OCL1": ("1.0", "CH32V203+TJA1051T"),
          b"OCL2": ("2.0", "CH32V203+CA-IF1051HS")}
HEADER = struct.Struct("<4sII")
WORD = struct.Struct("<I")
CHUNK = 512


def validate(package):
    if len(package) < HEADER.size:
        raise ValueError("升级包不完整")
    magic, size, crc = HEADER.unpack_from(package)
    app = package[HEADER.size:]
    if (magic not in BOARDS or size != len(app) or not CHUNK <= size <= 44 * 1024
            or size % 4 or WORD.unpack_from(app, 4)[0] != 0x4000):
        raise ValueError("请选择 CH32V203C8 的 can_bridge.iap 升级包")
    if zlib.crc32(app) != crc:
        raise ValueError("升级包 CRC32 错误")
    return app


def versions(package):
    app = validate(package)
    match = re.search(rb"open-can-link Bridge Firmware v(\d+\.\d+\.\d+) PCB v(\d+\.\d+)\r", app)
    pcb, hw = BOARDS[package[:4]]
    if not match or hw.encode() not in app or match[2].decode() != pcb:
        raise ValueError("无法识别 CH32 固件型号或版本")
    return tuple(value.decode("ascii") for value in match.groups())


def check_bundled():
    """Check both embedded images, including their assigned PCB slots."""
    for path, expected in ((BUNDLED, "1.0"), (BUNDLED_V2, "2.0")):
        _, pcb = versions(path.read_bytes())
        if pcb != expected:
            raise ValueError(f"{path.name} 需要 PCB V{expected} 升级包")
