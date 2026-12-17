# Tool errors and statuses

These codes classify the local candidate's tool outcomes. MCP protocol errors from the transport are separate. Tool failures return fixed codes without raw exception or OBS text. Live compatibility remains unverified.

| Code | Meaning and action |
|---|---|
| `INVALID_ARGUMENT` | Input failed strict schema validation. Use the published tool fields and types. |
| `OBS_UNAVAILABLE` | OBS is not reachable or disconnected. Check OBS and the loopback configuration. |
| `AUTH_REQUIRED` / `AUTH_FAILED` | Missing challenge or credentials rejected. Check authenticated WebSocket and the local credential registration. |
| `UNSUPPORTED_RPC` | Missing tested capability or setting. Check the OBS build and release compatibility. |
| `TARGET_NOT_ALLOWED` | Target ID is absent from the allowlist. Use a registered target or ask the user to enroll it locally. |
| `TARGET_CHANGED` | Target validation failed or its state changed. Use the fixed diagnostic fields below when present. |
| `USER_DENIED` / `APPROVAL_TIMEOUT` | Local consent rejected, cancelled, unavailable, or the tool call ended before a choice. If the approval window is still open, choose there; the next matching request uses that choice. |
| `STREAM_ACTIVE` | OBS stream or virtual camera is active. Keep output control in OBS. |
| `RECORDING_NOT_OWNED` | The active recording has no confirmed owner through this session. Inspect it in OBS. |
| `BUSY` | A different process controls OBS or operations conflict. Check the existing client's state first. |
| `STATE_UNKNOWN` | Continuous ownership or the effect of a previous request cannot be proven. Check OBS manually before any new mutation. |
| `SESSION_NOT_FOUND` | The ID is unknown or the stored record expired. Check the user-managed recording directory. |
| `UNSAFE_PATH` / `DISK_LIMIT` | Storage policy failed or available space is too low. Check the local root and volume. |
| `INVALID_IMAGE` | OBS returned an invalid or over-limit PNG response. Check source state and capture dimensions. |
| `FINALIZING` | Status while a confirmed stop result is being validated. Query the same session later. |
| `FILE_NOT_FINALIZED` | OBS stopped but no valid new MKV was confirmed. Inspect files locally. The tool exposes no path for this result. |

## Target validation details

`TARGET_CHANGED` can include a machine-readable `reason` and a fixed `message` with a local recovery step. `obs_status` reports the same diagnostics under `setup_code`, `setup_reason` and `setup_message` when the connection is available but the setup check fails. Clients should continue to handle the top-level `code`.

| Reason | Validation that failed |
|---|---|
| `PROFILE_MISMATCH` | Active OBS profile |
| `SCENE_COLLECTION_MISMATCH` | Active OBS scene collection |
| `PROGRAM_SCENE_MISMATCH` | Active program scene when the operation requires it |
| `REGISTERED_SCENE_MISMATCH` | Registered scene identity in the collection |
| `SOURCE_MISMATCH` | Scene items, enabled source, or allowed input identities |
| `SOURCE_FILTER_MISMATCH` | Filter policy for the registered scene or source |
| `SOURCE_SETTINGS_MISMATCH` | Effective capture source settings |
| `SOURCE_WINDOW_MISMATCH` | OBS source's current window selector or its enrolled class and executable name |
| `AUDIO_POLICY_MISMATCH` | Capture audio, global input, source mute, or track policy |
| `TRANSITION_MISMATCH` | Cut and override policy, or confirmation of a completed scene switch |
| `WINDOW_TITLE_NOT_FOUND` | Selector title is not a proved window, or that window is gone |
| `WINDOW_AMBIGUOUS` | Multiple Windows title candidates |
| `WINDOW_NOT_VISIBLE` | Registered window is hidden, minimized, cloaked, or has no visible client area |
| `WINDOW_IDENTITY_MISMATCH` | Windows class or executable differs |
| `WINDOW_UNVERIFIED` | Windows identity or visibility could not be verified |
| `TARGET_STATE_CHANGED` | Verified state changed across approval or capture |

The validator reports the first failed check. It checks supported OBS and output status first, then profile, collection, scene, source policy and Windows identity. A collection mismatch can therefore mask a window mismatch until the registered collection is restored. Recording output parameter and directory checks use `UNSUPPORTED_RPC` or `UNSAFE_PATH`.

The diagnostic fields carry no configured or observed identifiers, settings, paths, or raw OBS text. Audit events retain the top-level code. [Local recovery steps](../TROUBLESHOOTING.md#recover-from-target-validation-failures)
