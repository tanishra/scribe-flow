# Week 6 — Durable jobs and the API/worker split

## What changed

### Durable job records

- Added a `jobs` table with:
  - logical `job_id`, user, status, topic, tone, mode
  - per-user `idempotency_key`
  - attempts/max attempts
  - worker lock, lock time, heartbeat, timeout, next retry
  - terminal error and one-time credit-refund flag
- Added `JobStatus` and an explicit state machine:
  `queued → running → succeeded | failed | timed_out | cancelled`, with
  `running → queued` for retries. Terminal states cannot transition.
- A `Blog` row is still created for content and API compatibility; its status
  mirrors the job (`queued`, `processing`, `completed`, `failed`, `abandoned`).

### Arq and Redis

- Added **Arq 0.28** on Redis as the queue library chosen in ADR 0001.
- `app/services/queue_service.py` owns the async pool, enqueue, shutdown, and
  readiness checks.
- `redis` is pinned to `5.3.1` because Arq requires `redis<6`; this client works
  against Redis 7.x servers.
- Queue name is configurable with `JOB_QUEUE_NAME`.

### API

- `/api/v1/generate` and `/api/v1/jobs` accept an `Idempotency-Key` header.
- With `USE_DURABLE_JOBS=true`:
  - the API creates the job and debits one credit atomically
  - returns **202** with `job_id`, `status`, and a stream token
  - enqueues the job and never runs the graph in the API process
  - a duplicate key returns the same job without a second debit
- If Redis is unavailable, the API returns 503, leaves the job queued, and the
  reaper recovers it later.
- `GET /status/{job_id}` now includes job status, attempts, max attempts, next
  retry, and the job error.
- Cancellation marks the job `cancelled`, the blog `abandoned`, and refunds
  exactly once.

### Worker

- `workers/generation_worker.py` consumes `generate_blog_job`:
  - claims the row with a lock and start timeout
  - runs the shared generation loop
  - persists thoughts, intermediate content, and the final result
  - refreshes the heartbeat every `JOB_HEARTBEAT_SECONDS`
  - exits early when cancellation is requested
- Retries use exponential backoff from `JOB_RETRY_BASE_SECONDS` up to
  `JOB_RETRY_MAX_SECONDS`, capped by `JOB_MAX_ATTEMPTS`.
- Terminal failure writes `failed` and a safe error string.
- Graceful shutdown waits `JOB_SHUTDOWN_GRACE_SECONDS`; a cancelled in-flight job
  is requeued unless it was explicitly cancelled or exhausted its attempts.

### Reaper

- `workers/reaper.py` runs every 30 seconds via an Arq cron:
  - marks jobs whose start timeout has passed as `timed_out`
  - requeues jobs with a stale heartbeat if attempts remain
  - fails them after the maximum attempts
  - recovers queued jobs that never reached Redis
- The cron also runs at worker startup, so a restarted worker recovers the queue.

### Local development

- Added `docker-compose.yml` with:
  - Postgres 16
  - Redis 7
  - a one-shot `migrate` service
  - API
  - worker
- API, worker, and migrate share one image; the worker command is
  `arq workers.generation_worker.WorkerSettings`.
- The `outputs` directory is a shared volume so worker-written files are served
  by the API.
- `/readyz` checks Postgres and, when durable jobs are enabled, Redis.
- Added an admin `GET /api/v1/admin/jobs` view for status, attempts, and errors.

### Streaming note

Week 6 deliberately keeps the in-process `StreamManager` for the legacy path.
Durable jobs do not have an in-memory queue in the API process, so the existing
frontend polling fallback shows progress until the Week 7 event log and
cross-worker SSE replace it. The frontend now sends an idempotency key and
disables the generate button while a request is starting.

## Verification

- **132 tests pass** on Python 3.11 and 3.13 with `TEST_REDIS_URL` set.
- Without Redis, the real-Arq integration tests skip and the rest pass.
- `ruff` clean.
- `mypy` clean on the CI-checked modules.
- `npm run build` clean.
- Alembic upgrade/check clean on SQLite and Postgres.
- Docker image builds with Arq and the Redis 5.3.1 client.
- `docker compose up` starts Postgres, Redis, migrations, API, and worker;
  `/readyz` returns `{"status":"ready"}` and the worker logs
  `generate_blog_job, cron:reap_jobs`.
- Tests cover:
  - 202 + job creation
  - duplicate idempotency key
  - queue-unavailable handling
  - worker consume
  - retry then terminal failure
  - cancellation/refund idempotency
  - graceful shutdown requeue
  - stale-heartbeat requeue
  - timeout
  - max-attempt failure
  - lost queued-job recovery
  - state transitions and backoff
  - real Arq enqueue/consume in CI
  - queue readiness

## Deployment notes

1. Copy `.env.example` to `.env` and fill the AI, Google, payment, and encryption
   keys before `docker compose up`; the compose file treats `.env` as optional so
   the services still boot for a smoke test without it.
3. Run `alembic upgrade head` before starting the API. Migration `0007_jobs`
   creates the jobs table.
4. Set `REDIS_URL` and `USE_DURABLE_JOBS=true` for the API.
5. Run the worker as a separate process:
   `arq workers.generation_worker.WorkerSettings`.
6. Keep API and worker on the same database and shared `outputs` storage.
7. Give the worker a shutdown grace period longer than
   `JOB_SHUTDOWN_GRACE_SECONDS` (compose uses 90 seconds). The image healthcheck
   targets the API `/healthz`; disable or override it on worker containers
   (compose already disables it).
8. Alert on:
   - `/readyz` failures
   - Redis queue depth and worker count
   - jobs stuck in `running` past `JOB_STALE_SECONDS`
   - `failed`/`timed_out` job rate
9. Scaling workers is safe: `mark_running` is a database claim and Arq job IDs
   are idempotent.
10. To roll back, set `USE_DURABLE_JOBS=false` and redeploy the API. Keep the
    worker running so it can drain queued jobs, or stop it and let the reaper
    recover after re-enabling.
11. Durable jobs fall back to frontend polling until Week 7. This is expected,
    not a stream failure.

## Deferred

- `job_events`, resumable SSE, and cross-worker live progress are Week 7.
- Credit holds/ledger and paid-job accounting are Week 8.
- The in-process path is temporary and should be deleted after the durable path
  has run in staging.
