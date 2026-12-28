"""Tiny local examples exercise the public adapters without downloading datasets."""

import csv
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from importlib.util import find_spec
from pathlib import Path

from evaluation.analysis.paired import analyze
from evaluation.data.dataset import digest, load, read_rows
from evaluation.data.public import epoch, prepare_public, target_counts
from evaluation.run import compare
from evaluation.tests import RESULTS


class PublicTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "output"

    def check_projection(self, dataset):
        split, cases = load(self.output / "split")
        self.assertEqual(split["projection"]["dataset"], dataset)
        self.assertEqual(len(split["projection"]["files"]), 2)
        for name, checksum in split["projection"]["files"].items():
            self.assertEqual(digest(self.root / name), checksum)
        self.assertEqual(split["users"], 2)
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0]["relevant"], ["item_1"])
        train = list(read_rows(self.output / "split/train", "event"))
        self.assertTrue(all(int(row["time"]) < split["cutoff"] for row in train))
        self.assertFalse(any(row["type"] == "click" and row["item_id"] == "item_1" for row in train))
        with self.assertRaises(ValueError):
            prepare_public(dataset, self.root, self.output)

    @unittest.skipUnless(find_spec("pyarrow"), "install evaluation/requirements.txt")
    def test_news_filters_publication_times_and_selects_users_on_history(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        cutoff = datetime(2023, 5, 24, 12)
        pq.write_table(
            pa.table(
                {
                    "article_id": [1, 2, 3, 4],
                    "category": [10] * 4,
                    "published_time": [cutoff - timedelta(days=n) for n in (1, 2, 0, 8)],
                }
            ),
            self.root / "articles.parquet",
        )
        rows = []
        for user in (100, 101, 102):
            for hour in range(5 if user != 102 else 4):
                rows.append(
                    {
                        "user_id": user,
                        "impression_time": cutoff - timedelta(hours=6 - hour),
                        "article_ids_inview": [1, 1],
                        "article_ids_clicked": [1],
                    }
                )
            rows.append(
                {
                    "user_id": user,
                    "impression_time": cutoff,
                    "article_ids_inview": [2, 3, 4],
                    "article_ids_clicked": [2, 3, 4],
                }
            )
        (self.root / "train").mkdir()
        pq.write_table(pa.Table.from_pylist(rows), self.root / "train/behaviors.parquet")
        split, counts = prepare_public("ebnerd", self.root, self.output)
        self.assertEqual(counts, {"raw_user_item_pairs": 6, "in_catalog": 2})
        self.assertEqual(split["items"], 2)
        self.assertEqual(split["events"]["train"], 20)
        self.check_projection("ebnerd")

    @unittest.skipUnless(find_spec("pandas"), "install evaluation/requirements.txt")
    def test_video_support_gate_ignores_future_and_other_feeds(self):
        root = self.root / "data"
        root.mkdir()
        (root / "video_features_basic_1k.csv").write_text(
            "video_id,upload_dt,tag\n10,2022-05-01,1\n20,2022-05-02,2\n30,2022-05-02,3\n"
        )
        cutoff = epoch("2022-05-04T16:00:00") * 1000
        with (root / "log_standard_4_22_to_5_08_1k.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["user_id", "video_id", "time_ms", "is_click", "tab", "is_rand"])
            for user in (100, 101):
                for second in range(40):
                    writer.writerow([user, 10, cutoff - 1000 * (second + 1), 1, 1, 0])
                for item in [20, 30]:
                    writer.writerow([user, item, cutoff, 1, 1, 0])
            for second in range(40):
                writer.writerow([100, 20, cutoff - 1000 * (second + 1), 0, 1, 0])
                writer.writerow([100, 30, cutoff - 1000 * (second + 1), 0, 0, 0])
                writer.writerow([100, 30, cutoff - 1000 * (second + 1), 0, 1, 1])
        split, counts = prepare_public("kuairand", self.root, self.output)
        self.assertEqual(counts, {"raw_user_item_pairs": 4, "in_catalog": 2})
        self.assertEqual(split["items"], 2)
        self.check_projection("kuairand")

    @unittest.skipUnless(find_spec("pandas"), "install evaluation/requirements.txt")
    def test_earlier_window_uses_both_shards_and_excludes_next_window(self):
        root = self.root / "data"
        root.mkdir()
        (root / "video_features_basic_1k.csv").write_text(
            "video_id,upload_dt,tag\n10,2022-04-14,1\n20,2022-04-14,2\n"
        )
        start = epoch("2022-04-26T16:00:00")
        history = (start - 13 * 86400) * 1000
        for file, rows in [
            ("4_08_to_4_21", [[1, 10, history + i, 1, 1, 0] for i in range(40)]),
            ("4_22_to_5_08", [[2, 20, start * 1000 - i, 0, 1, 0] for i in range(1, 41)]
             + [[1, 20, start * 1000, 1, 1, 0], [2, 10, start * 1000, 1, 1, 0],
                [2, 10, (start + 4 * 86400) * 1000, 1, 1, 0]]),
        ]:
            with (root / f"log_standard_{file}_1k.csv").open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["user_id", "video_id", "time_ms", "is_click", "tab", "is_rand"])
                writer.writerows(rows)
        split, counts = prepare_public("kuairand", self.root, self.output, "2022-04-27")
        self.assertEqual(split["cutoff"], start)
        self.assertEqual(split["events"]["holdout"], 4)
        self.assertEqual(counts["in_catalog"], 2)
        self.assertEqual(len(load(self.output / "split")[0]["projection"]["files"]), 3)

    def test_positive_counts_remove_duplicates_and_holdout_only_users(self):
        counts = target_counts(
            [(5, 1, 3, False), (10, 1, 4, True), (11, 1, 4, True)], 10, [(1, 4), (1, 4), (2, 5)]
        )
        self.assertEqual(counts, {"raw_user_item_pairs": 1, "in_catalog": 1})


class PairedTest(unittest.TestCase):
    def test_user_is_sampling_unit_and_failed_lists_score_zero(self):
        cases = [{"user": "u", "scene": s, "relevant": ["a"]} for s in ("s", "t")]
        history = {("s", "u"): ({"b"}, True), ("t", "u"): (set(), False)}
        result = analyze(
            cases,
            {"a": "x", "b": "y"},
            history,
            [{"ids": ["b", "a"]}, {"ids": ["a"]}],
            [{"ids": ["a", "b"]}, {"ids": []}],
            2,
        )
        self.assertEqual(result["users"], 1)
        self.assertEqual(result["common_hits"], 1)
        self.assertEqual(result["left_only_hits"], 1)
        self.assertEqual(result["identical_order"], 0)
        self.assertEqual(result["both_valid"], 1)
        self.assertEqual(result["paired_user_ci95"]["recall"], [-0.5, -0.5])
        self.assertEqual(result["left_seen_cards"], 1)
        self.assertEqual(result["cohorts"]["without_click"]["right_recall"], 0)
        self.assertEqual(result["ndcg_right_wins"], 1)

    def test_diagnostic_gate_is_visible_and_cannot_mix_with_release(self):
        path = RESULTS / "v0.2.2/public/ebnerd-cluster.json"
        record = json.loads(path.read_text())
        self.assertIn("Diagnostic only", compare(record, record, "guess"))
        with self.assertRaisesRegex(ValueError, "validation gates"):
            compare(record, {**record, "bootstrap_lr": {"minimum_auc": 0.70}}, "guess")

    def test_public_reports_keep_all_cases_and_matching_snapshots(self):
        root = RESULTS / "v0.2.2/public"
        document = (root / "README.md").read_text()

        def read(name):
            return json.loads((root / (name + ".json")).read_text())

        for dataset in ("kuairand", "ebnerd"):
            record = read(dataset + "-diagnosis")
            self.assertEqual(record["split"]["projection"]["dataset"], dataset)
            self.assertGreater(
                record["holdout"]["raw_user_item_pairs"], record["holdout"]["in_catalog"]
            )
            baseline = read(dataset + "-standalone")
            for mode in ("standalone", "cluster"):
                run = read(dataset + "-" + mode)
                for key in ("model_sha256", "split", "component_refs", "k", "timeout"):
                    self.assertEqual(run[key], record[key])
                self.assertEqual(run["mode"], mode)
                for name, row in run["boards"].items():
                    self.assertEqual(row["cases"], run["split"]["cases"])
                    self.assertEqual(row["cases"], sum(row["outcomes"].values()))
                    self.assertEqual(row["cases"], row["outcomes"]["ok"] + row["errors"])
                    if name != "guess":
                        self.assertEqual(baseline["boards"][name], row)
                    values = " | ".join(
                        f"{row['metrics'][m]:.6f}"
                        for m in ("recall", "hit_rate", "ndcg", "mrr", "coverage", "diversity")
                    )
                    self.assertIn(
                        f"| {row['hits']}/{row['positives']} | {values} | {row['errors']} |", document
                    )
                pair = record["default"]
                side = "left" if mode == "standalone" else "right"
                self.assertEqual(
                    pair[side + "_summary_sha256"], digest(root / (dataset + "-" + mode + ".json"))
                )
                self.assertEqual(
                    pair[side + "_only_hits"] + pair["common_hits"], run["boards"]["guess"]["hits"]
                )
            bypass = record["bypass_vs_standalone"]
            self.assertEqual(bypass["both_valid"], bypass["identical_order"])
        self.assertIn(
            "For you", compare(read("kuairand-cluster-repeat"), read("kuairand-cluster-repeat"))
        )
        with self.assertRaisesRegex(ValueError, "split"):
            compare(read("kuairand-standalone"), read("ebnerd-standalone"))
