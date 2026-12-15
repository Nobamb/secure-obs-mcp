"""Schema 1 local policy. No implicit enrollment or permissive migration."""

from pathlib import Path, PureWindowsPath
import re
import tomllib

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from secure_obs_mcp.errors import ObsError

GIB = 1024**3


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class StorageConfig(StrictModel):
    root: str = Field(min_length=3, max_length=1024)
    min_free_bytes: int = Field(default=GIB, ge=GIB)
    max_record_bytes: int = Field(default=2 * GIB, ge=1, le=2 * GIB)

    @field_validator("root")
    @classmethod
    def local_root(cls, value: str) -> str:
        path = PureWindowsPath(value)
        if (not path.is_absolute() or not re.fullmatch(r"[A-Za-z]:", path.drive)
                or ".." in path.parts or any(ord(c) < 32 for c in value)):
            raise ValueError("local root required")
        return value


class PolicyConfig(StrictModel):
    profile: str = Field(min_length=1, max_length=256)
    scene_collection: str = Field(min_length=1, max_length=256)
    max_record_seconds: int = Field(default=120, ge=1, le=600)
    require_local_approval: bool = True
    allow_audio: bool = False

    @field_validator("require_local_approval", "allow_audio")
    @classmethod
    def immutable_policy(cls, value: bool, info) -> bool:
        if value != (info.field_name == "require_local_approval"):
            raise ValueError("policy cannot be weakened")
        return value


class WindowIdentity(StrictModel):
    title: str = Field(min_length=1, max_length=512)
    class_name: str = Field(min_length=1, max_length=256)
    executable: str = Field(min_length=3, max_length=1024)

    @field_validator("executable")
    @classmethod
    def absolute_executable(cls, value: str) -> str:
        if not PureWindowsPath(value).is_absolute() or value.startswith("\\\\"):
            raise ValueError("local executable required")
        return value


class Target(StrictModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    label: str = Field(min_length=1, max_length=128)
    scene: str = Field(min_length=1, max_length=256)
    scene_uuid: str = Field(min_length=1, max_length=128)
    source: str = Field(min_length=1, max_length=256)
    source_uuid: str = Field(min_length=1, max_length=128)
    input_kind: str
    window: WindowIdentity
    # Locally reviewed effective OBS settings. Each approval binds the current window selector.
    input_settings: dict[str, str | bool | int]

    @field_validator("input_kind")
    @classmethod
    def reviewed_kind(cls, value: str) -> str:
        if value != "window_capture":
            raise ValueError("capture backend not reviewed")
        return value

    @field_validator("input_settings")
    @classmethod
    def exact_matching(cls, value: dict) -> dict:
        if (not isinstance(value.get("window"), str) or not value["window"]
                or type(value.get("priority")) is not int or value["priority"] != 1
                or value.get("capture_audio", False) is not False):
            raise ValueError("exact window matching and disabled audio required")
        return value


class Config(StrictModel):
    schema_version: int
    storage: StorageConfig
    policy: PolicyConfig
    targets: list[Target] = Field(default_factory=list, max_length=100)

    @field_validator("schema_version")
    @classmethod
    def version_one(cls, value: int) -> int:
        if value != 1:
            raise ValueError("unsupported schema")
        return value

    @field_validator("targets")
    @classmethod
    def unique_targets(cls, value: list[Target]) -> list[Target]:
        for field in ("id", "scene_uuid", "source_uuid"):
            if len({getattr(t, field) for t in value}) != len(value):
                raise ValueError("duplicate target binding")
        return value

    def target(self, target_id: str) -> Target:
        for target in self.targets:
            if target.id == target_id:
                return target
        raise ObsError("TARGET_NOT_ALLOWED")


def load_config(path: Path) -> Config:
    try:
        if path.stat().st_size > 128 * 1024:
            raise ValueError("oversized config")
        return Config.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, ValidationError):
        raise ObsError("INVALID_ARGUMENT") from None
