"""Offline regression tests for the protocol, including an ephemeral HTTP endpoint."""

import csv
import json
import math
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from evaluation.dataset import FIXTURE, ROOT, load, prepare
from evaluation.metrics import Summary, at_k
from evaluation.run import compare, evaluate, popularity


class MetricTest(unittest.TestCase):
    def test_binary_relevance_and_category_diversity(self):
        row = at_k(["a", "c", "b"], {"a", "b", "d"}, {"a": "red", "b": "red", "c": "blue"}, 3)
        self.assertEqual(row["precision"], 2 / 3)
        self.assertEqual(row["recall"], 2 / 3)
        self.assertEqual(row["hit_rate"], 1)
        self.assertEqual(row["mrr"], 1)
        self.assertAlmostEqual(row["ndcg"], 1.5 / (1.5 + 1 / math.log2(3)))
        self.assertAlmostEqual(row["diversity"], 2 / 3)

    def test_short_lists_and_http_failures_keep_their_denominators(self):
        totals = Summary({"a": "red", "b": "red", "c": "blue"}, 4)
        totals.record("ok", ["a", "c"], {"c"})
        totals.record("http_500", [], {"a"})
        row = totals.report()
        self.assertEqual(row["metrics"]["precision"], 1 / 8)
        self.assertEqual(row["metrics"]["mrr"], 1 / 4)
        self.assertEqual(row["metrics"]["coverage"], 2 / 3)
        self.assertEqual(row["metrics"]["hit_rate"], 1 / 2)
        self.assertEqual(row["full_lists"], 0)
        self.assertEqual(row["hits"], 1)

    def test_duplicates_rejected(self):
        with self.assertRaises(ValueError):
            at_k(["a", "a"], {"a"}, {"a": "red"}, 2)


def write_csv(directory, entity, rows):
    with (FIXTURE / f"{entity}.csv").open() as f:
        fields = next(csv.reader(f))
    with (directory / f"{entity}.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class HoldoutTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.split = self.root / "split"
        write_csv(
            self.root,
            "user",
            [
                {"id": u, "register_time": 1, "login_time": 200}
                for u in ("probe", "alice", "bob", "cold")
            ],
        )
        write_csv(
            self.root,
            "item",
            [
                {
                    "id": i,
                    "scene": "s",
                    "pub_time": 1,
                    "modify_time": 100 if i == "future" else 1,
                    "expire_time": 300,
                    "category": "books",
                    "status": 1,
                }
                for i in ("a", "b", "c", "future")
            ],
        )
        events = [
            ("probe", "b", 10),
            ("probe", "a", 120),
            ("bob", "a", 10),
            ("alice", "a", 10),
            ("alice", "b", 100),
            ("alice", "b", 101),
            ("alice", "a", 103),
            ("alice", "future", 105),
            ("cold", "b", 104),
            ("bob", "b", 110),
        ]
        write_csv(
            self.root,
            "event",
            [
                {"id": n, "scene": "s", "user_id": u, "item_id": i, "type": "click", "time": t}
                for n, (u, i, t) in enumerate(events)
            ],
        )
        prepare(self.root, self.split, 100)

    def test_cutoff_is_exclusive_and_split_is_immutable(self):
        manifest, cases = load(self.split)
        self.assertEqual(manifest["events"], {"train": 3, "holdout": 6, "discarded": 1})
        self.assertEqual([r["user"] for r in cases], ["alice", "bob"])
        self.assertEqual([r["relevant"] for r in cases], [["b"], ["b"]])
        with (self.split / "train/user.csv").open() as f:
            self.assertTrue(all(row["login_time"] == "1" for row in csv.DictReader(f)))
        with (self.split / "train/event.csv").open() as f:
            self.assertTrue(all(int(row["time"]) < 100 for row in csv.DictReader(f)))
        self.assertEqual(popularity(self.split / "train")(cases[0], 10), ["b"])
        with self.assertRaises(FileExistsError):
            prepare(self.root, self.split, 100)
        with self.assertRaises(ValueError):
            prepare(self.root, self.root / "other", None)

    def test_holdout_and_input_tampering(self):
        for rel in ("cases.json", "train/event.csv"):
            path = self.split / rel
            old = path.read_bytes()
            path.write_bytes(old + b" ")
            with self.assertRaises(ValueError):
                load(self.split)
            path.write_bytes(old)

    def test_shell_baseline_and_guarded_comparison(self):
        out = self.root / "base"
        subprocess.run(
            [ROOT / "evaluation/run.sh", "popularity", "--split", self.split, "--output", out],
            cwd=self.root,
            capture_output=True,
            check=True,
        )
        row = json.loads((out / "summary.json").read_text())
        self.assertEqual(row["metrics"]["recall"], 1)
        self.assertIn("+0.000000", compare(row, row))
        for change in ({"errors": 1}, {"k": 42}, {"split": {}}, {"mode": "cluster"}):
            with self.assertRaises(ValueError):
                compare(row, {**row, **change})

    def test_stale_models_fail_before_network_access(self):
        args = SimpleNamespace(
            split=self.split,
            mode="cluster",
            k=10,
            output=self.root / "report",
            server="http://127.0.0.1:1",
            distribution_root=ROOT,
            model_root=None,
        )
        with patch("evaluation.run.get") as fetch, self.assertRaisesRegex(ValueError, "model bundle"):
            evaluate(args)
        fetch.assert_not_called()

    def test_real_requests_are_scored_in_order_without_sending_labels(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, result):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())

            def do_GET(self):
                self.send({"ready": True, "warmedRoutes": ["item:default"]})

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(payload)
                item = {"id": "b", "score": 1}
                if len(requests) == 1:
                    item["rankScore"] = 0
                self.send({"code": 200, "status": True, "data": {"results": [item]}})

        out = self.root / "report"
        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            args = SimpleNamespace(
                mode="cluster",
                k=2,
                split=self.split,
                timeout=2,
                query="item",
                output=out,
                server=f"http://127.0.0.1:{server.server_port}",
                distribution_root=ROOT,
                model_root=None,
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with (
                    patch("evaluation.run.verify_model", return_value="model"),
                    patch("builtins.print"),
                ):
                    self.assertEqual(evaluate(args), 1)
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual([r["body"]["userId"] for r in requests], ["alice", "bob"])
        self.assertNotIn("relevant", json.dumps(requests))
        row = json.loads((out / "summary.json").read_text())
        self.assertEqual(row["outcomes"], {"ok": 1, "rank_missing": 1})
        self.assertEqual(row["metrics"]["recall"], 0.5)


class RecordedResultsTest(unittest.TestCase):
    def test_recorded_baselines_use_the_same_cohort_and_keep_failed_windows(self):
        folder = ROOT / "evaluation/results/v0.2.2"
        reference = json.loads((folder / "popularity-1.json").read_text())
        rendered = (folder / "README.md").read_text()
        for path in folder.glob("*.json"):
            row = json.loads(path.read_text())
            self.assertEqual(row["split"], reference["split"])
            self.assertEqual(row["cases"], sum(row["outcomes"].values()))
            self.assertEqual(row["errors"], row["cases"] - row["outcomes"]["ok"])
            values = " | ".join(
                f"{row['metrics'][m]:.6f}"
                for m in ("precision", "recall", "hit_rate", "mrr", "ndcg", "coverage", "diversity")
            )
            self.assertIn(
                f"| [{path.stem}]({path.name}) | {row['outcomes']['ok']} | {row['hits']} | {values} |",
                rendered,
            )
            if row["errors"]:
                with self.assertRaises(ValueError):
                    compare(row, row)
