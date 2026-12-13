"""Offline checks for the IAP package and CDC frame encoding."""
import unittest
import zlib
from types import SimpleNamespace
from unittest.mock import patch

from core.ch32_iap import HEADER, WORD, find_port, packets, validate


def package(size, entry=0x4000):
    app = b"jump" + WORD.pack(entry) + bytes(size - 8)
    return HEADER.pack(b"OCL1", len(app), zlib.crc32(app)) + app


class IapTest(unittest.TestCase):
    def test_frame_boundaries(self):
        for size in (512, 516, 4096, 27820, 44 * 1024):
            data = package(size)
            received = bytearray()
            for sent, frame in packets(data):
                self.assertTrue(frame.startswith(b"!") and frame.endswith(b"\n"))
                raw = bytes.fromhex(frame[1:-1].decode())
                self.assertLessEqual(len(raw), 532)
                self.assertEqual(WORD.unpack_from(raw)[0], len(received))
                self.assertEqual(raw[-4:], WORD.pack(zlib.crc32(raw[:-4])))
                received.extend(raw[4 + (0 if received else HEADER.size):-4])
                self.assertEqual(sent, len(received))
            self.assertEqual(received, validate(data))

    def test_invalid(self):
        data = package(512)
        for bad in (b"", data[:-4], b"bad!" + data[4:], data[:-1] + b"x",
                    package(508), package(513), package(45060), package(512, 0)):
            with self.assertRaises(ValueError):
                validate(bad)

    @patch("core.ch32_iap.comports")
    def test_device_selection(self, ports):
        ports.return_value = [
            SimpleNamespace(device=name, vid=0x1a86, pid=pid, location=name)
            for name, pid in (("a", 0xfe0c), ("b", 0xfe0c), ("link", 0x8010))]
        with self.assertRaises(RuntimeError):
            find_port()
        with self.assertRaises(RuntimeError):
            find_port("link")
        self.assertEqual(find_port(location="a").device, "a")


if __name__ == "__main__":
    unittest.main()
