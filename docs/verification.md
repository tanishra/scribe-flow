# Verification report — portfolio release candidate v1.0.0-rc.1

Date: 2026-12-14
Environment: local macOS (Docker Desktop, Python 3.13 and 3.11, Node 22).

## Automated test suite

```bash
TEST_REDIS_URL=redis://localhost:6380/15 .venv/bin/pytest -q
```

| Suite | Tests |
|---|---:|
| Unit | 179 |
| Integration | 106 |
| Security / OWASP | 17 |
| Chaos / failure injection | 5 |
| End-to-end flow | 1 |
| **Total** | **308** |

Passed on **Python 3.13** and **Python 3.11** with Redis enabled.

The E2E test (`tests/e2e/test_full_portfolio_flow.py`) runs the real API,
SQLite/Postgres schema, storage port, event log, credit ledger, LangGraph graph,
and worker with deterministic external fakes through:

Google sign-in → durable job creation → worker graph execution → events/status →
draft edit → public share/render → idempotent Dev.to publish → payment
verification/replay → reconciliation.

## Static analysis and quality gates

| Check | Result |
|---|---|
| `ruff check app tests scripts evals` | Pass (0 errors) |
| `lint-imports` | 4 contracts kept, 0 broken |
| `mypy app/settings.py app/middleware.py app/health.py app/services/logging_service.py app/observability` | Success, no issues in 10 files |
| `python evals/run_eval.py --fake --check` | 30/30 golden-set cases pass |
| `bandit -q -c pyproject.toml -r app workers scripts` | Exit 0, no findings |
| `gitleaks dir . --config .gitleaks.toml` | No leaks found |
| `pip-audit -r requirements.txt` | No known vulnerabilities |
| `npm run build` (frontend) | Pass |
| `npm audit --omit=dev --audit-level=high` | Pass for high severity; low/moderate dev advisories remain |
| `promtool test rules infra/prometheus/tests.yml` | 3 simulated alert scenarios pass |
| Terraform `fmt -check` + `validate` | Pass |
| `alembic check` (SQLite and Postgres) | No new upgrade operations detected |

## Migrations

- `alembic upgrade head` applied all revisions through
  `0014_publications` on both SQLite and PostgreSQL.
- `alembic check` clean on both database engines.

## Failure injection / chaos

- Provider 429 requeues a job with backoff and surfaces the error.
- A stale worker heartbeat is reaped and requeued.
- A database outage makes `/readyz` return `503` with `database: error`.
- Storage errors fail readiness and increment the storage error metric.
- Storage write failures propagate and are counted.

## Security review

- Final S1–S24 security review: [`final-security-review.md`](final-security-review.md)
- OWASP-style suite covers auth matrix, cross-user IDOR, path traversal, XSS +
  CSP, security headers, rate limits, payment tampering, secret-free responses,
  public-share gating, `.dockerignore`, Vercel headers, and localStorage hygiene.

## Payment and credit reconciliation

Fresh local database: `alembic upgrade head` → `python scripts/seed_dev.py` →
`python scripts/reconcile_credits.py` → `python scripts/reconcile_payments.py`.

```text
Credit reconciliation: OK (no mismatches).
Payment reconciliation: OK (no mismatches).
```

## Local disaster recovery drills

### Postgres logical restore drill

```bash
PATH="$PWD/.venv/bin:$PATH" \
PG_CONTAINER=authograph-pg9 PGUSER=postgres PGPASSWORD=postgres \
SOURCE_DB=authograph_drill TARGET_DB=authograph_drill_restored \
RUN_MIGRATIONS=1 \
DATABASE_URL=postgresql://postgres:postgres@localhost:55437/authograph_drill \
scripts/dr/postgres_restore_drill.sh
```

Result:

```text
Restore drill passed: marker=restore-drill tables=20 revision=0014_publications
```

### Object storage version-restore drill

Local moto S3 server; versioning enabled, object overwritten and deleted, then
the first version restored via `copy_object`:

```text
Object storage restore drill passed: key=dr/restore-drill.txt version=35292ae5-52cc-4b73-aff0-0d45c014c35f
```

## Local load profile

Health/readiness endpoints, 20s per level, single-process Uvicorn + SQLite:

| Concurrent users | `/healthz` requests | `/readyz` requests | p95 | Failures |
|---:|---:|---:|---:|---:|
| 10 | 275 | 56 | 5 ms | 0 |
| 50 | 1319 | 302 | 5 ms | 0 |
| 100 | 2574 | 491 | 5 ms | 0 |

The generation load harness is included at `scripts/load/`; a live 50/100
generation run using real provider keys is a staging drill and is intentionally
not part of the portfolio release.

## Docker and compose

- `docker build -t authograph:week17 .` succeeds.
- Standalone container smoke: `/healthz` `200`, `/readyz` ready with database,
  migration, and storage checks, and 34 `authograph_*` metric series exposed.
- Compose stack: Postgres, Redis, one-shot migration, API, and worker healthy;
  `/readyz` reports migration `0014_publications`, queue, storage, and database
  ready.

## Observability

- Local observability stack (Prometheus, Alertmanager, Grafana, Jaeger, OTLP
  collector) started healthy.
- Prometheus scraped `/metrics`.
- Grafana health endpoint returned `200`.
- Jaeger received `authograph-api` and `authograph-worker` services and a real
  API request trace matching its JSON log `trace_id`.

## Demo assets

- Screenshots: `docs/assets/screenshots/*.jpeg` (captured from the running
  React app with seeded demo data).
- Product film: `brag-output/brag.mp4` (20s, 1920×1080) with poster
  `brag-output/brag.jpg` and `brag-output/share-copy.txt`.
- Source composition: `brag-output/composition/`.

## CI

- CI workflow covers lint, Bandit, Gitleaks, architecture, typecheck, migrations,
  full tests, dependency audit, frontend build/audit, Docker build + runtime
  smoke, Terraform validation, compose validation, and Prometheus rule tests.
- Release workflow `release.yml` is included as reviewed infrastructure code.
  Production deployment is intentionally out of scope for this portfolio release.
