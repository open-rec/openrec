"""Offline protocol tests including the shell entry point against a loopback server."""

import csv
import json
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree

from compare import comparison, comparison_svg
from report import Sample, assess, findings, graph_counts, graph_delta, summarize
from run import ROOT, classify, levels, payload, workload


def response(items):
    return json.dumps({"code": 200, "status": True, "data": {"results": items}}).encode()


class ProtocolTest(unittest.TestCase):
    def test_fixture(self):
        users, inputs = workload(ROOT / "data/test")
        self.assertEqual(len(users), len(set(users)))
        self.assertGreaterEqual(len(users), 3300)
        self.assertNotIn("user_0", users)
        self.assertEqual(inputs["user.csv"]["rows"], 10000)
        body = json.loads(payload(users[0], 0))["body"]
        self.assertEqual(body["userId"], users[0])
        self.assertEqual(body["params"], {"ab": "default", "query": "item"})
        self.assertFalse(body["debug"])

    def test_zero_is_a_rank_score_and_partial_ranking_is_degraded(self):
        ranked = {"id": "a", "score": 1, "rankScore": 0}
        plain = {"id": "b", "score": 2}
        self.assertEqual(classify(200, response([ranked]), "cluster"), ("ok", 1))
        self.assertEqual(classify(200, response([ranked, plain]), "cluster"), ("rank_missing", 2))
        self.assertEqual(classify(200, response([ranked]), "standalone"), ("unexpected_rank", 1))
        self.assertEqual(classify(200, response([plain]), "standalone"), ("ok", 1))
        for invalid in (False, None, "0.5", float("nan"), float("inf")):
            ranked["rankScore"] = invalid
            self.assertEqual(classify(200, response([ranked]), "cluster")[0], "rank_missing")

    def test_failures_are_not_useful_throughput(self):
        item = {"id": "a", "score": 1}
        for status, raw, expected in [
            (500, b"", "http_500"),
            (200, b"oops", "malformed"),
            (200, b'{"code":200,"status":false}', "business_error"),
            (200, response(None), "malformed"),
            (200, response([]), "empty"),
            (200, response([{}]), "malformed"),
            (200, response([item, item]), "duplicate_items"),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(classify(status, raw, "standalone")[0], expected)

    def test_elapsed_time_is_wall_clock_and_percentiles_include_failures(self):
        samples = [Sample(0, 0, 4000000, "ok", 12), Sample(1, 1000000, 11000000, "timeout", 0)]
        row = summarize(2, [Sample(0, 0, 999999999, "empty", 0)], samples, None, None, 0.001)
        self.assertEqual(row["qps"], 181.82)
        self.assertEqual(row["valid_qps"], 90.91)
        self.assertEqual((row["p50_ms"], row["p95_ms"], row["p99_ms"]), (4, 10, 10))
        self.assertEqual(row["warmup_outcomes"], {"empty": 1})
        self.assertIsNone(row["graph_counter_deltas"])

    def test_findings_surface_warmup_and_graph_issues_even_with_full_lists(self):
        warm = [Sample(0, 0, 1, "http_500", 0)]
        samples = [Sample(i, 1, 1000001, "ok", 12) for i in (1, 2)]
        row = summarize(2, warm, samples, None, None, 0.0001)
        report = {"levels": [row], "min_valid_rate": 0.99,
                  "assessment": assess([row], 0.99, True, 2)}
        messages = list(findings(report))
        self.assertIn("Warmup failures at 2 clients — http_500 × 1", messages)
        self.assertIn("Graph counters unavailable at 2 clients", messages)
        row["graph_counter_deltas"] = {"executions": 3, "TIMED_OUT NewNode": 1}
        messages = list(findings(report))
        self.assertIn("Graph events at 2 clients — TIMED_OUT NewNode × 1", messages)
        self.assertIn("Graph count mismatch at 2 clients — 3 executions for 2 attempts", messages)
        self.assertEqual(report["assessment"]["best_passing_clients"], 2)
        self.assertEqual(row["full_lists"], 2)

    def test_graph_metrics_exclude_warmup_and_user_routes(self):
        metrics = graph_counts("""
openrec_graph_executions_total{ab="warmup",target="item"} 42
openrec_graph_executions_total{target="item",ab="default",deadline="false"} 12.0
openrec_graph_executions_total{target="item",ab="default",deadline="true"} 1.0
openrec_graph_node_executions_total{node="x.RankNode",target="item",status="TIMED_OUT"} 3.0
openrec_graph_node_executions_total{node="x.RankNode",target="user",status="TIMED_OUT"} 6.0
""")
        self.assertEqual(metrics, {"executions": 13, "deadline_exceeded": 1, "TIMED_OUT RankNode": 3})
        self.assertIsNone(graph_counts("# a different exporter"))

    def test_first_burst_after_only_readiness_probes(self):
        probe = 'openrec_graph_executions_total{target="item",ab="warmup"} 4.0'
        first = 'openrec_graph_executions_total{target="item",ab="default"} 100.0'
        baseline = graph_counts(probe)
        current = graph_counts(first + "\n" + probe)
        self.assertEqual(graph_delta(baseline, current), {"executions": 100})
        self.assertIsNone(graph_delta(current, baseline))  # counter reset
        self.assertIsNone(graph_counts(probe.replace("item", "user")))
        self.assertIsNone(graph_counts(probe.replace("warmup", "experimental")))


class DiscoveryTest(unittest.TestCase):
    def test_ramp_doubles_and_measures_the_exact_cap(self):
        args = SimpleNamespace(concurrency=[1, 4, 16], max_concurrency=100, fixed=False)
        self.assertEqual(list(levels(args)), [1, 4, 16, 32, 64, 100])
        args.fixed = True
        self.assertEqual(list(levels(args)), [1, 4, 16])

    @staticmethod
    def level(clients, qps, latency, valid=1000, cpu=10):
        return {
            "concurrency": clients,
            "valid_qps": qps,
            "p95_ms": latency,
            "attempts": 1000,
            "valid": valid,
            "outcomes": {},
            "driver_cpu_percent_of_core": cpu,
        }

    def test_plateau_needs_two_higher_loads_and_tail_growth(self):
        levels = [self.level(4, 100, 50), self.level(8, 104, 80, 980)]
        self.assertIsNone(assess(levels, 0.99, False, 128)["stop"])
        for scenario in [self.level(16, 130, 200), self.level(16, 101, 52)]:
            self.assertIsNone(assess(levels + [scenario], 0.99, False, 128)["stop"])
        levels.append(self.level(16, 102, 160, 990))
        self.assertEqual(
            assess(levels, 0.99, False, 128),
            {"stop": "plateau", "peak_valid_qps_clients": 8, "best_passing_clients": 16},
        )
        self.assertIsNone(assess(levels, 0.99, True, 128)["stop"])

    def test_latency_budget_keeps_ramping_but_changes_qualified_peak(self):
        rows = [dict(self.level(4, 90, 30), p99_ms=50), dict(self.level(8, 130, 50), p99_ms=90)]
        result = assess(rows, 0.99, False, 64, 50)
        self.assertEqual(result["best_passing_clients"], 4)
        self.assertEqual(result["peak_valid_qps_clients"], 8)
        self.assertIsNone(result["stop"])

    def test_limit_and_client_pressure_are_not_saturation(self):
        high = self.level(32, 300, 150)
        self.assertEqual(assess([high], 0.99, False, 32)["stop"], "concurrency_limit")
        high["driver_cpu_percent_of_core"] = 95
        self.assertEqual(assess([high], 0.99, False, 64)["stop"], "driver_cpu_limit")
        low = self.level(16, 100, 200, 800)
        result = assess([low], 0.99, False, 64)
        self.assertEqual(result["stop"], "overload")
        self.assertIsNone(result["best_passing_clients"])
        low["outcomes"] = {"transport_error": 200}
        self.assertEqual(assess([low], 0.99, False, 64)["stop"], "transport_limit")


class VersionComparisonTest(unittest.TestCase):
    @staticmethod
    def baseline():
        path = ROOT / "benchmark/results/v0.2.1/standalone-confirm.json"
        return json.loads(path.read_text())

    def test_latency_gate_is_matched_and_visible(self):
        a, b = self.baseline(), self.baseline()
        a["max_p99_ms"] = 100
        with self.assertRaisesRegex(ValueError, "max_p99_ms"):
            comparison(a, b)
        b["max_p99_ms"] = 100
        self.assertIn("| 24 | 265.52 → 265.52 | — |", comparison(a, b))
        self.assertIn("P99 &gt; 100 ms", comparison_svg(a, b))

    def test_only_report_gains_at_matched_valid_levels(self):
        before, after = self.baseline(), self.baseline()
        after["levels"][1]["valid_qps"] *= 1.5
        after["levels"][2]["valid"] = 7800
        table = comparison(before, after)
        chart = ElementTree.fromstring(comparison_svg(before, after))
        self.assertEqual(len(chart.findall(".//{*}polyline")), 4)
        self.assertTrue(chart.findall(".//{*}circle[@fill='white']"))
        self.assertIn("| 24 | 265.52 → 398.28 | +50.0% |", table)
        self.assertIn("| 32 | 260.94 → 260.94 | — |", table)

    def test_published_comparisons_match_recorded_measurements(self):
        results = ROOT / "benchmark/results"
        current = results / "v0.2.2"
        report = (current / "README.md").read_text(encoding="utf-8")
        for mode in ("standalone", "cluster"):
            with self.subTest(mode=mode):
                filename = f"{mode}-confirm.json"
                before = json.loads((results / "v0.2.1" / filename).read_bytes())
                after = json.loads((current / filename).read_bytes())
                self.assertEqual(after["mode"], mode)
                self.assertIn(comparison(before, after), report)
                chart = (current / f"{mode}-comparison.svg").read_text(encoding="utf-8")
                self.assertEqual(comparison_svg(before, after), chart)

    def test_stability_update_distinguishes_builds_and_preserves_repeat_data(self):
        base = ROOT / "benchmark/results/v0.2.2"
        before = json.loads((base / "initial/standalone-confirm.json").read_bytes())
        after = json.loads((base / "standalone-confirm.json").read_bytes())
        self.assertEqual(before["distribution"], after["distribution"])
        self.assertNotEqual(before["rec_server_ref"], after["rec_server_ref"])
        chart = comparison_svg(before, after)
        for data in (before, after):
            self.assertIn(data["rec_server_ref"][:7], chart)
        self.assertEqual(chart, (base / "standalone-stability.svg").read_text(encoding="utf-8"))
        diagnostics = json.loads((base / "standalone-stability.json").read_bytes())
        runs = {run["trial"] for run in diagnostics["published_runs"]}
        self.assertEqual(runs, {path.name for path in base.glob("standalone*.json")
                                if path.name != "standalone-stability.json"})
        for run in diagnostics["published_runs"]:
            summary = json.loads((base / run["trial"]).read_bytes())
            self.assertEqual(summary["rec_server_ref"], after["rec_server_ref"])
            self.assertEqual(len(run["levels"]), len(summary["levels"]))
            for level, row in zip(run["levels"], summary["levels"]):
                for field in ("concurrency", "outcomes", "p99_ms", "valid_qps"):
                    self.assertEqual(level[field], row[field])
                self.assertEqual(row["attempts"], row["graph_counter_deltas"]["executions"])
                self.assertEqual(row["valid"], row["full_lists"])

    def test_refuse_cross_mode_and_incompatible_runs(self):
        base = self.baseline()
        for key, value in (("mode", "cluster"), ("fixture", {}), ("top_k", 5),
                           ("min_valid_rate", 0.9), ("fixed", False), ("warmup_per_level", 5)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                comparison(base, {**base, key: value})
        with self.assertRaisesRegex(ValueError, "incomplete"):
            comparison(base, {**base, "levels": base["levels"][:-1]})
        with self.assertRaisesRegex(ValueError, "incomplete"):
            comparison(base, {**base, "assessment": {"stop": None}})

    def test_appending_loads_is_safe_but_shifting_users_is_not(self):
        base = self.baseline()
        shorter = {**base, "levels": base["levels"][:-1], "schedule": base["schedule"][:-1]}
        self.assertNotIn("| 128 |", comparison(shorter, base))
        shifted = {**base, "levels": base["levels"][1:], "schedule": base["schedule"][1:]}
        with self.assertRaisesRegex(ValueError, "same concurrency"):
            comparison(base, shifted)


class LocalHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def send(self, body):
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self.send(b'{"status":"ok","mode":"cluster","rec_server":"ready"}')
        elif self.path == "/ready":
            self.send(b'{"ready":true,"warmedRoutes":["item:default"]}')
        elif self.path == "/actuator/prometheus":
            n = len(self.server.requests)
            self.send((f'openrec_graph_executions_total{{target="item",ab="default"}} {n}\n'
                       f'openrec_graph_node_executions_total{{target="item",node="NewNode",'
                       f'status="TIMED_OUT"}} {int(n > 0)}\n').encode())
        else:
            self.send(b"")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, body["requestId"]))
        item = {"id": "item_5", "score": 0.25, "rankScore": 0.0}
        if body["requestId"] == "benchmark-2":
            item.pop("rankScore")
        self.send(response([item]))


