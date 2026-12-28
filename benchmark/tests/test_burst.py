"""Loopback checks for fresh-connection item bursts."""

import threading
import unittest
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

from benchmark.load.burst import errors, run
from benchmark.tests.server import LocalHandler


class BurstTest(unittest.TestCase):
    def test_graph_failures_and_short_lists_are_independent(self):
        row = {"attempts": 2, "full_lists": 2, "graph_counter_deltas": {"executions": 2}}
        self.assertFalse(errors(row))
        for graph in (None, {"executions": 1}, {"executions": 2, "TIMED_OUT NewNode": 1}):
            self.assertTrue(errors(dict(row, graph_counter_deltas=graph)))
        self.assertTrue(errors(dict(row, full_lists=1)))

    def test_each_wave_checks_its_own_graph_and_issues_each_request_once(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), LocalHandler) as server:
            server.requests = []
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                result = run(SimpleNamespace(mode="cluster", server=url, console=url,
                                             timeout=3, clients=2, waves=2, idle=0, offset=1))
            finally:
                server.shutdown()
                thread.join(timeout=5)
        self.assertCountEqual(server.requests, [("/api/recommend", f"benchmark-{i}") for i in range(1, 5)])
        first, second = result["waves"]
        self.assertEqual(first["outcomes"], {"ok": 1, "rank_missing": 1})
        self.assertEqual(first["graph_counter_deltas"], {"TIMED_OUT NewNode": 1, "executions": 2})
        self.assertEqual(second["graph_counter_deltas"], {"executions": 2})
        self.assertEqual(len(first["errors"]), 2)
        self.assertEqual(len(second["errors"]), 1)  # single-item replies are short
