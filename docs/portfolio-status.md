# Portfolio status

AuthoGraph is a **production-style portfolio release candidate**. The goal is
to demonstrate end-to-end product engineering and production hardening without
operating a public service.

## What is built

- Full-stack AI blog generation with LangGraph orchestration, resumable
  checkpoints, prompt registry, writer/editor passes, citations, SEO, images,
  budgets, moderation/PII/originality gates, and golden-set evals.
- Durable job/worker split with Postgres state, Arq/Redis queue, idempotency,
  heartbeats, timeouts, retries, reaper recovery, and resumable SSE.
- End-to-end credit ledger, payment verification/webhooks, holds, refunds,
  reconciliation, and audit trail.
- Object-storage port with local and S3-compatible adapters, signed URLs,
  asset metadata, cleanup job, and CDN-aware publishing.
- Publishing outbox with atomic claims, backoff, dead-letter state, scheduled
  publishing, platform renderers, and LinkedIn OAuth refresh.
- Hardened auth/session model, encrypted credential vault, ownership checks,
  sanitized public rendering, upload validation, and route-level rate limits.
- Structured JSON logs with PII redaction, OTLP tracing, optional Sentry,
  Prometheus SLO metrics, Grafana dashboard, alert rules, and readiness checks.
- React/TypeScript frontend with dashboard, history, article tabs, publishing
  hub, profile/vault/sessions, and admin system control.
- Automated tests across unit, integration, security/OWASP, chaos, E2E, evals,
  migrations, Docker smoke, Terraform validation, and alert simulations.
- Infrastructure-as-code blueprint (Terraform) and observability compose stack
  included for review and local experimentation.

## What is intentionally not deployed

- No public hosting, DNS, TLS certificates, or managed cloud account.
- No real payment provider, SMTP, OAuth, AI provider, or publishing credentials
  are stored in the repository.
- No production traffic, canary rollout, on-call rotation, or hosted status page.
- No live S3/RDS restore against a managed cloud account; local restore drills
  and Terraform configuration are provided and verified instead.

## Release candidate

Tag: `v1.0.0-rc.1`

The release candidate is intended to be cloned, run locally with Docker Compose
or `make run-api`, inspected, tested, and demonstrated. See
[`verification.md`](verification.md) for the exact command results and
[`final-security-review.md`](final-security-review.md) for S1–S24 closure.
