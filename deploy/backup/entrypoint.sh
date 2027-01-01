#!/bin/sh
# cron (default): run backup.sh on BACKUP_SCHEDULE (Europe/Paris). backup | restore <key>: run once.
set -eu
case "${1:-cron}" in
  cron)
    echo "$BACKUP_SCHEDULE /usr/local/bin/backup.sh" > /etc/crontabs/root
    echo "backup_cron_started schedule=\"$BACKUP_SCHEDULE\" tz=$TZ"
    exec crond -f -l 8
    ;;
  backup) shift; exec /usr/local/bin/backup.sh "$@" ;;
  restore) shift; exec /usr/local/bin/restore.sh "$@" ;;
  *) exec "$@" ;;
esac
