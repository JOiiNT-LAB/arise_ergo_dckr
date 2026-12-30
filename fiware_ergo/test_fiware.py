"""Tests of the FIWARE side, with no stack running: python3 -m unittest discover fiware_ergo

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


def leaves(spec, path=""):
    if isinstance(spec, str):
        return {path: spec}
    return {k: v for name, sub in spec.items() for k, v in leaves(sub, f"{path}['{name}']").items()}


class NamesTest(unittest.TestCase):

    def test_every_message_field_is_a_column_of_the_view(self):
        paths = {path for _, path in crate_tables.flat_columns()}
        fields = {path for path in leaves(crate_tables.message_type("ErgoRecord"))
                  if "['header']" not in path}
        # Left out on purpose: the RULA score repeated in the alert.
        self.assertEqual(fields - paths, {"['alert']['rula_score']"})
        self.assertEqual(paths - fields, set())
        self.assertEqual(len(VIEW), len(paths) + 2)  # no two fields with one name

    def test_angles_are_decimal(self):
        asked = crate_tables.table()["attributes"]["ergoRecord"]
        self.assertEqual(asked["ergo"]["trunk_angle"], "DOUBLE PRECISION")
        self.assertEqual(asked["rula"]["valid"], "BOOLEAN")

    def test_the_view_leaves_out_the_sample_sent_again_at_start(self):
        self.assertRegex(crate_tables.flat_view(), r"WHERE .*'stamp'.* < 10000$")

    def test_the_dashboard_reads_columns_of_the_view(self):
        words = {"select", "distinct", "as", "from", "where", "and", "or", "order", "group", "by",
                 "desc", "limit", "case", "when", "then", "else", "end", "coalesce", "true", "sum",
                 "count", "nullif", "is", "not", "null", "max", "mtarise_ergo", "ergorecord_flat"}
        dash = load("fiware_ergo", "dashboards", "AriseDashboard.json")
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
        mapped = load("fiware_ergo", "dds-topics.json")["rt" + topic]
        sub = load("fiware_ergo", "subscriptions", "ergorecord.json")
        self.assertEqual(sub["entities"], [{"type": mapped["entityType"],
                                            "id": mapped["entityId"]}])
        self.assertEqual(sub["watchedAttributes"], [mapped["attribute"]])
        self.assertEqual(crate_tables.ATTRIBUTE, mapped["attribute"])
        self.assertEqual(crate_tables.ENTITY_TYPE, mapped["entityType"])
        service = sub["notification"]["endpoint"]["receiverInfo"][0]["value"]
        self.assertEqual(service, crate_tables.TENANT)


class StackCommandsTest(unittest.TestCase):

    def call(self, function, answer, *args):
        """Runs a function of register.py with a docker that answers `answer`."""
        calls = []

        def run(cmd, **kwargs):
            calls.append(cmd[1:])
            if isinstance(answer, Exception):
                raise answer
            return mock.Mock(stdout=answer, stderr="")
        with mock.patch.object(register.subprocess, "run", run), \
                mock.patch.object(register, "sql", lambda crate, stmt: calls.append(stmt)), \
                mock.patch("builtins.print"):
            return function(*args), calls

    def test_the_view_follows_the_table(self):
        ok, calls = self.call(register.register_table, "created", "crate")
        self.assertTrue(ok)
        self.assertEqual(calls, [["exec", "-i", "fiware_quantumleap", "typed-table"],
                                 crate_tables.flat_view()])

    def test_orion_restarts_only_for_new_topics(self):
        for answer, commands in (("unchanged\n", ["exec"]), ("changed\n", ["exec", "restart"])):
            ok, calls = self.call(register.register_dds_topics, answer)
            self.assertEqual((ok, [c[0] for c in calls]), (True, commands))

    def test_a_refusal_is_an_error(self):
        refused = register.subprocess.CalledProcessError(1, "docker", stderr="refused")
        self.assertEqual(self.call(register.register_dds_topics, refused)[0], False)
        ok, calls = self.call(register.register_table, refused, "crate")
        self.assertEqual((ok, len(calls)), (False, 1))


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
