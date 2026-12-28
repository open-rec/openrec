import unittest
from unittest.mock import Mock, patch

from benchmark.cluster.endurance import summarize_windows
from benchmark.cluster.refresh import (
    PROBE_ITEMS,
    check_probe_fixture,
    settle_counts,
    stats,
    switch_schedule,
    validation_errors,
)


def result():
    return {
        "case": "mixed", "items": 1, "totals_match": True,
        "recommendations": {"attempts": 10, "full_lists": 10, "graph_counter_deltas": {"executions": 10}},
        "rank_metrics": {'openrec_rank_delta_batches_total{result="published",target_type="item"}': 2},
        "visibility_ms": {k: {"n": 1} for k in ("new", "rank", "all_clicks")},
        "initial": {"a": .2}, "final": {"a": .2},
        "operations": [
            {"operation": "refresh", "start_s": 3, "end_s": 5},
            {"operation": "fm", "start_s": 4, "end_s": 7, "scores": {"a": .3}},
            {"operation": "refresh", "start_s": 18, "end_s": 20},
            {"operation": "lr", "start_s": 19, "end_s": 23, "scores": {"a": .2}},
        ],
    }


class ClusterValidationTest(unittest.TestCase):
    def test_model_probes_require_fixed_feature_windows(self):
        db = Mock()
        db.mget.return_value = [b'{}', None, b'{"recentEventStats":{}}', b'{}']
        check_probe_fixture(db, PROBE_ITEMS)
        db.mget.assert_called_once_with(["feature:user:{user_4108}", "feature:item:{item_75}",
                                         "feature:item:{item_1}", "feature:item:{item_2}"])
        for index, bucket in ((0, b'{"recentEventStats":{"1":{}}}'), (2, b'{"recentEventTimeCounts":{"1":1}}')):
            db.mget.return_value = [b'{}'] * 4
            db.mget.return_value[index] = bucket
            with self.assertRaisesRegex(ValueError, "live event buckets"):
                check_probe_fixture(db, PROBE_ITEMS)
        with self.assertRaisesRegex(ValueError, "distinct"):
            check_probe_fixture(db, ["a", "a", "b"])

    @patch("benchmark.cluster.refresh.time.sleep")
    @patch("benchmark.cluster.refresh.event_counts", side_effect=[[2], [0, 1], [2], [1, 1]])
    def test_waits_for_late_user_projection(self, counts, sleep):
        check = settle_counts(None, ["i"], ["a", "b"], float("inf"))
        self.assertTrue(check["totals_match"])
        self.assertEqual(check["count_check"]["initial_mismatches"], {"items": 0, "users": 1})
        self.assertEqual(check["count_check"]["final_mismatches"], {"items": 0, "users": 0})
        sleep.assert_called_once_with(.2)

    def test_missing_and_duplicate_clicks_still_fail(self):
        for rows, deadline in (([[1], [0]], 0), ([[2], [1]], float("inf"))):
            with patch("benchmark.cluster.refresh.event_counts", side_effect=rows):
                check = settle_counts(None, ["i"], ["a"], deadline)
            self.assertFalse(check["totals_match"])
            self.assertEqual(sum(check["count_check"]["final_mismatches"].values()), 1)

    def test_valid_overlap(self):
        self.assertEqual(validation_errors(result()), [])

    def test_contaminated_probes_fail_even_when_scores_match(self):
        run = result()
        run["probe_error"] = "probe received live events"
        self.assertEqual(validation_errors(run), [run["probe_error"]])

    def test_hidden_fallback_and_missing_visibility(self):
        run = result()
        run["recommendations"]["graph_counter_deltas"]["TIMED_OUT NewNode"] = 1
        run["visibility_ms"]["rank"]["n"] = 0
        run["totals_match"] = False
        self.assertEqual(len(validation_errors(run)), 3)

    def test_switch_requires_overlap_and_probe_change(self):
        run = result()
        run["operations"][0]["end_s"] = 4
        run["operations"][1]["scores"] = run["initial"]
        self.assertEqual(len(validation_errors(run)), 2)

    def test_scheduled_refresh_must_have_published(self):
        run = result()
        run["case"] = "scheduled"
        self.assertEqual(validation_errors(run), ["no scheduled item refresh"])
        run["rank_metrics"]['openrec_rank_background_refresh_total{result="success",target_type="item"}'] = 2
        self.assertEqual(validation_errors(run), [])
        run["rank_metrics"]['openrec_rank_delta_batches_total{result="error",target_type="user"}'] = 1
        self.assertTrue(validation_errors(run))

    def test_repeated_cycles_validate_each_activation(self):
        self.assertEqual(list(switch_schedule(60, 2)),
                         [(3, "fm"), (18, "lr"), (33, "fm"), (48, "lr")])
        run = result()
        run["cycles"] = 2
        self.assertIn("incomplete full refresh schedule", validation_errors(run))
        run["operations"].extend(dict(op, start_s=op["start_s"] + 30, end_s=op["end_s"] + 30)
                                 for op in list(run["operations"]))
        self.assertEqual(validation_errors(run), [])
        run["operations"][-1]["scores"] = {"a": .3}
        self.assertIn("model switch or rollback probe failed", validation_errors(run))

    def test_missing_or_zero_scores_never_count_as_a_switch(self):
        for invalid in ({}, {"b": .4}, {"a": 0}, {"a": float("nan")}):
            run = result()
            run["operations"][1]["scores"] = invalid
            self.assertIn("model switch or rollback probe failed", validation_errors(run))

    def test_nearest_rank(self):
        self.assertEqual(stats([]), {"n": 0})
        self.assertEqual(stats(range(1, 21)), {"n": 20, "p50": 10, "p95": 19, "max": 20})


