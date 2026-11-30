"""T01/T27: real installed SDK/server framing and hostile import locations."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class StdioTests(unittest.TestCase):
    def test_initialize_from_hostile_cwd_and_pythonpath(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for name in ("secure_obs_mcp.py", "mcp.py", "websockets.py"):
                Path(folder, name).write_text("raise RuntimeError('HOSTILE_IMPORT')\n")
            messages = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2025-11-25", "capabilities": {},
                    "clientInfo": {"name": "synthetic-test", "version": "1"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            ]
            result = subprocess.run(
                [sys.executable, "-I", "-m", "secure_obs_mcp"], cwd=folder,
                env={**os.environ, "PYTHONPATH": folder},
                input="".join(json.dumps(x) + "\n" for x in messages),
                text=True, capture_output=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            responses = [json.loads(line) for line in result.stdout.splitlines()]
            by_id = {x.get("id"): x for x in responses}
            self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "secure-obs-mcp")
            self.assertIn("tools", by_id[2]["result"])
            self.assertNotIn("HOSTILE_IMPORT", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
