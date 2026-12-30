#!/usr/bin/env bash
# Webcam run with a real person (PIANO-v2, punto 3), then checks that the
# chain reaches Orion-LD, CrateDB and Grafana.
#
#   validation/webcam_run.sh <out_dir> [launch args...]
#
# e.g. DURATION=120 validation/webcam_run.sh validation/v2e-webcam1
#
# The webcam is ${VIDEO_DEVICE:-/dev/video0}, started by the launch file (use_webcam:=true).
# No depth: position from the face, trunk, neck and arms not measured. Domain
# ${ROS_DOMAIN_ID:-77} for the pipeline; record_publisher publishes on the FIWARE domain 50.
set -euo pipefail
out=$1; shift
cd "$(dirname "$(readlink -f "$0")")/.."
export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-77}
duration=${DURATION:-120}
video=${VIDEO_DEVICE:-/dev/video0}
FIWARE_DIR=${ARISE_FIWARE_DIR:-components/arise_fiware}

xhost +local:docker >/dev/null 2>&1 || true   # RViz, with use_rviz:=true
docker compose -f "$FIWARE_DIR/docker-compose.yml" up -d
docker compose up -d --no-build arise_ergo
docker exec arise_ergo_v2 bash -c '[ -f $ROS_WS/install/setup.bash ] || {
  source /opt/vulcanexus/jazzy/setup.bash && cd $ROS_WS && colcon build --symlink-install; }'
python3 fiware_ergo/register.py

echo ">>> Mettiti davanti alla webcam: registrazione di ${duration} s."
DURATION=$duration validation/record_run.sh arise_ergo_v2 jazzy \
  /home/ros_user/catkin_ws/launch/arise_ergo.launch.py "$out" \
  use_webcam:=true webcam_device:="$video" use_camera:=false use_depth:=false use_rviz:=false \
  body_min_age:=4.0 "$@"

echo; echo "=== Orion-LD: entità del DDS Enabler (tenant di default)"
curl -s localhost:1026/ngsi-ld/v1/entities/urn:ngsi-ld:ErgoRecord:arise_ergo_operator \
  | head -c 600; echo
echo; echo "=== CrateDB: righe"
curl -s localhost:4200/_sql -H 'Content-Type: application/json' -d \
  '{"stmt":"select entity_id, count(*), max(time_index) from mtarise_ergo.etergorecord group by entity_id"}'
echo
echo; echo "=== Grafana"
python3 validation/check_grafana_panels.py edw7n9k3jc4cge2 urn:ngsi-ld:ErgoRecord:arise_ergo_operator || true
