# Runbook — Database restore

## Symptoms

- Data corruption, accidental deletion, or a failed migration.
- The application cannot connect to the database.
- A restore drill is scheduled.

## Checks

1. Confirm the latest backup or point-in-time recovery window.
2. Identify the target recovery time.
3. Check whether object storage also needs a restore.
4. Notify users if there will be downtime.

## Actions

1. Put the app in maintenance mode or stop workers.
2. Restore the database to a new instance first.
3. Run migrations to the expected version.
4. Verify row counts and a sample of jobs, users, and ledger entries.
5. Point the app at the restored database.
6. Re-enable traffic and workers.

## Rollback / notes

- Never restore over the only production copy without a snapshot.
- Record the restore time and data loss window.
- Test the restore quarterly; an untested backup is a hope.
