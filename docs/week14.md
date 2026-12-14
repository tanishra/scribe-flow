# Week 14 — Evals, cost accounting, and moderation

## Decision

Measure quality and cost instead of guessing:

- A versioned golden set of 30 topics.
- An eval harness that runs the real graph with deterministic or live adapters.
- `eval_runs` persistence and a CI regression gate.
- `usage_events` for per-call cost accounting.
- Model routing, budgets, moderation, PII, and originality gates.

## What changed

### Golden set and eval harness

- Added `evals/golden_set.json` with 30 cases across closed-book, hybrid, and
  open-book modes.
- Each case declares:
  - expected section types
  - expected source domains
  - minimum words and citation target
  - forbidden terms
- Added `app/schemas/evals.py`:
  - `GoldenCase`
  - `JudgeScore`
  - `EvalMetrics`
  - `EvalCaseResult`
  - `EvalSummary`
- Added `EvalHarness`:
  - runs a case through a runner
  - computes citation coverage, source liveness, source match, structure,
    word budgets, duplication, readability, originality, safety, judge score,
    latency, and cost
  - persists one `eval_runs` row per case
- Added `JudgeService` with a factuality/grounding/structure/clarity/safety
  rubric.
- Added deterministic offline adapters in `evals/fakes.py` and the real graph
  runner in `evals/fake_pipeline.py`.
- Added `evals/run_eval.py`:
  - `--fake` (default) for CI
  - `--live` for paid provider evaluation
  - `--limit`
  - `--check` against `evals/baseline.json`
- Added `.github/workflows/evals.yml` on prompt/graph/quality changes.
- Added `make evals` and `make review-sample`.

### Usage and cost

- Added `usage_events` with:
  - job, user, provider, model, operation, plan
  - input/output tokens, image count
  - estimated cost
  - A/B variant
- Added usage context in `app/domain/usage.py`.
- `OpenAILLM` records plain and structured calls with token usage and cost.
- Image generation records one image event with the configured image cost.
- `UsageRepository` aggregates by job, user, and plan.
- Added admin endpoints:
  - `GET /api/v1/admin/usage`
  - `GET /api/v1/admin/evals`
- Added `scripts/sample_reviews.py` for a weekly human-review sample.

### Model routing and A/B

- Roles are bound per node: router, planner, research, writer, editor, judge,
  SEO, teaser.
- `OpenAILLM` routes cheap roles to `OPENAI_CHEAP_MODEL` and strong roles to
  `OPENAI_MODEL`.
- `ENABLE_MODEL_AB` + `OPENAI_AB_MODEL` deterministically assigns a variant
  per job and uses the experiment model for writer/editor calls.
- Usage events carry the variant.

### Budgets

- Existing job/node token budgets remain.
- Added `JOB_IMAGE_BUDGET`; image planning is sliced to the cap.
- Image usage is recorded per generated image.
- Costs can be inspected per job, user, and plan.

### Moderation, PII, and originality

- Added a moderation port and OpenAI `omni-moderation-latest` adapter.
- Added local PII detection and redaction:
  - email, phone, SSN, card-like numbers
- User topics are PII-redacted before job creation.
- Editor records PII findings in the quality report.
- Publishing blocks:
  - provider-flagged content
  - PII
  - unsupported citations for open/hybrid articles
  - source overlap above `ORIGINALITY_THRESHOLD`
- Added deterministic originality overlap against the evidence registry.
- Publishing failures are safe application errors.

### Database

Migration `0013_usage_evals` adds:

- `usage_events`
- `eval_runs`

Indexes cover job, user, plan, variant, run, topic, and created time.

## Verification

- **240 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- `ruff` clean.
- `lint-imports`: 4 contracts kept.
- Targeted `mypy` check passes.
- Frontend build passes.
- Alembic upgrade/check passes on SQLite and Postgres, including `0013`.
- Docker image builds with the explicit OpenAI moderation dependency.
- Compose smoke test: `/healthz` and `/readyz` ready.
- Offline eval suite runs all 30 cases and passes `--check` gates.
- Tests cover:
  - golden-set shape and quality criteria
  - eval harness persistence and gate failure
  - usage recording, aggregation, and model routing
  - token/cost charging
  - image budget
  - PII redaction and detection
  - moderation/PII publishing gate
  - originality reporting
  - admin usage/evals endpoints

## Deployment notes

1. Back up the database, then run `alembic upgrade head` for `0013`.
2. Deploy API and worker from the same commit.
3. Set `OPENAI_CHEAP_MODEL`, optional `OPENAI_AB_MODEL`, and
   `ENABLE_MODEL_AB=false` until the experiment is approved.
4. Set `MODERATION_MODEL=omni-moderation-latest`; moderation uses the OpenAI
   key and fails open with a logged provider error. Treat repeated provider
   errors as an incident.
5. Keep `JOB_IMAGE_BUDGET=3`, `ORIGINALITY_THRESHOLD=0.5`, and
   `ENFORCE_CITATION_GATE=true` unless staging shows a deliberate exception.
6. Run `python evals/run_eval.py --fake --check` in CI and before prompt/model
   changes.
7. Run a small live eval with real keys before changing a production model.
8. Review `GET /api/v1/admin/usage` for cost per job/user/plan.
9. Run `python scripts/sample_reviews.py` weekly and review the sample.
10. Roll back by redeploying the previous image. Migration `0013` is additive;
    usage/eval rows can remain.

## Deferred

- Nightly full live eval with provider keys.
- A full admin quality/cost UI (API endpoints are present).
- Human review workflow assignment and sign-off.
- Separate judge model deployment and calibration.
- External plagiarism API; the deterministic overlap check is the first gate.
