# OBS 33.0.3 candidate mapping

**Status:** Upstream source reviewed and fake-peer tested; real OBS semantics and rendered output are not yet verified. Other OBS builds return `UNSUPPORTED_RPC` for target operations and recording. No live-compatible combination is claimed.

Only these profile reads are allowed; names cannot be supplied by MCP callers:

| Category | Parameter | Required value |
|---|---|---|
| Output | Mode | Advanced |
| AdvOut | RecType | Standard |
| AdvOut | RecFormat2 | mkv |
| Output | FilenameFormatting | `%CCYY-%MM-%DD_%hh-%mm-%ss` |
| Output | OverwriteIfExists | false |
| AdvOut | RecSplitFile | false |
| Video | AutoRemux | false |
| AdvOut | RecTracks | 1 |
| AdvOut | RecMuxerCustom | empty |
| AdvOut | RecRB | false |
| AdvOut | RecFilePath | exact dedicated recordings directory |

`GetRecordDirectory` must independently match that directory. Missing/null values are rejected. OBS generates MKV names and handles collisions with overwrite disabled; this must still be exercised in the live gate. PNG names use a UTC timestamp and UUID and are created exclusively by this server.

The candidate permits a silent encoded audio track, but no audio inputs: global devices are absent, the approved source's capture-audio option is false, it is muted and all its audio tracks are disabled. `RecTracks=0` does not establish a track-free file: OBS applies an internal fallback. Live T20 must inspect and listen to the actual file. No playback or track analysis is claimed by the MKV header/stability check, and returned `playback_verified` remains false.

For Window Capture in OBS 33.0.3, `capture_audio` may be absent from both default and input settings. OBS reads that absent boolean as false; the candidate accepts this representation while retaining the exact settings dictionary for change detection. An explicit true or any non-boolean value is rejected. Source mute and all six disabled source tracks remain required.

Scene item `isGroup` is explicitly null for input sources. The candidate requires that null value together with the enrolled UUID/name, `window_capture` kind and enabled item state. A missing flag, true/false group classification or another value is rejected. OBS WebSocket emits boolean group flags only for scene sources; accepting false for an input was an incorrect fixture assumption. [Pinned scene item serialization](https://github.com/obsproject/obs-websocket/blob/5.6.3/src/utils/Obs_ArrayHelper.cpp)

Source references reviewed on 2026-11-28:

- [AdvancedOutput.cpp at 33.0.3](https://github.com/obsproject/obs-studio/blob/33.0.3/frontend/utility/AdvancedOutput.cpp): standard output, MKV, tracks, filename, overwrite, split, custom muxer.
- [OBSBasic_Recording.cpp at 33.0.3](https://github.com/obsproject/obs-studio/blob/33.0.3/frontend/widgets/OBSBasic_Recording.cpp): automatic remux.
- [Window matching declaration](https://github.com/obsproject/obs-studio/blob/33.0.3/libobs/util/windows/window-helpers.h) and [consumer](https://github.com/obsproject/obs-studio/blob/33.0.3/libobs/util/windows/window-helpers.c): title matching uses enum 1 and compares titles without case. Case-insensitive duplicate titles are rejected.
- [Window Capture source](https://github.com/obsproject/obs-studio/blob/33.0.3/plugins/win-capture/window-capture.c): window matching and audio settings.
- [OBS WebSocket protocol](https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md): authentication, request IDs and parameter response types.

The settings and real Windows identity checks cannot prove the renderer's active capture handle. Preview confirmation and live output checks remain mandatory. Same-user processes with separate OBS or filesystem access remain outside this adapter's isolation boundary.
