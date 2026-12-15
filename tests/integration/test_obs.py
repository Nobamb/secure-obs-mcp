from importlib.metadata import version
import unittest
from unittest.mock import patch

from secure_obs_mcp.application import Application
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.obs_client import ObsClient
from secure_obs_mcp.policy import RpcPolicy

from integration.fake_obs import FakeObs


class ObsTests(unittest.IsolatedAsyncioTestCase):
    async def test_status_and_fixed_subscriptions_T01(self):
        async with FakeObs() as peer:
            app = Application(None)
            app.obs.password = lambda: peer.password
            with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial):
                result = await app.status()
                self.assertTrue(result["connected"])
                self.assertEqual(result["obs_version"], "33.0.3")
                self.assertFalse(result["policy_ready"])
                self.assertEqual(result["setup_code"], "TARGET_NOT_ALLOWED")
                self.assertEqual(peer.identifies[0]["eventSubscriptions"], 64)
                await app.close()
                app.obs.password = lambda: "wrong"
                unavailable = await app.status()
                self.assertEqual(unavailable["code"], "AUTH_FAILED")
                self.assertFalse(unavailable["connected"])
                self.assertEqual(unavailable["server_version"], version("secure-obs-mcp"))
                await app.close()

    async def test_authentication_disabled_and_wrong_T02(self):
        for enabled, password, code in [(False, "synthetic-password", "AUTH_REQUIRED"),
                                        (True, "wrong", "AUTH_FAILED")]:
            async with FakeObs() as peer:
                peer.authenticate = enabled
                client = ObsClient(RpcPolicy(None), lambda: password)
                with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial):
                    with self.assertRaises(ObsError) as caught:
                        await client.connect()
                    self.assertEqual(caught.exception.code, code)
                    self.assertEqual(peer.calls, [])
                    await client.close()

    async def test_mismatched_id_and_missing_capability_T01_T04(self):
        for mismatch in [True, False]:
            async with FakeObs() as peer:
                peer.wrong_id = mismatch
                if not mismatch:
                    peer.available = ["GetVersion"]
                client = ObsClient(RpcPolicy(None), lambda: peer.password)
                with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial):
                    with self.assertRaises(ObsError):
                        await client.connect()
                    self.assertEqual([x[0] for x in peer.calls], ["GetVersion"])
                    await client.close()

    async def test_disallowed_rpc_zero_wire_T04(self):
        async with FakeObs() as peer:
            client = ObsClient(RpcPolicy(None), lambda: peer.password)
            with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial):
                await client.connect()
                for name, data in [("StartStream", {}), ("RequestBatch", {}),
                                   ("GetRecordStatus", {"path": "private"}), ("StartRecord", {})]:
                    with self.assertRaises(ObsError):
                        await client.request(name, data)
                self.assertEqual([x[0] for x in peer.calls], ["GetVersion"])
                await client.close()
