"""O: installed MCP stdio + authenticated fake OBS + actual Windows storage."""

import asyncio
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
import tempfile
import textwrap
import unittest

from secure_obs_mcp.output_profile import PROFILE_KEYS

from integration.fake_obs import FakeObs
from integration.test_targets import enrolled_config, target_responses
from mutex_fixture import isolated_mutex_bootstrap
from unit.test_capture import png_uri


class WorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_capture_auto_stop_restart_and_data_minimization_T07_T16_T21(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("screenshots", "recordings", "logs"):
                (root / name).mkdir()
            target = enrolled_config().targets[0]
            config_path = root / "policy.toml"
            # TOML is produced from synthetic values only; no real user config is read.
            config_path.write_text(textwrap.dedent(f"""
                schema_version = 1
                [storage]
                root = {json.dumps(str(root))}
                [policy]
                profile = 'Test'
                scene_collection = 'Test'
                [[targets]]
                id = 'test'
                label = 'Synthetic'
                scene = 'Test Scene'
                scene_uuid = 'scene-1'
                source = 'Test Window'
                source_uuid = 'source-1'
                input_kind = 'window_capture'
                [targets.window]
                title = 'Synthetic'
                class_name = 'TestClass'
                executable = 'C:\\Synthetic\\test.exe'
                [targets.input_settings]
                window = {json.dumps(target.input_settings['window'])}
                priority = 1
                capture_audio = false
            """), encoding="utf-8")
            async with FakeObs() as peer:
                target_responses(peer)
                peer.responses["GetVersion"] = {"obsVersion": "33.0.3", "obsWebSocketVersion": "5.6.3",
                    "rpcVersion": 1, "availableRequests": peer.available}
                peer.responses["GetSourceScreenshot"] = {"imageData": png_uri(1024, 1024, noise=True)}
                peer.responses["GetRecordDirectory"] = {"recordDirectory": str(root / "recordings")}

                async def profile(socket, data):
                    params = data["requestData"]
                    expected = PROFILE_KEYS["33.0.3"][(params["parameterCategory"], params["parameterName"])]
                    return {"parameterValue": str(root / "recordings") if expected == "<recordings>" else expected}

                async def start(socket, data):
                    peer.active = True
                    await peer.event(socket, "STARTED")
                    return {}

                async def stop(socket, data):
                    peer.active = False
                    stop_count = sum(request == "StopRecord" for request, _ in peer.calls)
                    path = root / "recordings" / f"synthetic-{stop_count}.mkv"
                    path.write_bytes(b"\x1a\x45\xdf\xa3matroska-synthetic-not-playable")
                    await peer.event(socket, "STOPPED", str(path))
                    return {"outputPath": str(path)}

                peer.responses.update(GetProfileParameter=profile, StartRecord=start, StopRecord=stop)
                finalizing = root / "finalizing"
                allow_save = root / "allow-save"
                renamed_window = root / "renamed-window"
                released_window = root / "released-window"
                hold_approval = root / "hold-approval"
                approval_open = root / "approval-open"
                bootstrap = isolated_mutex_bootstrap() + textwrap.dedent(f"""
                    import asyncio
                    from pathlib import Path
                    import time
                    import secure_obs_mcp.obs_client as transport
                    import secure_obs_mcp.application as application
                    import secure_obs_mcp.targets as targets
                    from secure_obs_mcp.consent import Consent, Approval, binding
                    from secure_obs_mcp.errors import ObsError
                    from secure_obs_mcp.server import run
                    from secure_obs_mcp.storage import Storage
                    async def dial(*, png):
                        return await transport.NoRedirectConnect(
                            'ws://127.0.0.1:{peer.port}', proxy=None, compression=None,
                            subprotocols=['obswebsocket.json'], max_size=(44 if png else 1)*1024**2)
                    async def synthetic_approval(self, operation, arguments, state, **kwargs):
                        hold = Path({str(hold_approval)!r})
                        if hold.exists():
                            Path({str(approval_open)!r}).touch()
                            async with asyncio.timeout(10):
                                while hold.exists():
                                    await asyncio.sleep(0.05)
                        return Approval(binding(operation, arguments, state), time.monotonic()+30)
                    def synthetic_window(expected):
                        if Path({str(renamed_window)!r}).exists() and expected.title == 'Synthetic':
                            raise ObsError('TARGET_CHANGED', reason='WINDOW_TITLE_NOT_FOUND')
                        hwnd = 3 if expected.title == 'private-replacement' else 1
                        return {{'hwnd': hwnd, 'pid': 2, 'created': 'synthetic'}}
                    def synthetic_confirm(bound):
                        if Path({str(released_window)!r}).exists():
                            raise ObsError('TARGET_CHANGED', reason='WINDOW_TITLE_NOT_FOUND')
                        if (bound.get('hwnd'), bound.get('pid'), bound.get('created')) != (1, 2, 'synthetic'):
                            raise ObsError('TARGET_CHANGED', reason='WINDOW_IDENTITY_MISMATCH')
                        return {{'hwnd': 1, 'pid': 2, 'created': 'synthetic', 'title': 'live-title'}}
                    finalize_mkv = Storage.finalize_mkv
                    async def wait_for_save(self, path, before):
                        if Path(path).name == 'synthetic-1.mkv':
                            Path({str(finalizing)!r}).touch()
                            async with asyncio.timeout(10):
                                while not Path({str(allow_save)!r}).exists():
                                    await asyncio.sleep(0.05)
                        return await finalize_mkv(self, path, before)
                    transport.open_loopback = dial
                    application.read_password = lambda: 'synthetic-password'
                    targets.inspect_window = synthetic_window
                    targets.confirm_bound_window = synthetic_confirm
                    Consent.request = synthetic_approval
                    Storage.finalize_mkv = wait_for_save
                    run()
                """)

                async def launch():
                    return await asyncio.create_subprocess_exec(sys.executable, "-I", "-c", bootstrap,
                        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                        env={**os.environ, "SECURE_OBS_MCP_CONFIG": str(config_path)})

                messages = []

                async def rpc(process, identifier, method, params=None):
                    message = {"jsonrpc": "2.0", "method": method}
                    if identifier is not None:
                        message["id"] = identifier
                    if params is not None:
                        message["params"] = params
                    process.stdin.write((json.dumps(message) + "\n").encode())
                    await process.stdin.drain()
                    if identifier is None:
                        return
                    while True:
                        raw = await asyncio.wait_for(process.stdout.readline(), 15)
                        if not raw:
                            stderr = (await process.stderr.read()).decode()
                            self.fail(f"MCP child closed unexpectedly: {stderr.strip()}")
                        messages.append(raw.decode())
                        response = json.loads(raw)
                        if response.get("id") == identifier:
                            self.assertNotIn("error", response, response)
                            return response["result"]

                async def initialize(process):
                    await rpc(process, 1, "initialize", {"protocolVersion": "2025-11-25",
                        "capabilities": {}, "clientInfo": {"name": "synthetic-test", "version": "1"}})
                    await rpc(process, None, "notifications/initialized")

                async def call(process, identifier, name, arguments):
                    result = await rpc(process, identifier, "tools/call", {"name": name, "arguments": arguments})
                    return result.get("structuredContent") or json.loads(result["content"][0]["text"])

                async def close(process):
                    process.stdin.close()
                    await asyncio.wait_for(process.wait(), 15)
                    return (await process.stderr.read()).decode()

                process = await launch()
                second = None
                try:
                    await initialize(process)
                    second = await launch()
                    await initialize(second)
                    self.assertEqual(len((await rpc(second, 2, "tools/list", {}))["tools"]), 9)
                    self.assertTrue((await call(second, 3, "obs_list_targets", {}))["ok"])
                    self.assertFalse(peer.calls)
                    self.assertTrue((await call(second, 4, "obs_status", {}))["connected"])
                    missing = await call(second, 9, "obs_record_status", {"session_id": "0" * 32})
                    self.assertEqual(missing["code"], "SESSION_NOT_FOUND")
                    tools = await rpc(process, 2, "tools/list", {})
                    self.assertEqual(len(tools["tools"]), 9)
                    ready = await call(process, 60, "obs_status", {})
                    self.assertTrue(ready["policy_ready"])
                    self.assertEqual(ready["server_version"], version("secure-obs-mcp"))
                    self.assertNotIn("setup_code", ready)
                    previous_scene = peer.responses["GetCurrentProgramScene"]
                    registered_collection = peer.responses["GetSceneCollectionList"]
                    peer.responses["GetCurrentProgramScene"] = {"sceneUuid": "other"}
                    status = await call(process, 61, "obs_status", {})
                    self.assertFalse(status["policy_ready"])
                    self.assertEqual(status["setup_reason"], "PROGRAM_SCENE_MISMATCH")
                    self.assertEqual(status["server_version"], ready["server_version"])
                    peer.responses["GetSceneCollectionList"] = {"currentSceneCollectionName": "private-collection"}
                    status = await call(process, 62, "obs_status", {})
                    self.assertEqual(status["setup_reason"], "SCENE_COLLECTION_MISMATCH")
                    peer.responses["GetCurrentProgramScene"] = previous_scene
                    denied = await call(process, 3, "obs_screenshot", {"target_id": "test", "confirmed": True})
                    self.assertEqual(denied["code"], "INVALID_ARGUMENT")
                    self.assertFalse(list((root / "screenshots").iterdir()))
                    renamed_window.touch()
                    status = await rpc(process, 68, "tools/call", {"name": "obs_status", "arguments": {}})
                    self.assertFalse(status["isError"])
                    mismatch = status["structuredContent"]
                    self.assertEqual(mismatch["setup_reason"], "SCENE_COLLECTION_MISMATCH")
                    blocked = await rpc(process, 8, "tools/call",
                                        {"name": "obs_record_start", "arguments": {"target_id": "test"}})
                    self.assertEqual(blocked["structuredContent"]["reason"], "SCENE_COLLECTION_MISMATCH")
                    peer.responses["GetSceneCollectionList"] = registered_collection
                    followed = await call(process, 69, "obs_status", {})
                    self.assertTrue(followed["policy_ready"], followed)
                    self.assertNotIn("setup_code", followed)
                    self.assertNotIn("live-title", json.dumps(followed))
                    released_window.touch()
                    lost = await call(process, 64, "obs_status", {})
                    self.assertEqual((lost["setup_code"], lost["setup_reason"]),
                                     ("TARGET_CHANGED", "WINDOW_TITLE_NOT_FOUND"))
                    denied = await call(process, 9, "obs_record_start", {"target_id": "test"})
                    self.assertEqual((denied["ok"], denied["code"], denied["reason"]),
                                     (False, "TARGET_CHANGED", "WINDOW_TITLE_NOT_FOUND"))
                    self.assertEqual(denied["message"], lost["setup_message"])
                    selected = await call(process, 63, "obs_select_target", {"target_id": "test"})
                    self.assertEqual(selected["reason"], "WINDOW_TITLE_NOT_FOUND")
                    self.assertNotIn("SetCurrentProgramScene", [request for request, _ in peer.calls])
                    self.assertNotIn("StartRecord", [request for request, _ in peer.calls])
                    released_window.unlink()
                    settings = peer.responses["GetInputSettings"]["inputSettings"]
                    settings["window"] = "private-renamed <DX12>:TestClass:test.exe"
                    self.assertTrue((await call(process, 70, "obs_status", {}))["policy_ready"])
                    hold_approval.touch()
                    pending = asyncio.create_task(call(process, 71, "obs_record_start", {"target_id": "test"}))
                    try:
                        async with asyncio.timeout(10):
                            while not approval_open.exists():
                                await asyncio.sleep(0.05)
                        settings["window"] = "private-replacement:TestClass:test.exe"
                    finally:
                        hold_approval.unlink()
                    changed = await pending
                    self.assertEqual(changed["reason"], "TARGET_STATE_CHANGED")
                    self.assertNotIn("StartRecord", [request for request, _ in peer.calls])
                    settings["window"] = "private-renamed <DX12>:TestClass:test.exe"
                    captured = await call(process, 4, "obs_screenshot", {"target_id": "test"})
                    self.assertEqual(captured["code"], "SCREENSHOT_SAVED", captured)
                    self.assertGreater(captured["bytes"], 1024**2)
                    self.assertTrue((root / captured["relative_path"]).is_file())
                    started = await call(process, 5, "obs_record_start", {"target_id": "test", "duration_seconds": 1})
                    self.assertEqual(started["state"], "RECORDING", started)
                    sid = started["session_id"]
                    before_busy = len(peer.calls)
                    self.assertEqual(await call(second, 10, "obs_record_start",
                                                {"target_id": "test", "duration_seconds": 1}),
                                     {"ok": False, "code": "BUSY"})
                    self.assertEqual(len(peer.calls), before_busy)
                    # Let the watchdog finish without polling from the recording client.
                    # Both stdio processes must stay connected through the handoff.
                    try:
                        async with asyncio.timeout(10):
                            while not finalizing.exists():
                                await asyncio.sleep(0.05)
                        status = await call(second, 11, "obs_record_status", {"session_id": sid})
                        self.assertEqual(status, {"ok": False, "code": "BUSY"})
                    finally:
                        allow_save.touch()
                    for index in range(30):
                        await asyncio.sleep(0.15)
                        final = await call(second, 20 + index, "obs_record_status", {"session_id": sid})
                        if final.get("state") == "FINISHED":
                            break
                    self.assertEqual(final["end_reason"], "TIME_LIMIT", final)
                    self.assertFalse(final["playback_verified"])
                    self.assertEqual(await call(process, 50, "obs_record_stop", {"session_id": sid}), final)
                    self.assertEqual(sum(r == "StopRecord" for r, _ in peer.calls), 1)
                    next_recording = await call(second, 51, "obs_record_start",
                                                {"target_id": "test", "duration_seconds": 30})
                    self.assertEqual(next_recording["state"], "RECORDING", next_recording)
                    next_id = next_recording["session_id"]
                    manual = await call(second, 52, "obs_record_stop", {"session_id": next_id})
                    self.assertEqual(manual["end_reason"], "USER_STOP", manual)
                    self.assertEqual(await call(process, 53, "obs_record_status", {"session_id": next_id}),
                                     manual)
                    self.assertEqual(await call(process, 54, "obs_record_status", {"session_id": sid}), final)
                    self.assertTrue(process.returncode is None and second.returncode is None)
                    call_count = len(peer.calls)
                    self.assertEqual(await call(second, 5, "obs_record_status", {"session_id": sid}), final)
                    self.assertEqual(await call(second, 6, "obs_record_stop", {"session_id": sid}), final)
                    self.assertEqual(len(peer.calls), call_count)  # Offline terminal queries.
                finally:
                    stderr = await close(process)
                    if second is not None:
                        second_stderr = await close(second)
                        self.assertEqual(second.returncode, 0, second_stderr)
                        stderr += second_stderr
                    self.assertEqual(process.returncode, 0, stderr)
                audit = (root / "logs" / "audit.jsonl").read_text()
                blocked = [event for event in map(json.loads, audit.splitlines()) if event["code"] == "TARGET_CHANGED"]
                self.assertEqual([event["approved"] for event in blocked], [False, False, False, True])
                for event in blocked:
                    self.assertNotIn("reason", event)
                    self.assertNotIn("message", event)
                output = "".join(messages) + stderr + audit
                for secret in ("synthetic-password", "C:\\Synthetic", str(root), "imageData", "base64,",
                               "TestClass", "Test Window", "Test Scene", "private-collection",
                               "private-renamed", "private-replacement", "live-title"):
                    self.assertNotIn(secret, output)
                self.assertEqual(sum(r == "GetSourceScreenshot" for r, _ in peer.calls), 1)
                self.assertEqual([x["eventSubscriptions"] for x in peer.identifies].count(0), 1)
