"""T01/T27: real installed SDK/server framing and hostile import locations."""

import asyncio
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest


class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_initialize_from_hostile_cwd_and_pythonpath(self) -> None:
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
            process = await asyncio.create_subprocess_exec(
                sys.executable, "-I", "-m", "secure_obs_mcp", cwd=folder,
                env={**os.environ, "PYTHONPATH": folder},
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            by_id = {}
            try:
                async with asyncio.timeout(20):
                    for message in messages:
                        process.stdin.write((json.dumps(message) + "\n").encode())
                        await process.stdin.drain()
                        if "id" in message:
                            line = await process.stdout.readline()
                            self.assertNotIn(b"HOSTILE_IMPORT", line)
                            response = json.loads(line)
                            by_id[response["id"]] = response
                    stdout, stderr = await process.communicate()
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.communicate()
            self.assertEqual(process.returncode, 0, stderr)
            self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "secure-obs-mcp")
            self.assertEqual(by_id[1]["result"]["serverInfo"]["version"], version("secure-obs-mcp"))
            self.assertIn("tools", by_id[2]["result"])
            self.assertNotIn(b"HOSTILE_IMPORT", stdout + stderr)


if __name__ == "__main__":
    unittest.main()
