"""Bounded local audit, fixed fields only. No arbitrary diagnostic strings."""

from datetime import UTC, datetime
import json
import os
import threading

from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.storage import safe_component, win_api

TOOLS = frozenset({"obs_status", "obs_list_targets", "obs_select_target", "obs_screenshot",
    "obs_record_start", "obs_record_status", "obs_record_pause", "obs_record_resume", "obs_record_stop"})
MAX_LOG_BYTES = 1024**2
BACKUPS = 3


class Audit:
    def __init__(self, storage):
        self.storage = storage
        self.lock = threading.Lock()

    def write(self, tool: str, approved: bool, result: dict) -> None:
        with self.lock:
            self._write(tool, approved, result)

    def _write(self, tool: str, approved: bool, result: dict) -> None:
        if tool not in TOOLS:
            tool = "invalid_tool"
        code = result.get("code", "STATE_UNKNOWN")
        if not isinstance(code, str) or len(code) > 40 or not code.replace("_", "").isalpha() or code != code.upper():
            code = "STATE_UNKNOWN"
        event = {"time": datetime.now(UTC).isoformat(), "tool": tool,
                 "approved": approved is True, "code": code}
        relative = result.get("relative_path")
        if isinstance(relative, str):
            pieces = relative.split("/")
            if len(pieces) != 2 or pieces[0] not in {"screenshots", "recordings"}:
                raise ObsError("UNSAFE_PATH")
            safe_component(pieces[1])
            event["relative_path"] = relative
        data = (json.dumps(event, ensure_ascii=True) + "\n").encode()
        api = win_api()
        with self.storage.directory("logs") as directory:
            path = directory / "audit.jsonl"
            # Check every existing rotation member before any rename.
            for name in ["audit.jsonl", *[f"audit.jsonl.{i}" for i in range(1, BACKUPS + 1)]]:
                member = directory / name
                if member.exists():
                    handle = api.CreateFile(str(member), 0x80, 1, None, 3, 0x00200000, None)
                    try:
                        self.storage._check_file(handle, member)
                    finally:
                        handle.Close()
            handle = api.CreateFile(str(path), 0x40000000 | 0x80, 1, None, 4, 0x00200000, None)
            try:
                self.storage._check_file(handle, path)
                rotate = api.GetFileSize(handle) + len(data) > MAX_LOG_BYTES
                if not rotate:
                    api.SetFilePointer(handle, 0, 2)
                    api.WriteFile(handle, data)
                    api.FlushFileBuffers(handle)
            finally:
                handle.Close()
            if rotate:
                for index in range(BACKUPS, 0, -1):
                    source = path if index == 1 else directory / f"audit.jsonl.{index - 1}"
                    if source.exists():
                        os.replace(source, directory / f"audit.jsonl.{index}")
                handle = api.CreateFile(str(path), 0x40000000 | 0x80, 1, None, 1, 0x00200000, None)
                try:
                    self.storage._check_file(handle, path)
                    api.WriteFile(handle, data)
                    api.FlushFileBuffers(handle)
                finally:
                    handle.Close()
