import unittest
from unittest.mock import patch

from secure_obs_mcp.config import Config
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.obs_client import ObsClient
from secure_obs_mcp.policy import RpcPolicy
from secure_obs_mcp.targets import Targets

from integration.fake_obs import FakeObs
from unit.test_config import config_data


def enrolled_config() -> Config:
    data = config_data()
    data["targets"] = [{"id": "test", "label": "Synthetic", "scene": "Test Scene",
        "scene_uuid": "scene-1", "source": "Test Window", "source_uuid": "source-1",
        "input_kind": "window_capture", "window": {"title": "Synthetic", "class_name": "TestClass",
        "executable": "C:\\Synthetic\\test.exe"}, "input_settings": {
            "window": "Synthetic:TestClass:test.exe", "priority": 1, "capture_audio": False}}]
    return Config.model_validate(data)


def target_responses(peer):
    peer.responses.update({
        "GetProfileList": {"currentProfileName": "Test"},
        "GetSceneCollectionList": {"currentSceneCollectionName": "Test"},
        "GetCurrentProgramScene": {"sceneUuid": "scene-1", "sceneName": "Test Scene"},
        "GetSceneList": {"scenes": [{"sceneUuid": "scene-1", "sceneName": "Test Scene"}]},
        "GetSceneItemList": {"sceneItems": [{"sourceUuid": "source-1", "sourceName": "Test Window",
            "isGroup": None, "sceneItemEnabled": True, "inputKind": "window_capture"}]},
        "GetInputList": {"inputs": [{"inputUuid": "source-1", "inputName": "Test Window",
                                     "inputKind": "window_capture"}]},
        "GetSourceFilterList": {"filters": []},
        "GetInputDefaultSettings": {"defaultInputSettings": {}},
        "GetInputSettings": {"inputKind": "window_capture",
                             "inputSettings": enrolled_config().targets[0].input_settings},
        "GetSpecialInputs": dict.fromkeys(["desktop1", "desktop2", "mic1", "mic2", "mic3", "mic4"]),
        "GetInputMute": {"inputMuted": True},
        "GetInputAudioTracks": {"inputAudioTracks": dict.fromkeys(map(str, range(1, 7)), False)},
        "GetCurrentSceneTransition": {"transitionKind": "cut_transition"},
        "GetSceneSceneTransitionOverride": {"transitionName": None},
        "GetCurrentSceneTransitionCursor": {"transitionCursor": 1.0},
    })


