# S: Local candidate, publication withheld

Intended product versions: Git tag `v0.1.0-alpha.1`, Python package `0.1.0a1`. Neither a release tag nor a public release was created. The current build contains uncommitted local changes; a reviewed source commit and signed provenance do not exist.

**Staging status:** The artifacts and offline verification below predate the live-discovered omitted-audio-setting and nullable scene-item corrections. The current development wheel passed 46 tests, but candidate restaging and hash-checked offline verification must be repeated before using those artifacts as the current build.

The original candidate below was staged in ignored `dist/candidate/`. New runs of `scripts/prepare_candidate.py` use `dist/candidate/<package-version>/`.

| Artifact | Purpose |
|---|---|
| `wheelhouse/` | Project wheel plus 31 runtime dependency wheels for Windows/Python 3.14 |
| `secure_obs_mcp-0.1.0a1.tar.gz` | Source archive using an explicit include list |
| `requirements.lock` | Complete runtime versions and accepted upstream hashes |
| `install.lock` | Runtime lock plus the local project's wheel hash |
| `sbom.cdx.json` | CycloneDX 1.6 package-level component/dependency inventory |
| `dependency-inventory.json` | Wheel hashes, license metadata, project URLs, exact notice member paths |
| `THIRD_PARTY_NOTICES.md` | Human-readable dependency inventory and limitations |
| `local-build.json` | Explicit unsigned/unreviewed build marker; not an attestation |
| `SHA256SUMS.txt` | Local integrity manifest; not proof of publisher identity |

The final corrected runtime wheel was installed into a fresh local venv with `--no-index --only-binary=:all: --require-hashes`, and all **43 tests passed** there. A new venv under the same user does not establish a clean-account result. Manifest hashes, 31-package inventory/SBOM correspondence, wheel notice members and source-archive privacy checks passed. Source archive includes referenced design/lesson documents and excludes private directories.

Verified runtime lock SHA-256: `739d8eec4d2c09d41005c8cc23e19972779ba1a1bcfa78494697c8acc7d8c445`.

Verified project wheel SHA-256: `9474bc93463a84dc4dad2c40876fe3b0fa48fdacb8bba3a78377b86d43f1b90c`.

Publication is blocked until:

- P: Live T07/T10/T18/T20/T21 pass in both clients, including preview, playback and silence, and clean-account install/removal.
- Q: Required performance measurements and declared support scope are reviewed.
- R: The local diff review's shutdown finding is corrected with a regression and patch review; maintainer/security approval and administrator/private-reporting verification remain required.
- Source: A reviewed immutable commit, matching tag, required upstream/native notices and complete release SBOM are verified. Current SBOM covers Python packages, not every native library bundled in wheels.
- Provenance: A restricted trusted build workflow produces verifiable attestations, and staged assets are verified as a consumer would verify them.

Do not treat a checksum file, clean dependency database result or passing mock tests as release approval. [Release policy](../RELEASE.md)
