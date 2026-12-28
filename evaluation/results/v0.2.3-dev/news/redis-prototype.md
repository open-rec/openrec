# Historical EB-NeRD experiment with a Redis supplement

This early v0.2.3 development experiment used a retired Redis reader.
The current [Elasticsearch replay](README.md) uses the same time windows.
The historical measurements below include their original controls and failures.
The current graph has no Redis supplement switch.

**Refresh the article pool before tuning rank weights.** With LambdaRank held
fixed, adding Redis articles increased Recall@10 from 17.25% to 36.56%.
Adding four freshness features then brought it to 39.16%. For catalog reach,
the same graph with Binary returned 429 distinct articles versus LambdaRank's
404. For slower-changing video catalogs see the
[KuaiRand windows](../strategies/README.md). Wide retrieval with LambdaRank
worked well on average there, though Binary led in one window.

[Hourly metrics, model digests and paired intervals](summary.json) ·
[Feature checks, retries and load measurements](pressure.json)

## For you · item API

The experiment used the complete recommendation graph behind
`POST /api/recommend`. The independent Web Demo Hot and New tabs still query
their active Elasticsearch tables. Both profiles were given the same Redis
projection, Elasticsearch snapshot and graph budgets. Standalone bypasses
ranking. Cluster calls rank-engine. This controls for data availability and
does not measure the two profiles' different write latencies.

| Profile and objective | Redis supplement | Freshness features | Recall@10 | HitRate@10 | NDCG@10 | Coverage | Diversity |
|---|---|---|---:|---:|---:|---:|---:|
| Standalone | off | — | 12.99% | 21.89% | 0.0671 | 31.99% | 91.29% |
| Cluster Binary | off | off | 16.39% | 26.97% | 0.1052 | 43.43% | 92.03% |
| Cluster LambdaRank | off | off | 17.25% | 28.55% | 0.1090 | 44.11% | 92.06% |
| Standalone | on | — | 26.43% | 42.21% | 0.1327 | 42.09% | 91.87% |
| Cluster Binary | on | off | 34.92% | 52.36% | 0.2249 | 45.01% | 91.48% |
| Cluster LambdaRank | on | off | 36.56% | 55.34% | 0.2386 | 46.58% | 91.69% |
| Cluster Binary | on | on | 35.87% | 53.59% | 0.2293 | **48.15%** | 91.61% |
| Cluster LambdaRank | on | on | **39.16%** | **57.44%** | **0.2514** | 45.34% | 91.59% |

The final row gained 12.73 percentage points of Recall and 3.25 points of
coverage over Standalone with the same supplement. Category diversity fell
by 0.29 points. Against Binary with freshness the advantage in Recall was
3.29 points at a cost of 2.81 points of coverage. Prefer Binary when exposing
more articles matters and measure both objectives again on a later week.

Paired 95% intervals for LambdaRank with freshness minus each control use
2,000 bootstrap samples of users with seed 42. Keep all hours of one user
together. Recall differences versus live Standalone, live LambdaRank without
freshness and live Binary with freshness were [8.19, 17.37], [0.71, 4.72] and
[0.36, 6.07] percentage points. These are exploratory comparisons within
one day, without multiple-comparison adjustment. The JSON uses the opposite
sign, each variant minus the reference.

## Time and denominator

* Begin at May 24, 2023 12:00 UTC with 1,024 users selected on prior history,
  850 articles and 109,612 events. Make one decision per eligible user at
  the start of each of six hourly intervals. The cases per hour were 100,
  82, 93, 91, 89 and 116. A user may occur in more than one interval.
* Simulate five minutes of ingestion delay for new articles. Publish only
  records strictly before a decision. Replay prior logged exposures and
  clicks when the article is available. Use the logged impression time as
  feedback time. Hold the original Elasticsearch indexes fixed. The live
  projection added 41 articles and 10,029 events by the last decision.
  This assumption tests a slow index refresh and can favor live retrieval.
* Exclude the warmup user and previously exposed articles. Keep all remaining
  clicked articles in the next hour as targets. Of 1,169 user-hour-article
  positives, 1,019 were available at the decision. A total of 433 users
  contributed 571 requests per variant. Recall is the mean of per-request
  fractions. The final row hit 437 positives. Its available-only Recall was
  45.91% across 519 requests. Coverage divides distinct returned IDs by the
  union of 891 available articles. Diversity counts different-category pairs.
* Real data-processor Flink projections were checked against cumulative
  user and article event counts at every step. At the first clock LR, FM
  and LightGBM vectors matched offline recomputation. At the final clock
  all 1,024 user vectors and one 891-candidate, 33-column inference matrix
  matched the offline reconstruction exactly.
* Two incomplete trials are preserved in the pressure file. At 15:00 a
  Standalone ItemCF and combine timeout produced one HTTP 500. Repeat all
  variants at that clock. At 17:00 one Binary request lost its rank scores.
  Repeat that variant at the same clock. In the retained results one final
  LambdaRank request returned HTTP 500 following a rank timeout and scores
  zero. The faster implementation later returned 116 complete lists for
  that hour and reproduced the 115 jointly successful lists in order.
  The table retains the earlier LambdaRank failure.

### Limits on interpretation

The original bootstrap item models scored 0.5961 (LR), 0.5929 (FM) and
0.5949 (LightGBM) against the usual 0.70 AUC gate. This isolated study used
an explicit zero minimum. The default release threshold remains unchanged.
The challengers train on unseen catalog samples with up to 96 negatives
per group. Their validation AUC around 0.97 reflects this separate task.
The logged candidate evaluation in the experiments repository is a third
protocol with a different cohort and feature set. None of these scores
qualifies this bundle for promotion or establishes a leaderboard result.

## Concurrent ingestion and serving

All services shared the same 22 logical CPUs. The load generator used
separate cores. We repeated the final 116 cases in order up to 1,200 measured
requests per level, after 75 warmup requests. Each valid response needed
ten distinct cards with finite rank scores. The optimized path sends IDs
and request time and derives freshness in a single NumPy batch. The control
serialized candidate context and built per-request pandas frames.

| Concurrent clients | Original idle valid QPS | Optimized idle valid QPS | Optimized live valid QPS | Live p99 ms | Live errors |
|---:|---:|---:|---:|---:|---:|
| 4 | 91.3 | 228.3 | 256.3 | 21.4 | 0 |
| 8 | 81.0 | 372.8 | 406.4 | 30.0 | 0 |
| 16 | warmup failed | 460.4 | 449.4 | 170.2 | 0 |

At eight clients the original path lost 48 rank responses. At 16 it lost
five during warmup. Run order and cache state can affect the short trials.
The live runs followed idle runs. The observed differences cannot establish
that background processing improves throughput.

The live workload published around 100 events per second for separate
shadow identities to Kafka. Flink updated Redis while a Spark 4.0.4 job
repeatedly aggregated all Kafka events by item in local mode with two
workers. Between four and six Spark batches overlapped each level. Rank
snapshots stayed fixed to isolate resource contention. Flink history and
checkpoints used a local filesystem. This does not exercise HBase, HDFS,
continuous model refresh or distributed YARN scheduling.

A second live sweep at 16, 32, 64 and 96 clients yielded 452, 465, 450
and 476 valid QPS. The 64-client warmup had 21 HTTP 500 responses out of
75, including blacklist and filter timeouts. The subsequent 1,200-request
sample completed at p99 408 ms. The plateau and burst errors make 8–16
clients a better starting range on this host. Capacity planning needs
longer repeated runs with production storage and traffic.
