"""SEC-03: per-request field/value validation immediately before wire send."""

from collections.abc import Callable

from secure_obs_mcp.config import Config
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.output_profile import PROFILE_KEYS

EMPTY_RPCS = frozenset({
    "GetVersion", "GetRecordStatus", "GetStreamStatus", "GetVirtualCamStatus",
    "GetProfileList", "GetSceneCollectionList", "GetRecordDirectory", "GetVideoSettings",
    "GetSceneList", "GetCurrentProgramScene", "GetInputList", "GetSpecialInputs",
    "GetCurrentSceneTransition", "GetCurrentSceneTransitionCursor",
    "StartRecord", "PauseRecord", "ResumeRecord", "StopRecord",
})
MUTATIONS = frozenset({"StartRecord", "PauseRecord", "ResumeRecord", "StopRecord",
                       "SetCurrentProgramScene"})
SCENE_RPCS = frozenset({"GetSceneItemList", "GetSceneSceneTransitionOverride",
                        "SetCurrentProgramScene"})
INPUT_RPCS = frozenset({"GetInputSettings", "GetInputMute", "GetInputAudioTracks"})


class RpcPolicy:
    def __init__(self, config: Config | None) -> None:
        self.config = config

    def validate(self, request: str, data: dict, *, png: bool = False,
                 guard: Callable[[], None] | None = None) -> None:
        if type(data) is not dict:
            raise ObsError("INVALID_ARGUMENT")
        if png and request != "GetSourceScreenshot":
            raise ObsError("UNSUPPORTED_RPC")
        targets = self.config.targets if self.config else []
        valid = False
        if request in EMPTY_RPCS:
            valid = not data
        elif request in SCENE_RPCS:
            valid = (set(data) == {"sceneUuid"}
                     and data["sceneUuid"] in {t.scene_uuid for t in targets})
        elif request in INPUT_RPCS:
            valid = (set(data) == {"inputUuid"}
                     and data["inputUuid"] in {t.source_uuid for t in targets})
        elif request == "GetSourceFilterList":
            valid = (set(data) == {"sourceUuid"}
                     and data["sourceUuid"] in {u for t in targets for u in (t.source_uuid, t.scene_uuid)})
        elif request == "GetInputDefaultSettings":
            valid = data == {"inputKind": "window_capture"}
        elif request == "GetSourceScreenshot":
            valid = (png and set(data) <= {"sourceUuid", "imageFormat", "imageWidth"}
                     and data.get("sourceUuid") in {t.source_uuid for t in targets}
                     and data.get("imageFormat") == "png"
                     and ("imageWidth" not in data or
                          type(data["imageWidth"]) is int and 320 <= data["imageWidth"] <= 1920))
        elif request == "GetProfileParameter":
            valid = (set(data) == {"parameterCategory", "parameterName"}
                     and (data["parameterCategory"], data["parameterName"])
                     in {key for mapping in PROFILE_KEYS.values() for key in mapping})
        else:
            raise ObsError("UNSUPPORTED_RPC")
        if not valid:
            raise ObsError("INVALID_ARGUMENT")
        if request in MUTATIONS or request == "GetSourceScreenshot":
            if guard is None:
                raise ObsError("USER_DENIED")
            guard()
