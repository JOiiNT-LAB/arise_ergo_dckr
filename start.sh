#!/usr/bin/env bash
# Starts the shared FIWARE stack (if it is not running yet), registers this project's
# DDS topic, table, subscription and dashboard there, starts the ROS container and launches the
# ergonomics pipeline in the foreground. Ctrl+C stops the pipeline; the containers
# stay up (./stop.sh).
#
# --test (first argument) runs arise_ergo_test.launch.py instead: a synthetic body
# (fake_body_publisher) in place of the RealSense and hri_body_detect, so the whole
# chain runs on a PC with no camera.
#
# --webcam (first argument) runs the camera pipeline on a plain USB webcam (/dev/video0,
# webcam_device:=... for another) instead of the RealSense. No depth: trunk, neck and arms
# are not measured, so the numbers are only good for a demo.
#
# Extra arguments are passed to the launch file and override the defaults:
#   ./start.sh use_rviz:=false use_orion:=false body_min_age:=1.0 single_body:=false
#   ./start.sh --test "body_ids:=['a', 'b']"
#
# The image (arise_ergo_v2:jazzy) is built the first time, if it is not there yet.
#
# The FIWARE stack is the arise_fiware submodule (ARISE_FIWARE_DIR: another checkout). If
# Orion-LD already runs, e.g. started by ARISE v2, that stack is used. Set NO_BROWSER=1 not to open Grafana.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
FIWARE_DIR=${ARISE_FIWARE_DIR:-components/arise_fiware}

# Submodules not downloaded (cloned without --recurse-submodules): get them now.
if git submodule status 2>/dev/null | grep -q '^-'; then
  git submodule update --init
fi
if [ ! -f components/arise_ergo_core/README.md ]; then
  echo "components/ is empty: clone the repository with git (a ZIP has no submodules), see README.md." >&2
  exit 1
fi

launch=arise_ergo.launch.py
defaults=(body_min_age:=4.0)
if [ "${1:-}" = --test ]; then
  shift
  launch=arise_ergo_test.launch.py
  defaults=()
elif [ "${1:-}" = --webcam ]; then
  shift
  defaults+=(use_webcam:=true use_camera:=false use_depth:=false)
fi

# Let the container open RViz on this X session (harmless if there is no X11).
xhost +local:docker >/dev/null 2>&1 || true

if ! curl -sf http://localhost:1026/version >/dev/null; then
  if [ -f "$FIWARE_DIR/docker-compose.yml" ]; then
    docker compose -f "$FIWARE_DIR/docker-compose.yml" up -d
  else
    echo "Orion-LD is not running and there is no arise_fiware in $FIWARE_DIR (ARISE_FIWARE_DIR)." >&2
  fi
fi

if ! docker image inspect arise_ergo_v2:jazzy >/dev/null 2>&1; then
  echo "Image arise_ergo_v2:jazzy not found: building it (first time only, several minutes)."
  docker compose build arise_ergo
fi
docker compose up -d --no-build arise_ergo

# First start of a new container: build the workspace (the sources are bind-mounted, the
# build stays in the container).
docker exec arise_ergo_v2 bash -c '[ -f $ROS_WS/install/setup.bash ] || {
  source /opt/vulcanexus/jazzy/setup.bash && cd $ROS_WS && colcon build --symlink-install; }'

# DDS topic, table, subscription and dashboard (waits up to 60 s for Orion-LD and Grafana).
python3 fiware_ergo/register.py || echo "FIWARE registration failed: no history in Grafana" >&2

if [ -z "${NO_BROWSER:-}" ] && command -v xdg-open >/dev/null; then
  xdg-open "http://localhost:3000/d/edw7n9k3jc4cge2/arisedashboard?refresh=5s" >/dev/null 2>&1 || true
fi

exec docker exec -it arise_ergo_v2 bash -lc '
  source /opt/vulcanexus/jazzy/setup.bash
  source /home/ros_user/catkin_ws/install/setup.bash
  exec ros2 launch /home/ros_user/catkin_ws/launch/"$@"
' _ "$launch" ${defaults[@]+"${defaults[@]}"} "$@"
