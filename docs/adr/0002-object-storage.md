# ADR 0002 — Use S3-compatible object storage for generated content

- **Status:** Accepted
- **Date:** 2026-12-13
- **Week:** 0 (decision), Week 9 (implementation)

## Context

Markdown and images are written to the local disk under `outputs/`. A second instance cannot see them, a redeploy loses them, and the static mount exposes private drafts.

## Decision

Store generated Markdown and images in **S3-compatible object storage**. Use Cloudflare R2 for the first deployment, with AWS S3 as an alternative. Keys are scoped by owner and job:

```text
users/{user_id}/jobs/{job_id}/blog.md
users/{user_id}/jobs/{job_id}/images/{image_id}.png
```

Private assets are served through short-lived signed URLs. Public assets are served through the CDN only after an explicit share.

## Consequences

- Positive: durable, shared across instances, CDN-friendly, private by default.
- Negative: one more external dependency and a migration for existing files.
- Follow-up: keep a local adapter for development and a dry-run migration script in Week 9.
