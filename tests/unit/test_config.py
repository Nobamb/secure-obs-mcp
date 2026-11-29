import copy
import unittest

from pydantic import ValidationError

from secure_obs_mcp.config import Config, Target
from secure_obs_mcp.errors import ObsError


def config_data() -> dict:
    return {"schema_version": 1, "storage": {"root": "D:\\SyntheticCaptures"},
            "policy": {"profile": "Test", "scene_collection": "Test"}, "targets": []}


class ConfigTests(unittest.TestCase):
    def test_missing_window_audio_option_is_off_T06_T20(self):
        from integration.test_targets import enrolled_config
        target = enrolled_config().targets[0].model_dump()
        del target["input_settings"]["capture_audio"]
        self.assertNotIn("capture_audio", Target.model_validate(target).input_settings)
        for value in (True, 0, "false", None):
            target["input_settings"]["capture_audio"] = value
            with self.subTest(value=value), self.assertRaises(ValidationError):
                Target.model_validate(target)

    def test_title_priority_matches_upstream_T06(self):
        from integration.test_targets import enrolled_config
        target = enrolled_config().targets[0].model_dump()
        for priority in (0, 2, True):
            target["input_settings"]["priority"] = priority
            with self.assertRaises(ValidationError):
                Target.model_validate(target)

    def test_example_is_not_enrolled_T06(self):
        config = Config.model_validate(config_data())
        self.assertEqual(config.policy.max_record_seconds, 120)
        with self.assertRaises(ObsError):
            config.target("unity_game")

    def test_strict_fail_closed_T04_T06(self):
        cases = [
            ("schema_version", True), ("schema_version", 2), ("endpoint", "ws://example.org"),
            ("policy", {"profile": "x", "scene_collection": "x", "allow_audio": True}),
            ("policy", {"profile": "x", "scene_collection": "x", "require_local_approval": False}),
            ("policy", {"profile": "x", "scene_collection": "x", "max_record_seconds": 601}),
            ("storage", {"root": "\\\\server\\share"}),
            ("storage", {"root": "D:\\test", "min_free_bytes": 1}),
            ("storage", {"root": "D:\\test", "max_record_bytes": 2**31 + 1}),
            ("storage", {"root": "D:\\test", "password": "synthetic"}),
        ]
        for key, value in cases:
            data = copy.deepcopy(config_data())
            data[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValidationError):
                Config.model_validate(data)


if __name__ == "__main__":
    unittest.main()
