"""Prepare private hourly EB-NeRD replay batches and score live item APIs."""

import argparse
import json
import os
import time
from collections import Counter, defaultdict
from contextlib import closing
from datetime import timezone
from pathlib import Path

from evaluation.analysis.metrics import Summary
from evaluation.data.dataset import digest, read_rows, write_json
from evaluation.data.public import articles
from evaluation.serving.client import recommend
from evaluation.serving.runtime import graph_status, serving_data, verify_rank
from scripts.lib.item_api import connection, get

HOUR = 3600


def envelope(entity, timestamp, **data):
    return dict(schemaVersion=1, entityType=entity, operation="INSERT",
                occurredAt=timestamp * 1000, data=data)


def write_batch(path, rows):
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            print(json.dumps(row, separators=(",", ":")), file=stream)


def bootstrap_events(train, cutoff):
    for row in read_rows(train, "event"):
        stamp = int(row["time"])
        if stamp >= cutoff:
            raise ValueError("future bootstrap event")
        yield envelope("event", stamp, eventId=row["id"], userId=row["user_id"],
                       itemId=row["item_id"], traceId=row["trace_id"], scene=row["scene"],
                       type=row["type"], time=row["time"], value=row["value"], isLogin=True)


def event_rows(index, stamp, user, item, clicked):
    for kind in ("expose", "click") if clicked else ("expose",):
        yield envelope("event", stamp, eventId=f"replay_{index}_{kind}", userId=user,
                       itemId=item, traceId=f"replay_{index}", scene="scene_0", type=kind,
                       time=str(stamp), value="1", isLogin=True)


