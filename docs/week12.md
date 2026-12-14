# Week 12 — LangGraph productionization

## Decision

Keep LangGraph and make the graph durable, resumable, bounded, and
schema-aligned. The graph is compiled with a checkpointer, and `job_id` is the
LangGraph thread ID. SQLite development/tests use an in-memory saver; Postgres
uses `AsyncPostgresSaver`.

## What changed

### Checkpointing and resume

- Added `app/graph/checkpoint.py`:
  - `AsyncPostgresSaver` for Postgres
  - `InMemorySaver` for SQLite/tests
  - process-wide async checkpointer with one-time `setup()`
  - `thread_config(job_id)` and close/reset hooks
- `run_workflow` accepts `resume` and `approval`:
  - `resume=True` continues from the latest checkpoint after a crash
  - `approval=...` resumes an `interrupt()` with `Command(resume=...)`
- The worker passes `resume=True` on attempts after the first.
- Added `scripts/setup_checkpoints.py` / `make checkpoints` so deploy can
  create checkpoint tables without running a job.

### Fault tolerance

- Every graph node has a LangGraph `RetryPolicy` with exponential backoff and a
  `TimeoutPolicy`-style per-attempt timeout.
- The retry predicate does not retry `BudgetExceeded`.
- `FallbackLLM` wraps the primary and fallback OpenAI models for plain and
  structured calls.
- Upgraded and pinned:
  - `langchain==1.6.0`
  - `langchain-core==1.9.4`
  - `langgraph==1.3.3`
  - `langgraph-checkpoint==4.3.2`
  - `langgraph-checkpoint-postgres==3.3.0`
  - `psycopg[binary,pool]==3.3.10`
  - `langsmith==0.16.12`

### Schemas and prompts

- Added explicit input/output models for every node in
  `app/schemas/node_io.py`.
- Prompts now live in `app/prompts/versions/v1/*.md`.
- `PromptRegistry` loads the configured `PROMPT_VERSION`; `templates.py` is a
  compatibility loader.
- Aligned prompt fields with Pydantic schemas:
  - `requires_citation` (singular)
  - `target_words` (120–450, enforced by the schema)
  - section types match `SectionType`
  - `section_type`, `psychological_hook`, and
    `storytelling_or_analogy_angle` are schema fields
- Added prompt/schema alignment tests.

### Human approval

- Added `OutlineApproval` with LangGraph `interrupt()`.
- `ENABLE_OUTLINE_APPROVAL` inserts the node between planning and fanout.
- Tests pause at the interrupt and resume with an approval payload.
- The flag is off by default. Keep it off in production until the approval API
  is added; the graph-level pause/resume path is implemented and tested.

### Budgets

- Added `app/domain/budgets.py`:
  - job token limit
  - job cost limit
  - per-node token limit
  - `BudgetExceeded`
- `run_workflow` binds a budget per invocation.
- `OpenAILLM` reads LangChain usage metadata and charges tokens/cost for plain
  and structured calls.
- New settings: `JOB_TOKEN_BUDGET`, `JOB_COST_BUDGET_USD`,
  `NODE_TOKEN_BUDGET`, and per-1k input/output pricing.

### Bounded ReAct research

- Added `app/nodes/react_research.py`.
- Enabled by `ENABLE_REACT_RESEARCH`.
- Search-only actions, default max 5 steps, wall-clock timeout, and the shared
  job budget cap.
- Researcher uses the loop instead of the parallel query fanout when enabled.

### Events and observability

- Domain events remain explicit; there is no `astream_events` coupling.
- Added an event-mapping test that runs the graph with an in-memory event bus.
- Generated `docs/graph.md` from the compiled graph.
- LangSmith trace links on job records are deferred to the observability week.

## Verification

- **208 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- `ruff` clean.
- `lint-imports`: 4 contracts kept.
- Targeted `mypy` check passes.
- Frontend build passes.
- Alembic upgrade/check passes on SQLite and Postgres.
- Docker image builds with the upgraded AI stack and psycopg.
- Compose smoke test: API and worker start; `/healthz` and `/readyz` are ready.
- Postgres `AsyncPostgresSaver` setup and checkpoint round-trip verified against
  a local Postgres 16 database.
- Tests cover:
  - retry then success
  - crash and resume without replaying completed nodes
  - node timeout
  - fallback model for plain and structured calls
  - prompt/schema alignment
  - outline interrupt and resume
  - ReAct step cap and timeout
  - token budget limits
  - explicit event mapping

## Deployment notes

1. Run `alembic upgrade head`; Week 12 adds no application schema migration.
2. Run `python scripts/setup_checkpoints.py` (or `make checkpoints`) once per
   database before enabling traffic. The database role needs `CREATE TABLE`.
3. Deploy API and worker from the same commit.
4. Set the new graph settings as needed:
   - `OPENAI_MODEL`, `OPENAI_FALLBACK_MODEL`
   - `PROMPT_VERSION=v1`
   - `GRAPH_NODE_RETRY_ATTEMPTS`, `GRAPH_NODE_TIMEOUT_SECONDS`
   - `JOB_TOKEN_BUDGET`, `JOB_COST_BUDGET_USD`, `NODE_TOKEN_BUDGET`
   - `ENABLE_OUTLINE_APPROVAL=false`
   - `ENABLE_REACT_RESEARCH=false` until cost review
5. Confirm checkpoint tables exist and a staging job resumes after killing the
   worker mid-run.
6. Confirm a transient provider error is retried and a permanent error fails
   cleanly.
7. Keep the prompt version pinned. New prompt text goes in a new version
   directory, not an edit to `v1`.
8. Roll back by redeploying the previous image. Checkpoint tables are additive
   and can remain; the old graph ignores them.
9. Keep `ENABLE_OUTLINE_APPROVAL=false` until the approval endpoint and
   `awaiting_approval` job state ship.

## Deferred

- Approval API and `awaiting_approval` job state.
- Persisting budget usage across resume attempts.
- Checkpoint retention/pruning cron.
- LangSmith trace links stored on job records.
