# OpenRec v0.2.2 · historical API query and offline controls

For version comparisons use the [three Web Demo baselines](tabs/README.md).
The measurements below used a fixed `query=item` on the direct API. For you sends
no query. The offline popularity control uses training click counts and excludes
all prior interactions. The Popular tab uses the active table and exposure filter.
Keep these request protocols separate.

Measured on 2026-12-27 with the v0.2.3-dev [item-click-v1 evaluator](../../README.md)
and the [v0.2.2 distribution](https://github.com/open-rec/openrec/tree/v0.2.2).
This is a synthetic regression test on a small catalog. It provides no estimate of
production click-through rate or evidence of an online experiment win.

## Cohort

From the 143,488 events in [data/test](../../../data/test), the cutoff and catalog
rules removed 75,743 events. Training used 54,109 events. The remaining 13,636 events
supplied **908 distinct positive targets** across **886 user/scene pairs**, 860 users
and three scenes. The eligible catalog contained 4,745 items. We used K = 10.

## All attempts

Each mode ran three times on the same snapshot. Links lead to aggregate JSON, including
hashes, model identity, component revisions, outcomes and unrounded metrics.

| Run | Valid / 886 | Hits / 908 | Precision | Recall | Hit rate | MRR | NDCG | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [popularity-1](popularity-1.json) | 886 | 33 | 0.003725 | 0.036117 | 0.037246 | 0.011237 | 0.016732 | 0.006955 | 0.984299 |
| [standalone-1](standalone-1.json) | 883 | 23 | 0.002596 | 0.025959 | 0.025959 | 0.008965 | 0.012933 | 0.224236 | 0.969451 |
| [standalone-2](standalone-2.json) | 886 | 23 | 0.002596 | 0.025959 | 0.025959 | 0.008965 | 0.012933 | 0.224236 | 0.972736 |
| [standalone-3](standalone-3.json) | 886 | 23 | 0.002596 | 0.025959 | 0.025959 | 0.008965 | 0.012933 | 0.224236 | 0.972736 |
| [cluster-1](cluster-1.json) | 886 | 40 | 0.004515 | 0.043454 | 0.045147 | 0.013101 | 0.019930 | 0.046365 | 0.989115 |
| [cluster-2](cluster-2.json) | 886 | 40 | 0.004515 | 0.043454 | 0.045147 | 0.013101 | 0.019930 | 0.046365 | 0.989115 |
| [cluster-3](cluster-3.json) | 883 | 40 | 0.004515 | 0.043454 | 0.045147 | 0.013101 | 0.019930 | 0.046365 | 0.985779 |

Standalone returned 1,064 distinct items and recovered 23 targets. The popularity reference
returned only 33 distinct items and recovered 33 targets. Cluster recovered 40 targets
with 220 distinct items. The modes have different scoring paths. Compare these runs only with the
same fixed query in the same mode. These repeated runs share
the same users and labels, so they cannot establish statistical significance.

Standalone run 1 and Cluster run 3 each returned three HTTP 500 responses. The graph logs
show recall timeouts in those windows. We have not isolated the underlying cause. All
failed requests remain in these figures. For version comparison the first complete runs
are [Standalone 2](standalone-2.json) and [Cluster 1](cluster-1.json).

## Serving conditions

The Java service, plugin and loader came from the v0.2.2 tags and were built with Java 21.
We regenerated the CPU bootstrap bundle from the training partition using the pinned
algorithm, catalog 18 and build 19. The two profiles used the same isolated Redis and
Elasticsearch snapshot. The Java server ran with 12 active processors, 3 GiB maximum
heap, 20 blocking threads and the default graph. Automatic exposure writes were disabled.
Cluster used the CPU LR rank worker. The test exercised the online path only. There were
no background training jobs, Kafka feedback, live users or active model replacements.

Requests used the default graph, a constant query of `item`, a five-second client timeout
and one sequential client. Exact timings, model bytes and output order can vary across
rebuilds. Preserve the training and case hashes when reproducing this baseline.
