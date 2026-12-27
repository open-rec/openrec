"""Evaluate OpenRec product tabs by deployment mode against held-out clicks."""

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

from .boards import BOARDS, PROTOCOL, board_markdown, diagnostics, replay, verify_web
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
    if "boards" in report:
        return board_markdown(report)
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
    now = datetime.now(timezone.utc)
    report = {
        "mode": args.mode,
        "k": args.k,
        "split": split,
        "started_utc": now.isoformat(),
        "driver": (ROOT / "VERSION").read_text().strip(),
    }
    output = args.output or RUNTIME / (now.strftime("%Y%m%dT%H%M%S%fZ") + "-" + args.mode)
    if args.mode != "popularity":
        if not args.server:
            raise ValueError("specify --server for an isolated deployment of this training snapshot")
        root = args.distribution_root
        manifest = json.loads((root / "release/openrec.json").read_text())
        model_hash = verify_model(train, args.model_root or args.split / "models", root)
        report.update(
            distribution=manifest["version"],
            model_sha256=model_hash,
            timeout=args.timeout,
            component_refs={k: v["ref"] for k, v in manifest["components"].items()},
        )
        ready = json.loads(get(args.server, "/ready", args.timeout))
        route = "item:default" if args.query is not None else "item:" + args.experiment
        if (
            not isinstance(ready, dict)
            or ready.get("ready") is not True
            or route not in (ready.get("warmedRoutes") or [])
        ):
            raise ValueError(f"{route} is not ready")
    product = args.mode != "popularity" and args.query is None
    if product:
        verify_web(args)
    output.mkdir(parents=True, exist_ok=False)
    if product:
        replay(args, report, cases, catalog)
        failed = any(row["errors"] for row in report["boards"].values())
    else:
        # Retain the historical query and click-count controls for reproducibility.
        summary = Summary({i: row["category"] for i, row in catalog.items()}, args.k)
        with ExitStack() as stack:
            if args.mode == "popularity":
                baseline = popularity(train)
            else:
                report["query"] = args.query
                client = stack.enter_context(closing(connection(args.server, args.timeout)))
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
        failed = bool(report["errors"])
    write_json(output / "summary.json", report)
    text = markdown(report)
    (output / "report.md").write_text(text, encoding="utf-8")
    print(output, text, sep="\n")
    return int(failed)


def compare(a, b, board=None):
    for field in ("mode", "protocol", "k", "split", "query", "timeout"):
        if a.get(field) != b.get(field):
            raise ValueError(f"different {field} values")
    if "boards" in a or "boards" in b or a.get("protocol") == PROTOCOL:
        if a.get("protocol") != PROTOCOL or not a.get("boards") or not b.get("boards"):
            raise ValueError("missing OpenRec tab results")
        if board:
            if board not in BOARDS or board not in a["boards"] or board not in b["boards"]:
                raise ValueError(f"both reports must include {board}")
            names = [board]
        else:
            if a["boards"].keys() != b["boards"].keys() or not a["boards"].keys() <= BOARDS.keys():
                raise ValueError("use the same product tabs or select one with --board")
            names = [name for name in BOARDS if name in a["boards"]]
        pairs = [(name, a["boards"][name], b["boards"][name]) for name in names]
    else:
        if board:
            raise ValueError("--board requires product tab reports")
        pairs = [("reference", a, b)]
    before_version = a.get("distribution") or a["driver"]
    after_version = b.get("distribution") or b["driver"]
    lines = [f"## {a['mode']} · K = {a['k']} · {before_version} → {after_version}"]
    for name, left, right in pairs:
        for row in (left, right):
            if (
                row["errors"]
                or not row["cases"]
                or row["cases"] != a["split"]["cases"]
                or row["outcomes"].get("ok", 0) != row["cases"]
            ):
                raise ValueError(f"{name}: only complete runs without errors can be compared")
        if left["positives"] != right["positives"] or left["catalog_size"] != right["catalog_size"]:
            raise ValueError(f"{name} has different target or catalog sizes")
        if name in BOARDS:
            label = BOARDS[name]
            if name == "guess":
                label += f" · {left['experiment']} → {right['experiment']}"
            lines.extend(["", f"### {label}"])
        lines.extend(
            ["", "| Metric | Baseline | Candidate | Absolute change |", "|---|---:|---:|---:|"]
        )
        values = [dict(row["metrics"]) for row in (left, right)]
        if name in BOARDS:
            for metrics, row in zip(values, (left, right)):
                metrics.update(diagnostics(name, row))
        if values[0].keys() != values[1].keys():
            raise ValueError(f"{name} has incompatible metrics")
        for key, before in values[0].items():
            after = values[1][key]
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
    diff.add_argument("--board", choices=BOARDS, help="compare just this tab in both reports")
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
            command.add_argument(
                "--web",
                default=os.getenv("OPENREC_EVALUATION_WEB", "http://127.0.0.1:12345"),
                help="Web Demo origin for the three product tabs",
            )
            group = command.add_mutually_exclusive_group()
            group.add_argument(
                "--board",
                choices=("all", *BOARDS),
                default="all",
                help="final product list to score (default: all three)",
            )
            group.add_argument("--query", help="reproduce the legacy direct API query protocol only")
            command.add_argument(
                "--experiment", default="default", help="enabled item DAG route for guess"
            )
            command.add_argument("--timeout", type=float, default=5)
    args = parser.parse_args()
    try:
        if args.mode == "prepare":
            result = prepare(args.data, args.split, args.cutoff)
            print(f"Prepared {result['cases']} cases at {args.split}")
            print(f"Training data: {args.split / 'train'}")
            return 0
        if args.mode == "compare":
            print(compare(*(json.loads(p.read_text()) for p in args.reports), board=args.board))
            return 0
        if args.k <= 0:
            parser.error("K must be positive")
        if args.mode != "popularity":
            if not math.isfinite(args.timeout) or args.timeout <= 0:
                parser.error("timeout must be positive and finite")
            if not args.experiment.strip() or (
                args.experiment != "default"
                and (args.query is not None or args.board not in ("guess", "all"))
            ):
                parser.error("--experiment applies only to the guess tab")
            if args.query is None and args.k > 10000:
                parser.error("tab size cannot exceed 10000")
        return evaluate(args)
    except (OSError, ValueError, KeyError, ImportError, RuntimeError, http.client.HTTPException) as exc:
        parser.exit(2, f"Evaluation stopped: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
