#!/usr/bin/env bash
# Stops the pipeline (if running) and this project's containers. The shared FIWARE
# stack (arise_fiware) keeps running; if no other project needs it:
#   docker compose -f components/arise_fiware/docker-compose.yml stop
# Volumes are kept.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

docker exec arise_ergo_v2 bash -lc 'pkill -INT -f "arise_ergo(_test)?\.launch\.py"' 2>/dev/null || true
sleep 5
docker compose stop
