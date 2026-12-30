"""Tests of the FIWARE side, with no stack running: python3 -m unittest discover fiware

The same names are written in the messages, the table, the view, the dashboard, the
subscription and the DDS topics: if one changes alone, the data stop
arriving, or a panel stays empty, without an error.
"""

import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "validation")]
import crate_tables  # noqa: E402
import register  # noqa: E402
import session_metrics  # noqa: E402

VIEW = {column for column, _ in crate_tables.flat_columns()} | {"entity_id", "time_index"}


def load(*path):
    with open(os.path.join(ROOT, *path)) as f:
        return json.load(f)


def fake_crate(types):
    """register.sql on a CrateDB whose table has the columns `types`; keeps the statements."""
    done = []

    def sql(crate, stmt, args=None):
        done.append((stmt, args))
        return list(types.items()) if "information_schema" in stmt else []
    return done, mock.patch.object(register, "sql", sql)


class NamesTest(unittest.TestCase):

    def test_every_message_field_is_a_column_of_the_view(self):
        paths = {path for _, path in crate_tables.flat_columns()}
        leaves = {c.replace("ergorecord", "", 1) for c, _ in crate_tables.leaf_columns()}
        # Left out on purpose: the RULA score repeated in the alert.
        self.assertEqual(leaves - paths, {"['alert']['rula_score']"})
        self.assertEqual(paths - leaves, set())
        self.assertEqual(len(VIEW), len(paths) + 2)  # no two fields with one name

    def test_angles_are_decimal(self):
        types = dict(crate_tables.leaf_columns())
        self.assertEqual(types["ergorecord['ergo']['trunk_angle']"], "DOUBLE PRECISION")
        self.assertIn('"trunk_angle" DOUBLE PRECISION', crate_tables.create_table())

    def test_the_dashboard_reads_columns_of_the_view(self):
        words = {"select", "distinct", "as", "from", "where", "and", "or", "order", "group", "by",
                 "desc", "limit", "case", "when", "then", "else", "end", "coalesce", "true", "sum",
                 "count", "nullif", "is", "not", "null", "max", "mtarise_ergo", "ergorecord_flat"}
        dash = load("fiware", "dashboards", "AriseDashboard.json")
        queries = [t["rawSql"] for p in dash["panels"] for t in p["targets"]]
        queries += [v["query"] for v in dash["templating"]["list"]]
        self.assertGreater(len(queries), 15)
        for query in queries:
            self.assertIn(f"{crate_tables.SCHEMA}.ergorecord_flat", query)
            bare = re.sub(r"\"[^\"]*\"|'[^']*'|\$\w+", " ", query)
            names = set(re.findall(r"[a-z_]\w*", bare.lower())) - words
            self.assertLessEqual(names, VIEW, query)

    def test_session_metrics_reads_columns_of_the_view(self):
        self.assertLessEqual(set(session_metrics.COLUMNS) | {"session_id"}, VIEW)
        self.assertEqual(session_metrics.TABLE, f"{crate_tables.SCHEMA}.ergorecord_flat")

    def test_topic_entity_and_domain_agree(self):
        dds = load("components", "arise_fiware", "dds", "config-dds.json")["dds"]
        with open(os.path.join(ROOT, "components", "arise_ergo_core", "arise_ergo_core",
                               "arise_ergo_core", "record_publisher_node.py")) as f:
            node = f.read()
        topic = re.search(r"'record_topic', '([^']+)'", node)[1]
        domain = int(re.search(r"'fiware_domain', (\d+)", node)[1])
        self.assertEqual(dds["ddsmodule"]["dds"]["domain"], domain)
        self.assertNotIn("ngsild", dds)  # the stack knows no project's topics
        mapped = load("fiware", "dds-topics.json")["rt" + topic]
        sub = load("fiware", "subscriptions", "ergorecord.json")
        self.assertEqual(sub["entities"], [{"type": mapped["entityType"],
                                            "id": mapped["entityId"]}])
        self.assertEqual(sub["watchedAttributes"], [mapped["attribute"]])
        self.assertEqual(crate_tables.QL_ATTRS["ergorecord"][0], mapped["attribute"])
        service = sub["notification"]["endpoint"]["receiverInfo"][0]["value"]
        self.assertEqual(f"mt{service}", crate_tables.SCHEMA)
        self.assertEqual(f"et{mapped['entityType'].lower()}", crate_tables.TABLE)


