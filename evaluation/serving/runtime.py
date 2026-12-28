"""Cross-check a replay against the running services and the local training bundle."""

import hashlib
import json
import os
from contextlib import closing
from urllib.parse import urlencode

from scripts.lib.item_api import connection, get

FAMILIES = ("lr", "fm", "lightgbm")


def serving_data(args, path):
    token = os.environ.get("SERVING_GRAPH_TOKEN", "openrec-serving-graph-token-change-me")
    with closing(connection(args.server, args.timeout)) as client:
        client.request("GET", path, headers={"X-OpenRec-Token": token})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("cannot verify serving graph, check SERVING_GRAPH_TOKEN")
        return json.loads(response.read())["data"]


def graph_status(args):
    path = "/internal/serving-graph?" + urlencode({"experiment": args.experiment})
    status = serving_data(args, path)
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
    if "feature_cutoff_time" in bundle:
        cutoff = bundle["feature_cutoff_time"]
        replay = bundle.get("training", {}).get("replay_rank")
        if replay and family == "lightgbm":
            cutoff = replay["feature_cutoff_time"]
            objective = replay["objective"]
            if (objective not in ("binary", "lambdarank") or manifest.get("objective") != objective
                    or not 0 < replay["first_decision"] <= cutoff < replay["validation_start"]
                    <= replay["last_decision"] < epoch):
                raise ValueError("invalid replay ranking objective or decision times")
            metadata.update(objective=objective, sampling=replay["sampling"])
        if manifest.get("feature_cutoff_time") != cutoff or not 0 < cutoff < epoch:
            raise ValueError("invalid ranker feature cutoff")
        metadata["feature_cutoff_time"] = cutoff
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
            # A controlled time-encoding experiment rebuilds weights, but
            # recall tables and the raw serving snapshots must stay identical.
            shared = {
                key: value for key, value in bundle["outputs"].items()
                if key.startswith("recall/") or key.endswith("_feature.csv")
            }
            if shared:
                result["serving_inputs_sha256"] = hashlib.sha256(
                    json.dumps(shared, sort_keys=True).encode()
                ).hexdigest()
    return result
