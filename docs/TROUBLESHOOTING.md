# Troubleshooting

This guide describes the local candidate's recovery contract. Fake-peer tests exercise selected failures; live OBS and client recovery remain unverified. See the [implementation evidence](implementation/README.md) and exact candidate OBS mapping before testing.

## Emergency stop

1. Switch to the OBS Studio window and check the active recording and profile. A recording can continue after the MCP process is killed or the connection is lost.
2. If the active recording should end, click **Stop Recording** in OBS. Wait for the REC indicator to clear and let OBS finish writing. Confirm that the file was created and plays locally in the dedicated recording folder.
3. Keep the old session ID for any locally stored result. A reconnect cannot reconstruct ownership of the active recording. Start a new MCP session only after OBS is visibly idle and the target, profile and storage checks pass.

## Diagnose and recover

| Symptom | Checks and recovery |
|---|---|
| Client cannot start the server | Check the exact absolute interpreter path, installed module, and `-I -m secure_obs_mcp` arguments. Check the local registration scope. Use the pinned environment from the release. |
| `OBS_UNAVAILABLE` | Confirm OBS is running with WebSocket enabled on port 4455 and loopback is reachable. Keep authentication and the LAN firewall restriction in place. |
| `AUTH_REQUIRED` or `AUTH_FAILED` | Turn on OBS WebSocket authentication if missing. Register or rotate the credential locally and stop repeated attempts until it is corrected. |
| `UNSUPPORTED_RPC` | Compare the exact OBS and bundled WebSocket versions to the release matrix. Restore a verified build or wait for updated support. |
| Black PNG or minimized window | Check the exact program scene and approved source in the local OBS preview. Restore the target window and check the tested capture mode. A file can be structurally valid while its picture is unusable. Retest locally using a visible synthetic pattern. |
| `TARGET_CHANGED` | Use the response's fixed reason and message, then follow the local checks below. |
| `STREAM_ACTIVE` | Check streaming and virtual camera state in OBS. Resume capture attempts only after both outputs are inactive. |
| `UNSAFE_PATH`, `DISK_LIMIT`, or `FILE_NOT_FINALIZED` | Verify the local NTFS root, folder permissions, free space, and OBS recording directory and MKV settings. Inspect the actual file locally. Preserve any existing files and avoid retrying until OBS state is known. |
| `BUSY` | Check whether another MCP client is working, recording or saving its result. Retry after it finishes. If OBS is idle and `BUSY` persists, check whether any client is still running an older build and restart that client with the updated build. |
| Approval or tool request times out | Check whether the local dialog was dismissed or expired. If the request may already have been sent, inspect OBS and query the existing session if known. Avoid replaying start, pause, resume or stop while the outcome is ambiguous. |
| `STATE_UNKNOWN` after reconnect or manual change | Check OBS manually and follow the emergency stop procedure if needed. An active recording may have been started independently. |
| `FINALIZING` or `SESSION_NOT_FOUND` | During finalization, query the same session again. If the ID expired or is unknown, use the local recording folder and OBS state. |

## Recover from target validation failures

If `obs_status` shows `policy_ready: false`, read `setup_code`, `setup_reason` and `setup_message` where present. Operation errors such as `obs_select_target` use `code`, `reason` and `message`. Use the first reported failure to guide local recovery and check again after correcting it. If a previous operation's outcome is uncertain, inspect OBS and the existing session before retrying. The local build `0.1.0a1+1` reports `server_version` in `obs_status`. If a normal status response omits it, check the interpreter registered for that client and project, install the updated wheel there, and open a new MCP connection before rechecking the existing policy. [Client setup](installation/mcp-clients.md#validate-and-switch-clients) · [Diagnostic reasons](reference/error-codes.md#target-validation-details)

1. For profile or scene collection failures, choose the registered entry in OBS under **Profile** or **Scene Collection**. Check the active program scene in the **Scenes** panel and verify the preview.
2. For scene, source, audio or transition failures, check the local policy and the registered scene in OBS. Verify the enabled Window Capture source, filters, audio settings and Cut transition before trying again.
3. For a window failure, open or restore the intended window, resolve duplicate titles, and check the OBS preview. A title-only change does not need a new selection after this server has proved that same window. If `WINDOW_TITLE_NOT_FOUND` remains, the server has not proved the window, or the window was closed or recreated: reselect it in the existing OBS source and check `obs_status`. Approve the next capture locally when the preview is correct. [Use the window currently selected in OBS](implementation/local-setup.md#use-the-window-currently-selected-in-obs)

For Unity gameplay recordings, use a standalone development build (Player) with a stable window title when available. If recording the Editor, enter the intended layout and Play state before selecting the window in OBS. Select the current title as OBS shows it, including a graphics suffix such as `<DX12>`. A later scene change can rename that same window. After this server has proved it, the rename stays on the existing policy and does not stop an owned recording; approve the next request locally. Undocking the Game tab can create a separate window. Check that the preview shows the Game view you intend to record. A change of window class or executable requires full enrollment. If the enrolled scene is already active and `policy_ready` is true, request recording directly with its local approval. [Local enrollment](implementation/local-setup.md)

## Information to include in a normal bug report

Include the project version or commit, Windows build, OBS and WebSocket versions, MCP client version, tool name, structured error code and fixed reason if present, stage of the workflow, and minimal synthetic steps. Remove credentials, raw logs, private paths, window titles and original captures. Use the private reporting instructions for vulnerabilities. [Privacy](PRIVACY.md) · [Security policy](../SECURITY.md)
