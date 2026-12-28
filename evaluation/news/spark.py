"""Read-only Spark workload for the isolated Kafka replay. Run via spark-submit."""

import argparse
import json
import time


def main():
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as f

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", required=True)
    parser.add_argument("--seconds", type=int, required=True)
    args = parser.parse_args()
    spark = SparkSession.builder.appName("OpenRec replay audit").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    end = time.monotonic() + args.seconds
    try:
        while time.monotonic() < end:
            start = time.time()
            frame = (spark.read.format("kafka").option("kafka.bootstrap.servers", args.bootstrap)
                     .option("subscribe", "event").option("startingOffsets", "earliest")
                     .option("endingOffsets", "latest").load())
            events = frame.select(f.from_json(
                f.col("value").cast("string"), "data struct<itemId:string,type:string>"
            ).alias("record")).select("record.data.*")
            items = events.groupBy("itemId").agg(
                f.count("*").alias("events"),
                f.sum((f.col("type") == "click").cast("long")).alias("clicks"))
            row = items.agg(f.sum("events"), f.sum("clicks"), f.count("*")).first()
            print("OPENREC_BATCH", json.dumps(dict(start=start, end=time.time(),
                  events=row[0], clicks=row[1], items=row[2])), flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
