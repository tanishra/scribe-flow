# Week 15 — Publishing subsystem and OAuth

## Decision

Publishing is a durable, idempotent subsystem, not a direct route-to-HTTP call:

```text
publish request → publications row → attempt → provider adapter
                         ↓                    ↓
                  retry/dead-letter      external URL
                         ↓
                 publishing worker / scheduled cron
```

The API keeps a synchronous wait path for the current UI, while the same
publication row can be processed by the worker for async, scheduled, and retry
flows.

## What changed

### Publisher port and adapters

- Extended `Publisher` with:
  - `publish(request)`
  - `validate(request)`
  - `refresh(request)`
- Added `RefreshedCredential`.
- Added a shared `BasePublisher` default.
- Kept one adapter class per platform: Dev.to, Hashnode, Medium, LinkedIn.
- Added pure renderers in `app/domain/publishing_renderers.py`:
  - Dev.to payload
  - Hashnode GraphQL variables
  - Medium payload
  - tag normalization and canonical URLs
- LinkedIn refresh uses the OAuth token endpoint when client credentials and
  a refresh token are available.

### Publications and idempotency

Migration `0014_publications` adds `publications`:

- owner, blog, job, platform, status
- unique idempotency key
- content version
- external URL, attempts, max attempts, last error, response JSON
- scheduled/next-attempt/lock timestamps

The idempotency key is:

```text
publish:{job_id}:{platform}:{sha256(content)[:16]}
```

Repeated requests with the same content return the existing published URL or
pending status instead of posting again. Edited content gets a new key.

### Outbox, worker, and retries

- Added `PublicationService` for attempts, token refresh, success, retry, and
  dead-letter transitions.
- Added `workers/publishing_worker.py`:
  - `publish_publication_job`
  - `publish_scheduled_job`
  - `refresh_linkedin_tokens_job`
- Added queue support for `enqueue_publication`.
- Retries use exponential backoff controlled by:
  - `PUBLISH_MAX_ATTEMPTS`
  - `PUBLISH_RETRY_BASE_SECONDS`
  - `PUBLISH_RETRY_MAX_SECONDS`
- Exhausted attempts move to `dead_letter`.
- A cron scans due pending/retrying/scheduled rows every minute.
- A daily cron refreshes LinkedIn tokens expiring within one day.

### API and UI

- Kept the existing publish routes and added scheduled publishing through the
  `scheduled_at` query parameter.
- Added:
  - `GET /api/v1/publish/status/{job_id}`
  - `POST /api/v1/publish/publications/{id}/retry`
- Publish responses include `publication_id` and `publication_status`.
- Frontend publishing hub shows publication status, attempts, last error, and
  a retry action.
- `PUBLISH_ASYNC=true` queues the initial attempt instead of waiting.

### Images and publishing content

- Added `prepare_content`:
  - CDN URL when `CDN_BASE_URL` and a public object URL are available
  - otherwise a 7-day signed URL
  - CDN-backed assets are explicitly marked public for the published content
- Worker and API both use the same content preparation path.

### LinkedIn OAuth

- Added `/auth/linkedin/oauth/url` and `/auth/linkedin/oauth/callback`.
- State is HMAC-signed and expires after 10 minutes.
- Callback exchanges the code, resolves the LinkedIn URN, and stores the
  encrypted access/refresh token in the vault.
- PAT/manual token support remains.
- Existing profile integration-status shape is unchanged.

### Canary

- Added `scripts/publish_canary.py` and `make publish-canary` for a deliberate
  post-deploy publish to a test account.

## Verification

- **263 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- `ruff` clean; 4 import-linter contracts kept.
- Targeted `mypy` passes.
- Frontend build passes.
- Alembic upgrade/check passes on SQLite and Postgres, including `0014`.
- Docker image builds.
- Compose smoke test: API/worker healthy.
- Tests cover:
  - publisher validation/refresh contracts
  - ownership
  - idempotent repeat publish
  - failure scheduling a retry
  - token refresh persistence
  - CDN image rehosting and public visibility
  - outbox worker publish and blog URL update
  - scheduled publish queueing
  - publication status/retry API
  - atomic claims, backoff, and stale-attempt recovery
  - scheduled cron de-duplication
  - LinkedIn OAuth state and callback
  - LinkedIn token refresh job

## Deployment notes

1. Back up the database, then run `alembic upgrade head` for `0014`.
2. Deploy API and worker together. The same worker process now runs generation,
   publication, scheduled-publish, and token-refresh jobs.
3. Set `PUBLISH_ASYNC=false` to keep the current synchronous UI behavior, or
   `true` to queue the first attempt. Retries and scheduled attempts always use
   the worker.
4. Set `PUBLISH_MAX_ATTEMPTS`, `PUBLISH_RETRY_BASE_SECONDS`, and
   `PUBLISH_RETRY_MAX_SECONDS`.
5. Set `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET`, and
   `LINKEDIN_REDIRECT_URI` to enable OAuth. Keep PAT support available.
6. Confirm the worker logs `publish_publication_job`,
   `cron:publish_scheduled_job`, and `cron:refresh_linkedin_tokens_job`.
7. Publish one canary with `make publish-canary JOB=<job> PLATFORM=devto` and
   verify the external URL plus `GET /publish/status/{job}`.
8. Confirm duplicate publish requests with the same content return the same URL.
9. Confirm `retry` moves a dead-letter publication back to pending.
10. Roll back by redeploying the previous image; `0014` is additive. Set
    `PUBLISH_ASYNC=false` for the synchronous path.
11. A `publishing` row with a lock older than 15 minutes is treated as a
    crashed attempt and is picked up by the scheduled scan.

## Deferred

- Provider-side duplicate prevention after an ambiguous timeout for platforms
  without an update-by-URL API.
- Scheduled-publish date picker in the frontend (the API accepts `scheduled_at`).
- Per-platform rate limiting beyond the route-level limiter.
- LinkedIn OAuth app review and production redirect verification.
- A real canary post to a test account in staging.
- Publication analytics and retry dashboards beyond the status endpoint.
