import asyncio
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

    async def test_window_stays_open_and_repeat_grant_is_limited_T05_T23(self):
        state = {"target_id": "synthetic", "window": {"hwnd": 4, "pid": 8, "created": "born"}}
        args = {"target_id": "synthetic", "duration_seconds": 5}
        opened = asyncio.Event()
        release = asyncio.Event()

        async def wait_for_release(payload):
            opened.set()
            await release.wait()
            return b"APPROVED\n", None

        process = Mock(returncode=None, wait=AsyncMock(), communicate=AsyncMock(side_effect=wait_for_release))
        consent = Consent()
        with patch("secure_obs_mcp.consent.asyncio.create_subprocess_exec", return_value=process):
            pending = asyncio.create_task(consent.request(
                "obs_record_start", args, state, label="Synthetic", destination="private-destination"))
            await asyncio.wait_for(opened.wait(), 1)
            pending.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await pending
            process.kill.assert_not_called()
            process.returncode = 0
            release.set()
            await asyncio.wait_for(consent._dialog, 1)
            held = await consent.request(
                "obs_record_start", args, state, label="Synthetic", destination="private-destination")
            held.consume("obs_record_start", args, state)
            self.assertEqual(process.communicate.await_count, 1)
            payload = json.loads(process.communicate.await_args.args[0])
            self.assertTrue(payload["repeat"])
            self.assertIn("stays open until you choose", payload["text"])
            self.assertNotIn("expires within", payload["text"])

        session = Mock(returncode=0, communicate=AsyncMock(return_value=(b"SESSION\n", None)))
        other = {"target_id": "synthetic", "window": {"hwnd": 9, "pid": 8, "created": "born"}}
        with patch("secure_obs_mcp.consent.asyncio.create_subprocess_exec", return_value=session) as spawn:
            consent = Consent()
            first = await consent.request(
                "obs_record_start", args, state, label="Synthetic", destination="private-destination")
            first.consume("obs_record_start", args, state)
            follow = await consent.request("obs_screenshot", {"target_id": "synthetic"}, state,
                                           label="Synthetic", destination="private-destination")
            follow.consume("obs_screenshot", {"target_id": "synthetic"}, state)
            self.assertEqual(spawn.call_count, 1)
            await consent.request("obs_select_target", {"target_id": "synthetic"}, state,
                                  label="Synthetic", destination="private-destination")
            self.assertEqual(spawn.call_count, 2)
            self.assertFalse(json.loads(session.communicate.await_args.args[0])["repeat"])
            await consent.request("obs_record_start", args, other, label="Synthetic",
                                  destination="private-destination")
            self.assertEqual(spawn.call_count, 3)
        with patch("secure_obs_mcp.consent.REPEAT_USES", 1), patch(
                "secure_obs_mcp.consent.asyncio.create_subprocess_exec", return_value=session) as limited:
            consent = Consent()
            await consent.request("obs_record_start", args, state, label="Synthetic",
                                  destination="private-destination")
            await consent.request("obs_screenshot", {"target_id": "synthetic"}, state,
                                  label="Synthetic", destination="private-destination")
            self.assertEqual(limited.call_count, 2)
