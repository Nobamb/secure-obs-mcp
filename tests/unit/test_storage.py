from pathlib import Path
import tempfile
import os
import struct
import unittest
from unittest.mock import patch
from uuid import uuid4

from secure_obs_mcp.config import StorageConfig
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.storage import Storage, canonical, safe_component, under


class StorageTests(unittest.TestCase):
    def test_real_junction_denied_without_outside_write_T09(self):
        import win32file
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            capture = root / "capture"
            outside = root / "outside"
            capture.mkdir()
            outside.mkdir()
            for name in ("screenshots", "recordings", "logs"):
                (capture / name).mkdir()
            junction = capture / "screenshots"
            substitute = ("\\??\\" + str(outside)).encode("utf-16-le")
            printable = str(outside).encode("utf-16-le")
            names = substitute + b"\0\0" + printable + b"\0\0"
            buffer = (struct.pack("<IHH", 0xA0000003, 8 + len(names), 0)
                      + struct.pack("<HHHH", 0, len(substitute), len(substitute) + 2, len(printable)) + names)
            handle = win32file.CreateFile(str(junction), 0x40000000, 3, None, 3, 0x02200000, None)
            try:
                win32file.DeviceIoControl(handle, 0x900A4, buffer, 0)
            finally:
                handle.Close()
            try:
                storage = Storage(StorageConfig(root=str(capture)))
                with self.assertRaises(ObsError):
                    storage.save_png(b"synthetic")
                self.assertEqual(list(outside.iterdir()), [])
            finally:
                os.rmdir(junction)  # Removes only this test-created junction, never its target.

    def test_filename_collision_preserves_existing_T09(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("screenshots", "recordings", "logs"):
                (root / name).mkdir()
            storage = Storage(StorageConfig(root=str(root)))
            with patch("secure_obs_mcp.storage.uuid4", return_value=uuid4()), patch(
                    "secure_obs_mcp.storage.datetime") as clock:
                clock.now.return_value.strftime.return_value = "synthetic_"
                first, _ = storage.save_png(b"original")
                with self.assertRaises(ObsError):
                    storage.save_png(b"replacement")
                self.assertEqual((root / first).read_bytes(), b"original")

    def test_windows_lexical_boundaries_T09(self):
        for name in ["..", "CON", "nul.png", "a:b", "a/b", "a\\b", "x.", "x ", "x\x00"]:
            with self.subTest(name=name), self.assertRaises(ObsError):
                safe_component(name)
        self.assertFalse(under("D:\\root-other\\x", "D:\\root"))
        self.assertTrue(under("d:\\ROOT\\x", "D:\\root"))
        self.assertEqual(canonical("D:\\root"), canonical("d:\\ROOT"))

    def test_exclusive_png_and_existing_mkv_T09_T26(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("screenshots", "recordings", "logs"):
                (root / name).mkdir()
            storage = Storage(StorageConfig(root=str(root)))
            storage.check()
            first, _ = storage.save_png(b"synthetic-data")
            second, _ = storage.save_png(b"different")
            self.assertNotEqual(first, second)
            self.assertEqual((root / first).read_bytes(), b"synthetic-data")
            path = root / "recordings" / "existing.mkv"
            path.write_bytes(b"\x1a\x45\xdf\xa3matroska-synthetic")
            before = storage.snapshot_recordings()
            with self.assertRaises(ObsError):
                storage.inspect_mkv(str(path), before)
            with self.assertRaises(ObsError):
                storage.inspect_mkv(str(root / "outside.mkv"), set())
