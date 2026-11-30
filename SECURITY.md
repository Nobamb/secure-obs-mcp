# Security policy

## Supported releases

| Version | Status | Security fixes |
|---|---|---|
| Released versions | None published | No released builds to patch |
| Development branch | Local implementation candidate; live acceptance pending | Fixes require review before release |
| 0.1.0-alpha.1 | Proposed first prerelease | Support scope will be stated in its release notes |

Once releases exist, supported lines will be listed here with their end dates. A security fix will be prepared for each affected supported line where applicable. An out-of-support release may require upgrading to a supported version. [Release policy](docs/RELEASE.md)

## Report a vulnerability privately

On 2026-11-30 the repository administrator API reported GitHub Private Vulnerability Reporting as enabled. It was disabled when checked on 2026-11-27. An unauthenticated request for the private form redirected to GitHub sign-in. No outside account has submitted a test report, so that end-to-end check remains unverified. Sign in and use the repository's private advisory form. [GitHub reporting instructions](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately) · [Checklist](init/REPOSITORY_SECURITY.md#verification-record-2026-11-30)

In the private report, include the affected version or commit, OBS/client versions, the affected security boundary, expected and observed behavior, and a minimal example using synthetic data. Remove credentials, original captures, complete logs, personal window names, and exact local paths before sharing. Keep suspected vulnerabilities out of public issues and PRs.

## Triage and coordinated disclosure

1. The maintainer aims to acknowledge a report within seven calendar days and share an initial triage update within 14 days of receipt. These are best-effort targets.
2. The maintainer and reporter confirm scope privately, identify affected releases, and agree on how to share any further evidence.
3. The maintainer prepares regression coverage, a fix or mitigation, and a private advisory. If a dependency is affected, coordinate with its maintainer.
4. Agree on a disclosure date with the reporter based on patch availability and user exposure. Publish affected versions, safe workarounds, and upgrade instructions. Credit reporters with their consent.

[Threat model](docs/security/THREAT_MODEL.md) · [Privacy and safe diagnostics](docs/PRIVACY.md)
