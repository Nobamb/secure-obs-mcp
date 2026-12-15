import json
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import win32event

from secure_obs_mcp.consent import Approval, Consent, binding, display_text
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.lock import ControllerLock


class ConsentTests(unittest.TestCase):
    def test_bound_single_use_and_expired_T05_T23(self):
        state = {"generation": 1, "window": 10}
        args = {"target_id": "synthetic"}
        token = Approval(binding("capture", args, state), time.monotonic() + 10)
        with self.assertRaises(ObsError) as changed:
            token.consume("capture", args, {"generation": 2})
        self.assertEqual(changed.exception.result()["reason"], "TARGET_STATE_CHANGED")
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


class ApprovalProcessTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_exact_success_from_child_grants_local_approval_T05_T23(self):
        state = {"generation": 1}
        args = {"target_id": "synthetic"}
        for output, exit_code in ((b"APPROVED\n", 0), (b"DENIED\n", 0),
                                  (b"APPROVED\n", 1), (b"APPROVED\nextra", 0)):
            with self.subTest(output=output, exit_code=exit_code):
                process = Mock(returncode=exit_code, communicate=AsyncMock(return_value=(output, None)))
                with patch("secure_obs_mcp.consent.asyncio.create_subprocess_exec", return_value=process) as spawn:
                    if output == b"APPROVED\n" and exit_code == 0:
                        token = await Consent().request("capture", args, state, label="Synthetic",
                            destination="private-destination", window_title="Synthetic\n\x1bWindow")
                        token.consume("capture", args, state)
                        payload = json.loads(process.communicate.await_args.args[0])
                        self.assertIn("Selected window: SyntheticWindow", payload["text"])
                    else:
                        with self.assertRaises(ObsError) as denied:
                            await Consent().request("capture", args, state, label="Synthetic",
                                                    destination="private-destination")
                        self.assertEqual(denied.exception.code, "USER_DENIED")
                self.assertEqual(spawn.call_args.args[1:], ("-I", "-m", "secure_obs_mcp.approval_ui"))
                self.assertNotIn("private-destination", spawn.call_args.args)
