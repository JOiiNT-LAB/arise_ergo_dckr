"""What ARISE Ergo keeps in CrateDB, from the arise_ergo_msgs message files.

table() is what register.py asks the stack's `typed-table` command for: the ErgoRecord message as
one object column `ergorecord`, with the types of its fields (left to QuantumLeap, the angles
would become integers and lose their decimals). The view ergorecord_flat gives every field a flat
column (the angles, rula_*, reba_*, alert_*), for the dashboard and validation/session_metrics.py.
Python standard library only.
"""

import os

TENANT = "arise_ergo"  # fiware-service in subscriptions/ergorecord.json
ENTITY_TYPE, ATTRIBUTE = "ErgoRecord", "ergoRecord"  # in dds-topics.json
# Where the stack stores them (mt<tenant>.et<type>); the dashboard queries name the schema too.
SCHEMA = f"mt{TENANT}"
TABLE = f"et{ENTITY_TYPE.lower()}"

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
HEADER = {"frame_id": "TEXT", "stamp": {"sec": "BIGINT", "nanosec": "BIGINT"}}
# Not in the view: the header and the RULA score repeated in ErgoAlert.
SKIPPED = ("header", "rula_score")
FLAT_SOURCES = [("ErgoData", None, "ergo"), ("RULAScore", "rula", "rula"),
                ("RebaScore", "reba", "reba"), ("ErgoAlert", "alert", "alert")]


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


def message_type(msg, msg_dir=MSG_DIR):
    """{field: CrateDB type} of a message, nested messages as nested dicts."""
    return {name: HEADER if ftype == "std_msgs/Header" else
            SCALARS.get(ftype) or message_type(ftype.split("/")[-1], msg_dir)
            for name, ftype in fields(msg, msg_dir)}


def flat_columns(msg_dir=MSG_DIR):
    """[(column of the view, path in ErgoRecord)]"""
    return [(f"{prefix}_{name}" if prefix else name, f"['{member}']['{name}']")
            for msg, prefix, member in FLAT_SOURCES
            for name, _ in fields(msg, msg_dir) if name not in SKIPPED]


def table(msg_dir=MSG_DIR):
    return {"tenant": TENANT, "type": ENTITY_TYPE,
            "attributes": {ATTRIBUTE: message_type("ErgoRecord", msg_dir)}}


def flat_view(msg_dir=MSG_DIR):
    """At every start Orion-LD sends its last sample again, stored with the time of now: left out,
    or an old session would seem to last until today."""
    measured = "\"ergorecord\"['ergo']['header']['stamp']['sec']"
    # shortcut: a restart within 10 s of the last sample still shows it; real ones take up to 4 s.
    fresh = f'coalesce({measured}, 0) = 0 OR "time_index"::BIGINT - {measured} * 1000 < 10000'
    cols = ", ".join(f'"ergorecord"{path} AS "{c}"' for c, path in flat_columns(msg_dir))
    return (f'CREATE OR REPLACE VIEW "{SCHEMA}"."ergorecord_flat" AS SELECT "entity_id", '
            f'"time_index", {cols} FROM "{SCHEMA}"."{TABLE}" WHERE {fresh}')
