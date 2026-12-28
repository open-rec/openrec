"""Audit a completed fixed item sweep, including the warmup requests."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from benchmark.reporting.report import TOP_K


def check(directory):
    report = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    levels = report["levels"]
    schedule = report["schedule"]
    if (not report["fixed"] or not schedule or schedule != sorted(set(schedule))
            or [row["concurrency"] for row in levels] != schedule):
        raise ValueError("expected a completed fixed sweep in schedule order")
    if report["top_k"] != TOP_K or report["protocol"] != "item-v1":
        raise ValueError("expected the item-v1 protocol and 12 items")

    errors = []
    expected = Counter()
    for row in levels:
        clients = row["concurrency"]
        for phase, prefix, n in (("warmup", "warmup_", report["warmup_per_level"]),
                                 ("measured", "", report["requests_per_level"])):
            if phase == "warmup" and n == 0:
                continue
            label = f"{clients} clients, {phase}"
            expected[clients, phase] = n
            if row[prefix + "outcomes"] != {"ok": n}:
                errors.append(f"{label} has invalid responses")
            if row.get(prefix + "graph_counter_deltas") != {"executions": n}:
                errors.append(f"{label} has missing, mismatched or degraded graph counters")
            if phase == "measured" and (row["attempts"] != n or row["full_lists"] != n):
                errors.append(f"{label} has incomplete lists or a request count mismatch")

    # A short list is a valid API response. The CSV also covers short warmup replies.
    seen = Counter()
    incomplete = Counter()
    with (directory / "samples.csv").open(encoding="utf-8", newline="") as stream:
        for index, sample in enumerate(csv.DictReader(stream)):
            key = int(sample["concurrency"]), sample["phase"]
            if int(sample["index"]) != index:
                raise ValueError(f"missing, duplicate or out-of-order sample at index {index}")
            seen[key] += 1
            if sample["outcome"] != "ok" or int(sample["items"]) != TOP_K:
                incomplete[key] += 1
    if seen != expected:
        errors.append("samples.csv counts differ from the scheduled phases")
    for (clients, phase), count in incomplete.items():
        errors.append(f"{clients} clients, {phase} has {count} incomplete or invalid CSV samples")
    if errors:
        raise ValueError("\n".join(errors))
    return sum(seen.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", nargs="+", type=Path, help="each with summary.json and samples.csv")
    failed = False
    for directory in parser.parse_args().directories:
        try:
            print(f"{directory} passed with {check(directory):,} complete requests")
        except (OSError, ValueError, TypeError, KeyError, csv.Error) as error:
            print(f"{directory} failed — {error}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
