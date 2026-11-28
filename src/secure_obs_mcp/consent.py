"""Single-use, expiring local approval; external strings are display data only."""

import asyncio
from dataclasses import dataclass, field
import hashlib
import json
import os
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
            raise ObsError("TARGET_CHANGED")
        self.used = True


def local_dialog(text: str, deadline: float, cancelled: threading.Event) -> bool:
    if os.name != "nt":
        return False
    # Created, used and destroyed in one UI thread. Never holds recorder locks.
    import tkinter as tk
    accepted = False
    root = tk.Tk()
    root.title("Secure OBS MCP — local approval")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    tk.Label(root, text=text, justify="left", padx=20, pady=16, wraplength=520).pack()

    def approve():
        nonlocal accepted
        accepted = not cancelled.is_set() and time.monotonic() < deadline
        root.quit()

    tk.Button(root, text="I checked the OBS preview — approve once", command=approve,
              padx=12, pady=6).pack(padx=20, pady=5)
    tk.Button(root, text="Deny", command=root.quit).pack(pady=8)
    root.protocol("WM_DELETE_WINDOW", root.quit)

    def tick():
        if cancelled.is_set() or time.monotonic() >= deadline:
            root.quit()
        else:
            root.after(50, tick)

    root.after(50, tick)
    try:
        root.mainloop()
    finally:
        root.destroy()
    return accepted


class Consent:
    async def request(self, operation: str, arguments: dict, state: dict, *, label: str,
                      destination: str, seconds: int | None = None,
                      timeout_seconds: float = 60) -> Approval:
        budget = min(30, timeout_seconds - 15)
        if budget <= 0:
            raise ObsError("APPROVAL_TIMEOUT")
        deadline = time.monotonic() + budget
        token = Approval(binding(operation, arguments, state), deadline)
        text = (f"Operation: {operation}\nTarget: {display_text(label)}\n"
                f"Local destination: {display_text(destination)}\nAudio: disabled\n"
                f"Recording limit: {seconds if seconds else 'not applicable'} seconds\n"
                "Confirm that the dedicated OBS preview shows only the approved window.\n"
                f"This approval expires within {int(budget)} seconds.")
        try:
            accepted = await asyncio.to_thread(local_dialog, text, deadline, token.cancelled)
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
