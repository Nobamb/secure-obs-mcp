"""Bounded validated terminal metadata; no active ownership is restored."""

import json
import re
import threading
import time

from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.storage import safe_component, win_api

RESULT_NAME = "sessions-v1.json"
END_REASONS = {"USER_STOP", "TIME_LIMIT", "SIZE_LIMIT", "DISK_LOW", "SAFETY_CHANGE",
               "OBS_STOPPED", "SERVER_SHUTDOWN"}


def validate_result(value: dict) -> bool:
    if not isinstance(value, dict):
        return False
    base = {"ok", "code", "session_id", "state", "end_reason", "playback_verified"}
    if (type(value.get("ok")) is not bool or value.get("state") != "FINISHED"
            or not isinstance(value.get("session_id"), str)
            or not re.fullmatch(r"[a-f0-9]{32}", value["session_id"])
            or value.get("end_reason") not in END_REASONS
            or value.get("playback_verified") is not False):
        return False
    if not value["ok"]:
        return set(value) == base and value["code"] == "FILE_NOT_FINALIZED"
    if (set(value) != base | {"relative_path", "bytes", "limit_exceeded"}
            or value["code"] != "RECORDING_FINISHED" or type(value.get("bytes")) is not int
            or value["bytes"] <= 0 or type(value.get("limit_exceeded")) is not bool
            or not isinstance(value.get("relative_path"), str)):
        return False
    prefix = "recordings/"
    path = value["relative_path"]
    if not path.startswith(prefix) or not path.endswith(".mkv"):
        return False
    try:
        safe_component(path[len(prefix):])
    except ObsError:
        return False
    return True


class Results:
    def __init__(self, storage, *, clock=time.time):
        self.storage = storage
        self.clock = clock
        self.entries: dict[str, dict] = {}
        self.loaded = False
        self.lock = threading.RLock()

    def _prune(self) -> None:
        now = self.clock()
        entries = [e for e in self.entries.values() if 0 <= now - e["time"] < 86400]
        self.entries = {e["result"]["session_id"]: e for e in sorted(entries, key=lambda e: e["time"])[-100:]}

    def load(self) -> None:
        with self.lock:
            self._load()

    def _load(self) -> None:
        api = win_api()
        with self.storage.directory("logs") as directory:
            path = directory / RESULT_NAME
            try:
                handle = api.CreateFile(str(path), 0x80000000 | 0x80, 1, None, 3, 0x00200000, None)
            except Exception as error:
                if getattr(error, "winerror", None) == 2:
                    self.entries.clear()
                    self.loaded = True
                    return
                raise ObsError("UNSAFE_PATH") from None
            try:
                self.storage._check_file(handle, path)
                size = api.GetFileSize(handle)
                if size > 128 * 1024:
                    raise ObsError("UNSAFE_PATH")
                _, raw = api.ReadFile(handle, size)
                values = json.loads(raw)
                if (not isinstance(values, list) or len(values) > 100
                        or any(not isinstance(e, dict) or set(e) != {"time", "result"}
                               or type(e["time"]) not in (int, float) or not validate_result(e["result"])
                               for e in values)):
                    raise ObsError("UNSAFE_PATH")
                self.entries = {e["result"]["session_id"]: e for e in values}
                previous_count = len(self.entries)
                self._prune()
                self.loaded = True
            except (ValueError, TypeError):
                raise ObsError("UNSAFE_PATH") from None
            finally:
                handle.Close()
            if len(self.entries) != previous_count:
                self.storage.write_metadata(RESULT_NAME, json.dumps(list(self.entries.values())).encode())

    def get(self, session_id: str) -> dict | None:
        with self.lock:
            self.expire()
            entry = self.entries.get(session_id)
            return dict(entry["result"]) if entry else None

    def expire(self) -> None:
        with self.lock:
            previous = dict(self.entries)
            self._prune()
            if len(previous) != len(self.entries):
                try:
                    self.storage.write_metadata(RESULT_NAME, json.dumps(list(self.entries.values())).encode())
                except Exception:
                    self.entries = previous
                    raise

    def put(self, result: dict) -> None:
        with self.lock:
            self._put(result)

    def _put(self, result: dict) -> None:
        if not validate_result(result):
            raise ObsError("FILE_NOT_FINALIZED")
        previous = dict(self.entries)
        self.entries[result["session_id"]] = {"time": self.clock(), "result": dict(result)}
        self._prune()
        data = json.dumps(list(self.entries.values()), allow_nan=False).encode()
        try:
            self.storage.write_metadata(RESULT_NAME, data)
        except Exception:
            self.entries = previous
            raise
