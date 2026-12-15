# Runbooks

| Runbook | Primary alert |
|---|---|
| [Stuck jobs](stuck-jobs.md) | Queue age / stale worker |
| [Provider outage](provider-outage.md) | Provider error spike / 429 |
| [Payment mismatch](payment-mismatch.md) | `AuthoGraphPaymentMismatch` |
| [Storage full](storage-full.md) | `AuthoGraphStorageErrors` |
| [Database restore](database-restore.md) | DB readiness / corruption |
| [Queue backlog](queue-backlog.md) | `AuthoGraphQueueBacklog` |
| [Publishing failure](publishing-failure.md) | `AuthoGraphPublishFailureRate` |

Every runbook must include symptoms, checks, actions, rollback, and an owner.
Drill the database restore and the worker-kill scenario before launch. Record
the drill date and result in [`docs/verification.md`](../verification.md).
