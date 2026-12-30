# Review tasks, mapped to ARISE v2

The review (December 2026) was written against v1, which is frozen at tag v1.0.1.
Each task below is rewritten for the v2 repositories (branch `arise-v2`), with what v2
already has. One task per branch, plan before changes, no push without asking.

Status without hardware: everything except #8 can be done and verified now
(fake_body_publisher, local FIWARE stack, local Ollama, FR3 in Gazebo). #4 and #5 still
need a final run on the real arm.

**State on 2026-12-30.** Done: #1, #3, #6, #7. Partly done: #0, #5. Open: #2, #4, #8, #9. The tasks
done are cut down to what there is now.

Order of the open ones: #2 and #4 in parallel, #4 → #5, then #0, #9; #8 when the FR3 is back.

---

## 0. CI on arise-v2 (arise_ergo_core, ros2_arise_v2 submodules)

**Done** for arise_ergo_core (pytest, Python 3.12) and arise_ergo_v2 (FIWARE side, metrics, syntax), on
`arise-v2` and on pull requests.

Open: the robot repos, which have no CI, and where practical `colcon test` in the Jazzy image. Read the
repos first and propose the plan before changing files.

## 1. Starter kit runnable from scratch (D4.6), in arise_ergo_v2

**Done 2026-12-30.** `./start.sh --test` runs the whole chain without a camera, `validation/smoke_test.sh`
checks it, the README has a Quick start in steps, and `arise_fiware` comes with the clone. Not tried on a clean PC.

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

**Done 2026-12-21**: `session_id` and `validation/session_metrics.py` (README, *Test sessions*).

It gives the share of time (not of rows) with RULA >= 5, the time at each alert level and the duration, and leaves
the invalid samples out.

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

`ErgoData` and `RULAScore` say what was measured; a lost person is marked out of view; metrics and dashboard
leave out what is not measured (Grafana draws the estimates in grey), and an alert is never lowered by it.

## 7. Consistent CRITICAL threshold, in arise_ergo_core + arise_ergo_v2

**Done 2026-12-21**: 5 and 6, only in `alert_lib`; test mode reaches CRITICAL.

## 8. FR3 hand-eye verification (needs the real FR3)

Mostly there: `capture_hand_eye` + `evaluate_hand_eye` (spread, RMS, 5 mm pass/fail), and
`auto_calibrator` in arise_handeye. Missing: an independent check that drives the arm through
N poses (reuse `pose_planner`) and reports mean and max distance in mm. Last real result was
23 / 14.5 / 19.4 mm, so the FR3 needs recalibration first.

## 9. Wrist score, design note only, in arise_ergo_core

Wrist angle is fixed at 0 and twist at 1 (RULA and REBA). MediaPipe 0.10.35 is already in
the image. Write a short design note: inputs (Hands landmarks), accuracy limits, impact on
the 10 Hz rate.