class EnduranceTest(unittest.TestCase):
    def window(self, scene):
        run = result()
        run.update(case="scheduled", request_prefix=scene, cycles=1, readers=2, inputs={}, items=30, clicks=60)
        run["operations"] = run["operations"][1::2]
        run["rank_metrics"]['openrec_rank_background_refresh_total{result="success",target_type="item"}'] = 1
        run["recommendations"].update(elapsed_seconds=30, concurrency=8, p99_ms=22, outcomes={"ok": 10})
        for probe in run["visibility_ms"].values():
            probe["n"] = 30
        return run

    def test_totals_use_measured_time_and_worst_window_p99(self):
        a, b = self.window("a"), self.window("b")
        b["recommendations"].update(elapsed_seconds=40, p99_ms=180)
        summary = summarize_windows([a, b], 2, 30)
        self.assertEqual(summary["validation_errors"], [])
        self.assertEqual(summary["full_lists_per_second"], .29)
        self.assertEqual(summary["worst_window_p99_ms"], 180)
        self.assertEqual(summary["clicks"], 120)

    def test_never_omit_degraded_or_incomplete_windows(self):
        a, b = self.window("a"), self.window("a")
        b["recommendations"]["graph_counter_deltas"]["TIMED_OUT RankNode"] = 1
        b["recommendations"].update(elapsed_seconds=22, concurrency=4)
        b["clicks"] = 58
        errors = summarize_windows([a, b], 3, 30)["validation_errors"]
        for reason in ["expected 3", "nodes degraded", "duplicate", "workload", "short", "write load"]:
            self.assertTrue(any(reason in error for error in errors), reason)

    def test_rejects_different_probe_sets_between_windows(self):
        first, second = self.window("a"), self.window("b")
        for scores in [second["initial"], second["final"], *(op["scores"] for op in second["operations"])]:
            scores["b"] = scores.pop("a")
        self.assertEqual(summarize_windows([first, second], 2, 30)["validation_errors"],
                         ["window 2: workload changed"])
