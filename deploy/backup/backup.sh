#!/bin/sh
# pg_dump (custom format) -> age (public key only) -> object storage, with retention:
# 7 daily, 4 weekly (Sundays), 6 monthly (1st). Pings BACKUP_HEARTBEAT_URL on success, so a
# missing ping raises an alert in GlitchTip. The private key is never on the server.
#
# Env: PGHOST PGUSER PGPASSWORD PGDATABASE, BACKUP_AGE_RECIPIENT, BACKUP_BUCKET,
#      BACKUP_S3_ENDPOINT, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_DEFAULT_REGION,
#      optional BACKUP_HEARTBEAT_URL, BACKUP_KEEP_DAILY/WEEKLY/MONTHLY.
set -eu
set -o pipefail

: "${BACKUP_AGE_RECIPIENT:?}" "${BACKUP_BUCKET:?}" "${BACKUP_S3_ENDPOINT:?}"
s3() { aws --endpoint-url "$BACKUP_S3_ENDPOINT" s3 "$@"; }
# `aws s3 ls` exits 1 for an empty prefix and 25x for real errors.
list() { rc=0; s3 ls "$1" || rc=$?; [ "$rc" -le 1 ] || { echo "backup_list_failed rc=$rc" >&2; exit 1; }; }

stamp=$(date -u +%Y-%m-%dT%H%M%SZ)
day=$(date -u +%Y-%m-%d)
name="wayfarer-$stamp.dump.age"
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT

pg_dump --format=custom --no-owner --no-privileges | age -r "$BACKUP_AGE_RECIPIENT" > "$tmp"
size=$(wc -c < "$tmp")
[ "$size" -gt 0 ] || { echo "backup_failed reason=empty" >&2; exit 1; }

s3 cp --only-show-errors "$tmp" "s3://$BACKUP_BUCKET/daily/$name"
[ "$(date -u +%u)" = 7 ] && s3 cp --only-show-errors "$tmp" "s3://$BACKUP_BUCKET/weekly/$name"
[ "$(date -u +%d)" = 01 ] && s3 cp --only-show-errors "$tmp" "s3://$BACKUP_BUCKET/monthly/$name"

prune() { # prune <prefix> <keep>: delete all but the newest <keep> objects (names sort by time)
  listing=$(list "s3://$BACKUP_BUCKET/$1/")
  keys=$(printf '%s\n' "$listing" | awk '{print $4}' | grep '\.dump\.age$' | sort || true)
  total=$(printf '%s\n' "$keys" | grep -c . || true)
  excess=$((total - $2))
  if [ "$excess" -gt 0 ]; then
    printf '%s\n' "$keys" | head -n "$excess" | while read -r key; do
      s3 rm --only-show-errors "s3://$BACKUP_BUCKET/$1/$key"
    done
  fi
}
prune daily "${BACKUP_KEEP_DAILY:-7}"
prune weekly "${BACKUP_KEEP_WEEKLY:-4}"
prune monthly "${BACKUP_KEEP_MONTHLY:-6}"

if [ -n "${BACKUP_HEARTBEAT_URL:-}" ]; then
  wget -q -O /dev/null "$BACKUP_HEARTBEAT_URL" || echo "backup_heartbeat_failed" >&2
fi
echo "backup_done key=daily/$name bytes=$size day=$day"
