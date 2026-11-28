# Provide an explicit launch step before selecting a capture target

- Date: 2026-11-29
- Issue / PR: Local setup feedback; not published.
- Files: synthetic target launcher and local acceptance setup instructions.
- Category: setup usability, prerequisite lifecycle, P-stage acceptance.
- Problem: The setup instructions told the user to select a supposedly open synthetic window, without explaining how to create or reopen it. The user was blocked at source selection.
- Root cause: The instructions relied on an earlier agent-launched process remaining available across turns. A subsequent process check found no running synthetic target; why it exited was not established.
- Correction: Provide a user-launchable command file and a terminal alternative before OBS source selection. Explain that the target is a separate program, distinguish Window Capture from Display Capture, and separate target connection, PNG prerequisites and recording-only settings.
- Prevention: Every prerequisite application must have a launch/recovery instruction and an observable completion cue. Treat process existence as temporary state. Avoid making users complete recording settings before the initial PNG check.
- Verification: Reviewed the launcher paths and local Markdown links. The current target was absent when checked. User launch, visible target selection and live capture remain unverified until performed.
- Limit: The launcher creates a test window only; it does not configure OBS, grant consent, register credentials or relax capture policy.
