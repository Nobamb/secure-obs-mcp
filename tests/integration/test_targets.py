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
        for changed in [None, "GetStreamStatus", "GetSceneItemList", "GetCurrentSceneTransitionCursor",
                        "GetInputSettings", "GetInputMute", "GetInputAudioTracks"]:
            async with FakeObs() as peer:
                config = enrolled_config()
                target_responses(peer)
                if changed:
                    peer.responses[changed] = {"GetStreamStatus": {"outputActive": True},
                        "GetSceneItemList": {"sceneItems": []},
                        "GetCurrentSceneTransitionCursor": {"transitionCursor": 0.5},
                        "GetInputSettings": {"inputKind": "window_capture", "inputSettings": {
                            **config.targets[0].input_settings, "capture_audio": True}},
                        "GetInputMute": {"inputMuted": False},
                        "GetInputAudioTracks": {"inputAudioTracks": {
                            **dict.fromkeys(map(str, range(1, 7)), False), "1": True}}}[changed]
                client = ObsClient(RpcPolicy(config), lambda: peer.password)
                with patch("secure_obs_mcp.obs_client.open_loopback", peer.dial), patch(
                        "secure_obs_mcp.targets.inspect_window", return_value={"hwnd": 1, "pid": 2}):
                    await client.connect()
                    targets = Targets(config, client)
                    if changed:
                        with self.assertRaises(ObsError):
                            await targets.verify(config.targets[0])
                    else:
                        state = await targets.verify(config.targets[0])
                        self.assertEqual(state["generation"], 1)
                    self.assertFalse(any(r in {"GetSourceScreenshot", "StartRecord", "SetCurrentProgramScene"}
                                         for r, _ in peer.calls))
                    await client.close()
