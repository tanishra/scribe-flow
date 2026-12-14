# Architecture

This document describes the current system and the target shape we are moving toward. The detailed week-by-week plan is in [`refactor.md`](../refactor.md); the full review is in [`Review.md`](../Review.md).

## Current shape

- One FastAPI application (`app/api.py`) contains the public API, auth, payments, publishing, admin, and the LangGraph workflow.
- The React SPA (`frontend-react/`) calls the API through Vercel rewrites.
- Postgres stores users, sessions, jobs, job events, credits, assets, publications, payments, audits, OTPs, and feedback.
- Generated Markdown and images are written through a storage port. Local disk is the development adapter; S3/R2 is the production adapter.
- Durable jobs run in an Arq worker; the legacy in-process path remains behind `USE_DURABLE_JOBS=false`.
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

### Week 10 enforcement

The rule is executable, not just documentation:

- `lint-imports` runs in CI and locally through `make architecture`.
- `app.domain` may not import FastAPI, SQLAlchemy, SQLModel, LangChain, OpenAI, Google, Razorpay, boto3, HTTPX, or infrastructure modules.
- `app.ports` may not import adapters, services, repositories, routers, the database, or the container.
- `app.repositories` may not import routers, services, adapters, or the container.

Repository and unit-of-work conventions:

- One repository module per aggregate under `app/repositories/`.
- `UnitOfWork` owns a session, exposes repositories, and provides `commit`/`rollback`.
- Routers no longer compose SQL; they call repositories or application services.
- Transactional services keep commit/rollback orchestration while delegating reads and writes to repositories.

### Module map after Week 10

```text
app/
  domain/          # Job, CreditLedger, Publication, value objects, credit policy
  ports/           # LLM, Search, ImageGenerator, Storage, Queue, EventBus,
                   # PaymentGateway, Publisher, CredentialStore, Clock, IdGenerator
  adapters/        # OpenAI, Tavily, Gemini, S3/local, Redis, Postgres events,
                   # Razorpay, publishers, KMS store
  repositories/    # users, blogs, jobs, credits, assets, publications,
                   # payments, sessions, credentials, audit, OTP, UnitOfWork
  services/        # application services and transaction orchestration
  nodes/           # thin graph nodes with injected ports
  graph/           # LangGraph wiring
  routers/         # thin FastAPI HTTP adapters
  container.py     # composition root
```

Week 11 continues the split by moving workflow orchestration into explicit use
cases and shrinking the remaining god modules. The current module names stay
stable until then so behavior does not change in the same step as a move.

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
| S3/R2 | Markdown, images, public/private assets |
| CDN | public assets and the frontend |

## Related documents

- [`Review.md`](../Review.md) — full architecture and security review.
- [`refactor.md`](../refactor.md) — week-by-week implementation plan.
- [`docs/adr/`](adr/) — architecture decisions.
- [`docs/runbooks/`](runbooks/) — operational procedures.
- [`docs/security-findings.md`](security-findings.md) — finding tracker.
