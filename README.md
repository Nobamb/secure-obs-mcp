# Secure OBS MCP

[한국어](README.ko.md)

Secure OBS MCP is a Windows-first project for capturing approved application windows in OBS Studio from a local Codex or Claude Code session. It is designed for workflows such as capturing a Unity UI change or recording a short gameplay test.

**Status:** Local implementation candidate `0.1.0a1` with an installed-wheel unit/fake-OBS suite. No published release or live-verified OBS/client combination exists. [Implementation progress and remaining gates](docs/implementation/README.md)

## How it works

Local MCP client → stdio → policy and local approval → authenticated OBS WebSocket on 127.0.0.1:4455 → local capture folder

The implemented tools check OBS status, list and select preapproved targets, save PNG screenshots, and start, pause, resume, stop, or query owned recordings. Capture responses contain file metadata. The initial scope excludes streaming, camera and microphone activation, full-display capture, remote OBS, arbitrary OBS commands, and file uploads. The current candidate targets OBS 33.0.3 Window Capture and Python 3.14; live acceptance remains pending.

## Getting started

1. Check the [compatibility matrix](docs/COMPATIBILITY.md) for the Windows, OBS, Python, and local client versions tested with a build.
2. When a verified build is available, follow the [installation guide](docs/installation/README.md) to set up an isolated Python environment, authenticated OBS WebSocket, and a dedicated silent capture profile.
3. Enroll the approved capture window once, then register the build once in each local MCP client you plan to use. Open a new client session and ask it to check `obs_status`. [Client registration](docs/installation/mcp-clients.md)

For local development, use the [hash-checked setup and test commands](docs/implementation/development.md). Live captures and client registration require a separately approved [acceptance run](tests/manual/windows-acceptance.md).

For everyday use, keep OBS and the enrolled window open. Ask your registered client for a capture and approve the Windows prompt when it appears.

> Record the approved Unity Game window for 5 seconds, then tell me the saved file's relative path.

The MCP policy governs requests sent through this server. Other tools running under the same Windows account may have independent access to OBS and the saved files. OBS network exposure depends on the host firewall and router settings. [Threat model](docs/security/THREAT_MODEL.md) · [Privacy and local data](docs/PRIVACY.md)

## Window capture troubleshooting

1. **The window is missing in OBS.** Open the target on the same Windows desktop as OBS and restore it if minimized. Reopen **Window Capture → Properties** and check **Window** again. If Unity's Game view is docked, drag the Game tab out into its own window to capture just that view. [Unity window layout](https://docs.unity3d.com/6000.5/Documentation/Manual/CustomizingYourWorkspace.html)
2. **The preview is black.** Check the full title in **Window Capture → Properties → Window**. Unity's main editor window title can change when it loads another scene, so exact title matching can leave OBS looking for the old title. Select the current window. If **Automatic** still produces a black preview, try **Modern (WGC)**. In a local check with OBS 33.0.3, this restored the preview of a Unity editor running in DX12. Confirm that OBS shows the intended content before requesting capture. [OBS Window Capture](https://obsproject.com/kb/window-capture-sources)
3. **OBS shows the right preview, but MCP returns `TARGET_CHANGED`.** Check the reason from `obs_status`. After this server has verified a window, a later title-only change on that same window stays ready and does not stop an owned recording. Each new capture or recording still needs local approval, and the dialog shows the current title. If this server process has not verified that window, or the window was closed, recreated, or its process changed, select the current window in the existing source and check the preview. Keep exact title matching enabled in OBS. A different class, executable, or other source setting needs local re-enrollment. [Error codes](docs/reference/error-codes.md) · [Local enrollment](docs/implementation/local-setup.md)
4. **`obs_list_targets` is empty.** Check that the current MCP client is loading the policy file that contains the enrolled target. After changing the policy file or its configured path, restart that client and check the list again. [Client configuration](docs/installation/mcp-clients.md)
5. **A tool returns `BUSY`.** Another MCP client may be running a tool or finalizing a recording. Wait until it finishes, then retry on the same connection. After upgrading from an older build, restart each client once so its MCP server uses the update. [BUSY troubleshooting](docs/TROUBLESHOOTING.md)

## Project links

- [Documentation](docs/README.md) and [API reference](docs/reference/API.md)
- [Development specification](init/development-spec/README.md) and [contributing](CONTRIBUTING.md)
- [MIT license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md)
- [Security policy and vulnerability reporting](SECURITY.md)
