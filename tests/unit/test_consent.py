import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import win32event

from secure_obs_mcp.consent import Approval, binding, display_text
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.lock import ControllerLock


class ConsentTests(unittest.TestCase):
    def test_bound_single_use_and_expired_T05_T23(self):
        state = {"generation": 1, "window": 10}
        args = {"target_id": "synthetic"}
        token = Approval(binding("capture", args, state), time.monotonic() + 10)
        with self.assertRaises(ObsError):
            token.consume("capture", args, {"generation": 2})
        token.consume("capture", args, state)
        with self.assertRaises(ObsError):
            token.consume("capture", args, state)
        token = Approval(binding("capture", args, state), time.monotonic() - 1)
        with self.assertRaises(ObsError):
            token.consume("capture", args, state)
        token = Approval(binding("capture", args, state), time.monotonic() + 10)
        token.cancelled.set()
        with self.assertRaises(ObsError):
            token.consume("capture", args, state)
        self.assertEqual(display_text("text\n\x1bcontrol"), "textcontrol")

    def test_two_controllers_T15(self):
        name = "Local\\SecureObsMcp-Test-" + uuid4().hex
        create_mutex = win32event.CreateMutex
        with patch.object(win32event, "CreateMutex",
                          side_effect=lambda attrs, owner, _: create_mutex(attrs, owner, name)):
            first, second = ControllerLock(), ControllerLock()
            try:
                first.acquire()
                with self.assertRaises(ObsError) as error:
                    second.acquire()
                self.assertEqual(error.exception.code, "BUSY")
                first.close()
                second.acquire()
            finally:
                second.close()
                first.close()
