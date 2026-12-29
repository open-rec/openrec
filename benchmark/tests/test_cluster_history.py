import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from benchmark.cluster.history import read_history, validate


class HistoryTest(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("pyspark"), "requires a local Spark runtime")
    def test_spark_joins_entity_ids_across_partitions_without_hiding_orphans(self):
        from pyspark.sql import SparkSession

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def write(kind, day, rows):
                partition = root / kind / f"dt=2026-01-{day:02d}"
                partition.mkdir(parents=True)
                (partition / "part.json").write_text(
                    "".join(json.dumps({"data": row}) + "\n" for row in rows))

            write("user", 1, [{"id": "u"}])
            write("item", 2, [{"id": "i", "scene": "home"}])
            event = dict(userId="u", itemId="i", scene="home", type="click", isLogin=True)
            write("event", 2, [dict(event, eventId="a"), dict(event, eventId="b", userId="missing"),
                               dict(event, eventId="c", scene="other")])
            spark = (SparkSession.builder.master("local[2]").appName("history-test")
                     .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "2")
                     .config("spark.sql.warehouse.dir", (root / "warehouse").as_uri()).getOrCreate())
            try:
                scenes = read_history(spark, root.as_uri())["event"]
            finally:
                spark.stop()
            self.assertEqual(scenes["home"]["rows"], 2)
            self.assertEqual(scenes["home"]["with_user"], 1)
            self.assertEqual(scenes["home"]["with_item"], 2)
            self.assertEqual(scenes["other"]["with_item"], 0)

    def test_checks_unique_ids_and_login_in_the_requested_scene(self):
        window = dict(request_prefix="test", clicks=6, readers=2, items=3)
        events = dict(rows=6, event_ids=6, clicks=6, users=2, items=3, logged_in=6,
                      pairs=6, with_user=6, with_item=6)
        history = dict(user=dict(rows=2, distinct_ids=2), item=dict(rows=3, distinct_ids=3),
                       event={"training": {}, "test": events})
        self.assertEqual(validate(history, [window]), [])
        events.update(event_ids=5, logged_in=0)
        history["user"]["distinct_ids"] = 1
        errors = validate(history, [window])
        self.assertEqual(len(errors), 3)
        for field in ("user IDs", "event_ids", "logged_in"):
            self.assertTrue(any(field in error for error in errors))

    def test_rejects_wrong_pairs_or_missing_entities_even_if_totals_match(self):
        window = dict(request_prefix="test", clicks=4, readers=2, items=2)
        # Replacing two clicks on the diagonal with off-diagonal duplicates
        # preserves every per-user and per-item counter and all four event IDs.
        events = dict(rows=4, event_ids=4, clicks=4, users=2, items=2, logged_in=4,
                      pairs=2, with_user=2, with_item=2)
        history = dict(user=dict(rows=2, distinct_ids=2), item=dict(rows=2, distinct_ids=2),
                       event={"test": events})
        errors = validate(history, [window])
        self.assertEqual(len(errors), 3)
        for field in ("pairs", "with_user", "with_item"):
            self.assertTrue(any(field in error for error in errors))

    def test_missing_scene_fails(self):
        history = dict(user=dict(rows=1, distinct_ids=1), item=dict(rows=2, distinct_ids=2), event={})
        window = dict(request_prefix="absent", clicks=2, readers=1, items=2)
        self.assertTrue(validate(history, [window]))
