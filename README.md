<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme-cover-dark.svg">
  <img alt="AuthoGraph — ideas, engineered into authority" src="docs/assets/readme-cover-light.svg">
</picture>

<div align="center">
  <p>
    <a href="#quick-start">Quick start</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="docs/verification.md">Verification</a> ·
    <a href="SECURITY.md">Security</a> ·
    <a href="#documentation">Documentation</a>
  </p>
  <p>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-2f2f2b?style=flat-square" alt="MIT license"></a>
    <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-2f2f2b?style=flat-square" alt="Python 3.11 or newer"></a>
    <a href="https://react.dev/"><img src="https://img.shields.io/badge/react-18-2f2f2b?style=flat-square" alt="React 18"></a>
    <a href="https://fastapi.tiangolo.com/"><img src="https://img.shields.io/badge/FastAPI-production-2f2f2b?style=flat-square" alt="FastAPI"></a>
    <a href="docs/verification.md"><img src="https://img.shields.io/badge/tests-308-2f2f2b?style=flat-square" alt="308 backend tests"></a>
    <a href="docs/verification.md"><img src="https://img.shields.io/badge/evals-30%2F30-2f2f2b?style=flat-square" alt="30 of 30 eval cases passing"></a>
  </p>
  <p>
    <a href="https://www.postgresql.org/"><img src="https://img.shields.io/badge/PostgreSQL-2f2f2b?style=flat-square" alt="PostgreSQL"></a>
    <a href="https://redis.io/"><img src="https://img.shields.io/badge/Redis-2f2f2b?style=flat-square" alt="Redis"></a>
    <a href="https://www.docker.com/"><img src="https://img.shields.io/badge/Docker-2f2f2b?style=flat-square" alt="Docker"></a>
    <a href="https://langchain-ai.github.io/langgraph/"><img src="https://img.shields.io/badge/LangGraph-2f2f2b?style=flat-square" alt="LangGraph"></a>
    <a href="https://www.typescriptlang.org/"><img src="https://img.shields.io/badge/TypeScript-2f2f2b?style=flat-square" alt="TypeScript"></a>
  </p>
</div>

# AuthoGraph

**One idea in. A researched, edited, measured, publishable article out.**

AuthoGraph is a self-hosted editorial pipeline for people who care what happens after the first draft. It plans the argument, checks the evidence, writes section by section, runs an editor pass, scores the result, generates visuals and SEO, and keeps every destination in a durable publishing outbox.

It is built like a product, not a prompt: database-backed jobs, resumable progress, an append-only credit ledger, encrypted integration credentials, explicit sharing, quality gates, and a studio where every layer stays attached to the article.

<p align="center"><em>The mark is an editorial A: a spine, a crossbar, and one idea at the apex.</em></p>

> **Project status:** this repository is a self-hosted source release. There is no hosted demo at the moment. The banner in the app reflects that until deployment is complete.

<p align="center">
  <img src="docs/assets/readme-studio.webp" alt="AuthoGraph studio overview with draft composer, credit ledger and publishing outbox" width="100%">
</p>
<p align="center"><em>The studio: one draft, a visible pipeline, and the state of every publishing destination.</em></p>

<p align="center">
  <img src="docs/assets/readme-workspace.webp" alt="AuthoGraph workspace showing an article preview alongside plan, evidence, images, SEO and publishing tabs" width="100%">
</p>
<p align="center"><em>Every issue keeps its plan, evidence, images, SEO, quality report and publishing state attached.</em></p>

## Start here

