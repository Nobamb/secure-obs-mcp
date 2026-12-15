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


async def local_dialog(text: str, deadline: float) -> bool:
    if os.name != "nt":
        return False
    # Tk runs on a child process's main thread. Send only display text and the deadline.
    process = None
    try:
        async with asyncio.timeout(max(0, deadline - time.monotonic())):
            process = await asyncio.create_subprocess_exec(
                sys.executable, "-I", "-m", "secure_obs_mcp.approval_ui",
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            payload = json.dumps({"text": text, "deadline": deadline}, ensure_ascii=False).encode("utf-8")
            output, _ = await process.communicate(payload)
            return process.returncode == 0 and output == b"APPROVED\n"
    finally:
        if process is not None and process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.wait()


class Consent:
    async def request(self, operation: str, arguments: dict, state: dict, *, label: str,
                      destination: str, window_title: str | None = None, seconds: int | None = None,
                      timeout_seconds: float = 60) -> Approval:
        budget = min(30, timeout_seconds - 15)
        if budget <= 0:
            raise ObsError("APPROVAL_TIMEOUT")
        deadline = time.monotonic() + budget
        token = Approval(binding(operation, arguments, state), deadline)
        window_line = f"Selected window: {display_text(window_title)}\n" if window_title else ""
        text = (f"Operation: {operation}\nTarget: {display_text(label)}\n"
                f"{window_line}"
                f"Local destination: {display_text(destination)}\nAudio: disabled\n"
                f"Recording limit: {seconds if seconds else 'not applicable'} seconds\n"
                "Confirm that the dedicated OBS preview shows only the approved window.\n"
                f"This approval expires within {int(budget)} seconds.")
        try:
            accepted = await local_dialog(text, deadline)
        except TimeoutError:
            token.cancelled.set()
            raise ObsError("APPROVAL_TIMEOUT") from None
        except asyncio.CancelledError:
            token.cancelled.set()
            raise
        except Exception:
            raise ObsError("USER_DENIED") from None
        if time.monotonic() >= deadline:
            raise ObsError("APPROVAL_TIMEOUT")
        if not accepted:
            raise ObsError("USER_DENIED")
        return token
