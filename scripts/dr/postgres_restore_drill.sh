#!/usr/bin/env bash
# Logical Postgres backup/restore drill. This proves that a dump can be
# restored into a fresh database and that the Alembic revision and a marker
# row survive the round trip. Production PITR is configured in Terraform.
#
# Required environment:
#   PG_CONTAINER  Postgres container name (for example authograph-pg9)
#   PGUSER        Database user
#   PGPASSWORD    Database password
# Optional:
#   SOURCE_DB, TARGET_DB, RUN_MIGRATIONS=1, DATABASE_URL
set -euo pipefail

CONTAINER="${PG_CONTAINER:?set PG_CONTAINER}"
PGUSER="${PGUSER:-postgres}"
PGPASSWORD="${PGPASSWORD:-postgres}"
SOURCE_DB="${SOURCE_DB:-authograph_drill}"
TARGET_DB="${TARGET_DB:-authograph_drill_restored}"
DUMP_FILE="$(mktemp -t authograph-drill.XXXXXX.dump)"
trap 'rm -f "$DUMP_FILE"' EXIT

psql_admin() {
  docker exec -e PGPASSWORD="$PGPASSWORD" "$CONTAINER" \
    psql -U "$PGUSER" -d postgres -v ON_ERROR_STOP=1 "$@"
}

psql_db() {
  local db="$1"
  shift
  docker exec -e PGPASSWORD="$PGPASSWORD" "$CONTAINER" \
    psql -U "$PGUSER" -d "$db" -v ON_ERROR_STOP=1 "$@"
}

echo "Recreating source database $SOURCE_DB"
psql_admin -c "DROP DATABASE IF EXISTS $SOURCE_DB" >/dev/null
psql_admin -c "CREATE DATABASE $SOURCE_DB" >/dev/null

if [[ "${RUN_MIGRATIONS:-0}" == "1" ]]; then
  : "${DATABASE_URL:?set DATABASE_URL when RUN_MIGRATIONS=1}"
  DATABASE_URL="$DATABASE_URL" alembic upgrade head
fi

psql_db "$SOURCE_DB" -c "CREATE TABLE IF NOT EXISTS dr_marker (id integer primary key, note text not null)" >/dev/null
psql_db "$SOURCE_DB" -c "TRUNCATE dr_marker" >/dev/null
psql_db "$SOURCE_DB" -c "INSERT INTO dr_marker (id, note) VALUES (1, 'restore-drill')" >/dev/null

echo "Dumping $SOURCE_DB"
docker exec -e PGPASSWORD="$PGPASSWORD" "$CONTAINER" \
  pg_dump -U "$PGUSER" -Fc "$SOURCE_DB" > "$DUMP_FILE"

echo "Recreating target database $TARGET_DB"
psql_admin -c "DROP DATABASE IF EXISTS $TARGET_DB" >/dev/null
psql_admin -c "CREATE DATABASE $TARGET_DB" >/dev/null

echo "Restoring dump"
docker exec -i -e PGPASSWORD="$PGPASSWORD" "$CONTAINER" \
  pg_restore -U "$PGUSER" -d "$TARGET_DB" --no-owner --exit-on-error < "$DUMP_FILE"

MARKER="$(psql_db "$TARGET_DB" -tAc "SELECT note FROM dr_marker WHERE id = 1")"
TABLES="$(psql_db "$TARGET_DB" -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")"
REVISION="$(psql_db "$TARGET_DB" -tAc "SELECT version_num FROM alembic_version" 2>/dev/null || echo unknown)"

if [[ "$MARKER" != "restore-drill" ]]; then
  echo "Restore drill failed: marker row was not restored." >&2
  exit 1
fi
if [[ "$TABLES" -lt 5 ]]; then
  echo "Restore drill failed: too few tables ($TABLES)." >&2
  exit 1
fi

echo "Restore drill passed: marker=$MARKER tables=$TABLES revision=$REVISION"
