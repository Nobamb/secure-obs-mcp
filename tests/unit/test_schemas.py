import unittest

from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.server import validate_arguments


class SchemaTests(unittest.TestCase):
    def test_unknown_fields_strict_types_and_null_T04_T05(self):
        for name, args in [
            ("obs_screenshot", {"target_id": "test", "confirmed": True}),
            ("obs_screenshot", {"target_id": "test", "width": True}),
            ("obs_screenshot", {"target_id": "test", "width": 320.0}),
            ("obs_screenshot", {"target_id": "test", "width": None}),
            ("obs_record_start", {"target_id": "test", "duration_seconds": float("nan")}),
            ("obs_record_start", {"target_id": "test", "path": "D:\\out.mkv"}),
            ("obs_status", {"url": "ws://remote:4455"}),
            ("obs_record_stop", {"session_id": "../../private"}),
            ("raw_obs_rpc", {"request": "StartStream"}),
        ]:
            with self.subTest(name=name), self.assertRaises(ObsError):
                validate_arguments(name, args, None)
        self.assertEqual(validate_arguments("obs_screenshot", {"target_id": "Test", "width": 1920}, None),
                         {"target_id": "Test", "width": 1920})
