import unittest
from unittest.mock import Mock, patch

from benchmark.cluster.training import seed, training_config


class TrainingFixtureTest(unittest.TestCase):
    @patch("benchmark.cluster.training.time.sleep")
    @patch("benchmark.cluster.training.event_counts", return_value=[16] * 16)
    @patch("benchmark.cluster.training.push")
    def test_seed_only_inserts_isolated_training_rows(self, send, counts, sleep):
        db = Mock()
        db.exists.return_value = 32
        configs = seed(Mock(), db)
        batches = [call.args[1:] for call in send.call_args_list]
        self.assertEqual([kind for kind, rows in batches], ["user", "item"] + ["event"] * 4)
        self.assertEqual([len(rows) for kind, rows in batches], [16, 16, 64, 64, 64, 64])
        events = [event for kind, rows in batches[2:] for event in rows]
        self.assertEqual(sum(e["type"] == "click" for e in events), 86)
        self.assertEqual(len({e["eventId"] for e in events}), 256)
        self.assertEqual({e["scene"] for e in events}, {configs["lr"]["scene"]})
        self.assertEqual(configs["lr"]["scene"], configs["fm"]["scene"])
        self.assertEqual([call.args[1] for call in counts.call_args_list], ["user", "item"])

    def test_config_uses_utc_and_distinct_feature_selections(self):
        lr = training_config("fit", 86399, "lr")
        fm = training_config("fit", 86400, "fm")
        self.assertEqual(lr["business_date"], "1970-01-01")
        self.assertEqual(fm["business_date"], "1970-01-02")
        self.assertNotEqual(lr["feature_selection"], fm["feature_selection"])
