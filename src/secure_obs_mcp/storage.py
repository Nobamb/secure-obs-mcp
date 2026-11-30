"""SEC-06 Windows storage boundary, held directory handles and exclusive writes."""

import asyncio
from contextlib import contextmanager
from datetime import UTC, datetime
import ntpath
import os
from pathlib import Path, PureWindowsPath
import shutil
import time
from uuid import uuid4

from secure_obs_mcp.config import StorageConfig
from secure_obs_mcp.errors import ObsError

REPARSE = 0x400
CLOUD_FLAGS = 0x1000 | 0x40000 | 0x400000


def safe_component(name: str) -> None:
    if (not name or name in (".", "..") or os.path.isreserved(name)
            or any(c in name for c in '/\\:') or any(ord(c) < 32 for c in name)):
        raise ObsError("UNSAFE_PATH")


def canonical(path: str | Path) -> str:
    return ntpath.normcase(ntpath.normpath(str(path)))


def under(path: str | Path, parent: str | Path) -> bool:
    try:
        return ntpath.commonpath([canonical(path), canonical(parent)]) == canonical(parent)
    except ValueError:
        return False


def win_api():
    if os.name != "nt":
        raise ObsError("UNSAFE_PATH")
    import win32file
    return win32file


class Storage:
    def __init__(self, settings: StorageConfig):
        self.settings = settings
        self.root = Path(settings.root)

    def _check_cloud_roots(self) -> None:
        cloud_roots = [os.environ.get(key) for key in
                       ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")]
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\OneDrive\Accounts") as accounts:
                for index in range(winreg.QueryInfoKey(accounts)[0]):
                    with winreg.OpenKey(accounts, winreg.EnumKey(accounts, index)) as account:
                        try:
                            cloud_roots.append(winreg.QueryValueEx(account, "UserFolder")[0])
                        except OSError:
                            pass
        except FileNotFoundError:
            pass
        if (any(root and under(self.root, root) for root in cloud_roots)
                or any(part.casefold() in {"dropbox", "google drive", "googledrive", "iclouddrive"}
                       or part.casefold().startswith("onedrive") for part in self.root.parts)):
            raise ObsError("UNSAFE_PATH")

    def _validate_root(self) -> None:
        api = win_api()
        path = PureWindowsPath(self.root)
        if not path.is_absolute() or len(path.drive) != 2 or path.drive[1] != ":":
            raise ObsError("UNSAFE_PATH")
        for part in path.parts[1:]:
            safe_component(part)
        if api.GetDriveType(path.anchor) != 3:
            raise ObsError("UNSAFE_PATH")
        import win32api
        if win32api.GetVolumeInformation(path.anchor)[4].casefold() != "ntfs":
            raise ObsError("UNSAFE_PATH")
        self._check_cloud_roots()

    def _final(self, handle) -> str:
        final = win_api().GetFinalPathNameByHandle(handle, 0)
        if not final.startswith("\\\\?\\") or final.startswith("\\\\?\\UNC\\"):
            raise ObsError("UNSAFE_PATH")
        return final[4:]

    @contextmanager
    def directory(self, area: str):
        if area not in {"screenshots", "recordings", "logs"}:
            raise ObsError("UNSAFE_PATH")
        handles = []
        try:
            self._validate_root()
            api = win_api()
            path = self.root / area
            # Hold every ancestor without FILE_SHARE_DELETE to prevent renames/junction swaps.
            for current in [*reversed(path.parents), path]:
                handle = api.CreateFile(str(current), 0x80, 3, None, 3, 0x02000000 | 0x00200000, None)
                handles.append(handle)
                info = api.GetFileInformationByHandle(handle)
                if info[0] & (REPARSE | CLOUD_FLAGS) or not info[0] & 0x10:
                    raise ObsError("UNSAFE_PATH")
                if canonical(self._final(handle)) != canonical(current):
                    raise ObsError("UNSAFE_PATH")
            yield path
        except ObsError:
            raise
        except Exception:
            raise ObsError("UNSAFE_PATH") from None
        finally:
            for handle in reversed(handles):
                handle.Close()

    def check(self) -> None:
        for area in ("screenshots", "recordings", "logs"):
            with self.directory(area):
                pass

    def free_bytes(self) -> int:
        with self.directory("recordings") as directory:
            return shutil.disk_usage(directory).free

    def _check_file(self, handle, path: Path) -> tuple[int, int, int]:
        info = win_api().GetFileInformationByHandle(handle)
        if (info[0] & (REPARSE | CLOUD_FLAGS | 0x10) or info[7] != 1
                or canonical(self._final(handle)) != canonical(path)):
            raise ObsError("UNSAFE_PATH")
        return info[4], info[8], info[9]

    def save_png(self, data: bytes) -> tuple[str, int]:
        api = win_api()
        name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ_") + uuid4().hex + ".png"
        with self.directory("screenshots") as directory:
            path = directory / name
            handle = None
            created = False
            try:
                handle = api.CreateFile(str(path), 0x40000000 | 0x80, 1, None, 1,
                                        0x00200000, None)  # CREATE_NEW, never overwrite
                created = True
                self._check_file(handle, path)
                api.WriteFile(handle, data)
                api.FlushFileBuffers(handle)
                self._check_file(handle, path)
                if api.GetFileSize(handle) != len(data):
                    raise ObsError("UNSAFE_PATH")
                return "screenshots/" + name, len(data)
            except Exception:
                if handle:
                    handle.Close()
                    handle = None
                if created:
                    # Only the incomplete file created by this call, in held directories.
                    api.DeleteFile(str(path))
                raise ObsError("UNSAFE_PATH") from None
            finally:
                if handle:
                    handle.Close()

    def snapshot_recordings(self) -> set[tuple[str, tuple[int, int, int]]]:
        api = win_api()
        result = set()
        with self.directory("recordings") as directory:
            for path in directory.iterdir():
                safe_component(path.name)
                handle = api.CreateFile(str(path), 0x80, 3, None, 3, 0x00200000, None)
                try:
                    result.add((canonical(path), self._check_file(handle, path)))
                finally:
                    handle.Close()
        return result

    def write_metadata(self, name: str, data: bytes) -> None:
        if name != "sessions-v1.json" or len(data) > 128 * 1024:
            raise ObsError("UNSAFE_PATH")
        api = win_api()
        with self.directory("logs") as directory:
            final = directory / name
            temporary = directory / ("state-" + uuid4().hex + ".tmp")
            # Existing metadata must also be a regular, non-linked local file.
            if final.exists():
                handle = api.CreateFile(str(final), 0x80, 1, None, 3, 0x00200000, None)
                try:
                    self._check_file(handle, final)
                finally:
                    handle.Close()
            handle = None
            created = False
            try:
                handle = api.CreateFile(str(temporary), 0x40000000 | 0x80, 1, None, 1, 0x00200000, None)
                created = True
                self._check_file(handle, temporary)
                api.WriteFile(handle, data)
                api.FlushFileBuffers(handle)
                handle.Close()
                handle = None
                self._replace_metadata(temporary, final)
                created = False
            finally:
                if handle:
                    handle.Close()
                if created:
                    api.DeleteFile(str(temporary))

    @staticmethod
    def _replace_metadata(temporary: Path, final: Path) -> None:
        # Windows may briefly deny replacement while another reader closes its handle.
        # Retry only the atomic ledger rename, never an OBS mutation or capture write.
        for attempt in range(5):
            try:
                os.replace(temporary, final)
                return
            except PermissionError as error:
                if getattr(error, "winerror", None) not in (5, 32) or attempt == 4:
                    raise
                time.sleep(0.02)

    def inspect_mkv(self, output_path: str, before: set) -> tuple[str, int, tuple]:
        api = win_api()
        path = Path(output_path)
        if (not path.is_absolute() or ".." in path.parts or path.suffix.casefold() != ".mkv"
                or canonical(path.parent) != canonical(self.root / "recordings")):
            raise ObsError("FILE_NOT_FINALIZED")
        safe_component(path.name)
        with self.directory("recordings"):
            handle = api.CreateFile(str(path), 0x80000000 | 0x80, 3, None, 3, 0x00200000, None)
            try:
                identity = self._check_file(handle, path)
                if any(old_name == canonical(path) or old_id == identity for old_name, old_id in before):
                    raise ObsError("FILE_NOT_FINALIZED")
                size = api.GetFileSize(handle)
                _, header = api.ReadFile(handle, min(4096, size))
                if size <= 0 or not header.startswith(b"\x1a\x45\xdf\xa3") or b"matroska" not in header:
                    raise ObsError("FILE_NOT_FINALIZED")
                return "recordings/" + path.name, size, identity
            finally:
                handle.Close()

    async def finalize_mkv(self, output_path: str, before: set) -> tuple[str, int]:
        deadline = time.monotonic() + 5
        last = None
        while time.monotonic() < deadline:
            try:
                sample = await asyncio.to_thread(self.inspect_mkv, output_path, before)
                if sample == last:
                    return sample[0], sample[1]
                last = sample
            except Exception:
                last = None
            await asyncio.sleep(0.25)
        raise ObsError("FILE_NOT_FINALIZED")
