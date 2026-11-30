"""O: installed MCP stdio + authenticated fake OBS + actual Windows storage."""

import asyncio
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
                    path = root / "recordings" / "synthetic.mkv"
                    path.write_bytes(b"\x1a\x45\xdf\xa3matroska-synthetic-not-playable")
                    await peer.event(socket, "STOPPED", str(path))
                    return {"outputPath": str(path)}

                peer.responses.update(GetProfileParameter=profile, StartRecord=start, StopRecord=stop)
                bootstrap = textwrap.dedent(f"""
                    import time
                    import secure_obs_mcp.obs_client as transport
                    import secure_obs_mcp.application as application
                    import secure_obs_mcp.targets as targets
                    from secure_obs_mcp.consent import Consent, Approval, binding
                    from secure_obs_mcp.server import run
                    async def dial(*, png):
                        return await transport.NoRedirectConnect(
                            'ws://127.0.0.1:{peer.port}', proxy=None, compression=None,
                            subprotocols=['obswebsocket.json'], max_size=(44 if png else 1)*1024**2)
                    async def synthetic_approval(self, operation, arguments, state, **kwargs):
                        return Approval(binding(operation, arguments, state), time.monotonic()+30)
                    transport.open_loopback = dial
                    application.read_password = lambda: 'synthetic-password'
                    targets.inspect_window = lambda expected: {{'hwnd': 1, 'pid': 2, 'created': 'synthetic'}}
                    Consent.request = synthetic_approval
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
                        self.assertTrue(raw, "MCP child closed unexpectedly")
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

                process = await launch()
                try:
                    await initialize(process)
                    second = await launch()
                    second.stdin.close()
                    await asyncio.wait_for(second.wait(), 10)
                    self.assertEqual(second.returncode, 1)
                    self.assertEqual((await second.stderr.read()).decode().strip(), "BUSY")
                    tools = await rpc(process, 2, "tools/list", {})
                    self.assertEqual(len(tools["tools"]), 9)
                    self.assertTrue((await call(process, 60, "obs_status", {}))["policy_ready"])
                    previous_scene = peer.responses["GetCurrentProgramScene"]
                    peer.responses["GetCurrentProgramScene"] = {"sceneUuid": "other"}
                    self.assertFalse((await call(process, 61, "obs_status", {}))["policy_ready"])
                    peer.responses["GetCurrentProgramScene"] = previous_scene
                    denied = await call(process, 3, "obs_screenshot", {"target_id": "test", "confirmed": True})
                    self.assertEqual(denied["code"], "INVALID_ARGUMENT")
                    self.assertFalse(list((root / "screenshots").iterdir()))
                    captured = await call(process, 4, "obs_screenshot", {"target_id": "test"})
                    self.assertEqual(captured["code"], "SCREENSHOT_SAVED", captured)
                    self.assertGreater(captured["bytes"], 1024**2)
                    self.assertTrue((root / captured["relative_path"]).is_file())
                    started = await call(process, 5, "obs_record_start", {"target_id": "test", "duration_seconds": 1})
                    self.assertEqual(started["state"], "RECORDING", started)
                    sid = started["session_id"]
                    for index in range(30):
                        await asyncio.sleep(0.15)
                        final = await call(process, 10 + index, "obs_record_status", {"session_id": sid})
                        if final.get("state") == "FINISHED":
                            break
                    self.assertEqual(final["end_reason"], "TIME_LIMIT", final)
                    self.assertFalse(final["playback_verified"])
                    self.assertEqual(await call(process, 50, "obs_record_stop", {"session_id": sid}), final)
                    self.assertEqual(sum(r == "StopRecord" for r, _ in peer.calls), 1)
                finally:
                    process.stdin.close()
                    await asyncio.wait_for(process.wait(), 15)
                    stderr = (await process.stderr.read()).decode()
                    self.assertEqual(process.returncode, 0, stderr)
                call_count = len(peer.calls)
                process = await launch()
                try:
                    await initialize(process)
                    self.assertEqual(await call(process, 2, "obs_record_status", {"session_id": sid}), final)
                    self.assertEqual(await call(process, 3, "obs_record_stop", {"session_id": sid}), final)
                    self.assertEqual(len(peer.calls), call_count)  # Offline terminal queries.
                finally:
                    process.stdin.close()
                    await asyncio.wait_for(process.wait(), 15)
                    stderr += (await process.stderr.read()).decode()
                output = "".join(messages) + stderr + (root / "logs" / "audit.jsonl").read_text()
                for secret in ("synthetic-password", "C:\\Synthetic", str(root), "imageData", "base64,", "TestClass"):
                    self.assertNotIn(secret, output)
                self.assertEqual(sum(r == "GetSourceScreenshot" for r, _ in peer.calls), 1)
                self.assertEqual([x["eventSubscriptions"] for x in peer.identifies], [64, 0])
