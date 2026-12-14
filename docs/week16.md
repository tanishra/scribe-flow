# Week 16 — Observability, operations, CI/CD, load, and DR

## Decision

Production visibility is part of the application, not an afterthought:

```text
request/job context → JSON logs + trace + Sentry
        ↓
Prometheus metrics → alerts → runbook
        ↓
Grafana dashboard + SLO/error budget
        ↓
CI release workflow → migration task → ECS canary/circuit breaker → smoke
```

Everything is opt-in by configuration. Local tests and development do not need
an OTLP collector, Sentry DSN, or Prometheus server.

## What changed

### Structured logs and context

- Replaced the text logger with a JSON formatter by default
  (`LOG_JSON=false` keeps a redacted text format).
- Every record carries `request_id`, `job_id`, `user_id`, `route`, `status`,
  and, when tracing is active, `trace_id`/`span_id`.
- Request middleware logs one `request.completed` event with method, path,
  matched route, status, and duration.
- Worker jobs bind `job_id` and `user_id` for their full lifetime.
- Redaction covers bearer tokens, JWTs, API keys, token/secret assignments,
  OTPs, emails, phone numbers, and SSNs. The same sanitizer is used for Sentry
  events and breadcrumbs.
- `LOG_FILE_ENABLED=false` disables the rotating file handler in container
  environments that collect stdout.

### Tracing and errors

- OpenTelemetry SDK with an OTLP/HTTP exporter when
  `OTEL_EXPORTER_OTLP_ENDPOINT` is set.
- FastAPI, SQLAlchemy, httpx, Redis, and botocore instrumentation.
- W3C `traceparent` is injected into Arq job arguments and attached in the
  worker, so API → queue → worker is one trace.
- Sentry is initialized only when `SENTRY_DSN` is set. Request bodies and
  cookies are never sent; events and breadcrumbs are scrubbed with the logging
  redactor.

### Metrics and SLOs

Prometheus metrics are exposed at `/metrics`:

- HTTP request count and latency by method/route/status
- generation jobs by terminal status, duration, retries, and in-progress gauge
- queue depth and oldest-job age
- LLM requests, latency, errors by bounded kind (429/auth/timeout/5xx)
- image generation successes/failures
- publication outcomes and failures by platform
- payment/credit mismatches
- storage errors by operation
- usage cost and tokens
- SSE stream started/closed/failed

`docs/slo.md` defines API p95 < 300 ms, generation success > 97%, generation
p95 < 5 minutes, stream availability > 99.9%, publish success > 98%, queue age
< 5 minutes, zero payment mismatches, and zero storage errors.

Grafana dashboard: `infra/grafana/dashboards/authograph-overview.json`.
Prometheus rules: `infra/prometheus/alerts.yml`.
Alert-rule simulations: `infra/prometheus/tests.yml`.

### Readiness

`/readyz` now checks:

- Postgres (`SELECT 1`)
- Alembic revision
- Redis/Arq queue when durable jobs are enabled
- configured storage backend

It returns component-level JSON and `503` when any required check fails.
`/healthz` remains a process liveness check.

### Load and failure injection

- Locust profiles: `scripts/load/locustfile.py`
- Token/credit seeding: `scripts/load/seed_load_users.py`
- p95 release gate: `scripts/load/check_p95.py`
- Chaos tests: `tests/chaos/test_failure_injection.py`
  - provider 429 requeues with backoff
  - stale worker is reaped and requeued
  - storage failure fails readiness and increments the metric
  - storage write failure propagates and is counted

### Security and supply chain

- OWASP-style suite: `tests/security/test_owasp_suite.py`
  - auth matrix
  - cross-user blog/job/asset/publication access
  - path traversal
  - public-render XSS + CSP
  - security headers
  - rate limiting
  - payment amount tampering
  - secret-free profile response
  - explicit-share requirement
- Gitleaks config: `.gitleaks.toml`
- Bandit config: `[tool.bandit]` in `pyproject.toml`
- CI runs gitleaks, Bandit, `pip-audit`, and `npm audit`.
- Week 16 also upgraded FastAPI/Starlette, Pillow, cryptography, and related
  packages; `python-jose` was replaced with PyJWT. `pip-audit` is now clean.

