# ARISE Ergo v2: validation against v1

Each phase of v2 is checked with the scripts and the reference runs of
[the v1 baseline](validation-v1-baseline.md): same fake body, same comparison
(`validation/compare_summaries.py`), same FIWARE checks. Runs on `ROS_DOMAIN_ID=77`, never 26.

## Phase 1: separate modules (Humble)

Measured on 2026-12-19, branch `arise-v2`.

| Repository | Commit | What |
|---|---|---|
| `arise_ergo` (this one, was `arise_ergo_dckr`) | see `git log` | integrator: submodules, launch, Docker, `fiware/` |
| `arise_ergo_core` (was `ergo_pkg_py`) | `5cc862e` | package renamed, `lib/` → `arise_ergo_core/lib/`, `orion_bridge` parameter `tenant` |
| `arise_ergo_msgs` (new) | `6bf5061` | `hri_ergonomics_msgs` with its history (`git subtree split`), package renamed |
| `arise_fiware` (new) | `554069b` | the FIWARE block of the v1 compose, generic |

### What changed

- **Messages**: package `arise_ergo_msgs` 2.0.0, same five definitions.
- **Core**: `from lib import …` becomes `from arise_ergo_core.lib import …` (a top-level `lib`
  package collides with anything else called `lib`); executables unchanged.
- **FIWARE**: the stack is `arise_fiware` (compose project `arise_fiware`, containers `fiware_*`,
  volumes `arise_fiware_*`), shared with ARISE v2. This project keeps only
  [`fiware/`](../fiware/): subscription, dashboard, `config-dds.json`, and `register.py`, which
  sends subscription and dashboard to the stack over HTTP at every start.
- **Tenant**: `orion_bridge` writes to the NGSI-LD tenant `arise_ergo` (launch argument `tenant`;
  empty = default tenant as in v1). QuantumLeap stores it in the CrateDB schema `mtarise_ergo`; the
  dashboard queries read `mtarise_ergo.etergodata` (v1: `etergodata` in `doc`).
- **Integrator**: compose project `arise_ergo_v2`, container `arise_ergo_v2`, image
  `arise_ergo_v2:humble` (the v1 image retagged: the Dockerfile is unchanged in phase 1). No FIWARE
  services, no `hri_face_detect`. `start.sh` starts `../arise_fiware` (or `$ARISE_FIWARE_DIR`) when
  Orion-LD is not running and runs `fiware/register.py`; `stop.sh` leaves the shared stack up.
- `hri_rviz` stays for now (phase 2 decides, depending on a Jazzy binary).

### Results

| Check | v1 | v2 phase 1 |
|---|---|---|
| Unit tests | 161 passed | 161 passed, same test ids, none skipped |
| Fake body, single body (`v2a-run1` vs `v1-run1`) | — | **MATCH**: same angle tuples, RULA, REBA, posture → score table, alerts |
| Fake body, two bodies (`v2a-multi` vs `v1-multi`) | — | **MATCH** for `a` and `b` |
| Orion-LD | 3 entities, default tenant | the same 3 (`operator`, `a`, `b`), tenant `arise_ergo` only |
| Subscription | created by quantumleap's `inject.sh` | created by `fiware/register.py`; 2356 notifications, active |
| CrateDB | `doc.etergodata` | `mtarise_ergo.etergodata`: 782 rows `operator`, 787 each `a`, `b` |
| Grafana, 19 panels (`check_grafana_panels.py`) | all with data | all with data (`operator` and `a`) |

Also checked:

- The v1 pipeline (v1 container) against `arise_fiware` with the v1 subscription in the default
  tenant: MATCH with `v1-run1`, 783 notifications, 783 rows, 19 panels with data. The shared stack
  is a drop-in replacement for the one built into v1.
- A paused subscription is resumed: QuantumLeap stopped during a 15 s run, Orion set the
  subscription to `paused`; after `docker start fiware_quantumleap`, `inject.sh` logged
  `resumed urn:ngsi-ld:Subscription:ErgoData (tenant 'default')` and the subscription was active.
  `register.py` run twice: the second time it reports `already active` and rewrites the dashboard
  under the same URL.
- Tenants: entities and subscriptions of one tenant are not visible from another; QuantumLeap
  writes tenant `t` to the schema `mtt`.
- Each module builds on its own: `colcon build --packages-up-to arise_ergo_core` builds
  `arise_ergo_msgs`, `hri_msgs` and `arise_ergo_core` only, and `ros2 run arise_ergo_core
  rula_calculator` starts. With Orion-LD stopped, `orion_bridge` starts and logs
  `Orion unreachable: … Connection refused`, the rest of the chain runs.

## Phase 2: ROS 2 Jazzy

Measured on 2026-12-19, branch `arise-v2`, image `arise_ergo_v2:jazzy` built from
[Dockerfile.jazzy](../Dockerfile.jazzy): Vulcanexus `jazzy-desktop-4.5.0` (same digest as ARISE
v2), Ubuntu 24.04, Python 3.12.

### Blocking checks

