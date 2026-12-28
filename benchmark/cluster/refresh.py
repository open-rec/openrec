"""Exercise a disposable Cluster with live writes, full refreshes and model switches."""

import argparse
import http.client
import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event
from uuid import uuid4

from benchmark import ROOT
from benchmark.load.driver import payload, workload
from benchmark.reporting.report import TOP_K, Sample, graph_counts, summarize
from scripts.lib.item_api import connection, decode, finite_number, get

clock = time.monotonic
PROBE_ITEMS = ("item_75", "item_1", "item_2")


def check_probe_fixture(db, candidates):
    """Do not compare model scores across changing feature windows."""
    if len(set(candidates)) != 3 or not all(value.strip() for value in candidates):
        raise ValueError("use three distinct model probe items")
    keys = ["feature:user:{user_4108}", *(f"feature:item:{{{item}}}" for item in candidates)]
    for key, raw in zip(keys, db.mget(keys)):
        snapshot = json.loads(raw) if raw else {}
        if snapshot.get("recentEventStats") or snapshot.get("recentEventTimeCounts"):
            raise ValueError(f"{key} has live event buckets. Use an untouched fixture for rollback probes.")


def post(origin, path, body):
    with closing(connection(origin, 90)) as client:
        client.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        response = client.getresponse()
        result = json.loads(response.read())
        if response.status != 200 or result["status"] not in (True, "success"):
            raise RuntimeError(f"failed POST {path}")
        return result["data"]


def scores(args, candidates, epoch):
    values = post(args.rank, "/model/score/static", {
        "user_id": "user_4108", "candidate_ids": candidates, "context": {"request_time": epoch},
    })
    if set(values) != set(candidates) or not all(finite_number(v) for v in values.values()):
        raise ValueError("invalid rank probe response")
    return values


def check_model(args, model, epoch):
    current = json.loads(get(args.rank, "/health", 5))["data"]
    if not current["ready"] or current["model"]["type"] != model:
        raise RuntimeError(f"expected a healthy {model} model")
    return scores(args, args.probe_items, epoch)


def switch_schedule(seconds, cycles):
    """Alternate FM and LR at a fixed cadence, leaving three seconds for startup."""
    for step in range(2 * cycles):
        yield 3 + step * seconds / (2 * cycles), ("fm", "lr")[step % 2]


def maintain(args, start, epoch):
    operations = []

    def execute(kind):
        begin = clock()
        if kind == "refresh":
            post(args.rank, "/model/refresh-features", {})
        else:
            base = f"{args.item_root}/{kind}/{kind}"
            active = post(args.rank, "/model/load", {
                "type": kind, "model": base + ".pth", "feature": base + ".features.json",
            })
            if active["type"] != kind or active["target_type"] != "item":
                raise RuntimeError("unexpected item model")
        row = {"operation": kind, "start_s": round(begin - start, 3), "end_s": round(clock() - start, 3)}
        if kind != "refresh":
            row["scores"] = check_model(args, kind, epoch)
        return row

    if args.case == "steady":
        return operations
    with ThreadPoolExecutor(2) as pool:
        for offset, model in switch_schedule(args.seconds, args.cycles):
            time.sleep(max(0, start + offset - clock()))
            futures = []
            if args.case in ("refresh", "mixed"):
                futures.append(pool.submit(execute, "refresh"))
            if args.case in ("mixed", "scheduled"):
                time.sleep(.5)
                futures.append(pool.submit(execute, model))
            operations.extend(f.result() for f in futures)
    return operations


def push(args, kind, rows):
    post(args.server, "/api/push/" + kind, {
        "requestId": str(uuid4()), "body": {"cmd": "INSERT", "data": rows},
    })


def write(args, scene, readers, pending, stop):
    while not stop.is_set():
        begin = clock()
        now = str(int(time.time()))
        item = uuid4().hex
        pending.append((item, begin, None))
        push(args, "item", [dict(id=item, scene=scene, title=item, status=1, pubTime=now,
                                 modifyTime=now, expireTime="4102444800", category="category_414",
                                 tags="tag_414", weight=1)])
        push(args, "event", [dict(eventId=uuid4().hex, userId=uid, itemId=item, scene=scene,
                                  type="click", time=now, value="1", traceId=uuid4().hex, isLogin=True)
                             for uid in readers])
        pending[-1] = (item, begin, clock())
        stop.wait(max(0, begin + 1 - clock()))


