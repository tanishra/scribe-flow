# Week 7 — Event log, resumable SSE, and reliable cancellation

## What changed

### Event log

- Added `job_events`: `id`, `job_id`, `seq`, `type`, `payload_json`, `created_at`.
- Added a unique `(job_id, seq)` constraint and an index on `(job_id, seq)`.
- Sequence allocation is serialized per job with a database row lock and an
  in-process lock; the unique constraint is the final guard.
- Event payloads are JSON and are treated as contracts. Full plan, evidence,
  content, SEO, and image payloads are stored.
- `job_events` has no foreign key to `jobs` so legacy in-process jobs can log
  progress before durable Job rows exist.
- Added a storage adapter at `app/adapters/events_postgres.py` and an event port
  at `app/ports/events.py`.

### Explicit graph events

- Removed the LangChain `on_chain_start`/`on_chain_end` mapping from
  `app/main.py`.
- Graph nodes now emit explicit events through a context-bound publisher:
  - `stage_started`
  - `thought`
  - `plan_created`
  - `evidence_found`
  - `section_completed`
  - `image_planned`
  - `content_updated`
  - `seo_ready`
- The worker emits lifecycle events:
  - `job_started`
  - `job_completed`
  - `job_failed`
  - `job_cancelled`
- Every emitted event checks the cancellation callback first, giving nodes
  frequent safe points.

### Resumable SSE and polling

- Added `GET /api/v1/jobs/{job_id}/events?after=<seq>` for owner/admin polling.
- Added `GET /api/v1/jobs/{job_id}/stream`:
  - supports `after` and the standard `Last-Event-ID` header
  - authenticates with the session cookie or a short-lived stream token
  - reads from Postgres, so any API worker can serve any job
  - sends `id`, `event`, and JSON `data` frames
  - sends a `ping` heartbeat every 15 seconds
  - closes on `job_completed`, `job_failed`, or `job_cancelled`
- The old `/api/v1/stream/{job_id}?token=...` endpoint remains as a deprecated
  alias for one release.
- Removed the in-memory `StreamManager`; it cannot work across workers.

### Cancellation

- Added `cancel_requested_at` to `jobs`.
- `POST /api/v1/cancel/{job_id}`:
  - is idempotent
  - marks the Job `cancelled`
  - marks the Blog `abandoned`
  - refunds exactly once
  - emits one `job_cancelled` event
- The worker checks the cancellation flag before every graph event and in its
  heartbeat loop. A cancelled queued job never starts.
- The reaper emits terminal `job_failed` events for timeouts and exhausted
  retries, so SSE clients always receive a terminal frame.

### Retention

- Added `JOB_EVENT_RETENTION_DAYS` (default 14).
- Added a daily Arq cron `prune_job_events` that removes old event rows.

### Frontend

- Replaced `EventSource` with a `fetch`-based SSE client that sends cookies and
  `Last-Event-ID`.
- Tracks the last sequence number and reconnects from the cursor.
- Applies explicit event types to plan, evidence, images, content, SEO, and
  terminal status.
- Resumes from the event log when opening a job from history.
- Falls back to status polling when SSE fails or the browser cannot stream a
  response body.
- Refreshes an expired access cookie once when a stream returns 401.

## Verification

- **144 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- `ruff` clean.
- `npm run build` clean.
- Alembic upgrade/check clean on SQLite and Postgres.
- Tests cover:
  - concurrent event ordering and per-job sequence isolation
  - cursor queries (`after=10` returns 11+)
  - SSE replay from a cursor and terminal close
  - stream-token and cookie authentication
  - cross-user stream rejection
  - idempotent cancellation with one terminal event
  - worker lifecycle events
  - event retention pruning
  - event-port cancellation checks

## Deployment notes

1. Run `alembic upgrade head`; migration `0008_job_events` adds the event table
   and `jobs.cancel_requested_at`.
2. No sticky sessions are required. Any API worker can serve an event stream
   because progress lives in Postgres.
3. Configure the reverse proxy to disable response buffering for SSE and set a
   read timeout comfortably above the 15-second heartbeat.
4. Cookie-authenticated streaming requires the frontend and API to remain
   same-site, as in the Vercel `/api` rewrite. Cross-site deployments need a
   backend-for-frontend or a stream token.
5. Keep `JOB_EVENT_RETENTION_DAYS` aligned with operational and support needs.
   Event payloads can include full draft content, so the table grows faster than
   a metadata-only log.
6. Treat event type and payload shapes as contracts. Version fields before
   changing them.
7. The old `/api/v1/stream/{job_id}` endpoint is deprecated. Remove it after one
   release once clients have moved to `/api/v1/jobs/{job_id}/stream`.
8. Monitor the `job_events` row count, prune failures, SSE connection counts,
   and terminal-event latency.
9. Cancellation refunds remain direct `credits_left` changes until the Week 8
   ledger. The one-time flag prevents duplicate refunds in the meantime.

## Rollback

- Migration `0008` is additive; the previous API image can run against the new
  schema.
- The old stream endpoint remains available, but it is backed by the event log,
  not the removed in-memory queue.
- If the event log is unavailable, the frontend polling fallback still reads
  `/api/v1/status/{job_id}`.
