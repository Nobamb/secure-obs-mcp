# Configuration reference

**Status:** Schema 1 is implemented in local candidate `0.1.0a1`. See [local setup](../implementation/local-setup.md) for the file location, credential CLI and enrollment. The [OBS profile mapping](../implementation/profile-mapping.md) has source review and fake tests; live verification remains pending.

## User-controlled settings

| Field | Type and default | Validation |
|---|---|---|
| `schema_version` | Integer, required, `1` | Required and matched to a supported schema |
| `storage.root` | String, required | Existing absolute path to a user-trusted local NTFS directory. Exclude UNC, network, sync, device and reparse locations. Keep `screenshots`, `recordings` and `logs` separate. |
| `storage.min_free_bytes` | Integer, `1073741824` | Minimum recording volume reserve. A stronger user threshold is permitted. |
| `storage.max_record_bytes` | Integer, `2147483648` | Positive recording threshold up to 2 GiB. Observed output can exceed the threshold before OBS stops. |
| `policy.profile`, `policy.scene_collection` | Strings, required | Exact, dedicated OBS profile and scene collection |
| `policy.max_record_seconds` | Integer, `120` | 1–600 inclusive. One request may specify a smaller duration. Time starts at sending `StartRecord` and includes pauses. |
| `policy.require_local_approval`, `policy.allow_audio` | Booleans, `true` and `false` respectively | Only these values are supported. Changing them cannot weaken the required policy. |
| `targets` | Array of locally enrolled target records | Unique nonempty `id` and exact `scene`, `source` and `input_kind`, with expected OBS identifiers and Windows window identity from local enrollment. Missing or ambiguous target data disables that target. |

The endpoint is fixed at `ws://127.0.0.1:4455`. The approval window stays open until a button is chosen or the window is closed. A repeat grant lasts 2 hours or 40 screenshots and recording starts for the same proved window. The control transport limit is 1 MiB. PNG limits are 44 MiB per WebSocket message, 32 MiB decoded, and 4096 pixels per dimension. The recording watchdog runs every second. These are server policy limits.

## Illustrative TOML

The design example below omits required enrollment fields and is **not a usable target record**. Use the root `config.example.toml` for an empty policy, then the local enrollment command to create complete records. Each record also requires `label`, `scene_uuid`, `source_uuid`, `[targets.window]` (`title`, `class_name`, `executable`) and exact effective `[targets.input_settings]`. Only `window_capture` with `priority=1` and `capture_audio=false` is accepted. Missing fields disable the policy; unknown keys are rejected. Schema 1 stores the title checked during enrollment. The first resolution in a server process matches the OBS selector title to one visible window of the enrolled class and executable path, then binds that HWND and process identity to the connection. A later title-only change keeps that binding while the selector is unchanged. Each capture and recording start still needs local approval. All other effective source settings must match the policy.

```toml
schema_version = 1

[storage]
root = 'D:\ExampleCaptures'
min_free_bytes = 1073741824
max_record_bytes = 2147483648

[policy]
profile = 'AI Capture'
scene_collection = 'AI Capture'
max_record_seconds = 120
require_local_approval = true
allow_audio = false

[[targets]]
id = 'unity_game'
scene = 'Unity Game'
source = 'Unity Window'
input_kind = 'window_capture'
```

## Credentials and migration

Use the local Windows credential store registration flow. The current candidate does not implement the optional environment password fallback. Keep credentials out of TOML, MCP registrations, arguments, logs and version control. [Client setup](../installation/mcp-clients.md)

Reject missing, unsupported, or invalid schemas before enabling capture. The first build will explicitly document any supported migration. When upgrading across a schema change, back up local policy securely, run the versioned migration through a user-controlled local flow, and revalidate the full profile, window bindings, credentials, storage and safety defaults. Drop unknown settings only through a documented migration that reports them to the user. Keep a version-matched backup for rollback. [Release and rollback](../RELEASE.md)
