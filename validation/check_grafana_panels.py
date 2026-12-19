#!/usr/bin/env python3
"""Run every panel query of a Grafana dashboard against the CrateDB datasource.

    python3 check_grafana_panels.py <dashboard_uid> <entity_id> [<source>]

$body is replaced with <entity_id>, $source with <source> (default etergodata, the
table of orion_bridge; ergorecord_flat for the DDS Enabler). Prints the rows each panel
gets back.
"""
import json, sys, urllib.request, base64
BASE = 'http://localhost:3000'
AUTH = 'Basic ' + base64.b64encode(b'admin:admin').decode()
def call(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body else None,
                                 headers={'Authorization': AUTH, 'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(req))
dash = call('/api/dashboards/uid/' + sys.argv[1])['dashboard']
entity = sys.argv[2]
source = sys.argv[3] if len(sys.argv) > 3 else 'etergodata'
ok = True
for p in dash['panels']:
    qs = []
    for t in p.get('targets', []):
        sql = t.get('rawSql', '')
        for k in ('${body}', '$body', "'${body:sqlstring}'"):
            sql = sql.replace(k, entity)
        sql = sql.replace('${source}', source).replace('$source', source)
        qs.append({'refId': t.get('refId', 'A'), 'datasource': {'uid': 'cratedb'}, 'rawSql': sql,
                   'format': t.get('format', 'table')})
    if not qs:
        print(f'  -  {p["title"]}: no query'); continue
    res = call('/api/ds/query', {'from': 'now-6h', 'to': 'now', 'queries': qs})['results']
    rows = 0; err = None
    for r in res.values():
        err = err or r.get('error')
        for f in r.get('frames', []):
            v = f.get('data', {}).get('values') or [[]]
            rows += len(v[0]) if v else 0
    ok &= rows > 0 and not err
    print(f'  {"ok" if rows and not err else "!!"} {p["title"]}: {rows} rows {err or ""}')
print('ALL PANELS HAVE DATA' if ok else 'SOME PANELS EMPTY')
