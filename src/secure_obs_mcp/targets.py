"""Compare enrolled OBS configuration and actual Windows window identity."""

import asyncio
import ctypes
from ctypes import wintypes
import ntpath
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


def inspect_window(expected: WindowIdentity) -> dict:
    import win32api
    import win32gui
    import win32process
    try:
        matches = []
        win32gui.EnumWindows(lambda hwnd, _: matches.append(hwnd)
                             if win32gui.GetWindowText(hwnd).casefold() == expected.title.casefold() else None, None)
        if not matches:
            raise ObsError("TARGET_CHANGED", reason="WINDOW_TITLE_NOT_FOUND")
        if len(matches) != 1:
            raise ObsError("TARGET_CHANGED", reason="WINDOW_AMBIGUOUS")
        hwnd = matches[0]
        if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
            raise ObsError("TARGET_CHANGED", reason="WINDOW_NOT_VISIBLE")
        if win32gui.GetWindowText(hwnd) != expected.title:
            raise ObsError("TARGET_CHANGED", reason="WINDOW_TITLE_NOT_FOUND")
        if win32gui.GetClassName(hwnd) != expected.class_name:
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
            if ntpath.normcase(path.value) != ntpath.normcase(expected.executable):
                raise ObsError("TARGET_CHANGED", reason="WINDOW_IDENTITY_MISMATCH")
            created = win32process.GetProcessTimes(handle)["CreationTime"].isoformat()
        finally:
            handle.Close()
        return {"hwnd": hwnd, "pid": pid, "created": created}
    except ObsError:
        raise
    except Exception:
        raise ObsError("TARGET_CHANGED", reason="WINDOW_UNVERIFIED") from None


class Targets:
    def __init__(self, config: Config, obs: ObsClient):
        self.config = config
        self.obs = obs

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
        identity = await asyncio.to_thread(inspect_window, window)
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
