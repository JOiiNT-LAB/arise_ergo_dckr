# ARISE Ergo v1 baseline

The runs recorded for it are no longer in the repository: `git checkout e55ac13 -- validation/v1-run1`.

Measured on 2026-12-19, before any v2 change, on `arise-v2` at tag `v1.0.0` (`ad779dc`), in a
second checkout (`~/Projects/arise_ergo_v2`) next to the working one. v2 is compared against these
numbers with the scripts in [`validation/`](../validation/).

| Submodule | Commit |
|---|---|
| ergo_pkg_py | `e213706` (`v1.0.0`) |
| hri_body_detect | `427df5d` (3.4.1) |
| hri_msgs | `6ff73d6` (2.3.2) |
| human_description | `bba1d59` |
| hri_face_detect | `959001a` |
| hri_rviz | `d023d3d` |

## Setup

- ROS container: the v1 image (built 2026-11-30, after the last change to `Dockerfile` and
  `build/quantumleap`), tagged `arise_ergo_v1b:v1.0.0`; quantumleap tagged
  `arise_ergo_v1b-quantumleap:v1.0.0`. Vulcanexus Humble; the RMW links `libfastrtps.so.2.6`
  (`ros-humble-fastrtps` 2.6.12; Vulcanexus also ships Fast DDS 2.14.7, not used by the RMW).
  Python 3.10, mediapipe 0.10.9, protobuf 3.19.4, numpy 1.23.5, ikpy 4.5.1, lap 0.5.14.
- FIWARE: orion-ld `1.13.0-PRE-1858`, mongo 4.4, crate 5.6.5, grafana `latest` (13.3.2 locally).
- [`validation/compose.v1-baseline.yml`](../validation/compose.v1-baseline.yml) renames every
  container (`v1b_*`) and the Mongo volume (project `arise_ergo_v1b`), so the working install is
  not touched. The ports are the v1 ones (host network): it runs only while the working stack is
  stopped.
- `ROS_DOMAIN_ID=77`. The image writes `export ROS_DOMAIN_ID=26` in `.bashrc`, so the scripts
  export 77 again after sourcing.
- No camera: `launch/arise_ergo_test.launch.py` with `launch/fake_body_publisher.py`.

```bash
# on a checkout of v1.0.0 (the compose file of later commits has no FIWARE stack)
ROS_DOMAIN_ID=77 docker compose -p arise_ergo_v1b -f docker-compose.yml \
  -f validation/compose.v1-baseline.yml up -d --no-build
docker exec v1b_arise_ergo bash -c 'source /opt/ros/humble/setup.bash && colcon build --symlink-install'
ROS_DOMAIN_ID=77 validation/record_run.sh v1b_arise_ergo humble \
  /home/ros_user/catkin_ws/launch/arise_ergo_test.launch.py validation/v1-run1 single_body:=true
```

## Results

### Unit tests

`colcon test --packages-select ergo_pkg_py`: **161 passed**, 0 failures, 0 skipped. The test ids
are in [`validation/v1-tests.txt`](../validation/v1-tests.txt).

### Pipeline on the fake body

Three 80 s runs (two posture cycles of 36 s plus start-up), bag of `/humans/bodies/.*`:

| Run | Launch arguments | ergo_data / rula / reba | Alerts |
|---|---|---|---|
| `v1-run1` | `single_body:=true` | 780 each (~9.8 Hz) | 4 |
| `v1-run2` | `single_body:=true` | 781 each | 4 |
| `v1-multi` | `body_ids:="['a','b']" single_body:=false` | ~785 per body | 5 (a), 4 (b) |

Each posture gives one angle tuple and one score, identical in every run and for every body:

| Posture | Left arm / elbow / trunk / twist (deg) | RULA | REBA |
|---|---|---|---|
| neutral standing | 180 / 5 / 0 / 0 | 2 | 1 |
| arms forward 60deg | 120 / 30 / 0 / 0 | 3 | 2 |
| arms overhead | 20 / 20 / 0 / 0 | 3 | 3 |
| bent 70deg reaching | 70 / 50 / 70 / 0 | 5 | 4 |
| trunk twisted | 130 / 45 / 25 / 30 | 4 | 4 |
| walking in place | 170 / 25 / 10 / 0 | 2 | 1 |

(The arm angle is measured from the trunk axis pointing up, so 180 is the arm hanging down.) The full
angle tuples (25 fields) and the full RULA (16 fields) and REBA (15 fields) tuples are in each
`summary.json`. `speed` goes from 0 to ~18.6 (walking in place).

Alerts per cycle: WARNING when "bent 70deg reaching" starts (RULA 5), OK when "trunk twisted"
starts (RULA 4). `ergo_alert` also publishes an OK as soon as a body appears; the bag catches it
only when `ros2 bag record` has already subscribed to the new topic (body `a` in `v1-multi`), so the
comparison ignores a leading OK.

`compare_summaries.py v1-run1 v1-run2`: **MATCH**. The comparison also reports a 0.5 deg change in
one angle and a one-point change in RULA on a doctored copy (checked). Body `a` of `v1-multi`
starts from the same posture as `default` and matches `v1-run1`; body `b` starts one posture later.
A v2 multi-body run is compared with `v1-multi`.

### FIWARE

After the runs (one stack, no restart between them):

- Orion: entities `urn:ngsi-ld:ErgoData:operator` (single body), `…:a`, `…:b` (multi body), in
  the **default tenant** (the subscription in `conf/quantumleap/subscriptions/ergodata.json` sets
  no `fiware-service`).
- Subscription `urn:ngsi-ld:Subscription:ErgoData` created by quantumleap's `inject.sh`, active,
  notifying `http://127.0.0.1:8668/v2/notify`.
- CrateDB `doc.etergodata`: 1564 rows for `operator` (two runs), 788 each for `a` and `b`.
- Grafana: dashboard `AriseDashboard` (`edw7n9k3jc4cge2`) provisioned with datasource `cratedb`.
  [`validation/check_grafana_panels.py`](../validation/check_grafana_panels.py) runs the query of
  each of the 19 panels with `$body = urn:ngsi-ld:ErgoData:operator`: all return rows.

## Not covered

- RealSense and `hri_body_detect`: no camera here. The mock replaces both.
- `ergo_advisor` (LLM): not started (`use_llm:=false`); its logic is covered by `test_advisor_lib.py`.
