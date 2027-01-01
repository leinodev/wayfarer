# Nightly encrypted Postgres backups to object storage in a second region.
# pg_dump must match the server's major version (16).
FROM postgres:16-alpine
RUN apk add --no-cache age aws-cli tzdata
COPY backup.sh restore.sh entrypoint.sh /usr/local/bin/
ENV TZ=Europe/Paris BACKUP_SCHEDULE="15 3 * * *"
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["cron"]
