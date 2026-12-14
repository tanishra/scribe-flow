<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:0f172a,100:2563eb&height=190&section=header&text=AuthoGraph%20AI&fontSize=52&fontColor=ffffff&animation=fadeIn&fontAlignY=40" alt="AuthoGraph AI" />
  <p><strong>A production-grade, multi-agent content pipeline that researches, writes, edits, evaluates, and publishes technical articles.</strong></p>
  <p>Built on LangGraph, FastAPI, React, Postgres, Redis, and durable jobs — with the reliability, security, and observability spine a real AI product needs.</p>
  <p>
    <a href="https://fastapi.tiangolo.com/"><img src="https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" /></a>
    <a href="https://react.dev/"><img src="https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB" alt="React" /></a>
    <a href="https://www.typescriptlang.org/"><img src="https://img.shields.io/badge/TypeScript-007ACC?style=for-the-badge&logo=typescript&logoColor=white" alt="TypeScript" /></a>
    <a href="https://langchain-ai.github.io/langgraph/"><img src="https://img.shields.io/badge/LangGraph-000000?style=for-the-badge&logo=langchain&logoColor=white" alt="LangGraph" /></a>
    <a href="https://www.postgresql.org/"><img src="https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL" /></a>
    <a href="https://redis.io/"><img src="https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white" alt="Redis" /></a>
  </p>
  <p>
    <a href="https://opentelemetry.io/"><img src="https://img.shields.io/badge/OpenTelemetry-425CC7?style=for-the-badge&logo=opentelemetry&logoColor=white" alt="OpenTelemetry" /></a>
    <a href="https://prometheus.io/"><img src="https://img.shields.io/badge/Prometheus-E6522C?style=for-the-badge&logo=prometheus&logoColor=white" alt="Prometheus" /></a>
    <a href="https://grafana.com/"><img src="https://img.shields.io/badge/Grafana-F46800?style=for-the-badge&logo=grafana&logoColor=white" alt="Grafana" /></a>
    <a href="https://www.docker.com/"><img src="https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" /></a>
    <a href="https://github.com/features/actions"><img src="https://img.shields.io/badge/GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white" alt="GitHub Actions" /></a>
  </p>
</div>

---

## Start Here

