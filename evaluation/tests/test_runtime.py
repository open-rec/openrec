"""Clock, artifact and graph-level checks for historical evaluation."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from evaluation.run import compare
from evaluation.serving.runtime import verify_rank, verify_runtime
from evaluation.serving.traces import node_diagnostics
from evaluation.tests import RESULTS


class ReplayTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.args = SimpleNamespace(
            mode="cluster",
            board="guess",
            query=None,
            rank_server="http://rank",
            rank_model="fm",
            timeout=1,
        )

    def test_live_clock_and_mismatched_bundle_are_rejected(self):
        bundle = {"training": {"replay_epoch_seconds": 100}}
        for ready in ({}, {"replayEpochSeconds": 0}, {"replayEpochSeconds": 99}):
            with self.assertRaisesRegex(ValueError, "cutoff"):
                verify_runtime(self.args, ready, 100, self.root, bundle)
        with self.assertRaisesRegex(ValueError, "cutoff"):
            verify_runtime(self.args, {"replayEpochSeconds": 100}, 100, self.root, {})
        self.assertEqual(verify_runtime(self.args, {}, 100, self.root, {}), {})
        with self.assertRaisesRegex(ValueError, "replay_epoch_seconds"):
            compare({}, {"replay_epoch_seconds": 100})

    @patch("evaluation.serving.runtime.get")
    def test_rank_model_sidecar_and_clock_must_match(self, get):
        path = self.root / "rank/item/fm"
        path.mkdir(parents=True)
        data = {
            "model": "fm.pth",
            "feature": "fm.features.json",
            "gate": {"min_auc": 0.7},
            "metrics": {"auc": 0.75},
        }
        (path / "fm.manifest.json").write_text(json.dumps(data))
        bundle = {"outputs": {"rank/item/fm/fm.pth": "abc", "rank/item/fm/fm.features.json": "def"}}
        model = {
            "target_type": "item",
            "type": "fm",
            "device": "cpu",
            "model_sha256": "abc",
            "feature_sha256": "def",
        }
        health = {"ready": True, "replay_epoch_seconds": 100, "model": model}
        get.return_value = json.dumps({"data": health})
        self.assertEqual(verify_rank(self.args, self.root, bundle, 100)["family"], "fm")
        with self.assertRaisesRegex(ValueError, "cutoff"):
            verify_rank(self.args, self.root, bundle, 101)
        for key in ("model_sha256", "feature_sha256", "type"):
            get.return_value = json.dumps({"data": {**health, "model": {**model, key: "wrong"}}})
            with self.assertRaises(ValueError):
                verify_rank(self.args, self.root, bundle, 100)

    def test_trace_counts_timeouts_even_when_fallback_returns_a_valid_list(self):
        summary = self.root / "summary.json"
        summary.write_text(
            json.dumps(
                {
                    "graph": {"version": "v"},
                    "boards": {"guess": {"cases": 1, "experiment": "default"}},
                }
            )
        )
        log = self.root / "rec.log"
        trace = {
            "context": {
                "graphVersion": "v",
                "requestId": "private",
                "targetType": "item",
                "experiment": "default",
            },
            "deadlineExceeded": False,
            "nodes": [
                {
                    "nodeName": "rank",
                    "status": "TIMED_OUT",
                    "queuedMillis": 5,
                    "executionMillis": 295,
                }
            ],
        }
        line = "INFO graph_trace=" + json.dumps(trace) + "\n"
        log.write_text(line)
        result = node_diagnostics(log, summary)
        self.assertEqual(result["requests_with_non_success_node"], 1)
        self.assertEqual(result["nodes"]["rank"]["p99_ms"], 300)
        self.assertNotIn("private", json.dumps(result))
        for contents in ("", line + line, line.replace('"v"', '"other"')):
            log.write_text(contents)
            with self.assertRaises(ValueError):
                node_diagnostics(log, summary)

    def test_do_not_compare_fallback_as_an_active_ranker(self):
        report = json.loads(
            (RESULTS / "v0.2.2/public/kuairand-cluster.json").read_text()
        )
        report["replay_epoch_seconds"] = report["split"]["cutoff"]
        report["boards"]["guess"]["ranked_cards"] = 0
        with self.assertRaisesRegex(ValueError, "incomplete ranking"):
            compare(report, report, "guess")


class ReplayEvidenceTest(unittest.TestCase):
    def test_fixed_clock_tables_reconcile_with_dag_and_paired_reports(self):
        from evaluation.data.dataset import digest

        base = RESULTS / "v0.2.3-dev/public"
        for dataset in ("kuairand", "ebnerd"):

            def read(name, dataset=dataset):
                return json.loads((base / f"{dataset}-{name}.json").read_text())

            lr = read("lr")
            diagnostics = read("diagnostics")
            self.assertEqual(diagnostics["matching_outputs"], 33)
            self.assertEqual(len(diagnostics["unchanged_exposure_sha256"]), 64)
            self.assertEqual(
                set(diagnostics["traces"]),
                {
                    "lr",
                    "fm",
                    "lightgbm",
                    "standalone",
                    "repeat",
                    "both",
                    "diversity",
                    "fusion",
                    "weighted",
                },
            )
            for name, trace in diagnostics["traces"].items():
                report = read(name)
                self.assertEqual(report["split"], lr["split"])
                self.assertEqual(report["model_sha256"], lr["model_sha256"])
                self.assertEqual(report["replay_epoch_seconds"], report["split"]["cutoff"])
                sha = digest(base / f"{dataset}-{name}.json")
                self.assertEqual(trace["summary_sha256"], sha)
                self.assertEqual(trace["requests"], report["split"]["cases"])
                self.assertEqual(trace["deadline_exceeded"], 0)
                self.assertEqual(trace["requests_with_non_success_node"], 0)
                for node in trace["nodes"].values():
                    self.assertEqual(node["statuses"], {"SUCCESS": trace["requests"]})
                guess = report["boards"]["guess"]
                self.assertEqual(guess["errors"], 0)
                if name == "standalone":
                    self.assertEqual(guess["ranked_cards"], 0)
                    for tab in ("hot", "new"):
                        self.assertEqual(report["boards"][tab], lr["boards"][tab])
                else:
                    self.assertEqual(guess["ranked_cards"], guess["cards"])
                    family = name if name in ("fm", "lightgbm") else "lr"
                    self.assertEqual(report["ranker"]["family"], family)
                    if family != "lr":
                        self.assertEqual(report["graph"], lr["graph"])
                    self.assertEqual(
                        report["ranker"]["minimum_auc"], 0.70 if dataset == "kuairand" else 0
                    )
                if name != "lr":
                    paired = read("paired-" + name)
                    key = "left" if name == "standalone" else "right"
                    self.assertEqual(paired[key + "_summary_sha256"], sha)
            self.assertEqual(read("paired-repeat")["identical_order"], lr["split"]["cases"])
