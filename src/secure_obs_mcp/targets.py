"""Compare enrolled OBS configuration and actual Windows window identity."""

import asyncio
import ctypes
from ctypes import wintypes
import ntpath
import socket
import struct
import time

from secure_obs_mcp.config import Config, Target, WindowIdentity
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.obs_client import ObsClient


def bool_field(data: dict, field: str) -> bool:
    if type(data.get(field)) is not bool:
        raise ObsError("TARGET_CHANGED")
    return data[field]


def obs_window_key(window: WindowIdentity) -> str:
    return ":".join(value.replace("#", "#22").replace(":", "#3A") for value in
                    (window.title, window.class_name, ntpath.basename(window.executable)))


def selected_window(selector: object, registered: WindowIdentity) -> WindowIdentity:
    if not isinstance(selector, str):
        raise ObsError("TARGET_CHANGED", reason="SOURCE_WINDOW_MISMATCH")
    title = selector.partition(":")[0].replace("#3A", ":").replace("#22", "#")
    if not 1 <= len(title) <= 512:
        raise ObsError("TARGET_CHANGED", reason="SOURCE_WINDOW_MISMATCH")
    window = registered.model_copy(update={"title": title})
    # This also checks the enrolled class and executable name in the OBS selector.
    if selector != obs_window_key(window):
        raise ObsError("TARGET_CHANGED", reason="SOURCE_WINDOW_MISMATCH")
    return window


def _process_created(pid: int) -> str | None:
    import win32api
    import win32process
    if type(pid) is not int or pid <= 0:
        return None
    try:
        handle = win32api.OpenProcess(0x1000, False, pid)
    except Exception:
        return None
    try:
        return win32process.GetProcessTimes(handle)["CreationTime"].isoformat()
    except Exception:
        return None
    finally:
        handle.Close()


def connected_peer_process(sock) -> tuple[int, str] | None:
    """Identity of the loopback process on the other end of this connection."""
    try:
        local_ip, local_port = sock.getsockname()[:2]
        remote_ip, remote_port = sock.getpeername()[:2]
        if local_ip != "127.0.0.1" or remote_ip != "127.0.0.1":
            return None
        iphlp = ctypes.WinDLL("iphlpapi", use_last_error=True)
        table = iphlp.GetExtendedTcpTable
        table.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), wintypes.BOOL,
                          ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
        table.restype = ctypes.c_ulong
        size = wintypes.DWORD(0)
        table(None, ctypes.byref(size), False, 2, 5, 0)
        if not size.value:
            return None
        buf = ctypes.create_string_buffer(size.value)
        if table(buf, ctypes.byref(size), False, 2, 5, 0) != 0:
            return None
        count = struct.unpack_from("<I", buf)[0]
        row_size = 24
        local_addr = struct.unpack("<I", socket.inet_aton(remote_ip))[0]
        remote_addr = struct.unpack("<I", socket.inet_aton(local_ip))[0]
        local_be = socket.htons(remote_port)
        remote_be = socket.htons(local_port)
        owners = []
        for index in range(count):
            state, loc_addr, loc_port, rem_addr, rem_port, pid = struct.unpack_from(
                "<IIIIII", buf, 4 + index * row_size)
            if (state == 5 and loc_addr == local_addr and loc_port == local_be
                    and rem_addr == remote_addr and rem_port == remote_be):
                owners.append(pid)
        if len(owners) != 1:
            return None
        created = _process_created(owners[0])
        if created is None:
            return None
        return owners[0], created
    except Exception:
        return None


