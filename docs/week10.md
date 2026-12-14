# Week 10 — Ports, adapters, dependency injection, and repositories

## Decision

Adopt hexagonal boundaries inside the modular monolith:

```text
routers / workers → application services → domain
                          ↓
                        ports
                          ↑
                      adapters
```

`app/container.py` is the composition root. Concrete SDK clients are constructed
there and injected into graph nodes and services. Repositories own SQL, and a
unit of work owns the session boundary.

## What changed

### Ports

Added protocols under `app/ports/`:

- `LLM` with plain and structured-output calls
- `Search`
- `ImageGenerator`
- `Queue`
- `EventBus` (extends the existing `EventPublisher` with replay and pruning)
- `PaymentGateway`
- `Publisher`
- `SecretStore`
- `Clock`
- `IdGenerator`
- existing `StoragePort`

The domain and ports do not import FastAPI, SQLAlchemy, SQLModel, LangChain,
OpenAI, Google, Razorpay, boto3, HTTPX, repositories, services, routers, the
database, or the container.

### Adapters

Concrete implementations now live under `app/adapters/`:

- `OpenAILLM`, `TavilySearch`, `GeminiImageGenerator`
- `RedisQueue`
- `PostgresEventBus`
- existing local and S3-compatible storage adapters
- `RazorpayGateway`
- `DevToPublisher`, `HashnodePublisher`, `MediumPublisher`, `LinkedInPublisher`
- `LinkedInAPI`
- `KMSStore` (Fernet-backed, KMS-shaped interface)
- `SystemClock`, `UuidGenerator`

SDK imports are lazy, so the API and worker can start without every provider
key configured. Provider-specific HTTP payloads moved out of routers into
publisher adapters.

### Dependency injection

- Graph nodes receive `llm`, `search`, `image_generator`, and `ids` through
  their constructors.
- `create_workflow(container)` wires the graph.
- `run_workflow(..., container=...)` accepts an explicit container; the default
  resolves the process-wide singleton.
- `LinkedInService` receives the LLM and the LinkedIn HTTP adapter is injected
  into its publisher.
- Payment functions resolve the gateway wired by the container.
- The API, reaper, and worker use the container's queue and event bus instead
  of importing adapter singletons.
- Removed `app/services/llm_service.py`, `search_service.py`, and
  `image_service.py`; their SDK code now lives in adapters.

### Domain model

Added framework-free domain modules:

- `app/domain/values.py`: `UserId`, `JobId`, `Email`, `Money`,
  `CreditAmount`, `Slug`
- `app/domain/entities.py`: `Job`, `CreditLedger`, `Publication`,
  `UserIdentity`
- `app/domain/credits.py`: pure hold/capture/release policy
- `app/domain/payments.py`: provider-independent payment errors

Job state transitions remain enforced by `app/domain/jobs` and are used by the
`Job` entity and the job service.

### Repositories and unit of work

Added repositories under `app/repositories/`:

- `UserRepository`, `BlogRepository`, `JobRepository`
- `CreditRepository`, `AssetRepository`, `PublicationRepository`
- `PaymentRepository`, `SessionRepository`, `CredentialRepository`
- `AuditRepository`, `OtpRepository`, `FeedbackRepository`
- `UnitOfWork` binds a session to all repositories and owns commit/rollback

All SQL moved out of routers, services, dependencies, and workers. The only
remaining query code is inside repositories and the Postgres event adapter.

Routers now call repositories directly for reads or application services for
transactions. Share/unshare uses the unit of work to update the blog and asset
visibility in one transaction.

### Enforcement

`import-linter` is part of CI and `make architecture`:

1. Domain is framework-free.
2. Ports do not depend on infrastructure.
3. Repositories do not depend on HTTP, services, adapters, or the container.

## Verification

- **189 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- `ruff` clean.
- `lint-imports`: 3 contracts kept, 0 broken.
- Targeted `mypy` check passes.
- Frontend build passes.
- Alembic upgrade/check passes on SQLite and Postgres.
- Docker image builds.
- Compose smoke test: `/healthz` and `/readyz` return ready; API, worker,
  Postgres, and Redis start cleanly.
- The full graph runs with fake LLM/search/image/event adapters and writes a
  deterministic blog.
- Publisher contract tests cover Dev.to create/update, Hashnode GraphQL,
  Medium user lookup, and provider errors.
- Domain tests run without a database or network.

## Deployment notes

1. No database migration is required.
2. No new environment variables are required.
3. Deploy API and worker together; both construct the container at startup.
4. Confirm startup logs do not contain adapter or provider configuration
   errors. The container is lazy, so missing LLM/image keys should surface only
   when a generation is attempted.
5. Verify payment order creation in staging; the gateway is now wired through
   the composition root.
6. Verify one Dev.to/Hashnode/Medium/LinkedIn publish in staging; behavior and
   stored publication URLs are unchanged.
7. `lint-imports` must pass in CI before merging.
8. Roll back by redeploying the previous image. There is no schema or data
   migration to reverse.

## Deferred

- Week 11 moves workflow orchestration into explicit use cases and splits the
  remaining large modules.
- Week 15 owns the full publishing subsystem (outbox, retries, rehosting).
- `mypy` still checks only explicitly listed modules; broader adoption follows
  after third-party stub issues are isolated.
- The storage adapter factory keeps its Week 9 root/path compatibility; the
  container now selects the adapter.
