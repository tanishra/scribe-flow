# Runbook — Queue backlog

## Symptoms

- Jobs wait a long time before starting.
- Queue depth grows faster than it drains.
- Users see `queued` for several minutes.

## Checks

1. Check queue depth, oldest job age, and worker count.
2. Check worker CPU/memory and provider rate limits.
3. Check for a poison job that keeps retrying.
4. Check whether a deploy reduced worker capacity.

## Actions

- Scale workers up to the configured maximum.
- Temporarily reduce per-job concurrency if providers are rate-limiting.
- Move poison jobs to the dead-letter state for inspection.
- Communicate delay if the backlog is user-visible.

## Rollback / notes

- Do not drop jobs to reduce depth; they are paid work.
- Keep the global concurrency limit below provider limits.
- Add an alert when the oldest job is older than 10 minutes.
