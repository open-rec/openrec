# OpenRec v0.2.2 · three serving baselines per mode

Use the first complete three-tab run in each mode for version comparisons.
[Standalone 2](standalone-2.json) and [Cluster 1](cluster-1.json) each contain the
full **For you** strategy, **Popular** and **New arrivals**. Compare the same tab
and mode across versions or compare two complete DAG routes for For you.
The [earlier fixed-query and offline click-count measurements](../README.md)
use different requests and remain separate.

## For you · 猜你喜欢

We called `/api/tab/guess` with the default experiment. The Web Demo sent the user
and scene through the SDK, with click history available to the graph and no search
query or explicit trigger item. The scores use the final card order after retrieval,
filtering, combination, mode-specific ranking and operations. Each row links to all
three tabs for that run. All list metrics use K = 10.

| Run | Valid / 886 | Hits / 908 | Precision | Recall | Hit rate | MRR | NDCG | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [standalone-1](standalone-1.json) | 884 | 31 | 0.003499 | 0.034424 | 0.034989 | 0.011743 | 0.016794 | 0.212856 | 0.974517 |
| [standalone-2](standalone-2.json) | 886 | 31 | 0.003499 | 0.034424 | 0.034989 | 0.011743 | 0.016794 | 0.212856 | 0.976724 |
| [standalone-3](standalone-3.json) | 886 | 31 | 0.003499 | 0.034424 | 0.034989 | 0.011743 | 0.016794 | 0.212856 | 0.976724 |
| [cluster-1](cluster-1.json) | 886 | 31 | 0.003499 | 0.033860 | 0.034989 | 0.011154 | 0.016184 | 0.044679 | 0.973940 |
| [cluster-2](cluster-2.json) | 886 | 31 | 0.003499 | 0.033860 | 0.034989 | 0.011154 | 0.016184 | 0.044679 | 0.973940 |
| [cluster-3](cluster-3.json) | 886 | 31 | 0.003499 | 0.033860 | 0.034989 | 0.011154 | 0.016184 | 0.044679 | 0.973940 |

Both reference runs recovered 31 targets. The small recall difference reflects
the equal weight given to each user/scene pair. Standalone returned 1,010 distinct
items and bypassed model scoring. Cluster returned 212 distinct items and supplied
a rank score for all 8,860 cards. These figures describe the complete strategies.
They cannot isolate the effect of a single retriever or model.

In Standalone run 1, two requests timed out at the DAG's `new` node. The server
returned HTTP 500 to the SDK and the Web Demo returned empty lists. Both scored
zero. The cause of the slow node is still unknown. One preliminary Cluster probe
also returned an empty list after a graph timeout. Probes used the excluded warmup
pair and never contributed to any score.

## Popular · 热门推荐 and New arrivals · 新品推荐

Both modes produced the following results in **each** of their three runs. Each
row represents one run. Each tab reads its active Elasticsearch table through
rec-server, excludes prior exposures for that user and scene and resolves cards.
These paths operate independently of the corresponding recall nodes in For you.

| Tab | Valid / 886 | Hits / 908 | Precision | Recall | Hit rate | MRR | NDCG | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Popular | 886 | 29 | 0.003273 | 0.031603 | 0.032731 | 0.010930 | 0.015514 | 0.006955 | 0.984374 |
| New arrivals | 886 | 12 | 0.001354 | 0.012980 | 0.013544 | 0.003120 | 0.005327 | 0.006955 | 0.971006 |

Each tab returned 33 distinct items across three scenes. Popular cards averaged
8.54 training clicks each. New arrivals averaged 21.74 hours of age at the cutoff,
with 60.09% published in the preceding 24 hours. New arrivals aims to surface
recent items, so read these freshness measures alongside future-click recovery.

## Cohort and limits

The [v0.2.3-dev evaluator](../../../README.md) used the synthetic
[fixture](../../../../data/test) and a cutoff of 2026-08-19 00:00 UTC. We trained
on 54,109 events and kept 4,745 eligible items. The 13,636 held-out events
yielded 908 distinct unseen click targets across 886 user/scene pairs and 860
users. Only **167 of 886** pairs had a prior click in that scene. All 719 pairs
without one remain in the scores. This cohort gives relatively little evidence
about personalization for users with long histories.

The fixture has no tab attribution. The same labels measure future-click recovery
on each tab. They cannot establish per-tab CTR, causal lift or which tab users
prefer. Repeated runs reuse the same users and labels. Do not pool them as
independent samples or average the tabs into a product score.

## Reproduction conditions

- On 2026-12-27 we built the [v0.2.2 distribution](https://github.com/open-rec/openrec/tree/v0.2.2)
  Web Demo, SDK, Java 21 serving code, plugin and loader from the release tags.
  The CPU bootstrap bundle used only the training partition, catalog 18 and build 19.
  The JSON files record component revisions, artifact and split hashes, and outcomes.
- Both profiles read the same isolated Redis and Elasticsearch snapshot. Each server
  used 12 active processors, 3 GiB maximum heap, 20 blocking threads and the default
  graph deadlines. Cluster used the CPU LR rank worker. We exercised online serving
  with no Kafka feedback, background jobs, model updates or other traffic.
- The runner used one sequential client, a five-second timeout and no retries.
  We alternated Standalone and Cluster three times, always requesting For you,
  Popular and New arrivals in that order. Across 15,948 scored requests the Redis
  exposure histories of the evaluation cohort matched before and after replay.
- Time-sensitive serving rules used the server clock. The historical cutoff controls
  label separation and the age diagnostic. In particular, the fixture exposures
  predate the DAG's 24-hour window. The direct tabs check the full stored history.
  Reproduce runs with comparable snapshot age and serving settings.
