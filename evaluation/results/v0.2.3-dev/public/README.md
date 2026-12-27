# OpenRec v0.2.3-dev · fixed-time replay at K = 10

The later [Cluster strategy comparison](../strategies/README.md) evaluates
multi-window training and new retrieval and diversity policies. The decision
below applies to the original impression models.

**Keep LR and the current default fusion policy.** FM found four more positive
targets on KuaiRand but placed hits lower on average. Both paired intervals include
zero. LightGBM achieved the best offline validation AUC (0.7169, versus LR 0.7116
and FM 0.7074) yet lost 108 hits against LR in the full serving graph.

The follow-up [event-time backtests](../rolling/README.md) reproduce the
May 5 result and examine two earlier windows. The effect of removing the
item first-event timestamp reversed in both earlier periods.

All results below measure the final Web Demo list, including filters, recall,
candidate truncation, ranking, channel quotas and display order. Popular and New
arrivals bypass the model. Both profiles produced identical aggregates for these
two tabs. The logs supply a common set of future positives for all three tabs.
They do not identify an OpenRec tab or measure incremental CTR.

## KuaiRand-1K · standard feed

The cutoff was 2022-05-05 00:00 UTC+8. The 4,117-video catalog required at least
40 prior impressions. It contained 12,396 of 457,169 future positive pairs (2.71%).
After the evaluation eligibility rules, 878 users contributed 12,319 targets.
Upload dates have day-level precision. The New arrivals list concentrates on
only 22 distinct videos.

| Serving configuration | Hits | Recall | Hit rate | NDCG | MRR | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Standalone · For you](kuairand-standalone.json) | 64 | 0.4854% | 6.8337% | 0.008098 | 0.023849 | 21.74% | 83.63% |
| [Cluster · LR](kuairand-lr.json) | 231 | 2.6394% | 21.9818% | 0.033296 | 0.078566 | 5.08% | 62.07% |
| [Cluster · FM](kuairand-fm.json) | 235 | 2.6807% | 22.3235% | 0.031788 | 0.072220 | 6.32% | 58.22% |
| [Cluster · LightGBM](kuairand-lightgbm.json) | 123 | 1.5594% | 12.6424% | 0.016481 | 0.038063 | 7.75% | 60.98% |
| [Both modes · Popular](kuairand-lr.json) | 51 | 0.2929% | 5.4670% | 0.007022 | 0.022316 | 1.00% | 91.25% |
| [Both modes · New arrivals](kuairand-lr.json) | 322 | 2.8540% | 28.7016% | 0.040203 | 0.095977 | 0.53% | 88.17% |

[Cluster LR versus Standalone](kuairand-paired-standalone.json) gained 2.154
percentage points of Recall (95% interval +1.630 to +2.737). Coverage fell from
21.74% to 5.08%. All evaluated users had prior clicks. The comparison measures
the two serving policies on this restricted catalog. It says little about
cold-start performance or infrastructure scalability.

### Fusion and diversity experiments

| Cluster LR policy | Hits | Recall | Hit rate | NDCG | MRR | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Default](kuairand-lr.json) | 231 | 2.6394% | 21.9818% | 0.033296 | 0.078566 | 5.08% | 62.07% |
| [Min-max + lighter recall](kuairand-fusion.json) | 130 | 1.3550% | 13.3257% | 0.017124 | 0.041444 | 8.43% | 66.35% |
| [Category swaps](kuairand-diversity.json) | 212 | 2.4572% | 20.7289% | 0.031666 | 0.077161 | 10.86% | 78.90% |
| [Both changes](kuairand-both.json) | 133 | 1.4206% | 13.3257% | 0.017489 | 0.041818 | 13.70% | 82.10% |
| [Exploratory weights](kuairand-weighted.json) | 89 | 0.6693% | 9.3394% | 0.010614 | 0.028157 | 2.67% | 81.21% |

| Candidate minus Cluster LR | Δ Recall (pp) | 95% interval (pp) | Δ NDCG | 95% interval |
|---|---:|---:|---:|---:|
| [FM](kuairand-paired-fm.json) | +0.041 | [-0.115, +0.210] | -0.001508 | [-0.003718, +0.000689] |
| [LightGBM](kuairand-paired-lightgbm.json) | -1.080 | [-1.397, -0.762] | -0.016815 | [-0.020698, -0.013024] |
| [Min-max + lighter recall](kuairand-paired-fusion.json) | -1.284 | [-1.878, -0.730] | -0.016172 | [-0.020830, -0.011710] |
| [Category swaps](kuairand-paired-diversity.json) | -0.182 | [-0.381, +0.008] | -0.001629 | [-0.003016, -0.000291] |
| [Both changes](kuairand-paired-both.json) | -1.219 | [-1.844, -0.619] | -0.015807 | [-0.020694, -0.011102] |
| [Exploratory weights](kuairand-paired-weighted.json) | -1.970 | [-2.536, -1.469] | -0.022682 | [-0.027526, -0.018091] |