| Package | Jazzy | Used in v2 |
|---|---|---|
| `hri_body_detect` | no binary, no Jazzy branch (upstream has `humble-devel` only) | submodule at 3.4.1, as v1, built from source: runs unchanged |
| `hri_rviz`, `libhri` | no binary | dropped; RViz shows the camera image and TF (standard displays) |
| `hri_msgs` | 2.3.2 from apt (v1: the same version from source) | apt, submodule dropped |
| `human_description`, `launch_pal`, `diagnostic_aggregator`, `tf_transformations`, `realsense2_camera`, `v4l2_camera` | apt | apt; `human_description` submodule dropped |
| mediapipe | 0.10.9 (v1) has no Python 3.12 wheel | 0.10.35 (as ARISE v2). `hri_body_detect` 3.4.1 uses `mp.tasks.vision.PoseLandmarker`, present; `mp.solutions` is gone and not used |
| protobuf | `hri_body_detect` imports `google.protobuf.pyext`, only in the C++ implementation | Ubuntu's `python3-protobuf` 3.21.12 (`cpp`), pinned in `/etc/pip-constraints.txt` with NumPy 1.26.4 |
| ikpy, lap | no `python3-*` package | pip, same versions as v1 (4.5.1, 0.5.14) |

The RMW (`rmw_fastrtps_cpp` 8.4.4) links `libfastrtps.so.2.14` (`ros-jazzy-fastrtps` 2.14.6);
Vulcanexus also ships Fast DDS 3.6.2 (`vulcanexus-jazzy-fastdds`), not used by the RMW. v1: 2.6.

### Changes for Jazzy

- `ergodata_calculator`: the depth subscription took `deque.append` as callback; Jazzy's rclpy
  inspects the callback signature and a builtin has none (`ValueError` at start-up). Wrapped in a
  lambda (`arise_ergo_core` `7d016e1`). Also: Ctrl+C no longer prints a traceback (`ec27027`).
- `launch/arise_ergo.launch.py`: argument `use_depth` (default `true`) for the webcam test.
- Image: `ROS_DOMAIN_ID` is no longer written into `.bashrc` (v1 wrote 26 there, which overrode
  the environment); the workspace is built by `start.sh` on the first start of a container.

### Results

| Check | v1 | v2 Jazzy |
|---|---|---|
| Build | — | 3 packages (`arise_ergo_core`, `arise_ergo_msgs`, `hri_body_detect`), no warnings |
| Unit tests | 161 passed | 161 passed, same test ids, none skipped |
| Fake body, single body (`v2b-run1` vs `v1-run1`) | — | **MATCH** (780 messages each) |
| Fake body, two bodies (`v2b-multi` vs `v1-multi`) | — | **MATCH** for `a` and `b` |
| FIWARE (tenant `arise_ergo`) | — | rows in `mtarise_ergo.etergodata`, subscription active with no failure, 19 panels with data |

Webcam (optional, `v4l2_camera` on `/dev/video0` remapped to the RealSense colour topics,
`use_camera:=false use_depth:=false use_orion:=false`): `hri_body_detect` configures and activates,
MediaPipe loads its models (EGL, XNNPACK on CPU), frames arrive at ~12.5 Hz, no error. Nobody was
in front of the camera (`/humans/bodies/tracked` empty), so the chain on a real body is **not yet
seen**.

**Not verified: the RealSense.** Not available here. To check before using v2 at work: the
RealSense run with `use_depth:=true`, the posture reference, and the scores on a real person.

## Phase 3: Orion-LD's DDS Enabler instead of `orion_bridge`

Tried on 2026-12-19: **the data does not reach Orion through DDS; `orion_bridge` stays.**

Setup: Orion-LD started with `-wip dds -configFile` (the DDS config of
[fiware/orionld/config-dds.json](../fiware/orionld/config-dds.json) on domain 77, topic
`rt/humans/bodies/default/ergo_data` mapped to a test entity type), in place of `fiware_orion`;
the Jazzy pipeline on the fake body with `use_orion:=false`, so only DDS could write.

| Orion-LD | Fast DDS / DDS Enabler inside | Result |
|---|---|---|
| `1.13.0-PRE-1858` (v1's) | 3.3 / 1.2.0 | topics discovered, entity created with `ddsTypeName` `arise_ergo_msgs::msg::dds_::ErgoData_`, value `"uninitialized"` |
| `1.14.0` (latest release) | 3.6 / 1.2.2 | topics discovered, no entity |

Both log `Schema for type arise_ergo_msgs::msg::dds_::ErgoData_ not available` for every sample
(and the same for `rmw_dds_common` types). The DDS Enabler builds the JSON from the remote type
description, which a Fast DDS 3 participant gets through XTypes 1.3 type lookup; the publishers
here are ROS 2 Jazzy nodes, whose RMW (`rmw_fastrtps_cpp` 8.4.4) runs on **Fast DDS 2.14** and
does not provide it. A newer Orion-LD changes the receiving side only, so it cannot help.
Vulcanexus Jazzy also ships Fast DDS 3.6.2, but the Jazzy RMW is not built on it. The likely way
through is a ROS 2 distribution whose RMW uses Fast DDS 3 (Kilted and later); not tried.

Even with the types resolved, the DDS module maps a fixed topic name to a fixed entity: it cannot
follow the random body ids of `hri_body_detect` (`/humans/bodies/<id>/ergo_data`) into the single
`operator` entity, nor merge the RULA/REBA scores and the alert state into each sample, as
`orion_bridge` does. So `orion_bridge` would stay for the production entity in any case.

`fiware/orionld/config-dds.json` is kept as the starting point for a later attempt.
