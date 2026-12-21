"""CrateDB tables of ARISE Ergo, typed from the arise_ergo_msgs message files.

QuantumLeap creates a table at the first notification and takes each column's type from
that first value. Orion-LD (and the DDS Enabler) write 0.0 as 0, so angles became BIGINT
and CrateDB then truncated 63.43 to 63 without an error. Creating the table beforehand,
with its row in QuantumLeap's own metadata table (doc.md_ets_metadata, which QuantumLeap
reads to know which columns exist), keeps the decimals; QuantumLeap still adds the
columns of attributes it has not seen.

Two tables per tenant schema mt<tenant>:
  * etergodata: written by orion_bridge, one flat column per attribute (angles, rula_*,
    reba_*, alert_*);
  * etergorecord: written by the DDS Enabler, the ErgoRecord message as one object
    column `ergorecord`; the view ergorecord_flat gives it etergodata's column names,
    so one dashboard reads either.
Python standard library only.
"""

import os

MSG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "components",
                       "arise_ergo_core", "arise_ergo_msgs", "msg")

# ROS field type -> (CrateDB type, QuantumLeap NGSI type)
SCALARS = {
    "float64": ("DOUBLE PRECISION", "Number"),
    "float32": ("DOUBLE PRECISION", "Number"),
    "int32": ("INTEGER", "Integer"),
    "int64": ("BIGINT", "Integer"),
    "string": ("TEXT", "Text"),
    "bool": ("BOOLEAN", "Boolean"),
}
HEADER = 'OBJECT(DYNAMIC) AS ("frame_id" TEXT, "stamp" OBJECT(DYNAMIC) AS ' \
         '("sec" BIGINT, "nanosec" BIGINT))'
# As orion_lib: the header and the RULA score repeated in ErgoAlert are not attributes.
SKIPPED = ("header", "rula_score")
FLAT_SOURCES = [("ErgoData", None, "ergo"), ("RULAScore", "rula", "rula"),
                ("RebaScore", "reba", "reba"), ("ErgoAlert", "alert", "alert")]
# QuantumLeap's own columns, first in every table it creates.
QL_COLUMNS = [('"entity_id"', "TEXT"), ('"entity_type"', "TEXT"),
              ('"time_index"', "TIMESTAMP WITH TIME ZONE"), ('"fiware_servicepath"', "TEXT"),
              ('"__original_ngsi_entity__"', "OBJECT(DYNAMIC)"), ('"instanceid"', "TEXT")]
QL_ATTRS = {"entity_id": ["id", "Text"], "entity_type": ["type", "Text"],
            "time_index": ["time_index", "DateTime"]}


def fields(msg, msg_dir=MSG_DIR):
    """[(name, type)] of a .msg file, constants and comments left out."""
    out = []
    for line in open(os.path.join(msg_dir, f"{msg}.msg")):
        line = line.split("#")[0].strip()
        if not line or "=" in line:
            continue
        ftype, name = line.split()[:2]
        out.append((name, ftype))
    return out


def schema(tenant):
    return f"mt{tenant}" if tenant else "doc"


def object_type(msg, msg_dir=MSG_DIR):
    """CrateDB OBJECT type with the fields of a message, nested messages included."""
    cols = []
    for name, ftype in fields(msg, msg_dir):
        if ftype == "std_msgs/Header":
            cols.append(f'"{name}" {HEADER}')
        elif ftype in SCALARS:
            cols.append(f'"{name}" {SCALARS[ftype][0]}')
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
            out.append((column, SCALARS[ftype][0]))
        else:
            out += object_leaves(ftype.split("/")[-1], column, msg_dir)
    return out


def flat_columns(msg_dir=MSG_DIR):
    """[(column, crate type, ngsi type, path in ErgoRecord)] of orion_bridge's entity."""
    out = []
    for msg, prefix, member in FLAT_SOURCES:
        for name, ftype in fields(msg, msg_dir):
            if name in SKIPPED:
                continue
            column = f"{prefix}_{name}" if prefix else name
            out.append((column, *SCALARS[ftype], f"['{member}']['{name}']"))
    return out


def tables(tenant, msg_dir=MSG_DIR):
    """{table: (CREATE TABLE statement, QuantumLeap metadata)} of one tenant."""
    s = schema(tenant)
    flat = flat_columns(msg_dir)
    ergodata = QL_COLUMNS + [(f'"{c}"', t) for c, t, _, _ in flat]
    ergorecord = QL_COLUMNS + [('"ddstype"', "TEXT"),
                               ('"ergorecord"', object_type("ErgoRecord", msg_dir))]
    return {
        f'"{s}"."etergodata"': (
            ergodata,
            dict(QL_ATTRS, **{c: [c, n] for c, _, n, _ in flat})),
        f'"{s}"."etergorecord"': (
            ergorecord,
            dict(QL_ATTRS, ddstype=["ddsType", "Text"],
                 ergorecord=["ergoRecord", "StructuredValue"])),
    }


def leaf_columns(table, msg_dir=MSG_DIR):
    """[(information_schema column name, crate type)] a table must have, for the
    columns this project defines (not QuantumLeap's own)."""
    if table.endswith('"etergodata"'):
        return [(c, t) for c, t, _, _ in flat_columns(msg_dir)]
    return object_leaves("ErgoRecord", "ergorecord", msg_dir)


def add_column(table, column, ctype):
    """ALTER TABLE adding one column, or one field of an OBJECT column."""
    name, _, rest = column.partition("[")
    return f'ALTER TABLE {table} ADD COLUMN "{name}"{"[" + rest if rest else ""} {ctype}'


def create_table(table, columns):
    body = ",\n  ".join(f"{name} {ctype}" for name, ctype in columns)
    return f"CREATE TABLE IF NOT EXISTS {table} (\n  {body}\n)"


def flat_view(tenant, msg_dir=MSG_DIR):
    """The DDS table under orion_bridge's column names."""
    s = schema(tenant)
    cols = ", ".join(f'"ergorecord"{path} AS "{c}"' for c, _, _, path in flat_columns(msg_dir))
    return (f'CREATE OR REPLACE VIEW "{s}"."ergorecord_flat" AS SELECT "entity_id", '
            f'"time_index", {cols} FROM "{s}"."etergorecord"')
