"""Run read-only Spark analytics and hot recall alongside the live Cluster benchmark."""

import argparse
import json
import time
from types import SimpleNamespace


def measure(spark, args):
    from jobs.spark.analytics.job import run
    from jobs.spark.common.io import read_events
    from jobs.spark.recall.popularity import hot

    settings = SimpleNamespace(date_from=args.date, date_to=args.date, scene=args.scene,
                               event_path=args.event_path)
    start = time.time()
    summary = run(settings, spark)["summary"]
    events = read_events(spark, date=args.date, cumulative=True, path=args.event_path)
    if args.scene:
        events = events.filter(events.scene == args.scene)
    # Consume the scores, without publishing results or collecting whole boards.
    from pyspark.sql import functions as F
    board = hot(events, size=1000).agg(F.count("*"), F.sum("score")).first()
    return {"start": start, "end": time.time(), "clicks": summary["clicks"],
            "click_users": summary["click_users"], "hot_items": board[0], "score_sum": board[1]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event-path", required=True, help="ODS event directory partitioned by dt")
    parser.add_argument("--date", required=True, help="Business date in YYYY-MM-DD")
    parser.add_argument("--seconds", type=int, default=0, help="Minimum duration, zero for one pass")
    parser.add_argument("--scene", default="", help="Optional isolated benchmark scene")
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error("seconds must be nonnegative")
    from pyspark.sql import SparkSession
    spark = SparkSession.builder.appName("OpenRec concurrent analytics and hot recall").getOrCreate()
    try:
        spark.sparkContext.setLogLevel("WARN")
        end = time.monotonic() + args.seconds
        while True:
            print("OPENREC_CONCURRENT=" + json.dumps(measure(spark, args)), flush=True)
            if time.monotonic() >= end:
                break
            time.sleep(1)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
