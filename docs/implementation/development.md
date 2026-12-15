# Reproduce the local candidate

Use a normal interactive Windows user, local NTFS and **CPython 3.14.5 x64**. Other Python minors are intentionally excluded until tested. Runtime: MCP SDK **2.3.0**, websockets **15.0.1**, Pillow **13.0.0**. The SDK v2 constructor-based low-level server API is used throughout.

From the repository root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -I -m pip install --only-binary=:all: --require-hashes -r requirements-dev.lock
.\.venv\Scripts\python.exe -I scripts/check.py
```

`check.py` builds and installs a wheel with no dependency resolution, runs the installed package's unit and fake-OBS integration suite, runs Ruff and checks tracked whitespace. The bootstrap test starts the installed package using `-I -m secure_obs_mcp` from an unrelated directory with hostile shadow modules. Test code starts synthetic local peers on ephemeral ports; it never contacts real OBS. One OS test briefly creates a synthetic window, then destroys it.

Windows directory handle tests need access to ancestors of the disposable test root. A restrictive agent sandbox may deny those handles; rerun the synthetic suite with approved OS access rather than weaken storage checks. The tests need no administrator privileges.

Refresh hashes only after reviewing the dependency changes. The local development tool was uv 0.12.1; the checked-in locks are the installation authority.

```powershell
uv pip compile pyproject.toml --generate-hashes --output-file requirements.lock --index-url https://pypi.org/simple
uv pip compile pyproject.toml --extra dev --generate-hashes --output-file requirements-dev.lock --index-url https://pypi.org/simple
.\.venv\Scripts\python.exe -I -m pip_audit -r requirements.lock --disable-pip --require-hashes --strict --progress-spinner off
```

The locks describe the resolved Windows/Python 3.14 environment. A resolver's success or a vulnerability database's clean result is not a live OBS or comprehensive security verdict.

To stage a local candidate, first download the hash-checked runtime wheels:

```powershell
.\.venv\Scripts\python.exe -I -m pip download --only-binary=:all: --require-hashes -r requirements.lock --dest dist/wheelhouse
.\.venv\Scripts\python.exe -I scripts/prepare_candidate.py
```

The preparation command stages local artifacts in `dist/candidate/<package-version>/`. It does not tag, commit, publish, sign, register an MCP client, or configure OBS. [Release gates](../RELEASE.md)
