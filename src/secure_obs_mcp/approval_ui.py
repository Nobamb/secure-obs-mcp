"""Main-thread local approval prompt. No OBS or credential access."""

import json
import sys


def show_dialog(text: str, repeat: bool) -> str:
    import tkinter as tk

    choice = "deny"
    root = tk.Tk()
    try:
        root.title("Secure OBS MCP — local approval")
        root.attributes("-topmost", True)
        root.resizable(False, False)
        tk.Label(root, text=text, justify="left", padx=20, pady=16, wraplength=520).pack()

        def choose(value: str):
            nonlocal choice
            choice = value
            root.quit()

        tk.Button(root, text="I checked the OBS preview — approve once",
                  command=lambda: choose("once"), padx=12, pady=6).pack(padx=20, pady=5)
        if repeat:
            tk.Button(root, text="Allow this same window for 2 hours",
                      command=lambda: choose("session"), padx=12, pady=6).pack(padx=20, pady=5)
        deny = tk.Button(root, text="Deny", command=lambda: choose("deny"))
        deny.pack(pady=8)
        deny.focus_set()
        root.protocol("WM_DELETE_WINDOW", lambda: choose("deny"))
        root.mainloop()
        return choice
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
    if type(payload) is not dict or set(payload) != {"text", "repeat"}:
        return
    text = payload["text"]
    repeat = payload["repeat"]
    if type(text) is not str or len(text) > 4096 or type(repeat) is not bool:
        return
    choice = show_dialog(text, repeat)
    answer = {"once": b"APPROVED\n", "session": b"SESSION\n"}.get(choice, b"DENIED\n")
    sys.stdout.buffer.write(answer)


if __name__ == "__main__":
    main()
