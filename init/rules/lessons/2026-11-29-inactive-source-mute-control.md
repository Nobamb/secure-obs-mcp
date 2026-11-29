# Provide a source mute alternative when the mixer control is absent

- Date: 2026-11-29.
- Issue / PR: Local P-stage setup feedback; not published.
- Files: Local synthetic acceptance setup instructions.
- Category: OBS UI assumptions, source mute, T06/T20.
- Problem: The instructions assumed that enabling inactive sources in the mixer would expose a speaker button for Window Capture. The user reported no button and completed only source track disabling. A read-only check confirmed all six tracks off but `inputMuted` still false.
- Root cause: The setup guidance treated mixer visibility as guaranteed without observing that control in this environment. The exact reason for its absence was not established.
- Correction: Provide a manual source-specific mute hotkey alternative in OBS settings. Select the persistent Mute action, not Push-to-mute or Unmute. Recheck the actual mute and track states before enrollment; do not relax the mandatory mute check.
- Prevention: Give a verified alternate control path for required settings that may be hidden. Separate user-reported UI completion from authenticated runtime state verification.
- Verification: OBS 33.0.3 registers source Mute/Unmute hotkeys for audio-capable input sources; its Window Capture backend declares audio capability. After the user added and pressed the source mute shortcut, the authenticated read-only check confirmed `inputMuted` true and all six source tracks disabled. The agent did not change mute state; enrollment and capture remain pending.
- Sources: [Source hotkey registration and mute action](https://github.com/obsproject/obs-studio/blob/33.0.3/libobs/obs-source.c), [Window Capture output flags](https://github.com/obsproject/obs-studio/blob/33.0.3/plugins/win-capture/window-capture.c).
- Limit: This is a manual setup fallback. The agent did not add a mutation RPC or operate OBS settings.
