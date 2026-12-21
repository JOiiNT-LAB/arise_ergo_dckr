#!/usr/bin/env python3
"""Ergonomic metrics of one test session, from CrateDB.

    python3 validation/session_metrics.py --list
    python3 validation/session_metrics.py <session_id> [--out metrics.csv]
        [--source etergodata|ergorecord_flat] [--tenant arise_ergo]
        [--crate http://localhost:4200] [--threshold 5] [--max-gap 0.5]

A session is the set of samples whose `session_id` is the given one (ergodata_calculator's
parameter: ./start.sh session_id:=op1_task1, or ros2 param set /ergodata_calculator
session_id op1_task1 while it runs). For each person (entity) of the session it prints and
writes to CSV:

  * duration: first to last sample;
  * time valid / invalid / out of view: a sample is valid when it is in view and every
    validity flag is true (ErgoData.*_valid); invalid when in view but some angle is the
    upright fallback; out of view when in_view is false, plus every gap without samples;
  * time and share of the valid time with RULA >= threshold (default 5, ergo_alert's
    WARNING);
  * valid time at each alert level (OK, WARNING, CRITICAL);
  * mean and max RULA over the valid samples.

Times are weighted by the time between samples (time_index), not by the number of rows: a
sample lasts until the next one, at most --max-gap seconds; the rest of a longer gap counts
as out of view. Rows written before the validity flags existed (flags NULL) count as valid.
Source: etergodata (orion_bridge, default) or ergorecord_flat (DDS Enabler). Python
standard library only.
"""

import argparse
import csv
import datetime
import json
import statistics
import sys
import urllib.request

FLAGS = ("trunk_valid", "neck_valid", "left_arm_valid", "right_arm_valid")
COLUMNS = ("entity_id", "time_index", "rula_full", "alert_level", "in_view") + FLAGS
LEVELS = {0: "ok", 1: "warning", 2: "critical"}
FIELDS = ["session_id", "entity_id", "start", "end", "samples", "duration_s", "valid_s",
          "invalid_s", "out_of_view_s", "valid_pct", "rula_ge_threshold_s",
          "rula_ge_threshold_pct", "alert_ok_s", "alert_warning_s", "alert_critical_s",
          "rula_mean", "rula_max"]


def is_valid(row):
    return all(row.get(f) is not False for f in FLAGS)


def compute(rows, threshold=5, max_gap=0.5):
    """Metrics of one entity. rows: dicts with COLUMNS, time_index in ms, sorted by time."""
    times = [r["time_index"] / 1000.0 for r in rows]
    steps = [b - a for a, b in zip(times, times[1:])]
    nominal = min(statistics.median(steps), max_gap) if steps else 0.1
    m = dict.fromkeys(["valid_s", "invalid_s", "out_of_view_s", "rula_ge_threshold_s",
                       "alert_ok_s", "alert_warning_s", "alert_critical_s"], 0.0)
    rulas = []
    for i, row in enumerate(rows):
        step = steps[i] if i < len(steps) else nominal
        covered = min(step, max_gap)
        m["out_of_view_s"] += step - covered
        if row.get("in_view") is False:
            m["out_of_view_s"] += covered
        elif not is_valid(row):
            m["invalid_s"] += covered
        else:
            m["valid_s"] += covered
            rula = row.get("rula_full")
            if rula is not None:
                rulas.append(rula)
                if rula >= threshold:
                    m["rula_ge_threshold_s"] += covered
            level = LEVELS.get(row.get("alert_level"))
            if level:
                m[f"alert_{level}_s"] += covered
    duration = times[-1] - times[0] + nominal if rows else 0.0
    m.update(
        samples=len(rows),
        duration_s=duration,
        valid_pct=100.0 * m["valid_s"] / duration if duration else 0.0,
        rula_ge_threshold_pct=100.0 * m["rula_ge_threshold_s"] / m["valid_s"]
        if m["valid_s"] else 0.0,
        rula_mean=statistics.fmean(rulas) if rulas else None,
        rula_max=max(rulas) if rulas else None,
        start=iso(times[0]) if rows else "",
        end=iso(times[-1]) if rows else "",
    )
    return m


