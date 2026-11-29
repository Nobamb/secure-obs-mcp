# Test the native credential adapter's asymmetric representations

- Date: 2026-11-29
- Issue / PR: Local implementation; not published.
- Modules: `credentials.py`, credential tests.
- Category: Windows API compatibility, SEC-07, T02/T16.
- Problem: The synthetic store accepted bytes on write, but the installed pywin32 312 `CredWrite` adapter requires a Unicode `CredentialBlob`. The first native test failed with `TypeError`.
- Root cause: A permissive fake duplicated the caller's assumed representation. pywin32 writes Unicode but returns bytes on read.
- Correction: Pass the password string to `CredWrite`; decode returned bytes as UTF-16-LE. Make the fake require the native write representation and add a real synthetic Unicode roundtrip under a unique test-only credential target, removed in `finally`.
- Prevention: Cover both argument and result representations against the pinned native API. Never test by reading a pre-existing user credential or printing its value.
- Evidence: `test_native_store_uses_only_unique_synthetic_entry_T02_T16`; run the installed-wheel suite. The adapter was checked against [pywin32 b312 source](https://github.com/mhammond/pywin32/blob/b312/win32/src/win32credmodule.cpp).
- Limit: A synthetic credential test does not verify the user's OBS password or a different Windows login context.
