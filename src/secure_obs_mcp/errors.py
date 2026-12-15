"""Public errors contain fixed codes, never exception or OBS text."""


TARGET_DIAGNOSTICS = {
    "PROFILE_MISMATCH": "Select the registered profile in OBS, then check the capture preview.",
    "SCENE_COLLECTION_MISMATCH": "Select the registered scene collection in OBS, then check the capture preview.",
    "PROGRAM_SCENE_MISMATCH": "Select the registered scene as the program scene in OBS and check its preview.",
    "REGISTERED_SCENE_MISMATCH": "Check that the registered scene still exists in the registered scene collection.",
    "SOURCE_MISMATCH": "Check the scene and its enabled, registered Window Capture source in OBS.",
    "SOURCE_FILTER_MISMATCH": "Check the registered scene and source for unexpected filters in OBS.",
    "SOURCE_SETTINGS_MISMATCH": "Check the registered Window Capture source settings in OBS.",
    "SOURCE_WINDOW_MISMATCH": "Check the window selected in the registered OBS source and verify the preview. If the intended window has a new title, refresh the binding locally with rebind-window.",
    "AUDIO_POLICY_MISMATCH": "Check global audio, capture audio, mute and source track settings in OBS.",
    "TRANSITION_MISMATCH": "Check that the OBS transition has completed and that Cut is configured without an override.",
    "WINDOW_TITLE_NOT_FOUND": "Open or restore the registered window and check its title locally. If the title changed, select it in OBS, verify the preview, and run rebind-window locally.",
    "WINDOW_AMBIGUOUS": "Resolve duplicate window titles locally and confirm the intended window in the OBS preview.",
    "WINDOW_NOT_VISIBLE": "Restore the registered window and verify that its contents are visible in the OBS preview.",
    "WINDOW_IDENTITY_MISMATCH": "Verify the registered application and window locally, then check the OBS preview.",
    "WINDOW_UNVERIFIED": "Check the registered window and its OBS preview locally before trying again.",
    "TARGET_STATE_CHANGED": "The verified state changed during approval or capture. Check the OBS preview and request fresh local approval.",
}


class ObsError(Exception):
    def __init__(self, code: str, *, reason: str | None = None) -> None:
        self.code = code
        self.reason = reason
        super().__init__(code)

    def result(self) -> dict:
        result = {"ok": False, "code": self.code}
        if self.code == "TARGET_CHANGED" and self.reason in TARGET_DIAGNOSTICS:
            result.update(reason=self.reason, message=TARGET_DIAGNOSTICS[self.reason])
        return result


def success(code: str = "OK", **fields) -> dict:
    return {"ok": True, "code": code, **fields}
