"""Evaluate unseen clicks against a popularity baseline or an isolated item API."""

import argparse
import http.client
import json
import math
import os
import sys
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from pathlib import Path

from scripts.lib.item_api import connection, decode, get

from .dataset import FIXTURE, ROOT, digest, load, prepare, read_rows, write_json
from .metrics import Summary

RUNTIME = ROOT / "evaluation/.runtime"


def popularity(train):
    clicks = defaultdict(Counter)
    seen = defaultdict(set)
    for row in read_rows(train, "event"):
        scene, uid, item = row["scene"], row["user_id"], row["item_id"]
        seen[scene, uid].add(item)
        if row["type"] == "click":
            clicks[scene][item] += 1
    ranked = {scene: sorted(counts, key=lambda i: (-counts[i], i)) for scene, counts in clicks.items()}

    def recommend(case, k):
        scene = case["scene"]
        avoid = seen[scene, case["user"]]
        return [i for i in ranked.get(scene, []) if i not in avoid][:k]

    return recommend


def verify_model(train, model_root, distribution):
    # Match the full artifact inventory and all train CSV digests before contacting a server.
    path = model_root / "default.manifest.json"
    if not path.is_file():
        raise ValueError("missing model bundle for the training snapshot")
    sys.path.insert(0, str(distribution.resolve().parent / "rec-algorithm"))
    from tool.check_default_artifacts import valid

    if not valid(train, model_root):
        raise ValueError("model bundle must be built from this split's training CSVs")
    return digest(path)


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


def markdown(report):
    lines = [
        f"# Item evaluation · {report['mode']} · K = {report['k']}",
        "",
        (
            f"UTC cutoff (Unix seconds) {report['split']['cutoff']}. "
            f"Scored {report['cases']} user/scene pairs including {report['errors']} failed requests."
        ),
        "",
        "| Metric | Value |",
        "|---|---:|",
    ]
    lines.extend(f"| {key} | {value:.6f} |" for key, value in report["metrics"].items())
    lines += [
        "",
        (
            f"Matched {report['hits']} of {report['positives']} held-out items. "
            f"Returned {report['unique_recommended']} distinct items from {report['catalog_size']}."
        ),
        "",
        "See [run metadata and outcomes](summary.json).",
    ]
    return "\n".join(lines) + "\n"


def evaluate(args):
    split, cases = load(args.split)
    train = args.split / "train"
    catalog = {row["id"]: row for row in read_rows(train, "item")}
    summary = Summary({i: row["category"] for i, row in catalog.items()}, args.k)
    now = datetime.now(timezone.utc)
    report = {
        "mode": args.mode,
        "k": args.k,
        "split": split,
        "started_utc": now.isoformat(),
        "driver": (ROOT / "VERSION").read_text().strip(),
    }
    output = args.output or RUNTIME / (now.strftime("%Y%m%dT%H%M%S%fZ") + "-" + args.mode)
    with ExitStack() as stack:
        if args.mode == "popularity":
            baseline = popularity(train)
        else:
            if not args.server:
                raise ValueError(
                    "specify --server for an isolated deployment of this training snapshot"
                )
            root = args.distribution_root
            manifest = json.loads((root / "release/openrec.json").read_text())
            model_hash = verify_model(train, args.model_root or args.split / "models", root)
            report.update(
                distribution=manifest["version"],
                query=args.query,
                model_sha256=model_hash,
                timeout=args.timeout,
                component_refs={k: v["ref"] for k, v in manifest["components"].items()},
            )
            ready = json.loads(get(args.server, "/ready", args.timeout))
            if (
                not isinstance(ready, dict)
                or ready.get("ready") is not True
                or ("item:default" not in (ready.get("warmedRoutes") or []))
            ):
                raise ValueError("item:default is not ready")
            client = stack.enter_context(closing(connection(args.server, args.timeout)))
        output.mkdir(parents=True, exist_ok=False)
        for index, case in enumerate(cases):
            if args.mode == "popularity":
                outcome, ids = "ok", baseline(case, args.k)
            else:
                outcome, ids = recommend(client, index, case, args)
            if any(i not in catalog or catalog[i]["scene"] != case["scene"] for i in ids):
                outcome = "out_of_catalog"
            summary.record(outcome, ids, set(case["relevant"]))
    report.update(summary.report())
    report["errors"] = report["cases"] - report["outcomes"].get("ok", 0)
    write_json(output / "summary.json", report)
    text = markdown(report)
    (output / "report.md").write_text(text, encoding="utf-8")
    print(output, text, sep="\n")
    return int(report["errors"] > 0)


def compare(a, b):
    for field in ("mode", "k", "split", "query", "timeout"):
        if a.get(field) != b.get(field):
            raise ValueError(f"different {field} values")
    for run in (a, b):
        if (
            run["errors"]
            or not run["cases"]
            or run["cases"] != run["split"]["cases"]
            or run["outcomes"].get("ok", 0) != run["cases"]
        ):
            raise ValueError("only complete runs without errors can be compared")
    left = a.get("distribution", a["driver"])
    right = b.get("distribution", b["driver"])
    lines = [
        f"## {a['mode']} · K = {a['k']} · {left} → {right}",
        "",
        "| Metric | Baseline | Candidate | Absolute change |",
        "|---|---:|---:|---:|",
    ]
    for key, before in sorted(a["metrics"].items()):
        after = b["metrics"][key]
        lines.append(f"| {key} | {before:.6f} | {after:.6f} | {after - before:+.6f} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    build = commands.add_parser("prepare", help="write an isolated training snapshot and holdout")
    build.add_argument("--data", type=Path, default=FIXTURE)
    build.add_argument("--cutoff", type=int, help="Unix seconds, mandatory for custom data")
    build.add_argument("--split", type=Path, default=RUNTIME / "split")
    diff = commands.add_parser("compare", help="compare two reports for the same workload")
    diff.add_argument("reports", nargs=2, type=Path)
    for mode in ("popularity", "standalone", "cluster"):
        command = commands.add_parser(mode)
        command.add_argument("--split", type=Path, default=RUNTIME / "split")
        command.add_argument("--output", type=Path, help="new results directory")
        command.add_argument("-k", "--k", type=int, default=10)
        if mode != "popularity":
            command.add_argument(
                "--server",
                default=os.getenv("OPENREC_EVALUATION_SERVER"),
                help="isolated rec-server origin",
            )
            command.add_argument("--model-root", type=Path, default=os.getenv("OPENREC_MODEL_ROOT"))
            command.add_argument("--distribution-root", type=Path, default=ROOT)
            command.add_argument("--query", default="item")
            command.add_argument("--timeout", type=float, default=5)
    args = parser.parse_args()
    try:
        if args.mode == "prepare":
            result = prepare(args.data, args.split, args.cutoff)
            print(f"Prepared {result['cases']} cases at {args.split}")
            print(f"Training data: {args.split / 'train'}")
            return 0
        if args.mode == "compare":
            print(compare(*(json.loads(p.read_text()) for p in args.reports)))
            return 0
        if args.k <= 0:
            parser.error("K must be positive")
        if args.mode != "popularity" and (not math.isfinite(args.timeout) or args.timeout <= 0):
            parser.error("timeout must be positive and finite")
        return evaluate(args)
    except (OSError, ValueError, KeyError, ImportError, http.client.HTTPException) as exc:
        parser.exit(2, f"Evaluation stopped: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
