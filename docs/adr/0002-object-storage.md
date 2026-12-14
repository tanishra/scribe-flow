# ADR 0002 — Use S3-compatible object storage for generated content

- **Status:** Implemented (Week 9)
- **Date:** 2026-12-13
- **Week:** 0 (decision), Week 9 (implementation)

## Context

Markdown and images are written to the local disk under `outputs/`. A second instance cannot see them, a redeploy loses them, and the static mount exposes private drafts.

## Decision

Store generated Markdown and images in **S3-compatible object storage**. Use Cloudflare R2 for the first deployment, with AWS S3, Supabase Storage, and MinIO as alternatives. Keys are scoped by owner and job:

```text
blogs/{user_id}/{job_id}/blog.md
images/{user_id}/{job_id}/{image_id}.png
```

Private assets are served through short-lived signed URLs. Public assets are served through the CDN only after an explicit share. The local adapter remains the development default and uses the same keys.

## Consequences

- Positive: durable, shared across instances, CDN-friendly, private by default.
- Negative: one more external dependency and a migration for existing files.
- Follow-up: run the dry-run migration before enabling object storage, configure bucket CORS for the app origin, and set lifecycle rules for abandoned objects.
