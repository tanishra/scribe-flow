# Disaster recovery

## Targets

| Metric | Target | Mechanism |
|---|---|---|
| RPO | 15 minutes | RDS automated backups + point-in-time recovery |
| RTO | 4 hours | Restore to a new instance, run migrations, switch traffic |
| Object RPO | 0 for overwrites | S3 versioning and noncurrent-version retention |
| Drill frequency | Quarterly and before launch | Logical Postgres dump/restore + S3 version restore |

## Postgres PITR

Terraform configures RDS with:

- `backup_retention_period = 7`
- `copy_tags_to_snapshot = true`
- `deletion_protection = true` in production
- performance insights and Postgres logs exported to CloudWatch

Restore to a new instance (never overwrite production):

```bash
aws rds restore-db-instance-to-point-in-time \
  --source-db-instance-identifier authograph-production-db \
  --target-db-instance-identifier authograph-production-db-restore \
  --restore-time 2026-12-14T12:00:00Z \
  --db-instance-class db.r6g.large \
  --no-publicly-accessible
```

Then:

1. Confirm the restored instance is healthy.
2. Run `alembic upgrade head` against the restored instance.
3. Point a staging API/worker at it and run the smoke checks.
4. Switch production traffic only after validation.
5. Keep the old instance until the canary is stable.

## Object storage versioning

Terraform enables versioning, SSE, public-access blocking, and noncurrent-version
expiration (30 days). Restore a previous object with:

```bash
aws s3api list-object-versions --bucket "$BUCKET" --prefix "$KEY"
aws s3api copy-object \
  --bucket "$BUCKET" --key "$KEY" \
  --copy-source "$BUCKET/$KEY?versionId=$VERSION_ID"
```

Run the automated drill against staging:

```bash
python scripts/dr/object_storage_restore_drill.py \
  --bucket "$BUCKET" --key "dr/restore-drill.txt"
```

## Logical Postgres drill

CI and local environments use the logical drill:

```bash
PG_CONTAINER=authograph-pg9 \
PGUSER=postgres \
PGPASSWORD=postgres \
SOURCE_DB=authograph_drill \
TARGET_DB=authograph_drill_restored \
RUN_MIGRATIONS=1 \
DATABASE_URL=postgresql://postgres:postgres@localhost:55437/authograph_drill \
  scripts/dr/postgres_restore_drill.sh
```

The script recreates the source database, applies migrations, writes a marker,
dumps the database, restores it into a fresh database, and verifies the marker,
table count, and Alembic revision.

## Restore drill checklist

- [ ] Confirm the target restore time and notify support.
- [ ] Restore into a new database or instance.
- [ ] Verify the Alembic revision matches the release.
- [ ] Verify row counts for users, jobs, blogs, publications, and ledger rows.
- [ ] Verify one object download and one published image URL.
- [ ] Run the API/worker smoke checks against the restore.
- [ ] Record the actual RTO/RPO and any data loss in the incident log.
- [ ] Destroy the temporary restore after sign-off.
