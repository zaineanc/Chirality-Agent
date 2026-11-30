#!/bin/sh
# The weekly data update (menu 3) inside the running Atlas container: the same run lock as the app, so an update the
# app started is never doubled. Its log (the plan, each step's start and finish, the summary) goes to data/logs/.
# Schedule it with cron on the server, e.g. Sundays at 03:00:   0 3 * * 0  /srv/atlas/atlas-agent-v1/deploy/update.sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p data/logs
log="data/logs/update_$(date +%Y-%m-%d_%H%M).log"
docker compose exec -T atlas sh -c "printf '3\ny\n' | python main.py" > "$log" 2>&1
tail -n 3 "$log"
