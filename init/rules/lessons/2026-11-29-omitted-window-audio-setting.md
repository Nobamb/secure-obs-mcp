# Verify omitted settings against the pinned OBS implementation

- Date: 2026-11-29.
- Issue / PR: Local P-stage acceptance; not published.
- Modules: `config.py`, `targets.py`, enrollment and target tests.
- Category: upstream default semantics, T06/T20, setup usability.
- Problem: Live enrollment failed with a validation error although the correct synthetic window and exact-title priority were selected. Sanitized read-only diagnostics showed `capture_audio` absent from both OBS input and default settings.
- Root cause: The validator required an explicitly serialized false value. Fake-peer fixtures always supplied it and missed OBS's omitted-boolean representation.
- Correction: Accept an absent `capture_audio` as false, matching the pinned OBS implementation. Preserve the original settings dictionary so later changes still invalidate the binding. Continue rejecting explicit true and non-boolean values, and require source mute plus all six disabled source tracks.
- Prevention: Exercise omitted upstream defaults as well as explicit values. Confirm the default provider and consuming getter in the pinned source before requiring serialized fields.
- Verification: Two regression tests failed against the installed pre-fix wheel, reproducing configuration and enrollment failures. The corrected installed wheel passed all 45 tests, Ruff and whitespace checks. A read-only live recheck passed the settings representation validation and still refused enrollment with the source mute/track requirements unmet. No live capture or playback is established by this fix.
- Sources: [Window Capture defaults and boolean read](https://github.com/obsproject/obs-studio/blob/33.0.3/plugins/win-capture/window-capture.c), [OBS data getters](https://github.com/obsproject/obs-studio/blob/33.0.3/libobs/obs-data.c).
- Limit: Applies to the reviewed OBS 33.0.3 Window Capture backend; other OBS versions remain rejected by target verification. Credentials and raw settings were not printed or recorded.
