"""Measure the same live inserts on several rankers sharing one isolated news replay."""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from evaluation.serving.runtime import serving_data
from scripts.lib.item_api import connection, finite_number, get


def post(origin, path, payload, timeout):
    with closing(connection(origin, timeout)) as client:
        client.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
        response = client.getresponse()
        body = json.loads(response.read())
        if response.status != 200 or body["status"] not in (True, "success"):
            raise RuntimeError(f"failed POST {path}")
        return body["data"]


def probe(args, rankers, pool, scene):
    item = uuid4().hex
    now = str(int(time.time()))
    article = dict(id=item, scene=scene, title=item, status=1, pubTime=now, modifyTime=now,
                   expireTime="4102444800", category="category_414", tags="tag_414", weight=1)
    click = dict(eventId=item, userId="fresh-user", itemId=item, scene=scene,
                 type="click", time=now, value="1", traceId=item, isLogin=True)

    def elapsed():
        return round(1000 * (time.monotonic() - start))

    def score(name):
        result = post(rankers[name], "/model/score/static", {
            "user_id": args.reader, "candidate_ids": [item],
            "context": {"request_time": int(now)},
        }, args.timeout)[item]
        if not finite_number(result):
            raise ValueError("invalid score")
        return name, result, elapsed()

    row = {"rankers": {name: {} for name in rankers}}
    start = time.monotonic()
    for kind, data in (("item", article), ("event", click)):
        post(args.server, "/api/push/" + kind, {
            "requestId": str(uuid4()), "body": {"cmd": "INSERT", "data": [data]},
        }, args.timeout)
        row[kind + "_ack_ms"] = elapsed()
    pending = set(rankers)
    while time.monotonic() - start < args.timeout:
        if "new_ms" not in row:
            path = f"/internal/serving-graph/recall/new?scene={scene}&size=100"
            if any(hit["id"] == item for hit in serving_data(args, path)):
                row["new_ms"] = elapsed()
        if "new_ms" in row:
            for name, value, stamp in pool.map(score, sorted(pending)):
                observed = row["rankers"][name]
                observed.setdefault("initial_score", value)
                if value and "rank_ms" not in observed:
                    observed.update(score=value, rank_ms=stamp)
                if value and (args.expected_score is None or abs(value - args.expected_score) <= 1e-6):
                    if args.expected_score is not None:
                        observed["expected_ms"] = stamp
                    pending.remove(name)
            if not pending:
                break
        time.sleep(.08)
    row["timeouts"] = sorted(pending)
    return row


def run(args):
    rankers = dict(args.rank)
    if len(rankers) != len(args.rank) or args.samples < 1 or args.timeout <= 0:
        raise ValueError("use unique ranker names and positive samples and timeout")
    models = []
    for url in rankers.values():
        health = json.loads(get(url, "/health", args.timeout))["data"]
        if not health["ready"] or health["replay_epoch_seconds"]:
            raise ValueError("each ranker must be ready and use a live clock")
        models.append(health["model"])
    if args.expected_score is not None and not finite_number(args.expected_score):
        raise ValueError("expected score must be finite")
    if any(model != models[0] for model in models[1:]):
        raise ValueError("different active model metadata")
    scene = "probe_" + uuid4().hex[:12]
    rows = []
    with ThreadPoolExecutor(max_workers=len(rankers)) as pool:
        for _ in range(args.samples):
            rows.append(probe(args, rankers, pool, scene))
            args.output.write_text(json.dumps(rows, indent=2) + "\n")
    if any(row["timeouts"] for row in rows):
        raise RuntimeError("incomplete results retained in output")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True, help="isolated writable Cluster server")
    parser.add_argument("--rank", action="append", nargs=2, required=True, metavar=("NAME", "URL"))
    parser.add_argument("--expected-score", type=float, help="also time convergence to a known clicked score")
    parser.add_argument("--reader", default="user_16")
    parser.add_argument("--timeout", type=float, default=12)
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
