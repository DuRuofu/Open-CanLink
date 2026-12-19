import unittest
from unittest.mock import MagicMock, patch

from core import ch32_iap
from core.firmware import BOARDS, BUNDLED, BUNDLED_V2, check_bundled, versions


class BoardIapTests(unittest.TestCase):
    def test_package_identity(self):
        for path, key in ((BUNDLED, b"OCL1"), (BUNDLED_V2, b"OCL2")):
            data = path.read_bytes()
            self.assertEqual(data[:4], key)
            self.assertEqual(versions(data)[1], BOARDS[key][0])
            other = b"OCL2" if key == b"OCL1" else b"OCL1"
            with self.assertRaises(ValueError):
                versions(other + data[4:])

    def test_both_bundled_slots_are_checked(self):
        check_bundled()
        for slot, other in (("BUNDLED", BUNDLED_V2), ("BUNDLED_V2", BUNDLED)):
            with patch("core.firmware." + slot, other), self.assertRaises(ValueError):
                check_bundled()

    def test_wrong_board_never_written(self):
        for path, key in ((BUNDLED, b"OCL2"), (BUNDLED_V2, b"OCL1")):
            pcb, model = BOARDS[key]
            for mode, info in [
                ("app", dict(hw=model, hw_version=pcb)),
                ("app", dict(hw=model, hw_version="unknown")),
                ("boot", dict(version=pcb[0], hw_version=pcb)),
            ]:
                port = MagicMock()
                with patch.object(ch32_iap, "upgrade_target"), \
                        patch.object(ch32_iap, "connect", return_value=(port, mode, info)), \
                        self.assertRaises(ValueError):
                    ch32_iap.upgrade(path)
                port.write.assert_not_called()

    def test_check_again_after_reconnect(self):
        app, boot = MagicMock(), MagicMock()
        responses = [(app, "app", dict(hw=BOARDS[b"OCL2"][1], hw_version="2.0")),
                     (boot, "boot", dict(version="1"))]
        with patch.object(ch32_iap, "upgrade_target"), \
                patch.object(ch32_iap, "connect", side_effect=responses), \
                patch.object(ch32_iap, "query") as query, self.assertRaises(ValueError):
            ch32_iap.upgrade(BUNDLED_V2)
        query.assert_called_once_with(app, "enter_iap")
        boot.write.assert_not_called()
