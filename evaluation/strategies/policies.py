"""Build opt-in item graphs from a local graph without publishing changes."""

import argparse
import copy
import json
from pathlib import Path

from evaluation import ROOT
from evaluation.data.dataset import write_json

GRAPH = ROOT.parent / "rec-server/server/src/main/resources/item_graph.json"


NAMES = ("quality", "balanced", "reach", "wide", "guard", "news", "news-guard", "news-live")


def policy(graph, name):
    result = copy.deepcopy(graph)
    nodes = {node["name"]: node["content"] for node in result["nodes"]}
    if name == "guard":
        black = next(node for node in result["nodes"] if node["name"] == "black")
        black["timeout"] = max(50, black["timeout"])
        return result
    if name not in NAMES:
        raise ValueError("unknown serving policy")
    # Bound each leading source so late channels can enter the rank pool.
    # Keep query-specific channels first for explicit search requests.
    order = [
        "query_title_emb",
        "item_search",
        "new",
        "item_cf_i2i",
        "user_cf_u2i",
        "hot",
        "content_i2i",
        "item_seq_emb",
    ]
    if set(nodes["combine"]["recallTypes"]) != set(order):
        raise ValueError("expected the stock item recall channels")
    nodes["combine"]["recallTypes"] = order
    nodes["new"].update(size=300, duration=3 * 86400)
    for key, size in (
        ("item_cf_i2i", 300),
        ("user_cf_u2i", 150),
        ("hot", 150),
        ("content_i2i", 150),
        ("item_seq_emb", 200),
    ):
        nodes[key]["size"] = size
    nodes["rank"]["scoreStrategy"].update(recallWeight=0.03, rankWeight=1.0)
    nodes["operation"].update(
        operationName="BalancedDiversityOperationRule",
        channelRatios={},
        diversityDimensions=["category"],
        windowSize=10,
        repeatK=2 if name != "quality" else 10,
        diversifySlots=2 if name != "quality" else 0,
        diversifyPoolSize=1000,
    )
    if name in ("news", "news-guard", "news-live"):
        if name != "news":
            # Include queue time on the shared benchmark host. Preserve the request deadline.
            budgets = {"operation": 50, "user_feature": 50, "new": 150}
            if name == "news-live":
                budgets.update(user_trigger=100, filter=100, black=100)
            for node in result["nodes"]:
                if node["name"] in budgets:
                    node["timeout"] = max(budgets[node["name"]], node["timeout"])
        return policy(result, "guard")
    if name == "reach":
        nodes["item_cf_i2i"]["size"] = 750
        nodes["hot"]["size"] = 350
        nodes["user_cf_u2i"]["size"] = 200
        nodes["content_i2i"]["size"] = 200
        nodes["rank"]["size"] = 1500
        nodes["operation"]["diversifyPoolSize"] = 1500
    if name == "wide":
        nodes["user_cf_u2i"]["size"] = 1000
        nodes["rank"]["size"] = 1350
        nodes["operation"]["diversifyPoolSize"] = 1350
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=NAMES)
    parser.add_argument("--graph", type=Path, default=GRAPH)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("use a new output file")
    write_json(args.output, policy(json.loads(args.graph.read_text()), args.name))
