# R: Repository and documentation follow-up

Read-only GitHub issue inspection on 2026-11-28 UTC. All listed issues remain open; no comments, messages, edits or settings changes were sent. This local uncommitted change cannot provide a reviewed implementation commit yet.

| Issue | Local evidence prepared | Unfinished condition |
|---|---|---|
| [#3](https://github.com/Nobamb/secure-obs-mcp/issues/3) | SECURITY and release scope remain explicit | Administrator verification plus a real outside-account private-report form check; historical disabled state is not a current setting assertion |
| [#7](https://github.com/Nobamb/secure-obs-mcp/issues/7) | Hash locks, offline installation, local credential/enrollment CLI, setup/removal docs | Clean Windows account and both live client registration/removal runs |
| [#8](https://github.com/Nobamb/secure-obs-mcp/issues/8) | Strict MCP schemas, RPC allowlist, config boundary and stdio regression tests | Full live contract acceptance and linked reviewed implementation commit |
| [#9](https://github.com/Nobamb/secure-obs-mcp/issues/9) | Actual audit/ledger retention and no password environment fallback documented; synthetic output exclusion tests | Runtime OS network/log/client inspection |
| [#11](https://github.com/Nobamb/secure-obs-mcp/issues/11) | Failure codes and manual emergency stop documented, fake disconnect/retry behavior tested | Live forced-exit/manual stop reproduction |
| [#12](https://github.com/Nobamb/secure-obs-mcp/issues/12) | Reproducible installed-wheel build/test/lint commands, hash locks and contribution docs | External contributor/clean-account reproduction and reviewed commit |
| [#14](https://github.com/Nobamb/secure-obs-mcp/issues/14) | Local ignores, dependency audit, source/security review requirements | Administrator confirmation of Dependabot, Secret scanning, Push protection, code scanning, rulesets, reporting and Actions permissions |

The issue bodies record previous checks and reported settings, but those do not establish today's settings. No administrative control is newly marked enabled here. Use the [administrator checklist](../../init/REPOSITORY_SECURITY.md) and retain dated evidence before closing these items.

Local policy changes affect credentials, RPC allowlists, storage, approval, isolation and networking. A local Codex Security diff review found one shutdown race; its correction has a failing-before/passing-after regression and separate read-only patch review. Maintainer/security approval remains mandatory. No CI run, protected-branch enforcement test or attestation workflow has been represented as completed.