def newest(args, scene):
    with closing(connection(args.server, 5)) as client:
        client.request("GET", f"/internal/serving-graph/recall/new?scene={scene}&size=100",
                       headers={"X-OpenRec-Token": os.environ["SERVING_GRAPH_TOKEN"]})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError("cannot check live new items")
        return {hit["id"] for hit in json.loads(response.read())["data"]}


def event_counts(db, kind, ids):
    keys = [f"feature:{kind}:{{{uid}}}" for uid in ids]
    return [json.loads(row)["features"]["event_count"] if row else 0 for row in db.mget(keys)]


def settle_counts(db, items, readers, deadline):
    """Both Redis projections must converge within the visibility drain budget."""
    start = clock()
    first = None
    while True:
        item_counts = event_counts(db, "item", items)
        user_counts = event_counts(db, "user", readers)
        mismatches = {
            "items": sum(count != len(readers) for count in item_counts),
            "users": sum(count != len(items) for count in user_counts),
        }
        if first is None:
            first = mismatches
        # A surplus cannot be explained by a late write.
        surplus = any(n > len(readers) for n in item_counts) or any(n > len(items) for n in user_counts)
        remaining = deadline - clock()
        if not any(mismatches.values()) or surplus or remaining <= 0:
            return {
                "item_click_counts": stats(item_counts),
                "user_click_counts": stats(user_counts),
                "totals_match": not any(mismatches.values()),
                "count_check": {"initial_mismatches": first, "final_mismatches": mismatches,
                                "wait_ms": round(1000 * (clock() - start))},
            }
        time.sleep(min(.2, remaining))


def observe(args, db, scene, pending, finished, readers):
    # Independent observations allow ranking to become visible before ES or vice versa.
    observed = {"new": {}, "rank": {}, "all_clicks": {}}
    deadline = None
    while True:
        if finished.is_set() and deadline is None:
            deadline = clock() + 60
        starts = {item: start for item, start, _ in pending.copy()}
        for kind, stamps in observed.items():
            ids = sorted(starts.keys() - stamps.keys())
            if not ids:
                continue
            if kind == "new":
                hits = newest(args, scene)
            elif kind == "rank":
                values = scores(args, ids, int(time.time()))
                hits = {k for k, v in values.items() if v > 0}
            else:
                counts = event_counts(db, "item", ids)
                hits = {k for k, v in zip(ids, counts) if v == args.clicks}
            end = clock()
            for item in ids:
                if item in hits:
                    stamps[item] = round(1000 * (end - starts[item]))
        if deadline and (clock() > deadline or all(len(s) == len(starts) for s in observed.values())):
            return observed, settle_counts(db, list(starts), readers, deadline)
        time.sleep(.2)


def stats(values):
    data = sorted(values)
    return {"n": len(data), **({
        "p50": data[math.ceil(.5 * len(data)) - 1],
        "p95": data[math.ceil(.95 * len(data)) - 1], "max": data[-1],
    } if data else {})}


def recommend(args, users, prefix, worker, stop):
    samples = []
    index = worker
    with closing(connection(args.server, 5)) as client:
        while not stop.is_set():
            data = payload(users[index % len(users)], f"{prefix}-{index}")
            begin = time.monotonic_ns()
            try:
                client.request("POST", "/api/recommend", data, {"Content-Type": "application/json"})
                response = client.getresponse()
                body = response.read()
                end = time.monotonic_ns()
                outcome, items = decode(response.status, body, "cluster", TOP_K)
                if outcome == "ok" and any(row["rankScore"] <= 0 for row in items):
                    outcome = "nonpositive_rank"
            except (http.client.HTTPException, OSError) as exc:
                end = time.monotonic_ns()
                client.close()
                items = []
                outcome = "timeout" if isinstance(exc, TimeoutError) else "transport_error"
            samples.append(Sample(index, begin, end, outcome, len(items)))
            index += args.clients
    return samples


