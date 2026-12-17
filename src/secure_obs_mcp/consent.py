"""Single-use, expiring local approval; external strings are display data only."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
import hashlib
import json
import os
import subprocess
import sys
import threading
import time

from secure_obs_mcp.errors import ObsError


def display_text(value: str) -> str:
    return "".join(c for c in value if c.isprintable())[:160]


def binding(operation: str, arguments: dict, state: dict) -> str:
    return hashlib.sha256(json.dumps([operation, arguments, state], sort_keys=True,
                                     ensure_ascii=True, allow_nan=False).encode()).hexdigest()


# A repeat grant is a human click, not an agent argument. It cannot be extended by MCP.
REPEAT_SECONDS = 2 * 60 * 60
REPEAT_USES = 40
ONCE_HOLD_SECONDS = 10 * 60
CALL_TOKEN_SECONDS = 120
REPEAT_OPERATIONS = frozenset({"obs_screenshot", "obs_record_start"})


def window_identity(state: dict):
    window = state.get("window")
    target_id = state.get("target_id")
    if type(target_id) is not str or not isinstance(window, dict):
        return None
    pid, created, hwnd = window.get("pid"), window.get("created"), window.get("hwnd")
    if type(pid) is not int or not isinstance(created, str) or hwnd is None:
        return None
    return (target_id, hwnd, pid, created)


@dataclass
class Approval:
    digest: str
    expires: float
    cancelled: threading.Event = field(default_factory=threading.Event)
    used: bool = False

    def consume(self, operation: str, arguments: dict, state: dict) -> None:
        if self.cancelled.is_set():
            raise ObsError("USER_DENIED")
        if self.used or time.monotonic() >= self.expires:
            raise ObsError("APPROVAL_TIMEOUT")
        if binding(operation, arguments, state) != self.digest:
            raise ObsError("TARGET_CHANGED", reason="TARGET_STATE_CHANGED")
        self.used = True


class Consent:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._dialog: asyncio.Task | None = None
        self._process = None
        self._waiters: list[tuple[asyncio.Future, str, dict, dict]] = []
        self._once: tuple[str, float] | None = None
        self._repeat: tuple[tuple, float, int] | None = None

    def dialog_open(self) -> bool:
        return self._dialog is not None and not self._dialog.done()

    def _token(self, operation: str, arguments: dict, state: dict) -> Approval:
        return Approval(binding(operation, arguments, state), time.monotonic() + CALL_TOKEN_SECONDS)

    def _ready(self, operation: str, arguments: dict, state: dict) -> Approval | None:
        now = time.monotonic()
        digest = binding(operation, arguments, state)
        if self._once and self._once[0] == digest and now < self._once[1]:
            self._once = None
            return self._token(operation, arguments, state)
        identity = window_identity(state)
        repeat = self._repeat
        if repeat and (now >= repeat[1] or repeat[2] <= 0):
            self._repeat = None
            repeat = None
        if repeat and identity is not None and repeat[0] != identity:
            self._repeat = None
            repeat = None
        if (repeat and operation in REPEAT_OPERATIONS and identity is not None
                and repeat[0] == identity and repeat[2] > 0):
            self._repeat = (repeat[0], repeat[1], repeat[2] - 1)
            return self._token(operation, arguments, state)
        return None

    async def request(self, operation: str, arguments: dict, state: dict, *, label: str,
                      destination: str, window_title: str | None = None, seconds: int | None = None,
                      timeout_seconds: float = 60) -> Approval:
        del timeout_seconds
        async with self._lock:
            ready = self._ready(operation, arguments, state)
            if ready:
                return ready
            waiter = asyncio.get_running_loop().create_future()
            self._waiters.append((waiter, operation, arguments, state))
            if not self.dialog_open():
                text = self._text(operation, label, destination, window_title, seconds)
                shown = (binding(operation, arguments, state), window_identity(state))
                repeat = operation in REPEAT_OPERATIONS
                self._dialog = asyncio.create_task(self._own_dialog(text, repeat, shown))
        try:
            choice = await waiter
        except asyncio.CancelledError:
            async with self._lock:
                self._waiters = [item for item in self._waiters if item[0] is not waiter]
            raise
        if choice == "again":
            return await self.request(operation, arguments, state, label=label, destination=destination,
                                      window_title=window_title, seconds=seconds)
        if choice != "allow":
            raise ObsError("USER_DENIED")
        return self._token(operation, arguments, state)

    def _text(self, operation: str, label: str, destination: str,
              window_title: str | None, seconds: int | None) -> str:
        window_line = f"Selected window: {display_text(window_title)}\n" if window_title else ""
        repeat = ""
        if operation in REPEAT_OPERATIONS:
            repeat = (
                f"Allow this same window for {REPEAT_SECONDS // 3600} hours: "
                f"up to {REPEAT_USES} screenshots and recording starts, each within the configured maximum. "
                "A different window needs a new approval.\n")
        return (f"Operation: {operation}\nTarget: {display_text(label)}\n{window_line}"
                f"Local destination: {display_text(destination)}\nAudio: disabled\n"
                f"Recording limit: {seconds if seconds else 'not applicable'} seconds\n"
                "Confirm that the dedicated OBS preview shows only the approved window.\n"
                "This window stays open until you choose. Closing it denies the request.\n"
                "Approve once covers this request. If the request has already ended, "
                f"the same request can be tried once within {ONCE_HOLD_SECONDS // 60} minutes.\n{repeat}")

    async def _own_dialog(self, text: str, repeat: bool, shown: tuple) -> None:
        choice = "deny"
        try:
            choice = await self._run_dialog(text, repeat)
            if choice == "session" and not repeat:
                choice = "once"
        except asyncio.CancelledError:
            choice = "shutdown"
            raise
        except Exception:
            choice = "deny"
        finally:
            async with self._lock:
                waiters = self._waiters
                self._waiters = []
                self._dialog = None
                if choice != "shutdown":
                    self._store(choice, shown, waiters)
            for waiter, operation, arguments, state in waiters:
                if waiter.done():
                    continue
                waiter.set_result(self._decision(choice, shown, operation, arguments, state))

    def _store(self, choice: str, shown: tuple, waiters: list) -> None:
        digest, identity = shown
        now = time.monotonic()
        if choice == "once" and not any(binding(operation, arguments, state) == digest
                                        for waiter, operation, arguments, state in waiters if not waiter.done()):
            self._once = (digest, now + ONCE_HOLD_SECONDS)
        if choice == "session" and identity is not None:
            covered = sum(operation in REPEAT_OPERATIONS and window_identity(state) == identity and not waiter.done()
                          for waiter, operation, arguments, state in waiters)
            self._repeat = (identity, now + REPEAT_SECONDS, max(0, REPEAT_USES - covered))

    def _decision(self, choice: str, shown: tuple, operation: str, arguments: dict, state: dict) -> str:
        digest, identity = shown
        if choice == "shutdown":
            return "deny"
        if choice == "once":
            return "allow" if binding(operation, arguments, state) == digest else "again"
        if choice == "session" and identity is not None and operation in REPEAT_OPERATIONS:
            return "allow" if window_identity(state) == identity else "again"
        if choice == "session" and binding(operation, arguments, state) == digest:
            return "allow"
        return "deny" if choice == "deny" else "again"

    async def _run_dialog(self, text: str, repeat: bool) -> str:
        if os.name != "nt":
            return "deny"
        # Tk runs on a child process's main thread. The window stays until the user chooses.
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-I", "-m", "secure_obs_mcp.approval_ui",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        self._process = process
        try:
            payload = json.dumps({"text": text, "repeat": repeat}, ensure_ascii=False).encode("utf-8")
            output, _ = await process.communicate(payload)
        finally:
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    process.kill()
                await process.wait()
            if self._process is process:
                self._process = None
        if process.returncode != 0:
            return "deny"
        return {b"APPROVED\n": "once", b"SESSION\n": "session"}.get(output, "deny")

    async def aclose(self) -> None:
        task = self._dialog
        if task and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
