#!/usr/bin/env python3
"""Register ARISE Ergo's DDS topics, table, subscriptions and dashboards in the arise_fiware stack.

    python3 fiware/register.py [--orion URL] [--crate URL] [--grafana URL]

Idempotent, run at every start:
  * the CrateDB table is created, typed from the message files, before QuantumLeap
    would create it with integer angles (see crate_tables.py); an existing
    table with integer angles is reported, and one created before a message field was
    added gets the new column (history kept);
  * fiware/dds-topics.json (DDS topic -> entity) is handed to the stack's `dds-topics` command;
    Orion-LD reads the topics at start only, so it is restarted when they changed;
  * each fiware/subscriptions/*.json is created in Orion-LD, in the default tenant (the DDS
    Enabler has no tenant: its entities are there; QuantumLeap gets the project's
    fiware-service, i.e. the CrateDB schema, from receiverInfo);
    if a subscription already exists and Orion paused it (3 failed notifications, e.g.
    while QuantumLeap was down) it is resumed;
  * each fiware/dashboards/*.json is written to Grafana (folder "ARISE Ergo"),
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
PROJECT = "arise_ergo"  # name of this project in the stack
ORION_CONTAINER = "fiware_orion"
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


def sql(crate, stmt, args=None):
    status, answer = http("POST", f"{crate}/_sql", {"stmt": stmt, "args": args or []},
                          {"Content-Type": "application/json"})
    if status != 200:
        raise RuntimeError(f"CrateDB: HTTP {status} {answer} for {stmt[:80]}")
    return answer["rows"]


def register_table(crate):
    table = f'"{crate_tables.SCHEMA}"."{crate_tables.TABLE}"'
    try:
        sql(crate, 'CREATE TABLE IF NOT EXISTS "doc"."md_ets_metadata" '
                   '("table_name" TEXT PRIMARY KEY, "entity_attrs" OBJECT(DYNAMIC))')
        types = dict(sql(crate, "SELECT column_name, data_type FROM information_schema.columns "
                                "WHERE table_schema = ? AND table_name = ?",
                         [crate_tables.SCHEMA, crate_tables.TABLE]))
        if not types:
            sql(crate, crate_tables.create_table())
            # A row left by a dropped table would hide our columns from QuantumLeap.
            sql(crate, 'DELETE FROM "doc"."md_ets_metadata" WHERE table_name = ?', [table])
            sql(crate, 'INSERT INTO "doc"."md_ets_metadata" (table_name, entity_attrs) '
                       'VALUES (?, ?)', [table, crate_tables.QL_ATTRS])
            sql(crate, 'REFRESH TABLE "doc"."md_ets_metadata"')
            print(f"table {table}: created")
        else:
            print(f"table {table}: exists")
            check_columns(crate, table, types)
        sql(crate, crate_tables.flat_view())
        return True
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return False


def check_columns(crate, table, types):
    """Reports the angles of an existing table that are not decimal, and adds the columns
    of the message fields added since it was created, so its history is kept."""
    leaves = crate_tables.leaf_columns()
    wrong = [c for c, t in leaves
             if t == "DOUBLE PRECISION" and types.get(c, "double precision") != "double precision"]
    if wrong:
        print(f"table {table}: {len(wrong)} angle columns are not decimal "
              f"(e.g. {wrong[0]} is {types[wrong[0]]}): values are truncated. "
              f"Drop the table to recreate it (its history is lost)", file=sys.stderr)
    missing = [(c, t) for c, t in leaves if c not in types]
    for column, ctype in missing:
        sql(crate, crate_tables.add_column(column, ctype))
    if missing:
        print(f"table {table}: added {len(missing)} columns ({', '.join(c for c, _ in missing)})")


def register_dds_topics():
    with open(os.path.join(HERE, "dds-topics.json")) as f:
        topics = f.read()
    try:
        done = subprocess.run(["docker", "exec", "-i", ORION_CONTAINER, "dds-topics", PROJECT],
                              input=topics, capture_output=True, text=True, check=True)
        print(f"DDS topics: {done.stdout.strip()}")
        if done.stdout.strip() == "changed":
            subprocess.run(["docker", "restart", ORION_CONTAINER], capture_output=True, text=True,
                           check=True)
            print("Orion-LD restarted to read them")
        return True
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"DDS topics not registered: {(getattr(e, 'stderr', '') or str(e)).strip()}\n"
              f"(an arise_fiware older than its dds-topics command? update it, then "
              f"`docker compose up -d --build` there)", file=sys.stderr)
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
