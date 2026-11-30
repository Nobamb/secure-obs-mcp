"""Source-reviewed OBS 33.0.3 candidate mapping; live acceptance is still required."""

import asyncio

from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.storage import canonical

# Sources and the silent-track caveat are recorded in docs/implementation/profile-mapping.md.
PROFILE_KEYS = {
    "33.0.3": {
        ("Output", "Mode"): "Advanced",
        ("AdvOut", "RecType"): "Standard",
        ("AdvOut", "RecFormat2"): "mkv",
        ("Output", "FilenameFormatting"): "%CCYY-%MM-%DD_%hh-%mm-%ss",
        ("Output", "OverwriteIfExists"): "false",
        ("AdvOut", "RecSplitFile"): "false",
        ("Video", "AutoRemux"): "false",
        ("AdvOut", "RecTracks"): "1",
        ("AdvOut", "RecMuxerCustom"): "",
        ("AdvOut", "RecRB"): "false",
        ("AdvOut", "RecFilePath"): "<recordings>",
    }
}


class OutputProfile:
    def __init__(self, obs, storage):
        self.obs = obs
        self.storage = storage

    async def verify(self) -> None:
        mapping = PROFILE_KEYS.get(self.obs.version.get("obsVersion"))
        if not mapping:
            raise ObsError("UNSUPPORTED_RPC")
        await asyncio.to_thread(self.storage.check)
        expected_path = canonical(self.storage.root / "recordings")
        directory = await self.obs.request("GetRecordDirectory")
        if not isinstance(directory.get("recordDirectory"), str) or canonical(directory["recordDirectory"]) != expected_path:
            raise ObsError("UNSAFE_PATH")
        for (category, name), expected in mapping.items():
            result = await self.obs.request("GetProfileParameter", {
                "parameterCategory": category, "parameterName": name})
            value = result.get("parameterValue")
            if not isinstance(value, str):
                raise ObsError("UNSUPPORTED_RPC")
            if expected == "<recordings>":
                if canonical(value) != expected_path:
                    raise ObsError("UNSAFE_PATH")
            elif value != expected:
                raise ObsError("UNSUPPORTED_RPC")
