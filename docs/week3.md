# Week 3 — File isolation and content privacy

## What changed

- Blogs are stored at `outputs/blogs/{user_id}/{job_id}/blog.md`.
- Images are stored at `outputs/images/{user_id}/{job_id}/{server_generated_uuid}.png`.
- The model-provided image filename is ignored; a server UUID is always used.
- Every storage path is resolved and checked against its root; traversal and absolute paths are rejected.
- Added `blog.is_public` and `blog.shared_at`.
- Removed the broad `/static` mount of `outputs/`; only profile images are mounted publicly.
- Added:
  - `GET /api/v1/blogs/{job_id}/content` — owner/admin only.
  - `GET /api/v1/assets/{job_id}/{filename}` — owner/admin or explicitly shared.
  - `POST /api/v1/blogs/{job_id}/share` and `DELETE .../share`.
- `GET /api/v1/public/blogs/{job_id}` and `/public/render/{job_id}` now require `is_public`.
- `GET /api/v1/status/{job_id}` requires authentication and ownership.
- SSE uses a short-lived signed token because `EventSource` cannot send headers.
- Publish and teaser routes now enforce blog ownership.
- Public HTML rendering is sanitized with `nh3`; title and meta description are HTML-escaped.
- Added strict CSP on the public HTML render and security headers on the API and Vercel frontend.
- The frontend editor, preview, ZIP download, share button, and public viewer use the new endpoints.
- Private preview images are fetched with the authenticated session and shown as blob URLs.
- Added `scripts/migrate_assets.py` for legacy title-based files.

## Verification

- `pytest` — 70 passing tests on Python 3.11 and 3.13.
- `ruff` — clean.
- `npm run build` — clean.
- Alembic upgrade/check — clean on SQLite and Postgres.
- Tests cover title collisions, traversal rejection, owner/non-owner access, share/unshare, asset privacy, status ownership, stream-token ownership, and XSS sanitization.

## Deployment notes

Before deploying an existing database, run:

```bash
python scripts/migrate_assets.py           # inspect
python scripts/migrate_assets.py --apply   # copy + update rows
```

Old public share links will stop working until the owner shares the blog again.
Profile images remain at `/static/profiles/...`; blogs and generated images are never served from a static path.

## Next

Week 4: OTP hardening, rate limits, upload validation, and the Docker/dependency path.
