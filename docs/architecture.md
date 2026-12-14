# Architecture

This document describes the current system and the target shape we are moving toward. The detailed week-by-week plan is in [`refactor.md`](../refactor.md); the full review is in [`Review.md`](../Review.md).

## Current shape

- One FastAPI application (`app/api.py`) contains the public API, auth, payments, publishing, admin, and the LangGraph workflow.
- The React SPA (`frontend-react/`) calls the API through Vercel rewrites.
- Postgres stores users, sessions, jobs, job events, credits, assets, publications, payments, audits, OTPs, and feedback.
- Generated Markdown and images are written through a storage port. Local disk is the development adapter; S3/R2 is the production adapter.
- Durable jobs run in an Arq worker; the legacy in-process path remains behind `USE_DURABLE_JOBS=false`.
- LangGraph runs with a Postgres checkpointer; `job_id` is the thread ID, so a failed step can resume.
- Every LLM node has retry, timeout, and fallback-model behavior; jobs have token and cost budgets.
- Prompts are versioned Markdown files loaded through a registry.
- A sequential writer supplies previous-ending/next-goal context, and an editor
  pass enforces budgets, bullets, duplication, and citations.
- Citation IDs are stable URL-derived IDs; cited URLs are liveness-checked.
- SEO uses the full article and stores slug, keyword clusters, JSON-LD, and a
  quality report.
- Usage events record tokens, images, cost, plan, and A/B variant per call.
- Golden-set evals run in CI and persist `eval_runs`.
- Model roles route cheap/strong models; moderation and PII gates run before
  publishing.
- Publishing uses a durable `publications` outbox with idempotency keys,
  retries, dead-letter state, and a dedicated worker path.
- LinkedIn OAuth and refresh tokens live in the encrypted credential vault.
- Structured JSON logs carry request/job/user context and redact secrets/PII.
- OpenTelemetry traces span API, queue, worker, database, storage, and provider
  calls; Sentry is optional and scrubbed.
- Prometheus metrics expose SLOs for API latency, jobs, queue age, providers,
  publishing, payments, storage, cost, and SSE.
- Progress streams from the Postgres event log through resumable SSE.
- External services: OpenAI, Gemini, Tavily, Razorpay, Gmail SMTP, Dev.to, Hashnode, Medium, LinkedIn.

## Target shape

The product remains a **modular monolith**, split into two runtime roles:

```text
API (stateless)                Worker (queue consumer)
  auth, payments, publishing     LangGraph workflow
  SSE gateway                    image generation
  admin                          storage writes
        │                              │
        └────────── Postgres ──────────┘
                   Redis queue/events
                   S3/R2 assets
```

### Dependency rule

```text
api / workers  →  application use cases  →  domain
                          ↓
                        ports
                          ↑
                      adapters (OpenAI, S3, Razorpay, publishers)
```

- **Domain** has no FastAPI, SQLAlchemy, OpenAI, Razorpay, or HTTP imports.
- **Application** use cases depend on ports, not adapters.
- **Adapters** implement ports and contain SDK-specific code.
- **Repositories** own query construction. Application services and routers ask repositories for aggregates instead of composing SQL.
- **API/workers** are thin entry points.
- `app/container.py` is the composition root; it is the only place that constructs concrete adapters.

### Week 10–11 enforcement

The rule is executable, not just documentation:

- `lint-imports` runs in CI and locally through `make architecture`.
- `app.domain` may not import FastAPI, SQLAlchemy, SQLModel, LangChain, OpenAI, Google, Razorpay, boto3, HTTPX, or infrastructure modules.
- `app.ports` may not import adapters, services, repositories, routers, the database, or the container.
- `app.repositories` may not import routers, services, adapters, or the container.

Repository, use-case, and unit-of-work conventions:

- One repository module per aggregate under `app/repositories/`.
- `UnitOfWork` owns a session, exposes repositories, and provides `commit`/`rollback`.
- Routers no longer compose SQL; they call use cases, repositories, or application services.
- Application use cases own workflow steps and are one class per file.
- Transactional services keep commit/rollback orchestration while delegating reads and writes to repositories.
- Time is always UTC and timezone-aware in Python. `app.utils.time.utcnow()` is
  the only clock helper; `UTCDateTime` stores naive UTC for SQLite/Postgres
  compatibility and re-attaches UTC on read.

