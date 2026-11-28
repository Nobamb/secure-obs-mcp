# Preserve supervision until pending recording ownership settles

- Date: 2026-11-29
- Issue / PR: Local implementation; not published. Codex Security snapshot `b1a2de83-11f1-44a0-9550-9167bea80828`.
- Module: `recorder.py`.
- Category: async lifecycle, TM-08, T14.
- Problem: Normal shutdown checked ownership before a pending start finished and canceled its watchdog too early.
- Root cause: Cleanup assumed the ownership state could not become active after the initial stop decision, while a shielded start transaction could still complete.
- Correction: Mark shutdown before accepting any further start, await the existing start while retaining supervision, then check the resulting ownership and use the shared stop procedure. Cancel supervision only after terminal tasks settle. Unknown/manual ownership remains untouched.
- Prevention: Exercise cleanup with every asynchronous state transition still pending. Require exactly one stop for a newly confirmed owned session; do not treat normal EOF as a forced-kill exception.
- Evidence: `test_shutdown_drains_pending_start_then_stops_owned_recording_T14` failed against the original installed wheel with recording still active. It passes after the ordering correction in the installed-wheel suite.
- Limit: Forced termination and disconnection can still leave OBS recording; manual OBS stop remains necessary in those documented cases. Live shutdown behavior is unrun.