class TargetTests(unittest.IsolatedAsyncioTestCase):
    async def test_input_group_flag_is_explicit_null_T06_T24(self):
        for flag in (None, False, True, 0, "null", "missing"):
            with self.subTest(flag=flag):
                async with FakeObs() as peer:
                    config = enrolled_config()
                    target_responses(peer)
                    item = peer.responses["GetSceneItemList"]["sceneItems"][0]
                    if flag == "missing":
                        del item["isGroup"]
                    else:
                        item["isGroup"] = flag
                    client = ObsClient(RpcPolicy(config), lambda: peer.password)
                    with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial), patch(
                            "secure_obs_mcp.targets.inspect_window", return_value={"hwnd": 1}):
                        try:
                            await client.connect()
                            if flag is None:
                                await Targets(config, client).verify(config.targets[0])
                            else:
                                with self.assertRaises(ObsError):
                                    await Targets(config, client).verify(config.targets[0])
                        finally:
                            await client.close()
                    self.assertTrue(all(name.startswith("Get") for name, _ in peer.calls))

    async def test_safe_and_changed_targets_T06_T12_T24(self):
        settings = enrolled_config().targets[0].input_settings
        cases = [
            (None, None, None),
            ("GetStreamStatus", {"outputActive": True}, None),
            ("GetProfileList", {"currentProfileName": "Other"}, "PROFILE_MISMATCH"),
            ("GetSceneCollectionList", {"currentSceneCollectionName": "Other"}, "SCENE_COLLECTION_MISMATCH"),
            ("GetCurrentProgramScene", {"sceneName": "Other", "sceneUuid": "other"}, "PROGRAM_SCENE_MISMATCH"),
            ("GetSceneList", {"scenes": []}, "REGISTERED_SCENE_MISMATCH"),
            ("GetSceneItemList", {"sceneItems": []}, "SOURCE_MISMATCH"),
            ("GetSourceFilterList", {"filters": [{}]}, "SOURCE_FILTER_MISMATCH"),
            ("GetCurrentSceneTransitionCursor", {"transitionCursor": 0.5}, "TRANSITION_MISMATCH"),
            ("GetInputSettings", {"inputKind": "window_capture", "inputSettings": {
                **settings, "capture_audio": True}}, "AUDIO_POLICY_MISMATCH"),
            ("GetInputSettings", {"inputKind": "window_capture", "inputSettings": {
                **settings, "priority": 2}}, "SOURCE_SETTINGS_MISMATCH"),
            ("GetInputSettings", {"inputKind": "window_capture", "inputSettings": {
                **settings, "window": "Other:DifferentClass:test.exe"}}, "SOURCE_WINDOW_MISMATCH"),
            ("GetInputSettings", {"inputKind": "window_capture", "inputSettings": {
                **settings, "window": "Other:TestClass:other.exe"}}, "SOURCE_WINDOW_MISMATCH"),
            ("GetInputMute", {"inputMuted": False}, "AUDIO_POLICY_MISMATCH"),
            ("GetInputAudioTracks", {"inputAudioTracks": {
                **dict.fromkeys(map(str, range(1, 7)), False), "1": True}}, "AUDIO_POLICY_MISMATCH"),
        ]
        for changed, response, reason in cases:
            async with FakeObs() as peer:
                config = enrolled_config()
                target_responses(peer)
                if changed:
                    peer.responses[changed] = response
                client = ObsClient(RpcPolicy(config), lambda: peer.password)
                with (
                    self.subTest(changed=changed, reason=reason),
                    patch("secure_obs_mcp.obs_client.open_loopback", peer.dial),
                    patch("secure_obs_mcp.targets.inspect_window", return_value={"hwnd": 1, "pid": 2}),
                ):
                    try:
                        await client.connect()
                        targets = Targets(config, client)
                        if changed:
                            with self.assertRaises(ObsError) as caught:
                                await targets.verify(config.targets[0])
                            self.assertEqual(caught.exception.code, "TARGET_CHANGED" if reason else "STREAM_ACTIVE")
                            self.assertEqual(caught.exception.result().get("reason"), reason)
                        else:
                            state = await targets.verify(config.targets[0])
                            self.assertEqual(state["generation"], 1)
                        self.assertFalse(any(r in {"GetSourceScreenshot", "StartRecord", "SetCurrentProgramScene"}
                                             for r, _ in peer.calls))
                    finally:
                        await client.close()

    async def test_title_change_keeps_proved_window_and_lost_window_does_not_T19_T24(self):
        async with FakeObs() as peer:
            config = enrolled_config()
            target_responses(peer)
            client = ObsClient(RpcPolicy(config), lambda: peer.password)
            seen = {"inspect": 0, "confirm": 0}
            released = {"value": False}

            def inspect(expected):
                seen["inspect"] += 1
                if expected.title == "Replacement":
                    return {"hwnd": 9, "pid": 4, "created": "other"}
                if seen["inspect"] > 1:
                    raise ObsError("TARGET_CHANGED", reason="WINDOW_TITLE_NOT_FOUND")
                return {"hwnd": 7, "pid": 8, "created": "created-a"}

            def confirm(bound):
                seen["confirm"] += 1
                if released["value"] or bound["hwnd"] != 7 or bound["pid"] != 8:
                    raise ObsError("TARGET_CHANGED", reason="WINDOW_TITLE_NOT_FOUND")
                self.assertEqual(bound["class_name"], "TestClass")
                self.assertEqual(bound["created"], "created-a")
                return {"hwnd": 7, "pid": 8, "created": "created-a", "title": "Synthetic - Mine"}

            with (
                patch("secure_obs_mcp.obs_client.open_loopback", peer.dial),
                patch("secure_obs_mcp.targets.inspect_window", inspect),
                patch("secure_obs_mcp.targets.confirm_bound_window", confirm),
            ):
                try:
                    await client.connect()
                    targets = Targets(config, client)
                    first = await targets.verify(config.targets[0])
                    self.assertEqual(targets.approval_title("test"), "Synthetic")
                    second = await targets.verify(config.targets[0])
                    self.assertEqual(second, first)
                    self.assertEqual(targets.approval_title("test"), "Synthetic - Mine")
                    self.assertNotIn("Mine", str(second))
                    self.assertEqual(seen, {"inspect": 1, "confirm": 1})
                    released["value"] = True
                    with self.assertRaises(ObsError) as lost:
                        await targets.verify(config.targets[0])
                    self.assertEqual(lost.exception.result()["reason"], "WINDOW_TITLE_NOT_FOUND")
                    self.assertEqual(seen["inspect"], 1)
                    released["value"] = False
                    restored = await targets.verify(config.targets[0])
                    self.assertEqual(restored, first)
                    settings = peer.responses["GetInputSettings"]["inputSettings"]
                    settings["window"] = "Replacement:TestClass:test.exe"
                    replaced = await targets.verify(config.targets[0])
                    self.assertEqual(replaced["window"], {"hwnd": 9, "pid": 4, "created": "other"})
                    self.assertNotEqual(replaced, first)
                    self.assertEqual(seen["inspect"], 2)
                    self.assertFalse(any(name in {"GetSourceScreenshot", "StartRecord", "SetCurrentProgramScene"}
                                         for name, _ in peer.calls))
                finally:
                    await client.close()
