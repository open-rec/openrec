"""Compare matched fixed sweeps of one deployment mode."""

import argparse
import json
import math
from pathlib import Path
from xml.sax.saxutils import escape

from benchmark.reporting.report import qualifies


def valid_percent(row):
    return f"{100 * row['valid'] / row['attempts']:.3f}%"


def matched_levels(baseline, candidate):
    if baseline.get("max_p99_ms") != candidate.get("max_p99_ms"):
        raise ValueError("different max_p99_ms values")
    for field in (
        "mode", "protocol", "scene", "fixture", "top_k", "user_pool", "min_valid_rate",
        "requests_per_level", "warmup_per_level", "socket_timeout_seconds",
    ):
        if baseline[field] != candidate[field]:
            raise ValueError(f"different {field} values")
    # The driver advances its user cursor across levels. Matching a concurrency
    # alone does not give the same users if an earlier level was inserted.
    for report in (baseline, candidate):
        if not report["fixed"]:
            raise ValueError("use fixed confirmation runs")
        actual = [row["concurrency"] for row in report["levels"]]
        if report["assessment"]["stop"] != "fixed_complete" or not actual or actual != report["schedule"]:
            raise ValueError("incomplete sweep")
        if any(
            row["attempts"] != report["requests_per_level"] for row in report["levels"]
        ):
            raise ValueError("incomplete sweep")
    pairs = list(zip(baseline["levels"], candidate["levels"]))
    if any(a["concurrency"] != b["concurrency"] for a, b in pairs):
        raise ValueError("run the same concurrency steps in order, appending extra steps at the end")
    return pairs


def run_labels(baseline, candidate):
    versions = baseline["distribution"], candidate["distribution"]
    if versions[0] != versions[1]:
        return versions
    # Two builds can share a development version. Label the input order even
    # when a repeat used identical revisions.
    refs = [str(report.get("rec_server_ref") or "")[:7] for report in (baseline, candidate)]
    if all(refs) and refs[0] != refs[1]:
        return f"Baseline · {refs[0]}", f"Candidate · {refs[1]}"
    return "Baseline", "Candidate"


def comparison(baseline, candidate):
    pairs = matched_levels(baseline, candidate)
    threshold = baseline["min_valid_rate"]
    first, second = run_labels(baseline, candidate)
    budget = baseline.get("max_p99_ms")
    requirement = f" and both P99s ≤ {budget:g} ms" if budget is not None else ""
    lines = [
        f'## {baseline["mode"].capitalize()} · {first} → {second}',
        "",
        (f"Matched {len(pairs)} levels at {baseline['requests_per_level']:,} requests each. "
        f"Δ QPS requires both valid rates to reach {threshold:.2%}{requirement}."),
        "",
        "| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for a, b in pairs:
        old, new = a["valid_qps"], b["valid_qps"]
        passed = all(qualifies(row, threshold, budget) for row in (a, b))
        delta = f"{new / old - 1:+.1%}" if old > 0 and passed else "—"
        lines.append(
            f'| {a["concurrency"]} | {old:.2f} → {new:.2f} | {delta} | '
            f'{valid_percent(a)} → {valid_percent(b)} | '
            f'{a["p95_ms"]:.2f} → {b["p95_ms"]:.2f} | {a["p99_ms"]:.2f} → {b["p99_ms"]:.2f} |'
        )
    return "\n".join(lines)


def comparison_svg(baseline, candidate):
    """Show matched throughput and tail latency. Open marks keep overload visible."""
    pairs = matched_levels(baseline, candidate)
    width = max(740, len(pairs) * 92 + 100)
    left, right = 82, width - 40
    xs = [left + (i + 0.5) * (right - left) / len(pairs) for i in range(len(pairs))]
    mode = escape(baseline["mode"].capitalize())
    labels = [escape(label) for label in run_labels(baseline, candidate)]
    colors = ("#5e6687", "#00745b")
    threshold = baseline["min_valid_rate"]
    budget = baseline.get("max_p99_ms")
    extra = f" or P99 &gt; {budget:g} ms" if budget is not None else ""
    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 455" width="{width}" height="455">',
        f'<title>{mode} · valid QPS and P99 by version at matched concurrency</title>',
        '<rect width="100%" height="100%" rx="12" fill="#f6f8fa"/>',
        '<g font-family="Arial, DejaVu Sans, sans-serif" font-size="13" fill="#1b3043">',
        f'<text x="25" y="32" font-weight="bold" font-size="18">OpenRec · {mode}</text>',
        f'<text x="{right}" y="32" text-anchor="end">Open circles indicate &lt; {threshold:.2%} valid{extra}</text>',
    ]
    for i, (color, label) in enumerate(zip(colors, labels)):
        start = 29 + 200 * i
        elements.extend((
            f'<circle cx="{start}" cy="57" r="5" fill="{color}"/>',
            f'<text x="{start + 13}" y="62" fill="{color}" font-weight="bold">{label}</text>',
        ))
    for key, caption, top in (("valid_qps", "Valid requests/s", 103), ("p99_ms", "P99 (ms)", 269)):
        peak = max(row[key] for pair in pairs for row in pair)
        step = max(1, math.ceil(peak / 30)) * 10
        elements.append(f'<text x="25" y="{top - 13}" font-weight="bold">{caption}</text>')
        for tick in range(4):
            y = top + (3 - tick) * 39
            elements.extend((
                f'<line x1="{left}" x2="{right}" y1="{y}" y2="{y}" stroke="#d6dfe6"/>',
                f'<text x="{left - 12}" y="{y + 4}" text-anchor="end">{step * tick}</text>',
            ))
        for idx, color in enumerate(colors):
            points = []
            for x, pair in zip(xs, pairs):
                row = pair[idx]
                y = top + 117 - 39 * row[key] / step
                points.append((x + (idx * 2 - 1) * 5, y, row))
            xy = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in points)
            elements.append(f'<polyline points="{xy}" fill="none" stroke="{color}" stroke-width="2.5"/>')
            for x, y, row in points:
                fill = color if qualifies(row, threshold, budget) else "white"
                elements.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{fill}" stroke="{color}" stroke-width="2">'
                    f'<title>{labels[idx]}, {row["concurrency"]} clients, {row[key]:.2f}, '
                    f'{valid_percent(row)} valid</title></circle>'
                )
    for x, (row, _) in zip(xs, pairs):
        elements.append(f'<text x="{x:.1f}" y="410" text-anchor="middle">{row["concurrency"]}</text>')
    elements.extend((
        f'<text x="{width / 2}" y="437" text-anchor="middle">Concurrent clients</text>',
        '</g></svg>',
    ))
    return "\n".join(elements) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--svg", type=Path, help="also write a version comparison chart")
    args = parser.parse_args()
    try:
        before, after = (json.loads(p.read_text(encoding="utf-8")) for p in (args.baseline, args.candidate))
        print(comparison(before, after))
        if args.svg:
            if args.svg.resolve() in (args.baseline.resolve(), args.candidate.resolve()):
                parser.error("refusing to overwrite an input report")
            args.svg.write_text(comparison_svg(before, after), encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as error:
        parser.error(str(error))
