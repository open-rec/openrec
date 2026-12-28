# EB-NeRD small · six hourly windows · v0.2.3-dev

**LambdaRank led on relevance. Binary reached 25 more articles.**
Choose the freshness-aware LambdaRank configuration when clicks among the
first ten matter most. Test Binary when article reach takes priority.
Both configurations exceeded Standalone coverage. Neither improved
category diversity over Standalone on this cohort.

| Complete graph | Recall@10 | HitRate@10 | NDCG@10 | MRR@10 | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|---:|
| Standalone | 26.43% | 42.21% | 0.1327 | 0.1083 | 42.09% | 91.87% |
| Cluster Binary | 35.87% | 53.59% | 0.2293 | 0.2392 | **48.15%** | 91.61% |
| Cluster LambdaRank | **39.25%** | **57.62%** | **0.2518** | **0.2553** | 45.34% | 91.75% |

The table uses the second ES run. All 1,713 responses were complete and
all traced nodes succeeded. New node p99 including queue time was 17 ms
for Standalone and 15 ms across both Cluster objectives. Of the requests
that succeeded on both ES runs, both Cluster variants matched in order
on all 1,141 pairs. Standalone matched on 568 of 570 pairs.

LambdaRank gained 12.82 percentage points of Recall over Standalone and
3.38 points over Binary. Paired user bootstrap 95% intervals were
[8.29, 17.45] and [0.43, 6.22] points respectively. Each of 2,000 draws
keeps all observations per sampled user together. The JSON computes
control minus reference. These within-day comparisons are exploratory.

[Hourly metrics and paired intervals](es-summary.json) · [First pass](es-first.json) ·
[Load and visibility measurements](es-load.json) · [Retired Redis prototype](redis-prototype.md)

## What the comparison measures

All rows use the complete For you graph behind `POST /api/recommend`.
The two modes share a fixed offline catalog, the same Elasticsearch New
updates and the same Redis event projections. Standalone skips the remote
ranker. Cluster scores candidates with 33-column LightGBM models, including
four freshness features. Keep the graph, feature selection, cutoff and
candidate universe fixed when comparing Binary and LambdaRank.
The New preview is checked for membership separately from the For you scores.

The initial clock is 2023-05-24 12:00 UTC. Start with 1,024 readers, 850
articles and 109,612 logged events. Before each decision, apply only articles
published more than five minutes earlier and feedback already visible for
those articles. Flink applied 41 more articles and 10,029 more events by
17:00. The active offline alias was frozen. Each profile saw 571 requests
from 433 users, with 1,169 positive user-hour-article triples. Only 1,019
were available at decision time. Unavailable positives count as misses.
Coverage divides distinct returned items by the final catalog of 891.
Diversity measures the fraction of pairs from different categories.

The first ES run included one Standalone empty response during simultaneous
recall timeouts near startup and one Binary HTTP 500 after a rank timeout.
They count as misses. We then limited the ES query to relevant articles and
overrides and fixed pagination when stale offline hits fill a page. The
second run started from empty stores. The feature checks blocked a premature
startup until Flink finished replaying history. No scored responses were
discarded. A separate alias switch and rollback test covered scene changes,
ID-only deletes, future and expired publications, disabled items and a
full page of masked results. Both profiles retained the 41 new articles
during the switch and returned 891 unique articles after rollback.

This is a diagnostic with one day of impressions. The bootstrap AUCs of
0.5961 for LR, 0.5929 for FM and 0.5949 for LightGBM fall below the regular
0.70 gate. Only the isolated study set the bootstrap minimum to zero.
The freshness models use sampled negatives. Their AUC measures a different
task. Results support a configuration choice for this window. They do not
establish a public leaderboard result or justify a release gate change.

## Visibility and scoring

The [follow-up with paired inserts and concurrent updates](delta.md)
measures both the first nonzero score and the first score reflecting a click.
It also investigates the long pauses in the original load test below.


Using a live clock, submit an article and then a click via the Cluster
push APIs. Check the Redis entity and feature, poll the Elasticsearch-backed
New preview, then poll `/model/score/static` with a known reader and this
article. Use an isolated scene, with roughly 80 ms between polls. Times
are measured from the start of the item request and include polling.

| First observed milestone | Min ms | Median ms | Max ms |
|---|---:|---:|---:|
| Kafka item acknowledgement | 107 | 108 | 566 |
| Redis item click feature | 303 | 308 | 788 |
| New preview | 316 | 668 | 1,437 |
| First nonzero model score | 2,096 | 2,682 | 3,319 |

For these eight sequential probes the ordinary refresh interval was 300 s
and the opt-in missing-item interval was 2 s. The first score was zero
in all eight cases. Subsequent requests observed the refreshed snapshot.
Eight successful background refreshes averaged 709 ms each. This is a
small catalog. A full refresh scans Redis and rebuilds feature vectors.
Measure that cost before enabling early refresh on a larger catalog.

For a known article with early refresh disabled and a 3 s ordinary interval,
one click was visible in Redis after 186 ms. Its score changed from 0.59315
to 0.61114 after 2,722 ms. A separate Standalone insert reached the New
preview in 851 ms. These individual observations are smoke tests.

## Concurrent serving and ingestion

The following Cluster sweep used the optional `news-guard` policy and
the final-hour LambdaRank model. It kept the 1,000 ms request deadline.
It allowed 50 ms for user features, 50 ms for diversification and 150 ms
for New, including queue time. Generate it with
`python3 -m evaluation.strategies.policies news-guard --output "$work/news-guard.json"`.
The graph version recorded on this host was `news-guard-v2`. The 116
Standalone and 116 LambdaRank checks matched the original final-hour
lists in order. These budgets are experimental. The six-hour table
uses the original `news` graph.

