# Architecture

AuthoGraph is a production-style, modular-monolith content pipeline for generating,
editing, evaluating, sharing, and publishing technical articles. It keeps a small
FastAPI API surface, a separate durable worker role, and a React SPA, while
preserving a strong boundary between domain logic, application workflows, ports,
and external adapters.

> The week-by-week implementation history lives in [`refactor.md`](../refactor.md).
> The original security review is in [`Review.md`](../Review.md), and the final
> security sign-off is in [`final-security-review.md`](final-security-review.md).

## Runtime topology

```mermaid
flowchart LR
    UI[React SPA<br/>Vite + TypeScript] -->|REST + cookies| API[FastAPI API<br/>stateless]
    API --> PG[(PostgreSQL<br/>jobs, events, credits,<br/>publications, sessions)]
    API --> RD[(Redis / Arq<br/>queue + rate limits)]
    RD --> W[Arq Worker<br/>LangGraph + publishing]
    W --> PG
    W --> ST[(Storage port<br/>local disk / S3-R2)]
    API --> ST
    API --> OBS[Logs / OTLP / Prometheus / Sentry]
    W --> OBS
    W --> EXT[LLM, search, image,<br/>publishers, payments]
    API --> EXT
```

**Runtime roles**

- **API**: authentication/sessions, job creation, SSE gateway, blog/assets,
  payments, admin, publishing routes, health/readiness/metrics.
- **Worker**: generation jobs (`generate_blog_job`), publication outbox jobs
  (`publish_publication_job`), reaper/cron jobs, credit reconciliation, retention.
- **Postgres**: system of record for all durable state.
- **Redis**: Arq queue, shared rate limits, and short-lived runtime coordination.
- **Storage port**: local disk for development/tests; S3-compatible object
  storage for production. Markdown and images are stored under owner/job keys.

## Request flows

### Durable generation

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant P as Postgres
    participant R as Redis/Arq
    participant W as Worker
    participant G as LangGraph

    B->>A: POST /api/v1/generate + Idempotency-Key
    A->>P: create Job + credit hold
    A->>R: enqueue generate_blog_job
    A-->>B: 202 + job_id + stream token
    W->>P: claim job, heartbeat, timeout
    W->>G: run workflow with job_id thread
    G-->>P: append job_events (mirrored summary)
    B->>A: GET /jobs/{id}/stream (resume cursor)
    A->>P: read events after seq
    A-->>B: SSE progress
    W->>P: finalize Blog + SEO + quality, capture hold
