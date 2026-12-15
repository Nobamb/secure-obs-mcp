from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import Mock, patch

from secure_obs_mcp.admin import main
from secure_obs_mcp.config import Config, load_config
from secure_obs_mcp.enrollment import render_config, verify_enrollment, verify_rebinding
from secure_obs_mcp.errors import ObsError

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

    def test_rebind_cli_requires_local_confirmation_and_preserves_input_T06(self):
        config = enrolled_config()
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "original.toml"
            output = Path(folder) / "rebound.toml"
            original.write_text(render_config(config), encoding="utf-8")
            args = ["admin", "rebind-window", "--config", str(original), "--target-id", "test",
                    "--output", str(output)]
            with (patch("sys.argv", args), patch("sys.stdin.isatty", return_value=True),
                  patch("secure_obs_mcp.enrollment.verify_rebinding", return_value=config) as verify,
                  patch("builtins.input", return_value="no") as consent,
                  patch("builtins.print")):
                with self.assertRaises(SystemExit):
                    main()
                self.assertFalse(output.exists())
                consent.return_value = "REBIND"
                main()
                verify.assert_awaited_with(config, "test")
                self.assertEqual(load_config(output), config)
                output.write_text("keep", encoding="utf-8")
                with self.assertRaises(SystemExit):
                    main()
                self.assertEqual(output.read_text(encoding="utf-8"), "keep")
                self.assertEqual(load_config(original), config)


class EnrollmentIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_rebind_refreshes_only_title_and_selector_T06_T19_T24(self):
        config = enrolled_config()
        original = config.targets[0]
        title = "Editor: Scene #3A \U0001f3ae"
        selector = "Editor#3A Scene #223A \U0001f3ae:TestClass:test.exe"
        async with FakeObs() as peer:
            target_responses(peer)
            peer.responses["GetInputSettings"]["inputSettings"]["window"] = selector
            with (patch("secure_obs_mcp.obs_client.open_loopback", peer.dial),
                  patch("secure_obs_mcp.enrollment.read_password", return_value=peer.password),
                  patch("secure_obs_mcp.enrollment.Storage", return_value=Mock()),
                  patch("secure_obs_mcp.targets.inspect_window", return_value={"hwnd": 1}) as inspect):
                rebound = await verify_rebinding(config, "test")
            expected = config.model_dump()
            expected["targets"][0]["window"]["title"] = title
            expected["targets"][0]["input_settings"]["window"] = selector
            self.assertEqual(rebound.model_dump(), expected)
            self.assertEqual(original.window.title, "Synthetic")
            inspect.assert_called_once_with(rebound.targets[0].window)
            self.assertEqual(Config.model_validate(tomllib.loads(render_config(rebound))), rebound)
            self.assertTrue(all(name.startswith("Get") for name, _ in peer.calls))

    async def test_rebind_rejects_different_identity_settings_or_unverified_windows_T06_T19_T24(self):
        config = enrolled_config()
        selector = "Renamed:TestClass:test.exe"
        async with FakeObs() as peer:
            with (patch("secure_obs_mcp.obs_client.open_loopback", peer.dial),
                  patch("secure_obs_mcp.enrollment.read_password", return_value=peer.password),
                  patch("secure_obs_mcp.enrollment.Storage", return_value=Mock()),
                  patch("secure_obs_mcp.targets.inspect_window") as inspect):
                for settings, reason in (
                    ({"window": "Renamed:DifferentClass:test.exe"}, "SOURCE_WINDOW_MISMATCH"),
                    ({"window": "Renamed:TestClass:other.exe"}, "SOURCE_WINDOW_MISMATCH"),
                    ({"window": selector, "capture_audio": True}, "AUDIO_POLICY_MISMATCH"),
                    ({"window": selector, "priority": 2}, "SOURCE_SETTINGS_MISMATCH"),
                    ({"window": selector, "priority": True}, "SOURCE_SETTINGS_MISMATCH"),
                ):
                    with self.subTest(settings=settings):
                        target_responses(peer)
                        peer.responses["GetInputSettings"]["inputSettings"].update(settings)
                        with self.assertRaises(ObsError) as failed:
                            await verify_rebinding(config, "test")
                        self.assertEqual(failed.exception.result()["reason"], reason)
                        inspect.assert_not_called()
                target_responses(peer)
                peer.responses["GetInputSettings"]["inputSettings"]["window"] = selector
                for reason in ("WINDOW_AMBIGUOUS", "WINDOW_IDENTITY_MISMATCH", "WINDOW_NOT_VISIBLE"):
                    with self.subTest(reason=reason):
                        inspect.side_effect = ObsError("TARGET_CHANGED", reason=reason)
                        with self.assertRaises(ObsError) as failed:
                            await verify_rebinding(config, "test")
                        self.assertEqual(failed.exception.result()["reason"], reason)
            self.assertTrue(all(name.startswith("Get") for name, _ in peer.calls))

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
