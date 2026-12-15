"""Human-only OBS enrollment and title refresh. Writes only new policy files."""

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
    # JSON's surrogate escapes for non-BMP characters are invalid in TOML.
    return json.dumps(value, ensure_ascii=False, allow_nan=False).replace("\x7f", "\\u007f")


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
        await Targets(base, obs).verify_context()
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


async def verify_rebinding(base: Config, target_id: str) -> Config:
    target = base.target(target_id)
    await asyncio.to_thread(Storage(base.storage).check)
    obs = ObsClient(RpcPolicy(base), read_password)
    try:
        await obs.connect()
        await Targets(base, obs).verify_context()
        response = await obs.request("GetInputSettings", {"inputUuid": target.source_uuid})
        settings = response.get("inputSettings")
        if response.get("inputKind") != target.input_kind or not isinstance(settings, dict):
            raise ObsError("TARGET_CHANGED", reason="SOURCE_SETTINGS_MISMATCH")
        selector = settings.get("window")
        if not isinstance(selector, str):
            raise ObsError("TARGET_CHANGED", reason="SOURCE_WINDOW_MISMATCH")
        title = selector.partition(":")[0].replace("#3A", ":").replace("#22", "#")
        if not 1 <= len(title) <= 512:
            raise ObsError("TARGET_CHANGED", reason="SOURCE_WINDOW_MISMATCH")
        window = WindowIdentity.model_validate({**target.window.model_dump(), "title": title})
        if selector != obs_window_key(window):
            raise ObsError("TARGET_CHANGED", reason="SOURCE_WINDOW_MISMATCH")
        rebound = target.model_copy(update={"window": window,
            "input_settings": {**target.input_settings, "window": selector}})
        candidate = base.model_copy(update={"targets": [rebound if item.id == target_id else item
                                                        for item in base.targets]})
        await Targets(candidate, obs).verify(rebound, idle=True)
        return candidate
    finally:
        await obs.close()


def save_policy(candidate: Config, output_path: Path, confirmation: str) -> None:
    if input(f"Inspect the OBS preview. Type {confirmation} to save this binding: ") != confirmation:
        raise ObsError("USER_DENIED")
    contents = render_config(candidate).encode("utf-8")
    with output_path.open("xb") as file:
        file.write(contents)


def enroll(config_path: Path, output_path: Path) -> None:
    base = load_config(config_path)
    fields = {key: input(prompt).strip() for key, prompt in [
        ("id", "New target ID: "), ("label", "Public label (no personal information): "),
        ("scene", "Exact dedicated scene name: "),
        ("source", "Exact window source name: ")]}
    fields["window"] = {key: input(prompt) for key, prompt in [
        ("title", "Exact window title: "), ("class_name", "Exact Windows class: "),
        ("executable", "Actual process executable absolute path: ")]}
    save_policy(asyncio.run(verify_enrollment(base, fields)), output_path, "ENROLL")


def rebind(config_path: Path, output_path: Path, target_id: str) -> None:
    base = load_config(config_path)
    save_policy(asyncio.run(verify_rebinding(base, target_id)), output_path, "REBIND")
