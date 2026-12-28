"""Regression tests for the strict, offline burst acceptance check."""

import json
import tempfile
import unittest
from pathlib import Path

from benchmark.reporting.check_sweep import check


class SweepAuditTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.samples = self.path / "samples.csv"
        self.samples.write_text("concurrency,phase,index,outcome,items\n"
                                "1,warmup,0,ok,12\n1,measured,1,ok,12\n", encoding="utf-8")
        self.level = {"concurrency": 1, "attempts": 1, "full_lists": 1, "outcomes": {"ok": 1},
                      "graph_counter_deltas": {"executions": 1}, "warmup_outcomes": {"ok": 1},
                      "warmup_graph_counter_deltas": {"executions": 1}}
        self.summary = {"protocol": "item-v1", "top_k": 12, "fixed": True, "schedule": [1],
                        "requests_per_level": 1, "warmup_per_level": 1, "levels": [self.level]}

    def audit(self):
        (self.path / "summary.json").write_text(json.dumps(self.summary), encoding="utf-8")
        return check(self.path)

    def test_completed_with_and_without_warmup(self):
        self.assertEqual(2, self.audit())
        self.summary["warmup_per_level"] = 0
        del self.level["warmup_graph_counter_deltas"]
        self.level["warmup_outcomes"] = {}
        self.samples.write_text("concurrency,phase,index,outcome,items\n1,measured,0,ok,12\n", encoding="utf-8")
        self.assertEqual(1, self.audit())

    def test_graph_degradation_fails_even_with_full_lists(self):
        self.level["warmup_graph_counter_deltas"]["TIMED_OUT NewNode"] = 1
        self.level["graph_counter_deltas"] = None
        with self.assertRaises(ValueError) as caught:
            self.audit()
        self.assertIn("warmup", str(caught.exception))
        self.assertIn("measured", str(caught.exception))

    def test_short_warmup_and_missing_samples(self):
        original = self.samples.read_text()
        for replacement in ("1,warmup,0,ok,11\n", "1,warmup,0,rank_missing,12\n", "", "1,warmup,1,ok,12\n"):
            self.samples.write_text(original.replace("1,warmup,0,ok,12\n", replacement))
            with self.assertRaises(ValueError):
                self.audit()

    def test_incomplete_sweep(self):
        self.summary["schedule"].append(8)
        with self.assertRaisesRegex(ValueError, "completed fixed"):
            self.audit()