def rss(pids, stop):
    result = {}
    start = clock()
    next_sample = start
    while not stop.is_set():
        now = clock()
        for name, pid in pids.items():
            lines = Path(f"/proc/{int(pid)}/status").read_text().splitlines()
            amount = next(int(line.split()[1]) for line in lines if line.startswith("VmRSS:"))
            mib = round(amount / 1024, 1)
            row = result.setdefault(name, {"start": mib, "peak": mib})
            row.update(end=mib, peak=max(row["peak"], mib))
            if now >= next_sample:
                row.setdefault("samples", []).append([round(now - start, 2), mib])
        if now >= next_sample:
            next_sample += 10
        stop.wait(.2)
    return result


def metrics(args):
    counters = {}
    for line in get(args.rank, "/metrics", 5).decode().splitlines():
        if re.match(r"openrec_rank_(delta_batches|delta_entities|background_refresh)_total[{]", line):
            name, value = line.split()
            counters[name] = int(float(value))
    graph = graph_counts(get(args.server, "/actuator/prometheus", 5).decode())
    if not graph:
        raise ValueError("warm the default item graph before measuring")
    return counters, graph


def run_case(args, db):
    users, inputs = workload(ROOT / "data/test")
    if not json.loads(get(args.server, "/ready", 5)).get("ready"):
        raise RuntimeError("rec-server is not ready")
    db.ping()
    check_probe_fixture(db, args.probe_items)
    epoch = int(time.time())
    initial = check_model(args, "lr", epoch)
    scene = "test" + uuid4().hex[:12]
    readers = [uuid4().hex for _ in range(args.clicks)]
    newest(args, scene)
    metrics(args)
    push(args, "user", [dict(id=uid, name=uid, registerTime=str(epoch)) for uid in readers])
    stop, finished = Event(), Event()
    pending = []
    before, graph_before = metrics(args)
    start = clock()
    with ThreadPoolExecutor(args.clients + 4) as pool:
        memory = pool.submit(rss, dict(pair.split("=") for pair in args.pid), stop)
        visibility = pool.submit(observe, args, db, scene, pending, finished, readers)
        writes = pool.submit(write, args, scene, readers, pending, stop)
        traffic = [pool.submit(recommend, args, users, scene, i, stop) for i in range(args.clients)]
        cpu = time.process_time()
        try:
            operations = maintain(args, start, epoch)
            time.sleep(max(0, start + args.seconds - clock()))
        finally:
            stop.set()
            try:
                writes.result()
            finally:
                finished.set()
        samples = [s for job in traffic for s in job.result()]
        cpu = time.process_time() - cpu
        after, graph_after = metrics(args)
        observed, counts = visibility.result()
    final = check_model(args, "lr", epoch)
    # Preserve measured traffic even if another writer changed the probe fixture.
    probe_error = None
    try:
        check_probe_fixture(db, args.probe_items)
    except ValueError as error:
        probe_error = str(error)
    row = summarize(args.clients, [], samples, graph_before, graph_after, cpu)
    row.pop("warmup_outcomes")
    row["max_ms"] = round(max(s.end_ns - s.start_ns for s in samples) / 1e6, 3)
    return dict(case=args.case, cycles=args.cycles, inputs=inputs, request_prefix=scene, recommendations=row,
                operations=operations, initial=initial, final=final, probe_error=probe_error, rss_mib=memory.result(),
                items=len(pending), readers=len(readers), clicks=len(pending) * len(readers),
                **counts,
                visibility_ms={key: stats(values.values()) for key, values in observed.items()},
                ack_ms=stats(round(1000 * (end - begin)) for _, begin, end in pending),
                rank_metrics={k: v - before.get(k, 0) for k, v in after.items() if v != before.get(k, 0)})


