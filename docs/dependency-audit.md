# Dependency audit

## Current status

`pip-audit -r requirements.txt --ignore-vuln CVE-2026-137940` passes. CI and
`make audit` run it as a blocking step. `npm audit --omit=dev
--audit-level=high` is also blocking for production frontend dependencies and
currently reports 0 vulnerabilities.

**Accepted advisory:** `CVE-2026-137940` affects Pillow 13.0.0 (the latest PyPI
release) and has no fixed version yet. The advisory is explicitly ignored until
Pillow publishes a patch; remove the `--ignore-vuln` flag as soon as one exists.

## Release upgrades

| Package | Before | After |
|---|---:|---:|
| `fastapi` | 0.128.0 | 0.168.0 |
| `starlette` (transitive) | 0.50.0 | 1.6.x |
| `python-multipart` | 0.0.21 | 0.0.31 |
| `pydantic-settings` | 2.12.0 | 2.14.2 |
| `python-dotenv` | 1.2.1 | 1.2.2 |
| `cryptography` | 46.0.3 | 50.0.0 |
| `Pillow` | 12.1.0 | 13.0.0 |
| `langchain-openai` | 1.1.6 | 1.1.14 |
| `python-jose` + `ecdsa` | 3.5.0 / 0.19.2 | removed |
| `PyJWT` | — | 2.15.1 |

The JWT implementation moved from `python-jose` to `PyJWT`; `python-jose` and
its `ecdsa` dependency had advisories without a fixed release. Auth, session,
rate-limit, and job tests pass after the change.

## Remaining risks

- `pip-audit` and `npm audit` only know published advisories; they are not a
  substitute for the OWASP-style tests and SAST gate.
- Gitleaks uses a narrow allowlist for deterministic CI/test secrets. Real
  credentials are never allowlisted.
- Re-run the audit weekly and before every release. A new advisory blocks the
  release unless it has no exploit path and is recorded as accepted risk with
  an owner and review date.
