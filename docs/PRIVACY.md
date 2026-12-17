# Privacy and local data

This describes the local `0.1.0a1` implementation. Synthetic MCP, audit and file tests verify selected data boundaries; live network/process inspection and client-provider handling remain unverified. [Evidence](implementation/test-results.md)

| Data | Location or recipient | Retention and removal |
|---|---|---|
| PNG screenshots and MKV recordings | User-selected local NTFS root under `screenshots/` and `recordings/` | The user keeps and removes finished files. MCP has no remote upload or media deletion tool. |
| Audit events | Local `logs/audit.jsonl` under the capture root | Current file up to 1 MiB plus three rotated files; fixed time/tool/approval/code/relative-file fields. Logging begins once storage preparation succeeds. Bootstrap calls without usable storage emit no local audit. The user can remove logs after the server stops. |
| Recording result metadata | Capture root `logs/sessions-v1.json` | At most 100 entries; entries aged 24 hours are not returned. Physical pruning runs on load/query/write and every 60 seconds after storage preparation. While the process is stopped, old bytes remain until the next preparation; users may remove the ledger after shutdown. |
| Target settings and OBS credential | User-controlled local configuration and Windows Credential Manager; no password environment fallback in this candidate | The user removes settings and credential entries locally on uninstall. Revoke or rotate the password in OBS if exposed. |
| Tool metadata | The local client and any infrastructure that processes its conversation or tool results | The client or provider controls retention. Tool results can include approved target labels, relative file names, sizes, status, and opaque session IDs. |

## Consent and transmission

Each screenshot and recording start requires a local approval tied to the named target and proved window. One click can cover that request only, or the same window for 2 hours and up to 40 later screenshots and recording starts. It supplies no permission to share the resulting file or expand the approved source.

The intended MCP runtime network traffic is the authenticated connection to OBS on `127.0.0.1:4455`. The build should have no telemetry, remote error collection, background downloads, direct upload, or image/video data in normal tool results. Client processing and OBS's own network activity are separate. A cloud-backed client can read files through its own tools, and a sync client can independently upload a capture stored in its folders. [Threat model](security/THREAT_MODEL.md#limits-of-isolation) · [Network and log verification](testing/security-tests.md)

## Share diagnostic details safely

Share the tool name, the structured error code, a coarse timestamp, app and OS versions, and steps you can repeat with a synthetic window. Use placeholder target names and paths. Remove OBS passwords and authentication messages, full JSON responses, raw logs, personal window titles, and all original media. For possible security bugs, follow the [security reporting policy](../SECURITY.md).
