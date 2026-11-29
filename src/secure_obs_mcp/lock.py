"""Windows per-user/OBS-instance mutex, held for the complete server lifetime."""

import os

from secure_obs_mcp.errors import ObsError


class ControllerLock:
    def __init__(self):
        self.handle = None

    def acquire(self) -> None:
        if os.name != "nt" or self.handle is not None:
            raise ObsError("BUSY")
        import win32api
        import win32event
        import win32security
        try:
            token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), 8)
            try:
                sid = win32security.GetTokenInformation(token, win32security.TokenUser)[0]
                sid_text = win32security.ConvertSidToStringSid(sid)
            finally:
                token.Close()
            handle = win32event.CreateMutex(None, True, f"Global\\SecureObsMcp-{sid_text}-4455")
            if win32api.GetLastError() == 183:
                handle.Close()
                raise ObsError("BUSY")
            self.handle = handle
        except ObsError:
            raise
        except Exception:
            raise ObsError("BUSY") from None

    def close(self) -> None:
        if self.handle:
            import win32event
            win32event.ReleaseMutex(self.handle)
            self.handle.Close()
            self.handle = None
