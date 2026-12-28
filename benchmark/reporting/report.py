"""Summarize observations from the OpenRec item workload."""

import json
import math
import re
from collections import Counter
from typing import NamedTuple

from benchmark.reporting.telemetry import cost_table

TOP_K = 12


class Sample(NamedTuple):
    index: int
    start_ns: int
    end_ns: int
    outcome: str
    items: int


def graph_counts(text):
    """Read cumulative item graph outcomes from rec-server's Prometheus endpoint."""
    counts = Counter()
    for line in text.splitlines():
        if not line.startswith(("openrec_graph_executions_total{", "openrec_graph_node_executions_total{")):
            continue
        series, value = line.split("}", 1)
        labels = dict(re.findall(r'(\w+)="([^"]*)"', series))
        if labels.get("target") != "item":
            continue
        count = int(float(value.split()[0]))
        if series.startswith("openrec_graph_executions_total{"):
            # Micrometer creates the default series on its first request. A
            # warmup-only item route is a real baseline before the first burst.
            if labels.get("ab") == "warmup":
                counts.setdefault("executions", 0)
            elif labels.get("ab") == "default":
                counts["executions"] += count
                if labels.get("deadline") == "true":
                    counts["deadline_exceeded"] += count
        elif labels.get("status") in ("FAILED", "TIMED_OUT", "CANCELLED"):
            counts[labels["status"] + " " + labels["node"].split(".")[-1]] += count
    return counts if "executions" in counts else None


def graph_delta(before, after):
    if before is None or after is None or any(after[k] < v for k, v in before.items()):
        return None
    return {k: after[k] - before[k] for k in sorted(after)
            if k == "executions" or after[k] != before[k]}


def summarize(concurrency, warm, samples, before, after, cpu_seconds):
    elapsed = (max(s.end_ns for s in samples) - min(s.start_ns for s in samples)) / 1e9
    latencies = sorted((s.end_ns - s.start_ns) / 1e6 for s in samples)
    counts = Counter(s.outcome for s in samples)
    return {
        "concurrency": concurrency,
        "attempts": len(samples),
        "driver_cpu_percent_of_core": round(cpu_seconds / elapsed * 100, 2),
        "mean_in_flight": round(sum(latencies) / (elapsed * 1000), 2),
        "warmup_outcomes": dict(sorted(Counter(s.outcome for s in warm).items())),
        "outcomes": dict(sorted(counts.items())),
        "elapsed_seconds": round(elapsed, 6),
        "qps": round(len(samples) / elapsed, 2),
        "valid_qps": round(counts["ok"] / elapsed, 2),
        "valid": counts["ok"],
        "full_lists": sum(s.outcome == "ok" and s.items == TOP_K for s in samples),
        "valid_items": sum(s.items for s in samples if s.outcome == "ok"),
        **{f"p{p}_ms": round(latencies[math.ceil(p * len(samples) / 100) - 1], 3) for p in (50, 95, 99)},
        "graph_counter_deltas": graph_delta(before, after),
    }


def qualifies(row, threshold, max_p99_ms=None):
    return (row["valid"] / row["attempts"] >= threshold
            and (max_p99_ms is None or row["p99_ms"] <= max_p99_ms))


def assess(levels, threshold, fixed, limit, max_p99_ms=None):
    """Classify the observed window. Never infer saturation from a configured cap."""
    last = levels[-1]
    best = max(levels, key=lambda row: row["valid_qps"])
    usable = [r for r in levels if qualifies(r, threshold, max_p99_ms)]
    reason = None
    if fixed:
        if last["concurrency"] == limit:
            reason = "fixed_complete"
    elif last["driver_cpu_percent_of_core"] >= 85:
        reason = "driver_cpu_limit"
    elif last["outcomes"].get("transport_error", 0) >= 0.2 * last["attempts"]:
        reason = "transport_limit"
    elif last["valid"] <= 0.8 * last["attempts"]:
        reason = "overload"
    elif len(levels) >= 3:
        # Require two higher loads with little additional goodput and rising tail latency.
        reference = max(levels[:-2], key=lambda row: row["valid_qps"])
        if all(
            r["valid_qps"] <= 1.05 * reference["valid_qps"] and r["p95_ms"] >= 1.25 * reference["p95_ms"]
            for r in levels[-2:]
        ):
            reason = "plateau"
    if reason is None and last["concurrency"] == limit:
        reason = "concurrency_limit"
    return {
        "stop": reason,
        "peak_valid_qps_clients": best["concurrency"],
        "best_passing_clients": (
            max(usable, key=lambda row: row["valid_qps"])["concurrency"] if usable else None
        ),
    }


