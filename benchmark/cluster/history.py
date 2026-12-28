"""Read all UTC partitions in an isolated benchmark's insert-only HDFS history."""

import argparse
import json
from pathlib import Path


def read_history(spark, root):
    from pyspark.sql import functions as F

    result = {}
    schema = ("data struct<id:string,scene:string,eventId:string,type:string,"
              "userId:string,itemId:string,isLogin:boolean>")

    def read(kind):
        # Registration can predate the load day even when every click is from today.
        return spark.read.schema(schema).json(f"{root.rstrip('/')}/{kind}").select("data.*")

    events = read("event")
    for kind, keys in (("user", ["userId"]), ("item", ["itemId", "scene"])):
        rows = read(kind)
        result[kind] = rows.agg(F.count("*").alias("rows"),
                                F.countDistinct("id").alias("distinct_ids")).first().asDict()
        # Preserve orphan events. A duplicate entity must not multiply the event count.
        # The shared input schema also has userId and itemId on entity rows.
        # Project only the entity key so the join never sees a duplicate name.
        ids = rows.select(F.col("id").alias(keys[0]), *keys[1:]).distinct()
        events = events.join(ids.withColumn(f"has_{kind}", F.lit(1)), keys, "left")

    scenes = events.groupBy("scene").agg(
        F.count("*").alias("rows"), F.countDistinct("eventId").alias("event_ids"),
        F.countDistinct("userId").alias("users"), F.countDistinct("itemId").alias("items"),
        F.countDistinct("userId", "itemId").alias("pairs"),
        F.count("has_user").alias("with_user"), F.count("has_item").alias("with_item"),
        F.sum(F.when(F.col("type") == "click", 1).otherwise(0)).alias("clicks"),
        F.sum(F.col("isLogin").cast("long")).alias("logged_in"),
    )
    result["event"] = {row.scene: row.asDict() for row in scenes.collect()}
    return result


def validate(history, windows):
    errors = []
    for kind in ("item", "user"):
        if history[kind]["rows"] != history[kind]["distinct_ids"]:
            errors.append(f"duplicate or missing {kind} IDs")
    for window in windows:
        scene = window["request_prefix"]
        observed = history["event"].get(scene, {})
        clicks = window["clicks"]
        expected = dict(rows=clicks, event_ids=clicks, clicks=clicks, logged_in=clicks,
                        items=window["items"], users=window["readers"],
                        pairs=window["items"] * window["readers"], with_user=clicks, with_item=clicks)
        for key, value in expected.items():
            if observed.get(key) != value:
                errors.append(f"{scene} {key}: expected {value}, observed {observed.get(key)}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="Benchmark HDFS directory containing user/, item/ and event/")
    parser.add_argument("windows", nargs="*", type=Path, help="Optional local benchmark.cluster.refresh result files")
    args = parser.parse_args()
    windows = [json.loads(path.read_text(encoding="utf-8")) for path in args.windows]

    from pyspark.sql import SparkSession
    spark = SparkSession.builder.appName("OpenRec benchmark history audit").getOrCreate()
    try:
        history = read_history(spark, args.root)
        print("AUDIT=" + json.dumps(history))
        errors = validate(history, windows)
        if errors:
            raise SystemExit("\n".join(errors))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
