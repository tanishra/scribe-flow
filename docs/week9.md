# Week 9 — Object storage, assets, signed URLs, and CDN delivery

## Decision

Use an **S3-compatible object storage backend**, with **Cloudflare R2** as the
first production target. AWS S3, Supabase Storage, and MinIO use the same
adapter. Local disk remains the development adapter.

## What changed

### Storage port and adapters

- Added `app/ports/storage.py` with `put`, `get`, `delete`, `exists`,
  `signed_url`, `public_url`, and `list_keys`.
- Added `LocalStorageAdapter`:
  - same owner/job key layout as before
  - root-escape and traversal validation
  - SHA-256 checksums
- Added `S3StorageAdapter`:
  - S3/R2/Supabase-compatible client
  - optional custom endpoint and path-style addressing
  - presigned GET URLs
  - CDN public URLs when `CDN_BASE_URL` is set
  - paginated key listing for migration/cleanup
- `USE_OBJECT_STORAGE` switches the facade; the local adapter stays the default.

### Object keys

```text
blogs/{user_id}/{job_id}/blog.md
images/{user_id}/{job_id}/{image_uuid}.png
```

The local adapter maps those keys to the existing `outputs/` paths, which keeps
development, tests, and the Week 3 migration script compatible.

### Assets table

- Added `assets`: user, job, kind, filename, object key, content type, size,
  SHA-256 checksum, visibility, timestamps.
- `object_key` is unique; `(job_id, kind)` and `(user_id, created_at)` are
  indexed.
- Markdown and image writes record/update asset metadata.
- Sharing a blog marks its assets `public`; unsharing marks them `private`.
- Asset records are reused when a shared blog is edited so its visibility does
  not silently regress.

### Private and public delivery

- Private assets return a short-lived signed URL:
  - S3/R2 presigned URL in production
  - HMAC-signed API URL with expiry for the local adapter
- Authenticated owners/admins can still read directly.
- Public shared assets redirect to the CDN when `CDN_BASE_URL` is configured.
- Without a CDN, public/private assets fall back to a presigned URL or a direct
  authenticated response.
- Content type and cache-control are set per asset.

### Publishing and frontend

- Publishing rewrites Markdown `/api/v1/assets/...` links into signed asset URLs
  with a 7-day expiry, so Dev.to/Hashnode/Medium can fetch images from storage.
- The frontend preview, protected image renderer, and ZIP download continue to
  use the asset endpoint. They follow signed redirects transparently.
- Public render still uses absolute API asset URLs; the asset route authorizes
  public shares and redirects to the CDN/signed object.

### Migration and lifecycle

- Added `scripts/migrate_storage.py`:
  - walks existing local blog/image files
  - dry-run by default
  - uploads to the configured backend and records `assets` with `--apply`
- Dual-read is enabled by default for one release:
  - if object storage misses, the local path is read
- Added `scripts/cleanup_assets.py`:
  - dry-run orphaned assets and assets for old failed/abandoned drafts
  - deletes storage objects and asset rows with `--apply`
- Added a weekly Arq audit cron that logs and writes an
  `assets.cleanup_candidates` audit row. It does not delete automatically.
- Added `ASSET_RETENTION_DAYS` and `MAX_ASSET_BYTES`.

## Verification

- **174 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- `ruff` clean.
- `npm run build` clean.
- Alembic upgrade/check clean on SQLite and Postgres.
- Docker image builds with the S3 client.
- Local asset routes verified for owner, signed, expired, and public access.
- Object-storage adapter verified with an in-memory S3 fake, including
  multi-instance reads, presigned URLs, CDN URLs, checksums, and traversal
  rejection.
- Migration script verified on a local outputs tree and database; assets were
  recorded with correct keys and sizes.
- Cleanup dry-run finds orphaned assets without deleting.
- Publish rewriting verified to produce signed local asset URLs.

## Deployment notes

1. Back up the database and run migration `0010_assets`.
2. Create a private bucket and an S3-compatible access key.
3. Set:
   - `USE_OBJECT_STORAGE=true`
   - `S3_BUCKET`
   - `S3_ENDPOINT_URL` for R2/Supabase/MinIO
   - `S3_REGION` (`auto` for R2)
   - `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` unless using an IAM role
   - `S3_FORCE_PATH_STYLE=true` only for providers that require it
4. Configure bucket CORS for the frontend origin, including GET/HEAD and the
   `Range` header. Browser previews and ZIP downloads follow signed redirects.
5. Set `CDN_BASE_URL` only after the CDN is configured. The bucket itself should
   remain private; do not make all objects public just to use a CDN.
6. Run `python scripts/migrate_storage.py` and review the output, then run
   `python scripts/migrate_storage.py --apply`.
7. Keep local `outputs/` files and `STORAGE_DUAL_READ=true` for at least one
   release. Verify content and images before deleting local copies.
8. Run `python scripts/cleanup_assets.py` in dry-run mode, review candidates, then
   use `--apply` if appropriate. The weekly audit cron only reports.
9. Add a bucket lifecycle rule for abandoned/temporary prefixes if the provider
   supports it; the database cleanup script remains the source of truth for
   referenced assets.
10. Profile images still use the public `/static/profiles` local mount. They are
    not part of generated content and can follow in a later profile-assets pass.
11. Roll back by setting `USE_OBJECT_STORAGE=false`; existing local files remain
    because dual-read did not delete them. Migration `0010` is additive.

## Deferred

- Rehosting images to the CDN as part of the publishing outbox (Week 15).
- Signed CDN cookies or tokenized CDN URLs.
- Profile-image object storage.
- Automatic asset deletion; cleanup remains a reviewed operation.
