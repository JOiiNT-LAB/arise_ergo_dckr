#!/usr/bin/env python3
"""Summarise an ergonomic-pipeline bag so that two runs can be compared.

The fake body cycles through fixed postures, but the timestamps and the number of
messages differ from run to run: comparing messages one by one is meaningless.
What must match between v1 and v2 is the set of values each topic takes, so for
every /humans/bodies/<id>/<topic> this writes:

  ergo_data   distinct angle tuples (rounded to ROUND decimals, `speed` excluded)
              with their counts, plus min/max of `speed`
  rula, reba  distinct score tuples with their counts
  ergo_alert  the ordered sequence of (level, rula_score, description)
  joined      ergo_data, rula_score and reba_score matched on header.stamp (the
              skeleton sample they all come from): distinct (left arm, left elbow,
              trunk, trunk twist, RULA, REBA) with counts, i.e. the score of each posture

The message package name is dropped (hri_ergonomics_msgs in v1, renamed in v2):
only field names and values are kept.

    python3 summarize_bag.py <bag_dir> > summary.json

Works with the rosbag2_py of Humble and Jazzy (sqlite3 or mcap storage).
"""

import json
import os
import re
import sys
from collections import Counter

import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message

ROUND = 1
TOPIC_RE = re.compile(r'^/humans/bodies/([^/]+)/(ergo_data|rula_score|reba_score|ergo_alert|ergo_advice)$')


def fields(msg):
    # Numbers only: no header, flags or session id, so new runs compare with the old ones.
    return [f for f, t in msg.get_fields_and_field_types().items()
            if t not in ('std_msgs/Header', 'boolean', 'string')]


def storage_id(uri):
    meta = os.path.join(uri, 'metadata.yaml')
    if os.path.exists(meta):
        with open(meta) as f:
            m = re.search(r'storage_identifier:\s*(\S+)', f.read())
            if m:
                return m.group(1)
    return 'sqlite3'


def main(uri):
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=uri, storage_id=storage_id(uri)),
                rosbag2_py.ConverterOptions('', ''))
    types = {t.name: t.type for t in reader.get_all_topics_and_types()}

    out = {}
    by_stamp = {}
    while reader.has_next():
        topic, data, _ = reader.read_next()
        m = TOPIC_RE.match(topic)
        if not m:
            continue
        body_id, name = m.groups()
        msg = deserialize_message(data, get_message(types[topic]))
        entry = out.setdefault(body_id, {}).setdefault(name, {'count': 0})
        entry['count'] += 1
        names = fields(msg)
        stamp = (msg.header.stamp.sec, msg.header.stamp.nanosec)
        if name in ('ergo_data', 'rula_score', 'reba_score'):
            by_stamp.setdefault(body_id, {}).setdefault(stamp, {})[name] = msg

        if name == 'ergo_data':
            keys = [f for f in names if f != 'speed']
            entry['fields'] = keys
            values = tuple(round(getattr(msg, f), ROUND) + 0.0 for f in keys)
            entry.setdefault('_values', Counter())[values] += 1
            entry['speed_min'] = min(entry.get('speed_min', msg.speed), msg.speed)
            entry['speed_max'] = max(entry.get('speed_max', msg.speed), msg.speed)
        elif name in ('rula_score', 'reba_score'):
            entry['fields'] = names
            entry.setdefault('_values', Counter())[tuple(getattr(msg, f) for f in names)] += 1
        elif name == 'ergo_alert':
            entry.setdefault('sequence', []).append(
                [msg.level, msg.rula_score, msg.description])
        else:
            entry.setdefault('levels', Counter())[msg.level] += 1

    for body_id, samples in by_stamp.items():
        joined = Counter()
        for sample in samples.values():
            if len(sample) < 3:
                continue
            e = sample['ergo_data']
            joined[(round(e.left_arm_angle), round(e.left_elbow_angle), round(e.trunk_angle),
                    round(e.trunk_twisting_angle), sample['rula_score'].full,
                    sample['reba_score'].full)] += 1
        out[body_id]['joined'] = {
            'fields': ['left_arm', 'left_elbow', 'trunk', 'trunk_twist', 'rula', 'reba'],
            'count': sum(joined.values()),
            '_values': joined}

    for topics in out.values():
        for entry in topics.values():
            if '_values' in entry:
                values = entry.pop('_values')
                entry['values'] = [[list(v), n] for v, n in sorted(values.items())]
            if 'levels' in entry:
                entry['levels'] = dict(entry['levels'])
    json.dump(out, sys.stdout, indent=1)
    print()


if __name__ == '__main__':
    main(sys.argv[1])
