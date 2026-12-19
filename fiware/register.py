#!/usr/bin/env python3
"""Register ARISE Ergo's subscriptions and dashboards in the shared arise_fiware stack.

    python3 fiware/register.py [--tenant T] [--orion URL] [--grafana URL]

The subscription files carry the tenant in receiverInfo (fiware-service) and the
dashboards read the CrateDB schema mt<tenant>: change them together with --tenant.

Idempotent, run at every start:
  * each fiware/subscriptions/*.json is created in Orion-LD; if it already exists and
    Orion paused it (3 failed notifications, e.g. while QuantumLeap was down) it is
    resumed;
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


def register_subscriptions(orion, tenant):
    headers = {"Content-Type": "application/ld+json", "Accept": "application/json"}
    if tenant:
        headers["NGSILD-Tenant"] = tenant
    ok = True
    for path in sorted(glob.glob(os.path.join(HERE, "subscriptions", "*.json"))):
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
    p.add_argument("--grafana", default="http://127.0.0.1:3000")
    p.add_argument("--tenant", default=os.environ.get("ERGO_TENANT", "arise_ergo"),
                   help="NGSI-LD tenant, as orion_bridge's (default arise_ergo; '' = Orion's "
                        "default tenant)")
    p.add_argument("--wait", type=int, default=60, help="seconds to wait for the stack")
    args = p.parse_args()
    auth = os.environ.get("GRAFANA_AUTH", "admin:admin")

    ok = wait("Orion-LD", f"{args.orion}/version", args.wait) and \
        register_subscriptions(args.orion, args.tenant)
    ok = wait("Grafana", f"{args.grafana}/api/health", args.wait) and \
        register_dashboards(args.grafana, auth) and ok
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
