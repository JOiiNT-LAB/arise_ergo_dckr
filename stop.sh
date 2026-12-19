#!/usr/bin/env bash
# Stops the pipeline (if running) and this project's containers. The shared FIWARE
# stack (arise_fiware) keeps running: stop it from its own repository if no other
# project needs it. Volumes are kept.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

docker exec arise_ergo_v2 bash -lc 'pkill -INT -f arise_ergo.launch.py' 2>/dev/null || true
sleep 5
docker compose --profile llm stop