### Module map after Week 11

```text
app/
  domain/          # Job, CreditLedger, Publication, value objects, credit policy
  ports/           # LLM, Search, ImageGenerator, Storage, Queue, EventBus,
                   # PaymentGateway, Publisher, CredentialStore, Clock, IdGenerator
  adapters/        # OpenAI, Tavily, Gemini, S3/local, Redis, Postgres events,
                   # Razorpay, publishers, LinkedIn, KMS store
  application/     # use cases and application DTOs
    use_cases/     # generate, cancel, status, draft, share, publish, payments,
                   # profile, admin stats
  modules/         # bounded-context facades: identity, billing, generation,
                   # publishing, admin
  repositories/    # users, blogs, jobs, credits, assets, publications,
                   # payments, sessions, credentials, audit, OTP, UnitOfWork
  services/        # transaction orchestration and compatibility services
  nodes/           # thin graph nodes with injected ports
    writer.py      # sequential writer with previous/next context
    editor.py      # quality, citations, duplication, budgets
    reducer/       # MergeContent, DecideImages, GenerateImage, FinalizeSeo
  graph/           # LangGraph wiring, Postgres checkpointer, thread config
  prompts/         # registry + versions/v1/*.md + style guide
  domain/budgets.py # token and cost budgets
  schemas/node_io.py # explicit node input/output schemas
  schemas/quality.py # quality, citation, editor DTOs
  schemas/evals.py # golden-set, judge, and eval DTOs
  services/quality_service.py # deterministic checks and repairs
  services/citation_service.py # stable IDs and citation helpers
  services/eval_service.py # eval harness and regression gates
  services/judge_service.py # factuality/grounding rubric
  services/usage_service.py # usage/cost persistence
  services/publication_service.py # outbox attempts, retries, token refresh
  services/publishing_content.py # CDN/signed asset URLs for publishing
  domain/publishing.py # content versions, idempotency, retry backoff
  domain/publishing_renderers.py # per-platform payload renderers
  services/moderation_service.py # moderation/PII/originality gate helpers
  observability/
    logging context and JSON/redaction in services/logging_service.py
    tracing.py   # OTLP exporter, instrumentation, queue propagation
    sentry.py    # optional error reporting and PII scrubbing
    metrics.py   # Prometheus counters/histograms/gauges
    router.py    # /metrics
    jobs.py      # worker trace/log/metrics wrapper
  adapters/url_checker.py # HTTP liveness checker
  adapters/openai_moderation.py # provider moderation adapter
  evals/ # golden set, offline fakes, baseline, CLI
  api/             # FastAPI assembly and HTTP adapters
    app.py         # create_app, middleware, lifespan
    routes/        # jobs, blogs, assets
    dto.py         # HTTP request/response models
  routers/         # feature routers: auth, payment, admin, support
    publishing/    # one module per external platform + status/retry
  container.py     # composition root
```

The `app/api.py` module became an `app/api/` package with a lifespan-managed
application. The reducer became a package of single-responsibility nodes. The
publishing router became one module per platform. The old public import paths
in tests are preserved through thin compatibility shims where useful.

### Graph reliability

- `app/graph/checkpoint.py` selects `AsyncPostgresSaver` for Postgres and
  `InMemorySaver` for SQLite/tests, and exposes `thread_config(job_id)`.
- `run_workflow(..., resume=True)` resumes from the latest checkpoint;
  `approval=...` resumes an `interrupt()` with `Command(resume=...)`.
- `RetryPolicy` and per-node timeouts are attached in `create_workflow`.
- `FallbackLLM` tries the secondary model for plain and structured calls.
- `app/domain/budgets.py` enforces per-node and per-job token/cost limits.
- `app/prompts/registry.py` loads versioned prompt files; prompt/schema drift
  is covered by tests.
- `docs/graph.md` is generated from the compiled graph.

### Content quality

- `app/nodes/writer.py` writes sections in order so each writer sees the
  previous ending and next goal.
