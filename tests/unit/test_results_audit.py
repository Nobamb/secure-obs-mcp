import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from secure_obs_mcp.audit import Audit
from secure_obs_mcp.config import StorageConfig
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.results import Results
from secure_obs_mcp.storage import Storage


def finished(session_id):
    return {"ok": True, "code": "RECORDING_FINISHED", "session_id": session_id, "state": "FINISHED",
            "end_reason": "TIME_LIMIT", "relative_path": "recordings/synthetic.mkv", "bytes": 123,
            "limit_exceeded": False, "playback_verified": False}


class ResultsAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name in ("screenshots", "recordings", "logs"):
            (self.root / name).mkdir()
        self.storage = Storage(StorageConfig(root=str(self.root)))

    def tearDown(self):
        self.temp.cleanup()

    def test_restart_bounded_retention_and_invalid_ledger_T21(self):
        now = [1000]
        results = Results(self.storage, clock=lambda: now[0])
        results.load()
        first = uuid4().hex
        results.put(finished(first))
        other = Results(self.storage, clock=lambda: now[0])
        other.load()
        self.assertEqual(other.get(first), finished(first))
        for _ in range(100):
            now[0] += 1
            try:
                results.put(finished(uuid4().hex))
            except ObsError as error:
                cause = error.__context__
                self.fail(f"Metadata write failed: {type(cause).__name__}, winerror={getattr(cause, 'winerror', None)}")
        self.assertEqual(len(results.entries), 100)
        self.assertIsNone(results.get(first))
        now[0] += 86400
        self.assertIsNone(results.get(next(iter(other.entries))))
        self.assertEqual(json.loads((self.root / "logs" / "sessions-v1.json").read_text()), [])
        corrupt = finished(uuid4().hex)
        corrupt["relative_path"] = "recordings/../private.mkv"
        with self.assertRaises(ObsError):
            results.put(corrupt)
        (self.root / "logs" / "sessions-v1.json").write_text('{"unexpected":"data"}')
        with self.assertRaises(ObsError):
            Results(self.storage).load()

    def test_log_field_allowlist_and_rotation_T16(self):
        audit = Audit(self.storage)
        with patch("secure_obs_mcp.audit.MAX_LOG_BYTES", 300):
            for index in range(30):
                audit.write("obs_status", False, {"ok": True, "code": "OK",
                    "password": "synthetic-secret", "raw": "private-title", "absolute": str(self.root)})
        logs = list((self.root / "logs").glob("audit.jsonl*"))
        self.assertEqual(len(logs), 4)
        output = "".join(p.read_text() for p in logs)
        for secret in ("synthetic-secret", "private-title", str(self.root)):
            self.assertNotIn(secret, output)
        for line in output.splitlines():
            self.assertEqual(set(json.loads(line)), {"time", "tool", "approved", "code"})

    def test_failed_persistence_never_creates_queryable_success_T21(self):
        results = Results(self.storage)
        result = finished(uuid4().hex)
        with patch.object(self.storage, "write_metadata", side_effect=ObsError("UNSAFE_PATH")):
            with self.assertRaises(ObsError):
                results.put(result)
        self.assertIsNone(results.get(result["session_id"]))

    def test_windows_atomic_replace_retries_are_bounded(self):
        error = PermissionError("synthetic sharing violation")
        error.winerror = 32
        with patch("secure_obs_mcp.storage.os.replace", side_effect=[error, None]) as replace:
            self.storage._replace_metadata(self.root / "synthetic.tmp", self.root / "synthetic.json")
            self.assertEqual(replace.call_count, 2)
        with patch("secure_obs_mcp.storage.os.replace", side_effect=error) as replace:
            with self.assertRaises(PermissionError):
                self.storage._replace_metadata(self.root / "synthetic.tmp", self.root / "synthetic.json")
            self.assertEqual(replace.call_count, 5)
