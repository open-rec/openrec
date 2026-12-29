"""Test the actual DAG validator without requiring an Airflow installation."""
import ast
import csv
import copy
import json
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os
import sys
from pathlib import Path
import unittest


SOURCE = Path(__file__).resolve().parents[2] / "cluster/airflow/dags/openrec_cluster_bootstrap.py"
with patch.object(sys, "path", [str(SOURCE.parent), *sys.path]):
    from openrec_workflows import probe_channels
    from openrec_workflows.endpoints import SERVER_HOST

tree = ast.parse(SOURCE.read_text())
selected = [node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in {"_validate_recall_channels", "_recommendation_request"}
            or isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id in {"REQUIRED_RECALL_CHANNELS", "SMOKE_TRIGGER_ITEMS"}
                for target in node.targets)]
namespace = {"REC_SERVER": SERVER_HOST, "_recall_counts": lambda: {"total": 100}, "probe_channels": probe_channels}
exec(compile(ast.Module(body=selected, type_ignores=[]), str(SOURCE), "exec"), namespace)


class ClusterRecallValidationTest(unittest.TestCase):
    def test_bootstrap_requires_stable_default_channels(self):
        self.assertEqual(namespace["REQUIRED_RECALL_CHANNELS"], {
            "hot", "item_cf_i2i", "content_i2i", "user_cf_u2i", "item_seq_emb", "item_search",
        })
        self.assertEqual(probe_channels("openrec_daily_recall", ["new", "query_title_emb"]),
                         {"query_title_emb"})
        self.assertEqual(probe_channels("openrec_daily_user_recall", ["text_search"]), {"user_search"})

    def test_live_fixture_keeps_expected_click_visible_and_future_click_hidden(self):
        script = SOURCE.parents[2] / "verify_feature_parity_e2e.sh"
        generator = script.read_text().split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
        fixture = (script.parents[2] / "openrec/model/feature/catalog"
                   / "event-feature-parity.json")
        with TemporaryDirectory() as folder:
            mutations = Path(folder) / "mutations"
            expected = Path(folder) / "expected"
            args = ["-", str(fixture), str(mutations), str(expected), "probe"]
            for now in (86400 * 100, 86400 * 101 - 1):
                with self.subTest(now=now), patch("sys.argv", args), patch("time.time", return_value=now):
                    exec(compile(generator, str(script), "exec"), {})
                    rows = [json.loads(line.split("\t")[1])["data"] for line in mutations.read_text().splitlines()]
                    times = {row["type"]: int(row["time"]) for row in rows
                             if int(row["time"]) <= now and row["eventId"] != "probe_retracted"}
                    self.assertTrue(any(int(row["time"]) > now + 120 for row in rows))
                    self.assertEqual(now, times["click"])
                    self.assertLessEqual(now + 120 - times["buy"], 86400)
                    self.assertLessEqual(now + 120 - times["expose"], 86400 * 30)
                    features = json.loads(expected.read_text())["feature:user:{probe_u1}"]
                    self.assertEqual(features["event_active_days"], len({t // 86400 for t in times.values()}))
                    self.assertEqual(features["event_last_time"], now)

    def test_warmup_covers_item_and_user_routes(self):
        function = copy.deepcopy(next(node for node in ast.walk(tree)
                                      if isinstance(node, ast.FunctionDef)
                                      and node.name == "recommendation_warmup"))
        function.decorator_list = []
        calls = []

        def request(url, **kwargs):
            self.assertTrue(url.startswith("http://openrec-gateway:13579/"))
            calls.append(kwargs)
            return {"ready": True}

        scope = {**namespace, "REC_SERVER": "openrec-gateway", "os": os, "_request": request}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(SOURCE), "exec"), scope)
        scope["recommendation_warmup"]()
        self.assertEqual({sample["targetType"] for sample in calls[0]["body"]}, {"item", "user"})

    def payload(self):
        return {"results": [{"id": "selected", "recallFrom": "hot"}],
                "recallDiagnostics": [{"channel": channel, "status": "SUCCESS", "candidateCount": 5}
                                      for channel in namespace["REQUIRED_RECALL_CHANNELS"]]}

    def test_smoke_uses_explicit_triggers_independent_of_persisted_clicks(self):
        captured = {}
        namespace["_request"] = lambda url, **kwargs: captured.update(kwargs)
        namespace["_recommendation_request"]("test")
        triggers = captured["body"]["body"]["itemIds"]
        self.assertTrue(triggers)

    def test_smoke_triggers_exist_in_bundled_recall_data(self):
        triggers = namespace["SMOKE_TRIGGER_ITEMS"]
        root = SOURCE.parents[3] / "model" / "recall" / "item"
        if not root.is_dir():
            self.skipTest("requires generated bootstrap recall fixtures")
        for table, key in [("item_cf_i2i", "left_item"),
                           ("content_i2i", "left_item"), ("item_seq_emb", "item")]:
            with (root / (table + ".csv")).open() as stream:
                ids = {row[key] for row in csv.DictReader(stream) if row["scene"] == "scene_0"}
            self.assertTrue(set(triggers) <= ids, table)

    def test_healthy_recall_passes_even_if_top_n_does_not_cover_channels(self):
        namespace["_validate_recall_channels"](self.payload())

    def test_failed_timed_out_disabled_empty_or_missing_recall_still_fails(self):
        for status, count in [("FAILED", 5), ("TIMED_OUT", 5), ("DISABLED", 0), ("SUCCESS", 0)]:
            with self.subTest(status=status, count=count):
                data = self.payload()
                data["recallDiagnostics"][0].update(status=status, candidateCount=count)
                with self.assertRaisesRegex(RuntimeError, "recall nodes failed or returned no candidates"):
                    namespace["_validate_recall_channels"](data)
        data = self.payload()
        del data["recallDiagnostics"]
        with self.assertRaises(RuntimeError):
            namespace["_validate_recall_channels"](data)
