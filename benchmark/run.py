"""Measure the item API of an already running OpenRec sample deployment."""

import argparse
import csv
import hashlib
import http.client
import json
import math
import os
import platform
import queue
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from pathlib import Path

from report import (
    TOP_K,
    Sample,
    assess,
    findings,
    graph_counts,
    graph_delta,
    qualifies,
    summarize,
    write_report,
)
from telemetry import costs, snapshot

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/lib"))
from item_api import connection, decode, get

SCENE = "scene_0"
PROTOCOL = "item-v1"


def workload(directory):
    """Cycle through distinct users with click history, excluding the startup probe."""
    users = set()
    inputs = {}
    for name in ("user.csv", "item.csv", "event.csv"):
        path = directory / name
        with path.open(encoding="utf-8", newline="") as stream:
            count = 0
            for row in csv.DictReader(stream):
                count += 1
                if name == "event.csv" and row["scene"] == SCENE and row["type"] == "click":
                    users.add(row["user_id"])
        inputs[name] = {"rows": count, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    users.discard("user_0")
    # Stable across Python versions and independent of event order or click frequency.
    order = sorted(users, key=lambda uid: hashlib.sha256(uid.encode()).digest())
    return order, inputs


def payload(uid, index):
    body = {
        "userId": uid,
        "deviceId": "benchmark-" + uid,
        "scene": SCENE,
        "type": "click",
        "size": TOP_K,
        "debug": False,
        "params": {"ab": "default", "query": "item"},
    }
    return json.dumps({"requestId": f"benchmark-{index}", "body": body}).encode()


def classify(status, raw, mode):
    outcome, items = decode(status, raw, mode, TOP_K)
    return outcome, len(items)


def preflight(args):
    health = json.loads(get(args.console, "/health", args.timeout))
    if not isinstance(health, dict) or health.get("mode") != args.mode:
        raise RuntimeError(f"Expected a {args.mode} deployment. Check --console and the selected mode.")
    if health.get("status") != "ok" or health.get("rec_server") != "ready":
        raise RuntimeError("Console dependencies are unhealthy")
    ready = json.loads(get(args.server, "/ready", args.timeout))
    if (
        not isinstance(ready, dict)
        or ready.get("ready") is not True
        or "item:default" not in (ready.get("warmedRoutes") or [])
    ):
        raise RuntimeError("rec-server has not warmed item:default")


def send_sample(client, index, data, mode):
    start = time.perf_counter_ns()
    try:
        client.request("POST", "/api/recommend", data, {"Content-Type": "application/json"})
        response = client.getresponse()
        raw = response.read()
        end = time.perf_counter_ns()
        outcome, size = classify(response.status, raw, mode)
    except (http.client.HTTPException, OSError) as exc:
        end = time.perf_counter_ns()
        client.close()
        outcome = (
            "timeout" if isinstance(exc, (TimeoutError, socket.timeout)) else "transport_error"
        )
        size = 0
    return Sample(index, start, end, outcome, size)


def measure(pool, clients, jobs, mode):
    # A worker owns its connection. Faster workers take more requests without
    # changing the user set or waiting for a slow worker between requests.
    pending = queue.SimpleQueue()
    for job in jobs:
        pending.put(job)

    def worker(client):
        samples = []
        while True:
            try:
                index, data = pending.get_nowait()
            except queue.Empty:
                return samples
            samples.append(send_sample(client, index, data, mode))

    return sorted((s for batch in pool.map(worker, clients) for s in batch), key=lambda s: s.index)


def counters(args):
    try:
        text = get(args.server, "/actuator/prometheus", args.timeout).decode()
        return graph_counts(text), snapshot(text)
    except (
        OSError,
        http.client.HTTPException,
        RuntimeError,
        ValueError,
        KeyError,
        IndexError,
        OverflowError,
    ):
        return None, None


def levels(args):
    yield from args.concurrency
    current = args.concurrency[-1]
    while not args.fixed and current < args.max_concurrency:
        current = min(current * 2, args.max_concurrency)
        yield current


def run(args):
    users, inputs = workload(ROOT / "data/test")
    if not users:
        raise ValueError("The sample workload needs users with scene_0 clicks")
    schedule = list(levels(args))
    preflight(args)
    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y%m%dT%H%M%S%fZ") + "-" + args.mode
    out = args.output or ROOT / "benchmark/.runtime" / run_id
    out.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((ROOT / "release/openrec.json").read_text(encoding="utf-8"))
    report = {
        "protocol": PROTOCOL,
        "mode": args.mode,
        "started_utc": now.isoformat(),
        "distribution": manifest["version"],
        "rec_server_ref": manifest["components"]["rec-server"]["ref"],
        "driver": {
            "python": platform.python_version(),
            "os": platform.system(),
            "architecture": platform.machine(),
            "logical_cpus": os.cpu_count(),
        },
        "fixture": inputs,
        "scene": SCENE,
        "top_k": TOP_K,
        "user_pool": len(users),
        "schedule": schedule,
        "fixed": args.fixed,
        "min_valid_rate": args.min_valid_rate,
        "max_p99_ms": args.max_p99_ms,
        "requests_per_level": args.requests,
        "warmup_per_level": args.warmup,
        "socket_timeout_seconds": args.timeout,
        "levels": [],
    }
    if args.mode == "cluster":
        report["rank_engine_ref"] = manifest["components"]["rank-engine"]["ref"]
    print("Results:", out, flush=True)
    with (out / "samples.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["concurrency", "phase", "index", "start_ns", "end_ns", "outcome", "items"])
        offset = 0
        for concurrency in schedule:
            end = offset + args.warmup + args.requests
            jobs = [(i, payload(users[i % len(users)], i)) for i in range(offset, end)]
            offset = end
            with ExitStack() as stack:
                clients = [
                    stack.enter_context(closing(connection(args.server, args.timeout)))
                    for _ in range(concurrency)
                ]
                pool = stack.enter_context(ThreadPoolExecutor(max_workers=concurrency))
                if args.warmup:
                    warm_start, _ = counters(args)
                warm = measure(pool, clients, jobs[: args.warmup], args.mode)
                if not report["levels"] and warm and not any(s.outcome == "ok" for s in warm):
                    raise RuntimeError("No valid warmup responses, first outcome: " + warm[0].outcome)
                before, initial = counters(args)
                cpu_start = time.process_time()
                samples = measure(pool, clients, jobs[args.warmup :], args.mode)
                cpu_seconds = time.process_time() - cpu_start
                after, final = counters(args)
            for phase, rows in (("warmup", warm), ("measured", samples)):
                writer.writerows((concurrency, phase, *sample) for sample in rows)
            stream.flush()
            level = summarize(concurrency, warm, samples, before, after, cpu_seconds)
            if args.warmup:
                level["warmup_graph_counter_deltas"] = graph_delta(warm_start, before)
            level["rec_server"] = costs(initial, final)
            report["levels"].append(level)
            result = assess(report["levels"], args.min_valid_rate, args.fixed, schedule[-1], args.max_p99_ms)
            report["assessment"] = result
            write_report(out, report)
            print(
                f"{concurrency:2d} clients  {level['valid_qps']:7.2f} valid QPS  "
                f"p99 {level['p99_ms']:7.2f} ms  {level['outcomes']}",
                flush=True,
            )
            if result["stop"]:
                print(*findings(report), sep="\n")
                break
    if args.fixed:
        return int(any(not qualifies(row, args.min_valid_rate, args.max_p99_ms)
                       for row in report["levels"]))
    return int(result["best_passing_clients"] is None)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    parser.add_argument("mode", choices=("standalone", "cluster"))
    parser.add_argument("--server", default="http://127.0.0.1:13579", help="rec-server origin")
    parser.add_argument("--console", default="http://127.0.0.1:8095", help="rec-console origin")
    parser.add_argument(
        "--concurrency",
        nargs="+",
        type=int,
        metavar="N",
        help="increasing client counts (default 1 2 4 8 16), then double in discovery",
    )
    parser.add_argument(
        "--fixed", action="store_true", help="run only the specified levels without discovery"
    )
    parser.add_argument(
        "--max-concurrency", type=int, default=256, help="discovery ceiling, capped at --requests"
    )
    parser.add_argument("--min-valid-rate", type=float, default=0.99, help="minimum passing fraction")
    parser.add_argument("--max-p99-ms", type=float, help="optional inclusive P99 budget for a passing level")
    parser.add_argument("--requests", type=int, default=1000, help="measured requests per level")
    parser.add_argument("--warmup", type=int, default=100, help="warmup requests per level")
    parser.add_argument("--timeout", type=float, default=5, help="socket timeout in seconds")
    parser.add_argument("--output", type=Path, help="new directory for this run")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be positive and finite")
    args.max_concurrency = min(args.max_concurrency, args.requests)
    if args.max_concurrency < 1:
        parser.error("requests and maximum concurrency must be positive")
    if args.concurrency is None:
        args.concurrency = [c for c in (1, 2, 4, 8, 16) if c <= args.max_concurrency]
    if args.warmup < 0 or not 1 <= min(args.concurrency) <= max(args.concurrency) <= args.requests:
        parser.error("use warmup >= 0 and 1 <= concurrency <= requests")
    if sorted(set(args.concurrency)) != args.concurrency:
        parser.error("concurrency levels must increase strictly")
    if not args.fixed and args.concurrency[-1] > args.max_concurrency:
        parser.error("initial concurrency cannot exceed --max-concurrency")
    if args.max_p99_ms is not None and (not math.isfinite(args.max_p99_ms) or args.max_p99_ms <= 0):
        parser.error("--max-p99-ms must be positive and finite")
    if not 0 < args.min_valid_rate <= 1:
        parser.error("--min-valid-rate must be in (0, 1]")
    try:
        return run(args)
    except (OSError, http.client.HTTPException, ValueError, RuntimeError) as exc:
        parser.exit(2, f"Benchmark stopped: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