Replacing up to two repeated-category items more than doubled catalog coverage
and increased diversity. The cost was 19 hits and lower NDCG. The ten most
frequent videos still occupied 3,996 of 8,780 positions (default 4,088).
Per-channel min-max scaling combined with half the recall weight lost 101 hits.
This joint intervention cannot separate the effects of scaling and weight.
The exploratory channel weights reduced recall and coverage even further.
Keep these configurations opt-in and validate future changes on a fresh time window.

## EB-NeRD small · diagnostic only

The 2023-05-24 12:00 source-time cutoff gives a six-hour target window. The
850-article catalog contained 452 of 1,228 positive pairs. The evaluated sample
has 230 users and 425 targets. Every model missed the 0.70 bootstrap AUC threshold
(LR 0.5961, FM 0.5929, LightGBM 0.5949). We explicitly set the minimum to 0.0
only in this isolated experiment. These results cannot qualify a release.

| Serving configuration | Hits | Recall | Hit rate | NDCG | MRR | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Standalone · For you](ebnerd-standalone.json) | 9 | 2.1159% | 3.9130% | 0.009237 | 0.007983 | 34.00% | 67.71% |
| [Cluster · LR](ebnerd-lr.json) | 65 | 15.3696% | 25.6522% | 0.075091 | 0.064298 | 10.71% | 83.01% |
| [Cluster · FM](ebnerd-fm.json) | 48 | 10.5362% | 19.1304% | 0.055279 | 0.052129 | 12.35% | 84.94% |
| [Cluster · LightGBM](ebnerd-lightgbm.json) | 57 | 13.7971% | 23.0435% | 0.066297 | 0.062202 | 11.29% | 82.89% |
| [Both modes · Popular](ebnerd-lr.json) | 14 | 3.3333% | 5.6522% | 0.014310 | 0.012034 | 6.35% | 79.30% |
| [Both modes · New arrivals](ebnerd-lr.json) | 236 | 59.8188% | 74.3478% | 0.268231 | 0.175581 | 4.00% | 88.32% |

| Cluster LR policy | Hits | Recall | Hit rate | NDCG | MRR | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Default](ebnerd-lr.json) | 65 | 15.3696% | 25.6522% | 0.075091 | 0.064298 | 10.71% | 83.01% |
| [Min-max + lighter recall](ebnerd-fusion.json) | 63 | 15.0072% | 24.7826% | 0.074994 | 0.067978 | 14.82% | 82.60% |
| [Category swaps](ebnerd-diversity.json) | 58 | 13.7029% | 22.1739% | 0.068811 | 0.059648 | 16.24% | 90.21% |
| [Both changes](ebnerd-both.json) | 47 | 11.5290% | 20.0000% | 0.061372 | 0.061775 | 20.12% | 90.07% |
| [Exploratory weights](ebnerd-weighted.json) | 62 | 14.4855% | 24.3478% | 0.072666 | 0.062843 | 9.18% | 83.48% |

| Candidate minus Cluster LR | Δ Recall (pp) | 95% interval (pp) | Δ NDCG | 95% interval |
|---|---:|---:|---:|---:|
| [FM](ebnerd-paired-fm.json) | -4.833 | [-8.696, -1.058] | -0.019812 | [-0.041057, -0.000256] |
| [LightGBM](ebnerd-paired-lightgbm.json) | -1.572 | [-5.377, +2.449] | -0.008793 | [-0.028567, +0.010557] |
| [Min-max + lighter recall](ebnerd-paired-fusion.json) | -0.362 | [-2.790, +2.029] | -0.000097 | [-0.011924, +0.012006] |
| [Category swaps](ebnerd-paired-diversity.json) | -1.667 | [-4.058, +0.616] | -0.006279 | [-0.014734, +0.001937] |
| [Both changes](ebnerd-paired-both.json) | -3.841 | [-6.920, -0.942] | -0.013719 | [-0.026963, -0.000977] |
| [Exploratory weights](ebnerd-paired-weighted.json) | -0.884 | [-2.783, +0.949] | -0.002425 | [-0.012483, +0.007902] |

