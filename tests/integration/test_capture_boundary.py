import base64
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from secure_obs_mcp.capture import Capture, MAX_PNG
from secure_obs_mcp.consent import Approval, binding
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.obs_client import ObsClient
from secure_obs_mcp.policy import RpcPolicy

from integration.fake_obs import FakeObs
from integration.test_targets import enrolled_config


class CaptureBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_decoded_and_wire_limits_leave_control_alive_T25(self):
        for wire_limit in (False, True):
            async with FakeObs() as peer:
                config = enrolled_config()
                control = ObsClient(RpcPolicy(config), lambda: peer.password)
                state = {"generation": 1, "target_id": "test"}
                targets = Mock(verify=AsyncMock(return_value=state),
                               outputs=AsyncMock(return_value={"outputActive": False}))
                storage = Mock()
                capture = Capture(control, targets, storage, lambda target, active, state: None)
                if wire_limit:
                    uri = "data:image/png;base64," + "A" * (44 * 1024**2)
                else:
                    uri = "data:image/png;base64," + base64.b64encode(b"x" * (MAX_PNG + 1)).decode()
                peer.responses["GetSourceScreenshot"] = {"imageData": uri}
                args = {"target_id": "test"}
                token = Approval(binding("obs_screenshot", args, state), time.monotonic() + 30)
                with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial):
                    await control.connect()
                    with self.assertRaises(ObsError):
                        await capture.take(config.targets[0], args, token, state)
                    storage.save_png.assert_not_called()
                    self.assertTrue(control.connected)
                    self.assertEqual((await control.request("GetRecordStatus"))["outputActive"], False)
                    self.assertEqual(sum(r == "GetSourceScreenshot" for r, _ in peer.calls), 1)
                    await control.close()

    async def test_expired_approval_sends_no_png_T05_T23(self):
        async with FakeObs() as peer:
            config = enrolled_config()
            control = ObsClient(RpcPolicy(config), lambda: peer.password)
            state = {"generation": 1}
            targets = Mock(verify=AsyncMock(return_value=state),
                           outputs=AsyncMock(return_value={"outputActive": False}))
            storage = Mock()
            capture = Capture(control, targets, storage, lambda target, active, state: None)
            args = {"target_id": "test"}
            token = Approval(binding("obs_screenshot", args, state), time.monotonic() - 1)
            with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial):
                await control.connect()
                with self.assertRaises(ObsError) as error:
                    await capture.take(config.targets[0], args, token, state)
                self.assertEqual(error.exception.code, "APPROVAL_TIMEOUT")
                self.assertEqual([r for r, _ in peer.calls], ["GetVersion"])
                storage.save_png.assert_not_called()
                await control.close()
