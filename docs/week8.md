# Week 8 — Credit ledger and payment reconciliation

## What changed

### Immutable ledger

- Added `credit_ledger`: `id`, `user_id`, `delta`, `reason`, `ref_type`,
  `ref_id`, `idempotency_key`, `created_at`.
- `idempotency_key` is unique.
- Added `credit_holds`: `id`, `user_id`, `job_id`, `amount`, `status`,
  `created_at`, `updated_at`, `captured_at`, `released_at`.
- Holds are one per job (`job_id` unique) and move through `held`, `captured`,
  or `released`.
- `user.credits_left` is now a cached read model. Runtime code mutates it only
  through `CreditService`, in the same transaction as the ledger row.

### CreditService

- `ensure_account` creates an opening-balance entry for users without history.
- `balance` sums ledger deltas.
- `hold` debits one credit and creates a job hold.
- `capture` marks the hold consumed and writes a zero-delta audit entry.
- `release` restores the held credit exactly once.
- `grant` handles payment grants idempotently by ledger key.
- `refund` reverses a payment grant idempotently.
- `adjust` handles admin balance changes and writes a ledger delta.
- `expire` supports expiry debits for future use.
- User rows are locked with `SELECT ... FOR UPDATE` for balance changes.

### Jobs and payments

- Durable and in-process jobs hold one credit at acceptance.
- Successful jobs capture the hold.
- Failed, timed-out, and cancelled jobs release it.
- Retries keep the same hold rather than re-debiting.
- Payment grants write `payment:{payment_id}` ledger entries.
- Full `refund.processed` webhooks reverse the grant exactly once and mark the
  order `refunded`; partial/unknown refunds are recorded as ignored.
- Admin credit changes now use `CreditService.adjust` and remain audited.

### Opening balance and existing data

Migration `0009_credit_ledger`:

- creates the ledger and hold tables;
- writes one `opening_balance` ledger row per existing user from
  `credits_left`;
- backfills holds for existing jobs and blogs:
  - active → `held`
  - succeeded/completed → `captured`
  - failed/timed-out/cancelled/abandoned → `released`.

This preserves historical balances without inventing grants for old
transactions. Reconciliation skips transactions older than the opening entry.

### Reconciliation

- Added `reconcile_credits(session)` checking:
  - cached balance vs ledger sum;
  - transactions vs payment ledger grants;
  - job status vs hold status.
- Added `scripts/reconcile_credits.py` combining credit and payment checks.
- Added a daily Arq cron at 04:00 that logs a mismatch and writes an
  `audit_log` alert row.

## Verification

- **158 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- `ruff` clean.
- Alembic upgrade/check clean on SQLite and Postgres.
- Existing credit balance without history produces one opening ledger row.
- Existing active jobs get `held`; completed blogs get `captured`; terminal
  failed/cancelled rows get `released`.
- Tests cover:
  - opening balance idempotency
  - hold/capture/release transitions
  - double hold, double release, and insufficient credit
  - grant and adjustment idempotency
  - job success capture and failure release
  - double cancellation with one release
  - payment grant ledger and full refund reversal
  - reconciliation clean and mismatch cases
- Docker image and compose still build and start.

## Deployment notes

1. Back up the database, then run `alembic upgrade head` (migration `0009`).
2. Review the opening-balance totals before enabling traffic:
   `python scripts/reconcile_credits.py`.
3. `credits_left` remains a cache during this release. Do not remove it until
   the ledger has run in production for a week.
4. Keep the worker's daily `reconcile_credits_job` cron running. It logs and
   writes an audit row on mismatch; connect that log/audit to your alerting.
5. Full refunds reverse the granted credits. Partial refunds are ignored until
   a deliberate proportional policy exists.
6. Run reconciliation after any payment incident and before launch.
7. If rolling back the application image, the new tables are additive. Keep
   writing through the previous image only if it still updates `credits_left`;
   otherwise restore from backup before reverting.
8. The legacy `scripts/dedupe_users.py` predates the ledger and should only be
   run before the Week 1/9 schema sequence.

## Deferred

- Removing `credits_left` and switching all reads to ledger sums.
- Partial-refund and chargeback policy.
- Credit expiry jobs.
- Admin UI for the ledger and reconciliation details.
