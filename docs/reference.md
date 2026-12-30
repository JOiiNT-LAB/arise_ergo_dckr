# ARISE Ergo: reference

Details behind the [README](../README.md). The nodes and all their parameters are in the
[`arise_ergo_core` README](https://github.com/JOiiNT-LAB/arise_ergo_core/blob/arise-v2/README.md).

- [Pipeline](#pipeline) · [Launch arguments](#launch-arguments) · [Topics](#topics)
- [Posture measurement](#posture-measurement) · [Reference posture](#reference-posture) · [Scores and alerts](#scores-and-alerts)
- [Following a person](#following-a-person) · [Robot reaction](#robot-reaction) · [LLM advisor](#llm-advisor)
- [FIWARE](#fiware) · [Dashboard](#dashboard) · [Session metrics](#session-metrics)
- [Synthetic person](#synthetic-person) · [Docker and workspace by hand](#docker-and-workspace-by-hand) · [Tests](#tests)

## Pipeline

`start.sh` runs [`launch/arise_ergo.launch.py`](../launch/arise_ergo.launch.py) in the container, which starts:

| Node | What it does |
|---|---|
| `realsense2_camera` | colour image, and depth aligned to it |
| `hri_body_detect` 3.4.1 | finds up to five people with MediaPipe; 2D skeleton and tf frames of each |
| `rviz2` | camera image, skeletons and frames ([`human_ros4hri.rviz`](../launch/human_ros4hri.rviz)) |
| `body_selector` | chooses the person to follow |
| `ergodata_calculator` | joint angles and speed, 10 Hz |
| `rula_calculator`, `reba_calculator` | the scores |
| `ergo_alert` | OK, WARNING or CRITICAL, when the level changes |
| `record_publisher` | one record per sample for FIWARE |
| `ergo_advisor`, `ergo_robot_reaction` | optional |

## Launch arguments

Besides those in the [README](../README.md#options):

| Argument | Default | Effect |
|---|---|---|
| `use_camera` | `true` | `false`: no RealSense driver; publish the images yourself (a rosbag, a video) on `/camera/camera/color/image_raw`, `/camera/camera/aligned_depth_to_color/image_raw` and their `camera_info` |
| `use_depth` | `true` | `false` for a camera without depth |
| `use_webcam`, `webcam_device` | `false`, `/dev/video0` | USB webcam, 640x480, approximate intrinsics ([`webcam_640x480.yaml`](../launch/webcam_640x480.yaml)). `./start.sh --webcam` sets it, with `use_camera:=false use_depth:=false` |
| `body_min_age` | `1.0` | seconds a person must be tracked before the nodes act. `start.sh` uses `4.0` with a camera |

`NO_BROWSER=1 ./start.sh` does not open Grafana. `ARISE_FIWARE_DIR` points to another checkout of the stack.
`ROS_DOMAIN_ID` (default 26) can be set in the environment or in `.env` (copy `.env.example`).

## Topics

ROS4HRI has no ergonomic messages, so they are defined in
[`arise_ergo_msgs`](https://github.com/JOiiNT-LAB/arise_ergo_core/tree/arise-v2/arise_ergo_msgs) and published next to the standard ones of each body:

| Topic | Type | Publisher |
|---|---|---|
| `/humans/bodies/<body_id>/ergo_data` | `arise_ergo_msgs/ErgoData` | `ergodata_calculator` (10 Hz) |
| `/humans/bodies/<body_id>/rula_score` | `arise_ergo_msgs/RULAScore` | `rula_calculator` |
| `/humans/bodies/<body_id>/reba_score` | `arise_ergo_msgs/RebaScore` | `reba_calculator` |
| `/humans/bodies/<body_id>/ergo_alert` | `arise_ergo_msgs/ErgoAlert` | `ergo_alert` (on level change) |
| `/humans/bodies/<body_id>/ergo_advice` | `arise_ergo_msgs/ErgoAdvice` | `ergo_advisor` (optional) |

In every message `frame_id` is `body_<body_id>` and `stamp` is the time of the skeleton it comes from, so a score can
be matched to its posture. `speed` is the horizontal movement of the body in `camera_link`, in mm per 0.1 s.

To look at the live data, inside the container:

```bash
ros2 topic echo /humans/bodies/tracked                # the ids
ros2 topic echo /humans/bodies/<id>/rula_score
```

## Posture measurement

The detector's body model is always upright in trunk and neck. `ergodata_calculator` therefore measures trunk, neck and
arms itself, from the 2D skeleton and the depth:

| Angles | Measured from |
|---|---|
| Trunk flexion and side bending | pelvis and sternum (midpoints of hips and shoulders), back-projected with the depth |
| Neck flexion and side bending, relative to the trunk | 2D face keypoints: nose below the line of the ears, slope of that line against the shoulders |
| Arms: elevation, abduction, elbow, outline, midline, relative to the trunk | shoulder, elbow and wrist with the depth, bounded by the arm lengths |

- **The person must face the camera**, roughly, with hips, shoulders and face in the image. Turned away, part of the
  flexion is read as side bending.
- Angles are smoothed and impossible values dropped. A value missing for less than 2 s keeps the last one. A
  depth image more than 0.2 s away from the skeleton is not used.
- **Without a measure** the value comes from the body model: trunk and neck upright, which would look like a good posture. The
  flags `trunk_valid`, `neck_valid`, `left_arm_valid` and `right_arm_valid` are then false, and metrics must leave the sample out.
- When the person is lost, a last record has `in_view` and every flag false.
- **Never measured**: trunk twist, raised shoulders, wrists, external load.

### Reference posture

Standing upright does not read 0°: the camera is tilted, the nose is in front of the ears. These offsets are measured once, on a person
standing still and upright for 2 s, and subtracted from every posture.

They are saved in `launch/posture_reference.json`, which is not in git. If the file is missing, the first person standing still
sets it; until then trunk and neck are not measured. **After moving the camera**, delete the file and restart, or run this in the
container and have someone stand upright:

```bash
ros2 service call /ergodata_calculator/recalibrate_posture std_srvs/srv/Trigger
```

### Scores and alerts

- WARNING is RULA 5, CRITICAL is RULA **6**. RULA asks for immediate change at 7, but without wrists, shoulders and load the
  score rarely gets there. The 6 is pending review by an ergonomist. Both are parameters of `ergo_alert`.
- RULA includes arm abduction and muscle use (+1 when the posture stays within 15° for more than a minute). Repeated
  actions, load, coupling and REBA activity stay neutral.
- A score with something not measured is a lower bound: it can raise the alert, never lower it. The first alert of a person
  waits for a measured sample or a WARNING, so a webcam never gives an OK.

## Following a person

The detector's ids are random and change when it loses someone. With `single_body:=true`, `body_selector` follows the person nearest
to the camera, keeps them while they are tracked, and chooses again 2 s after losing them. In FIWARE they are always the
same entity, whatever the id.

With `single_body:=false` every person gets their own topics, and nothing goes to FIWARE. A person is dropped after 2 s
of absence.

## Robot reaction

With `use_robot_reaction:=true`, on the worst alert among the people in view:

| Alert | Robot |
|---|---|
| OK | full speed |
| WARNING | `speed_scale` 0.5 on `/ik_trajectory_node`, from its next move |
| CRITICAL | the same, and `/stop_sequence` (`std_srvs/Trigger`) |

- If the person, or the camera, is lost while not OK, the robot stays slow until someone newly seen gets a level.
- Requests are repeated until the robot confirms. If it does not within 1 s, the operator is told.
- Every change is a text on `/operator_notice` (`std_msgs/String`), shown by ARISE's `arise_operator_web`.

The names are parameters. The robot must be on the same ROS domain (ARISE v2: `ROS_DOMAIN_ID=30`). Not tried yet on the real arm.

## LLM advisor

With `use_llm:=true`, `ergo_advisor` explains each WARNING and CRITICAL and suggests a correction, on `ergo_advice`. It uses
[Ollama](https://ollama.com/download) on the host, so nothing leaves the PC:

```bash
ollama pull gemma4:12b
./start.sh use_llm:=true
```

The LLM never changes the scores. If it does not answer, a template text is published instead (`generated_by_llm: false`). An answer takes
3–7 s. Parameters: `llm_url`, `model`, `timeout_s`, `language` (`en` or `it`).

## FIWARE

```
record_publisher ─DDS, domain 50─► Orion-LD ─subscription─► QuantumLeap ─► CrateDB ─► Grafana
```

| Step | Name |
|---|---|
| DDS topic | `/arise_ergo/operator/ergo_record` (`ErgoRecord`: angles, scores, alert) |
| Entity | `urn:ngsi-ld:ErgoRecord:arise_ergo_operator`, attribute `ergoRecord`, default tenant |
| Table | `mtarise_ergo.etergorecord` |
| View | `mtarise_ergo.ergorecord_flat`: one column per field (`trunk_angle`, `rula_full`, `reba_full`, `alert_level` 0/1/2, …) |

Only `record_publisher` uses domain 50; the other nodes stay on their own. [`fiware_ergo/register.py`](../fiware_ergo/register.py), run at every
start, registers topic, table, view, subscription and dashboard; it can be run again at any time.

- If the fields of `ErgoRecord` change, restart Orion-LD: it keeps the message types in memory.
- Do not put a DDS Router in between: Orion-LD would not get the message type.
- Orion-LD sends its last sample again at every start: the view leaves it out.

The last samples, without Grafana:

```bash
curl -s localhost:4200/_sql -H 'Content-Type: application/json' \
  -d '{"stmt": "SELECT * FROM mtarise_ergo.ergorecord_flat ORDER BY time_index DESC LIMIT 3"}' | python3 -m json.tool
```

## Dashboard

- *Time at RULA >= 5* is the share of the measured samples in the time range chosen.
- Not measured: *RULA / REBA score*, *Upper arms* and *Elbows* draw the estimate as a grey dashed line; the other lines have a gap.
- *Wrists*, *Shoulders* and *External load* are not results: they are never measured.
- **Save & test** on the CrateDB data source gives an error: CrateDB refuses Grafana's test query. The panels work.

Check every panel against the running stack:

```bash
python3 validation/check_grafana_panels.py edw7n9k3jc4cge2 urn:ngsi-ld:ErgoRecord:arise_ergo_operator
```

## Session metrics

Change session without restarting:

```bash
docker exec arise_ergo_v2 bash -lc 'source /opt/vulcanexus/jazzy/setup.bash && source $ROS_WS/install/setup.bash && \
  ros2 param set /ergodata_calculator session_id op1_task2'
```

`session_metrics.py` gives duration, time measured, not measured and out of view, time at RULA >= 5 (`--threshold`), time at each alert
level, mean and maximum RULA. Times are weighted by the time between samples.

## Synthetic person

[`arise_ergo_test.launch.py`](../launch/arise_ergo_test.launch.py) (`./start.sh --test`) replaces camera and detector with
[`fake_body_publisher.py`](../launch/fake_body_publisher.py): seven postures of 6 s, with exact angles. The scores are a regression check:

| Posture | `trunk_angle` | `left_arm_angle` | `left_elbow_angle` | `neck_angle` | `speed` | RULA | REBA |
|---|---|---|---|---|---|---|---|
| neutral standing | 0 | 180 | 5 | 5 | 0 | 2 | 1 |
| arms forward 60° | 0 | 120 | 30 | 5 | 0 | 3 | 2 |
| arms overhead | 0 | 20 | 20 | 5 | 0 | 3 | 3 |
| bent 70° reaching | 70 | 70 | 50 | 5 | 0 | **5** | 4 |
| bent 70° twisted reaching | 70 (twist 30) | 70 | 50 | 5 | 0 | **6** | 8 |
| trunk twisted | 25 | 130 | 45 | 5 | 0 | 4 | 5 |
| walking in place | 10 | 170 | 25 | 5 | up to ~19 | 2 | 1 |

`left_arm_angle` is the angle between upper arm and spine: 180° is an arm at rest, a small value an arm overhead.

| Argument | Effect |
|---|---|
| `out_of_view:=8.0` | the person leaves for 8 s after each cycle |
| `"body_ids:=['a', 'b', 'c']"` | three people; with `single_body:=false`, topics for each |

It publishes no depth, so the [posture measurement](#posture-measurement) itself is not tested.

## Docker and workspace by hand

`start.sh` does all this when needed.

```bash
git submodule update --init                # submodules
docker compose build                       # image arise_ergo_v2:jazzy, from Dockerfile.jazzy
xhost +local:docker                        # let RViz open on this screen
docker compose up -d arise_ergo            # container arise_ergo_v2
docker exec -it arise_ergo_v2 bash
```

Inside the container (the build stays there: a new container builds again):

```bash
cd $ROS_WS && colcon build --symlink-install && source install/setup.bash
ros2 launch /home/ros_user/catkin_ws/launch/arise_ergo.launch.py
```

## Tests

| What | Command |
|---|---|
| FIWARE side | `python3 -m unittest discover fiware_ergo` |
| Session metrics | `python3 -m unittest discover validation` |
| Nodes and scores, in the container | `cd $ROS_WS && colcon test --packages-select arise_ergo_core; colcon test-result --all` |
| Whole chain | `./start.sh --test`, then `validation/smoke_test.sh` |

GitHub runs the first two at every push, with a syntax check; `arise_ergo_core` has its own workflow. The image is not built there.
