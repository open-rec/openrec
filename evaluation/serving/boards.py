"""Score the three customer-facing lists exactly in Web Demo display order."""

import http.client
import json
import math
import time
from collections import Counter
from contextlib import closing
from urllib.parse import urlencode

from evaluation.analysis.metrics import Summary
from evaluation.data.dataset import digest, read_rows
from evaluation.data.history import HistoryMonitor
from scripts.lib.item_api import connection, finite_number, get

PROTOCOL = "openrec-tabs-v1"
BOARDS = {"guess": "For you", "hot": "Popular", "new": "New arrivals"}


def tab_request(client, board, case, k, experiment):
    params = {"scene": case["scene"], "userId": case["user"], "size": k, "ab": experiment}
    try:
        client.request("GET", f"/api/tab/{board}?{urlencode(params)}")
        response = client.getresponse()
        raw = response.read()
        if response.status != 200:
            return f"http_{response.status}", []
        data = json.loads(raw)
    except (OSError, http.client.HTTPException) as error:
        client.close()
        return ("timeout" if isinstance(error, TimeoutError) else "transport_error"), []
    except ValueError:
        return "malformed", []
    if not isinstance(data, dict) or "error" in data:
        return "malformed", []
    if "exposeReported" in data:
        raise ValueError("the Web Demo reported exposures during replay, discard this deployment")
    if (
        data.get("tab") != board
        or data.get("scene") != case["scene"]
        or data.get("userId") != case["user"]
        or data.get("experiment") != experiment
        or data.get("personalized") is not (board == "guess")
    ):
        return "wrong_route", []
    items = data.get("items")
    if (
        not isinstance(items, list)
        or len(items) > k
        or type(data.get("count")) is not int
        or data["count"] != len(items)
    ):
        return "malformed", []
    if not items:
        return "empty", []
    for row in items:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("id"), str)
            or not row["id"]
            or not finite_number(row.get("score"))
        ):
            return "malformed", []
        if row.get("resolved") is not True or row.get("scene") != case["scene"]:
            return "unresolved_card", []
        if board != "guess" and (row.get("recallFrom") != board or row.get("rankScore") is not None):
            return "wrong_route", []
        if row.get("rankScore") is not None and not finite_number(row["rankScore"]):
            return "malformed", []
    if len({row["id"] for row in items}) != len(items):
        return "duplicate_items", []
    return "ok", items


def training_context(train, cases, monitor=None):
    """Count prior clicks without excluding users who rely on other parts of the DAG."""
    clicked = set()
    clicks = Counter()
    for row in read_rows(train, "event"):
        if monitor is not None:
            monitor.observe(row)
        if row["type"] == "click":
            clicks[row["item_id"]] += 1
            clicked.add((row["scene"], row["user_id"]))
    with_click = sum((case["scene"], case["user"]) in clicked for case in cases)
    return clicks, with_click


