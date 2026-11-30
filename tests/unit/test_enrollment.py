import tomllib
import unittest
from unittest.mock import Mock, patch

from secure_obs_mcp.config import Config
from secure_obs_mcp.enrollment import render_config, verify_enrollment

from integration.test_targets import enrolled_config
from unit.test_config import config_data
from integration.fake_obs import FakeObs
from integration.test_targets import target_responses


class EnrollmentTests(unittest.TestCase):
    def test_secret_free_policy_serialization_preserves_bindings(self):
        for config in (enrolled_config(), Config.model_validate(config_data())):
            text = render_config(config)
            self.assertEqual(Config.model_validate(tomllib.loads(text)), config)
            self.assertNotIn("password", text)


class EnrollmentIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_omitted_audio_option_enrolls_with_silent_source_T06_T20(self):
        async with FakeObs() as peer:
            target_responses(peer)
            del peer.responses["GetInputSettings"]["inputSettings"]["capture_audio"]
            target = enrolled_config().targets[0].model_dump()
            fields = {key: target[key] for key in ("id", "label", "scene", "source", "window")}
            with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial), patch(
                    "secure_obs_mcp.enrollment.read_password", return_value=peer.password), patch(
                    "secure_obs_mcp.enrollment.Storage", return_value=Mock()), patch(
                    "secure_obs_mcp.targets.inspect_window", return_value={"hwnd": 1}):
                result = await verify_enrollment(Config.model_validate(config_data()), fields)
            self.assertNotIn("capture_audio", result.targets[0].input_settings)
            self.assertEqual(Config.model_validate(tomllib.loads(render_config(result))), result)
            self.assertTrue(all(name.startswith("Get") for name, _ in peer.calls))

    async def test_human_named_source_resolves_uuid_without_obs_changes_T06(self):
        async with FakeObs() as peer:
            target_responses(peer)
            target = enrolled_config().targets[0].model_dump()
            fields = {key: target[key] for key in ("id", "label", "scene", "source", "window")}
            with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial), patch(
                    "secure_obs_mcp.enrollment.read_password", return_value=peer.password), patch(
                    "secure_obs_mcp.enrollment.Storage", return_value=Mock()), patch(
                    "secure_obs_mcp.targets.inspect_window", return_value={"hwnd": 1}):
                result = await verify_enrollment(Config.model_validate(config_data()), fields)
            self.assertEqual(result.targets[0].scene_uuid, "scene-1")
            self.assertEqual(result.targets[0].source_uuid, "source-1")
            self.assertTrue(all(name.startswith("Get") for name, _ in peer.calls))
