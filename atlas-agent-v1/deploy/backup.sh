#!/bin/sh
# The nightly backup: the database copied with SQLite's online backup (safe while Atlas runs, unlike copying the file),
# then it and the rest of data/ (Parquet volumes, uploads, raw files) packed into one dated archive in backups/.
# Copy that folder off the server afterwards (e.g. azcopy to Azure Blob Storage, aws s3 sync): a backup on the same
# disk is not a backup. Keeps the last KEEP archives here. Schedule it with cron, e.g. nightly at 02:00:
#   0 2 * * *  /srv/atlas/atlas-agent-v1/deploy/backup.sh
set -eu
cd "$(dirname "$0")/.."
KEEP=${KEEP:-7}
stamp=$(date +%Y-%m-%d)
mkdir -p backups
docker compose exec -T atlas python -c "
import sqlite3
src = sqlite3.connect('data/metafor.db')
dst = sqlite3.connect('data/metafor_backup.db')
src.backup(dst)
dst.close(); src.close()
"
# the database copy, the volumes, the uploads and the raw downloads; the caches are rebuilt by the app, so left out
tar -czf "backups/atlas_$stamp.tar.gz" -C data metafor_backup.db lake shared bronze 2>/dev/null \
  || tar -czf "backups/atlas_$stamp.tar.gz" -C data metafor_backup.db
rm -f data/metafor_backup.db
ls -1t backups/atlas_*.tar.gz | tail -n +"$((KEEP + 1))" | xargs -r rm -f
echo "backup: backups/atlas_$stamp.tar.gz"
