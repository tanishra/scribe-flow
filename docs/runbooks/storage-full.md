# Runbook — Storage full or object storage errors

## Symptoms

- File writes fail at the finalization step.
- Image generation succeeds but the asset is not stored.
- The API returns 5xx during download or publish.

## Checks

1. Check disk usage on the API/worker host (pre-migration) and object storage quota.
2. Check for orphaned assets and old drafts.
3. Check lifecycle rules and retention settings.
4. Check credentials and bucket permissions.

## Actions

- Free space by removing unreferenced temporary files.
- Move old assets to cheaper storage or delete them according to retention.
- If the bucket is full or misconfigured, restore the previous configuration.
- Retry failed jobs after storage is healthy.

## Rollback / notes

- Do not delete assets referenced by a completed blog.
- Keep object storage versioning enabled until the migration is verified.
- Add an alert on storage usage and failed writes.
