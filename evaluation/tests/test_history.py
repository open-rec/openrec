import copy
import json
import tempfile
import unittest
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch

from evaluation.analysis.paired import check_time_control
from evaluation.analysis.rolling import verified_run
from evaluation.data.dataset import digest, write_json
from evaluation.data.history import DAY, HistoryMonitor
from evaluation.data.public import VIDEO_WINDOWS, epoch
from evaluation.tests import RESULTS


class HistoryTest(unittest.TestCase):
    def test_out_of_order_and_half_open_clocks(self):
        monitor = HistoryMonitor({"u"}, {"i", "j", "k"}, DAY, 2 * DAY)
        for stamp, item in [(DAY, "j"), (DAY - 1, "i"), (0, "i")]:
            monitor.observe({"time": stamp, "user_id": "u", "item_id": item})
        monitor.record({"i", "j"}, ["j", "k"])
        monitor.record({"k"}, [])
        report = monitor.report()
        drift = report["drift"]["item"]
        self.assertEqual(drift["new_history"], 1)
        self.assertEqual(drift["age_seconds"]["training"][:3], [2, 0, 1])
        self.assertEqual(drift["recency_seconds"]["training"][:3], [2, 1, 0])
        self.assertEqual(drift["age_seconds"]["serving"][:3], [1, 0, 2])
        self.assertAlmostEqual(drift["age_seconds"]["total_variation"], 1 / 3)
        groups = report["item_cohorts"]
        self.assertEqual(groups["new_history"]["micro_recall"], 1)
        self.assertEqual(groups["established"]["micro_recall"], 0)
        self.assertEqual(groups["no_history"]["micro_recall"], 0)
        self.assertEqual(groups["no_history"]["cards"], 1)
        with self.assertRaisesRegex(ValueError, "past replay"):
            monitor.observe({"time": 2 * DAY, "user_id": "u", "item_id": "j"})

    def test_windows_have_disjoint_targets(self):
        for a, b in pairwise(VIDEO_WINDOWS):
            self.assertGreaterEqual(epoch(b) - epoch(a), 4 * DAY)
        with self.assertRaises(ValueError):
            HistoryMonitor({"u"}, {"i"}, 100, 100)

    def test_encoding_comparison_keeps_graph_snapshot_and_training_settings_fixed(self):
        a = {
            "mode": "cluster",
            "training": {"seed": 42, "event_time": "absolute"},
            "graph": {"checksum": "a"},
            "ranker": {"family": "lr", "feature_cutoff_time": 10,
                       "device": "cpu", "minimum_auc": .7},
            "serving_inputs_sha256": "b",
            "replay_epoch_seconds": 30,
            "boards": {"guess": {"errors": 0, "cards": 10, "ranked_cards": 10}},
        }
        b = copy.deepcopy(a)
        b["training"]["event_time"] = "relative"
        check_time_control(a, b)
        for key, value in (
            ("training", {"seed": 7, "event_time": "relative"}),
            ("training", a["training"]),
            ("graph", {"checksum": "other"}),
            ("serving_inputs_sha256", "other"),
            ("ranker", dict(b["ranker"], family="fm")),
            ("boards", {"guess": {"errors": 0, "cards": 10, "ranked_cards": 9}}),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_time_control(a, {**b, key: value})


class RollingTest(unittest.TestCase):
    @patch("evaluation.analysis.rolling.read_run")
    def test_rejects_stale_or_degraded_trace(self, read):
        report = {
            "mode": "cluster", "replay_epoch_seconds": 123, "k": 10,
            "training": {"event_time": "relative"},
            "ranker": {"family": "lr"},
            "boards": {"guess": {"full_lists": 1, "ranked_cards": 10, "errors": 0}},
        }
        read.return_value = report, []
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = root, {"cutoff": 123}, [{}], {}, "relative", "lr"
            write_json(root / "summary.json", report)
            trace = {
                "summary_sha256": digest(root / "summary.json"),
                "requests": 1, "deadline_exceeded": 0, "requests_with_non_success_node": 0,
                "nodes": {"rank": {"statuses": {"SUCCESS": 1}}},
            }
            write_json(root / "nodes.json", trace)
            verified_run(*args)
            for change in (
                {"summary_sha256": "stale"}, {"deadline_exceeded": 1},
                {"nodes": {"rank": {"statuses": {"TIMEOUT": 1}}}},
            ):
                write_json(root / "nodes.json", {**trace, **change})
                with self.assertRaisesRegex(ValueError, "trace"):
                    verified_run(*args)

    def test_published_backtests_match_parity_and_cohort_totals(self):
        root = RESULTS / "v0.2.3-dev/rolling"
        report = json.loads((root / "summary.json").read_text())
        parity = json.loads((root / "parity.json").read_text())
        document = (root / "README.md").read_text()
        self.assertEqual(tuple(report["windows"]), VIDEO_WINDOWS)
        for date, window in report["windows"].items():
            split = window["split"]
            self.assertEqual(split["cutoff"], parity[date]["epoch"])
            self.assertEqual(split["items"], parity[date]["items"])
            self.assertEqual(split["users"], parity[date]["users"])
            self.assertEqual(set(parity[date]["checked"]), {"lr", "fm", "lightgbm"})
            self.assertEqual(len(window["runs"]), 7)
            self.assertEqual(window["successful_graphs"], 7 * split["cases"])
            for run in window["runs"].values():
                groups = run["item_cohorts"].values()
                self.assertEqual(sum(g["hits"] for g in groups), run["hits"])
                self.assertEqual(sum(g["positives"] for g in groups), window["positives"])
                self.assertEqual(sum(g["cards"] for g in groups), split["cases"] * window["k"])
                metrics = run["metrics"]
                self.assertIn(
                    f"| {run['hits']} | {metrics['recall']:.4%} | {metrics['ndcg']:.6f} |",
                    document,
                )
                if "vs_absolute" in run:
                    absolute = window["runs"]["absolute-" + run["ranker"]["family"]]
                    pair = run["vs_absolute"]
                    self.assertEqual(pair["common_hits"] + pair["right_only_hits"], run["hits"])
                    self.assertEqual(pair["common_hits"] + pair["left_only_hits"], absolute["hits"])
                    for metric in ("ndcg", "recall"):
                        self.assertAlmostEqual(
                            pair["delta_" + metric], metrics[metric] - absolute["metrics"][metric]
                        )
