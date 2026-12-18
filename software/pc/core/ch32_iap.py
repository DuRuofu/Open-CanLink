"""CH32V203C8 bridge USB IAP client shared by CLI and Qt."""
import argparse
import json
import sys
import time
import zlib
from pathlib import Path

import serial
from serial.tools.list_ports import comports

if __package__:
    from .usb_ports import CDC_BAUDRATE, CH32_USB_ID
    from .firmware import HEADER, WORD, CHUNK, validate, versions, BOARDS
else:
    from usb_ports import CDC_BAUDRATE, CH32_USB_ID
    from firmware import HEADER, WORD, CHUNK, validate, versions, BOARDS


def packets(package):
    app = validate(package)
    for at in range(0, len(app), CHUNK):
        part = app[at:at + CHUNK]
        body = WORD.pack(at) + (package[:HEADER.size] if not at else b"") + part
        frame = body + WORD.pack(zlib.crc32(body))
        yield at + len(part), b"!" + frame.hex().encode() + b"\n"


def find_port(device=None, location=None):
    matches = [p for p in comports() if (p.vid, p.pid) == CH32_USB_ID
               and (not device or p.device == device)
               and (not location or p.location == location)]
    if len(matches) != 1:
        raise RuntimeError("未找到唯一的 CH32 USB-CAN，请检查所选串口和 USB 连接")
    return matches[0]


def upgrade_target(device, location):
    # None means a CLI request with no prior selection. The GUI passes
    # an empty string if the selected port had no location when listed.
    target = find_port(device, location if not device else None)
    if location is not None and (target.location or "") != location:
        raise RuntimeError("串口对应的 USB 位置已变化，请刷新并重新选择设备")
    if sys.platform == "win32":
        # Identical boards have no serial number. A COM name can be reused.
        if not target.location:
            raise RuntimeError("无法确认 USB 物理位置，已取消升级")
        find_port(location=target.location)
    return target


def query(port, command):
    port.write(b'{"cmd":"' + command.encode() + b'"}\n')
    end = time.monotonic() + 2
    while time.monotonic() < end:
        try:
            msg = json.loads(port.readline())
        except (ValueError, UnicodeError):
            continue
        if not isinstance(msg, dict):
            continue
        if command == "get_info" and msg.get("type") == "info":
            return msg
        if msg.get("cmd") == command and msg.get("status") == "ok":
            return msg
    raise RuntimeError(f"{command} 未收到确认，请检查固件和串口占用")


def identify(port):
    info = query(port, "get_info")
    if info.get("firmware") == "ocl-v203-iap" and info.get("version") in ("1", "2"):
        return "boot", info
    if info.get("firmware") == "open-can-link" and info.get("hw") in {hw for _, hw in BOARDS.values()}:
        return "app", info
    raise RuntimeError(f"设备不匹配 {info}")


def connect(target, expected=None):
    if expected:
        time.sleep(1)
    end = time.monotonic() + 12
    while True:
        try:
            current = find_port(None if target.location else target.device, target.location)
            port = serial.Serial(current.device, CDC_BAUDRATE, timeout=.3, write_timeout=2, exclusive=True)
            try:
                mode, info = identify(port)
                if expected and mode != expected:
                    raise RuntimeError(f"设备未切换到 {expected} 模式")
                return port, mode, info
            except Exception:
                port.close()
                raise
        except (OSError, RuntimeError):
            if not expected or time.monotonic() >= end:
                raise
            time.sleep(.25)


def upgrade(filename, device=None, progress=lambda percent, message: None, *, location=None):
    package = Path(filename).read_bytes()
    size = len(validate(package))
    pcb, hardware = BOARDS[package[:4]]
    expected = versions(package)
    target = upgrade_target(device, location)
    progress(0, "检查设备")
    port, mode, current = connect(target)
    if mode == "app":
        with port:
            if current.get("hw_version", "1.0") != pcb or current.get("hw") != hardware:
                raise ValueError("设备 PCB 版本不匹配，未写入")
            progress(1, "切换到升级模式")
            query(port, "enter_iap")
        port, _, current = connect(target, "boot")
    with port:
        # V1 bootloaders predate the hw_version field.
        if (current.get("version") != pcb.split(".")[0] or
                current.get("hw_version", "1.0") != pcb):
            raise ValueError("引导程序与升级包板型不匹配，未写入")
        port.timeout = 3
        for sent, frame in packets(package):
            port.write(frame)
            if port.readline() != b"OK\n":
                raise RuntimeError(f"写入失败，已尝试 {sent} 字节，请重新升级")
            progress(2 + sent * 94 // size, f"写入 {sent} / {size} 字节")
        progress(97, "校验 Flash")
        port.write(b"commit\n")
        if port.readline() != b"DONE\n":
            raise RuntimeError("未收到校验成功确认，请检查设备并重新升级")
    progress(99, "等待应用重新连接")
    port, _, info = connect(target, "app")
    device = port.port
    port.close()
    if (info.get("version"), info.get("hw_version")) != expected or info.get("hw") != hardware:
        raise RuntimeError("设备重启后报告的固件或 PCB 版本与升级包不符")
    progress(100, f"升级成功，固件 v{info['version']}")
    return dict(info, device=device)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package")
    parser.add_argument("--port")
    args = parser.parse_args()
    try:
        print(upgrade(args.package, args.port,
                      lambda n, msg: print(f"{n:3}% {msg}", flush=True)))
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")
