"""CrateDB tables of ARISE Ergo, typed from the arise_ergo_msgs message files.

QuantumLeap creates a table at the first notification and takes each column's type from
that first value. The DDS Enabler writes 0.0 as 0, so angles became BIGINT
and CrateDB then truncated 63.43 to 63 without an error. Creating the table beforehand,
with its row in QuantumLeap's own metadata table (doc.md_ets_metadata, which QuantumLeap
reads to know which columns exist), keeps the decimals; QuantumLeap still adds the
columns of attributes it has not seen.

One table, etergorecord: the DDS Enabler's ErgoRecord message as one object column
`ergorecord`. The view ergorecord_flat gives every field a flat column (the angles, rula_*,
reba_*, alert_*), for the dashboard and validation/session_metrics.py.
Python standard library only.
"""

import os

# QuantumLeap's schema for the fiware-service of subscriptions/ergorecord.json; the
# dashboard queries name it too.
SCHEMA = "mtarise_ergo"
TABLE = "etergorecord"

MSG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "components",
                       "arise_ergo_core", "arise_ergo_msgs", "msg")

# ROS field type -> CrateDB type
SCALARS = {
    "float64": "DOUBLE PRECISION",
    "float32": "DOUBLE PRECISION",
    "int32": "INTEGER",
    "int64": "BIGINT",
    "string": "TEXT",
    "bool": "BOOLEAN",
}
HEADER = 'OBJECT(DYNAMIC) AS ("frame_id" TEXT, "stamp" OBJECT(DYNAMIC) AS ' \
         '("sec" BIGINT, "nanosec" BIGINT))'
# Not in the view: the header and the RULA score repeated in ErgoAlert.
SKIPPED = ("header", "rula_score")
FLAT_SOURCES = [("ErgoData", None, "ergo"), ("RULAScore", "rula", "rula"),
                ("RebaScore", "reba", "reba"), ("ErgoAlert", "alert", "alert")]
# QuantumLeap's own columns, first in every table it creates.
QL_COLUMNS = [('"entity_id"', "TEXT"), ('"entity_type"', "TEXT"),
              ('"time_index"', "TIMESTAMP WITH TIME ZONE"), ('"fiware_servicepath"', "TEXT"),
              ('"__original_ngsi_entity__"', "OBJECT(DYNAMIC)"), ('"instanceid"', "TEXT")]
QL_ATTRS = {"entity_id": ["id", "Text"], "entity_type": ["type", "Text"],
            "time_index": ["time_index", "DateTime"],
            "ddstype": ["ddsType", "Text"],
            "ergorecord": ["ergoRecord", "StructuredValue"]}


def fields(msg, msg_dir=MSG_DIR):
    """[(name, type)] of a .msg file, constants and comments left out."""
    out = []
    with open(os.path.join(msg_dir, f"{msg}.msg")) as f:
        lines = f.readlines()
    for line in lines:
        line = line.split("#")[0].strip()
        if not line or "=" in line:
            continue
        ftype, name = line.split()[:2]
        out.append((name, ftype))
    return out


def object_type(msg, msg_dir=MSG_DIR):
    """CrateDB OBJECT type with the fields of a message, nested messages included."""
    cols = []
    for name, ftype in fields(msg, msg_dir):
        if ftype == "std_msgs/Header":
            cols.append(f'"{name}" {HEADER}')
        elif ftype in SCALARS:
            cols.append(f'"{name}" {SCALARS[ftype]}')
        else:
            cols.append(f'"{name}" {object_type(ftype.split("/")[-1], msg_dir)}')
    return f"OBJECT(DYNAMIC) AS ({', '.join(cols)})"


def object_leaves(msg, path, msg_dir=MSG_DIR):
    """[(information_schema column name, crate type)] of the scalar fields of a message
    stored in the OBJECT column at `path` (e.g. "ergorecord"), nested messages included;
    the header is left out (its columns never change)."""
    out = []
    for name, ftype in fields(msg, msg_dir):
        if ftype == "std_msgs/Header":
            continue
        column = f"{path}['{name}']"
        if ftype in SCALARS:
            out.append((column, SCALARS[ftype]))
        else:
            out += object_leaves(ftype.split("/")[-1], column, msg_dir)
    return out


def flat_columns(msg_dir=MSG_DIR):
    """[(column of the view, path in ErgoRecord)]"""
    return [(f"{prefix}_{name}" if prefix else name, f"['{member}']['{name}']")
            for msg, prefix, member in FLAT_SOURCES
            for name, _ in fields(msg, msg_dir) if name not in SKIPPED]


def leaf_columns(msg_dir=MSG_DIR):
    """[(information_schema column name, crate type)] of the fields of ErgoRecord."""
    return object_leaves("ErgoRecord", "ergorecord", msg_dir)


def add_column(column, ctype):
    """ALTER TABLE adding one field of the OBJECT column."""
    name, _, rest = column.partition("[")
    return f'ALTER TABLE "{SCHEMA}"."{TABLE}" ADD COLUMN "{name}"[{rest} {ctype}'


def create_table(msg_dir=MSG_DIR):
    columns = QL_COLUMNS + [('"ddstype"', "TEXT"),
                            ('"ergorecord"', object_type("ErgoRecord", msg_dir))]
    body = ",\n  ".join(f"{name} {ctype}" for name, ctype in columns)
    return f'CREATE TABLE IF NOT EXISTS "{SCHEMA}"."{TABLE}" (\n  {body}\n)'


def flat_view(msg_dir=MSG_DIR):
    cols = ", ".join(f'"ergorecord"{path} AS "{c}"' for c, path in flat_columns(msg_dir))
    return (f'CREATE OR REPLACE VIEW "{SCHEMA}"."ergorecord_flat" AS SELECT "entity_id", '
            f'"time_index", {cols} FROM "{SCHEMA}"."{TABLE}"')
