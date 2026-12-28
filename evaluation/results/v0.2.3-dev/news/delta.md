# EB-NeRD · live feature refresh and DAG deadlines · v0.2.3-dev

**Start with a one-second incremental poll for a news trial.** The median
time from pushing a new article to observing its clicked score fell from
1,779 to 838 ms. A 250 ms interval cut another 210 ms. At 16 concurrent
clients the one-second configuration served 468 valid requests/s with
78 ms p99. The faster poll served 390 requests/s with 96 ms p99.
These are short runs on a shared host. Both the refresh interval and the
`news-live` graph are opt-in.

[Measurements, model hashes and graph checksums](delta.json) ·
[Six-hour recommendation quality and previous load test](README.md)

## How soon is a new article usable?

Three CPU rankers observed the **same 24 articles** from one Cluster push API
and one Flink job. Each insert was followed by a click. Check the Elasticsearch
New preview every 80 ms. Once visible, poll the three static scoring endpoints
in parallel for the same reader and fixed request time. All times include polling
and start with the item push. The median New visibility time was 625.5 ms.

| Refresh | Initially zero | Initially at clicked score | First nonzero p50 | Clicked p50 | Clicked p95 |
|---|---:|---:|---:|---:|---:|
| Full rebuild on miss, 1 s minimum | 24/24 | 0/24 | 1,779 ms | 1,779 ms | 1,874 ms |
| Incremental, 1 s | 14/24 | 5/24 | 793.5 ms | 838 ms | 1,230 ms |
| Incremental, 250 ms | 2/24 | 17/24 | 628.5 ms | 628.5 ms | 1,047 ms |

The remaining initial responses had a valid base score of 0.59315.
All 72 observations converged to 0.61114, the independently checked
post-click score for this fixture. The full-refresh ranker made 24
background rebuilds averaging 752 ms. Each ranker kept a 300 s ordinary
refresh interval. The full-refresh control waits for a miss and throttles
rebuilds. The other two check for changes without waiting for a request.
The one-second settings have different scheduling semantics.

An earlier pass timed only the first nonzero score. Its medians were
1,775.5, 914 and 671.5 ms respectively. Seven articles in the fastest group
first received the base score. This prompted the second pass above.
The two passes are separate. ES refresh timing, background activity and
poll phase influence small samples.

In separate known-item probes, a click changed the score after 1,016 ms
and a delete returned zero after 1,006 ms at a one-second interval.
At 250 ms the respective times were 200 and 268 ms. The Spark Structured
Streaming writer independently reproduced insertion, click and deletion
with the same scores. In an isolated Redis fault test, trimming the stream
to a single newer entry forced both rank targets to reload once. The item
catalog retained all 1,418 candidates. A subsequent click and deletion took
292 and 188 ms. These individual probes are functional checks.

## Service capacity with ongoing updates

The optional `news-live` policy changes three budgets from 50 to 100 ms
relative to `news-guard`. They cover user triggers, filtering and the
blacklist, including time queued. The rank budget remains 300 ms and
the request deadline remains 1,000 ms. Retrieval, scoring and diversity
settings are unchanged.

| Clients | 1 s valid QPS | 1 s p99 ms | 250 ms valid QPS | 250 ms p99 ms |
|---:|---:|---:|---:|---:|
| 4 | 239.6 | 38.4 | 230.8 | 42.9 |
| 8 | 396.2 | 50.7 | 352.3 | 58.6 |
| 16 | 468.3 | 78.3 | 389.8 | 95.9 |
| 32 | 490.7 | 139.7 | 411.1 | 148.5 |
| 64 | 506.1 | 217.9 | 427.5 | 239.3 |
| 96 | 503.1 | 316.3 | 421.0 | 420.4 |
| 128 | 516.7 | 347.2 | 406.2 | 400.7 |

Both sweeps completed all 16,800 measured requests each. Each also had
525 warmups and 21 preflight requests. All nodes succeeded in the 34,692
evaluation traces. Flink projected all 5,010 and 5,740 events respectively.
The item target published 45 and 141 incremental batches. Time spent
inside its polling passes totaled 3.4 and 8.3 seconds, including idle
checks. No stream reader errors were recorded. The one-second run reached
91% of its highest observed QPS at 16 clients. Test 8–16 clients first
when response time matters. Test 250 ms only if earlier click visibility
justifies the extra work.

