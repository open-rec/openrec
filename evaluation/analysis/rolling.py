"""Validate and aggregate the three KuaiRand event-time backtests."""

import json
from collections import defaultdict

from evaluation.analysis.paired import analyze, check_time_control, read_run
from evaluation.data.dataset import digest, load, read_rows
from evaluation.data.public import VIDEO, VIDEO_WINDOWS, epoch
from evaluation.serving.runtime import FAMILIES


def verified_run(root, split, cases, categories, encoding, family):
    report, rows = read_run(root, split, cases, categories)
    guess = report["boards"]["guess"]
    if (
        report["mode"] != "cluster"
        or report["replay_epoch_seconds"] != split["cutoff"]
        or report["training"]["event_time"] != encoding
        or report["ranker"]["family"] != family
        or guess["full_lists"] != len(cases)
        or guess["ranked_cards"] != len(cases) * report["k"]
        or guess["errors"]
    ):
        raise ValueError(f"incomplete or mismatched run at {root}")
    verify_trace(root, cases)
    return report, rows


def verify_trace(root, cases):
    trace = json.loads((root / "nodes.json").read_text())
    if (
        trace["summary_sha256"] != digest(root / "summary.json")
        or trace["requests"] != len(cases)
        or trace["deadline_exceeded"]
        or trace["requests_with_non_success_node"]
        or not trace["nodes"]
        or any(node["statuses"] != {"SUCCESS": len(cases)} for node in trace["nodes"].values())
    ):
        raise ValueError(f"invalid graph trace summary at {root}")
    return trace


def summarize_window(root, window):
    split, cases = load(root / "split")
    if split["projection"]["dataset"] != VIDEO or split["cutoff"] != epoch(window) - 8 * 3600:
        raise ValueError("expected a KuaiRand split at the selected midnight")
    train = root / "split/train"
    categories = {r["id"]: r["category"] for r in read_rows(train, "item")}
    history = defaultdict(lambda: [set(), False])
    for row in read_rows(train, "event"):
        pair = history[row["scene"], row["user_id"]]
        pair[0].add(row["item_id"])
        pair[1] |= row["type"] == "click"

    runs = {}
    reference = None
    for family in FAMILIES:
        modes = ["absolute", "relative"]
        if family == "lightgbm":
            modes.append("drop-item-first")
        for mode in modes:
            name = f"{mode}-{family}"
            report, rows = verified_run(root / "scores" / name, split, cases, categories, mode, family)
            guess = report["boards"]["guess"]
            snapshot = guess["history"]
            shared = {
                "k": report["k"],
                "distribution": report["distribution"],
                "graph": report["graph"],
                "timeout": report["timeout"],
                "clock": report["replay_epoch_seconds"],
                "feature_cutoff_time": report["ranker"]["feature_cutoff_time"],
                "serving_inputs_sha256": report["serving_inputs_sha256"],
                "bucket_lower_seconds": snapshot["bucket_lower_seconds"],
                "drift": snapshot["drift"],
                "training": {k: v for k, v in report["training"].items() if k != "event_time"},
            }
            if reference is None:
                reference = shared
                refs = report["component_refs"]
            if shared != reference or report["component_refs"] != refs:
                raise ValueError("backtest mixes serving conditions within a window")
            groups = snapshot["item_cohorts"]
            for field in ("hits", "positives", "cards"):
                if sum(group[field] for group in groups.values()) != guess[field]:
                    raise ValueError("inconsistent cohort totals")
            run = {
                "ranker": report["ranker"],
                "hits": guess["hits"],
                "metrics": guess["metrics"],
                "lists_sha256": guess["lists_sha256"],
                "item_cohorts": groups,
            }
            if mode == "absolute":
                baseline, original = report, rows
            else:
                check_time_control(baseline, report)
                paired = analyze(cases, categories, history, original, rows, report["k"])
                run["vs_absolute"] = {
                    key: paired[key] for key in (
                        "delta_recall", "delta_ndcg", "paired_user_ci95", "users",
                        "common_hits", "left_only_hits", "right_only_hits",
                    )
                }
            runs[name] = run
    return {
        **reference,
        "split": split,
        "positives": sum(len(case["relevant"]) for case in cases),
        "successful_graphs": len(cases) * len(runs),
        "runs": runs,
    }


def rolling(root):
    windows = {date: summarize_window(root / date, date) for date in VIDEO_WINDOWS}
    settings = []
    for row in windows.values():
        settings.append((
            row["k"], row["distribution"], row["graph"], row["timeout"],
            {k: v for k, v in row["training"].items() if k != "replay_epoch_seconds"},
            {k: (v["ranker"]["device"], v["ranker"]["minimum_auc"]) for k, v in row["runs"].items()},
        ))
    if any(setting != settings[0] for setting in settings):
        raise ValueError("inconsistent rolling backtest configuration")
    return {"protocol": "kuairand-event-time-v1", "windows": windows}
