# OpenRec v0.2.3-dev · KuaiRand event-time backtests

The later [Cluster strategy comparison](../strategies/README.md) evaluates
multi-window training and new retrieval and diversity policies. The decision
below applies to the original impression models.

**Keep the current LR graph and absolute-time default.** Removing the first
item event time improved LightGBM on May 5 but reduced recall in both earlier
windows. Replacing user and item timestamps with relative age and a no-history
flag also reversed direction. A single validation AUC or holdout cannot establish
a stable gain.

[Aggregated scores and paired intervals](summary.json) · [Redis parity checks](parity.json) ·
[Reproduction steps](../../../README.md#rolling-event-time-evaluation) ·
[Original multi-tab comparison](../public/README.md)

## Design

Each cutoff is midnight in China (UTC+8). Each window takes 13 days of
history and four days of targets. The May 5 window was used to diagnose
the issue. The two earlier target periods were selected before scoring
these controls. The three target periods are disjoint. Training periods
overlap, and users can repeat. No later standard-feed logs were available
in this release of KuaiRand-1K. The earlier windows provide historical
backtests, with no claim of independent populations or prospective validation.

We used the standard feed (tab 1, non-random impressions), at least 40 pre-cutoff
exposures per video, publication by cutoff and returning users with unseen future
clicks. Each window refits the models and rebuilds recall. Only a small fraction of
all future clicks is in this catalog. The protocol scores the final For you list
at K = 10 on the Cluster serving path. Popular and New arrivals bypass model
scoring. This is a ranking experiment on logged behavior, with no inference about
incremental CTR.

| Target start | Cases | Videos | In-catalog / raw future pairs | Evaluation targets | Videos gaining history | Age TV | Recency TV |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2022-04-27 | 866 | 3,352 | 10,661 / 446,252 | 10,639 | 362 | 0.2220 | 0.2366 |
| 2022-05-01 | 890 | 3,607 | 14,849 / 505,904 | 14,826 | 319 | 0.1916 | 0.1070 |
| 2022-05-05 | 878 | 4,117 | 12,396 / 457,169 | 12,319 | 389 | 0.2412 | 0.1428 |

The inner feature snapshot uses events strictly before the 80th percentile
of the training timestamps. Models learn from later historical labels and
validate on the last fifth of those examples. The serving snapshot includes
all events strictly before the outer cutoff. Videos gaining history first
appeared in the observed events between those snapshots. Their upload date
may be earlier. TV measures total variation between the two distributions
over all catalog videos. Large shifts describe the population, without
predicting which model will perform best.

## Final lists

`absolute` retains epoch seconds. `relative` uses age at the snapshot, the
existing last-event recency and a no-history flag for each user and item.
`drop-item-first` removes only the item first-event column and retrains.
It changes the input width by one. In the original diagnostic the same
column was held constant. Both methods returned 236 hits on May 5.

Hits count user–item targets. Recall is the mean of per-user recalls.
The last two columns split hits by history at the inner snapshot.
Every target video in these runs had history by the outer cutoff.

### 2022-04-27

| Ranker | Encoding | Validation AUC | Hits | Recall@10 | NDCG@10 | Coverage | Diversity | Established hits | New history hits |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| LR | absolute | 0.71876 | 140 | 1.6076% | 0.019930 | 6.89% | 38.89% | 50 | 90 |
| LR | relative | 0.71926 | 138 | 1.5591% | 0.019660 | 6.56% | 39.44% | 49 | 89 |
| FM | absolute | 0.71816 | 87 | 0.8835% | 0.010779 | 7.28% | 41.69% | 45 | 42 |
| FM | relative | 0.71642 | 116 | 1.4421% | 0.017897 | 6.35% | 44.96% | 62 | 54 |
| LightGBM | absolute | 0.71823 | 198 | 2.2294% | 0.029904 | 8.23% | 41.57% | 60 | 138 |
| LightGBM | relative | 0.71810 | 160 | 1.7462% | 0.022636 | 7.70% | 44.13% | 64 | 96 |
| LightGBM | drop-item-first | 0.71814 | 143 | 1.4800% | 0.021020 | 8.23% | 43.03% | 56 | 87 |

### 2022-05-01

| Ranker | Encoding | Validation AUC | Hits | Recall@10 | NDCG@10 | Coverage | Diversity | Established hits | New history hits |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| LR | absolute | 0.71079 | 157 | 1.0247% | 0.020653 | 5.13% | 59.03% | 79 | 78 |
| LR | relative | 0.71095 | 156 | 1.0227% | 0.020511 | 5.10% | 58.83% | 79 | 77 |
| FM | absolute | 0.70836 | 144 | 1.1123% | 0.019664 | 5.18% | 51.59% | 75 | 69 |
| FM | relative | 0.70701 | 123 | 0.7959% | 0.015963 | 6.15% | 61.83% | 88 | 35 |
| LightGBM | absolute | 0.72311 | 211 | 1.5564% | 0.027980 | 5.77% | 57.01% | 63 | 148 |
| LightGBM | relative | 0.72224 | 170 | 1.0023% | 0.022350 | 7.37% | 63.03% | 79 | 91 |
| LightGBM | drop-item-first | 0.72286 | 189 | 1.2699% | 0.025858 | 5.68% | 53.18% | 80 | 109 |

### 2022-05-05

| Ranker | Encoding | Validation AUC | Hits | Recall@10 | NDCG@10 | Coverage | Diversity | Established hits | New history hits |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| LR | absolute | 0.71159 | 231 | 2.6394% | 0.033296 | 5.08% | 62.07% | 68 | 163 |
| LR | relative | 0.71220 | 234 | 2.6602% | 0.033799 | 5.27% | 61.75% | 69 | 165 |
| FM | absolute | 0.70741 | 235 | 2.6807% | 0.031788 | 6.32% | 58.22% | 54 | 181 |
| FM | relative | 0.70955 | 220 | 2.3987% | 0.028908 | 7.00% | 63.99% | 43 | 177 |
| LightGBM | absolute | 0.71690 | 123 | 1.5594% | 0.016481 | 7.75% | 60.98% | 82 | 41 |
| LightGBM | relative | 0.71774 | 194 | 2.2842% | 0.028915 | 6.24% | 56.70% | 59 | 135 |
| LightGBM | drop-item-first | 0.71723 | 236 | 2.6745% | 0.035546 | 6.85% | 56.42% | 64 | 172 |

## LightGBM changes against the absolute-time model

Each row compares the same model family and users within a single window.
The 95% intervals use 2,000 paired user bootstrap samples with seed 42.
There is no correction for multiple comparisons or selection on the May 5 data.

| Target start | Encoding | Δ Recall (pp) | 95% interval (pp) | Δ NDCG | 95% interval |
|---|---|---:|---:|---:|---:|
| 2022-04-27 | relative | -0.483 | [-0.828, -0.168] | -0.007268 | [-0.010394, -0.004208] |
| 2022-04-27 | drop-item-first | -0.749 | [-1.152, -0.414] | -0.008883 | [-0.012140, -0.005978] |
| 2022-05-01 | relative | -0.554 | [-0.948, -0.240] | -0.005630 | [-0.008062, -0.003321] |
| 2022-05-01 | drop-item-first | -0.287 | [-0.612, -0.047] | -0.002122 | [-0.004267, -0.000131] |
| 2022-05-05 | relative | +0.725 | [+0.457, +0.998] | +0.012435 | [+0.009019, +0.015932] |
| 2022-05-05 | drop-item-first | +1.115 | [+0.792, +1.482] | +0.019065 | [+0.014965, +0.023114] |

On May 5 the single-column removal raised new-history hits from 41 to 172,
while established hits fell from 82 to 64. Coverage fell from 7.75% to
6.85% and diversity from 60.98% to 56.42%. On April 27 and May 1 the same
change lost 51 and 39 new-history hits respectively. The effect of this
timestamp depends on the window. An absolute timestamp can proxy for
a particular cohort in historical data. This experiment cannot isolate
seasonality, changes in exposure policy or content mix.

## Integrity checks

- Seven runs per window, 18,438 scored requests and 184,380 ranked cards.
  Every scored graph had successful nodes and a complete list. Warmup requests
  and six repeat runs are excluded. All six repeated LR/FM relative-time
  lists matched the original lists byte for byte.
- We verified matching raw snapshot and recall hashes, graph, replay clocks,
  training settings and active model and feature hashes. The default AUC gate
  remained 0.70. Models used seed 42, eight LR/FM epochs and eight FM factors.
- For all three relative-time item models we reconstructed inputs from the
  historical CSVs and compared them with FeatureService reading Java-initialized
  Redis. All 4,918,023 float32 values matched, counting each family separately.
  Shared formula errors can pass this test.
- The tests used local development sources for rec-algorithm `23447b6`,
  rank-engine `eca6f7b` and rec-server `c20cd93`. The distribution evaluator
  was developed on `9bf42f7`. The experiment specified each encoding explicitly.
  The final default retains absolute time. Data stores and service networks
  were isolated per window. The Web Demo, rec-server, Redis, Elasticsearch
  and CPU rank-engine ran on the serving path. Streaming updates, GPU inference
  and production traffic were outside this replay. Raw events, per-user lists,
  checkpoints and traces stay out of the published results.