| Clients | Valid QPS | p50 ms | p95 ms | p99 ms | Valid of 2,400 |
|---:|---:|---:|---:|---:|---:|
| 4 | 208.0 | 16.6 | 21.3 | 25.1 | 2396 |
| 8 | 359.8 | 22.3 | 29.6 | 32.3 | 2400 |
| 16 | 427.8 | 36.1 | 53.4 | 84.6 | 2400 |
| 32 | 431.9 | 69.6 | 117.9 | 200.4 | 2400 |
| 64 | 454.3 | 126.4 | 224.2 | 295.7 | 2400 |
| 96 | 476.0 | 190.8 | 299.7 | 342.8 | 2400 |
| 128 | 471.1 | 257.9 | 391.0 | 406.2 | 2400 |

Throughput approached a plateau between 64 and 128 clients. At 16 clients
the service produced 90% of the peak valid QPS with a much lower p99.
Start a longer capacity study at 8 and 16 clients if tail latency matters.
The observed maximum is a short-run result on this host.

At four clients, four concurrent requests returned HTTP 500. They finished
together after 1,317–1,320 ms with the rank node timed out and the remaining
nodes cancelled. The two application logs both had a gap of about 1.3 s.
Neither container restarted or reported an OOM kill. Rank-engine recorded
three requests above one second across the lifetime of this instance.
These aggregate counters cannot isolate the cause of the pause. The p99
alone misses this burst. Do not infer a reliability guarantee.

The first short sweep peaked at 417 valid QPS with 32 clients. The longer
`news` sweep peaked at 492 with 64 clients. In the latter, one operation
node spent its entire 20 ms budget queued, causing one HTTP 500. Raising
only that budget to 50 ms yielded two missing rank scores after user-feature
timeouts and one New timeout. The final sweep had no timeouts in those
three nodes. It still had the rank incident described above. The sweeps
ran sequentially and varied in warmup and ingestion history. They do not
establish a throughput gain from changing node timeouts.

The load client used six separate logical CPUs. All services shared 22
logical CPUs. Each level repeated the last 116 cases in order with 75 warmup
calls and 2,400 measured requests, except for the first short sweep with
1,200. Each valid response required ten distinct items and finite rank scores.
In parallel, Kafka received about 100 events and one article per second
in an unrelated scene. Flink updated Redis and Elasticsearch. A Spark
4.0.4 job repeatedly aggregated the event topic on two local threads.
The load JSON includes per-level projected events and completed Spark batches
including warmup, plus trace counts including final-hour checks. The ranking
snapshot was frozen. This exercise used local history files, without a full
Hive, HBase, Airflow or distributed training workload.

## Reproduction

Run from the distribution root with sibling source checkouts and disposable
services. Follow [public data setup and model training](../../../README.md#cluster-strategy-replays).
Use matching catalog v19 copies. Keep generated JSONL, per-user predictions
and model files private.

```bash
raw=../experiments/data/raw/ebnerd_small
work=evaluation/.runtime/news
./evaluation/run.sh public ebnerd --raw "$raw" --output "$work"
python3 -m evaluation.news prepare --raw "$raw" --split "$work/split" --output "$work/hours"
export OPENREC_REPLAY_EPOCH_SECONDS=1684929600
python3 -m tool.build_default_artifacts --data "$work/split/train" --model-root "$work/bundle" --min-auc 0
python3 -m tool.train_replay_rank --data "$work/split/train" --parent "$work/bundle" --output "$work/fresh" --horizon 21600 --freshness
python3 -m evaluation.strategies.policies news --output "$work/news.json"
```

Initialize Redis and Elasticsearch from the training split and bootstrap
bundle. Use an isolated Kafka broker with one partition per topic and
Flink parallelism two. Pass the Elasticsearch driver credentials described
in the [processor guide](https://github.com/open-rec/data-processor#build-and-run).
Enable `replay.event-time-snapshots=true` and configure a checkpoint directory.
Send the history JSONL to the event topic once. At steps 0 through 5 send
the nonempty item and event batches to their respective topics. Freeze
writes, then run the following check before starting rank-engine.

```bash
stage="$work/hours/$step"
python3 -m evaluation.news wait --stage "$stage" --redis-port "$redis_port"
export OPENREC_REPLAY_EPOCH_SECONDS="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["epoch"])' "$stage/stage.json")"
```

Restart both profiles and rank-engine at that clock with fake exposures
disabled. Set `OPENREC_REPLAY_STREAM_SNAPSHOTS=true` and
`FEATURE_REFRESH_SECONDS=0` on rank-engine. Publish the `news` graph under
the same version name to both profiles. Wait for readiness. Use the
[activation APIs](../../../README.md#cluster-strategy-replays) to load each
objective before evaluating it. Use a separate output for each hour.

```bash
python3 -m evaluation.news evaluate --mode standalone --stage "$stage" \
  --server "$standalone" --output "$stage/standalone.json"
# Run once per active objective, with objective set to lambdarank or binary.
python3 -m evaluation.news evaluate --mode cluster --stage "$stage" --server "$server" \
  --rank-server "$rank_server" --model-root "$work/fresh/$objective" \
  --output "$stage/$objective.json"
```

After all six hours, aggregate the private results. The optional Spark
load runs against the same isolated Kafka topic during a separate sweep.

```bash
python3 -m evaluation.news.report --root "$work/hours" --reference lambdarank \
  --variants standalone lambdarank binary --output "$work/es-summary.json"
spark-submit --master 'local[2]' --conf spark.sql.shuffle.partitions=4 evaluation/news/spark.py \
  --bootstrap kafka:9092 --seconds 150
```
