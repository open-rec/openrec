"""Summarize graph traces captured during a single isolated product replay."""

import json
import math
from collections import Counter, defaultdict

from evaluation.data.dataset import digest


def node_diagnostics(path, summary_path):
    report = json.loads(summary_path.read_text())
    guess = report["boards"]["guess"]
    graph = report["graph"]
    statuses = defaultdict(Counter)
    elapsed = defaultdict(list)
    requests = set()
    affected = deadlines = 0
    with path.open() as lines:
        for line in lines:
            if "graph_trace=" not in line:
                continue
            trace = json.loads(line.split("graph_trace=", 1)[1])
            context = trace["context"]
            if (
                context["targetType"] != "item"
                or context["experiment"] != guess["experiment"]
                or context["graphVersion"] != graph["version"]
            ):
                raise ValueError("trace contains an unexpected graph or route")
            uid = context["requestId"]
            if not uid or uid in requests:
                raise ValueError("missing or duplicate request ID")
            requests.add(uid)
            deadlines += int(trace["deadlineExceeded"])
            affected += int(any(node["status"] != "SUCCESS" for node in trace["nodes"]))
            for node in trace["nodes"]:
                name = node["nodeName"]
                statuses[name][node["status"]] += 1
                elapsed[name].append(node["queuedMillis"] + node["executionMillis"])
    n = guess["cases"]
    if len(requests) != n or not statuses or any(len(times) != n for times in elapsed.values()):
        raise ValueError("expected one complete graph trace per case, excluding warmup")
    nodes = {}
    for name, times in elapsed.items():
        times.sort()
        nodes[name] = {
            "statuses": dict(statuses[name]),
            "p99_ms": times[math.ceil(n * 0.99) - 1],
            "max_ms": times[-1],
        }
    return {
        "summary_sha256": digest(summary_path),
        "requests": n,
        "deadline_exceeded": deadlines,
        "requests_with_non_success_node": affected,
        "nodes": nodes,
    }
