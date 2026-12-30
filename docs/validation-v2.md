# ARISE Ergo v2: validation against v1

Each phase of v2 is checked with the scripts and the reference runs of
[the v1 baseline](validation-v1-baseline.md): same fake body, same comparison
(`validation/compare_summaries.py`), same FIWARE checks. Runs on `ROS_DOMAIN_ID=77`, never 26.

Sections are in the order they were written, each with its date, and are not rewritten: names and
test counts are those of that day (only the folder `fiware/` has its new name, `fiware_ergo/`). **State on 2026-12-30:** `orion_bridge`, the arguments
`use_dds_enabler` and `tenant` and the table `etergodata` are no longer used
([removal](#orion_bridge-removed-the-dds-enabler-is-the-only-way-to-fiware-2026-12-30)); the only way
to FIWARE is `record_publisher` → DDS Enabler → `mtarise_ergo.etergorecord`. How it works now is in the
[README](../README.md). **Never verified on v2:** the RealSense, a person with depth, the real robot arm,
a 1 h run, Ergo and ARISE v2 together on domain 50.

The recorded runs named here and in the v1 baseline (`v1-*`, `v2a-*` … `v2g-*`: bag, summary, log) are no longer in
the repository; the last commit with them is `e55ac13`: `git checkout e55ac13 -- validation/v1-run1`.

## Phase 1: separate modules (Humble)

Measured on 2026-12-19, branch `arise-v2`.

| Repository | Commit | What |
|---|---|---|
| `arise_ergo` (this one, was `arise_ergo_dckr`) | see `git log` | integrator: submodules, launch, Docker, `fiware_ergo/` |
| `arise_ergo_core` (was `ergo_pkg_py`) | `5cc862e` | package renamed, `lib/` → `arise_ergo_core/lib/`, `orion_bridge` parameter `tenant` |
| `arise_ergo_msgs` (new) | `6bf5061` | `hri_ergonomics_msgs` with its history (`git subtree split`), package renamed |
| `arise_fiware` (new) | `554069b` | the FIWARE block of the v1 compose, generic |

### What changed

- **Messages**: package `arise_ergo_msgs` 2.0.0, same five definitions.
- **Core**: `from lib import …` becomes `from arise_ergo_core.lib import …` (a top-level `lib`
  package collides with anything else called `lib`); executables unchanged.
- **FIWARE**: the stack is `arise_fiware` (compose project `arise_fiware`, containers `fiware_*`,
  volumes `arise_fiware_*`), shared with ARISE v2. This project keeps only
  [`fiware_ergo/`](../fiware_ergo/): subscription, dashboard, `config-dds.json`, and `register.py`, which
  sends subscription and dashboard to the stack over HTTP at every start.
- **Tenant**: `orion_bridge` writes to the NGSI-LD tenant `arise_ergo` (launch argument `tenant`;
  empty = default tenant as in v1). QuantumLeap stores it in the CrateDB schema `mtarise_ergo`; the
  dashboard queries read `mtarise_ergo.etergodata` (v1: `etergodata` in `doc`).
- **Integrator**: compose project `arise_ergo_v2`, container `arise_ergo_v2`, image
  `arise_ergo_v2:humble` (the v1 image retagged: the Dockerfile is unchanged in phase 1). No FIWARE
  services, no `hri_face_detect`. `start.sh` starts `../arise_fiware` (since 2026-12-30 the submodule `components/arise_fiware`; or `$ARISE_FIWARE_DIR`) when
  Orion-LD is not running and runs `fiware_ergo/register.py`; `stop.sh` leaves the shared stack up.
- `hri_rviz` stays for now (phase 2 decides, depending on a Jazzy binary).

### Results

| Check | v1 | v2 phase 1 |
|---|---|---|
| Unit tests | 161 passed | 161 passed, same test ids, none skipped |
| Fake body, single body (`v2a-run1` vs `v1-run1`) | — | **MATCH**: same angle tuples, RULA, REBA, posture → score table, alerts |
| Fake body, two bodies (`v2a-multi` vs `v1-multi`) | — | **MATCH** for `a` and `b` |
| Orion-LD | 3 entities, default tenant | the same 3 (`operator`, `a`, `b`), tenant `arise_ergo` only |
| Subscription | created by quantumleap's `inject.sh` | created by `fiware_ergo/register.py`; 2356 notifications, active |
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
| `hri_rviz`, `libhri` | no binary | submodules at 2.3.0 and 2.10.1 (humble-devel tags), built from source unchanged (`ros-jazzy-magic-enum` from apt); added back on 2026-12-20 (webcam: 2D skeleton on the image and 3D skeleton seen), first dropped |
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

Webcam with a person, 2026-12-20 ([validation/webcam_run.sh](../validation/webcam_run.sh),
`use_dds_enabler:=true`):

- `v4l2_camera`'s frame is `camera`, not connected to `camera_link` (which the RealSense driver
  publishes): `body_selector` never had a distance and followed nobody, nothing reached
  `ergo_data`. The script now publishes a static `camera_link -> camera` (optical orientation).
- With it the chain works up to Orion-LD (both entities) and CrateDB (both tables); trunk and neck
  are not measured (no depth). The detector lost the person and gave a new id every 20-30 s
  (person not fully in the frame), each time ~4 s without data (`body_min_age:=4.0`).
- Before losing a body, `ergodata_calculator` republished the last tf pose for 4-5 s as new
  samples. Fixed (`arise_ergo_core` `496f691`): a sample whose stamp did not change is not
  published. Fake body `v2f-run1` vs `v1-run1`: **MATCH**, 161 tests.

**Not verified: the RealSense.** Not available here. To check before using v2 at work: the
RealSense run with `use_depth:=true`, the posture reference, and the scores on a real person.

## Phase 3: Orion-LD's DDS Enabler instead of `orion_bridge`

Tried on 2026-12-19. **The DDS Enabler works on Jazzy, provided the nodes run with Vulcanexus'
environment** (`/opt/vulcanexus/jazzy/setup.bash`); with `/opt/ros/jazzy/setup.bash` alone it
never gets the message types. On v1 (Humble) it fails either way.

Setup: Orion-LD started with `-wip dds -configFile` (the DDS config of
`fiware/orionld/config-dds.json`, since removed, on domain 77, one topic mapped to
a test entity type), in place of `fiware_orion`; the publishers on domain 77; `use_orion:=false` in
the pipeline, so only DDS could write.

| Publisher | Environment | Orion-LD | Result |
|---|---|---|---|
| v2 pipeline, fake body (`ergo_data`) | `/opt/ros/jazzy` | 1.13.0-PRE-1858 (Fast DDS 3.3, Enabler 1.2.0) | value `"uninitialized"`, log `Schema for type arise_ergo_msgs::msg::dds_::ErgoData_ not available` |
| same | `/opt/ros/jazzy` | 1.14.0 (Fast DDS 3.6, Enabler 1.2.2) | no entity, same log |
| same | **`/opt/vulcanexus/jazzy`** | 1.14.0 | **entity with every field of `ErgoData`** (header included) |
| `ros2 topic pub` of `String`, `Point`, `Header`, `ErgoData` (fresh container) | image entrypoint = Vulcanexus | 1.14.0 | all four arrive |
| `ros2 topic pub` of `Point` in the v2 container | `/opt/ros/jazzy` | 1.14.0 | `"uninitialized"` (with or without a reader, in either order) |
| ROS 2 Kilted `ros2 topic pub` of `String` | Kilted (Fast DDS 3.2) | 1.14.0 | arrives |
| v1 pipeline (Humble) | `/opt/ros/humble` or `/opt/vulcanexus/humble` | 1.13.0-PRE-1858 | no entity |

Why: the Vulcanexus base image sources `/opt/vulcanexus/jazzy/setup.bash` in its entrypoint,
which puts Vulcanexus' libraries first on `LD_LIBRARY_PATH`. `docker exec` does not run the
entrypoint, and the first Dockerfile.jazzy (like v1's Dockerfile) wrote only
`source /opt/ros/jazzy/setup.bash` in the bashrc. The RMW links Fast DDS 2.14 in both cases; what
changes is the rest of Vulcanexus' overlay (e.g. its `libfastcdr`), and with it whether the
publishers answer the Enabler's XTypes type lookup. Dockerfile.jazzy, `start.sh` and
`validation/record_run.sh` now source the Vulcanexus overlay.

With the overlay the pipeline still matches v1: 161 tests; fake-body runs MATCH in 2 of 3 single-body
runs (`v2c-run2`, `v2c-run3`). The others differ in one alert (WARNING raised with RULA 6 instead of 5),
see *Transition samples* below.

### What the DDS Enabler gives, compared with `orion_bridge`

The DDS module maps **one topic name to one entity**, with the whole message as one attribute
(`ergoData: {left_arm_angle: …, header: {…}}`). `orion_bridge` writes the production entity:

- `urn:ngsi-ld:ErgoData:operator` whatever random id `hri_body_detect` gives the person (the topic is
  `/humans/bodies/<random id>/ergo_data`, which a fixed topic mapping cannot follow);
- flat attributes (one CrateDB column per angle, as the dashboard reads them), plus the latest
  RULA/REBA partial scores and the alert state merged into every sample;
- in the tenant `arise_ergo`.

So `orion_bridge` stays the default. Making it optional (`use_dds_enabler`) needs either a fixed
topic carrying the merged, selected-body record (e.g. a `/humans/bodies/selected/ergo_record`
published by the pipeline), or a QuantumLeap/Grafana side that reads the nested attribute.
Done on 2026-12-19, next to `orion_bridge`: see *DDS Enabler in the pipeline* below.

### DDS Enabler: what a full replacement of `orion_bridge` needs (2026-12-19)

Probes with Orion-LD 1.14.0 (`-wip dds`) in place of `fiware_orion`, domain 77, fake body with
`use_orion:=false single_body:=false`; every test object removed afterwards.

- **Several topics, one entity**: `rt/humans/bodies/default/{ergo_data,rula_score,ergo_alert}`
  mapped to the same `entityId` with attributes `ergoData`, `rulaScore`, `ergoAlert`: the entity
  carries all three, each the whole message. So the merge `orion_bridge` does can be done by the
  mapping, with a QuantumLeap subscription whose `watchedAttributes` is the angles attribute (one
  row per skeleton sample, with the latest scores and alert). Not tried yet.
- **No tenant**: the DDS config has no tenant field and Orion-LD no option for it: DDS entities
  go to the default tenant. A subscription in the default tenant with `receiverInfo`
  `fiware-service: arise_ergo_ddstest` made QuantumLeap write to the schema `mtarise_ergo_ddstest`
  (376 rows): the CrateDB side can still be per project.
- **Nested attributes in CrateDB**: QuantumLeap stores each attribute as an `object` column
  (`ergodata['left_arm_angle']`). Sub-column types are taken from the first value, and the DDS
  Enabler writes `60.0` as `60`: `left_arm_angle` became `bigint`, and CrateDB then **truncates
  60.7 to 60 without an error** (checked on a scratch table). The table has to exist with `double`
  sub-columns before the first notification.
- **One DDS domain per Orion-LD**: the config has one `domain`. ARISE Ergo works on 26, ARISE v2 on
  30: one shared Orion-LD can listen to only one of them.
- `ros2 topic pub` of `arise_ergo_msgs/RULAScore` from the v2 container did not reach Orion-LD
  (`"uninitialized"`), while the pipeline's own publishers of the same type did. Not investigated.

### DDS Enabler in the pipeline (2026-12-19)

Decision: the DDS Enabler is a v2 goal (alignment with ARISE v2), next to `orion_bridge`.

**DDS Router: does not work.** DDS Router 3.5.1 (Vulcanexus) copying the topics from domain 77 to
78 where Orion-LD listened: the samples cross (`ros2 topic echo` on 78), but the DDS Enabler only
fills an attribute if it already knows the type from a publisher on its own domain. `ErgoData`
and `RULAScore` arrived in the first test, `ErgoAlert` and `ErgoRecord` stayed `"uninitialized"`
for 80 s; after one direct publication on Orion's domain, the same topic through the router
worked. Orion-LD keeps the types in memory only; its `dds.ngsild.typesDirectory` reads
`<type>.bin` files as opaque bytes, with no documented format or tool. Nothing in the DDS Router
or DDS Enabler docs about type propagation.

**What is used**: `record_publisher` (arise_ergo_core) publishes one `ErgoRecord` per `ergo_data`
sample on `/arise_ergo/operator/ergo_record` straight on the FIWARE domain 50, from a second ROS
context; `arise_fiware` runs Orion-LD 1.14.0 with `-wip dds` on domain 50, mapping that topic to
`urn:ngsi-ld:ErgoRecord:arise_ergo_operator` in the default tenant; `fiware_ergo/register.py` creates
the table `mtarise_ergo.etergorecord` (typed), the view `ergorecord_flat`, and the subscription
in the default tenant with `fiware-service: arise_ergo`. One message per sample also avoids the
loss of the first samples of a rare topic (an alert fires once per posture change).

Fake body, 80 s, `single_body:=true use_dds_enabler:=true` (orion_bridge on as well), Orion-LD
restarted first so it knew no type: 781 rows from the DDS Enabler, 780 from `orion_bridge`; the
(RULA, REBA, alert, trunk, left arm) tuples with more than 15 samples are the same six, with the
same counts, in both; `left_shoulder_angle` 63.434948823 (decimals kept); every Grafana panel has
data with *Source* = DDS Enabler (`check_grafana_panels.py … ergorecord_flat`).

**Decimals lost in CrateDB, also with `orion_bridge`.** QuantumLeap types a column from its first
value; Orion-LD writes `0.0` as `0`, so `orion_bridge`'s angles (`0.0` at entity creation) became
`BIGINT`: Orion had `left_shoulder_angle` 63.434948823, CrateDB 63. v1 most likely has the same
(same mechanism; its stack was not started to check). Fix: `register.py` creates the tables
first, with QuantumLeap's metadata row (checked: 0.35 stays 0.35, new attributes still get a
column). An existing table is not changed: `register.py` reports it; the current
`mtarise_ergo.etergodata` (fake-body data only) must be dropped by hand to get decimal columns.

### Transition samples

`ergodata_calculator` used to look up each of the 15 body frames at "latest" (`Time()`), one by one.
When the fake body switched posture between two lookups, the sample mixed two postures (e.g. arm 99°
with a 47° twist, RULA 6). v1 on Humble produced none in 4 bodies × 80 s; v2 on Jazzy produced 0-5
per run, and when one fell on the switch to "bent 70deg reaching" the WARNING was raised with
RULA 6 instead of 5. The scores of every posture were unchanged.

**Fixed on 2026-12-19** (decision: the reference is no longer v1 to the letter): the links are read
at "latest", and if their stamps differ they are all read again at the oldest of them, so one sample
is one instant; `p_head` is read at the same instant. 161 tests. Fake-body runs `v2d-run1..3`
(single body): **MATCH** with `v1-run1` in all three, **0 samples** below the 2% share in the
`joined` tuples, alerts `OK 2, WARNING 5, OK 4, WARNING 5, OK 4` in all three (the leading OK is
the one published when a body appears, ignored by the comparison); every Grafana panel has data.

From now on the criterion for v2 is: same scores per posture as v1 and no transition samples.

## CRITICAL threshold 6 everywhere, CRITICAL in test mode (2026-12-21)

`ergo_alert`'s defaults (WARNING 5, CRITICAL 6) now live only in `alert_lib`; the camera launch no
longer overrides them and the test launch, which used to inherit 7, uses 6 too. The fake body has
a seventh posture, `bent 70deg twisted reaching` (RULA 6, REBA 6), so test mode shows CRITICAL.
Fake body `v2g-run1` (90 s, domain 77, `use_orion:=false`): alerts OK(2) → WARNING(5) →
CRITICAL(6) → OK(4), twice; 169 tests. Runs recorded before this have six postures, so they no
longer compare 1:1 with new ones.

## Validity flags and out of view (2026-12-21)

`ErgoData` has `trunk_valid`, `neck_valid`, `left_arm_valid`, `right_arm_valid` and `in_view`.
Test (`./start.sh --test single_body:=true use_dds_enabler:=true out_of_view:=8.0`, domain 77,
130 s): both tables have only valid in-view samples (1537 in `etergodata`, 1547 in
`ergorecord_flat`) and one `in_view = false` row per exit (3 in both, ~4 s after the body left:
2 s tracker timeout). With `posture_from_tf` false (camera mode) and no depth, every flag is false
and `in_view` true. `register.py` adds the new columns to existing tables (tried on an old-schema
tenant: 5 + 5 columns, idempotent). Grafana: 19/19 panels with data on both sources; *Time at
RULA >= 5* counts only valid samples. 175 tests.

## `orion_bridge` removed: the DDS Enabler is the only way to FIWARE (2026-12-30)

The sections above that compare the two describe the state before this. `use_orion` now starts
`record_publisher`; `use_dds_enabler` and `tenant` are gone; `single_body:=false` sends nothing to
FIWARE. The rows `orion_bridge` wrote stay in `mtarise_ergo.etergodata`, which nothing reads any more.

Fake body, 72 s, domain 77, Orion-LD restarted after 26 s: 716 rows, one gap of 0.9 s at the
restart, decimals kept, RULA/REBA/alert of every posture as in the README (now `docs/reference.md`), 19/19 panels with data.
`rula_valid` was added to the existing table. 184 tests with ROS. Not done: the 1 h run, Ergo and
ARISE v2 together on domain 50, a real person on this version.

## Audit fixes: alerts and robot reaction (2026-12-30)

- REBA Table A, neck 2 / trunk 3-5 / legs 1: 4, 5, 6 as in the published worksheet (was 3, 4, 5). REBA
  of the fixture's two twisted postures goes from 6 to 8 and from 4 to 5: runs recorded before this
  (v1 included) differ there.
- Scores not valid never lower the alert level (`RULAScore.valid`, new column `rula_valid`); depth
  images more than 0.2 s from the skeleton are not used; bodies are lost also when the detector is
  silent; the robot is asked until it confirms.
- 191 tests with ROS (node tests in `test_nodes.py`), 177 + 11 skipped without. Fake body, 60 s,
  domain 77, `use_orion:=false`: same angles, RULA and alerts as `v2g-run1`; REBA differs only in the
  two postures above.
- `summarize_bag.py` failed on `session_id` since 2026-12-21: it now reads the numeric fields only.
- Not tried: RealSense, a real person, the real arm. The message
  type of `ErgoRecord` changed: restart Orion-LD before using the DDS Enabler.

## Session id and session metrics (2026-12-21)

`ErgoData.session_id` (parameter of `ergodata_calculator`, launch argument `session_id`) and
[`validation/session_metrics.py`](../validation/session_metrics.py). Test: fake body,
`single_body:=true use_dds_enabler:=true out_of_view:=8.0 session_id:=e2e_s1`, switched to `e2e_s2`
with `ros2 param set` after 110 s. `register.py` added the `session_id` column to both existing
tables. `e2e_s1` (two cycles): 106.5 s, valid 88.3 s, out of view 18.2 s (about 9 s per exit: 8 s
away plus 1 s `body_min_age` on return), RULA >= 5 24.0 s, WARNING 12.0 s and CRITICAL 12.0 s:
exactly 2 x 6 s each, as the fixture's postures give. `etergodata` and `ergorecord_flat` give the
same numbers. `e2e_s2` starts at the second `e2e_s1` ends. Tests: 176 (core) + 5 (metrics).

## Grafana: only what is measured; tests and CI (2026-12-30)

- **The dashboard was empty in the browser.** The query of the *Body* menu (`ORDER BY max(time_index)`, since
  `ce3f7e6`) is refused by CrateDB, so `$body` was empty and so was every panel. The earlier "19/19
  panels with data" did not show it: `check_grafana_panels.py` put the entity in the queries itself. Fixed;
  the script now runs the menu's query too (it fails on the old dashboard).
- Angles, scores and alert are NULL in the queries when their validity flag is false: *Not measured* in the
  latest values, a gap in the lines. Before, the upright fallback was drawn as a good posture and an alert
  never sent was shown as a green OK.
- Seen in Chrome with the fake body (domain 77): values with `posture_from_tf` true; after setting it to
  false during the run, *Not measured* in the seven latest values, the lines stop, no OK.
- `fiware_ergo/test_fiware.py`: 10 tests without the stack. New workflow `.github/workflows/test.yml`.

## `arise_fiware` knows no project (2026-12-30)

Orion-LD reads its DDS topics from one file, at start, so Ergo's topic was written in `arise_fiware`. Now
each project hands its own to the stack's `dds-topics` command, which checks and joins them; Ergo's is
`fiware_ergo/dds-topics.json`. Only the domain (50) is still in both repositories, and `fiware_ergo/test_fiware.py`
compares it.

- Live, fake body on domain 77 and a second, invented project publishing a `String` on domain 50: both
  entities in Orion-LD; 330 rows of Ergo in 33 s, RULA up to 6. The second `register.py` finds the topics unchanged and
  does not restart Orion-LD; the second project asking for Ergo's topic is refused.
- `arise_fiware`'s `orion/test.sh`: 13 checks. `fiware_ergo/test_fiware.py`: 12 tests.
- Not tried: the real ARISE v2 as the second project.

The table went the same way: QuantumLeap's columns and its internal `doc.md_ets_metadata` are now known only
to the stack's `typed-table` command; `fiware_ergo/crate_tables.py` gives it the field types and keeps the view.

- `quantumleap/test.sh` (real CrateDB and QuantumLeap, throwaway): decimals kept after a first 0, new
  fields added with the history kept, integer columns reported, bad input refused.
- A new table made for Ergo has the same fields and types as the existing one; `ddstype`, which was
  listed by hand, is left to QuantumLeap, like any attribute it has not seen. Not run: DDS data into a
  new table (the live run used the existing one).
- Live, fake body: 345 rows, RULA up to 6, CRITICAL, `left_shoulder_angle` 63.434948823, all panels with data.

## Webcam, and the old sample at every start (2026-12-30)

- `./start.sh --webcam` with a person: one id for the whole run, about 9 samples/s in CrateDB, no gap over 1 s in
  the 52 s checked. No depth, so nothing is measured: trunk and neck are always 0. Grafana shows the estimates in grey.
- At every start Orion-LD notifies its last sample again and QuantumLeap stores it with the time of now: Grafana
  showed an old OK, and session `e2e_s2` lasted 773362 s. The view now leaves out what is stored 10 s
  or more after it was measured (real samples: up to 4 s): 4 rows of 12287, `e2e_s2` is 119.4 s.
