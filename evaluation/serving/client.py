"""Shared model validation and recommendation requests for replay workloads."""

import http.client
import json
import sys

from evaluation.data.dataset import digest
from scripts.lib.item_api import decode


def verify_model(train, model_root, distribution):
    # Match the full artifact inventory and all train CSV digests before contacting a server.
    path = model_root / "default.manifest.json"
    if not path.is_file():
        raise ValueError("missing model bundle for the training snapshot")
    sys.path.insert(0, str(distribution.resolve().parent / "rec-algorithm"))
    from tool.check_default_artifacts import valid

    if not valid(train, model_root):
        raise ValueError("model bundle must be built from this split's training CSVs")
    return digest(path), json.loads(path.read_text())


def recommend(client, index, case, args):
    body = {
        "userId": case["user"],
        "deviceId": "evaluation-" + case["user"],
        "type": "click",
        "scene": case["scene"],
        "size": args.k,
        "debug": False,
        "params": {"ab": "default", "query": args.query},
    }
    payload = json.dumps({"requestId": f"evaluation-{index}", "body": body}).encode()
    try:
        client.request("POST", "/api/recommend", payload, {"Content-Type": "application/json"})
        response = client.getresponse()
        outcome, rows = decode(response.status, response.read(), args.mode, args.k)
        return outcome, [row["id"] for row in rows] if outcome == "ok" else []
    except (OSError, http.client.HTTPException) as error:
        client.close()
        return ("timeout" if isinstance(error, TimeoutError) else "transport_error"), []
