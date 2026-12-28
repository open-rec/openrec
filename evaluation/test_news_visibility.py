"""Keep first visible, first nonzero and post-click scores distinct."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from . import news_visibility as visibility


class VisibilityTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.args = SimpleNamespace(
            server="app", rank=[("one", "a"), ("two", "b")], timeout=2,
            expected_score=.61, samples=1, reader="u", output=Path(directory.name) / "out.json",
        )

    def test_same_insert_is_observed_until_clicked(self):
        articles = []
        scores = {"a": iter([0, .59, .61]), "b": iter([.61])}

        def post(url, path, body, timeout):
            if path == "/api/push/item":
                articles.append(body["body"]["data"][0]["id"])
            elif path == "/api/push/event":
                self.assertEqual(articles, [body["body"]["data"][0]["itemId"]])
            else:
                self.assertEqual(body["candidate_ids"], articles)
                return {articles[0]: next(scores[url])}

        ready = json.dumps(dict(data=dict(ready=True, replay_epoch_seconds=0, model={"dim": 33})))
        with patch.object(visibility, "post", post), patch.object(visibility, "get", return_value=ready), \
                patch.object(visibility, "serving_data", lambda *_: [{"id": articles[0]}]):
            visibility.run(self.args)
        row, = json.loads(self.args.output.read_text())
        self.assertEqual(len(articles), 1)
        self.assertFalse(row["timeouts"])
        first = row["rankers"]["one"]
        self.assertEqual(first["initial_score"], 0)
        self.assertEqual(first["score"], .59)
        self.assertGreater(first["expected_ms"], first["rank_ms"])
        self.assertEqual(row["rankers"]["two"]["initial_score"], .61)

    def test_fail_before_writes_on_mixed_or_replay_models(self):
        for epoch in (0, 42):
            responses = [json.dumps(dict(data=dict(ready=True, replay_epoch_seconds=epoch,
                                                    model={"dim": width}))) for width in (32, 33)]
            with patch.object(visibility, "get", side_effect=responses), \
                    patch.object(visibility, "post") as post, self.assertRaises(ValueError):
                visibility.run(self.args)
            post.assert_not_called()
