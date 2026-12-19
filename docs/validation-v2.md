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
