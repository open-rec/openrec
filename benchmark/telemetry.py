"""Derive per-window JVM and item graph costs from the existing Prometheus scrapes."""

import math
import re
from collections import defaultdict

NODE = "openrec_graph_node_"
WATCHED = {
    "process_cpu_time_ns_total",
    "process_start_time_seconds",
    "jvm_memory_used_bytes",
    "jvm_gc_pause_seconds_count",
    "jvm_gc_pause_seconds_sum",
    *(
        NODE + kind + "_seconds_" + field
        for kind in ("latency", "queue_latency")
        for field in ("count", "sum")
    ),
}


def snapshot(text):
    values = defaultdict(float)
    for line in text.splitlines():
        if not line.startswith(("process_", "jvm_", NODE)):
            continue
        series, _, value = line.rpartition(" ")
        name = series.partition("{")[0]
        if name not in WATCHED:
            continue
        try:
            number = float(value)
        except ValueError:
            continue
        if not math.isfinite(number) or number < 0:
            continue
        labels = dict(re.findall(r'(\w+)="([^"]*)"', series))
        if name == "jvm_memory_used_bytes" and labels.get("area") != "heap":
            continue
        if name.startswith(NODE):
            if labels.get("target") != "item" or not labels.get("node"):
                continue
            name = (labels["node"], name[len(NODE) :])
        values[name] += number
    return dict(values)


def costs(before, after):
    """Missing series, process restarts and counter resets must not appear as zero cost."""
    start = "process_start_time_seconds"
    if not before or not after or start not in before or before[start] != after.get(start):
        return None

    def delta(key, scale=1.0):
        if key not in after or key not in before or after[key] < before[key]:
            return None
        return round((after[key] - before[key]) * scale, 6)

    def heap(snapshot_values):
        used = snapshot_values.get("jvm_memory_used_bytes")
        return None if used is None else round(used / 2**20, 3)

    nodes = {}
    for node in sorted({key[0] for key in after if isinstance(key, tuple)}):
        stats = {}
        for prefix, label in (("latency", "execution"), ("queue_latency", "queue")):
            count = delta((node, prefix + "_seconds_count"))
            seconds = delta((node, prefix + "_seconds_sum"))
            if count and seconds is not None:
                stats[label + "_count"] = int(count)
                stats[label + "_mean_ms"] = round(1000 * seconds / count, 4)
        if stats:
            nodes[node] = stats
    return {
        "cpu_seconds": delta("process_cpu_time_ns_total", 1e-9),
        "heap_before_mib": heap(before),
        "heap_after_mib": heap(after),
        "gc_pauses": delta("jvm_gc_pause_seconds_count"),
        "gc_pause_ms": delta("jvm_gc_pause_seconds_sum", 1000),
        "nodes": nodes,
    }


def cost_table(levels):
    if not any(level.get("rec_server") for level in levels):
        return []
    lines = [
        "",
        "## Rec-server resource use",
        "",
        "| Clients | CPU s | Heap before / after (MiB) | GC pause (ms) | Longest mean node execution (ms) |",
        "|---:|---:|---:|---:|---|",
    ]

    def display(value):
        return "—" if value is None else str(value)

    for level in levels:
        costs = level.get("rec_server") or {}
        nodes = [
            (v["execution_mean_ms"], name)
            for name, v in costs.get("nodes", {}).items()
            if "execution_mean_ms" in v
        ]
        slowest = "—"
        if nodes:
            duration, name = max(nodes)
            slowest = f"{name.split('.')[-1]} · {duration:.3f}"
        lines.append(
            f"| {level['concurrency']} | {display(costs.get('cpu_seconds'))} "
            f"| {display(costs.get('heap_before_mib'))} / {display(costs.get('heap_after_mib'))} "
            f"| {display(costs.get('gc_pause_ms'))} | {slowest} |"
        )
    return lines
