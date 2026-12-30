<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/ARISE_logo-dark_mode.png">
    <source media="(prefers-color-scheme: light)" srcset="images/ARISE_logo-light_mode.png">
    <img alt="ARISE logo" src="images/ARISE_logo-light_mode.png" width="400">
  </picture>
</p>

<h1 align="center">ARISE Ergo</h1>

ARISE Ergo watches a person with a depth camera, measures their posture and scores the ergonomic risk
(RULA and REBA) in real time. It warns when the posture is bad, can slow down or stop a robot, and keeps the
history in a Grafana dashboard. It runs on ROS 2 Jazzy, in Docker, and follows
[ROS4HRI](https://www.ros.org/reps/rep-0155.html).

```
camera ─► body detection ─► joint angles ─► RULA / REBA ─► alert ─► robot (optional)
                                 └──────────────┴────────────┴────► FIWARE ─► Grafana
```

> This is v2, branch `arise-v2`. v1 (ROS 2 Humble) is tag `v1.0.1`.
> v2 has not been tried yet with a RealSense and a real person: do that before relying on its scores.

## Quick start

You need Linux (tried on Ubuntu), Git, Python 3, about 15 GB free and
[Docker with the Compose plugin](https://docs.docker.com/engine/install/), usable without `sudo`.

1. **Download**

   ```bash
   git clone -b arise-v2 --recurse-submodules https://github.com/JOiiNT-LAB/arise_ergo_dckr.git arise_ergo_v2
   cd arise_ergo_v2
   ```

2. **Try it without a camera**, with a synthetic person. The first time it builds the images: several minutes.

   ```bash
   ./start.sh --test
   ```

3. **Look at the dashboard**: it opens by itself, or go to <http://localhost:3000> (`admin` / `admin`, folder
   *ARISE Ergo*). Every 42 s the alert goes OK → Warning → Critical → OK.

4. **Use the camera**: press Ctrl+C, connect an Intel RealSense, then

   ```bash
   ./start.sh
   ```

   The first time, stand still and upright for 2 s, facing the camera, with hips, shoulders and face in view: this
   is the reference posture. Take it again whenever [the camera moves](docs/reference.md#reference-posture).

5. **Stop** (the data are kept)

   ```bash
   ./stop.sh
   docker compose -f components/arise_fiware/docker-compose.yml stop
   ```

## Which camera

| Start with | Trunk, neck and arms | Good for |
|---|---|---|
| `./start.sh` (RealSense) | measured | assessing a person |
| `./start.sh --webcam` | estimated: a webcam has no depth | a demo |
| `./start.sh --test` (no camera) | exact, synthetic person | trying the software |

Wrists, trunk twist, raised shoulders and carried loads are not measured with any camera.

## Options

Add them to `start.sh`, for example `./start.sh use_rviz:=false session_id:=op1_task1`.

| Option | Default | What it does |
|---|---|---|
| `use_rviz` | `true` | `false` on a PC without a screen |
| `session_id` | empty | names the test session, see [below](#test-sessions) |
| `single_body` | `true` | follows one person, the nearest. `false`: everybody, but nothing goes to FIWARE |
| `use_orion` | `true` | `false`: nothing goes to FIWARE |
| `use_robot_reaction` | `false` | Warning slows the robot, Critical stops it ([details](docs/reference.md#robot-reaction)) |
| `use_llm` | `false` | a local LLM explains each alert ([details](docs/reference.md#llm-advisor)) |

The others are in the [reference](docs/reference.md#launch-arguments).

## Reading the dashboard

- **Alert**: Warning from RULA 5, Critical from RULA 6.
- **Colours** are measured values. **Grey**, *~3 estimated*, means that something is not measured: the real score can
  be higher.
- ***Not measured*** is shown instead of a false OK. A Warning or a Critical stays on.

## Test sessions

Give each run a name, then get its numbers: duration, time at RULA >= 5, time at each alert level.

```bash
./start.sh session_id:=op1_task1
python3 validation/session_metrics.py --list
python3 validation/session_metrics.py op1_task1      # table + op1_task1_metrics.csv
```

Only measured samples count ([details](docs/reference.md#session-metrics)).

## If something goes wrong

| Problem | What to do |
|---|---|
| A port is busy (1026, 3000, 4200, 5432, 8668, 27017) | stop the other FIWARE stack; if it is `arise_fiware`, it is shared and used as it is |
| `No RealSense devices were found!` | the camera was connected after the start: `./stop.sh && ./start.sh` |
| RViz does not open | add `use_rviz:=false`, or start from a desktop session |
| Is anything arriving? | with `--test` running, `validation/smoke_test.sh` must print three `OK` |
| Everything is *Not measured* | webcam, or hips, shoulders or face out of view |
| After `git pull` | `git submodule update --init`, then `docker compose -f components/arise_fiware/docker-compose.yml up -d --build` |

## What is inside

| Folder | Content |
|---|---|
| [`components/arise_ergo_core`](https://github.com/JOiiNT-LAB/arise_ergo_core) | the ergonomic nodes and their messages |
| [`components/arise_fiware`](https://github.com/JOiiNT-LAB/arise_fiware) | the FIWARE stack (Orion-LD, QuantumLeap, CrateDB, Grafana), the same for every ARISE project |
| `components/hri_body_detect`, `libhri`, `hri_rviz` | [ROS4HRI](https://github.com/ros4hri) packages, unchanged |
| [`fiware_ergo/`](fiware_ergo/) | what this project registers in the FIWARE stack: DDS topic, table, subscription, dashboard |
| [`launch/`](launch/) | launch files and the synthetic person |
| [`validation/`](validation/) | session metrics and checks |

The first two can be used on their own.

## More

- [Reference](docs/reference.md): how the posture is measured, topics, FIWARE, manual build, tests
- [What was checked on v2](docs/validation-v2.md), against [v1](docs/validation-v1-baseline.md)
- [State and next steps](docs/PIANO-v2.md) (in Italian)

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