### DR and infrastructure

- Terraform: `infra/terraform/`
  - RDS Postgres with 7-day PITR, encryption, deletion protection, alarms
  - versioned/encrypted/private S3 bucket
  - ElastiCache Redis
  - ECS Fargate API/worker with circuit-breaker rollback
  - ALB `/readyz` health check, optional HTTPS
  - Secrets Manager and CloudWatch logs
- RTO 4 hours / RPO 15 minutes documented in `docs/dr.md`.
- Postgres logical drill: `scripts/dr/postgres_restore_drill.sh`.
- S3 version-restore drill: `scripts/dr/object_storage_restore_drill.py`.
- Observability stack: `infra/docker-compose.observability.yml` with
  Prometheus, Alertmanager, Grafana, Jaeger, and an OTLP collector.

### CI/CD

- CI adds secret scanning, Bandit, Terraform format/validate, Prometheus rule
  tests, runtime Docker smoke, and the expanded typecheck.
- `release.yml` is a manual workflow with `staging`/`production` GitHub
  environments (production should require reviewers).
- Release order: build/push image → register task definition → run
  `alembic upgrade head` as an ECS task → update API and worker → wait for
  stability → smoke `/healthz`, `/readyz`, and `/metrics`.
- Migrations are a release step; the application does not upgrade Postgres at
  startup.

## Verification

- **304 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- CI #53 (week branch), #56 (CI secret-scan fix), and #57 (main) are green.
- Ruff, import-linter (4 contracts), and targeted mypy pass.
- Evals: 30/30 offline gates pass.
- Prometheus rule simulations: payment mismatch, queue backlog, and storage
  errors all fire.
- Terraform `fmt`/`init -backend=false`/`validate` pass.
- Postgres logical restore drill passed: marker restored, 20 tables,
  revision `0014_publications`.
- S3 version-restore drill passed against a local moto S3 server.
- Gitleaks: 0 findings with the narrow test-secret allowlist.
- Bandit: 0 remaining issues (B105/B110 skipped as documented; B608 annotated
  in the legacy dedupe script).
- Local health load: 10/50/100 concurrent users, p95 5 ms at each level
  (single-process uvicorn, local SQLite). Generation load with real providers
  remains a staging drill.
- Docker image builds and the standalone container smoke (one worker, SQLite)
  covers `/healthz`, `/readyz`, and 34 `authograph_*` metric series.
- Compose smoke passed with Postgres, Redis, API, and worker healthy;
  `/readyz` reported `0014_publications` and all components.
- The local observability stack started Prometheus, Alertmanager, Grafana,
  Jaeger, and the OTLP collector. Prometheus scraped the API, Grafana was
  healthy, and Jaeger received `authograph-api` and `authograph-worker` traces.
- A real API request produced a FastAPI span with the same `trace_id` shown in
  the JSON log.

## Deployment notes

1. Apply Terraform to staging first; confirm RDS PITR and S3 versioning.
2. Configure `METRICS_TOKEN`, `SENTRY_DSN`, and
   `OTEL_EXPORTER_OTLP_ENDPOINT`; keep `/metrics` private.
3. Start the observability stack or point the app at the managed
   Prometheus/OTLP/Sentry endpoints.
4. Run the release workflow for staging. Verify the migration task exit code and
   the ECS circuit breaker.
5. Confirm alerts route to a human receiver (replace the placeholder webhook in
   `infra/prometheus/alertmanager.yml`).
6. Run the 10/50/100 generation load profile with staging provider keys and
   record p95, failure rate, queue age, and cost.
7. Run the Postgres PITR and S3 version-restore drills against staging and
   record RTO/RPO.
8. Promote to production through the protected environment.
9. Roll back by redeploying the previous task definition; migrations are
   additive/expand-contract.

## Deferred

- Actual AWS apply and a real RDS PITR restore (requires staging account).
- Real S3 version-restore drill against the staging bucket.
- 50/100 concurrent generation load with provider keys and worker scaling.
- Automatic canary traffic shifting; ECS circuit breaker rollback is enabled,
  but percentage-based canary is not.
- Hosted status page and paging integration.
