<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/ARISE_logo-dark_mode.png">
    <source media="(prefers-color-scheme: light)" srcset="images/ARISE_logo-light_mode.png">
    <img alt="ARISE logo" src="images/ARISE_logo-light_mode.png" width="400">
  </picture>
</p>

<h1 align="center">ARISE Ergo — ROS2 Ergonomic Analysis Pipeline</h1>

A complete stack for real-time human ergonomic assessment using a RealSense camera, ROS2, FIWARE Orion-LD, CrateDB, and Grafana.

> **ARISE Ergo v2 (branch `arise-v2`).** This repository is now only the integrator: submodules,
> launch files, Docker and docs. The modules live in their own repositories and talk to each other
> only through ROS topics and HTTP:
>
> | Module | Repository | Here |
> |---|---|---|
> | Ergonomic nodes (`arise_ergo_core`) | `JOiiNT-LAB/arise_ergo_core` (was `ergo_pkg_py`) | `components/arise_ergo_core` |
> | Messages (`arise_ergo_msgs`) | inside `JOiiNT-LAB/arise_ergo_core` (was `hri_ergonomics_msgs`, inside this repo) | `components/arise_ergo_core/arise_ergo_msgs` |
> | FIWARE stack, shared with ARISE v2 | `JOiiNT-LAB/arise_fiware` | `components/arise_fiware` |
>
> This project's FIWARE data (DDS topic, subscription, Grafana dashboard) is in [`fiware_ergo/`](fiware_ergo/) and is
> registered in the shared stack by [`fiware_ergo/register.py`](fiware_ergo/register.py), in the
> CrateDB schema `mtarise_ergo`. `hri_face_detect` is no longer part of the pipeline. v1 is tag `v1.0.1`
> (`main_integration`); [docs/validation-v1-baseline.md](docs/validation-v1-baseline.md) and
> [docs/validation-v2.md](docs/validation-v2.md) compare the two.

---

## Quick start