class RegisterTableTest(unittest.TestCase):

    def existing(self, **changes):
        types = {c: t.lower() for c, t in crate_tables.leaf_columns()}
        types.update(changes)
        return {c: t for c, t in types.items() if t}

    def test_a_new_table_is_created_with_quantumleaps_metadata(self):
        done, patch = fake_crate({})
        with patch, mock.patch("builtins.print"):
            self.assertTrue(register.register_table("crate"))
        stmts = [s for s, _ in done]
        self.assertIn(crate_tables.create_table(), stmts)
        self.assertIn(['"mtarise_ergo"."etergorecord"', crate_tables.QL_ATTRS],
                      [args for _, args in done])
        self.assertEqual(stmts[-1], crate_tables.flat_view())

    def test_an_existing_table_only_gets_the_missing_columns(self):
        done, patch = fake_crate(self.existing(**{"ergorecord['rula']['valid']": None}))
        with patch, mock.patch("builtins.print"):
            self.assertTrue(register.register_table("crate"))
        changes = [s for s, _ in done if re.match("ALTER|DROP|DELETE|INSERT", s)]
        self.assertEqual(changes, ['ALTER TABLE "mtarise_ergo"."etergorecord" ADD COLUMN '
                                   '"ergorecord"[\'rula\'][\'valid\'] BOOLEAN'])

    def test_integer_angles_are_reported(self):
        _, patch = fake_crate(self.existing(**{"ergorecord['ergo']['trunk_angle']": "bigint"}))
        with patch, mock.patch("builtins.print") as out:
            register.register_table("crate")
        self.assertIn("1 angle columns are not decimal",
                      " ".join(str(c.args[0]) for c in out.call_args_list))


class DdsTopicsTest(unittest.TestCase):

    def register(self, answer):
        calls = []

        def run(cmd, **kwargs):
            calls.append(cmd[1])
            if isinstance(answer, Exception):
                raise answer
            return mock.Mock(stdout=answer)
        with mock.patch.object(register.subprocess, "run", run), mock.patch("builtins.print"):
            return register.register_dds_topics(), calls

    def test_orion_restarts_only_for_new_topics(self):
        self.assertEqual(self.register("unchanged\n"), (True, ["exec"]))
        self.assertEqual(self.register("changed\n"), (True, ["exec", "restart"]))

    def test_a_refusal_is_an_error(self):
        refused = register.subprocess.CalledProcessError(1, "docker", stderr="refused")
        self.assertEqual(self.register(refused), (False, ["exec"]))


class SubscriptionTest(unittest.TestCase):

    def register(self, answers):
        calls = []

        def http(method, url, body=None, headers=None):
            calls.append(method)
            return answers[method]
        with mock.patch.object(register, "http", http), mock.patch("builtins.print"):
            return register.register_subscriptions("orion"), calls

    def test_a_paused_subscription_is_resumed(self):
        self.assertEqual(self.register({"POST": (409, None), "GET": (200, {"isActive": False}),
                                        "PATCH": (204, None)}), (True, ["POST", "GET", "PATCH"]))

    def test_an_active_one_is_left_alone_and_a_refusal_is_an_error(self):
        self.assertEqual(self.register({"POST": (409, None), "GET": (200, {"isActive": True})}),
                         (True, ["POST", "GET"]))
        self.assertEqual(self.register({"POST": (400, None)}), (False, ["POST"]))


if __name__ == "__main__":
    unittest.main()