| You want to… | Go to |
|---|---|
| See the app | [Demo video](brag-output/brag.mp4) · [Screenshots](#screenshots) |
| Run it locally | [Quick Start](#quick-start) |
| Understand the design | [Architecture](docs/architecture.md) |
| Verify the claims | [Verification report](docs/verification.md) |
| Review the security posture | [Final security review](docs/final-security-review.md) |
| Record a demo | [Demo script](docs/demo-script.md) |
| See the product scope | [Portfolio status](docs/portfolio-status.md) |

## What can AuthoGraph do?

AuthoGraph turns one topic into a researched, structured, publication-ready article:

- **Plan and research** — a LangGraph router decides whether fresh web research is needed, then a planner builds a section-by-section brief with word budgets.
- **Write and edit** — sequential writers receive previous-ending/next-goal context; an editor pass removes duplication, enforces bullets and budgets, and repairs failing sections.
- **Ground claims** — stable citation IDs connect claims to evidence; cited URLs are liveness-checked and open-book publishing is gated on citation coverage.
- **Generate visuals and SEO** — the image strategist reads the final article, generates image assets, and finalization produces slug, keywords, JSON-LD, and a quality report.
- **Stream progress durably** — explicit domain events are written to Postgres and replayed over resumable SSE; any API worker can serve the stream.
- **Share safely** — every blog is private by default; explicit share/unshare controls public HTML rendering with sanitized Markdown and strict CSP.
- **Publish everywhere** — durable outbox + idempotency keys + retries/dead-letter state for Dev.to, Hashnode, Medium, and LinkedIn, with OAuth token refresh.
- **Charge correctly** — server-authoritative Razorpay orders, replay-safe webhook/verify, an append-only credit ledger, per-job holds, and daily reconciliation.
- **Operate it** — JSON logs with redaction, OpenTelemetry traces, optional Sentry, Prometheus SLO metrics, Grafana dashboards, alert rules, readiness checks, and restore drills.
- **Measure quality** — a 30-case golden set, LLM-as-judge metrics, cost accounting, token/image budgets, moderation/PII/originality gates, and a CI eval gate.

## Why AuthoGraph is different

Most AI demos stop at the first generated paragraph. AuthoGraph keeps going:

- **Durable by default** — jobs, events, credits, publishing, and evals all have a database-backed source of truth.
- **Idempotency everywhere it matters** — jobs, payment grants, credit holds, and publish attempts cannot duplicate on retry.
- **Real security boundaries** — sessions/cookies, versioned credential encryption, ownership checks, upload validation, rate limits, sanitized rendering.
- **Evals as a gate** — prompt/schema drift and quality regressions fail CI before they reach users.
- **Observable end to end** — a request, its queued job, the worker graph, and external calls share one trace.
- **Architecture that stays teachable** — a modular monolith with ports/adapters, thin routers, use cases, repositories, and enforced import boundaries.

## Demo Video

<a href="brag-output/brag.mp4"><img src="brag-output/brag.jpg" alt="AuthoGraph AI demo video poster" /></a>

<sub>20-second product film rendered with HyperFrames from the real UI screenshots. <a href="brag-output/brag.mp4">Open the MP4</a>.</sub>

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/assets/screenshots/dashboard.jpeg" alt="AuthoGraph dashboard" /><br/><sub><b>Dashboard</b> — topic, tone, and generation entry point</sub></td>
    <td width="50%"><img src="docs/assets/screenshots/article.jpeg" alt="Generated article preview" /><br/><sub><b>Article</b> — preview, plan, evidence, images, SEO, and publishing tabs</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/screenshots/history.jpeg" alt="Generation history" /><br/><sub><b>History</b> — completed generations and resume/view results</sub></td>
    <td width="50%"><img src="docs/assets/screenshots/publishing.jpeg" alt="Publishing hub" /><br/><sub><b>Publishing Hub</b> — platform status and durable publish flow</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/screenshots/profile.jpeg" alt="Profile and sessions" /><br/><sub><b>Profile</b> — identity, integration vault, and session controls</sub></td>
    <td width="50%"><img src="docs/assets/screenshots/admin.jpeg" alt="Admin system control" /><br/><sub><b>Admin</b> — users, revenue, global feed, support, and growth</sub></td>
  </tr>
</table>

## Quick Start

### Docker Compose (recommended)

```bash
git clone https://github.com/tanishra/scribe-flow.git
cd scribe-flow
cp .env.example .env      # add provider keys you want to use
docker compose up --build
```

The compose stack runs Postgres, Redis, a one-shot migration, the API on
`http://localhost:8000`, and the worker.

```bash
curl http://localhost:8000/healthz
curl http://localhost:8000/readyz
curl http://localhost:8000/metrics | head
```

Then start the frontend:

```bash
cd frontend-react
npm install
npm run dev
```

Open `http://localhost:3000`.

### Local development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
make migrate
python scripts/seed_dev.py     # optional demo user + articles
make run-api                   # terminal 1
make run-worker                # terminal 2 (requires REDIS_URL + USE_DURABLE_JOBS=true)
cd frontend-react && npm install && npm run dev
```

### Useful commands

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

## Architecture

```mermaid
flowchart LR
    UI[React SPA] -->|REST + cookies| API[FastAPI API]
    API --> PG[(PostgreSQL)]
    API --> RD[(Redis / Arq)]
    RD --> W[Arq Worker + LangGraph]
    W --> PG
    API --> ST[(Storage port: local or S3/R2)]
    W --> ST
    API --> OBS[Logs / Traces / Metrics / Sentry]
    W --> OBS
    W --> EXT[OpenAI · Gemini · Tavily · publishers · Razorpay]
```

- **API**: auth, jobs, SSE gateway, content/assets, payments, admin, publishing, health/metrics.
- **Worker**: LangGraph generation, publishing outbox, reaper, reconciliation, retention crons.
- **Postgres**: jobs, events, credits, publications, sessions, vault, evals, usage.
- **Redis**: queue, rate limits, coordination.
- **Storage**: local disk in development; S3-compatible object storage with signed URLs/CDN in production shape.

Full module map, dependency rules, sequences, and data model: [`docs/architecture.md`](docs/architecture.md).

## Engineering Highlights

| Area | What is implemented |
|---|---|
| **Durable jobs** | `jobs` table, Arq worker, idempotency keys, heartbeat, timeout, exponential retries, reaper, graceful shutdown |
| **Resumable SSE** | append-only `job_events`, cursor/`Last-Event-ID` replay, cookie or signed stream token, cross-worker delivery |
| **Credits** | append-only ledger, per-job holds, capture/release/refund idempotency, daily reconciliation and audit alerts |
| **Payments** | server plan catalog, gateway verification, replay-safe webhook events, unique payment IDs |
| **Publishing** | durable outbox, atomic claims, retry/dead-letter, scheduled publishing, platform renderers, LinkedIn OAuth refresh |
| **Security** | OIDC checks, cookie sessions/revocation, encrypted vault, ownership checks, XSS sanitization, CSP, upload limits |
| **AI quality** | LangGraph checkpoints, prompt registry, editor/citations/budgets, moderation/PII/originality gates, golden-set evals |
| **Observability** | JSON logs with PII redaction, OTLP tracing across API→queue→worker, Sentry, Prometheus SLOs, Grafana dashboard, alerts |
| **Operations** | readiness checks, Alembic migration step, Docker healthchecks, restore drills, load profiles, CI/CD release workflow |
| **Infrastructure** | validated Terraform blueprint with RDS PITR, versioned S3, ECS circuit-breaker rollback, alarms |

## Quality & Verification

| Gate | Result |
|---|---|
| Backend tests (unit, integration, security, chaos, E2E) | **308 tests**, Python 3.11 & 3.13 |
| Offline evals | **30/30** golden-set cases + regression gates |
| Dependencies | `pip-audit` clean; frontend `npm audit` high-severity clean |
| Secrets / SAST | Gitleaks 0 findings; Bandit 0 issues |
| Architecture | 4 import-linter contracts kept |
| Migrations | SQLite + Postgres `alembic upgrade head` / `check` clean |
| Local DR | Postgres logical restore + S3 version restore drills pass |
| CI | lint, typecheck, migrations, tests, evals, security scans, Docker smoke, Terraform validate, Prometheus alert tests |

Full command outputs and drill records: [`docs/verification.md`](docs/verification.md).

## Tech Stack

- **Backend:** Python 3.11, FastAPI, Pydantic v2, SQLModel/SQLAlchemy, Alembic, Arq, Redis
- **AI:** LangGraph, LangChain, OpenAI, Gemini image generation, Tavily, LLM-as-a-judge evals
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Framer Motion, React Markdown
- **Data:** PostgreSQL, SQLite for local tests, S3-compatible storage (S3/R2), Redis
- **Observability:** OpenTelemetry, Prometheus, Grafana, Jaeger, Sentry, structured JSON logs
- **Security/QA:** pytest, Ruff, mypy, import-linter, Bandit, Gitleaks, pip-audit, Locust, Terraform, GitHub Actions

## Documentation

- [Architecture](docs/architecture.md)
- [Verification report](docs/verification.md)
- [Final security review (S1–S24)](docs/final-security-review.md)
- [SLOs](docs/slo.md)
- [Disaster recovery](docs/dr.md)
- [Demo script](docs/demo-script.md)
- [Portfolio status](docs/portfolio-status.md)
- [Runbooks](docs/runbooks/README.md)
- [Feature flags](docs/feature-flags.md)
- [Dependency audit](docs/dependency-audit.md)
- [Database restore](docs/dr.md#logical-postgres-drill)

## License

MIT — see [LICENSE](LICENSE).

## Contributing

Contributions are welcome: fork, create a feature branch, add tests, run the
quality gates, and open a pull request with a clear summary.
