"""Build private OpenRec snapshots from public impression and publication logs."""

import hashlib
from collections import Counter
from datetime import datetime, timezone

from evaluation.data.dataset import digest, prepare, write_json, write_rows

DAY = 86400
NEWS = "ebnerd"
VIDEO = "kuairand"
# Local midnight in the KuaiRand logs (UTC+8). Four-day target intervals do not overlap.
VIDEO_WINDOWS = ("2022-04-27", "2022-05-01", "2022-05-05")


# A separate evaluation date, outside the three original target intervals.
VIDEO_DATES = ("2022-04-21", *VIDEO_WINDOWS)


def epoch(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp())


def target_counts(views, cutoff, raw_targets):
    """Account for how much of the future behavior survives the catalog restrictions."""
    users = {uid for time, uid, _, _ in views if time < cutoff}
    raw = {(uid, iid) for uid, iid in raw_targets if uid in users}
    projected = {
        (uid, iid) for time, uid, iid, clicked in views if clicked and time >= cutoff and uid in users
    }
    if not projected <= raw:
        raise ValueError("projected positive absent from raw holdout")
    return {"raw_user_item_pairs": len(raw), "in_catalog": len(projected)}


def articles(root):
    """Use the training week only. No profile, revised text or lifetime engagement features."""
    import pyarrow.parquet as pq

    cutoff = epoch("2023-05-24T12:00:00")
    paths = [root / "articles.parquet", root / "train/behaviors.parquet"]
    catalog = {}
    for article in pq.read_table(
        paths[0], columns=["article_id", "published_time", "category"]
    ).to_pylist():
        date = article["published_time"]
        if date is None:
            continue
        published = int(date.replace(tzinfo=timezone.utc).timestamp())
        if cutoff - 7 * DAY <= published < cutoff:
            catalog[article["article_id"]] = (published, str(article["category"]))
    columns = ["user_id", "impression_time", "article_ids_inview", "article_ids_clicked"]
    raw_targets = set()
    impressions = []
    history = Counter()
    for row in pq.read_table(paths[1], columns=columns).to_pylist():
        time = int(row["impression_time"].replace(tzinfo=timezone.utc).timestamp())
        if not cutoff - 2 * DAY <= time < cutoff + 6 * 3600:
            continue
        uid = row["user_id"]
        clicked = set(row["article_ids_clicked"] or [])
        if time >= cutoff:
            raw_targets.update((uid, i) for i in clicked)
        shown = [
            i
            for i in dict.fromkeys(row["article_ids_inview"])
            if i in catalog and catalog[i][0] <= time
        ]
        if shown:
            impressions.append((time, uid, shown, clicked))
            if time < cutoff:
                history[uid] += 1
    # Bound the quadratic user-pair bootstrap. Sampling decisions use pre-cutoff data only.
    users = sorted(
        (uid for uid, n in history.items() if n >= 5),
        key=lambda uid: hashlib.sha256(str(uid).encode()).digest(),
    )[:1024]
    selected = set(users)
    views = [
        (time, uid, iid, iid in clicked)
        for time, uid, shown, clicked in impressions
        if uid in selected
        for iid in shown
    ]
    return cutoff, catalog, views, paths, target_counts(views, cutoff, raw_targets)


