"""Rank-engine delta publication with synthetic catalogs and an isolated Redis socket."""

import argparse
import gc
import hashlib
import json
import math
import os
import random
import statistics
import time
import tracemalloc
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import redis
import torch

from algorithm.feature.feature_space import ColumnSpec, FeatureSpace, ID, NUM
from algorithm.rank.fm import FMModel
from algorithm.rank.lightgbm import LightGBMBinaryModel
from algorithm.rank.lr import LRModel
from backends.torch_backend import TorchBackend
from config import Config
from inference.batch import prepare_batch
from inference.runtime import ModelRuntime
from models.base import LoadedModel
from models.lightgbm.predictor import LightGBMPredictor
from proto import UserItems
from service import feature_delta
from service.feature_service import FeatureService
from service.model_service import ModelService
from util import redis_util


STAMP = 1700000000


def seed(size, kind, service):
    users = pd.DataFrame({"id": ["u"], "age": [25]})
    examples = pd.DataFrame({"category": [f"c{i}" for i in range(30)], "weight": range(30)})
    space = FeatureSpace(
        user_columns=[ColumnSpec("age", NUM)],
        item_columns=[ColumnSpec("category", ID), ColumnSpec("weight", NUM)],
        context_columns=[ColumnSpec("candidate_age_hours_log", NUM,
                                    feature_id="temporal.candidate_age_hours_log")],
    ).fit(users, examples, contexts=pd.DataFrame({"candidate_age_hours_log": [0, 2]}))
    rows = np.tile(space.transform_items(examples), (math.ceil(size / 30), 1))
    items = {f"i{i}": rows[i] for i in range(size)}
    snapshot = dict(items=items, users={"u": np.zeros(1)}, sessions={}, space=space,
                    publication_times=dict.fromkeys(items, STAMP - 3600),
                    dim=space.dim, target_type="item", loaded_at=time.monotonic(),
                    feature_file="synthetic", change_cursor=feature_delta.position())
    torch.manual_seed(17)
    if kind == "lightgbm":
        matrix = np.random.default_rng(17).normal(size=(2048, space.dim))
        model = LightGBMBinaryModel(n_estimators=12, n_jobs=1).fit(
            matrix, (matrix[:, -2] + matrix[:, -1] > 0).astype(int))
        predictor = LightGBMPredictor(model)
    else:
        model = (FMModel(space.dim, factor_dim=16) if kind == "fm" else LRModel(space.dim)).eval()
        predictor = TorchBackend(model)
    loaded = LoadedModel(model, predictor, {})
    definition = service.registry[kind]
    service.feature_service.activate(snapshot)
    service.runtimes["item"] = ModelRuntime(
        loaded, definition, snapshot, definition.prepare(loaded, snapshot),
        {"dim": space.dim, "target_type": "item", "type": kind},
    )


def publish(client, keys, step, mixed):
    with client.pipeline(transaction=False) as pipe:
        for number, item in enumerate(keys):
            key = "item:{" + item + "}"
            if mixed and number == 0:
                pipe.delete(key)
            else:
                pipe.set(key, json.dumps(dict(id=item, category=f"c{number % 30}",
                                              weight=(step + number) % 30,
                                              pubTime=str(STAMP - 60 * (step + 1)))))
            pipe.xadd(feature_delta.STREAM, {"key": key}, maxlen=50000)
        pipe.execute()


def summary(samples):
    return dict(p50=round(statistics.median(samples), 3),
                p95=round(sorted(samples)[math.ceil(.95 * len(samples)) - 1], 3))


def resident_mib():
    pages = int(Path("/proc/self/statm").read_text().split()[1])
    return round(pages * os.sysconf("SC_PAGE_SIZE") / 2**20, 1)


def measure(args, service, client, mixed):
    rng = random.Random(19)
    elapsed, scores = [], []
    digest = hashlib.sha256()
    rss = [resident_mib()]
    for step in range(args.rounds + 4):
        ids = [f"i{i}" for i in rng.sample(range(1, args.size), args.batch)]
        if mixed:
            ids[:2] = [f"i{args.size + step - 1}" if step else "i0", f"i{args.size + step}"]
        publish(client, ids, step, mixed)
        previous = service.current("item")
        if step == 0:
            tracemalloc.start()
        start = time.perf_counter_ns()
        if service.refresh_delta("item") != "published":
            raise RuntimeError("no delta published")
        ms = (time.perf_counter_ns() - start) / 1e6
        if step == 0:
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        current = service.current("item")
        if len(current.snapshot["items"]) != args.size or current is previous:
            raise RuntimeError("snapshot size or publication mismatch")
        if mixed and (ids[0] in current.snapshot["items"] or ids[1] in previous.snapshot["items"]):
            raise RuntimeError("delete or snapshot isolation failed")
        del previous
        if step >= 4:
            elapsed.append(ms)
        # Include both freshly changed rows and random catalog hits.
        candidates = ids[:64] + [f"i{i}" for i in rng.sample(range(1, args.size), 936)]
        request = UserItems(user_id="u", candidate_ids=candidates, context={"request_time": STAMP})
        for _ in range(8):
            start = time.perf_counter_ns()
            batch = prepare_batch(request, current, service.feature_service)
            result = current.executor.score(batch)
            if step >= 4:
                scores.append((time.perf_counter_ns() - start) / 1e6)
        if len(result) != 1000 - int(mixed) or not np.isfinite(result).all():
            raise RuntimeError("invalid candidate scores")
        digest.update(np.asarray(result, dtype="<f4").tobytes())
        del current, batch
        if step >= 4 and ((step - 3) % 50 == 0 or step == args.rounds + 3):
            rss.append(resident_mib())
    return dict(refresh_ms=summary(elapsed), score_1000_ms=summary(scores),
                rss_mib=rss, last_20_ms=summary(elapsed[-20:]),
                first_patch_peak_mib=round(peak / 2**20, 3), score_sha256=digest.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--redis-socket", required=True)
    parser.add_argument("--size", type=int, default=1000000)
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--model", choices=["lr", "fm", "lightgbm"], default="fm")
    args = parser.parse_args()
    if args.rounds < 1 or args.size < 1000 or not 64 <= args.batch <= min(4096, args.size - 1):
        parser.error("require positive rounds, size >= 1000 and 64 <= batch < size, at most 4096")
    client = redis.Redis(unix_socket_path=args.redis_socket, socket_timeout=5)
    if client.dbsize():
        parser.error("use an empty disposable Redis database")
    redis_util.common_redis_client = SimpleNamespace(client=client)
    Config.MODEL.FEATURE_DELTA_SECONDS = 1
    Config.MODEL.FEATURE_REFRESH_SECONDS = 300
    Config.SERVER.REPLAY_EPOCH_SECONDS = 0
    service = ModelService(FeatureService())
    seed(args.size, args.model, service)
    gc.collect()
    result = dict(size=args.size, batch=args.batch, rounds=args.rounds, model=args.model)
    for mode in ("update", "mixed"):
        result[mode] = measure(args, service, client, mode == "mixed")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
