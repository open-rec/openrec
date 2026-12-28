"""Seed a separate training scene for a disposable Cluster endurance run."""

import argparse
import json
import time
from datetime import datetime, timezone
from uuid import uuid4

from benchmark.cluster.refresh import event_counts, push


def entities(scene, now):
    users = [dict(id=f"{scene}_u{i}", name="model user", age=20 + i, country="CN",
                  gender="female" if i % 2 else "male", registerTime=str(now - 100000))
             for i in range(16)]
    items = [dict(id=f"{scene}_i{i}", title="candidate", category="cat", scene=scene, status=1,
                  pubTime=str(now - 1000), modifyTime=str(now), expireTime=str(now + 86400), weight=i + 1)
             for i in range(16)]
    return users, items


def labels(scene, users, items, now):
    rows = []
    for i, user in enumerate(users):
        for j, item in enumerate(items):
            key = uuid4().hex
            rows.append(dict(eventId=key, traceId=key, userId=user["id"], itemId=item["id"], scene=scene,
                             type="expose" if (i + j) % 3 else "click", time=str(now), value="1", isLogin=True))
    return rows


def training_config(scene, now, model):
    features = {"user": ["user.age"], "candidate": ["item.weight"]}
    if model == "fm":
        features["user"].append("user.gender")
        features["candidate"].append("item.category")
    return dict(scene=scene, business_date=datetime.fromtimestamp(now, timezone.utc).date().isoformat(),
                target_type="item", model_type=model, epochs=3, batch_size=32, feature_selection=features,
                min_auc=0.0)


def wait_for(predicate, stage):
    deadline = time.monotonic() + 180
    while not predicate():
        if time.monotonic() >= deadline:
            raise TimeoutError(f"{stage} did not reach Redis")
        time.sleep(1)


def seed(args, db):
    scene = "fit" + uuid4().hex[:9]
    users, items = entities(scene, int(time.time()))
    keys = []
    for kind, rows in (("user", users), ("item", items)):
        push(args, kind, rows)
        keys.extend(kind + ":{" + row["id"] + "}" for row in rows)
    wait_for(lambda: db.exists(*keys) == len(keys), "training entities")
    # Store entities and labels in separate seconds for historical feature joins.
    time.sleep(2)
    now = int(time.time())
    events = labels(scene, users, items, now)
    for offset in range(0, len(events), 64):
        push(args, "event", events[offset:offset + 64])
    for kind, rows in (("user", users), ("item", items)):
        ids = [row["id"] for row in rows]
        wait_for(lambda: event_counts(db, kind, ids) == [16] * len(rows), "training " + kind + " counts")
    return {model: training_config(scene, now, model) for model in ("lr", "fm")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-cluster", action="store_true", required=True,
                        help="Allow inserting 16 users, 16 items and 256 training events")
    parser.add_argument("--server", required=True)
    parser.add_argument("--redis-port", required=True, type=int)
    args = parser.parse_args()
    import redis
    with redis.Redis(host="127.0.0.1", port=args.redis_port, socket_timeout=5) as db:
        print(json.dumps(seed(args, db), indent=2))


if __name__ == "__main__":
    main()
