#!/usr/bin/env python3
"""Run every panel query of a Grafana dashboard against the CrateDB datasource.

    python3 check_grafana_panels.py <dashboard_uid> <entity_id>

$body is replaced with <entity_id>, which the dashboard's own variable query must offer: if that
query fails, every panel is empty in the browser. Prints the rows each panel gets back.
"""
import json, sys, urllib.error, urllib.request, base64
BASE = 'http://localhost:3000'
AUTH = 'Basic ' + base64.b64encode(b'admin:admin').decode()
def call(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body else None,
                                 headers={'Authorization': AUTH, 'Content-Type': 'application/json'})
    try:
        return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e:  # a refused query: 400 with the error in the results
        return json.load(e)
dash = call('/api/dashboards/uid/' + sys.argv[1])['dashboard']
entity = sys.argv[2]
ok = True
for v in dash['templating']['list']:
    res = call('/api/ds/query', {'from': 'now-6h', 'to': 'now', 'queries': [
        {'refId': 'A', 'datasource': {'uid': 'cratedb'}, 'rawSql': v['query'], 'format': 'table'}]})
    res = res['results']['A']
    found = any(entity in c for f in res.get('frames', []) for c in f.get('data', {}).get('values', []))
    ok &= found
    print(f'  {"ok" if found else "!!"} variable {v["name"]} {res.get("error", "")}')
for p in dash['panels']:
    qs = []
    for t in p.get('targets', []):
        sql = t.get('rawSql', '')
        for k in ('${body}', '$body', "'${body:sqlstring}'"):
            sql = sql.replace(k, entity)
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