The load client cycled the 116 final-window cases through the complete
For you API with K = 10. Valid requests returned ten unique candidates
with finite ranking scores. Each level used 75 warmups and 2,400 measured
requests in a closed loop. Kafka received about 100 events and one new
article per second in a separate scene. Flink updated Redis and ES.
A concurrent local Spark job read Kafka and aggregated item counts.
The client used six logical CPUs. Service containers shared 22. The
live-clock runs seeded 64 additional users and 32 items per sweep for
real feature updates. They reused the growing stores, with a restart of
the serving pair for each final sweep. Host load and catalog size varied.
These measurements cannot isolate a causal throughput difference or
establish sustained capacity. They exclude HBase and the full Airflow
training schedule.

## What failed during diagnosis?

All six sweeps below use request-local deadlines. The first retained the
previous request and node logging and Python GC defaults. Subsequent runs
suppressed repeated payload and node logs and set `RANK_GC_THRESHOLD=7000`.
The fixed-clock runs froze the scorer. They test the final window after
ingesting six hours. Only the live-clock runs consumed stream updates.

| JSON run | Clock and policy | Peak valid QPS | Warmup failures | Measured failures | Traces with any failed or timed-out node |
|---|---|---:|---:|---:|---:|
| fixed | Frozen, news-guard | 484.2 | 0 | 6 | 15 |
| fixed-tuned | Frozen, news-guard | 505.1 | 37 | 0 | 38 |
| live | Live 1 s, news-guard | 529.6 | 0 | 0 | 8 |
| rapid | Live 250 ms, news-guard | 459.5 | 69 | 1 | 70 |
| steady | Live 1 s, news-live | 516.7 | 0 | 0 | 0 |
| brisk | Live 250 ms, news-live | 427.5 | 0 | 0 | 0 |

The trace column includes preflight or relevance checks, warmups and
measurements. A recall branch can fail while a full ranked list is still
returned. Both failed warmups occurred at 64 clients. The harness retained
the error and measured the level with a fresh client pool and no further
warmup. Each measured failure was HTTP 500.

- In the first sweep six failures at 16 clients overlapped a 291.6 ms
  JVM safepoint. Generation 2 Python collections across the two frozen
  processes fell from ten totaling 1.156 s to two totaling 0.266 s.
  The second sweep still had a 139.4 ms JVM safepoint while warming up.
  Most of that interval was spent reaching the safepoint.
- The live one-second run had eight New timeouts. The 250 ms run had
  44 blacklist, 26 filter and 24 trigger timeouts with overlap and
  downstream failures. One measured blacklist request spent 40 of
  its 50 ms queued. These observations motivated the three budget changes.
- A blocking cleanup test reproduced interference between independent
  graphs. A request with a 40 ms deadline waited over a second behind
  another request's cleanup. The regression test passes with request-local
  waits and asynchronous task interruption. The earlier 1.3 s incident
  did not recur in these traces. Its original cause remains unconfirmed.

The frozen LambdaRank checks returned 116/116 and 115/116 complete lists.
The 115 shared lists matched exactly in order. The second check included
a 364 ms scoring call that missed its 300 ms budget. Counting the fallback
as a miss gives Recall@10 of 36.28% compared with 37.14% for the first
check. These diagnostics leave the original six-hour quality table intact.
The original bootstrap gate exception remains confined to this study.

## Reproduce on an isolated deployment

Use the [hourly setup](README.md) and the same LambdaRank artifact. For the
live trial remove the fixed replay clock from both services and use live
event time on the streaming job. Enable `FEATURE_DELTA_SECONDS=1` on the
writer. Use a single Redis instance that permits Lua access to both the
entity and stream keys. Keep the same model paths and contents on all
three rankers. Set the control's `FEATURE_MISS_REFRESH_SECONDS=1` and
leave its delta interval at zero. Set the other two delta intervals to
`1` and `0.25` with early full refresh disabled. The following probe
**writes synthetic articles and clicks** to a unique scene. Use disposable
stores. The expected score applies only to this model and fixture.

```bash
python3 -m evaluation.news.visibility --server "$server" \
  --rank full "$control" --rank delta "$one_second" --rank rapid "$quarter_second" \
  --samples 24 --expected-score 0.6111443266892458 --output "$work/paired.json"
python3 -m evaluation.strategies.policies news-live --output "$work/news-live.json"
```

For the load test, activate that graph and direct rec-server to a single
ranker per sweep. Use `evaluation.serving.pressure.measure` with the final cases
repeated and truncated to 2,400 at each concurrency above. Keep fake
exposures off. The JVM used G1 with a 1 GiB initial heap, 3 GiB maximum
and a 40 ms pause target. Capture GC and safepoint logs together with
graph traces and rank-engine metrics. Check memory headroom before
raising the Python GC threshold. These runs predate the
[large-catalog refresh optimization](../../../../benchmark/results/v0.2.3-dev/feature-refresh/README.md).
The new implementation shares unchanged rows and still requires periodic
full reconciliation.
