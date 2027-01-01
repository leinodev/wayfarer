#!/usr/bin/env bash
# Proves a backup can be restored: seed -> backup.sh -> restore.sh -> identical row counts.
# Usage: deploy/backup/restore-check.sh   (or: make ci-restore)
set -euo pipefail
cd "$(dirname "$0")"

compose() { docker compose -f docker-compose.restore-check.yml "$@"; }
ok=0
cleanup() {
  [ "$ok" = 1 ] || compose logs --no-color --tail 30 >&2 || true
  compose --profile tools down -v --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT
fail() { echo "RESTORE CHECK FAIL: $*" >&2; exit 1; }

compose --profile tools build >/dev/null
compose up -d --wait source target storage >/dev/null 2>&1

compose run --rm -T app sh -c \
  'alembic upgrade head && python -m app.core.modules migrate && python -m scripts.seed_demo' >/dev/null
echo "seeded"

compose run --rm -T --entrypoint sh backup -c \
  'rm -f /keys/age.key && age-keygen -o /keys/age.key 2>/dev/null && aws s3 --endpoint-url "$BACKUP_S3_ENDPOINT" mb "s3://$BACKUP_BUCKET" >/dev/null'
recipient=$(compose run --rm -T --entrypoint sh backup -c 'age-keygen -y /keys/age.key')
compose run --rm -T -e BACKUP_AGE_RECIPIENT="$recipient" backup backup
compose run --rm -T restore restore latest

counts() { # "schema.table count" for every table the app uses, in one query
  compose exec -T "$1" psql -U wayfarer -d wayfarer -At -F ' ' -c "
    SELECT table_schema || '.' || table_name,
           (xpath('/row/c/text()', query_to_xml(
              format('SELECT count(*) AS c FROM %I.%I', table_schema, table_name), false, true, '')))[1]::text
    FROM information_schema.tables
    WHERE table_type = 'BASE TABLE' AND table_schema NOT IN ('pg_catalog', 'information_schema')
    ORDER BY 1" </dev/null
}
source_counts=$(counts source)
target_counts=$(counts target)
[ -n "$source_counts" ] || fail "no tables in the source"
rows=$(awk '{s += $2} END {print s}' <<<"$source_counts")
[ "$rows" -gt 0 ] || fail "the seed wrote no rows"
diff <(echo "$source_counts") <(echo "$target_counts") || fail "row counts differ"
echo "tables=$(wc -l <<<"$source_counts" | tr -d ' ') rows=$rows identical after restore"

ok=1
echo "RESTORE CHECK OK"
