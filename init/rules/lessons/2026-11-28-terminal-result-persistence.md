# Commit terminal metadata only after persistence succeeds

- Date: 2026-11-28
- Issue / PR: Local implementation; not published.
- Modules: `results.py`, `storage.py`.
- Category: state transitions, Windows file behavior, T21.
- Problem: A Windows metadata stress test failed once during repeated atomic ledger writes. Source review then found that the new result was added to memory before the ledger write succeeded.
- Root cause: The in-memory update lacked rollback on persistence failure. The original intermittent filesystem error was sanitized; interference by another file reader is a possibility, not a confirmed cause.
- Correction: Restore the prior in-memory ledger on write failure. Bound retry of the atomic metadata rename to five attempts for Windows access/sharing errors; retain the failure otherwise. OBS mutations and capture writes are never retried.
- Prevention: Inject persistence failure and assert that the result cannot subsequently be queried as successful. Test Windows metadata operations with real handles as well as synthetic errors.
- Evidence: `test_failed_persistence_never_creates_queryable_success_T21` and `test_windows_atomic_replace_retries_are_bounded`; run the installed-wheel suite.
- Limit: These checks do not prove resilience against every antivirus, filesystem filter, power loss, or same-user process. Unresolved storage errors remain failures and must not be reported as successful recordings.
