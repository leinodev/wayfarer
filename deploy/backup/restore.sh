#!/bin/sh
# restore.sh <object key, e.g. daily/wayfarer-...dump.age | latest>
# Downloads, decrypts with the offline private key (AGE_KEY_FILE) and restores into the
# database named by the PG* variables (point them at a scratch database for drills).
set -eu
set -o pipefail

: "${AGE_KEY_FILE:?}" "${BACKUP_BUCKET:?}" "${BACKUP_S3_ENDPOINT:?}"
s3() { aws --endpoint-url "$BACKUP_S3_ENDPOINT" s3 "$@"; }

key=${1:?usage: restore.sh <object key | latest>}
if [ "$key" = latest ]; then
  listing=$(s3 ls "s3://$BACKUP_BUCKET/daily/" || true)
  newest=$(printf '%s\n' "$listing" | awk '{print $4}' | grep '\.dump\.age$' | sort | tail -n 1)
  [ -n "$newest" ] || { echo "restore_failed reason=no_backups" >&2; exit 1; }
  key="daily/$newest"
fi
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
s3 cp --only-show-errors "s3://$BACKUP_BUCKET/$key" - | age -d -i "$AGE_KEY_FILE" > "$tmp"
pg_restore --clean --if-exists --no-owner --no-privileges --exit-on-error -d "$PGDATABASE" "$tmp"
echo "restore_done key=$key"
