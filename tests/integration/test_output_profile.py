from pathlib import Path
import unittest
from unittest.mock import AsyncMock, Mock

from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.output_profile import OutputProfile, PROFILE_KEYS


class ProfileTests(unittest.IsolatedAsyncioTestCase):
    async def test_version_and_missing_key_reject_T20_T26(self):
        storage = Mock(root=Path("D:/Synthetic"))
        obs = Mock(version={"obsVersion": "unknown"})
        obs.request = AsyncMock()
        profile = OutputProfile(obs, storage)
        with self.assertRaises(ObsError):
            await profile.verify()
        obs.request.assert_not_called()
        obs.version = {"obsVersion": "33.0.3"}
        obs.request.side_effect = [{"recordDirectory": "D:\\Synthetic\\recordings"},
                                   {"parameterValue": None}]
        with self.assertRaises(ObsError):
            await profile.verify()
        self.assertNotIn("StartRecord", [call.args[0] for call in obs.request.call_args_list])
        self.assertEqual(len(PROFILE_KEYS["33.0.3"]), 11)
