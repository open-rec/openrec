"""Metadata shared by OpenRec workflows and the console distribution."""

import json
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))


def dag_metadata(dag_id):
    definition = CATALOG["workflows"][dag_id]
    return {"dag_id": dag_id, "tags": definition["tags"], "description": definition["description"]}


def daily_defaults(dag_id):
    definition = CATALOG["workflows"][dag_id]
    return {
        **CATALOG["defaults"],
        "schedule": definition["schedule"],
        "algorithms": [a["id"] for a in definition["algorithms"] if a.get("enabled", True)],
    }


def probe_channels(dag_id, algorithms=None):
    """Require candidates only for channels that are stable across historical replays."""
    if algorithms is None:
        algorithms = daily_defaults(dag_id)["algorithms"]
    return {
        row["channel"] for row in CATALOG["workflows"][dag_id]["algorithms"]
        if row["id"] in algorithms and row.get("require_candidates", True)
    }