def _read_window(hwnd, class_name: str, executable: str) -> dict:
    import win32api
    import win32gui
    import win32process
    if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
        raise ObsError("TARGET_CHANGED", reason="WINDOW_NOT_VISIBLE")
    if win32gui.GetClassName(hwnd) != class_name:
        raise ObsError("TARGET_CHANGED", reason="WINDOW_IDENTITY_MISMATCH")
    left, top, right, bottom = win32gui.GetClientRect(hwnd)
    if right <= left or bottom <= top:
        raise ObsError("TARGET_CHANGED", reason="WINDOW_NOT_VISIBLE")
    cloaked = wintypes.DWORD()
    dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
    dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                           ctypes.c_void_p, wintypes.DWORD]
    dwm.DwmGetWindowAttribute.restype = ctypes.c_long
    if dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) != 0:
        raise ObsError("TARGET_CHANGED", reason="WINDOW_UNVERIFIED")
    if cloaked.value:
        raise ObsError("TARGET_CHANGED", reason="WINDOW_NOT_VISIBLE")
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    handle = win32api.OpenProcess(0x1000, False, pid)
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        query = kernel.QueryFullProcessImageNameW
        query.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                          ctypes.POINTER(wintypes.DWORD)]
        query.restype = wintypes.BOOL
        path = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(path))
        if not query(int(handle), 0, path, ctypes.byref(length)):
            raise ObsError("TARGET_CHANGED", reason="WINDOW_UNVERIFIED")
        if ntpath.normcase(path.value) != ntpath.normcase(executable):
            raise ObsError("TARGET_CHANGED", reason="WINDOW_IDENTITY_MISMATCH")
        created = win32process.GetProcessTimes(handle)["CreationTime"].isoformat()
    finally:
        handle.Close()
    return {"hwnd": hwnd, "pid": pid, "created": created}


def inspect_window(expected: WindowIdentity) -> dict:
    import win32gui
    try:
        matches = []
        win32gui.EnumWindows(lambda hwnd, _: matches.append(hwnd)
                             if win32gui.GetWindowText(hwnd).casefold() == expected.title.casefold() else None, None)
        if not matches:
            raise ObsError("TARGET_CHANGED", reason="WINDOW_TITLE_NOT_FOUND")
        if len(matches) != 1:
            raise ObsError("TARGET_CHANGED", reason="WINDOW_AMBIGUOUS")
        hwnd = matches[0]
        if win32gui.GetWindowText(hwnd) != expected.title:
            raise ObsError("TARGET_CHANGED", reason="WINDOW_TITLE_NOT_FOUND")
        return _read_window(hwnd, expected.class_name, expected.executable)
    except ObsError:
        raise
    except Exception:
        raise ObsError("TARGET_CHANGED", reason="WINDOW_UNVERIFIED") from None


def confirm_bound_window(bound: dict) -> dict:
    """Re-check a window already proved for the unchanged OBS 33.0.3 selector.

    That build keeps the capture HWND until the window is destroyed or the source
    settings change. Title text is not part of this identity.
    """
    import win32gui
    try:
        hwnd = bound["hwnd"]
        if not win32gui.IsWindow(hwnd):
            raise ObsError("TARGET_CHANGED", reason="WINDOW_TITLE_NOT_FOUND")
        identity = _read_window(hwnd, bound["class_name"], bound["executable"])
        if identity["pid"] != bound["pid"] or identity["created"] != bound["created"]:
            raise ObsError("TARGET_CHANGED", reason="WINDOW_IDENTITY_MISMATCH")
        title = win32gui.GetWindowText(hwnd)
        if not isinstance(title, str) or not 1 <= len(title) <= 512:
            raise ObsError("TARGET_CHANGED", reason="WINDOW_UNVERIFIED")
        return {**identity, "title": title}
    except ObsError:
        raise
    except Exception:
        raise ObsError("TARGET_CHANGED", reason="WINDOW_UNVERIFIED") from None