class ShellTest(unittest.TestCase):
    def test_preflight_warmup_output_and_no_retries(self):
        with (
            ThreadingHTTPServer(("127.0.0.1", 0), LocalHandler) as server,
            tempfile.TemporaryDirectory() as tmp,
        ):
            server.requests = []
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}"
            out = Path(tmp) / "report"

            def invoke(mode, target=out, *, fixed=True, extra=()):
                return subprocess.run(
                    [
                        str(ROOT / "benchmark/run.sh"),
                        mode,
                        "--server",
                        url,
                        "--console",
                        url,
                        *(["--fixed"] if fixed else []),
                        "--concurrency",
                        "1",
                        "2",
                        "--requests",
                        "4",
                        "--warmup",
                        "1",
                        "--output",
                        str(target),
                        *extra,
                    ],
                    check=False,
                    cwd=tmp,
                    timeout=15,
                    text=True,
                    capture_output=True,
                )

            try:
                self.assertEqual(invoke("standalone").returncode, 2)
                self.assertFalse(server.requests)
                self.assertFalse(out.exists())
                result = invoke("cluster")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertCountEqual(
                    server.requests, [("/api/recommend", f"benchmark-{i}") for i in range(10)]
                )
                report = json.loads((out / "summary.json").read_text())
                manifest = json.loads((ROOT / "release/openrec.json").read_text())
                self.assertEqual(report["rank_engine_ref"], manifest["components"]["rank-engine"]["ref"])
                self.assertEqual(report["assessment"]["stop"], "fixed_complete")
                self.assertEqual(report["levels"][0]["outcomes"], {"ok": 3, "rank_missing": 1})
                self.assertEqual(report["levels"][1]["outcomes"], {"ok": 4})
                self.assertEqual(report["levels"][0]["warmup_graph_counter_deltas"],
                                 {"executions": 1, "TIMED_OUT NewNode": 1})
                self.assertEqual(report["levels"][0]["graph_counter_deltas"], {"executions": 4})
                self.assertEqual(report["levels"][1]["warmup_graph_counter_deltas"], {"executions": 1})
                self.assertIn("Warmup graph events", result.stdout)
                self.assertIn("Best at >= 99% valid", result.stdout)
                self.assertIn("rank_missing × 1", (out / "report.md").read_text(encoding="utf-8"))
                points = ElementTree.parse(out / "curve.svg").findall(".//{*}circle")
                self.assertEqual(len(points), 4)
                self.assertEqual(sum(p.get("fill") == "white" for p in points), 2)
                with (out / "samples.csv").open() as stream:
                    self.assertEqual(sum(r["phase"] == "measured" for r in csv.DictReader(stream)), 8)
                self.assertEqual(invoke("cluster").returncode, 2)
                self.assertEqual(len(server.requests), 10)

                # Discovery should stop after the first degraded level, before the cap.
                discovery = Path(tmp) / "discovery"
                result = invoke("cluster", discovery, fixed=False)
                self.assertEqual(result.returncode, 1, result.stderr)
                report = json.loads((discovery / "summary.json").read_text())
                self.assertEqual(report["assessment"]["stop"], "overload")
                self.assertIsNone(report["assessment"]["best_passing_clients"])
                self.assertEqual(len(report["levels"]), 1)
                self.assertEqual(len(server.requests), 15)

                gated = Path(tmp) / "gated"
                result = invoke("cluster", gated, extra=("--min-valid-rate", "0.7", "--max-p99-ms", "0.001"))
                self.assertEqual(result.returncode, 1, result.stderr)
                report = json.loads((gated / "summary.json").read_text())
                self.assertIsNone(report["assessment"]["best_passing_clients"])
                self.assertIn("P99 <= 0.001 ms", result.stdout)
                self.assertEqual(invoke("cluster", extra=("--max-p99-ms", "nan")).returncode, 2)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
