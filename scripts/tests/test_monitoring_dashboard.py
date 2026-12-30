"""Contract for the provisioned OpenRec dashboard in both deployment modes."""

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = ROOT / "deploy/platform/monitoring/grafana/json/rec-server-api.json"


class MonitoringDashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dashboard = json.loads(DASHBOARD.read_text())
        cls.panels = {panel["id"]: panel for panel in cls.dashboard["panels"]}

    def test_avoid_unlabelled_fallback_series(self):
        for panel in self.panels.values():
            for target in panel["targets"]:
                self.assertNotIn("or vector(0)", target["expr"], panel["title"])

    def test_status_is_current_and_names_targets(self):
        for number in (11, 20):
            panel = self.panels[number]
            self.assertEqual(panel["options"]["textMode"], "value_and_name")
            for target in panel["targets"]:
                self.assertTrue(target["instant"])
                self.assertFalse(target["range"])
        status = self.panels[11]["targets"][0]
        self.assertIn("count by (job)", status["expr"])
        self.assertIn("$component", status["expr"])
        self.assertEqual(status["legendFormat"], "{{job}}")
        variable = next(v for v in self.dashboard["templating"]["list"] if v["name"] == "component")
        self.assertIn("label_values(up{", variable["query"]["query"])
        models = self.panels[20]["targets"]
        for target in ("user", "item"):
            self.assertTrue(any('target_type="' + target + '"' in q["expr"] for q in models))
        self.assertTrue(all("openrec_rank_models_loaded" in q["expr"] for q in models))

    def test_percentages_have_bounded_axes_and_positive_denominators(self):
        for number in (8, 10, 14):
            field = self.panels[number]["fieldConfig"]["defaults"]
            self.assertEqual((field["unit"], field["min"], field["max"]), ("percentunit", 0, 1))
        errors = self.panels[10]["targets"][0]["expr"]
        self.assertIn("openrec_api_errors_total", errors)
        self.assertIn("openrec_api_latency_seconds_count", errors)
        self.assertIn("or on(ab)", errors)
        self.assertIn("> 0", errors)
        shards, heap = self.panels[14]["targets"]
        for state in ("active", "unassigned", "initializing"):
            self.assertIn("elasticsearch_cluster_health_" + state + "_shards", shards["expr"])
        self.assertIn("elasticsearch_jvm_memory_used_bytes", heap["expr"])
        self.assertIn("elasticsearch_jvm_memory_max_bytes", heap["expr"])
        self.assertEqual(heap["expr"].count('area="heap"'), 2)
        self.assertIn("> 0", heap["expr"])

    def test_rank_quality_tracks_real_lookups_and_execution(self):
        metrics = {
            21: ("candidate_feature_hits_total", "batch_size_sum"),
            22: ("source_user_feature_hits_total", "batch_size_count"),
            23: ("all_candidates_missing_total",),
            24: ("batch_size_bucket",),
            25: ("prediction_seconds_bucket",),
        }
        for number, names in metrics.items():
            panel = self.panels[number]
            query = panel["targets"][0]["expr"]
            self.assertIn("target_type,model_type", query)
            for name in names:
                self.assertIn("openrec_rank_" + name, query)
            if number in (21, 22):
                fields = panel["fieldConfig"]["defaults"]
                self.assertEqual((fields["unit"], fields["min"], fields["max"]), ("percentunit", 0, 1))
                self.assertIn("> 0", query)
            if number in (24, 25):
                self.assertIn("histogram_quantile(0.95", query)
                self.assertIn("le,target_type,model_type", query)