def stages(cutoff, catalog, history, published, impressions, lag):
    """Never emit a write until both the entity and the event are in the past."""
    if lag < 0:
        raise ValueError("negative publication lag")
    history = sorted(row for row in history if row[0] < cutoff)
    users = {u: f"user_{n}" for n, u in enumerate(sorted({r[1] for r in history}))}
    warmup = next(u for _, u, _, clicked in history if clicked)
    seen = defaultdict(set)
    for _, u, i, _ in history:
        seen[u].add(i)
    fresh = sorted((stamp, i) for i, (stamp, _) in published.items()
                   if cutoff <= stamp < cutoff + 6 * HOUR)
    items = {i: f"item_{n}" for n, i in enumerate(sorted(catalog) + [i for _, i in fresh])}
    visible = set(catalog)
    logged = []
    targets = [defaultdict(set) for _ in range(6)]
    for stamp, u, shown, clicked in sorted(impressions, key=lambda row: row[0]):
        if u not in users or not cutoff <= stamp < cutoff + 6 * HOUR:
            continue
        targets[(stamp - cutoff) // HOUR][u].update(clicked)
        for i in dict.fromkeys(shown):
            if i in items and published[i][0] <= stamp:
                logged.append((stamp, u, i, i in clicked))
    sent = set()
    for step, labels in enumerate(targets):
        now = cutoff + step * HOUR
        articles_batch, feedback = [], []
        for stamp, i in fresh:
            if stamp + lag >= now or i in visible:
                continue
            visible.add(i)
            category = published[i][1]
            articles_batch.append(envelope(
                "item", stamp + lag, id=items[i], title=items[i], scene="scene_0",
                pubTime=str(stamp), modifyTime=str(stamp), expireTime="4102444800",
                category="category_" + category, tags="tag_" + category,
                status=1, weight=1, extFields={}))
        for n, (stamp, u, i, clicked) in enumerate(logged):
            if stamp >= now:
                break
            if n not in sent and i in visible:
                sent.add(n)
                seen[u].add(i)
                feedback.extend(event_rows(n, stamp, users[u], items[i], clicked))
        cases = []
        for u in sorted(labels):
            positives = labels[u] - seen[u]
            if u == warmup or not positives:
                continue
            cases.append(dict(user=users[u], scene="scene_0",
                              relevant=sorted(items[i] for i in positives & visible),
                              unavailable=len(positives - visible)))
        categories = {items[i]: published[i][1] for i in visible}
        yield dict(epoch=now, lag=lag, categories=categories, cases=cases), articles_batch, feedback


def prepare(raw, split, output, lag):
    import pyarrow.parquet as pq

    def timestamp(row):
        return int(row.replace(tzinfo=timezone.utc).timestamp())

    cutoff, catalog, views, paths, _ = articles(raw)
    manifest = json.loads((split / "split.json").read_text())
    if (manifest["cutoff"] != cutoff or manifest["projection"]["dataset"] != "ebnerd"
            or any(digest(path) != manifest["projection"]["files"][str(path.relative_to(raw))]
                   for path in paths)
            or any(digest(split / "train" / name) != checksum
                   for name, checksum in manifest["train"].items())):
        raise ValueError("source files and bootstrap split do not match")
    published = {
        row["article_id"]: (timestamp(row["published_time"]), str(row["category"]))
        for row in pq.read_table(paths[0], columns=["article_id", "published_time", "category"]).to_pylist()
        if row["published_time"] is not None
    }
    columns = ["user_id", "impression_time", "article_ids_inview", "article_ids_clicked"]
    impressions = (
        (timestamp(row["impression_time"]), row["user_id"],
         row["article_ids_inview"], set(row["article_ids_clicked"] or []))
        for row in pq.read_table(paths[1], columns=columns).to_pylist()
        if cutoff <= timestamp(row["impression_time"]) < cutoff + 6 * HOUR
    )
    output.mkdir(parents=True, exist_ok=False)
    write_batch(output / "history.jsonl", bootstrap_events(split / "train", cutoff))
    batches = stages(cutoff, catalog, views, published, impressions, lag)
    for step, (stage, items, events) in enumerate(batches):
        folder = output / str(step)
        folder.mkdir()
        write_json(folder / "stage.json", stage)
        write_batch(folder / "item.jsonl", items)
        write_batch(folder / "event.jsonl", events)


def wait_projection(folder, client, timeout):
    """Check every projected key before loading a frozen ranking snapshot."""
    step = int(folder.name)
    if step not in range(6):
        raise ValueError("expected stage 0 through 5")
    epoch = json.loads((folder / "stage.json").read_text())["epoch"]
    counts = Counter()
    latest = {}
    items = set()
    folders = [folder.parent / str(i) for i in range(step + 1)]
    batches = [folder.parent / "history.jsonl"] + [p / "event.jsonl" for p in folders]
    for path in batches:
        with path.open() as stream:
            for line in stream:
                row = json.loads(line)["data"]
                stamp = int(row["time"])
                if stamp >= epoch:
                    raise ValueError("future feedback at replay cutoff")
                for kind in ("user", "item"):
                    key = "feature:" + kind + ":{" + row[kind + "Id"] + "}"
                    counts[key] += 1
                    latest[key] = max(latest.get(key, 0), stamp)
    for path in folders:
        with (path / "item.jsonl").open() as stream:
            for line in stream:
                entry = json.loads(line)
                if entry["occurredAt"] >= epoch * 1000:
                    raise ValueError("future item mutation at replay cutoff")
                items.add("item:{" + entry["data"]["id"] + "}")

    def matches(key, value):
        if not value:
            return False
        if key in items:
            return True
        row = json.loads(value)
        return (row["features"]["event_count"] == counts[key]
                and row["features"]["event_last_time"] == latest[key]
                and row.get("asOfTime") == row.get("sourceWatermark") == latest[key])

    keys = list(counts) + sorted(items)
    deadline = time.monotonic() + timeout
    while True:
        missing = 0
        for offset in range(0, len(keys), 256):
            batch = keys[offset:offset + 256]
            missing += sum(not matches(k, v) for k, v in zip(batch, client.mget(batch), strict=True))
        if not missing:
            return dict(events=sum(counts.values()) // 2, items=len(items), epoch=epoch)
        if time.monotonic() >= deadline:
            raise TimeoutError(f"{missing} of {len(keys)} projection keys do not match this hour")
        time.sleep(0.5)


def verify_new_board(args, stage):
    expected = set(stage["categories"])
    rows = serving_data(args, "/internal/serving-graph/recall/new?scene=scene_0&size=10000")
    if len(rows) != len(expected) or {row["id"] for row in rows} != expected:
        raise ValueError("New board differs from the expected article pool at the cutoff")


def summarize(stage, rows):
    all_cases = Summary(stage["categories"], 10)
    eligible = Summary(stage["categories"], 10)
    for case, (status, ids) in zip(stage["cases"], rows, strict=True):
        if set(ids) - stage["categories"].keys():
            raise ValueError("result outside the visible catalog")
        relevant = set(case["relevant"])
        if relevant:
            eligible.record(status, ids, relevant)
        # Unavailable positives count as misses without exposing future IDs.
        relevant.update(range(case["unavailable"]))
        all_cases.record(status, ids, relevant)
    return dict(all=all_cases.report(), available=eligible.report() if eligible.positives else None)


def evaluate(args):
    stage = json.loads((args.stage / "stage.json").read_text())

    def state():
        ready = json.loads(get(args.server, "/ready", args.timeout))
        if not ready["ready"] or ready.get("replayEpochSeconds") != stage["epoch"]:
            raise ValueError("server clock or readiness mismatch")
        ranker = None
        if args.mode == "cluster":
            if not args.model_root:
                raise ValueError("cluster requires a local replay model bundle")
            bundle = json.loads((args.model_root / "default.manifest.json").read_text())
            start = json.loads((args.stage.parent / "0/stage.json").read_text())["epoch"]
            if bundle["training"]["replay_epoch_seconds"] != start:
                raise ValueError("model does not match the initial replay clock")
            ranker = verify_rank(args, args.model_root, bundle, stage["epoch"])
        verify_new_board(args, stage)
        return graph_status(args), ranker

    graph, ranker = state()
    with closing(connection(args.server, args.timeout)) as client:
        rows = [recommend(client, index, case, args) for index, case in enumerate(stage["cases"])]
    if state() != (graph, ranker):
        raise ValueError("graph or model changed during replay")
    result = summarize(stage, rows)
    return dict(result, epoch=stage["epoch"], graph=graph, mode=args.mode, rows=rows,
                ranker=ranker, stage_sha256=digest(args.stage / "stage.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("prepare")
    build.add_argument("--raw", required=True, type=Path)
    build.add_argument("--split", required=True, type=Path)
    build.add_argument("--lag", type=int, default=300)
    wait = commands.add_parser("wait")
    wait.add_argument("--stage", required=True, type=Path)
    wait.add_argument("--redis-host", default="127.0.0.1")
    wait.add_argument("--redis-port", required=True, type=int)
    wait.add_argument("--timeout", type=int, default=180)
    run = commands.add_parser("evaluate")
    run.add_argument("--stage", required=True, type=Path)
    run.add_argument("--server", required=True)
    run.add_argument("--mode", choices=["standalone", "cluster"], required=True)
    run.add_argument("--rank-server")
    run.add_argument("--model-root", type=Path)
    run.set_defaults(rank_model="lightgbm", k=10, timeout=5, query=None, experiment="default")
    for command in (build, run):
        command.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.action == "wait":
        import redis

        with redis.Redis(host=args.redis_host, port=args.redis_port, password=os.getenv("REDIS_PASSWORD"),
                         socket_connect_timeout=5, socket_timeout=10) as client:
            print(json.dumps(wait_projection(args.stage, client, args.timeout)))
    elif args.output.exists():
        parser.error("use a new private output path")
    elif args.action == "prepare":
        prepare(args.raw, args.split, args.output, args.lag)
    else:
        write_json(args.output, evaluate(args))
