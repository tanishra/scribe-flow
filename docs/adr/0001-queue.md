# ADR 0001 — Use Redis + Arq for durable jobs

- **Status:** Implemented (Week 6); event table follows in Week 7
- **Date:** 2026-12-13
- **Week:** 0 (decision), Week 6 (implementation)

## Context

Generation currently runs as an `asyncio.create_task` inside the API process. A restart loses the job, there is no global concurrency control, and a dead worker is indistinguishable from a slow one.

## Decision

Use **Redis** as the queue backend and **Arq** as the asyncio-native job runner. The worker runs the LangGraph workflow and writes progress to a Postgres `job_events` table.

Arq was chosen over Celery because the application is already asyncio-first, and over Temporal because the team is small and the first step should be simple to operate. Temporal remains a valid upgrade if the workflow needs cross-service durable execution later.

## Consequences

- Positive: durable jobs, retries, timeouts, dead-letter handling, independent worker scaling.
- Negative: one more service (Redis) to operate and monitor.
- Follow-up: add a reaper, heartbeat, graceful shutdown, and a dead-letter state in Week 6.