def iso(seconds):
    return datetime.datetime.fromtimestamp(seconds).isoformat(timespec="seconds")


def sql(crate, stmt, args=()):
    req = urllib.request.Request(
        f"{crate}/_sql", data=json.dumps({"stmt": stmt, "args": list(args)}).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            answer = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"CrateDB: HTTP {e.code} {e.read().decode()[:300]}")
    except OSError as e:
        sys.exit(f"CrateDB not reachable at {crate}: {e}")
    return [dict(zip(answer["cols"], row)) for row in answer["rows"]]


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("session_id", nargs="?")
    p.add_argument("--list", action="store_true", help="list the sessions and exit")
    p.add_argument("--source", default="etergodata", choices=["etergodata", "ergorecord_flat"])
    p.add_argument("--tenant", default="arise_ergo")
    p.add_argument("--crate", default="http://localhost:4200")
    p.add_argument("--threshold", type=int, default=5)
    p.add_argument("--max-gap", type=float, default=0.5)
    p.add_argument("--out", help="CSV file (default: <session_id>_metrics.csv)")
    a = p.parse_args()
    table = f'"mt{a.tenant}"."{a.source}"' if a.tenant else f'"doc"."{a.source}"'

    if a.list or not a.session_id:
        for r in sql(crate=a.crate, stmt=f"SELECT session_id, count(*) AS samples, "
                     f"min(time_index) AS first_t, max(time_index) AS last_t FROM {table} "
                     f"WHERE session_id IS NOT NULL AND session_id <> '' "
                     f"GROUP BY session_id ORDER BY first_t"):
            print(f"{r['session_id']:30} {r['samples']:7} samples  "
                  f"{iso(r['first_t'] / 1000)} .. {iso(r['last_t'] / 1000)}")
        return 0

    rows = sql(a.crate, f"SELECT {', '.join(COLUMNS)} FROM {table} WHERE session_id = ? "
                        f"ORDER BY entity_id, time_index", [a.session_id])
    if not rows:
        sys.exit(f"No samples of session '{a.session_id}' in {table} (--list shows them)")
    results = []
    for entity in dict.fromkeys(r["entity_id"] for r in rows):
        m = compute([r for r in rows if r["entity_id"] == entity], a.threshold, a.max_gap)
        results.append(dict(m, session_id=a.session_id, entity_id=entity))

    out = a.out or f"{a.session_id}_metrics.csv"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for m in results:
            w.writerow({k: round(v, 2) if isinstance(v, float) else v
                        for k, v in m.items() if k in FIELDS})

    for m in results:
        print(f"Session {a.session_id}, {m['entity_id']} ({a.source})")
        print(f"  {m['start']} .. {m['end']}, {m['samples']} samples")
        rows_out = [
            ("Duration", m["duration_s"], None),
            ("Valid (measured, in view)", m["valid_s"], m["valid_pct"]),
            ("Invalid (angle not measured)", m["invalid_s"], None),
            ("Out of view", m["out_of_view_s"], None),
            (f"RULA >= {a.threshold} (share of valid)", m["rula_ge_threshold_s"],
             m["rula_ge_threshold_pct"]),
            ("Alert OK", m["alert_ok_s"], None),
            ("Alert WARNING", m["alert_warning_s"], None),
            ("Alert CRITICAL", m["alert_critical_s"], None),
        ]
        for name, seconds, pct in rows_out:
            print(f"  {name:34} {seconds:8.1f} s" + (f"  {pct:5.1f} %" if pct is not None else ""))
        if m["rula_mean"] is not None:
            print(f"  {'RULA mean / max':34} {m['rula_mean']:8.2f}    / {m['rula_max']}")
    print(f"Written {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