def videos(root, window=None):
    """Restrict the catalog to videos with support on the standard feed before prediction."""
    import pandas as pd

    if window is not None and window not in VIDEO_DATES:
        raise ValueError("unknown KuaiRand window")
    cutoff = epoch(window or VIDEO_WINDOWS[-1]) - 8 * 3600
    paths = [root / "data/video_features_basic_1k.csv", root / "data/log_standard_4_22_to_5_08_1k.csv"]
    columns = ["user_id", "video_id", "is_click", "tab", "is_rand", "time_ms"]
    if cutoff - 13 * DAY < epoch("2022-04-22") - 8 * 3600:
        paths.insert(1, root / "data/log_standard_4_08_to_4_21_1k.csv")

    def batches():
        for path in paths[1:]:
            for batch in pd.read_csv(path, usecols=columns, chunksize=200000):
                times = batch.time_ms // 1000
                use = (
                    (batch.tab == 1)
                    & (batch.is_rand == 0)
                    & (times >= cutoff - 13 * DAY)
                    & (times < cutoff + 4 * DAY)
                )
                yield batch[use].assign(time=times[use])

    rows = pd.concat(batches(), ignore_index=True)
    positives = rows[(rows.time >= cutoff) & (rows.is_click == 1)]
    raw_targets = zip(positives.user_id, positives.video_id)
    counts = rows.loc[rows.time < cutoff, "video_id"].value_counts()
    eligible = set(counts[counts >= 40].index)
    catalog = {}
    for batch in pd.read_csv(
        paths[0], usecols=["video_id", "upload_dt", "tag"], chunksize=100000, dtype={"tag": "string"}
    ):
        for row in batch[batch.video_id.isin(eligible)].itertuples():
            if pd.isna(row.upload_dt):
                continue
            published = epoch(row.upload_dt) - 8 * 3600
            if published < cutoff:
                tag = "unknown" if pd.isna(row.tag) else str(row.tag).split(",")[0]
                catalog[row.video_id] = (published, tag)
    views = [
        (r.time, r.user_id, r.video_id, bool(r.is_click))
        for r in rows[rows.video_id.isin(catalog)].itertuples()
        if catalog[r.video_id][0] <= r.time
    ]
    return cutoff, catalog, views, paths, target_counts(views, cutoff, raw_targets)


def project(data, cutoff, catalog, views):
    """Map anonymized identifiers and events to the distribution input schema."""
    first = {}
    views.sort()
    for time, uid, iid, clicked in views:
        if time < cutoff:
            first.setdefault(uid, time)
    users = {u: f"user_{n}" for n, u in enumerate(sorted(first))}
    items = {i: f"item_{n}" for n, i in enumerate(sorted(catalog))}

    def events():
        for index, (time, u, i, clicked) in enumerate(views):
            if u not in users:
                continue
            for event in ("expose", "click") if clicked else ("expose",):
                yield {
                    "id": f"event_{index}_{event}",
                    "user_id": users[u],
                    "item_id": items[i],
                    "trace_id": f"view_{index}",
                    "scene": "scene_0",
                    "type": event,
                    "value": 1,
                    "time": time,
                    "is_login": 1,
                    "ext_fields": "{}",
                }

    data.mkdir(parents=True)
    write_rows(
        data / "user.csv",
        (
            {
                "id": uid,
                "device_id": uid,
                "name": uid,
                "gender": "unknown",
                "age": 0,
                "country": "unknown",
                "city": "unknown",
                "phone": "",
                "tags": "unknown",
                "register_time": first[u],
                "login_time": first[u],
                "ext_fields": "{}",
            }
            for u, uid in users.items()
        ),
    )
    write_rows(
        data / "item.csv",
        (
            {
                "id": iid,
                "title": iid,
                "category": "category_" + catalog[i][1],
                "tags": "tag_" + catalog[i][1],
                "scene": "scene_0",
                "pub_time": catalog[i][0],
                "modify_time": catalog[i][0],
                "expire_time": 4102444800,
                "status": 1,
                "weight": 1,
                "ext_fields": "{}",
            }
            for i, iid in items.items()
        ),
    )
    write_rows(data / "event.csv", events())


def prepare_public(dataset, raw, output, window=None):
    if output.exists():
        raise ValueError("use a new output directory")
    if dataset not in (NEWS, VIDEO):
        raise ValueError("unknown public dataset")
    if dataset == NEWS and window is not None:
        raise ValueError("--window applies only to KuaiRand")
    cutoff, catalog, views, paths, counts = (
        articles(raw) if dataset == NEWS else videos(raw, window)
    )
    project(output / "data", cutoff, catalog, views)
    split = prepare(output / "data", output / "split", cutoff)
    meta = {
        "dataset": dataset,
        "projection": "public-impressions-v1",
        "files": {str(p.relative_to(raw)): digest(p) for p in paths},
    }
    write_json(output / "split/split.json", {**split, "projection": meta})
    write_json(output / "holdout.json", counts)
    return split, counts
