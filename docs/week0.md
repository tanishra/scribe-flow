# Week 0 — Baseline, staging, and safety net

This document records what changed in Week 0 and what still needs a human or cloud action.

## What changed in the repository

- Added typed settings in `app/settings.py`; production/staging now fail fast on missing or insecure values.
- Added `GET /healthz` and `GET /readyz` in `app/health.py`.
- Added `RequestIDMiddleware` in `app/middleware.py`; logs include `request_id` and responses return `X-Request-ID`.
- Added `.env.example`, `.dockerignore`, `pyproject.toml`, `.pre-commit-config.yaml`, `Makefile`, and clean `requirements.txt` / `requirements-dev.txt`.
- Added Alembic with a baseline migration in `alembic/`.
- Added tests in `tests/` and a GitHub Actions workflow in `.github/workflows/ci.yml`.
- Archived `app/frontend.py`, `frontend-react/api.py`, and `migrate_to_supabase.py` into `archive/`.
- Replaced hardcoded public URLs in `app/api.py` and `app/routers/publish.py` with settings.
- Added ADRs in `docs/adr/`, runbooks in `docs/runbooks/`, and the finding tracker in `docs/security-findings.md`.
- Added `scripts/seed_dev.py` and `scripts/baseline_metrics.py`.

## Manual actions still required

These cannot be done from the repository alone:

- [ ] Provision a staging app and a separate staging database.
- [ ] Protect `main` in GitHub (require PR, passing checks, no direct pushes).
- [ ] Set staging and production environment variables from `.env.example`.
- [ ] Run a production backup and restore it into staging.
- [ ] Record the baseline metrics in `docs/baseline-metrics.md`.
- [ ] Confirm the feature freeze for Weeks 1–5 with the team.

## Verification

Run locally on Python 3.11 and 3.13:

- [x] `ruff check app tests scripts` — clean.
- [x] `mypy app/settings.py app/middleware.py app/health.py` — clean.
- [x] `pytest` — 10 passing tests.
- [x] `alembic upgrade head` and `alembic check` on SQLite — clean.
- [ ] `alembic upgrade head` and `alembic check` on Postgres — validated by CI.
- [ ] GitHub Actions workflow — first run pending a push/PR.

The dependency audit is documented in [`dependency-audit.md`](dependency-audit.md). It is non-blocking in Week 0 and becomes blocking in Week 4.

## Commands

```bash
make install-dev
make lint
make typecheck
make test
make migrate
make seed
make baseline
make run-api
```

The durable worker is not implemented yet; `make run-worker` prints a placeholder. It arrives in Week 6.

## Exit criteria

- [x] Staging-ready configuration and health checks exist in code.
- [x] Backup and restore runbook exists.
- [x] Lint, typecheck, and tests run locally; the CI workflow is in place.
- [x] `.dockerignore` prevents secrets and local artifacts from entering the image.
- [x] ADRs are written.
- [x] Baseline metrics script exists.
- [x] Dead code is archived.
- [ ] A production database backup has been restored into staging (manual).
- [ ] Staging is provisioned and verified (manual).
- [ ] `main` is protected in GitHub (manual).
- [ ] Baseline metrics are recorded from production (manual).
- [ ] Feature freeze is communicated (manual).