```

- The in-process path (`USE_DURABLE_JOBS=false`) remains only as a local
  single-process fallback; durable jobs are enabled in compose and the standard
  production shape.
- `job_events` is append-only and ordered per job; SSE replays from `after` or
  `Last-Event-ID`.
- Cancellation is checked at safe points, emits a terminal event, and releases
  the hold exactly once.

### Publishing

- `publications` is a durable outbox keyed by `(job, platform, content version)`.
- `PublicationService` owns attempt, retry/backoff, dead-letter, and token refresh.
- `workers/publishing_worker.py` processes queued/scheduled/due rows and runs a
  daily LinkedIn token-refresh cron.
- Atomic claims prevent concurrent API/worker attempts; stale `publishing` locks
  are recovered after 15 minutes.
- Per-platform adapters implement `publish`, `validate`, and `refresh` for
  Dev.to, Hashnode, Medium, and LinkedIn. Renderers build tags, canonical URLs,
  and cover images. CDN-backed assets are marked public for publishing, otherwise
  links are rewritten to 7-day signed URLs.
- Publish blocks unsafe or unsupported content using the moderation/PII,
  citation, and originality gates.

### Payments and credits

- Orders are server-priced from the plan catalog and verified against the
  gateway; webhook events are idempotent.
- `credit_ledger` is append-only; `credit_holds` track per-job holds.
- Every grant, hold, capture, release, and adjustment has an idempotency key.
- `scripts/reconcile_credits.py` compares cached balances, ledger, transactions,
  jobs, and holds; the worker runs the same reconciliation daily.

## Code map

```text
app/
  api/                 FastAPI assembly, routes, DTOs, legacy in-process path
  application/         use cases and application DTOs
  domain/              pure rules: jobs, credits, publishing, budgets, entities
  ports/               protocols for LLM, search, images, storage, queue,
                       events, payments, publishers, credentials, clock, IDs
  adapters/            OpenAI, Tavily, Gemini, S3/local, Redis, Postgres events,
                       Razorpay, Dev.to/Hashnode/Medium/LinkedIn, KMS
  repositories/        SQL/query ownership and UnitOfWork
  services/            orchestration, auth/session, credentials, quality,
                       moderation, publishing, evals, usage, storage facade
  nodes/               LangGraph nodes: router, researcher, planner, writer,
                       editor, reducer (merge/images/SEO), outline, react
  graph/               workflow wiring and checkpointer selection
  prompts/             versioned prompt registry and style guide
  observability/       tracing, metrics, Sentry, /metrics, worker wrapper
  routers/             feature HTTP routers (auth, payment, admin, support,
                       publishing/*)
  schemas/             Pydantic/SQLModel request, response, and DB models
  container.py         composition root
workers/               Arq generation/publishing worker + reaper/crons
alembic/               migrations 0001–0014
evals/                 golden set, offline fakes, baseline, CLI
tests/                 unit, integration, security, chaos, E2E, snapshots
infra/                 Prometheus/Grafana/OTel compose + validated Terraform
scripts/               seed, reconcile, migrations, DR drills, load profiles
```

### Dependency rule

```text
api / workers → application use cases → domain
                       ↓
                     ports
                       ↑
                 adapters (SDK details)
```

- `domain` has no FastAPI, SQLAlchemy, LLM SDK, payment, or HTTP imports.
- `application` depends on ports and repositories, not concrete adapters.
- `adapters` implement ports and contain SDK-specific code.
- `repositories` own queries; routers and services do not compose SQL.
- `app/container.py` constructs concrete adapters and injects them.
- `lint-imports` enforces the bounded-context and dependency rules in CI.

## Data and persistence

| Table group | Purpose |
|---|---|
| `user`, `sessions`, `integration_credentials`, `audit_log` | identity, cookie sessions, encrypted provider credentials, audit trail |
| `otp` | hashed OTPs, send/attempt counters, lockout |
| `jobs`, `job_events` | durable job state, retries/timeouts, append-only progress log |
| `blog`, `assets` | content metadata, quality/SEO JSON, ownership, object keys |
| `credit_ledger`, `credit_holds` | immutable credit accounting |
| `payment_orders`, `payment_events`, `transactions` | server-authoritative payments and replay protection |
| `publications` | publishing outbox, attempts, idempotency, dead-letter state |
| `usage_events`, `eval_runs` | cost accounting and golden-set evaluation results |
| `feedback` | support/feedback intake |
| LangGraph checkpoint tables | resumable graph state keyed by `job_id` |

## AI pipeline and quality

- LangGraph orchestrates router → optional research → planner → sequential
  writers → editor → merge → image strategy/generation → SEO/finalization.
- `job_id` is the checkpoint thread ID; failed nodes resume from persisted state.
- Nodes receive injected ports; retries, timeouts, fallback model, and token/cost
  budgets are configured in the graph and domain budgets.
- Prompts live in versioned Markdown files; prompt/schema alignment is tested.
- Editor checks word budgets, bullet coverage, duplication, intro/conclusion
  structure, citation coverage, and URL liveness.
- Moderation/PII/originality checks run before publishing.
- `evals/run_eval.py --fake --check` runs a 30-case golden set in CI with a
  known-bad baseline guard.

## Security model

- Google ID tokens require audience, issuer, and `email_verified=true`.
- Access tokens are short-lived; refresh tokens are rotating, hashed, and
  server-revocable. Browser auth uses httpOnly/SameSite cookies, not localStorage.
- Credentials are encrypted with a versioned Fernet key ring and fail closed.
- Every blog/job/asset/publish route enforces owner/admin ownership.
- Public rendering sanitizes Markdown HTML and sets a strict CSP.
- Uploads are type/size checked and re-encoded.
- Rate limits are user/IP-aware and route-scoped.
- Payments are server-authoritative with replay-safe grants.
- See [`final-security-review.md`](final-security-review.md) for S1–S24 evidence.

## Observability

- Structured JSON logs include `request_id`, `job_id`, `user_id`, `route`,
  `status`, trace/span IDs, and redact credentials/PII.
- OpenTelemetry traces propagate from API to Arq worker over W3C trace context;
  httpx, Redis, SQLAlchemy, and botocore are instrumented.
- Prometheus metrics cover HTTP latency, jobs, retries, queue depth/age, LLM
  errors/429s, image/publish failures, payment mismatches, storage errors, cost,
  and SSE lifecycle.
- `docs/slo.md`, `infra/prometheus/alerts.yml`, and
  `infra/grafana/dashboards/authograph-overview.json` define/visualize SLOs.
- `/readyz` checks database, migration revision, Redis/queue, and storage.

## Runtime and operations

- Docker image runs Gunicorn/Uvicorn as a non-root user with healthcheck.
- Compose runs Postgres, Redis, one-shot migration, API, and worker.
- Migrations are a release step, never an app-startup upgrade for Postgres.
- Local DR drills: Postgres logical restore (`scripts/dr/`) and S3 version
  restore; RTO/RPO documented in [`dr.md`](dr.md).
- Terraform under `infra/terraform/` is validated infrastructure-as-code for a
  production AWS topology; it is not required to run the portfolio application
  locally.

## Verification

- 300+ automated tests across unit, integration, security/OWASP, chaos, and
  an end-to-end API/worker flow (`tests/e2e/test_full_portfolio_flow.py`).
- CI gates: Ruff, mypy, import-linter, Bandit, Gitleaks, pip-audit, Alembic
  drift check, pytest, frontend production build, Docker build + runtime smoke,
  Terraform validate, Prometheus rule tests, and offline evals.
- Local load profile: 10/50/100 concurrent users against health endpoints;
  generation load harness is in `scripts/load/`.
