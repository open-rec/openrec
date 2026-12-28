"""Aggregate private news API responses across six hours without exporting identifiers."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from evaluation.analysis.metrics import Summary, at_k
from evaluation.analysis.paired import bootstrap
from evaluation.data.dataset import digest, write_json
from evaluation.news.replay import HOUR, summarize


def read(path):
    return json.loads(path.read_text())


def report(root, variants, reference):
    if reference not in variants or len(set(variants)) != len(variants):
        raise ValueError("include the reference once among distinct variants")
    stages = [read(root / str(step) / "stage.json") for step in range(6)]
    first = stages[0]
    catalog = stages[-1]["categories"]
    previous = {}
    users = set()
    for step, stage in enumerate(stages):
        if (stage["epoch"] != first["epoch"] + step * HOUR or stage["lag"] != first["lag"]
                or not previous.items() <= stage["categories"].items()):
            raise ValueError("inconsistent hourly stages")
        previous = stage["categories"]
        users.update(case["user"] for case in stage["cases"])
    results, pairs = {}, {}
    for variant in variants:
        overall, eligible = Summary(catalog, 10), Summary(catalog, 10)
        hourly, paired = [], []
        identity = None
        for step, stage in enumerate(stages):
            response = read(root / str(step) / (variant + ".json"))
            current = (response["mode"], response["graph"], response.get("ranker"))
            if identity and current != identity:
                raise ValueError("mode, graph or model changed")
            identity = current
            rows = response["rows"]
            if (response["stage_sha256"] != digest(root / str(step) / "stage.json")
                    or stage["epoch"] != response["epoch"]
                    or summarize(stage, rows)["all"] != response["all"]):
                raise ValueError("mismatched replay or inconsistent responses")
            hourly.append(response["all"])
            for case, (status, ids) in zip(stage["cases"], rows, strict=True):
                relevant = set(case["relevant"])
                if relevant:
                    eligible.record(status, ids, relevant)
                relevant.update(range(case["unavailable"]))
                overall.record(status, ids, relevant)
                paired.append((case["user"], at_k(ids if status == "ok" else [], relevant, catalog, 10)))
        results[variant] = dict(all=overall.report(), available=eligible.report() if eligible.positives else None,
                                hourly=hourly, mode=identity[0], graph=identity[1], ranker=identity[2])
        pairs[variant] = paired

    def compare(left, right):
        grouped = defaultdict(lambda: [0, 0.0, 0.0])
        for (uid, a), (other, b) in zip(pairs[left], pairs[right], strict=True):
            if uid != other:
                raise ValueError("unpaired user")
            grouped[uid][0] += 1
            grouped[uid][1] += a["recall"] - b["recall"]
            grouped[uid][2] += a["ndcg"] - b["ndcg"]
        return bootstrap(grouped)

    return dict(cutoff=first["epoch"], lag=first["lag"], users=len(users), reference=reference,
                variants=results, paired_delta_95={v: compare(v, reference) for v in variants if v != reference})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--variants", required=True, nargs="+")
    parser.add_argument("--reference", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("use a new output file")
    write_json(args.output, report(args.root, args.variants, args.reference))
