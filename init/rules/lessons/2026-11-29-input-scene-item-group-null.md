# Match nullable scene item classifications to the upstream source type

- Date: 2026-11-29.
- Issue / PR: Local P-stage acceptance; not published.
- Modules: `targets.py`, fake OBS target fixtures and regression tests.
- Category: upstream RPC response semantics, T06/T24.
- Problem: The real synthetic source had the expected UUID/name, enabled state and Window Capture kind, but enrollment failed because the validator required `isGroup` to be false. Live diagnostics showed an explicit null.
- Root cause: Fake-peer fixtures repeated the assumed boolean representation. OBS WebSocket emits boolean group flags for scene sources and null for input sources.
- Correction: Require an explicitly present null group flag for the already UUID/name/kind-bound input. Reject missing flags, boolean group classifications, numeric values and strings. Update the shared fixture to the canonical input response.
- Prevention: Check the upstream serializer and source-type branches, then model null, missing and false separately. Avoid using a fake's consistent representation as proof of upstream behavior.
- Verification: The new regression reproduced rejection of a valid null input and acceptance of the incorrect false representation against the pre-fix installed wheel. The corrected installed wheel passed 46 tests, Ruff and whitespace checks. Live read-only scene/source, filter, audio and transition checks passed; the final native check still refused the minimized synthetic window. No enrollment save, screenshot or recording is established by this correction.
- Source: [OBS WebSocket 5.6.3 scene item serializer](https://github.com/obsproject/obs-websocket/blob/5.6.3/src/utils/Obs_ArrayHelper.cpp#L124).
- Limit: The other scene/source, audio, transition and actual Windows identity checks remain mandatory. No mutation RPC was added.
