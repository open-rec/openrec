"""Test time visibility, graph isolation and the unavailable-positive denominator."""

import json
import unittest

from evaluation.news.replay import HOUR, stages, summarize
from evaluation.strategies.policies import GRAPH, policy


class NewsTest(unittest.TestCase):
    def test_late_item_and_strict_feedback_boundary(self):
        cutoff = 100000
        catalog = {1: (1, "a"), 2: (2, "b")}
        history = [(5, 1, 1, True), (7, 2, 1, True)]
        published = dict(catalog)
        published[3] = (cutoff + HOUR - 300, "c")
        impressions = [(cutoff, 2, [1, 3], {3}),
                       (cutoff + HOUR, 2, [2, 3], {2, 3}),
                       (cutoff + HOUR * 2, 2, [3], {3})]
        batches = list(stages(cutoff, catalog, history, published, impressions, 300))
        self.assertFalse(batches[0][2])
        self.assertFalse(batches[1][1])
        self.assertEqual(len(batches[2][1]), 1)
        self.assertEqual(len(batches[2][2]), 4)
        self.assertFalse(batches[2][0]["cases"])
        self.assertEqual(batches[1][0]["cases"][0]["unavailable"], 1)
        result = summarize(batches[1][0], [("ok", ["item_1"])])
        self.assertEqual(result["all"]["metrics"]["recall"], 0.5)
        self.assertEqual(result["available"]["metrics"]["recall"], 1)
        with self.assertRaises(ValueError):
            summarize(batches[1][0], [("ok", ["item_2"])])

    def test_news_uses_the_standard_new_index(self):
        if not GRAPH.exists():
            self.skipTest("requires the sibling rec-server graph")
        graph = json.loads(GRAPH.read_text())
        news = policy(graph, "news")
        config = next(node for node in news["nodes"] if node["name"] == "new")
        self.assertNotIn("realtime", config["content"])
        self.assertEqual(news, policy(policy(graph, "balanced"), "guard"))
        # Exercise both sides of the floor independently of the packaged graph's budgets.
        operation = next(node for node in graph["nodes"] if node["name"] == "operation")
        operation["timeout"] = 20
        guarded = policy(graph, "news-guard")
        for node in news["nodes"]:
            if node["name"] == "operation":
                node["timeout"] = 50
            if node["name"] == "user_feature":
                node["timeout"] = max(50, node["timeout"])
            if node["name"] == "new":
                node["timeout"] = max(150, node["timeout"])
        operation = next(node for node in news["nodes"] if node["name"] == "operation")
        self.assertEqual(guarded, news)
        operation["timeout"] = 100
        self.assertEqual(policy(news, "news-guard"), news)
        live = policy(graph, "news-live")
        for node in guarded["nodes"]:
            if node["name"] in {"user_trigger", "filter", "black"}:
                node["timeout"] = max(100, node["timeout"])
        self.assertEqual(live, guarded)
        self.assertEqual(policy(live, "news-live"), live)

    def test_failures_count_as_misses_even_with_no_available_positive(self):
        stage = dict(categories={"a": "news"}, cases=[dict(relevant=[], unavailable=2)])
        result = summarize(stage, [("http_500", [])])
        self.assertIsNone(result["available"])
        self.assertEqual(result["all"]["positives"], 2)
        self.assertEqual(result["all"]["metrics"]["recall"], 0)
        with self.assertRaises(ValueError):
            summarize(stage, [])

    def test_future_bootstrap_event_is_rejected(self):
        from unittest.mock import patch

        from evaluation.news import replay as news

        with patch.object(news, "read_rows", return_value=[{"time": "42"}]):
            with self.assertRaisesRegex(ValueError, "future"):
                list(news.bootstrap_events(None, 42))

    def test_wait_requires_event_time_watermarks_and_both_entities(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock

        from evaluation.news.replay import wait_projection

        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "0"
            folder.mkdir()
            (folder / "stage.json").write_text('{"epoch":100}')
            (folder / "event.jsonl").write_text("")
            (folder / "item.jsonl").write_text('{"occurredAt":90000,"data":{"id":"b"}}')
            (folder.parent / "history.jsonl").write_text(
                '{"data":{"time":"85","userId":"u","itemId":"a"}}')
            client = Mock()
            row = dict(asOfTime=85, sourceWatermark=85, features=dict(event_count=1, event_last_time=85))
            good = json.dumps(row)
            for values in ([good, good, None], [good, json.dumps(dict(row, sourceWatermark=84)), "{}"]):
                client.mget.return_value = values
                with self.assertRaises(TimeoutError):
                    wait_projection(folder, client, 0)
            client.mget.return_value = [good, good, "{}"]
            self.assertEqual(wait_projection(folder, client, 0), dict(epoch=100, events=1, items=1))

    def test_preview_requires_exact_pool_without_duplicates(self):
        from unittest.mock import patch

        from evaluation.news.replay import verify_new_board
        stage = {"categories": {"a": "news", "b": "sports"}}
        with patch("evaluation.news.replay.serving_data") as get:
            get.return_value = [{"id": "b"}, {"id": "a"}]
            verify_new_board(None, stage)
            for ids in (["a"], ["a", "b", "a"], ["a", "future"]):
                get.return_value = [{"id": value} for value in ids]
                with self.assertRaises(ValueError):
                    verify_new_board(None, stage)
