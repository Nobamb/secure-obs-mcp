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

## Project links

- [Documentation](docs/README.md) and [API reference](docs/reference/API.md)
- [Development specification](init/development-spec/README.md) and [contributing](CONTRIBUTING.md)
- [MIT license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md)
- [Security policy and vulnerability reporting](SECURITY.md)
