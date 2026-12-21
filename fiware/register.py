#!/usr/bin/env python3
"""Register ARISE Ergo's subscriptions and dashboards in the shared arise_fiware stack.

    python3 fiware/register.py [--tenant T] [--orion URL] [--crate URL] [--grafana URL]

The subscription files carry the tenant in receiverInfo (fiware-service) and the
dashboards read the CrateDB schema mt<tenant>: change them together with --tenant.

Idempotent, run at every start:
  * the CrateDB tables of the tenant are created, typed from the message files, before
    QuantumLeap would create them with integer angles (see crate_tables.py); an existing
    table with integer angles is reported, and one created before a message field was
    added gets the new column (history kept);
  * each fiware/subscriptions/*.json is created in Orion-LD in the tenant, each
    fiware/subscriptions/dds/*.json in the default tenant (the DDS Enabler has no tenant:
    its entities are there, and QuantumLeap still gets fiware-service from receiverInfo);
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
import sys
import time
import urllib.error
import urllib.request

import crate_tables

HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXT = ["https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context.jsonld"]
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


def register_tables(crate, tenant):
    try:
        sql(crate, 'CREATE TABLE IF NOT EXISTS "doc"."md_ets_metadata" '
                   '("table_name" TEXT PRIMARY KEY, "entity_attrs" OBJECT(DYNAMIC))')
        for table, (columns, attrs) in crate_tables.tables(tenant).items():
            schema_name, name = (part.strip('"') for part in table.split("."))
            types = dict(sql(crate, "SELECT column_name, data_type FROM "
                                    "information_schema.columns WHERE table_schema = ? "
                                    "AND table_name = ?", [schema_name, name]))
            if not types:
                sql(crate, crate_tables.create_table(table, columns))
                # A row left by a dropped table would hide our columns from QuantumLeap.
                sql(crate, 'DELETE FROM "doc"."md_ets_metadata" WHERE table_name = ?',
                    [table])
                sql(crate, 'INSERT INTO "doc"."md_ets_metadata" (table_name, entity_attrs) '
                           'VALUES (?, ?)', [table, attrs])
                sql(crate, 'REFRESH TABLE "doc"."md_ets_metadata"')
                print(f"table {table}: created")
            else:
                wrong = [c for c, t, n, _ in crate_tables.flat_columns()
                         if n == "Number" and types.get(c, "double precision") != "double precision"]
                if wrong:
                    print(f"table {table}: {len(wrong)} angle columns are not decimal "
                          f"(e.g. {wrong[0]} is {types[wrong[0]]}): values are truncated. "
                          f"Drop the table to recreate it (its history is lost)", file=sys.stderr)
                else:
                    print(f"table {table}: exists")
                add_missing_columns(crate, table, types, attrs)
        sql(crate, crate_tables.flat_view(tenant))
        return True
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return False


def add_missing_columns(crate, table, types, attrs):
    """Adds to an existing table the columns of message fields added since it was
    created (e.g. the ErgoData validity flags), so its history is kept. QuantumLeap
    reads the columns from its metadata row: the new flat ones are added there too."""
    missing = [(c, t) for c, t in crate_tables.leaf_columns(table) if c not in types]
    for column, ctype in missing:
        sql(crate, crate_tables.add_column(table, column, ctype))
    flat = [c for c, _ in missing if "[" not in c]
    if flat:
        rows = sql(crate, 'SELECT entity_attrs FROM "doc"."md_ets_metadata" '
                          'WHERE table_name = ?', [table])
        merged = dict(rows[0][0] if rows else {}, **{c: attrs[c] for c in flat})
        sql(crate, 'DELETE FROM "doc"."md_ets_metadata" WHERE table_name = ?', [table])
        sql(crate, 'INSERT INTO "doc"."md_ets_metadata" (table_name, entity_attrs) '
                   'VALUES (?, ?)', [table, merged])
        sql(crate, 'REFRESH TABLE "doc"."md_ets_metadata"')
    if missing:
        print(f"table {table}: added {len(missing)} columns ({', '.join(c for c, _ in missing)})")


def register_subscriptions(orion, tenant):
    ok = True
    for pattern, sub_tenant in (("*.json", tenant), ("dds/*.json", "")):
        ok &= register_subscription_files(orion, sub_tenant, pattern)
    return ok


def register_subscription_files(orion, tenant, pattern):
    headers = {"Content-Type": "application/ld+json", "Accept": "application/json"}
    if tenant:
        headers["NGSILD-Tenant"] = tenant
    ok = True
    for path in sorted(glob.glob(os.path.join(HERE, "subscriptions", pattern))):
        sub = json.load(open(path))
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
        dash = json.load(open(path))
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
    p.add_argument("--tenant", default=os.environ.get("ERGO_TENANT", "arise_ergo"),
                   help="NGSI-LD tenant, as orion_bridge's (default arise_ergo; '' = Orion's "
                        "default tenant)")
    p.add_argument("--wait", type=int, default=60, help="seconds to wait for the stack")
    args = p.parse_args()
    auth = os.environ.get("GRAFANA_AUTH", "admin:admin")

    # Tables before subscriptions: the first notification would create them.
    ok = wait("CrateDB", args.crate, args.wait) and register_tables(args.crate, args.tenant)
    ok = wait("Orion-LD", f"{args.orion}/version", args.wait) and \
        register_subscriptions(args.orion, args.tenant) and ok
    ok = wait("Grafana", f"{args.grafana}/api/health", args.wait) and \
        register_dashboards(args.grafana, auth) and ok
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
