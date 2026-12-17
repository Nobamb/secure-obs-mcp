# Changelog

## Unreleased

### Added

- Project README in English and Korean and a topic-based development specification.
- Security, privacy, installation, API, configuration, compatibility, testing, troubleshooting, contribution, and release documentation.
- GitHub issue and pull request templates, the initial repository security checklist, and local artifact ignore rules.
- Local `0.1.0a1` implementation: official MCP SDK v2 stdio, strict policy, native credential registration/enrollment, authenticated fixed-loopback OBS transport, Windows storage and approval boundaries, PNG checks, recording ownership/watchdog and retained terminal metadata.
- Installed-wheel unit/fake-OBS regression suite and local candidate packaging with dependency hashes, offline installation lock, package SBOM and notice inventory. Live OBS/client acceptance, performance and signed release provenance remain pending.
- Window capture troubleshooting for missing targets, black previews, changed window titles, and policy files. [README](README.md#window-capture-troubleshooting)

### Fixed

- The local approval window stays open until a button is chosen. One click can allow the same proved window for 2 hours and up to 40 screenshots and recording starts. A different window still needs a new approval, and the agent cannot skip or extend the grant. [API](docs/reference/API.md)
- A title-only change of a window this server has already proved no longer fails readiness or stops an owned recording. Closing, recreating, or replacing that window still fails closed until the current window is selected again. [Local setup](docs/implementation/local-setup.md#use-the-window-currently-selected-in-obs)
- OBS control now releases after a tool finishes or an owned recording is finalized. This fixes persistent `BUSY` responses when switching between connected MCP clients. Restart each client once after upgrading from an older build. [MCP client setup](docs/installation/mcp-clients.md#validate-and-switch-clients)

The first product prerelease, `v0.1.0-alpha.1`, is proposed. Released changes will include the date, the tag, affected features, migration requirements and known limitations. [Release policy](docs/RELEASE.md)