class Targets:
    def __init__(self, config: Config, obs: ObsClient):
        self.config = config
        self.obs = obs
        # Proved capture identity for one OBS connection. Not returned or logged.
        self._bindings: dict[str, dict] = {}
        self._approval_titles: dict[str, str] = {}

    def approval_title(self, target_id: str) -> str:
        title = self._approval_titles.get(target_id)
        if not isinstance(title, str) or not 1 <= len(title) <= 512:
            raise ObsError("TARGET_CHANGED", reason="WINDOW_UNVERIFIED")
        return title

    def _raw_socket(self):
        transport = getattr(self.obs.socket, "transport", None)
        if transport is None:
            return None
        return transport.get_extra_info("socket")

    async def _peer_process(self) -> tuple[int, str] | None:
        sock = self._raw_socket()
        if sock is None:
            return None
        return await asyncio.to_thread(connected_peer_process, sock)

    async def outputs(self, *, idle: bool = False) -> dict:
        stream = await self.obs.request("GetStreamStatus")
        virtual = await self.obs.request("GetVirtualCamStatus")
        if bool_field(stream, "outputActive") or bool_field(virtual, "outputActive"):
            raise ObsError("STREAM_ACTIVE")
        record = await self.obs.request("GetRecordStatus")
        if idle and bool_field(record, "outputActive"):
            raise ObsError("RECORDING_NOT_OWNED")
        bool_field(record, "outputActive")
        bool_field(record, "outputPaused")
        return record

    async def verify_context(self) -> None:
        profile = await self.obs.request("GetProfileList")
        if profile.get("currentProfileName") != self.config.policy.profile:
            raise ObsError("TARGET_CHANGED", reason="PROFILE_MISMATCH")
        collection = await self.obs.request("GetSceneCollectionList")
        if collection.get("currentSceneCollectionName") != self.config.policy.scene_collection:
            raise ObsError("TARGET_CHANGED", reason="SCENE_COLLECTION_MISMATCH")

    async def verify(self, target: Target, *, active: bool = True, idle: bool = False,
                     require_enrolled_title: bool = False) -> dict:
        if self.obs.version.get("obsVersion") != "33.0.3":
            raise ObsError("UNSUPPORTED_RPC")
        await self.outputs(idle=idle)
        await self.verify_context()
        program = await self.obs.request("GetCurrentProgramScene")
        if active and (program.get("sceneUuid") != target.scene_uuid or program.get("sceneName") != target.scene):
            raise ObsError("TARGET_CHANGED", reason="PROGRAM_SCENE_MISMATCH")
        scenes = await self.obs.request("GetSceneList")
        if not any(s.get("sceneUuid") == target.scene_uuid and s.get("sceneName") == target.scene
                   for s in scenes.get("scenes", []) if isinstance(s, dict)):
            raise ObsError("TARGET_CHANGED", reason="REGISTERED_SCENE_MISMATCH")
        items = await self.obs.request("GetSceneItemList", {"sceneUuid": target.scene_uuid})
        entries = items.get("sceneItems")
        if (not isinstance(entries, list) or len(entries) != 1 or not isinstance(entries[0], dict)
                or entries[0].get("sourceUuid") != target.source_uuid
                or entries[0].get("sourceName") != target.source
                or entries[0].get("isGroup", True) is not None
                or entries[0].get("sceneItemEnabled") is not True
                or entries[0].get("inputKind") != target.input_kind):
            raise ObsError("TARGET_CHANGED", reason="SOURCE_MISMATCH")
        inputs = await self.obs.request("GetInputList")
        allowed = {t.source_uuid: t for t in self.config.targets}
        if not isinstance(inputs.get("inputs"), list):
            raise ObsError("TARGET_CHANGED", reason="SOURCE_MISMATCH")
        for entry in inputs["inputs"]:
            if not isinstance(entry, dict):
                raise ObsError("TARGET_CHANGED", reason="SOURCE_MISMATCH")
            registered = allowed.get(entry.get("inputUuid"))
            if (not registered or entry.get("inputKind") != registered.input_kind
                    or entry.get("inputName") != registered.source):
                raise ObsError("TARGET_CHANGED", reason="SOURCE_MISMATCH")
        for source_uuid in (target.source_uuid, target.scene_uuid):
            filters = await self.obs.request("GetSourceFilterList", {"sourceUuid": source_uuid})
            if filters.get("filters") != []:
                raise ObsError("TARGET_CHANGED", reason="SOURCE_FILTER_MISMATCH")
        defaults = await self.obs.request("GetInputDefaultSettings", {"inputKind": target.input_kind})
        settings = await self.obs.request("GetInputSettings", {"inputUuid": target.source_uuid})
        if (settings.get("inputKind") != target.input_kind
                or not isinstance(defaults.get("defaultInputSettings"), dict)
                or not isinstance(settings.get("inputSettings"), dict)):
            raise ObsError("TARGET_CHANGED", reason="SOURCE_SETTINGS_MISMATCH")
        effective = {**defaults["defaultInputSettings"], **settings["inputSettings"]}
        selector = effective.get("window")
        window = selected_window(selector, target.window)
        if require_enrolled_title and window.title != target.window.title:
            raise ObsError("TARGET_CHANGED", reason="SOURCE_WINDOW_MISMATCH")
        if effective.get("capture_audio", False) is not False:
            raise ObsError("TARGET_CHANGED", reason="AUDIO_POLICY_MISMATCH")
        priority = effective.get("priority")
        if (effective != {**target.input_settings, "window": selector}
                or type(priority) is not int or priority != 1):
            raise ObsError("TARGET_CHANGED", reason="SOURCE_SETTINGS_MISMATCH")
        special = await self.obs.request("GetSpecialInputs")
        special_keys = {"desktop1", "desktop2", "mic1", "mic2", "mic3", "mic4"}
        if set(special) != special_keys or any(v not in (None, "") for v in special.values()):
            raise ObsError("TARGET_CHANGED", reason="AUDIO_POLICY_MISMATCH")
        mute = await self.obs.request("GetInputMute", {"inputUuid": target.source_uuid})
        tracks = await self.obs.request("GetInputAudioTracks", {"inputUuid": target.source_uuid})
        if (mute.get("inputMuted") is not True or not isinstance(tracks.get("inputAudioTracks"), dict)
                or set(tracks["inputAudioTracks"]) != {str(i) for i in range(1, 7)}
                or any(v is not False for v in tracks["inputAudioTracks"].values())):
            raise ObsError("TARGET_CHANGED", reason="AUDIO_POLICY_MISMATCH")
        transition = await self.obs.request("GetCurrentSceneTransition")
        override = await self.obs.request("GetSceneSceneTransitionOverride", {"sceneUuid": target.scene_uuid})
        cursor = await self.obs.request("GetCurrentSceneTransitionCursor")
        if (transition.get("transitionKind") != "cut_transition"
                or override.get("transitionName") not in (None, "")
                or type(cursor.get("transitionCursor")) not in (int, float)
                or cursor["transitionCursor"] != 1.0):
            raise ObsError("TARGET_CHANGED", reason="TRANSITION_MISMATCH")
        # Follow the proved HWND only while the selector is unchanged and the same
        # OBS process is still on the other end. A new selector means OBS reset the
        # capture and must be resolved by exact title. Websocket reconnects do not.
        binding = self._bindings.get(target.id)
        peer = await self._peer_process()
        same_process = binding is not None and binding["peer"] is not None and binding["peer"] == peer
        same_connection = (binding is not None and binding["peer"] is None
                           and binding["generation"] == self.obs.generation)
        same_capture = (
            not require_enrolled_title and binding is not None and (same_process or same_connection)
            and binding["selector"] == selector and binding["class_name"] == window.class_name
            and ntpath.normcase(binding["executable"]) == ntpath.normcase(window.executable))
        if same_capture:
            confirmed = await asyncio.to_thread(confirm_bound_window, binding)
            identity = {"hwnd": binding["hwnd"], "pid": binding["pid"],
                        "created": binding["created"]}
            live_title = confirmed["title"]
        else:
            identity = await asyncio.to_thread(inspect_window, window)
            live_title = window.title
            if type(identity.get("pid")) is int and isinstance(identity.get("created"), str):
                self._bindings[target.id] = {
                    "selector": selector, "generation": self.obs.generation, "peer": peer,
                    "hwnd": identity["hwnd"], "pid": identity["pid"], "created": identity["created"],
                    "class_name": window.class_name, "executable": window.executable}
        self._approval_titles[target.id] = live_title
        return {"generation": self.obs.generation, "target_id": target.id,
                "program": program, "window": identity, "window_title": window.title,
                "settings": effective}

    async def await_selected(self, target: Target) -> None:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            async with asyncio.timeout(max(0.01, deadline - time.monotonic())):
                program = await self.obs.request("GetCurrentProgramScene")
                cursor = await self.obs.request("GetCurrentSceneTransitionCursor")
            if (program.get("sceneUuid") == target.scene_uuid
                    and program.get("sceneName") == target.scene
                    and type(cursor.get("transitionCursor")) in (int, float)
                    and cursor["transitionCursor"] == 1.0):
                return
            await asyncio.sleep(0.05)
        raise ObsError("TARGET_CHANGED", reason="TRANSITION_MISMATCH")
