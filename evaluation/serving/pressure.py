"""Replay a frozen public cohort against the item API with bounded concurrency."""

import argparse
import json
import math
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from queue import Empty, SimpleQueue

from evaluation import ROOT
from evaluation.data.dataset import load, write_json
from evaluation.serving.client import recommend, verify_model
from evaluation.serving.runtime import FAMILIES, verify_runtime
from scripts.lib.item_api import connection, get


def measure(args, cases, concurrency, warmup=100):
    def worker():
        results = []
        with closing(connection(args.server, args.timeout)) as client:
            while True:
                try:
                    index, case = pending.get_nowait()
                except Empty:
                    return results
                start = time.perf_counter_ns()
                outcome, ids = recommend(client, index, case, args)
                end = time.perf_counter_ns()
                if outcome == "ok" and len(ids) != args.k:
                    outcome = "short"
                results.append((outcome, start, end))

    pending = SimpleQueue()
    for i in range(warmup):
        pending.put((i, cases[i % len(cases)]))
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(worker) for _ in range(concurrency)]
        warm = [row for task in futures for row in task.result()]
        if any(row[0] != "ok" for row in warm):
            raise ValueError(f"incomplete warmup {Counter(row[0] for row in warm)}")
        for i, case in enumerate(cases, warmup):
            pending.put((i, case))
        futures = [pool.submit(worker) for _ in range(concurrency)]
        samples = [row for task in futures for row in task.result()]
    counts = Counter(row[0] for row in samples)
    ms = sorted((end - start) / 1e6 for _, start, end in samples)
    elapsed = (max(s[2] for s in samples) - min(s[1] for s in samples)) / 1e9
    return {
        "concurrency": concurrency,
        "warmup": warmup,
        "outcomes": counts,
        "valid_qps": counts["ok"] / elapsed,
        "client_ms": {f"p{q}": ms[math.ceil(q * len(ms) / 100) - 1] for q in (50, 95, 99)},
    }


def run(args):
    split, cases = load(args.split)
    _, bundle = verify_model(
        args.split / "train", args.model_root, ROOT
    )

    def state():
        ready = json.loads(get(args.server, "/ready", args.timeout))
        if not ready["ready"] or ready.get("replayEpochSeconds") != split["cutoff"]:
            raise ValueError("expected a ready, fixed-clock server")
        return verify_runtime(args, ready, split["cutoff"], args.model_root, bundle)

    runtime = state()
    levels = [measure(args, cases * args.repeats, n) for n in args.concurrency]
    if state() != runtime:
        raise ValueError("serving configuration changed")
    return dict(
        mode=args.mode,
        k=args.k,
        repeats=args.repeats,
        cases_sha256=split["cases_sha256"],
        levels=levels,
        **runtime,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("standalone", "cluster"))
    parser.add_argument("--server", required=True)
    parser.add_argument("--split", type=Path, required=True)
    parser.add_argument("--model-root", type=Path, required=True)
    parser.add_argument("--rank-server")
    parser.add_argument("--rank-model", choices=FAMILIES)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--concurrency", type=int, nargs="+", default=[8, 16])
    parser.set_defaults(timeout=5, k=10, query=None, board="guess", experiment="default")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats must be positive")
    if args.output.exists() or not all(1 <= n <= 128 for n in args.concurrency):
        parser.error("use a new output and concurrency levels from 1 to 128")
    write_json(args.output, run(args))
