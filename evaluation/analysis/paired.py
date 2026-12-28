"""Diagnose two For you runs on the same release, snapshot and users."""

import json
import random
from collections import Counter, defaultdict

from evaluation.analysis.metrics import Summary, at_k
from evaluation.data.dataset import digest, load, read_rows
from evaluation.serving.boards import PROTOCOL


def read_run(root, split, cases, categories):
    report = json.loads((root / "summary.json").read_text())
    if report.get("protocol") != PROTOCOL or report["split"] != split:
        raise ValueError("expected matching tab protocol and split")
    stats = report["boards"]["guess"]
    path = root / "guess.jsonl"
    if not stats.get("lists_sha256") or not path.is_file() or digest(path) != stats["lists_sha256"]:
        raise ValueError("missing or modified private lists")
    with path.open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream]
    if len(rows) != len(cases):
        raise ValueError("incomplete private lists")
    summary = Summary(categories, report["k"])
    for row, case in zip(rows, cases):
        if len(row["ids"]) > report["k"] or bool(row["ids"]) != (row["outcome"] == "ok"):
            raise ValueError("invalid scored list")
        summary.record(row["outcome"], row["ids"], set(case["relevant"]))
    if any(stats[k] != v for k, v in summary.report().items()):
        raise ValueError("lists disagree with recorded scores")
    return report, rows


def bootstrap(groups, samples=2000):
    """Resample users together with all of their scenes, keeping both outputs paired."""
    rng = random.Random(42)
    users = list(groups.values())
    draws = []
    for _ in range(samples):
        draw = rng.choices(users, k=len(users))
        n = sum(x[0] for x in draw)
        draws.append((sum(x[1] for x in draw) / n, sum(x[2] for x in draw) / n))
    result = {}
    for index, metric in enumerate(("recall", "ndcg")):
        values = sorted(row[index] for row in draws)
        result[metric] = [values[samples // 40], values[samples - 1 - samples // 40]]
    return result


def analyze(cases, categories, history, left, right, k):
    by_user = defaultdict(lambda: [0, 0.0, 0.0])
    totals = Counter(both_valid=0, identical_order=0, common_cards=0)
    cohorts = defaultdict(Counter)
    freq = [Counter(), Counter()]
    if not len(cases) == len(left) == len(right) or not cases:
        raise ValueError("paired observations required")
    for case, a, b in zip(cases, left, right):
        uid = case["user"]
        relevant = set(case["relevant"])
        prior, clicked = history[case["scene"], uid]
        cohort = cohorts["with_click" if clicked else "without_click"]
        cohort["cases"] += 1
        scores = []
        for index, (key, row) in enumerate((("left", a), ("right", b))):
            ids = row["ids"]
            freq[index].update(ids)
            scores.append(at_k(ids, relevant, categories, k))
            totals[key + "_seen_cards"] += len(prior.intersection(ids))
            cohort[key + "_hits"] += len(relevant.intersection(ids))
            cohort[key + "_recall"] += scores[-1]["recall"]
        if a["ids"] and b["ids"]:
            totals["both_valid"] += 1
            totals["identical_order"] += int(a["ids"] == b["ids"])
            totals["common_cards"] += len(set(a["ids"]).intersection(b["ids"]))
        hits_a = relevant.intersection(a["ids"])
        hits_b = relevant.intersection(b["ids"])
        totals["common_hits"] += len(hits_a & hits_b)
        totals["left_only_hits"] += len(hits_a - hits_b)
        totals["right_only_hits"] += len(hits_b - hits_a)
        by_user[uid][0] += 1
        for i, key in enumerate(("recall", "ndcg"), 1):
            diff = scores[1][key] - scores[0][key]
            by_user[uid][i] += diff
            totals["delta_" + key] += diff
            totals[key + "_right_wins"] += int(diff > 0)
            totals[key + "_left_wins"] += int(diff < 0)
    for key in ("recall", "ndcg"):
        totals["delta_" + key] /= len(cases)
    for name, counts in zip(("left", "right"), freq):
        n = sum(counts.values())
        totals[name + "_cards"] = n
        totals[name + "_top10_cards"] = sum(c for _, c in counts.most_common(10))
        for cohort in cohorts.values():
            cohort[name + "_recall"] /= cohort["cases"]
    return dict(totals, users=len(by_user), cohorts=cohorts, paired_user_ci95=bootstrap(by_user))


def check_time_control(a, b):
    """Allow distinct checkpoints only when the event-time policy alone changed."""
    for row in (a, b):
        rank = row.get("ranker") or {}
        guess = row["boards"]["guess"]
        if (
            row.get("mode") != "cluster" or not row.get("replay_epoch_seconds")
            or not row.get("serving_inputs_sha256") or not row.get("graph")
            or not rank.get("feature_cutoff_time") or not rank.get("family")
            or guess["errors"] or guess["cards"] != guess["ranked_cards"]
        ):
            raise ValueError("time comparison requires complete fixed-time Cluster runs")
    for key in ("graph", "serving_inputs_sha256"):
        if a[key] != b[key]:
            raise ValueError(f"different {key} values")
    for key in ("family", "feature_cutoff_time", "device", "minimum_auc"):
        if a["ranker"][key] != b["ranker"][key]:
            raise ValueError(f"different ranker {key} values")
    recipes = [dict(row["training"]) for row in (a, b)]
    modes = {recipe.pop("event_time", None) for recipe in recipes}
    if (len(modes) != 2 or not modes <= {"relative", "absolute", "drop-item-first"}
            or recipes[0] != recipes[1]):
        raise ValueError("expected only event_time to change")


def diagnose(split_dir, baseline, candidate, *, time_control=False):
    split, cases = load(split_dir)
    train = split_dir / "train"
    categories = {r["id"]: r["category"] for r in read_rows(train, "item")}
    history = defaultdict(lambda: [set(), False])
    for row in read_rows(train, "event"):
        pair = history[row["scene"], row["user_id"]]
        pair[0].add(row["item_id"])
        pair[1] |= row["type"] == "click"
    a, left = read_run(baseline, split, cases, categories)
    b, right = read_run(candidate, split, cases, categories)
    if a.get("replay_epoch_seconds") != b.get("replay_epoch_seconds"):
        raise ValueError("different replay clocks")
    fields = ("k", "timeout", "distribution", "component_refs")
    if time_control:
        check_time_control(a, b)
    else:
        fields += ("model_sha256",)
    for key in fields:
        if a[key] != b[key]:
            raise ValueError(f"different {key} values")
    return {
        "cases_sha256": split["cases_sha256"],
        "left_summary_sha256": digest(baseline / "summary.json"),
        "right_summary_sha256": digest(candidate / "summary.json"),
        "left_mode": a["mode"],
        "right_mode": b["mode"],
        "left_errors": a["boards"]["guess"]["errors"],
        "right_errors": b["boards"]["guess"]["errors"],
        **analyze(cases, categories, history, left, right, a["k"]),
    }
