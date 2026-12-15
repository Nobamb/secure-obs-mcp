# Keep MCP test stdin open until the final response

- Date: 2026-12-15
- Module: `tests/integration/test_stdio.py`. T01/T27, Windows installed-wheel verification.
- Problem: The test received the initialization response and sometimes missed the `tools/list` response despite a clean process exit.
- Cause: The test sent all messages through `subprocess.run(input=...)`, which closes stdin without waiting for the responses. The server could begin shutting down before the last request finished.
- Fix: Exchange messages in protocol order, read each requested response, and close stdin after the final response. Bound the exchange and child cleanup.
- Evidence: The full 55-test installed-wheel suite passed after the fix, followed by five consecutive isolated passes of the stdio test. [Test results](../../../docs/implementation/test-results.md)
