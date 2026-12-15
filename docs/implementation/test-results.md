# Local candidate test results

The Windows x64 / CPython 3.14.5 local build `0.1.0a1+1` passed all 55 installed-wheel tests, Ruff and `git diff --check` using `.\.venv\Scripts\python.exe -I scripts/check.py`. Stdio checks matched the handshake and status versions to the installed package and verified status during an OBS authentication failure. The fake OBS workflow used a changed title with a `<DX12>` suffix and the original policy. A different selection during approval still sent no `StartRecord` (T01, T05, T06, T10, T16, T19, T23, T24, T27).

Read-only checks against OBS 33.0.3 / WebSocket 5.7.6 found that both registered client environments ran an older `0.1.0a1` build and returned `policy_ready: false`. After offline installation into the two environments, fresh stdio connections using each client's registration returned `server_version: 0.1.0a1+1` and `policy_ready: true` with the existing policy and a Unity title different from the enrolled title. Already-running connections need to be reopened. This check covers readiness (T01, T06, T19). Live Unity recording and playback were not run in this check. [Unity lesson](../../init/rules/lessons/2026-12-15-unity-window-title-friction.md)

On 2026-12-15 KST, a fresh stdio connection using the registered Codex interpreter and policy returned `server_version: 0.1.0a1+1` and `policy_ready: true` with OBS 33.0.3 / WebSocket 5.7.6. The dedicated OBS preview showed the Unity 6.5 Game view in Play mode. After user approval in the local dialog, `obs_record_start` with `duration_seconds=5` entered `RECORDING`, then `obs_record_status` returned `FINISHED / TIME_LIMIT` and OBS reported recording inactive. Windows Media Player showed the expected Game view from the saved MKV. FFmpeg decoded all 300 frames at 1920×1080 and 60 fps and measured a 5.05-second duration. The AAC track decoded to silence. MCP reported `limit_exceeded=true`. This run covers readiness and the five-second Unity recording and playback path (T01, T06, T10, T19, T20, and part of T21). The full ten-second, two-client T21 procedure remains pending.

The 2026-12-15 follow-up passed 55 tests, Ruff and `git diff --check` on Windows x64 with CPython 3.14.5 using `.\.venv\Scripts\python.exe -I scripts/check.py`. The installed-wheel stdio test captured with the existing policy after selecting a renamed window in fake OBS. Changing the selected window during approval sent no `StartRecord`. The native Windows test rejected an executable with the enrolled name at a different path. Recording tests rejected screenshot and resume requests after the approved window identity changed and confirmed the watchdog's `SAFETY_CHANGE` stop (T01, T05, T06, T07, T10, T11, T16, T19, T23, T24).

A direct read-only status check using the follow-up wheel and the existing client policy returned `policy_ready: true` in OBS 33.0.3 / WebSocket 5.7.6. A separate live check used the installed wheel over MCP stdio, the dedicated OBS profile, and a synthetic source whose current title differed from its test policy. With one local approval, a three-second request finished as `FINISHED / TIME_LIMIT`. Repeating stop returned the same result and OBS reported inactive recording. FFmpeg decoded the entire 3.02-second MKV, and the decoded image contained the expected synthetic color pattern. The result reported `limit_exceeded=true`, consistent with the previous short-recording check. OBS was restored to the prior scene collection. This check covers the renamed-window recording path (T10, T19, T21). The full live acceptance plan remains pending.

On 2026-12-15 KST, `.\.venv\Scripts\python.exe -I scripts/check.py` built and installed the wheel on Windows x64 with CPython 3.14.5. All 54 tests, Ruff and the tracked whitespace check passed. The stdio tests confirmed fixed readiness diagnostics, including scene collection and renamed-window failures, without scene switch or recording requests. The local rebinding tests confirmed that only the title and exact selector change, different source settings and unverified windows are refused, and confirmation is required before writing a new policy. The native synthetic window test confirmed that the old title fails and the updated exact title resolves to the same window (T01, T05, T06, T12, T16, T19, T23, T24). The Unity Editor and live OBS recovery procedure remain pending. [Unity lesson](../../init/rules/lessons/2026-12-15-unity-window-title-friction.md)

The 2026-12-03 Codex stop-confirmation candidate passed 49 unit and fake-OBS tests on Windows x64 with CPython 3.14.5. The new regression reproduced `STATE_UNKNOWN` on the previous wheel and passed on the separately installed, hash-checked candidate. The mock reports STOPPED before the output becomes inactive. The test confirms one stop request and finalization only after both observations. Missing stop events, continuing active output, and replacement recordings stay unconfirmed (T14/T21). Local approval accepts only the exact successful reply from its subprocess. Cancellation closes that process and the watchdog continues to enforce the recording deadline (T05/T23).

Live follow-up on OBS 33.0.3 / WebSocket 5.7.6: a locally approved Codex three-second recording finished as `FINISHED / TIME_LIMIT`. The MKV was about 3.02 seconds and decoded successfully. The result retained `limit_exceeded=true`. The Claude connection read the same final result after the Codex recording ended. After switching the Codex registration, a new stdio connection verified the installed wheel and loaded the enrolled target. This was a short recovery check (T10/T15/T18/T21), with the complete live acceptance suite still pending.

