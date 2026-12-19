#!/usr/bin/env bash
# Record one run of the test pipeline (fake body, no camera) and summarise it.
#
#   validation/record_run.sh <container> <distro> <launch_file> <out_dir> [launch args...]
#
# e.g. validation/record_run.sh v1b_arise_ergo humble \
#        /home/ros_user/catkin_ws/launch/arise_ergo_test.launch.py validation/v1-run1 single_body:=true
#
# Runs on ROS_DOMAIN_ID ${ROS_DOMAIN_ID:-77}, never the working domain 26. The bag
# starts before the launch, so the alert sequence starts from the first posture,
# and lasts ${DURATION:-80} s (two 36 s posture cycles plus start-up).
set -euo pipefail
container=$1 distro=$2 launch=$3 out=$4; shift 4
domain=${ROS_DOMAIN_ID:-77}
duration=${DURATION:-80}
[ "$domain" = 26 ] && { echo "refusing to run on domain 26"; exit 1; }
here=$(dirname "$(readlink -f "$0")")

docker cp "$here/summarize_bag.py" "$container:/tmp/summarize_bag.py"
docker exec "$container" rm -rf /tmp/run_bag
# Vulcanexus' overlay when the image has it (v2 Jazzy), else plain ROS (v1 Humble ran that way).
ros_setup="if [ -f /opt/vulcanexus/$distro/setup.bash ] && [ $distro = jazzy ]; then source /opt/vulcanexus/$distro/setup.bash; else source /opt/ros/$distro/setup.bash; fi"
env_setup="$ros_setup && source \$ROS_WS/install/setup.bash && export ROS_DOMAIN_ID=$domain"

docker exec -d "$container" bash -c "$env_setup && cd /tmp && \
  timeout -s INT $((duration + 2)) ros2 bag record -s sqlite3 -o /tmp/run_bag \
  -e '/humans/bodies/.*' > /tmp/run_record.log 2>&1"
sleep 2
docker exec -d "$container" bash -c "$env_setup && \
  timeout -s INT $duration ros2 launch $launch $* > /tmp/run_launch.log 2>&1"
sleep $((duration + 8))

mkdir -p "$out"
docker exec "$container" bash -c "$env_setup && python3 /tmp/summarize_bag.py /tmp/run_bag" > "$out/summary.json"
docker cp "$container:/tmp/run_bag" "$out/bag"
docker cp "$container:/tmp/run_launch.log" "$out/launch.log"
docker exec "$container" bash -c "$env_setup && ros2 bag info /tmp/run_bag" > "$out/bag_info.txt"
cat "$out/bag_info.txt"
