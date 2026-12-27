"""Cross-check a replay against the running services and the local training bundle."""

import json
import os
from contextlib import closing
from urllib.parse import urlencode

from scripts.lib.item_api import connection, get

FAMILIES = ("lr", "fm", "lightgbm")


def graph_status(args):
    path = "/internal/serving-graph?" + urlencode({"experiment": args.experiment})
    token = os.environ.get("SERVING_GRAPH_TOKEN", "openrec-serving-graph-token-change-me")
    with closing(connection(args.server, args.timeout)) as client:
        client.request("GET", path, headers={"X-OpenRec-Token": token})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("cannot verify serving graph, check SERVING_GRAPH_TOKEN")
        status = json.loads(response.read())["data"]
    return {key: status[key] for key in ("experiment", "version", "checksum")}


def verify_rank(args, model_root, bundle, epoch):
    if not args.rank_server or not args.rank_model:
        raise ValueError("cluster replay requires --rank-server and --rank-model")
    health = json.loads(get(args.rank_server, "/health", args.timeout))["data"]
    if not health.get("ready") or health.get("replay_epoch_seconds") != epoch:
        raise ValueError("rank-engine is not ready at the replay cutoff")
    family = args.rank_model
    model = health["model"]
    if model["type"] != family or model["target_type"] != "item":
        raise ValueError("unexpected active item ranker")
    folder = f"rank/item/{family}"
    manifest = json.loads((model_root / folder / f"{family}.manifest.json").read_text())
    metadata = {
        "family": family,
        "device": model["device"],
        "validation_auc": manifest["metrics"]["auc"],
        "minimum_auc": manifest["gate"]["min_auc"],
    }
    for kind in ("model", "feature"):
        checksum = bundle["outputs"][f"{folder}/{manifest[kind]}"]
        if model.get(kind + "_sha256") != checksum:
            raise ValueError(f"active rank {kind} differs from the training bundle")
        metadata[kind + "_sha256"] = checksum
    return metadata


def verify_runtime(args, ready, cutoff, model_root, bundle):
    epoch = ready.get("replayEpochSeconds")
    recipe = bundle.get("training", {})
    if epoch is None and "replay_epoch_seconds" not in recipe:
        # Legacy distributions have no replay clock. Never label them as fixed-time runs.
        return {}
    if epoch != cutoff or recipe.get("replay_epoch_seconds") != cutoff:
        raise ValueError("rec-server and training bundle must both use the split cutoff")
    result = {"replay_epoch_seconds": epoch, "training": recipe}
    if args.query is None and args.board in ("all", "guess"):
        result["graph"] = graph_status(args)
        if args.mode == "cluster":
            result["ranker"] = verify_rank(args, model_root, bundle, epoch)
    return result
