from pathlib import Path
import sys
import unittest
from uuid import uuid4

from secure_obs_mcp.config import WindowIdentity
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.targets import confirm_bound_window, inspect_window


class WindowsTargetTests(unittest.TestCase):
    def test_real_synthetic_window_identity_duplicate_minimize_and_rename_T19_T24(self):
        import win32con
        import win32gui
        title = "SecureObsMcpSynthetic-" + uuid4().hex
        first = win32gui.CreateWindow("STATIC", title, win32con.WS_OVERLAPPEDWINDOW,
                                     0, 0, 320, 200, 0, 0, 0, None)
        second = None
        try:
            win32gui.ShowWindow(first, win32con.SW_SHOWNOACTIVATE)
            # Windows venv python.exe redirects into the base interpreter process image.
            identity = WindowIdentity(title=title, class_name="Static", executable=sys._base_executable)
            snapshot = inspect_window(identity)
            self.assertEqual(snapshot["hwnd"], first)
            real_image = Path(sys._base_executable)
            different_path = str(real_image.parent / "other" / real_image.name)
            with self.assertRaises(ObsError) as wrong_path:
                inspect_window(identity.model_copy(update={"executable": different_path}))
            self.assertEqual(wrong_path.exception.result()["reason"], "WINDOW_IDENTITY_MISMATCH")
            second = win32gui.CreateWindow("STATIC", title.upper(), win32con.WS_OVERLAPPEDWINDOW,
                                          0, 0, 320, 200, 0, 0, 0, None)
            with self.assertRaises(ObsError) as duplicate:
                inspect_window(identity)
            self.assertEqual(duplicate.exception.result()["reason"], "WINDOW_AMBIGUOUS")
            win32gui.DestroyWindow(second)
            second = None
            win32gui.ShowWindow(first, win32con.SW_MINIMIZE)
            with self.assertRaises(ObsError) as minimized:
                inspect_window(identity)
            self.assertEqual(minimized.exception.result()["reason"], "WINDOW_NOT_VISIBLE")
            win32gui.ShowWindow(first, win32con.SW_SHOWNOACTIVATE)
            win32gui.SetWindowText(first, title + " changed")
            with self.assertRaises(ObsError) as renamed:
                inspect_window(identity)
            self.assertEqual(renamed.exception.result()["reason"], "WINDOW_TITLE_NOT_FOUND")
            self.assertEqual(inspect_window(identity.model_copy(update={"title": title + " changed"})),
                             snapshot)
            bound = {"hwnd": snapshot["hwnd"], "pid": snapshot["pid"], "created": snapshot["created"],
                     "class_name": "Static", "executable": sys._base_executable}
            followed = confirm_bound_window(bound)
            self.assertEqual(followed["title"], title + " changed")
            self.assertEqual({key: followed[key] for key in ("hwnd", "pid", "created")}, snapshot)
            replaced = dict(bound, pid=snapshot["pid"] + 1)
            with self.assertRaises(ObsError) as mismatch:
                confirm_bound_window(replaced)
            self.assertEqual(mismatch.exception.result()["reason"], "WINDOW_IDENTITY_MISMATCH")
            win32gui.DestroyWindow(first)
            first = None
            with self.assertRaises(ObsError) as gone:
                confirm_bound_window(bound)
            self.assertEqual(gone.exception.result()["reason"], "WINDOW_TITLE_NOT_FOUND")
        finally:
            if second:
                win32gui.DestroyWindow(second)
            if first:
                win32gui.DestroyWindow(first)