[Cluster LR versus Standalone](ebnerd-paired-standalone.json) gained 13.254
percentage points of Recall in this sample. The recency list recovered many
future clicks from only 34 articles. This short window favors recent articles.
Do not extrapolate those rates to an unrestricted catalog.

## Reproduction

Follow the [data and serving instructions](../../../README.md). The measured
runs used the 2026-12-27 local development revisions listed in each summary.
We ran real Web Demo, rec-server, Redis, Elasticsearch and CPU rank-engine
instances on the serving path. The two profiles for a dataset shared the same
read-only stores, with separate isolated networks for the datasets. The
streaming stack, schedulers and ingestion jobs were outside this replay.

- Each dataset used two independent CPU builds. All 33 non-manifest outputs
  matched byte for byte, including six models, their fitted spaces, serving
  snapshots and recall tables. The diagnostics digest hashes the UTF-8 Python
  `json.dumps(outputs, sort_keys=True)` map excluding `*.manifest.json`.
  Creation times vary. Seed 42 does not guarantee identity across platforms.
- Model comparisons change only the ranking family in the default item graph.
  Merge up to 3,000 items, score up to 1,000 and apply weighted channel quotas.
  The default score uses 0.2 times the weighted recall sum plus 0.9 times the
  model score. Keep all channels and use the same cutoff and user order.
- Start each graph experiment from the pinned item graph and warm it before
  scoring. For `fusion`, set the rank node's `content.scoreStrategy` fields
  `recallNormalization=minmax`, `recallWeight=0.1`, `rankWeight=0.9`.
  For `diversity`, set the operation node's `content.diversifySlots=2` and
  `diversifyPoolSize=40`. For `both`, apply both edits.
- `weighted` is exploratory. After inspecting the first comparisons we tried
  min-max with the default 0.2 and 0.9 factors, changing the channel weights
  of item CF, content I2I, user CF and item sequence embedding to 0.25, 0.75,
  0.5 and 0.25 respectively. Keep the other weights and disable swaps.
  A fresh holdout is needed before selecting any policy from these experiments.
- The paired intervals use 2,000 user bootstrap samples with seed 42, without
  correction for multiple comparisons. Each link includes win counts and
  concentration. Per-user lists and traces stay private.

## Timeout and fallback checks

The initial runs were unpinned, with some profiles running concurrently.
[KuaiRand](kuairand-initial.json) recorded five failed For you requests and nine
successful lists with missing Cluster scores. [EB-NeRD](ebnerd-initial.json)
recorded two failed requests and one successful list with missing scores.
The initial files retain each attempt and node failure counts, including two
EB-NeRD reruns. Some timeouts clustered across services. One 1,674 ms graph
expired before submission and reported all nodes cancelled without setting the
deadline flag. The graph trace now checks elapsed time even before timers arm.

The tables above use a fresh complete pass with one profile at a time per
dataset and 24 physical cores per dataset (KuaiRand CPUs 0–23, EB-NeRD 48–71).
The two datasets ran on different NUMA nodes. This changes both placement
and scheduling. It cannot isolate the cause of the first-run stalls. Production
traffic and capacity tests are outside this experiment.

- The request deadline remained 1,000 ms. New, combine and rank had 100, 150
  and 300 ms budgets. After warmup the driver checked every graph trace for
  [KuaiRand](kuairand-diagnostics.json) and [EB-NeRD](ebnerd-diagnostics.json).
  All 9,972 scored For you requests completed with successful nodes. All Cluster
  cards carried a rank score. Exposure sets and timestamps matched before and
  after replay. Reapplying the original graph produced the same ordered LR lists
  for all [878 video users](kuairand-paired-repeat.json) and
  [230 news users](ebnerd-paired-repeat.json).
- Separate EB-NeRD fault probes on the FM deployment used a 4 ms new-channel
  budget. Four of 48 requests at concurrency six timed out in that channel.
  Every request returned ten scored cards. Pausing rank-engine for one request
  triggered the rank timeout and produced ten unranked cards in a 313 ms graph.
  The next graph after recovery returned ten ranked cards in 20 ms. These
  probes are excluded from effectiveness results.

The [v0.2.2 runs](../../v0.2.2/public/README.md) used wall time for historical
windows and different training behavior. Changes between the two reports do
not establish a version-to-version gain.
