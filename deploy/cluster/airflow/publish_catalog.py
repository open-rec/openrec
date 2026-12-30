#!/usr/bin/env python3
"""Build the self-contained rec-console catalog from the Airflow bundle."""
import argparse
import json
from pathlib import Path

from dags.openrec_workflows import CATALOG, daily_defaults

HERE = Path(__file__).resolve().parent
TARGET = HERE.parents[3] / "rec-console/rec_console/resources/workflows.json"


def console_catalog():
    groups, indexes = {}, {}
    for dag_id, definition in CATALOG["workflows"].items():
        if not (HERE / "dags" / (dag_id + ".py")).is_file():
            raise ValueError(f"Missing entry point for {dag_id}")
        item = {"id": dag_id, "name": definition["name"]}
        for option in ("rollback", "requires_algorithm"):
            if option in definition:
                item[option] = definition[option]
        if "algorithms" in definition:
            options = definition["algorithms"]
            item["algorithms"] = {row["id"]: row["label"] for row in options}
            if len(item["algorithms"]) != len(options):
                raise ValueError(f"Duplicate algorithm in {dag_id}")
            item["defaults"] = daily_defaults(dag_id)
            if not item["defaults"]["algorithms"]:
                raise ValueError(f"No default algorithms for {dag_id}")
            for row in options:
                if "index_order" not in row:
                    continue
                position = row["index_order"]
                if position in indexes:
                    raise ValueError(f"Duplicate index position {position}")
                indexes[position] = (row["table"], row.get("index_label", row["label"]))
        groups.setdefault(definition["group"], []).append(item)

    labels = dict(indexes[key] for key in sorted(indexes))
    if len(labels) != len(indexes):
        raise ValueError("Duplicate managed index")
    return {
        "version": CATALOG["version"],
        "limits": CATALOG["limits"],
        "indexes": labels,
        "groups": [{"title": name, "items": items} for name, items in groups.items()],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(console_catalog(), ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not TARGET.is_file() or TARGET.read_text(encoding="utf-8") != text:
            raise SystemExit("Stale console catalog. Run python3 deploy/cluster/airflow/publish_catalog.py")
    else:
        TARGET.write_text(text, encoding="utf-8")
    print(f"Verified Airflow and console workflow catalog v{CATALOG['version']}")


if __name__ == "__main__":
    main()
