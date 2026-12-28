import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from evaluation.data.public import VIDEO_DATES
from evaluation.serving.pressure import measure
from evaluation.serving.runtime import verify_rank
from evaluation.strategies.compare import GRID, pool_metrics
from evaluation.strategies.policies import policy
from evaluation.tests import RESULTS


class StrategyTest(unittest.TestCase):
    def test_policies_are_opt_in_and_guard_preserves_filters(self):
        channels = [
            "new",
            "hot",
            "item_cf_i2i",
            "user_cf_u2i",
            "content_i2i",
            "item_seq_emb",
            "query_title_emb",
            "item_search",
        ]
        graph = {
            "nodes": [
                *({"name": key, "content": {}} for key in channels),
                {"name": "combine", "content": {"recallTypes": channels}},
                {"name": "rank", "content": {"scoreStrategy": {}, "size": 1000}},
                {"name": "operation", "content": {}},
                {"name": "black", "timeout": 20, "content": {"filterMap": {"dislike": {}}}},
            ]
        }
        wide = {node["name"]: node["content"] for node in policy(graph, "wide")["nodes"]}
        self.assertEqual(wide["rank"]["size"], 1350)
        self.assertEqual(wide["operation"]["diversifySlots"], 2)
        self.assertEqual(wide["user_cf_u2i"]["size"], 1000)
        self.assertEqual(policy(graph, "quality")["nodes"][-2]["content"]["diversifySlots"], 0)
        self.assertEqual(graph["nodes"][-2]["content"], {})
        guard = policy(graph, "guard")
        self.assertEqual(guard["nodes"][-1]["timeout"], 50)
        self.assertEqual(graph["nodes"][-1]["timeout"], 20)
        guard["nodes"][-1]["timeout"] = 20
        self.assertEqual(guard, graph)
        channels.remove("new")
        with self.assertRaisesRegex(ValueError, "channels"):
            policy(graph, "balanced")

    def test_pool_diagnostics_respect_rank_budget_and_request_order(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ids"
            path.write_text("u,a,b,c\n")
            cases = [{"user": "u", "relevant": ["a", "c"]}]
            rows = [{"ids": ["a"]}]
            pool = pool_metrics(path, cases, rows, 2)
            self.assertEqual((pool["mean_size"], pool["recall"]), (2, 0.5))
            with self.assertRaisesRegex(ValueError, "outside"):
                pool_metrics(path, cases, [{"ids": ["c"]}], 2)
            path.write_text("wrong,a,b,c\n")
            with self.assertRaisesRegex(ValueError, "misaligned"):
                pool_metrics(path, cases, rows, 2)

    @patch("evaluation.serving.pressure.connection")
    @patch("evaluation.serving.pressure.recommend")
    def test_pressure_counts_failed_and_short_requests(self, call, connection):
        call.side_effect = lambda client, ix, case, args: case
        args = SimpleNamespace(k=1, server="unused", timeout=5)
        cases = [("ok", ["a"]), ("ok", []), ("rank_missing", [])]
        result = measure(args, cases, 2, warmup=1)
        self.assertEqual(result["outcomes"], {"ok": 1, "short": 1, "rank_missing": 1})
        self.assertGreater(result["valid_qps"], 0)
        with self.assertRaisesRegex(ValueError, "warmup"):
            measure(args, cases, 2, warmup=2)

    @patch("evaluation.serving.runtime.get")
    def test_rank_clock_and_objective(self, get):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "rank/item/lightgbm"
            path.mkdir(parents=True)
            meta = {
                "feature_cutoff_time": 40,
                "objective": "lambdarank",
                "model": "m",
                "feature": "f",
                "metrics": {"auc": 0.8},
                "gate": {"min_auc": 0.7},
            }
            (path / "lightgbm.manifest.json").write_text(json.dumps(meta))
            replay = {
                "objective": "lambdarank",
                "first_decision": 10,
                "validation_start": 50,
                "feature_cutoff_time": 40,
                "last_decision": 99,
                "sampling": "unseen-catalog-v1",
            }
            bundle = {
                "feature_cutoff_time": 20,
                "training": {"replay_rank": replay},
                "outputs": {"rank/item/lightgbm/m": "abc", "rank/item/lightgbm/f": "def"},
            }
            model = {
                "type": "lightgbm",
                "target_type": "item",
                "device": "cpu",
                "model_sha256": "abc",
                "feature_sha256": "def",
            }
            get.return_value = json.dumps(
                {"data": {"ready": True, "replay_epoch_seconds": 100, "model": model}}
            )
            args = SimpleNamespace(rank_server="url", rank_model="lightgbm", timeout=1)
            self.assertEqual(verify_rank(args, root, bundle, 100)["feature_cutoff_time"], 40)
            for key, value in (
                ("last_decision", 100),
                ("validation_start", 40),
                ("objective", "binary"),
            ):
                with patch.dict(replay, {key: value}), self.assertRaises(ValueError):
                    verify_rank(args, root, bundle, 100)

    def test_published_policy_runs(self):
        folder = RESULTS / "v0.2.3-dev/strategies"
        report = json.loads((folder / "summary.json").read_text())
        self.assertEqual(set(report), {*VIDEO_DATES, "news"})
        names = {f"{policy}-{obj}" for policy, models in GRID.items() for obj in models}
        for window in report.values():
            self.assertEqual(set(window["runs"]), names | {"standalone"})
            self.assertEqual(window["successful_graphs"], window["cases"] * (len(names) + 1))
            selected = window["runs"]["wide-lambdarank"]
            for metric in ("recall", "ndcg"):
                self.assertGreater(window["wide_minus_control_ci95"]["standalone"][metric][0], 0)
            self.assertGreaterEqual(selected["pool"]["recall"], selected["metrics"]["recall"])
            self.assertEqual(
                window["models"]["binary"]["feature_sha256"],
                window["models"]["lambdarank"]["feature_sha256"],
            )

    def test_published_measurements_match_replay_and_report(self):
        folder = RESULTS / "v0.2.3-dev/strategies"
        report = json.loads((folder / "summary.json").read_text())
        parity = json.loads((folder / "parity.json").read_text())
        api = json.loads((folder / "pressure.json").read_text())
        document = (folder / "README.md").read_text()
        for name, window in report.items():
            self.assertEqual(parity[name]["epoch"], window["cutoff"])
            self.assertEqual(
                parity[name]["checked"]["lightgbm"]["item_values"], 15 * parity[name]["items"]
            )
        may = report["2022-05-05"]
        self.assertEqual(api["cases_sha256"], may["cases_sha256"])
        for row in api["rounds"]["guarded"].values():
            level = row["levels"][0]
            self.assertEqual(level["outcomes"], {"ok": 6 * may["cases"]})
            times = level["client_ms"]
            self.assertIn(
                f"| {level['valid_qps']:.2f} | {times['p50']:.2f} | "
                f"{times['p95']:.2f} | {times['p99']:.2f} |",
                document,
            )
        self.assertEqual(api["rounds"]["steady"]["wide1"]["levels"][0]["outcomes"]["http_500"], 3)
