"""Internal client for run_feature_refresh.sh http in a disposable network namespace."""

import argparse
import hashlib
import http.client
import json
import math
import random
import statistics
import time
from types import SimpleNamespace
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import redis


def populate(store, size):
    # Keep training libraries outside the HTTP load generator process.
    import torch
    from feature_refresh import FeatureService, ModelService, redis_util, seed

    if store.dbsize():
        raise RuntimeError("the benchmark requires an empty disposable Redis")
    redis_util.common_redis_client = SimpleNamespace(client=store)
    service = ModelService(FeatureService())
    seed(1000, "fm", service)
    active = service.current("item")
    active.snapshot["space"].save("/work/fm.features.json")
    torch.save(active.model.state_dict(), "/work/fm.pth")
    store.set("user:{u}", '{"id":"u","age":25}')
    for start in range(0, size, 2000):
        store.mset({
            "item:{i%d}" % i: '{"id":"i%d","category":"c%d","weight":%d,"pubTime":"1699996400"}'
            % (i, i % 30, i % 30) for i in range(start, min(start + 2000, size))
        })


def client():
    return http.client.HTTPConnection("127.0.0.1", 8123, timeout=180)


def request(conn, path, body=None):
    conn.request("GET" if body is None else "POST", path, body, {"Content-Type": "application/json"})
    response = conn.getresponse()
    raw = response.read()
    if response.status != 200:
        raise RuntimeError(f"{path} returned HTTP {response.status}")
    if path == "/metrics":
        return raw.decode()
    result = json.loads(raw)
    if result["code"] != 0:
        raise RuntimeError(f"{path} failed with code {result['code']}")
    return result["data"]


def payload(ids):
    return json.dumps(dict(user_id="u", candidate_ids=ids, context={"request_time": 1700000000})).encode()


def score(conn, body):
    return request(conn, "/model/score/static", body)


def feed(start, store, batches):
    for step, ids in enumerate(batches):
        time.sleep(max(0, start + .25 * step - time.perf_counter()))
        with store.pipeline() as pipe:
            for i, identity in enumerate(ids):
                key = "item:{" + identity + "}"
                if i == 0:
                    pipe.delete(key)
                else:
                    pipe.set(key, json.dumps(dict(id=identity, category=f"c{i % 30}", weight=(step+i) % 30,
                                                  pubTime=str(1700000000 - 60 * (step + 1)))))
                pipe.xadd("openrec:feature-changes", {"key": key}, maxlen=50000)
            pipe.execute()
    return time.perf_counter() - start


def load(conn, index, start, queries):
    values, counts = [], Counter()
    while time.perf_counter() < start + 20:
        before = time.perf_counter()
        try:
            result = score(conn, queries[index % len(queries)])
            valid = len(result) == 1000 and all(0 < v <= 1 for v in result.values())
            status = "valid" if valid else "partial"
        except (OSError, http.client.HTTPException, RuntimeError, ValueError) as error:
            status = type(error).__name__
            conn.close()
            conn = client()
        values.append(1000 * (time.perf_counter() - before))
        counts[status] += 1
        index += 8
    return values, counts, time.perf_counter() - start


def measure(store, size):
    for _ in range(180):
        try:
            conn = client()
            health = request(conn, "/health")
            if health["ready"] and health["features"]["item"]["candidates"] == size:
                break
        except OSError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("rank-engine did not load the full catalog")
    rng = random.Random(17)
    queries = [payload([f"i{i}" for i in rng.sample(range(1, size), 1000)]) for _ in range(512)]
    batches = [[f"i{size + s - 1}" if s else "i0", f"i{size+s}"] +
               [f"i{i}" for i in rng.sample(range(1, size), 62)] for s in range(80)]

    def warmup(_):
        worker = client()
        for query in queries[:15]:
            if len(score(worker, query)) != 1000:
                raise RuntimeError("incomplete warmup")
        return worker

    with ThreadPoolExecutor(max_workers=9) as pool:
        clients = list(pool.map(warmup, range(8)))
        before = request(conn, "/metrics")
        start = time.perf_counter()
        writes = pool.submit(feed, start, store, batches)
        runs = [pool.submit(load, ch, i, start, queries) for i, ch in enumerate(clients)]
        samples, counts, length = [], Counter(), 0
        for future in runs:
            values, total, elapsed = future.result()
            length = max(elapsed, length)
            samples.extend(values)
            counts.update(total)
        duration = writes.result()

    # The original keep-alive connection can expire during the pressure test.
    conn = client()
    probe = payload(["i0"] + [b[1] for b in batches] + [key for b in batches for key in b[2:6]])
    for _ in range(120):
        result = score(conn, probe)
        if result[batches[-1][1]] > 0:
            break
        time.sleep(.05)
    else:
        raise RuntimeError("last insert never became visible")
    if any(result[b[0]] != 0 for b in batches):
        raise RuntimeError("deleted candidates still score")
    after = request(conn, "/metrics")

    def change(key):
        def metric(text):
            return sum(float(line.split()[-1]) for line in text.splitlines()
                       if line.startswith("openrec_rank_" + key))
        return metric(after) - metric(before)

    if request(conn, "/model/refresh-features", b"{}")["item"]["candidates"] != size:
        raise RuntimeError("catalog size changed during full rebuild")
    again = score(conn, probe)
    error = max(abs(v - again[k]) for k, v in result.items())
    if not math.isfinite(error) or error > 1e-6:
        raise RuntimeError("incremental scores diverged from a full rebuild")
    samples.sort()
    return dict(size=size, throughput=counts["valid"]/length, seconds=length, sent_seconds=duration,
                outcomes=dict(counts), p50=statistics.median(samples),
                p95=samples[math.ceil(.95*len(samples))-1], p99=samples[math.ceil(.99*len(samples))-1],
                max_ms=max(samples), published=change('delta_batches_total{result="published",target_type="item"}'),
                errors=change('delta_batches_total{result="error"'),
                total_poll_seconds=change('delta_seconds_sum{target_type="item"}'),
                probe_scores=len(result), max_error_after_rebuild=error,
                probe_sha=hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seed", "measure"))
    parser.add_argument("size", type=int)
    args = parser.parse_args()
    if args.size < 1001:
        parser.error("use at least 1001 rows")
    connection = redis.Redis(socket_timeout=10)
    if args.action == "seed":
        populate(connection, args.size)
    else:
        print(json.dumps(measure(connection, args.size)))
