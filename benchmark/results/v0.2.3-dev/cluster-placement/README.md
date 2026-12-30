# Cluster CPU placement and concurrent Spark work · v0.2.3-dev

**Start with shared placement on a comparable multi-socket host.** The shared
runs returned 9,219 complete lists without a graph failure. Splitting cores
gave higher throughput, with one operation timeout and an HTTP 500 during
measurement. The default remains unrestricted Docker scheduling. Two short
runs per layout on a shared host cannot establish a universal winner.

## Placement trials

| Serving CPU lists | Complete / attempts | Valid requests/s | P99 ms | Worst ms | Rank RSS peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cross-node 1 | 4,122 / 4,143 | 137.29 | 218.9 | 701.8 | 1,179 |
| Cross-node 2 | 4,512 / 4,512 | 149.54 | 141.5 | 217.0 | 1,360 |
| Shared 1 | 4,554 / 4,554 | 151.23 | 140.2 | 208.6 | 1,254 |
| Shared 2 | 4,665 / 4,665 | 155.28 | 127.2 | 209.4 | 1,333 |
| Split 1 | 4,715 / 4,716 | 156.83 | 133.6 | 209.7 | 1,234 |
| Split 2 | 4,888 / 4,888 | 162.51 | 138.0 | 210.0 | 1,349 |

The [recorded runs](measurements.json) include validation failures. In the
first cross-node run, 16 lists lacked scores and five were empty. An event
loop delay of 1,237 ms ended at 13:07:39.604 UTC. Independent processes on
CPUs 32 and 55 reported excess wake delays of 1,212 and 1,392 ms at
13:07:39.637. These probes slept for 20 ms and logged delays over 50 ms.
The second cross-node window also had a long host delay but passed. The
shared and split windows had no such wake delays in their serving CPU sets.
The measurements combine topology with differences in host contention.
CPU affinity cannot guarantee an exclusive core or local memory.

Each pair used eight recommendation clients, two 30-second windows and
2,200 warmup requests before the pair. Six split warmup requests returned
HTTP 500. Each window inserted 30 articles and 960 clicks, switched from
LR to FM and back, and used an eight-second background refresh interval,
one-second delta polling and `RANK_GC_THRESHOLD=7000`. The graph deadlines
and service versions match the [refresh study](../cluster-refresh/README.md).
The same fixture and feature catalog were rebuilt from the development tree.

- The server had two 48-core NUMA nodes. The four serving services shared
  CPUs 32–55 across nodes or 0–23 on one node. Split used 0–7 for rec-server,
  8–11 for rank-engine, 12–21 for Elasticsearch and 22–23 for Redis.
- Kafka and the local Spark processor shared CPUs 24–31. The client used
  92–95. These extra controls were specific to the experiment. The launcher
  sets affinity only for the four online services.
- Rec-server and rank-engine restarted for each layout. Redis and ES kept
  their data and changed CPU affinity in place. JVM sizing and previously
  allocated memory can carry over for ES. Order was cross-node, shared, split.
  One diagnostic analytics query ran on the Spark CPUs in the second shared
  window and one around the start of the first split window.

## Shared placement under concurrent Spark load

A fresh app and rank worker on 0–23 served **27,219 complete recommendations
in 180 seconds** with no graph failure or timeout. Valid throughput reached
151.16 requests/s. P50 was 47.8 ms, P95 was 80.3 ms and P99 was 153.2 ms.
The longest request took 281.1 ms. Twelve full background refreshes completed.
Six LR → FM → LR cycles changed the fixed probe scores and restored them.
A long host scheduling delay was observed on a serving CPU during this run
too, so the placement does not prevent host stalls.

A separate local Spark job ran business analytics and hot recall repeatedly
on the streaming processor's immutable event partitions. It completed 82 pairs
between driver startup and the final visibility checks. During the test each
pass collected hot rows. The reusable script aggregates the board size and
score sum on Spark, limiting driver output. A final isolated check using that
script returned the expected 5,760 clicks from 32 readers and 180 items.
Both Redis counters matched. All new articles appeared on ES New and received
scores. P95 time from insertion was 2.80 seconds for ES visibility and 3.65
seconds for a first nonzero score.

Rank RSS rose from 1,069 MiB at the start to 1,407 MiB after a minute.
Samples in the last minute ranged from 1,401 to 1,480 MiB. The sampled peak
was 1,541 MiB. After requests stopped, RSS fell from 1,468 to 1,269 MiB
by the 25-second sample and held there through 45 seconds.
These measurements cover a few minutes of churn. They cannot establish
long-term memory stability.

## Checking event identity

The first six windows used the earlier driver's shared trace
per article. In the first scene, 960 distinct event IDs shared 30 traces.
Previously Spark analytics reported only 30 clicks and 3 users. After using
the same mutation resolver as cumulative recall on the **same partitions**,
it returned 960 clicks and 32 users. The updated benchmark also issues a
separate trace per synthetic click. Regression tests cover legitimate events
sharing a trace, duplicate deliveries, legacy records, scene changes and
deletion.

## Reproduce

Run on an isolated Cluster using the [driver setup](../cluster-refresh/README.md)
with the settings above. Set `OPENREC_CLUSTER_CPU_LAYOUT=shared` or `split`
before starting Cluster. To reproduce the cross-node control on this particular
topology, set all four [manual lists](../../../../deploy/cluster/README.md#optional-cpu-placement)
to `32-55` instead. Verify CPU numbering locally first.

For concurrent work, use the Spark environment with the matching rec-algorithm
Python archive and an ODS event directory containing a populated `dt` partition.
The Spark script reads the selected day for analytics and cumulative history for
hot recall. It computes results without publishing any index. Start it slightly
before the client. The example uses the normal HDFS path. The experiment used
Spark-local files with the same partition layout.

```bash
spark-submit --master 'local[4]' --conf spark.sql.shuffle.partitions=4 \
  --py-files "$ALGORITHM_ZIP" benchmark/cluster/offline.py \
  --date "$BUSINESS_DATE" --event-path hdfs://namenode:8020/openrec/hive/event --seconds 190
```

In the distribution checkout, set the serving token and run the live driver
in another terminal. Supply the rank process ID on the Docker host for RSS.
The live driver writes data and changes active models.

```bash
python3 -m benchmark.cluster.refresh --disposable-cluster --case scheduled \
  --server http://127.0.0.1:13579 --rank http://127.0.0.1:8123 --redis-port 6379 \
  --item-root /bootstrap-models/rank/item --clients 8 --clicks 32 \
  --seconds 180 --cycles 6 --pid "rank=$RANK_PID" --check
```

Use `--seconds 30 --cycles 1` for the short trials. To reconcile after writes
have drained, run the Spark command once with `--seconds 0 --scene` followed
by the driver's `request_prefix`. Use a fresh scene for every trial. Analytics
and recall read the partitions separately, so intermediate counts can differ
while new records arrive. HBase, HDFS, Airflow orchestration, training and
index publication were outside this run.
