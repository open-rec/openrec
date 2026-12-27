"""Build an isolated training snapshot and a disjoint future-click holdout."""

import csv
import hashlib
import json
import runpy
import shutil
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data/test"
PROTOCOL = "item-click-v1"
DEFAULT_CUTOFF = 1787097600  # 2026-08-19 UTC, six days before the synthetic fixture ends.
# Use the same column, ID and row checks as the distribution loader.
read_rows = runpy.run_path(str(ROOT / "init/tools/init-input.py"))["read_rows"]


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def inputs(root):
    return {name: digest(root / name) for name in ("user.csv", "item.csv", "event.csv")}


def write_json(path, value):
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


def write_rows(path, rows):
    rows = iter(rows)
    first = next(rows, None)
    if not first:
        raise ValueError(f"no eligible rows for {path.name}")
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(first))
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(rows)


def prepare(data, split, cutoff):
    if cutoff is None:
        if data.resolve() != FIXTURE.resolve():
            raise ValueError("specify --cutoff in Unix seconds for custom data")
        cutoff = DEFAULT_CUTOFF
    if not 0 < cutoff < 10**11:
        raise ValueError("--cutoff must be Unix seconds")
    original = inputs(data)
    split.mkdir(parents=True, exist_ok=False)
    try:
        return _build(data, split, cutoff, original)
    except BaseException:
        # Only the newly created split belongs to us. Keep existing runs untouched.
        shutil.rmtree(split, ignore_errors=True)
        raise


def _build(data, split, cutoff, original):
    train = split / "train"
    train.mkdir()
    users = {r["id"]: r for r in read_rows(data, "user")}
    items = {r["id"]: r for r in read_rows(data, "item")}
    known = {uid for uid, user in users.items() if int(user["register_time"]) < cutoff}
    for uid in known:
        user = users[uid]
        # The latest login in the export may occur after the prediction time.
        if int(user["login_time"]) >= cutoff:
            user["login_time"] = user["register_time"]
    catalog = {
        iid
        for iid, item in items.items()
        if max(int(item["pub_time"]), int(item["modify_time"])) < cutoff
        and item["status"] == "1"
        and int(item["expire_time"]) > cutoff
    }
    write_rows(train / "user.csv", (u for uid, u in users.items() if uid in known))
    write_rows(train / "item.csv", (i for iid, i in items.items() if iid in catalog))
    history = defaultdict(set)
    clicks = defaultdict(set)
    counts = {"discarded": 0, "train": 0, "holdout": 0}
    warmup = None

    def earlier_events():
        nonlocal warmup
        for event in read_rows(data, "event"):
            uid, iid, scene = event["user_id"], event["item_id"], event["scene"]
            if uid not in users or iid not in items or not scene or items[iid]["scene"] != scene:
                raise ValueError(f"unknown user/item or mismatched scene in event {event['id']}")
            if uid not in known or iid not in catalog:
                counts["discarded"] += 1
                continue
            key = (scene, uid)
            if int(event["time"]) < cutoff:
                counts["train"] += 1
                history[key].add(iid)
                if warmup is None and event["type"] == "click":
                    warmup = key
                yield event
            else:
                counts["holdout"] += 1
                if event["type"] == "click":
                    clicks[key].add(iid)

    write_rows(train / "event.csv", earlier_events())
    if warmup is None:
        raise ValueError("training snapshot requires at least one click for startup")
    # Exclude all previously seen items, including exposure-only events. One request per pair.
    cases = [
        {"scene": key[0], "user": key[1], "relevant": sorted(clicks[key] - history[key])}
        for key in sorted(clicks.keys() & history.keys())
        if key != warmup and clicks[key] - history[key]
    ]
    if not cases:
        raise ValueError("no returning user/scene pairs with unseen clicks after cutoff")
    if inputs(data) != original:
        raise ValueError("source data changed during preparation")
    write_json(split / "cases.json", cases)
    manifest = {
        "protocol": PROTOCOL,
        "cutoff": cutoff,
        "source": original,
        "train": inputs(train),
        "events": counts,
        "users": len(known),
        "items": len(catalog),
        "cases": len(cases),
        "cases_sha256": digest(split / "cases.json"),
    }
    write_json(split / "split.json", manifest)
    return manifest


def load(split):
    manifest = json.loads((split / "split.json").read_text(encoding="utf-8"))
    if manifest["protocol"] != PROTOCOL or inputs(split / "train") != manifest["train"]:
        raise ValueError("unsupported protocol or changed training snapshot")
    if digest(split / "cases.json") != manifest["cases_sha256"]:
        raise ValueError("changed holdout cases")
    cases = json.loads((split / "cases.json").read_text(encoding="utf-8"))
    if not cases or len(cases) != manifest["cases"]:
        raise ValueError("invalid holdout count")
    return manifest, cases
