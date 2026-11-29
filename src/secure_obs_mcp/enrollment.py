"""Human-only, read-only OBS enrollment; saves a new policy without overwriting."""

import asyncio
import json
from pathlib import Path

from secure_obs_mcp.config import Config, Target, WindowIdentity, load_config
from secure_obs_mcp.credentials import read_password
from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.obs_client import ObsClient
from secure_obs_mcp.policy import RpcPolicy
from secure_obs_mcp.storage import Storage
from secure_obs_mcp.targets import Targets, obs_window_key


def toml_value(value: str | int | bool) -> str:
    if type(value) is bool:
        return "true" if value else "false"
    return json.dumps(value, ensure_ascii=True, allow_nan=False)


def render_config(config: Config) -> str:
    lines = ["schema_version = 1"]
    for name, model in (("storage", config.storage), ("policy", config.policy)):
        lines.extend(["", f"[{name}]"])
        lines.extend(f"{key} = {toml_value(value)}" for key, value in model.model_dump().items())
    if not config.targets:
        lines.insert(1, "targets = []")
    for target in config.targets:
        lines.extend(["", "[[targets]]"])
        values = target.model_dump()
        for key, value in values.items():
            if key not in {"window", "input_settings"}:
                lines.append(f"{key} = {toml_value(value)}")
        for key in ("window", "input_settings"):
            lines.append(f"[targets.{key}]")
            lines.extend(f"{toml_value(k)} = {toml_value(v)}" for k, v in values[key].items())
    return "\n".join(lines) + "\n"


async def verify_enrollment(base: Config, fields: dict) -> Config:
    window = WindowIdentity.model_validate(fields.pop("window"))
    storage = Storage(base.storage)
    await asyncio.to_thread(storage.check)
    obs = ObsClient(RpcPolicy(base), read_password)
    try:
        await obs.connect()
        profile = await obs.request("GetProfileList")
        collection = await obs.request("GetSceneCollectionList")
        if (profile.get("currentProfileName") != base.policy.profile
                or collection.get("currentSceneCollectionName") != base.policy.scene_collection):
            raise ObsError("TARGET_CHANGED")
        scenes = await obs.request("GetSceneList")
        inputs = await obs.request("GetInputList")
        scene_matches = [item for item in scenes["scenes"] if item.get("sceneName") == fields["scene"]]
        input_matches = [item for item in inputs["inputs"] if item.get("inputName") == fields["source"]]
        if len(scene_matches) != 1 or len(input_matches) != 1:
            raise ObsError("TARGET_NOT_ALLOWED")
        if input_matches[0].get("inputKind") != "window_capture":
            raise ObsError("TARGET_NOT_ALLOWED")
        target = Target.model_validate({**fields, "input_kind": "window_capture", "window": window,
            "scene_uuid": scene_matches[0]["sceneUuid"], "source_uuid": input_matches[0]["inputUuid"],
            "input_settings": {"window": obs_window_key(window), "priority": 1, "capture_audio": False}})
        candidate = Config.model_validate({**base.model_dump(), "targets": [*base.targets, target]})
        obs.policy = RpcPolicy(candidate)
        defaults = await obs.request("GetInputDefaultSettings", {"inputKind": "window_capture"})
        current = await obs.request("GetInputSettings", {"inputUuid": target.source_uuid})
        effective = {**defaults["defaultInputSettings"], **current["inputSettings"]}
        target = Target.model_validate({**target.model_dump(), "input_settings": effective})
        enrolled = Config.model_validate({**base.model_dump(), "targets": [*base.targets, target]})
        await Targets(enrolled, obs).verify(target, idle=True)
        return enrolled
    finally:
        await obs.close()


def enroll(config_path: Path, output_path: Path) -> None:
    base = load_config(config_path)
    fields = {key: input(prompt).strip() for key, prompt in [
        ("id", "New target ID: "), ("label", "Public label (no personal information): "),
        ("scene", "Exact dedicated scene name: "),
        ("source", "Exact window source name: ")]}
    fields["window"] = {key: input(prompt) for key, prompt in [
        ("title", "Exact window title: "), ("class_name", "Exact Windows class: "),
        ("executable", "Actual process executable absolute path: ")]}
    candidate = asyncio.run(verify_enrollment(base, fields))
    if input("Inspect the OBS preview. Type ENROLL to save this binding: ") != "ENROLL":
        raise ObsError("USER_DENIED")
    with output_path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(render_config(candidate))
