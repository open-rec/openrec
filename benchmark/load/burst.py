"""Send synchronized waves of item requests using a fresh connection per client."""

import argparse
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from threading import Barrier

from benchmark import ROOT
from benchmark.load.driver import counters, payload, preflight, send_sample, workload
from benchmark.reporting.report import summarize
from scripts.lib.item_api import connection


def wave(args, pool, users, offset):
    gate = Barrier(args.clients + 1, timeout=30)

    def issue(index):
        data = payload(users[index % len(users)], index)
        with closing(connection(args.server, args.timeout)) as client:
            gate.wait()
            return send_sample(client, index, data, args.mode)

    before, _ = counters(args)
    futures = [pool.submit(issue, i) for i in range(offset, offset + args.clients)]
    started = datetime.now(timezone.utc)
    cpu = time.process_time()
    gate.wait()
    samples = [job.result() for job in futures]
    elapsed_cpu = time.process_time() - cpu
    after, _ = counters(args)
    row = summarize(args.clients, [], samples, before, after, elapsed_cpu)
    del row["warmup_outcomes"]
    starts = [s.start_ns for s in samples]
    row["launch_ms"] = round((max(starts) - min(starts)) / 1e6, 3)
    row["started_utc"] = started.isoformat()
    return row


def errors(row):
    failures = []
    if row["full_lists"] != row["attempts"]:
        failures.append("incomplete responses")
    if row["graph_counter_deltas"] != {"executions": row["attempts"]}:
        failures.append("missing, mismatched or degraded graph counters")
    return failures


def run(args):
    preflight(args)
    users, inputs = workload(ROOT / "data/test")
    if not users:
        raise ValueError("No eligible fixture users")
    results = []
    with ThreadPoolExecutor(max_workers=args.clients) as pool:
        for i in range(args.waves):
            if i:
                time.sleep(args.idle)
            row = wave(args, pool, users, args.offset + i * args.clients)
            row["errors"] = errors(row)
            results.append(row)
    return {"mode": args.mode, "clients": args.clients, "idle_seconds": args.idle,
            "offset": args.offset, "inputs": inputs, "waves": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("standalone", "cluster"))
    parser.add_argument("--server", default="http://127.0.0.1:13579")
    parser.add_argument("--console", default="http://127.0.0.1:8095")
    parser.add_argument("--clients", type=int, default=100)
    parser.add_argument("--waves", type=int, default=10)
    parser.add_argument("--idle", type=float, default=0.5)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=5)
    args = parser.parse_args()
    if min(args.clients, args.waves) < 1 or args.offset < 0:
        parser.error("clients and waves must be positive and offset must be nonnegative")
    if not math.isfinite(args.idle) or args.idle < 0 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("idle must be finite and nonnegative and timeout must be finite and positive")
    result = run(args)
    print(json.dumps(result, indent=2))
    if any(row["errors"] for row in result["waves"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