def validation_errors(result):
    """Fail a live check on silent DAG degradation as well as transport failures."""
    errors = []
    if result.get("probe_error"):
        errors.append(result["probe_error"])
    row = result["recommendations"]
    if not row["attempts"] or row["attempts"] != row["full_lists"]:
        errors.append("incomplete or unranked recommendations")
    if row["graph_counter_deltas"] != {"executions": row["attempts"]}:
        errors.append("graph counts differ or nodes degraded")
    if not result["items"] or not result["totals_match"]:
        errors.append("inconsistent user or item click counts")
    for probe in ("new", "rank", "all_clicks"):
        if result["visibility_ms"][probe]["n"] != result["items"]:
            errors.append(f"missing {probe} observations")

    metrics = result["rank_metrics"]

    def count(metric, outcome):
        return sum(v for k, v in metrics.items() if k.startswith("openrec_rank_" + metric + "_total{")
                   and f'result="{outcome}"' in k and 'target_type="item"' in k)

    if any('result="error"' in key or value < 0 for key, value in metrics.items()):
        errors.append("rank maintenance errors or reset counters")
    if not count("delta_batches", "published"):
        errors.append("no item delta publications")
    if result["case"] == "scheduled" and not count("background_refresh", "success"):
        errors.append("no scheduled item refresh")

    initial = result["initial"]

    def valid_probe(values):
        return (values.keys() == initial.keys() and bool(values)
                and all(finite_number(v) and v > 0 for v in values.values()))

    if not valid_probe(initial) or not valid_probe(result["final"]) or result["final"] != initial:
        errors.append("LR probe scores changed")
    ops = result["operations"]
    switches = [op for op in ops if op["operation"] != "refresh"]
    cycles = result.get("cycles", 1)
    if result["case"] in ("mixed", "scheduled"):
        if ([op["operation"] for op in switches] != ["fm", "lr"] * cycles
                or any(not valid_probe(op["scores"])
                       or (op["scores"] == initial) != (op["operation"] == "lr") for op in switches)):
            errors.append("model switch or rollback probe failed")
    refreshes = [op for op in ops if op["operation"] == "refresh"]
    if result["case"] in ("mixed", "refresh") and len(refreshes) != 2 * cycles:
        errors.append("incomplete full refresh schedule")
    if result["case"] == "mixed":
        if any(
            max(r["start_s"], s["start_s"]) >= min(r["end_s"], s["end_s"])
            for r, s in zip(refreshes, switches)
        ):
            errors.append("refresh and switch requests did not overlap")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-cluster", action="store_true", required=True,
                        help="Allow inserts, full refresh and replacement of the active item model")
    parser.add_argument("--server", required=True)
    parser.add_argument("--rank", required=True)
    parser.add_argument("--redis-port", type=int, required=True, help="Local Redis port")
    parser.add_argument("--case", choices=["steady", "refresh", "mixed", "scheduled"], required=True)
    parser.add_argument("--item-root", required=True, help="Path inside rank-engine containing lr/ and fm/")
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--cycles", type=int, default=1,
                        help="Number of complete maintenance cycles over the measurement window")
    parser.add_argument("--clients", type=int, default=8)
    parser.add_argument("--clicks", type=int, default=32)
    parser.add_argument("--probe-items", nargs=3, default=PROBE_ITEMS,
                        help="three fixed fixture IDs without rolling live event features")
    parser.add_argument("--check", action="store_true", help="Exit with a failure on any validation error")
    parser.add_argument("--pid", action="append", default=[], help="Optional Linux process NAME=PID")
    args = parser.parse_args()
    if not (20 <= args.seconds <= 900 and 1 <= args.clients and 1 <= args.clicks <= 100):
        parser.error("use 20-900 seconds, positive clients and 1-100 clicks")
    if not 1 <= args.cycles <= args.seconds // 20 or (args.case == "steady" and args.cycles != 1):
        parser.error("allow at least 20 seconds per cycle and one cycle for steady traffic")
    import redis
    with redis.Redis(host="127.0.0.1", port=args.redis_port, socket_timeout=5) as db:
        result = run_case(args, db)
    result["validation_errors"] = validation_errors(result)
    print(json.dumps(result, indent=2))
    if args.check and result["validation_errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
