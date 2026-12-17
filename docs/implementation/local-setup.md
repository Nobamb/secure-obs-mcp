# Local setup for the candidate

**Status:** Implemented local interfaces; live OBS and client acceptance pending. Run these commands yourself in a local terminal. Never give an agent your OBS password.

1. Follow the [dedicated OBS preparation](../installation/obs-setup.md). Create an existing, trusted local NTFS capture root and its `screenshots`, `recordings` and `logs` directories. Exclude mapped drives, sync folders, reparse points and broad write permissions.
2. Copy `config.example.toml` to `config.local.toml` in the install directory and set the root, dedicated profile and collection. The example has no enrolled target.
3. Register the OBS password with the masked local prompt:

```powershell
.\.venv\Scripts\python.exe -I -m secure_obs_mcp.admin credential-set
```

The generic Credential Manager entry is `secure-obs-mcp/127.0.0.1:4455`. `credential-delete` removes that entry. There is no credential read/display command. The candidate does **not** implement the optional environment password fallback.

4. Create one dedicated Window Capture source in the active scene. Choose exact title matching (`priority=1` in OBS 33.0.3), disable capture audio, mute the source and disable all six source audio tracks. Disable all global Desktop Audio and Mic/Aux inputs. Use Cut with no scene override. Game Capture is not enabled in this candidate.
5. Enroll only the window you have inspected. This human-only flow resolves UUIDs from the exact scene/source names you enter in the approved profile/collection; it does not expose an agent-facing window inventory or alter OBS settings.

```powershell
.\.venv\Scripts\python.exe -I -m secure_obs_mcp.admin enroll-window --config config.local.toml --output config.enrolled.toml
```

The local prompts ask for the target ID, public label, exact OBS identities and Windows title/class/executable. The command reads only the approved source, compares effective settings and real window identity, then asks you to check the preview and type `ENROLL`. It creates a **new** policy file exclusively. Inspect it locally and select it as the server policy; the command never overwrites an existing policy. Use the actual process executable, which may differ from a launcher path.

6. By default the server reads `config.local.toml` from the parent of its dedicated `.venv`. To use the newly enrolled file or a different install layout, set `SECURE_OBS_MCP_CONFIG` to its absolute path in the local server environment. This variable identifies policy, never an OBS endpoint or password.

```powershell
$env:SECURE_OBS_MCP_CONFIG = 'C:\Tools\secure-obs-mcp\config.enrolled.toml'
.\.venv\Scripts\python.exe -I -m secure_obs_mcp
```

The server speaks MCP stdio, not interactive terminal commands. Register it in one client only after the [live acceptance plan](../../tests/manual/windows-acceptance.md) is approved. Without a valid config, only status and target-list tools are listed. A loaded config exposes all nine schemas; unsupported capabilities still fail closed at execution.

Credentials, policy and captures are user-controlled local data. Keep the policy outside public artifacts. The enrollment output contains window identity and private paths and must not be posted to an issue.

## Use the window currently selected in OBS

OBS 33.0.3 window capture keeps the HWND it already found until that window is destroyed or the source settings change. After this server has proved that window, a later title-only change keeps the same target: `obs_status` stays ready, and an owned recording is not stopped for the title change. The next capture or recording still requires local approval, and the dialog shows the current title. The proof stays in memory while the same OBS process is still the connected peer. A websocket reconnect does not clear it. It is dropped when that process is gone.

Reselect the current window in the existing source when this server process has not proved the window, or when the window was closed, recreated, or its process, class, or executable changed. Keep the exact-title match priority and check the preview before approving. A different class, executable, or source uses the full enrollment flow. The existing policy works for a title change without an update or a client restart.

### Refresh an enrolled window title

To refresh the title saved in a policy file for use with a build that requires the enrollment title, run the local command below with the existing target ID.

```powershell
.\.venv\Scripts\python.exe -I -m secure_obs_mcp.admin rebind-window --config config.enrolled.toml --target-id unity_game --output config.rebound.toml
```

The command reads the newly selected title from OBS and verifies it against Windows using the enrolled class and executable path. It requires the same registered scene, source and capture settings apart from the window selector. Check the preview and type `REBIND` to save the replacement policy. Set `SECURE_OBS_MCP_CONFIG` in the client's local configuration to the new file's absolute path, restart its MCP connection, and check `obs_status` before requesting capture. Keep the previous policy for rollback.