| I want to… | Start here |
|---|---|
| Run it locally | [Quick start](#quick-start) |
| Understand the pipeline | [Architecture](docs/architecture.md) |
| Verify the claims | [Verification report](docs/verification.md) |
| Review the security posture | [Security policy](SECURITY.md) · [Final security review](docs/final-security-review.md) |
| Record a product demo | [Demo script](docs/demo-script.md) |
| Self-host it | [Docker Compose](#docker-compose-recommended) · [Local development](#local-development) |

## What it does

AuthoGraph turns one topic into a researched, structured, publication-ready article:

- **Plans before it writes** — a router decides whether fresh research is needed, then a planner builds a section-by-section brief with word budgets and a clear argument.
- **Writes with continuity** — sequential writers receive the previous ending and the next goal, so sections build instead of repeating.
- **Edits in code and by model** — duplication, bullet coverage, word budgets, intro/conclusion structure and section repairs run before the draft is accepted.
- **Grounds the claims** — stable citation IDs connect statements to evidence; cited URLs are liveness-checked and open-book publishing is gated on coverage.
- **Makes the issue complete** — image strategy, slug, keywords, JSON-LD, meta description and a quality report are produced together.
- **Streams progress durably** — explicit domain events are written to the database and replayed over resumable SSE, so a refresh does not lose the run.
- **Shares safely** — every article is private by default; explicit share controls render sanitized Markdown with a strict CSP.
- **Publishes through an outbox** — Dev.to, Hashnode and LinkedIn direct publishing plus Medium's official import flow, with idempotency keys, retries and dead-letter state.
- **Keeps the economics honest** — server-authoritative Razorpay orders, replay-safe webhooks, per-job credit holds and an append-only ledger.
- **Measures quality** — a 30-case golden set, LLM-as-judge metrics, cost accounting, token/image budgets and moderation/PII/originality gates.

## Why AuthoGraph is different

Most AI demos stop at the first generated paragraph. AuthoGraph keeps going:

- **Durable by default** — jobs, events, credits, publishing and evals all have a database-backed source of truth.
- **Idempotency where it matters** — jobs, payment grants, credit holds and publish attempts cannot duplicate on retry.
- **Quality is a gate, not a vibe** — prompt/schema drift and regressions fail CI before they reach readers.
- **Real security boundaries** — cookie sessions, versioned credential encryption, ownership checks, upload validation, rate limits and sanitized rendering.
- **Observable end to end** — a request, its queued job, the worker graph and external calls share one trace.
- **Architecture that stays teachable** — a modular monolith with ports/adapters, thin routers, use cases, repositories and enforced import boundaries.

## Quick start

### Docker Compose (recommended)

You need Docker, Node.js 20+ and provider keys for the services you want to use. The compose stack runs Postgres, Redis, a one-shot migration, the API and the worker; the React studio runs separately.

```bash
git clone https://github.com/tanishra/scribe-flow.git
cd scribe-flow
cp .env.example .env
```

Open `.env` and set at least:

```bash
SECRET_KEY=...            # long random string
ENCRYPTION_KEY=...        # generated Fernet key; see .env.example
OPENAI_API_KEY=...
GOOGLE_API_KEY=...
TAVILY_API_KEY=...
PUBLIC_APP_URL=http://localhost:3000
PUBLIC_API_URL=http://localhost:8000
```

Then start the backend:

```bash
docker compose up --build
```

And the studio:

```bash
cd frontend-react
npm install
npm run dev
```

Open **http://localhost:3000**. The API lives on **http://localhost:8000**, with interactive docs at **http://localhost:8000/docs**.

```bash
curl http://localhost:8000/healthz
curl http://localhost:8000/readyz
curl http://localhost:8000/metrics | head
```

### Local development

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env
make migrate
make seed                          # optional demo account + articles
make run-api                       # terminal 1
make run-worker                    # terminal 2, requires REDIS_URL + USE_DURABLE_JOBS=true
```

```bash
cd frontend-react
npm install
npm run dev
```

<details>
<summary><strong>Useful commands</strong></summary>

```bash
make test                 # unit + integration + security + chaos + E2E
make lint                 # ruff
make typecheck            # mypy on the production foundation
make architecture         # import-linter boundaries
make evals                # offline 30-case quality gate
make sast                 # bandit
make secrets              # gitleaks
make audit                # pip-audit
make observability-up     # Prometheus + Grafana + Jaeger + OTel collector
```

</details>

<details>
<summary><strong>What you need before the first generation</strong></summary>

- An AI provider key (the default adapter targets OpenAI; image generation uses Gemini).
- A Tavily key if you want fresh web research.
- SMTP credentials for OTP email login, or a Google OAuth client ID for Google sign-in.
- Razorpay keys only if you want to exercise checkout.
- Dev.to, Hashnode and LinkedIn credentials only when you want to publish live.

Everything else — the studio, archive, plan, evidence, quality report, sharing, outbox state and admin surfaces — can be reviewed locally with seeded data.

</details>

## Architecture

```mermaid
flowchart LR
    UI[React studio] -->|REST + httpOnly cookies| API[FastAPI API]
    API --> PG[(PostgreSQL)]
    API --> RD[(Redis / Arq)]
    RD --> W[Worker + LangGraph]
    W --> PG
    API --> ST[(Storage: local or S3/R2)]
    W --> ST
    API --> OBS[Logs / Traces / Metrics / Sentry]
    W --> OBS
    W --> EXT[OpenAI · Gemini · Tavily · publishers · Razorpay]
```

- **API** — auth, jobs, SSE gateway, content/assets, payments, admin, publishing, health and metrics.
- **Worker** — LangGraph generation, publishing outbox, reaper, reconciliation and retention crons.
- **PostgreSQL** — jobs, events, credits, publications, sessions, vault, evals and usage.
- **Redis** — queue, rate limits and coordination.
- **Storage** — local disk in development; S3-compatible object storage with signed URLs/CDN in production shape.

The full module map, dependency rules, sequences and data model live in [`docs/architecture.md`](docs/architecture.md).

## Quality and verification

| Gate | Result |
|---|---|
| Backend tests (unit, integration, security, chaos, E2E) | **308 tests**, Python 3.11 and 3.13 |
| Offline evals | **30/30** golden-set cases + regression gates |
| Production dependency audit | **0 high / 0 critical**; low-severity KaTeX advisories remain |
| Secrets / SAST | Gitleaks 0 findings; Bandit 0 issues |
| Architecture | 4 import-linter contracts kept |
| Migrations | SQLite + PostgreSQL `alembic upgrade head` / `check` clean |
| Local DR | PostgreSQL logical restore + S3 version restore drills pass |
| CI | lint, typecheck, migrations, tests, evals, security scans, Docker smoke, Terraform validate, Prometheus alert tests |

Full command outputs and drill records: [`docs/verification.md`](docs/verification.md).

> **One dev-only advisory remains:** the Vite 5 development server has a high-severity advisory that is fixed only in Vite 8. It is not part of the production bundle, and the dev server binds to `127.0.0.1`; the major upgrade is tracked as a separate change.

<details>
<summary><strong>Tech stack</strong></summary>

- **Backend:** Python 3.11, FastAPI, Pydantic v2, SQLModel/SQLAlchemy, Alembic, Arq, Redis
- **AI:** LangGraph, LangChain, OpenAI, Gemini image generation, Tavily, LLM-as-a-judge evals
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Framer Motion, React Markdown, Three.js
- **Data:** PostgreSQL, SQLite for local tests, S3-compatible storage (S3/R2), Redis
- **Observability:** OpenTelemetry, Prometheus, Grafana, Jaeger, Sentry, structured JSON logs
- **Security/QA:** pytest, Ruff, mypy, import-linter, Bandit, Gitleaks, pip-audit, Locust, Terraform, GitHub Actions

</details>

## Deploy

There is no hosted demo yet. For a single host, run the Docker Compose stack and serve the built frontend. For a production shape, `infra/terraform` contains the AWS blueprint: RDS with point-in-time recovery, versioned S3, ECS circuit-breaker rollback, alarms and validated networking.

Before exposing the studio publicly:

- Set `SECRET_KEY`, `ENCRYPTION_KEY`, provider keys and `ALLOWED_ORIGINS` in the environment.
- Run migrations, then check `/healthz`, `/readyz` and `/metrics`.
- Remove the maintenance banner from `frontend-react/src/App.tsx` once the deployment is live.
- Keep `COOKIE_SECURE` on and serve the frontend over HTTPS.

## Documentation

- [Architecture](docs/architecture.md)
- [Verification report](docs/verification.md)
- [Final security review](docs/final-security-review.md)
- [Security policy](SECURITY.md)
- [SLOs](docs/slo.md)
- [Disaster recovery](docs/dr.md)
- [Demo script](docs/demo-script.md)
- [Runbooks](docs/runbooks/README.md)
- [Feature flags](docs/feature-flags.md)
- [Dependency audit](docs/dependency-audit.md)

## Contributing

Contributions are welcome. Open an issue with a reproduction, use case or proposal first, then fork the repository, create a feature branch, add tests and run the quality gates before opening a pull request.

The most useful contributions are small, verifiable and accompanied by a clear before/after story.

## License

MIT — see [LICENSE](LICENSE).

If AuthoGraph saves you a rewrite, star the repository or open an issue with the workflow you want next.

<p align="center"><em>Ideas, engineered into authority.</em></p>
