# Runbook — Stuck jobs

## Symptoms

- Jobs stay `queued` or `processing` longer than the timeout.
- Users report that a credit was taken but no article appears.
- Queue depth grows while workers are healthy.

## Checks

1. Query jobs stuck longer than the threshold:
   ```sql
   select job_id, status, attempts, heartbeat_at, created_at
   from jobs
   where status in ('queued', 'processing')
     and updated_at < now() - interval '10 minutes';
   ```
2. Check worker health and logs for the same `job_id`.
3. Check the queue depth and worker count.
4. Check provider status (OpenAI, Gemini, Tavily) for 429s or outages.

## Actions

- If the worker is dead, restart it and let the reaper requeue the job.
- If the job is retryable, reset it to `queued` with a new attempt.
- If it exceeded `max_attempts`, mark it `failed`, release the credit hold, and notify the user.
- If the queue is backed up, scale workers or reduce concurrency.

## Rollback / notes

- Never delete a job row; keep the audit trail.
- Refunds must go through the credit ledger, not a manual balance edit.
- Add the incident and root cause to the weekly review.
