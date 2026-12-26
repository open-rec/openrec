#!/usr/bin/env python3
"""Validate the canonical catalog without third-party dependencies."""

import argparse
import json
import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = Path(__file__).with_name("feature.catalog.json")
ID_PATTERN = re.compile(
    r"^(user|item|session|context|statistical|temporal|interaction)\.[a-z][a-z0-9_]*$"
)
ENTITIES = {"user", "item", "session", "context", "interaction"}
REQUIRED = {
    "id", "definition_version", "entity", "group", "name", "description",
    "value_type", "shape", "source", "default", "materialization", "status",
}


def fail(message):
    raise SystemExit("feature catalog validation failed: " + message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-root", type=Path, default=ROOT)
    root = parser.parse_args().model_root
    catalog = json.loads(CATALOG_PATH.read_text())
    catalog_sha256 = hashlib.sha256(CATALOG_PATH.read_bytes()).hexdigest()
    if catalog.get("schema_version") != 1:
        fail("unsupported schema_version")
    if not isinstance(catalog.get("catalog_version"), int) or catalog["catalog_version"] < 1:
        fail("catalog_version must be a positive integer")
    policies = catalog.get("policies")
    features = catalog.get("features")
    if not isinstance(policies, dict) or not policies:
        fail("policies must be a non-empty object")
    if not isinstance(features, list) or not features:
        fail("features must be a non-empty array")

    feature_ids = set()
    definitions = {}
    for index, feature in enumerate(features):
        missing = REQUIRED - set(feature)
        if missing:
            fail("feature %d misses %s" % (index, sorted(missing)))
        feature_id = feature["id"]
        if not ID_PATTERN.match(feature_id):
            fail("invalid feature id: " + str(feature_id))
        if feature_id in feature_ids:
            fail("duplicate feature id: " + feature_id)
        feature_ids.add(feature_id)
        definitions[feature_id] = feature
        _, name = feature_id.split(".", 1)
        if feature["entity"] not in ENTITIES or feature["name"] != name:
            fail("id/entity/name disagree for " + feature_id)
        if feature.get("policy") not in policies:
            fail("unknown policy for " + feature_id)
        materialization = feature["materialization"]
        if set(materialization) != {"online", "offline", "backfillable"}:
            fail("invalid materialization for " + feature_id)
        if not all(isinstance(value, bool) for value in materialization.values()):
            fail("materialization flags must be boolean for " + feature_id)
        if feature["group"] == "behavior" and "aggregation" not in feature:
            fail("behavior feature lacks aggregation: " + feature_id)

    referenced = set()
    sidecars = (
        path
        for target in ("item", "user")
        for path in (root / "rank" / target).rglob("*.features.json")
    )
    for path in sidecars:
        sidecar = json.loads(path.read_text())
        for section in ("user", "item"):
            for column in sidecar.get(section, []):
                feature_id = column.get("feature")
                if not feature_id:
                    fail("%s has an unregistered %s column" % (path.relative_to(root), section))
                referenced.add(feature_id)
        exact_catalog = (sidecar.get("catalog_version") == catalog["catalog_version"]
                         and sidecar.get("catalog_sha256") == catalog_sha256)
        fingerprints = sidecar.get("feature_definitions")
        if not exact_catalog:
            if not isinstance(fingerprints, dict) or not fingerprints:
                fail("%s uses an older catalog without feature fingerprints" %
                     path.relative_to(root))
            for feature_id, expected in fingerprints.items():
                definition = dict(definitions.get(feature_id, {}))
                kind = {
                    "categorical": "id", "multi_value": "multi",
                    "hashed_text": "hash",
                }.get(definition.get("shape"))
                if kind is None:
                    kind = "bool" if definition.get("value_type") == "boolean" else "num"
                definition["column"] = definition.get("name")
                definition["kind"] = kind
                definition.pop("description", None)
                policy = policies.get(definition.get("policy"))
                raw = json.dumps(
                    {"definition": definition, "policy": policy},
                    sort_keys=True, separators=(",", ":")
                ).encode()
                actual = hashlib.sha256(raw).hexdigest()
                if actual != expected:
                    fail("%s uses incompatible definition for %s" %
                         (path.relative_to(root), feature_id))
        manifest_path = path.with_name(path.name.replace(".features.json", ".manifest.json"))
        if manifest_path.exists() and exact_catalog:
            manifest = json.loads(manifest_path.read_text())
            for field, expected in (("catalog_version", catalog["catalog_version"]),
                                    ("catalog_sha256", catalog_sha256)):
                if manifest.get(field) != expected:
                    fail("%s uses a missing or different %s" % (
                        manifest_path.relative_to(root), field))
    missing = sorted(referenced - feature_ids)
    if missing:
        fail("model sidecars reference unknown features: " + ", ".join(missing))

    print("validated %d canonical features and %d fitted feature references" % (
        len(feature_ids), len(referenced)))


if __name__ == "__main__":
    main()
