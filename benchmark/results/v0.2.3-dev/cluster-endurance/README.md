# Cluster endurance and recovery · v0.2.3-dev

**Both hours failed the zero-degradation check.**
The first hour had 12 HTTP 500s and 67 lists with missing ranks.
The repeat had no HTTP failures and two lists without ranks in
577,250 attempts. The worst five-minute P99 and the delay before newly
written items received a score both increased.

| Run | Complete / attempts | Complete/s | Worst window P99 ms | Rank visibility P95 range, s | Peak rank RSS MiB |
|---|---:|---:|---:|---:|---:|
| First hour | 540,541 / 540,620 | 150.13 | 139.3 | 3.41–4.69 | 1,533 |
| Confirmation | 577,248 / 577,250 | 160.33 | 165.3 | 4.22–5.66 | 1,641 |

The repeat used the corrected login decoder, logging changes and the
optional rank-worker startup freeze. It retained the first run's data.
The overlapping throughput sweeps and second Cluster had finished, though
other builds and tests still used the host. These differences prevent us
from assigning the change to one fix. The [rank-only tests](#python-gc-control)
isolate the effect on collection pauses.

Both hours and the [version sweeps](../README.md) preceded the New board
refactor. See the [later board checks](#board-refactor-verification) for
the subsequent build. Startup
freezing remains off by default.

## First measured hour

The first run delivered complete ranked results on 99.9854% of attempts
over 3,600.4 measured seconds. All 3,600 new items became visible in
Elasticsearch and received rank scores. Both Redis projections accounted
for 115,200 clicks. The visibility probes measured end-to-end delays from
the start of the writer request.

| Window | Complete / attempts | Complete/s | P99 ms | HTTP 500 | Missing rank | Rank visibility P95 ms | Peak rank RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 43,716 / 43,716 | 145.70 | 120.7 | 0 | 0 | 3491 | 1,304 |
| 2 | 45,241 / 45,251 | 150.78 | 105.8 | 0 | 10 | 3414 | 1,425 |
| 3 | 44,923 / 44,940 | 149.73 | 109.6 | 4 | 13 | 3578 | 1,498 |
| 4 | 44,614 / 44,630 | 148.69 | 111.7 | 0 | 16 | 3927 | 1,449 |
| 5 | 44,132 / 44,132 | 147.09 | 119.6 | 0 | 0 | 3563 | 1,432 |
| 6 | 43,582 / 43,595 | 145.26 | 119.6 | 0 | 13 | 3852 | 1,484 |
| 7 | 43,654 / 43,664 | 145.49 | 132.0 | 8 | 2 | 4157 | 1,396 |
| 8 | 43,151 / 43,159 | 143.82 | 136.3 | 0 | 8 | 4113 | 1,451 |
| 9 | 44,402 / 44,403 | 147.99 | 139.3 | 0 | 1 | 4688 | 1,522 |
| 10 | 47,627 / 47,628 | 158.75 | 131.6 | 0 | 1 | 4039 | 1,494 |
| 11 | 47,890 / 47,892 | 159.62 | 134.7 | 0 | 2 | 4175 | 1,472 |
| 12 | 47,609 / 47,610 | 158.68 | 139.1 | 0 | 1 | 4146 | 1,533 |

All 36 FM activations and 36 LR rollbacks passed model probes. Rank-engine
published 2,900 item delta batches and completed 72 scheduled item refreshes
inside measured windows. Peak worker RSS was 1,533 MiB.
Median window-end RSS was 1,376 MiB in the first half and
1,398 MiB in the second. These samples cannot rule out longer-term growth.

The worker logged 66 generation 2 pauses of at least 100 ms during the
measured windows. The graph recorded 70 rank timeouts. Of these, 59 were logged within
300 ms of a generation 2 GC warning from the worker. That window equals
the rank budget. These are correlations across timestamped logs. A request
may also fail elsewhere in the graph, so timeout counts and response
outcomes cannot be added together.

[Raw windows](windows) · [Combined validation](windows.json) ·
[Failure timeline](interruptions.json) · [History and model audit](hour-audit.json)

## Confirmation hour

| Window | Complete / attempts | Complete/s | P99 ms | HTTP 500 | Missing rank | Rank visibility P95 ms | Peak rank RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 48,287 / 48,287 | 160.95 | 135.5 | 0 | 0 | 4222 | 1,372 |
| 2 | 48,307 / 48,307 | 161.01 | 138.2 | 0 | 0 | 4337 | 1,586 |
| 3 | 49,146 / 49,146 | 163.81 | 139.4 | 0 | 0 | 4510 | 1,590 |
| 4 | 48,510 / 48,510 | 161.68 | 142.2 | 0 | 0 | 4741 | 1,562 |
| 5 | 48,443 / 48,443 | 161.46 | 145.8 | 0 | 0 | 4917 | 1,540 |
| 6 | 47,516 / 47,516 | 158.36 | 151.8 | 0 | 0 | 5047 | 1,596 |
| 7 | 48,221 / 48,221 | 160.72 | 149.7 | 0 | 0 | 5383 | 1,640 |
| 8 | 48,019 / 48,019 | 160.04 | 155.5 | 0 | 0 | 5254 | 1,597 |
| 9 | 48,168 / 48,168 | 160.54 | 157.2 | 0 | 0 | 5571 | 1,640 |
| 10 | 47,573 / 47,573 | 158.55 | 161.4 | 0 | 0 | 5374 | 1,641 |
| 11 | 47,708 / 47,708 | 159.01 | 160.7 | 0 | 0 | 5433 | 1,635 |
| 12 | 47,350 / 47,352 | 157.82 | 165.3 | 0 | 2 | 5658 | 1,616 |

Over 3,600.4 measured seconds the graph counter recorded
577,250 executions and two rank timeouts. All 36 FM
activations and 36 LR rollbacks passed score checks. The worker published
2,739 item delta batches and completed 72 scheduled item refreshes.
Median window-end RSS was 1,494 MiB in the first half and
1,560 MiB in the second. A longer observation is needed to assess memory growth.

In window 12, two rank calls reached their 300 ms execution budget with
zero recorded queue time at 15:35:25 UTC. The two graph runs lasted 338
and 340 ms. Rank-engine logged two 301 ms calls to `/model/score/static`
with HTTP 200 in the same second. The logs do not share a request ID.
The JVM recorded no long safepoint at that time, and none of the 10 ms
sleep probes on CPUs 0–23 recorded a delay above 50 ms within two seconds.
The last FM load had completed about 32 seconds earlier. Background
refresh was eligible again after 30 seconds, but its counters lack the
timestamps needed to confirm overlap. The cause remains open.

The worker logged no generation 2 pause at or above 100 ms in these windows.
The worker metrics spanning the full run, including the gaps between windows,
recorded 111 generation 2 collections averaging 10.00 ms.
Startup freezing put 280,208 tracked objects in the permanent generation.

All 3,600 items became visible in the New reader and ranking probes. Both
Redis projections matched 115,200 clicks. A separate Spark scan checked all
12 new scenes for unique event IDs, distinct user-item pairs, login flags
and matching users and items in the correct scene. HBase and HDFS agreed
on the cumulative 250,115 events, 7,832 items and 864 users. Spark analytics
counted 249,775 clicks, including earlier fixtures.

The six new Airflow runs took 99.5–146.4 seconds. All 14 jobs in this
deployment reproduced the same checkpoint and feature digests within each
model family. The event directory grew from 7,882 to 14,687 files.
File growth and the slower writer probes warrant a separate test of storage
layout and refresh cost.

[Raw windows](confirmation) · [Validation](confirmation.json) ·
[History and training](confirmation-audit.json) · [Worker GC](confirmation-gc.json) ·
[Graph and JVM timeline](confirmation-interruptions.json)

## Startup and failure isolation

A failed Elasticsearch probe left the original Spring process alive for more
than nine minutes in an isolated reproduction. Its thread dump showed live
HTTP dispatcher threads. The container could not restart until that process
exited. Spring now owns the transport before the probe. When the endpoint
refused connections the fixed Java process exited with code 1 after 3.2 seconds.
A second test kept ES behind a closed relay until Docker restarted the server.
It required one restart, reached readiness and served 32 valid recommendations.
The check still fails when ES cannot be reached.

In two initial five-minute windows the item DAG had **11 HTTP 500 responses
in 95,010 attempts**. Seven started with a blacklist timeout and four with
an operation timeout. The packaged item graph now allows 100 ms for each,
up from 20 ms. It keeps the 1,000 ms overall deadline and requires both
outputs. The deployment was restarted and warmed for the first measured hour.
Previously published graphs keep their own settings.

The second preliminary window also failed the original immediate count check.
A re-read found all 64 readers with 300 events and all 600 items with 32 events
across both windows. The checker now allows the two projections to finish within
the existing 60-second drain, records first and last discrepancies and rejects
overcounts. This change took effect from window 2 of the hour. The first window
passed its immediate check. [Original preliminary measurements](before)
and their [failed validation](before.json) remain available.

## How the failures were isolated

The 13:44:39 UTC burst contained four HTTP 500s. The JVM logged a
778 ms safepoint at the same time. Reaching it took 775 ms and the GC
pause itself took 2.7 ms. Later, independent 10 ms sleep probes on the
serving CPU set sometimes woke more than a second late. This is evidence
of scheduling noise. Those probes started after this particular burst.

At 14:05:59 UTC both Clusters recorded eight simultaneous operation
and collector timeouts. The two batches of failure traces began 5 ms
apart. The JVM logs showed no corresponding long safepoint. The root
cause of that shared stall remains open. A separate deterministic test
blocked a log appender during a node exception. Before the fix the graph
classified the error as a timeout. Publishing the failure before logging
preserved the correct status. We also disabled routine operation-rule
messages by default and capped archived info and error logs at 4 GB and
1 GB respectively. Container stdout has separate retention.

A separate check of the persisted event payload found that the original HTTP
decoder ignored the SDK's `isLogin` field. The first hour still records that incorrect
flag. Its counts and the selected training features do not depend on the
flag. A second server using the corrected decoder wrote a separate 256-event
fixture and three control events through Kafka and Spark. HDFS preserved all
256 true values, the legacy `login=true`, the explicit false value and the
absent field's false default. Existing history is unchanged.

## Training and storage

All eight initial Airflow jobs completed. Two ran during preliminary
windows and six during the measured hour. With seed 42 and the same 256 labels,
all four LR jobs produced identical checkpoint and feature file digests. The four
FM jobs also matched one another. The two sets of digests are specific to this
fixture. The job times grew from 30.1 and 32.2 seconds to 87.3 and 91.3 seconds.
Measure file listing, Spark input and training times separately before choosing
a partition compaction policy.

The first audit included two preliminary windows, 12 measured windows,
two sets of training data and three login controls. HBase and HDFS agreed
on 134,915 events, 4,232 items and 480 users.
The analytics job counted 134,575 clicks. Per-scene checks found
9,600 distinct click IDs in each of the 14 workload scenes. The event
directory contained 7,882 files at the end of the run.

## Python GC control

Four independent four-minute [rank-only runs](rank-only.json) used eight clients
at a target of 200 scores/s, 100 candidates per request, three FM/LR cycles,
one-second delta polling, a 30-second full refresh and a generation-zero
threshold of 7,000. The pilot froze tracked objects immediately before model
startup in the middle two runs. It used the active Redis data, with a separate
worker on CPUs 48–59. No new scoring request was issued until the client's
previous request returned.

| Startup freeze | Scores | Generation 2 collections | Mean pause ms | HTTP P99 ms | Max ms | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|
| Off | 47,207 | 5 | 115.22 | 64.40 | 176.34 | 1,353 |
| On | 47,233 | 6 | 7.89 | 64.59 | 197.12 | 1,381 |
| On | 47,000 | 6 | 6.26 | 73.69 | 260.97 | 1,353 |
| Off | 46,837 | 6 | 122.03 | 79.32 | 212.27 | 1,338 |

The weighted mean generation 2 pause was 118.94 ms with freezing off and
7.07 ms with freezing on. The direct scoring P99 ranges overlapped and every
request finished below 300 ms. The experiment supports a pause reduction.
It cannot establish a corresponding improvement in recommendation P99.

The worker setting is `RANK_GC_FREEZE_STARTUP=true`. It is off by default.
The permanent generation in this Python 3.12 image already contained 375
objects on startup. The implementation extends it once before model loading.
The objects remain there for the life of the process. Watch
`openrec_rank_gc_frozen_objects`, GC pause histograms, missing ranks and RSS
together. Roll back by removing the option and restarting the worker.

## Fresh workers in a second Cluster

We repeated the scheduled workload four times, alternating the setting in
off/on/on/off order. Each window used a fresh rec-server and worker, 2,200
preheat requests, three FM/LR cycles and one Airflow LR job. The streaming
services and stores persisted across the four runs. The serving CPU set was
48–51, 53–59, 144–147 and 149–155. The deployed event decoder accepted
the SDK login field. Worker metrics showed 375 permanent-generation objects
with freezing off and 280,208 with it on.

| Run | Freeze | Mean gen 2 pause ms | Complete / attempts | Complete/s | P99 ms | HTTP 500 | Missing rank | Rank visibility P95 ms | Peak rank RSS MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Off | 142.841 | 42,289 / 42,297 | 140.94 | 115.3 | 8 | 0 | 3377 | 1,266 |
| 2 | On | 6.645 | 42,433 / 42,433 | 141.42 | 111.7 | 0 | 0 | 3500 | 1,310 |
| 3 | On | 7.659 | 42,514 / 42,514 | 141.69 | 115.0 | 0 | 0 | 3729 | 1,388 |
| 4 | Off | 136.638 | 42,842 / 42,851 | 142.79 | 112.5 | 0 | 9 | 3510 | 1,268 |

Both enabled runs passed, with **84,947 complete recommendations** and
no DAG failures. The two disabled runs recorded nine missing ranks and eight
HTTP 500 errors in 85,148 attempts. All eight HTTP 500s clustered in the
same second as the operation failures on the other Cluster. There is no
basis to attribute those eight to Python GC. The lower collection times
were repeatable, while P99 changed little and the enabled runs had higher
peak RSS. A five-minute test per worker cannot establish long-term memory
safety. Keep the option off by default.

[Window data](freeze) · [Validation across both settings](freeze.json) ·
[Independent history and training checks](freeze-audit.json)

## Logging and GC smoke test

The [five-minute run](final-check.json) used the second Cluster, another
fresh worker with startup freezing on, the logging fixes and another Airflow LR
job. All **42,673** requests returned 12 positively ranked items. The graph
reported 42,673 executions and no failed, timed-out or cancelled nodes.
Throughput was 142.22 complete lists/s, P99 was 112.35 ms and the maximum
was 278.93 ms. All 300 items and 9,600 clicks passed the visibility and
count checks. Peak rank RSS was 1,282 MiB. The weighted channel allocation
message count was zero and the structured graph traces stayed enabled.

Across the four control windows, the training seed and this smoke test, the
second Cluster produced 48,256 events, 1,516 items and 176 users. HBase
and the independent Spark scan agreed. The scan found 9,600 distinct
logged-in click IDs in each of the five writer scenes. It included users
registered in the previous UTC partition.

## Board refactor verification

A subsequent build moved live New writes into data-processor. We replaced
the Spark driver on its existing checkpoint and deployed fresh Standalone
and Cluster servers, consoles and Web demo backends. Both modes read the
same isolated stores so differences in live reads were observable. Only
Cluster received a Kafka configuration. The rank worker kept the second
hour's settings.

The first startup uncovered an Elasticsearch Java client parsing error in
the New query. Using the object form of `_source.includes` fixed both
profiles. The regression test deserializes the first and subsequent page
requests with the same client.

Both profiles passed 18 selected API and Chromium tests each, covering
entity writes, recommendation routes, Web tabs and console navigation.
With eight clients each profile also returned 2,400 complete timed lists
after 1,000 valid warmups. No node failures, cancellations or timeouts were
recorded during these short timed samples.

The real `openrec_daily_recall` Airflow DAG ran with Hot and New enabled,
publishing 7,848 and 7,895 documents respectively. Airflow verified the
aliases. The test driver checked live serving independently with the DAG's
built-in online probe disabled.

- A Standalone push updated the entity in Redis and left the New board
  unchanged. The Standalone reader ignored the live index even though
  both modes used the same Elasticsearch instance.
- The Cluster preview served both eligible inserts after a 2.15 second wait.
  It excluded disabled, expired and future items. During publication all
  228 polls returned the expected two IDs in order, including when the
  active alias changed. Standalone then saw the same pair in its snapshot.
- A scene change and deletion hid both original entries in Cluster.
  Rolling back and reactivating the published index preserved the move,
  deletion and subsequent insert. Disabling that insert removed it from
  the live result. Standalone continued to follow the selected snapshot.
  Polling delays are observations from individual mutations.

The console passed both Elasticsearch integration tests and a further
12 recall API and browser tests. A separate ID-only deletion check verified
the Redis cleanup, New board removal and HDFS user and item tombstones.
The local driver used the isolated ports and container IDs in place of the
distribution's fixed endpoints. These were selected tests on a shared
fixture. They do not cover the entire release suite or Flink deployment.

[Board and release checks](board-check.json) · [Five-minute traffic](board-live.json)

### Ranking under background work

The first five-minute test during the refactored publication cycle **failed**.
Of 54,209 recommendations, 54,205 had all 12 ranking scores. Four reached
the 300 ms rank deadline. We matched all 54,209 graph traces to the load
window. Three timeouts fell inside estimated full feature refreshes. One
fell inside a model load.

| Request timing | Traces | Rank execution P99 ms | Rank timeouts |
|---|---:|---:|---:|
| Inside a full feature refresh | 3,246 | 217 | 3 |
| Inside a model load | 4,217 | 202 | 1 |
| Away from both | 41,575 | 45 | 0 |
| Near a boundary or spanning intervals | 5,171 | 108 | 0 |

The [timing breakdown](board-refresh.json) uses graph completion times
and durations, with nearest-rank percentiles. The observer polled rank
metrics every 0.5 seconds and inferred refresh starts from successive
changes to the cumulative refresh duration. The worker logged model load
durations. We excluded 750 ms at each refresh boundary and 50 ms at each
load boundary from the interior groups. Requests more than 750 ms away
from both kinds of work formed the comparison group. The timing supports
contention during snapshot construction. It does not identify a single
function responsible for a timeout.

The first run also failed strict LR score equality. Browser exposures
had reached two of the original probe items just before the run. Both
held rolling event buckets. Their recency and five-minute exposure
counts can change during a feature rebuild, even with a fixed request
timestamp. In a [separate LR–FM–LR check](board-probes.json), both items
changed scores while three items without retained buckets recovered their
original scores exactly. The benchmark now checks for retained buckets
before and after measurement. The original failure remains in the report.

### Python thread scheduling experiment

Two isolated CPU ranking workers ran concurrently against the same Redis.
We swapped the Python switch interval between CPU sets for the second
round and used new processes each time. Each 68-second run used eight
clients targeting a combined 200 requests/s, 100 candidates per request,
a 14-second refresh setting, startup freezing and one FM/LR cycle. Each
client waited for a response before sending its next request.

| Round | CPUs | Switch interval ms | Requests | P95 ms | P99 ms | Max ms |
|---|---|---:|---:|---:|---:|---:|
| 1 | 48–59 | 5 | 12,838 | 38.43 | 115.60 | 202.03 |
| 1 | 72–83 | 1 | 13,580 | 16.53 | 27.28 | 71.51 |
| 2 | 48–59 | 1 | 13,587 | 16.76 | 28.21 | 74.07 |
| 2 | 72–83 | 5 | 12,833 | 36.60 | 114.93 | 205.65 |

Shortening the interval reduced high-percentile latency on both CPU sets.
The runs still used the original probes with rolling features. All four
failed LR score equality. Their [measurements](thread-switch.json) describe
HTTP latency only. The worker option `RANK_THREAD_SWITCH_MS` defaults to
zero, leaving CPython's interval unchanged. The test deployment used
`RANK_THREAD_SWITCH_MS=1` for the following end-to-end check. Set it on
rank-engine before launch and verify `openrec_rank_thread_switch_seconds`
reports 0.001.

### Repeat during Hot and New publication

Both five-minute checks used eight clients, a 300 ms rank deadline, three
FM/LR cycles, one new item and 32 clicks per second. Airflow republished
Hot and New during each run. Both used the same Spark stream and the
optional startup GC freeze. The second run used a fresh ranking process
and three fixed items without live buckets, selected before the run with
`--probe-items item_2 item_4 item_77`.

| Python switch interval | Complete / attempts | Complete/s | HTTP P99 ms | New visibility P95 ms | Rank visibility P95 ms |
|---|---:|---:|---:|---:|---:|
| 5 ms | 54,205 / 54,209 | 180.67 | 165.87 | 2,766 | 6,820 |
| 1 ms | 57,454 / 57,454 | 191.50 | 85.16 | 2,594 | 6,968 |

All 57,454 requests in the repeat returned full ranked lists
without graph failures, cancellations or timeouts. All three rollbacks
restored the original LR probe values. All 300 new items and 9,600
clicks passed the visibility and final count checks. Rank execution P99
was 69 ms during estimated feature refreshes,
72 ms during model loads and 37 ms away from both.
The board publication, rollback and reactivation checks passed again,
with 220 polls through the New alias change.

The runs used different published snapshots. The first started with the
bootstrap tables. After that run, the isolated event history contained
no Hot clicks for `scene_0`. The second started with the first daily
release and included an explicit click for a new test item in that scene.
The two snapshots therefore supplied different candidate sets. Use the
direct worker crossover to compare thread settings. These short checks
cannot establish a sustained improvement for the default deployment.
The new build still needs the full version sweeps and an hour-long repeat.

[Repeat measurements](board-tuned.json) · [DAG and rollback](board-tuned-check.json) ·
[Timing breakdown](board-tuned-refresh.json)

A final [35-second CLI smoke test](board-steady.json) with the new
probe checks returned 7,309 complete ranked lists and verified 35 items
and 1,120 clicks. It used the same worker without model changes.

## Deployment and scope

- The test used a private Docker network, disposable stores and a shared Linux
  host. One Kafka 3.7.1 broker had two partitions per business topic. Spark
  4.0.4 ran on a standalone master and two workers with two two-core streaming
  executors. The processor wrote live projections, Hive external-table data on
  HDFS with two data nodes and HBase with two region servers. Airflow scheduled
  the real training DAG and the algorithm runner submitted Spark work. The
  stream used the Spark implementation. Broker failover, Flink and automatic
  deployment of newly trained models are outside the test.
- Both hours used one CPU LR/FM ranking worker, Elasticsearch 8.5, Redis 7.2
  and Java 21 rec-server on CPUs 0–23. Kafka used 24–31, the client 92–95.
  Rec-server used 32 blocking threads, a 1–3 GiB heap and a 40 ms GC target.
  Rank used `RANK_GC_THRESHOLD=7000`, one-second delta polling and 30-second
  background refreshes. Only the second hour enabled startup freezing. The 30-second interval
  stresses reconciliation more frequently than the 300-second default.
- For each hour the client sent 2,200 preheat requests, then ran 12 five-minute windows
  without restarting the services. Setup and drain between windows add short
  traffic gaps. Eight clients requested 12 items each from the default
  `scene_0` DAG. The writer used fresh identities and a new scene per window.
  The model probe used a fixed request timestamp within a window. Every cycle
  activated FM and then restored LR. Each rollback had to recover the original
  LR probe scores. All candidate scores in the recommendation response had to
  be positive for these sigmoid models.
- The [version sweeps](../README.md), rank-only controls and part of the
  second Cluster trial shared the host during the first hour. The latter used another network,
  Kafka, Spark, HDFS, Hive, HBase, Airflow and separate online stores.
  The two clusters had different CPU allocations. Compare freeze settings
  within the second cluster. Short, sequential runs cannot prove an SLO.
- RSS is sampled process memory in MiB. It includes native allocations and
  does not measure Python heap occupancy. Window P99s include failed attempts.
  Percentiles across windows are reported individually or as a worst window,
  never as a pooled percentile.

## Reproduction

Use an **isolated, disposable Cluster** with the test data and both item LR
and FM bundles. The drivers insert data and replace the active item model. Do not
point them at shared services. Before launching the services, export the settings
for the second hour. The delta interval applies to the stream writer and rank-engine.

```bash
export FEATURE_DELTA_SECONDS=1 FEATURE_REFRESH_SECONDS=30
export RANK_GC_THRESHOLD=7000 RANK_GC_FREEZE_STARTUP=true
export SERVER_BLOCKING_THREADS=32
```

Check the effective configuration and confirm a large increase in
`openrec_rank_gc_frozen_objects` compared with a fresh worker started with
`RANK_GC_FREEZE_STARTUP=false`. Use Python with the Redis client installed. Export
`SERVING_GRAPH_TOKEN` from the test deployment and set the local endpoint variables
below. The host must be able to read the rank worker's `/proc` entry for RSS sampling.
Wait for the default item route to be ready and warm it before measuring.

```bash
set -euo pipefail
OUT=$(mktemp -d)
python3 benchmark/cluster_training.py --disposable-cluster \
  --server "$SERVER" --redis-port "$REDIS_PORT" > "$OUT/training.json"

for n in $(seq -w 1 12); do
  python3 benchmark/cluster_refresh.py --disposable-cluster --case scheduled \
    --server "$SERVER" --rank "$RANK" --redis-port "$REDIS_PORT" \
    --item-root "$ITEM_ROOT" --seconds 300 --cycles 3 --clients 8 --clicks 32 \
    --pid "rank=$RANK_PID" > "$OUT/w$n.json"
done
python3 benchmark/cluster_endurance.py "$OUT"/w*.json
```

The item root is the path **inside rank-engine** containing the LR and FM directories.
Every window uses its own request prefix and writer scene. The reader workload uses
the same fixture and default item DAG throughout. The writer submits one new item and
one batch of 32 clicks per second. The visibility probes check the new-items endpoint,
a nonzero rank score and a complete item click count. A separate final check requires
exact per-user and per-item counts. The checker exits nonzero if a window fails,
including when a recommendation returns HTTP 200 with missing ranking scores or a
node times out without shortening the list. Keep the individual files on failure.

The offline workload requires the Spark history writer, Hive tables, Airflow and the
algorithm runner. The training script emits two DAG configurations for a separate
scene. It creates 16 users and 16 items, then sends 86 clicks and 170 exposures.
Wait for the event partition to contain those rows. From a shell with access to the
test Airflow CLI and the training configuration, submit a fresh revision near the
start of every second window. Alternate LR and FM. For example, to run LR in
window two, with an unused revision in the selected scene, use

```bash
conf=$(python3 -c 'import json, sys
d = json.load(open(sys.argv[1]))["lr"]
print(json.dumps(dict(d, revision="r003")))' "$OUT/training.json")
airflow dags trigger --conf "$conf" openrec_rank_model
```

Verify each DAG run reaches success, inspect its manifest and check the model
and feature digests. Do not deploy these diagnostic models. The test uses
`min_auc=0` to exercise training and artifact creation. It provides no evidence
about recommendation quality. The online switches use the bootstrap models.

After the final drain, compare the counts from each sink.
[`cluster_offline.py`](../../../cluster_offline.py) can run analytics and hot recall
against the HDFS directory using `--seconds 0`. Compare HBase row counts only
after accounting for the training seed and any other test scenes.

User registration times in the training fixture predate the benchmark.
The UTC partition can be a day earlier. The following read-only audit scans all
partitions under an isolated, insert-only benchmark root. For each selected scene
it checks unique event IDs, `isLogin`, one click per user and item pair, the
existence of every user and the presence of each item in the expected scene.
The window files must be available to the submitting process. Keep the root
separate from production data.

```bash
spark-submit --master "$SPARK_MASTER" benchmark/cluster_history.py \
  --root hdfs://namenode:8020/openrec/hive "$OUT"/w*.json
```
