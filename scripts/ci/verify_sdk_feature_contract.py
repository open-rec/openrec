#!/usr/bin/env python3
"""Check SDK entity, recommendation and attribution fields against rec-proto."""

import re
import sys
from dataclasses import fields
from pathlib import Path


WORKSPACE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WORKSPACE / "sdk/python-client"))

from openrec import models

PROTO = WORKSPACE / "rec-server/proto/src/main/java/com/openrec/proto"
CONTRACTS = {
    "model/Item": "Item",
    "model/User": "User",
    "model/Event": "Event",
    "model/ScoreResult": "ScoreResult",
    "biz/recommend/RecommendReq": "RecommendRequest",
    "biz/recommend/RecommendRes": "RecommendResponse",
    "biz/recommend/RecommendationContext": "RecommendationContext",
    "biz/recommend/RecallDiagnostic": "RecallDiagnostic",
}


def main():
    go_source = (WORKSPACE / "sdk/go-client/types.go").read_text()
    for java_path, name in CONTRACTS.items():
        java_source = (PROTO / (java_path + ".java")).read_text()
        # Include generic types and initialized fields, excluding static constants.
        expected = set(
            re.findall(
                r"^\s*private\s+(?!static\b)[^;=\n]+?\s+(\w+)\s*(?:=[^;]*)?;",
                java_source,
                re.M,
            )
        )
        assert expected, "Java protocol fields were not found: " + name
        python_fields = {
            models._JSON_NAMES.get(field.name, field.name)
            for field in fields(getattr(models, name))
        }
        go_struct = re.search(
            r"type " + name + r"(?:\[[^\]]+\])? struct \{(.*?)\n\}", go_source, re.S
        )
        assert go_struct, "Go model was not found: " + name
        go_fields = set(re.findall(r'json:"([^",]+)', go_struct.group(1)))
        for language, actual in (("Python", python_fields), ("Go", go_fields)):
            assert actual == expected, (
                f"{language} {name}: missing={sorted(expected - actual)}, "
                f"extra={sorted(actual - expected)}"
            )
    print(f"PASS: Python/Go fields match {len(CONTRACTS)} rec-proto models")


if __name__ == "__main__":
    main()
