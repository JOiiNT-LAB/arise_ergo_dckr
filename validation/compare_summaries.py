#!/usr/bin/env python3
"""Compare two summaries written by summarize_bag.py (plain Python, no ROS needed).

    python3 compare_summaries.py reference.json candidate.json [--min-share 0.02] [--tol 0.2]

A value counts as "frequent" when it makes up at least --min-share of a topic's
messages: rare values are the few samples taken while the fake body jumps from
one posture to the next, and they depend on timing, not on the code.

  rula, reba   the frequent score tuples must be the same in both runs
  ergo_data    every frequent angle tuple must have a counterpart in the other run
               whose angles differ by at most --tol degrees
  joined       the frequent (posture angles, RULA, REBA) tuples must be the same
  ergo_alert   the alert sequences must agree on their common prefix, after
               dropping a leading OK: ergo_alert publishes it as soon as the
               body's topic exists, and ros2 bag record often subscribes too late
               to see it

Exit status 0 when everything matches, 1 otherwise.
"""

import argparse
import json
import sys


def frequent(entry, min_share):
    total = sum(n for _, n in entry['values'])
    return [tuple(v) for v, n in entry['values'] if n / total >= min_share]


def close(a, b, tol):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('reference')
    p.add_argument('candidate')
    p.add_argument('--min-share', type=float, default=0.02)
    p.add_argument('--tol', type=float, default=0.2)
    args = p.parse_args()
    ref = json.load(open(args.reference))
    cand = json.load(open(args.candidate))

    ok = True

    def fail(text):
        nonlocal ok
        ok = False
        print('DIFF ', text)

    for body in sorted(set(ref) | set(cand)):
        if body not in ref or body not in cand:
            fail(f'body {body} only in {"reference" if body in ref else "candidate"}')
            continue
        for topic in ('ergo_data', 'rula_score', 'reba_score', 'joined', 'ergo_alert'):
            r, c = ref[body].get(topic), cand[body].get(topic)
            where = f'{body}/{topic}'
            if r is None or c is None:
                if r is not c:
                    fail(f'{where} missing in {"candidate" if c is None else "reference"}')
                continue
            print(f'     {where}: {r["count"]} vs {c["count"]} messages')

            if topic in ('rula_score', 'reba_score', 'joined'):
                if r['fields'] != c['fields']:
                    fail(f'{where} fields differ: {r["fields"]} vs {c["fields"]}')
                fr, fc = set(frequent(r, args.min_share)), set(frequent(c, args.min_share))
                for v in sorted(fr - fc):
                    fail(f'{where} {v} only in reference')
                for v in sorted(fc - fr):
                    fail(f'{where} {v} only in candidate')
                print(f'     {where}: {len(fr & fc)} frequent score tuples in common')

            elif topic == 'ergo_data':
                if r['fields'] != c['fields']:
                    fail(f'{where} fields differ')
                fr, fc = frequent(r, args.min_share), frequent(c, args.min_share)
                for a, b, label in ((fr, fc, 'reference'), (fc, fr, 'candidate')):
                    for v in a:
                        if not any(close(v, w, args.tol) for w in b):
                            fail(f'{where} angle tuple only in {label}: {list(v)}')
                print(f'     {where}: {len(fr)} / {len(fc)} frequent angle tuples, '
                      f'speed {r["speed_min"]:.3f}..{r["speed_max"]:.3f} vs '
                      f'{c["speed_min"]:.3f}..{c["speed_max"]:.3f}')

            else:
                sr, sc = [s[1:] if s and s[0][0] == 0 else s
                          for s in (r['sequence'], c['sequence'])]
                n = min(len(sr), len(sc))
                for i in range(n):
                    if sr[i] != sc[i]:
                        fail(f'{where} alert #{i}: {sr[i]} vs {sc[i]}')
                        break
                print(f'     {where}: {len(sr)} / {len(sc)} alerts, '
                      f'first {n} compared')

    print('MATCH' if ok else 'MISMATCH')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