On a PC with Linux (tried on Ubuntu), an internet connection and about 15 GB free, with
[Git](https://git-scm.com), Python 3 and [Docker Engine with the Compose plugin](https://docs.docker.com/engine/install/)
usable without `sudo` (`docker compose version` must answer):

1. **Download** everything, FIWARE stack included:

   ```bash
   git clone -b arise-v2 --recurse-submodules https://github.com/JOiiNT-LAB/arise_ergo_dckr.git arise_ergo_v2
   cd arise_ergo_v2
   ```

2. **Try it without a camera**, with a synthetic person. The first time it downloads and builds the
   images: it takes several minutes.

   ```bash
   ./start.sh --test
   ```

3. **Look at the result**: Grafana opens on the dashboard (or <http://localhost:3000>, `admin` / `admin`,
   folder *ARISE Ergo*). In 42 s the alert goes OK → WARNING → CRITICAL → OK, then again. To check
   from another terminal that the data flow: `validation/smoke_test.sh` (three `OK`).

4. **With the camera**: stop with Ctrl+C, connect an Intel RealSense, then `./start.sh`. The first time,
   stand still for 2 s, upright and facing the camera, with hips, shoulders and face in view: that is
   the reference posture of this camera position ([Posture measurement](#posture-measurement)).
   Without a screen add `use_rviz:=false`. With a plain webcam: `./start.sh --webcam`, only for a demo.

5. **Stop** everything (the data are kept):

   ```bash
   ./stop.sh
   docker compose -f components/arise_fiware/docker-compose.yml stop
   ```

The ports 1026, 3000, 4200, 5432, 8668 and 27017 must be free: stop any other FIWARE stack first (v1's
too). If ARISE v2 has already started `arise_fiware`, that one is used.

---

## About ARISE

ARISE aims towards making industrial HRI more accessible and cost-effective, in particular in healthcare, intra-logistics and manufacturing sectors. These modules hope to present an integration between FIWARE Orion Context Broker and eProsima Vulcanexus to enable context-aware robotic and industrial applications, alongside ROS4HRI as an open-source ROS standard and a set of ROS packages to facilitate the development of Human-Robot Interaction (HRI) capabilities on robots.

---

## Table of Contents

1. [Docker Setup](#1-docker-setup)
2. [ROS2 Workspace Setup](#2-ros2-workspace-setup)
3. [Launching the ROS2 Pipeline](#3-launching-the-ros2-pipeline)
4. [FIWARE Stack](#4-fiware-stack)
5. [Verify Data in CrateDB](#5-verify-data-in-cratedb)
6. [Grafana Dashboard](#6-grafana-dashboard)
7. [Test sessions and metrics](#7-test-sessions-and-metrics)
8. [Tests](#8-tests)
9. [Architecture Overview](#architecture-overview)

What changed in v1 (branch `feature/ros4hri-ergo-advisor`, merged into `main_integration` and deleted), why, how it was checked and the known limitations: [docs/BRANCH_NOTES.md](docs/BRANCH_NOTES.md).

---

## 1. Docker Setup

> **Prerequisites**: an X11 session must be available on the host (this is a desktop/workstation setup, not a headless server) — `$DISPLAY` and `$HOME` are used by `docker-compose.yml` to forward the display into the container for GUI tools like RViz2. On a headless or SSH-only host, start the pipeline with `use_rviz:=false` (see [section 3](#3-launching-the-ros2-pipeline)) — otherwise the RViz2 node will fail with no clear error.

Everything the project needs is in the submodules under `components/`. `start.sh` downloads them if the repository was cloned without `--recurse-submodules`; by hand:

```bash
git submodule update --init --recursive
```

Copy `.env.example` to `.env` if you need to change `ROS_DOMAIN_ID` (default `26`): `docker-compose.yml` passes it to the container's environment (the image does not bake it in, so `ROS_DOMAIN_ID=77 docker compose up -d` is enough for a test on another domain).

The FIWARE services (Orion-LD, CrateDB, QuantumLeap, Grafana) are the shared [`arise_fiware`](https://github.com/JOiiNT-LAB/arise_fiware) stack, in `components/arise_fiware`; `start.sh` starts it when Orion-LD is not running. `ARISE_FIWARE_DIR` points it to another checkout.

`start.sh` builds the image the first time if it is missing. To build it by hand (compose project `arise_ergo_v2`, image `arise_ergo_v2:jazzy` from [Dockerfile.jazzy](Dockerfile.jazzy): ROS 2 Jazzy (Vulcanexus), Ubuntu 24.04, Python 3.12, container `arise_ergo_v2`), then start it:

```bash
# Full rebuild without cache
docker compose build --no-cache

# Standard build (uses cache)
docker compose build

# Allow Docker to access the local display (needed for GUI tools like RViz2)
xhost +local:docker

# Start the container in detached mode
docker compose up -d arise_ergo

# Open an interactive shell inside the container
docker exec -it arise_ergo_v2 bash
```

---

## 2. ROS2 Workspace Setup

`start.sh` builds the workspace the first time a container starts. By hand, inside the container:

```bash
cd $ROS_WS
colcon build --symlink-install
source install/setup.bash
```

Every dependency is in the image (apt and pip, see [Dockerfile.jazzy](Dockerfile.jazzy)); the workspace holds only `arise_ergo_core` (with `arise_ergo_msgs`), `libhri`, `hri_rviz` and `hri_body_detect` (bind-mounted from `components/`). The build lives in the container: after `docker compose down` or a new image, the next `start.sh` builds again.

---

## 3. Launching the ROS2 Pipeline

**From the host.** Two scripts do everything:

```bash
./start.sh          # build the image if missing, start arise_fiware if needed, register fiware_ergo/,
                    # start the container (building the workspace the first time), open Grafana, run the pipeline
./start.sh --test   # the same with a synthetic body instead of the RealSense: no camera needed
./start.sh --webcam # a plain USB webcam instead of the RealSense: no depth, trunk/neck/arms not measured (demo only)
./stop.sh           # stop the pipeline and this project's containers (arise_fiware keeps running)
```

With `--test` the synthetic body cycles through seven postures in 42 s, and the Grafana dashboard (http://localhost:3000, admin/admin) shows the alert going OK → WARNING → CRITICAL → OK at every cycle (see [Testing without a camera](#testing-without-a-camera)). In another terminal, `validation/smoke_test.sh` checks that `ergo_data`, `rula_score` and `ergo_alert` arrive within 60 s (exit 0 or 1).

`start.sh` passes its arguments to the launch file (e.g. `./start.sh use_rviz:=false body_min_age:=1.0`); Ctrl+C stops the pipeline and leaves the containers up; `NO_BROWSER=1` skips opening Grafana.

> **Camera unplugged or reconnected while the container runs?** The container only sees the USB devices present when it started: the RealSense driver then logs `No RealSense devices were found!` in a loop. Run `./stop.sh && ./start.sh`.

`start.sh` runs this command inside the container (with the camera it also sets `body_min_age:=4.0`):

```bash
ros2 launch /home/ros_user/catkin_ws/launch/arise_ergo.launch.py
```

This ([launch/arise_ergo.launch.py](launch/arise_ergo.launch.py)) starts, in order:

1. **RealSense camera** (`realsense2_camera`'s `rs_launch.py`) — publishes RGB/depth/pointcloud topics.
2. **Body tracking** (`hri_body_detect`, upstream [ros4hri/hri_body_detect](https://github.com/ros4hri/hri_body_detect) 3.4.1, built from source: it has no Jazzy release; started as a lifecycle node by this launch file with `use_depth: true`; the RealSense driver runs with `align_depth.enable` so the depth is registered on the colour image) — detects up to five people with MediaPipe and a tracker, and publishes each one under a random body id, `/humans/bodies/<id>/`. It needs `hri_msgs` ≥ 2.3: the image has 2.3.2 from apt.
3. **RViz2**, pre-loaded with [launch/human_ros4hri.rviz](launch/human_ros4hri.rviz) — Fixed Frame `camera_link`, the `hri_rviz` displays as in v1 (camera image with the 2D skeletons, 3D skeletons, frames of the people) and the TF display, which shows the frames of every tracked body (`body_<id>`, `<link>_<id>`). `hri_rviz` and `libhri` have no Jazzy binary: they are built from source (submodules, humble-devel tags).
4. **`body_selector`** — picks the one person to follow (`single_body`, see [ROS4HRI conventions](#ros4hri-conventions)).
5. **`ergodata_calculator`** — computes joint angles (neck, trunk, arms, elbows, shoulders) and speed, publishing `ergo_data`. Trunk, neck and arms are measured from the 2D skeleton and the aligned depth, relative to a neutral posture reference — see [Posture measurement](#posture-measurement); the other angles come from the detector's body model (tf).
6. **`rula_calculator`** — runs the RULA (Rapid Upper Limb Assessment) scoring algorithm on `ergo_data`, publishing `rula_score`.
7. **`reba_calculator`** — runs the REBA (Rapid Entire Body Assessment) scoring algorithm on `ergo_data`, publishing `reba_score`.
8. **`ergo_alert`** — classifies `rula_score` into alert levels and publishes `ergo_alert` only when the level changes. Thresholds are node parameters: `warning_threshold`, default `5` (RULA "investigate further"), and `critical_threshold`, default **6**. RULA's own action level for "change immediately" is 7, but wrists, shoulder raise and external load are not measured, so the arm part of RULA rarely gets high enough for a 7. The defaults live in one place, `alert_lib.WARNING_THRESHOLD` / `CRITICAL_THRESHOLD`, and no launch file overrides them, so the camera and the test launch use the same values. The 6 is pending review by an ergonomist ([docs/PIANO-v2.md](docs/PIANO-v2.md)).
9. **`record_publisher`** — at every `ergo_data` sample of the person followed, publishes one `ErgoRecord` (angles, latest RULA and REBA partial scores, alert) for the FIWARE stack: see [section 4](#4-fiware-stack). A score can be at most one calculation cycle older than the angles next to it.

Every ergonomic topic is per person, following the ROS4HRI conventions — see [ROS4HRI conventions](#ros4hri-conventions).

Launch arguments:

| Argument | Default | Effect |
|---|---|---|
| `use_rviz` | `true` | Set to `false` to skip RViz2 — required on headless hosts with no X11 session. |
| `use_camera` | `true` | Set to `false` to skip the RealSense driver and feed the detector from something else (a rosbag, or a video republished on `/camera/camera/color/image_raw`, `.../color/camera_info`, `/camera/camera/aligned_depth_to_color/image_raw` and `.../aligned_depth_to_color/camera_info`). |
| `use_depth` | `true` | `hri_body_detect` reads the aligned depth. `false` for a camera without depth (e.g. a webcam through `v4l2_camera`): position estimated from the face, angles may differ from the RealSense ones. |
| `use_webcam`, `webcam_device` | `false`, `/dev/video0` | A plain USB webcam (`v4l2_camera`, 640x480, approximate intrinsics in [launch/webcam_640x480.yaml](launch/webcam_640x480.yaml)) on the RealSense colour topics, with `camera_link` added; with `use_camera:=false use_depth:=false`, as `./start.sh --webcam` does. Without depth the validity flags stay false. |
| `use_orion` | `true` | Set to `false` to skip `record_publisher`, so a test does not write to FIWARE. |
| `single_body` | `true` | Follow **one person only**: `body_selector` picks the body nearest to the camera and the nodes follow `/humans/bodies/selected` instead of `/humans/bodies/tracked`; in FIWARE they are the single entity `urn:ngsi-ld:ErgoRecord:arise_ergo_operator`, whatever id the tracker gives them. Set to `false` to follow everybody: topics per person, **nothing sent to FIWARE** (see [ROS4HRI conventions](#ros4hri-conventions)). |
| `body_min_age` | `1.0` | Seconds a body id must be tracked before the ergonomic nodes act on it; raise it to filter ids that live for a fraction of a second. |
| `use_llm` | `false` | Set to `true` to start `ergo_advisor` (see [Local LLM advisor](#local-llm-advisor-optional)). |
| `use_robot_reaction` | `false` | Set to `true` to start `ergo_robot_reaction`: when the worst alert among the tracked bodies enters CRITICAL it calls ARISE's `/stop_sequence` (`std_srvs/Trigger`); on WARNING it slows the robot (`speed_scale` 0.5 of ARISE's `/ik_trajectory_node`, back to 1 on OK); a person lost from view while not OK keeps the robot slow until someone newly seen gets a level, and so does a detector silent for 2 s (camera unplugged); both requests are repeated until the robot confirms, and the operator is told if it does not within 1 s; on every change it publishes a text for the operator on `/operator_notice` (`std_msgs/String`), shown in ARISE's operator web page (`arise_operator_web`). The robot must be on the same ROS domain: start Ergo with `ROS_DOMAIN_ID=30` (ARISE v2's). |

```bash
# Headless run, no visualization
ros2 launch /home/ros_user/catkin_ws/launch/arise_ergo.launch.py use_rviz:=false
```

> **Optional debug check**: `ros2 topic echo /humans/bodies/tracked` lists the body ids currently tracked; then `ros2 topic echo /humans/bodies/<id>/ergo_data` (or `rula_score`, `reba_score`, `ergo_alert`) in a separate terminal inspects the live data of one person without affecting the running pipeline. Ids are random and change when the tracker loses someone and finds them again.

### Posture measurement

`hri_body_detect` fits a human URDF to each person, but its trunk and head joints are always 0 (upright) and its arms come from inverse kinematics on the wrist of a fixed-size body. `ergodata_calculator` therefore measures trunk, neck and arms itself ([posture_lib.py](components/arise_ergo_core/arise_ergo_core/arise_ergo_core/lib/posture_lib.py)), from `/humans/bodies/<id>/skeleton2d` and the depth aligned to the colour image:

| Angles | Measured from |
|---|---|
| Trunk flexion and side bending | pelvis and sternum (midpoints of hips and shoulders), back-projected with the depth |
| Neck flexion and side bending, relative to the trunk | 2D face keypoints: nose below the line of the ears, slope of that line against the shoulders |
| Arms: elevation, abduction, elbow, outline, midline, relative to the trunk | shoulder, elbow and wrist with the depth, bounded by the arm lengths |

The angles are smoothed; a value missing for less than 2 s keeps the last one; impossible values are dropped. Without a measure (hips out of the image, face hidden for more than 2 s, no posture reference yet) the value comes from the detector's URDF, as before — for trunk and neck that means *upright*, which would look like a valid low-risk sample. So every `ergo_data` sample says which angles are measured: `trunk_valid`, `neck_valid`, `left_arm_valid`, `right_arm_valid` (false = URDF fallback). When a body is lost, `record_publisher` sends one last record with `in_view` and every flag false, so CrateDB shows when the person left the view instead of a plain gap. Metrics must leave out the samples whose flags are false: `session_metrics.py` and the Grafana dashboard do. A score with some angle not measured (`rula_score`'s `valid` false) is a lower bound: it can raise the alert level but not lower it, and the first alert of a body waits for a valid sample or a WARNING. So without depth (`--webcam`) no OK alert is ever sent. A depth image more than 0.2 s away from the skeleton is not used. Trunk twist, shoulder raise and wrists are not measured.

**Requirements:** the person roughly faces the camera, with hips, shoulders and face in the image. Turned away, part of the flexion is read as side bending.

**Neutral posture reference.** The measure has fixed offsets (camera tilt, the nose in front of the ears, depth of the body surface: standing upright the raw neck reads about 30°). They are measured once, on a person standing still, upright and facing the camera for 2 s, and subtracted from every posture:

- the reference is `launch/posture_reference.json` (`posture_reference_file` parameter; not in git, every installation has its own), loaded at start — trunk and neck are measured from the first frame;
- if the file is missing, the first person standing still sets it and it is saved (log: `Posture reference taken from body …, saved to …`); until then trunk and neck are the upright URDF values;
- it belongs to the camera mounting: **after moving the camera**, delete the file and restart, or call

  ```bash
  ros2 service call /ergodata_calculator/recalibrate_posture std_srvs/srv/Trigger
  ```

  then have someone stand upright in front of the camera for a few seconds.

**Scoring.** RULA scores arm abduction (arm raised at least 20° and pointing more to the side than forward) and muscle use: +1 when trunk, neck, arms and elbows stay within 15° for more than 1 minute (`rula_calculator`). Repeated actions, external load, coupling and REBA activity are not observable and stay neutral.

### ROS4HRI conventions

The pipeline follows [ROS4HRI (REP-155)](https://www.ros.org/reps/rep-0155.html), the HRI standard used across ARISE:

- **From the standard** (as produced by `hri_body_detect`): body ids are listed on `/humans/bodies/tracked` (`hri_msgs/IdsList`); each body has a root tf frame `body_<body_id>` and one frame per URDF link, `<link>_<body_id>`.
- **Our extension**: ROS4HRI defines no ergonomic messages, so they are defined in the [`arise_ergo_msgs`](components/arise_ergo_core/arise_ergo_msgs) package, and the ergonomic topics live in the body namespace, next to the standard sub-topics (`skeleton2d`, `joint_states`, `roi`, …):

| Topic | Type | Publisher |
|---|---|---|
| `/humans/bodies/<body_id>/ergo_data` | `arise_ergo_msgs/ErgoData` | `ergodata_calculator` (10 Hz) |
| `/humans/bodies/<body_id>/rula_score` | `arise_ergo_msgs/RULAScore` | `rula_calculator` |
| `/humans/bodies/<body_id>/reba_score` | `arise_ergo_msgs/RebaScore` | `reba_calculator` |
| `/humans/bodies/<body_id>/ergo_alert` | `arise_ergo_msgs/ErgoAlert` | `ergo_alert` (on level change) |
| `/humans/bodies/<body_id>/ergo_advice` | `arise_ergo_msgs/ErgoAdvice` | `ergo_advisor` (optional) |

Like the ROS4HRI messages, every ergonomic message starts with a `std_msgs/Header`: `frame_id` is the body root frame (`body_<body_id>`) and `stamp` is the time of the skeleton sample it was computed from — `ergodata_calculator` sets it from tf and every downstream node copies it, so a score or alert can be matched to the exact posture that produced it.

`speed` is how far `body_<body_id>` moved in the horizontal plane of a fixed frame since the previous cycle (mm per 0.1 s cycle). The body frame follows the person, so the fixed frame is a parameter of `ergodata_calculator`, `reference_frame` (default `camera_link`, which `hri_body_detect`'s camera frame hangs from); if that frame is not available, `speed` is 0 and the rest of the sample is still published.

Every node follows `/humans/bodies/tracked` and creates or removes the per-body publishers and subscriptions as people come and go (a body is dropped after 2 s of absence, so a missed detection does not cause churn). Several people are therefore handled at once. A new id is acted upon only after it has been tracked for `body_min_age` seconds (parameter of every ergonomic node, default `1.0`; `0` reacts at first sight): a tracker can emit ids that live for a fraction of a second, and without the filter each one would create topics for a person that was never there. On a test clip with two people walking, it cut the bodies created in 40 s from 21 to 10. The fixture's bodies therefore appear one second after launch. Upstream `hri_body_detect` follows several people at once, each under its own random id (the JOiiNT fork this project used before forced every track to `default`, so only one person could be followed). Its ids are not stable: on short test clips the tracker lost and re-created a person every few seconds, so in a real shift expect a new id whenever someone leaves the view and returns. The test fixture can simulate several people (`body_ids` below).

**One person at a time (`single_body`, default).** Because those ids change, one operator in front of the camera would otherwise be a new person at every change. `body_selector` ([body_selector_node.py](components/arise_ergo_core/arise_ergo_core/arise_ergo_core/body_selector_node.py)) reads `/humans/bodies/tracked` and publishes on `/humans/bodies/selected` a list with at most one id: the body nearest to the camera (distance of `body_<id>` from `reference_frame`, default `camera_link`). It keeps that body for as long as it stays tracked, and picks again only when it has been gone for more than `switch_timeout` seconds (default 2); a choice is made once the candidates have been there for `settle_time` (0.5 s), so their tf frames have arrived. The ergonomic nodes take their ids from the `tracked_topic` parameter, which the launch files set to `/humans/bodies/selected`. The upstream detector is not touched. A second person in view is ignored unless they are nearer than the one followed when it is lost; with `single_body:=false` every tracked id gets its own topics, and nothing is sent to FIWARE (the record is one topic, for one person).

Body ids are transient tracks. Moving the topics to the person namespace (`/humans/persons/<person_id>/`, stable identity across a shift) would require a person manager such as `hri_person_manager` in the pipeline.

### Local LLM advisor (optional)

`ergo_advisor` turns each `ergo_alert` WARNING/CRITICAL event of a body into a short explanation and a corrective recommendation, published on `/humans/bodies/<body_id>/ergo_advice` (`arise_ergo_msgs/ErgoAdvice`). It picks the RULA partial scores that push the score up (e.g. trunk 4/6) and asks a local LLM served by [Ollama](https://ollama.com) to phrase them — nothing leaves the machine.

The LLM never computes or changes the scores: RULA/REBA stay deterministic. If the model is not running, times out or returns an unusable answer, the node publishes a template text instead (`generated_by_llm: false`), so the topic keeps working without the LLM.

```bash
# On the host, once: Ollama as a systemd service (https://ollama.com/download), then
ollama pull gemma4:12b

# Inside the container (network_mode: host, so 127.0.0.1:11434 is the host's Ollama)
ros2 launch /home/ros_user/catkin_ws/launch/arise_ergo.launch.py use_llm:=true
ros2 topic echo /humans/bodies/<id>/ergo_advice   # <id> from /humans/bodies/tracked
```

Node parameters: `llm_url` (default `http://127.0.0.1:11434`), `model` (`gemma4:12b`), `timeout_s` (`20.0`), `language` (`en` or `it`). With `gemma4:12b` an answer takes 3–7 s, in Italian or English. The host's Ollama uses the GPU if it has one; there is no Ollama container any more.

### Testing without a camera

[launch/arise_ergo_test.launch.py](launch/arise_ergo_test.launch.py) runs the same node chain with [launch/fake_body_publisher.py](launch/fake_body_publisher.py) in place of the RealSense camera and `hri_body_detect`. Use it to exercise the calculators, the alert node and the way to FIWARE on a machine with no RealSense attached:

```bash
# Full chain, synthetic body, data all the way to Grafana
ros2 launch /home/ros_user/catkin_ws/launch/arise_ergo_test.launch.py

# ROS2 side only, no FIWARE stack needed
ros2 launch /home/ros_user/catkin_ws/launch/arise_ergo_test.launch.py use_orion:=false

# Watch the synthetic skeleton frames in RViz2 (TF display)
ros2 launch /home/ros_user/catkin_ws/launch/arise_ergo_test.launch.py use_rviz:=true

# Three simulated people, each one posture ahead of the previous
ros2 launch /home/ros_user/catkin_ws/launch/arise_ergo_test.launch.py "body_ids:=['a', 'b', 'c']" single_body:=false

# The same three people, but follow only the nearest: one entity in FIWARE
ros2 launch /home/ros_user/catkin_ws/launch/arise_ergo_test.launch.py "body_ids:=['a', 'b', 'c']"
```

The fixture publishes the body ids on `/humans/bodies/tracked` and, for each body, the 15 `<link>_<body_id>` tf frames the calculator looks up, cycling through seven postures (6s each, `posture_duration` parameter) chosen to cross the alert thresholds. As in REP-155, each `body_<body_id>` frame has its origin between the hips and is parented to the camera frame (`camera_link`), 2.5 m in front of it; walking in place moves the body frame itself, like a real tracker. The joint angles it produces are exact by construction, and every angle is kept a few degrees away from the RULA/REBA band limits, so the scores below are a reliable regression check:

| Posture | `trunk_angle` | `left_arm_angle` | `left_elbow_angle` | `neck_angle` | `speed` | RULA | REBA |
|---|---|---|---|---|---|---|---|
| neutral standing | 0 | 180 | 5 | 5 | 0 | 2 | 1 |
| arms forward 60° | 0 | 120 | 30 | 5 | 0 | 3 | 2 |
| arms overhead | 0 | 20 | 20 | 5 | 0 | 3 | 3 |
| bent 70° reaching | 70 | 70 | 50 | 5 | 0 | **5** | 4 |
| bent 70° twisted reaching | 70 (twist 30) | 70 | 50 | 5 | 0 | **6** | 8 |
| trunk twisted | 25 | 130 | 45 | 5 | 0 | 4 | 5 |
| walking in place | 10 | 170 | 25 | 5 | up to ~19 | 2 | 1 |

Note the pipeline's convention: `left_arm_angle` is the angle between the upper arm and the spine, so **180° means the arm hangs at rest** and small values mean it is raised overhead. `bent 70° reaching` (trunk flexed 70°, arm reaching forward) pushes RULA to 5 and makes `ergo_alert` publish its `warning` level; `bent 70° twisted reaching` adds a 30° trunk twist, reaches RULA 6 and makes it publish `critical`. They are the two to watch when checking that the alert path works: one cycle gives OK → WARNING → CRITICAL → OK.

The fixture publishes no `skeleton2d` and no depth, so `ergodata_calculator` uses the tf values for every angle (the [posture measurement](#posture-measurement) is not exercised): the test launch sets its `posture_from_tf` parameter, so those values count as measured and every validity flag is true. The postures change every 6 s, so RULA muscle use never applies. With `out_of_view:=8.0` the bodies leave the view for 8 s after each cycle: the nodes drop them after 2 s, and `record_publisher` sends the `in_view: false` record.

> Until 2026-10-09 the table read REBA 5 for `bent 70° reaching` and 2 for `walking in place`: `neck_bending_angle` was read with the wrong convention and added a neck side-bending point to every posture.

> An earlier version of this fixture had a neck angle of exactly 0° and several angles exactly on band limits (trunk 20°, elbow 60°…). RULA/REBA read a negative neck angle as extension, so floating-point noise decided the scores — the "RULA 6" once documented for a 45° trunk bend came from that noise, not from the posture.

Because the fixture needs neither the camera nor RViz2, only two workspace packages have to be built for it:

```bash
colcon build --symlink-install --packages-select arise_ergo_msgs arise_ergo_core
```

---

## 4. FIWARE Stack

The stack is the shared [`arise_fiware`](https://github.com/JOiiNT-LAB/arise_fiware) repository (one Orion-LD, QuantumLeap, CrateDB and Grafana for all ARISE projects); its README lists the services and ports. The data gets there over DDS, as in ARISE v2, with no HTTP from the nodes:

- `record_publisher` publishes one `arise_ergo_msgs/ErgoRecord` per `ergo_data` sample on `/arise_ergo/operator/ergo_record`, **on the FIWARE DDS domain 50** (a second ROS context; the pipeline stays on its domain). Needs `single_body:=true` (default).
- Orion-LD's DDS Enabler maps that topic ([fiware_ergo/dds-topics.json](fiware_ergo/dds-topics.json)) to the entity `urn:ngsi-ld:ErgoRecord:arise_ergo_operator`, attribute `ergoRecord`, in the default tenant (the Enabler has no tenant).
- The subscription [fiware_ergo/subscriptions/ergorecord.json](fiware_ergo/subscriptions/ergorecord.json) sends it to QuantumLeap with `fiware-service: arise_ergo`, so the rows land in the CrateDB table `mtarise_ergo.etergorecord`; the view `ergorecord_flat` gives every field its own column.

If the fields of `ErgoRecord` change, restart Orion-LD: it keeps the message types in memory. Not through a DDS Router, which keeps the type information from the Enabler ([docs/validation-v2.md](docs/validation-v2.md#dds-enabler-in-the-pipeline-2026-12-19)).

[`fiware_ergo/register.py`](fiware_ergo/register.py), run by `start.sh`, prepares the stack at every start (idempotent): the DDS topic, through the stack's `dds-topics` command (Orion-LD restarts only when it changed), the table, through the stack's `typed-table` command, with the types of the message files ([fiware_ergo/crate_tables.py](fiware_ergo/crate_tables.py); left to QuantumLeap, the angles would become integers and lose their decimals), and the view on it, the subscription (resumed if Orion paused it), and the dashboard [fiware_ergo/dashboards/AriseDashboard.json](fiware_ergo/dashboards/AriseDashboard.json), in the Grafana folder *ARISE Ergo*.

```bash
python3 fiware_ergo/register.py            # by hand
curl -s http://localhost:1026/ngsi-ld/v1/subscriptions | python3 -m json.tool
```

---

## 5. Verify Data in CrateDB

Query the most recent 3 records:

```bash
curl -s "http://localhost:4200/_sql" \
  -H "Content-Type: application/json" \
  -d '{"stmt": "SELECT * FROM mtarise_ergo.ergorecord_flat ORDER BY time_index DESC LIMIT 3"}' \
  | python3 -m json.tool
```

---

## 6. Grafana Dashboard

The CrateDB data source (uid `cratedb`) is provisioned by `arise_fiware`; the `AriseDashboard` dashboard is sent by `fiware_ergo/register.py` ([section 4](#4-fiware-stack)) — no manual setup needed.

Open [http://localhost:3000](http://localhost:3000), log in with `admin` / `admin`, and open **AriseDashboard** from the folder *ARISE Ergo*. Set the time range in the top-right corner to match your recording session (the dashboard defaults to the last 15 minutes, auto-refreshing every 5s).

Every panel reads the view `mtarise_ergo.ergorecord_flat` from [section 5](#5-verify-data-in-cratedb):

| Panel | Shows |
|---|---|
| **RULA**, **REBA**, **Alert** (latest) | latest score and alert level, coloured by action level |
| **Time at RULA >= 5** | share of the selected time range spent at or above the `ergo_alert` warning threshold |
| **RULA / REBA score**, **Alert level** | the two scores over time and a timeline of OK / Warning / Critical |
| Neck / Trunk / Left arm / Right arm | latest value of each, as a headline number |
| **Neck**, **Trunk** | flexion, frontal/bending and twisting angles over time |
| **Upper arms**, **Elbows**, **Wrists**, **Shoulders** | left vs right over time (left is always blue, right always orange) |
| **Movement speed**, **External load** | the two non-angle fields |
| **Latest samples** | the last 100 samples as a table |

Trunk, neck, arms, elbows, scores and alert are shown only when measured: otherwise the latest values say *Not measured* (RULA and REBA a grey *~3 estimated*) and the lines have a gap, instead of the upright fallback that would look like a good posture. A Warning or Critical stays visible while the person is in view, even if not measured. In *RULA / REBA score*, *Upper arms* and *Elbows* the values not measured are drawn as grey dashed lines, *(estimated)*: with a webcam they are the only ones that move, and only an indication (trunk and neck count as upright, so the scores can be too low). Wrists, shoulders and external load are never measured ([Posture measurement](#posture-measurement)): their panels are not a result.

To check the dashboard against the live stack, its *Body* menu included: `python3 validation/check_grafana_panels.py edw7n9k3jc4cge2 urn:ngsi-ld:ErgoRecord:arise_ergo_operator`.

> **Note**: pressing **Save & test** on the CrateDB data source reports an error — CrateDB's SQL parser rejects the probe statement Grafana sends. It is cosmetic: the panel queries themselves work (verified through Grafana's query API against live data).

> **Scores and alerts in CrateDB**: next to the angles, `ergorecord_flat` has one column per RULA/REBA partial score (`rula_full`, `rula_trunk`, `rula_left_upper_arm`, `reba_full`, ...) and the alert state (`alert_level`: 0 OK, 1 warning, 2 critical; `alert_description`). The advisor texts (`ergo_advice`) are ROS2-only.

---

## 7. Test sessions and metrics

For tests with operators, give each run a session id; it is written in every sample (`ErgoData.session_id`) and reaches CrateDB with the rest:

```bash
./start.sh session_id:=op1_task1                                    # at start
docker exec arise_ergo_v2 bash -lc 'source /opt/vulcanexus/jazzy/setup.bash && source $ROS_WS/install/setup.bash && \
  ros2 param set /ergodata_calculator session_id op1_task2'          # next run, without restarting
```

Then, on the host (Python standard library only):

```bash
python3 validation/session_metrics.py --list                       # sessions, samples, first and last time
python3 validation/session_metrics.py op1_task1                    # table + op1_task1_metrics.csv
```

For each person of the session: duration; time valid, invalid (an angle not measured, see the validity flags in [Posture measurement](#posture-measurement)) and out of view; time and share of the valid time with RULA >= 5 (`--threshold`); valid time at each alert level; mean and max RULA. Times are weighted by the time between samples, not by the number of rows, and the invalid samples are left out of the scores. Example with the test fixture (`./start.sh --test out_of_view:=8.0 session_id:=e2e_s1`, two cycles): 106.5 s, 88.3 s valid, 18.2 s out of view, RULA >= 5 for 24.0 s (27.2 % of the valid time), WARNING 12.0 s, CRITICAL 12.0 s.

---

## 8. Tests

| What | Command | Needs |
|---|---|---|
| Names, tables and registration on the FIWARE side | `python3 -m unittest discover fiware_ergo` | Python only |
| Session metrics | `python3 -m unittest discover validation` | Python only |
| Nodes and scoring | in the container: `cd $ROS_WS && colcon test --packages-select arise_ergo_core; colcon test-result --all` | the image |
| Whole chain | `./start.sh --test`, then `validation/smoke_test.sh` | the image |

The first two run on GitHub at every push to `arise-v2` and on pull requests ([.github/workflows/test.yml](.github/workflows/test.yml)), with a syntax check of launch files, scripts and compose files; `arise_ergo_core` has its own workflow. The image is not built there.

---

## Architecture Overview

```
RealSense Camera
      │
      ▼
realsense2_camera (ROS2) ── aligned depth ──────────────┐
      │                                                 │
      ▼                                                 │
hri_body_detect  ──►  RViz2 (visualization)             │
      │  /humans/bodies/tracked, skeleton2d             │
      │  + tf: <link>_<id> frames rel. to body_<id>     │
      ▼                                                 │
body_selector (single_body) ── /humans/bodies/selected  │
      ▼                                                 │
ergodata_calculator ◄───────────────────────────────────┘
      │  ergo_data            (all topics below are per body:
      │                        /humans/bodies/<id>/...)
      ├──────────────┬──────────────┐
      ▼              ▼              ▼
rula_calculator  reba_calculator  record_publisher
      │  rula_score    │  reba_score   │
      ▼                               ▼
 ergo_alert                    Orion-LD (DDS Enabler)
      │  ergo_alert                   │  NGSI-LD Subscription
      ▼                               ▼
 ergo_advisor ◄── Ollama   QuantumLeap ──► CrateDB ──► Grafana
      │  ergo_advice  (optional, use_llm:=true)
      ▼
 (ROS2 consumers)
```

---

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/EN_Co_fundedbytheEU_RGB_NEG.png">
    <source media="(prefers-color-scheme: light)" srcset="images/EN_Co_fundedbytheEU_RGB_Monochrome.png">
    <img alt="Co-funded by the European Union" src="images/EN_Co_fundedbytheEU_RGB_Monochrome.png" width="250">
  </picture>
</p>

<p align="center"><sub>
Funded by the European Union. Views and opinions expressed are however those of the author(s) only and do not necessarily reflect those of the European Union or HADEA. Neither the European Union nor the granting authority can be held responsible for them.
</sub></p>