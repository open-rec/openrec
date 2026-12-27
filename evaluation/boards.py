"""Score the three customer-facing lists exactly in Web Demo display order."""

import http.client
import json
from collections import Counter
from contextlib import closing
from urllib.parse import urlencode

from scripts.lib.item_api import connection, finite_number, get

from .dataset import read_rows
from .metrics import Summary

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


def training_context(train, cases):
    """Count prior clicks without excluding users who rely on other parts of the DAG."""
    clicked = set()
    clicks = Counter()
    for row in read_rows(train, "event"):
        if row["type"] == "click":
            clicks[row["item_id"]] += 1
            clicked.add((row["scene"], row["user_id"]))
    with_click = sum((case["scene"], case["user"]) in clicked for case in cases)
    return clicks, with_click


def score_board(client, board, args, cases, catalog, cutoff, clicks):
    summary = Summary({i: row["category"] for i, row in catalog.items()}, args.k)
    experiment = args.experiment if board == "guess" else "default"
    cards = ranked = age_seconds = fresh = historical_clicks = 0
    for case in cases:
        outcome, items = tab_request(client, board, case, args.k, experiment)
        ids = [item["id"] for item in items]
        if any(i not in catalog or catalog[i]["scene"] != case["scene"] for i in ids):
            outcome = "out_of_catalog"
        if outcome == "ok":
            cards += len(items)
            if board == "guess":
                # Fallback lists still reach the user. Keep their relevance, record ranking separately.
                ranked += sum(item.get("rankScore") is not None for item in items)
            elif board == "hot":
                historical_clicks += sum(clicks[i] for i in ids)
            else:
                for i in ids:
                    age = cutoff - int(catalog[i]["pub_time"])
                    age_seconds += age
                    fresh += age <= 86400
        summary.record(outcome, ids, set(case["relevant"]))
    stats = summary.report()
    stats["errors"] = len(cases) - stats["outcomes"].get("ok", 0)
    stats["cards"] = cards
    if board == "guess":
        stats["experiment"] = experiment
        stats["ranked_cards"] = ranked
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


def replay(args, report, cases, catalog):
    names = list(BOARDS) if args.board == "all" else [args.board]
    clicks, with_click = training_context(args.split / "train", cases)
    report.update(protocol=PROTOCOL, boards={}, cases_with_prior_click=with_click)
    with closing(connection(args.web, args.timeout)) as client:
        for name in names:
            stats = score_board(client, name, args, cases, catalog, report["split"]["cutoff"], clicks)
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
    for name, row in report["boards"].items():
        label = BOARDS[name]
        if name == "guess":
            label += f" (DAG route `{row['experiment']}`)"
        values = ", ".join(f"{key} = {value:.6f}" for key, value in diagnostics(name, row).items())
        lines.append(f"- {label} · {values}")
    lines += [
        "",
        "Compare each tab with the same tab in another OpenRec run.",
        "See [per-tab outcomes and serving diagnostics](summary.json).",
    ]
    return "\n".join(lines) + "\n"
