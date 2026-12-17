import asyncio
from contextlib import asynccontextmanager
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from secure_obs_mcp.consent import Approval, Consent, binding
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.obs_client import ObsClient
from secure_obs_mcp.policy import RpcPolicy
from secure_obs_mcp.recorder import Recorder

from integration.fake_obs import FakeObs
from integration.test_targets import enrolled_config


class MemoryResults:
    def __init__(self):
        self.entries = {}

    def get(self, session_id):
        return self.entries.get(session_id)

    def put(self, result):
        self.entries[result["session_id"]] = result


@asynccontextmanager
async def recording_rig(*, late_event=False, missing_event=False):
    async with FakeObs() as peer:
        config = enrolled_config()
        obs = ObsClient(RpcPolicy(config), lambda: peer.password)
        state = {"generation": 1, "target_id": "test", "window": {"hwnd": 1}}
        targets = Mock(outputs=AsyncMock(), verify=AsyncMock(return_value=state))
        profile = Mock(verify=AsyncMock())
        storage = Mock(snapshot_recordings=Mock(return_value=set()), free_bytes=Mock(return_value=2**32),
                       finalize_mkv=AsyncMock(return_value=("recordings/synthetic.mkv", 123)))
        now = [100.0]
        results = MemoryResults()
        recorder = Recorder(config, obs, targets, storage, profile, results, clock=lambda: now[0])

        async def start(socket, data):
            peer.active = True
            if not missing_event:
                if late_event:
                    async def later():
                        await asyncio.sleep(0.02)
                        await peer.event(socket, "STARTED")
                    asyncio.create_task(later())
                else:
                    await peer.event(socket, "STARTED")
            return {}

        async def stop(socket, data):
            peer.active = False
            path = "D:\\SyntheticCaptures\\recordings\\synthetic.mkv"
            await peer.event(socket, "STOPPED", path)
            return {"outputPath": path}

        async def pause(socket, data):
            peer.paused = True
            await peer.event(socket, "PAUSED")
            return {}

        async def resume(socket, data):
            peer.paused = False
            await peer.event(socket, "RESUMED")
            return {}

        peer.responses.update(StartRecord=start, StopRecord=stop, PauseRecord=pause, ResumeRecord=resume)
        with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial):
            await obs.connect()
            args = {"target_id": "test", "duration_seconds": 10}
            token = Approval(binding("obs_record_start", args, state), time.monotonic() + 10)
            try:
                yield recorder, peer, now, args, token, state
            finally:
                await recorder.close()
                await obs.close()


class RecorderTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_target_id_with_replacement_window_cannot_capture_or_resume_T11_T19(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            started = await recorder.start(recorder.config.targets[0], args, token, state)
            session_id = started["session_id"]
            await recorder.pause(session_id)
            recorder.capture_allowed(args["target_id"], True, state)
            replacement = {**state, "window": {"hwnd": 2}}
            recorder.targets.verify.return_value = replacement
            with self.assertRaises(ObsError) as capture:
                recorder.capture_allowed(args["target_id"], True, replacement)
            with self.assertRaises(ObsError) as resume:
                await recorder.pause(session_id, resume=True)
            self.assertEqual(capture.exception.result()["reason"], "TARGET_STATE_CHANGED")
            self.assertEqual(resume.exception.result()["reason"], "TARGET_STATE_CHANGED")
            self.assertNotIn("ResumeRecord", [name for name, _ in peer.calls])
            await recorder._check_safety(recorder.current)
            self.assertEqual(recorder.status(session_id)["end_reason"], "SAFETY_CHANGE")
            self.assertFalse(peer.active)

    async def test_shutdown_drains_pending_start_then_stops_owned_recording_T14(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            received = asyncio.Event()
            release = asyncio.Event()

            async def delayed_start(socket, data):
                received.set()
                await release.wait()
                peer.active = True
                await peer.event(socket, "STARTED")
                return {}

            peer.responses["StartRecord"] = delayed_start
            starting = asyncio.create_task(recorder.start(recorder.config.targets[0], args, token, state))
            await asyncio.wait_for(received.wait(), 1)
            closing = asyncio.create_task(recorder.close())
            await asyncio.sleep(0.02)
            release.set()
            result = await starting
            await closing
            self.assertFalse(peer.active)
            self.assertEqual(sum(r == "StopRecord" for r, _ in peer.calls), 1)
            self.assertEqual(recorder.status(result["session_id"])["end_reason"], "SERVER_SHUTDOWN")

    async def test_approval_process_does_not_block_watchdog_T23(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            started = await recorder.start(recorder.config.targets[0], args, token, state)
            opened = asyncio.Event()
            process = Mock(returncode=None, wait=AsyncMock())

            async def wait_for_cancel(payload):
                opened.set()
                await asyncio.Future()

            process.communicate = AsyncMock(side_effect=wait_for_cancel)
            consent = Consent()
            with patch("secure_obs_mcp.consent.asyncio.create_subprocess_exec", return_value=process):
                pending = asyncio.create_task(consent.request("obs_screenshot", {"target_id": "test"},
                    state, label="Synthetic", destination="synthetic-local-root"))
                try:
                    await asyncio.wait_for(opened.wait(), 1)
                    now[0] = 110
                    await recorder.tick()
                    await asyncio.sleep(0.05)
                    self.assertEqual(recorder.status(started["session_id"])["end_reason"], "TIME_LIMIT")
                    process.kill.assert_not_called()
                finally:
                    pending.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await pending
                    await consent.aclose()
            process.kill.assert_called_once()
            process.wait.assert_awaited_once()
            self.assertFalse(any(r == "GetSourceScreenshot" for r, _ in peer.calls))

    async def test_cancelled_caller_after_start_send_keeps_ownership_tracking_T14(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            received = asyncio.Event()
            release = asyncio.Event()

            async def delayed_start(socket, data):
                received.set()
                await release.wait()
                peer.active = True
                await peer.event(socket, "STARTED")
                return {}

            peer.responses["StartRecord"] = delayed_start
            pending = asyncio.create_task(recorder.start(recorder.config.targets[0], args, token, state))
            await asyncio.wait_for(received.wait(), 1)
            pending.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await pending
            release.set()
            await asyncio.sleep(0.05)
            self.assertTrue(recorder.current.owned)
            now[0] = 110
            await recorder.tick()
            await asyncio.sleep(0.05)
            self.assertEqual(recorder.status(recorder.current.id)["end_reason"], "TIME_LIMIT")
            self.assertEqual(sum(r == "StartRecord" for r, _ in peer.calls), 1)

    async def test_contradictory_stop_paths_are_persisted_failure_T26(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            started = await recorder.start(recorder.config.targets[0], args, token, state)

            async def conflicting_paths(socket, data):
                peer.active = False
                await peer.event(socket, "STOPPED", "D:\\SyntheticCaptures\\recordings\\one.mkv")
                return {"outputPath": "D:\\SyntheticCaptures\\recordings\\other.mkv"}

            peer.responses["StopRecord"] = conflicting_paths
            result = await recorder.stop(started["session_id"])
            self.assertEqual(result["code"], "FILE_NOT_FINALIZED")
            self.assertNotIn("relative_path", result)
            self.assertEqual(recorder.status(started["session_id"]), result)
            recorder.storage.finalize_mkv.assert_not_awaited()

    async def test_stop_event_can_replace_lost_response_without_retry_T14_T21(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            started = await recorder.start(recorder.config.targets[0], args, token, state)

            async def event_only(socket, data):
                peer.active = False
                await peer.event(socket, "STOPPED", "D:\\SyntheticCaptures\\recordings\\synthetic.mkv")
                return None

            peer.responses["StopRecord"] = event_only
            with patch("secure_obs_mcp.obs_client.RPC_TIMEOUT", 0.05):
                result = await recorder.stop(started["session_id"])
            self.assertEqual(result["state"], "FINISHED")
            self.assertTrue(result["ok"])
            self.assertTrue(recorder.obs.connected)
            self.assertEqual(sum(r == "StopRecord" for r, _ in peer.calls), 1)

    async def test_pause_waits_for_transition_after_response_T11(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            started = await recorder.start(recorder.config.targets[0], args, token, state)

            async def pause_before_event(socket, data):
                async def pause_later():
                    await asyncio.sleep(0.03)
                    peer.paused = True
                    await peer.event(socket, "PAUSED")

                asyncio.create_task(pause_later())
                return {}

            peer.responses["PauseRecord"] = pause_before_event
            paused = await recorder.pause(started["session_id"])
            self.assertEqual(paused["state"], "PAUSED")
            resumed = await recorder.pause(started["session_id"], resume=True)
            self.assertEqual(resumed["state"], "RECORDING")
            self.assertEqual(resumed["deadline_utc"], started["deadline_utc"])

    async def test_unsupported_pause_preserves_watchdog_T11_T21(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            started = await recorder.start(recorder.config.targets[0], args, token, state)
            session_id = started["session_id"]
            peer.responses["PauseRecord"] = {}

            with patch("secure_obs_mcp.recorder.PAUSE_EVENT_TIMEOUT", 0.01):
                paused = await recorder.pause(session_id)

            self.assertEqual(paused["code"], "UNSUPPORTED_RPC")
            self.assertEqual(recorder.status(session_id)["state"], "RECORDING")
            self.assertEqual(recorder.status(session_id)["deadline_utc"], started["deadline_utc"])
            now[0] += 10
            await recorder.tick()
            while recorder.tasks:
                await asyncio.gather(*recorder.tasks)
            self.assertEqual(recorder.status(session_id)["end_reason"], "TIME_LIMIT")
            self.assertEqual(sum(name == "StopRecord" for name, _ in peer.calls), 1)

    async def test_stop_waits_for_event_and_inactive_output_T21(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            started = await recorder.start(recorder.config.targets[0], args, token, state)
            output_path = "D:\\SyntheticCaptures\\recordings\\synthetic.mkv"
            status_values = []
            finish_task = None

            async def acknowledge_stop(socket, data):
                nonlocal finish_task

                async def frontend_stopped():
                    await asyncio.sleep(0.02)
                    peer.active = False
                    await peer.event(socket, "STOPPED", output_path)

                finish_task = asyncio.create_task(frontend_stopped())
                return {"outputPath": output_path}

            async def output_status(socket, data):
                active = not status_values
                status_values.append((recorder.current.stopped.is_set(), active))
                return {"outputActive": active}

            peer.responses.update(StopRecord=acknowledge_stop, GetRecordStatus=output_status)
            result = await recorder.stop(started["session_id"])
            await finish_task
            self.assertEqual(result["state"], "FINISHED")
            self.assertEqual(status_values, [(True, True), (True, False)])
            self.assertEqual(sum(r == "StopRecord" for r, _ in peer.calls), 1)
            recorder.storage.finalize_mkv.assert_awaited_once()

    async def test_unconfirmed_stop_never_finalizes_file_T14_T21(self):
        for failure in ("missing_event", "active_output", "replacement"):
            with self.subTest(failure=failure):
                async with recording_rig() as (recorder, peer, now, args, token, state):
                    started = await recorder.start(recorder.config.targets[0], args, token, state)
                    output_path = "D:\\SyntheticCaptures\\recordings\\synthetic.mkv"

                    async def acknowledge_stop(socket, data):
                        if failure != "missing_event":
                            peer.active = False
                            await peer.event(socket, "STOPPED", output_path)
                        return {"outputPath": output_path}

                    async def output_status(socket, data):
                        if failure == "replacement":
                            peer.active = True
                            await peer.event(socket, "STARTED")
                        return {"outputActive": failure == "active_output"}

                    peer.responses.update(StopRecord=acknowledge_stop, GetRecordStatus=output_status)
                    with (patch("secure_obs_mcp.recorder.STOP_EVENT_TIMEOUT", 0.05),
                          patch("secure_obs_mcp.recorder.STOP_STATUS_TIMEOUT", 0.1)):
                        result = await recorder.stop(started["session_id"])
                    self.assertEqual(result["code"], "STATE_UNKNOWN")
                    recorder.storage.finalize_mkv.assert_not_awaited()
                    self.assertEqual(sum(r == "StopRecord" for r, _ in peer.calls), 1)

    async def test_both_start_event_orders_and_idempotent_stop_T10_T11_T21(self):
        for late in (False, True):
            async with recording_rig(late_event=late) as (recorder, peer, now, args, token, state):
                started = await recorder.start(recorder.config.targets[0], args, token, state)
                self.assertEqual(started["state"], "RECORDING")
                sid = started["session_id"]
                deadline = started["deadline_utc"]
                paused = await recorder.pause(sid)
                self.assertEqual(paused["state"], "PAUSED")
                resumed = await recorder.pause(sid, resume=True)
                self.assertEqual(resumed["deadline_utc"], deadline)
                stopped, concurrent = await asyncio.gather(recorder.stop(sid), recorder.stop(sid))
                self.assertTrue(stopped["ok"])
                self.assertEqual(stopped["relative_path"], "recordings/synthetic.mkv")
                self.assertFalse(stopped["playback_verified"])
                self.assertEqual(recorder.status(sid), stopped)
                self.assertEqual(await recorder.stop(sid), stopped)
                self.assertEqual(sum(r == "StopRecord" for r, _ in peer.calls), 1)

    async def test_disconnect_never_controls_manual_replacement_T14_T22(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            started = await recorder.start(recorder.config.targets[0], args, token, state)
            sid = started["session_id"]
            await recorder.obs.close()
            peer.active = True  # A new manual recording while disconnected.
            await recorder.obs.connect()
            self.assertEqual((await recorder.stop(sid))["code"], "STATE_UNKNOWN")
            for resume in (False, True):
                with self.assertRaises(ObsError):
                    await recorder.pause(sid, resume=resume)
            now[0] += 1000
            await recorder.tick()
            self.assertFalse(any(r in {"StopRecord", "PauseRecord", "ResumeRecord"} for r, _ in peer.calls))

    async def test_watchdog_deadline_counts_pause_and_coalesces_T13_T23(self):
        async with recording_rig() as (recorder, peer, now, args, token, state):
            started = await recorder.start(recorder.config.targets[0], args, token, state)
            sid = started["session_id"]
            await recorder.pause(sid)
            now[0] = 110
            await recorder.tick()
            await asyncio.sleep(0.05)
            result = recorder.status(sid)
            self.assertEqual(result["end_reason"], "TIME_LIMIT")
            self.assertEqual(await recorder.stop(sid), result)
            self.assertEqual(sum(r == "StopRecord" for r, _ in peer.calls), 1)

    async def test_size_and_disk_limit_T13(self):
        for reason in ("SIZE_LIMIT", "DISK_LOW"):
            async with recording_rig() as (recorder, peer, now, args, token, state):
                started = await recorder.start(recorder.config.targets[0], args, token, state)
                if reason == "SIZE_LIMIT":
                    peer.output_bytes = 2**31
                else:
                    recorder.storage.free_bytes.return_value = 2**30
                await recorder._check_safety(recorder.current)
                self.assertEqual(recorder.status(started["session_id"])["end_reason"], reason)
                self.assertEqual(sum(r == "StopRecord" for r, _ in peer.calls), 1)

    async def test_missing_event_never_grants_ownership_T11_T14(self):
        async with recording_rig(missing_event=True) as (recorder, peer, now, args, token, state):
            result = await recorder.start(recorder.config.targets[0], args, token, state)
            self.assertEqual(result["code"], "STATE_UNKNOWN")
            self.assertEqual((await recorder.stop(result["session_id"]))["code"], "STATE_UNKNOWN")
            self.assertFalse(any(r == "StopRecord" for r, _ in peer.calls))
