# LinkedIn and resume write-up

## LinkedIn post

I built **AuthoGraph AI** — a production-grade, multi-agent content pipeline that takes one topic and produces a researched, edited, evaluated, and publishable technical article.

The interesting part wasn’t the prompt. It was the production spine:

• **Durable jobs + resumable SSE** on Postgres, Redis, and Arq
• **LangGraph pipeline** with checkpoints, retries, fallbacks, citations, budgets, and an editor pass
• **Exact-once payments and credits** with an append-only ledger, webhook idempotency, and reconciliation
• **Durable publishing outbox** for Dev.to, Hashnode, Medium, and LinkedIn with retries, dead-letter state, and OAuth token refresh
• **Security hardening** across sessions, credential encryption, ownership checks, XSS/CSP, uploads, and rate limits
• **Observability** with JSON logs, OpenTelemetry traces across API → queue → worker, Prometheus SLO metrics, Grafana dashboards, and alert rules
• **308 automated tests** across unit, integration, OWASP-style security, chaos, and end-to-end flows, plus 30/30 evals and a clean dependency audit

Built with FastAPI, React/TypeScript, LangGraph, PostgreSQL, Redis, Docker, OpenTelemetry, Prometheus, and Terraform-as-code.

Demo video and architecture: [link to repo]

#AIEngineering #LangGraph #FastAPI #BackendEngineering #Observability #PlatformEngineering

## Short version

AuthoGraph AI turns one topic into a researched, edited, evaluated, and publishable article — with durable jobs, exact-once credits, idempotent publishing, and full observability. Built with FastAPI, LangGraph, Postgres, Redis, React, and OpenTelemetry. 308 tests, 30/30 evals, and a 20-second demo.

## Resume bullets

**AuthoGraph AI — Production-Grade Multi-Agent Content Pipeline**  
*FastAPI · LangGraph · PostgreSQL · Redis · React · OpenTelemetry · Docker · Terraform*

- Built a modular-monolith AI content platform with a durable Arq/Redis worker split, LangGraph checkpointing, resumable SSE, prompt versioning, editor/citation quality gates, and 30-case CI eval suite.
- Designed an idempotent publishing outbox for four platforms with atomic claims, exponential backoff, dead-letter recovery, scheduled publishing, OAuth refresh, and CDN-aware media rewriting.
- Implemented an append-only credit ledger and server-authoritative payment flow with replay-safe webhooks, per-job holds, refunds, audit logging, and daily reconciliation.
- Hardened the system with cookie sessions, rotating refresh tokens, encrypted credential vaults, strict ownership checks, XSS-safe public rendering, upload validation, rate limits, and OWASP-style security tests.
- Added production observability and delivery controls: structured JSON logs with PII redaction, OTLP tracing, Sentry, Prometheus SLO metrics, Grafana dashboards, alert simulations, Docker/Compose, Terraform IaC, restore drills, and CI gates.
- Verified with 308 automated tests across Python 3.11/3.13, 30/30 offline evals, clean `pip-audit`, Gitleaks, Bandit, import-linter, Alembic drift checks, and Docker smoke tests.

## Interview talking points

1. **Why a durable outbox?** Publishing is a distributed write; a timeout does not mean failure. One row per `(job, platform, content version)` with an idempotency key and atomic claim prevents duplicate/lost attempts.
2. **Why an append-only ledger?** A mutable credit counter cannot explain balance changes or reconcile payments. Holds, captures, releases, grants, and adjustments each have idempotency keys and audit history.
3. **Why keep the modular monolith?** One deployable codebase with two runtime roles (API and worker) was the right complexity level; enforced boundaries (`lint-imports`, ports/adapters) keep it maintainable without microservice overhead.
4. **How do you test reliability?** Worker-kill/reaper tests, provider 429 injection, storage failures, DB outage readiness checks, idempotent payment/publish tests, and a real API→graph→worker E2E flow.
5. **What would you do next?** Real provider canary runs, live golden-set evals, and replacing the remaining in-process dev fallback with a fully worker-only local mode.

## One-liner

**AuthoGraph AI:** one topic in, a researched, edited, evaluated, and publishable technical article out — with a production-grade spine.
