"""Check ranked item and user traffic during a Cluster maintenance window."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import http.client
import json
import math
import sys
import time
from uuid import uuid4

from benchmark import ROOT
from benchmark.load.driver import workload
from scripts.lib.item_api import connection, decode


def post(client, route, request_id, body):
    packet = json.dumps({"requestId": request_id, "body": body}).encode()
    try:
        client.request("POST", route, packet, {"Content-Type": "application/json"})
        response = client.getresponse()
        return response.status, response.read()
    except (http.client.HTTPException, OSError):
        client.close()
        return 0, b""


def classify(code, raw):
    status, items = decode(code, raw, "cluster", 10)
    flags = []
    if status == "ok":
        ctx = json.loads(raw)["data"].get("context")
        keys = ("timedOut", "degraded")
        if not isinstance(ctx, dict) or any(type(ctx.get(k)) is not bool for k in keys):
            status = "missing_context"
        else:
            flags = [k for k in keys if ctx[k]]
    return status, items, flags


def reader(origin, users, prefix, worker, end):
    target = "user" if worker % 8 == 0 else "item"
    query = "CN" if target == "user" else "item"
    observations = []
    with closing(connection(origin, 5)) as client:
        while time.monotonic() < end:
            i = len(observations)
            uid = "user_0" if target == "user" else users[(worker * 307 + i) % len(users)]
            body = {"userId": uid, "scene": "scene_0", "type": "click", "size": 10,
                    "params": {"ab": "default", "query": query}}
            start = time.monotonic()
            code, raw = post(client, "/api/recommend/" + target, f"{prefix}-{worker}-{i}", body)
            latency = (time.monotonic() - start) * 1000
            status, items, flags = classify(code, raw)
            observations.append((target, status, latency, len(items), flags))
    return observations


def writer(origin, users, prefix, end):
    results = Counter()
    with closing(connection(origin, 5)) as client:
        while time.monotonic() < end:
            i = sum(results.values())
            event = {"userId": users[i % len(users)], "itemId": f"item_{i % 50 + 10}",
                     "eventId": f"{prefix}-click-{i}", "traceId": f"{prefix}-write-{i}",
                     "scene": "scene_0", "time": str(int(time.time())), "type": "click", "value": "1"}
            code, raw = post(client, "/api/push/event", event["traceId"], {"cmd": "INSERT", "data": [event]})
            try:
                reply = json.loads(raw)
                success = code == 200 and reply.get("status") is True and reply.get("code") == 200
            except (AttributeError, ValueError):
                success = False
            results["ok" if success else "failed"] += 1
            time.sleep(1)
    return results


def summary(records):
    times = sorted(row[2] for row in records)
    if not times:
        raise ValueError("no responses for this target")
    return {"requests": len(records), "outcomes": dict(Counter(row[1] for row in records)),
            "full": sum(row[3] == 10 for row in records), "flags": dict(Counter(
                flag for row in records for flag in row[4])),
            "p99_ms": round(times[math.ceil(.99 * len(times)) - 1], 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--clients", type=int, default=8)
    parser.add_argument("--write", action="store_true", help="push real clicks to a disposable Cluster")
    args = parser.parse_args()
    if args.clients < 2 or args.seconds < 1:
        parser.error("need at least two clients and one second")
    users, _ = workload(ROOT / "data/test")
    prefix = "soak-" + uuid4().hex
    print("Run prefix " + prefix, file=sys.stderr, flush=True)
    start = time.monotonic()
    end = start + args.seconds
    with ThreadPoolExecutor(args.clients + 1) as pool:
        readers = [pool.submit(reader, args.server, users, prefix, i, end) for i in range(args.clients)]
        writes = pool.submit(writer, args.server, users, prefix, end) if args.write else None
        rows = [r for task in readers for r in task.result()]
        events = writes.result() if writes else {}
    targets = {target: summary([r for r in rows if r[0] == target]) for target in ("item", "user")}
    print(json.dumps({"prefix": prefix, "clients": args.clients, "seconds": round(time.monotonic() - start, 2),
                      "writes": events, "targets": targets}, indent=2))
    return int(not passed(targets, events if args.write else None))


def passed(targets, writes):
    if writes is not None and (not writes.get("ok") or writes.get("failed")):
        return False
    return all(row["outcomes"] == {"ok": row["requests"]} and not row["flags"]
               and row["full"] == row["requests"] for row in targets.values())


if __name__ == "__main__":
    raise SystemExit(main())