def score_board(client, board, args, cases, catalog, cutoff, clicks, log=None, monitor=None):
    summary = Summary({i: row["category"] for i, row in catalog.items()}, args.k)
    experiment = args.experiment if board == "guess" else "default"
    cards = ranked = unranked_lists = age_seconds = fresh = historical_clicks = 0
    durations = []
    for case in cases:
        start = time.perf_counter_ns()
        outcome, items = tab_request(client, board, case, args.k, experiment)
        durations.append((time.perf_counter_ns() - start) / 1e6)
        ids = [item["id"] for item in items]
        if any(i not in catalog or catalog[i]["scene"] != case["scene"] for i in ids):
            outcome = "out_of_catalog"
        if outcome == "ok":
            cards += len(items)
            if board == "guess":
                # Fallback lists still reach the user. Keep their relevance, record ranking separately.
                scored = sum(item.get("rankScore") is not None for item in items)
                ranked += scored
                unranked_lists += int(scored < len(items))
            elif board == "hot":
                historical_clicks += sum(clicks[i] for i in ids)
            else:
                for i in ids:
                    age = cutoff - int(catalog[i]["pub_time"])
                    age_seconds += age
                    fresh += age <= 86400
        if log is not None:
            # Position in this private file identifies the case in the immutable split.
            log.write(json.dumps({"outcome": outcome, "ids": ids if outcome == "ok" else []}) + "\n")
        relevant = set(case["relevant"])
        if board == "guess" and monitor is not None:
            monitor.record(relevant, ids if outcome == "ok" else [])
        summary.record(outcome, ids, relevant)
    stats = summary.report()
    durations.sort()
    stats["client_ms"] = {
        f"p{q}": round(durations[math.ceil(q * len(durations) / 100) - 1], 3)
        for q in (50, 95, 99)
    }
    stats["errors"] = len(cases) - stats["outcomes"].get("ok", 0)
    stats["cards"] = cards
    if board == "guess":
        stats["experiment"] = experiment
        stats["ranked_cards"] = ranked
        stats["lists_missing_rank_scores"] = unranked_lists
    if board == "new":
        stats["mean_age_hours"] = age_seconds / (3600 * cards) if cards else None
        stats["published_24h_share"] = fresh / cards if cards else None
    if board == "hot":
        stats["mean_training_clicks"] = historical_clicks / cards if cards else None
    return stats


def verify_web(args):
    config = json.loads(get(args.web, "/api/config", args.timeout))
    if not isinstance(config, dict) or config.get("exposureMode") != "viewport":
        raise ValueError("use a disposable Web Demo with DEMO_EXPOSURE_MODE=viewport")
    if str(config.get("recServer", "")).rstrip("/") != args.server.rstrip("/"):
        raise ValueError("Web Demo recServer must match --server")


def replay(args, report, cases, catalog, output):
    names = list(BOARDS) if args.board == "all" else [args.board]
    train = args.split / "train"
    cutoff = report.get("ranker", {}).get("feature_cutoff_time")
    monitor = None
    if cutoff is not None and "guess" in names:
        users = {row["id"] for row in read_rows(train, "user")}
        monitor = HistoryMonitor(users, catalog, cutoff, report["split"]["cutoff"])
    clicks, with_click = training_context(train, cases, monitor)
    report.update(protocol=PROTOCOL, boards={}, cases_with_prior_click=with_click)
    with closing(connection(args.web, args.timeout)) as client:
        for name in names:
            params = client, name, args, cases, catalog, report["split"]["cutoff"], clicks
            if name == "guess" and getattr(args, "save_lists", False):
                path = output / "guess.jsonl"
                path.touch(mode=0o600, exist_ok=False)
                with path.open("w", encoding="utf-8") as log:
                    stats = score_board(*params, log=log, monitor=monitor)
                stats["lists_sha256"] = digest(path)
            else:
                stats = score_board(*params, monitor=monitor)
            if name == "guess" and monitor is not None:
                stats["history"] = monitor.report()
                cohorts = stats["history"]["item_cohorts"].values()
                for field in ("hits", "cards", "positives"):
                    if sum(group[field] for group in cohorts) != stats[field]:
                        raise ValueError(f"history cohorts disagree with {field}")
            report["boards"][name] = stats
            print(f"{name}: {stats['cases']} cases, {stats['errors']} errors", flush=True)


def diagnostics(name, row):
    """Display per-card context separately from the per-case relevance metrics."""
    values = {"full_list_share": row["full_lists"] / row["cases"]}
    if not row["cards"]:
        return values
    if name == "guess":
        values["rank_score_share"] = row["ranked_cards"] / row["cards"]
    elif name == "hot":
        values["mean_training_clicks"] = row["mean_training_clicks"]
    else:
        values["mean_age_hours"] = row["mean_age_hours"]
        values["published_24h_share"] = row["published_24h_share"]
    return values


