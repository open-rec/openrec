"""Offline regression tests for the protocol, including an ephemeral HTTP endpoint."""

import csv
import json
import math
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qsl, urlsplit

from evaluation import ROOT
from evaluation.analysis.metrics import Summary, at_k
from evaluation.analysis.paired import diagnose
from evaluation.data.dataset import FIXTURE, load, prepare
from evaluation.run import compare, evaluate, popularity
from evaluation.serving.boards import BOARDS, PROTOCOL, tab_request
from evaluation.tests import RESULTS


class ShellTest(unittest.TestCase):
    def test_helper_entry_points(self):
        for module in (
            "evaluation.news", "evaluation.news.report", "evaluation.news.visibility",
            "evaluation.strategies", "evaluation.strategies.policies", "evaluation.serving.pressure",
        ):
            with self.subTest(module=module):
                result = subprocess.run(
                    [sys.executable, "-m", module, "--help"], cwd=ROOT,
                    text=True, capture_output=True, timeout=15,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("--help", result.stdout)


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
                    patch("evaluation.run.verify_model", return_value=("model", {})),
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

    def test_web_tabs_use_display_order_and_isolate_failures(self):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                url = urlsplit(self.path)
                if url.path == "/ready":
                    result = {"ready": True, "warmedRoutes": ["item:default", "item:trial"]}
                elif url.path == "/api/config":
                    result = {"exposureMode": "viewport", "recServer": origin}
                else:
                    params = dict(parse_qsl(url.query))
                    calls.append((url.path, params))
                    board = url.path.rsplit("/", 1)[-1]
                    user = params["userId"]
                    # The DAG put the already seen, lower-scoring card first.
                    # Reranking or local filtering would incorrectly improve MRR.
                    items = [
                        {
                            "id": item,
                            "scene": "s",
                            "score": score,
                            "resolved": True,
                            "recallFrom": "item_cf" if board == "guess" else board,
                            "rankScore": score if board == "guess" and user == "alice" else None,
                        }
                        for item, score in (("a", 0), ("b", 1))
                    ]
                    if board == "hot" and user == "alice":
                        items = []
                    result = {
                        "tab": board,
                        "userId": user,
                        "scene": "s",
                        "personalized": board == "guess",
                        "items": items,
                        "count": len(items),
                        "experiment": params["ab"],
                    }
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            origin = f"http://127.0.0.1:{server.server_port}"
            args = SimpleNamespace(
                mode="cluster",
                k=2,
                split=self.split,
                timeout=2,
                query=None,
                output=self.root / "product",
                server=origin,
                web=origin,
                distribution_root=ROOT,
                model_root=None,
                board="all",
                experiment="trial",
                save_lists=True,
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with (
                    patch("evaluation.run.verify_model", return_value=("model", {})),
                    patch("evaluation.run.verify_runtime", return_value={
                        "graph": {"version": "v1"},
                        "ranker": {"feature_cutoff_time": 10, "family": "lr",
                                   "validation_auc": 0.8, "minimum_auc": 0.7},
                    }),
                    patch("builtins.print"),
                ):
                    self.assertEqual(evaluate(args), 1)
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(
            calls,
            [
                (
                    f"/api/tab/{board}",
                    {
                        "scene": "s",
                        "userId": uid,
                        "size": "2",
                        "ab": "trial" if board == "guess" else "default",
                    },
                )
                for board in ("guess", "hot", "new")
                for uid in ("alice", "bob")
            ],
        )
        report = json.loads((args.output / "summary.json").read_text())
        self.assertEqual(report["protocol"], PROTOCOL)
        rows = report["boards"]
        history = rows["guess"]["history"]
        self.assertEqual(history["item_cohorts"]["new_history"]["hits"], 2)
        self.assertEqual(history["item_cohorts"]["new_history"]["cards"], 4)
        self.assertEqual(rows["guess"]["ranked_cards"], 2)
        self.assertEqual(rows["guess"]["metrics"]["mrr"], 0.5)
        self.assertEqual(rows["guess"]["metrics"]["recall"], 1)
        self.assertEqual(rows["hot"]["outcomes"], {"empty": 1, "ok": 1})
        self.assertEqual(rows["hot"]["metrics"]["recall"], 0.5)
        self.assertEqual(rows["hot"]["mean_training_clicks"], 1.5)
        self.assertEqual(rows["new"]["published_24h_share"], 1)
        self.assertEqual(rows["new"]["mean_age_hours"], 99 / 3600)
        self.assertIn("rank_score_share = 0.500000", (args.output / "report.md").read_text())
        with self.assertRaisesRegex(ValueError, "hot"):
            compare(report, report)
        self.assertIn("trial / lr / v1 → trial / lr / v1", compare(report, report, "guess"))
        pairs = diagnose(self.split, args.output, args.output)
        self.assertEqual(pairs["identical_order"], 2)
        lists = args.output / "guess.jsonl"
        self.assertNotIn("alice", lists.read_text())
        self.assertEqual(lists.stat().st_mode & 0o077, 0)
        lists.write_text(lists.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "modified"):
            diagnose(self.split, args.output, args.output)

    def test_tab_preflight_requires_read_only_web_and_matching_route(self):
        args = SimpleNamespace(
            mode="cluster",
            k=2,
            split=self.split,
            timeout=2,
            query=None,
            output=self.root / "product",
            server="http://localhost:1",
            web="http://localhost:2",
            distribution_root=ROOT,
            model_root=None,
            board="guess",
            experiment="trial",
        )
        for warmed, mode, backend, message in [
            ("default", "viewport", args.server, "item:trial"),
            ("trial", "server", args.server, "viewport"),
            ("trial", "viewport", args.web, "recServer"),
        ]:
            with (
                self.subTest(message=message),
                patch("evaluation.run.verify_model", return_value=("model", {})),
                patch(
                    "evaluation.run.get",
                    return_value=json.dumps({"ready": True, "warmedRoutes": ["item:" + warmed]}),
                ),
                patch(
                    "evaluation.serving.boards.get",
                    return_value=json.dumps({"exposureMode": mode, "recServer": backend}),
                ),
                self.assertRaisesRegex(ValueError, message),
            ):
                evaluate(args)
            self.assertFalse(args.output.exists())

    def test_tab_responses_reject_invalid_lists_and_exposure_writes(self):
        case = {"user": "alice", "scene": "s"}
        item = {"id": "a", "score": 1.0, "scene": "s", "resolved": True, "recallFrom": "hot"}
        data = {
            "tab": "hot",
            "scene": "s",
            "personalized": False,
            "experiment": "default",
            "userId": "alice",
            "count": 1,
            "items": [item],
        }
        client = Mock()
        response = client.getresponse.return_value
        response.status = 200
        for change, outcome in [
            ({"experiment": "trial"}, "wrong_route"),
            ({"items": [{**item, "recallFrom": "new"}]}, "wrong_route"),
            ({"items": [{**item, "scene": "other"}]}, "unresolved_card"),
            ({"items": [{**item, "resolved": False}]}, "unresolved_card"),
            ({"count": 2, "items": [item, item]}, "duplicate_items"),
            ({"items": [{**item, "score": float("nan")}]}, "malformed"),
            ({"count": 0}, "malformed"),
        ]:
            response.read.return_value = json.dumps({**data, **change})
            self.assertEqual(tab_request(client, "hot", case, 2, "default"), (outcome, []))
        response.read.return_value = json.dumps({**data, "exposeReported": 1})
        with self.assertRaisesRegex(ValueError, "exposures"):
            tab_request(client, "hot", case, 2, "default")


class RecordedResultsTest(unittest.TestCase):
    def test_recorded_baselines_use_the_same_cohort_and_keep_failed_windows(self):
        folder = RESULTS / "v0.2.2"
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

    def test_tab_reports_compare_only_the_same_final_list(self):
        folder = RESULTS / "v0.2.2"
        base = json.loads((folder / "tabs/cluster-1.json").read_text())
        guess = {**base["boards"]["guess"], "experiment": "candidate"}
        candidate = {**base, "distribution": "0.2.3-dev", "boards": {"guess": guess}}
        text = compare(base, candidate, board="guess")
        self.assertIn("0.2.2 → 0.2.3-dev", text)
        self.assertIn("default → candidate", text)
        self.assertNotIn("Popular", text)
        with self.assertRaises(ValueError):
            compare(base, candidate)
        with self.assertRaises(ValueError):
            compare(base, candidate, "hot")
        with self.assertRaises(ValueError):
            compare(base, json.loads((folder / "cluster-1.json").read_text()))
        for change in (
            {"mode": "standalone"},
            {"k": 5},
            {"timeout": 10},
            {"split": {}},
            {"protocol": "v2"},
        ):
            with self.assertRaises(ValueError):
                compare(base, {**candidate, **change}, board="guess")

    def test_recorded_product_baselines(self):
        folder = RESULTS / "v0.2.2/tabs"
        rendered = (folder / "README.md").read_text()
        reference = json.loads((folder / "cluster-1.json").read_text())
        for mode in ("standalone", "cluster"):
            for run in range(1, 4):
                name = f"{mode}-{run}"
                report = json.loads((folder / f"{name}.json").read_text())
                self.assertEqual(report["mode"], mode)
                self.assertEqual(report["protocol"], PROTOCOL)
                self.assertEqual(report["distribution"], "0.2.2")
                self.assertEqual(report["cases_with_prior_click"], 167)
                self.assertEqual(report["split"], reference["split"])
                self.assertEqual(report["model_sha256"], reference["model_sha256"])
                self.assertEqual(report["boards"].keys(), BOARDS.keys())
                for tab, row in report["boards"].items():
                    self.assertEqual(row["cases"], report["split"]["cases"])
                    self.assertEqual(row["positives"], 908)
                    self.assertEqual(sum(row["outcomes"].values()), row["cases"])
                    self.assertEqual(row["errors"], row["cases"] - row["outcomes"]["ok"])
                    self.assertEqual(row["cards"], report["k"] * row["full_lists"])
                    if tab == "guess":
                        self.assertEqual(row["experiment"], "default")
                        self.assertEqual(row["ranked_cards"], row["cards"] if mode == "cluster" else 0)
                    else:
                        self.assertEqual(row, reference["boards"][tab])
                    if row["errors"]:
                        with self.assertRaises(ValueError):
                            compare(report, report, tab)
                    else:
                        self.assertIn(BOARDS[tab], compare(report, report, tab))
                    label = f"[{name}]({name}.json)" if tab == "guess" else BOARDS[tab]
                    values = " | ".join(
                        f"{row['metrics'][m]:.6f}"
                        for m in (
                            "precision",
                            "recall",
                            "hit_rate",
                            "mrr",
                            "ndcg",
                            "coverage",
                            "diversity",
                        )
                    )
                    self.assertIn(
                        f"| {label} | {row['outcomes']['ok']} | {row['hits']} | {values} |", rendered
                    )
