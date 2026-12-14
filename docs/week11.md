# Week 11 — Use cases, thin routers, and bounded contexts

## Decision

Keep the modular monolith, but make the boundaries explicit:

```text
HTTP adapter (app/api, app/routers)
        ↓
bounded-context facade (app/modules)
        ↓
application use case (app/application/use_cases)
        ↓
domain + ports ← adapters + repositories
```

## What changed

### Application use cases

Added one class per workflow:

- `GenerateBlog`, `CancelJob`, `GetJobStatus`, `SaveDraft`, `ShareBlog`
- `CreatePaymentOrder`, `VerifyPayment`
- `PublishPost`
- `UpdateProfile`
- `GetAdminStats`

Use cases own the application flow. Routers translate HTTP input, resolve
dependencies, call a use case, and translate errors back to HTTP.

### API package

`app/api.py` became `app/api/`:

- `app/api/app.py` — `create_app`, middleware, static mount, lifespan
- `app/api/routes/jobs.py` — create/cancel/status streaming/event replay
- `app/api/routes/blogs.py` — status, drafts, content, sharing, public render
- `app/api/routes/assets.py` — protected, signed, and CDN asset delivery
- `app/api/dto.py` — HTTP request/response DTOs
- `app/api/runtime.py` — process-local task state and container lookup
- `app/api/inprocess.py` — the legacy in-process generation path

The FastAPI lifespan now replaces `@app.on_event("startup"/"shutdown")`.

### Reducer split

`app/nodes/reducer.py` became `app/nodes/reducer/`:

- `MergeContent`
- `DecideImages`
- `GenerateImage`
- `FinalizeSeo`

`ReducerNode` remains a small facade so the LangGraph wiring does not change in
the same step.

### Publishing split

`app/routers/publish.py` became `app/routers/publishing/`:

- `common.py` — ownership, content, signed asset URLs, credential resolution
- `linkedin.py`, `devto.py`, `hashnode.py`, `medium.py`
- `publish.py` — compatibility shim for the old import path

### Bounded contexts

`app/modules/` exposes facades for:

- `identity`
- `billing`
- `generation`
- `publishing`
- `admin`

The facades re-export use cases and application DTOs. Import-linter prevents
contexts from importing HTTP or adapter internals.

### Contracts and snapshots

- Added an OpenAPI snapshot test (`tests/snapshots/openapi.json`, 50 paths).
- Added port contract tests for LLM, search, image, queue, event bus, publisher,
  clock, IDs, and secret storage.
- Added a fourth import-linter contract for bounded contexts.
- Added a use-case test with a fake queue.

### Time, schema, and retention

- Added `app.utils.time.utcnow()`; removed every `datetime.utcnow()` call.
- Added `UTCDateTime`, which stores naive UTC for SQLite/Postgres compatibility
  and returns timezone-aware UTC objects in Python.
- Migration `0011_security_cleanup` drops the unused `password_hash` column and
  adds indexes on `blog.created_at` and `blog.status`.
- Added a daily `prune_expired_otps_job` cron. Job-event pruning already runs
  daily.
- Added `delete_expired` to `OtpRepository` and an integration test.

## Verification

- **195 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- `ruff` clean.
- `lint-imports`: 4 contracts kept, 0 broken.
- Targeted `mypy` check passes.
- OpenAPI snapshot matches 50 paths.
- Frontend build passes.
- Alembic upgrade/check passes on SQLite and Postgres, including migration
  `0011`.
- Docker image builds.
- Compose smoke test: `/healthz` and `/readyz` return ready; API, worker,
  Postgres, and Redis start cleanly.
- All use-case and graph tests run with fake ports; no network calls.

## Deployment notes

1. Back up the database, then run `alembic upgrade head`.
2. Migration `0011` drops `user.password_hash` and adds two blog indexes. The
   column was unused; confirm no external reporting query selects it before
   deploying.
3. Deploy the API and worker from the same commit. The API now builds its
   FastAPI app through the lifespan context.
4. No new environment variables are required.
5. Confirm `prune_expired_otps_job` appears in worker cron logs at 02:30.
6. Confirm API requests still return the same response shapes; the OpenAPI
   snapshot is the guard.
7. Roll back by redeploying the previous image and downgrading migration `0011`
   only if the old code still expects `password_hash`. The downgrade restores
   the empty column, not its data.
8. Timezone behavior is unchanged at the database level; Python values are now
   UTC-aware.

## Deferred

- Week 12 adds LangGraph checkpoints, retries, timeouts, prompt registry, and
  schema-aligned node I/O.
- Week 15 adds the publishing outbox, retries, OAuth refresh, and asset
  rehosting behind `PublishPost`.
- Remaining large services are cohesive but can be split further as behavior
  changes; the boundary is now enforced.
