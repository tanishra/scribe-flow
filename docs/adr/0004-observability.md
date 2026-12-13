# ADR 0004 — Observability: OpenTelemetry, Sentry, LangSmith

- **Status:** Accepted
- **Date:** 2026-12-13
- **Week:** 0 (decision), Week 16 (implementation)

## Context

The app has rotating log files and optional LangSmith traces. There are no metrics, alerts, request correlation, or health checks. Incidents are discovered by users.

## Decision

- **OpenTelemetry** for traces and metrics across the API, queue, worker, database, storage, and external calls.
- **Sentry** for exceptions and release tracking.
- **LangSmith** for LLM-specific traces.
- Structured JSON logs with `request_id`, `job_id`, `user_id`, and `route`.
- SLOs and alerts for job success, latency, queue depth, provider errors, publishing, and payments.

## Consequences

- Positive: incidents are visible in minutes; cost and quality can be measured.
- Negative: additional services and instrumentation work.
- Follow-up: redact secrets and PII before shipping logs; test alerts with simulated failures.
