# A–S implementation progress

Local work started 2026-11-28; continuation 2026-11-29 KST. Base checkout: `ba41310`; changes are uncommitted. The source guide is the user-provided `work_process/secure-obs-mcp-implementation-guide.md` (ignored local work material). This record follows its A–S ordering without treating unrun gates as complete.

| Stage | Implemented/prepared | Verified here | Still required |
|---|---|---|---|
| A | Package, SDK v2 stdio entry, exact dependencies and hash locks | Installed wheel, real MCP initialization, hostile cwd/PYTHONPATH isolation | Clean-account acceptance |
| B | Strict schema 1, exact target enrollment records, empty example | Invalid types/settings, non-enrolled targets, title-priority regression | Complete live enrollment |
| C | Masked local Credential Manager set/delete CLI | Fake-store errors and native unique synthetic Unicode entry roundtrip/delete; user completed local registration and runtime authentication succeeded without displaying the password | Both client lifecycles |
| D | Authenticated fixed IPv4 loopback, limits, no proxy/redirect/compression | Fake authentication, IDs, capabilities; transport argument assertions; authenticated read-only live OBS checks | Both client lifecycles and process network trace |
| E | Nine strict schemas, metadata results, send-layer RPC policy | MCP stdio and zero prohibited send counts | Both real client versions |
| F | Held Windows directory/file handles, NTFS/root checks, exclusive PNG, MKV checks | Real junction rejection, collision preservation, out-of-root/existing-file rejection | Broader filesystem/filter/sync-provider matrix |
| G | Single-use approval and per-user global mutex | Expiry/cancel/binding; two server processes return BUSY | Actual interactive approval UI and cross-login-session check |
| H | Exact profile, collection, single source, audio/filter/transition checks, window identity | Fake target refusal and real synthetic window duplicate/minimize/rename tests | Actual OBS renderer/preview identity |
| I | Per-capture PNG connection, CRC/decode/dimension checks, metadata save | Valid >1 MiB image; decoded/44 MiB transport/pixel limits; control remains available | Live PNG picture check |
| J | Fixed OBS 33.0.3 profile mapping and silent-source checks | Source review, valid fake profile and missing-key rejection | Live key semantics, file location and silence |
| K | Recording state, continuous ownership, cancellation tracking | Both start event orders, missing event refusal, manual replacement protection | Live pause/output behavior and interruption |
| L | Monotonic deadline, independent one-second watchdog, size/disk stops | Pause-inclusive time; size/disk; approval worker does not block stop | Live stop latency/overshoot |
| M | New stable MKV checks, atomic terminal ledger, bounded retention and offline queries | Auto-stop/re-stop/restart; event-only stop; contradictory paths and persistence failures | Live playback and broader late-event scenarios |
| N | Fixed-field rotating audit, sanitized public results | Secret/media/path exclusion in synthetic stdio/audit; bounded rotation | Live process/network inspection; audit unavailable before usable storage |
| O | Installed-wheel unit and real MCP/fake-OBS integration | [46 tests passed](test-results.md), Ruff and whitespace passed | Expanded adversarial matrix; not a claim every T-ID is fully accepted |
| P | [Exact Windows/client acceptance plan](../../tests/manual/windows-acceptance.md); user authorized execution on 2026-11-29 and chose manual OBS setup | Installed OBS 33.0.3, Codex CLI 0.172.0, Claude Code 2.1.332 checked; local NTFS root checked; user reported synthetic preview; authenticated read-only scene/source, filter, audio and transition checks passed; source mute hotkey and six disabled tracks confirmed | Restore minimized synthetic window for remaining native checks, human enrollment, then live captures/client lifecycle; clean-account run remains separate |
| Q | [Measurement sheet and formulas](../../tests/manual/performance.md) | Not run | Approved Unity workload/hardware, nine trials, twenty PNGs, idle samples |
| R | API/setup/privacy/contribution docs and [issue follow-up](repository-follow-up.md) | Runtime/build dependency audits clean; local diff review found one shutdown race, corrected with regression and patch review | Maintainer/security approval; administrator-only controls and outside-account reporting form |
| S | Wheel/sdist, hash-checked runtime wheelhouse, install lock, package SBOM/inventory/manifest | Local offline install performed; final candidate checks recorded separately | Reviewed commit/tag, full native notices/SBOM, clean-account acceptance, provenance and release approval |

There was no commit, push, release publication, global installation, agent-driven real OBS mutation/capture, MCP client registration, or Unity modification. P-stage setup is now user-authorized; the user chose to prepare OBS manually after app-control approval timed out. A synthetic window and ignored local policy/capture folders are ready; no actual OBS credential has been read by the agent. The development and offline environments are local repository artifacts. Known test failures and corrections are recorded in [results](test-results.md) and individual [lessons](../../init/rules/lessons/2026-11-28-upstream-window-enum.md).

The candidate is **not operationally accepted**. P and Q are executable plans, not completed trials. S is local staging, not a release. Credentials, allowlists, storage, local approval, isolation, networking and provenance require separate security review before merge/publication.
