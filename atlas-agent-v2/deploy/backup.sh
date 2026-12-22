#!/bin/sh
# The nightly backup: the database (pg_dump when the postgres service runs; otherwise SQLite's online backup, safe
# while Atlas runs, unlike copying the file), then it and the rest of data/ (Parquet volumes, uploads, raw files) packed
# into one dated archive in backups/. Copy that folder off the server afterwards (e.g. rsync to another machine or an
# external drive): a backup on the same disk is not a backup. Keeps the last KEEP archives here. Schedule it with cron,
# e.g. nightly at 02:00:
#   0 2 * * *  /srv/atlas/atlas-agent-v2/deploy/backup.sh
# Restore PostgreSQL: docker compose exec -T postgres pg_restore -U <user> -d <db> --clean < atlas_backup.dump
set -eu
cd "$(dirname "$0")/.."
KEEP=${KEEP:-7}
stamp=$(date +%Y-%m-%d)
mkdir -p backups
if [ -n "$(docker compose ps -q postgres 2>/dev/null)" ]; then
  # custom format: compressed, and pg_restore can bring back one table; the user and database are the container's own
  docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > data/atlas_backup.dump
  database=atlas_backup.dump
else
  docker compose exec -T atlas python -c "
import sqlite3
src = sqlite3.connect('data/atlas.db')
dst = sqlite3.connect('data/atlas_backup.db')
src.backup(dst)
dst.close(); src.close()
"
  database=atlas_backup.db
fi
# the database copy, the volumes, the uploads and the raw downloads; the caches are rebuilt by the app, so left out
tar -czf "backups/atlas_$stamp.tar.gz" -C data "$database" lake shared bronze 2>/dev/null \
  || tar -czf "backups/atlas_$stamp.tar.gz" -C data "$database"
rm -f "data/$database"
ls -1t backups/atlas_*.tar.gz | tail -n +"$((KEEP + 1))" | xargs -r rm -f
echo "backup: backups/atlas_$stamp.tar.gz"
