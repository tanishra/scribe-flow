# Architecture

This document describes the current system and the target shape we are moving toward. The detailed week-by-week plan is in [`refactor.md`](../refactor.md); the full review is in [`Review.md`](../Review.md).

## Current shape

- One FastAPI application (`app/api.py`) contains the public API, auth, payments, publishing, admin, and the LangGraph workflow.
- The React SPA (`frontend-react/`) calls the API through Vercel rewrites.
- Postgres stores users, blogs, transactions, OTPs, and feedback.
- Generated Markdown and images live on the server's local disk (`outputs/`).
- Jobs run as `asyncio.create_task` inside the web process.
- Progress streams through an in-memory queue plus a database polling fallback.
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
- **API/workers** are thin entry points.
- `app/container.py` is the composition root.

### Planned module map

```text
app/
  domain/          # Job, CreditLedger, Publication, value objects
  application/     # GenerateBlog, CancelJob, PublishPost, ...
  ports/           # LLM, Search, ImageGenerator, Storage, Queue, ...
  adapters/        # OpenAI, Tavily, Gemini, S3, Razorpay, publishers
  api/             # FastAPI routers and request/response DTOs
  workers/         # queue consumers and reaper
  graph/           # LangGraph wiring and thin nodes
  infra/           # database, settings, logging
  container.py     # composition root
```

This move happens incrementally in Weeks 10–11. Until then, the current modules stay in place and are refactored behind tests.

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
