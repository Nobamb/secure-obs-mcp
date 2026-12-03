"""Main-thread local approval prompt. No OBS or credential access."""

import json
import math
import sys
import time


def show_dialog(text: str, deadline: float) -> bool:
    import tkinter as tk

    accepted = False
    root = tk.Tk()
    try:
        root.title("Secure OBS MCP — local approval")
        root.attributes("-topmost", True)
        root.resizable(False, False)
        tk.Label(root, text=text, justify="left", padx=20, pady=16, wraplength=520).pack()

        def approve():
            nonlocal accepted
            accepted = time.monotonic() < deadline
            root.quit()

        tk.Button(root, text="I checked the OBS preview — approve once", command=approve,
                  padx=12, pady=6).pack(padx=20, pady=5)
        deny = tk.Button(root, text="Deny", command=root.quit)
        deny.pack(pady=8)
        deny.focus_set()
        root.protocol("WM_DELETE_WINDOW", root.quit)

        def tick():
            if time.monotonic() >= deadline:
                root.quit()
            else:
                root.after(50, tick)

        if time.monotonic() < deadline:
            root.after(50, tick)
            root.mainloop()
        return accepted
    finally:
        root.destroy()


def main() -> None:
    raw = sys.stdin.buffer.read(8193)
    if len(raw) > 8192:
        return
    try:
        payload = json.loads(raw)
    except ValueError:
        return
    if type(payload) is not dict or set(payload) != {"text", "deadline"}:
        return
    text = payload["text"]
    deadline = payload["deadline"]
    now = time.monotonic()
    if (type(text) is not str or len(text) > 4096 or type(deadline) not in (int, float)
            or not math.isfinite(deadline) or not now < deadline <= now + 30):
        return
    approved = show_dialog(text, deadline)
    sys.stdout.buffer.write(b"APPROVED\n" if approved else b"DENIED\n")


if __name__ == "__main__":
    main()
