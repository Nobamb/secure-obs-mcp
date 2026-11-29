# Third-party notices

The [project MIT license](LICENSE) uses `2026 Nobamb` based on the public repository owner and initial Git author/date. The maintainer should confirm the copyright attribution before the first source or package release. [Repository](https://github.com/Nobamb/secure-obs-mcp) · [MIT license text](https://opensource.org/license/mit)

## Local candidate runtime inventory

The Windows/Python 3.14 local candidate resolves 31 runtime packages in `requirements.lock`. Five are direct dependencies: mcp, websockets, Pillow, pydantic and pywin32. All others below are transitive. License values come from the downloaded wheel metadata; exact upstream notices remain inside those wheels. `scripts/prepare_candidate.py` emits each wheel's SHA-256, source URLs and notice-member paths in `dependency-inventory.json` alongside the SBOM. This is an inventory, not a legal review or a published release.

| Package | Version | Wheel license metadata |
|---|---|---|
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| cffi | 2.1.1 | MIT-0 |
| click | 8.5.1 | BSD-3-Clause |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| h11 | 0.16.0 | MIT |
| httpcore2 | 2.16.2 | BSD-3-Clause |
| httpx2 | 2.16.2 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| mcp | 2.3.0 | MIT |
| mcp-types | 2.3.0 | MIT |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-core | 2.50.5 | MIT |
| PyJWT | 2.15.1 | MIT |
| python-multipart | 0.0.34 | Apache-2.0 |
| pywin32 | 312 | PSF (legacy license field; text review required) |
| referencing | 0.37.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| sse-starlette | 3.7.1 | BSD-3-Clause |
| starlette | 1.10.0 | BSD-3-Clause |
| truststore | 0.10.5 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| uvicorn | 0.55.0 | BSD-3-Clause |
| websockets | 15.0.1 | BSD-3-Clause |

The SDK's HTTP transport and OpenTelemetry API dependencies are present; this adapter exposes only stdio, and installs no telemetry exporter. Package presence is not proof of absence of network activity; live process inspection is pending.

OBS Studio and its bundled obs-websocket are independently installed external applications, licensed [GPL-2.0-or-later](https://github.com/obsproject/obs-studio/blob/33.0.3/COPYING). No OBS code or binaries are included in the candidate. Native components bundled inside dependency wheels, including their own notice obligations, still need a complete release review. The package-level SBOM does not assert a complete native-component inventory.

## Release review

1. Resolve and hash-lock the runtime dependencies. Build the wheel and source archive and inspect their contents and package metadata.
2. Record each included package name, version, direct or transitive relationship, source URL, SPDX identifier or verified license text, and required copyright or notice files. Check vendored assets and bundled packages separately.
3. Compare the contents against the [SBOM and release checklist](docs/RELEASE.md). Preserve exact upstream notices in the distribution where required. Investigate unresolved identifiers and obligations before publication.
4. Check the source and artifacts for OBS or obs-websocket code or binaries. If a release proposes incorporating or redistributing OBS components, review their terms and obligations before proceeding.
