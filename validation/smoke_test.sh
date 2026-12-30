#!/usr/bin/env bash
# Checks that the running pipeline publishes ergo_data, rula_score and ergo_alert
# within 60 s. Exit 0 if all three arrive, 1 otherwise. In another terminal, first:
#   ./start.sh --test
#   validation/smoke_test.sh [body_id]     # default: the fake body, "default"
# ergo_alert is published only when the level changes: the fake body does it every cycle.
set -uo pipefail
body=${1:-default}

check() {
  if docker exec ${ROS_DOMAIN_ID:+-e ROS_DOMAIN_ID="$ROS_DOMAIN_ID"} arise_ergo_v2 bash -c '
      source /opt/vulcanexus/jazzy/setup.bash && source $ROS_WS/install/setup.bash &&
      timeout 60 ros2 topic echo --once "$1" "$2" >/dev/null' _ \
      "/humans/bodies/$body/$1" "arise_ergo_msgs/msg/$2"; then
    echo "OK    $1"
  else
    echo "FAIL  $1: nothing in 60 s"; return 1
  fi
}

check ergo_data ErgoData & a=$!
check rula_score RULAScore & b=$!
check ergo_alert ErgoAlert & c=$!
failed=0
for pid in $a $b $c; do wait "$pid" || failed=1; done
exit $failed
