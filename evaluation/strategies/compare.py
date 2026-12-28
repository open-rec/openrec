"""Audit whole-DAG comparisons of public For you replays without exporting user lists."""

import argparse
from collections import defaultdict
from pathlib import Path

from evaluation.analysis.metrics import at_k
from evaluation.analysis.paired import bootstrap, read_run
from evaluation.analysis.rolling import verify_trace
from evaluation.data.dataset import load, read_rows, write_json
from evaluation.data.public import NEWS, VIDEO, VIDEO_DATES, epoch

# Each entry is a named graph plus the ranking artifacts to run on that graph.
GRID = {
    "default": ("lr", "lambdarank"),
    "quality": ("lr", "binary", "lambdarank"),
    "balanced": ("lr", "binary", "lambdarank"),
    "reach": ("lr", "lambdarank"),
    "wide": ("lr", "binary", "lambdarank"),
}


def pool_metrics(path, cases, rows, limit):
    """Optional private diagnostic, one line per request before RankCandidates.copy."""
    size = recall = first = 0
    with path.open() as stream:
        for case, row in zip(cases, rows, strict=True):
            user, *ids = stream.readline().rstrip().split(",")
            if user != case["user"] or not ids or len(ids) != len(set(ids)):
                raise ValueError("incomplete or misaligned candidate history")
            candidates = ids[:limit]
            if not set(row["ids"]).issubset(candidates):
                raise ValueError("returned card outside the candidate pool")
            relevant = set(case["relevant"])
            size += len(candidates)
            recall += len(relevant.intersection(candidates)) / len(relevant)
            first += len(relevant.intersection(ids[:1000])) / len(relevant)
        if stream.readline():
            raise ValueError("unexpected extra candidate history")
    return {
        "mean_size": size / len(cases),
        "recall": recall / len(cases),
        "first_1000_recall": first / len(cases),
    }


def intervals(cases, categories, left, right):
    groups = defaultdict(lambda: [0, 0.0, 0.0])
    for case, a, b in zip(cases, left, right, strict=True):
        user = groups[case["user"]]
        user[0] += 1
        for sign, row in ((-1, a), (1, b)):
            stats = at_k(row["ids"], set(case["relevant"]), categories, 10)
            user[1] += sign * stats["recall"]
            user[2] += sign * stats["ndcg"]
    return bootstrap(groups)


def window(root, name, pools=False):
    split, cases = load(root / "split")
    dataset = NEWS if name == "news" else VIDEO
    cutoff = epoch("2023-05-24T12:00:00") if dataset == NEWS else epoch(name) - 8 * 3600
    if split["projection"]["dataset"] != dataset or split["cutoff"] != cutoff:
        raise ValueError("mismatched dataset or cutoff")
    categories = {r["id"]: r["category"] for r in read_rows(root / "split/train", "item")}
    runs, lists, models, graphs = {}, {}, {}, {}
    recipes = {}
    dirs = [("default", None, "standalone")]
    for graph, families in GRID.items():
        for objective in families:
            suffix = "bundle-lr" if objective == "lr" else f"pit-{objective}-lightgbm"
            dirs.append((graph, objective, f"{graph}-{suffix}"))
    for graph, objective, folder in dirs:
        path = root / "scores" / folder
        report, rows = read_run(path, split, cases, categories)
        trace = verify_trace(path, cases)
        stats = report["boards"]["guess"]
        if (
            report["k"] != 10
            or report["replay_epoch_seconds"] != cutoff
            or stats["errors"]
            or stats["full_lists"] != len(cases)
            or stats["ranked_cards"] != (len(cases) * 10 if objective else 0)
            or report["mode"] != ("cluster" if objective else "standalone")
            or not {"combine", "rank", "operation"} <= trace["nodes"].keys()
        ):
            raise ValueError(f"incomplete scoring at {path}")
        checksum = report["graph"]["checksum"]
        if graphs.setdefault(graph, checksum) != checksum:
            raise ValueError("the same policy ran different graphs")
        if not objective:
            control = report
            key = "standalone"
        else:
            key = f"{graph}-{objective}"
            ranker = report["ranker"]
            if (
                report["graph"]["version"] != graph
                or ranker.get("objective", ranker["family"]) != objective
                or any(
                    report[f] != control[f] for f in ("timeout", "distribution", "component_refs")
                )
            ):
                raise ValueError("inconsistent ranker, graph or distribution")
            if key == "default-lr":
                if report["model_sha256"] != control["model_sha256"]:
                    raise ValueError("different base bundle")
                serving = report["serving_inputs_sha256"]
            if not serving or serving != report["serving_inputs_sha256"]:
                raise ValueError("different recall or serving features")
            if objective != "lr":
                recipe = dict(report["training"]["replay_rank"])
                if (
                    recipe.pop("objective") != objective
                    or recipes.setdefault(objective, recipe) != recipe
                ):
                    raise ValueError("different training conditions within a window")
            if models.setdefault(objective, ranker) != ranker:
                raise ValueError("ranker changed within a window")
        lists[key] = rows
        result = {k: stats[k] for k in ("hits", "metrics", "client_ms", "lists_sha256")}
        if pools:
            limit = {"wide": 1350, "reach": 1500}.get(graph, 1000) if objective else None
            result["pool"] = pool_metrics(path.with_suffix(".candidates"), cases, rows, limit)
        runs[key] = result
    if recipes["binary"] != recipes["lambdarank"]:
        raise ValueError("different training conditions between objectives")
    if models["binary"]["feature_sha256"] != models["lambdarank"]["feature_sha256"]:
        raise ValueError("objective comparison used different encoders")
    pairs = {
        key: intervals(cases, categories, lists[key], lists["wide-lambdarank"])
        for key in ("standalone", "default-lr", "wide-binary")
    }
    return {
        "cases": len(cases),
        "cases_sha256": split["cases_sha256"],
        "cutoff": cutoff,
        "training": recipes["binary"],
        "successful_graphs": len(cases) * len(runs),
        "graphs": graphs,
        "models": models,
        "serving_inputs_sha256": serving,
        "runs": runs,
        "wide_minus_control_ci95": pairs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--pools", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("use a new output file")
    write_json(
        args.output,
        {name: window(args.root / name, name, args.pools) for name in (*VIDEO_DATES, "news")},
    )
