# Q: Performance measurement sheet

**Result: NOT RUN.** The implementation has not measured a Unity project, hardware encoder, real PNG latency or idle resources. Do not change an existing Unity project for this work without user approval.

Follow the [full performance protocol](../../docs/testing/functional-performance-tests.md#performance-protocol) after P acceptance, using the same warm-up, synthetic workload, capture backend, dimensions, FPS and encoder settings.

Collect three 60-second trials for each condition: no recording, 1080p hardware recording, and the same recording with one PNG at the midpoint. Retain these columns locally per trial:

```text
condition,trial,duration_seconds,render_total_delta,render_lag_delta,
encode_total_delta,encode_lag_delta,unity_frame_ms_p95,unity_png_peak_ms
```

Counters are end minus start over the same interval. For each nonzero denominator, lag percentage is `100 * lag_delta / total_delta`. Keep failures and missing denominators separate rather than replacing them with zero.

Sample MCP CPU and working set at one-second intervals during a separate 60-second idle period. Normalize process CPU by logical processor count. Capture at least 20 serial approval-to-validated-save PNG latencies. Compute a declared p95 method, such as nearest rank `sorted(samples)[ceil(0.95 * n) - 1]`; retain sample count and failed runs.

Record CPU/GPU, RAM, Windows build, drive type, OBS/WebSocket, Python/lock, Unity version, scene/workload identifier, capture backend, encoder, actual output size and FPS. Use sanitized identifiers and no original captures in public results.

Compare the observations to the [proposed thresholds](../../docs/testing/functional-performance-tests.md#proposed-first-run-thresholds). Those thresholds are proposals, not measurements. If hardware encoding or the approved workload is unavailable, mark that condition **not run**. Do not synthesize benchmark figures from fake OBS results.
