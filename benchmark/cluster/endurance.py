"""Check a sequence of independent scheduled Cluster refresh measurements."""

import argparse
import json
from collections import Counter
from pathlib import Path

from benchmark.cluster.refresh import validation_errors


def summarize_windows(windows, expected, seconds):
    if not windows or expected < 1 or seconds < 1:
        raise ValueError("provide at least one window and a positive duration")
    errors = []
    if len(windows) != expected:
        errors.append(f"expected {expected} windows, received {len(windows)}")
    seen = set()
    outcomes, graph = Counter(), Counter()
    attempts = full = items = clicks = 0
    elapsed = 0.0
    worst_p99 = 0
    first = windows[0]
    for index, window in enumerate(windows, 1):
        row = window["recommendations"]
        issues = validation_errors(window)
        if window["case"] != "scheduled":
            issues.append("expected scheduled maintenance")
        if (any(window[k] != first[k] for k in ("cycles", "readers", "inputs"))
                or window["initial"].keys() != first["initial"].keys()
                or row["concurrency"] != first["recommendations"]["concurrency"]):
            issues.append("workload changed")
        if window["request_prefix"] in seen:
            issues.append("duplicate scene")
        seen.add(window["request_prefix"])
        # The interval starts just before workers send their first requests.
        if row["elapsed_seconds"] < seconds - 1:
            issues.append("short recommendation window")
        if window["items"] < seconds or window["clicks"] != window["items"] * window["readers"]:
            issues.append("write load missed its target")
        if row["outcomes"] != {"ok": row["attempts"]}:
            issues.append("request failures")
        errors.extend(f"window {index}: {issue}" for issue in issues)
        attempts += row["attempts"]
        full += row["full_lists"]
        elapsed += row["elapsed_seconds"]
        worst_p99 = max(worst_p99, row["p99_ms"])
        outcomes.update(row["outcomes"])
        graph.update(row["graph_counter_deltas"] or {})
        items += window["items"]
        clicks += window["clicks"]
    return {
        "windows": len(windows), "window_seconds": seconds,
        "measured_seconds": round(elapsed, 3), "attempts": attempts, "full_lists": full,
        "full_lists_per_second": round(full / elapsed, 2) if elapsed else 0,
        "worst_window_p99_ms": worst_p99, "outcomes": dict(outcomes),
        "graph_counter_deltas": dict(graph), "items": items, "clicks": clicks,
        "validation_errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="One benchmark.cluster.refresh JSON file per window")
    parser.add_argument("--windows", type=int, default=12, help="Expected number of windows")
    parser.add_argument("--seconds", type=int, default=300, help="Expected duration per window")
    args = parser.parse_args()
    try:
        windows = [json.loads(path.read_text(encoding="utf-8")) for path in args.paths]
        result = summarize_windows(windows, args.windows, args.seconds)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(f"cannot read the measurements: {exc}")
    print(json.dumps(result, indent=2))
    if result["validation_errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
