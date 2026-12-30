# Review tasks, mapped to ARISE v2

The review (December 2026) was written against v1, which is frozen at tag v1.0.1.
Each task below is rewritten for the v2 repositories (branch `arise-v2`), with what v2
already has. One task per branch, plan before changes, no push without asking.

Status without hardware: everything except #8 can be done and verified now
(fake_body_publisher, local FIWARE stack, local Ollama, FR3 in Gazebo). #4 and #5 still
need a final run on the real arm.

**State on 2026-12-30.** Done: #1, #3, #6, #7. Partly done: #0, #5. Open: #2, #4, #8, #9. The text of
each task is the original request: where it names `orion_bridge` or `etergodata`, they no longer exist
(the data go through `record_publisher` to `ergorecord_flat`).

Order: #7 → #1 → #6 → #3, #2 in parallel, then #4 → #5, then #0, #9; #8 when the FR3 is back.

---

## 0. CI on arise-v2 (arise_ergo_core, ros2_arise_v2 submodules)

**Done for arise_ergo_core** (pytest, Python 3.12) **and arise_ergo_v2** (FIWARE side, metrics, syntax). Open: the robot repos, `colcon test` in CI.

Read the repos first. arise_ergo_core has `.github/workflows/test.yml`, but it runs only on
`main`/`main_integration` with Python 3.10; v2 runs Jazzy/Python 3.12. The robot repos have no
CI. Add workflows that run on `arise-v2` and on pull requests: pytest of the ROS-free libs with
Python 3.12, and where practical `colcon test` in the Jazzy image. Propose the plan before
changing files.

## 1. Starter kit runnable from scratch (D4.6), in arise_ergo_v2

Read the repo first. Goal: a new user on a clean Ubuntu PC with Docker runs the full
ergonomic chain in test mode (`launch/fake_body_publisher.py`, no camera) by following the
README only.
- `start.sh` always runs `arise_ergo.launch.py`; add `./start.sh --test` that runs
  `arise_ergo_test.launch.py`, and make `stop.sh` stop both.
- Rewrite the README Quick start as numbered steps: prerequisites with versions, clone with
  `--recursive`, clone `arise_fiware` next to it, `.env`, build, run, expected output (topics
  under `/humans/bodies/<id>/`, Grafana at localhost:3000, how to see an alert).
- **Done**: `validation/smoke_test.sh`: checks that `ergo_data`, `rula_score` and `ergo_alert`
  publish within 60 s, exits 0/1.
**Done 2026-12-30**: README Quick start in steps, `arise_fiware` as a submodule.
Depends on #7 (a fake posture that reaches CRITICAL). Propose the plan before changing files.

## 2. Intent recognition benchmark, in arise_llm_app

Read arise_llm_app first. In v2 the intents are the ROS4HRI skills declared in
`arise_arm_interfaces/package.xml` (9 skills: gripper, pick_object, save_pose, execute_tasks,
clear_poses, relock_marker, save_gripper, teach_mode, stop) plus `system_status` and `none`.
Rules (`intent_classifier.py`) only handle stop, negation, confirmation and structured JSON;
everything else goes to Ollama (`ollama_client.ask_ollama`).
- A CSV test set of at least 100 sentences in English and Italian, with expected skill and
  parameters, including typos, paraphrases and sentences that must be rejected (`none`).
- A script that follows `skill_impl`'s order (rules, then `ask_ollama`, then field checks)
  without a robot, and reports: accuracy per skill, confusion matrix, share handled by rules
  vs LLM, latency (median, 95th percentile), and the model used.
- Results to CSV plus a short Markdown report.
Propose the plan before changing files.

## 3. Session metrics for operator tests, in arise_ergo_core + arise_ergo_v2

**Done 2026-12-21**: `session_id` and `validation/session_metrics.py` (README, section 7).

Read both first. Per test session I need: share of **time** with RULA >= 5 (time-weighted,
not row count as in the current Grafana panel), time in each alert level, session duration.
- Add a `session_id` set at start (parameter or service), carried in `ErgoData` /
  `ErgoRecord` and in the NGSI-LD entity. `orion_bridge.FIELDS` is a fixed float list, so it
  needs to handle a string; `fiware_ergo/crate_tables.py` derives columns from the .msg files.
- A script `validation/session_metrics.py` that queries CrateDB (`etergodata`, and
  `etergorecord`/`ergorecord_flat` when the DDS path is used) for one session and writes a
  CSV and a summary table. Exclude invalid samples (#6).
Propose the plan before changing files.

## 4. Pause/resume the robot, in arise_arm_controller

Read the repo first. `ik_trajectory_node` already has `speed_scale` in (0, 1], applied to the
next move (including task_executor replay), and `/stop_sequence` aborts the sequence. Missing:
pause/resume in task_executor (pause cancels the current move and holds the sequence; resume
continues from the interrupted step). Add both to `validate_pipeline` and make its defaults
FR3 (they are UR10e today). Verify on FR3 in Gazebo. Propose the plan before changing files.

## 5. Ergonomic alert → robot, refinements, in arise_ergo_core

Already in v2: `ergo_robot_reaction_node` (WARNING → `speed_scale` 0.5, CRITICAL →
`/stop_sequence`, notices on `/operator_notice`, shown in arise_operator_web). Remaining:
- thresholds and reactions in a YAML file;
- CRITICAL → pause instead of stop (after #4);
- **done**: a body lost while CRITICAL must not read as OK and restore full speed (`alert_lib.WorstLevel`);
- an integration test with fake_body_publisher, and a way to start the node from the test
  launch.
Propose the plan before changing files.

## 6. Missing measures, in arise_ergo_core

**Done**: flags on 2026-12-21; alerts and dashboard follow them since 2026-12-30.

Today a NaN measured angle is held 2 s (`posture_lib.MEASURE_HOLD`), then the calculator
silently falls back to the tf/URDF value (trunk and neck upright), so invalid samples look
valid and low-risk. When the body is lost, publishing just stops.
Add validity flags in `ErgoData` (per angle group) and in the NGSI-LD entity, mark the
operator as out of view when the body is lost, and make scores, dashboard and #3 exclude
invalid samples. Update unit tests. Propose the plan before changing files.

## 7. Consistent CRITICAL threshold, in arise_ergo_core + arise_ergo_v2

**Done 2026-12-21**: 5 and 6, only in `alert_lib`; test mode reaches CRITICAL.

`ergo_alert_node` defaults `critical_threshold` to 7, `arise_ergo.launch.py` sets 6, the
test launch sets nothing (so 7), and the two READMEs disagree. Make 6 the default in one
place, remove the override, document why in the README, add a test. Also add a
`fake_body_publisher` posture that reaches RULA >= 6, so test mode shows CRITICAL.

## 8. FR3 hand-eye verification (needs the real FR3)

Mostly there: `capture_hand_eye` + `evaluate_hand_eye` (spread, RMS, 5 mm pass/fail), and
`auto_calibrator` in arise_handeye. Missing: an independent check that drives the arm through
N poses (reuse `pose_planner`) and reports mean and max distance in mm. Last real result was
23 / 14.5 / 19.4 mm, so the FR3 needs recalibration first.

## 9. Wrist score, design note only, in arise_ergo_core

Wrist angle is fixed at 0 and twist at 1 (RULA and REBA). MediaPipe 0.10.35 is already in
the image. Write a short design note: inputs (Hands landmarks), accuracy limits, impact on
the 10 Hz rate.