On 2026-12-03 KST, Windows x64 and CPython 3.14.5 ran `python -I -m unittest discover -s tests` against separate offline, hash-checked environments for main `fc06257` and the local diagnostic change. Each passed 46 tests. Ruff and `git diff --check` passed. The restricted run hit directory-handle and synthetic Credential Manager failures on both builds. The rerun with normal Windows access passed both suites.

- **T06, T12, T19, T24** — Extended the existing fake-OBS and synthetic Windows tests to assert the diagnostic reason for profile, scene collection, program and registered scenes, source, audio, transition and window checks. Wrong collection preceded a renamed-window result in stdio. Neither failure sent `StartRecord`.
- **T15, T16, T27** — Both installed builds passed the existing two-server control handoff and isolated-launch tests. The diagnostic build returned the same fixed reason and message in the structured and text responses. Its audit retained the base code and recorded no approval, and the synthetic private collection value stayed out of the responses and logs.

These diagnostic results cover the offline run. See the live follow-up above for Unity recovery and Codex registration. [Diagnostic issue](https://github.com/Nobamb/secure-obs-mcp/issues/51) · [Installation follow-up](https://github.com/Nobamb/secure-obs-mcp/issues/54)

On 2026-12-02 KST, the installed-wheel check on Windows passed all 46 tests, Ruff and whitespace checks. The T15 regression kept two stdio MCP servers connected to fake OBS. It returned `BUSY` during recording and file finalization, then handed off OBS control and made the saved result available through the existing connections after both automatic and manual stops. Live OBS handoff and cross-Windows-session checks remain pending. [Controller lock lesson](../../init/rules/lessons/2026-12-02-installed-controller-lock.md)

## 2026-11-28 to 2026-11-29 baseline

Product `0.1.0a1`, uncommitted working tree based on `ba41310`. Runs began 2026-11-28 UTC and continued 2026-11-29 KST. Environment: Windows 11 build **10.0.26300**, AMD64, CPython **3.14.5**, MCP SDK **2.3.0**, websockets **15.0.1**, Pillow **13.0.0**. Fake OBS advertises 33.0.3/5.6.3/RPC 1; these are synthetic values, not detected live versions. MCP stdio tests negotiate **2025-11-25**.

Command: `.\.venv\Scripts\python.exe -I scripts/check.py`.

Latest run: **PASS — 46 tests**, Ruff, wheel build/install and `git diff --check`. Windows handle tests ran outside the restrictive agent filesystem sandbox with approved access; no administrator privileges were required. The native credential test creates and removes a unique synthetic entry and never reads the user's OBS entry.

The test method count is not an acceptance-ID pass count. Coverage below distinguishes observed assertions from unrun conditions.

| ID | Observed automated evidence | Acceptance still pending |
|---|---|---|
| T01 | PASS: initialization/tools/status; fake request capability/ID checks | Actual OBS versions/status in both clients |
| T02 | PASS: no challenge/wrong synthetic password; native synthetic credential roundtrip; authenticated read-only live OBS connection after human registration | Both client lifecycles and absent-server environment |
| T03 | PASS: fixed numeric IPv4 socket and proxy/compression/redirect denial assertions | OS connection monitoring and adversarial HTTP redirect peer |
| T04 | PASS: unknown tools/fields/types and forbidden send counts zero | Broader malformed MCP envelope matrix |
| T05 | PASS: fake approval arguments, token binding, reuse, expiry and cancellation checks | Actual UI deny/close/timer behavior |
| T06 | PARTIAL PASS: config policy, source/scene rejection, exact title enum, profile-key checks | Full live source/filter/audio/backend matrix |
| T07 | PASS (mock): >1 MiB PNG saved through real MCP and NTFS, metadata only | Actual target picture and viewer check |
| T08 | PASS: invalid Base64/MIME, corruption/truncation, excess pixels | Expanded PNG corpus/fuzzing |
| T09 | PASS: reserved/path boundaries, native junction, no overwrite, outside-path rejection | Broader symlink/reparse/cloud/filter matrix |
| T10 | PASS (mock): start/status/stop and validated synthetic MKV metadata | OBS REC, playable video; fixture MKV is intentionally not playable |
| T11 | PASS (mock): pause/resume preserve deadline; missing event refuses ownership | Real output-mode pause support and manual operation cases |
| T12 | PASS (mock): active stream prevents target/capture mutation path | Expanded virtual-camera/full public-tool rejection matrix |
| T13 | PASS (mock): deadline, size and disk thresholds stop once | Real volume/output buffering measurements |
| T14 | PASS (mock): disconnect, missing event, sent-start cancellation, event-only stop | Forced process/OBS interruption and manual recovery |
| T15 | PASS: native mutex and two real server processes; second emits BUSY | Cross-Windows-session execution |
| T16 | PASS: synthetic secrets/media/private identities absent from MCP/audit; bounded rotation | Full production/client/log inspection |
| T17 | PARTIAL PASS: only fixed transport is constructed by application code | OS-level process network inspection and independent firewall/LAN check |
| T18 | NOT RUN | Codex and Claude Code live registration, lifecycle, removal |
| T19 | PASS: real synthetic window identity, duplicate/minimize/rename refusal | Actual OBS renderer response and window closure races |
| T20 | PARTIAL PASS: fake silent-source/profile checks and upstream key review | Play/listen/inspect actual recording tracks |
| T21 | PASS (mock): fake-clock 10-second deadline; real stdio one-second auto-stop/re-stop/restart; 24-hour/100-entry ledger; persistence failure rollback | Ten-second live recordings and playback in both clients |
| T22 | PASS (mock): reconnect/manual replacement leaves prior session UNKNOWN; zero stop/pause/resume | Broader event-loss/order cases |
| T23 | PASS (mock): approval worker remains open while deadline stop runs; expired token sends no PNG | Real dialog and encoder scheduling |
| T24 | PASS: native case-insensitive duplicate title refusal; incomplete Cut cursor refuses capture | Live transition and renderer delay |
| T25 | PASS: >1 MiB accepted; 32 MiB decode/44 MiB message/pixel limits denied; no save/control loss | Broader boundary corpus and real simultaneous recording load |
| T26 | PASS: valid/missing fake keys; conflicting stop paths; old/outside MKV withheld | Actual OBS settings/output paths and file identity races |
| T27 | PASS: installed `-I -m` module survives hostile cwd and PYTHONPATH shadows | Repeat from clean account and each client launch |

Supply chain: `pip_audit -r requirements.lock --disable-pip --require-hashes --strict` and the same command for `requirements-dev.lock`: **PASS**, no known vulnerabilities reported for 31 runtime/66 development packages on this run. This is a database result, not a complete vulnerability assessment. The initial Pillow 12.3.0 selection reported 42 advisory entries; it was replaced with 13.0.0 before staging. [Upstream release](https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html)

Final offline verification: fresh repository-local venv, no index, binary-only hash-checked `dist/candidate/install.lock`; `.\.obs-mcp-local\offline-final-venv\Scripts\python.exe -I -m unittest discover -s tests -v` — **PASS, 43 tests**. Manifest/package inventory and source-archive privacy/member checks passed. [Artifact digests and remaining release gates](release-candidate.md)

Resolved verification failures:

- Sandbox ancestor-handle denial: reran synthetic Windows tests with approved access; policy unchanged.
- Title priority assumption: corrected to OBS enum 1 and added negative cases. [Lesson](../../init/rules/lessons/2026-11-28-upstream-window-enum.md)
- One intermittent ledger write failure: added bounded atomic-rename handling and rollback on persistence failure. Original external filesystem cause is unconfirmed. [Lesson](../../init/rules/lessons/2026-11-28-terminal-result-persistence.md)
- Native credential write representation: corrected pywin32 Unicode input/byte output, then passed a real synthetic roundtrip. [Lesson](../../init/rules/lessons/2026-11-29-native-credential-roundtrip.md)
- Normal shutdown with pending start: the new regression failed against the original wheel, then passed after supervision and ownership cleanup were reordered. A second read-only patch review confirmed the ordering correction. [Lesson](../../init/rules/lessons/2026-11-29-shutdown-pending-start.md)
- Omitted Window Capture audio setting: live read-only enrollment reproduced an absent `capture_audio` key; two regressions failed before the correction and passed in the 45-test installed-wheel run. Explicit enabled audio, invalid types, unmuted sources and enabled source tracks remain rejected. [Lesson](../../init/rules/lessons/2026-11-29-omitted-window-audio-setting.md)
- Input scene-item classification: a live input returned explicit `isGroup: null`; the pre-fix installed wheel rejected null and accepted the incorrect false fixture. Corrected the guard and shared fixture, then passed 46 tests including missing, boolean, numeric and string rejection cases. The live recheck passed scene/source, filter, audio and transition checks and still refused the minimized synthetic window. [Lesson](../../init/rules/lessons/2026-11-29-input-scene-item-group-null.md)

Codex Security diff scan `b1a2de83-11f1-44a0-9550-9167bea80828` sealed the **pre-fix** 83-file snapshot (digest `2657a22073eded6bcff1665035eba3d9728fc818ee4fd6d3a65dc121b796472b`) and recorded one medium-severity shutdown finding. The subsequent correction, regression and source-archive inclusion adjustment are later changes; the sealed report is not a clean verdict for those changes or a live acceptance result. No finding was published to GitHub or another tracker.

Live OBS setup: **IN PROGRESS**. The user reported a visible synthetic preview, disabled global audio and selected Cut, then registered credentials through the masked local CLI. The user disabled all six source tracks and applied a source mute hotkey. Read-only authenticated checks confirmed the dedicated profile/collection, one expected enabled Window Capture item, exact settings/title binding, no unexpected inputs or filters, disabled global audio, muted source, disabled source tracks, Cut without override and idle transition cursor. The expected synthetic window was unique but minimized, so enrollment was refused and no policy was saved. Remaining native identity checks are pending window restoration. No live screenshot, recording or actual-client lifecycle was run. Performance, review/clean-account/provenance gates remain open. Do not use automated pass counts to mark those gates accepted.