- `app/nodes/editor.py` repairs failing sections, enforces ±15% word budgets,
  appends missing bullets, removes duplicate sentences, checks intro/conclusion
  structure, and audits citations.
- `app/services/quality_service.py` contains deterministic checks; the editor
  uses the LLM only for section repairs and claim mapping.
- `app/services/citation_service.py` builds stable URL-derived evidence IDs.
  `app/adapters/url_checker.py` checks cited URLs with HEAD/GET and a short
  timeout; the container injects it into the editor.
- `app/services/quality_service.py` also builds JSON-LD `Article` markup.
- `Blog.slug`, `Blog.seo_json`, and `Blog.quality_json` persist the result.
- `PublishPost` applies the citation, originality, moderation, and PII gates.
- `usage_events` records provider/model/operation/plan/tokens/images/cost/variant.
- `eval_runs` stores golden-set metrics and judge scores.
- `evals/run_eval.py --fake --check` is the CI regression gate.

### Publishing

- `app/ports/publishers.py` defines `publish`, `validate`, and `refresh`.
- `app/adapters/publishers.py` contains one adapter per platform.
- `publications` stores one durable intent per `(job, platform, content
  version)` with a unique idempotency key.
- `PublicationService` owns attempt/retry/dead-letter transitions and token
  refresh.
- `workers/publishing_worker.py` processes queued, scheduled, and due retry
  rows; a cron refreshes expiring LinkedIn tokens.
- Claims are atomic. A `publishing` row whose lock is older than 15 minutes is
  treated as a crashed attempt and re-enqueued.
- `prepare_content` prefers CDN URLs and marks published assets public; without
  a CDN it uses 7-day signed URLs.
- `GET /publish/status/{job_id}` and
  `POST /publish/publications/{id}/retry` expose status and recovery.

### Observability

- `app/services/logging_service.py` owns contextvars, the JSON formatter, and
  the shared redactor.
- `app/observability/tracing.py` configures OTLP/HTTP when
  `OTEL_EXPORTER_OTLP_ENDPOINT` is set and propagates W3C context through Arq
  job arguments.
- `app/observability/metrics.py` defines the Prometheus series; `/metrics`
  serves them and can require `METRICS_TOKEN`.
- `/readyz` checks Postgres, Alembic revision, Redis/Arq, and storage.
- `docs/slo.md`, `infra/prometheus/alerts.yml`, and
  `infra/grafana/dashboards/authograph-overview.json` define and visualize the
  SLOs.
- Terraform in `infra/terraform/` provisions RDS PITR, versioned S3, ECS
  circuit-breaker rollback, and CloudWatch alarms.

## Request flow (current)

```text
Browser → POST /api/v1/generate
  → auth + credits check
  → insert Blog row (queued), debit credit
  → asyncio.create_task
  → LangGraph: router → research? → plan → workers → merge → images → SEO
  → persist thoughts/draft/final
  → SSE queue → browser
```

## Request flow (target)

```text
Browser → POST /api/v1/jobs (Idempotency-Key)
  → insert Job (queued) + credit hold
  → enqueue in Redis
  → 202 + job_id

Worker → dequeue → LangGraph with Postgres checkpointer
  → append job_events
  → write assets to S3/R2
  → capture credit on success

Browser → GET /api/v1/jobs/{id}/events?after=<seq>
  → SSE gateway reads the shared event log
```

## Data stores

| Store | Owns |
|---|---|
| Postgres | users, sessions, jobs, job_events, blog content metadata, credit ledger, publications, payment events, audits |
| Redis | queue, rate limits, short-lived locks, event fan-out |
| S3/R2 | Markdown, images, public/private assets (versioned) |
| CDN | public assets and the frontend |
| Prometheus/Grafana | metrics, SLO dashboards, alerts |
| OTLP/Jaeger/Sentry | traces and exceptions |

## Related documents

- [`Review.md`](../Review.md) — full architecture and security review.
- [`refactor.md`](../refactor.md) — week-by-week implementation plan.
- [`docs/adr/`](adr/) — architecture decisions.
- [`docs/runbooks/`](runbooks/) — operational procedures.
- [`docs/security-findings.md`](security-findings.md) — finding tracker.