def board_markdown(report):
    lines = [
        f"# OpenRec {report['distribution']} · {report['mode']} · K = {report['k']}",
        "",
        (
            f"Scored {report['split']['cases']} user/scene pairs per tab. "
            f"{report['cases_with_prior_click']} had prior clicks in that scene. Failed requests score zero."
        ),
        "",
        "| Tab | Hits | Errors | Precision | Recall | Hit rate | MRR | NDCG | Coverage | Diversity |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, row in report["boards"].items():
        scores = " | ".join(
            f"{row['metrics'][key]:.6f}"
            for key in ("precision", "recall", "hit_rate", "mrr", "ndcg", "coverage", "diversity")
        )
        lines.append(
            f"| {BOARDS[name]} | {row['hits']}/{row['positives']} | {row['errors']} | {scores} |"
        )
    lines += ["", "## Serving diagnostics", ""]
    if report["split"].get("projection"):
        lines.append(f"- Dataset · {report['split']['projection']['dataset']}")
    if report.get("replay_epoch_seconds"):
        lines.append(f"- Replay cutoff · {report['replay_epoch_seconds']} UTC Unix seconds")
    if report.get("ranker"):
        ranker = report["ranker"]
        missing = report["boards"]["guess"]["lists_missing_rank_scores"]
        lines.append(
            f"- {ranker['family']} validation AUC {ranker['validation_auc']:.6f}, "
            f"configured minimum {ranker['minimum_auc']:.2f}, lists missing rank scores {missing}"
        )
        if "sampling" in ranker:
            lines.append(
                f"- {ranker['objective']} uses {ranker['sampling']} negatives. "
                "Compare AUC only with runs using the same labels and sampling."
            )
        if ranker["validation_auc"] < ranker["minimum_auc"]:
            lines.append("- Diagnostic only. Validation AUC missed the configured minimum.")
        if ranker["minimum_auc"] < 0.70:
            lines.append("- Diagnostic only. The configured gate is below the release default.")
    elif report.get("bootstrap_lr") and report["mode"] == "cluster" and "guess" in report["boards"]:
        lr = report["bootstrap_lr"]
        lines.append(
            f"- Bootstrap LR validation AUC {lr['validation_auc']:.6f}, configured minimum {lr['minimum_auc']:.2f}"
        )
        if lr["minimum_auc"] < 0.70:
            lines.append("- Diagnostic only. The configured LR gate is below the release default.")
    for name, row in report["boards"].items():
        label = BOARDS[name]
        if name == "guess":
            label += f" (DAG route `{row['experiment']}`)"
        values = ", ".join(f"{key} = {value:.6f}" for key, value in diagnostics(name, row).items())
        if row.get("client_ms"):
            times = ", ".join(f"{q} {v:.3f} ms" for q, v in row["client_ms"].items())
            values += f", serial HTTP {times}"
        lines.append(f"- {label} · {values}")
    history = report["boards"].get("guess", {}).get("history")
    if history:
        lines += [
            "", "## Event history", "",
            (
                f"Compared all entities at {history['feature_cutoff_time']} and "
                f"{history['replay_cutoff_time']} Unix seconds. "
                "Age measures time since the first observed event."
            ),
            "",
            "| Entity | Total | First observed between snapshots | Age TV | Recency TV |",
            "|---|---:|---:|---:|---:|",
        ]
        for role, stats in history["drift"].items():
            lines.append(
                f"| {role} | {stats['entities']} | {stats['new_history']} | "
                f"{stats['age_seconds']['total_variation']:.4f} | "
                f"{stats['recency_seconds']['total_variation']:.4f} |"
            )
        lines += [
            "", "TV is total variation distance between bucket shares (0 to 1).", "",
            "| Item history | Cards | Hits | Targets | Micro recall |",
            "|---|---:|---:|---:|---:|",
        ]
        for group, stats in history["item_cohorts"].items():
            recall = f"{stats['micro_recall']:.4%}" if stats["positives"] else "—"
            lines.append(
                f"| {group} | {stats['cards']} | {stats['hits']} | {stats['positives']} | {recall} |"
            )
    lines += [
        "",
        "Compare each tab with the same tab in another OpenRec run.",
        "See [per-tab outcomes and serving diagnostics](summary.json).",
    ]
    return "\n".join(lines) + "\n"
