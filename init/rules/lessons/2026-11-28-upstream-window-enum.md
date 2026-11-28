# Verify upstream enum values before implementing capture policy

- Date: 2026-11-28
- Issue / PR: Local implementation; not published.
- Modules: `config.py`, `targets.py`, target fixtures.
- Category: upstream API semantics, SEC-05, T06/T24.
- Problem: The first implementation assigned `0` to title matching without checking the OBS enum declaration. Early fake-peer fixtures repeated the same assumption.
- Root cause: Tests checked consistency with local constants, not the meaning in the pinned upstream source.
- Correction: Checked OBS 33.0.3 `window-helpers.h` and the matching logic in `window-helpers.c`; require `WINDOW_PRIORITY_TITLE=1`. Reject other priorities and case-insensitive duplicate titles. The implementation has not been used with live OBS.
- Prevention: Check both the declaration and consuming code for security-sensitive enum values. Add a negative fixture for alternative values rather than copying only the implementation's accepted value.
- Evidence: `test_title_priority_matches_upstream_T06` rejects priorities 0 and 2; target and stdio fixtures use 1. Run the installed-wheel suite with `scripts/check.py`.
- Limit: Source review and synthetic tests do not prove OBS captured the intended window. P-stage preview and live PNG checks remain required.

Sources: [OBS 33.0.3 declaration](https://github.com/obsproject/obs-studio/blob/33.0.3/libobs/util/windows/window-helpers.h), [matching implementation](https://github.com/obsproject/obs-studio/blob/33.0.3/libobs/util/windows/window-helpers.c).
