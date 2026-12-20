#!/usr/bin/env bash
# Webcam run with a real person (PIANO-v2, punto 3), DDS Enabler on, then checks that the
# chain reaches Orion-LD, CrateDB and Grafana.
#
#   validation/webcam_run.sh <out_dir> [launch args...]
#
# e.g. DURATION=120 validation/webcam_run.sh validation/v2e-webcam1
#
# v4l2_camera reads ${VIDEO_DEVICE:-/dev/video0} and publishes on the RealSense colour
# topics; the pipeline runs with use_camera:=false use_depth:=false (no depth: position
# from the face, angles may differ from the RealSense ones). Domain ${ROS_DOMAIN_ID:-77}
# for the pipeline; record_publisher publishes on the FIWARE domain 50 anyway.
set -euo pipefail
out=$1; shift
cd "$(dirname "$(readlink -f "$0")")/.."
export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-77}
duration=${DURATION:-120}
video=${VIDEO_DEVICE:-/dev/video0}
FIWARE_DIR=${ARISE_FIWARE_DIR:-../arise_fiware}

xhost +local:docker >/dev/null 2>&1 || true   # RViz, with use_rviz:=true
docker compose -f "$FIWARE_DIR/docker-compose.yml" up -d
docker compose up -d --no-build arise_ergo
docker exec arise_ergo_v2 bash -c '[ -f $ROS_WS/install/setup.bash ] || {
  source /opt/vulcanexus/jazzy/setup.bash && cd $ROS_WS && colcon build --symlink-install; }'
python3 fiware/register.py

# Camera: runs for the whole recording (record_run.sh waits 2 s, then launches for $duration).
docker exec -d arise_ergo_v2 bash -c "source /opt/vulcanexus/jazzy/setup.bash && \
  export ROS_DOMAIN_ID=$ROS_DOMAIN_ID && \
  timeout -s INT $((duration + 15)) ros2 run v4l2_camera v4l2_camera_node --ros-args \
  -p video_device:=$video \
  -r image_raw:=/camera/camera/color/image_raw \
  -r camera_info:=/camera/camera/color/camera_info > /tmp/run_camera.log 2>&1"
# v4l2_camera's frame is `camera`; body_selector and ergodata_calculator measure bodies in
# camera_link, which the RealSense driver publishes. Optical frame under camera_link, as there.
docker exec -d arise_ergo_v2 bash -c "source /opt/vulcanexus/jazzy/setup.bash && \
  export ROS_DOMAIN_ID=$ROS_DOMAIN_ID && \
  timeout -s INT $((duration + 15)) ros2 run tf2_ros static_transform_publisher \
  --frame-id camera_link --child-frame-id camera --roll -1.5708 --yaw -1.5708 \
  > /tmp/run_tf.log 2>&1"
sleep 3

echo ">>> Mettiti davanti alla webcam: registrazione di ${duration} s."
DURATION=$duration validation/record_run.sh arise_ergo_v2 jazzy \
  /home/ros_user/catkin_ws/launch/arise_ergo.launch.py "$out" \
  use_camera:=false use_depth:=false use_rviz:=false use_dds_enabler:=true single_body:=true \
  body_min_age:=4.0 "$@"
docker cp arise_ergo_v2:/tmp/run_camera.log "$out/camera.log"

echo; echo "=== Orion-LD: entità del DDS Enabler (tenant di default)"
curl -s localhost:1026/ngsi-ld/v1/entities/urn:ngsi-ld:ErgoRecord:arise_ergo_operator \
  | head -c 600; echo
echo; echo "=== CrateDB: righe per sorgente (tenant arise_ergo)"
for t in etergorecord etergodata; do
  curl -s localhost:4200/_sql -H 'Content-Type: application/json' -d \
    "{\"stmt\":\"select entity_id, count(*), max(time_index) from mtarise_ergo.$t group by entity_id\"}"
  echo
done
echo; echo "=== Grafana, sorgente DDS Enabler"
python3 validation/check_grafana_panels.py edw7n9k3jc4cge2 urn:ngsi-ld:ErgoRecord:arise_ergo_operator ergorecord_flat || true
echo; echo "=== Grafana, sorgente orion_bridge"
python3 validation/check_grafana_panels.py edw7n9k3jc4cge2 urn:ngsi-ld:ErgoData:operator || true
