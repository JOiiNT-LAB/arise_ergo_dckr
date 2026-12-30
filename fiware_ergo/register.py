#!/usr/bin/env python3
"""Register ARISE Ergo's DDS topics, table, subscriptions and dashboards in the arise_fiware stack.

    python3 fiware_ergo/register.py [--orion URL] [--crate URL] [--grafana URL]

Idempotent, run at every start:
  * the CrateDB table is asked of the stack's `typed-table` command, typed from the message files
    (crate_tables.py), before QuantumLeap would create it with integer angles; a message field
    added later becomes a new column (history kept). The view on it is ours;
  * fiware_ergo/dds-topics.json (DDS topic -> entity) is handed to the stack's `dds-topics` command;
    Orion-LD reads the topics at start only, so it is restarted when they changed;
  * each fiware_ergo/subscriptions/*.json is created in Orion-LD, in the default tenant (the DDS
    Enabler has no tenant: its entities are there; QuantumLeap gets the project's
    fiware-service, i.e. the CrateDB schema, from receiverInfo);
    if a subscription already exists and Orion paused it (3 failed notifications, e.g.
    while QuantumLeap was down) it is resumed;
  * each fiware_ergo/dashboards/*.json is written to Grafana (folder "ARISE Ergo"),
    overwriting the previous copy.
Grafana credentials: GRAFANA_AUTH=user:password (default admin:admin).
Python standard library only.
"""

import argparse
import base64
import glob
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import crate_tables

HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXT = ["https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context.jsonld"]
PROJECT = crate_tables.TENANT  # name of this project in the stack
ORION_CONTAINER = "fiware_orion"
QUANTUMLEAP_CONTAINER = "fiware_quantumleap"
FOLDER = {"uid": "arise-ergo", "title": "ARISE Ergo"}


def http(method, url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            text = r.read().decode()
            return r.status, json.loads(text) if text else None
    except urllib.error.HTTPError as e:
        text = e.read().decode()
        try:
            return e.code, json.loads(text)
        except ValueError:
            return e.code, text


def wait(name, url, seconds):
    for _ in range(seconds):
        try:
            urllib.request.urlopen(url, timeout=2)
            return True
        except Exception:
            time.sleep(1)
    print(f"{name} not reachable at {url}: is arise_fiware running?", file=sys.stderr)
    return False


def sql(crate, stmt):
    status, answer = http("POST", f"{crate}/_sql", {"stmt": stmt},
                          {"Content-Type": "application/json"})
    if status != 200:
        raise RuntimeError(f"CrateDB: HTTP {status} {answer} for {stmt[:80]}")


def docker(*command, stdin=None):
    """Output of a docker command. RuntimeError if it fails."""
    try:
        done = subprocess.run(["docker", *command], input=stdin, capture_output=True, text=True,
                              check=True)
    except (OSError, subprocess.CalledProcessError) as e:
        raise RuntimeError(f"docker {' '.join(command)}: "
                           f"{(getattr(e, 'stderr', '') or str(e)).strip()}\n"
                           f"(an arise_fiware older than this command? update it, then "
                           f"`docker compose up -d --build` there)") from e
    if done.stderr:
        print(done.stderr.strip(), file=sys.stderr)
    return done.stdout.strip()


def register_table(crate):
    try:
        print(docker("exec", "-i", QUANTUMLEAP_CONTAINER, "typed-table",
                     stdin=json.dumps(crate_tables.table())))
        sql(crate, crate_tables.flat_view())
        return True
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return False


def register_dds_topics():
    with open(os.path.join(HERE, "dds-topics.json")) as f:
        topics = f.read()
    try:
        done = docker("exec", "-i", ORION_CONTAINER, "dds-topics", PROJECT, stdin=topics)
        print(f"DDS topics: {done}")
        if done == "changed":
            docker("restart", ORION_CONTAINER)
            print("Orion-LD restarted to read them")
        return True
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return False


def register_subscriptions(orion):
    headers = {"Content-Type": "application/ld+json", "Accept": "application/json"}
    ok = True
    for path in sorted(glob.glob(os.path.join(HERE, "subscriptions", "*.json"))):
        with open(path) as f:
            sub = json.load(f)
        status, _ = http("POST", f"{orion}/ngsi-ld/v1/subscriptions", sub, headers)
        if status == 201:
            print(f"subscription {sub['id']}: created")
        elif status == 409:
            _, current = http("GET", f"{orion}/ngsi-ld/v1/subscriptions/{sub['id']}",
                              headers=headers)
            if isinstance(current, dict) and current.get("isActive") is False:
                status, _ = http("PATCH", f"{orion}/ngsi-ld/v1/subscriptions/{sub['id']}",
                                 {"isActive": True, "@context": CONTEXT}, headers)
                print(f"subscription {sub['id']}: was paused, resume -> HTTP {status}")
                ok &= status == 204
            else:
                print(f"subscription {sub['id']}: already active")
        else:
            print(f"subscription {sub['id']}: HTTP {status}", file=sys.stderr)
            ok = False
    return ok


def register_dashboards(grafana, auth):
    headers = {"Content-Type": "application/json",
               "Authorization": "Basic " + base64.b64encode(auth.encode()).decode()}
    status, _ = http("GET", f"{grafana}/api/folders/{FOLDER['uid']}", headers=headers)
    if status == 404:
        status, _ = http("POST", f"{grafana}/api/folders", FOLDER, headers)
    if status not in (200, 201):
        print(f"Grafana folder: HTTP {status}", file=sys.stderr)
        return False
    ok = True
    for path in sorted(glob.glob(os.path.join(HERE, "dashboards", "*.json"))):
        with open(path) as f:
            dash = json.load(f)
        dash["id"] = None
        status, answer = http("POST", f"{grafana}/api/dashboards/db",
                              {"dashboard": dash, "folderUid": FOLDER["uid"], "overwrite": True},
                              headers)
        if status == 200:
            print(f"dashboard {dash['title']}: {grafana}{answer['url']}")
        else:
            print(f"dashboard {dash['title']}: HTTP {status} {answer}", file=sys.stderr)
            ok = False
    return ok


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--orion", default="http://127.0.0.1:1026")
    p.add_argument("--crate", default="http://127.0.0.1:4200")
    p.add_argument("--grafana", default="http://127.0.0.1:3000")
    p.add_argument("--wait", type=int, default=60, help="seconds to wait for the stack")
    args = p.parse_args()
    auth = os.environ.get("GRAFANA_AUTH", "admin:admin")

    # Table before subscription: the first notification would create it.
    ok = wait("CrateDB", args.crate, args.wait) and register_table(args.crate)
    ok = wait("Orion-LD", f"{args.orion}/version", args.wait) and register_dds_topics() and ok
    ok = wait("Orion-LD", f"{args.orion}/version", args.wait) and \
        register_subscriptions(args.orion) and ok
    ok = wait("Grafana", f"{args.grafana}/api/health", args.wait) and \
        register_dashboards(args.grafana, auth) and ok
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
