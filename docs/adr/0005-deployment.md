# ADR 0005 — Deploy API and worker as containers

- **Status:** Accepted
- **Date:** 2026-12-13
- **Week:** 0 (decision), Week 16 (implementation)

## Context

The app runs on one EC2 machine behind Nginx, with four Gunicorn workers sharing one disk. Deploys kill in-flight jobs, there is no staging environment, and recovery is manual.

## Decision

Run the API and worker as **separate containers** from the same image:

- `api` — stateless HTTP, auth, payments, publishing, SSE gateway.
- `worker` — consumes jobs from Redis and runs LangGraph.

Use a managed container platform (Fly.io or Render for simplicity; AWS ECS Fargate if staying in AWS). Keep Postgres on Supabase/Neon, assets on R2/S3, and put a CDN in front. Use Terraform for infrastructure and GitHub Actions for CI/CD.

## Consequences

- Positive: independent scaling, rolling deploys, staging parity, no shared-disk assumptions.
- Negative: container and IaC work; a small amount of platform learning.
- Follow-up: add health checks, migrations as a release step, and a rollback plan before launch.