def curves(report):
    """Draw aligned, categorical client counts so throughput and tail bends line up."""
    levels = report["levels"]
    width = max(740, 94 * len(levels) + 88)
    left, right = 78, width - 42
    step = (right - left) / max(len(levels) - 1, 1)
    xs = [left + i * step for i in range(len(levels))] if len(levels) > 1 else [width / 2]
    budget = report.get("max_p99_ms")
    extra = f" or above {budget:g} ms P99" if budget is not None else ""
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 410" width="{width}" height="410">',
        "<title>Valid requests per second and P99 latency by client count</title>",
        '<rect width="100%" height="100%" rx="10" fill="#f7fafc"/>',
        '<g font-family="Arial, DejaVu Sans, sans-serif" font-size="13" fill="#24394e">',
        f'<text x="24" y="29" font-size="17" font-weight="bold">OpenRec · {report["mode"]}</text>',
        (
            f'<text x="{right}" y="29" text-anchor="end">Hollow points below '
            f"{100 * report['min_valid_rate']:g}% valid{extra}</text>"
        ),
    ]
    for key, name, top, color in (
        ("valid_qps", "Valid QPS", 78, "#00786e"),
        ("p99_ms", "P99 latency (ms)", 243, "#285bb2"),
    ):
        svg.append(f'<text x="24" y="{top - 14}" fill="{color}" font-weight="bold">{name}</text>')
        peak = max(r[key] for r in levels)
        scale = 10 ** math.floor(math.log10(peak or 1))
        ceiling = max(1, math.ceil(peak / scale * 2)) * scale / 2
        for tick in range(3):
            y = top + 110 - tick * 55
            svg += [
                f'<path d="M{left},{y} H{right}" stroke="#d6e1ea"/>',
                f'<text x="{left - 12}" y="{y + 4}" text-anchor="end">{tick * ceiling / 2:g}</text>',
            ]
        ys = [top + 110 * (1 - r[key] / ceiling) for r in levels]
        points = " ".join(f"{x:.2f},{y:.2f}" for x, y in zip(xs, ys))
        svg.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="3"/>')
        for x, y, row in zip(xs, ys, levels):
            fill = color if qualifies(row, report["min_valid_rate"], budget) else "white"
            svg.append(
                f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" stroke-width="2" stroke="{color}" '
                f'fill="{fill}"><title>{row["concurrency"]} clients, {row[key]:g}</title></circle>'
            )
    for x, row in zip(xs, levels):
        svg.append(f'<text x="{x:.2f}" y="375" text-anchor="middle">{row["concurrency"]}</text>')
    svg += [f'<text x="{width / 2}" y="398" text-anchor="middle">Concurrent clients</text>', "</g></svg>"]
    return "\n".join(svg) + "\n"


def findings(report):
    result = report["assessment"]
    yield f"Stop condition: {result['stop'] or 'incomplete'}"
    if result["stop"] in {"concurrency_limit", "driver_cpu_limit", "transport_limit"}:
        yield "The service saturation point is still unknown."
    passing = f"Best at >= {100 * report['min_valid_rate']:g}% valid"
    if report.get("max_p99_ms") is not None:
        passing += f" and P99 <= {report['max_p99_ms']:g} ms"
    for label, key in (("Peak", "peak_valid_qps_clients"), (passing, "best_passing_clients")):
        row = next((r for r in report["levels"] if r["concurrency"] == result[key]), None)
        if row:
            yield (
                f"{label} — {row['valid_qps']:.2f} valid QPS at {row['concurrency']} clients, "
                f"P99 {row['p99_ms']:.2f} ms"
            )
        else:
            yield f"{label} — no qualifying level"

    # A fallback can return a complete list. Surface these observations separately
    # from response validity, since multiple node events can affect one request.
    for row in report["levels"]:
        clients = row["concurrency"]
        warm = [f"{key} × {count}" for key, count in row["warmup_outcomes"].items()
                if key != "ok" and count]
        if warm:
            yield f"Warmup failures at {clients} clients — {', '.join(warm)}"
        if "warmup_graph_counter_deltas" in row:
            yield from graph_findings(row["warmup_graph_counter_deltas"], clients,
                                      sum(row["warmup_outcomes"].values()), "Warmup graph")
        yield from graph_findings(row["graph_counter_deltas"], clients, row["attempts"], "Graph")


def graph_findings(graph, clients, attempts, label):
    if graph is None:
        yield f"{label} counters unavailable at {clients} clients"
        return
    if graph["executions"] != attempts:
        yield (f"{label} count mismatch at {clients} clients — "
               f"{graph['executions']} executions for {attempts} attempts")
    events = [f"{key} × {count}" for key, count in graph.items() if key != "executions" and count]
    if events:
        yield f"{label} events at {clients} clients — {', '.join(events)}"


def write_report(out, report):
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (out / "curve.svg").write_text(curves(report), encoding="utf-8")
    lines = [
        f"# OpenRec {report['distribution']} · {report['mode']}",
        "",
        (
            f"{report['protocol']} · {report['started_utc']} · {report['warmup_per_level']} warmup and "
            f"{report['requests_per_level']} measured requests per level"
        ),
        "",
        "![Valid QPS and P99 by concurrent clients](curve.svg)",
        "",
        *(f"- {line}" for line in findings(report)),
        "",
        "| Clients | QPS | Valid QPS | Valid % | P50 ms | P95 ms | P99 ms | Invalid responses |",
        "|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in report["levels"]:
        errors = ", ".join(f"{k} × {n}" for k, n in row["outcomes"].items() if k != "ok")
        lines.append(
            f"| {row['concurrency']} | {row['qps']:.2f} | {row['valid_qps']:.2f} "
            f"| {100 * row['valid'] / row['attempts']:.3f} "
            f"| {row['p50_ms']:.2f} | {row['p95_ms']:.2f} | {row['p99_ms']:.2f} | {errors or '—'} |"
        )
    lines += cost_table(report["levels"])
    lines += [
        "",
        (
            "Latencies include all attempts. See [counts and graph diagnostics](summary.json) "
            "and [per-request timings](samples.csv) for details."
        ),
    ]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
